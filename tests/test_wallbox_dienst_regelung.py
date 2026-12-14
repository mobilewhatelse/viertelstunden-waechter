"""Wallbox controlled by services (0.16.2, experimental) in the control loop: the decision engine plus wallbox_dienst.py against a
simulated box (behaving like a KEBA P30 by the Home Assistant documentation), the way the coordinator joins them (the real
coordinator is tested in tests/install/coord_wallbox_dienst_test.py).

python -m unittest discover tests

Checked: stepwise down to the minimum current, then the pause (service for pausing) as the last measure when allowed, given back stepwise
after the headroom held, everything back to the maximum (never 0) at a restart, unload and the switch to observe, nothing sent in
observe mode, the failsafe repetition while a limit is held, the 10 s gap, a box that is gone, a failing service, a current someone
else set.
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import timedelta
from pathlib import Path

from sim import START, engine

_spec = importlib.util.spec_from_file_location(
    "wallbox_dienst_regel_under_test", Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "wallbox_dienst.py")
wd = importlib.util.module_from_spec(_spec)
sys.modules["wallbox_dienst_regel_under_test"] = wd
_spec.loader.exec_module(wd)

V3 = 3 * 230.0
LIMIT, MARGIN = 10.0, 0.5


class Box:
    """A box with a car: follows set_current (the sensor shows it one read later), disable/enable; can go offline; can fail."""

    def __init__(self, current=16, car_a=16, car_phases=3):
        self.current, self.shown_a, self.car_a, self.car_phases = current, float(current), car_a, car_phases
        self.enabled, self.online, self.fail = True, True, False
        self.frozen_w = None   # review 5 (W1): the power sensor keeps its old value (the integration sends no new reports)
        self.calls: list[tuple] = []

    def call(self, cmd, value):
        self.calls.append((cmd, value))
        if self.fail:
            raise RuntimeError("service keba.set_current failed")
        if cmd == "current":
            assert 6 <= int(value) <= 63, value
            self.current = int(value)
        elif cmd == "disable":
            self.enabled = False
        else:
            self.enabled = True

    def read(self):
        self.shown_a = float(self.current)   # Home Assistant reads the box every 5 s: the next cycle shows it

    @property
    def power_w(self):
        if self.frozen_w is not None:
            return self.frozen_w
        return min(self.current, self.car_a) * 230.0 * self.car_phases if self.enabled else 0.0


class Loop:
    """Guard + ServiceLink + Box, joined like coordinator._readings / _svc_exec / _svc_step."""

    def __init__(self, house_kw=8.0, may_pause=False, refresh=15, with_sensor=True, **dev):
        d = {"id": "wb", "kind": "wallbox_service", "name": "Carport", "priority": 1, "min_current": 6, "max_current": 16, **wd.DEFAULTS,
             "may_pause": may_pause, "repeat_s": refresh, **dev}
        self.d = d
        self.guard = engine.Guard([engine.DeviceConfig.from_dict(wd.engine_dict(d))], engine.STRATEGY_ORDER, 230.0, "de")
        self.link = wd.ServiceLink(d["min_current"], d["max_current"], wd.refresh_s(d))
        self.box = Box()
        self.house_kw = house_kw
        self.with_sensor = with_sensor
        self.execute = True
        self.limit = LIMIT
        self.lines: list[str] = []
        self.now = START

    @property
    def ts(self):
        return self.now.timestamp()

    def why(self):
        return None if self.box.online else "offline"

    def sensor(self):
        return self.box.shown_a if self.with_sensor and self.box.online else None

    def readings(self):
        r = engine.Reading()
        r.available = self.why() is None
        r.power_w = self.box.power_w if self.box.online else None
        r.current_a = self.link.shown(self.sensor(), self.ts)
        r.phases = self.link.phases_now(self.d, r.power_w, r.current_a, self.ts, 230.0)
        return {"wb": r}

    def send(self, cmd, value, hold, verify=False):
        try:
            self.box.call(cmd, value)
        except RuntimeError as err:
            wd.failed(self.link, cmd, value, hold, self.ts)
            self.lines.append(f"Fehler: {err}")
            return
        self.link.sent(cmd, value, hold, self.ts, self.sensor(), verify=verify)

    def run(self, acts, immediate=False):
        for a in acts:
            if a.text:
                self.lines.append(a.text)
            if not self.execute or a.kind not in wd.ACTION_CMD:
                continue
            hold = a.device_id in self.guard.interventions
            if a.kind == "wb_pause":   # review 6 (M1): resumed on the phases set, as the coordinator does
                wd.pause_phases(self.guard.interventions.get("wb"), self.d)
            out = wd.decide(self.link, a.kind, a.value, hold, self.ts, self.why(), self.sensor(), immediate)
            if out[0] == "send":
                self.send(out[1], out[2], hold)
            elif out[0] == "foreign":
                self.guard.let_go("wb", self.now)   # review 6 (M2): the device rests
            elif out[0] == "zero":
                self.guard.let_go("wb")   # round 3 (M2): no rest after 0 A from outside
            elif out[0] == "down" and out[2]:
                self.lines.append(f"Wallbox nicht erreichbar ({out[1]})")

    def timer(self, seconds=20):
        """The short timer of the coordinator (every 5 s) between two cycles; with 0 only once now (the coordinator runs it at the
        start of every cycle too, so a foreign change is seen before the engine decides)."""
        for i in range(max(1, int(seconds // wd.TICK_S))):
            if seconds:
                self.now += timedelta(seconds=wd.TICK_S)
            iv = self.guard.interventions.get("wb") or {}
            holding = self.execute and "wb" in self.guard.interventions
            for ev in wd.tick(self.link, self.ts, holding, self.why(), self.sensor(), bool(iv.get("paused"))):
                if ev[0] == "send":
                    self.send(ev[1], ev[2], holding and ev[3] not in ("owed", "again", "verify"), verify=ev[3] == "verify")
                elif ev[0] == "foreign":
                    self.guard.let_go("wb", self.now)   # as the coordinator does (review 5 K9: a pause marker stays; review 6 M2: rest)
                    holding = False
                    self.lines.append("fremd geändert")
                elif ev[0] == "zero":   # round 3 (M2): 0 A from outside, let go without the rest (as the coordinator does)
                    self.guard.let_go("wb")
                    holding = False
                    self.lines.append("fremd auf 0")
                elif ev[0] in ("unpaused", "give_up", "failsafe", "not_taken"):
                    self.lines.append(ev[0])

    def cycle(self, n=1):
        for _ in range(n):
            self.box.read()
            self.timer(0)
            grid =self.house_kw + self.box.power_w / 1000.0
            self.guard.real_effect = self.execute
            self.run(self.guard.step(self.now, grid, None, self.readings(), self.limit, MARGIN, True))
            self.timer(20)

    def sets(self):
        return [v for c, v in self.box.calls if c == "current"]


class StepsTest(unittest.TestCase):
    def test_lowered_in_steps_never_below_the_minimum(self):
        lp = Loop(house_kw=8.0)        # 8 kW house + 11 kW car, target 9.5 kW
        lp.cycle(40)
        self.assertTrue(lp.sets(), lp.lines)
        self.assertGreaterEqual(min(lp.sets()), 6)
        self.assertEqual(lp.box.current, 6, lp.lines)
        self.assertTrue(lp.box.enabled, "without the pause switch it is never disabled")
        self.assertNotIn(0, lp.sets())

    def test_only_as_far_as_needed(self):
        lp = Loop(house_kw=2.0)        # 2 kW + 11 kW: about 10 A are enough
        lp.cycle(30)
        self.assertGreater(lp.box.current, 6, lp.lines)
        self.assertLessEqual(lp.box.current * V3 / 1000.0 + 2.0, LIMIT - MARGIN + 0.5)

    def test_pause_as_last_measure_then_allowed_again(self):
        lp = Loop(house_kw=9.0, may_pause=True)
        lp.cycle(40)
        self.assertIn(("disable", None), lp.box.calls, lp.lines)
        self.assertFalse(lp.box.enabled)
        lp.house_kw = 1.0              # the load is gone
        lp.cycle(60)
        self.assertIn(("enable", None), lp.box.calls, lp.lines)
        self.assertTrue(lp.box.enabled)

    def test_given_back_stepwise_after_the_headroom_held(self):
        lp = Loop(house_kw=8.0)
        lp.cycle(30)
        self.assertEqual(lp.box.current, 6)
        lp.house_kw, lp.limit = 0.5, 20.0   # room for the whole car again
        before = len(lp.sets())
        lp.cycle(40)
        self.assertEqual(lp.box.current, 16, lp.lines)
        self.assertNotIn("wb", lp.guard.interventions)
        self.assertGreater(len(lp.sets()), before)


class FailsafeTest(unittest.TestCase):
    def test_repeated_while_held_never_after_release(self):
        lp = Loop(house_kw=8.0, refresh=15)
        lp.cycle(30)
        repeats = lp.box.calls.count(("current", 6))
        self.assertGreater(repeats, 10, "the held value goes out again and again for the failsafe")
        lp.house_kw, lp.limit = 0.5, 20.0
        lp.cycle(40)
        self.assertEqual(lp.box.current, 16)
        n = len(lp.box.calls)
        lp.cycle(10)
        self.assertEqual(len(lp.box.calls), n, "nothing repeated without a limit")

    def test_no_repetition_with_0(self):
        lp = Loop(house_kw=8.0, refresh=0)
        lp.cycle(30)
        self.assertLessEqual(lp.box.calls.count(("current", 6)), 2)

    def test_gap_between_changed_commands(self):
        lp = Loop(house_kw=9.0, may_pause=True)
        stamps = []
        orig = lp.box.call

        def call(cmd, value):
            if not (cmd == "current" and lp.link.last == int(value)):
                stamps.append(lp.ts)
            orig(cmd, value)

        lp.box.call = call
        lp.cycle(40)
        lp.house_kw = 0.5
        lp.cycle(60)
        gaps = [b - a for a, b in zip(stamps, stamps[1:])]
        self.assertTrue(gaps)
        self.assertGreaterEqual(min(gaps), wd.MIN_GAP_S, gaps)


class ReleaseAllTest(unittest.TestCase):
    def held(self):
        lp = Loop(house_kw=8.0)
        lp.cycle(30)
        self.assertEqual(lp.box.current, 6)
        return lp

    def test_switch_to_observe_gives_the_maximum_back(self):
        lp = self.held()
        lp.run(lp.guard.release_all(lp.now, lp.readings(), "Betriebsart geändert"))
        lp.timer(20)
        self.assertEqual(lp.box.current, 16, lp.lines)
        self.assertNotIn(0, lp.sets())

    def test_unload_sends_at_once(self):
        lp = self.held()
        lp.run(lp.guard.release_all(lp.now, lp.readings(), "Integration beendet"), immediate=True)
        self.assertEqual(lp.box.current, 16)

    def test_restart_from_the_store(self):
        lp = self.held()
        stored = {"interventions": dict(lp.guard.interventions)}
        lp2 = Loop(house_kw=8.0)
        lp2.box = lp.box
        lp2.link.load(lp.link.to_dict())
        lp2.guard.load(stored)
        lp2.run(lp2.guard.release_all(lp2.now, lp2.readings(), "Neustart"))
        self.assertEqual(lp2.box.current, 16)

    def test_paused_box_enabled_and_raised(self):
        lp = Loop(house_kw=9.0, may_pause=True)
        lp.cycle(40)
        self.assertFalse(lp.box.enabled)
        lp.run(lp.guard.release_all(lp.now, lp.readings(), "Neustart"))
        lp.timer(30)
        self.assertTrue(lp.box.enabled)
        self.assertEqual(lp.box.current, 16, lp.box.calls)


class ObserveTest(unittest.TestCase):
    def test_observe_sends_nothing(self):
        lp = Loop(house_kw=9.0, may_pause=True)
        lp.execute = False
        lp.cycle(40)
        self.assertEqual(lp.box.calls, [])
        self.assertTrue(lp.lines, "it only logs")

    def test_observe_only_at_the_device(self):
        lp = Loop(house_kw=9.0, observe_only=True)
        lp.cycle(40)
        self.assertEqual(lp.box.calls, [])
        self.assertTrue(any("Nur beobachten" in ln for ln in lp.lines), lp.lines)


class OfflineTest(unittest.TestCase):
    def test_nothing_controlled_while_gone_and_said_once(self):
        lp = Loop(house_kw=8.0)
        lp.box.online = False
        lp.cycle(30)
        self.assertEqual(lp.box.calls, [])

    def test_gone_while_held_then_back(self):
        lp = Loop(house_kw=8.0)
        lp.cycle(30)
        lp.box.online = False
        lp.box.current = 16             # it restarted while it was gone
        lp.house_kw, lp.limit = 0.5, 20.0
        n = len(lp.box.calls)
        lp.cycle(20)
        self.assertEqual(len(lp.box.calls), n, "nothing sent while it is gone")
        lp.box.online = True
        lp.cycle(40)
        self.assertEqual(lp.box.current, 16)
        self.assertEqual(lp.link.owed, [])


class ServiceErrorTest(unittest.TestCase):
    def test_failing_give_back_is_tried_again(self):
        lp = Loop(house_kw=8.0)
        lp.cycle(30)
        lp.box.fail = True
        lp.run(lp.guard.release_all(lp.now, lp.readings(), "Betriebsart geändert"))
        self.assertTrue(any("Fehler" in ln for ln in lp.lines))
        self.assertEqual(lp.link.owed, [["current", 16]])
        lp.box.fail = False
        lp.timer(70)
        self.assertEqual(lp.box.current, 16)
        self.assertEqual(lp.link.owed, [])

    def test_failing_reduction_left_alone_by_the_engine(self):
        lp = Loop(house_kw=8.0)
        lp.box.fail = True
        lp.cycle(12)
        self.assertTrue(any("nicht umgesetzt" in ln for ln in lp.lines), lp.lines)
        self.assertEqual(lp.link.owed, [], "a reduction is never owed")


class ForeignTest(unittest.TestCase):
    def test_own_automation_raises_the_current(self):
        lp = Loop(house_kw=8.0)
        lp.cycle(30)
        lp.box.current = 13             # an automation of the user
        lp.cycle(1)
        self.assertIn("fremd geändert", lp.lines)
        n = len(lp.box.calls)
        lp.cycle(10)                    # still too much: the guard lowers again, now from the 13 A of the user
        lp.house_kw, lp.limit = 0.5, 20.0
        lp.cycle(40)
        self.assertNotIn(("current", 16), lp.box.calls[n:], "what someone else set is never set back by the guard")
        self.assertEqual(lp.box.current, 13, lp.lines)


class Review5Test(unittest.TestCase):
    def test_w1_unconfirmed_pause_is_allowed_again(self):
        """The pause went out, but the power sensor keeps its old value: the engine reports "not done" and drops its marker.
        Before, keba.enable never followed and the car stayed blocked."""
        lp = Loop(house_kw=9.0, may_pause=True)
        while ("disable", None) not in lp.box.calls and len(lp.lines) < 500:
            lp.cycle(1)
        self.assertIn(("disable", None), lp.box.calls, lp.lines)
        lp.box.frozen_w = 6 * V3            # the box is disabled, the sensor still shows 4 kW
        lp.cycle(12)
        self.assertTrue(any("nicht umgesetzt" in ln for ln in lp.lines), lp.lines)
        self.assertIn("unpaused", lp.lines)
        self.assertTrue(lp.box.enabled, lp.box.calls)
        self.assertFalse(lp.link.disabled)

    def test_w1_switch_to_observe_after_an_unconfirmed_pause(self):
        lp = Loop(house_kw=9.0, may_pause=True)
        while ("disable", None) not in lp.box.calls and len(lp.lines) < 500:
            lp.cycle(1)
        lp.guard.interventions["wb"].pop("paused", None)   # marker gone without enable (the old _pause_failed)
        lp.execute = False
        lp.run(lp.guard.release_all(lp.now, lp.readings(), "Betriebsart geändert"))
        lp.timer(20)
        self.assertTrue(lp.box.enabled, "the allow command goes out in observe mode too: it is a give-back")

    def test_m4_one_phase_car_keeps_the_lever(self):
        """A car charging on one phase (16 A, 3.7 kW) at a box set to three phases: lowered to 6 A instead of no lever."""
        lp = Loop(house_kw=7.5)
        lp.box = Box(car_phases=1)
        lp.cycle(20)
        self.assertLess(lp.box.current, 16, lp.lines)
        self.assertGreaterEqual(lp.box.current, 6)

    def test_w3_lost_give_back_is_sent_again(self):
        lp = Loop(house_kw=8.0)
        lp.cycle(30)
        self.assertEqual(lp.box.current, 6)
        orig = lp.box.call
        lost = []

        def call(cmd, value):   # the first give-back gets lost (UDP without an answer)
            if cmd == "current" and value == 16 and not lost:
                lost.append(value)
                lp.box.calls.append((cmd, value))
                return
            orig(cmd, value)

        lp.box.call = call
        lp.run(lp.guard.release_all(lp.now, lp.readings(), "Betriebsart geändert"))
        lp.execute = False
        lp.cycle(4)
        self.assertEqual(lost, [16])
        self.assertEqual(lp.box.current, 16, lp.lines)
        self.assertIn("not_taken", lp.lines)


if __name__ == "__main__":
    unittest.main()
