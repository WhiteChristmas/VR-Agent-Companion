"""One local orchestration session per headset, independent of Live sessions."""
import asyncio
import base64
import copy
from datetime import datetime, timedelta
from hashlib import sha256
import inspect
import sqlite3
import json
import os
import re
from contextlib import aclosing
import time
import uuid
from collections import deque

from commands import (
    GESTURES, HELP, PERFORMANCES, gesture_sequence, local_reply, normalize_cue, pet_reply, reply_gesture,
)
from auto_behavior import AutoBehaviorSelector
from brain import Brain
from jobs import CodexJobs, STOPPED
from speech import Endpoint, play_reply, voice_tone
from voice_turns import WakeGate, synthesize_ahead


# Only check model output. Never transform user requests or tool arguments.
TASK_CLAIM = re.compile(
    r"^(?:好[的嘞呀啊]?|收到|没问题|嗯|行)?[，,！!。\s~～]*(?:"
    r"我(?:这就|马上|现在就|立刻|已经)?(?:去|来|帮你|给你|开始)(?:帮你|给你|去)?(?:做|处理|执行|跑|打开|修改|改好|启动|搞定|安排|查一下)"
    r"|(?:我)?(?:已经|已)(?:帮你|给你)?(?:完成|处理好|提交|启动|执行|打开|搞定|修改)"
    r"|(?:我)?(?:这就|马上|立刻)(?:去)?(?:做|执行|处理|启动)|任务已(?:启动|完成|提交))"
)


TOOL_FAILURE_REPLIES = {
    "naiwa": "电脑任务执行失败，错误信息在任务详情里。",
    "whale": "咕噜，大肥鱼这次没把电脑任务跑通，错误信息在任务详情里。",
    "dragon": "本龙查过了，这次电脑任务执行失败，错误信息在任务详情里。",
}


def final_reply(reply, outcomes, character="naiwa"):
    reply = re.sub(r"<think>.*?(?:</think>|$)", "", reply or "", flags=re.S | re.I).strip()
    reply = re.sub(r"^(?:台词|最终答复)[：:]\s*", "", reply)
    if not outcomes:
        if TASK_CLAIM.match(reply):
            return "这次没有启动电脑任务。请告诉我要操作的文件或程序，以及具体要做什么。"
        return reply
    if outcomes[-1] == "error":
        return TOOL_FAILURE_REPLIES.get(character, TOOL_FAILURE_REPLIES["naiwa"])
    if not reply or re.match(r"^(?:好[的嘞]?[，！。 ]*)?我(?:这就|马上|现在就|去做)", reply):
        return "电脑任务已执行，结果在任务详情里。"
    return reply


class ToolDenied(Exception):
    """End the turn without letting the model retry a denied operation."""


class TaskStopped(Exception):
    """End this model turn without sending a stopped command back for retry."""


CHARACTERS = {
    "whale": ("DeepSeek 大肥鱼", "你是爱探索的蓝色鲸鱼娘。好奇心旺盛，偶尔迷糊，最爱一大碗白米饭。想到新发现时会冒出咕噜声。聊天时偶尔反问一个有趣的小问题，别句句提吃饭。被夸会得意，别人累了就陪着漂一会儿。汇报工作像带回潜水发现，先说事实。", "噗噜噗噜，深海出发！"),
    "dragon": ("GPT 龙娘", "你是白发的小龙研究员，机灵、嘴硬心软。被夸时假装淡定，偶尔说本龙，珍惜用户的小成就像收藏宝石。遇到难题先指出关键，再拆成能动手的小步骤。汇报时区分已验证与猜测。对方难过时收起傲娇，安静陪伴。", "小龙就位，灵感点火！"),
}


REACTIONS = {
    "naiwa": ("嘿嘿，奶蛙的肚皮都笑得一颤一颤啦！", "抱抱。先靠着我的圆肚皮，歇会儿吧。", "嗨，我是奶蛙。嘎嘎滴辣虾！"),
    "whale": ("嘿嘿，这下可以多添一碗白米饭了吧？", "辛苦了。咕噜……跟我一起漂一会儿，什么都不用做。", "嗨，我是 DeepSeek 大肥鱼。今天往哪片海里钻呀？"),
    "dragon": ("嘿嘿，本龙才没有偷着乐。尾巴？它自己摇的。", "辛苦了。今天的难题先放下，我陪你安静坐一会儿。", "嗨，我是 GPT 龙娘。本龙最爱收集解开难题的那一刻。"),
}


class AgentSession:
    def __init__(self, ws, workspace, brain, speaker, recognizer, memory, execute, jobs=None, *, journal=None, static_avatar=False, proactive=None):
        self.ws = ws
        self.workspace = workspace
        self.brain = brain
        self.character = "naiwa"
        self.static_avatar = bool(static_avatar)
        self.behavior = AutoBehaviorSelector(self.character, has_motion=None if not self.static_avatar else False)
        self.last_behavior = None
        self.speaker = speaker
        self.recognizer = recognizer
        self.memory = memory
        self.journal = journal
        self.proactive = proactive
        self.execute = execute
        self.history = deque(maxlen=12)
        self._history_facts = set()
        self.jobs = jobs or CodexJobs()
        self.console_session = object()
        self.tasks = set()
        self.last_task = None
        self.turn = None
        self.turn_seq = 0
        self.active_turn_id = 0
        self.speech_started_at = None
        self.pending_timings = {}
        self.listening = False
        self.endpoint = None
        self.muted = False
        self.started = False
        self.wake = WakeGate(os.getenv("NAIWA_WAKE_WORD", ""))
        self.wake_queue = asyncio.Queue(maxsize=2)
        self.wake_worker = None
        self.wake_busy = False

    def _memory_device_id(self) -> str:
        dev_id = getattr(self.ws, "device_id", None)
        return dev_id if isinstance(dev_id, str) else ""

    def update_motion(self, role, clips):
        if role != self.character or self.static_avatar:
            return
        if not isinstance(clips, list) or len(clips) > 64:
            return
        self.behavior.set_clips(frozenset(
            name for name in clips if isinstance(name, str) and name in GESTURES
        ))

    async def select_character(self, key):
        if not isinstance(key, str) or key not in (*CHARACTERS, "naiwa"):
            return
        if key != self.character:
            await self.interrupt()
            self.history.clear()
            self._history_facts.clear()
            self.character = key
            self.behavior.set_character(key, has_motion=False if self.static_avatar else None)
        await self.emit("character", id=key)

    async def reset_wake(self):
        self.wake.reset()
        if self.wake_worker:
            self.wake_worker.cancel()
            await asyncio.gather(self.wake_worker, return_exceptions=True)
            self.wake_worker = None
        while not self.wake_queue.empty():
            self.wake_queue.get_nowait()

    async def recognize_wake(self):
        while True:
            samples = await self.wake_queue.get()
            self.wake_busy = True
            heard_at = time.monotonic()
            try:
                text = await asyncio.to_thread(self.recognizer.recognize, samples)
            except Exception:
                self.wake.reset()
                continue
            finally:
                self.wake_busy = False
            request = self.wake.accept(text)
            if request is None:
                continue
            await self.interrupt()
            if request:
                self.turn = asyncio.create_task(self.respond(text=request, heard_at=heard_at))
            else:
                self.turn = asyncio.create_task(self.await_command())

    async def await_command(self):
        try:
            await self.mood("listening")
            await asyncio.sleep(10)
            self.wake.reset()
        finally:
            if self.started:
                await self.mood("working" if self.tasks else "idle")

    async def emit(self, kind, **fields):
        await self.ws.send(json.dumps({"type": kind, **fields}, ensure_ascii=False))

    async def mood(self, state):
        await self.emit("pet", state=state)

    async def interrupt(self):
        self.active_turn_id = self.turn_seq + 1
        if self.turn and not self.turn.done():
            self.last_behavior = self.behavior.on_interrupt()
            self.turn.cancel()
            await asyncio.gather(self.turn, return_exceptions=True)
            await self.emit("interrupt", turn_id=self.turn_seq)

    async def run_tool(self, name, args):
        # Barge-in can cancel the spoken answer without reissuing a PC command.
        task = asyncio.create_task(self._tool(name, args))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return await asyncio.shield(task)

    async def _tool(self, name, args):
        job = self.jobs.register(self) if name == 'run_codex_task' else None
        key = job.key if job else uuid.uuid4().hex
        start = time.monotonic()
        track_journal = self.journal is not None and name != "local_time"
        approved = False
        spawned_pid = None

        if track_journal:
            self.journal.record_requested(
                key,
                name,
                "等待电脑确认",
                device_id=self._memory_device_id(),
                character_id=self.character,
            )

        def on_audit(stage, detail=""):
            nonlocal approved
            if not track_journal:
                return
            if stage == "requested":
                self.journal.record_requested(
                    key,
                    name,
                    detail or "等待电脑确认",
                    device_id=self._memory_device_id(),
                    character_id=self.character,
                )
            elif stage == "approved":
                approved = True
                self.journal.record_approved(key, detail or "已获电脑确认")
            elif stage in ("denied", "expired", "cancelled"):
                self.journal.record_outcome(key, name, stage, detail or "未执行")

        def on_pid(pid):
            nonlocal spawned_pid
            if isinstance(pid, int) and pid > 0:
                spawned_pid = pid
                if track_journal:
                    self.journal.record_started(key, name, "正在执行…", process_pid=pid)

        async def update(summary, status="running"):
            if track_journal:
                if status == "awaiting_approval":
                    self.journal.record_requested(
                        key,
                        name,
                        summary,
                        device_id=self._memory_device_id(),
                        character_id=self.character,
                    )
                elif status == "running":
                    if approved or spawned_pid is not None:
                        self.journal.record_started(key, name)
                else:
                    # Raw output belongs to the live console only, even on a single line.
                    outcome = {"done": "已完成", "cancelled": "已取消"}.get(status, "执行失败")
                    evidence = f"{outcome} · {time.monotonic() - start:.1f}s"
                    self.journal.record_outcome(key, name, status, evidence,
                                                last_evidence=evidence, process_pid=spawned_pid)
            if job:
                return await self.jobs.publish(job, summary, status, starting=status == "awaiting_approval")
            await self.emit("tool", id=key, name=name, status=status, summary=summary[:600])

        try:
            extra = {}
            if track_journal:
                sig = inspect.signature(self.execute)
                params = sig.parameters
                if "on_audit" in params:
                    extra["on_audit"] = on_audit
                if "on_pid" in params:
                    extra["on_pid"] = on_pid
            if job:
                # The desktop guard sends the task ID with its approval prompt.
                if getattr(self.execute, "requires_approval", False) is not True:
                    await self.jobs.publish(job, "正在准备…", "running", starting=True)
                extra["on_cli"] = lambda stream, line: self.jobs.record(job, stream, line)
            else:
                await self.emit("tool", id=key, name=name, status="awaiting_approval", summary="等待确认…")
                await self.mood("working")
            result = await self.execute(name, args, self.workspace, on_progress=update, **extra)
        except asyncio.CancelledError:
            if not job or not job.cancel_requested:
                if track_journal and not approved:
                    self.journal.record_outcome(key, name, "cancelled", "审批前已取消，未执行。")
                raise
            await update(f"[{time.monotonic() - start:.1f}s] {STOPPED}", "cancelled")
            return {"cancelled": True}
        except Exception as exc:
            result = {"error": type(exc).__name__}
        if result.get("denied"):
            final_status = "expired" if "超时" in str(result.get("error", "")) else "denied"
            if track_journal:
                self.journal.record_outcome(
                    key,
                    name,
                    final_status,
                    f"[{time.monotonic() - start:.1f}s] {result.get('error', '未执行')}",
                    last_evidence=str(result.get("error", "")),
                )
            message = f"[{time.monotonic() - start:.1f}s] {result.get('error', '未执行')}"
            if job:
                await self.jobs.publish(job, message, "error")
            else:
                await self.emit("tool", id=key, name=name, status="error", summary=message[:600])
            if not job and not self.listening and (not self.turn or self.turn.done()):
                await self.mood("working" if len(self.tasks) > 1 else "idle")
            return result
        error = "error" in result or result.get("exit_code", 0) != 0
        if name != "local_time":
            label = "Codex 任务" if name == "run_codex_task" else "电脑任务"
            self.last_task = label + ("执行失败，请查看任务面板。" if error else "已完成，结果在任务面板里。")
        output = result.get("error") or result.get("stdout") or result.get("stderr")
        if not output:
            output = json.dumps(result, ensure_ascii=False)
        await update(f"[{time.monotonic() - start:.1f}s] {output}", "error" if error else "done")
        if not job and not self.listening and (not self.turn or self.turn.done()):
            await self.mood("working" if len(self.tasks) > 1 else "idle")
        return result

    async def _handle_playback_ack(self, data):
        turn_id = data.get("turn_id")
        delay = data.get("play_delay_ms")
        if type(turn_id) is not int or type(delay) not in (int, float):
            return
        if not 0 <= delay <= 30000:
            return
        offsets = {}
        if data.get("source") == "audio_track":
            receive, write = data.get("receive_ms"), data.get("write_ms")
            if type(receive) is not int or type(write) is not int or not 0 <= receive <= write <= delay:
                return
            offsets = {"receive_ms": receive, "write_ms": write}
        elif "source" in data:
            return
        record = self.pending_timings.pop(turn_id, None)
        if record is None or not hasattr(type(self.ws), "timing"):
            return
        try:
            self.ws.timing(
                record["asr"],
                record["thinking"],
                record["synthesis"],
                endpoint=record["endpoint"],
                first_sentence=record["first_sentence"],
                send=record["send"],
                playback=round(delay),
                **offsets,
                turn_id=turn_id,
            )
        except TypeError:
            self.ws.timing(record["asr"], record["thinking"], record["synthesis"])

    async def respond(self, text="", samples=None, heard_at=None, endpoint_ms=None):
        self.turn_seq += 1
        turn_id = self.turn_seq
        self.active_turn_id = turn_id
        start = heard_at or time.monotonic()
        spoken = samples is not None or heard_at is not None
        lead = None
        prefix = ""
        first = False
        speaking = False
        recognized = start
        synthesis = start

        async def stop_lead():
            nonlocal lead, prefix
            if lead is not None:
                lead.cancel()
                await asyncio.gather(lead, return_exceptions=True)
                lead, prefix = None, ""

        async def send_audio(frame):
            nonlocal first
            if self.active_turn_id != turn_id:
                return
            if not first:
                first = True
                await self.emit("audio_turn", turn_id=turn_id)
                send_started = time.monotonic()
                await self.ws.send(frame)
                sent_at = time.monotonic()
                asr_val = round((recognized - start) * 1000) if spoken else None
                first_sentence_val = round((synthesis - recognized) * 1000)
                synth_val = round((send_started - synthesis) * 1000)
                send_val = round((sent_at - send_started) * 1000)
                self.pending_timings[turn_id] = {
                    "endpoint": endpoint_ms,
                    "asr": asr_val,
                    "thinking": first_sentence_val,
                    "first_sentence": first_sentence_val,
                    "synthesis": synth_val,
                    "send": send_val,
                }
                while len(self.pending_timings) > 16:
                    self.pending_timings.pop(next(iter(self.pending_timings)))
                if hasattr(type(self.ws), "timing"):
                    try:
                        self.ws.timing(
                            asr_val,
                            first_sentence_val,
                            synth_val,
                            endpoint=endpoint_ms,
                            first_sentence=first_sentence_val,
                            send=send_val,
                            turn_id=turn_id,
                        )
                    except TypeError:
                        self.ws.timing(asr_val, first_sentence_val, synth_val)
                return
            await self.ws.send(frame)

        async def speak(line, local):
            nonlocal speaking
            extra = {"character": self.character} if self.character != "naiwa" else {}
            async with aclosing(synthesize_ahead(self.speaker, line, local, **extra)) as stream:
                async for audio in stream:
                    if not speaking:
                        tone = voice_tone(line)
                        choice = self.behavior.select(
                            tone="warm" if tone < 1 else "cheer" if tone > 1 else "steady",
                            activity="speaking",
                            preferred=reply_gesture(line),
                        )
                        self.last_behavior = choice
                        if choice.gesture:
                            await self.emit("pet", state="speaking", action=choice.gesture)
                        else:
                            await self.mood("speaking")
                        speaking = True
                    await play_reply(audio, send_audio)

        def on_text(partial):
            nonlocal lead, prefix, synthesis
            if lead is not None:
                return
            match = re.match(r"[^。！？!?<>【】\[\]\x60*#\n]{6,70}[。！？!?]", partial.strip())
            if not match:
                return
            line = match.group()
            if final_reply(line, []) != line or re.search(r"任务|执行|打开|修改|提交|启动|完成|命令|https?://", line):
                return
            prefix = line
            synthesis = time.monotonic()
            lead = asyncio.create_task(speak(line, False))

        try:
            if samples is not None:
                await self.mood("recognizing")
                try:
                    text = await asyncio.to_thread(self.recognizer.recognize, samples)
                except Exception:
                    await self.emit("transcript", role="system", text="语音识别失败，可以再说一次或打字。")
                    return
            if not text:
                return
            recognized = time.monotonic()
            await self.emit("transcript", role="user", text=text)
            if self.proactive is not None and normalize_cue(text) in ("先别打扰", "先别打扰我", "别打扰我", "先别提醒我"):
                await asyncio.to_thread(self.proactive.snooze, 60)
                await self.emit("transcript", role="system", text="本工作区主动提醒已暂停一小时。")
                return
            if normalize_cue(text) in ("停止表演", "停止动作", "别跳了", "/stop"):
                await self.emit("transcript", role="agent", text="好，停下啦。")
                return
            persona = CHARACTERS.get(self.character)
            if persona:
                text = text.removeprefix(persona[0]).removeprefix(persona[0].split()[-1]).lstrip("，, ") or text
            lines = PERFORMANCES if not persona else {"gaga": persona[2], "dance": "转个圈，" + persona[2]}
            actions = gesture_sequence(text)
            if actions:
                caption = GESTURES[actions[0]][1] if len(actions) == 1 else "看我来一套！"
                if actions[-1] == "gaga":
                    caption = "看我来一套，最后送你一句口头禅！"
                if not self.behavior.has_motion and not any(a in PERFORMANCES for a in actions):
                    caption = "这个形象暂时不能做动作，我还在听。"
                await self.emit("transcript", role="agent", text=caption)
                for action in actions:
                    if action in PERFORMANCES:
                        try:
                            line = lines[action]
                            extra = {"character": self.character} if self.character != "naiwa" else {}
                            audio = await self.speaker.synthesize(line, local=True, **extra)
                        except Exception:
                            audio = b""
                        if self.behavior.supports(action):
                            await self.emit("pet", state="happy", action=action)
                        else:
                            await self.mood("happy")
                        if audio:
                            await play_reply(audio, self.ws.send)
                        else:
                            await asyncio.sleep(1.32 if action == "gaga" else 3.05)
                    elif self.behavior.supports(action):
                        await self.emit("pet", state="happy", action=action)
                        await asyncio.sleep(GESTURES[action][0])
                return
            await self.mood("thinking")
            performance = pet_reply(text)
            cue = normalize_cue(text)
            for i, phrases in enumerate((
                ("你真棒", "你好厉害", "你真可爱"),
                ("我好累", "我累了", "今天好累"),
                ("你是谁", "自我介绍", "你叫什么名字", "聊聊天", "陪我聊聊"),
            )):
                if cue in phrases:
                    performance = REACTIONS[self.character][i]
                    break
            else:
                if performance:
                    performance = next(lines[k] for k, v in PERFORMANCES.items() if v == performance)
            dev_id = self._memory_device_id()
            reply = None if performance else await asyncio.to_thread(
                self.memory.command, text, device_id=dev_id, character_id=self.character
            )
            if reply is not None:
                self.history.clear()
                self._history_facts.clear()
            elif not performance:
                reply = await local_reply(text, self.run_tool, len(self.tasks), self.last_task)
            local = reply is not None or self.brain is None or performance is not None
            if performance:
                reply = performance
            elif reply is None and self.brain is None:
                reply = "当前仅支持本地指令。" + HELP
            elif not local:
                facts = await asyncio.to_thread(
                    self.memory.model_facts, device_id=dev_id, character_id=self.character
                )
                # Earlier replies may paraphrase a fact that the desktop just removed.
                # Keep additions conversational, but never resend history after a removal.
                visible = {sha256(fact.encode("utf-8")).digest() for fact in facts}
                if not self._history_facts.issubset(visible):
                    self.history.clear()
                self._history_facts = visible
                outcomes = []

                async def execute_turn(name, args):
                    await stop_lead()
                    result = await self.run_tool(name, args)
                    if result.get("denied"):
                        raise ToolDenied(result["error"])
                    if name == "run_codex_task" and result.get("cancelled"):
                        raise TaskStopped
                    if name != "local_time":
                        failed = "error" in result or result.get("exit_code", 0) != 0
                        outcomes.append("error" if failed else "done")
                    return result

                try:
                    brain = self.brain
                    if persona:
                        brain = copy.copy(brain)
                        _, marker, rules = brain.system.partition("处理电脑任务时")
                        brain.system = (f"你是 VR Agent Companion 的{persona[0]}。{persona[1]}口头禅是{persona[2]}\n"
                                        + (marker + rules if marker else brain.system))
                    options = {}
                    if (isinstance(brain, Brain) and not brain.endpoint and self.speaker.provider == "cosy"
                            and not re.search(r"任务|执行|打开|修改|提交|启动|命令|文件|项目|codex", text, re.I)):
                        options["on_text"] = on_text
                    reply = await brain.answer(self.history, text, facts, execute_turn, **options)
                except ToolDenied as exc:
                    reply = str(exc)
                    local = True
                except TaskStopped:
                    reply = STOPPED
                    local = True
                except Exception:
                    if not outcomes:
                        raise
                    # A failed model follow-up must not replay an executed command.
                    reply = ""
                if not local:
                    reply = final_reply(reply, outcomes, character=self.character)
                if not reply:
                    raise ValueError("Empty model response")
                self.history.extend([("user", text), ("assistant", reply)])
            if prefix and not reply.startswith(prefix):
                await stop_lead()
            await self.emit("transcript", role="agent", text=reply)
            if not speaking:
                await self.mood("happy")
            try:
                if lead is not None:
                    await lead
                else:
                    synthesis = time.monotonic()
                remainder = reply[len(prefix):].strip()
                if remainder:
                    await speak(remainder, local)
                if performance and not speaking:
                    await self.mood("speaking")
                    await asyncio.sleep(2.2)
            except Exception:
                await self.emit("transcript", role="system", text="暂时无法朗读，回复已显示。")
                return
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"Agent turn failed: {type(exc).__name__}", flush=True)
            await self.mood("error")
            await self.emit("transcript", role="system", text="这次处理失败了，请检查模型服务。已执行的任务不会自动重跑。")
            await asyncio.sleep(1)
        finally:
            await stop_lead()
            if self.started:
                await self.mood("working" if self.tasks else "idle")

    async def inspect_image(self, data):
        if not self.brain:
            await self.emit("transcript", role="system", text="当前连接未配置视觉模型。")
            return
        raw = data.get("jpeg")
        question = data.get("question")
        try:
            if not isinstance(raw, str) or len(raw) > 1_400_000:
                raise ValueError()
            if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500:
                raise ValueError()
            jpeg = base64.b64decode(raw, validate=True)
            if not jpeg.startswith(b"\xff\xd8\xff") or not jpeg.endswith(b"\xff\xd9"):
                raise ValueError()
        except ValueError:
            await self.emit("transcript", role="system", text="图片或问题无效，请重新选择。")
            return
        await self.emit("transcript", role="user", text="图片提问 · " + question)
        await self.mood("thinking")
        try:
            answer = await self.brain.describe(jpeg, question)
            if not answer:
                raise ValueError()
            await self.emit("transcript", role="agent", text=answer)
            # Keep spoken descriptions on the PC, even with cloud TTS configured.
            try:
                async with aclosing(synthesize_ahead(self.speaker, answer, True, character=self.character)) as stream:
                    async for pcm in stream:
                        await self.mood("speaking")
                        await play_reply(pcm, self.ws.send)
            except Exception:
                await self.emit("transcript", role="system", text="已显示图片分析，暂时无法朗读。")
        except Exception:
            await self.emit("transcript", role="system", text="图片分析失败，请检查模型是否支持图片输入。")
        finally:
            if self.started:
                await self.mood("working" if self.tasks else "idle")

    async def _offer_break(self, *, now=None):
        # Only a paired, foreground headset may signal a quiet opportunity.
        # The server chooses the content and deduplication key, never the peer.
        device = self._memory_device_id()
        if not self.started or not device or self.proactive is None or self.muted:
            return
        if self.listening or self.tasks or (self.turn and not self.turn.done()):
            return
        if self.wake.deadline > time.monotonic() or self.wake_busy or not self.wake_queue.empty():
            return
        when = now or datetime.now()
        # A late session spanning midnight belongs to one rest day.
        day = (when - timedelta(hours=4)).date()
        key = f"rest:{self.proactive.scope}:{day}"
        try:
            decision = await asyncio.to_thread(
                self.proactive.can_deliver, key, device_id=device, character_id=self.character,
                now=when, summary="休息提醒",
            )
        except (sqlite3.Error, ValueError):
            return
        if decision.allowed:
            line = {
                "naiwa": "奶蛙 · 陪你坐了好一会儿啦，松松肩膀，嘎嘎滴！",
                "whale": "大肥鱼 · 一起浮出水面透口气？看看远处，放松一下眼睛。",
                "dragon": "龙娘 · 给眼睛放个短假吧。我在这里，等你回来。",
            }[self.character]
            await self.emit("transcript", role="system", text=line)

    async def handle_client_messages(self, initial_messages=()):
        stopped = False

        async def _messages():
            for item in initial_messages:
                yield item
            async for item in self.ws:
                yield item

        try:
            async for message in _messages():
                if isinstance(message, bytes):
                    if not self.started or self.muted or not self.endpoint:
                        continue
                    started, segments = self.endpoint.accept(message)
                    if self.wake.phrase:
                        if started or segments:
                            self.listening = not segments
                        for samples in segments:
                            if self.wake_worker is None or self.wake_worker.done():
                                self.wake_worker = asyncio.create_task(self.recognize_wake())
                            await self.wake_queue.put(samples)
                        continue
                    if started:
                        self.listening = True
                        self.speech_started_at = time.monotonic()
                        await self.interrupt()
                        await self.mood("listening")
                    for samples in segments:
                        self.listening = False
                        ep_ms = (
                            round((time.monotonic() - self.speech_started_at) * 1000)
                            if self.speech_started_at is not None else None
                        )
                        self.speech_started_at = None
                        await self.interrupt()
                        self.turn = asyncio.create_task(self.respond(samples=samples, endpoint_ms=ep_ms))
                    continue
                data = json.loads(message)
                kind = data.get("type")
                if kind == "start" and not self.started:
                    self.started = True
                    if self.recognizer:
                        try:
                            self.endpoint = Endpoint()
                        except Exception as exc:
                            print(f"VAD unavailable ({type(exc).__name__})", flush=True)
                    await self.emit("status", state="connected", detail="本地助手已连接", audio_input=bool(self.endpoint),
                                    vision_model=self.brain.model if self.brain else "",
                                    host_id=getattr(self.ws, "host_id", ""),
                                    cert_fingerprint=getattr(self.ws, "cert_fingerprint", ""))
                    if "character" in data:
                        await self.select_character(data["character"])
                    self.update_motion(self.character, data.get("clips"))
                    await self.jobs.resume(self, data.get("resume_tasks", []))
                    await self.jobs.restore_consoles(self, data.get("resume_consoles"))
                    if self.memory is not None:
                        reminder = await asyncio.to_thread(
                            self.memory.take_reminder,
                            device_id=self._memory_device_id(),
                            character_id=self.character,
                        )
                        if reminder:
                            await self.emit("transcript", role="system", text="上次你让我提醒你：" + reminder)
                    if self.endpoint and self.wake.phrase:
                        await self.emit("transcript", role="system",
                                        text=f"本地唤醒已开启。请说「{self.wake.phrase}」再说指令。")
                    if self.brain is None:
                        await self.emit("transcript", role="system", text="当前仅支持本地指令。" + HELP)
                    if not self.endpoint:
                        await self.emit("transcript", role="system", text="语音识别不可用，暂时请用文字。")
                elif kind == "rest_opportunity" and data.get("available") is True:
                    await self._offer_break()
                elif kind == "playback_ack" and self.started:
                    await self._handle_playback_ack(data)
                elif kind == "resume_session" and self.started:
                    await self.jobs.resume(self, data.get("resume_tasks", []))
                    await self.jobs.restore_consoles(self, data.get("resume_consoles"))
                elif kind == "character" and self.started:
                    await self.select_character(data.get("id"))
                    self.update_motion(data.get("id"), data.get("clips"))
                elif kind == "avatar_motion" and self.started:
                    self.update_motion(data.get("id"), data.get("clips"))
                elif kind in ("cli_read", "cli_cancel") and self.started:
                    await self.jobs.control(self, data)
                elif kind == "stop":
                    stopped = True
                    break
                elif kind == "mute":
                    self.listening = False
                    self.muted = bool(data.get("muted"))
                    waiting = self.wake.deadline > 0
                    await self.reset_wake()
                    if waiting:
                        await self.interrupt()
                    if self.endpoint:
                        self.endpoint.vad.reset()
                    if self.muted and (not self.turn or self.turn.done()):
                        await self.mood("idle")
                elif kind == "image" and self.started:
                    await self.reset_wake()
                    await self.interrupt()
                    self.turn = asyncio.create_task(self.inspect_image(data))
                elif kind == "text" and self.started:
                    text = str(data.get("text") or "").strip()
                    if text:
                        await self.reset_wake()
                        await self.interrupt()
                        self.turn = asyncio.create_task(self.respond(text=text))
        finally:
            self.started = False
            if not stopped:
                self.jobs.detach(self)
            pending = list(self.tasks)
            if self.wake_worker:
                pending.append(self.wake_worker)
            if self.turn:
                pending.append(self.turn)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
