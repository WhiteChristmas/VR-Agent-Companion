"""Automated G1 release gate: 2 devices x 3 characters x 2 workspaces."""

from __future__ import annotations

import asyncio
from contextlib import closing, nullcontext
from datetime import datetime
import json
import os
from pathlib import Path
import socket
import sqlite3
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import websockets

from agent import AgentSession
from auto_behavior import AutoBehaviorSelector
from desktop_host import Desktop
from memory import Memory
from memory_migration import migrate_memory_db, rollback_memory_db
from pairing import MemoryPairingStore, PairingManager
from proactive import ProactivePolicy
from server import serve
from task_journal import TaskJournal
from tls_identity import MemoryTlsStore, build_pinned_client_ssl_context


DEV_A = "headset_A_11111111"
DEV_B = "headset_B_22222222"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def _recv_until(ws, predicate, limit: int = 16, timeout: float = 3.0):
    for _ in range(limit):
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
        if not isinstance(raw, str):
            continue
        msg = json.loads(raw)
        if predicate(msg):
            return msg
    raise AssertionError("Expected WebSocket message not received")


class ReleaseGateG1Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ws_alpha = self.root / "ws-alpha"
        self.ws_beta = self.root / "ws-beta"
        self.ws_alpha.mkdir()
        self.ws_beta.mkdir()
        self.db_path = self.root / "g1.sqlite3"
        self.enterContext(patch.dict(os.environ, {"NAIWA_MODE": "local", "NAIWA_TTS": "off"}))
        self.enterContext(patch("server.load_dotenv"))
        self.enterContext(patch("server.install_extensions"))
        self.enterContext(patch("server.discovery", return_value=nullcontext()))
        self.enterContext(patch("runtime.load_recognizer", return_value=None))
        self.published = []
        self.enterContext(patch("desktop_host.publish", side_effect=lambda **kw: self.published.append(kw)))

    async def _pair_client(self, url: str, desktop: Desktop, device_id: str, name: str) -> str:
        ssl_ctx = build_pinned_client_ssl_context()
        async with websockets.connect(url, ssl=ssl_ctx) as ws:
            await ws.send(json.dumps({"type": "pair_request", "device_id": device_id, "device_name": name}))
            await _recv_until(ws, lambda m: m.get("type") == "pair_status" and m.get("state") == "pending")
            req = next(
                ev for ev in reversed(self.published)
                if ev.get("type") == "pair_request" and ev.get("deviceId") == device_id
            )
            desktop.command({"type": "pair_decision", "id": req["id"], "allow": True})
            paired = await _recv_until(ws, lambda m: m.get("type") == "pair_status" and m.get("state") == "paired")
            return paired["token"]

    async def test_g1_tls_auth_and_selective_revocation_two_devices(self):
        desktop = Desktop("127.0.0.1")
        pairing = PairingManager(store=MemoryPairingStore(), timeout=5.0)
        tls_store = MemoryTlsStore()
        port = _free_port()
        server_task = asyncio.create_task(
            serve("127.0.0.1", port, self.ws_alpha, desktop=desktop, pairing=pairing, tls=True, tls_store=tls_store)
        )
        try:
            for _ in range(100):
                if any(ev.get("type") == "listening" and ev.get("fingerprint") for ev in self.published):
                    break
                await asyncio.sleep(0.02)

            url = f"wss://127.0.0.1:{port}"
            ssl_ctx = build_pinned_client_ssl_context()

            # Unpaired client cannot start a session or read data.
            async with websockets.connect(url, ssl=ssl_ctx) as rogue:
                await rogue.send(json.dumps({"type": "start", "device_id": "rogue_0000", "token": "bad"}))
                msg = await _recv_until(rogue, lambda m: m.get("type") == "pair_status")
                self.assertEqual(msg.get("state"), "revoked")

            token_a = await self._pair_client(url, desktop, DEV_A, "Headset A")
            token_b = await self._pair_client(url, desktop, DEV_B, "Headset B")

            async with (
                websockets.connect(url, ssl=ssl_ctx) as ws_a,
                websockets.connect(url, ssl=ssl_ctx) as ws_b,
            ):
                await ws_a.send(json.dumps({"type": "start", "device_id": DEV_A, "token": token_a}))
                await _recv_until(ws_a, lambda m: m.get("type") == "status" and m.get("state") == "connected")
                await ws_b.send(json.dumps({"type": "start", "device_id": DEV_B, "token": token_b}))
                await _recv_until(ws_b, lambda m: m.get("type") == "status" and m.get("state") == "connected")

                # Revoke Headset B only; A must remain connected and responsive.
                desktop.command({"type": "revoke_device", "deviceId": DEV_B})
                revoked = await _recv_until(ws_b, lambda m: m.get("type") == "pair_status" and m.get("state") == "revoked")
                self.assertEqual(revoked["state"], "revoked")

                await ws_a.send(json.dumps({"type": "text", "text": "你好"}))
                reply_a = await _recv_until(ws_a, lambda m: m.get("type") == "transcript" and m.get("role") == "agent")
                self.assertTrue(reply_a["text"])

            # Revoked device B cannot reconnect with its old token.
            async with websockets.connect(url, ssl=ssl_ctx) as ws_b_retry:
                await ws_b_retry.send(json.dumps({"type": "start", "device_id": DEV_B, "token": token_b}))
                denied = await _recv_until(ws_b_retry, lambda m: m.get("type") == "pair_status")
                self.assertNotEqual(denied.get("state"), "connected")
        finally:
            server_task.cancel()
            await asyncio.gather(server_task, return_exceptions=True)

    async def test_g1_three_axis_isolation_share_revoke_and_forgetting(self):
        mem_alpha = Memory(self.db_path, self.ws_alpha)
        mem_beta = Memory(self.db_path, self.ws_beta)

        mem_alpha.add_fact("龙娘排查了 WSS 超时", device_id=DEV_A, character_id="dragon", source="voice")
        mem_alpha.add_fact("奶蛙偏好简短回答", device_id=DEV_A, character_id="naiwa", source="desktop")

        # 3-axis isolation: workspace x device x character.
        self.assertEqual(["龙娘排查了 WSS 超时"], mem_alpha.facts(device_id=DEV_A, character_id="dragon"))
        self.assertEqual([], mem_alpha.facts(device_id=DEV_A, character_id="whale"))
        self.assertEqual([], mem_alpha.facts(device_id=DEV_B, character_id="dragon"))
        self.assertEqual([], mem_beta.facts(device_id=DEV_A, character_id="dragon"))
        self.assertEqual(["奶蛙偏好简短回答"], mem_alpha.facts(device_id=DEV_A, character_id="naiwa"))

        # Sanitized share preview blocks secrets, base64 photos, and CLI JSONL.
        for bad in (
            "api_key=sk-1234567890abcdefghijklmnop",
            "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD",
            '{"type":"item.completed","item":{"type":"command_execution"}}',
        ):
            preview = mem_alpha.preview_share("dragon", "whale", bad)
            self.assertFalse(preview["ok"], bad)

        # Approved share dragon -> whale is visible in next whale turn, then immediately excluded after revoke.
        ok_preview = mem_alpha.preview_share("dragon", "whale", "已完成配对超时排查并补测试")
        self.assertTrue(ok_preview["ok"])
        share = mem_alpha.confirm_share("dragon", "whale", ok_preview["summary"], device_id=DEV_A)
        self.assertTrue(any("已完成配对超时排查并补测试" in f for f in mem_alpha.model_facts(device_id=DEV_A, character_id="whale")))
        self.assertEqual([], mem_alpha.model_facts(device_id=DEV_B, character_id="whale"))

        mem_alpha.revoke_share(share["id"], device_id=DEV_A)
        self.assertFalse(any("已完成配对超时排查并补测试" in f for f in mem_alpha.model_facts(device_id=DEV_A, character_id="whale")))

        # Pausing & forgetting prevent retrieval.
        mem_alpha.set_sharing(False, device_id=DEV_A, character_id="naiwa")
        self.assertEqual([], mem_alpha.model_facts(device_id=DEV_A, character_id="naiwa"))
        mem_alpha.set_sharing(True, device_id=DEV_A, character_id="naiwa")
        self.assertTrue(mem_alpha.delete_fact("奶蛙偏好简短回答", device_id=DEV_A, character_id="naiwa"))
        self.assertEqual([], mem_alpha.model_facts(device_id=DEV_A, character_id="naiwa"))

    def test_g1_restart_reconciliation_no_replay_and_fresh_approval(self):
        j1 = TaskJournal(self.db_path, self.ws_alpha, boot_session="boot-1", pid_alive=lambda _pid: False)
        j1.record_confirmed(
            "task-g1-1",
            "run_codex_task",
            "执行 pytest",
            device_id=DEV_A,
            character_id="dragon",
            status="running",
            last_evidence="stdout: collected 12 items",
            process_pid=999999,
        )
        j1.record_confirmed(
            "task-g1-done",
            "run_codex_task",
            "检查 git status",
            device_id=DEV_A,
            character_id="whale",
            status="done",
            last_evidence="clean",
        )

        # Simulated restart with new boot session and no automatic re-run.
        j2 = TaskJournal(self.db_path, self.ws_alpha, boot_session="boot-2", pid_alive=lambda _pid: False)
        rec = j2.get("task-g1-1", device_id=DEV_A)
        done = j2.get("task-g1-done", device_id=DEV_A)
        self.assertEqual(rec["status"], "unverifiable")
        self.assertEqual(rec["lastEvidence"], "stdout: collected 12 items")
        self.assertTrue(rec["requiresApproval"])
        self.assertEqual(done["status"], "done")
        # Isolated from Device B and ws-beta.
        self.assertIsNone(j2.get("task-g1-1", device_id=DEV_B))
        self.assertIsNone(TaskJournal(self.db_path, self.ws_beta, boot_session="boot-2").get("task-g1-1"))

    def test_g1_anonymous_migration_and_rollback(self):
        legacy_db = self.root / "legacy_g1.sqlite3"
        backup_db = self.root / "legacy_g1.bak"
        scope = str(self.ws_alpha.resolve())
        with closing(sqlite3.connect(legacy_db)) as db, db:
            db.execute("CREATE TABLE facts(id INTEGER PRIMARY KEY, scope TEXT NOT NULL, fact TEXT NOT NULL, UNIQUE(scope, fact))")
            db.execute("CREATE TABLE preferences(scope TEXT PRIMARY KEY, share_facts INTEGER NOT NULL DEFAULT 1, reminder TEXT)")
            db.execute("INSERT INTO facts(scope, fact) VALUES(?, ?)", (scope, "偏好中文"))
            db.execute("INSERT INTO preferences(scope, share_facts, reminder) VALUES(?, ?, ?)", (scope, 1, "复查日志"))

        rep = migrate_memory_db(legacy_db, backup_path=backup_db, default_device=DEV_A, default_character="naiwa")
        self.assertEqual(rep.before_facts, rep.after_facts)
        self.assertEqual(rep.before_prefs, rep.after_prefs)

        mem = Memory(legacy_db, self.ws_alpha)
        self.assertEqual(["偏好中文"], mem.facts(device_id=DEV_A, character_id="naiwa"))
        self.assertEqual([], mem.facts(device_id=DEV_A, character_id="dragon"))
        self.assertEqual([], mem.facts(device_id=DEV_B, character_id="naiwa"))

        rollback_memory_db(legacy_db, backup_db)
        with closing(sqlite3.connect(legacy_db)) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            rows = db.execute("SELECT fact FROM facts").fetchall()
        self.assertNotIn("facts_v2", tables)
        self.assertEqual([("偏好中文",)], rows)

    def test_g1_zero_unauthorized_proactive_and_static_dragon_guard(self):
        policy = ProactivePolicy(self.db_path, self.ws_alpha)
        noon = datetime(2026, 12, 26, 12, 0)
        night = datetime(2026, 12, 26, 23, 30)

        # Default disabled: zero proactive speech.
        self.assertFalse(policy.can_deliver("g1-off", device_id=DEV_A, now=noon).allowed)
        self.assertFalse(policy.can_deliver("g1-off", device_id=DEV_B, now=noon).allowed)

        policy.update_config(enabled=True, quiet_start="22:00", quiet_end="08:00", daily_limit=2, min_interval_sec=60)
        self.assertFalse(policy.can_deliver("g1-quiet", device_id=DEV_A, now=night).allowed)
        self.assertFalse(policy.can_deliver("g1-focus", device_id=DEV_A, now=noon, state={"focus": True}).allowed)
        self.assertTrue(policy.can_deliver("g1-once", device_id=DEV_A, now=noon).allowed)
        self.assertFalse(policy.can_deliver("g1-once", device_id=DEV_B, now=noon).allowed)

        # Static dragon never triggers gestures across characters.
        dragon = AutoBehaviorSelector("dragon")
        self.assertIsNone(dragon.select(tone="cheer", activity="speaking", preferred="wave").gesture)
        self.assertIsNone(dragon.on_interrupt().gesture)
        self.assertEqual(dragon.on_interrupt().mood, "listening")

        # Animated characters avoid repeating back-to-back gestures.
        for role in ("naiwa", "whale"):
            sel = AutoBehaviorSelector(role)
            g1 = sel.select(tone="warm", preferred="hug").gesture
            g2 = sel.select(tone="warm", preferred="hug").gesture
            self.assertIsNotNone(g1)
            self.assertNotEqual(g1, g2)


if __name__ == "__main__":
    unittest.main()
