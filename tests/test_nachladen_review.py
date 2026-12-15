"""Review 15.12.2026 of the recharge fixes in 0.16.3 (findings B1 and B2, the pure rules; the coordinator side and B3 are in
tests/install/coord_step_test.py).

B1: the recharge ended too early while the battery was still charging. "Rising" counted only 0.5 points within 10 minutes;
a 10.2 kWh battery recharging with 0.5 kW (4.9 %/h) and a sensor in whole percent shows a new value only every ~12 minutes -
the recharge "ended" at 37 % (true 37.8 %) and the full charge current ran while the battery still charged from the grid.
Since the fix (forecast.recharge_done): every new highest value counts as rising; with a battery power sensor a charging
power of at least 50 W counts as charging; without one, after the battery was seen rising, the still time follows the time
between its steps (1.5 times, at least 10, at most 30 minutes). Unchanged: 3 points below the old minimum, 10 minutes when
nothing rose (the Victron case), a missing state of charge ends nothing.

B2: a release during the recharge for another reason (car, oven) learned the whole room at the start + 0.1 kW as charging
power (8.5 kW at night) - the next recharge never found that much room again, until a restart. Since the fix: a release
without a measurement raises the expected charging power by at most 0.5 kW (and never more than 1 kW over the relief), a
measurement counts only the part that comes from the grid (morning PV charge does not count), and the learned value
expires after 24 hours.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import sim  # noqa: F401  (puts the integration folder on sys.path)
import forecast

TZ = timezone(timedelta(hours=1))
T = datetime(2026, 12, 15, 22, 15, tzinfo=TZ)


def done_rule():
    """The rule of the coordinator; before the fix: recharge_stalled (0.5 points in 10 minutes, no power sensor)."""
    f = getattr(forecast, "recharge_done", None)
    if f is not None:
        return f

    def old(now, soc, target, mark, charging=None):
        mark["best"], mark["since"], done = forecast.recharge_stalled(now, soc, target, mark.get("best"), mark.get("since"))
        return done
    return old


def walk_seconds(points, target=40.0, charging=None):
    """Feed (second, soc[, charging]) tuples; the second of the first end, or None."""
    mark: dict = {}
    for p in points:
        s, soc = p[0], p[1]
        c = p[2] if len(p) > 2 else charging
        if done_rule()(T + timedelta(seconds=s), soc, target, mark, charging=c):
            return s
    return None


def battery(cap_kwh, kw, soc0, hours=3.0, step_s=30, digits=0, charging=None):
    """A battery recharging with `kw`, sampled every 30 s, the sensor rounded down to `digits` decimals."""
    pts = []
    for s in range(0, int(hours * 3600), step_s):
        true = soc0 + kw * s / 3600 / cap_kwh * 100
        shown = float(int(true)) if digits == 0 else float(int(true * 10 ** digits)) / 10 ** digits
        pts.append((s, min(shown, 100.0), charging))
    return pts


class B1RechargeDoneTests(unittest.TestCase):
    def test_slow_charge_with_a_whole_percent_sensor_does_not_end(self):
        # the reviewer's case: 10.2 kWh, 0.5 kW, whole percent - before the fix it ended at 37 % after 59 minutes
        end = walk_seconds(battery(10.2, 0.5, 33.0))
        self.assertIsNone(end, f"ended after {end} s")

    def test_slow_charge_starting_near_with_a_power_sensor_does_not_end(self):
        # starts at 37 % (the first step needs 12 minutes): only the power sensor can tell it charges
        self.assertIsNone(walk_seconds(battery(10.2, 0.5, 37.0, charging=True)))

    def test_slow_charge_with_a_tenth_sensor_does_not_end(self):
        # 30 kWh, 0.5 kW, 0.1 resolution: 0.5 points take 18 minutes - before the fix it ended
        self.assertIsNone(walk_seconds(battery(30.0, 0.5, 35.0, hours=6.0, digits=1)))

    def test_victron_still_and_no_power_ends_after_ten_minutes(self):
        pts = [(s, 37.0, False) for s in range(0, 1800, 30)]
        self.assertEqual(walk_seconds(pts), 600)

    def test_victron_still_without_power_sensor_ends_after_ten_minutes(self):
        self.assertEqual(walk_seconds([(s, 37.0) for s in range(0, 1800, 30)]), 600)

    def test_power_sensor_missing_ends_as_without_one(self):
        # sensor entered, but no value (unavailable): the rule without a sensor, 10 minutes when nothing rose
        self.assertEqual(walk_seconds([(s, 37.0, None) for s in range(0, 1800, 30)]), 600)

    def test_hanging_soc_sensor_while_charging_does_not_end(self):
        # the state of charge sensor is stuck (not unavailable), the battery power shows 1.2 kW: still charging
        self.assertIsNone(walk_seconds([(s, 37.0, True) for s in range(0, 3600, 30)]))

    def test_power_below_the_threshold_counts_as_not_charging(self):
        # the coordinator turns the battery power into charging = |kW| >= RECHARGE_CHARGING_KW
        self.assertEqual(getattr(forecast, "RECHARGE_CHARGING_KW", None), 0.05)

    def test_charging_power_with_a_falling_soc_is_not_charging(self):
        # either sign: a battery that discharges shows power too, but its state of charge falls
        pts = [(0, 38.0, True)] + [(s, 37.0, True) for s in range(30, 1800, 30)]
        self.assertEqual(walk_seconds(pts), 600)

    def test_stopped_after_rising_ends_within_thirty_minutes(self):
        # rose 35 -> 36 -> 37 every 12 minutes (whole percent), then the Victron stops (hysteresis), no power sensor
        # (starting at 37 % without any rise for 12 minutes is the Victron case itself: 10 minutes, see above)
        pts = [(s, 35.0) for s in range(0, 720, 30)] + [(s, 36.0) for s in range(720, 1440, 30)] + \
              [(s, 37.0) for s in range(1440, 6000, 30)]
        end = walk_seconds(pts)
        self.assertIsNotNone(end)
        self.assertGreaterEqual(end - 1440, 600)                 # never earlier than 10 minutes
        self.assertLessEqual(end - 1440, 1800)                   # at most 30 minutes

    def test_exactly_three_points_and_exactly_ten_minutes(self):
        self.assertEqual(walk_seconds([(0, 37.0), (599, 37.0), (600, 37.0)]), 600)
        self.assertIsNone(walk_seconds([(0, 36.9), (600, 36.9), (3600, 36.9)]))

    def test_missing_soc_keeps_the_mark(self):
        mark: dict = {}
        f = done_rule()
        self.assertFalse(f(T, 37.0, 40.0, mark))
        self.assertFalse(f(T + timedelta(minutes=20), None, 40.0, mark))
        self.assertEqual(mark.get("best"), 37.0)
        self.assertTrue(f(T + timedelta(minutes=20, seconds=1), 37.0, 40.0, mark))


class B2LearnTests(unittest.TestCase):
    def guess(self, room_start, need_start, power_kw):
        f = getattr(forecast, "recharge_guess", None)
        return f(room_start, need_start, power_kw) if f else room_start + 0.1

    def measured(self, battery_kw, grid_kw):
        f = getattr(forecast, "recharge_measured_kw", None)
        return f(battery_kw, grid_kw) if f else (abs(battery_kw) if battery_kw is not None else None)

    def test_release_for_another_reason_does_not_learn_the_whole_room(self):
        # night: target 9.0 kW, house 0.6 kW, room 8.4 kW, relief 800 W. A release (car) during the recharge must not
        # make the next recharge ask for 8.5 + 0.2 kW room
        learned = self.guess(8.4, 0.8, 0.8)
        self.assertLessEqual(learned, 1.3 + 1e-9)
        self.assertIsNone(forecast.recharge_wait(T, None, 8.4, max(0.8, learned)))

    def test_release_with_little_room_still_asks_for_more_next_time(self):
        # the swing case of 222e2cf without a sensor: room 1.3, relief 0.8, real 1.8 - next time more than 1.3 is asked
        self.assertAlmostEqual(self.guess(1.3, 0.8, 0.8), 1.3)
        self.assertEqual(forecast.recharge_wait(T, None, 1.3, 1.3), "room")

    def test_guess_has_a_ceiling(self):
        self.assertAlmostEqual(self.guess(9.0, 1.6, 0.8), 1.8)   # at most 1 kW over the relief
        self.assertAlmostEqual(self.guess(9.0, 1.8, 0.8), 1.8)

    def test_morning_pv_charge_is_not_grid_load(self):
        self.assertAlmostEqual(self.measured(-2.5, 0.1), 0.1)    # PV charges 2.5 kW, only 0.1 kW from the grid
        self.assertAlmostEqual(self.measured(1.8, 3.0), 1.8)     # night: all of it from the grid
        self.assertIsNone(self.measured(1.8, None))              # grid unknown: no measurement rather than a wrong one
        self.assertAlmostEqual(self.measured(1.8, -0.5), 0.0)    # exporting: nothing from the grid

    def test_learned_value_expires(self):
        self.assertEqual(getattr(forecast, "RECHARGE_LEARN_HOURS", None), 24)


if __name__ == "__main__":
    unittest.main()
