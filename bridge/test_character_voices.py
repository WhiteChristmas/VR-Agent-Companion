"""Tests for V2 independent character voice profiles and cross-character isolation."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from agent import AgentSession, CHARACTERS, REACTIONS, final_reply
from commands import SIGNATURE
from memory import Memory
from speech import Speaker, voice_profile


FORBIDDEN_NAMES = {
    "naiwa": ("大肥鱼", "龙娘", "本龙", "咕噜", "噗噜"),
    "whale": ("奶蛙", "嘎嘎滴辣虾", "龙娘", "本龙"),
    "dragon": ("奶蛙", "嘎嘎滴辣虾", "大肥鱼", "噗噜"),
}


class CharacterVoiceTests(unittest.IsolatedAsyncioTestCase):
    def test_three_characters_have_distinct_authorized_voice_profiles(self):
        with patch.dict(os.environ, {}, clear=False):
            profiles = {role: voice_profile(role) for role in ("naiwa", "whale", "dragon")}
        self.assertEqual(3, len({p["gemini"] for p in profiles.values()}))
        self.assertEqual(3, len({p["qwen"] for p in profiles.values()}))
        self.assertEqual(3, len({p["pitch"] for p in profiles.values()}))
        self.assertEqual(3, len({p["formant"] for p in profiles.values()}))

    async def test_non_naiwa_never_uses_naiwa_signature_wav(self):
        speaker = Speaker(None)
        speaker.provider = "windows"
        with patch("speech.windows_speech", new_callable=AsyncMock, return_value=b"\x00\x00" * 400) as win_tts:
            await speaker.synthesize("你好" + SIGNATURE, local=True, character="whale")
            win_tts.assert_awaited_once()
            win_tts.reset_mock()
            await speaker.synthesize("你好" + SIGNATURE, local=True, character="dragon")
            win_tts.assert_awaited_once()

    async def test_praise_frustration_chat_and_tool_failure_3x_each_no_bleed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory = Memory(root / "v2.sqlite3", root)
            scenarios = [
                ("praise", "你真棒"),
                ("frustration", "今天好累"),
                ("chat", "聊聊天"),
            ]
            for role in ("naiwa", "whale", "dragon"):
                for _rep in range(3):
                    for _label, cue in scenarios:
                        sent = []
                        ws = AsyncMock()
                        ws.send.side_effect = lambda p, s=sent: s.append(p)
                        speaker = AsyncMock()
                        speaker.provider = "windows"
                        speaker.synthesize.return_value = b"\x00\x00" * 480
                        agent = AgentSession(ws, root, AsyncMock(), speaker, None, memory, AsyncMock())
                        agent.started = True
                        agent.character = role
                        await agent.respond(cue)

                        events = [json.loads(x) for x in sent if isinstance(x, str)]
                        agent_lines = [e["text"] for e in events if e.get("type") == "transcript" and e.get("role") == "agent"]
                        self.assertEqual(1, len(agent_lines))
                        line = agent_lines[0]
                        for forbidden in FORBIDDEN_NAMES[role]:
                            self.assertNotIn(forbidden, line, f"{role} leaked {forbidden} in {line}")
                        # Verify automatic gesture/speaking mood event without user action selection.
                        pet_events = [e for e in events if e.get("type") == "pet" and e.get("state") == "speaking"]
                        self.assertTrue(pet_events, f"Expected automatic speaking mood for {role}/{_label}")
                        if role != "naiwa":
                            self.assertEqual(role, speaker.synthesize.await_args.kwargs.get("character"))

                    # Tool failure scenario (3x per character).
                    fail_line = final_reply("完成", ["error"], character=role)
                    for forbidden in FORBIDDEN_NAMES[role]:
                        self.assertNotIn(forbidden, fail_line)
                    if role == "whale":
                        self.assertIn("大肥鱼", fail_line)
                    if role == "dragon":
                        self.assertIn("本龙", fail_line)
