"""Per-session wake words and bounded speech synthesis. No microphone access here."""
import asyncio
import copy
import re
import time
from contextlib import aclosing

from commands import SIGNATURE
from speech import Speaker, StreamingReply


class WakeGate:
    """Use local ASR before passing a spoken turn to the agent."""

    def __init__(self, phrase, clock=time.monotonic):
        self.clock = clock
        self.deadline = 0
        self.phrase = phrase.strip()
        self.prefix = None
        if self.phrase:
            pattern = r"[\s，,、。.!！?？]*".join(
                "[蛙娃哇]" if ch == "蛙" else re.escape(ch) for ch in self.phrase
            )
            self.prefix = re.compile(pattern, re.I)

    def reset(self):
        self.deadline = 0

    def accept(self, text):
        """None ignores the segment, empty string acknowledges a standalone wake."""
        text = text.strip()
        if not text:
            return None
        if self.prefix is None:
            return text
        match = self.prefix.match(text)
        if match:
            request = text[match.end():].lstrip(" \t，,、。.!！?？：:～~")
            self.deadline = 0 if request else self.clock() + 10
            return request
        if self.clock() < self.deadline:
            self.reset()
            return text
        return None


def spoken_text(reply):
    """Prepare a bounded reading copy without changing the transcript or history."""
    text = re.sub(r"(?s)(```|~~~).*?(?:\1|\Z)", "（代码见文字）", reply)
    text = re.sub(r"!?\[([^\]\n]*)\]\(https?://(?:[^()\s]|\([^()\s]*\))*\)",
                  lambda match: match[1] or "链接见文字", text, flags=re.I)
    text = re.sub(r"https?://[^\s，。！？；、（）【】<>\x60]+", "链接见文字", text, flags=re.I)
    text = re.sub(r"(?m)^[ \t]*(?:#{1,6}|[-*+]|>)[ \t]+", "", text)
    text = text.replace("**", "").replace("`", "").strip()
    if len(text) <= 500:
        return text
    tail = "更多内容请看文字。"
    prefix = text[:500 - len(tail)]
    ends = [m.end() for m in re.finditer(r'[。！？!?；;\n]+[”」’"]*|\.(?=\s)', prefix)]
    if ends:
        return prefix[:ends[-1]].rstrip() + tail
    boundary = max(prefix.rfind(ch) for ch in "，、,：: ")
    return prefix[:boundary].rstrip() + "。" + tail if boundary > 0 else "这段内容较长，请看文字。"


def speech_parts(reply):
    """Keep short lines, signature audio and numbers intact. Limit requests per turn."""
    text = spoken_text(reply)
    if len(text) < 48 or text.endswith(SIGNATURE):
        return [text] if text else []
    parts = []
    start = 0
    for match in re.finditer(r'[。！？!?；;\n]+[”」’"]*|(?<!\d)\.(?=\s)', text):
        end = match.end()
        minimum = 12 if not parts else 60
        if end - start >= minimum and len(text) - end >= 10:
            parts.append(text[start:end].strip())
            start = end
            if len(parts) == 3:
                break
    parts.append(text[start:].strip())
    return parts


async def synthesize_ahead(speaker, reply, local, *, character="naiwa"):
    """Overlap at most one request with playback, including on slow providers."""
    parts = iter(speech_parts(reply))
    if isinstance(speaker, Speaker):
        speaker = copy.copy(speaker)  # A settings change applies to the next reply.
    extra = {"character": character} if character != "naiwa" else {}
    if getattr(speaker, "provider", None) == "cosy":
        for part in parts:
            if character == "naiwa" and part.endswith(SIGNATURE):
                yield await speaker.synthesize(part, local=local)
                continue
            async with aclosing(speaker.neural(part, **extra)) as stream:
                yield StreamingReply(await anext(stream), stream)
        return
    pending = None
    try:
        first = next(parts, None)
        if not first:
            return
        audio = await speaker.synthesize(first, local=local, **extra)
        for following in parts:
            if not audio:
                return
            pending = asyncio.create_task(speaker.synthesize(following, local=local, **extra))
            yield audio
            audio = await pending
            pending = None
        if audio:
            yield audio
    finally:
        if pending is not None:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
