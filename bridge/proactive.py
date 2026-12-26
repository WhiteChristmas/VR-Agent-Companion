"""Bounded proactive companion policy with quiet hours, caps, and once-only delivery (A1)."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
import sqlite3
import time


_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_SUPPRESS_STATES = ("focus", "dnd", "in_call", "active_turn", "dismissed")


def _parse_hhmm(value: str) -> int:
    match = _HHMM.match(value.strip()) if isinstance(value, str) else None
    if not match:
        raise ValueError(f"Invalid HH:MM time: {value!r}")
    return int(match.group(1)) * 60 + int(match.group(2))


def in_quiet_hours(now_dt: datetime, quiet_start: str, quiet_end: str) -> bool:
    """Return True when `now_dt` falls inside `[quiet_start, quiet_end)`.

    Handles both same-day windows (e.g. `13:00`–`15:00`) and cross-midnight
    windows (e.g. `22:00`–`08:00`). Equal start and end disables the window.
    """
    start = _parse_hhmm(quiet_start)
    end = _parse_hhmm(quiet_end)
    if start == end:
        return False
    cur = now_dt.hour * 60 + now_dt.minute
    if start < end:
        return start <= cur < end
    return cur >= start or cur < end


@dataclass(frozen=True)
class DeliveryDecision:
    allowed: bool
    reason: str
    event_key: str

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "eventKey": self.event_key,
        }


class ProactivePolicy:
    """Enforces opt-in, quiet hours, suppression states, caps, and once-only delivery."""

    def __init__(self, db_path: Path, workspace: Path) -> None:
        self.path = Path(db_path)
        self.scope = str(Path(workspace).resolve())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS proactive_config(
                scope TEXT PRIMARY KEY,
                enabled INTEGER NOT NULL DEFAULT 0,
                quiet_start TEXT NOT NULL DEFAULT '22:00',
                quiet_end TEXT NOT NULL DEFAULT '08:00',
                daily_limit INTEGER NOT NULL DEFAULT 2,
                min_interval_sec INTEGER NOT NULL DEFAULT 3600,
                snoozed_until REAL NOT NULL DEFAULT 0
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS proactive_deliveries(
                event_key TEXT PRIMARY KEY,
                scope TEXT NOT NULL,
                device_id TEXT NOT NULL DEFAULT '',
                character_id TEXT NOT NULL DEFAULT 'naiwa',
                day_key TEXT NOT NULL,
                delivered_at REAL NOT NULL,
                summary TEXT NOT NULL DEFAULT ''
            )""")
            db.execute(
                """INSERT OR IGNORE INTO proactive_config(scope) VALUES(?)""",
                (self.scope,),
            )

    @staticmethod
    def _row_to_config(row) -> dict:
        return {
            "enabled": bool(row[0]),
            "quietStart": row[1],
            "quietEnd": row[2],
            "dailyLimit": int(row[3]),
            "minIntervalSec": int(row[4]),
            "snoozedUntil": float(row[5]),
        }

    def config(self) -> dict:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            row = db.execute(
                """SELECT enabled, quiet_start, quiet_end, daily_limit, min_interval_sec, snoozed_until
                   FROM proactive_config WHERE scope=?""",
                (self.scope,),
            ).fetchone()
        if row is None:
            return {
                "enabled": False,
                "quietStart": "22:00",
                "quietEnd": "08:00",
                "dailyLimit": 2,
                "minIntervalSec": 3600,
                "snoozedUntil": 0.0,
            }
        return self._row_to_config(row)

    def update_config(
        self,
        *,
        enabled: bool | None = None,
        quiet_start: str | None = None,
        quiet_end: str | None = None,
        daily_limit: int | None = None,
        min_interval_sec: int | None = None,
    ) -> dict:
        cur = self.config()
        next_enabled = cur["enabled"] if enabled is None else bool(enabled)
        next_start = cur["quietStart"] if quiet_start is None else str(quiet_start).strip()
        next_end = cur["quietEnd"] if quiet_end is None else str(quiet_end).strip()
        _parse_hhmm(next_start)
        _parse_hhmm(next_end)

        next_limit = cur["dailyLimit"] if daily_limit is None else int(daily_limit)
        if isinstance(daily_limit, bool) or not 0 <= next_limit <= 20:
            raise ValueError("daily_limit must be between 0 and 20")

        next_interval = cur["minIntervalSec"] if min_interval_sec is None else int(min_interval_sec)
        if isinstance(min_interval_sec, bool) or not 60 <= next_interval <= 86400:
            raise ValueError("min_interval_sec must be between 60 and 86400")

        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            db.execute(
                """UPDATE proactive_config
                   SET enabled=?, quiet_start=?, quiet_end=?, daily_limit=?, min_interval_sec=?
                   WHERE scope=?""",
                (int(next_enabled), next_start, next_end, next_limit, next_interval, self.scope),
            )
        return self.config()

    def snooze(self, minutes: int, *, now: float | None = None) -> dict:
        if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not 0 <= minutes <= 1440:
            raise ValueError("minutes must be between 0 and 1440")
        base = time.time() if now is None else float(now)
        until = 0.0 if minutes == 0 else base + float(minutes) * 60.0
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            db.execute(
                """UPDATE proactive_config SET snoozed_until=? WHERE scope=?""",
                (until, self.scope),
            )
        return self.config()

    def dismiss(
        self,
        event_key: str,
        *,
        device_id: str = "",
        character_id: str = "naiwa",
        now: float | None = None,
    ) -> bool:
        key = str(event_key or "").strip()
        if not key:
            raise ValueError("event_key must be non-empty")
        ts = time.time() if now is None else float(now)
        day_key = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            cur = db.execute(
                """INSERT OR IGNORE INTO proactive_deliveries(
                       event_key, scope, device_id, character_id, day_key, delivered_at, summary
                   ) VALUES(?, ?, ?, ?, ?, ?, ?)""",
                (key, self.scope, device_id, character_id, day_key, ts, "[dismissed]"),
            )
            return cur.rowcount == 1

    def can_deliver(
        self,
        event_key: str,
        *,
        device_id: str = "",
        character_id: str = "naiwa",
        summary: str = "",
        now: float | datetime | None = None,
        state: dict | None = None,
    ) -> DeliveryDecision:
        """Atomically evaluate boundaries and claim `event_key` at most once."""
        key = str(event_key or "").strip()
        if not key:
            return DeliveryDecision(False, "invalid_key", "")

        if isinstance(now, datetime):
            now_dt = now
            now_ts = now.timestamp()
        else:
            now_ts = time.time() if now is None else float(now)
            now_dt = datetime.fromtimestamp(now_ts)
        day_key = now_dt.strftime("%Y-%m-%d")

        flags = state or {}
        for name in _SUPPRESS_STATES:
            if flags.get(name):
                return DeliveryDecision(False, name, key)

        with closing(sqlite3.connect(self.path, timeout=10.0, isolation_level=None)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute(
                    """SELECT enabled, quiet_start, quiet_end, daily_limit, min_interval_sec, snoozed_until
                       FROM proactive_config WHERE scope=?""",
                    (self.scope,),
                ).fetchone()
                if row is None or not bool(row[0]):
                    db.execute("ROLLBACK")
                    return DeliveryDecision(False, "disabled", key)

                _, quiet_start, quiet_end, daily_limit, min_interval_sec, snoozed_until = row

                if snoozed_until and now_ts < float(snoozed_until):
                    db.execute("ROLLBACK")
                    return DeliveryDecision(False, "snoozed", key)

                if in_quiet_hours(now_dt, quiet_start, quiet_end):
                    db.execute("ROLLBACK")
                    return DeliveryDecision(False, "quiet_hours", key)

                exists = db.execute(
                    "SELECT 1 FROM proactive_deliveries WHERE event_key=?",
                    (key,),
                ).fetchone()
                if exists is not None:
                    db.execute("ROLLBACK")
                    return DeliveryDecision(False, "already_delivered", key)

                daily_count = db.execute(
                    """SELECT COUNT(*) FROM proactive_deliveries
                       WHERE scope=? AND day_key=? AND summary != '[dismissed]'""",
                    (self.scope, day_key),
                ).fetchone()[0]
                if daily_count >= int(daily_limit):
                    db.execute("ROLLBACK")
                    return DeliveryDecision(False, "daily_limit", key)

                last_row = db.execute(
                    """SELECT MAX(delivered_at) FROM proactive_deliveries
                       WHERE scope=? AND summary != '[dismissed]'""",
                    (self.scope,),
                ).fetchone()
                if last_row and last_row[0] is not None:
                    if now_ts - float(last_row[0]) < int(min_interval_sec):
                        db.execute("ROLLBACK")
                        return DeliveryDecision(False, "min_interval", key)

                cur = db.execute(
                    """INSERT OR IGNORE INTO proactive_deliveries(
                           event_key, scope, device_id, character_id, day_key, delivered_at, summary
                       ) VALUES(?, ?, ?, ?, ?, ?, ?)""",
                    (key, self.scope, device_id, character_id, day_key, now_ts, str(summary or "")[:300]),
                )
                if cur.rowcount != 1:
                    db.execute("ROLLBACK")
                    return DeliveryDecision(False, "already_delivered", key)

                db.execute("COMMIT")
                return DeliveryDecision(True, "ok", key)
            except Exception:
                db.execute("ROLLBACK")
                raise
