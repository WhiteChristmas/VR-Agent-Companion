"""Tests for V1 6-stage voice latency telemetry, barge-in guard, and 20-sentence benchmark."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from desktop_host import ObservedSocket

from agent import AgentSession
from memory import Memory
from voice_bench import BENCHMARK_SENTENCES, StageTiming, run_offline_benchmark, summarize_benchmark


class FakeSocket:
    def __init__(self, captured):
        self.captured = captured

    def timing(self, asr, thinking, synthesis, *, endpoint=None, first_sentence=None,
               send=None, playback=None, turn_id=None):
        self.captured["last_timing"] = {
            "endpoint": endpoint,
            "asr": asr,
            "thinking": thinking,
            "first_sentence": first_sentence,
            "synthesis": synthesis,
            "send": send,
            "playback": playback,
            "turn_id": turn_id,
        }

    async def send(self, payload):
        if isinstance(payload, str):
            event = json.loads(payload)
            if event.get("type") == "audio_turn":
                self.captured["audio_turns"].append(event["turn_id"])
            return
        self.captured["frames"].append(payload)


class VoiceBenchTests(unittest.IsolatedAsyncioTestCase):
    async def test_playback_offsets_are_validated_and_counted_once(self):
        ws = ObservedSocket(SimpleNamespace(remote_address=("127.0.0.1", 1234)))
        session = AgentSession(ws, Path.cwd(), None, None, None, None, AsyncMock())
        record = dict(endpoint=1, asr=2, thinking=3, first_sentence=3, synthesis=4, send=5)
        session.pending_timings[1] = record
        ack = dict(turn_id=1, source="audio_track", receive_ms=7, write_ms=12, play_delay_ms=25)
        with patch("desktop_host.publish") as publish:
            for invalid in (dict(turn_id=True), dict(write_ms=True), dict(write_ms=26),
                            dict(receive_ms=13), dict(receive_ms=-1), dict(source="unknown")):
                await session._handle_playback_ack(ack | invalid)
            publish.assert_not_called()
            await session._handle_playback_ack(ack)
            await session._handle_playback_ack(ack)
            publish.assert_called_once_with(type="timing", turnId=1, endpoint=1, asr=2,
                                            thinking=3, firstSentence=3, synthesis=4, send=5,
                                            playback=25, total=40, audioSource="audio_track",
                                            receiveMs=7, writeMs=12)
            session.pending_timings[2] = record
            await session._handle_playback_ack(dict(turn_id=2, play_delay_ms=7))
            self.assertEqual("legacy", publish.call_args.kwargs["audioSource"])

    def test_twenty_unique_sentences_and_summary_metrics(self):
        self.assertEqual(20, len(BENCHMARK_SENTENCES))
        self.assertEqual(20, len(set(BENCHMARK_SENTENCES)))
        samples = [
            StageTiming(i, "cold", 100, 200, 500, 800, 20, 40) for i in range(20)
        ] + [
            StageTiming(i, "warm", 80, 120, 300, 400, 15, 25) for i in range(20)
        ] + [
            StageTiming(i, "barge_in", 90, 130, 320, 420, 18, 30) for i in range(20)
        ]
        summary = summarize_benchmark(samples)
        self.assertEqual(20, summary["warm"]["count"])
        self.assertEqual(940.0, summary["warm"]["median_ms"])
        self.assertEqual(940.0, summary["warm"]["p95_ms"])
        self.assertTrue(summary["warm_target_met"])
        self.assertEqual(1660.0, summary["cold"]["median_ms"])

    async def test_offline_20_sentence_benchmark_has_zero_stale_audio_and_tracks_playback_ack(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory = Memory(root / "bench.sqlite3", root)
            seen_timings = 0

            def factory(mode):
                nonlocal seen_timings
                captured = {"audio_turns": [], "frames": [], "last_timing": None}
                ws = FakeSocket(captured)
                speaker = AsyncMock()
                speaker.provider = "windows"

                async def synth(text, local=False):
                    await asyncio.sleep(0.002 if mode != "cold" else 0.006)
                    return b"\x10\x00" * 960

                speaker.synthesize.side_effect = synth
                brain = AsyncMock()
                brain.answer.return_value = "收到，这就帮你整理好。"

                async def fake_execute(name, args, workspace, on_progress=None, **kwargs):
                    return {"local_time": "2026-12-26 16:00"}

                agent = AgentSession(ws, root, brain, speaker, None, memory, fake_execute)
                agent.started = True
                return agent, captured

            report = await run_offline_benchmark(factory, play_delay_ms=25)
            self.assertEqual(20, report["sentences"])
            self.assertEqual(0, report["stale_audio_detected"])
            self.assertTrue(report["warm_target_met"])
            self.assertEqual(25.0, report["warm"]["stages"]["playback_ms"]["median_ms"])
            for mode in ("cold", "warm", "barge_in"):
                self.assertEqual(20, report[mode]["count"])
                self.assertIsNotNone(report[mode]["stages"]["synthesis_ms"]["median_ms"])
                self.assertGreater(report[mode]["median_ms"], 0)
