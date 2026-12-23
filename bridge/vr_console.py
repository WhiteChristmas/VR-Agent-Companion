"""Bounded, on-demand views of the current headset's own Codex jobs."""
import json
import re
from collections import deque


def render(stream, line):
    if stream == "exit":
        return "CLI 退出码 " + line
    if stream != "stdout":
        return line if stream == "system" else ""
    try:
        data = json.loads(line)
    except ValueError:
        return line
    if not isinstance(data, dict):
        return line
    item = data.get("item") or {}
    kind = data.get("type")
    if kind == "turn.started":
        return "Codex 已开始处理"
    if kind == "turn.completed":
        usage = data.get("usage") or {}
        return f"回合结束 · 输入 {usage.get('input_tokens', '—')} / 输出 {usage.get('output_tokens', '—')} tokens"
    if kind in ("turn.failed", "error"):
        return (data.get("error") or {}).get("message") or data.get("message") or line
    if item.get("type") == "agent_message":
        return item.get("text", "")
    if item.get("type") == "command_execution":
        command = re.split(r"\s-Command\s+", item.get("command") or "", maxsplit=1, flags=re.I)[-1]
        if kind == "item.started":
            return "$ " + command
        output = item.get("aggregated_output") or ""
        if kind == "item.completed":
            return f"{output}\n命令退出码 {item.get('exit_code')} · {item.get('status', '')}"
        return output
    if item.get("type") == "file_change":
        return "文件变更 · " + "、".join(change["path"] for change in item.get("changes", []))
    return ""


class Console:
    LIMIT = 128 * 1024

    def __init__(self):
        self.views = {kind: deque() for kind in ("console", "stdout", "stderr")}
        self.sizes = dict.fromkeys(self.views, 0)
        self.trimmed = set()
        self.versions = dict.fromkeys(self.views, 0)

    def append(self, mode, text):
        queue = self.views[mode]
        queue.append(text)
        self.versions[mode] += 1
        self.sizes[mode] += len(text) + 1
        while self.sizes[mode] > self.LIMIT:
            self.trimmed.add(mode)
            excess = self.sizes[mode] - self.LIMIT
            # Preserve the end of long transcripts when a short exit event follows.
            # For raw JSONL prefer whole events whenever they fit.
            if excess <= len(queue[0]) and (mode != "stdout" or len(queue) == 1):
                queue[0] = queue[0][excess:]
                self.sizes[mode] = self.LIMIT
                break
            self.sizes[mode] -= len(queue.popleft()) + 1

    def record(self, stream, line):
        if stream in ("stdout", "stderr"):
            self.append(stream, line)
        if stream == "launch":
            # Keep the delegated prompt and local launch configuration on the PC.
            return
        try:
            text = render(stream, line)
        except (AttributeError, TypeError, KeyError):
            text = ""
        if text:
            self.append("console", text)

    def read(self, mode):
        prefix = "较早输出已省略，请在电脑端查看。\n" if mode in self.trimmed else ""
        return prefix + "\n".join(self.views[mode])
