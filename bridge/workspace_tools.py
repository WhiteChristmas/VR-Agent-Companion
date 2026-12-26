"""Workspace tools shared by the independent agent and Gemini Live."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import shutil
import subprocess
import time
from collections import deque
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from google.genai import types

from codex_detect import detect_codex

PORTABLE_JDK = Path.home() / ".pico" / "primer-cli" / "jdk" / "jdk-21.0.13.1+2"


def resolve_workspace_path(workspace: Path, relative_path: str) -> Path:
    """Resolve a path relative to workspace and reject directory traversal outside it."""
    candidate = (workspace / (relative_path or ".")).resolve()
    if candidate != workspace and workspace not in candidate.parents:
        raise ValueError(f"Path escapes workspace root: {relative_path}")
    return candidate


def is_destructive_command(command: str) -> bool:
    """Detect genuinely destructive disk/system commands without blocking PowerShell -Format flags."""
    lowered = command.strip().lower()
    patterns = (
        r"(?:^|[;&|\s])format(?:\.com)?\s+[a-z]:",
        r"\bformat-volume\b",
        r"\bclear-disk\b",
        r"\bdel\s+/s\b",
        r"\brd\s+/s\b",
        r"\brmdir\s+/s\b",
        r"\brm\s+-rf\s+/(?:\s|$)",
        r"\bshutdown(?:\.exe)?\b",
        r"\bstop-computer\b",
        r"\brestart-computer\b",
        r"\breg\s+delete\b",
    )
    return any(re.search(pattern, lowered) for pattern in patterns)


ProgressCallback = Callable[[str], Awaitable[None]]
CliCallback = Callable[[str, str], None]


def _build_subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    if PORTABLE_JDK.exists():
        env["JAVA_HOME"] = str(PORTABLE_JDK)
    return env


def run_subprocess_sync(cmd: list[str] | str, cwd: Path, timeout_sec: int, shell: bool = False) -> dict[str, Any]:
    """Run a command synchronously in a worker thread with portable JDK and UTF-8 stdio."""
    env = _build_subprocess_env()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            shell=shell,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()
        return {
            "exit_code": proc.returncode,
            "stdout": stdout[-3500:] if len(stdout) > 3500 else stdout,
            "stderr": stderr[-1500:] if len(stderr) > 1500 else stderr,
        }
    except subprocess.TimeoutExpired:
        return {"exit_code": -1, "stdout": "", "stderr": f"Timed out after {timeout_sec}s"}
    except Exception as exc:  # noqa: BLE001
        return {"exit_code": -1, "stdout": "", "stderr": str(exc)}


def _format_codex_event(raw_line: str, state: dict[str, str]) -> str | None:
    """Summarize Codex JSONL events without forwarding raw command output."""
    try:
        event = json.loads(raw_line)
    except json.JSONDecodeError:
        return None
    if not isinstance(event, dict):
        return None
    kind = event.get("type")
    if kind == "turn.started":
        return "Codex 已开始分析"
    if kind == "turn.failed":
        state["error"] = (event.get("error") or {}).get("message") or "Codex task failed"
        return state["error"]
    if kind == "error":
        return event.get("message")
    if kind not in ("item.started", "item.completed"):
        return None
    item = event.get("item") or {}
    item_type = item.get("type")
    if item_type == "agent_message" and kind == "item.completed":
        message = (item.get("text") or "").strip()
        if item.get("phase") == "commentary":
            return "Codex · " + message.replace("\n", " ")
        state["response"] = message
        return "整理答复 · " + message.replace("\n", " ")
    if item_type == "command_execution":
        status = item.get("status")
        code = item.get("exit_code")
        if code == -1 and "app runtime provisioning service is unavailable" in (item.get("aggregated_output") or ""):
            state["launch_error"] = "Codex 运行服务不可用，命令未能启动。请查看电脑端 CLI 输出。"
            return state["launch_error"]
        if code == 0:
            state.pop("launch_error", None)
        failed = status == "failed" or code not in (None, 0)
        label = "执行中" if kind == "item.started" else f"命令失败 ({code})" if failed else "命令结束"
        command = re.split(r"\s-Command\s+", item.get("command") or "", maxsplit=1, flags=re.I)[-1]
        return f"{label} · {command}"
    if item_type == "file_change":
        return ("正在修改 · " if kind == "item.started" else "已修改 · ") + ", ".join(change["path"] for change in item.get("changes", []))
    return None


async def _read_output_line(stream: asyncio.StreamReader) -> bytes | None:
    """Return None for one oversized record, b'' for EOF. Never parse a split JSON tail."""
    oversized = False
    while True:
        try:
            raw = await stream.readuntil(b"\n")
        except asyncio.LimitOverrunError as exc:
            # Consume only the prefix known not to include the next delimiter.
            await stream.readexactly(exc.consumed)
            oversized = True
            continue
        except asyncio.IncompleteReadError as exc:
            raw = exc.partial
        return None if oversized else raw


async def run_streaming_subprocess(
    cmd: list[str],
    cwd: Path,
    timeout_sec: int,
    headline: str,
    on_progress: ProgressCallback | None = None,
    codex_prompt: str | None = None,
    on_cli: CliCallback | None = None,
    on_pid: Callable[[int], Any] | None = None,
) -> dict[str, Any]:
    """Run a subprocess asynchronously while streaming live output/progress lines."""
    env = _build_subprocess_env()
    start = time.monotonic()
    recent_lines: deque[str] = deque(maxlen=5)
    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []
    codex_state: dict[str, str] = {}
    dirty = False

    def format_progress() -> str:
        elapsed = int(time.monotonic() - start)
        header = f"[{elapsed}s] {headline}"
        if not recent_lines:
            return header
        lines = reversed(recent_lines) if codex_prompt is not None else recent_lines
        return header + "\n" + "\n".join(lines)

    async def emit_progress() -> None:
        if on_progress:
            await on_progress(format_progress())

    if on_cli:
        on_cli("launch", json.dumps(dict(command=subprocess.list2cmdline(cmd), cwd=str(cwd), prompt=codex_prompt)))
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd),
        env=env,
        stdin=asyncio.subprocess.PIPE if codex_prompt is not None else asyncio.subprocess.DEVNULL,
        limit=8 * 1024 * 1024,  # JSONL events may contain a full command transcript.
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    if on_pid and isinstance(proc.pid, int) and proc.pid > 0:
        with contextlib.suppress(Exception):
            maybe = on_pid(proc.pid)
            if asyncio.iscoroutine(maybe):
                await maybe

    async def read_stream(stream: asyncio.StreamReader | None, is_stderr: bool) -> None:
        nonlocal dirty
        if stream is None:
            return
        while True:
            raw = await _read_output_line(stream)
            if raw is None:
                channel = "stderr" if is_stderr else "stdout"
                warning = f"{channel} 单行超过 8 MiB，已跳过该行。"
                if on_cli:
                    on_cli("system", warning)
                if codex_prompt is not None and not is_stderr:
                    codex_state.pop("response", None)
                    codex_state["skipped"] = warning
                recent_lines.append(warning)
                dirty = True
                continue
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if on_cli:
                on_cli("stderr" if is_stderr else "stdout", line)
            if is_stderr:
                stderr_chunks.append(line)
                if codex_prompt is not None:
                    continue
            elif codex_prompt is not None:
                line = _format_codex_event(line, codex_state) or ""
            else:
                stdout_chunks.append(line)
            if line.strip():
                recent_lines.append(line.strip()[:120])
                dirty = True

    async def send_prompt() -> None:
        if codex_prompt is not None and proc.stdin is not None:
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                proc.stdin.write(codex_prompt.encode("utf-8"))
                await proc.stdin.drain()
                proc.stdin.close()

    async def ticker() -> None:
        nonlocal dirty
        while True:
            await asyncio.sleep(0.8)
            if dirty or (time.monotonic() - start) >= 0.8:
                dirty = False
                await emit_progress()

    ticker_task = asyncio.create_task(ticker()) if on_progress else None
    try:
        await asyncio.wait_for(
            asyncio.gather(send_prompt(), read_stream(proc.stdout, False), read_stream(proc.stderr, True), proc.wait()),
            timeout=timeout_sec,
        )
    except asyncio.CancelledError:
        if on_cli:
            on_cli("system", "任务已中断")
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
        raise
    except asyncio.TimeoutError:
        if on_cli:
            on_cli("system", f"超过 {timeout_sec} 秒，已停止")
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
        return {
            "exit_code": -1,
            "stdout": "\n".join(stdout_chunks).strip()[-3500:],
            "stderr": f"Timed out after {timeout_sec}s",
        }
    finally:
        if ticker_task:
            ticker_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await ticker_task

    if on_cli:
        on_cli("exit", str(proc.returncode))
    stdout_text = "\n".join(stdout_chunks).strip()
    if codex_prompt is not None:
        if "launch_error" in codex_state:
            return {"exit_code": proc.returncode or 1, "stdout": "", "stderr": codex_state["launch_error"]}
        if "error" in codex_state:
            return {"exit_code": proc.returncode or 1, "stdout": "", "stderr": codex_state["error"][-1500:]}
        if proc.returncode == 0:
            stdout_text = codex_state.get("response", "")
            if not stdout_text:
                reason = codex_state.get("skipped", "") + "Codex returned no final message"
                return {"exit_code": 1, "stdout": "", "stderr": reason}
    stderr_text = "\n".join(stderr_chunks).strip()
    return {
        "exit_code": proc.returncode if proc.returncode is not None else -1,
        "stdout": stdout_text[-3500:] if len(stdout_text) > 3500 else stdout_text,
        "stderr": stderr_text[-1500:] if len(stderr_text) > 1500 else stderr_text,
    }


def open_on_pc_sync(target: str, arguments: str, cwd: Path) -> dict[str, Any]:
    """Open an application, file, folder, or URL on Windows without blocking on GUI exit."""
    cleaned = target.strip()
    if not cleaned:
        return {"error": "Target cannot be empty"}
    if is_destructive_command(cleaned) or is_destructive_command(arguments):
        return {"error": f"Blocked potentially destructive launch target: {cleaned}"}

    escaped_target = cleaned.replace("'", "''")
    if arguments.strip():
        escaped_args = arguments.strip().replace("'", "''")
        ps_cmd = f"Start-Process -FilePath '{escaped_target}' -ArgumentList '{escaped_args}'"
    else:
        ps_cmd = f"Start-Process -FilePath '{escaped_target}'"
    return run_subprocess_sync(
        ["powershell", "-NoProfile", "-Command", ps_cmd],
        cwd,
        15,
        False,
    )


EXTENSIONS: dict[str, tuple[types.FunctionDeclaration, Callable]] = {}


def register_tool(spec: types.FunctionDeclaration, handler: Callable) -> None:
    """Register a trusted async handler(args, workspace) before serving connections."""
    if not spec.name or spec.name in {tool.name for tool in tool_declarations()}:
        raise ValueError(f"Invalid or duplicate tool name: {spec.name}")
    EXTENSIONS[spec.name] = (spec, handler)


async def execute_tool(
    name: str,
    args: dict[str, Any],
    workspace: Path,
    on_progress: ProgressCallback | None = None,
    on_cli: CliCallback | None = None,
    on_pid: Callable[[int], Any] | None = None,
) -> dict[str, Any]:
    """Execute a declared workspace/PC tool and return a JSON-serializable result dict."""
    try:
        if name == "list_workspace_files":
            rel = str(args.get("relative_dir") or ".")
            target = resolve_workspace_path(workspace, rel)
            if not target.is_dir():
                return {"error": f"Not a directory: {rel}"}
            entries = sorted(
                f"{item.name}/" if item.is_dir() else item.name
                for item in target.iterdir()
                if item.name not in {".git", ".gradle", "build", ".venv", "__pycache__"}
            )
            return {"directory": rel, "entries": entries[:80]}

        if name == "read_workspace_file":
            rel = str(args.get("relative_path") or "")
            max_lines = min(int(args.get("max_lines") or 120), 300)
            target = resolve_workspace_path(workspace, rel)
            if not target.is_file():
                return {"error": f"File not found: {rel}"}
            lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
            truncated = len(lines) > max_lines
            return {
                "path": rel,
                "content": "\n".join(lines[:max_lines]),
                "truncated": truncated,
            }

        if name == "run_dev_command":
            command = str(args.get("command") or "").strip()
            if not command:
                return {"error": "Empty command"}
            if is_destructive_command(command):
                return {"error": f"Blocked potentially destructive command: {command}"}
            ps_script = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8; " + command
            return await run_streaming_subprocess(
                ["powershell", "-NoProfile", "-Command", ps_script],
                workspace,
                90,
                command[:90],
                on_progress=on_progress,
                **({"on_pid": on_pid} if on_pid is not None else {}),
            )

        if name == "open_on_pc":
            target = str(args.get("target") or "")
            arguments = str(args.get("arguments") or "")
            return await asyncio.to_thread(open_on_pc_sync, target, arguments, workspace)

        if name == "run_codex_task":
            prompt = str(args.get("prompt") or "").strip()
            if not prompt:
                return {"error": "Empty prompt"}
            codex = detect_codex(path_lookup=shutil.which).path
            if not codex:
                return {"error": "Codex CLI not found. Install it and add it to PATH on the bridge PC."}
            return await run_streaming_subprocess(
                [codex, "exec", "--json", "--sandbox", "workspace-write", "-"],
                workspace,
                180,
                "Codex",
                on_progress=on_progress,
                codex_prompt=prompt,
                on_cli=on_cli,
                **({"on_pid": on_pid} if on_pid is not None else {}),
            )

        if name in EXTENSIONS:
            return await EXTENSIONS[name][1](args, workspace)
        return {"error": f"Unknown tool: {name}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def tool_declarations() -> list[types.FunctionDeclaration]:
    declarations = [
        types.FunctionDeclaration(
            name="list_workspace_files",
            description="List files and subdirectories inside the PICO project workspace.",
            behavior="NON_BLOCKING",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "relative_dir": {
                        "type": "STRING",
                        "description": "Relative directory path inside the workspace (default '.')",
                    }
                },
            },
        ),
        types.FunctionDeclaration(
            name="read_workspace_file",
            description="Read a text file inside the PICO project workspace.",
            behavior="NON_BLOCKING",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "relative_path": {"type": "STRING", "description": "File path relative to workspace"},
                    "max_lines": {"type": "INTEGER", "description": "Maximum lines to return (up to 300)"},
                },
                "required": ["relative_path"],
            },
        ),
        types.FunctionDeclaration(
            name="run_dev_command",
            description="Run a PowerShell command on the Windows PC (e.g. Get-Date, Get-Process, git, pico-cli, gradlew, system or file queries).",
            behavior="NON_BLOCKING",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "command": {"type": "STRING", "description": "PowerShell command to execute"},
                },
                "required": ["command"],
            },
        ),
        types.FunctionDeclaration(
            name="open_on_pc",
            description="Open a Windows application, file, folder, or webpage URL (e.g. notepad, calc, explorer, msedge, https://example.com).",
            behavior="NON_BLOCKING",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "target": {"type": "STRING", "description": "Executable name, path, folder, or URL to launch"},
                    "arguments": {"type": "STRING", "description": "Optional command-line arguments"},
                },
                "required": ["target"],
            },
        ),
        types.FunctionDeclaration(
            name="run_codex_task",
            description="Delegate a multi-step coding, editing, or research prompt to Codex CLI (codex exec).",
            behavior="NON_BLOCKING",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "prompt": {"type": "STRING", "description": "Task prompt for Codex CLI"},
                },
                "required": ["prompt"],
            },
        ),
    ]
    return declarations + [spec for spec, _ in EXTENSIONS.values()]
