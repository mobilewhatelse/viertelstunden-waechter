"""Wallbox controlled by services (0.16.2, experimental): the findings of review 5 (REVIEW5_WAECHTER_0162_KEBA.md), each first as a
test that shows it, then fixed. Pure wallbox_dienst.py plus the decision engine (the coordinator: tests/install/coord_wallbox_dienst_test.py).

python -m unittest discover tests

W1  a pause the engine could not confirm: the allow command follows (also after a restart, unload, switch to observe)
W2  give up only after attempts while the box is there, never before the first one; a line and a notification; the throttled value
    is forgotten
W3  the last give-back is checked at the sensor (current) or sent once more (enable, no sensor)
M1  waiting commands are kept at a stop (owed, saved)
M2  a failsafe fall-back of the box is no foreign change: the held value goes out again
M4  a car charging on one phase at a box set to three phases
K5  a repetition never bypasses the gap; K6 a second owed command waits the gap, not a minute
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import timedelta
from pathlib import Path

from sim import START, engine

_spec = importlib.util.spec_from_file_location(
    "wallbox_dienst_r5_under_test", Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "wallbox_dienst.py")
wd = importlib.util.module_from_spec(_spec)
sys.modules["wallbox_dienst_r5_under_test"] = wd
_spec.loader.exec_module(wd)

T = 1_800_000_000.0


def link(**kw):
    # review 14.12. (W1): these tests describe a sensor *set current* that shows the guard's commands (judged only then)
    k = wd.ServiceLink(kw.get("min_a", 6), kw.get("max_a", 16), kw.get("refresh", 15), kw.get("fallback_a", 0))
    k.mirrored = kw.get("mirrored", True)
    k.sensor_id = "sensor.set_current"   # round 2 (B2): `mirrored` belongs to this sensor (kept across a restart)
    return k


def sends(events):
    return [e[1:3] for e in events if e[0] == "send"]


# ---------------------------------------------------------------- W1


class UnconfirmedPauseTest(unittest.TestCase):
    def test_disabled_without_a_pause_marker_owes_enable(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.sent("disable", None, True, T + 20)
        # the engine dropped its marker (_pause_failed): the next tick owes and sends enable
        ev = wd.tick(k, T + 100, True, None, 6.0, False)
        self.assertIn(("unpaused",), ev)
        self.assertIn(("enable", None), sends(ev))

    def test_with_the_marker_nothing_happens(self):
        k = link()
        k.sent("disable", None, True, T)
        self.assertEqual(sends(wd.tick(k, T + 100, True, None, 6.0, True)), [])
        self.assertTrue(k.disabled)

    def test_owed_while_the_box_is_gone_and_sent_when_back(self):
        k = link()
        k.sent("disable", None, True, T)
        ev = wd.tick(k, T + 100, False, "offline", None, False)
        self.assertIn(("unpaused",), ev)
        self.assertEqual(k.owed, [["enable", None]])
        self.assertIn(("enable", None), sends(wd.tick(k, T + 200, False, None, 6.0, False)))

    def test_not_twice_when_enable_waits_already(self):
        k = link()
        k.sent("disable", None, True, T)
        self.assertEqual(wd.decide(k, "wb_resume", None, False, T + 5, None, 6.0), ("wait",))
        ev = wd.tick(k, T + 6, False, None, 6.0, False)
        self.assertNotIn(("unpaused",), ev)
        self.assertEqual(k.owed, [])

    def test_a_waiting_pause_without_marker_is_dropped(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        self.assertEqual(wd.decide(k, "wb_pause", None, True, T + 3, None, 6.0), ("wait",))
        wd.tick(k, T + 5, True, None, 6.0, False)
        self.assertEqual(k.queue, [], "the engine no longer pauses: the waiting disable goes")

    def test_survives_a_restart(self):
        k = link()
        k.sent("disable", None, True, T)
        k2 = link()
        k2.load(k.to_dict())
        self.assertIn(("enable", None), sends(wd.tick(k2, T + 50, False, None, 6.0, False)))


# ---------------------------------------------------------------- W2


class GiveUpTest(unittest.TestCase):
    def test_time_while_gone_does_not_count(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        wd.decide(k, "set_current", 16, False, T + 10, "offline", None)
        for s in range(0, 2 * 3600, 5):   # two hours offline
            ev = wd.tick(k, T + 10 + s, False, "offline", None, False)
            self.assertNotIn("give_up", [e[0] for e in ev])
        self.assertEqual(k.owed, [["current", 16]])
        ev = wd.tick(k, T + 3 * 3600, False, None, 8.0, False)
        self.assertIn(("current", 16), sends(ev), "back after two hours: the give-back comes")

    def test_restart_after_two_hours_sends_first(self):
        k = link()
        k.owe("current", 16, T)
        k2 = link()
        k2.load(k.to_dict())
        ev = wd.tick(k2, T + 2 * 3600, False, None, 8.0, False)
        self.assertEqual([e[0] for e in ev], ["send"], "never given up before a first try")

    def test_given_up_after_attempts_while_reachable(self):
        k = link()
        k.owe("enable", None, T)
        k.disabled = True
        now, gave = T, None
        for _ in range(wd.GIVE_UP_TRIES + 2):
            for e in wd.tick(k, now, False, None, None, False):
                if e[0] == "send":
                    wd.failed(k, e[1], e[2], False, now)
                if e[0] == "give_up":
                    gave = e
            now += wd.RETRY_S
        self.assertEqual(gave, ("give_up", ["enable"]), "says which command was dropped")
        self.assertEqual(k.owed, [])
        self.assertFalse(k.disabled, "the state is unknown now: no loop of enable")

    def test_after_giving_up_the_throttled_value_is_forgotten(self):
        k = link()
        k.sent("current", 6, True, T, None)
        k.owe("current", 16, T + 10)
        k.tries = wd.GIVE_UP_TRIES
        ev = wd.tick(k, T + 100, False, None, None, False)
        self.assertEqual(ev, [("give_up", ["current"])])
        self.assertIsNone(k.last)
        self.assertEqual(k.shown(None, T + 200), 16.0, "without a sensor the maximum, not the 6 A of the guard")


# ---------------------------------------------------------------- W3


class CheckGiveBackTest(unittest.TestCase):
    def test_give_back_not_shown_is_sent_again(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.sent("current", 16, False, T + 100, 6.0)    # the give-back, lost on the way (UDP)
        self.assertEqual(sends(wd.tick(k, T + 120, False, None, 6.0, False)), [], "within the lag nothing")
        ev = wd.tick(k, T + 135, False, None, 6.0, False)
        self.assertIn(("not_taken", "current", 16), ev)
        # review 14.12. (K4): sent again RETRY_S after the last attempt, no longer in the same tick
        self.assertEqual(sends(ev), [])
        self.assertEqual(sends(wd.tick(k, T + 155, False, None, 6.0, False)), [])
        self.assertIn(("current", 16), sends(wd.tick(k, T + 160, False, None, 6.0, False)))

    def test_give_back_shown_is_done(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.sent("current", 16, False, T + 100, 6.0)
        self.assertEqual(wd.tick(k, T + 135, False, None, 16.0, False), [])
        self.assertFalse(k.checks)
        self.assertEqual(wd.tick(k, T + 300, False, None, 16.0, False), [])

    def test_without_sensor_sent_once_more(self):
        k = link()
        k.sent("current", 6, True, T, None)
        k.sent("current", 16, False, T + 100, None)
        ev = wd.tick(k, T + 135, False, None, None, False)
        self.assertEqual(ev, [("send", "current", 16, "verify")])
        k.sent("current", 16, False, T + 135, None, verify=True)
        self.assertEqual(wd.tick(k, T + 200, False, None, None, False), [], "only once")

    def test_enable_sent_once_more(self):
        k = link()
        k.sent("disable", None, True, T)
        k.sent("enable", None, False, T + 400)
        self.assertEqual(wd.tick(k, T + 435, False, None, 6.0, False), [("send", "enable", None, "verify")])
        k.sent("enable", None, False, T + 435, 6.0, verify=True)
        self.assertEqual(wd.tick(k, T + 500, False, None, 6.0, False), [])

    def test_rejected_give_back_given_up_with_a_message(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.sent("current", 16, False, T + 100, 6.0)
        now, gave = T + 100, None
        for _ in range(400):
            now += 5
            for e in wd.tick(k, now, False, None, 6.0, False):
                if e[0] == "send":
                    k.sent(e[1], e[2], False, now, 6.0, verify=e[3] == "verify")
                if e[0] == "give_up":
                    gave = e
        self.assertEqual(gave, ("give_up", ["current"]))
        self.assertFalse(k.checks)

    def test_a_new_limit_ends_the_check(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.sent("current", 16, False, T + 100, 6.0)
        k.sent("current", 10, True, T + 110, 6.0)
        self.assertFalse(k.checks)


# ---------------------------------------------------------------- M1


class StopTest(unittest.TestCase):
    def test_waiting_give_backs_become_owed_and_are_saved(self):
        k = link()
        k.sent("disable", None, True, T)
        self.assertEqual(wd.decide(k, "wb_resume", None, False, T + 3, None, 6.0), ("wait",))
        k.flush(T + 4)
        self.assertEqual(k.queue, [])
        self.assertEqual(k.owed, [["enable", None]])
        k2 = link()
        k2.load(k.to_dict())
        self.assertEqual(k2.owed, [["enable", None]])

    def test_waiting_current_and_pause_at_a_stop(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.queue = [["current", 16], ["disable", None]]
        k.flush(T + 2)
        self.assertEqual(k.owed, [["current", 16]], "a waiting pause is dropped, the current is given back")


# ---------------------------------------------------------------- M2


class FailsafeFallbackTest(unittest.TestCase):
    def held(self, **kw):
        k = link(**kw)
        k.sent("current", 10, True, T, 16.0)
        k.sent("current", 10, True, T + 40, 10.0)   # the box showed it
        return k

    def test_fallback_value_sends_the_held_value_again(self):
        k = self.held(fallback_a=6)
        ev = wd.tick(k, T + 60, True, None, 6.0, False)
        self.assertNotIn(("foreign",), ev)
        self.assertIn(("failsafe", 6.0), ev)
        self.assertIn(("current", 10), sends(ev))

    def test_failsafe_sensor_on(self):
        """Review 6 (W2): the sensor on alone is no proof any more; with an overdue repetition it is a fall-back."""
        k = self.held()
        k.failsafe_on = True
        k.sent_at = T + 20
        ev = wd.tick(k, T + 60, True, None, 6.0, False)
        self.assertIn(("current", 10), sends(ev))
        self.assertNotIn(("foreign",), ev)

    def test_repetition_overdue_or_failed(self):
        k = self.held()
        k.fail_noted = True
        self.assertIn(("current", 10), sends(wd.tick(k, T + 50, True, None, 6.0, False)))
        k = self.held()
        k.sent_at = T   # no repetition went out for 2 x 15 s
        self.assertIn(("current", 10), sends(wd.tick(k, T + 75, True, None, 6.0, False)))

    def test_without_hint_still_foreign(self):
        k = self.held()
        self.assertIn(("foreign",), wd.tick(k, T + 50, True, None, 6.0, False))

    def test_higher_value_is_always_foreign(self):
        k = self.held(fallback_a=6)
        k.failsafe_on = True
        self.assertIn(("foreign",), wd.tick(k, T + 50, True, None, 13.0, False))

    def test_give_back_after_a_fallback_is_sent(self):
        k = self.held(fallback_a=6)
        self.assertEqual(wd.decide(k, "set_current", 16, False, T + 60, None, 6.0), ("send", "current", 16))

    def test_once_per_episode(self):
        k = self.held(fallback_a=6)
        ev = wd.tick(k, T + 60, True, None, 6.0, False)
        self.assertIn(("failsafe", 6.0), ev)
        k.sent("current", 10, True, T + 60, 6.0)
        ev = wd.tick(k, T + 65, True, None, 6.0, False)
        self.assertNotIn(("failsafe", 6.0), ev, "said once, the box needs time to show it")


# ---------------------------------------------------------------- M4


class OnePhaseCarTest(unittest.TestCase):
    def test_estimated_from_power_and_current(self):
        k = link()
        d = {"box_phases": 3}
        self.assertEqual(k.phases_now(d, 3680.0, 16.0, T, 230.0), 1, "16 A at 3.7 kW: one phase")
        self.assertEqual(k.phases_now(d, 0.0, 16.0, T + 5, 230.0), 1, "not charging: the last estimate")
        self.assertEqual(k.phases_now(d, 11040.0, 16.0, T, 230.0), 3)
        self.assertEqual(k.phases_now({"box_phases": 1}, 11040.0, 16.0, T, 230.0), 1, "set to 1: always 1")

    def test_not_during_the_lag(self):
        k = link()
        k.sent("current", 16, False, T, 6.0)       # raised from 6 A: the car still draws 6 A on three phases
        self.assertEqual(k.phases_now({"box_phases": 3}, 4140.0, 16.0, T + 10, 230.0), 3)

    def test_the_lever_stays_for_the_engine(self):
        dev = engine.DeviceConfig.from_dict(wd.engine_dict({"id": "wb", "kind": "wallbox_service", "name": "Box", "min_current": 6,
                                                            "max_current": 16, **wd.DEFAULTS}))
        g = engine.Guard([dev], engine.STRATEGY_ORDER, 230.0, "de")
        r = engine.Reading()
        r.available, r.power_w, r.current_a = True, 3680.0, 16.0
        r.phases = link().phases_now({"box_phases": 3}, r.power_w, r.current_a, T, 230.0)
        self.assertGreater(g._wb_reduction(dev, r, START + timedelta(hours=1)), 2.0, "16 A -> 6 A on one phase saves 2.3 kW")


# ---------------------------------------------------------------- small


class SmallTest(unittest.TestCase):
    def test_k5_repetition_after_back_waits_the_gap(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        k.sent("current", 6, True, T + 10, 8.0)
        wd.tick(k, T + 12, True, "offline", None, False)
        ev = wd.tick(k, T + 15, True, None, 16.0, False)   # back 5 s after the last change: the repetition counts as a change
        self.assertEqual(sends(ev), [])
        self.assertIn(("current", 6), sends(wd.tick(k, T + 20, True, None, 16.0, False)))

    def test_k6_second_owed_command_after_the_gap(self):
        k = link()
        k.sent("disable", None, True, T)
        k.owe("enable", None, T + 10)
        k.owe("current", 16, T + 10)
        ev = wd.tick(k, T + 20, False, None, 6.0, False)
        self.assertEqual(sends(ev), [("enable", None)])
        k.sent("enable", None, False, T + 20, 6.0)
        self.assertEqual(sends(wd.tick(k, T + 25, False, None, 6.0, False)), [])
        self.assertEqual(sends(wd.tick(k, T + 30, False, None, 6.0, False)), [("current", 16)], "10 s later, not 60")


if __name__ == "__main__":
    unittest.main()
