"""Cross-day persistent task journal with restart reconciliation (T1)."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
from typing import Callable
from uuid import uuid4


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _default_pid_alive(pid: int) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class TaskJournal:
    """Persists confirmed task summaries, timestamps, status, and last evidence.

    Never auto-reruns unfinished tasks after a restart; marks unverifiable work
    explicitly and requires fresh approval before continuation.
    """

    def __init__(
        self,
        db_path: Path,
        workspace: Path,
        *,
        boot_session: str | None = None,
        pid_alive: Callable[[int], bool] | None = None,
    ) -> None:
        self.path = Path(db_path)
        self.scope = str(Path(workspace).resolve())
        self.boot_session = boot_session or uuid4().hex
        self.pid_alive = pid_alive if pid_alive is not None else _default_pid_alive
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS task_journal(
                task_id TEXT PRIMARY KEY,
                scope TEXT NOT NULL,
                device_id TEXT NOT NULL DEFAULT '',
                character_id TEXT NOT NULL DEFAULT 'naiwa',
                tool_name TEXT NOT NULL,
                summary TEXT NOT NULL,
                last_evidence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                approved_at TEXT,
                started_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                process_pid INTEGER,
                boot_session TEXT NOT NULL
            )""")
        self.reconcile_on_startup()

    def reconcile_on_startup(self) -> int:
        """Classify leftover in-flight tasks from previous boots without re-running them."""
        now = _utc_now()
        changed = 0
        with closing(sqlite3.connect(self.path)) as db, db:
            rows = db.execute(
                """SELECT task_id, status, summary, process_pid
                   FROM task_journal
                   WHERE scope=? AND boot_session!=? AND status IN ('running', 'awaiting_approval')""",
                (self.scope, self.boot_session),
            ).fetchall()
            for task_id, status, summary, pid in rows:
                if status == "running" and isinstance(pid, int) and pid > 0 and self.pid_alive(pid):
                    continue
                note = "服务已重启，无法核实任务结果，未自动复跑。"
                next_summary = summary if note in summary else f"{summary[:480]} · {note}".strip(" ·")
                db.execute(
                    """UPDATE task_journal
                       SET status='unverifiable', summary=?, updated_at=?
                       WHERE task_id=?""",
                    (next_summary[:600], now, task_id),
                )
                changed += 1
        return changed

    def record_confirmed(
        self,
        task_id: str,
        tool_name: str,
        summary: str,
        *,
        device_id: str = "",
        character_id: str = "naiwa",
        status: str = "running",
        last_evidence: str = "",
        process_pid: int | None = None,
    ) -> None:
        now = _utc_now()
        approved_at = now if status != "awaiting_approval" else None
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """INSERT INTO task_journal(
                       task_id, scope, device_id, character_id, tool_name, summary,
                       last_evidence, status, approved_at, started_at, updated_at, process_pid, boot_session
                   ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(task_id) DO UPDATE SET
                       summary=excluded.summary,
                       last_evidence=CASE WHEN excluded.last_evidence != '' THEN excluded.last_evidence ELSE task_journal.last_evidence END,
                       status=excluded.status,
                       approved_at=COALESCE(task_journal.approved_at, excluded.approved_at),
                       updated_at=excluded.updated_at,
                       process_pid=COALESCE(excluded.process_pid, task_journal.process_pid),
                       boot_session=excluded.boot_session""",
                (
                    task_id,
                    self.scope,
                    device_id,
                    character_id,
                    tool_name,
                    summary[:600],
                    last_evidence[:600],
                    status,
                    approved_at,
                    now,
                    now,
                    process_pid,
                    self.boot_session,
                ),
            )

    def update(
        self,
        task_id: str,
        status: str,
        summary: str,
        *,
        last_evidence: str | None = None,
        process_pid: int | None = None,
    ) -> None:
        now = _utc_now()
        with closing(sqlite3.connect(self.path)) as db, db:
            if last_evidence is not None:
                db.execute(
                    """UPDATE task_journal
                       SET status=?, summary=?, last_evidence=?, updated_at=?,
                           process_pid=COALESCE(?, process_pid), boot_session=?
                       WHERE task_id=?""",
                    (status, summary[:600], last_evidence[:600], now, process_pid, self.boot_session, task_id),
                )
            else:
                db.execute(
                    """UPDATE task_journal
                       SET status=?, summary=?, updated_at=?,
                           process_pid=COALESCE(?, process_pid), boot_session=?
                       WHERE task_id=?""",
                    (status, summary[:600], now, process_pid, self.boot_session, task_id),
                )

    @staticmethod
    def _row_to_dict(row) -> dict:
        return {
            "id": row[0],
            "deviceId": row[1],
            "characterId": row[2],
            "name": row[3],
            "summary": row[4],
            "lastEvidence": row[5],
            "status": row[6],
            "approvedAt": row[7],
            "startedAt": row[8],
            "updatedAt": row[9],
            "processPid": row[10],
            "requiresApproval": row[6] in ("unverifiable", "error", "cancelled"),
        }

    def get(self, task_id: str, *, device_id: str | None = None) -> dict | None:
        with closing(sqlite3.connect(self.path)) as db:
            if device_id is None:
                row = db.execute(
                    """SELECT task_id, device_id, character_id, tool_name, summary, last_evidence,
                              status, approved_at, started_at, updated_at, process_pid
                       FROM task_journal WHERE scope=? AND task_id=?""",
                    (self.scope, task_id),
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT task_id, device_id, character_id, tool_name, summary, last_evidence,
                              status, approved_at, started_at, updated_at, process_pid
                       FROM task_journal WHERE scope=? AND task_id=? AND device_id=?""",
                    (self.scope, task_id, device_id),
                ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_recent(self, *, device_id: str | None = None, limit: int = 30) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            if device_id is None:
                rows = db.execute(
                    """SELECT task_id, device_id, character_id, tool_name, summary, last_evidence,
                              status, approved_at, started_at, updated_at, process_pid
                       FROM task_journal WHERE scope=? ORDER BY updated_at DESC LIMIT ?""",
                    (self.scope, int(limit)),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT task_id, device_id, character_id, tool_name, summary, last_evidence,
                              status, approved_at, started_at, updated_at, process_pid
                       FROM task_journal WHERE scope=? AND device_id=? ORDER BY updated_at DESC LIMIT ?""",
                    (self.scope, device_id, int(limit)),
                ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def prepare_continuation(self, task_id: str, *, device_id: str = "") -> dict | None:
        record = self.get(task_id, device_id=device_id)
        if record is None:
            return None
        return {**record, "requiresApproval": True}
