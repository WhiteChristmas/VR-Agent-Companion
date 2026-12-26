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


def _process_identity(pid: int) -> int | None:
    """Read the creation timestamp of a live Windows process without sending signals."""
    if os.name != "nt" or not isinstance(pid, int) or not 0 < pid <= 0xffffffff:
        return None
    import ctypes
    from ctypes import wintypes as win

    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.argtypes = (win.DWORD, win.BOOL, win.DWORD)
    kernel.OpenProcess.restype = win.HANDLE
    kernel.GetProcessTimes.argtypes = (win.HANDLE,) + (ctypes.POINTER(win.FILETIME),) * 4
    kernel.WaitForSingleObject.argtypes = (win.HANDLE, win.DWORD)
    kernel.CloseHandle.argtypes = (win.HANDLE,)
    # PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE
    handle = kernel.OpenProcess(0x101000, False, pid)
    if not handle:
        return None
    try:
        times = [win.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, *map(ctypes.byref, times)):
            return None
        if kernel.WaitForSingleObject(handle, 0) != 258:  # WAIT_TIMEOUT means still active.
            return None
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        kernel.CloseHandle(handle)


def sanitize_journal_summary(tool_name: str, text: str) -> str:
    """Keep concise metadata only; never persist file bodies or raw command dumps."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    prefix = ""
    if raw.startswith("[") and "] " in raw[:24]:
        head, raw = raw.split("] ", 1)
        prefix = head + "] "
    if tool_name == "read_workspace_file" and ("\"content\"" in raw or "\n" in raw or len(raw) > 120):
        return (prefix + "已读取工作区文件（内容未持久化）")[:240]
    if tool_name == "list_workspace_files" and ("\"entries\"" in raw or "\n" in raw or len(raw) > 120):
        return (prefix + "已列出工作区目录（明细未持久化）")[:240]
    first_line = raw.splitlines()[0].strip()
    if len(raw.splitlines()) > 1:
        return (prefix + first_line[:180] + "（输出明细未持久化）")[:240]
    return (prefix + first_line)[:240]


class TaskJournal:
    """Persists task request/approval/start/outcome metadata with restart reconciliation.

    Never sets `approved_at` or `started_at` on denied, expired, or pre-approval
    cancelled tasks, and never auto-reruns unfinished tasks after a restart.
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
        self.pid_alive = pid_alive
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            # SQLite cannot relax NOT NULL in place. Preserve the old rows and
            # change the schema atomically, even if copying the history fails.
            db.execute("BEGIN IMMEDIATE")
            columns = {r[1]: r[3] for r in db.execute("PRAGMA table_info(task_journal)")}
            if columns.get("started_at"):
                db.execute("ALTER TABLE task_journal RENAME TO task_journal_legacy")
            db.execute("""CREATE TABLE IF NOT EXISTS task_journal(
                task_id TEXT PRIMARY KEY,
                scope TEXT NOT NULL,
                device_id TEXT NOT NULL DEFAULT '',
                character_id TEXT NOT NULL DEFAULT 'naiwa',
                tool_name TEXT NOT NULL,
                summary TEXT NOT NULL,
                last_evidence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                requested_at TEXT,
                approved_at TEXT,
                started_at TEXT,
                updated_at TEXT NOT NULL,
                process_pid INTEGER,
                process_created INTEGER,
                boot_session TEXT NOT NULL
            )""")
            if columns.get("started_at"):
                names = ", ".join('"' + col.replace('"', '""') + '"' for col in columns)
                db.execute(f"INSERT INTO task_journal ({names}) SELECT {names} FROM task_journal_legacy")
                db.execute("DROP TABLE task_journal_legacy")
            elif columns and "requested_at" not in columns:
                db.execute("ALTER TABLE task_journal ADD COLUMN requested_at TEXT")
            if columns and not columns.get("started_at") and "process_created" not in columns:
                db.execute("ALTER TABLE task_journal ADD COLUMN process_created INTEGER")
        self.reconcile_on_startup()

    def reconcile_on_startup(self) -> int:
        """Classify leftover in-flight tasks from previous boots without re-running them."""
        now = _utc_now()
        changed = 0
        with closing(sqlite3.connect(self.path)) as db, db:
            rows = db.execute(
                """SELECT task_id, status, summary, process_pid, process_created
                   FROM task_journal
                   WHERE scope=? AND boot_session!=? AND status IN ('running', 'awaiting_approval', 'approved')""",
                (self.scope, self.boot_session),
            ).fetchall()
            for task_id, status, summary, pid, created in rows:
                if status == "running" and isinstance(pid, int) and pid > 0:
                    if self.pid_alive is not None:
                        if self.pid_alive(pid):
                            continue
                    elif created is not None and _process_identity(pid) == created:
                        continue
                note = "服务已重启，无法核实任务结果，未自动复跑。"
                next_summary = summary if note in summary else f"{summary[:180]} · {note}".strip(" ·")
                db.execute(
                    """UPDATE task_journal
                       SET status='unverifiable', summary=?, updated_at=?
                       WHERE task_id=?""",
                    (next_summary[:240], now, task_id),
                )
                changed += 1
        return changed

    def record_requested(
        self,
        task_id: str,
        tool_name: str,
        summary: str = "等待电脑确认",
        *,
        device_id: str = "",
        character_id: str = "naiwa",
    ) -> None:
        now = _utc_now()
        clean = sanitize_journal_summary(tool_name, summary)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """INSERT INTO task_journal(
                       task_id, scope, device_id, character_id, tool_name, summary,
                       last_evidence, status, requested_at, approved_at, started_at, updated_at,
                       process_pid, boot_session
                   ) VALUES(?, ?, ?, ?, ?, ?, '', 'awaiting_approval', ?, NULL, NULL, ?, NULL, ?)
                   ON CONFLICT(task_id) DO UPDATE SET
                       summary=excluded.summary,
                       status=CASE
                           WHEN task_journal.approved_at IS NULL THEN 'awaiting_approval'
                           ELSE task_journal.status
                       END,
                       requested_at=COALESCE(task_journal.requested_at, excluded.requested_at),
                       updated_at=excluded.updated_at,
                       boot_session=excluded.boot_session""",
                (task_id, self.scope, device_id, character_id, tool_name, clean, now, now, self.boot_session),
            )

    def record_approved(self, task_id: str, summary: str = "已获电脑确认") -> None:
        now = _utc_now()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """UPDATE task_journal
                   SET approved_at=COALESCE(approved_at, ?),
                       summary=?,
                       status=CASE WHEN status='awaiting_approval' THEN 'approved' ELSE status END,
                       updated_at=?,
                       boot_session=?
                   WHERE task_id=? AND scope=?""",
                (now, summary[:240], now, self.boot_session, task_id, self.scope),
            )

    def record_started(
        self,
        task_id: str,
        tool_name: str,
        summary: str = "正在执行",
        *,
        process_pid: int | None = None,
    ) -> None:
        now = _utc_now()
        clean = sanitize_journal_summary(tool_name, summary)
        pid_val = int(process_pid) if isinstance(process_pid, int) and process_pid > 0 else None
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """UPDATE task_journal
                   SET started_at=COALESCE(started_at, ?),
                       process_created=CASE WHEN process_pid IS NULL THEN ? ELSE process_created END,
                       process_pid=COALESCE(?, process_pid),
                       summary=CASE WHEN ? != '' THEN ? ELSE summary END,
                       status='running',
                       updated_at=?,
                       boot_session=?
                   WHERE task_id=? AND scope=?""",
                (now, _process_identity(pid_val) if pid_val else None, pid_val, clean, clean, now, self.boot_session, task_id, self.scope),
            )

    def record_outcome(
        self,
        task_id: str,
        tool_name: str,
        status: str,
        summary: str,
        *,
        last_evidence: str = "",
        process_pid: int | None = None,
    ) -> None:
        now = _utc_now()
        clean_summary = sanitize_journal_summary(tool_name, summary)
        clean_evidence = sanitize_journal_summary(tool_name, last_evidence)
        pid_val = int(process_pid) if isinstance(process_pid, int) and process_pid > 0 else None
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """UPDATE task_journal
                   SET status=?,
                       summary=?,
                       last_evidence=CASE WHEN ? != '' THEN ? ELSE last_evidence END,
                       process_pid=COALESCE(?, process_pid),
                       updated_at=?,
                       boot_session=?
                   WHERE task_id=? AND scope=?""",
                (status, clean_summary, clean_evidence, clean_evidence, pid_val, now, self.boot_session, task_id, self.scope),
            )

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
        """Backwards-compatible upsert helper preserving truthful approval/start timestamps."""
        now = _utc_now()
        clean_summary = sanitize_journal_summary(tool_name, summary)
        clean_evidence = sanitize_journal_summary(tool_name, last_evidence)
        pre_execution = status in ("awaiting_approval", "denied", "expired")
        approved_at = None if pre_execution else now
        started_at = None if pre_execution else now
        pid_val = int(process_pid) if isinstance(process_pid, int) and process_pid > 0 else None
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """INSERT INTO task_journal(
                       task_id, scope, device_id, character_id, tool_name, summary,
                       last_evidence, status, requested_at, approved_at, started_at, updated_at,
                       process_pid, boot_session
                   ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(task_id) DO UPDATE SET
                       summary=excluded.summary,
                       last_evidence=CASE WHEN excluded.last_evidence != '' THEN excluded.last_evidence ELSE task_journal.last_evidence END,
                       status=excluded.status,
                       requested_at=COALESCE(task_journal.requested_at, excluded.requested_at),
                       approved_at=COALESCE(task_journal.approved_at, excluded.approved_at),
                       started_at=COALESCE(task_journal.started_at, excluded.started_at),
                       updated_at=excluded.updated_at,
                       process_pid=COALESCE(excluded.process_pid, task_journal.process_pid),
                       boot_session=excluded.boot_session""",
                (
                    task_id,
                    self.scope,
                    device_id,
                    character_id,
                    tool_name,
                    clean_summary,
                    clean_evidence,
                    status,
                    now,
                    approved_at,
                    started_at,
                    now,
                    pid_val,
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
        clean_summary = sanitize_journal_summary("", summary)
        pid_val = int(process_pid) if isinstance(process_pid, int) and process_pid > 0 else None
        with closing(sqlite3.connect(self.path)) as db, db:
            if last_evidence is not None:
                clean_ev = sanitize_journal_summary("", last_evidence)
                db.execute(
                    """UPDATE task_journal
                       SET status=?, summary=?, last_evidence=?, updated_at=?,
                           process_pid=COALESCE(?, process_pid), boot_session=?
                       WHERE task_id=?""",
                    (status, clean_summary, clean_ev, now, pid_val, self.boot_session, task_id),
                )
            else:
                db.execute(
                    """UPDATE task_journal
                       SET status=?, summary=?, updated_at=?,
                           process_pid=COALESCE(?, process_pid), boot_session=?
                       WHERE task_id=?""",
                    (status, clean_summary, now, pid_val, self.boot_session, task_id),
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
            "requestedAt": row[7],
            "approvedAt": row[8],
            "startedAt": row[9],
            "updatedAt": row[10],
            "processPid": row[11],
            "requiresApproval": row[6] in ("unverifiable", "error", "cancelled", "denied", "expired"),
        }

    def get(self, task_id: str, *, device_id: str | None = None) -> dict | None:
        with closing(sqlite3.connect(self.path)) as db:
            if device_id is None:
                row = db.execute(
                    """SELECT task_id, device_id, character_id, tool_name, summary, last_evidence,
                              status, requested_at, approved_at, started_at, updated_at, process_pid
                       FROM task_journal WHERE scope=? AND task_id=?""",
                    (self.scope, task_id),
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT task_id, device_id, character_id, tool_name, summary, last_evidence,
                              status, requested_at, approved_at, started_at, updated_at, process_pid
                       FROM task_journal WHERE scope=? AND task_id=? AND device_id=?""",
                    (self.scope, task_id, device_id),
                ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_recent(self, *, device_id: str | None = None, limit: int = 30) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            if device_id is None:
                rows = db.execute(
                    """SELECT task_id, device_id, character_id, tool_name, summary, last_evidence,
                              status, requested_at, approved_at, started_at, updated_at, process_pid
                       FROM task_journal WHERE scope=? ORDER BY updated_at DESC LIMIT ?""",
                    (self.scope, int(limit)),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT task_id, device_id, character_id, tool_name, summary, last_evidence,
                              status, requested_at, approved_at, started_at, updated_at, process_pid
                       FROM task_journal WHERE scope=? AND device_id=? ORDER BY updated_at DESC LIMIT ?""",
                    (self.scope, device_id, int(limit)),
                ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def prepare_continuation(self, task_id: str, *, device_id: str = "") -> dict | None:
        record = self.get(task_id, device_id=device_id)
        if record is None:
            return None
        return {**record, "requiresApproval": True}
