"""Opt-in, privacy-filtered local JSONL timing exporter for 08c voice benchmarks.

Default is OFF (`enabled=False`). Maps raw socket IDs to ephemeral aliases (`c1`, `c2`, ...)
and emits only numeric timing fields compatible with `voice_bench.device_report()` and
`acceptance.render()`. Never stores device identifiers, IP/host addresses, transcripts,
or audio bytes.
"""

from __future__ import annotations

import json
from contextlib import suppress
from pathlib import Path
from typing import Any

from voice_bench import BENCHMARK_SENTENCES, MODES, ROLE_NAMES


class TimingExporter:
    """Collects explicitly labeled benchmark attempts without personal or session data."""

    def __init__(self, *, enabled: bool = False) -> None:
        self.enabled: bool = bool(enabled)
        self.mode: str = "warm"
        self.next_sentence: int = 1
        self._armed: tuple[str, int] | None = None
        self._aliases: dict[str, str] = {}
        self._alias_seq: int = 0
        self._bound_turns: dict[tuple[str, int], tuple[str, int]] = {}
        self._recorded_slots: set[tuple[str, int]] = set()
        self._recorded_turns: set[tuple[str, int]] = set()
        self._closed_aliases: set[str] = set()
        self._events: list[dict[str, Any]] = []
        self._last_export_path: str | None = None
        self._last_export_count = 0
        self.role_id: str | None = None
        self.skip_reason: str | None = None

    def _alias(self, raw_connection_id: str) -> str:
        existing = self._aliases.get(raw_connection_id)
        if existing is not None:
            return existing
        self._alias_seq += 1
        alias = f"c{self._alias_seq}"
        self._aliases[raw_connection_id] = alias
        return alias

    def status(self) -> dict[str, Any]:
        counts = {
            mode: sum(1 for (m, _) in self._recorded_slots if m == mode)
            for mode in MODES
        }
        return {
            "enabled": self.enabled,
            "mode": self.mode,
            "nextSentence": self.next_sentence,
            "armed": (
                {"mode": self._armed[0], "sentence": self._armed[1]}
                if self._armed is not None
                else None
            ),
            "recordedCount": len(self._recorded_slots),
            "ackCount": len(self._recorded_turns),
            "pendingCount": sum(
                1 for key in self._bound_turns
                if key not in self._recorded_turns and key[0] not in self._closed_aliases
            ),
            "eventCount": len(self._events),
            "counts": counts,
            "lastExportPath": self._last_export_path,
            "lastExportEventCount": self._last_export_count,
            "roleId": self.role_id,
            "skipReason": self.skip_reason,
        }

    def start(self, *, mode: str = "warm", sentence: int = 1) -> dict[str, Any]:
        if mode not in MODES:
            raise ValueError(f"Unsupported mode: {mode}")
        if type(sentence) is not int or not 1 <= sentence <= len(BENCHMARK_SENTENCES):
            raise ValueError("Sentence must be an integer between 1 and 20")
        self.enabled = True
        self.mode = mode
        self.next_sentence = sentence
        return self.status()

    def stop(self) -> dict[str, Any]:
        self.enabled = False
        self._armed = None
        self.skip_reason = None
        # End the capture interval. Keep exported samples (including missing
        # acknowledgements), but never reuse their aliases after a restart.
        self._aliases.clear()
        self._bound_turns.clear()
        return self.status()

    def reset(self) -> dict[str, Any]:
        self._armed = None
        self._aliases.clear()
        self._alias_seq = 0
        self._bound_turns.clear()
        self._recorded_slots.clear()
        self._recorded_turns.clear()
        self._closed_aliases.clear()
        self._events.clear()
        self._last_export_path = None
        self._last_export_count = 0
        self.role_id = None
        self.skip_reason = None
        self.next_sentence = 1
        return self.status()

    def arm_sentence(self, sentence: int, *, mode: str | None = None) -> dict[str, Any]:
        if not self.enabled:
            raise ValueError("请先开启计时导出")
        target_mode = self.mode if mode is None else mode
        if target_mode not in MODES:
            raise ValueError(f"Unsupported mode: {target_mode}")
        if type(sentence) is not int or not 1 <= sentence <= len(BENCHMARK_SENTENCES):
            raise ValueError("句子编号须为 1 至 20 的整数")
        if (target_mode, sentence) in self._recorded_slots:
            raise ValueError(f"{target_mode} 第 {sentence} 句已记录")
        self.mode = target_mode
        self.skip_reason = None
        self._armed = (target_mode, sentence)
        self.next_sentence = sentence
        return self.status()

    def cancel_armed(self) -> dict[str, Any]:
        self._armed = None
        self.skip_reason = None
        return self.status()

    def _advance(self, mode: str, sentence: int) -> None:
        for candidate in range(sentence + 1, len(BENCHMARK_SENTENCES) + 1):
            if (mode, candidate) not in self._recorded_slots:
                self.next_sentence = candidate
                return
        self.next_sentence = len(BENCHMARK_SENTENCES)

    def _bind_sample(self, alias: str, turn_id: int) -> tuple[str, int] | None:
        key = (alias, turn_id)
        if key in self._bound_turns:
            return None
        if self._armed is None or alias in self._closed_aliases:
            return None
        slot = self._armed
        if slot in self._recorded_slots:
            self._armed = None
            return None
        self._armed = None
        self._bound_turns[key] = slot
        self._recorded_slots.add(slot)
        self._events.append({
            "type": "sample",
            "roleId": self.role_id,
            "mode": slot[0],
            "sentence": slot[1],
            "connectionId": alias,
            "turnId": turn_id,
        })
        self._advance(slot[0], slot[1])
        return slot

    def on_turn_started(self, raw_connection_id: str, turn_id: int, *,
                        role_id: str = "naiwa", spoken: bool = True) -> bool:
        if not self.enabled or self._armed is None:
            return False
        if not isinstance(raw_connection_id, str) or not raw_connection_id:
            return False
        if type(turn_id) is not int or turn_id <= 0:
            return False
        if not spoken:
            self.skip_reason = "text"
            return False
        if (not isinstance(role_id, str) or role_id not in ROLE_NAMES
                or self.role_id is not None and role_id != self.role_id):
            self.skip_reason = "role"
            return False
        alias = self._alias(raw_connection_id)
        if alias in self._closed_aliases or (alias, turn_id) in self._bound_turns:
            return False
        self.role_id = role_id
        self.skip_reason = None
        return self._bind_sample(alias, turn_id) is not None

    def record_timing(
        self,
        raw_connection_id: str,
        turn_id: int,
        *,
        endpoint: float | int | None = None,
        asr: float | int | None = None,
        first_sentence: float | int | None = None,
        synthesis: float | int | None = None,
        send: float | int | None = None,
        playback: float | int | None = None,
        audio_source: str | None = None,
        receive_ms: int | None = None,
        write_ms: int | None = None,
    ) -> bool:
        if not self.enabled or not isinstance(raw_connection_id, str) or not raw_connection_id:
            return False
        if type(turn_id) is not int or turn_id <= 0:
            return False
        if playback is None or audio_source == "synthetic":
            return False
        # Only the initial send can consume a label. A playback ack can
        # arrive after another sentence has been armed or on another socket.
        alias = self._aliases.get(raw_connection_id)
        if alias is None or alias in self._closed_aliases:
            return False
        key = (alias, turn_id)
        if key not in self._bound_turns or key in self._recorded_turns:
            return False
        event: dict[str, Any] = {
            "type": "timing",
            "connectionId": alias,
            "turnId": turn_id,
            "endpoint": endpoint,
            "asr": asr,
            "firstSentence": first_sentence,
            "synthesis": synthesis,
            "send": send,
            "playback": playback,
            "audioSource": audio_source if audio_source in ("audio_track", "legacy") else "legacy",
        }
        if event["audioSource"] == "audio_track" and receive_ms is not None and write_ms is not None:
            event["receiveMs"] = receive_ms
            event["writeMs"] = write_ms
        self._recorded_turns.add(key)
        self._events.append(event)
        return True

    def record_offline(self, raw_connection_id: str) -> bool:
        if not self.enabled or raw_connection_id not in self._aliases:
            return False
        alias = self._aliases[raw_connection_id]
        if alias in self._closed_aliases:
            return False
        self._closed_aliases.add(alias)
        self._events.append({"type": "offline", "connectionId": alias})
        return True

    def events(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._events]

    def export_jsonl(self, output_path: Path) -> dict[str, Any]:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(ev, ensure_ascii=True) for ev in self._events]
        # Reserve a new file in one operation, including across simultaneous exports.
        for number in range(1, 10001):
            candidate = target if number == 1 else target.with_name(f"{target.stem}-{number}{target.suffix}")
            try:
                stream = candidate.open("x", encoding="utf-8")
            except FileExistsError:
                continue
            try:
                with stream:
                    stream.write("\n".join(lines) + ("\n" if lines else ""))
            except OSError:
                # Only remove the incomplete file created by this attempt.
                with suppress(OSError):
                    candidate.unlink()
                raise
            target = candidate
            break
        else:
            raise ValueError("计时文件编号已用完，请先归档旧记录。")
        self._last_export_path = str(target)
        self._last_export_count = len(self._events)
        return {
            "path": str(target),
            "count": len(self._events),
            "modes": {
                mode: sum(1 for (m, _) in self._recorded_slots if m == mode)
                for mode in MODES
            },
        }
