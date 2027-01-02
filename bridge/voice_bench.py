"""Separate synthetic and headset latency reports for the fixed 20-sentence suite."""

from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import dataclass
import json
import math
from typing import Any, Callable


BENCHMARK_SENTENCES: tuple[str, ...] = (
    "你好呀，今天过得怎么样？",
    "现在几点了？",
    "你真棒，帮了大忙！",
    "今天好累，陪我歇一会儿吧。",
    "帮我看看这个项目最近的改动。",
    "记住我喜欢简短的回答。",
    "查看记忆。",
    "下次提醒我检查真机测试。",
    "你叫什么名字？",
    "说说你最喜欢的一句话。",
    "这个报错应该先从哪里查？",
    "先列出今天的待办事项。",
    "把结果分成三点告诉我。",
    "刚才那个步骤我没听清，再说一遍。",
    "不用急，先整理思路再回答。",
    "这个方案有什么风险？",
    "给我一句鼓励的话。",
    "如果网络断了，任务会重跑吗？",
    "陪我聊聊接下来的计划。",
    "辛苦啦，我们准备收尾吧。",
)


MODES = ("cold", "warm", "barge_in")
ROLE_NAMES = {"naiwa": "奶蛙", "whale": "大肥鱼", "dragon": "GPT 龙娘"}
STAGES = ("endpoint_ms", "asr_ms", "first_sentence_ms", "synthesis_ms", "send_ms", "playback_ms")


@dataclass(frozen=True)
class StageTiming:
    turn_id: int
    mode: str
    endpoint_ms: float | None = None
    asr_ms: float | None = None
    first_sentence_ms: float | None = None
    synthesis_ms: float | None = None
    send_ms: float | None = None
    playback_ms: float | None = None

    source: str = "synthetic"
    receive_ms: int | None = None
    write_ms: int | None = None
    failure: str | None = None

    def problem(self) -> str | None:
        if self.failure:
            return self.failure
        if self.playback_ms is None:
            return "missing_ack"
        fields = STAGES
        if self.source == "audio_track":
            fields += ("receive_ms", "write_ms")
        for name in fields:
            value = getattr(self, name)
            if value is None:
                if name == "asr_ms" and self.source == "synthetic":
                    continue  # Text doubles bypass recognition.
                return "missing_stage"
            if type(value) not in (int, float) or not 0 <= value < math.inf:
                return "invalid_stage"
        if self.source == "audio_track" and not 0 <= self.receive_ms <= self.write_ms <= self.playback_ms <= 30000:
            return "invalid_offsets"
        return None

    @property
    def total_ms(self) -> float:
        parts = (
            self.endpoint_ms,
            self.asr_ms,
            self.first_sentence_ms,
            self.synthesis_ms,
            self.send_ms,
            self.playback_ms,
        )
        return round(sum(float(v) for v in parts if v is not None), 2)


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    idx = (len(ordered) - 1) * max(0.0, min(1.0, p))
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 2)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo), 2)


def _stage_stats(samples: list[StageTiming], field_name: str) -> dict[str, float | None]:
    vals = [getattr(s, field_name) for s in samples if getattr(s, field_name) is not None]
    return {
        "median_ms": percentile(vals, 0.50),
        "p95_ms": percentile(vals, 0.95),
    }


def summarize_benchmark(samples: list[StageTiming], *, warm_target_ms: int = 3000) -> dict[str, Any]:
    sources = {s.source for s in samples}
    if len(sources) > 1 or not sources <= {"synthetic", "audio_track"}:
        raise ValueError("Separate synthetic and audio_track runs")
    if any(s.mode not in MODES for s in samples):
        raise ValueError("Unknown benchmark mode")
    report: dict[str, Any] = {"source": next(iter(sources), None)}
    for mode in MODES:
        attempts = [s for s in samples if s.mode == mode]
        if len(attempts) > len(BENCHMARK_SENTENCES):
            raise ValueError("Split multiple benchmark runs")
        failures = Counter()
        bucket = []
        for sample in attempts:
            reason = sample.problem()
            if reason:
                failures[reason] += 1
            else:
                bucket.append(sample)
        totals = [s.total_ms for s in bucket]
        report[mode] = {
            "count": len(bucket),
            "missing": len(BENCHMARK_SENTENCES) - len(attempts),
            "failures": dict(failures),
            "median_ms": percentile(totals, 0.50),
            "p95_ms": percentile(totals, 0.95),
            "stages": {name: _stage_stats(bucket, name) for name in STAGES},
            "offsets": {name: _stage_stats(bucket, name) for name in ("receive_ms", "write_ms")},
        }
    warm = report["warm"]
    report["warm_target_ms"] = warm_target_ms
    report["warm_target_met"] = warm["count"] == len(BENCHMARK_SENTENCES) and warm["median_ms"] <= warm_target_ms
    return report


def device_report(events) -> dict[str, Any]:
    """Join labeled attempts with private timing events, never by turn ID alone."""
    slots = {}
    pending = {}
    seen = set()
    closed = set()
    role = None
    for event in events:
        kind = event["type"]
        connection = event["connectionId"]
        if not isinstance(connection, str) or not connection:
            raise ValueError("Missing connection ID")
        if kind == "offline":
            closed.add(connection)
            for key in list(pending):
                if key[0] == connection:
                    slot = pending.pop(key)
                    slots[slot] = StageTiming(key[1], slot[0], source="audio_track", failure="disconnected")
            continue
        turn = event["turnId"]
        if type(turn) is not int or turn <= 0:
            raise ValueError("Invalid turn ID")
        key = (connection, turn)
        if kind == "sample":
            # Older files have no role tags. One run must be entirely tagged or entirely legacy.
            current = event.get("roleId")
            if "roleId" in event and (not isinstance(current, str) or current not in ROLE_NAMES):
                raise ValueError("Invalid benchmark character")
            if seen and role != current:
                raise ValueError("Separate voice measurements by character")
            role = current
            mode, number = event["mode"], event["sentence"]
            slot = (mode, number)
            if mode not in MODES or type(number) is not int or not 1 <= number <= len(BENCHMARK_SENTENCES):
                raise ValueError("Invalid sentence or mode")
            if slot in slots or key in seen or connection in closed:
                raise ValueError("Duplicate sample or closed connection")
            seen.add(key)
            pending[key] = slot
            slots[slot] = StageTiming(turn, mode, source="audio_track", failure="missing_ack")
        elif kind == "timing":
            if key not in pending or event.get("playback") is None:
                continue  # Preliminary send, duplicate, unrelated or late event.
            slot = pending.pop(key)
            slots[slot] = StageTiming(
                turn, slot[0], event.get("endpoint"), event.get("asr"), event.get("firstSentence"),
                event.get("synthesis"), event.get("send"), event["playback"], source="audio_track",
                receive_ms=event.get("receiveMs"), write_ms=event.get("writeMs"),
                failure=None if event.get("audioSource") == "audio_track" else "unsupported_source",
            )
        else:
            raise ValueError("Expected sample, timing or offline")
    report = summarize_benchmark(list(slots.values()))
    report["source"] = "audio_track"
    report["roleId"] = role
    for mode in MODES:
        report[mode]["missing_sentences"] = [
            n for n in range(1, len(BENCHMARK_SENTENCES) + 1) if (mode, n) not in slots
        ]
        report[mode]["failed_sentences"] = {
            n: sample.problem() for (m, n), sample in slots.items() if m == mode and sample.problem()
        }
    return report


async def run_offline_benchmark(
    agent_factory: Callable[[str], Any],
    *,
    play_delay_ms: int = 25,
) -> dict[str, Any]:
    """Run 20 fixed sentences across cold, warm, and barge_in using synthetic doubles."""
    samples: list[StageTiming] = []
    stale_audio_detected = 0

    for mode in MODES:
        for sentence in BENCHMARK_SENTENCES:
            agent, captured = agent_factory(mode)
            if mode == "barge_in":
                # Use the same task slot as the live receive loop. Interrupt only
                # after audio starts, and don't erase frames produced during cancel.
                captured["first_frame"] = asyncio.Event()
                agent.turn = asyncio.create_task(agent.respond(text="上一句需要被打断", endpoint_ms=120))
                prior = agent.turn
                try:
                    await asyncio.wait_for(captured["first_frame"].wait(), 2)
                    captured["frames"].clear()
                    captured["audio_turns"].clear()
                    await agent.interrupt()
                    if not prior.cancelled():
                        raise RuntimeError("Prior turn was not interrupted during playback")
                finally:
                    if not prior.done():
                        prior.cancel()
                    await asyncio.gather(prior, return_exceptions=True)
                old_turn_id = agent.turn_seq
                stale = bool(captured["frames"])

            captured["last_timing"] = None
            await agent.respond(text=sentence, endpoint_ms=150 if mode != "cold" else 220)
            turn_id = agent.turn_seq
            if mode == "barge_in":
                if stale or any(t <= old_turn_id for t in captured["audio_turns"]):
                    stale_audio_detected += 1

            # Synthesize headset playback_ack using the exact captured turn_id.
            agent.started = True
            await agent._handle_playback_ack({"turn_id": turn_id, "play_delay_ms": play_delay_ms})
            rec = captured["last_timing"]
            if not rec or rec.get("turn_id") != turn_id:
                samples.append(StageTiming(turn_id, mode, failure="missing_ack"))
                continue
            samples.append(
                StageTiming(
                    turn_id=turn_id,
                    mode=mode,
                    endpoint_ms=rec.get("endpoint"),
                    asr_ms=rec.get("asr"),
                    first_sentence_ms=rec.get("first_sentence"),
                    synthesis_ms=rec.get("synthesis"),
                    send_ms=rec.get("send"),
                    playback_ms=rec.get("playback"),
                )
            )

    summary = summarize_benchmark(samples)
    summary["stale_audio_detected"] = stale_audio_detected
    summary["sentences"] = len(BENCHMARK_SENTENCES)
    return summary

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Report one annotated headset benchmark JSONL file")
    parser.add_argument("events", type=argparse.FileType("r", encoding="utf-8-sig"))
    args = parser.parse_args()
    with args.events as stream:
        print(json.dumps(device_report(json.loads(line) for line in stream if line.strip()), indent=2))
