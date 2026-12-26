import asyncio
import base64
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from agent import AgentSession
from brain import Brain
from commands import GESTURES, SHOW, SIGNATURE, gesture_sequence, pet_reply
from extensions import install_extensions
from memory import Memory
from runtime import AgentRuntime, MAX_MESSAGE_BYTES, load_recognizer
from speech import LivePcm, Speaker, make_tail_ramp, prepare_pcm_for_playback, strip_wav_header
from workspace_tools import execute_tool, tool_declarations


class AgentTest(unittest.IsolatedAsyncioTestCase):
    async def test_character_selection_is_scoped_and_resets_history(self):
        for key, phrase in (("whale", "深海"), ("dragon", "小龙"), ("naiwa", SIGNATURE)):
            self.agent.history.append(("user", "旧角色"))
            await self.agent.select_character(key)
            self.assertFalse(self.agent.history)
            await self.agent.respond("说口头禅")
            self.assertIn(phrase, self.speaker.synthesize.await_args.args[0])
        await self.agent.select_character("invalid")
        self.assertEqual("naiwa", self.agent.character)
        self.brain.answer.assert_not_called()

    async def test_personalities_react_without_cloud_or_mixed_signatures(self):
        for key, trait in (("whale", "白米饭"), ("dragon", "尾巴"), ("naiwa", "肚皮")):
            await self.agent.select_character(key)
            await self.agent.respond("你真棒")
            self.assertIn(trait, self.speaker.synthesize.await_args.args[0])
            await self.agent.respond("跳舞")
            self.assertEqual(key == "naiwa", SIGNATURE in self.speaker.synthesize.await_args.args[0])
        self.brain.answer.assert_not_called()

    async def test_first_sentence_plays_before_last_without_repeating_or_speaking_thoughts(self):
        from google.genai import types
        from desktop_host import ObservedSocket
        sent = asyncio.Event()
        client = AsyncMock()
        first = "今天的晚霞真好看。"
        last = "我们去散步吧！"

        async def chunks():
            for text, hidden in [("隐藏内容。", True), (first[:3], False), (first[3:], False), (last, False)]:
                if text == last:
                    await asyncio.wait_for(sent.wait(), 2)
                part = types.Part(text=text, thought=hidden)
                yield types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(parts=[part]))])

        async def send(data):
            if isinstance(data, bytes):
                sent.set()

        self.ws.remote_address = ("127.0.0.1", 1)
        self.ws.send.side_effect = send
        self.agent.ws = ObservedSocket(self.ws)
        self.agent.brain = Brain(client, "system", tool_declarations())
        self.agent.brain.endpoint = ""
        self.agent.speaker.provider = "cosy"
        voiced = []

        async def synthesize(line):
            voiced.append(line)
            yield bytes(4800)

        self.agent.speaker.neural = synthesize
        client.aio.models.generate_content_stream.return_value = chunks()
        with patch("desktop_host.publish") as publish:
            await self.agent.respond("窗外怎么样")
        self.assertEqual([first, last], voiced)
        self.assertEqual(first + last, self.agent.history[-1][1])
        timing, = [c.kwargs for c in publish.call_args_list if c.kwargs["type"] == "timing"]
        self.assertIsNone(timing["asr"])
        self.assertEqual(timing["total"], timing["thinking"] + timing["synthesis"])

    async def test_refused_tool_stops_turn_without_retry(self):
        async def answer(history, text, facts, execute):
            await execute("open_on_pc", {"target": "test"})
            await execute("run_dev_command", {"command": "test"})

        self.agent.execute = AsyncMock(return_value={"denied": True, "error": "电脑端已拒绝，未执行。"})
        self.brain.answer.side_effect = answer
        await self.agent.respond("打开应用")
        self.agent.execute.assert_awaited_once()
        self.assertIn("已拒绝", self.agent.history[-1][1])

    async def test_stop_ends_model_turn_without_retry(self):
        started = asyncio.Event()

        async def blocked(*args, **kwargs):
            started.set()
            await asyncio.Future()

        async def answer(history, text, facts, execute):
            await execute("run_codex_task", {"prompt": "检查项目"})
            await execute("run_dev_command", {"command": "git status"})

        self.agent.execute = AsyncMock(side_effect=blocked)
        self.brain.answer.side_effect = answer
        turn = asyncio.create_task(self.agent.respond("请检查项目"))
        await asyncio.wait_for(started.wait(), 2)
        job = next(iter(self.agent.jobs.active.values()))
        job.cancel()
        job.cancel()
        await asyncio.wait_for(turn, 2)
        self.agent.execute.assert_awaited_once()
        self.assertEqual("cancelled", job.status)
        self.assertIn("已停止", self.agent.last_task)
        self.assertIn("已停止", self.agent.history[-1][1])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "facts.db"
        self.memory = Memory(self.db, self.root)
        self.ws = AsyncMock()
        self.brain = AsyncMock()
        self.speaker = AsyncMock()
        self.speaker.synthesize.return_value = b""
        self.agent = AgentSession(self.ws, self.root, self.brain, self.speaker, None, self.memory, execute_tool)
        self.agent.started = True

    def messages(self):
        return [json.loads(c.args[0]) for c in self.ws.send.await_args_list if isinstance(c.args[0], str)]

    async def test_loaded_dragon_clips_override_static_default_without_cross_role_leaks(self):
        self.agent.started = False
        self.ws.device_id = "test_device"
        self.ws.host_id = "test_host"
        self.ws.cert_fingerprint = ""
        self.brain.model = "test"
        self.brain.system = "test"
        self.ws.__aiter__.return_value = [json.dumps(message) for message in (
            {"type": "start", "character": "dragon", "clips": []},
            {"type": "avatar_motion", "id": "dragon", "clips": ["nod", "explain", "listen", "jawLevel", 4]},
            {"type": "avatar_motion", "id": "whale", "clips": []},
            {"type": "stop"},
        )]
        await self.agent.handle_client_messages()
        self.assertEqual(frozenset({"nod", "explain", "listen"}), self.agent.behavior.clips)
        self.agent.started = True
        self.speaker.synthesize.return_value = bytes(4800)
        self.brain.answer.return_value = "好的，我们继续。"
        for _ in range(2):
            await self.agent.interrupt()  # normal turn boundary, no pending speech
            await self.agent.respond("接下来呢")
        self.assertEqual(["nod", "explain"], [m["action"] for m in self.messages() if "action" in m])
        self.agent.update_motion("dragon", [])
        self.ws.send.reset_mock()
        await self.agent.respond("点头")
        self.assertTrue(any(m.get("role") == "agent" for m in self.messages()))
        self.assertFalse(any("action" in m for m in self.messages()))
        await self.agent.select_character("whale")
        self.assertIsNone(self.agent.behavior.clips)

    async def test_character_change_carries_motion_and_static_keeps_speech(self):
        self.ws.__aiter__.return_value = [
            json.dumps({"type": "character", "id": "dragon", "clips": ["nod"]}),
            json.dumps({"type": "stop"}),
        ]
        await self.agent.handle_client_messages()
        self.assertTrue(self.agent.behavior.supports("nod"))
        self.agent.update_motion("dragon", [])
        self.speaker.synthesize.return_value = bytes(4800)
        await self.agent.respond("你真棒")
        self.assertIn("尾巴", self.speaker.synthesize.await_args.args[0])
        self.assertTrue(any(m.get("state") == "speaking" for m in self.messages()))
        self.assertFalse(any("action" in m for m in self.messages()))

    async def test_gestures_are_local_and_finish_idle(self):
        for name, (_, _, cues) in GESTURES.items():
            for cue in cues:
                self.assertEqual((name,), gesture_sequence("奶蛙，请" + cue + "！"))
        self.assertEqual(("puzzle", "robot", "bow"), gesture_sequence("奶娃，先挠头，再机械5，最后去躬。"))
        self.assertFalse(gesture_sequence("奶蛙，说一下"))
        self.assertFalse(gesture_sequence("不要摇头"))
        self.assertFalse(gesture_sequence("记住我喜欢跳舞"))
        with patch("agent.asyncio.sleep", new_callable=AsyncMock):
            await self.agent.respond("奶蛙，表演一套动作")
        self.assertEqual(list(SHOW), [m["action"] for m in self.messages() if "action" in m])
        self.assertEqual("idle", self.messages()[-1]["state"])
        self.speaker.synthesize.assert_not_awaited()
        self.brain.answer.assert_not_awaited()

    async def test_custom_show_is_bounded_and_local(self):
        phrase = "奶蛙，先挥挥手，再鼓掌两次，最后鞠个躬。"
        self.assertEqual(("wave", "clap", "clap", "bow"), gesture_sequence(phrase))
        self.assertEqual(("nod", "nod", "jump"), gesture_sequence("先点头2遍然后跳一下"))
        for text in ("帮我写挥手，再鼓掌", "不要挥手，鞠躬", "挥手，删除文件", "鼓掌99次",
                     "点头五次再摇头五次再跳一下三次", "先挥手再"):
            self.assertFalse(gesture_sequence(text), text)
        with patch("agent.asyncio.sleep", new_callable=AsyncMock):
            await self.agent.respond(phrase)
            await self.agent.respond("奶蛙，停止表演")
        self.brain.answer.assert_not_awaited()
        self.speaker.synthesize.assert_not_awaited()

    async def test_show_with_spoken_finale(self):
        phrase = "小奶蛙，先敬礼， 然后跳个舞， 最后说口头禅！"
        self.assertEqual(("salute", "dance", "gaga"), gesture_sequence(phrase))
        self.assertEqual(("salute", "robot", "gaga"), gesture_sequence(
            "奶蛙先进礼，然后跳个机械舞，最后说口头禅。"))
        self.assertFalse(gesture_sequence("奶蛙，先进礼堂再挥手"))
        self.assertEqual((), gesture_sequence("不要跳舞，再说口头禅"))
        self.assertEqual((), gesture_sequence("先挥手再帮我写代码"))
        self.speaker.synthesize.return_value = bytes(480)
        with patch("agent.asyncio.sleep", new_callable=AsyncMock):
            await self.agent.respond(phrase)
        self.assertEqual(["salute", "dance", "gaga"], [m["action"] for m in self.messages() if "action" in m])
        self.assertEqual(2, self.speaker.synthesize.await_count)
        self.speaker.synthesize.assert_awaited_with(SIGNATURE, local=True)
        self.brain.answer.assert_not_awaited()

    async def test_background_speech_does_not_interrupt_or_reach_agent(self):
        from voice_turns import WakeGate
        from unittest.mock import Mock
        self.agent.wake = WakeGate("奶蛙奶蛙")
        self.agent.recognizer = Mock()
        self.agent.recognizer.recognize.side_effect = ["普通谈话", "奶娃奶蛙，挥手"]
        previous = asyncio.create_task(asyncio.sleep(60))
        self.agent.turn = previous
        self.agent.wake_worker = asyncio.create_task(self.agent.recognize_wake())
        try:
            await self.agent.wake_queue.put([0])
            await self.agent.wake_queue.put([1])
            async with asyncio.timeout(2):
                while not any(m.get("action") == "wave" for m in self.messages()):
                    await asyncio.sleep(.01)
            self.assertTrue(previous.cancelled())
            self.assertEqual(["挥手"], [m["text"] for m in self.messages() if m.get("role") == "user"])
            self.brain.answer.assert_not_awaited()
        finally:
            await self.agent.reset_wake()
            await self.agent.interrupt()

    async def test_spoken_reply_can_start_with_gesture(self):
        self.speaker.synthesize.return_value = bytes(4800)
        self.brain.answer.return_value = "辛苦了，休息一下吧。"
        await self.agent.respond("今天好累")
        self.assertIn(dict(type="pet", state="speaking", action="hug"), self.messages())

    async def test_gesture_can_be_interrupted(self):
        started = asyncio.Event()
        async def sent(frame):
            if "action" in json.loads(frame):
                started.set()
        self.ws.send.side_effect = sent
        self.agent.turn = asyncio.create_task(self.agent.respond("/show"))
        await asyncio.wait_for(started.wait(), 1)
        await self.agent.interrupt()
        self.assertEqual(["wink"], [m["action"] for m in self.messages() if "action" in m])
        self.assertEqual("idle", self.messages()[-2]["state"])

    async def test_signature_is_local_and_does_not_consume_a_model_turn(self):
        for text in ("奶蛙，说口头禅！", "你会说嘎嘎滴辣虾吗？", "嘎嘎的辣虾", "/gaga"):
            self.assertEqual(SIGNATURE, pet_reply(text))
        self.assertIsNone(pet_reply("不要说嘎嘎滴辣虾"))
        self.assertIsNone(pet_reply("记住我爱吃辣虾"))
        self.assertTrue(pet_reply("给我跳个舞").endswith(SIGNATURE))
        self.agent.history.append(("user", "开发任务"))
        self.speaker.synthesize.return_value = bytes(480)
        await self.agent.respond("奶蛙，说口头禅")
        self.brain.answer.assert_not_awaited()
        self.assertEqual(1, len(self.agent.history))
        self.assertIn(SIGNATURE, [m.get("text") for m in self.messages()])
        self.assertIn("speaking", [m.get("state") for m in self.messages()])

    async def test_bundled_signature_has_no_network_dependency(self):
        client = AsyncMock()
        with patch.dict("os.environ", {"NAIWA_TTS": "gemini"}), patch("speech.windows_speech") as win:
            pcm = await Speaker(client).synthesize(SIGNATURE)
            self.assertTrue(48000 < len(pcm) < 72000)
            self.assertFalse(pcm.startswith(b"RIFF"))
            client.aio.models.generate_content.assert_not_awaited()
            win.assert_not_awaited()
        with patch.dict("os.environ", {"NAIWA_TTS": "off"}):
            self.assertEqual(b"", await Speaker(client).synthesize(SIGNATURE))

    async def test_memory_is_explicit_scoped_and_persistent(self):
        await self.agent.respond("奶蛙，记住我喜欢简短回答。")
        self.brain.answer.assert_not_awaited()
        self.speaker.synthesize.assert_awaited_once_with("嗯呐，记住了。", local=True)
        self.assertEqual(["我喜欢简短回答"], Memory(self.db, self.root).facts())
        self.assertEqual([], Memory(self.db, self.root / "another").facts())
        self.brain.answer.return_value = "好呀"
        await self.agent.respond("介绍项目")
        self.assertEqual(["我喜欢简短回答"], self.brain.answer.await_args.args[2])
        self.assertEqual(["我喜欢简短回答"], self.memory.facts())
        await self.agent.respond("忘掉我喜欢简短回答")
        self.assertFalse(self.memory.facts())
        self.assertFalse(self.agent.history)

    async def test_memory_sharing_can_be_paused_without_deleting_facts(self):
        self.memory.command("记住喜欢蓝色")
        await self.agent.respond("暂停记忆")
        self.brain.answer.assert_not_awaited()
        self.brain.answer.return_value = "好呀"
        await self.agent.respond("你好")
        self.assertEqual([], self.brain.answer.await_args.args[2])
        reopened = Memory(self.db, self.root)
        self.assertEqual(["喜欢蓝色"], reopened.facts())
        self.assertEqual([], reopened.model_facts())
        await self.agent.respond("恢复记忆")
        self.assertEqual(reopened.facts(), reopened.model_facts())

    def test_reminder_is_local_scoped_replaceable_and_one_shot(self):
        self.memory.command("暂停记忆")
        self.memory.command("下次提醒我检查构建")
        self.memory.command("下次提醒我继续改动作")
        self.assertEqual([], self.memory.model_facts())
        self.assertIsNone(Memory(self.db, self.root / "other").take_reminder())
        self.assertEqual("继续改动作", Memory(self.db, self.root).take_reminder())
        self.assertIsNone(self.memory.take_reminder())
        self.memory.command("下次提醒我休息")
        self.memory.command("取消下次提醒")
        self.assertIsNone(self.memory.take_reminder())
        self.memory.command("下次提醒我休息")
        self.memory.command("清空记忆")
        self.assertIsNone(self.memory.take_reminder())
        self.assertIn("暂停", self.memory.command("记忆状态"))

    def test_memory_limit_and_clear(self):
        for n in range(22):
            self.memory.command(f"记住偏好{n}")
        self.assertEqual(20, len(self.memory.facts()))
        self.assertNotIn("偏好0", self.memory.facts())
        self.assertIn("偏好21", self.memory.command("查看记忆"))
        self.memory.command("清空记忆")
        self.assertFalse(self.memory.facts())

    async def test_barge_in_stops_playback(self):
        self.brain.answer.return_value = "收到"
        self.speaker.synthesize.return_value = bytes(48000)
        playing = asyncio.Event()

        async def sent(frame):
            if isinstance(frame, bytes):
                playing.set()

        self.ws.send.side_effect = sent
        self.agent.turn = asyncio.create_task(self.agent.respond("你好"))
        await asyncio.wait_for(playing.wait(), 2)
        await self.agent.interrupt()
        self.assertTrue(self.agent.turn.cancelled())
        self.assertEqual("interrupt", self.messages()[-1]["type"])
        self.assertIn("speaking", [m.get("state") for m in self.messages()])

    async def test_interrupt_does_not_replay_or_abort_tool(self):
        started, finish = asyncio.Event(), asyncio.Event()

        async def execute(*args, **kwargs):
            started.set()
            await finish.wait()
            return {"stdout": "complete"}

        self.agent.execute = AsyncMock(side_effect=execute)
        self.agent.turn = asyncio.create_task(self.agent.run_tool("run_codex_task", {}))
        await asyncio.wait_for(started.wait(), 1)
        await self.agent.interrupt()
        await self.agent.respond("任务进度")
        self.assertIn("正在执行", self.speaker.synthesize.await_args.args[0])
        finish.set()
        await asyncio.gather(*self.agent.tasks)
        await self.agent.respond("/tasks")
        self.assertIn("Codex 任务已完成", self.speaker.synthesize.await_args.args[0])
        self.brain.answer.assert_not_awaited()
        self.agent.execute.assert_awaited_once()
        self.assertEqual(["running", "done"], [m["status"] for m in self.messages() if m["type"] == "tool"])

    async def test_local_time_uses_registered_extension_without_model(self):
        install_extensions()
        self.agent.history.append(("user", "之前的问题"))
        await self.agent.respond("奶蛙，现在几点了？")
        self.brain.answer.assert_not_awaited()
        self.assertIn("现在是", self.speaker.synthesize.await_args.args[0])
        self.assertTrue(self.speaker.synthesize.await_args.kwargs["local"])
        self.assertEqual("之前的问题", self.agent.history[0][1])
        self.assertTrue(any(m.get("name") == "local_time" and m["status"] == "done" for m in self.messages()))

    async def test_local_runtime_ignores_cloud_and_separates_sessions(self):
        with patch.dict("os.environ", {"NAIWA_LLM_URL": "https://example.invalid", "NAIWA_TTS": "gemini"}), \
                patch("runtime.load_recognizer", return_value=None):
            runtime = AgentRuntime(self.root, self.db, AsyncMock(), "assistant", local_only=True)
        first = runtime.session(self.ws)
        second = runtime.session(AsyncMock())
        self.assertIsNone(first.brain)
        self.assertIsNone(first.speaker.client)
        self.assertEqual("windows", first.speaker.provider)
        self.assertIsNot(first.history, second.history)
        self.assertIsNot(first.tasks, second.tasks)
        first.speaker = self.speaker
        await first.respond("记住这条偏好")
        self.assertEqual(["这条偏好"], second.memory.facts())
        await first.respond("编个故事")
        self.assertIn("本地指令", self.speaker.synthesize.await_args.args[0])

    def test_missing_credentials_and_corrupt_models_allow_text(self):
        with patch.dict("os.environ", {"NAIWA_LLM_URL": ""}), patch("runtime.valid", return_value=False), \
                patch("runtime.Recognizer") as recognizer:
            runtime = AgentRuntime(self.root, self.db, None, "assistant")
            recognizer.assert_not_called()
            self.assertIsNone(runtime.brain)
            self.assertIsNone(runtime.recognizer)
        with patch("runtime.valid", return_value=True), patch("runtime.Recognizer", side_effect=RuntimeError):
            self.assertIsNone(load_recognizer())

    async def test_asr_failure_does_not_break_text(self):
        from unittest.mock import Mock
        self.agent.recognizer = Mock()
        self.agent.recognizer.recognize.side_effect = RuntimeError
        await self.agent.respond(samples=[0])
        self.assertTrue(any("识别失败" in m.get("text", "") for m in self.messages()))
        await self.agent.respond("查看记忆")
        self.speaker.synthesize.assert_awaited_once()
        self.brain.answer.assert_not_awaited()

    async def test_code_and_links_stay_in_chat_but_not_in_speech(self):
        answer = "请看[报告](https://example.org/?key=private)。\n```sh\necho private\n```"
        self.brain.answer.return_value = answer
        await self.agent.respond("测试的结论呢")
        self.assertEqual(answer, self.agent.history[-1][1])
        self.assertIn(answer, [m.get("text") for m in self.messages()])
        self.speaker.synthesize.assert_awaited_once_with("请看报告。\n（代码见文字）", local=False)

    async def test_tts_only_gets_the_line(self):
        client = AsyncMock()
        speaker = Speaker(client)
        speaker.provider = "gemini"
        client.aio.models.generate_content.side_effect = ValueError()
        with patch("speech.windows_speech", AsyncMock(return_value=b"ab")):
            await speaker.synthesize("今天很开心。")
        self.assertEqual("今天很开心。", client.aio.models.generate_content.await_args.kwargs["contents"])

    async def test_empty_promise(self):
        self.brain.answer.return_value = "<think>内部推理</think>台词：好的，我这就去做！"
        await self.agent.respond("帮我检查项目")
        self.assertIn("没有启动", self.agent.history[-1][1])
        self.assertNotIn("内部推理", self.agent.history[-1][1])

    async def test_tool_outcome_survives_bad_followup(self):
        async def call(history, text, facts, execute):
            result = await execute("run_codex_task", {"prompt": "检查项目"})
            if result["exit_code"]:
                return "我已经完成了"
            raise TimeoutError()

        self.brain.answer.side_effect = call
        for code, expected in [(0, "已执行"), (1, "执行失败")]:
            self.agent.execute = AsyncMock(return_value={"exit_code": code, "stdout": "test"})
            await self.agent.respond("帮我检查项目")
            self.agent.execute.assert_awaited_once()
            self.assertIn(expected, self.agent.history[-1][1])

    async def test_tts_failure_keeps_text(self):
        self.brain.answer.return_value = "收到啦"
        self.speaker.synthesize.side_effect = RuntimeError()
        await self.agent.respond("测试")
        self.assertIn("收到啦", [m.get("text") for m in self.messages()])
        self.assertEqual("idle", self.messages()[-1]["state"])

    async def test_local_tts_bypasses_cloud(self):
        client = AsyncMock()
        with patch("speech.windows_speech", new_callable=AsyncMock, return_value=b"ab"):
            self.assertEqual(b"ab", await Speaker(client).synthesize("查看记忆", local=True))
            client.aio.models.generate_content.assert_not_awaited()

    async def test_picture_turn_is_isolated_and_spoken_locally(self):
        self.agent.history.append(("user", "private"))
        self.memory.command("记住隐私")
        self.brain.describe.return_value = "电脑在桌面右边。"
        jpeg = b"\xff\xd8\xff\xdb\xff\xd9"
        await self.agent.inspect_image(dict(jpeg=base64.b64encode(jpeg).decode(), question="电脑在哪？"))
        self.brain.describe.assert_awaited_once_with(jpeg, "电脑在哪？")
        self.brain.answer.assert_not_awaited()
        self.speaker.synthesize.assert_awaited_once_with("电脑在桌面右边。", local=True)
        self.assertEqual([("user", "private")], list(self.agent.history))
        self.assertEqual(["隐私"], self.memory.facts())
        self.assertEqual("idle", self.messages()[-1]["state"])

    async def test_reject_invalid_images_and_unsupported_mode(self):
        for data in ({}, {"jpeg": "bad!"}, {"jpeg": "AAAA"}, {"jpeg": "x"*1400001}):
            await self.agent.inspect_image(dict(data, question="描述场景"))
        self.brain.describe.assert_not_awaited()
        self.agent.brain = None
        await self.agent.inspect_image({"jpeg": "/9j//9k=", "question": "描述场景"})
        self.assertIn("未配置", self.messages()[-1]["text"])
        self.speaker.synthesize.assert_not_awaited()

    async def test_image_websocket_round_trip_never_runs_pc_tools(self):
        import websockets
        self.brain.model = "fixture-vision"
        self.brain.describe.return_value = "左边是盆栽，右边是电脑。"
        execute = AsyncMock()

        async def session(ws):
            agent = AgentSession(ws, self.root, self.brain, self.speaker, None, self.memory, execute)
            await agent.handle_client_messages()

        async with asyncio.timeout(4), websockets.serve(session, "127.0.0.1", 0, max_size=MAX_MESSAGE_BYTES) as server:
            port = server.sockets[0].getsockname()[1]
            async with websockets.connect(f"ws://127.0.0.1:{port}") as socket:
                await socket.send('{"type":"start"}')
                status = json.loads(await socket.recv())
                self.assertEqual("fixture-vision", status["vision_model"])
                # Large enough to exercise framing without using a personal image.
                payload = b"\xff\xd8\xff" + bytes(820000) + b"\xff\xd9"
                await socket.send(json.dumps(dict(type="image", question="左右有什么？",
                                                   jpeg=base64.b64encode(payload).decode())))
                frames = []
                while True:
                    frame = json.loads(await socket.recv())
                    frames.append(frame)
                    if frame.get("state") == "idle":
                        break
                await socket.send('{"type":"stop"}')
        self.assertIn("左边是盆栽，右边是电脑。", [f.get("text") for f in frames])
        self.brain.describe.assert_awaited_once_with(payload, "左右有什么？")
        self.brain.answer.assert_not_awaited()
        execute.assert_not_awaited()

    async def test_vision_adapters_do_not_offer_tools(self):
        client = AsyncMock()
        brain = Brain(client, "private", [])
        brain.endpoint = ""
        client.aio.models.generate_content.return_value.text = "桌面"
        image = b"\xff\xd8\xff\xd9"
        self.assertEqual("桌面", await brain.describe(image, "位置"))
        call = client.aio.models.generate_content.await_args.kwargs
        self.assertIsNone(call["config"].tools)
        self.assertEqual(image, call["contents"][0].inline_data.data)
        brain.endpoint = "http://localhost/v1/chat/completions"
        response = httpx.Response(200, request=httpx.Request("POST", brain.endpoint),
                                  json={"choices": [{"message": {"content": "电脑"}}]})
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=response) as post:
            self.assertEqual("电脑", await brain.describe(image, "位置"))
        body = post.await_args.kwargs["json"]
        self.assertNotIn("tools", body)
        self.assertNotIn("private", str(body))
        self.assertEqual("image_url", body["messages"][1]["content"][1]["type"])

    async def test_chat_completions_round_trip(self):
        install_extensions()
        with patch.dict("os.environ", {"NAIWA_LLM_URL": "http://localhost/v1/chat/completions",
                                       "NAIWA_LLM_MODEL": "local"}):
            brain = Brain(None, "assistant", tool_declarations())
        call = {"id": "1", "type": "function", "function": {"name": "local_time", "arguments": "{}"}}
        responses = [{"role": "assistant", "tool_calls": [call]}, {"role": "assistant", "content": "时间已查询"}]

        async def post(url, json):
            self.assertEqual("local", json["model"])
            if len(responses) == 1:
                self.assertIn("local_time", json["messages"][-1]["content"])
            return httpx.Response(200, request=httpx.Request("POST", url),
                                  json={"choices": [{"message": responses.pop(0)}]})

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, side_effect=post):
            answer = await brain.answer([], "时间", [], self.agent.run_tool)
        self.assertEqual("时间已查询", answer)
        self.assertEqual([], responses)

    def test_prepare_pcm_fades_edges_strips_wav_and_pads_silence(self):
        raw = (12000).to_bytes(2, "little", signed=True) * 2400  # 100 ms DC step
        fmt = struct.pack("<HHIIHH", 1, 1, 24000, 48000, 2, 16)
        body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt
        body += b"data" + struct.pack("<I", len(raw)) + raw
        body += b"C2PA" + struct.pack("<I", 7708) + bytes([127]) * 7708
        wav = b"RIFF" + struct.pack("<I", len(body)) + body
        self.assertEqual(raw, strip_wav_header(wav))
        self.assertEqual(raw * 2, strip_wav_header(wav * 2))
        with self.assertRaises(ValueError):
            strip_wav_header(wav[:-1])
        with self.assertRaises(ValueError):
            strip_wav_header(wav[:24] + struct.pack("<I", 16000) + wav[28:])
        shaped = prepare_pcm_for_playback(wav, sample_rate=24000, fade_in_ms=15, fade_out_ms=25, tail_silence_ms=60)
        # Starts and ends cleanly at zero, with 60 ms trailing silence
        self.assertEqual(0, int.from_bytes(shaped[:2], "little", signed=True))
        self.assertEqual(bytes(24000 * 60 // 1000 * 2), shaped[len(raw):])
        self.assertEqual(0, int.from_bytes(shaped[len(raw) - 2:len(raw)], "little", signed=True))
        # Midpoint stays at full amplitude
        mid = len(raw) // 2
        mid -= mid % 2
        self.assertEqual(12000, int.from_bytes(shaped[mid:mid + 2], "little", signed=True))

    def test_live_odd_packets_match_single_packet_and_reset(self):
        raw = bytes(range(256)) * 20
        live = LivePcm()
        actual = b"".join(live.feed(raw[i:i+301]) for i in range(0, len(raw), 301))
        expected = prepare_pcm_for_playback(raw, fade_out_ms=0, tail_silence_ms=0)
        self.assertEqual(expected, actual)
        self.assertEqual(make_tail_ramp(-2), live.finish())
        self.assertEqual(b"", live.finish())
        self.assertEqual(expected, live.feed(raw))

    def test_make_tail_ramp_decays_to_zero(self):
        tail = make_tail_ramp(10000, sample_rate=24000, ramp_ms=10, tail_silence_ms=20)
        self.assertEqual(10000, int.from_bytes(tail[:2], "little", signed=True))
        self.assertEqual(0, int.from_bytes(tail[-2:], "little", signed=True))
