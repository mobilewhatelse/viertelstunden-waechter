"""0.16.3: the findings of the review of 14.12.2026, each first as a test that shows it, then fixed.

python -m unittest discover tests

W1  wallbox driven by services (KEBA): a sensor *set current* that does not show the guard's command (stays at 16, or falls to 0
    when the car is unplugged or full) is no "someone else changed it": no let-go without the give-back, no box left at 6 A, no
    notification "check the box" at the end of every charge
M1  without a current sensor the phases are not estimated (the maximum current is only an assumption)
K1  a failing service after "back" is not called every 5 s
K2  stored values are bounded (an owed 0 A never goes out)
K3  a refused service is never called, also outside the set-up dialog
K4  "not taken" is tried again at most every RETRY_S
M2  the load forecast learns quarter hours up to the plausible value of the limit (limit up to 100 kW)
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta

import test_wallbox_dienst_regelung as rg
from sim import START

wd = rg.wd
T = 1_800_000_000.0


def link(**kw):
    return wd.ServiceLink(kw.get("min_a", 6), kw.get("max_a", 16), kw.get("refresh", 15), kw.get("fallback_a", 0))


def sends(events):
    return [e[1:3] for e in events if e[0] == "send"]


# ---------------------------------------------------------------- W1


class StuckBox(rg.Box):
    """The box follows the commands (it charges with what the guard sent), but the sensor does not show them: it keeps
    `stuck` (None = it shows the command, as before)."""

    def __init__(self, stuck=16.0, **kw):
        super().__init__(**kw)
        self.stuck = stuck

    def read(self):
        self.shown_a = float(self.current) if self.stuck is None else float(self.stuck)


def stuck_loop(stuck=16.0, **kw):
    lp = rg.Loop(**kw)
    lp.box = StuckBox(stuck)
    return lp


class SensorDoesNotShowTheCommandTest(unittest.TestCase):
    def test_sensor_stays_at_16_while_the_guard_holds_6(self):
        """(a) The sensor stays at 16 while the box charges with the guard's value. Before: the engine saw 16 >= 16 ("someone
        else raised it"), dropped the intervention without a give-back, and the box stayed throttled."""
        lp = stuck_loop(16.0, house_kw=8.0)
        lp.cycle(40)
        self.assertLess(lp.box.current, 16, lp.lines)   # the guard throttles the box
        self.assertNotIn("fremd geändert", lp.lines)
        self.assertIn("wb", lp.guard.interventions, "the guard still holds its limit: " + "\n".join(lp.lines))
        lp.house_kw, lp.limit = 0.5, 20.0   # room for the whole car again
        lp.cycle(60)
        self.assertEqual(lp.box.current, 16, lp.lines)
        self.assertNotIn("wb", lp.guard.interventions)

    def test_never_left_throttled_without_the_intervention(self):
        lp = stuck_loop(16.0, house_kw=8.0)
        for _ in range(80):
            lp.cycle(1)
            if "wb" not in lp.guard.interventions:
                self.assertEqual(lp.box.current, 16, "released without the give-back: " + "\n".join(lp.lines[-8:]))

    def test_sensor_falls_to_0_while_held(self):
        """(b) The car is unplugged (or full) while the guard holds 6 A and the sensor falls to 0. Before: "someone else", let go
        without a give-back, the box stayed at 6 A."""
        lp = stuck_loop(None, house_kw=8.0)
        lp.cycle(30)
        self.assertEqual(lp.box.current, 6, lp.lines)
        lp.box.stuck = 0.0
        lp.box.car_a = 0   # the car takes nothing any more
        lp.cycle(20)
        self.assertNotIn("fremd geändert", lp.lines)
        self.assertEqual(lp.box.current, 16, lp.lines)
        self.assertNotIn("give_up", lp.lines)

    def test_sensor_shows_0_after_the_give_back(self):
        """(c) After the give-back the sensor keeps showing 0 (no car): sent once more, never "not taken" ten times and a
        notification "check the box"."""
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.sent("current", 16, False, T + 20, 0.0)
        evs = []
        for s in range(5, 1200, 5):
            evs += wd.tick(k, T + 20 + s, False, None, 0.0, False)
        self.assertFalse([e for e in evs if e[0] in ("give_up", "not_taken")], evs)
        self.assertLessEqual(len(sends(evs)), 1, evs)

    def test_unmirrored_sensor_never_judged_as_foreign(self):
        k = link()
        self.assertEqual(wd.decide(k, "set_current", 6, True, T, None, 16.0), ("send", "current", 6))
        k.sent("current", 6, True, T, 16.0)
        for s in range(5, 300, 5):
            evs = wd.tick(k, T + s, True, None, 16.0 if s < 150 else 12.0, False)
            self.assertNotIn(("foreign",), evs)
        self.assertEqual(k.shown(16.0, T + 300), 6.0, "the sensor never showed a command: the value sent counts")

    def test_mirrored_sensor_still_sees_someone_else(self):
        """A sensor that showed the guard's command once is trusted as before: another value is someone else."""
        k = link()
        k.sent("current", 6, True, T, 16.0)
        for s in range(5, 60, 5):
            self.assertNotIn(("foreign",), wd.tick(k, T + s, True, None, 6.0, False))
        self.assertIn(("foreign",), wd.tick(k, T + 65, True, None, 12.0, False))

    def test_mirror_survives_a_restart(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        wd.tick(k, T + 40, True, None, 6.0, False)
        k2 = link()
        k2.load(k.to_dict(), T + 50)
        self.assertTrue(k2.mirrored)
        self.assertFalse(link().mirrored)


# ---------------------------------------------------------------- M1


class PhasesWithoutSensorTest(unittest.TestCase):
    def test_no_estimate_without_a_current_sensor(self):
        """The box is set to 6 A by its app, max_current is 16: a three-phase car (4.1 kW) looked one-phase."""
        k = link()
        d = {"box_phases": 3}
        self.assertEqual(k.phases_now(d, 4140.0, 16.0, T, 230.0, has_sensor=False), 3)
        self.assertEqual(k.phases_now(d, 3680.0, 16.0, T, 230.0, has_sensor=True), 1, "with a sensor it is estimated as before")


# ---------------------------------------------------------------- K1


class FailingServiceAfterBackTest(unittest.TestCase):
    def test_not_called_every_5_s(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        wd.tick(k, T + 40, True, None, 6.0, False)
        wd.tick(k, T + 45, True, "offline", None, False)
        calls = []
        for s in range(50, 50 + 75, 5):
            for e in wd.tick(k, T + s, True, None, 6.0, False):
                if e[0] == "send":
                    calls.append(T + s)
                    wd.failed(k, e[1], e[2], True, T + s)   # the service raises
        self.assertTrue(calls)
        self.assertTrue(all(b - a >= wd.MIN_GAP_S for a, b in zip(calls, calls[1:])), calls)
        self.assertLessEqual(len(calls), 75 // wd.MIN_GAP_S + 1)


# ---------------------------------------------------------------- K2


class StoredValuesBoundedTest(unittest.TestCase):
    def test_owed_0_never_goes_out(self):
        k = link()
        k.load({"last": 0, "owed": [["current", 0]], "owed_since": T, "checks": [["current", 0, None, T]]}, T + 10)
        out = []
        for s in range(10, 400, 5):
            for e in wd.tick(k, T + s, False, None, None, False):
                if e[0] == "send":
                    out.append(e)
                    k.sent(e[1], e[2], False, T + s, None, e[3] == "verify")
        self.assertTrue(out)
        self.assertTrue(all(e[2] >= 6 for e in out if e[1] == "current"), out)
        self.assertGreaterEqual(k.last, 6)

    def test_service_never_sends_below_6(self):
        self.assertEqual(wd.service(wd.DEFAULTS, wd.CURRENT, 0), ("keba", "set_current", {"current": 6}))


# ---------------------------------------------------------------- K3


class BlockedServiceTest(unittest.TestCase):
    def test_refused_service_is_never_called(self):
        d = {**wd.DEFAULTS, wd.D_SVC_PAUSE: "homeassistant.restart", wd.D_SVC_RESUME: "keba.enable",
             wd.D_SVC_CURRENT: "cloud.remote_disconnect"}
        self.assertIsNone(wd.service(d, wd.DISABLE))
        self.assertIsNone(wd.service(d, wd.CURRENT, 10))
        self.assertFalse(wd.can_pause(d))
        self.assertTrue(wd.blocked_service("cloud.remote_disconnect"))
        self.assertIsNotNone(wd.service(wd.DEFAULTS, wd.DISABLE))


# ---------------------------------------------------------------- K4


class NotTakenRetryTest(unittest.TestCase):
    def test_again_at_most_every_retry_s(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        wd.tick(k, T + 40, True, None, 6.0, False)
        k.sent("current", 16, False, T + 50, 6.0)
        sent_at = [T + 50]
        for s in range(55, 600, 5):
            for e in wd.tick(k, T + s, False, None, 6.0, False):   # the box keeps showing 6
                if e[0] == "send":
                    sent_at.append(T + s)
                    k.sent(e[1], e[2], False, T + s, 6.0, e[3] == "verify")
        self.assertGreater(len(sent_at), 2)
        gaps = [b - a for a, b in zip(sent_at, sent_at[1:])]
        self.assertTrue(all(g >= wd.RETRY_S for g in gaps), gaps)


# ---------------------------------------------------------------- M2


class ForecastLearnsHighLimitsTest(unittest.TestCase):
    def test_80_kw_learned_with_limit_100(self):
        import forecast as fc
        m = fc.LoadModel()
        when = datetime(2027, 1, 12, 17, 0)
        m.add(when, 80.0, max_kw=fc.max_kw_for(100.0))
        self.assertEqual(m.samples, 1)
        self.assertEqual(fc.max_kw_for(10.0), fc.MAX_PLAUSIBLE_KW, "a small house keeps the old bound")
        m2 = fc.LoadModel()
        m2.add(when, 80.0)
        self.assertEqual(m2.samples, 0, "without a limit the old bound")
        m3 = fc.LoadModel()
        m3.add_hourly(when, 80.0, max_kw=fc.max_kw_for(90.0))
        self.assertEqual(m3.samples, 4)
        m4 = fc.LoadModel()
        m4.add(when, 500.0, max_kw=fc.max_kw_for(100.0))
        self.assertEqual(m4.samples, 0, "a counter jump stays out")


if __name__ == "__main__":
    unittest.main()
