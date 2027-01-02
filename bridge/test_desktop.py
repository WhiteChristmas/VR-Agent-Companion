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
from speech import Speaker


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

    def test_timing_export_matches_pending_turns_across_two_headsets(self):
        first = self.desktop.observe(SimpleNamespace(remote_address=("127.0.0.1", 1)))
        second = self.desktop.observe(SimpleNamespace(remote_address=("127.0.0.1", 2)))
        self.desktop.command(dict(type="timing_export_start"))
        first.timing(10, 20, 30, turn_id=1)
        self.desktop.command(dict(type="timing_export_arm", sentence=1))
        first.timing(10, 20, 30, turn_id=1, playback=99)
        second.timing(10, 20, 30, turn_id=1)
        self.desktop.command(dict(type="timing_export_arm", sentence=2))
        first.timing(10, 20, 30, turn_id=2)
        first.timing(10, 20, 30, turn_id=2, playback=55)
        second.timing(10, 20, 30, turn_id=1, playback=44)
        events = self.desktop.timing_exporter.events()
        self.assertEqual(
            [(e["connectionId"], e["turnId"], e.get("sentence"), e.get("playback")) for e in events],
            [("c1", 1, 1, None), ("c2", 2, 2, None), ("c2", 2, None, 55), ("c1", 1, None, 44)],
        )

    def test_timing_export_keeps_voice_label_through_typing_and_role_switch(self):
        ws = self.desktop.observe(SimpleNamespace(remote_address=("127.0.0.1", 1)))
        ws.character = "whale"
        exp = self.desktop.timing_exporter
        exp.start()
        exp.arm_sentence(1)
        ws.timing(None, 20, 30, turn_id=1)
        self.assertEqual(exp.events(), [])
        self.assertEqual(self.publish.call_args_list[-2].kwargs["state"]["skipReason"], "text")
        ws.timing(10, 20, 30, turn_id=2)
        self.assertEqual(exp.status()["roleId"], "whale")
        self.assertEqual(exp.events()[0]["roleId"], "whale")
        exp.arm_sentence(2)
        ws.character = "dragon"
        ws.timing(10, 20, 30, turn_id=3)
        self.assertEqual(exp.status()["skipReason"], "role")
        self.assertEqual(exp.status()["armed"]["sentence"], 2)
        ws.timing(10, 20, 30, turn_id=2, playback=44)
        self.assertEqual(exp.status()["ackCount"], 1)
        ws.character = "whale"
        ws.timing(10, 20, 30, turn_id=4)
        self.assertIsNone(exp.status()["skipReason"])
        self.assertEqual([e["turnId"] for e in exp.events()], [2, 2, 4])
        self.assertEqual(exp.stop()["roleId"], "whale")
        self.assertIsNone(exp.reset()["roleId"])

    def test_timing_export_write_error_keeps_recording_for_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.runtime.workspace = Path(tmp)
            self.desktop.command(dict(type="timing_export_start"))
            self.desktop.command(dict(type="timing_export_arm", sentence=1))
            self.desktop.timing_exporter.on_turn_started("a", 1)
            with patch("desktop_host.TimingExporter.export_jsonl", side_effect=PermissionError("private")):
                self.desktop.command(dict(type="timing_export_save"))
            warning = self.publish.call_args.kwargs
            self.assertEqual(warning["type"], "warning")
            self.assertNotIn("private", warning["message"])
            self.desktop.command(dict(type="timing_export_save"))
            state = self.publish.call_args.kwargs["state"]
            self.assertEqual(state["recordedCount"], 1)
            self.assertTrue(Path(state["lastExportPath"]).is_file())

    def test_memory_sharing_and_delete(self):
        self.desktop.command(dict(type="remember", text="中文内容"))
        self.desktop.command(dict(type="share", enabled=False))
        self.assertFalse(self.memory.sharing())
        self.assertEqual([], self.memory.model_facts())
        self.assertEqual(["中文内容"], self.memory.facts())
        self.desktop.command(dict(type="forget", text="中文内容"))
        self.assertEqual([], self.memory.facts())

    def test_runtime_override_does_not_enable_unconfigured_cloud(self):
        # Do not rebuild the process environment. Windows drops empty entries
        # (including Git configuration values) on a clear/update round trip.
        with patch.object(os, "environ", os.environ.copy()):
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
        self.publish.assert_called_once_with(type="transcript", text="hello", character="naiwa", peer="127.0.0.1",
                                             connectionId=socket.connection_id)
        self.assertEqual(2, ws.send.await_count)

    async def test_same_ip_reconnect_identifies_the_socket_that_closed(self):
        ws = AsyncMock()
        ws.remote_address = ("127.0.0.1", 9999)
        old, new = self.desktop.observe(ws), self.desktop.observe(ws)
        self.publish.reset_mock()
        payload = json.dumps(dict(type="status", state="connected"))
        await old.send(payload)
        await new.send(payload)
        self.desktop.disconnected(old)
        ids = [entry.kwargs["connectionId"] for entry in self.publish.call_args_list]
        self.assertNotEqual(ids[0], ids[1])
        self.assertEqual(ids[0], ids[2])
        self.assertEqual("offline", self.publish.call_args.kwargs["type"])
        ws.send.assert_awaited_with(payload)

    async def test_character_update_is_scoped_to_the_headset_connection(self):
        socket = AsyncMock(remote_address=("127.0.0.1", 9999))
        ws = self.desktop.observe(socket)
        payload = json.dumps({"type": "character", "id": "dragon"})
        self.publish.reset_mock()
        await ws.send(payload)
        self.publish.assert_called_once_with(type="character", id="dragon", connectionId=ws.connection_id)
        socket.send.assert_awaited_once_with(payload)

    async def test_preview_is_local_and_does_not_apply_or_fallback(self):
        self.runtime.speaker = speaker = Speaker(AsyncMock())
        speaker.provider = "gemini"
        with patch("desktop_host.installed", return_value=True), \
                patch("speech.windows_speech") as fallback, patch("desktop_host.audition") as play, \
                patch.object(speaker.gpu, "_open", AsyncMock(side_effect=RuntimeError)):
            self.desktop.command(dict(type="audition", voice="cosy", speed="1.1"))
            await self.desktop.preview
            self.assertIn("error", self.publish.call_args.kwargs)
            self.assertEqual(speaker.provider, "gemini")
            self.assertEqual(speaker.speed, 1.0)
            fallback.assert_not_called()
            play.assert_not_called()
            speaker.client.aio.models.generate_content.assert_not_called()

    async def test_windows_audition_only_publishes_metrics(self):
        self.runtime.speaker = Speaker(None)
        with patch("desktop_host.windows_speech", AsyncMock(return_value=b"ab")), \
                patch("desktop_host.audition") as play:
            self.desktop.command(dict(type="audition", voice="windows"))
            await self.desktop.preview
            play.assert_called_once_with(b"ab")
            self.assertEqual(set(self.publish.call_args.kwargs),
                             {"type", "voice", "peak", "seconds", "first", "total"})

    def test_voice_settings_allow_only_installed_models_and_known_presets(self):
        self.runtime.speaker = speaker = Speaker(None)
        with patch("desktop_host.installed", side_effect=lambda name: name == "qwen"):
            self.desktop.command(dict(type="tune", voice="qwen", qwenVoice="serena", speed="1.1"))
            self.desktop.command(dict(type="tune", voice="cosy", qwenVoice="invalid", speed="nan"))
            self.assertEqual((speaker.provider, speaker.preset, speaker.speed), ("qwen", "serena", 1.1))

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
