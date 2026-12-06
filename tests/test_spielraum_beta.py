"""0.16.2 (Beta, default off): *Use the saved budget of the quarter hour* (concept 0.16.2 a, test cases a 1-10).

Off: exactly 0.16.1, action for action against the trace of the engine of 0.16.1 (tests/fixtures/spielraum_0161.json, made with
tests/spielraum_szenarien.py). On: only the raising of a wallbox or throttle may use what was saved earlier in the quarter hour,
minus a fixed cushion of 0.1 kWh, with at least 3 minutes left, never after a restart without the counter, a gap in the readings,
with the forecast reserve, an unconfirmed command or a slow wallbox. Offline, no Home Assistant needed."""

from __future__ import annotations

import json
import unittest
from datetime import timedelta
from pathlib import Path

import spielraum_szenarien as sz
from sim import START, engine

TRACE = json.loads((Path(__file__).resolve().parent / "fixtures" / "spielraum_0161.json").read_text(encoding="utf-8"))["cases"]


def over(quarters, limit=10.0):
    return sum(1 for q in quarters if q > limit + 0.005)


class OffIsTheBehaviourOf0161(unittest.TestCase):
    def test_a1_every_case_action_for_action(self):
        for name, kw in sz.CASES.items():
            acts, quarters, guard = sz.run(engine, start=START, **kw)
            self.assertEqual(acts, TRACE[name]["actions"], name)
            self.assertEqual(quarters, TRACE[name]["quarters"], name)
            self.assertNotIn("budget_extra_kw", guard.values, name)

    def test_default_is_off(self):
        self.assertFalse(engine.Guard([]).use_saved_budget)


class CapTests(unittest.TestCase):
    def test_cap_with_the_cushion(self):
        cap = engine.saved_budget_cap
        # nothing saved: the target
        self.assertEqual(cap(9.8, 9.8, 0.1), 9.8)
        self.assertEqual(cap(9.5, 9.8, 0.1), 9.8)
        # a5: saved 0.1 kWh or less over the rest: no extra
        self.assertEqual(cap(9.8 + 0.1 / 0.1, 9.8, 0.1), 9.8)
        self.assertEqual(cap(9.8 + 0.09 / 0.1, 9.8, 0.1), 9.8)
        # 0.3 kWh saved over 6 minutes (0.1 h): 0.2 kWh usable = +2 kW
        self.assertAlmostEqual(cap(9.8 + 3.0, 9.8, 0.1), 11.8)


class OnTests(unittest.TestCase):
    def test_a3_uses_the_saved_budget_for_the_wallbox_and_says_so(self):
        off, q_off, _ = sz.run(engine, start=START, name="early")
        on, q_on, g = sz.run(engine, start=START, name="early", saved_budget=True)
        self.assertNotEqual(off, on)
        self.assertTrue(any("saved budget" in a for a in on), on)
        self.assertGreaterEqual(sum(q_on), sum(q_off), "more charged on average")

    def test_a9_switches_alone_are_not_affected(self):
        off, _, _ = sz.run(engine, start=START, **sz.CASES["switch_only"])
        on, _, _ = sz.run(engine, start=START, saved_budget=True, **sz.CASES["switch_only"])
        self.assertEqual(off, on)

    def test_a10_with_a_forecast_reserve_no_extra(self):
        off, _, _ = sz.run(engine, start=START, **sz.CASES["reserve"])
        on, _, _ = sz.run(engine, start=START, saved_budget=True, **sz.CASES["reserve"])
        self.assertEqual(off, on)

    def test_slow_wallbox_no_extra(self):
        for case in ("jump_slow", "cycle_slow"):
            off, _, _ = sz.run(engine, start=START, **sz.CASES[case])
            on, _, _ = sz.run(engine, start=START, saved_budget=True, **sz.CASES[case])
            self.assertEqual(off, on, case)

    def test_unknown_interval_counts_as_slow(self):
        """Review A1 (06.12.2026): an interval not measured yet (after a start, without a power sensor, always with evcc) is
        treated like a slow one: never the saved budget, action for action as with the switch off."""
        for case in ("jump", "jump_slow", "cycle", "cycle_slow", "early"):
            off, _, _ = sz.run(engine, start=START, gap_known=False, **sz.CASES[case])
            on, _, g = sz.run(engine, start=START, saved_budget=True, gap_known=False, **sz.CASES[case])
            self.assertEqual(off, on, case)
            self.assertEqual(g.values.get("budget_extra_kw"), 0.0, case)

    def test_a8_load_jump_at_minute_12_not_more_often_over_the_limit(self):
        _, q_off, _ = sz.run(engine, start=START, name="jump", minutes=8 * 60)
        _, q_on, _ = sz.run(engine, start=START, name="jump", minutes=8 * 60, saved_budget=True)
        self.assertLessEqual(over(q_on), over(q_off), (q_on, q_off))


class GuardTests(unittest.TestCase):
    """The rules of the extra, one step at a time."""

    def guard(self):
        g = engine.Guard([engine.DeviceConfig(id="wb", name="Wallbox", kind="wallbox", priority=1)], lang="en")
        g.use_saved_budget = True
        return g

    def drive(self, g, minutes, kw, start=START, counter=1000.0, gap=None, power_gap_s=10.0):
        t = start
        for i in range(int(minutes * 3)):
            now = start + timedelta(seconds=20 * i)
            missing = gap is not None and gap[0] <= i / 3 < gap[1]
            counter += kw * 20 / 3600
            g.step(now, None if missing else kw, None if missing else counter,
                   {"wb": engine.Reading(power_w=1000.0, current_a=8, phases=3, power_gap_s=power_gap_s)}, 10.0, 0.2, True)
            t = now
        return t, counter

    def test_extra_with_saved_budget_and_enough_time(self):
        g = self.guard()
        self.drive(g, 8, 2.0)                       # 8 minutes at 2 kW of a 9.8 kW target: much saved
        self.assertGreater(g.values.get("budget_extra_kw", 0.0), 0.5)

    def test_unknown_interval_no_extra(self):
        """Review A1: power_gap_s None (not measured yet, no power sensor, evcc) is no fast wallbox."""
        g = self.guard()
        self.drive(g, 8, 2.0, power_gap_s=None)
        self.assertEqual(g.values.get("budget_extra_kw"), 0.0)

    def test_evcc_loadpoint_never_gets_the_extra(self):
        """Review A1, the field case (two wallboxes over evcc): the coordinator never measures the interval of an evcc
        loadpoint, so its reading has power_gap_s None - also as the kind evcc itself."""
        for kind in ("wallbox", "evcc"):
            g = engine.Guard([engine.DeviceConfig(id="wb", name="Wallbox", kind=kind, priority=1)], lang="en")
            g.use_saved_budget = True
            self.drive(g, 8, 2.0, power_gap_s=None)
            self.assertEqual(g.values.get("budget_extra_kw"), 0.0, kind)
        coord = (Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "coordinator.py").read_text(
            encoding="utf-8")
        self.assertRegex(coord, r"if kind != KIND_EVCC:\s+r\.power_gap_s = self\._power_gap\(")

    def test_slow_wallbox_measured_no_extra(self):
        g = self.guard()
        self.drive(g, 8, 2.0, power_gap_s=60.0)
        self.assertEqual(g.values.get("budget_extra_kw"), 0.0)

    def test_a2_nothing_saved_no_extra(self):
        for kw in (9.8, 11.0):   # at the target from the start, or above it: allowed is never above the target
            g = self.guard()
            self.drive(g, 8, kw)
            self.assertEqual(g.values.get("budget_extra_kw"), 0.0, kw)

    def test_a4_no_extra_in_the_last_3_minutes(self):
        g = self.guard()
        self.drive(g, 12.7, 2.0)
        self.assertEqual(g.values.get("budget_extra_kw"), 0.0)

    def test_a6_not_after_a_restart_without_the_counter(self):
        g = self.guard()
        g.resume_quarter({"quarter": START.isoformat(), "energy_kwh": 0.1, "saved_kwh": 0.0, "counter_at_q": None,
                          "at": START.isoformat(), "estimated": True})
        self.drive(g, 8, 2.0, start=START + timedelta(minutes=0, seconds=20))
        self.assertEqual(g.values.get("budget_extra_kw"), 0.0)

    def test_a6_after_a_restart_with_the_counter_it_goes_on(self):
        g = self.guard()
        _, counter = self.drive(g, 3, 2.0)
        saved = g.quarter_state()
        fresh = self.guard()
        fresh.resume_quarter(saved)
        self.drive(fresh, 5, 2.0, start=START + timedelta(minutes=3), counter=counter)
        self.assertGreater(fresh.values.get("budget_extra_kw", 0.0), 0.5)

    def test_a7_no_extra_after_a_gap_in_the_readings_until_the_next_quarter(self):
        g = self.guard()
        _, counter = self.drive(g, 8, 2.0, gap=(2.0, 2.7))
        self.assertEqual(g.values.get("budget_extra_kw"), 0.0)
        _, counter = self.drive(g, 7, 2.0, start=START + timedelta(minutes=8), counter=counter)
        self.drive(g, 8, 2.0, start=START + timedelta(minutes=15), counter=counter)
        self.assertGreater(g.values.get("budget_extra_kw", 0.0), 0.5)

    def test_off_never_shows_the_value(self):
        g = self.guard()
        g.use_saved_budget = False
        self.drive(g, 8, 2.0)
        self.assertNotIn("budget_extra_kw", g.values)



class WiringTests(unittest.TestCase):
    """The switch in the integration (read from the source: switch.py and coordinator.py need Home Assistant)."""

    def test_switch_off_by_default_named_beta_with_the_risk_in_every_language(self):
        pkg = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
        self.assertIn('OffByDefaultSwitch(w, "saved_budget", "saved_budget"', (pkg / "switch.py").read_text(encoding="utf-8"))
        coord = (pkg / "coordinator.py").read_text(encoding="utf-8")
        self.assertIn("self.saved_budget = False", coord)
        self.assertIn("self.guard.use_saved_budget = bool(self.saved_budget)", coord)
        for f in ("strings.json", "translations/de.json", "translations/en.json"):
            name = json.loads((pkg / f).read_text(encoding="utf-8"))["entity"]["switch"]["saved_budget"]["name"]
            self.assertIn("Beta", name, f)
            self.assertTrue("Risiko" in name or "risk" in name, f)
        self.assertIn('if getattr(w, "saved_budget", False) else {}', (pkg / "sensor.py").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
