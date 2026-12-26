"""Tests for M2 explicit sanitized cross-character summary sharing and revocation."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock

from agent import AgentSession
from memory import Memory


class MemoryShareTests(unittest.IsolatedAsyncioTestCase):
    def test_blocks_secrets_photos_cli_and_raw_transcripts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mem = Memory(root / "m2.sqlite3", root)
            forbidden = [
                ("sk-1234567890abcdef123456", "密钥"),
                ("api_key=mysecretvalue123", "密钥"),
                ("-----BEGIN PRIVATE KEY----- abc", "密钥"),
                ("data:image/png;base64,AAAA", "照片"),
                ("/9j/" + "A" * 30, "照片"),
                ('{"type":"item.completed","item":{"type":"command_execution"}}', "CLI"),
                ("USER: 你好\nAGENT: 你好呀", "原始对话"),
                ("你：帮我看看\n龙娘：好的", "原始对话"),
            ]
            for payload, expected_hint in forbidden:
                preview = mem.preview_share("dragon", "whale", payload)
                self.assertFalse(preview["ok"], payload)
                self.assertIn(expected_hint, preview["blockedReason"])
                with self.assertRaises(ValueError):
                    mem.confirm_share("dragon", "whale", payload, device_id="dev_a")
            self.assertEqual([], mem.list_shares(device_id="dev_a"))

    def test_preview_is_non_persistent_and_revoke_blocks_next_retrieval(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mem = Memory(root / "m2.sqlite3", root)
            mem.add_fact("龙娘私聊内容", device_id="dev_a", character_id="dragon")

            preview = mem.preview_share("dragon", "whale", "  任务摘要：P1 与 P2  已完成测试。 ")
            self.assertTrue(preview["ok"])
            self.assertEqual("任务摘要：P1 与 P2 已完成测试。", preview["summary"])
            self.assertEqual([], mem.model_facts(device_id="dev_a", character_id="whale"))

            # Reject sharing to self.
            self.assertFalse(mem.preview_share("dragon", "dragon", "自检摘要")["ok"])

            created = mem.confirm_share("dragon", "whale", preview["summary"], device_id="dev_a")
            whale_facts = mem.model_facts(device_id="dev_a", character_id="whale")
            self.assertEqual(1, len(whale_facts))
            self.assertIn("任务摘要：P1 与 P2 已完成测试。", whale_facts[0])
            self.assertNotIn("龙娘私聊内容", " ".join(whale_facts))
            # Isolated from third character and other device.
            self.assertEqual([], mem.model_facts(device_id="dev_a", character_id="naiwa"))
            self.assertEqual([], mem.model_facts(device_id="dev_b", character_id="whale"))

            # Revoking removes the shared summary immediately on the very next turn.
            self.assertTrue(mem.revoke_share(created["id"], device_id="dev_a"))
            self.assertEqual([], mem.model_facts(device_id="dev_a", character_id="whale"))
            self.assertFalse(mem.revoke_share(created["id"], device_id="dev_a"))

    async def test_revoked_share_not_injected_into_next_agent_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mem = Memory(root / "m2_agent.sqlite3", root)
            share = mem.confirm_share("dragon", "whale", "构建已通过，等待真机验收。", device_id="dev_a")

            seen_facts = []
            brain = AsyncMock()
            brain.system = "你是助手。处理电脑任务时先讲结果。"

            async def answer(history, text, facts, execute):
                seen_facts.append(list(facts))
                return "收到。"

            brain.answer.side_effect = answer
            ws = AsyncMock()
            ws.device_id = "dev_a"
            speaker = AsyncMock()
            speaker.provider = "windows"
            speaker.synthesize.return_value = b""
            agent = AgentSession(ws, root, brain, speaker, None, mem, AsyncMock())
            agent.started = True
            agent.character = "whale"

            await agent.respond("进度怎么样？")
            self.assertTrue(any("构建已通过" in f for f in seen_facts[-1]))

            mem.revoke_share(share["id"], device_id="dev_a")
            await agent.respond("再确认一次进度")
            self.assertFalse(any("构建已通过" in f for f in seen_facts[-1]))
