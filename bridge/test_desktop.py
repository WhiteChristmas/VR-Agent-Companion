import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from agent import AgentSession
from desktop_host import Desktop, ObservedSocket
from jobs import CodexJobs
from memory import Memory


class DesktopTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        self.memory = Memory(path / "db", path)
        self.jobs = CodexJobs()
        self.desktop = Desktop("127.0.0.1")
        self.runtime = SimpleNamespace(memory=self.memory, jobs=self.jobs,
                                       speaker=SimpleNamespace(provider="windows", client=None),
                                       recognizer=None, brain=SimpleNamespace(model="local"))
        self.publish = self.enterContext(patch("desktop_host.publish"))
        self.desktop.listening(self.runtime)

    def test_memory_sharing_and_delete(self):
        self.desktop.command(dict(type="remember", text="中文内容"))
        self.desktop.command(dict(type="share", enabled=False))
        self.assertFalse(self.memory.sharing())
        self.assertEqual([], self.memory.model_facts())
        self.assertEqual(["中文内容"], self.memory.facts())
        self.desktop.command(dict(type="forget", text="中文内容"))
        self.assertEqual([], self.memory.facts())

    def test_runtime_override_does_not_enable_unconfigured_cloud(self):
        with patch.dict(os.environ):
            self.desktop.command(dict(type="tune", voice="gemini", model="test", preset="test"))
            self.assertEqual("windows", self.runtime.speaker.provider)
            self.assertEqual("test", self.runtime.brain.model)

    async def test_no_binary_audio_on_control_pipe(self):
        ws = AsyncMock()
        ws.remote_address = ("127.0.0.1", 9999)
        socket = ObservedSocket(ws)
        self.publish.reset_mock()
        await socket.send(b"audio")
        self.publish.assert_not_called()
        await socket.send(json.dumps(dict(type="transcript", text="hello")))
        self.publish.assert_called_once_with(type="transcript", text="hello", peer="127.0.0.1")
        self.assertEqual(2, ws.send.await_count)

    async def test_cancel_disconnected_codex_job(self):
        started = asyncio.Event()

        async def execute(*args, **kwargs):
            started.set()
            await asyncio.Future()

        agent = AgentSession(AsyncMock(), Path.cwd(), None, None, None, self.memory, execute, self.jobs)
        task = asyncio.create_task(agent.run_tool("run_codex_task", {}))
        await asyncio.wait_for(started.wait(), 2)
        self.jobs.detach(agent)
        key = next(iter(self.jobs.active))
        self.desktop.command(dict(type="cancel", id=key))
        result = await asyncio.wait_for(task, 2)
        self.assertTrue(result["cancelled"])
        self.assertEqual("cancelled", self.publish.call_args.kwargs["status"])

    async def test_cli_stream_correlates_with_job_but_never_goes_to_headset(self):
        async def execute(name, args, root, on_progress, on_cli):
            on_cli("stdout", "desktop-only")
            await on_progress("执行中")
            return {"stdout": "ok"}

        ws = AsyncMock()
        agent = AgentSession(ws, Path.cwd(), None, None, None, self.memory, execute, self.jobs)
        await agent.run_tool("run_codex_task", {})
        calls = [call.kwargs for call in self.publish.call_args_list]
        line, = [event for event in calls if event["type"] == "cli"]
        self.assertEqual("desktop-only", line["line"])
        self.assertEqual(line["id"], calls[-1]["id"])
        self.assertNotIn("desktop-only", str(ws.send.await_args_list))
