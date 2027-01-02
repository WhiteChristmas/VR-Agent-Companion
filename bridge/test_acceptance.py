"""Acceptance reports use synthetic fixtures only. No device or real logs."""
import unittest
from unittest.mock import patch

from acceptance import CHECKS, METRICS, MODES, OPTIONS, ROLE_NAMES, render, template


def warm_events():
    for number in range(1, 21):
        common = dict(connectionId="private-host", turnId=number)
        yield dict(type="sample", mode="warm", sentence=number, **common)
        yield dict(type="timing", audioSource="audio_track", endpoint=100, asr=300,
                   firstSentence=500, synthesis=400, send=20, playback=100, receiveMs=5,
                   writeMs=30, text="private-conversation", **common)


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.record = template()

    def test_role_must_match_measurement_and_slowest_stage_is_identified(self):
        events = list(warm_events())
        for event in events[::2]:
            event["roleId"] = "whale"
        with self.assertRaises(ValueError):
            render(self.record | {"测量角色": "奶蛙"}, events)
        text = render(self.record | {"测量角色": "大肥鱼"}, events)
        self.assertIn("热启动耗时最长的阶段为模型首句", text)
        self.assertIn("500.0", text)

    def test_empty_record_cannot_pass(self):
        report = render(self.record, [])
        self.assertIn("热启动中位数 ≤ 3 秒 · 待验", report)
        self.assertIn("| 冷启动 | 0 | 20 | 0 | 待验", report)
        for item in CHECKS:
            self.assertIn("待验 · " + item, report)

    def test_missing_git_cannot_claim_a_verified_build(self):
        with patch("acceptance.subprocess.check_output", side_effect=FileNotFoundError):
            record = template()
        record.update({key: values[0] for key, values in OPTIONS.items()})
        record.update(系统版本="6.3", 发生回退="否")
        record["体验"][CHECKS[0]] = "通过"
        text = render(record, list(warm_events()))
        self.assertIn("提交 `未知`", text)
        self.assertIn("热启动中位数 ≤ 3 秒 · 待验", text)

    def test_three_role_summary_rejects_mixed_builds_and_untagged_or_repeated_samples(self):
        from acceptance import render_all
        self.record.update({key: values[0] for key, values in OPTIONS.items()})
        self.record.update(系统版本="6.3", 发生回退="否", 提交="ce29064a3efb")
        self.record["体验"][CHECKS[0]] = "通过"
        records = {k: self.record | {"测量角色": name} for k, name in ROLE_NAMES.items()}
        runs = {}
        for key in ROLE_NAMES:
            runs[key] = []
            for mode in MODES:
                for event in warm_events():
                    event["connectionId"] = mode + "-private"
                    if event["type"] == "sample":
                        event.update(mode=mode, roleId=key)
                    runs[key].append(event)
        text = render_all(records, runs)
        self.assertIn("180 / 180", text)
        self.assertEqual(3, text.count("秒 · 达到"))
        self.assertNotIn("private", text)
        self.assertIn("120 / 180", render_all(records, runs | {"dragon": []}))
        records["whale"]["发生回退"] = "是"
        self.assertEqual(2, render_all(records, runs).count("秒 · 达到"))
        with self.assertRaises(ValueError):
            render_all(records, runs | {"dragon": runs["naiwa"]})
        with self.assertRaises(ValueError):
            render_all(records, runs | {"dragon": list(warm_events())})
        records["dragon"]["提交"] = "403012f81834"
        with self.assertRaises(ValueError):
            render_all(records, runs)

    def test_summary_excludes_identifiers_and_unreviewed_input(self):
        self.record["备注"] = "private-local"
        events = list(warm_events())
        text = render(self.record, events)
        self.assertNotIn("private", text)
        self.assertIn("| 热启动 | 20 | 0 | 0 | 1420.0 | 1420.0 | 5.0 | 100.0 |", text)
        self.assertIn("| 热启动 | 100.0 / 100.0 | 300.0 / 300.0 | 500.0 / 500.0 | "
                      "400.0 / 400.0 | 20.0 / 20.0 | 100.0 / 100.0 |", text)
        self.assertIn("热启动中位数 ≤ 3 秒 · 待验", text)
        events.pop()
        self.assertIn("热启动第 20 句 · 缺少播放回执", render(self.record, events))

    def test_goal_requires_confirmed_environment_without_fallback(self):
        self.record.update({key: values[0] for key, values in OPTIONS.items()})
        self.record["系统版本"] = "6.0"
        self.record["体验"][CHECKS[0]] = "通过"
        events = list(warm_events())
        self.assertIn("热启动中位数 ≤ 3 秒 · 待验", render(self.record, events))
        self.record["发生回退"] = "否"
        self.assertIn("热启动中位数 ≤ 3 秒 · 达到", render(self.record, events))
        self.assertIn("热启动中位数 ≤ 3 秒 · 待验", render(self.record, events[:-1]))
        for event in events[1::2]:
            event["synthesis"] = 3500
        self.assertIn("热启动中位数 ≤ 3 秒 · 未达到", render(self.record, events))

    def test_reject_synthetic_unstructured_and_invalid_metrics(self):
        with self.assertRaises(ValueError):
            render(self.record, [{"source": "synthetic"}])
        with self.assertRaises(ValueError):
            render(self.record, [{"source": "local_synthesis"}])
        for key, value in [("设备型号", "private-host"), ("系统版本", "email@example.com"),
                           (METRICS[0], float("nan")), (METRICS[1], True), ("提交", "private-token")]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                render(self.record | {key: value}, [])
