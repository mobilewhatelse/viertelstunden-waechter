"""The minimum SOC follows the state of charge back up after a battery release (0.15) - the coordinator's own methods
with a fake Home Assistant state machine. Needs Home Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_step_test.py
"""

from __future__ import annotations

import asyncio
import sys
import types
import unittest
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter.engine import Action  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402

from datetime import datetime, timedelta

MIN = "number.victron_minimum_soc"
CUR = "number.ess_max_charge_current"
NOON = datetime(2026, 11, 14, 12, 0)
NIGHT = datetime(2026, 11, 14, 22, 5)
SOC = "sensor.victron_soc"


class FakeGuard:
    def __init__(self) -> None:
        self.interventions: dict = {}
        self.values: dict = {"room_kw": 99.0}   # 0.16.3: the recharge asks for room (plenty here, see RechargeRoomTests)
        self.state = "ready"


def make(stepwise: bool = True, soc: float = 20.0, minimum: str = "15", attrs: dict | None = None):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    w.guard = FakeGuard()
    w.pause = types.SimpleNamespace(active=lambda now: False)   # _off_reason asks it (review finding 3: the reason in the log)
    w._ratchet, w._battery_orig, w._restore_due, w.lines, w.calls = {}, {}, {}, [], []
    w.raw_devices = {"bat": {"kind": "battery", "name": "Victron", "soc_entity": SOC, "release_entity_1": MIN,
                             "release_value_1": "15", "restore_original": True, "restore_stepwise": stepwise}}
    w.states = {SOC: str(soc), MIN: minimum, CUR: "100"}
    a = {"min": 10, "max": 100, "step": 1} if attrs is None else attrs

    def state(eid):
        if eid not in w.states:
            return None
        return types.SimpleNamespace(state=w.states[eid], attributes=a if eid == MIN else {})

    async def set_entity(eid, value):
        w.calls.append((eid, value))
        w.states[eid] = value

    w._state = state
    w._set_entity = set_entity
    w._log = lambda act, shadow, **_: w.lines.append(act.text)
    return w


def run(coro):
    return asyncio.run(coro)


class StepBackTests(unittest.TestCase):
    def test_follows_the_charge_up_to_the_old_value(self):
        w = make(soc=20.4)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        self.assertEqual(w.states[MIN], "20")                  # not 30 at once
        self.assertIn("folgt dem Ladestand", w.lines[-1])
        for soc, want in ((20.9, "20"), (21.0, "21"), (25.6, "25"), (24.0, "25"), (29.99, "29")):
            w.states[SOC] = str(soc)
            run(w._battery_step(NOON, True))
            self.assertEqual(w.states[MIN], want, soc)        # never down again
        w.states[SOC] = "31"
        run(w._battery_step(NOON, True))
        self.assertEqual(w.states[MIN], "30")
        self.assertEqual(w._ratchet, {})
        self.assertIn("wieder 30 %", w.lines[-1])

    def test_below_the_release_value_it_stays_there(self):
        w = make(soc=12.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        self.assertEqual((w.states[MIN], w.calls), ("15", []))
        self.assertEqual(w._ratchet["bat"]["last"], "15")
        w.states[SOC] = "16.2"
        run(w._battery_step(NOON, True))
        self.assertEqual(w.states[MIN], "16")

    def test_charged_enough_or_switched_off_goes_back_at_once(self):
        for kw in ({"soc": 35.0}, {"stepwise": False}):
            w = make(**kw)
            w._battery_orig["bat"] = {MIN: "30"}
            run(w._battery_restore("bat", w.raw_devices["bat"]))
            self.assertEqual((w.states[MIN], w._ratchet), ("30", {}), kw)

    def test_no_state_of_charge_goes_back_at_once(self):
        w = make()
        del w.states[SOC]
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        self.assertEqual(w.states[MIN], "30")

    def test_not_a_percent_value_goes_back_at_once(self):
        w = make()
        w.states[MIN] = "15"
        w._battery_orig["bat"] = {MIN: "800"}                  # e.g. an output power in W
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        self.assertEqual(w.states[MIN], "800")

    def test_changed_by_someone_else_is_left_alone(self):
        w = make(soc=20.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        w.states[MIN] = "50"
        w.states[SOC] = "28"
        run(w._battery_step(NOON, True))
        self.assertEqual((w.states[MIN], w._ratchet), ("50", {}))
        self.assertIn("anders eingestellt", w.lines[-1])

    def test_observe_or_off_puts_the_old_value_back(self):
        w = make(soc=20.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        run(w._battery_step(NOON, False))
        self.assertEqual((w.states[MIN], w._ratchet), ("30", {}))

    def test_released_again_keeps_the_old_value_as_original(self):
        w = make(soc=22.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        self.assertEqual(w.states[MIN], "22")
        run(release(w))
        self.assertEqual(w._battery_orig["bat"], {MIN: "30"})
        self.assertEqual((w.states[MIN], w._ratchet), ("15", {}))

    def test_while_released_nothing_moves(self):
        w = make(soc=20.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        w.guard.interventions["bat"] = object()
        w.states[SOC] = "27"
        run(w._battery_step(NOON, True))
        self.assertEqual(w.states[MIN], "20")

    def test_step_of_five(self):
        w = make(soc=23.0, attrs={"min": 10, "max": 100, "step": 5})
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        self.assertEqual(w.states[MIN], "20")
        w.states[SOC] = "26"
        run(w._battery_step(NOON, True))
        self.assertEqual(w.states[MIN], "25")

    def test_own_step_of_one_with_a_setting_of_five(self):
        # Victron reports step 5 but takes every whole percent (user feedback 15.11.): the field *Step* = 1 wins
        w = make(soc=23.0, attrs={"min": 10, "max": 100, "step": 5})
        w.raw_devices["bat"]["soc_step"] = 1
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        self.assertEqual(w.states[MIN], "23")
        w.states[SOC] = "24.6"
        run(w._battery_step(NOON, True))
        self.assertEqual(w.states[MIN], "24")

    def test_unload_puts_the_old_value_back(self):
        w = make(soc=20.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        run(w._step_finish("bat", "Integration beendet"))
        self.assertEqual((w.states[MIN], w._ratchet), ("30", {}))

    def test_a_slow_device_is_waited_for(self):
        # the inverter reports the new minimum only after some cycles: not "changed by someone else"
        w = make(soc=20.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        self.assertEqual(w.states[MIN], "20")
        w.states[MIN] = "15"                                   # still the old value shown
        for _ in range(co.LAG_CYCLES):
            run(w._battery_step(NOON, True))
        self.assertIn("bat", w._ratchet)
        self.assertEqual(w.states[MIN], "15")                  # nothing new sent while waiting
        w.states[MIN] = "20"                                   # now reported
        w.states[SOC] = "22"
        run(w._battery_step(NOON, True))
        self.assertEqual(w.states[MIN], "22")
        self.assertEqual(w._ratchet["bat"]["lag"], 0)

    def test_a_value_never_taken_ends_after_the_wait(self):
        w = make(soc=20.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        w.states[MIN] = "15"
        for _ in range(co.LAG_CYCLES + 1):
            run(w._battery_step(NOON, True))
        self.assertEqual(w._ratchet, {})
        self.assertIn("anders eingestellt", w.lines[-1])

    def test_unload_while_waiting_puts_the_old_value_back(self):
        w = make(soc=20.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        w.states[MIN] = "15"
        run(w._step_finish("bat", "x"))
        self.assertEqual(w.states[MIN], "30")

    def test_device_deleted_leaves_the_setting(self):
        w = make(soc=20.0)
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        w.raw_devices = {}
        run(w._battery_step(NOON, True))
        self.assertEqual((w.states[MIN], w._ratchet), ("20", {}))


class RechargeTests(unittest.TestCase):
    def setUp(self):
        self.w = make(soc=20.0)
        self.w.raw_devices["bat"].update({"recharge_at": "22:00:00", "recharge_entity": CUR, "recharge_value": "40"})
        self.w._battery_orig["bat"] = {MIN: "30"}
        run(self.w._battery_restore("bat", self.w.raw_devices["bat"]))

    def test_before_the_time_it_only_follows(self):
        self.w.states[SOC] = "23"
        run(self.w._battery_step(NOON, True))
        self.assertEqual((self.w.states[MIN], self.w.states[CUR]), ("23", "100"))

    def test_from_the_time_slowly_to_the_old_value_then_current_back(self):
        w = self.w
        run(w._battery_step(NIGHT, True))
        self.assertEqual((w.states[CUR], w.states[MIN]), ("40", "30"))
        self.assertEqual(w.calls[-2:], [(CUR, "40"), (MIN, "30")])      # the slow current first
        self.assertIn("Nachladezeit", w.lines[-1])
        w.states[SOC] = "27"
        run(w._battery_step(NIGHT, True))
        self.assertEqual((w.states[CUR], w.states[MIN]), ("40", "30"))
        w.states[SOC] = "30"
        run(w._battery_step(NOON, True))                                  # carries on past the 12 hours until reached
        self.assertEqual((w.states[CUR], w.states[MIN], w._ratchet), ("100", "30", {}))
        self.assertIn("wieder 30 %", w.lines[-1])

    def test_current_changed_meanwhile_stays(self):
        w = self.w
        run(w._battery_step(NIGHT, True))
        w.states[CUR] = "60"
        w.states[SOC] = "31"
        run(w._battery_step(NIGHT, True))
        self.assertEqual((w.states[CUR], w._ratchet), ("60", {}))

    def test_minimum_changed_by_hand_while_recharging_still_gives_the_current_back(self):
        # field case 22.11.2026: the user set the minimum SOC by hand during the recharge; the maximum charge current stayed at 40 A
        w = self.w
        run(w._battery_step(NIGHT, True))
        self.assertEqual((w.states[CUR], w.states[MIN]), ("40", "30"))
        w.states[MIN] = "28"                                              # someone else
        run(w._battery_step(NIGHT, True))
        self.assertEqual((w.states[CUR], w.states[MIN], w._ratchet), ("100", "28", {}))
        self.assertIn("anders eingestellt", w.lines[-1])

    def test_device_deleted_while_recharging_gives_the_current_back(self):
        w = self.w
        run(w._battery_step(NIGHT, True))
        w.raw_devices = {}
        run(w._battery_step(NIGHT, True))
        self.assertEqual((w.states[CUR], w.states[MIN], w._ratchet), ("100", "30", {}))

    def test_released_while_recharging_gives_the_current_back(self):
        w = self.w
        run(w._battery_step(NIGHT, True))
        run(release(w))
        self.assertEqual((w.states[CUR], w.states[MIN], w._battery_orig["bat"]), ("100", "15", {MIN: "30"}))

    def test_unload_or_observe_gives_both_back(self):
        for how in ("unload", "observe"):
            self.setUp()
            w = self.w
            run(w._battery_step(NIGHT, True))
            if how == "unload":
                run(w._step_finish("bat", "x"))
            else:
                run(w._battery_step(NIGHT, False))
            self.assertEqual((w.states[CUR], w.states[MIN], w._ratchet), ("100", "30", {}), how)

    def test_without_a_setting_only_the_minimum(self):
        w = make(soc=20.0)
        w.raw_devices["bat"]["recharge_at"] = "22:00"
        w._battery_orig["bat"] = {MIN: "30"}
        run(w._battery_restore("bat", w.raw_devices["bat"]))
        run(w._battery_step(NIGHT, True))
        self.assertEqual((w.states[MIN], w.states[CUR]), ("30", "100"))


class RechargeRoomTests(unittest.TestCase):
    """Field case 15.12.2026: released, taken back, and in the same cycle charged from the grid again (house + car 3.2 kW +
    recharge 1.8 kW over the target 4.5 kW) - a new release every 12-18 minutes. Since 0.16.3 the recharge from the grid
    waits for the next quarter hour, for room (expected charging power + 0.2 kW) and while the guard holds another device."""

    def setUp(self):
        self.w = make(soc=20.0)
        self.w.raw_devices["bat"].update({"recharge_at": "22:00:00", "recharge_entity": CUR, "recharge_value": "40",
                                          "power_w": 1800})
        self.w._battery_orig["bat"] = {MIN: "30"}
        run(self.w._battery_restore("bat", self.w.raw_devices["bat"], NIGHT))     # taken back 22:05

    def at(self, minutes):
        return NIGHT + timedelta(minutes=minutes)

    def test_not_in_the_quarter_hour_of_the_take_back(self):
        w = self.w
        w.states[SOC] = "21"
        run(w._battery_step(self.at(5), True))                                     # 22:10
        self.assertEqual((w.states[CUR], w.states[MIN]), ("100", "21"))            # only follows the charge
        self.assertNotIn("recharge", w._ratchet["bat"])
        run(w._battery_step(self.at(10), True))                                    # 22:15: next quarter hour
        self.assertEqual((w.states[CUR], w.states[MIN]), ("40", "30"))
        self.assertIn("Nachladezeit", w.lines[-1])

    def test_only_with_room_for_the_charging_power(self):
        w = self.w
        w.guard.values = {"room_kw": 1.99}                                         # 1.8 kW + 0.2 kW needed
        run(w._battery_step(self.at(15), True))
        self.assertEqual((w.states[CUR], w.states[MIN]), ("100", "20"))
        self.assertEqual(w._ratchet["bat"].get("recharge_wait"), "room")
        w.guard.values = {"room_kw": 2.0}
        run(w._battery_step(self.at(16), True))
        self.assertEqual((w.states[CUR], w.states[MIN]), ("40", "30"))

    def test_room_unknown_waits(self):
        w = self.w
        w.guard.values = {}                                                        # grid value missing: no room known
        run(w._battery_step(self.at(15), True))
        self.assertEqual(w.states[CUR], "100")

    def test_guard_not_needed_recharges(self):
        w = self.w
        w.guard.values, w.guard.state = {}, "idle"                                 # condition says the guard is not needed
        run(w._battery_step(self.at(15), True))
        self.assertEqual((w.states[CUR], w.states[MIN]), ("40", "30"))

    def test_not_while_another_device_is_held(self):
        w = self.w
        w.guard.interventions["wb"] = {"since": NIGHT.isoformat()}
        run(w._battery_step(self.at(15), True))
        self.assertEqual(w.states[CUR], "100")
        self.assertEqual(w._ratchet["bat"].get("recharge_wait"), "held")
        del w.guard.interventions["wb"]
        run(w._battery_step(self.at(16), True))
        self.assertEqual(w.states[CUR], "40")

    def test_measured_charging_power_counts_next_time(self):
        # relief 800 W, but the battery power sensor shows 1.8 kW while recharging: that is asked for the next time
        w = self.w
        PWR = "sensor.victron_battery_power"
        w.raw_devices["bat"].update({"power_w": 800, "battery_power_entity": PWR})
        w._power_kw = lambda eid, invert=False: float(w.states[eid]) / 1000.0 if eid in w.states else None
        w.guard.values = {"room_kw": 1.5}
        run(w._battery_step(self.at(15), True))                                    # 1.5 >= 0.8 + 0.2: starts
        self.assertEqual(w.states[CUR], "40")
        w.states[PWR] = "-1800"                                                    # any sign
        run(w._battery_step(self.at(16), True))
        run(release(w))                                                            # over the target: released again
        run(w._battery_restore("bat", w.raw_devices["bat"], self.at(20)))         # taken back 22:25
        run(w._battery_step(self.at(26), True))                                    # 22:31, room 1.5 < 1.8 + 0.2
        self.assertEqual(w.states[CUR], "100")
        self.assertEqual(w._ratchet["bat"].get("recharge_wait"), "room")
        w.guard.values = {"room_kw": 2.0}
        run(w._battery_step(self.at(27), True))
        self.assertEqual(w.states[CUR], "40")

    def test_released_during_the_recharge_asks_for_more_room_next_time(self):
        # no battery power sensor, relief 800 W: the recharge started with 1.5 kW room and was released again - so it needs
        # more than 1.5 kW; next time 1.5 + 0.1 + 0.2 kW room are asked for
        w = self.w
        w.raw_devices["bat"]["power_w"] = 800
        w.guard.values = {"room_kw": 1.5}
        run(w._battery_step(self.at(15), True))
        self.assertEqual(w.states[CUR], "40")
        run(release(w))
        self.assertEqual(w.states[CUR], "100")                                     # the slow current back (as before)
        run(w._battery_restore("bat", w.raw_devices["bat"], self.at(20)))
        run(w._battery_step(self.at(26), True))
        self.assertEqual(w.states[CUR], "100")
        w.guard.values = {"room_kw": 1.8}
        run(w._battery_step(self.at(27), True))
        self.assertEqual(w.states[CUR], "40")

    def test_released_while_only_following_learns_nothing(self):
        w = self.w
        w.raw_devices["bat"]["power_w"] = 800
        run(release(w))                                                            # no recharge running
        run(w._battery_restore("bat", w.raw_devices["bat"], self.at(5)))
        w.guard.values = {"room_kw": 1.0}
        run(w._battery_step(self.at(15), True))
        self.assertEqual(w.states[CUR], "40")


class RechargeNearTests(unittest.TestCase):
    """Field case 15.12.2026 (Victron ESS): 37 % after a release, old minimum 40 %. The Victron does not charge for a
    difference that small (hysteresis); the guard waited for 40 % and the reduced recharge current stayed. Since 0.16.3 the
    recharge ends when the state of charge is at most 3 points below and has not risen for 10 minutes."""

    def start(self, soc):
        w = make(soc=soc)
        w.raw_devices["bat"].update({"recharge_at": "22:00:00", "recharge_entity": CUR, "recharge_value": "30"})
        w._battery_orig["bat"] = {MIN: "40"}
        run(w._battery_restore("bat", w.raw_devices["bat"], NIGHT))              # taken back 22:05
        run(w._battery_step(self.at(10), True))                                  # 22:15: the recharge starts
        self.assertEqual((w.states[CUR], w.states[MIN]), ("30", "40"))
        return w

    def at(self, minutes):
        return NIGHT + timedelta(minutes=minutes)

    def test_near_and_still_ends_and_gives_the_current_back(self):
        w = self.start(37.0)
        for m in (11, 15, 20):
            run(w._battery_step(self.at(m), True))
        self.assertEqual(w.states[CUR], "30")                                     # 9 minutes still: not yet
        run(w._battery_step(self.at(21), True))                                  # 10 minutes at 37 %
        self.assertEqual((w.states[CUR], w.states[MIN], w._ratchet), ("100", "40", {}))
        self.assertIn("nahe genug", w.lines[-1])
        self.assertIn("37", w.lines[-1])
        # no new recharge afterwards (no swinging): nothing is set again in the same quarter hour or later
        calls = len(w.calls)
        for m in (22, 25, 40):
            run(w._battery_step(self.at(m), True))
        self.assertEqual((len(w.calls), w.states[CUR], w._ratchet), (calls, "100", {}))

    def test_still_rising_goes_on(self):
        w = self.start(37.0)
        for m, soc in ((11, 37.0), (17, 38.0), (23, 39.0), (29, 39.4)):
            w.states[SOC] = str(soc)
            run(w._battery_step(self.at(m), True))
        self.assertEqual(w.states[CUR], "30")
        self.assertIn("bat", w._ratchet)
        run(w._battery_step(self.at(33), True))                                  # 10 minutes since 39 %
        self.assertEqual((w.states[CUR], w._ratchet), ("100", {}))

    def test_too_far_below_goes_on(self):
        w = self.start(30.0)
        for m in (11, 30, 60, 120):
            run(w._battery_step(self.at(m), True))
        self.assertEqual((w.states[CUR], w.states[MIN]), ("30", "40"))
        self.assertIn("bat", w._ratchet)

    def test_reached_ends_as_before(self):
        w = self.start(37.0)
        w.states[SOC] = "40"
        run(w._battery_step(self.at(11), True))
        self.assertEqual((w.states[CUR], w._ratchet), ("100", {}))
        self.assertIn("wieder 40 %", w.lines[-1])


async def release(w):
    """The battery_release branch of the coordinator, with the same fake."""
    await w._exec(Action("bat", "battery_release", None, "x", True))


if __name__ == "__main__":
    unittest.main()
