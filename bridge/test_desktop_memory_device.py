"""Regression tests for item 02: desktop memory & share bound to paired device."""

from __future__ import annotations

from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import desktop_host
from desktop_host import Desktop
from memory import Memory
from pairing import MemoryPairingStore, PairingManager


DEV_A = "headset_A_11111111"
DEV_B = "headset_B_22222222"


class DesktopMemoryDeviceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ws_alpha = self.root / "ws-alpha"
        self.ws_beta = self.root / "ws-beta"
        self.ws_alpha.mkdir()
        self.ws_beta.mkdir()
        self.db = self.root / "naiwa.sqlite3"
        self.mem_alpha = Memory(self.db, self.ws_alpha)
        self.mem_beta = Memory(self.db, self.ws_beta)

        self.store = MemoryPairingStore()
        self.pairing = PairingManager(store=self.store, timeout=5.0)
        self.published: list[dict] = []
        self.patcher = patch("desktop_host.publish", side_effect=lambda **kw: self.published.append(kw))
        self.patcher.start()

        self.desktop = Desktop("127.0.0.1")
        self.desktop.bind_pairing(self.pairing)
        self.desktop.runtime = SimpleNamespace(memory=self.mem_alpha, journal=None, proactive=None)

    def tearDown(self):
        self.patcher.stop()
        self.tmp.cleanup()

    def _pair_device(self, device_id: str, name: str):
        self.pairing.devices[device_id] = {
            "device_id": device_id,
            "device_name": name,
            "salt": "00",
            "token_hash": "hash-" + device_id,
            "paired_at": "2026-12-26T10:00:00+00:00",
            "last_peer": "192.168.1.10",
            "last_seen": "2026-12-26T10:00:00+00:00",
        }
        self.pairing._save()

    def _last(self, event_type: str) -> dict:
        return next(ev for ev in reversed(self.published) if ev.get("type") == event_type)

    def test_paired_devices_reject_missing_or_unknown_device_id(self):
        self._pair_device(DEV_A, "Headset A")
        self.desktop.command({"type": "remember", "character": "whale", "text": "误入空分区"})
        self.assertEqual(self._last("warning")["type"], "warning")
        self.assertEqual([], self.mem_alpha.facts(device_id="", character_id="whale"))
        self.assertEqual([], self.mem_alpha.facts(device_id=DEV_A, character_id="whale"))

        self.published.clear()
        self.desktop.command({
            "type": "share_confirm",
            "character": "whale",
            "target": "dragon",
            "summary": "无设备摘要",
        })
        self.assertEqual(self._last("warning")["type"], "warning")
        self.assertEqual([], self.mem_alpha.list_shares(device_id=""))
        self.assertEqual([], self.mem_alpha.list_shares(device_id=DEV_A))

        self.published.clear()
        self.desktop.command({"type": "remember", "deviceId": "ghost_9999", "character": "whale", "text": "未知设备"})
        self.assertEqual(self._last("warning")["type"], "warning")
        self.assertEqual([], self.mem_alpha.facts(device_id="ghost_9999", character_id="whale"))

    def test_scoped_remember_share_revoke_and_echoed_context(self):
        self._pair_device(DEV_A, "Headset A")
        self._pair_device(DEV_B, "Headset B")

        self.desktop.command({
            "type": "remember",
            "deviceId": DEV_A,
            "character": "whale",
            "text": "大肥鱼喜欢简短结果",
            "reqId": 10,
        })
        facts_ev = self._last("facts")
        self.assertEqual(facts_ev["deviceId"], DEV_A)
        self.assertEqual(facts_ev["character"], "whale")
        self.assertEqual(facts_ev["reqId"], 10)
        self.assertFalse(facts_ev["localOnly"])
        self.assertEqual(["大肥鱼喜欢简短结果"], self.mem_alpha.facts(device_id=DEV_A, character_id="whale"))
        self.assertEqual([], self.mem_alpha.facts(device_id=DEV_B, character_id="whale"))
        self.assertEqual([], self.mem_beta.facts(device_id=DEV_A, character_id="whale"))

        self.desktop.command({
            "type": "share_preview",
            "deviceId": DEV_A,
            "character": "whale",
            "target": "dragon",
            "summary": "已完成配对检查",
            "reqId": 11,
        })
        prev_ev = self._last("share_preview_result")
        self.assertEqual(prev_ev["deviceId"], DEV_A)
        self.assertEqual(prev_ev["character"], "whale")
        self.assertEqual(prev_ev["reqId"], 11)
        self.assertTrue(prev_ev["preview"]["ok"])

        self.desktop.command({
            "type": "share_confirm",
            "deviceId": DEV_A,
            "character": "whale",
            "target": "dragon",
            "summary": "已完成配对检查",
            "reqId": 12,
        })
        self.assertTrue(any("已完成配对检查" in f for f in self.mem_alpha.model_facts(device_id=DEV_A, character_id="dragon")))
        self.assertEqual([], self.mem_alpha.model_facts(device_id=DEV_B, character_id="dragon"))
        self.assertEqual([], self.mem_beta.model_facts(device_id=DEV_A, character_id="dragon"))

        share_id = self.mem_alpha.list_shares(device_id=DEV_A)[0]["id"]
        # Cross-device revoke from DEV_B must fail and keep DEV_A's share intact.
        self.published.clear()
        self.desktop.command({
            "type": "share_revoke",
            "deviceId": DEV_B,
            "character": "dragon",
            "shareId": share_id,
            "reqId": 13,
        })
        self.assertEqual(self._last("warning")["type"], "warning")
        self.assertTrue(any("已完成配对检查" in f for f in self.mem_alpha.model_facts(device_id=DEV_A, character_id="dragon")))

        # Revoking from DEV_A removes it from dragon's next model_facts().
        self.desktop.command({
            "type": "share_revoke",
            "deviceId": DEV_A,
            "character": "dragon",
            "shareId": share_id,
            "reqId": 14,
        })
        self.assertFalse(any("已完成配对检查" in f for f in self.mem_alpha.model_facts(device_id=DEV_A, character_id="dragon")))

    def test_pause_memory_hides_both_private_facts_and_received_shares(self):
        self._pair_device(DEV_A, "Headset A")
        self.mem_alpha.add_fact("龙娘私有笔记", device_id=DEV_A, character_id="dragon")
        self.mem_alpha.confirm_share("whale", "dragon", "来自大肥鱼的进度摘要", device_id=DEV_A)

        before = self.mem_alpha.model_facts(device_id=DEV_A, character_id="dragon")
        self.assertEqual(2, len(before))

        self.desktop.command({"type": "share", "deviceId": DEV_A, "character": "dragon", "enabled": False, "reqId": 20})
        self.assertEqual([], self.mem_alpha.model_facts(device_id=DEV_A, character_id="dragon"))

        self.desktop.command({"type": "share", "deviceId": DEV_A, "character": "dragon", "enabled": True, "reqId": 21})
        self.assertEqual(2, len(self.mem_alpha.model_facts(device_id=DEV_A, character_id="dragon")))

    def test_local_partition_stays_separate_after_device_pairs(self):
        self.desktop.command({"type": "remember", "deviceId": "", "character": "naiwa", "text": "本机未配对笔记", "reqId": 1})
        ev = self._last("facts")
        self.assertTrue(ev["localOnly"])
        self.assertEqual(["本机未配对笔记"], self.mem_alpha.facts(device_id="", character_id="naiwa"))

        # Pairing a device later must NOT auto-merge local partition records.
        self._pair_device(DEV_A, "Headset A")
        self.desktop.command({"type": "facts", "deviceId": DEV_A, "character": "naiwa", "reqId": 2})
        ev2 = self._last("facts")
        self.assertFalse(ev2["localOnly"])
        self.assertEqual([], ev2["items"])
        self.assertEqual(["本机未配对笔记"], self.mem_alpha.facts(device_id="", character_id="naiwa"))


if __name__ == "__main__":
    unittest.main()
