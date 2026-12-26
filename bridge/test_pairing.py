"""Tests for P1 device pairing, DPAPI storage, pre-auth gate, and revocation."""

from __future__ import annotations

import asyncio
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import websockets

from desktop_host import Desktop
from pairing import DpapiStore, MemoryPairingStore, PairingManager
from server import serve


DEV_A = "device_alpha_11111111"
DEV_B = "device_bravo_22222222"


async def recv_json(ws, timeout: float = 3.0):
    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
    return json.loads(raw)


async def recv_until(ws, predicate, limit: int = 10, timeout: float = 3.0):
    for _ in range(limit):
        msg = await recv_json(ws, timeout=timeout)
        if predicate(msg):
            return msg
    raise AssertionError("Expected message was not received")


class DpapiStoreTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI only")
    def test_dpapi_store_encrypts_and_omits_raw_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "paired_devices.dpapi"
            store = DpapiStore(path)
            self.assertIsNone(store.load())
            self.assertFalse(path.exists())

            manager = PairingManager(store=store)
            secret_token = "super_secret_raw_token_1234567890"
            manager.devices[DEV_A] = {
                "device_id": DEV_A,
                "device_name": "PICO Space Pro",
                "salt": "aabbccdd" * 4,
                "token_hash": "deadbeef" * 8,
                "paired_at": "2026-12-26T00:00:00+00:00",
                "last_peer": "127.0.0.1",
                "last_seen": "2026-12-26T00:00:00+00:00",
            }
            manager._save()
            self.assertTrue(path.exists())
            raw_bytes = path.read_bytes()
            self.assertNotIn(DEV_A.encode("utf-8"), raw_bytes)
            self.assertNotIn(b"deadbeef", raw_bytes)
            self.assertNotIn(secret_token.encode("utf-8"), raw_bytes)

            reloaded = PairingManager(store=DpapiStore(path))
            self.assertEqual(manager.host_id, reloaded.host_id)
            self.assertIn(DEV_A, reloaded.devices)
            self.assertEqual("PICO Space Pro", reloaded.devices[DEV_A]["device_name"])

            path.write_bytes(b"corrupted-ciphertext")
            self.assertIsNone(store.load())


class PairingManagerTests(unittest.IsolatedAsyncioTestCase):
    async def test_raw_token_never_persisted_and_metadata_is_public_only(self):
        store = MemoryPairingStore()
        manager = PairingManager(store=store)
        published = []
        sent = []
        closed = asyncio.Event()
        ws = SimpleNamespace(remote_address=("127.0.0.1", 1000), close_code=None, wait_closed=closed.wait)

        async def send_fn(_ws, payload):
            sent.append(payload)

        task = asyncio.create_task(
            manager.request_pair(ws, DEV_A, "PICO\nTest", publish_fn=lambda **kw: published.append(kw), send_fn=send_fn)
        )
        await asyncio.sleep(0)
        req = published[0]
        self.assertEqual("pair_request", req["type"])
        self.assertEqual(6, len(req["code"]))
        self.assertNotIn("\n", req["deviceName"])
        self.assertTrue(manager.decide(req["id"], "true"))
        state, _ = await task
        self.assertEqual("rejected", state)
        self.assertEqual({}, manager.devices)

        published.clear()
        task = asyncio.create_task(
            manager.request_pair(ws, DEV_A, "PICO Pro", publish_fn=lambda **kw: published.append(kw), send_fn=send_fn)
        )
        await asyncio.sleep(0)
        req = published[0]
        self.assertTrue(manager.decide(req["id"], True))
        self.assertFalse(manager.decide(req["id"], True))
        state, payload = await task
        self.assertEqual("paired", state)
        raw_token = payload["token"]
        self.assertNotIn(raw_token, json.dumps(store.data))
        listed = manager.list_devices()
        self.assertEqual(1, len(listed))
        self.assertNotIn("salt", listed[0])
        self.assertNotIn("token_hash", listed[0])

    async def test_expiration_and_disconnect_never_persist(self):
        store = MemoryPairingStore()
        manager = PairingManager(store=store, timeout=0.05)
        published = []
        closed = asyncio.Event()
        ws = SimpleNamespace(remote_address=("127.0.0.1", 1001), close_code=None, wait_closed=closed.wait)

        async def send_fn(_ws, _payload):
            pass

        task = asyncio.create_task(
            manager.request_pair(ws, DEV_A, "PICO", publish_fn=lambda **kw: published.append(kw), send_fn=send_fn)
        )
        await asyncio.sleep(0.12)
        state, _ = await task
        self.assertEqual("expired", state)
        self.assertFalse(manager.decide(published[0]["id"], True))
        self.assertEqual({}, manager.devices)

        published.clear()
        task = asyncio.create_task(
            manager.request_pair(ws, DEV_A, "PICO", publish_fn=lambda **kw: published.append(kw),
                                 send_fn=send_fn, timeout=5.0)
        )
        await asyncio.sleep(0)
        req_id = published[0]["id"]
        closed.set()
        manager.decide(req_id, True)
        state, _ = await task
        self.assertEqual("disconnected", state)
        self.assertEqual({}, manager.devices)


class ServerPairingIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workspace = Path(self.tmp.name)
        self.store = MemoryPairingStore()
        self.pairing = PairingManager(store=self.store, timeout=5.0)
        self.desktop = Desktop("127.0.0.1")
        self.published = []

        def capture_publish(**event):
            self.published.append(event)

        self.enterContext(patch("desktop_host.publish", side_effect=capture_publish))
        self.enterContext(patch.dict(os.environ, {"NAIWA_MODE": "local", "NAIWA_TTS": "off"}))
        self.enterContext(patch("server.load_dotenv"))
        self.enterContext(patch("server.install_extensions"))
        self.enterContext(patch("server.discovery", return_value=self._null_ctx()))
        self.enterContext(patch("runtime.load_recognizer", return_value=None))
        self.enterContext(patch("server.execute_tool", new_callable=AsyncMock, return_value={"stdout": "ok"}))
        self.execute_mock = sys.modules["server"].execute_tool

        self.port = self._free_port()
        self.server_task = asyncio.create_task(
            serve("127.0.0.1", self.port, self.workspace, desktop=self.desktop, pairing=self.pairing, tls=False)
        )
        await self._wait_listening()
        self.url = f"ws://127.0.0.1:{self.port}"

    async def asyncTearDown(self):
        self.server_task.cancel()
        await asyncio.gather(self.server_task, return_exceptions=True)

    @staticmethod
    def _null_ctx():
        from contextlib import nullcontext
        return nullcontext()

    @staticmethod
    def _free_port() -> int:
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]

    async def _wait_listening(self):
        for _ in range(100):
            if any(ev.get("type") == "listening" for ev in self.published):
                return
            await asyncio.sleep(0.02)
        raise TimeoutError("Bridge server did not start listening")

    async def _wait_pair_event(self, device_id: str, timeout: float = 2.0):
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            for ev in self.published:
                if ev.get("type") == "pair_request" and ev.get("deviceId") == device_id:
                    return ev
            await asyncio.sleep(0.01)
        raise TimeoutError(f"No pair_request published for {device_id}")

    async def _pair_on_socket(self, ws, device_id: str, device_name: str):
        await ws.send(json.dumps({"type": "start", "device_id": device_id, "device_name": device_name}))
        msg = await recv_json(ws)
        self.assertEqual(("pair_status", "required"), (msg["type"], msg["state"]))
        await ws.send(json.dumps({"type": "pair_request", "device_id": device_id, "device_name": device_name}))
        pending = await recv_json(ws)
        self.assertEqual(("pair_status", "pending"), (pending["type"], pending["state"]))
        req = await self._wait_pair_event(device_id)
        self.assertEqual(pending["code"], req["code"])
        self.desktop.command({"type": "pair_decision", "id": req["id"], "allow": True})
        paired = await recv_json(ws)
        self.assertEqual(("pair_status", "paired"), (paired["type"], paired["state"]))
        token = paired["token"]
        await ws.send(json.dumps({"type": "start", "device_id": device_id, "token": token}))
        ready = await recv_json(ws)
        self.assertEqual(("status", "ready"), (ready["type"], ready["state"]))
        connected = await recv_json(ws)
        self.assertEqual(("status", "connected"), (connected["type"], connected["state"]))
        return token

    async def test_unpaired_client_cannot_access_memory_photos_tasks_audio_or_tools(self):
        async with websockets.connect(self.url) as ws:
            await ws.send(b"\x00\x01" * 160)
            self.assertEqual("required", (await recv_json(ws))["state"])

            await ws.send(json.dumps({"type": "text", "text": "记住机密信息"}))
            self.assertEqual("required", (await recv_json(ws))["state"])

            await ws.send(json.dumps({"type": "text", "text": "查看记忆"}))
            self.assertEqual("required", (await recv_json(ws))["state"])

            await ws.send(json.dumps({"type": "image", "question": "这是什么", "jpeg": base64.b64encode(b"\xff\xd8\xff\xff\xd9").decode()}))
            self.assertEqual("required", (await recv_json(ws))["state"])

            await ws.send(json.dumps({"type": "cli_read", "id": "a" * 32, "mode": "console", "version": 0}))
            self.assertEqual("required", (await recv_json(ws))["state"])

            # Legacy start without device_id is rejected and closed.
            await ws.send(json.dumps({"type": "start"}))
            legacy = await recv_json(ws)
            self.assertEqual("error", legacy["state"])
            with self.assertRaises(websockets.ConnectionClosed):
                await recv_json(ws, timeout=1.0)

        self.execute_mock.assert_not_called()
        self.assertEqual([], self.desktop.runtime.memory.facts())

    async def test_duplicate_pair_request_is_busy_and_does_not_spawn_duplicate(self):
        async with websockets.connect(self.url) as ws1, websockets.connect(self.url) as ws2:
            await ws1.send(json.dumps({"type": "pair_request", "device_id": DEV_A, "device_name": "PICO A"}))
            pending = await recv_json(ws1)
            self.assertEqual("pending", pending["state"])
            req = await self._wait_pair_event(DEV_A)

            await ws2.send(json.dumps({"type": "pair_request", "device_id": DEV_A, "device_name": "PICO A clone"}))
            busy = await recv_json(ws2)
            self.assertEqual("busy", busy["state"])
            reqs = [ev for ev in self.published if ev.get("type") == "pair_request" and ev.get("deviceId") == DEV_A]
            self.assertEqual(1, len(reqs))

            self.desktop.command({"type": "pair_decision", "id": req["id"], "allow": True})
            paired = await recv_json(ws1)
            self.assertEqual("paired", paired["state"])

    async def test_same_ip_two_devices_isolation_and_selective_revocation(self):
        async with websockets.connect(self.url) as ws_a, websockets.connect(self.url) as ws_b:
            token_a = await self._pair_on_socket(ws_a, DEV_A, "Headset A")
            token_b = await self._pair_on_socket(ws_b, DEV_B, "Headset B")
            self.assertNotEqual(token_a, token_b)

            # Device B cannot authenticate with Device A's token.
            async with websockets.connect(self.url) as ws_spoof:
                await ws_spoof.send(json.dumps({"type": "start", "device_id": DEV_B, "token": token_a}))
                spoof = await recv_json(ws_spoof)
                self.assertEqual(("pair_status", "revoked"), (spoof["type"], spoof["state"]))

            # Revoke only Device A; Device B stays connected and functional.
            self.desktop.command({"type": "revoke_device", "deviceId": DEV_A})
            revoked = await recv_until(ws_a, lambda ev: ev.get("type") == "pair_status")
            self.assertEqual(("pair_status", "revoked"), (revoked["type"], revoked["state"]))
            with self.assertRaises(websockets.ConnectionClosed):
                await recv_json(ws_a, timeout=1.0)

            await ws_b.send(json.dumps({"type": "text", "text": "查看记忆"}))
            reply = await recv_until(ws_b, lambda ev: ev.get("type") == "transcript" and ev.get("role") == "agent")
            self.assertEqual("agent", reply["role"])

            # Device A reconnecting with old token is rejected.
            async with websockets.connect(self.url) as ws_a_old:
                await ws_a_old.send(json.dumps({"type": "start", "device_id": DEV_A, "token": token_a}))
                denied = await recv_json(ws_a_old)
                self.assertEqual(("pair_status", "revoked"), (denied["type"], denied["state"]))

            # Re-pairing Device A issues a new working token while old token remains invalid.
            self.published = [ev for ev in self.published if not (ev.get("type") == "pair_request" and ev.get("deviceId") == DEV_A)]
            async with websockets.connect(self.url) as ws_a_new:
                new_token = await self._pair_on_socket(ws_a_new, DEV_A, "Headset A")
                self.assertNotEqual(token_a, new_token)

            async with websockets.connect(self.url) as ws_a_stale:
                await ws_a_stale.send(json.dumps({"type": "start", "device_id": DEV_A, "token": token_a}))
                stale = await recv_json(ws_a_stale)
                self.assertEqual(("pair_status", "revoked"), (stale["type"], stale["state"]))

    async def test_headless_console_rejects_pair_request(self):
        port = self._free_port()
        published = []
        store = MemoryPairingStore()
        pairing = PairingManager(store=store)
        with patch("desktop_host.publish", side_effect=lambda **kw: published.append(kw)):
            task = asyncio.create_task(serve("127.0.0.1", port, self.workspace, desktop=None, pairing=pairing, tls=False))
            try:
                await asyncio.sleep(0.1)
                async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
                    await ws.send(json.dumps({"type": "pair_request", "device_id": DEV_A, "device_name": "PICO"}))
                    resp = await recv_json(ws)
                    self.assertEqual(("pair_status", "unavailable"), (resp["type"], resp["state"]))
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self.assertEqual({}, pairing.devices)
