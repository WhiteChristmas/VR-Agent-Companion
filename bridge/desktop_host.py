"""Private line-delimited IPC for the Windows tray app. No management socket."""
import asyncio
import contextlib
import copy
import io
import json
import os
import shutil
import sys
import threading
import time
import wave
from uuid import uuid4
from pathlib import Path

from dotenv import load_dotenv

from server import BRIDGE_DIR, DEFAULT_WORKSPACE, serve
from codex_detect import detect_codex
from local_voice import ENGINES, PRESETS, PREVIEW, installed
from speech import Speaker, prepare_pcm_for_playback, windows_speech, character_voice, voice_tone


def audition(pcm):
    import winsound
    buf = io.BytesIO()
    with wave.open(buf, "wb") as file:
        file.setparams((1, 2, 24000, 0, "NONE", ""))
        file.writeframes(prepare_pcm_for_playback(pcm))
    winsound.PlaySound(buf.getvalue(), winsound.SND_MEMORY | winsound.SND_NODEFAULT)


def publish(**event):
    print("@vr " + json.dumps(event, ensure_ascii=True), flush=True)


def cli_line(key, stream, line):
    # Private process pipe only. Never send this data through a headset socket.
    publish(type="cli", id=key, stream=stream, line=line)


class ObservedSocket:
    cli = staticmethod(cli_line)

    def __init__(self, socket):
        self.socket = socket
        self.character = "naiwa"
        self.peer = str(socket.remote_address[0])
        self.connection_id = uuid4().hex
        self.device_id = None
        self.device_name = None
        self.host_id = ""
        self.cert_fingerprint = ""

    def timing(self, asr, thinking, synthesis, *, endpoint=None, first_sentence=None,
               send=None, playback=None, turn_id=None, receive_ms=None, write_ms=None):
        stages = (endpoint, asr, thinking, synthesis, send, playback)
        total = sum(v for v in stages if v is not None)
        extra = {}
        if endpoint is not None:
            extra["endpoint"] = endpoint
        if first_sentence is not None:
            extra["firstSentence"] = first_sentence
        if send is not None:
            extra["send"] = send
        if playback is not None:
            extra["playback"] = playback
            extra["audioSource"] = "legacy"
            if receive_ms is not None and write_ms is not None:
                # These are cumulative offsets within playback, not additional stages.
                extra.update(audioSource="audio_track", receiveMs=receive_ms, writeMs=write_ms)
        if turn_id is not None:
            extra["turnId"] = turn_id
        publish(type="timing", connectionId=self.connection_id, asr=asr, thinking=thinking, synthesis=synthesis,
                total=total, **extra)

    def __aiter__(self):
        return self.socket.__aiter__()

    def __getattr__(self, name):
        return getattr(self.socket, name)

    async def send(self, payload):
        if isinstance(payload, str):
            event = json.loads(payload)
            if event.get("type") == "character":
                self.character = event["id"]
                publish(**event)
            if event.get("type") == "transcript":
                event["character"] = self.character
            # The job observer covers Codex even when its headset disconnects.
            tracked = (event.get("type") == "tool" and event.get("name") == "run_codex_task"
                       and os.getenv("NAIWA_MODE", "agent").lower() != "live")
            if not tracked and event.get("type") in ("transcript", "pet", "tool", "status"):
                extra = {"deviceId": self.device_id, "deviceName": self.device_name} if self.device_id else {}
                publish(**event, peer=self.peer, connectionId=self.connection_id, **extra)
        await self.socket.send(payload)


class Desktop:
    def __init__(self, host):
        self.host = host
        self.runtime = None
        self.preview = None
        self.approvals = {}
        self.pairing = None
        self._bg_tasks = set()

    def bind_pairing(self, pairing):
        self.pairing = pairing
        pairing.on_change = self.publish_devices

    def publish_pair(self, **event):
        publish(**event)

    def publish_devices(self):
        if self.pairing is not None:
            publish(type="paired_devices", items=self.pairing.list_devices())

    async def approve(self, ws, name, args, workspace, timeout=60):
        """Only the private Windows IPC reader can resolve a pending decision."""
        if len(self.approvals) >= 8:
            return "电脑待确认请求过多，未执行。"
        request = uuid4().hex
        decision = asyncio.get_running_loop().create_future()
        self.approvals[request] = decision
        closed = asyncio.create_task(ws.wait_closed())
        try:
            dev_id = getattr(ws, "device_id", None)
            extra = {"deviceId": dev_id, "deviceName": getattr(ws, "device_name", None)} if dev_id else {}
            publish(type="approval", id=request, peer=ws.peer, name=name, workspace=str(workspace),
                    arguments=json.dumps(args, ensure_ascii=False, indent=2, allow_nan=False), **extra)
            done, _ = await asyncio.wait((closed, decision), timeout=timeout,
                                         return_when=asyncio.FIRST_COMPLETED)
            if closed.done() or ws.close_code is not None:
                return "连接已断开，未执行。"
            if decision not in done:
                return "电脑确认超时，未执行。"
            return None if decision.result() else "电脑端已拒绝，未执行。"
        finally:
            self.approvals.pop(request, None)
            closed.cancel()
            publish(type="approval_end", id=request)
            await asyncio.gather(closed, return_exceptions=True)

    def observe(self, ws):
        return ObservedSocket(ws)

    def disconnected(self, ws):
        publish(type="offline", peer=ws.peer, connectionId=ws.connection_id)

    def listening(self, runtime, *, tls=False, fingerprint=""):
        self.runtime = runtime
        if runtime:
            runtime.jobs.cli = cli_line
            runtime.speaker.on_fallback = lambda engine: publish(
                type="warning", message=f"{engine} 合成失败，本句改用 Windows 语音。")
            runtime.jobs.observer = lambda job: publish(
                type="tool", name="run_codex_task", id=job.key, summary=job.summary, status=job.status)
        scheme = "wss://" if tls else "ws://"
        codex_info = detect_codex().to_dict()
        publish(type="listening", address=scheme + self.host + ":8765",
                tls=bool(tls), fingerprint=fingerprint or "",
                model=(runtime.brain.model if runtime.brain else "本地指令") if runtime else "Gemini Live",
                asr=("SenseVoice" if runtime.recognizer else "仅文字") if runtime else "Gemini Live",
                voice=runtime.speaker.provider if runtime else "Gemini Live",
                codex=bool(codex_info["available"]), codexInfo=codex_info, memory=bool(runtime),
                configurable=bool(runtime and runtime.brain),
                gemini=bool(runtime and runtime.speaker.client),
                localVoices=[name for name in ENGINES if installed(name)],
                qwenPresets=PRESETS,
                qwenVoice=getattr(runtime.speaker, "preset", "vivian") if runtime else None,
                speed=getattr(runtime.speaker, "speed", 1.0) if runtime else 1.0,
                preset=os.getenv("NAIWA_VOICE", "").strip() or "Puck")
        self.publish_devices()
        if runtime is not None and getattr(runtime, "journal", None) is not None:
            publish(type="task_history", items=runtime.journal.list_recent())
        if runtime is not None and getattr(runtime, "proactive", None) is not None:
            publish(type="proactive_config", config=runtime.proactive.config())

    async def preview_voice(self, speaker):
        line = PREVIEW
        try:
            start = time.monotonic()
            peak = None
            if speaker.provider == "windows":
                raw = await windows_speech(line)
                pcm = await asyncio.to_thread(character_voice, raw, windows=True, tone=voice_tone(line))
                first = time.monotonic()
            else:
                chunks = []
                async for chunk in speaker.neural(line, strict=True):
                    if not chunks:
                        first = time.monotonic()
                    chunks.append(chunk)
                peak = speaker.gpu.peak_mib
                pcm = b"".join(chunks)
            if not pcm:
                raise ValueError("empty preview")
            elapsed = time.monotonic() - start
            await asyncio.to_thread(audition, pcm)
            publish(type="audition", voice=speaker.provider, first=round((first-start)*1000),
                    total=round(elapsed*1000), peak=peak, seconds=round(len(pcm)/48000, 2))
        except Exception:
            publish(type="audition", error="试听失败。请检查本地模型、可用显存和电脑播放设备。")

    def command(self, data):
        kind = data.get("type")
        if kind == "approval_decision":
            decision = self.approvals.get(data.get("id"))
            if decision is not None and not decision.done():
                decision.set_result(data.get("allow") is True)
            return
        if kind == "pair_decision":
            if self.pairing is not None:
                self.pairing.decide(data.get("id"), data.get("allow"))
            return
        if kind == "revoke_device":
            device_id = data.get("deviceId")
            if self.pairing is not None and isinstance(device_id, str):
                task = asyncio.create_task(self.pairing.revoke(device_id))
                self._bg_tasks.add(task)
                task.add_done_callback(self._bg_tasks.discard)
            return
        if kind == "paired_devices":
            self.publish_devices()
            return
        if kind == "check_codex":
            async def probe():
                info = await asyncio.to_thread(detect_codex)
                publish(type="codex_info", info=info.to_dict())
            task = asyncio.create_task(probe())
            self._bg_tasks.add(task)
            task.add_done_callback(self._bg_tasks.discard)
            return
        if not self.runtime:
            return
        if kind == "cancel":
            job = self.runtime.jobs.active.get(data.get("id"))
            if job:
                job.cancel()
        elif kind == "task_history":
            if getattr(self.runtime, "journal", None) is not None:
                publish(type="task_history", items=self.runtime.journal.list_recent())
        elif kind == "continue_task":
            journal = getattr(self.runtime, "journal", None)
            if journal is None:
                return
            task_id = data.get("taskId")
            raw_dev = data.get("deviceId")
            dev_id = raw_dev if isinstance(raw_dev, str) else ""
            if not isinstance(task_id, str) or not task_id:
                publish(type="warning", message="缺少任务 ID，无法准备继续。")
                return
            paired = self.pairing.list_devices() if self.pairing is not None else []
            paired_ids = {item["deviceId"] for item in paired if isinstance(item.get("deviceId"), str)}
            if dev_id and dev_id not in paired_ids:
                publish(type="warning", message="任务所属设备无效，无法准备继续。")
                return
            prepared = journal.prepare_continuation(task_id, device_id=dev_id)
            if prepared is None:
                publish(type="warning", message="未找到可继续的历史任务。")
                return
            publish(type="task_continuation_prepared", task=prepared)
        elif kind == "proactive_config":
            if getattr(self.runtime, "proactive", None) is not None:
                publish(type="proactive_config", config=self.runtime.proactive.config())
        elif kind == "proactive_update":
            policy = getattr(self.runtime, "proactive", None)
            if policy is not None:
                try:
                    cfg = policy.update_config(
                        enabled=data.get("enabled") if "enabled" in data else None,
                        quiet_start=data.get("quietStart") if "quietStart" in data else None,
                        quiet_end=data.get("quietEnd") if "quietEnd" in data else None,
                        daily_limit=data.get("dailyLimit") if "dailyLimit" in data else None,
                        min_interval_sec=data.get("minIntervalSec") if "minIntervalSec" in data else None,
                    )
                    publish(type="proactive_config", config=cfg)
                except ValueError as exc:
                    publish(type="warning", message=str(exc))
        elif kind == "proactive_snooze":
            policy = getattr(self.runtime, "proactive", None)
            if policy is not None:
                try:
                    cfg = policy.snooze(data.get("minutes", 30))
                    publish(type="proactive_config", config=cfg)
                except ValueError as exc:
                    publish(type="warning", message=str(exc))
        elif kind in ("tune", "audition"):
            speaker = self.runtime.speaker
            provider = data.get("voice")
            if kind == "audition":
                if self.preview and not self.preview.done():
                    return
                if provider != "windows" and not installed(provider):
                    publish(type="audition", error="请先安装本地引擎或选择 Windows。")
                    return
                speaker = copy.copy(speaker)
            if installed(provider) or provider in ("off", "windows") or (provider == "gemini" and speaker.client):
                speaker.provider = provider
            if data.get("qwenVoice") in PRESETS:
                speaker.preset = data["qwenVoice"]
            if data.get("speed") in ("0.9", "1", "1.1", "1.2"):
                speaker.speed = float(data["speed"])
            if kind == "audition":
                self.preview = asyncio.create_task(self.preview_voice(speaker))
                return
            if isinstance(speaker, Speaker):
                speaker.gpu.configure(speaker.provider)
            for key, value in (("preset", data.get("preset")), ("model", data.get("model"))):
                if isinstance(value, str) and 0 < len(value.strip()) <= 128 and value.isprintable():
                    if key == "preset":
                        os.environ["NAIWA_VOICE"] = value.strip()
                    elif self.runtime.brain:
                        self.runtime.brain.model = value.strip()
            self.listening(self.runtime)
        elif kind in ("facts", "remember", "forget", "edit_fact", "share",
                      "share_preview", "share_confirm", "share_revoke"):
            memory = self.runtime.memory
            raw_char = data.get("character")
            character = raw_char if raw_char in ("naiwa", "whale", "dragon") else "naiwa"
            req_id = data.get("reqId")
            paired = self.pairing.list_devices() if self.pairing is not None else []
            paired_ids = {item["deviceId"] for item in paired if isinstance(item.get("deviceId"), str)}
            local_only = not paired_ids
            raw_dev = data.get("deviceId")
            dev_id = raw_dev if isinstance(raw_dev, str) else ""
            if paired_ids:
                if not dev_id or dev_id not in paired_ids:
                    publish(type="warning", message="请先选择有效的已配对设备，未修改记忆。")
                    return
            else:
                dev_id = ""
            if kind == "share_preview":
                target = str(data.get("target") or "")
                summary = str(data.get("summary") or "")
                publish(
                    type="share_preview_result",
                    deviceId=dev_id,
                    character=character,
                    reqId=req_id,
                    localOnly=local_only,
                    preview=memory.preview_share(character, target, summary),
                )
                return
            if kind == "share_confirm":
                target = str(data.get("target") or "")
                summary = str(data.get("summary") or "")
                try:
                    memory.confirm_share(character, target, summary, device_id=dev_id)
                except ValueError as exc:
                    publish(type="warning", message=str(exc))
                    return
            elif kind == "share_revoke":
                share_id = data.get("shareId")
                if isinstance(share_id, int):
                    if not memory.revoke_share(share_id, device_id=dev_id):
                        publish(type="warning", message="未找到属于当前设备的该条分享记录。")
                        return
            note = str(data.get("text", "")).strip()
            if kind == "remember" and 1 <= len(note) <= 200:
                memory.add_fact(note, device_id=dev_id, character_id=character, source="desktop")
            elif kind == "forget" and 1 <= len(note) <= 200:
                memory.delete_fact(note, device_id=dev_id, character_id=character)
            elif kind == "edit_fact":
                old_text = str(data.get("oldText", "")).strip()
                new_text = str(data.get("newText", "")).strip()
                purpose = data.get("purpose") if isinstance(data.get("purpose"), str) else None
                if old_text and 1 <= len(new_text) <= 200:
                    memory.edit_fact(old_text, new_text, device_id=dev_id, character_id=character, purpose=purpose)
            elif kind == "share":
                memory.set_sharing(data.get("enabled") is True, device_id=dev_id, character_id=character)
            publish(
                type="facts",
                deviceId=dev_id,
                character=character,
                reqId=req_id,
                localOnly=local_only,
                items=memory.facts(device_id=dev_id, character_id=character),
                records=memory.fact_records(device_id=dev_id, character_id=character),
                shares=memory.list_shares(device_id=dev_id),
                sharing=memory.sharing(device_id=dev_id, character_id=character),
            )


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
        if desktop.preview:
            desktop.preview.cancel()
            await asyncio.gather(desktop.preview, return_exceptions=True)
        service.cancel()
        reader.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await service


if __name__ == "__main__":
    asyncio.run(main())
