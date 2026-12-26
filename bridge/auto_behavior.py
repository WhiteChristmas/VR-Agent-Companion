"""Anti-repetition automatic gesture selector with static-avatar guard (A2)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class BehaviorChoice:
    gesture: str | None
    mood: str
    subtitle_hint: str | None = None

    def to_dict(self) -> dict:
        return {
            "gesture": self.gesture,
            "mood": self.mood,
            "subtitleHint": self.subtitle_hint,
        }


_TONE_POOLS: dict[str, tuple[str, ...]] = {
    "warm": ("hug", "nod", "wink", "wave"),
    "cheer": ("cheer", "clap", "proud", "jump"),
    "gentle": ("hug", "nod", "sway", "listen"),
    "curious": ("puzzle", "peek", "think", "wink"),
    "steady": ("nod", "explain", "salute", "chat"),
    "busy": ("work", "think", "nod"),
    "error": ("puzzle", "shrug", "shrink"),
}

_TASK_POOLS: dict[str, tuple[str, ...]] = {
    "done": ("proud", "cheer", "clap", "nod"),
    "error": ("puzzle", "shrug", "shrink"),
    "cancelled": ("nod", "listen", "shrug"),
    "awaiting_approval": ("salute", "explain", "listen"),
}

_TASK_MOODS: dict[str, str] = {
    "done": "happy",
    "error": "error",
    "cancelled": "idle",
    "awaiting_approval": "thinking",
}

_TASK_HINTS: dict[str, str] = {
    "done": "任务已完成",
    "error": "任务执行失败，请查看详情",
    "cancelled": "任务已停止",
    "awaiting_approval": "等待确认后继续",
}


class AutoBehaviorSelector:
    """Selects non-repeating gestures for animated avatars while guarding static ones."""

    def __init__(self, character_id: str = "naiwa", *, has_motion: bool | None = None, window: int = 3) -> None:
        self.character_id = character_id
        self.has_motion = (character_id != "dragon") if has_motion is None else bool(has_motion)
        self.clips: frozenset[str] | None = None
        self.recent: deque[str] = deque(maxlen=max(1, int(window)))

    def set_character(self, character_id: str, *, has_motion: bool | None = None) -> None:
        self.character_id = character_id
        self.has_motion = (character_id != "dragon") if has_motion is None else bool(has_motion)
        self.clips = None
        self.recent.clear()

    def set_clips(self, clips: frozenset[str]) -> None:
        if clips != self.clips:
            self.clips = clips
            self.has_motion = bool(clips)
            self.recent.clear()

    def supports(self, gesture: str) -> bool:
        return self.has_motion and (self.clips is None or gesture in self.clips)

    def _pick(self, candidates: tuple[str, ...], preferred: str | None = None) -> str | None:
        if not self.has_motion or (not candidates and not preferred):
            return None
        pool = [move for move in candidates if self.supports(move)]
        if preferred and self.supports(preferred):
            if preferred not in self.recent:
                self.recent.append(preferred)
                return preferred
            if preferred not in pool:
                pool.append(preferred)
        if not pool:
            return None
        for move in pool:
            if move not in self.recent:
                self.recent.append(move)
                return move
        # All candidates are in recent window; pick the least recently used one.
        if self.recent:
            lru = next((m for m in self.recent if m in pool), pool[0])
        else:
            lru = pool[0]
        self.recent.append(lru)
        return lru

    def select(
        self,
        *,
        tone: str = "steady",
        activity: str = "speaking",
        task_status: str | None = None,
        preferred: str | None = None,
    ) -> BehaviorChoice:
        if task_status in _TASK_POOLS:
            mood = _TASK_MOODS[task_status]
            hint = _TASK_HINTS[task_status]
            gesture = self._pick(_TASK_POOLS[task_status], preferred=preferred)
            return BehaviorChoice(gesture=gesture, mood=mood, subtitle_hint=hint)

        if activity == "thinking":
            gesture = self._pick(("think", "puzzle", "peek"), preferred=preferred)
            return BehaviorChoice(gesture=gesture, mood="thinking", subtitle_hint=None)
        if activity == "tool_running":
            gesture = self._pick(("work", "think", "nod"), preferred=preferred)
            return BehaviorChoice(gesture=gesture, mood="working", subtitle_hint="正在处理电脑任务")
        if activity == "idle":
            return BehaviorChoice(gesture=None, mood="idle", subtitle_hint=None)

        pool = _TONE_POOLS.get(tone, _TONE_POOLS["steady"])
        mood = "error" if tone == "error" else ("speaking" if activity == "speaking" else "happy")
        gesture = self._pick(pool, preferred=preferred)
        return BehaviorChoice(gesture=gesture, mood=mood, subtitle_hint=None)

    def on_interrupt(self) -> BehaviorChoice:
        """Reset pending gesture flow and return to listening."""
        self.recent.clear()
        return BehaviorChoice(
            gesture="listen" if self.supports("listen") else None,
            mood="listening",
            subtitle_hint=None,
        )
