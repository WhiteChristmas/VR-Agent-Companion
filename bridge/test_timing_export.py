"""Unit tests for opt-in privacy-filtered 08c timing JSONL exporter."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from acceptance import render as render_acceptance
from timing_export import TimingExporter
from voice_bench import device_report


class TimingExporterTests(unittest.TestCase):
    def test_exported_count_tracks_ack_arriving_after_save(self):
        exp = TimingExporter(enabled=True)
        exp.arm_sentence(1)
        exp.on_turn_started("a", 1, role_id="dragon")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "timing.jsonl"
            exp.export_jsonl(target)
            exp.record_timing("a", 1, playback=10)
            self.assertEqual(exp.status()["lastExportEventCount"], 1)
            self.assertEqual(exp.status()["eventCount"], 2)
            exp.export_jsonl(target)
            self.assertEqual(exp.status()["lastExportEventCount"], 2)
            self.assertEqual(exp.reset()["lastExportEventCount"], 0)

    def test_cannot_export_unrecognized_role_or_claim_another_characters_record(self):
        exp = TimingExporter(enabled=True)
        exp.arm_sentence(1)
        self.assertFalse(exp.on_turn_started("host", 1, role_id="private-path"))
        self.assertTrue(exp.on_turn_started("host", 2, role_id="whale"))
        exp.stop()
        exp.start()
        exp.arm_sentence(2)
        self.assertFalse(exp.on_turn_started("host", 3, role_id="dragon"))
        self.assertTrue(exp.on_turn_started("host", 4, role_id="whale"))
        self.assertNotIn("private", str(exp.events()) + str(exp.status()))
        self.assertEqual(device_report(exp.events())["roleId"], "whale")
        for other in (None, "dragon", "private-host"):
            events = exp.events()
            if other is None:
                del events[-1]["roleId"]
            else:
                events[-1]["roleId"] = other
            with self.assertRaises(ValueError):
                device_report(events)
        exp.reset()
        exp.arm_sentence(1)
        self.assertTrue(exp.on_turn_started("host", 5, role_id="dragon"))
        self.assertEqual(exp.status()["roleId"], "dragon")

    def test_repeated_exports_preserve_previous_runs_and_report_actual_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "voice-timing-warm.jsonl"
            target.write_bytes(b"previous run\n")
            for number in (2, 3):
                exp = TimingExporter(enabled=True)
                exp.arm_sentence(number)
                exp.on_turn_started("private", number)
                saved = exp.export_jsonl(target)
                expected = target.with_name(f"voice-timing-warm-{number}.jsonl")
                self.assertEqual(saved["path"], str(expected))
                self.assertEqual(exp.status()["lastExportPath"], str(expected))
            self.assertEqual(target.read_bytes(), b"previous run\n")
            for number in (2, 3):
                path = target.with_name(f"voice-timing-warm-{number}.jsonl")
                self.assertEqual(json.loads(path.read_text())["sentence"], number)

    def test_unbound_ack_cannot_take_next_sentence_or_create_alias(self):
        exp = TimingExporter(enabled=True)
        self.assertFalse(exp.on_turn_started("old", 1))
        exp.arm_sentence(3)
        self.assertFalse(exp.record_timing("old", 1, playback=33))
        self.assertFalse(exp.record_timing("other", 2, playback=22))
        self.assertFalse(exp.record_offline("other"))
        self.assertEqual(exp.events(), [])
        self.assertEqual(exp.status()["armed"], {"mode": "warm", "sentence": 3})
        self.assertTrue(exp.on_turn_started("active", 1))
        self.assertEqual(exp.events()[0]["connectionId"], "c1")
        self.assertFalse(exp.record_timing("old", 1, playback=11))
        self.assertTrue(exp.record_timing("active", 1, playback=44))
        self.assertEqual(exp.events()[-1]["playback"], 44)

    def test_pause_and_reset_do_not_resume_pending_ack(self):
        exp = TimingExporter(enabled=True)
        exp.arm_sentence(1)
        exp.on_turn_started("a", 1)
        self.assertEqual(exp.status()["pendingCount"], 1)
        exp.stop()
        self.assertEqual(exp.status()["pendingCount"], 0)
        self.assertEqual(exp.status()["ackCount"], 0)
        exp.start()
        exp.arm_sentence(2)
        self.assertFalse(exp.record_timing("a", 1, playback=30))
        self.assertEqual(device_report(exp.events())["warm"]["failed_sentences"], {1: "missing_ack"})
        exp.on_turn_started("a", 2)
        exp.reset()
        exp.arm_sentence(1)
        self.assertFalse(exp.record_timing("a", 2, playback=40))
        self.assertEqual(exp.events(), [])

    def test_default_off_records_nothing(self):
        exp = TimingExporter()
        self.assertFalse(exp.status()["enabled"])
        self.assertFalse(exp.on_turn_started("raw-secret-socket-id", 1))
        self.assertFalse(
            exp.record_timing(
                "raw-secret-socket-id",
                1,
                endpoint=100,
                asr=120,
                first_sentence=200,
                synthesis=400,
                send=5,
                playback=50,
                audio_source="audio_track",
                receive_ms=10,
                write_ms=20,
            )
        )
        self.assertFalse(exp.record_offline("raw-secret-socket-id"))
        self.assertEqual([], exp.events())

    def test_privacy_aliases_dedup_cancel_fallback_disconnect_and_report_compat(self):
        exp = TimingExporter()
        exp.start(mode="warm", sentence=1)

        # Cancel armed sentence cleanly without emitting any event.
        exp.arm_sentence(1, mode="warm")
        exp.cancel_armed()
        self.assertFalse(exp.on_turn_started("secret-conn-alpha", 99))
        self.assertEqual([], exp.events())

        # Sentence 1: normal audio_track timing + duplicate ack ignored.
        exp.arm_sentence(1, mode="warm")
        self.assertTrue(exp.on_turn_started("secret-conn-alpha", 1))
        self.assertTrue(
            exp.record_timing(
                "secret-conn-alpha",
                1,
                endpoint=150,
                asr=110,
                first_sentence=220,
                synthesis=380,
                send=6,
                playback=60,
                audio_source="audio_track",
                receive_ms=8,
                write_ms=18,
            )
        )
        self.assertFalse(
            exp.record_timing(
                "secret-conn-alpha",
                1,
                endpoint=150,
                asr=110,
                first_sentence=220,
                synthesis=380,
                send=6,
                playback=99,
                audio_source="audio_track",
                receive_ms=8,
                write_ms=18,
            )
        )
        # Cannot re-arm an already recorded slot.
        with self.assertRaises(ValueError):
            exp.arm_sentence(1, mode="warm")

        # Sentence 2: legacy fallback recorded and flagged unsupported_source.
        exp.arm_sentence(2, mode="warm")
        self.assertTrue(exp.on_turn_started("secret-conn-alpha", 2))
        self.assertTrue(
            exp.record_timing(
                "secret-conn-alpha",
                2,
                endpoint=150,
                asr=110,
                first_sentence=200,
                synthesis=300,
                send=5,
                playback=40,
                audio_source="legacy",
            )
        )

        # Sentence 3: disconnect mid-turn on second connection alias (c2).
        exp.arm_sentence(3, mode="cold")
        self.assertTrue(exp.on_turn_started("secret-conn-beta", 1))
        self.assertTrue(exp.record_offline("secret-conn-beta"))
        self.assertEqual(exp.status()["pendingCount"], 0)
        self.assertEqual(exp.status()["ackCount"], 2)
        self.assertFalse(exp.record_offline("secret-conn-beta"))

        # Synthetic events are ignored.
        exp.arm_sentence(4, mode="warm")
        self.assertFalse(
            exp.record_timing(
                "secret-conn-alpha",
                4,
                endpoint=10,
                asr=10,
                first_sentence=10,
                synthesis=10,
                send=1,
                playback=5,
                audio_source="synthetic",
            )
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "voice-run.jsonl"
            summary = exp.export_jsonl(out_path)
            raw_text = out_path.read_text(encoding="utf-8")
            self.assertNotIn("secret-conn-alpha", raw_text)
            self.assertNotIn("secret-conn-beta", raw_text)
            self.assertNotIn("deviceId", raw_text)
            self.assertNotIn("peer", raw_text)
            self.assertNotIn("transcript", raw_text)
            self.assertNotIn("audio", raw_text.replace("audioSource", "").replace("audio_track", ""))
            self.assertIn('"connectionId": "c1"', raw_text)
            self.assertIn('"connectionId": "c2"', raw_text)
            self.assertEqual(summary["modes"]["warm"], 2)
            self.assertEqual(summary["modes"]["cold"], 1)

            loaded = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
            report = device_report(loaded)
            self.assertEqual(report["warm"]["count"], 1)
            self.assertEqual(report["warm"]["failed_sentences"][2], "unsupported_source")
            self.assertEqual(report["cold"]["failed_sentences"][3], "disconnected")

            # Directly accepted by acceptance.render().
            rec = {
                "提交": "4b29b0f",
                "版本": "6.0.0",
                "构建号": 35,
                "系统版本": "6.3.3",
                "设备型号": "PICO Space Pro",
                "网络": "Wi-Fi 6",
                "测量角色": "奶蛙",
                "合成引擎": "CosyVoice 3",
                "预热": "按场景区分",
                "发生回退": "否",
                "帧耗时 P95（ms）": None,
                "峰值内存（MiB）": None,
                "体验": {},
            }
            md = render_acceptance(rec, loaded)
            self.assertIn("## 语音延迟", md)
            self.assertIn("冷启动第 3 句 · 断线", md)
            self.assertIn("热启动第 2 句 · 来源不支持", md)


if __name__ == "__main__":
    unittest.main()
