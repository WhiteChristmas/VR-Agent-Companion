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
from credentials import DpapiCredentialsStore
from workspace_tools import TOOL_POLICIES, WORKSPACE_TOOLS, is_allowed_by_policy, is_sensitive_workspace_path
from local_voice import ENGINES, PRESETS, PREVIEW, installed
from speech import Speaker, prepare_pcm_for_playback, windows_speech, character_voice, voice_tone
from timing_export import TimingExporter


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

    def __init__(self, socket, on_timing=None):
        self.socket = socket
        self.on_timing = on_timing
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
        audio_source = None
        if playback is not None:
            extra["playback"] = playback
            audio_source = "legacy"
            extra["audioSource"] = "legacy"
            if receive_ms is not None and write_ms is not None:
                # These are cumulative offsets within playback, not additional stages.
                audio_source = "audio_track"
                extra.update(audioSource="audio_track", receiveMs=receive_ms, writeMs=write_ms)
        if turn_id is not None:
            extra["turnId"] = turn_id
        if self.on_timing is not None and turn_id is not None:
            if playback is None:
                self.on_timing("start", self.connection_id, turn_id, {
                    "role_id": self.character, "spoken": asr is not None,
                })
            else:
                self.on_timing("timing", self.connection_id, turn_id, {
                    "endpoint": endpoint,
                    "asr": asr,
                    "first_sentence": first_sentence,
                    "synthesis": synthesis,
                    "send": send,
                    "playback": playback,
                    "audio_source": audio_source,
                    "receive_ms": receive_ms,
                    "write_ms": write_ms,
                })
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
                publish(type="character", id=self.character, connectionId=self.connection_id)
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
    def __init__(self, host, *, policy_file: Path | None = None, default_policy: str | None = None,
                 credentials: DpapiCredentialsStore | None = None):
        self.host = host
        self.runtime = None
        self.preview = None
        self.approvals = {}
        self.pairing = None
        self.credentials = credentials
        self._tls = False
        self._fingerprint = ""
        self.policy_file = Path(policy_file) if policy_file is not None else None
        self.tool_policy = self._initial_tool_policy(default_policy)
        self.timing_exporter = TimingExporter()
        self._bg_tasks = set()

    def _credentials_summary(self) -> dict:
        if self.credentials is not None:
            return self.credentials.public_summary()
        from credentials import mask_key
        gemini = os.getenv("GEMINI_API_KEY", "").strip()
        llm_key = os.getenv("NAIWA_LLM_KEY", "").strip()
        llm_url = os.getenv("NAIWA_LLM_URL", "").strip()
        llm_model = os.getenv("NAIWA_LLM_MODEL", "").strip() or "gemini-3.1-flash-lite"
        return {
            "geminiKeySet": bool(gemini),
            "geminiKeySource": "env" if gemini else "none",
            "geminiKeyHint": mask_key(gemini),
            "llmKeySet": bool(llm_key),
            "llmKeySource": "env" if llm_key else "none",
            "llmKeyHint": mask_key(llm_key),
            "llmUrl": llm_url,
            "llmUrlSource": "env" if llm_url else "none",
            "llmModel": llm_model,
            "stored": False,
        }

    def _initial_tool_policy(self, default_policy: str | None) -> str:
        if default_policy in TOOL_POLICIES:
            return default_policy
        env_policy = os.getenv("VR_TOOL_POLICY", "").strip().lower()
        if env_policy in TOOL_POLICIES:
            return env_policy
        if os.getenv("VR_REQUIRE_READ_APPROVAL", "0") == "1":
            return "strict"
        if self.policy_file is not None and self.policy_file.is_file():
            try:
                saved = json.loads(self.policy_file.read_text(encoding="utf-8"))
                if isinstance(saved, dict) and saved.get("mode") in TOOL_POLICIES:
                    return saved["mode"]
            except (OSError, ValueError):
                pass
        return "workspace"

    def _save_tool_policy(self) -> None:
        if self.policy_file is None:
            return
        with contextlib.suppress(OSError):
            self.policy_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.policy_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"mode": self.tool_policy}, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.policy_file)

    @property
    def allow_workspace_reads(self) -> bool:
        return self.tool_policy != "strict"

    @allow_workspace_reads.setter
    def allow_workspace_reads(self, value: bool) -> None:
        self.tool_policy = "workspace" if value else "strict"

    def set_tool_policy(self, mode: str) -> bool:
        if mode not in TOOL_POLICIES:
            return False
        self.tool_policy = mode
        self._save_tool_policy()
        publish(type="tool_policy", mode=self.tool_policy, allowWorkspaceReads=self.allow_workspace_reads)
        return True

    def allows_without_approval(self, name, args, workspace):
        return is_allowed_by_policy(self.tool_policy, name, args, workspace)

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
            sensitive = (
                (name == "read_workspace_file" and is_sensitive_workspace_path(workspace, str(args.get("relative_path") or "")))
                or (name == "list_workspace_files" and is_sensitive_workspace_path(workspace, str(args.get("relative_dir") or ".")))
            )
            can_trust_workspace = (
                name in WORKSPACE_TOOLS
                and not sensitive
                and (name != "run_dev_command" or is_allowed_by_policy("workspace", name, args, workspace))
            )
            publish(type="approval", id=request, peer=ws.peer, name=name, workspace=str(workspace),
                    arguments=json.dumps(args, ensure_ascii=False, indent=2, allow_nan=False),
                    sensitive=sensitive, canTrustWorkspace=can_trust_workspace, **extra)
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

    def _handle_timing_event(self, kind, connection_id, turn_id, payload):
        if kind == "start":
            previous = self.timing_exporter.skip_reason
            changed = self.timing_exporter.on_turn_started(connection_id, turn_id, **payload)
            changed = changed or self.timing_exporter.skip_reason != previous
        else:
            changed = self.timing_exporter.record_timing(connection_id, turn_id, **payload)
        if changed:
            publish(type="timing_export_state", state=self.timing_exporter.status())

    def observe(self, ws):
        return ObservedSocket(ws, on_timing=self._handle_timing_event)

    def disconnected(self, ws):
        if self.timing_exporter.record_offline(ws.connection_id):
            publish(type="timing_export_state", state=self.timing_exporter.status())
        publish(type="offline", peer=ws.peer, connectionId=ws.connection_id)

    def listening(self, runtime, *, tls=None, fingerprint=None):
        self.runtime = runtime
        if tls is not None:
            self._tls = bool(tls)
        if fingerprint is not None:
            self._fingerprint = fingerprint or ""
        if runtime:
            runtime.jobs.cli = cli_line
            runtime.speaker.on_fallback = lambda engine: publish(
                type="warning", message=f"{engine} 合成失败，本句改用 Windows 语音。")
            runtime.jobs.observer = lambda job: publish(
                type="tool", name="run_codex_task", id=job.key, summary=job.summary, status=job.status)
        scheme = "wss://" if self._tls else "ws://"
        codex_info = detect_codex().to_dict()
        preset = (getattr(runtime.speaker, "gemini_voice", None) if runtime else None) or os.getenv("NAIWA_VOICE", "").strip() or "Puck"
        publish(type="listening", address=scheme + self.host + ":8765",
                tls=bool(self._tls), fingerprint=self._fingerprint,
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
                preset=preset,
                toolPolicy=self.tool_policy,
                allowWorkspaceReads=self.allow_workspace_reads,
                credentials=self._credentials_summary())
        self.publish_devices()
        if runtime is not None and getattr(runtime, "journal", None) is not None:
            publish(type="task_history", items=runtime.journal.list_recent())
        if runtime is not None and getattr(runtime, "proactive", None) is not None:
            publish(type="proactive_config", config=runtime.proactive.config())
        publish(type="timing_export_state", state=self.timing_exporter.status())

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
                allow = data.get("allow") is True
                if allow:
                    trust_mode = data.get("trustMode")
                    if trust_mode in ("workspace", "full"):
                        self.set_tool_policy(trust_mode)
                    elif data.get("trustWorkspaceReads") is True:
                        self.set_tool_policy("workspace")
                decision.set_result(allow)
            return
        if kind == "set_tool_policy":
            mode = data.get("mode")
            if isinstance(mode, str) and mode in TOOL_POLICIES:
                self.set_tool_policy(mode)
            elif isinstance(data.get("allowWorkspaceReads"), bool):
                self.set_tool_policy("workspace" if data["allowWorkspaceReads"] else "strict")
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
            req_id = data.get("reqId")
            async def probe():
                info = await asyncio.to_thread(detect_codex)
                publish(type="codex_info", info=info.to_dict(), reqId=req_id)
            task = asyncio.create_task(probe())
            self._bg_tasks.add(task)
            task.add_done_callback(self._bg_tasks.discard)
            return
        if kind in ("timing_export_start", "timing_export_arm", "timing_export_cancel",
                    "timing_export_stop", "timing_export_reset", "timing_export_save"):
            try:
                if kind == "timing_export_start":
                    state = self.timing_exporter.start(
                        mode=str(data.get("mode") or "warm"),
                        sentence=int(data.get("sentence") or 1),
                    )
                elif kind == "timing_export_arm":
                    state = self.timing_exporter.arm_sentence(
                        int(data.get("sentence") or self.timing_exporter.next_sentence),
                        mode=data.get("mode") if data.get("mode") in ("cold", "warm", "barge_in") else None,
                    )
                elif kind == "timing_export_cancel":
                    state = self.timing_exporter.cancel_armed()
                elif kind == "timing_export_stop":
                    state = self.timing_exporter.stop()
                elif kind == "timing_export_reset":
                    state = self.timing_exporter.reset()
                else:
                    workspace = getattr(self.runtime, "workspace", None) or DEFAULT_WORKSPACE
                    role = self.timing_exporter.role_id or "empty"
                    out_file = Path(workspace) / "build" / "acceptance" / f"voice-timing-{role}-{self.timing_exporter.mode}.jsonl"
                    self.timing_exporter.export_jsonl(out_file)
                    state = self.timing_exporter.status()
                publish(type="timing_export_state", state=state)
            except OSError:
                publish(type="warning", message="计时导出失败，本轮记录仍保留。请检查目录权限和磁盘空间后重试。")
            except (ValueError, TypeError) as exc:
                publish(type="warning", message=str(exc))
            return
        if kind == "save_credentials":
            if self.credentials is None:
                publish(type="warning", message="当前运行模式不支持保存密钥。")
                return
            changes = {}
            if data.get("clearGeminiKey") is True:
                changes["gemini_api_key"] = ""
            elif isinstance(data.get("geminiApiKey"), str) and data["geminiApiKey"].strip():
                val = data["geminiApiKey"].strip()
                if len(val) > 512 or not val.isprintable():
                    publish(type="warning", message="Gemini API Key 格式无效。")
                    return
                changes["gemini_api_key"] = val
            if data.get("clearLlmKey") is True:
                changes["llm_key"] = ""
            elif isinstance(data.get("llmKey"), str) and data["llmKey"].strip():
                val = data["llmKey"].strip()
                if len(val) > 512 or not val.isprintable():
                    publish(type="warning", message="兼容接口 Key 格式无效。")
                    return
                changes["llm_key"] = val
            if isinstance(data.get("llmUrl"), str):
                url = data["llmUrl"].strip()
                if len(url) > 512 or (url and not url.isprintable()):
                    publish(type="warning", message="兼容接口地址格式无效。")
                    return
                changes["llm_url"] = url
            if isinstance(data.get("llmModel"), str):
                model = data["llmModel"].strip()
                if model and (len(model) > 128 or not model.isprintable()):
                    publish(type="warning", message="模型名称格式无效。")
                    return
                changes["llm_model"] = model
            try:
                self.credentials.update(**changes)
            except ValueError as exc:
                publish(type="warning", message=str(exc))
                return
            resolved = self.credentials.resolve()
            if self.runtime is not None and hasattr(self.runtime, "apply_credentials"):
                client = None
                if resolved["gemini_api_key"] and not getattr(self.runtime, "local_only", False):
                    from google import genai
                    client = genai.Client(api_key=resolved["gemini_api_key"], http_options={"api_version": "v1beta"})
                self.runtime.apply_credentials(
                    client=client,
                    llm_url=resolved["llm_url"],
                    llm_key=resolved["llm_key"],
                    llm_model=resolved["llm_model"],
                )
            publish(type="credentials_saved", credentials=resolved["summary"],
                    message="密钥与模型设置已加密保存并即时生效。")
            if self.runtime is not None:
                self.listening(self.runtime)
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
            saved_tune = {}
            if provider in ("off", "windows", "qwen", "cosy", "gemini"):
                saved_tune["tts_provider"] = speaker.provider
            if data.get("qwenVoice") in PRESETS:
                saved_tune["qwen_voice"] = speaker.preset
            if data.get("speed") in ("0.9", "1", "1.1", "1.2"):
                saved_tune["speed"] = speaker.speed
            for key, value in (("preset", data.get("preset")), ("model", data.get("model"))):
                if isinstance(value, str) and 0 < len(value.strip()) <= 128 and value.isprintable():
                    if key == "preset":
                        if hasattr(speaker, "gemini_voice"):
                            speaker.gemini_voice = value.strip()
                        saved_tune["gemini_voice"] = value.strip()
                    elif self.runtime.brain:
                        self.runtime.brain.model = value.strip()
                        saved_tune["llm_model"] = value.strip()
            if self.credentials is not None and saved_tune:
                with contextlib.suppress(ValueError):
                    self.credentials.update(**saved_tune)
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
    creds = DpapiCredentialsStore()
    desktop = Desktop(sys.argv[1], policy_file=BRIDGE_DIR / "data" / "tool_policy.json", credentials=creds)
    workspace = Path(os.getenv("PICO_WORKSPACE_ROOT", str(DEFAULT_WORKSPACE))).resolve()
    service = asyncio.create_task(serve(desktop.host, 8765, workspace, desktop, credentials=creds))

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
