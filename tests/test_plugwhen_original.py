"""Plugwhen's lowered charging current never becomes the guard's original for good (review 01.12.2026, fund 1):
python -m unittest discover -s tests

Plugwhen lowers the charging current to its planned power in a grid window (16 A -> 10 A) and gives its original back at the end.
When the guard throttles in that window (10 A -> 7 A), it took 10 A as its original and gave back only to 10 A; if Plugwhen had
already forgotten its value, 10 A stayed on the wallbox. Now the guard reads Plugwhen's attribute `current` of the charge plan
sensor (entity, written_a, orig_a, window_until, why): while Plugwhen's window runs it gives back to Plugwhen's value as before,
afterwards up to Plugwhen's original. Without Plugwhen (no hint) everything stays as it was.
"""

from __future__ import annotations

import unittest
from datetime import timedelta

from sim import START, engine
import plugwhen_original as po

D, R = engine.DeviceConfig, engine.Reading
LATER = START + timedelta(minutes=30)
EID = "number.wattpilot_max_ladestrom"


def wallbox_guard(orig=10):
    guard = engine.Guard([D(id="wb", name="Wattpilot", kind="wallbox", priority=1, min_current=6, max_current=16)])
    guard.load({"interventions": {"wb": {"since": START.isoformat(), "orig_current": orig, "orig_phase": None,
                                         "one_phase": False, "switched": False, "phases": 3}}})
    return guard


def wb(cur=7, power_w=None, **hint):
    return R(power_w=cur * 690.0 if power_w is None else power_w, current_a=cur, phases=3, **hint)


def adopt(guard, rd):
    """One cycle without a grid value: only reads the hints (returns before anything is decided)."""
    guard.step(LATER, None, None, rd, 10.0, 0.5, True)


def amps(acts):
    return [a.value for a in acts if a.kind == "set_current"]


class WallboxWithPlugwhen(unittest.TestCase):
    def test_while_plugwhens_window_runs_back_only_to_its_value(self):
        guard = wallbox_guard()
        acts = guard._wb_release(guard.devices["wb"], wb(outer_set=10, outer_orig=16, outer_hold=True), 10.0, LATER, False)
        self.assertEqual(amps(acts), [10])
        self.assertNotIn("wb", guard.interventions)   # as before: Plugwhen gives back its own original at the window's end

    def test_after_plugwhens_window_back_to_its_original(self):
        guard = wallbox_guard()
        acts = guard._wb_release(guard.devices["wb"], wb(outer_set=10, outer_orig=16, outer_hold=False), 10.0, LATER, False)
        self.assertEqual(amps(acts), [16])
        self.assertNotIn("wb", guard.interventions)

    def test_stepwise_after_the_window_does_not_stop_at_plugwhens_value(self):
        guard = wallbox_guard()
        dev = guard.devices["wb"]
        acts = guard._wb_release(dev, wb(7, outer_set=10, outer_orig=16), 2.3, LATER, False)   # (2.3 - 0.15) / 0.69 = 3 A
        self.assertEqual(amps(acts), [10])
        self.assertIn("wb", guard.interventions, "10 A is Plugwhen's value, not the original")
        acts = guard._wb_release(dev, wb(10, outer_set=10, outer_orig=16), 10.0, LATER + timedelta(minutes=5), False)
        self.assertEqual(amps(acts), [16])
        self.assertNotIn("wb", guard.interventions)

    def test_kept_when_plugwhen_has_forgotten_its_value(self):
        guard = wallbox_guard()
        adopt(guard, {"wb": wb(outer_set=10, outer_orig=16, outer_hold=True, outer_until=START)})   # a give-back waits
        self.assertEqual(guard.interventions["wb"].get("orig_outer"), 16)
        self.assertEqual(guard.to_dict()["interventions"]["wb"]["orig_outer"], 16)   # stored with the intervention
        acts = guard._wb_release(guard.devices["wb"], wb(), 10.0, LATER, False)       # no hint any more (Plugwhen dropped it)
        self.assertEqual(amps(acts), [16])

    def test_survives_a_restart(self):
        guard = wallbox_guard()
        adopt(guard, {"wb": wb(outer_set=10, outer_orig=16, outer_hold=True, outer_until=START)})
        again = engine.Guard([D(id="wb", name="Wattpilot", kind="wallbox", priority=1, min_current=6, max_current=16)])
        again.load(guard.to_dict())
        acts = again.release_all(LATER, {"wb": wb()}, "Neustart")
        self.assertEqual(amps(acts), [16])

    def test_given_back_at_once_while_not_charging(self):
        for hold, want in ((True, 10), (False, 16)):
            guard = wallbox_guard()
            acts = guard._wb_release(guard.devices["wb"], wb(7, power_w=0.0, outer_set=10, outer_orig=16, outer_hold=hold),
                                     -1.0, LATER, False)
            self.assertEqual(amps(acts), [want], hold)

    def test_force_after_the_window(self):
        guard = wallbox_guard()
        acts = guard._wb_release(guard.devices["wb"], wb(outer_set=10, outer_orig=16), 0.0, LATER, True)
        self.assertEqual(amps(acts), [16])

    def test_without_the_hint_held_until_the_stored_window_end(self):
        # review 2 (01.12.2026), guard fund 1: a restart of HA or a reload of Plugwhen in Plugwhen's window - the attribute is empty
        # until Plugwhen's first run. Before, no hint counted as "window over": 16 A in the window (with force at once)
        for force in (False, True):
            guard = wallbox_guard()
            adopt(guard, {"wb": wb(outer_set=10, outer_orig=16, outer_hold=True, outer_until=LATER + timedelta(minutes=30))})
            self.assertEqual(guard.interventions["wb"]["outer_until"], (LATER + timedelta(minutes=30)).isoformat())
            acts = guard._wb_release(guard.devices["wb"], wb(), 10.0, LATER + timedelta(minutes=5), force)
            self.assertEqual(amps(acts), [10], force)
            guard = wallbox_guard()
            adopt(guard, {"wb": wb(outer_set=10, outer_orig=16, outer_hold=True, outer_until=LATER + timedelta(minutes=30))})
            acts = guard._wb_release(guard.devices["wb"], wb(), 10.0, LATER + timedelta(minutes=31), force)
            self.assertEqual(amps(acts), [16], force)

    def test_without_the_hint_and_without_a_stored_end_held(self):
        guard = wallbox_guard()   # an intervention stored before the window's end was kept: Plugwhen's value, as before 0.16.1
        guard.interventions["wb"]["orig_outer"] = 16.0
        for force in (False, True):
            self.assertEqual(amps(guard._wb_release(guard.devices["wb"], wb(), 10.0, LATER, force)), [10], force)
            guard = wallbox_guard()
            guard.interventions["wb"]["orig_outer"] = 16.0

    def test_never_above_the_wallbox_maximum(self):
        guard = wallbox_guard()
        acts = guard._wb_release(guard.devices["wb"], wb(outer_set=10, outer_orig=32), 20.0, LATER, False)
        self.assertEqual(amps(acts), [16])

    def test_not_plugwhens_value_nothing_taken(self):
        guard = wallbox_guard(orig=12)   # the guard began at 12 A, Plugwhen wrote 10 A: not Plugwhen's value
        adopt(guard, {"wb": wb(outer_set=10, outer_orig=16, outer_hold=False)})
        self.assertNotIn("orig_outer", guard.interventions["wb"])
        acts = guard._wb_release(guard.devices["wb"], wb(outer_set=10, outer_orig=16), 10.0, LATER, False)
        self.assertEqual(amps(acts), [12])

    def test_an_original_not_above_plugwhens_value_is_not_taken(self):
        guard = wallbox_guard()
        adopt(guard, {"wb": wb(outer_set=10, outer_orig=10, outer_hold=False)})
        self.assertNotIn("orig_outer", guard.interventions["wb"])


class WallboxWithoutPlugwhen(unittest.TestCase):
    def test_back_to_the_value_at_the_start_as_before(self):
        guard = wallbox_guard()
        adopt(guard, {"wb": wb()})
        self.assertNotIn("orig_outer", guard.interventions["wb"])
        self.assertEqual(amps(guard._wb_release(guard.devices["wb"], wb(), 10.0, LATER, False)), [10])
        self.assertNotIn("wb", guard.interventions)

    def test_reading_without_hint_fields(self):
        r = R()
        self.assertEqual((r.outer_set, r.outer_orig, r.outer_hold), (None, None, False))


class ThrottleWithPlugwhen(unittest.TestCase):
    def guard(self):
        guard = engine.Guard([D(id="thr", name="Ladestrom", kind="throttle", priority=1, min_value=6, max_value=16, step=1)])
        guard.load({"interventions": {"thr": {"since": START.isoformat(), "orig_value": 10.0}}})
        return guard

    def test_while_plugwhens_window_runs_back_only_to_its_value(self):
        guard = self.guard()
        acts = guard._thr_release(guard.devices["thr"], R(value=10.0, outer_set=10, outer_orig=16, outer_hold=True), 5.0,
                                  LATER, False)
        self.assertNotIn("thr", guard.interventions)
        self.assertEqual([a.kind for a in acts], ["log"])

    def test_after_the_window_on_up_to_the_original(self):
        guard = self.guard()
        dev = guard.devices["thr"]
        acts = guard._thr_release(dev, R(value=10.0, outer_set=10, outer_orig=16, outer_until=START), 5.0, LATER, False)
        self.assertEqual([a.value for a in acts if a.kind == "set_value"], [11.0])
        self.assertIn("thr", guard.interventions)
        acts = guard._thr_release(dev, R(value=15.0), 5.0, LATER + timedelta(minutes=10), False)   # Plugwhen forgot it meanwhile
        self.assertEqual([a.value for a in acts if a.kind == "set_value"], [16.0])
        self.assertNotIn("thr", guard.interventions)

    def test_force_after_the_window(self):
        guard = self.guard()
        acts = guard._thr_release(guard.devices["thr"], R(value=7.0, outer_set=10, outer_orig=16), 0.0, LATER, True)
        self.assertEqual([a.value for a in acts if a.kind == "set_value"], [16.0])

    def test_without_plugwhen_as_before(self):
        guard = self.guard()
        acts = guard._thr_release(guard.devices["thr"], R(value=7.0), 0.0, LATER, True)
        self.assertEqual([a.value for a in acts if a.kind == "set_value"], [10.0])


class Hint(unittest.TestCase):
    NOW = START

    def attrs(self, **kw):
        cur = {"entity": EID, "written_a": 10, "orig_a": 16, "window_until": (START + timedelta(minutes=30)).isoformat(),
               "why": "foreign"}
        cur.update(kw)
        return {"current": cur, "windows": []}

    def test_window_runs(self):
        self.assertEqual(po.hint([self.attrs()], EID, self.NOW), (10.0, 16.0, True))

    def test_window_over_or_give_back_waiting(self):
        self.assertEqual(po.hint([self.attrs(window_until=(START - timedelta(minutes=1)).isoformat(), why="unreachable")], EID,
                                 self.NOW), (10.0, 16.0, False))
        self.assertEqual(po.hint([self.attrs(why="restore_pending")], EID, self.NOW), (10.0, 16.0, False))

    def test_the_states_of_a_running_window_always_hold(self):
        # review 2 (01.12.2026), guard fund 2: Plugwhen showed the old window's end in a new window (a give-back still waited)
        old = (START - timedelta(minutes=30)).isoformat()
        for why in ("set", "same", "too_soon", "waiting", "foreign", "below_max"):
            self.assertEqual(po.hint([self.attrs(window_until=old, why=why)], EID, self.NOW), (10.0, 16.0, True), why)

    def test_the_window_end_with_the_hint(self):
        until = START + timedelta(minutes=30)
        self.assertEqual(po.hint([self.attrs()], EID, self.NOW, with_until=True), (10.0, 16.0, True, until))
        self.assertEqual(po.hint([self.attrs(window_until=None)], EID, self.NOW, with_until=True), (10.0, 16.0, True, None))

    def test_no_window_end_known_counts_as_running(self):
        self.assertEqual(po.hint([self.attrs(window_until=None, why="set")], EID, self.NOW), (10.0, 16.0, True))

    def test_list_entries_as_text(self):
        self.assertEqual(po.hint([self.attrs(written_a="10 A", orig_a="16A")], EID, self.NOW), (10.0, 16.0, True))

    def test_nothing_usable(self):
        for attrs in ({}, {"current": None}, {"current": "x"}, self.attrs(entity="number.other"), self.attrs(written_a=None),
                      self.attrs(orig_a=None), self.attrs(orig_a="viel")):
            self.assertIsNone(po.hint([attrs], EID, self.NOW), attrs)
        self.assertIsNone(po.hint([self.attrs()], None, self.NOW))
        self.assertIsNone(po.hint([None, 5], EID, self.NOW))

    def test_the_car_at_this_wallbox_of_several(self):
        other = self.attrs(entity="number.other", written_a=8)
        self.assertEqual(po.hint([other, self.attrs()], EID, self.NOW), (10.0, 16.0, True))

    def test_find_plans(self):
        rows = [("sensor.egolf_ladeplan", "sensor", "sub1_charge_plan", False),
                ("sensor.egolf_need", "sensor", "sub1_need_charge", False),
                ("sensor.zoe_ladeplan", "sensor", "sub2_charge_plan", True),
                ("select.x", "select", "sub1_charge_plan", False),
                ("sensor.ohne", "sensor", None, False)]
        self.assertEqual(po.find_plans(rows), ["sensor.egolf_ladeplan"])


if __name__ == "__main__":
    unittest.main()
