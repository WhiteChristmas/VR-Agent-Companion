"""Offline 20-sentence voice latency and barge-in isolation benchmark."""

from __future__ import annotations

import asyncio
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


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    idx = (len(ordered) - 1) * max(0.0, min(1.0, p))
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 2)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo), 2)


def _stage_stats(samples: list[StageTiming], field_name: str) -> dict[str, float]:
    vals = [getattr(s, field_name) for s in samples if getattr(s, field_name) is not None]
    return {
        "median_ms": percentile(vals, 0.50),
        "p95_ms": percentile(vals, 0.95),
    }


def summarize_benchmark(samples: list[StageTiming], *, warm_target_ms: int = 3000) -> dict[str, Any]:
    report: dict[str, Any] = {}
    for mode in ("cold", "warm", "barge_in"):
        bucket = [s for s in samples if s.mode == mode]
        totals = [s.total_ms for s in bucket]
        report[mode] = {
            "count": len(bucket),
            "median_ms": percentile(totals, 0.50),
            "p95_ms": percentile(totals, 0.95),
            "stages": {
                name: _stage_stats(bucket, name)
                for name in ("endpoint_ms", "asr_ms", "first_sentence_ms", "synthesis_ms", "send_ms", "playback_ms")
            },
        }
    warm_median = report["warm"]["median_ms"]
    report["warm_target_ms"] = warm_target_ms
    report["warm_target_met"] = bool(report["warm"]["count"] > 0 and warm_median <= warm_target_ms)
    return report


async def run_offline_benchmark(
    agent_factory: Callable[[str], Any],
    *,
    play_delay_ms: int = 25,
) -> dict[str, Any]:
    """Run 20 fixed sentences across cold, warm, and barge_in using synthetic doubles."""
    samples: list[StageTiming] = []
    stale_audio_detected = 0

    for mode in ("cold", "warm", "barge_in"):
        for idx, sentence in enumerate(BENCHMARK_SENTENCES):
            agent, captured = agent_factory(mode)
            if mode == "barge_in":
                # Kick off a prior turn, interrupt it, and verify zero old frames leak into the new turn.
                prior = asyncio.create_task(agent.respond(text="上一句需要被打断", endpoint_ms=120))
                await asyncio.sleep(0.01)
                await agent.interrupt()
                await asyncio.gather(prior, return_exceptions=True)
                old_turn_id = agent.turn_seq
                captured["audio_turns"].clear()
                captured["frames_after_interrupt"] = []

            await agent.respond(text=sentence, endpoint_ms=150 if mode != "cold" else 220)
            turn_id = agent.turn_seq
            if mode == "barge_in":
                if any(t <= old_turn_id for t in captured["audio_turns"]):
                    stale_audio_detected += 1

            # Synthesize headset playback_ack using the exact captured turn_id.
            agent.started = True
            await agent._handle_playback_ack({"turn_id": turn_id, "play_delay_ms": play_delay_ms})
            rec = captured["last_timing"]
            if rec is None:
                raise AssertionError(f"Missing timing record for {mode} sentence {idx}: {sentence}")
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
