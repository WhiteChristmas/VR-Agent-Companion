"""Tests for T1 cross-day task journal, restart reconciliation, and re-approval (item 03)."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import sqlite3
from contextlib import closing
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from agent import AgentSession
from desktop_host import Desktop
from server import guarded_executor
from task_journal import TaskJournal, sanitize_journal_summary
from workspace_tools import run_streaming_subprocess


class TaskJournalTests(unittest.IsolatedAsyncioTestCase):
    def test_reused_pid_is_not_proof_of_a_running_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "pid.sqlite3"
            j = TaskJournal(path, root)
            j.record_requested("id", "run_dev_command")
            j.record_approved("id")
            with patch("task_journal._process_identity", return_value=100):
                j.record_started("id", "run_dev_command", process_pid=4242)
                self.assertEqual("running", TaskJournal(path, root).get("id")["status"])
            with patch("task_journal._process_identity", return_value=101):
                self.assertEqual("unverifiable", TaskJournal(path, root).get("id")["status"])

    def test_legacy_database_allows_new_requests_without_fabricating_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "legacy.sqlite3"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("""CREATE TABLE task_journal(
                    task_id TEXT PRIMARY KEY, scope TEXT NOT NULL, device_id TEXT, character_id TEXT,
                    tool_name TEXT, summary TEXT, last_evidence TEXT, status TEXT,
                    approved_at TEXT, started_at TEXT NOT NULL, updated_at TEXT,
                    process_pid INTEGER, boot_session TEXT)""")
                db.execute("""INSERT INTO task_journal VALUES
                    ('old', ?, 'dev', 'whale', 'tool', 'done', '', 'done', 'a', 's', 'u', NULL, 'old')""",
                    (str(root.resolve()),))
            journal = TaskJournal(path, root)
            journal.record_requested("new", "run_dev_command")
            journal.record_outcome("new", "run_dev_command", "denied", "denied")
            reopened = TaskJournal(path, root)
            self.assertEqual("s", reopened.get("old")["startedAt"])
            self.assertIsNone(reopened.get("new")["startedAt"])
            self.assertIsNone(reopened.get("new")["approvedAt"])

    async def test_codex_rejection_stays_terminal_in_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = SimpleNamespace(send=AsyncMock(), device_id="dev", close_code=None)
            desktop = SimpleNamespace(approve=AsyncMock(return_value="denied"))
            execute = AsyncMock()
            journal = TaskJournal(root / "test.db", root)
            session = AgentSession(ws, root, None, None, None, None,
                                   guarded_executor(ws, desktop, execute), journal=journal)
            await session.run_tool("run_codex_task", {})
            await asyncio.sleep(0)
            row = journal.list_recent()[0]
            self.assertEqual("error", session.jobs.finished[row["id"]].status)
            self.assertEqual("denied", row["status"])
            execute.assert_not_awaited()

    def test_restart_distinguishes_done_running_and_unverifiable_without_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "journal.sqlite3"
            j1 = TaskJournal(db, root, boot_session="boot-1", pid_alive=lambda _pid: True)
            j1.record_confirmed("task_done", "run_codex_task", "完成修复", device_id="dev_a",
                                status="done", last_evidence="exit=0 ok")
            j1.record_confirmed("task_alive", "run_codex_task", "后台构建中", device_id="dev_a",
                                status="running", last_evidence="compiling...", process_pid=4242)
            j1.record_confirmed("task_lost", "run_codex_task", "测试执行中", device_id="dev_a",
                                status="running", last_evidence="running test 3/10", process_pid=9999)
            j1.record_confirmed("task_wait", "run_dev_command", "等待确认", device_id="dev_a",
                                status="awaiting_approval", last_evidence="awaiting")

            # Simulate restart with new boot session: only PID 4242 is verifiably alive.
            j2 = TaskJournal(db, root, boot_session="boot-2", pid_alive=lambda pid: pid == 4242)
            done = j2.get("task_done", device_id="dev_a")
            alive = j2.get("task_alive", device_id="dev_a")
            lost = j2.get("task_lost", device_id="dev_a")
            wait = j2.get("task_wait", device_id="dev_a")

            self.assertEqual("done", done["status"])
            self.assertEqual("exit=0 ok", done["lastEvidence"])
            self.assertEqual("running", alive["status"])
            self.assertEqual("unverifiable", lost["status"])
            self.assertEqual("running test 3/10", lost["lastEvidence"])
            self.assertIn("未自动复跑", lost["summary"])
            self.assertEqual("unverifiable", wait["status"])
            self.assertIsNone(wait["approvedAt"])
            self.assertIsNone(wait["startedAt"])

            # Cross-device isolation.
            self.assertIsNone(j2.get("task_lost", device_id="dev_b"))

            cont = j2.prepare_continuation("task_lost", device_id="dev_a")
            self.assertTrue(cont["requiresApproval"])

    async def test_denied_tool_records_no_approval_or_start_time_and_never_executes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "journal.sqlite3"
            journal = TaskJournal(db, root, boot_session="boot-1")
            closed = asyncio.Event()
            ws = AsyncMock(peer="192.0.2.1", close_code=None,
                           remote_address=("192.0.2.1", 123), wait_closed=closed.wait, device_id="dev_a")
            ui = Desktop("127.0.0.1")
            execute = AsyncMock(return_value={"directory": ".", "entries": ["secret.txt"]})
            with patch("desktop_host.publish"):
                guarded = guarded_executor(ws, ui, execute)
                session = AgentSession(ws, root, None, None, None, None, guarded, journal=journal)
                task = asyncio.create_task(session._tool("list_workspace_files", {}))
                await asyncio.sleep(0)
                req_id = next(iter(ui.approvals))
                ui.command({"type": "approval_decision", "id": req_id, "allow": False})
                result = await task

            self.assertTrue(result["denied"])
            execute.assert_not_awaited()
            rec = journal.list_recent(device_id="dev_a")[0]
            self.assertEqual("denied", rec["status"])
            self.assertIsNotNone(rec["requestedAt"])
            self.assertIsNone(rec["approvedAt"])
            self.assertIsNone(rec["startedAt"])
            self.assertNotIn("secret.txt", rec["summary"])

    async def test_timeout_disconnect_and_pre_approval_cancel_leave_approved_and_started_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "journal.sqlite3"
            journal = TaskJournal(db, root, boot_session="boot-1")
            execute = AsyncMock(return_value={"stdout": "should-not-run"})

            # Pre-approval timeout.
            closed1 = asyncio.Event()
            ws1 = AsyncMock(peer="192.0.2.1", close_code=None,
                            remote_address=("192.0.2.1", 123), wait_closed=closed1.wait, device_id="dev_a")
            ui1 = Desktop("127.0.0.1")
            orig_approve = ui1.approve
            ui1.approve = lambda *a, **kw: orig_approve(*a, timeout=0, **kw)
            with patch("desktop_host.publish"):
                s1 = AgentSession(ws1, root, None, None, None, None, guarded_executor(ws1, ui1, execute), journal=journal)
                res_timeout = await s1._tool("run_dev_command", {"command": "whoami"})
            self.assertTrue(res_timeout["denied"])
            r_timeout = journal.list_recent(device_id="dev_a")[0]
            self.assertEqual("expired", r_timeout["status"])
            self.assertIsNone(r_timeout["approvedAt"])
            self.assertIsNone(r_timeout["startedAt"])

            # Pre-approval cancellation.
            closed2 = asyncio.Event()
            ws2 = AsyncMock(peer="192.0.2.1", close_code=None,
                            remote_address=("192.0.2.1", 123), wait_closed=closed2.wait, device_id="dev_a")
            ui2 = Desktop("127.0.0.1")
            with patch("desktop_host.publish"):
                s2 = AgentSession(ws2, root, None, None, None, None, guarded_executor(ws2, ui2, execute), journal=journal)
                t_cancel = asyncio.create_task(s2._tool("run_dev_command", {"command": "hostname"}))
                await asyncio.sleep(0)
                t_cancel.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await t_cancel
            cancelled = [r for r in journal.list_recent(device_id="dev_a") if r["status"] == "cancelled"]
            self.assertTrue(cancelled)
            self.assertIsNone(cancelled[0]["approvedAt"])
            self.assertIsNone(cancelled[0]["startedAt"])

            # Disconnect before approval.
            closed3 = asyncio.Event()
            ws3 = AsyncMock(peer="192.0.2.1", close_code=None,
                            remote_address=("192.0.2.1", 123), wait_closed=closed3.wait, device_id="dev_a")
            ui3 = Desktop("127.0.0.1")
            with patch("desktop_host.publish"):
                s3 = AgentSession(ws3, root, None, None, None, None, guarded_executor(ws3, ui3, execute), journal=journal)
                t_disc = asyncio.create_task(s3._tool("run_dev_command", {"command": "ver"}))
                await asyncio.sleep(0)
                closed3.set()
                res_disc = await t_disc
            self.assertTrue(res_disc["denied"])
            self.assertEqual(0, execute.await_count)

    async def test_approved_run_records_timestamps_pid_sanitized_summary_and_continuation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "journal.sqlite3"
            journal = TaskJournal(db, root, boot_session="boot-1")
            closed = asyncio.Event()
            ws = AsyncMock(peer="192.0.2.1", close_code=None,
                           remote_address=("192.0.2.1", 123), wait_closed=closed.wait, device_id="dev_a")
            ui = Desktop("127.0.0.1")
            observed_pids = []

            async def real_pid_exec(name, args, workspace, on_progress=None, on_pid=None):
                return await run_streaming_subprocess(
                    [sys.executable, "-c", "print('PRIVATE_FIRST_LINE\\nsecret-body')"],
                    workspace,
                    10,
                    "py",
                    on_progress=on_progress,
                    on_pid=lambda pid: (observed_pids.append(pid), on_pid(pid) if on_pid else None),
                )

            with patch("desktop_host.publish"):
                guarded = guarded_executor(ws, ui, real_pid_exec)
                session = AgentSession(ws, root, None, None, None, None, guarded, journal=journal)
                task = asyncio.create_task(session._tool("run_dev_command", {"command": "py"}))
                await asyncio.sleep(0)
                req_id = next(iter(ui.approvals))
                ui.command({"type": "approval_decision", "id": req_id, "allow": True})
                await task

            rec = journal.list_recent(device_id="dev_a")[0]
            self.assertEqual("done", rec["status"])
            self.assertIsNotNone(rec["requestedAt"])
            self.assertIsNotNone(rec["approvedAt"])
            self.assertIsNotNone(rec["startedAt"])
            self.assertTrue(observed_pids and observed_pids[0] > 0)
            self.assertEqual(observed_pids[0], rec["processPid"])
            self.assertNotIn("secret-body", rec["summary"])
            self.assertNotIn("PRIVATE_FIRST_LINE", str(rec))

            # File-body sanitization helper.
            sanitized = sanitize_journal_summary("read_workspace_file", '{"content": "TOP_SECRET_TOKEN"}')
            self.assertNotIn("TOP_SECRET_TOKEN", sanitized)

            # Desktop continue_task prepares continuation without auto-executing.
            published = []
            ui.runtime = SimpleNamespace(journal=journal)
            ui.pairing = SimpleNamespace(list_devices=lambda: [{"deviceId": "dev_a"}])
            with patch("desktop_host.publish", side_effect=lambda **kw: published.append(kw)):
                ui.command({"type": "continue_task", "taskId": rec["id"], "deviceId": "dev_a"})
            cont_ev = next(ev for ev in published if ev.get("type") == "task_continuation_prepared")
            self.assertTrue(cont_ev["task"]["requiresApproval"])
            ui.pairing = SimpleNamespace(list_devices=lambda: [])
            with patch("desktop_host.publish") as event:
                ui.command({"type": "continue_task", "taskId": rec["id"], "deviceId": "dev_a"})
                self.assertEqual("warning", event.call_args.kwargs["type"])

    async def test_continuation_requires_fresh_approval_and_blocks_if_denied(self):
        closed = asyncio.Event()
        ws = SimpleNamespace(peer="192.0.2.1", close_code=None,
                             remote_address=("192.0.2.1", 123), wait_closed=closed.wait)
        ui = Desktop("127.0.0.1")
        execute = AsyncMock(return_value={"stdout": "continued"})
        with patch("desktop_host.publish"):
            guarded = guarded_executor(ws, ui, execute)
            task = asyncio.create_task(guarded("run_codex_task", {"prompt": "continue task"}, Path.cwd()))
            await asyncio.sleep(0)
            req_id = next(iter(ui.approvals))
            ui.command({"type": "approval_decision", "id": req_id, "allow": False})
            result = await task
        self.assertTrue(result["denied"])
        execute.assert_not_awaited()
