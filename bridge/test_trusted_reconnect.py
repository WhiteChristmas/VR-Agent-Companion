"""Tests for P2 TLS transport, certificate pinning, and verified task recovery."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import websockets

from desktop_host import Desktop
from jobs import CodexJobs
from pairing import MemoryPairingStore, PairingManager
from server import serve
from tls_identity import (
    DpapiTlsStore,
    MemoryTlsStore,
    build_pinned_client_ssl_context,
    cert_der_fingerprint,
    format_fingerprint,
    load_or_create_identity,
)

DEV_A = "device_alpha_11111111"
DEV_B = "device_bravo_22222222"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def recv_until(ws, predicate, limit: int = 12, timeout: float = 3.0):
    for _ in range(limit):
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
        if predicate(msg):
            return msg
    raise AssertionError("Expected message not received")


def peer_fingerprint(ws) -> str:
    ssl_obj = ws.transport.get_extra_info("ssl_object")
    assert ssl_obj is not None, "Expected TLS connection"
    return cert_der_fingerprint(ssl_obj.getpeercert(binary_form=True))


class DpapiTlsStoreTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI only")
    def test_tls_identity_persists_encrypted_with_stable_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "host_tls.dpapi"
            store = DpapiTlsStore(path)
            first = load_or_create_identity(store=store, host="127.0.0.1")
            self.assertTrue(path.exists())
            raw = path.read_bytes()
            self.assertNotIn(b"PRIVATE KEY", raw)
            self.assertNotIn(b"BEGIN CERTIFICATE", raw)
            second = load_or_create_identity(store=DpapiTlsStore(path), host="127.0.0.1")
            self.assertEqual(first.fingerprint, second.fingerprint)
            self.assertEqual(format_fingerprint(first.fingerprint), second.short_fingerprint)


class TrustedReconnectIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workspace = Path(self.tmp.name)
        self.enterContext(patch.dict(os.environ, {"NAIWA_MODE": "local", "NAIWA_TTS": "off"}))
        self.enterContext(patch("server.load_dotenv"))
        self.enterContext(patch("server.install_extensions"))
        self.enterContext(patch("server.discovery", return_value=nullcontext()))
        self.enterContext(patch("runtime.load_recognizer", return_value=None))
        self.published = []
        self.enterContext(patch("desktop_host.publish", side_effect=lambda **kw: self.published.append(kw)))

    async def test_plaintext_rejected_before_lan_service_initialization(self):
        for host in ("0.0.0.0", "::", "192.0.2.15", "localhost.example"):
            with self.subTest(host=host), patch("server.PairingManager") as pairing:
                with self.assertRaisesRegex(ValueError, "TLS"):
                    await serve(host, 0, self.workspace, tls=False)
                pairing.assert_not_called()

    async def _start_host(self, pairing, tls_store):
        desktop = Desktop("127.0.0.1")
        port = free_port()
        task = asyncio.create_task(
            serve("127.0.0.1", port, self.workspace, desktop=desktop, pairing=pairing,
                  tls=True, tls_store=tls_store)
        )
        for _ in range(100):
            if any(ev.get("type") == "listening" and ev.get("fingerprint") for ev in self.published):
                break
            await asyncio.sleep(0.02)
        return port, desktop, task

    async def _pair_wss(self, url, desktop, device_id):
        ssl_ctx = build_pinned_client_ssl_context()
        async with websockets.connect(url, ssl=ssl_ctx) as ws:
            fp = peer_fingerprint(ws)
            await ws.send(json.dumps({"type": "pair_request", "device_id": device_id, "device_name": "PICO"}))
            pending = await recv_until(ws, lambda m: m.get("type") == "pair_status" and m.get("state") == "pending")
            self.assertEqual(fp, pending["cert_fingerprint"])
            req = next(
                ev for ev in reversed(self.published)
                if ev.get("type") == "pair_request" and ev.get("deviceId") == device_id
            )
            self.assertEqual(format_fingerprint(fp), req["fingerprint"])
            desktop.command({"type": "pair_decision", "id": req["id"], "allow": True})
            paired = await recv_until(ws, lambda m: m.get("type") == "pair_status" and m.get("state") == "paired")
            self.assertEqual(fp, paired["cert_fingerprint"])
            return paired["token"], paired["host_id"], fp

    async def test_tls_pinning_blocks_spoofed_host_and_recovers_across_port_change(self):
        store_a = MemoryPairingStore()
        tls_a = MemoryTlsStore()
        pairing_a = PairingManager(store=store_a, timeout=5.0)
        port1, desktop_a, task1 = await self._start_host(pairing_a, tls_a)

        # Start an impostor host B with a different TLS identity & host_id.
        pairing_b = PairingManager(store=MemoryPairingStore(), timeout=5.0)
        tls_b = MemoryTlsStore()
        port_b, _desktop_b, task_b = await self._start_host(pairing_b, tls_b)
        try:
            token_a, host_id_a, fp_a = await self._pair_wss(f"wss://127.0.0.1:{port1}", desktop_a, DEV_A)

            # Connecting to impostor host B detects certificate fingerprint mismatch before sending token/task ID.
            ssl_ctx = build_pinned_client_ssl_context()
            async with websockets.connect(f"wss://127.0.0.1:{port_b}", ssl=ssl_ctx) as ws_b:
                fp_b = peer_fingerprint(ws_b)
                self.assertNotEqual(fp_a, fp_b)

            # Cross-device isolation on CodexJobs: even if Device B guesses Device A's 32-char job ID.
            jobs = CodexJobs()
            started = asyncio.Event()
            finish = asyncio.Event()

            async def fake_execute(name, args, root, on_progress, on_cli):
                started.set()
                await finish.wait()
                return {"stdout": "done-once"}

            from agent import AgentSession
            owner_ws = AsyncMock(device_id=DEV_A, host_id=host_id_a, cert_fingerprint=fp_a)
            other_ws = AsyncMock(device_id=DEV_B, host_id=host_id_a, cert_fingerprint=fp_a)
            owner = AgentSession(owner_ws, self.workspace, None, None, None, None, fake_execute, jobs)
            other = AgentSession(other_ws, self.workspace, None, None, None, None, fake_execute, jobs)

            job_task = asyncio.create_task(owner.run_tool("run_codex_task", {}))
            await asyncio.wait_for(started.wait(), 2.0)
            key = next(iter(jobs.active))
            jobs.detach(owner)

            await jobs.resume(other, [key])
            other_event = json.loads(other_ws.send.await_args.args[0])
            self.assertEqual("unknown", other_event["status"])
            self.assertIsNone(jobs.active[key].owner)

            # Network change: Device A reconnects to Host A on a new port and verifies host_id before resuming.
            self.published.clear()
            desktop_a.runtime = None
            task1.cancel()
            await asyncio.gather(task1, return_exceptions=True)

            port2, desktop_a2, task2 = await self._start_host(pairing_a, tls_a)
            try:
                desktop_a2.runtime.jobs = jobs
                async with websockets.connect(f"wss://127.0.0.1:{port2}", ssl=ssl_ctx) as ws2:
                    self.assertEqual(fp_a, peer_fingerprint(ws2))
                    await ws2.send(json.dumps({"type": "start", "device_id": DEV_A, "token": token_a}))
                    connected = await recv_until(ws2, lambda m: m.get("type") == "status" and m.get("state") == "connected")
                    self.assertEqual(host_id_a, connected["host_id"])
                    self.assertEqual(fp_a, connected["cert_fingerprint"])
                    await ws2.send(json.dumps({"type": "resume_session", "resume_tasks": [key]}))
                    resumed = await recv_until(ws2, lambda m: m.get("type") == "tool" and m.get("id") == key)
                    self.assertEqual("running", resumed["status"])
                    finish.set()
                    done = await recv_until(ws2, lambda m: m.get("type") == "tool" and m.get("status") == "done")
                    self.assertEqual(key, done["id"])
                    await asyncio.wait_for(job_task, 2.0)
            finally:
                finish.set()
                task2.cancel()
                await asyncio.gather(task2, return_exceptions=True)
        finally:
            if not task1.done():
                task1.cancel()
                await asyncio.gather(task1, return_exceptions=True)
            task_b.cancel()
            await asyncio.gather(task_b, return_exceptions=True)
