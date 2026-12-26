"""Unit tests for bounded proactive companion policy (A1)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest

from proactive import ProactivePolicy, in_quiet_hours


class ProactivePolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "naiwa.sqlite3"
        self.ws = self.root / "workspace"
        self.ws.mkdir()
        self.policy = ProactivePolicy(self.db, self.ws)

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_disabled_never_delivers(self):
        cfg = self.policy.config()
        self.assertFalse(cfg["enabled"])
        noon = datetime(2026, 12, 26, 12, 0)
        dec = self.policy.can_deliver("evt-1", device_id="dev-a", summary="喝水", now=noon)
        self.assertFalse(dec.allowed)
        self.assertEqual(dec.reason, "disabled")

    def test_quiet_hours_cross_midnight_and_daytime(self):
        self.assertTrue(in_quiet_hours(datetime(2026, 12, 26, 22, 0), "22:00", "08:00"))
        self.assertTrue(in_quiet_hours(datetime(2026, 12, 26, 23, 30), "22:00", "08:00"))
        self.assertTrue(in_quiet_hours(datetime(2026, 12, 27, 2, 0), "22:00", "08:00"))
        self.assertFalse(in_quiet_hours(datetime(2026, 12, 27, 8, 0), "22:00", "08:00"))
        self.assertFalse(in_quiet_hours(datetime(2026, 12, 27, 15, 0), "22:00", "08:00"))

        self.assertTrue(in_quiet_hours(datetime(2026, 12, 26, 13, 15), "13:00", "15:00"))
        self.assertFalse(in_quiet_hours(datetime(2026, 12, 26, 15, 0), "13:00", "15:00"))
        self.assertFalse(in_quiet_hours(datetime(2026, 12, 26, 12, 0), "09:00", "09:00"))

        self.policy.update_config(enabled=True, quiet_start="22:00", quiet_end="08:00")
        for dt in (datetime(2026, 12, 26, 23, 30), datetime(2026, 12, 27, 2, 0)):
            dec = self.policy.can_deliver("evt-quiet", now=dt)
            self.assertFalse(dec.allowed)
            self.assertEqual(dec.reason, "quiet_hours")

    def test_suppression_states_and_snooze_and_dismiss(self):
        self.policy.update_config(enabled=True, quiet_start="22:00", quiet_end="08:00")
        noon = datetime(2026, 12, 26, 12, 0)
        for flag in ("focus", "dnd", "in_call", "active_turn", "dismissed"):
            dec = self.policy.can_deliver(f"evt-{flag}", now=noon, state={flag: True})
            self.assertFalse(dec.allowed)
            self.assertEqual(dec.reason, flag)

        self.policy.snooze(30, now=noon.timestamp())
        dec_snoozed = self.policy.can_deliver("evt-snooze", now=noon + timedelta(minutes=10))
        self.assertFalse(dec_snoozed.allowed)
        self.assertEqual(dec_snoozed.reason, "snoozed")

        # After snooze expires, dismiss blocks that exact key.
        after_snooze = noon + timedelta(minutes=31)
        self.assertTrue(self.policy.dismiss("evt-dismiss-me", device_id="dev-a", now=after_snooze.timestamp()))
        dec_dismissed = self.policy.can_deliver("evt-dismiss-me", device_id="dev-a", now=after_snooze)
        self.assertFalse(dec_dismissed.allowed)
        self.assertEqual(dec_dismissed.reason, "already_delivered")

        dec_fresh = self.policy.can_deliver("evt-ok", device_id="dev-a", now=after_snooze)
        self.assertTrue(dec_fresh.allowed)
        self.assertEqual(dec_fresh.reason, "ok")

    def test_daily_cap_and_min_interval(self):
        self.policy.update_config(
            enabled=True,
            quiet_start="22:00",
            quiet_end="08:00",
            daily_limit=2,
            min_interval_sec=3600,
        )
        t0 = datetime(2026, 12, 26, 9, 0)
        self.assertTrue(self.policy.can_deliver("evt-1", now=t0).allowed)

        too_soon = self.policy.can_deliver("evt-2", now=t0 + timedelta(minutes=20))
        self.assertFalse(too_soon.allowed)
        self.assertEqual(too_soon.reason, "min_interval")

        self.assertTrue(self.policy.can_deliver("evt-2", now=t0 + timedelta(minutes=61)).allowed)

        capped = self.policy.can_deliver("evt-3", now=t0 + timedelta(hours=3))
        self.assertFalse(capped.allowed)
        self.assertEqual(capped.reason, "daily_limit")

        # Next day resets daily cap.
        tomorrow = datetime(2026, 12, 27, 9, 0)
        self.assertTrue(self.policy.can_deliver("evt-3", now=tomorrow).allowed)

    def test_once_only_across_midnight_restart_and_two_devices(self):
        self.policy.update_config(enabled=True, quiet_start="03:00", quiet_end="04:00", daily_limit=5, min_interval_sec=60)
        late = datetime(2026, 12, 26, 23, 59)
        after_midnight = datetime(2026, 12, 27, 0, 5)

        self.assertTrue(self.policy.can_deliver("daily-stretch-1", device_id="headset-A", now=late).allowed)

        restarted = ProactivePolicy(self.db, self.ws)
        replay = restarted.can_deliver("daily-stretch-1", device_id="headset-B", now=after_midnight)
        self.assertFalse(replay.allowed)
        self.assertEqual(replay.reason, "already_delivered")

        def race(dev_id: str) -> bool:
            p = ProactivePolicy(self.db, self.ws)
            return p.can_deliver("race-event", device_id=dev_id, now=datetime(2026, 12, 27, 10, 0)).allowed

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(race, ["headset-A", "headset-B"]))
        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 1)

    def test_update_validation_rejects_bad_values(self):
        with self.assertRaises(ValueError):
            self.policy.update_config(quiet_start="25:00")
        with self.assertRaises(ValueError):
            self.policy.update_config(daily_limit=99)
        with self.assertRaises(ValueError):
            self.policy.update_config(min_interval_sec=10)
        with self.assertRaises(ValueError):
            self.policy.snooze(-5)


if __name__ == "__main__":
    unittest.main()
