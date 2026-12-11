"""0.16.2: daily counts of the precautionary lock for testers (concept 0.16.2 c, test cases c 1-6): number of locks, minutes,
longest lock, freed by the maximum time; observed ones apart; a line for the day before at midnight; kept over a restart.
Only shown (status attribute and log), the lock itself does not change. Offline, no Home Assistant needed."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from sim import START, engine
from test_vorsorge import LIMIT, MARGIN, Pump, R, drive, hp, texts


def spans(log):
    """(lock minute, free minute) pairs of the drive."""
    locks = [t for t, a in log if a.kind == "battery_release"]
    frees = [t for t, a in log if a.kind == "battery_restore"]
    return list(zip(locks, frees))


class CountTests(unittest.TestCase):
    def test_c1_without_start_power_nothing_is_counted(self):
        dev = engine.DeviceConfig.from_dict({"id": "hp", "name": "WP", "kind": "setting", "priority": 2, "power_w": 2000})
        guard = engine.Guard([dev], engine.STRATEGY_ORDER)
        for i in range(40):
            guard.step(START + timedelta(seconds=20 * i), 9.0 if i < 20 else 2.0, None,
                       {"hp": R(power_w=0.0, releasable="hp" not in guard.interventions)}, 5.0, 0.5, True)
        self.assertIsNone(guard.pc_day_info("hp", START + timedelta(minutes=14)))
        self.assertEqual(guard.day_state(), {})

    def test_c2_two_locks_on_one_day(self):
        guard, pump = engine.Guard([hp(start_gap_min=3)]), Pump()
        house = lambda t: 5.5 if t < 3 or 20 <= t < 30 else 2.0
        log = drive(guard, pump, house, 50)
        sp = spans(log)
        self.assertEqual(len(sp), 2, texts(log))
        lengths = [b - a for a, b in sp]
        info = guard.pc_day_info("hp", START + timedelta(minutes=50))
        self.assertEqual(info["n"], 2)
        self.assertAlmostEqual(info["min"], sum(lengths), delta=1)
        self.assertAlmostEqual(info["longest_min"], max(lengths), delta=1)
        self.assertEqual(info["n_max"], 0)
        self.assertIsNone(guard.pc_day_info("hp", START + timedelta(minutes=50), observed=True))

    def test_c3_freed_by_the_maximum_time(self):
        guard, pump = engine.Guard([hp(start_max_min=30)]), Pump()
        drive(guard, pump, lambda t: 5.5, 70)
        info = guard.pc_day_info("hp", START + timedelta(minutes=70))
        self.assertEqual((info["n"], info["n_max"]), (2, 1))
        self.assertAlmostEqual(info["longest_min"], 30, delta=1)

    def test_c4_a_lock_over_midnight_counts_its_part_for_each_day_and_one_line_for_yesterday(self):
        start = START.replace(hour=23, minute=40)
        guard, pump = engine.Guard([hp(start_max_min=240, start_day_h=0)]), Pump()
        log = drive(guard, pump, lambda t: 5.5 if t < 50 else 2.0, 70, start=start)
        lines = [x for x in texts(log) if "gestern" in x]
        self.assertEqual(len(lines), 1, texts(log))
        self.assertIn("Wärmepumpe 1 ×, 20 min, längste 20 min", lines[0])
        info = guard.pc_day_info("hp", start + timedelta(minutes=70))
        self.assertEqual(info["n"], 1, "the lock that goes on counts for the new day too")
        self.assertAlmostEqual(info["min"], 32.5, delta=1.5)
        self.assertAlmostEqual(info["longest_min"], info["min"], delta=0.5)
        self.assertIsNone(guard.pc_day_info("hp", start + timedelta(days=1, hours=1)), "a day without a lock")

    def test_no_line_at_midnight_without_a_lock_the_day_before(self):
        start = START.replace(hour=23, minute=50)
        guard, pump = engine.Guard([hp()]), Pump()
        log = drive(guard, pump, lambda t: 2.0, 20, start=start)
        self.assertEqual(log, [])

    def test_c5_counts_survive_a_restart(self):
        guard, pump = engine.Guard([hp(start_gap_min=3)]), Pump()
        drive(guard, pump, lambda t: 5.5 if t < 3 or 20 <= t < 30 else 2.0, 50)
        saved = guard.day_state()
        fresh = engine.Guard([hp(start_gap_min=3)])
        fresh.load_day(saved)
        fresh.forget()
        now = START + timedelta(minutes=55)
        self.assertEqual(fresh.pc_day_info("hp", now), guard.pc_day_info("hp", now))
        old = {"hp": {"day": START.strftime("%Y-%m-%d"), "s": 600.0, "noted": False}}   # a store of 0.16.1
        g2 = engine.Guard([hp()])
        g2.load_day(old)
        self.assertEqual(g2.pc_day_info("hp", now), {"n": 0, "min": 10.0, "longest_min": 0.0, "n_max": 0})

    def test_c6_observed_locks_are_counted_apart(self):
        guard, pump = engine.Guard([hp()]), Pump()
        guard.real_effect = False
        drive(guard, pump, lambda t: 5.5 if t < 3 else 2.0, 20)
        now = START + timedelta(minutes=20)
        self.assertIsNone(guard.pc_day_info("hp", now))
        obs = guard.pc_day_info("hp", now, observed=True)
        self.assertEqual(obs["n"], 1)
        self.assertEqual(guard.day_state(), {}, "observed counts are not stored")

    def test_observed_line_at_midnight_says_so(self):
        start = START.replace(hour=23, minute=40)
        guard, pump = engine.Guard([hp(start_max_min=240)]), Pump()
        guard.real_effect = False
        log = drive(guard, pump, lambda t: 5.5 if t < 10 else 2.0, 30, start=start)
        lines = [x for x in texts(log) if "gestern" in x]
        self.assertEqual(len(lines), 1, texts(log))
        self.assertIn("nur beobachtet", lines[0])

    def test_the_lock_itself_is_unchanged(self):
        """The counts are only written down: the same actions as without them (scenario of test_vorsorge)."""
        guard, pump = engine.Guard([hp(start_max_min=30, start_day_h=1)]), Pump()
        log = drive(guard, pump, lambda t: 5.5 if t < 100 else 2.0, 130)
        kinds = [(round(t, 2), a.kind) for t, a in log if a.kind != "log"]
        self.assertEqual(kinds, [(0.0, "battery_release"), (30.0, "battery_restore"), (60.0, "battery_release"),
                                 (90.0, "battery_restore")])


class TimeChangeTests(unittest.TestCase):
    """Review 7 (K4): the longest lock of the day in the night of the change of time. Home Assistant gives `now` with a ZoneInfo;
    midnight from now.replace() has the same tzinfo, and Python then subtracts wall-clock times: one hour too much in March,
    one too little in October. The minutes must be real time, as the rest after the run already is (_pc_follow)."""

    def _tz(self):
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo("Europe/Vienna")
        except Exception:  # noqa: BLE001 - no time zone data on this system
            self.skipTest("no tz data")

    def _held(self, start_utc, minutes):
        """A lock taken at `start_utc` and held for `minutes` (house always at 5.5 kW), steps of 20 s in real time, `now` local."""
        tz = self._tz()
        guard, pump = engine.Guard([hp(start_max_min=240, start_day_h=0)]), Pump()
        now = None
        for i in range(int(minutes * 3) + 1):
            now = (start_utc + timedelta(seconds=20 * i)).astimezone(tz)
            r = pump.reading()
            pump.apply(guard.step(now, 5.5 + (r.power_w or 0.0) / 1000.0, None, {"hp": r}, LIMIT, MARGIN, True))
        self.assertTrue(pump.locked, "still locked at the end")
        return guard, now

    def test_spring_28_03_2027_at_03_30(self):
        # locked at 23:40 CET on 27.03.; at 02:00 CET the clock jumps to 03:00 CEST; 03:30 CEST is 2.5 h after midnight, not 3.5 h
        start = datetime(2027, 3, 27, 22, 40, tzinfo=timezone.utc)
        guard, now = self._held(start, 20 + 150)
        self.assertEqual(now.strftime("%d.%m. %H:%M %Z"), "28.03. 03:30 CEST")
        info = guard.pc_day_info("hp", now)
        self.assertAlmostEqual(info["longest_min"], 150, delta=1)
        self.assertAlmostEqual(info["min"], 150, delta=1)

    def test_autumn_31_10_2027_at_02_30_after_the_change(self):
        # locked at 23:50 CEST on 30.10.; at 03:00 CEST the clock goes back to 02:00 CET; 02:30 CET (the second 02:30) is 3.5 h
        # after midnight, not 2.5 h (within the maximum duration of 240 min)
        start = datetime(2027, 10, 30, 21, 50, tzinfo=timezone.utc)
        guard, now = self._held(start, 10 + 210)
        self.assertEqual(now.strftime("%d.%m. %H:%M %Z"), "31.10. 02:30 CET")
        info = guard.pc_day_info("hp", now)
        self.assertAlmostEqual(info["longest_min"], 210, delta=1)
        self.assertAlmostEqual(info["min"], 210, delta=1)

    def test_a_normal_night_is_unchanged(self):
        start = datetime(2027, 1, 11, 22, 40, tzinfo=timezone.utc)   # 23:40 CET, no change of time
        guard, now = self._held(start, 20 + 150)
        info = guard.pc_day_info("hp", now)
        self.assertAlmostEqual(info["longest_min"], 150, delta=1)


if __name__ == "__main__":
    unittest.main()
