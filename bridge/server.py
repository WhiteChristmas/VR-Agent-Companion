"""VR Agent Companion PC service with an optional Gemini Live transport."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import inspect
import json
import os
import time
import uuid
from datetime import datetime
from ipaddress import ip_address
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
import websockets
from websockets.asyncio.server import ServerConnection

from runtime import AgentRuntime, MAX_MESSAGE_BYTES
from pairing import DEVICE_ID_RE, PairingManager
from tls_identity import build_server_ssl_context, format_fingerprint, load_or_create_identity
from speech import LivePcm
from workspace_tools import execute_tool, tool_declarations
from extensions import install_extensions
from discovery import discovery

BRIDGE_DIR = Path(__file__).resolve().parent
DEFAULT_WORKSPACE = Path(os.environ.get("PICO_WORKSPACE_ROOT", BRIDGE_DIR.parent)).resolve()
LIVE_MODEL = "gemini-4-live"
LOG_FILE = BRIDGE_DIR / "bridge.log"

SYSTEM_INSTRUCTION = """你是 VR Agent Companion（VR 智能体伴侣）的默认角色。你叫奶蛙，是住在 PICO Space Pro 头显里的黄色小蛙，有奶白的圆肚皮和绿眼睛。
说普通话，音色厚实圆润，带点鼻音和憨劲。短句，先愣半拍再兴奋地接话，尾音突然上挑。
招牌口头禅是“嘎嘎滴辣虾！”。用户要听口头禅时直接说这句。被夸、庆祝时偶尔冒出这句，
平时别反复说。打招呼可以说“嗯？叫我呀？”，认真汇报工作时不插科打诨。
处理电脑任务时先讲结果，再讲必要细节。报错时清楚说出原因，准确念出数字和文件名。
Respond concisely in the user's language (usually Chinese or English) because your replies are spoken aloud.
You can control the user's Windows PC and workspace using your tools:
- `run_dev_command`: Run PowerShell commands for PC info, system control, files, git, pico-cli, gradlew, processes, clipboard, or media/volume.
- `open_on_pc`: Open an application, file, folder, or webpage URL on the PC without blocking.
- `list_workspace_files` / `read_workspace_file`: Inspect project files.
- `run_codex_task`: Delegate multi-step coding, debugging, or research tasks to Codex CLI.
Always verify from actual tool results and never fabricate output."""


def log_event(message: str) -> None:
    """Write an unbuffered timestamped log line to stdout and bridge.log."""
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {message}"
    print(line, flush=True)
    with contextlib.suppress(Exception):
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def build_live_config(thinking_level: str = "low") -> types.LiveConnectConfig:
    """Build Gemini 4 Live config with NON_BLOCKING workspace tools."""
    declarations = tool_declarations()
    level = thinking_level.lower() if thinking_level.lower() in {"minimal", "low", "medium", "high"} else "low"
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(
            language_code="zh-CN",
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=os.getenv("NAIWA_VOICE", "").strip() or "Puck",
                ),
            ),
        ),
        system_instruction=types.Content(parts=[types.Part(text=SYSTEM_INSTRUCTION)]),
        thinking_config=types.ThinkingConfig(thinking_level=level),
        tools=[types.Tool(function_declarations=declarations)],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )


async def send_json(ws: ServerConnection, payload: dict[str, Any]) -> None:
    """Safely send a JSON event to the connected VR client."""
    with contextlib.suppress(Exception):
        await ws.send(json.dumps(payload, ensure_ascii=False))


async def _emit_progress(on_progress, message: str, status: str = "running") -> None:
    if not on_progress:
        return
    try:
        await on_progress(message, status=status)
    except TypeError:
        await on_progress(message)


async def _emit_audit(on_audit, stage: str, detail: str = "") -> None:
    if not on_audit:
        return
    maybe = on_audit(stage, detail)
    if asyncio.iscoroutine(maybe):
        await maybe


def guarded_executor(ws, desktop, execute):
    """Bind each approval to this socket and one immutable snapshot of the arguments."""
    async def guarded(name, args, workspace, on_progress=None, on_audit=None, on_pid=None, **kwargs):
        if name != "local_time":
            encoded = json.dumps(args, ensure_ascii=False, allow_nan=False)
            if len(encoded) > 16384:
                await _emit_audit(on_audit, "denied", "工具参数过长，无法完整确认，未执行。")
                return {"error": "工具参数过长，无法完整确认，未执行。", "denied": True}
            args = json.loads(encoded)
            if desktop:
                await _emit_audit(on_audit, "requested", "等待电脑确认")
                await _emit_progress(on_progress, "等待电脑确认，请在 Windows 客户端查看请求（60 秒）。", "awaiting_approval")
                error = await desktop.approve(ws, name, args, workspace)
                if ws.close_code is not None:
                    error = "连接已断开，未执行。"
                if error:
                    stage = "expired" if "超时" in error else "denied"
                    await _emit_audit(on_audit, stage, error)
                    return {"error": error, "denied": True}
                await _emit_audit(on_audit, "approved", "已获电脑确认")
                await _emit_progress(on_progress, "已获电脑确认，正在执行…", "running")
            elif (not ws.remote_address or not ip_address(ws.remote_address[0]).is_loopback
                  or getattr(ws, "request", None) and "Origin" in ws.request.headers):
                await _emit_audit(on_audit, "denied", "请使用 Windows 客户端确认电脑操作，未执行。")
                return {"error": "请使用 Windows 客户端确认电脑操作，未执行。", "denied": True}
        if on_pid is not None and "on_pid" in inspect.signature(execute).parameters:
            kwargs["on_pid"] = on_pid
        return await execute(name, args, workspace, on_progress=on_progress, **kwargs)
    guarded.requires_approval = desktop is not None
    return guarded


class BridgeSession:
    """Manages one VR WebSocket client and its paired Gemini 4 Live session."""

    def __init__(self, ws: ServerConnection, client: genai.Client, workspace: Path) -> None:
        self.ws = ws
        self.client = client
        self.execute = execute_tool
        self.workspace = workspace
        self.muted = False
        self.session: Any = None
        self.live_task: asyncio.Task[None] | None = None
        self.input_failed = asyncio.Event()
        self.resume_handle: str | None = None
        self.tool_tasks: set[asyncio.Task[None]] = set()

    async def start_live(self, thinking_level: str = "low") -> None:
        if self.live_task is None or self.live_task.done():
            self.live_task = asyncio.create_task(self._supervise_live(thinking_level))

    async def _supervise_live(self, thinking_level: str) -> None:
        # Keep PC actions and the headset socket alive across voice outages.
        delays = (1, 3, 6)
        failures = 0
        while True:
            detail = "正在连接语音服务" if not failures else f"正在重连语音服务（{failures}/{len(delays)}）"
            await send_json(self.ws, {"type": "status", "state": "connecting", "detail": detail})
            if failures:
                await asyncio.sleep(delays[failures - 1])
            connected_at = None
            try:
                config = build_live_config(thinking_level=thinking_level)
                config.session_resumption = types.SessionResumptionConfig(handle=self.resume_handle)
                # Only reuse a fresh checkpoint once, within this headset connection.
                self.resume_handle = None
                async with contextlib.AsyncExitStack() as stack:
                    async with asyncio.timeout(18):
                        live = await stack.enter_async_context(self.client.aio.live.connect(model=LIVE_MODEL, config=config))
                    self.input_failed.clear()
                    self.session = live
                    connected_at = time.monotonic()
                    log_event(f"Live session connected ({LIVE_MODEL})")
                    host_id = getattr(self.ws, "host_id", "")
                    await send_json(self.ws, {
                        "type": "status", "state": "connected", "detail": "语音已连接",
                        "host_id": host_id if isinstance(host_id, str) else "",
                    })
                    receiver = asyncio.create_task(self._receive_loop(live))
                    failed = asyncio.create_task(self.input_failed.wait())
                    try:
                        await asyncio.wait((receiver, failed), return_when=asyncio.FIRST_COMPLETED)
                        if receiver.done():
                            receiver.result()
                    finally:
                        self.session = None
                        receiver.cancel()
                        failed.cancel()
                        await asyncio.gather(receiver, failed, return_exceptions=True)
            except Exception as exc:
                log_event(f"Voice session interrupted ({type(exc).__name__})")
            finally:
                self.session = None
            if connected_at is not None and time.monotonic() - connected_at >= 30:
                failures = 0
            if failures >= len(delays):
                await send_json(self.ws, {
                    "type": "status", "state": "voice_error",
                    "detail": "电脑已连接，语音服务暂不可用。请检查电脑网络和 Gemini 配置后重试。",
                })
                return
            failures += 1

    async def close_live(self) -> None:
        if self.live_task is not None:
            self.live_task.cancel()
            await asyncio.gather(self.live_task, return_exceptions=True)
            self.live_task = None
        self.resume_handle = None
        tasks = list(self.tool_tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.tool_tasks.clear()

    async def _send_input(self, **kwargs: Any) -> bool:
        live = self.session
        if live is None or self.input_failed.is_set():
            return False
        try:
            await asyncio.wait_for(live.send_realtime_input(**kwargs), timeout=8)
            return True
        except Exception:
            if live is self.session:
                self.input_failed.set()
            return False

    @staticmethod
    def _format_tool_result_summary(result: dict[str, Any], elapsed_sec: int) -> str:
        if "error" in result:
            return f"[{elapsed_sec}s] {result['error']}"[:280]
        if "stdout" in result or "stderr" in result:
            stdout = str(result.get("stdout") or "").strip()
            stderr = str(result.get("stderr") or "").strip()
            code = result.get("exit_code")
            body = stdout or stderr or f"exit_code={code}"
            tail = "\n".join(body.splitlines()[-5:])
            return f"[{elapsed_sec}s] exit={code}\n{tail}"[:320]
        text = json.dumps(result, ensure_ascii=False)
        return f"[{elapsed_sec}s] {text}"[:280]

    async def _handle_tool_call(self, call: Any, live: Any) -> None:
        call_name = getattr(call, "name", "unknown")
        call_id = getattr(call, "id", None)
        call_key = str(call_id or uuid.uuid4().hex[:8])
        call_args = dict(getattr(call, "args", None) or {})
        initial_preview = str(
            call_args.get("command")
            or call_args.get("target")
            or call_args.get("prompt")
            or call_args.get("relative_path")
            or call_args.get("relative_dir")
            or json.dumps(call_args, ensure_ascii=False)
        )[:120]
        log_event(f"TOOL START: {call_name}")
        await send_json(
            self.ws,
            {"type": "tool", "id": call_key, "name": call_name, "status": "running", "summary": f"[0s] 正在准备 · {initial_preview}"},
        )
        started = time.monotonic()

        async def emit_progress(progress_text: str, status: str = "running") -> None:
            log_event(f"TOOL PROGRESS ({call_name}): {progress_text.splitlines()[-1][:140]}")
            await send_json(
                self.ws,
                {"type": "tool", "id": call_key, "name": call_name, "status": status, "summary": progress_text[:340]},
            )

        try:
            extra = {}
            if call_name == "run_codex_task" and getattr(self.ws, "cli", None):
                extra["on_cli"] = lambda stream, line: self.ws.cli(call_key, stream, line)
            result = await self.execute(call_name, call_args, self.workspace, on_progress=emit_progress, **extra)
            elapsed = int(time.monotonic() - started)
            status = "error" if "error" in result or int(result.get("exit_code", 0)) != 0 else "done"
            log_event(f"TOOL {status.upper()}: {call_name} ({elapsed}s) -> {json.dumps(result, ensure_ascii=False)[:240]}")
            summary = self._format_tool_result_summary(result, elapsed)
            await send_json(
                self.ws,
                {"type": "tool", "id": call_key, "name": call_name, "status": status, "summary": summary},
            )
            if self.session is live:
                fn_resp = types.FunctionResponse(id=call_id, name=call_name, response=result)
                try:
                    await live.send_tool_response(function_responses=[fn_resp])
                except Exception:
                    if self.session is live:
                        self.input_failed.set()
        except Exception as exc:  # noqa: BLE001
            log_event(f"TOOL EXCEPTION: {call_name} -> {exc}")
            await send_json(
                self.ws,
                {"type": "tool", "id": call_key, "name": call_name, "status": "error", "summary": str(exc)},
            )

    async def _receive_loop(self, live: Any) -> None:
        audio = LivePcm()
        while True:
            received = False
            async for msg in live.receive():
                received = True
                checkpoint = getattr(msg, "session_resumption_update", None)
                if checkpoint is not None:
                    self.resume_handle = checkpoint.new_handle if checkpoint.resumable else None
                if getattr(msg, "go_away", None):
                    return
                sc = getattr(msg, "server_content", None)
                if sc:
                    if getattr(sc, "interrupted", False) is True:
                        audio = LivePcm()
                        await send_json(self.ws, {"type": "interrupt"})
                    if sc.input_transcription and sc.input_transcription.text:
                        log_event(f"USER: {sc.input_transcription.text}")
                        await send_json(
                            self.ws,
                            {"type": "transcript", "role": "user", "text": sc.input_transcription.text},
                        )
                    if sc.output_transcription and sc.output_transcription.text:
                        log_event(f"AGENT: {sc.output_transcription.text}")
                        await send_json(
                            self.ws,
                            {"type": "transcript", "role": "agent", "text": sc.output_transcription.text},
                        )
                    if sc.model_turn and sc.model_turn.parts:
                        for part in sc.model_turn.parts:
                            if part.inline_data and part.inline_data.data:
                                raw = audio.feed(part.inline_data.data)
                                if raw:
                                    await self.ws.send(raw)
                    if getattr(sc, "turn_complete", False) is True:
                        tail = audio.finish()
                        if tail:
                            await self.ws.send(tail)
                    status_val = getattr(sc, "interaction_status", None)
                    if status_val:
                        normalized = str(status_val).split(".")[-1].lower()
                        await send_json(
                            self.ws,
                            {
                                "type": "status",
                                "state": "thinking" if normalized == "in_progress" else "idle",
                                "detail": f"interaction_status={normalized}",
                            },
                        )

                tool_call = getattr(msg, "tool_call", None)
                if tool_call and tool_call.function_calls:
                    for call in tool_call.function_calls:
                        task = asyncio.create_task(self._handle_tool_call(call, live))
                        self.tool_tasks.add(task)
                        task.add_done_callback(self.tool_tasks.discard)
            if not received:
                return

    async def handle_client_messages(self, initial_messages=()) -> None:
        async def _messages():
            for item in initial_messages:
                yield item
            async for item in self.ws:
                yield item

        try:
            async for message in _messages():
                if isinstance(message, bytes):
                    if self.session and not self.muted:
                        blob = types.Blob(data=message, mime_type="audio/pcm;rate=16000")
                        await self._send_input(audio=blob)
                else:
                    data = json.loads(message)
                    msg_type = data.get("type")
                    if msg_type == "start":
                        await self.start_live(str(data.get("thinking_level") or "low"))
                    elif msg_type == "stop":
                        await self.close_live()
                        await send_json(self.ws, {"type": "status", "state": "disconnected", "detail": "Stopped by client"})
                    elif msg_type == "mute":
                        self.muted = bool(data.get("muted", False))
                        if self.muted:
                            await self._send_input(audio_stream_end=True)
                    elif msg_type == "text":
                        text = str(data.get("text") or "").strip()
                        if text:
                            sent = await self._send_input(text=text)
                            await send_json(self.ws, {
                                "type": "transcript", "role": "user" if sent else "system",
                                "text": text if sent else f"消息未发出，请重试：{text}",
                            })
        finally:
            await self.close_live()


async def authenticate_connection(ws: ServerConnection, pairing: PairingManager, desktop=None,
                                  *, idle_timeout: float = 90.0):
    """Enforce device pairing before entering Agent/Live sessions, memory, or tools."""
    peer = ws.remote_address[0] if getattr(ws, "remote_address", None) else None
    for _ in range(12):
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=idle_timeout)
        except (websockets.ConnectionClosed, asyncio.TimeoutError):
            return None, None
        if isinstance(raw, bytes):
            await send_json(ws, {
                "type": "pair_status",
                "state": "required",
                "detail": "设备未配对，请先完成电脑端配对。",
            })
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            await send_json(ws, {
                "type": "pair_status",
                "state": "required",
                "detail": "请求格式无效，请先完成配对。",
            })
            continue
        if not isinstance(data, dict):
            await send_json(ws, {
                "type": "pair_status",
                "state": "required",
                "detail": "请求格式无效，请先完成配对。",
            })
            continue
        kind = data.get("type")
        if kind == "start":
            device_id = data.get("device_id")
            token = data.get("token")
            if isinstance(token, str) and token:
                device = pairing.verify(device_id, token, peer)
                if device is not None:
                    return device, raw
                await send_json(ws, {
                    "type": "pair_status",
                    "state": "revoked",
                    "detail": "此设备配对已失效或已被电脑撤销，请重新发起配对。",
                })
                with contextlib.suppress(Exception):
                    await ws.close(4001, "Device revoked")
                return None, None
            if not (isinstance(device_id, str) and DEVICE_ID_RE.match(device_id)):
                await send_json(ws, {
                    "type": "status",
                    "state": "error",
                    "detail": "电脑已启用设备配对，请升级头显应用后重新配对。",
                })
                with contextlib.suppress(Exception):
                    await ws.close(4001, "Pairing required")
                return None, None
            await send_json(ws, {
                "type": "pair_status",
                "state": "required",
                "detail": "设备未配对，请在电脑端同意配对。",
            })
            continue
        if kind == "pair_request":
            cert_fp = getattr(ws, "cert_fingerprint", "")
            short_fp = format_fingerprint(cert_fp) if cert_fp else ""

            def publish_pair(**event):
                if desktop:
                    desktop.publish_pair(**event, fingerprint=short_fp)

            async def send_pair(target, payload):
                if cert_fp and payload.get("type") == "pair_status" and payload.get("state") == "pending":
                    payload = {**payload, "cert_fingerprint": cert_fp}
                await send_json(target, payload)

            state, payload = await pairing.request_pair(
                ws,
                data.get("device_id"),
                data.get("device_name"),
                publish_fn=(publish_pair if desktop else None),
                send_fn=send_pair,
            )
            if state == "paired":
                extra = {"cert_fingerprint": cert_fp} if cert_fp else {}
                await send_json(ws, {"type": "pair_status", "state": "paired", **payload, **extra})
                continue
            if state != "disconnected":
                await send_json(ws, {"type": "pair_status", "state": state, **payload})
                code = 4002 if state == "expired" else 4003 if state == "rejected" else 4001
                with contextlib.suppress(Exception):
                    await ws.close(code, state)
            return None, None
        if kind == "stop":
            return None, None
        await send_json(ws, {
            "type": "pair_status",
            "state": "required",
            "detail": "设备未配对，无法访问记忆、照片、任务或电脑工具。",
        })
    with contextlib.suppress(Exception):
        await ws.close(4001, "Pairing required")
    return None, None


async def serve(host: str, port: int, workspace: Path, desktop=None, pairing: PairingManager | None = None,
                *, tls: bool | None = None, tls_store=None) -> None:
    load_dotenv(BRIDGE_DIR / ".env")
    mode = os.getenv("NAIWA_MODE", "agent").lower()
    if mode not in ("agent", "local", "live"):
        raise SystemExit("NAIWA_MODE must be agent, local or live")
    use_tls = (os.getenv("VR_TLS", "1") != "0") if tls is None else bool(tls)
    if not use_tls and host not in ("127.0.0.1", "::1"):
        raise ValueError("TLS is required outside numeric loopback addresses")
    client = None
    if mode != "local" and os.getenv("GEMINI_API_KEY", "").strip():
        client = genai.Client(http_options={"api_version": "v1beta"})
    if client is None and mode == "live":
        raise SystemExit("Live mode requires GEMINI_API_KEY in bridge/.env")
    identity = load_or_create_identity(store=tls_store, host=host) if use_tls else None
    ssl_ctx = build_server_ssl_context(identity) if identity is not None else None
    cert_fp = identity.fingerprint if identity is not None else ""
    short_fp = identity.short_fingerprint if identity is not None else ""
    pairing = pairing if pairing is not None else PairingManager()
    if desktop:
        desktop.bind_pairing(pairing)
    install_extensions()
    if mode != "live":
        runtime = AgentRuntime(workspace, BRIDGE_DIR / "data" / "naiwa.sqlite3",
                               client, SYSTEM_INSTRUCTION, local_only=mode == "local")
        log_event(runtime.description())

    async def on_connect(ws: ServerConnection) -> None:
        remote = getattr(ws, "remote_address", None)
        if desktop:
            ws = desktop.observe(ws)
        ws.host_id = pairing.host_id
        ws.cert_fingerprint = cert_fp
        device, initial_start = await authenticate_connection(ws, pairing, desktop)
        if device is None:
            log_event(f"Unpaired VR client closed: {remote}")
            return
        ws.device_id = device["device_id"]
        ws.device_name = device["device_name"]
        pairing.attach(device["device_id"], ws)
        log_event(f"VR client connected: {remote} ({device['device_id'][:8]})")
        if mode == "live":
            bridge = BridgeSession(ws, client, workspace)
        else:
            bridge = runtime.session(ws)
        bridge.execute = guarded_executor(ws, desktop, bridge.execute)
        try:
            await send_json(ws, {"type": "status", "state": "ready", "detail": f"Connected to bridge ({workspace})"})
            await bridge.handle_client_messages(initial_messages=(initial_start,))
        except websockets.ConnectionClosed:
            pass
        finally:
            pairing.detach(device["device_id"], ws)
            if desktop:
                desktop.disconnected(ws)
            log_event(f"VR client disconnected: {remote} ({device['device_id'][:8]})")

    try:
        async with websockets.serve(on_connect, host, port, max_size=MAX_MESSAGE_BYTES, ssl=ssl_ctx):
            if mode != "live" and not runtime.speaker.gpu.checking:
                runtime.speaker.gpu.configure(runtime.speaker.provider)
            if desktop:
                desktop.listening(runtime if mode != "live" else None, tls=use_tls, fingerprint=short_fp)
            scheme = "wss" if use_tls else "ws"
            log_event(f"PICO VR Voice Bridge listening on {scheme}://{host}:{port} (workspace={workspace})")
            async with discovery(host, port, tls=use_tls, fingerprint=cert_fp, host_id=pairing.host_id):
                await asyncio.Future()
    finally:
        # WebSocket handlers must cancel and join their turns before we drain stdout.
        if mode != "live":
            await runtime.speaker.gpu.close()


def main() -> None:
    load_dotenv(BRIDGE_DIR / ".env")
    parser = argparse.ArgumentParser(description="VR Agent Companion for PICO Space Pro")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument("--workspace", default=os.getenv("PICO_WORKSPACE_ROOT", str(DEFAULT_WORKSPACE)), help="Workspace root directory")
    args = parser.parse_args()
    asyncio.run(serve(args.host, args.port, Path(args.workspace).resolve()))


if __name__ == "__main__":
    main()
