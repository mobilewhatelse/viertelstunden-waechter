"""Plugwhen's lowered charging current is not the guard's original (review 01.12.2026, fund 1), in the coordinator: finds the
charge plan sensors of Plugwhen in the entity registry (unique_id ends with `_charge_plan`), reads their attribute `current` only
for devices the guard holds, hands it to the readings, never calls a service at Plugwhen; without an intervention or without
Plugwhen nothing is read. The coordinator's own methods with a fake Home Assistant and the real engine. Needs Home Assistant
installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_plugwhen_original_test.py
"""

from __future__ import annotations

import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter.engine import DeviceConfig, Guard, Reading  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402

T0 = datetime(2027, 1, 5, 1, 20, tzinfo=timezone(timedelta(hours=1)))
CUR = "number.wattpilot_91078174_max_ladestrom"
PLAN = "sensor.egolf_ladeplan_irgendwie"


class Ent:
    def __init__(self, entity_id, unique_id, disabled_by=None):
        self.entity_id, self.unique_id, self.disabled_by = entity_id, unique_id, disabled_by
        self.domain = entity_id.split(".")[0]


class FakeRegistry:
    def __init__(self, test, plugwhen):
        self.ents = {"pw1": plugwhen or []}
        self.asked = 0
        from homeassistant.helpers import entity_registry as er

        self.er = er
        self._old = (er.async_get, er.async_entries_for_config_entry)
        er.async_get = lambda hass: "registry"

        def entries(reg, entry_id):
            self.asked += 1
            return list(self.ents.get(entry_id, []))

        er.async_entries_for_config_entry = entries
        test.addCleanup(self.restore)

    def restore(self):
        self.er.async_get, self.er.async_entries_for_config_entry = self._old


def make(test, plugwhen=True, kind="wallbox"):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    dev = (DeviceConfig(id="wb", name="Wattpilot", kind="wallbox", min_current=6, max_current=16) if kind == "wallbox"
           else DeviceConfig(id="wb", name="Wattpilot", kind="throttle", min_value=6, max_value=16, step=1))
    w.guard = Guard([dev])
    w.raw_devices = {"wb": {"kind": kind, "name": "Wattpilot", ("current_entity" if kind == "wallbox" else "value_entity"): CUR}}
    w.states = {}
    w.service_calls = []
    entries = [types.SimpleNamespace(entry_id="pw1")] if plugwhen else []

    async def async_call(*a, **k):
        w.service_calls.append(a)

    w.hass = types.SimpleNamespace(
        states=types.SimpleNamespace(get=lambda eid: w.states.get(eid)),
        services=types.SimpleNamespace(async_call=async_call),
        config_entries=types.SimpleNamespace(async_entries=lambda domain: entries if domain == "plugwhen" else []))
    w.reg = FakeRegistry(test, [Ent("sensor.egolf_need", "s1_need_charge"), Ent(PLAN, "s1_charge_plan"),
                                Ent("sensor.zoe_ladeplan", "s2_charge_plan", disabled_by="user")] if plugwhen else None)
    return w


def plan(w, written=10, orig=16, until=T0 + timedelta(minutes=10), why="foreign", entity=CUR):
    w.states[PLAN] = types.SimpleNamespace(state="planned", attributes={
        "windows": [], "current": {"entity": entity, "written_a": written, "orig_a": orig,
                                   "window_until": until.isoformat() if until else None, "why": why}})


def throttled(w, orig=10):
    if w.raw_devices["wb"]["kind"] == "wallbox":
        w.guard.interventions["wb"] = {"since": T0.isoformat(), "orig_current": orig, "orig_phase": None, "one_phase": False,
                                       "switched": False, "phases": 3}
    else:
        w.guard.interventions["wb"] = {"since": T0.isoformat(), "orig_value": float(orig)}


class NowPatch(unittest.TestCase):
    def setUp(self):
        self._now = co.dt_util.now
        self.now = T0
        co.dt_util.now = lambda: self.now

    def tearDown(self):
        co.dt_util.now = self._now


class HintTests(NowPatch):
    def hinted(self, w, kind="wallbox"):
        out = {"wb": Reading(current_a=7, power_w=4830.0, phases=3) if kind == "wallbox" else Reading(value=7.0)}
        w._outer_hints(out)
        return out["wb"]

    def test_wallbox_held_by_the_guard_gets_plugwhens_value(self):
        w = make(self)
        throttled(w)
        plan(w)
        r = self.hinted(w)
        self.assertEqual((r.outer_set, r.outer_orig, r.outer_hold), (10.0, 16.0, True))
        self.assertEqual(w.service_calls, [])

    def test_throttle_with_the_number_too(self):
        w = make(self, kind="throttle")
        throttled(w)
        plan(w, until=T0 - timedelta(minutes=1), why="restore_pending")   # review 2: "foreign" holds (a state of a running window)
        r = self.hinted(w, "throttle")
        self.assertEqual((r.outer_set, r.outer_orig, r.outer_hold), (10.0, 16.0, False))

    def test_nothing_read_without_an_intervention(self):
        w = make(self)
        plan(w)
        r = self.hinted(w)
        self.assertEqual((r.outer_set, r.outer_orig, r.outer_hold), (None, None, False))
        self.assertEqual(w.reg.asked, 0, "no registry lookup while the guard holds nothing")

    def test_without_plugwhen_nothing(self):
        w = make(self, plugwhen=False)
        throttled(w)
        r = self.hinted(w)
        self.assertEqual((r.outer_set, r.outer_orig), (None, None))

    def test_another_entity_nothing(self):
        w = make(self)
        throttled(w)
        plan(w, entity="number.other_wallbox")
        self.assertIsNone(self.hinted(w).outer_set)

    def test_looked_up_again_only_every_10_minutes(self):
        w = make(self)
        throttled(w)
        plan(w)
        self.hinted(w)
        self.now = T0 + timedelta(minutes=5)
        self.hinted(w)
        self.assertEqual(w.reg.asked, 1)
        self.now = T0 + timedelta(minutes=11)
        self.hinted(w)
        self.assertEqual(w.reg.asked, 2)

    def test_readings_hand_the_hint_on(self):
        w = make(self)
        w.raw_devices = {}
        seen = []
        w._outer_hints = lambda out: seen.append(out)
        self.assertEqual(w._readings(), {})
        self.assertEqual(seen, [{}])

    def test_an_error_never_stops_the_cycle(self):
        w = make(self)
        throttled(w)
        w.hass.states = None   # anything broken
        self.assertIsNone(self.hinted(w).outer_set)


class CycleTests(NowPatch):
    """The real engine with the hints of the coordinator: 01:20 throttled from Plugwhen's 10 A, after the window back to 16 A,
    also when Plugwhen has forgotten its value meanwhile."""

    def test_after_the_window_back_to_plugwhens_original(self):
        w = make(self)
        throttled(w)
        plan(w)
        out = {"wb": Reading(current_a=7, power_w=4830.0, phases=3)}
        w._outer_hints(out)
        w.guard.step(T0, None, None, out, 10.0, 0.5, True)   # reads the hint only
        self.assertEqual(w.guard.interventions["wb"]["orig_outer"], 16.0)
        del w.states[PLAN]                                   # Plugwhen dropped its value
        self.now = T0 + timedelta(hours=7)
        out = {"wb": Reading(current_a=7, power_w=4830.0, phases=3)}
        w._outer_hints(out)
        acts = w.guard._wb_release(w.guard.devices["wb"], out["wb"], 10.0, self.now, False)
        self.assertEqual([a.value for a in acts if a.kind == "set_current"], [16])

    def test_plugwhens_sensor_gone_in_its_window_holds(self):
        # review 2 (01.12.2026), guard fund 1: a restart or a reload of Plugwhen at 01:22, its window runs to 01:30; the sensor is
        # unavailable without attributes until Plugwhen's first run. Before: 16 A in the window (with force at once)
        w = make(self)
        throttled(w)
        plan(w)
        out = {"wb": Reading(current_a=7, power_w=4830.0, phases=3)}
        w._outer_hints(out)
        w.guard.step(T0, None, None, out, 10.0, 0.5, True)
        self.assertEqual(w.guard.interventions["wb"]["outer_until"], (T0 + timedelta(minutes=10)).isoformat())
        w.states[PLAN] = types.SimpleNamespace(state="unavailable", attributes={})
        for force in (False, True):
            self.now = T0 + timedelta(minutes=2)
            out = {"wb": Reading(current_a=7, power_w=4830.0, phases=3)}
            w._outer_hints(out)
            iv = dict(w.guard.interventions["wb"])
            acts = w.guard._wb_release(w.guard.devices["wb"], out["wb"], 10.0, self.now, force)
            self.assertEqual([a.value for a in acts if a.kind == "set_current"], [10], force)
            w.guard.interventions["wb"] = iv
        self.now = T0 + timedelta(minutes=11)
        out = {"wb": Reading(current_a=7, power_w=4830.0, phases=3)}
        w._outer_hints(out)
        acts = w.guard._wb_release(w.guard.devices["wb"], out["wb"], 10.0, self.now, False)
        self.assertEqual([a.value for a in acts if a.kind == "set_current"], [16])

    def test_in_the_window_back_only_to_plugwhens_value(self):
        w = make(self)
        throttled(w)
        plan(w)
        out = {"wb": Reading(current_a=7, power_w=4830.0, phases=3)}
        w._outer_hints(out)
        acts = w.guard._wb_release(w.guard.devices["wb"], out["wb"], 10.0, T0, False)
        self.assertEqual([a.value for a in acts if a.kind == "set_current"], [10])

    def test_without_plugwhen_as_before(self):
        w = make(self, plugwhen=False)
        throttled(w)
        out = {"wb": Reading(current_a=7, power_w=4830.0, phases=3)}
        w._outer_hints(out)
        acts = w.guard._wb_release(w.guard.devices["wb"], out["wb"], 10.0, T0, False)
        self.assertEqual([a.value for a in acts if a.kind == "set_current"], [10])
        self.assertNotIn("wb", w.guard.interventions)


if __name__ == "__main__":
    unittest.main()
