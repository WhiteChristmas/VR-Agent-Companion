"""Unit tests for the PC Gemini Live bridge server helpers."""

import asyncio
import sys
import json
from types import SimpleNamespace
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import server
import workspace_tools


class VoiceRecoveryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = MagicMock()
        self.ws = AsyncMock()
        self.bridge = server.BridgeSession(self.ws, self.client, Path.cwd())
        self.addAsyncCleanup(self.bridge.close_live)

    def states(self):
        return [json.loads(call.args[0])["state"] for call in self.ws.send.await_args_list]

    async def test_voice_failure_is_bounded_and_can_restart(self):
        self.client.aio.live.connect.return_value.__aenter__.side_effect = OSError("offline")
        with patch("server.asyncio.sleep", new_callable=AsyncMock):
            await self.bridge.start_live()
            await self.bridge.live_task
            self.assertEqual(4, self.client.aio.live.connect.call_count)
            self.assertEqual("voice_error", self.states()[-1])
            self.assertNotIn("disconnected", self.states())
            await self.bridge.start_live()
            await self.bridge.live_task
            self.assertEqual(8, self.client.aio.live.connect.call_count)

    async def test_goaway_reconnects_without_cancelling_pc_work(self):
        online = asyncio.Event()
        async def expired():
            yield SimpleNamespace(session_resumption_update=SimpleNamespace(resumable=True, new_handle="example"))
            yield SimpleNamespace(go_away=True)

        async def working():
            online.set()
            await asyncio.Future()
            yield None

        first, second = MagicMock(), MagicMock()
        first.__aenter__.return_value.receive = expired
        second.__aenter__.return_value.receive = working
        self.client.aio.live.connect.side_effect = [first, second]
        job = asyncio.create_task(asyncio.Event().wait())
        self.bridge.tool_tasks.add(job)
        await self.bridge.start_live()
        await asyncio.wait_for(online.wait(), 4)
        self.assertFalse(job.done())
        self.assertEqual("example", self.client.aio.live.connect.call_args.kwargs["config"].session_resumption.handle)
        self.assertEqual(["connecting", "connected", "connecting", "connected"], self.states())
        await self.bridge.close_live()
        self.assertTrue(job.cancelled())
        self.assertIsNone(self.bridge.session)
        second.__aexit__.assert_awaited_once()


class BridgeHelpersTest(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path(__file__).resolve().parent.parent

    def test_resolve_workspace_path_blocks_escape(self) -> None:
        with self.assertRaises(ValueError):
            workspace_tools.resolve_workspace_path(self.workspace, "../../Windows/System32")

    def test_naiwa_voice(self) -> None:
        for setting, expected in [("", "Puck"), (" Kore ", "Kore")]:
            with patch.dict("os.environ", {"NAIWA_VOICE": setting}):
                config = server.build_live_config()
                self.assertIn("奶蛙", config.system_instruction.parts[0].text)
                self.assertEqual("zh-CN", config.speech_config.language_code)
                self.assertEqual(expected, config.speech_config.voice_config.prebuilt_voice_config.voice_name)

    def test_codex_dispatch(self) -> None:
        config = server.build_live_config()
        names = [fn.name for fn in config.tools[0].function_declarations]
        self.assertIn("run_codex_task", names)
        with patch("workspace_tools.shutil.which", return_value="codex.exe"), patch("workspace_tools.run_streaming_subprocess") as run:
            asyncio.run(workspace_tools.execute_tool("run_codex_task", {"prompt": "修复测试"}, self.workspace))
            run.assert_awaited_once_with(
                ["codex.exe", "exec", "--json", "--sandbox", "workspace-write", "-"],
                self.workspace, 180, "Codex", on_progress=None, codex_prompt="修复测试", on_cli=None,
            )

    def test_codex_jsonl_and_utf8_stdin(self) -> None:
        script = """
import json, sys
prompt = sys.stdin.buffer.read().decode('utf-8')
for text in ['initial', prompt]:
    print(json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': text}}))
"""
        result = asyncio.run(workspace_tools.run_streaming_subprocess(
            [sys.executable, "-c", script], self.workspace, 10, "test", codex_prompt="--检查\n测试"
        ))
        self.assertEqual({"exit_code": 0, "stdout": "--检查\n测试", "stderr": ""}, result)

    def test_codex_progress_and_failure(self) -> None:
        state = {}
        line = '{"type":"item.started","item":{"type":"command_execution","command":"git status"}}'
        self.assertIn("git status", workspace_tools._format_codex_event(line, state))
        workspace_tools._format_codex_event('{"type":"turn.failed","error":{"message":"login required"}}', state)
        self.assertEqual("login required", state["error"])

    def test_cli_preserves_fast_output_on_private_pipe_only(self):
        script = """
import json,sys
sys.stdin.buffer.read()
print("diagnostic", file=sys.stderr)
print(json.dumps(dict(type="item.completed",item=dict(type="command_execution",exit_code=0,
    command="echo test", aggregated_output="private-output"*900))))
print(json.dumps(dict(type="item.completed",item=dict(type="agent_message",text="done"))))
"""
        lines = []
        result = asyncio.run(workspace_tools.run_streaming_subprocess(
            [sys.executable, "-c", script], self.workspace, 10, "Codex", codex_prompt="test",
            on_cli=lambda stream, line: lines.append((stream, line))))
        self.assertEqual("launch", lines[0][0])
        self.assertEqual(("exit", "0"), lines[-1])
        self.assertIn(("stderr", "diagnostic"), lines)
        stdout = [json.loads(line) for stream, line in lines if stream == "stdout"]
        self.assertEqual("private-output"*900, stdout[0]["item"]["aggregated_output"])
        self.assertEqual("done", result["stdout"])

    def test_codex_skips_oversized_lines_and_reads_final_unterminated_reply(self):
        script = """
import json, sys
sys.stdin.buffer.read()
for pipe in (sys.stdout, sys.stderr):
    print("x" * (8 * 1024 * 1024 + 100), file=pipe)
print("diagnostic", file=sys.stderr)
print(json.dumps(dict(type="item.completed",item=dict(type="agent_message",text="done"))), end="")
"""
        lines = []
        result = asyncio.run(workspace_tools.run_streaming_subprocess(
            [sys.executable, "-c", script], self.workspace, 15, "Codex", codex_prompt="test",
            on_cli=lambda stream, line: lines.append((stream, line))))
        self.assertEqual({"exit_code": 0, "stdout": "done", "stderr": "diagnostic"}, result)
        warnings = [line for stream, line in lines if stream == "system"]
        self.assertEqual(2, len(warnings))
        self.assertTrue(all(any(pipe in msg for msg in warnings) for pipe in ("stdout", "stderr")))
        self.assertEqual(1, sum(stream == "stdout" for stream, _ in lines))
        self.assertEqual(("exit", "0"), lines[-1])

    def test_oversized_final_event_does_not_reuse_earlier_reply(self):
        script = """
import json, sys
sys.stdin.buffer.read()
print(json.dumps(dict(type="item.completed",item=dict(type="agent_message",text="earlier"))))
print("x" * (8 * 1024 * 1024 + 1), end="")
"""
        result = asyncio.run(workspace_tools.run_streaming_subprocess(
            [sys.executable, "-c", script], self.workspace, 15, "Codex", codex_prompt="test"))
        self.assertNotEqual(0, result["exit_code"])
        self.assertEqual("", result["stdout"])
        self.assertIn("stdout", result["stderr"])

    def test_codex_runtime_failure_overrides_successful_cli_exit(self):
        script = """
import json,sys
sys.stdin.buffer.read()
print(json.dumps(dict(type="item.completed",item=dict(type="command_execution",exit_code=-1,
    status="failed", aggregated_output="app runtime provisioning service is unavailable"))))
print(json.dumps(dict(type="item.completed",item=dict(type="agent_message",text="not executed"))))
"""
        result = asyncio.run(workspace_tools.run_streaming_subprocess(
            [sys.executable, "-c", script], self.workspace, 10, "Codex", codex_prompt="test"))
        self.assertNotEqual(0, result["exit_code"])
        self.assertIn("未能启动", result["stderr"])

    def test_list_workspace_files_returns_root_entries(self) -> None:
        result = asyncio.run(workspace_tools.execute_tool("list_workspace_files", {"relative_dir": "."}, self.workspace))
        self.assertIn("entries", result)
        self.assertIn("AGENTS.md", result["entries"])

    def test_run_dev_command_blocks_destructive_pattern(self) -> None:
        result = asyncio.run(workspace_tools.execute_tool("run_dev_command", {"command": "shutdown /s /t 0"}, self.workspace))
        self.assertIn("error", result)

    def test_run_dev_command_allows_powershell_format_flags(self) -> None:
        result = asyncio.run(
            workspace_tools.execute_tool("run_dev_command", {"command": "Get-Date -Format 'yyyy-MM-dd'"}, self.workspace)
        )
        self.assertEqual(0, result.get("exit_code"))
        self.assertRegex(result.get("stdout", ""), r"^\d{4}-\d{2}-\d{2}$")
        self.assertTrue(workspace_tools.is_destructive_command("format c: /fs:ntfs"))
        self.assertFalse(workspace_tools.is_destructive_command("pico-cli device list --format json"))

    def test_streaming_progress_callback_receives_updates(self) -> None:
        updates: list[str] = []

        async def collect(msg: str) -> None:
            updates.append(msg)

        result = asyncio.run(
            workspace_tools.execute_tool(
                "run_dev_command",
                {"command": "Write-Output 'step1'; Start-Sleep -Milliseconds 900; Write-Output 'step2'"},
                self.workspace,
                on_progress=collect,
            )
        )
        self.assertEqual(0, result.get("exit_code"))
        self.assertTrue(any("step1" in item for item in updates))


if __name__ == "__main__":
    unittest.main()
