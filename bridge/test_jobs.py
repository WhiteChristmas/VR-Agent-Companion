import asyncio
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import websockets

from agent import AgentSession
from jobs import CodexJobs, Job
from vr_console import Console


class ConsoleHistoryTest(unittest.TestCase):
    def test_large_command_keeps_failure_detail_after_turn_and_exit(self):
        console = Console()
        item = dict(type="command_execution", aggregated_output="x" * 200000 + "\n编译失败 🔧",
                    exit_code=1, status="failed")
        console.record("stdout", json.dumps(dict(type="item.completed", item=item)))
        console.record("stdout", '{"type":"turn.completed"}')
        console.record("exit", "1")
        tail = console.read("console")
        self.assertIn("较早输出已省略", tail)
        self.assertIn("编译失败 🔧\n命令退出码 1", tail)
        self.assertTrue(tail.endswith("CLI 退出码 1"))
        self.assertTrue(console.read("stdout").endswith('{"type":"turn.completed"}'))

    def test_stderr_matches_bounded_tail_across_repeated_evictions(self):
        console = Console()
        console.LIMIT = 16
        lines = []
        for line in ["a" * 30, "B", "中文", "", "0123456789", "C", "D" * 16, "E"]:
            lines.append(line)
            console.record("stderr", line)
            self.assertEqual("\n".join(lines)[-15:], console.read("stderr").split("\n", 1)[1])
            self.assertEqual(16, console.sizes["stderr"])
        self.assertEqual("", console.read("console"))


class ConsolePollingTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_changed_views_are_sent(self):
        jobs = CodexJobs()
        owner = SimpleNamespace(console_session=object(), emit=AsyncMock())
        job = Job("a" * 32, asyncio.current_task(), owner, reader=owner.console_session)
        jobs.active[job.key] = job
        job.console.record("stdout", '{"type":"turn.started"}')
        request = dict(type="cli_read", id=job.key, mode="console", version=-1)
        await jobs.control(owner, request)
        request["version"] = owner.emit.await_args.kwargs["version"]
        owner.emit.reset_mock()
        job.console.record("stderr", "warning")
        job.console.record("stdout", '{"type":"thread.started"}')
        await jobs.control(owner, request)
        owner.emit.assert_not_awaited()
        job.console.record("exit", "0")
        await jobs.control(owner, request)
        self.assertIn("CLI 退出码 0", owner.emit.await_args.kwargs["text"])


class RecoveryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.jobs = CodexJobs()
        self.started = asyncio.Event()
        self.finish = asyncio.Event()
        self.cancelled = asyncio.Event()

        async def execute(name, args, root, on_progress, on_cli):
            on_cli("stderr", "diagnostic")
            self.started.set()
            try:
                await self.finish.wait()
                await on_progress("正在检查结果")
                return {"stdout": "验证结束"}
            except asyncio.CancelledError:
                self.cancelled.set()
                raise

        self.execute = AsyncMock(side_effect=execute)

        async def connect(socket):
            agent = AgentSession(socket, Path.cwd(), None, None, None, None, self.execute, self.jobs)
            # Start a test double only on the initial socket.
            if socket.request.path == "/initial":
                agent.turn = asyncio.create_task(agent.run_tool("run_codex_task", {}))
            try:
                await agent.handle_client_messages()
            except websockets.ConnectionClosed:
                pass

        self.server = await websockets.serve(connect, "127.0.0.1", 0)
        self.url = f"ws://127.0.0.1:{self.server.sockets[0].getsockname()[1]}"

    async def asyncTearDown(self):
        self.finish.set()
        self.server.close()
        await self.server.wait_closed()

    async def tool(self, socket, status):
        async with asyncio.timeout(3):
            async for frame in socket:
                data = json.loads(frame)
                if data["type"] == "tool" and data["status"] == status:
                    return data
        self.fail("No task event")

    async def detach(self):
        async with websockets.connect(self.url + "/initial") as socket:
            await socket.send('{"type":"start"}')
            key = (await self.tool(socket, "running"))["id"]
            await asyncio.wait_for(self.started.wait(), 2)
            socket.transport.abort()
        async with asyncio.timeout(2):
            while self.jobs.active[key].owner is not None:
                await asyncio.sleep(.01)
        return key

    async def test_resume_running_and_finished_without_replay(self):
        key = await self.detach()
        start = json.dumps(dict(type="start", resume_tasks=[key, key]))
        async with websockets.connect(self.url) as socket:
            await socket.send(start)
            self.assertEqual(key, (await self.tool(socket, "running"))["id"])
            self.finish.set()
            done = await self.tool(socket, "done")
            self.assertIn("验证结束", done["summary"])
        async with websockets.connect(self.url) as socket:
            await socket.send(start)
            self.assertIn("已恢复", (await self.tool(socket, "done"))["summary"])
        self.execute.assert_awaited_once()

    async def test_console_read_and_cancel_are_session_scoped(self):
        async with websockets.connect(self.url + "/initial") as owner, websockets.connect(self.url) as other:
            for socket in (owner, other):
                await socket.send('{"type":"start"}')
            key = (await self.tool(owner, "running"))["id"]
            await self.started.wait()
            read = json.dumps(dict(type="cli_read", id=key, mode="stderr"))
            stop = json.dumps(dict(type="cli_cancel", id=key))

            async def page(socket):
                async with asyncio.timeout(2):
                    async for raw in socket:
                        event = json.loads(raw)
                        if event["type"] == "cli":
                            return event

            await other.send(stop)
            self.assertEqual(-2, (await page(other))["version"])
            await other.send(read)
            self.assertNotIn("diagnostic", (await page(other))["text"])
            self.assertFalse(self.cancelled.is_set())
            await owner.send(read)
            self.assertEqual("diagnostic", (await page(owner))["text"])
            await owner.send(stop)
            self.assertIn("停止", (await self.tool(owner, "cancelled"))["summary"])
            self.assertTrue(self.cancelled.is_set())

    async def test_restore_finished_logs_without_task_replay(self):
        key = await self.detach()
        self.finish.set()
        async with asyncio.timeout(2):
            while key not in self.jobs.finished:
                await asyncio.sleep(.01)
        missing = "0" * 32
        async with websockets.connect(self.url) as socket, asyncio.timeout(3):
            await socket.send(json.dumps(dict(type="start", resume_consoles=[key, key, missing, None])))
            await socket.send(json.dumps(dict(type="cli_read", id=key, mode="stderr")))
            access = None
            while True:
                event = json.loads(await socket.recv())
                self.assertNotEqual("tool", event["type"])
                if event["type"] == "console_access":
                    access = event
                if event["type"] == "cli":
                    self.assertEqual("diagnostic", event["text"])
                    break
            self.assertEqual([key, missing], access["requested"])
            self.assertEqual([key], access["available"])
        self.execute.assert_awaited_once()

    async def test_finished_console_after_reconnect(self):
        key = await self.detach()
        self.finish.set()
        async with asyncio.timeout(2):
            while key not in self.jobs.finished:
                await asyncio.sleep(.01)
        async with websockets.connect(self.url) as socket:
            await socket.send(json.dumps(dict(type="start", resume_tasks=[key])))
            self.assertTrue((await self.tool(socket, "done"))["cli"])
            await socket.send(json.dumps(dict(type="cli_read", id=key, mode="stderr")))
            async with asyncio.timeout(2):
                while True:
                    data = json.loads(await socket.recv())
                    if data["type"] == "cli":
                        self.assertEqual("diagnostic", data["text"])
                        break
        self.execute.assert_awaited_once()

    async def test_disconnect_then_finish_offline(self):
        key = await self.detach()
        self.finish.set()
        async with asyncio.timeout(2):
            while key not in self.jobs.finished:
                await asyncio.sleep(.01)
        async with websockets.connect(self.url) as socket:
            await socket.send(json.dumps(dict(type="start", resume_tasks=[key])))
            self.assertEqual(key, (await self.tool(socket, "done"))["id"])
        self.execute.assert_awaited_once()

    async def test_unknown_task_does_not_start_work(self):
        async with websockets.connect(self.url) as socket:
            await socket.send(json.dumps(dict(type="start", resume_tasks=["0" * 32])))
            self.assertIn("未重新执行", (await self.tool(socket, "unknown"))["summary"])
        self.execute.assert_not_awaited()

    async def test_connection_lost_after_task_id_before_working_pose(self):
        ws = AsyncMock()
        ws.send.side_effect = [None, OSError("lost after task ID"), OSError("still offline")]
        agent = AgentSession(ws, Path.cwd(), None, None, None, None, self.execute, self.jobs)
        self.finish.set()
        result = await agent.run_tool("run_codex_task", {})
        self.assertEqual({"stdout": "验证结束"}, result)
        key = json.loads(ws.send.await_args_list[0].args[0])["id"]
        self.assertEqual(2, ws.send.await_count)
        async with websockets.connect(self.url) as socket:
            await socket.send(json.dumps(dict(type="start", resume_tasks=[key])))
            done = await self.tool(socket, "done")
            self.assertIn("验证结束", done["summary"])
        self.execute.assert_awaited_once()

    async def test_failed_initial_task_id_delivery_does_not_launch_command(self):
        ws = AsyncMock()
        ws.send.side_effect = OSError("lost before task ID")
        agent = AgentSession(ws, Path.cwd(), None, None, None, None, self.execute, self.jobs)
        self.finish.set()
        result = await agent.run_tool("run_codex_task", {})
        self.assertIn("error", result)
        self.execute.assert_not_awaited()

    async def test_stop_cancels_attached_task(self):
        async with websockets.connect(self.url + "/initial") as socket:
            await socket.send('{"type":"start"}')
            await self.tool(socket, "running")
            await socket.send('{"type":"stop"}')
            await asyncio.wait_for(self.cancelled.wait(), 2)
