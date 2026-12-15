"""0.16.2: a failed restore of a battery / setting device is done later (concept 0.16.2 b, test cases b 1-10 and c 7/8).
The coordinator's own methods with a fake state machine (as coord_step_test). Needs Home Assistant, so it runs in its image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_restore_retry_test.py
"""

from __future__ import annotations

import asyncio
import itertools
import json
import sys
import textwrap
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter.engine import Action  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402

MIN = "number.fronius_min_reserve"
MAX = "number.fronius_max_discharge"
SOC = "sensor.fronius_soc"
RELAY = "switch.wp_evu_sperre"
T0 = datetime(2026, 12, 6, 12, 0)

# _battery_restore as it was in 0.16.1 (f37d48e), kept here word for word: without a failure the new one must do the same
OLD_RESTORE = textwrap.dedent('''
    async def old_restore(self, dev_id, d):
        orig = self._battery_orig.pop(dev_id, {})
        if d.get(D_RESTORE_ORIG, True):
            for ent, val in self._battery_pairs(d):
                before = orig.get(ent)
                st = self._state(ent)
                if before is not None and st is not None and _same_value(st.state, val):
                    if await self._step_start(dev_id, d, ent, before, st):
                        continue
                    await self._set_entity(ent, before)
        if d.get(D_OFF_SCRIPT):
            await self._call("script", "turn_on", {"entity_id": d[D_OFF_SCRIPT]})
''')
_ns = dict(vars(co))
exec(OLD_RESTORE, _ns)  # noqa: S102
old_restore = _ns["old_restore"]


class FakeGuard:
    def __init__(self) -> None:
        self.interventions: dict = {}
        self.precaution: dict = {}


def make(states: dict | None = None, device: dict | None = None):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    w.guard = FakeGuard()
    w.executing = True
    w.pause = types.SimpleNamespace(active=lambda now: False)
    w._ratchet, w._battery_orig, w._restore_due, w.lines, w.calls, w.repairs, w.scripts = {}, {}, {}, [], [], [], []
    w.fail: set[str] = set()       # entities whose service call raises
    w.slow: set[str] = set()       # entities whose service call is slow (SlowCall)
    w.raw_devices = {"bat": device or {"kind": "battery", "name": "Fronius", "soc_entity": SOC, "release_entity_1": MIN,
                                       "release_value_1": "10", "restore_original": True}}
    w.states = {SOC: "40", MIN: "10", MAX: "100"} if states is None else states

    def state(eid):
        if eid not in w.states:
            return None
        return types.SimpleNamespace(state=w.states[eid], attributes={"min": 0, "max": 100, "step": 1})

    async def set_entity(eid, value):
        w.calls.append((eid, value))
        if eid in w.fail:
            raise RuntimeError("Modbus timeout")
        if eid in w.slow:
            raise co.SlowCall(eid)
        w.states[eid] = value

    async def call(domain, service, data):
        w.scripts.append((domain, service, data))

    w._state = state
    w._set_entity = set_entity
    w._call = call
    w._log = lambda act, shadow, **_: w.lines.append(act.text)
    w._restore_shown = set()
    w._restore_repair = lambda dev_id, ent, due, on: w.repairs.append((dev_id, ent, due["value"], due["release"], on))
    return w


def strip_back(ratchet):
    return {k: {x: y for x, y in r.items() if x != "back"} for k, r in ratchet.items()}


def run(coro):
    return asyncio.run(coro)


def restore(w, now=T0):
    run(w._battery_restore("bat", w.raw_devices["bat"], now))


def step(w, now):
    run(w._restore_step(now))


class SameAsBefore(unittest.TestCase):
    """b1: without a failure exactly the calls, values and lines of 0.16.1 - checked over many combinations."""

    def test_every_combination_without_a_failure(self):
        n = 0
        for (cur1, cur2, orig1, orig2, stepwise, restore_orig, script, soc) in itertools.product(
                ("10", "35", None), ("4000", "2500", None), ("20", None), ("5000", None), (False, True), (True, False),
                (None, "script.aus"), ("40", "12", None)):
            dev = {"kind": "battery", "name": "Fronius", "soc_entity": SOC, "release_entity_1": MIN, "release_value_1": "10",
                   "release_entity_2": MAX, "release_value_2": "4000", "restore_original": restore_orig, "restore_stepwise": stepwise}
            if script:
                dev["off_script"] = script
            states = {k: v for k, v in ((MIN, cur1), (MAX, cur2), (SOC, soc)) if v is not None}
            orig = {k: v for k, v in ((MIN, orig1), (MAX, orig2)) if v is not None}
            new, old = make(dict(states), dict(dev)), make(dict(states), dict(dev))
            new._battery_orig["bat"], old._battery_orig["bat"] = dict(orig), dict(orig)
            run(new._battery_restore("bat", new.raw_devices["bat"], T0))
            run(old_restore(old, "bat", old.raw_devices["bat"]))
            case = (cur1, cur2, orig1, orig2, stepwise, restore_orig, script, soc)
            if cur1 is None and orig1 is not None and restore_orig or cur2 is None and orig2 is not None and restore_orig:
                continue   # an entity that is not there at all: that is the failure case (b2), checked below
            self.assertEqual(new.calls, old.calls, case)
            self.assertEqual(new.states, old.states, case)
            self.assertEqual(new.scripts, old.scripts, case)
            self.assertEqual(new.lines, old.lines, case)
            # 0.16.3: the following of the charge notes the time of the take-back ("back", no recharge from the grid in this
            # quarter hour); the old restore (via _step_start without a time) gets the clock time there - compared without it
            self.assertEqual(strip_back(new._ratchet), strip_back(old._ratchet), case)
            self.assertTrue(all(r.get("back") == T0.isoformat() for r in new._ratchet.values()), case)
            self.assertEqual((new._battery_orig, new._restore_due), ({}, {}), case)
            n += 1
        self.assertGreater(n, 300)

    def test_the_step_does_nothing_without_an_open_restore(self):
        w = make()
        step(w, T0)
        self.assertEqual((w.calls, w.lines, w.repairs), ([], [], []))

    def test_a_release_without_an_open_restore_is_as_before(self):
        w = make({MIN: "20", SOC: "40"})
        run(w._exec(Action("bat", "battery_release", None, "x", True)))
        self.assertEqual((w.calls, w._battery_orig), ([(MIN, "10")], {"bat": {MIN: "20"}}))


class RetryTests(unittest.TestCase):
    def test_b2_unavailable_then_back_with_the_release_value(self):
        w = make({MIN: "unavailable", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        self.assertEqual(w.calls, [])
        self.assertEqual(w._restore_due["bat"][MIN]["value"], "20")
        self.assertIn("nicht erreichbar", w.lines[-1])
        self.assertIn("wird nachgeholt", w.lines[-1])
        step(w, T0 + timedelta(seconds=10))
        self.assertEqual(w.calls, [], "still not there: nothing sent")
        w.states[MIN] = "10"
        step(w, T0 + timedelta(seconds=20))
        self.assertEqual((w.calls, w.states[MIN], w._restore_due), ([(MIN, "20")], "20", {}))
        self.assertIn("nachgeholt", w.lines[-1])
        self.assertIn("20", w.lines[-1])

    def test_missing_entity_counts_as_not_reachable(self):
        w = make({SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        self.assertIn(MIN, w._restore_due["bat"])

    def test_b3_the_call_fails_then_works(self):
        w = make()
        w.fail.add(MIN)
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        self.assertEqual(w.states[MIN], "10")
        self.assertIn("Modbus timeout", w.lines[-1])
        self.assertIn(MIN, w._restore_due["bat"])
        step(w, T0 + timedelta(seconds=10))
        self.assertEqual(len(w.calls), 1, "not again within a minute")
        step(w, T0 + timedelta(seconds=70))
        self.assertEqual(len(w.calls), 2)
        n_lines = len(w.lines)
        step(w, T0 + timedelta(seconds=140))
        self.assertEqual(len(w.calls), 3)
        self.assertEqual(len(w.lines), n_lines, "a failure is told at most every 10 minutes")
        w.fail.clear()
        step(w, T0 + timedelta(seconds=210))
        self.assertEqual((w.states[MIN], w._restore_due), ("20", {}))
        self.assertIn("nachgeholt", w.lines[-1])

    def test_b4_back_with_another_value_is_left_alone(self):
        w = make({MIN: "unavailable", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        w.states[MIN] = "15"   # set by hand meanwhile
        step(w, T0 + timedelta(minutes=5))
        self.assertEqual((w.calls, w.states[MIN], w._restore_due), ([], "15", {}))
        self.assertIn("inzwischen anders eingestellt", w.lines[-1])

    def test_back_with_the_old_value_ends_quietly(self):
        w = make({MIN: "unavailable", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        lines = len(w.lines)
        w.states[MIN] = "20.0"
        step(w, T0 + timedelta(minutes=5))
        self.assertEqual((w.calls, w._restore_due, len(w.lines)), ([], {}, lines))

    def test_b5_after_24_hours_a_repair_and_no_further_try(self):
        w = make({MIN: "unavailable", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        w.states[MIN] = "10"
        w.fail.add(MIN)
        step(w, T0 + timedelta(hours=23, minutes=59))
        tries = len(w.calls)
        step(w, T0 + timedelta(hours=24, minutes=1))
        self.assertEqual(len(w.calls), tries, "no further try after 24 h")
        self.assertEqual(w.repairs, [("bat", MIN, "20", "10", True)])
        self.assertIn("bitte von Hand", w.lines[-1])
        self.assertIn("20", w.lines[-1])
        step(w, T0 + timedelta(hours=25))
        self.assertEqual(len(w.repairs), 1, "the repair once")
        w.states[MIN] = "20"   # put back by hand: the hint goes away by itself
        step(w, T0 + timedelta(hours=26))
        self.assertEqual(w.repairs[-1][4], False)
        self.assertEqual(w._restore_due, {})

    def test_b6_a_restart_goes_on(self):
        w = make({MIN: "unavailable", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        stored = json.loads(json.dumps(w._restore_due))   # the store is JSON
        fresh = make({MIN: "10", SOC: "40"})
        fresh._restore_due = co.load_restore_due(stored)
        step(fresh, T0 + timedelta(hours=1))
        self.assertEqual((fresh.states[MIN], fresh._restore_due), ("20", {}))
        self.assertEqual(co.load_restore_due(None), {})
        self.assertEqual(co.load_restore_due({"bat": "x", "b2": {MIN: {"release": "10"}}}), {}, "unreadable entries are dropped")

    def test_b7_a_new_release_keeps_the_value_from_before_the_first(self):
        w = make({MIN: "unavailable", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        w.states[MIN] = "10"   # back, still at the release value
        run(w._exec(Action("bat", "battery_release", None, "x", True)))
        self.assertEqual(w._battery_orig["bat"], {MIN: "20"}, "not 10")
        self.assertEqual(w._restore_due, {})
        restore(w, T0 + timedelta(minutes=30))
        self.assertEqual(w.states[MIN], "20")

    def test_a2_new_release_when_the_setting_is_back_with_another_value(self):
        """Review A2 (06.12.2026): Modbus drops out at the restore, meanwhile the user sets 15 in the Fronius app, the setting
        comes back with 15 and the guard releases again in the same cycle (before the restore step): 15 is the value from
        before, not 20 from the open restore - and 15 is put back later."""
        w = make({MIN: "unavailable", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        self.assertEqual(w._restore_due["bat"][MIN]["value"], "20")
        w.states[MIN] = "15"   # back with the user's value
        run(w._exec(Action("bat", "battery_release", None, "x", True)))
        self.assertEqual(w._battery_orig["bat"], {MIN: "15"})
        self.assertEqual(w._restore_due, {})
        restore(w, T0 + timedelta(minutes=30))
        self.assertEqual(w.calls, [(MIN, "10"), (MIN, "15")])
        self.assertEqual(w.states[MIN], "15")

    def test_a2_new_release_while_the_setting_is_still_not_reachable_keeps_the_old_value(self):
        w = make({MIN: "unavailable", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        run(w._exec(Action("bat", "battery_release", None, "x", True)))   # still unavailable: the open restore's value
        self.assertEqual(w._battery_orig["bat"], {MIN: "20"})

    def test_b1_a_new_release_takes_the_open_restore_over_and_the_repair_goes(self):
        """Review B1: after 24 h the repair is shown; a new release takes the open restore over, so the repair goes."""
        w = make({MIN: "10", SOC: "40"})
        w._battery_orig["bat"] = {MIN: "20"}
        w.fail.add(MIN)
        restore(w)
        step(w, T0 + timedelta(hours=24, minutes=1))
        self.assertEqual(w.repairs, [("bat", MIN, "20", "10", True)])
        w.fail.clear()
        run(w._exec(Action("bat", "battery_release", None, "x", True)))
        self.assertEqual((w._battery_orig["bat"], w._restore_due), ({MIN: "20"}, {}))
        self.assertEqual(w.repairs[-1], ("bat", MIN, "20", "10", False))
        self.assertNotIn(("bat", MIN), w._restore_shown)
        restore(w, T0 + timedelta(hours=25))
        self.assertEqual(w.states[MIN], "20")

    def test_b1_device_deleted_the_repair_goes(self):
        w = make({MIN: "10"})
        w._restore_due = {"bat": {MIN: {"value": "20", "release": "10", "since": T0.isoformat(), "gave_up": True}}}
        w._restore_shown.add(("bat", MIN))
        w.raw_devices = {}
        step(w, T0 + timedelta(hours=25))
        self.assertEqual(w._restore_due, {})
        self.assertEqual(w.repairs, [("bat", MIN, "20", "10", False)])
        self.assertNotIn(("bat", MIN), w._restore_shown)

    def test_b8_two_settings_only_the_failed_one_is_done_later(self):
        dev = {"kind": "battery", "name": "Fronius", "release_entity_1": MIN, "release_value_1": "10",
               "release_entity_2": MAX, "release_value_2": "4000", "restore_original": True}
        w = make({MIN: "10", MAX: "4000"}, dev)
        w.fail.add(MAX)
        w._battery_orig["bat"] = {MIN: "20", MAX: "100"}
        restore(w)
        self.assertEqual(w.states[MIN], "20")
        self.assertEqual(list(w._restore_due["bat"]), [MAX])
        w.fail.clear()
        step(w, T0 + timedelta(minutes=2))
        self.assertEqual((w.states[MAX], w._restore_due), ("100", {}))

    def test_b9_stepwise_also_when_done_later(self):
        dev = {"kind": "battery", "name": "Fronius", "soc_entity": SOC, "release_entity_1": MIN, "release_value_1": "10",
               "restore_original": True, "restore_stepwise": True}
        w = make({MIN: "unavailable", SOC: "14"}, dev)
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        w.states[MIN] = "10"
        step(w, T0 + timedelta(minutes=1))
        self.assertEqual(w.states[MIN], "14", "follows the charge, no jump to 20")
        self.assertIn("bat", w._ratchet)
        self.assertEqual(w._restore_due, {})

    def test_b9_stepwise_without_state_of_charge_goes_back_at_once(self):
        dev = {"kind": "battery", "name": "Fronius", "soc_entity": SOC, "release_entity_1": MIN, "release_value_1": "10",
               "restore_original": True, "restore_stepwise": True}
        w = make({MIN: "10"}, dev)
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        self.assertEqual(w.states[MIN], "20")

    def test_b10_c7_precautionary_lock_relay_not_reachable_then_freed(self):
        dev = {"kind": "setting", "name": "Wärmepumpe", "release_entity_1": RELAY, "release_value_1": "on", "restore_original": True}
        w = make({RELAY: "off"}, dev)
        run(w._exec(Action("bat", "battery_release", None, "x", False)))   # locked: on (it was off)
        self.assertEqual((w.states[RELAY], w._battery_orig["bat"]), ("on", {RELAY: "off"}))
        w.states[RELAY] = "unavailable"   # the Tasmota relay drops out just when the lock ends
        restore(w)
        self.assertIn(RELAY, w._restore_due["bat"])
        w.states[RELAY] = "on"   # reachable again, still locked
        step(w, T0 + timedelta(seconds=30))
        self.assertEqual((w.states[RELAY], w._restore_due), ("off", {}))

    def test_c8_relay_back_free_nothing_written(self):
        dev = {"kind": "setting", "name": "Wärmepumpe", "release_entity_1": RELAY, "release_value_1": "on", "restore_original": True}
        w = make({RELAY: "unavailable"}, dev)
        w._battery_orig["bat"] = {RELAY: "off"}
        restore(w)
        w.states[RELAY] = "off"
        step(w, T0 + timedelta(seconds=30))
        self.assertEqual((w.calls, w._restore_due), ([], {}))

    def test_slow_call_is_checked_later(self):
        w = make()
        w.slow.add(MIN)
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        self.assertIn(MIN, w._restore_due["bat"])
        self.assertIn("läuft weiter", w.lines[-1])
        w.slow.clear()
        w.states[MIN] = "20"   # arrived after all
        step(w, T0 + timedelta(minutes=1))
        self.assertEqual(w._restore_due, {})

    def test_off_script_still_runs_when_a_setting_failed(self):
        dev = {"kind": "battery", "name": "Fronius", "release_entity_1": MIN, "release_value_1": "10",
               "restore_original": True, "off_script": "script.aus"}
        w = make({MIN: "10"}, dev)
        w.fail.add(MIN)
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        self.assertEqual(w.scripts, [("script", "turn_on", {"entity_id": "script.aus"})])

    def test_while_the_guard_holds_the_device_again_it_waits(self):
        w = make({MIN: "10", SOC: "40"})
        w._restore_due = {"bat": {MIN: {"value": "20", "release": "10", "since": T0.isoformat()}}}
        w.guard.interventions["bat"] = {}
        step(w, T0 + timedelta(minutes=1))
        self.assertEqual(w.calls, [])
        w.guard.interventions.clear()
        step(w, T0 + timedelta(minutes=2))
        self.assertEqual(w.states[MIN], "20")

    def test_device_deleted_drops_it(self):
        w = make({MIN: "10"})
        w._restore_due = {"bat": {MIN: {"value": "20", "release": "10", "since": T0.isoformat()}}}
        w.raw_devices = {}
        step(w, T0 + timedelta(minutes=1))
        self.assertEqual((w.calls, w._restore_due), ([], {}))

    def test_a_n4_device_set_to_another_entity_drops_the_open_restore(self):
        """Review A-N4: the device now uses another setting: the old one is not written any more (and a repair goes)."""
        w = make({MIN: "10", MAX: "10"})
        w._restore_due = {"bat": {MIN: {"value": "20", "release": "10", "since": T0.isoformat()}}}
        w.raw_devices["bat"]["release_entity_1"] = MAX
        step(w, T0 + timedelta(minutes=1))
        self.assertEqual((w.calls, w._restore_due), ([], {}))

    def test_a_n4_restore_original_switched_off_drops_the_open_restore(self):
        w = make({MIN: "10"})
        w._restore_due = {"bat": {MIN: {"value": "20", "release": "10", "since": T0.isoformat(), "gave_up": True}}}
        w._restore_shown.add(("bat", MIN))
        w.raw_devices["bat"]["restore_original"] = False
        step(w, T0 + timedelta(hours=25))
        self.assertEqual((w.calls, w._restore_due), ([], {}))
        self.assertEqual(w.repairs, [("bat", MIN, "20", "10", False)])

    def test_restore_original_off_remembers_nothing(self):
        dev = {"kind": "battery", "name": "Fronius", "release_entity_1": MIN, "release_value_1": "10", "restore_original": False}
        w = make({MIN: "unavailable"}, dev)
        w._battery_orig["bat"] = {MIN: "20"}
        restore(w)
        self.assertEqual((w.calls, w._restore_due), ([], {}))


if __name__ == "__main__":
    unittest.main()
