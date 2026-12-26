"""Explicit backup-first migration and rollback drill for M1 per-character memory.

This tool never auto-runs on the real user database (`bridge/data/naiwa.sqlite3`).
Pass an explicit database path when running a migration drill or upgrade.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
from uuid import uuid4


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class MigrationReport:
    backup_path: Path
    before_facts: int
    after_facts: int
    before_prefs: int
    after_prefs: int
    migrated_to_device: str
    migrated_to_character: str
    already_v2: bool


def ensure_v2_schema(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS schema_meta(
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS facts_v2(
        id INTEGER PRIMARY KEY,
        scope TEXT NOT NULL,
        device_id TEXT NOT NULL DEFAULT '',
        character_id TEXT NOT NULL DEFAULT 'naiwa',
        fact TEXT NOT NULL,
        source TEXT NOT NULL DEFAULT 'voice',
        created_at TEXT NOT NULL,
        purpose TEXT NOT NULL DEFAULT 'general',
        UNIQUE(scope, device_id, character_id, fact)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS preferences_v2(
        scope TEXT NOT NULL,
        device_id TEXT NOT NULL DEFAULT '',
        character_id TEXT NOT NULL DEFAULT 'naiwa',
        share_facts INTEGER NOT NULL DEFAULT 1,
        reminder TEXT,
        PRIMARY KEY(scope, device_id, character_id)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS shared_summaries_v2(
        id INTEGER PRIMARY KEY,
        scope TEXT NOT NULL,
        device_id TEXT NOT NULL DEFAULT '',
        source_character TEXT NOT NULL,
        target_character TEXT NOT NULL,
        summary TEXT NOT NULL,
        created_at TEXT NOT NULL,
        revoked_at TEXT
    )""")


def _table_exists(db: sqlite3.Connection, name: str) -> bool:
    row = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row is not None


def migrate_memory_db(
    db_path: Path,
    *,
    backup_path: Path | None = None,
    default_device: str = "",
    default_character: str = "naiwa",
) -> MigrationReport:
    """Create a consistent SQLite backup first, then migrate legacy rows into isolated v2 tables."""
    target = Path(db_path)
    if not target.is_file():
        raise FileNotFoundError(f"Database not found: {target}")
    backup = Path(backup_path) if backup_path is not None else target.with_name(target.name + ".pre_m1.bak")
    backup.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(target)) as src, closing(sqlite3.connect(backup)) as dst:
        src.backup(dst)

    stamp = _utc_now()
    with closing(sqlite3.connect(target)) as db, db:
        ensure_v2_schema(db)
        row = db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
        already_v2 = bool(row and int(row[0]) >= 2)

        before_facts = (
            db.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
            if _table_exists(db, "facts") else 0
        )
        before_prefs = (
            db.execute("SELECT COUNT(*) FROM preferences").fetchone()[0]
            if _table_exists(db, "preferences") else 0
        )

        if not already_v2:
            if _table_exists(db, "facts"):
                legacy_facts = db.execute("SELECT scope, fact FROM facts ORDER BY id ASC").fetchall()
                for scope, fact in legacy_facts:
                    db.execute(
                        """INSERT OR IGNORE INTO facts_v2(scope, device_id, character_id, fact, source, created_at, purpose)
                           VALUES(?, ?, ?, ?, 'legacy_migration', ?, 'general')""",
                        (scope, default_device, default_character, fact, stamp),
                    )
            if _table_exists(db, "preferences"):
                legacy_prefs = db.execute("SELECT scope, share_facts, reminder FROM preferences").fetchall()
                for scope, share_facts, reminder in legacy_prefs:
                    db.execute(
                        """INSERT INTO preferences_v2(scope, device_id, character_id, share_facts, reminder)
                           VALUES(?, ?, ?, ?, ?)
                           ON CONFLICT(scope, device_id, character_id) DO NOTHING""",
                        (scope, default_device, default_character, int(bool(share_facts)), reminder),
                    )
            db.execute(
                """INSERT INTO schema_meta(key, value) VALUES('schema_version', '2')
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value"""
            )

        after_facts = db.execute(
            "SELECT COUNT(*) FROM facts_v2 WHERE device_id=? AND character_id=?",
            (default_device, default_character),
        ).fetchone()[0]
        after_prefs = db.execute(
            "SELECT COUNT(*) FROM preferences_v2 WHERE device_id=? AND character_id=?",
            (default_device, default_character),
        ).fetchone()[0]

    return MigrationReport(
        backup_path=backup,
        before_facts=before_facts,
        after_facts=after_facts,
        before_prefs=before_prefs,
        after_prefs=after_prefs,
        migrated_to_device=default_device,
        migrated_to_character=default_character,
        already_v2=already_v2,
    )


def rollback_memory_db(db_path: Path, backup_path: Path) -> None:
    """Verify backup readability and atomically restore it over `db_path`."""
    target = Path(db_path)
    backup = Path(backup_path)
    if not backup.is_file():
        raise FileNotFoundError(f"Backup not found: {backup}")
    with closing(sqlite3.connect(backup)) as check:
        check.execute("PRAGMA schema_version").fetchone()
    tmp = target.with_name(f"{target.name}.restore.{os.getpid()}.{uuid4().hex[:6]}")
    try:
        with closing(sqlite3.connect(backup)) as src, closing(sqlite3.connect(tmp)) as dst:
            src.backup(dst)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
