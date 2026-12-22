"""Private line-delimited IPC for the Windows tray app. No management socket."""
import asyncio
import contextlib
import json
import os
import shutil
import sys
import threading
from pathlib import Path

from dotenv import load_dotenv

from server import BRIDGE_DIR, DEFAULT_WORKSPACE, serve


def publish(**event):
    print("@vr " + json.dumps(event, ensure_ascii=True), flush=True)


def cli_line(key, stream, line):
    # Private process pipe only. Never send this data through a headset socket.
    publish(type="cli", id=key, stream=stream, line=line)


class ObservedSocket:
    cli = staticmethod(cli_line)

    def __init__(self, socket):
        self.socket = socket
        self.peer = str(socket.remote_address[0])

    def __aiter__(self):
        return self.socket.__aiter__()

    def __getattr__(self, name):
        return getattr(self.socket, name)

    async def send(self, payload):
        if isinstance(payload, str):
            event = json.loads(payload)
            # The job observer covers Codex even when its headset disconnects.
            tracked = (event.get("type") == "tool" and event.get("name") == "run_codex_task"
                       and os.getenv("NAIWA_MODE", "agent").lower() != "live")
            if not tracked and event.get("type") in ("transcript", "pet", "tool", "status"):
                publish(**event, peer=self.peer)
        await self.socket.send(payload)


class Desktop:
    def __init__(self, host):
        self.host = host
        self.runtime = None

    def observe(self, ws):
        return ObservedSocket(ws)

    def disconnected(self, ws):
        publish(type="offline", peer=ws.peer)

    def listening(self, runtime):
        self.runtime = runtime
        if runtime:
            runtime.jobs.cli = cli_line
            runtime.jobs.observer = lambda job: publish(
                type="tool", name="run_codex_task", id=job.key, summary=job.summary, status=job.status)
        publish(type="listening", address=self.host + ":8765",
                model=(runtime.brain.model if runtime.brain else "本地指令") if runtime else "Gemini Live",
                asr=("SenseVoice" if runtime.recognizer else "仅文字") if runtime else "Gemini Live",
                voice=runtime.speaker.provider if runtime else "Gemini Live",
                codex=bool(shutil.which("codex")), memory=bool(runtime),
                configurable=bool(runtime and runtime.brain),
                gemini=bool(runtime and runtime.speaker.client),
                preset=os.getenv("NAIWA_VOICE", "").strip() or "Puck")

    def command(self, data):
        if not self.runtime:
            return
        kind = data.get("type")
        if kind == "cancel":
            job = self.runtime.jobs.active.get(data.get("id"))
            if job:
                job.cancel()
        elif kind == "tune":
            speaker = self.runtime.speaker
            provider = data.get("voice")
            if provider in ("off", "windows") or (provider == "gemini" and speaker.client):
                speaker.provider = provider
            for key, value in (("preset", data.get("preset")), ("model", data.get("model"))):
                if isinstance(value, str) and 0 < len(value.strip()) <= 128 and value.isprintable():
                    if key == "preset":
                        os.environ["NAIWA_VOICE"] = value.strip()
                    elif self.runtime.brain:
                        self.runtime.brain.model = value.strip()
            self.listening(self.runtime)
        elif kind in ("facts", "remember", "forget", "share"):
            memory = self.runtime.memory
            note = str(data.get("text", "")).strip()
            if kind in ("remember", "forget") and 1 <= len(note) <= 200:
                memory.command(("/remember " if kind == "remember" else "/forget ") + note)
            if kind == "share":
                memory.command("恢复记忆" if data.get("enabled") is True else "暂停记忆")
            publish(type="facts", items=memory.facts(), sharing=memory.sharing())


async def main():
    load_dotenv(BRIDGE_DIR / ".env")
    desktop = Desktop(sys.argv[1])
    workspace = Path(os.getenv("PICO_WORKSPACE_ROOT", str(DEFAULT_WORKSPACE))).resolve()
    service = asyncio.create_task(serve(desktop.host, 8765, workspace, desktop))

    loop = asyncio.get_running_loop()
    lines = asyncio.Queue()

    def pump():
        while line := sys.stdin.buffer.raw.readline():
            loop.call_soon_threadsafe(lines.put_nowait, line)
        loop.call_soon_threadsafe(lines.put_nowait, None)

    threading.Thread(target=pump, daemon=True).start()

    async def read_commands():
        while line := await lines.get():
            data = json.loads(line)
            if data["type"] == "stop":
                return
            try:
                desktop.command(data)
            except Exception as exc:
                publish(type="warning", message=type(exc).__name__)

    reader = asyncio.create_task(read_commands())
    try:
        await asyncio.wait((reader, service), return_when=asyncio.FIRST_COMPLETED)
        if service.done():
            await service
        else:
            await reader
    except (Exception, SystemExit) as exc:
        publish(type="warning", message="启动失败，请检查端口和模型配置。 " + type(exc).__name__)
    finally:
        service.cancel()
        reader.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await service


if __name__ == "__main__":
    asyncio.run(main())
