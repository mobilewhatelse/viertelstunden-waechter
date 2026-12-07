"""0.16.2: script at the release of a battery (field *Script at release*, `release_script`). The coordinator's own methods with a
fake state machine (as coord_restore_retry_test). Needs Home Assistant, so it runs in its image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_batterie_skript_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter.engine import Action  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402

REL = "script.marstek_freigeben"
BACK = "script.marstek_zuruecksetzen"
MODE = "select.marstek_mode"
SOC = "sensor.marstek_soc"
T0 = datetime(2026, 12, 7, 18, 0)


class FakeGuard:
    def __init__(self) -> None:
        self.interventions: dict = {}
        self.precaution: dict = {}
        self.failed: list = []

    def release_failed(self, dev_id, now) -> None:
        self.failed.append(dev_id)
        self.interventions.pop(dev_id, None)


def make(device: dict | None = None, states: dict | None = None):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    w.guard = FakeGuard()
    w.executing = True
    w._ratchet, w._battery_orig, w._restore_due, w._rel_script = {}, {}, {}, {}
    w.lines, w.calls, w.scripts, w.repairs = [], [], [], []
    w.fail: set[str] = set()   # entities whose service call raises
    w.slow: set[str] = set()   # entities whose service call is slow
    w.raw_devices = {"bat": device or {"kind": "battery", "name": "Marstek", "soc_entity": SOC, "release_script": REL,
                                       "off_script": BACK, "restore_original": True}}
    w.states = {SOC: "80", REL: "off", BACK: "off", MODE: "auto"} if states is None else states

    def state(eid):
        if eid not in w.states:
            return None
        return types.SimpleNamespace(state=w.states[eid], attributes={"options": ["auto", "manual"]})

    async def set_entity(eid, value):
        w.calls.append((eid, value))
        if eid in w.fail:
            raise RuntimeError("Modbus timeout")
        w.states[eid] = value

    async def call(domain, service, data):
        eid = data.get("entity_id")
        w.scripts.append((domain, service, eid))
        if eid in w.fail:
            raise RuntimeError("Script error")
        if eid in w.slow:
            raise co.SlowCall(eid)

    w._state = state
    w._set_entity = set_entity
    w._call = call
    w._log = lambda act, shadow, **_: w.lines.append(act.text)
    w._restore_shown = set()
    w._restore_repair = lambda dev_id, ent, due, on: w.repairs.append((dev_id, ent, on))
    return w


def run(coro):
    return asyncio.run(coro)


def release(w, since=T0):
    w.guard.interventions["bat"] = {"since": since.isoformat(), "soc": 80.0}
    a = Action("bat", "battery_release", None, "Marstek: Batterie freigegeben", True)
    run(w._exec(a))
    return a


def restore(w, now=T0 + timedelta(minutes=20)):
    w.guard.interventions.pop("bat", None)
    run(w._battery_restore("bat", w.raw_devices["bat"], now))


def step(w, now):
    run(w._restore_step(now))


def started(w, eid):
    return [s for s in w.scripts if s == ("script", "turn_on", eid)]


class ReleaseTests(unittest.TestCase):
    def test_script_alone_started_once_per_release(self):
        w = make()
        release(w)
        self.assertEqual(started(w, REL), [("script", "turn_on", REL)])
        self.assertEqual(w.calls, [], "no setting")
        self.assertIn("Skript beim Freigeben gestartet", w.lines[-1])
        release(w)   # the same release once more (a repetition): never a second start
        self.assertEqual(len(started(w, REL)), 1)
        restore(w)
        self.assertEqual(started(w, BACK), [("script", "turn_on", BACK)])
        self.assertEqual(w._rel_script, {})
        release(w, T0 + timedelta(hours=1))   # a new release: started again
        self.assertEqual(len(started(w, REL)), 2)

    def test_script_plus_settings(self):
        dev = {"kind": "battery", "name": "Marstek", "release_entity_1": MODE, "release_value_1": "manual",
               "release_script": REL, "restore_original": True}
        w = make(dev)
        release(w)
        self.assertEqual(w.scripts, [("script", "turn_on", REL)])
        self.assertEqual(w.calls, [(MODE, "manual")])
        self.assertEqual(w._battery_orig["bat"], {MODE: "auto"})
        w.states[MODE] = "auto"   # the setting did not follow: the check repeats the release
        release(w)
        self.assertEqual(len(started(w, REL)), 1, "the script not twice")
        self.assertEqual(w.calls, [(MODE, "manual"), (MODE, "manual")], "the setting as in 0.16.1")
        restore(w)
        self.assertEqual(w.calls[-1], (MODE, "auto"))

    def test_script_not_reachable_no_release(self):
        w = make()
        del w.states[REL]
        a = release(w)
        self.assertEqual(w.scripts, [])
        self.assertEqual(w.guard.failed, ["bat"])
        self.assertNotIn("bat", w.guard.interventions)
        self.assertIn("Freigabe nicht erfolgt", w.lines[-1])
        self.assertIn("nicht erreichbar", w.lines[-1])
        self.assertEqual(a.text, w.lines[-1], "the message of the session tells the same")
        self.assertFalse(a.intervention)
        self.assertEqual(w._rel_script, {})

    def test_script_unavailable_counts_as_not_reachable(self):
        w = make()
        w.states[REL] = "unavailable"
        release(w)
        self.assertEqual((w.scripts, w.guard.failed), ([], ["bat"]))

    def test_script_fails_no_setting_changed(self):
        dev = {"kind": "battery", "name": "Marstek", "release_entity_1": MODE, "release_value_1": "manual",
               "release_script": REL, "restore_original": True}
        w = make(dev)
        w.fail.add(REL)
        release(w)
        self.assertEqual(w.calls, [], "a release that did not happen changes nothing")
        self.assertEqual(w._battery_orig, {})
        self.assertEqual(w.guard.failed, ["bat"])
        self.assertIn("Script error", w.lines[-1])

    def test_slow_start_counts_as_started(self):
        w = make()
        w.slow.add(REL)
        release(w)
        self.assertEqual(w.guard.failed, [])
        self.assertIn("bat", w._rel_script)
        release(w)
        self.assertEqual(len(started(w, REL)), 1)

    def test_without_the_field_as_before(self):
        dev = {"kind": "battery", "name": "Akku", "release_entity_1": MODE, "release_value_1": "manual", "off_script": BACK,
               "restore_original": True}
        w = make(dev)
        release(w)
        self.assertEqual((w.scripts, w.calls, w._rel_script), ([], [(MODE, "manual")], {}))
        w.fail.add(BACK)   # 0.16.1: a failing script after taking back is an error of the action (nothing owed)
        with self.assertRaises(RuntimeError):
            restore(w)
        self.assertEqual(w._restore_due, {})


class StateTests(unittest.TestCase):
    def test_script_alone(self):
        w = make()
        self.assertEqual(w._release_state(w.raw_devices["bat"], []), (True, True))
        del w.states[REL]
        self.assertEqual(w._release_state(w.raw_devices["bat"], []), (False, True))
        w.states[REL] = "unavailable"
        self.assertEqual(w._release_state(w.raw_devices["bat"], []), (False, True))

    def test_with_settings_as_before(self):
        dev = {"kind": "battery", "name": "M", "release_entity_1": MODE, "release_value_1": "manual", "release_script": REL}
        w = make(dev)
        pairs = w._battery_pairs(dev)
        self.assertEqual(w._release_state(dev, pairs), (True, True))
        w.states[MODE] = "manual"
        self.assertEqual(w._release_state(dev, pairs), (True, False))
        del w.states[MODE]
        self.assertEqual(w._release_state(dev, pairs), (False, False))

    def test_a_setting_device_ignores_the_field(self):
        dev = {"kind": "setting", "name": "WP", "release_script": REL}
        w = make(dev)
        self.assertEqual(w._release_state(dev, []), (False, False), "as before: nothing to switch")


class OffScriptTests(unittest.TestCase):
    def test_not_reachable_at_the_restore_then_done(self):
        w = make()
        release(w)
        w.states[BACK] = "unavailable"
        restore(w)
        self.assertEqual(started(w, BACK), [])
        self.assertIn(BACK, w._restore_due["bat"])
        self.assertIn("wird nachgeholt", w.lines[-1])
        step(w, T0 + timedelta(minutes=21))
        self.assertEqual(started(w, BACK), [], "still not there")
        w.states[BACK] = "off"
        step(w, T0 + timedelta(minutes=22))
        self.assertEqual(started(w, BACK), [("script", "turn_on", BACK)])
        self.assertEqual(w._restore_due, {})
        self.assertIn("nachgeholt", w.lines[-1])

    def test_the_call_fails_tried_once_a_minute(self):
        w = make()
        release(w)
        w.fail.add(BACK)
        restore(w, T0)
        self.assertEqual(len(started(w, BACK)), 1)
        self.assertIn("Script error", w.lines[-1])
        step(w, T0 + timedelta(seconds=30))
        self.assertEqual(len(started(w, BACK)), 1, "not again within a minute")
        step(w, T0 + timedelta(seconds=70))
        self.assertEqual(len(started(w, BACK)), 2)
        n = len(w.lines)
        step(w, T0 + timedelta(seconds=140))
        self.assertEqual(len(w.lines), n, "a failure told at most every 10 minutes")
        w.fail.clear()
        step(w, T0 + timedelta(seconds=210))
        self.assertEqual(w._restore_due, {})

    def test_a_restart_goes_on(self):
        w = make()
        release(w)
        w.states[BACK] = "unavailable"
        restore(w, T0)
        fresh = make()
        fresh._restore_due = co.load_restore_due(json.loads(json.dumps(w._restore_due)))
        step(fresh, T0 + timedelta(minutes=5))
        self.assertEqual(started(fresh, BACK), [("script", "turn_on", BACK)])
        self.assertEqual(fresh._restore_due, {})

    def test_given_up_after_24_hours(self):
        w = make()
        release(w)
        w.fail.add(BACK)
        restore(w, T0)
        step(w, T0 + timedelta(hours=24, minutes=1))
        self.assertEqual(w._restore_due, {})
        self.assertIn("von Hand", w.lines[-1])
        n = len(started(w, BACK))
        step(w, T0 + timedelta(hours=25))
        self.assertEqual(len(started(w, BACK)), n)

    def test_a_new_release_takes_it_over(self):
        w = make()
        release(w)
        w.states[BACK] = "unavailable"
        restore(w, T0)
        release(w, T0 + timedelta(minutes=5))
        self.assertEqual(w._restore_due, {}, "the release of now ends with its own script after taking back")
        w.states[BACK] = "off"
        restore(w, T0 + timedelta(minutes=30))
        self.assertEqual(len(started(w, BACK)), 1)

    def test_waits_while_the_guard_holds_it_again(self):
        w = make()
        release(w)
        w.states[BACK] = "unavailable"
        restore(w, T0)
        w.states[BACK] = "off"
        w.guard.interventions["bat"] = {"since": T0.isoformat()}
        step(w, T0 + timedelta(minutes=5))
        self.assertEqual(started(w, BACK), [])

    def test_script_field_removed_drops_it(self):
        w = make()
        release(w)
        w.states[BACK] = "unavailable"
        restore(w, T0)
        w.raw_devices["bat"] = {k: v for k, v in w.raw_devices["bat"].items() if k != "off_script"}
        w.states[BACK] = "off"
        step(w, T0 + timedelta(minutes=5))
        self.assertEqual((started(w, BACK), w._restore_due), ([], {}))

    def test_dropped_when_the_field_is_removed_says_so(self):
        # review 3 N2: an owed script that is dropped leaves a line (the battery stays as the script at release left it)
        w = make()
        release(w)
        w.states[BACK] = "unavailable"
        restore(w, T0)
        w.raw_devices["bat"] = {k: v for k, v in w.raw_devices["bat"].items() if k != "release_script"}
        n = len(w.lines)
        step(w, T0 + timedelta(minutes=5))
        self.assertEqual(w._restore_due, {})
        self.assertEqual(len(w.lines), n + 1)
        self.assertIn("nicht mehr nachgeholt", w.lines[-1])
        self.assertIn(BACK, w.lines[-1])
        self.assertIn("Marstek", w.lines[-1])
        self.assertIn("von Hand", w.lines[-1])

    def test_dropped_when_the_device_is_deleted_says_so(self):
        w = make()
        release(w)
        w.states[BACK] = "unavailable"
        restore(w, T0)
        fresh = make()   # after a restart: the name of a deleted device comes from the stored entry
        fresh._restore_due = co.load_restore_due(json.loads(json.dumps(w._restore_due)))
        fresh.raw_devices = {}
        step(fresh, T0 + timedelta(minutes=5))
        self.assertEqual(fresh._restore_due, {})
        self.assertEqual(len(fresh.lines), 1)
        self.assertIn("nicht mehr nachgeholt", fresh.lines[-1])
        self.assertIn("Marstek", fresh.lines[-1])

    def test_a_new_release_takes_it_over_without_that_line(self):
        w = make()
        release(w)
        w.states[BACK] = "unavailable"
        restore(w, T0)
        release(w, T0 + timedelta(minutes=5))
        self.assertFalse(any("nicht mehr nachgeholt" in x for x in w.lines), "taken over, not dropped")

    def test_dropped_settings_still_without_a_line(self):
        # settings that are dropped (set up anew, review A-N4) stay as before: no line
        dev = {"kind": "battery", "name": "Akku", "release_entity_1": MODE, "release_value_1": "manual",
               "restore_original": True}
        w = make(dev)
        w._restore_due = {"bat": {MODE: {"value": "auto", "release": "manual", "since": T0.isoformat(),
                                         "next": T0.isoformat(), "told": T0.isoformat()}}}
        w.raw_devices["bat"] = {**dev, "release_entity_1": "select.other"}
        step(w, T0 + timedelta(minutes=5))
        self.assertEqual((w._restore_due, w.lines), ({}, []))


if __name__ == "__main__":
    unittest.main()
