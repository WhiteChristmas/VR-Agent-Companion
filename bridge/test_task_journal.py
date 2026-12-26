"""Tests for T1 cross-day task journal, restart reconciliation, and re-approval."""

from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from desktop_host import Desktop
from server import guarded_executor
from task_journal import TaskJournal


class TaskJournalTests(unittest.IsolatedAsyncioTestCase):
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

            # Cross-device isolation.
            self.assertIsNone(j2.get("task_lost", device_id="dev_b"))

            cont = j2.prepare_continuation("task_lost", device_id="dev_a")
            self.assertTrue(cont["requiresApproval"])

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
