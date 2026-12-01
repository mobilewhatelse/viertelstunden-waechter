"""Reserve per quarter hour for Plugwhen (Unreleased) in the coordinator: `reserve_plan_attrs` with the guard's own model, limit,
margin, pause and switch, and the status sensor with Home Assistant. Needs Home Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_reserve_plan_test.py
"""

from __future__ import annotations

import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter import sensor as se  # noqa: E402
from custom_components.viertelstunden_waechter.erreichbar import Reach  # noqa: E402
from custom_components.viertelstunden_waechter.forecast import LoadModel, WeatherCurve, reserve_kw  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402
from custom_components.viertelstunden_waechter.pause import Pause  # noqa: E402

TZ = timezone(timedelta(hours=1))
T0 = datetime(2026, 12, 1, 3, 7, tzinfo=TZ)


def model() -> LoadModel:
    m = LoadModel()
    for week in range(5):
        for q in range(96):
            t = datetime(2026, 11, 3, tzinfo=TZ) + timedelta(days=7 * week, minutes=15 * q)
            m.add(t, 11.3 if (t.hour, t.minute) in ((4, 30), (4, 45)) and week >= 3 else 0.3)
    return m


def make(**kw):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    w.hass = types.SimpleNamespace(config=types.SimpleNamespace(language="de"))
    w.mode, w.predictive, w.pause, w.reach = "active", True, Pause(), Reach()
    w.limit_kw, w.margin_kw, w.paid_peak, w.months = 10.0, 0.5, True, {}
    w.forecast_enabled, w.weather_enabled = True, False
    w.model, w.wb_model, w.curve = model(), LoadModel(), WeatherCurve()
    w._wx_hourly, w._wx_daily = {}, {}
    w._car_may_charge = lambda: False
    w.cfg = {}
    for k, v in kw.items():
        setattr(w, k, v)
    return w


class CoordinatorTests(unittest.TestCase):
    def test_plan_with_the_guards_inputs(self):
        w = make()
        a = w.reserve_plan_attrs(T0)
        self.assertIs(a["predictive"], True)
        self.assertIs(a["paused"], False)
        plan = a["reserve_plan"]
        self.assertEqual(len(plan), 96)
        self.assertEqual(plan[0]["start"], "2026-12-01T03:00:00+01:00")
        for p in plan:
            t = datetime.fromisoformat(p["start"])
            self.assertEqual(p["reserve_kw"], reserve_kw(w._view_now(), t, w.effective_limit(t) - w.margin_kw)[0])
            self.assertEqual(p["target_kw"], 9.5)
        self.assertEqual(plan[6]["reserve_kw"], 3.0)   # 04:30
        self.assertEqual(a["reserve_plan_computed_at"], T0.isoformat())

    def test_paid_peak_raises_the_target(self):
        w = make(months={"2026-12": {"kw": 12.0}})
        plan = w.reserve_plan_attrs(T0)["reserve_plan"]
        self.assertTrue(all(p["target_kw"] == 11.5 for p in plan))
        self.assertTrue(all(p["reserve_kw"] == 0.0 for p in plan))

    def test_pause_empties_the_list(self):
        w = make()
        self.assertEqual(len(w.reserve_plan_attrs(T0)["reserve_plan"]), 96)
        w.pause.start(T0, "2h")
        a = w.reserve_plan_attrs(T0 + timedelta(minutes=1))
        self.assertEqual(a["reserve_plan"], [])
        self.assertIs(a["paused"], True)
        w.pause.cancel(T0 + timedelta(minutes=2))
        self.assertEqual(len(w.reserve_plan_attrs(T0 + timedelta(minutes=2))["reserve_plan"]), 96)

    def test_switch_and_mode(self):
        self.assertEqual(make(predictive=False).reserve_plan_attrs(T0)["reserve_plan"], [])
        self.assertEqual(make(mode="observe").reserve_plan_attrs(T0)["reserve_plan"], [])
        self.assertEqual(make(mode="off").reserve_plan_attrs(T0)["reserve_plan"], [])

    def test_an_active_lock_empties_the_list(self):
        # review 2 (01.12.2026), guard review fund 5: with the lock on the guard does not act in the mode active, so no reserve
        # applies - before, Plugwhen got a reserve and planned more carefully than needed
        lock = "input_boolean.alter_waechter"
        w = make(cfg={co.CONF_LOCK: lock})
        states = {lock: types.SimpleNamespace(state="on", attributes={})}
        w.hass = types.SimpleNamespace(config=w.hass.config, states=types.SimpleNamespace(get=states.get))
        self.assertEqual(w.reserve_plan_attrs(T0)["reserve_plan"], [])
        states[lock] = types.SimpleNamespace(state="off", attributes={})
        self.assertEqual(len(w.reserve_plan_attrs(T0 + timedelta(minutes=1))["reserve_plan"]), 96)

    def test_without_the_load_forecast_no_reserve(self):
        plan = make(forecast_enabled=False).reserve_plan_attrs(T0)["reserve_plan"]
        self.assertEqual(len(plan), 96)
        self.assertTrue(all(p["reserve_kw"] == 0.0 for p in plan))

    def test_cached_and_computed_again_on_a_change(self):
        w = make()
        runs = []
        old = co.reserve_plan
        co.reserve_plan = lambda *a, **k: runs.append(1) or old(*a, **k)
        try:
            w.reserve_plan_attrs(T0)
            w.reserve_plan_attrs(T0 + timedelta(minutes=5))
            self.assertEqual(len(runs), 1)
            w.margin_kw = 0.8
            self.assertEqual(w.reserve_plan_attrs(T0 + timedelta(minutes=6))["reserve_plan"][0]["target_kw"], 9.2)
            self.assertEqual(len(runs), 2)
            w.reserve_plan_attrs(T0 + timedelta(minutes=9))   # 03:16: next quarter hour
            self.assertEqual(len(runs), 3)
        finally:
            co.reserve_plan = old


class StatusSensorTests(unittest.TestCase):
    def test_attributes_and_recorder(self):
        w = make()
        w.guard = types.SimpleNamespace(values={"target_kw": 9.5, "reserve_kw": 0.0, "room_kw": 2.0})
        w.intervention_names = w.paused_names = lambda: []
        w.pause_linked = lambda: False
        w.log_lines = lambda n, today_only=False: []
        w.notify_hint = lambda: None
        w.grid_age, w.grid_stale, w.grid_source, w.grid_evcc_kw, w.sources_differ, w.wallbox_twice = None, False, None, None, False, None
        w.configuration = lambda: {}
        w.precaution_info = lambda: []
        s = object.__new__(se.StatusSensor)
        s.waechter = w
        old = co.dt_util.now
        se.dt_util.now = lambda: T0
        try:
            a = s.extra_state_attributes
            self.assertEqual(len(a["reserve_plan"]), 96)
            self.assertIs(a["predictive"], True)
            self.assertIs(a["paused"], False)
            for k in ("target_kw", "limit_kw", "effective_limit_kw", "forecast_reserve_kw", "room_kw", "mode"):
                self.assertIn(k, a)
            w.pause.start(T0, "1h")
            a = s.extra_state_attributes
            self.assertEqual(a["reserve_plan"], [])
            self.assertIs(a["paused"], True)
            self.assertIn("pause_until", a)
        finally:
            se.dt_util.now = old
        for k in ("reserve_plan", "reserve_plan_computed_at"):
            self.assertIn(k, se.StatusSensor._unrecorded_attributes)
        self.assertNotIn("predictive", se.StatusSensor._unrecorded_attributes)


if __name__ == "__main__":
    unittest.main()
