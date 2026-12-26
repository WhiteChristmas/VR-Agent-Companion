"""Unit tests for bounded proactive companion policy (A1)."""

import asyncio
import json
from unittest.mock import AsyncMock, patch

from runtime import AgentRuntime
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


class RestDeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch("runtime.load_recognizer", return_value=None))
        self.enterContext(patch("runtime.Speaker"))
        self.runtime = self.restart()
        self.policy = self.runtime.proactive

    def restart(self):
        return AgentRuntime(self.root, self.root / "test.db", None, "", local_only=True)

    def session(self, ident="device_a", runtime=None):
        ws = AsyncMock(device_id=ident, host_id="pc", cert_fingerprint="test")
        return (runtime or self.runtime).session(ws)

    @staticmethod
    def lines(session):
        return [json.loads(call.args[0])["text"] for call in session.ws.send.await_args_list
                if json.loads(call.args[0])["type"] == "transcript"]

    async def chat(self, available, character="whale"):
        session = self.session()
        session.ws.__aiter__.return_value = [
            json.dumps(dict(type="start", character=character)),
            json.dumps(dict(type="rest_opportunity", available=available)),
            json.dumps(dict(type="stop")),
        ]
        await session.handle_client_messages()
        return self.lines(session)

    async def test_explicit_reminder_survives_disabled_policy_and_opportunity_is_silent(self):
        self.runtime.memory.command("下次提醒我喝茶", device_id="device_a", character_id="whale")
        lines = await self.chat(True)
        self.assertTrue(any("喝茶" in text for text in lines))
        self.assertFalse(any("浮出水面" in text for text in lines))
        self.policy.update_config(enabled=True, quiet_start="00:00", quiet_end="00:00")
        for flag in (False, None, "true"):
            self.assertFalse(any("浮出水面" in text for text in await self.chat(flag)))
        self.assertTrue(any("浮出水面" in text for text in await self.chat(True)))
        self.runtime.speaker.synthesize.assert_not_called()

    async def test_busy_muted_unpaired_and_user_snooze_skip_delivery(self):
        self.policy.update_config(enabled=True, quiet_start="00:00", quiet_end="00:00")
        session = self.session()
        session.started = True
        for flag in ("listening", "muted", "wake_busy"):
            setattr(session, flag, True)
            await session._offer_break()
            setattr(session, flag, False)
        session.tasks.add(object())
        await session._offer_break()
        session.tasks.clear()
        self.assertEqual([], self.lines(session))
        other = self.session("")
        other.started = True
        await other._offer_break()
        self.assertEqual([], self.lines(other))
        await session.respond("先别打扰")
        self.assertTrue(any("暂停一小时" in text for text in self.lines(session)))
        self.assertFalse(any("浮出水面" in text for text in await self.chat(True)))
        self.runtime.speaker.synthesize.assert_not_called()

    async def test_competing_headsets_and_restart_across_midnight(self):
        self.policy.update_config(enabled=True, quiet_start="00:00", quiet_end="00:00", min_interval_sec=60)
        a, b = self.session(), self.session("device_b")
        a.started = b.started = True
        before = datetime(2026, 12, 26, 23, 30)
        await asyncio.gather(a._offer_break(now=before), b._offer_break(now=before))
        self.assertEqual(1, len(self.lines(a) + self.lines(b)))
        c = self.session(runtime=self.restart())
        c.started = True
        await c._offer_break(now=before + timedelta(hours=2))
        self.assertEqual([], self.lines(c))
        await c._offer_break(now=before + timedelta(hours=12))
        self.assertEqual(1, len(self.lines(c)))


if __name__ == "__main__":
    unittest.main()
