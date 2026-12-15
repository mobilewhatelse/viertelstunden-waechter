"""Field case 15.12.2026 (Victron ESS): the recharge from the grid never ends.

After a release the battery stood at 37 %, the old minimum SOC was 40 %. From the recharge time the guard set the minimum SOC
back to 40 % and the reduced recharge current (e.g. 30 A instead of 70 A). The Victron does not charge for a difference
that small (its own hysteresis): the state of charge stayed at 37 %, the guard waited for 40 % - and the reduced current
stayed until someone stepped in.

Since 0.16.3 the recharge counts as done (forecast.recharge_stalled) when the state of charge is at most
RECHARGE_NEAR_PCT (3) percentage points below the old minimum and has not charged for RECHARGE_STILL_MIN (10) minutes.
Since review B1 (15.12.2026, forecast.recharge_done) every new highest value counts as charging (before: at least 0.5 points
more), see tests/test_nachladen_review.py. The coordinator side is in tests/install/coord_step_test.py (RechargeNearTests).
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import sim  # noqa: F401  (puts the integration folder on sys.path)
import forecast

TZ = timezone(timedelta(hours=1))
T = datetime(2026, 12, 15, 22, 15, tzinfo=TZ)


def rule():
    """The rule of the coordinator (forecast.recharge_done, review B1) as (best, since, done) like before."""
    def f(now, soc, target, best, since):
        mark = {} if best is None else {"best": best, "since": since, "rises": 0}
        done = forecast.recharge_done(now, soc, target, mark)
        return mark.get("best", best), mark.get("since", since), done
    return f


def walk(points, target=40.0):
    """Feed (minute, soc) pairs; the result of the last call."""
    mark: dict = {}
    done = False
    for minute, soc in points:
        done = forecast.recharge_done(T + timedelta(minutes=minute), soc, target, mark)
    return mark.get("best"), mark.get("since"), done


class RechargeStalledTests(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(getattr(forecast, "RECHARGE_NEAR_PCT", None), 3.0)
        self.assertEqual(getattr(forecast, "RECHARGE_STILL_MIN", None), 10)
        self.assertIsNone(getattr(forecast, "RECHARGE_RISE_PCT", None))   # review B1: every new highest value counts

    def test_near_and_still_for_ten_minutes_ends(self):
        self.assertFalse(walk([(0, 37.0), (9, 37.0)])[2])
        self.assertTrue(walk([(0, 37.0), (5, 37.0), (10, 37.0)])[2])

    def test_rising_does_not_end(self):
        # 37 -> 38 -> 39 every 6 minutes: still charging
        self.assertFalse(walk([(0, 37.0), (6, 38.0), (12, 39.0), (18, 39.0)])[2])
        # then 10 minutes at 39: ends
        self.assertTrue(walk([(0, 37.0), (6, 38.0), (12, 39.0), (22, 39.0)])[2])

    def test_small_steps_count_as_rising(self):
        # review B1: 37.0 -> 37.2 -> 36.9 -> 37.3 - a new highest value is charging (a slow charge looks like this); a
        # sensor that only jitters ends at the latest after 30 minutes without a new highest value
        self.assertFalse(walk([(0, 37.0), (3, 37.2), (6, 36.9), (10, 37.3)])[2])
        self.assertFalse(walk([(0, 37.0), (3, 37.2), (6, 36.9), (10, 37.3), (20, 37.1)])[2])
        self.assertTrue(walk([(0, 37.0), (3, 37.2), (6, 36.9), (10, 37.3), (40, 37.1)])[2])

    def test_too_far_below_does_not_end(self):
        # 30 % at 40 %: a real problem, not the hysteresis - the recharge goes on
        self.assertFalse(walk([(0, 30.0), (60, 30.0)])[2])
        self.assertFalse(walk([(0, 36.9), (30, 36.9)])[2])          # 3.1 below
        self.assertTrue(walk([(0, 37.0), (30, 37.0)])[2])           # exactly 3 below

    def test_no_state_of_charge_does_not_end(self):
        best, since, done = rule()(T, None, 40.0, None, None)
        self.assertFalse(done)
        # a missing value keeps the mark, it does not end the recharge by itself
        best, since, done = rule()(T + timedelta(minutes=20), None, 40.0, 37.0, T.isoformat())
        self.assertFalse(done)
        self.assertEqual(best, 37.0)

    def test_bad_time_starts_again(self):
        best, since, done = rule()(T, 37.0, 40.0, 37.0, "kaputt")
        self.assertFalse(done)
        self.assertEqual(since, T.isoformat())


if __name__ == "__main__":
    unittest.main()
