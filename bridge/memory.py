"""Explicit, workspace/device/character-scoped long-term memory. Conversation history stays in RAM."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from memory_migration import ensure_v2_schema
from memory_share import CHARACTER_LABELS, build_share_preview

CHARACTER_PREFIXES = (
    "小奶蛙", "奶蛙", "奶哇", "奶娃",
    "DeepSeek 大肥鱼", "大肥鱼",
    "GPT 龙娘", "龙娘",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Memory:
    def __init__(self, path: Path, workspace: Path):
        self.path = path
        self.scope = str(workspace.resolve())
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            # Never auto-migrate or drop legacy tables silently; use memory_migration.py explicitly.
            ensure_v2_schema(db)

    def sharing(self, *, device_id: str = "", character_id: str = "naiwa") -> bool:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT share_facts FROM preferences_v2 WHERE scope=? AND device_id=? AND character_id=?",
                (self.scope, device_id, character_id),
            ).fetchone()
            return not row or bool(row[0])

    def set_sharing(self, enabled: bool, *, device_id: str = "", character_id: str = "naiwa") -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """INSERT INTO preferences_v2(scope, device_id, character_id, share_facts)
                   VALUES(?, ?, ?, ?)
                   ON CONFLICT(scope, device_id, character_id) DO UPDATE SET share_facts=excluded.share_facts""",
                (self.scope, device_id, character_id, int(bool(enabled))),
            )

    def model_facts(self, *, device_id: str = "", character_id: str = "naiwa") -> list[str]:
        with closing(sqlite3.connect(self.path)) as db:
            private = [row[0] for row in db.execute(
                """SELECT fact FROM facts_v2
                   WHERE scope=? AND device_id=? AND character_id=?
                     AND NOT EXISTS (
                       SELECT 1 FROM preferences_v2
                       WHERE scope=? AND device_id=? AND character_id=? AND share_facts=0
                     )
                   ORDER BY id DESC LIMIT 20""",
                (self.scope, device_id, character_id, self.scope, device_id, character_id),
            )]
            shared_rows = db.execute(
                """SELECT source_character, summary FROM shared_summaries_v2
                   WHERE scope=? AND device_id=? AND target_character=? AND revoked_at IS NULL
                   ORDER BY id DESC LIMIT 10""",
                (self.scope, device_id, character_id),
            ).fetchall()
        shared = [
            f"[来自{CHARACTER_LABELS.get(src, src)}的共享摘要] {summary}"
            for src, summary in shared_rows
        ]
        return private + shared

    def preview_share(self, source_character: str, target_character: str, raw_summary: str) -> dict:
        return build_share_preview(source_character, target_character, raw_summary)

    def confirm_share(
        self,
        source_character: str,
        target_character: str,
        raw_summary: str,
        *,
        device_id: str = "",
    ) -> dict:
        preview = build_share_preview(source_character, target_character, raw_summary)
        if not preview["ok"]:
            raise ValueError(preview["blockedReason"])
        stamp = _utc_now()
        with closing(sqlite3.connect(self.path)) as db, db:
            cur = db.execute(
                """INSERT INTO shared_summaries_v2(
                       scope, device_id, source_character, target_character, summary, created_at, revoked_at
                   ) VALUES(?, ?, ?, ?, ?, ?, NULL)""",
                (self.scope, device_id, source_character, target_character, preview["summary"], stamp),
            )
            share_id = cur.lastrowid
        return {
            "id": share_id,
            "sourceCharacter": source_character,
            "targetCharacter": target_character,
            "summary": preview["summary"],
            "createdAt": stamp,
            "revokedAt": None,
        }

    def list_shares(
        self,
        *,
        device_id: str = "",
        target_character: str | None = None,
        source_character: str | None = None,
        include_revoked: bool = False,
    ) -> list[dict]:
        clauses = ["scope=?", "device_id=?"]
        params: list[object] = [self.scope, device_id]
        if target_character:
            clauses.append("target_character=?")
            params.append(target_character)
        if source_character:
            clauses.append("source_character=?")
            params.append(source_character)
        if not include_revoked:
            clauses.append("revoked_at IS NULL")
        sql = (
            "SELECT id, source_character, target_character, summary, created_at, revoked_at "
            f"FROM shared_summaries_v2 WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT 30"
        )
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(sql, params).fetchall()
        return [
            {
                "id": r[0],
                "sourceCharacter": r[1],
                "targetCharacter": r[2],
                "summary": r[3],
                "createdAt": r[4],
                "revokedAt": r[5],
            }
            for r in rows
        ]

    def revoke_share(self, share_id: int, *, device_id: str = "") -> bool:
        with closing(sqlite3.connect(self.path)) as db, db:
            res = db.execute(
                """UPDATE shared_summaries_v2 SET revoked_at=?
                   WHERE id=? AND scope=? AND device_id=? AND revoked_at IS NULL""",
                (_utc_now(), int(share_id), self.scope, device_id),
            )
            return res.rowcount > 0

    def take_reminder(self, *, device_id: str = "", character_id: str = "naiwa") -> str | None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT reminder FROM preferences_v2 WHERE scope=? AND device_id=? AND character_id=?",
                (self.scope, device_id, character_id),
            ).fetchone()
            if row and row[0]:
                db.execute(
                    "UPDATE preferences_v2 SET reminder=NULL WHERE scope=? AND device_id=? AND character_id=?",
                    (self.scope, device_id, character_id),
                )
                return row[0]
            return None

    def facts(self, *, device_id: str = "", character_id: str = "naiwa") -> list[str]:
        with closing(sqlite3.connect(self.path)) as db:
            return [row[0] for row in db.execute(
                """SELECT fact FROM facts_v2
                   WHERE scope=? AND device_id=? AND character_id=?
                   ORDER BY id DESC LIMIT 20""",
                (self.scope, device_id, character_id),
            )]

    def fact_records(self, *, device_id: str = "", character_id: str = "naiwa") -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                """SELECT id, fact, source, created_at, purpose, character_id, device_id
                   FROM facts_v2
                   WHERE scope=? AND device_id=? AND character_id=?
                   ORDER BY id DESC LIMIT 20""",
                (self.scope, device_id, character_id),
            ).fetchall()
            return [
                {
                    "id": row[0],
                    "fact": row[1],
                    "source": row[2],
                    "createdAt": row[3],
                    "purpose": row[4],
                    "characterId": row[5],
                    "deviceId": row[6],
                }
                for row in rows
            ]

    def add_fact(
        self,
        fact: str,
        *,
        device_id: str = "",
        character_id: str = "naiwa",
        source: str = "voice",
        purpose: str = "general",
    ) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """INSERT OR REPLACE INTO facts_v2(scope, device_id, character_id, fact, source, created_at, purpose)
                   VALUES(?, ?, ?, ?, ?, ?, ?)""",
                (self.scope, device_id, character_id, fact, source, _utc_now(), purpose),
            )
            db.execute(
                """DELETE FROM facts_v2
                   WHERE scope=? AND device_id=? AND character_id=? AND id NOT IN (
                     SELECT id FROM facts_v2
                     WHERE scope=? AND device_id=? AND character_id=?
                     ORDER BY id DESC LIMIT 20
                   )""",
                (self.scope, device_id, character_id, self.scope, device_id, character_id),
            )

    def edit_fact(
        self,
        old_fact: str,
        new_fact: str,
        *,
        device_id: str = "",
        character_id: str = "naiwa",
        purpose: str | None = None,
    ) -> bool:
        clean_new = new_fact.strip()
        if not 1 <= len(clean_new) <= 200:
            return False
        with closing(sqlite3.connect(self.path)) as db, db:
            if purpose is not None:
                res = db.execute(
                    """UPDATE facts_v2 SET fact=?, purpose=?
                       WHERE scope=? AND device_id=? AND character_id=? AND fact=?""",
                    (clean_new, purpose.strip()[:64] or "general", self.scope, device_id, character_id, old_fact),
                )
            else:
                res = db.execute(
                    """UPDATE facts_v2 SET fact=?
                       WHERE scope=? AND device_id=? AND character_id=? AND fact=?""",
                    (clean_new, self.scope, device_id, character_id, old_fact),
                )
            return res.rowcount > 0

    def delete_fact(self, fact: str, *, device_id: str = "", character_id: str = "naiwa") -> bool:
        with closing(sqlite3.connect(self.path)) as db, db:
            res = db.execute(
                """DELETE FROM facts_v2
                   WHERE scope=? AND device_id=? AND character_id=? AND fact=?""",
                (self.scope, device_id, character_id, fact),
            )
            return res.rowcount > 0

    def command(
        self,
        text: str,
        *,
        device_id: str = "",
        character_id: str = "naiwa",
        source: str = "voice",
    ) -> str | None:
        text = text.strip().rstrip("。！？.!?")
        for name in CHARACTER_PREFIXES:
            if text.startswith(name):
                text = text[len(name):].lstrip("，,。 ")
                break
        if text in ("暂停记忆", "恢复记忆", "记忆状态"):
            if text != "记忆状态":
                self.set_sharing(text == "恢复记忆", device_id=device_id, character_id=character_id)
            if not self.sharing(device_id=device_id, character_id=character_id):
                return "已暂停向模型提供这个项目的记忆。保存的内容还在。"
            return "这个项目的记忆会随普通对话发给模型。"
        if text.startswith("下次提醒我") or text in ("取消下次提醒", "查看下次提醒"):
            with closing(sqlite3.connect(self.path)) as db, db:
                if text == "查看下次提醒":
                    row = db.execute(
                        "SELECT reminder FROM preferences_v2 WHERE scope=? AND device_id=? AND character_id=?",
                        (self.scope, device_id, character_id),
                    ).fetchone()
                    return "下次连接时提醒你：" + row[0] if row and row[0] else "还没有下次提醒。"
                if text == "取消下次提醒":
                    db.execute(
                        "UPDATE preferences_v2 SET reminder=NULL WHERE scope=? AND device_id=? AND character_id=?",
                        (self.scope, device_id, character_id),
                    )
                    return "已取消下次提醒。"
                note = text.removeprefix("下次提醒我").lstrip("，,：: ")
                if not 1 <= len(note) <= 200:
                    return "请提供一条不超过 200 字的提醒。"
                db.execute(
                    """INSERT INTO preferences_v2(scope, device_id, character_id, reminder)
                       VALUES(?, ?, ?, ?)
                       ON CONFLICT(scope, device_id, character_id) DO UPDATE SET reminder=excluded.reminder""",
                    (self.scope, device_id, character_id, note),
                )
                return "下次连接这个项目时，我会在对话里提醒你。"
        if text in ("查看记忆", "你记得什么", "/memory"):
            facts = self.facts(device_id=device_id, character_id=character_id)
            return "我记得：" + "；".join(facts) if facts else "还没有保存的记忆。"
        if text in ("清空记忆", "/forget-all"):
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute(
                    "DELETE FROM facts_v2 WHERE scope=? AND device_id=? AND character_id=?",
                    (self.scope, device_id, character_id),
                )
                db.execute(
                    "UPDATE preferences_v2 SET reminder=NULL WHERE scope=? AND device_id=? AND character_id=?",
                    (self.scope, device_id, character_id),
                )
            return "这个项目的记忆已清空。"
        for prefix in ("请记住", "记住", "/remember ", "忘掉", "/forget "):
            if not text.startswith(prefix):
                continue
            fact = text[len(prefix):].lstrip("：:,， ").strip()
            if not 1 <= len(fact) <= 200:
                return "请告诉我一条不超过 200 字的内容。"
            if prefix in ("忘掉", "/forget "):
                removed = self.delete_fact(fact, device_id=device_id, character_id=character_id)
                return "已经忘掉了。" if removed else "没有找到这条记忆。"
            self.add_fact(fact, device_id=device_id, character_id=character_id, source=source)
            return "嗯呐，记住了。"
        return None
