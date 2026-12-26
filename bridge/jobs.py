"""In-process recovery of already started Codex tasks after transport loss."""
import asyncio
from collections import OrderedDict
from dataclasses import dataclass, field
from uuid import uuid4
from vr_console import Console

from websockets.exceptions import ConnectionClosed

STOPPED = "Codex 任务已停止，已完成的修改会保留。"
OUTCOMES = {
    "done": "Codex 任务已完成，结果在任务面板里。",
    "error": "Codex 任务执行失败，请查看任务面板。",
    "cancelled": STOPPED,
}


@dataclass
class Job:
    key: str
    task: asyncio.Task
    owner: object
    summary: str = "已提交给 Codex，等待进度…"
    status: str = "running"
    cancel_requested: bool = False
    console: Console = field(default_factory=Console)
    reader: object = None
    device_id: str | None = None

    def cancel(self):
        if self.status in ("running", "awaiting_approval") and not self.cancel_requested and self.task:
            self.cancel_requested = True
            self.task.cancel()


class CodexJobs:
    def __init__(self):
        self.active = {}
        self.finished = OrderedDict()
        self.observer = None
        self.cli = None

    def register(self, owner):
        job = Job(uuid4().hex, asyncio.current_task(), owner)
        job.reader = owner.console_session
        dev_id = getattr(getattr(owner, "ws", None), "device_id", None)
        job.device_id = dev_id if isinstance(dev_id, str) and dev_id else None
        self.active[job.key] = job
        job.task.add_done_callback(lambda _: self.finish(job))
        return job

    def record(self, job, stream, line):
        job.console.record(stream, line)
        if self.cli:
            self.cli(job.key, stream, line)

    async def control(self, owner, data):
        key = data.get("id")
        mode = data.get("mode", "console")
        if not isinstance(key, str) or mode not in ("console", "stdout", "stderr"):
            return
        job = self.active.get(key) or self.finished.get(key)
        if not job or job.reader is not owner.console_session:
            await owner.emit("cli", id=key, mode=mode, version=-2, text="记录已过期或不属于本次连接。")
            return
        if data["type"] == "cli_cancel":
            if job.owner is owner:
                job.cancel()
            return
        version = job.console.versions[mode]
        if data.get("version") != version:
            await owner.emit("cli", id=key, mode=mode, version=version, text=job.console.read(mode))

    def finish(self, job):
        self.active.pop(job.key, None)
        if job.status in ("running", "awaiting_approval"):
            job.status = "unknown"
            job.summary = "任务结果未知，请核对电脑工作区。"
            if self.observer:
                self.observer(job)
        job.owner = None
        job.task = None
        self.finished[job.key] = job
        while len(self.finished) > 30:
            self.finished.popitem(last=False)
        asyncio.get_running_loop().call_later(600, self.finished.pop, job.key, None)

    def detach(self, owner):
        for job in self.active.values():
            if job.owner is owner:
                owner.tasks.discard(job.task)
                job.owner = None

    async def publish(self, job, summary, status, *, starting=False):
        job.status = status
        job.summary = summary[:600]
        if self.observer:
            self.observer(job)
        owner = job.owner
        if owner is None:
            if starting:
                raise ConnectionError("No session to receive task ID")
            return
        if status not in ("running", "awaiting_approval"):
            owner.last_task = OUTCOMES.get(status, "任务结果未知。")
        sent = False
        try:
            await owner.emit("tool", id=job.key, name="run_codex_task", status=status, summary=job.summary, cli=True)
            sent = True
            if starting:
                await owner.mood("working")
            elif status not in ("running", "awaiting_approval") and not owner.listening and (not owner.turn or owner.turn.done()):
                await owner.mood("working" if len(owner.tasks) > 1 else "idle")
        except (OSError, ConnectionClosed):
            self.detach(owner)
            # Never launch if the ID send itself failed. Losing a pose update is harmless.
            if starting and not sent:
                raise

    def _allowed(self, owner, job):
        if job.device_id is not None:
            dev_id = getattr(getattr(owner, "ws", None), "device_id", None)
            if not isinstance(dev_id, str) or dev_id != job.device_id:
                return False
        return True

    async def restore_consoles(self, owner, keys):
        """Reattach finished logs without replaying tool events or changing last_task."""
        if not isinstance(keys, list) or not keys:
            return
        requested = list(dict.fromkeys(k for k in keys[:30] if isinstance(k, str) and len(k) == 32))
        available = []
        for key in requested:
            job = self.finished.get(key)
            if job and job.status in OUTCOMES and self._allowed(owner, job):
                job.reader = owner.console_session
                available.append(key)
        await owner.emit("console_access", requested=requested, available=available)

    async def resume(self, owner, keys):
        if not isinstance(keys, list):
            return
        for key in dict.fromkeys(k for k in keys[:30] if isinstance(k, str) and len(k) == 32):
            job = self.active.get(key) or self.finished.get(key)
            if (not job or not self._allowed(owner, job)
                    or (job.owner is not None and job.owner is not owner and job.owner.started)):
                await owner.emit("tool", id=key, name="run_codex_task", status="unknown",
                                 summary="未找到可恢复的任务，未重新执行。请核对电脑上的结果。")
                continue
            job.reader = owner.console_session
            if job.status in ("running", "awaiting_approval"):
                if job.owner is not None:
                    job.owner.tasks.discard(job.task)
                job.owner = owner
                owner.tasks.add(job.task)
                job.task.add_done_callback(owner.tasks.discard)
            else:
                owner.last_task = OUTCOMES.get(job.status, "任务结果未知。")
            await owner.emit("tool", id=key, name="run_codex_task", status=job.status, cli=True,
                             summary="已恢复 · " + job.summary)
        if owner.tasks:
            await owner.mood("working")
