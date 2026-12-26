"""Anonymous SQLite migration drill and per-character/per-device memory isolation tests."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import AsyncMock

from agent import AgentSession
from memory import Memory
from memory_migration import migrate_memory_db, rollback_memory_db


class MemoryMigrationAndIsolationTests(unittest.IsolatedAsyncioTestCase):
    def _create_legacy_db(self, db_path: Path, scope: str):
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("""CREATE TABLE facts(
                id INTEGER PRIMARY KEY, scope TEXT NOT NULL, fact TEXT NOT NULL, UNIQUE(scope, fact))""")
            db.execute("""CREATE TABLE preferences(
                scope TEXT PRIMARY KEY, share_facts INTEGER NOT NULL DEFAULT 1, reminder TEXT)""")
            db.execute("INSERT INTO facts(scope, fact) VALUES(?, ?)", (scope, "偏好简短回答"))
            db.execute("INSERT INTO facts(scope, fact) VALUES(?, ?)", (scope, "使用中文汇报"))
            db.execute("INSERT INTO preferences(scope, share_facts, reminder) VALUES(?, ?, ?)", (scope, 1, "检查构建"))

    def test_backup_first_migration_counts_ownership_edit_delete_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "anon_legacy.sqlite3"
            backup_path = root / "anon_legacy.bak"
            scope = str(root.resolve())
            self._create_legacy_db(db_path, scope)

            report = migrate_memory_db(db_path, backup_path=backup_path, default_device="dev_a", default_character="naiwa")
            self.assertTrue(backup_path.is_file())
            self.assertFalse(report.already_v2)
            self.assertEqual(2, report.before_facts)
            self.assertEqual(2, report.after_facts)
            self.assertEqual(1, report.before_prefs)
            self.assertEqual(1, report.after_prefs)

            # Idempotent re-run does not duplicate rows.
            second = migrate_memory_db(db_path, backup_path=root / "second.bak", default_device="dev_a", default_character="naiwa")
            self.assertTrue(second.already_v2)
            self.assertEqual(2, second.after_facts)

            mem = Memory(db_path, root)
            records = mem.fact_records(device_id="dev_a", character_id="naiwa")
            self.assertEqual(2, len(records))
            self.assertEqual("legacy_migration", records[0]["source"])
            self.assertEqual("general", records[0]["purpose"])
            self.assertTrue(records[0]["createdAt"])

            # Default isolation: migrated legacy data is NOT visible to whale, dragon, or another device.
            self.assertEqual([], mem.facts(device_id="dev_a", character_id="whale"))
            self.assertEqual([], mem.facts(device_id="dev_a", character_id="dragon"))
            self.assertEqual([], mem.facts(device_id="dev_b", character_id="naiwa"))

            # Edit & delete scoped strictly to (dev_a, naiwa).
            self.assertTrue(mem.edit_fact("偏好简短回答", "回答控制在两句话内", device_id="dev_a", character_id="naiwa", purpose="style"))
            self.assertIn("回答控制在两句话内", mem.facts(device_id="dev_a", character_id="naiwa"))
            self.assertTrue(mem.delete_fact("使用中文汇报", device_id="dev_a", character_id="naiwa"))
            self.assertEqual(1, len(mem.facts(device_id="dev_a", character_id="naiwa")))

            # Rollback restores the exact pre-migration legacy fixture.
            rollback_memory_db(db_path, backup_path)
            with closing(sqlite3.connect(db_path)) as db:
                legacy_rows = db.execute("SELECT fact FROM facts ORDER BY id ASC").fetchall()
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            self.assertEqual([("偏好简短回答",), ("使用中文汇报",)], legacy_rows)
            self.assertNotIn("facts_v2", tables)

    async def test_agent_memory_isolated_by_character_and_device(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mem = Memory(root / "m1.sqlite3", root)

            async def run_text(device_id, character, text):
                sent = []
                ws = AsyncMock()
                ws.device_id = device_id
                ws.send.side_effect = lambda p: sent.append(p)
                speaker = AsyncMock()
                speaker.provider = "windows"
                speaker.synthesize.return_value = b""
                agent = AgentSession(ws, root, AsyncMock(), speaker, None, mem, AsyncMock())
                agent.started = True
                agent.character = character
                await agent.respond(text)
                events = [json.loads(x) for x in sent if isinstance(x, str)]
                return [e["text"] for e in events if e.get("type") == "transcript" and e.get("role") == "agent"][-1]

            await run_text("dev_a", "dragon", "记住龙娘私密调试备注")
            self.assertIn("龙娘私密调试备注", await run_text("dev_a", "dragon", "查看记忆"))
            self.assertNotIn("龙娘私密调试备注", await run_text("dev_a", "whale", "查看记忆"))
            self.assertNotIn("龙娘私密调试备注", await run_text("dev_b", "dragon", "查看记忆"))
            self.assertEqual([], mem.model_facts(device_id="dev_a", character_id="whale"))
            self.assertEqual(["龙娘私密调试备注"], mem.model_facts(device_id="dev_a", character_id="dragon"))
