"""Reserve per quarter hour for Plugwhen (Unreleased): the status sensor shows `predictive`, `paused`, `reserve_plan` (the next 24 hours,
the reserve the guard would apply in each quarter hour with the same `reserve_kw` and the target `effective limit - margin`) and
`reserve_plan_computed_at`. Display only, the control stays as it was. The coordinator itself: tests/install/coord_reserve_plan_test.py."""

from __future__ import annotations

import ast
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import sim  # noqa: F401  (puts the integration folder on sys.path)
from forecast import LoadModel, PlanCache, reserve_kw, reserve_plan, reserve_plan_attributes
from pause import Pause
from erreichbar import Reach
from test_sensor_bilder import NOW as SENSOR_NOW, se, sensor

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
TZ = timezone(timedelta(hours=1))
T0 = datetime(2026, 12, 1, 3, 7, 30, tzinfo=TZ)   # Tuesday; the current quarter hour is 03:00
LIMIT, MARGIN = 10.0, 0.5


def model_0112() -> LoadModel:
    """The user case of 01.12.: a risk window at 04:30 (two quarter hours), high 11.3 kW on a typical 0.3 kW; elsewhere 0.3 kW."""
    m = LoadModel()
    for week in range(5):
        day = datetime(2026, 11, 3, tzinfo=TZ) + timedelta(days=7 * week)   # Tuesdays before
        for q in range(96 * 2):
            t = day + timedelta(minutes=15 * q)
            risky = t.weekday() == 1 and (t.hour, t.minute) in ((4, 30), (4, 45))
            m.add(t, 11.3 if risky and week >= 3 else 0.3)
    return m


def target(_t):
    return LIMIT - MARGIN


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.m = model_0112()
        self.plan = reserve_plan(self.m, T0, target)

    def test_96_quarters_ascending_from_the_current_one(self):
        self.assertEqual(len(self.plan), 96)
        starts = [datetime.fromisoformat(p["start"]) for p in self.plan]
        self.assertEqual(starts[0], datetime(2026, 12, 1, 3, 0, tzinfo=TZ))
        self.assertTrue(all(b - a == timedelta(minutes=15) for a, b in zip(starts, starts[1:])))
        self.assertTrue(all(s.tzinfo is not None for s in starts))
        self.assertEqual(set(self.plan[0]), {"start", "reserve_kw", "target_kw"})

    def test_values_are_those_of_reserve_kw(self):
        for p in self.plan:
            t = datetime.fromisoformat(p["start"])
            self.assertEqual(p["reserve_kw"], reserve_kw(self.m, t, LIMIT - MARGIN)[0], p["start"])
            self.assertIsInstance(p["reserve_kw"], float)
            self.assertEqual(p["target_kw"], 9.5)

    def test_user_case_0112_reserve_in_the_window(self):
        by = {p["start"][11:16]: p["reserve_kw"] for p in self.plan[:12]}
        self.assertEqual(by["04:30"], 3.0)          # spike 11.0 kW, capped at 3 kW like in the control
        self.assertEqual(by["04:45"], 3.0)
        self.assertEqual(by["04:15"], 0.0)          # before the window: the same function gives no reserve there
        self.assertEqual(by["05:00"], 0.0)

    def test_target_follows_the_effective_limit(self):
        """'Use peak already reached' raises the limit: the target follows, the reserve is worked out against it."""
        raised = reserve_plan(self.m, T0, lambda t: 12.0 - MARGIN)
        self.assertTrue(all(p["target_kw"] == 11.5 for p in raised))
        self.assertTrue(all(p["reserve_kw"] == 0.0 for p in raised))   # 11.3 kW is below the raised target

    def test_target_per_quarter_hour(self):
        """A new month in the next 24 hours: each quarter hour gets the target of its own time."""
        late = datetime(2026, 11, 30, 12, 0, tzinfo=TZ)
        plan = reserve_plan(self.m, late, lambda t: (12.0 if t.month == 11 else LIMIT) - MARGIN)
        self.assertEqual(plan[0]["target_kw"], 11.5)
        self.assertEqual(next(p for p in plan if p["start"].startswith("2026-12-01T00:00"))["target_kw"], 9.5)

    def test_over_the_change_of_time(self):
        try:
            from zoneinfo import ZoneInfo
            vienna = ZoneInfo("Europe/Vienna")
        except Exception:  # noqa: BLE001 - no time zone data on this machine
            self.skipTest("no tzdata")
        start = datetime(2027, 3, 28, 1, 50, tzinfo=vienna)
        starts = [datetime.fromisoformat(p["start"]) for p in reserve_plan(self.m, start, target)]
        self.assertEqual(len(starts), 96)
        self.assertTrue(all(b - a == timedelta(minutes=15) for a, b in zip(starts, starts[1:])))
        self.assertIn("03:00:00+02:00", starts[1].isoformat())   # 01:45 +01:00, then 03:00 +02:00

    def test_temperature_and_curve_are_passed_on(self):
        seen = []
        reserve_plan(self.m, T0, target, temp_at=lambda t: seen.append(t) or 5.0)
        self.assertEqual(len(seen), 96)


class AttributeTests(unittest.TestCase):
    def setUp(self):
        self.m = model_0112()
        self.cache = PlanCache()
        self.runs = 0

    def compute(self):
        self.runs += 1
        return reserve_plan(self.m, T0, target)

    def attrs(self, now=T0, predictive=True, paused=False, mode="active", key=(LIMIT, MARGIN, LIMIT)):
        return reserve_plan_attributes(self.cache, now, predictive, paused, mode, key, self.compute)

    def test_shape(self):
        a = self.attrs()
        self.assertEqual(set(a), {"predictive", "paused", "reserve_plan", "reserve_plan_computed_at"})
        self.assertIs(a["predictive"], True)
        self.assertIs(a["paused"], False)
        self.assertEqual(len(a["reserve_plan"]), 96)
        self.assertEqual(datetime.fromisoformat(a["reserve_plan_computed_at"]), T0)

    def test_empty_without_the_switch_in_a_pause_or_not_active(self):
        for kw in ({"predictive": False}, {"paused": True}, {"mode": "observe"}, {"mode": "off"}):
            a = self.attrs(**kw)
            self.assertEqual(a["reserve_plan"], [], kw)
            self.assertIn("reserve_plan_computed_at", a)
        self.assertEqual(self.runs, 0)
        self.assertIs(self.attrs(paused=True)["paused"], True)
        self.assertIs(self.attrs(predictive=False)["predictive"], False)

    def test_cached_within_the_quarter_hour(self):
        self.attrs()
        self.attrs(T0 + timedelta(minutes=7))       # 03:14:30, same inputs
        self.assertEqual(self.runs, 1)
        self.assertEqual(datetime.fromisoformat(self.attrs(T0 + timedelta(minutes=7))["reserve_plan_computed_at"]), T0)

    def test_again_in_the_next_quarter_hour(self):
        self.attrs()
        a = self.attrs(T0 + timedelta(minutes=8))   # 03:15:30
        self.assertEqual(self.runs, 2)
        self.assertEqual(datetime.fromisoformat(a["reserve_plan_computed_at"]), T0 + timedelta(minutes=8))

    def test_again_after_a_change(self):
        self.attrs()
        self.attrs(key=(LIMIT, 0.8, LIMIT))           # margin
        self.attrs(key=(11.0, 0.8, 11.0))             # limit
        self.attrs(key=(11.0, 0.8, 12.0))             # effective limit (paid peak)
        self.assertEqual(self.runs, 4)
        self.attrs(predictive=False)                  # switch off: empty at once
        self.assertEqual(self.attrs(predictive=False)["reserve_plan"], [])
        self.attrs(key=(11.0, 0.8, 12.0))             # on again: computed again
        self.assertEqual(self.runs, 5)
        self.attrs(paused=True)
        self.attrs(key=(11.0, 0.8, 12.0))
        self.attrs(mode="observe")
        self.attrs(key=(11.0, 0.8, 12.0))
        self.assertEqual(self.runs, 7)

    def test_the_list_is_a_copy(self):
        self.attrs()["reserve_plan"].clear()
        self.assertEqual(len(self.attrs()["reserve_plan"]), 96)


def _status_guard(attrs=None):
    w = SimpleNamespace(
        mode="active", pause=Pause(), reach=Reach(), intervention_names=lambda: [], paused_names=lambda: [], pause_linked=lambda: False,
        log_lines=lambda n, today_only=False: [], guard=SimpleNamespace(values={"target_kw": 9.5, "reserve_kw": 0.0, "room_kw": 1.0}),
        limit_info=lambda now: {"limit_kw": 10.0, "effective_limit_kw": 10.0, "limit_note": None},
        notify_hint=lambda: None, grid_age=None, grid_stale=False, grid_source=None, grid_evcc_kw=None, sources_differ=False,
        wallbox_twice=None, configuration=lambda: {}, precaution_info=lambda: [])
    if attrs is not None:
        w.reserve_plan_attrs = lambda now: attrs
    return w


class StatusSensorTests(unittest.TestCase):
    def test_attributes_at_the_status_sensor(self):
        attrs = {"predictive": True, "paused": False, "reserve_plan": [{"start": SENSOR_NOW.isoformat(), "reserve_kw": 0.0, "target_kw": 9.5}],
                 "reserve_plan_computed_at": SENSOR_NOW.isoformat()}
        a = sensor(se.StatusSensor, _status_guard(attrs)).extra_state_attributes
        for k, v in attrs.items():
            self.assertEqual(a[k], v)
        for k in ("target_kw", "limit_kw", "effective_limit_kw", "forecast_reserve_kw", "room_kw", "mode"):   # unchanged
            self.assertIn(k, a)

    def test_not_recorded(self):
        for k in ("reserve_plan", "reserve_plan_computed_at"):
            self.assertIn(k, se.StatusSensor._unrecorded_attributes)
        for k in ("predictive", "paused"):
            self.assertNotIn(k, se.StatusSensor._unrecorded_attributes)

    def test_a_guard_without_it_still_works(self):
        a = sensor(se.StatusSensor, _status_guard()).extra_state_attributes
        self.assertNotIn("reserve_plan", a)

    def test_only_at_the_status_sensor(self):
        tree = ast.parse((PKG / "sensor.py").read_text(encoding="utf-8"))
        users = {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and "reserve_plan" in ast.unparse(n)}
        self.assertEqual(users, {"StatusSensor"})


class ControlUnchangedTests(unittest.TestCase):
    def test_the_cycle_does_not_use_the_plan(self):
        src = (PKG / "coordinator.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        tick = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "_tick")
        self.assertNotIn("reserve_plan", ast.unparse(tick))


if __name__ == "__main__":
    unittest.main()
