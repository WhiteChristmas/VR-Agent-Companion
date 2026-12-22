import asyncio
import unittest
from contextlib import aclosing
from unittest.mock import AsyncMock

from speech import voice_tone
from voice_turns import WakeGate, speech_parts, spoken_text, synthesize_ahead


class VoiceTurnsTest(unittest.IsolatedAsyncioTestCase):
    def test_markdown_reading_copy(self):
        line = "## **测试通过**\n- 版本 `4.2.5`，见[变更说明](https://example.org/v(1)?key=private)。"
        self.assertEqual("测试通过\n版本 4.2.5，见变更说明。", spoken_text(line))
        self.assertEqual("链接见文字。下一步", spoken_text("https://example.org/?token=private。下一步"))
        self.assertEqual("（代码见文字）", spoken_text("```sh\nprivate"))
        self.assertEqual("（代码见文字）\n完成。", spoken_text("~~~py\nprint(1)\n~~~\n完成。"))
        self.assertEqual("嘎嘎滴辣虾！", spoken_text("嘎嘎滴辣虾！"))

    def test_long_replies_stop_at_a_sentence_boundary(self):
        text = "检查结果为 3.14。" * 80
        reading = "".join(speech_parts(text))
        self.assertLessEqual(len(reading), 500)
        self.assertTrue(reading.endswith("3.14。更多内容请看文字。"))
        self.assertNotIn("private", spoken_text("结论。\n```" + "private" * 200))

    def test_wake_prefix_one_shot_timeout_and_reset(self):
        now = [5.]
        gate = WakeGate("奶蛙奶蛙", lambda: now[0])
        self.assertIsNone(gate.accept("刚才听到奶蛙奶蛙"))
        self.assertEqual("挥手", gate.accept("奶娃，奶哇！挥手"))
        self.assertIsNone(gate.accept("再挥手"))
        self.assertEqual("", gate.accept("奶蛙奶蛙。"))
        self.assertEqual("抱抱", gate.accept("抱抱"))
        self.assertIsNone(gate.accept("其他对话"))
        gate.accept("奶蛙奶蛙")
        now[0] += 10
        self.assertIsNone(gate.accept("太晚啦"))
        gate.accept("奶蛙奶蛙")
        gate.reset()
        self.assertIsNone(gate.accept("清除后"))
        self.assertEqual("你好", WakeGate("").accept("你好"))

    def test_prosody_and_segmentation(self):
        self.assertLess(voice_tone("辛苦了"), 1)
        self.assertGreater(voice_tone("恭喜你"), 1)
        self.assertEqual(voice_tone("任务完成"), 1)
        line = "现在的版本是2.1，已经准备好了。" * 25
        parts = speech_parts(line)
        self.assertEqual("".join(parts), line)
        self.assertEqual(4, len(parts))
        self.assertTrue(all(p.endswith("。") for p in parts))

    async def test_prefetch_stays_one_ahead_and_cancels(self):
        speaker = AsyncMock()
        started, stopped = asyncio.Event(), asyncio.Event()

        async def synth(text, local):
            self.assertTrue(local)
            if text.startswith("第一"):
                return b"first"
            started.set()
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        speaker.synthesize.side_effect = synth
        line = "第一句有足够多的内容可以先读。" + "下一句话还有很长的内容。" * 20
        async with aclosing(synthesize_ahead(speaker, line, True)) as stream:
            self.assertEqual(b"first", await anext(stream))
            await asyncio.wait_for(started.wait(), 1)
            self.assertEqual(2, speaker.synthesize.await_count)
        self.assertTrue(stopped.is_set())
