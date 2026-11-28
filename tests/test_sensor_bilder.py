"""The graphics at the sensors (sensor.py, `ChartMixin`) without Home Assistant: the few names sensor.py takes from Home
Assistant are stand-ins here, the guard is a namespace with the numbers. The whole sensors with Home Assistant are tested in
tests/install/coord_dashboard_test.py (Docker).
"""

from __future__ import annotations

import importlib.util
import logging
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import sim  # noqa: F401  (puts the integration folder on sys.path)
import const
import dashboard_bilder

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
NOW = datetime(2026, 11, 27, 18, 0, tzinfo=timezone(timedelta(hours=1)))


class _Names:
    """SensorDeviceClass.POWER, UnitOfPower.KILO_WATT ...: any name is itself."""

    def __getattr__(self, name):
        return name


def _load_sensor():
    """sensor.py in a package of its own with stand-ins for Home Assistant; sys.modules is left as it was."""
    stubs = {
        "homeassistant": types.ModuleType("homeassistant"),
        "homeassistant.components": types.ModuleType("homeassistant.components"),
        "homeassistant.components.sensor": SimpleNamespace(SensorDeviceClass=_Names(), SensorEntity=object,
                                                          SensorStateClass=_Names()),
        "homeassistant.const": SimpleNamespace(UnitOfEnergy=_Names(), UnitOfPower=_Names()),
        "homeassistant.core": SimpleNamespace(HomeAssistant=object),
        "homeassistant.helpers": types.ModuleType("homeassistant.helpers"),
        "homeassistant.helpers.entity_platform": SimpleNamespace(AddEntitiesCallback=object),
        "homeassistant.util": types.ModuleType("homeassistant.util"),
    }
    dt = SimpleNamespace(now=lambda: NOW)
    stubs["homeassistant.util"].dt = dt
    stubs["homeassistant.util.dt"] = dt

    class WaechterEntity:
        def __init__(self, w, key):
            self.waechter, self._key = w, key

    pkg = types.ModuleType("vw_sensor_pkg")
    pkg.__path__ = [str(PKG)]
    pkg.WaechterEntry = object
    pkg.dashboard_bilder = dashboard_bilder
    pkg.const = const
    pkg.entity = SimpleNamespace(WaechterEntity=WaechterEntity)
    stubs.update({"vw_sensor_pkg": pkg, "vw_sensor_pkg.dashboard_bilder": dashboard_bilder, "vw_sensor_pkg.const": const,
                  "vw_sensor_pkg.entity": pkg.entity})
    saved = {k: sys.modules.get(k) for k in stubs}
    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location("vw_sensor_pkg.sensor", PKG / "sensor.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    return mod


se = _load_sensor()


def fake(limit=10.0, effective=10.5):
    today, month = NOW.strftime("%Y-%m-%d"), NOW.strftime("%Y-%m")
    cost = {"peak": 11.0, "peak_without": 12.0, "cost": None, "cost_without": None, "saving": None}
    return SimpleNamespace(
        hass=SimpleNamespace(config=SimpleNamespace(language="de", currency="EUR")),
        guard=SimpleNamespace(values={"target_kw": 9.5, "forecast_kw": 7.1}),
        forecast_smooth=False, forecast_shown=lambda: 7.1, effective_limit=lambda n: effective, limit_kw=limit,
        today_quarters=lambda: [["00:00", 3.2], ["00:15", 10.2]],
        month_peak={"month": month, "kw": 10.2, "at": None}, day_peaks={today: {"kw": 10.2, "at": "00:15"}},
        counts={today: {"real": 2, "shadow": 1}}, months={month: {}}, month_costs=lambda m: cost,
    )


def sensor(cls, w):
    s = object.__new__(cls)
    s.waechter = w
    if cls is se.QuarterForecastSensor:
        s._value_key = "forecast_kw"
    return s


class SameLimitTests(unittest.TestCase):
    """Review 28.11.2026: the quarter hours were coloured against the effective limit, the daily peaks and the months against
    the set limit. All three now use the effective limit, the number the dashboard shows at the top."""

    def test_every_graphic_uses_the_effective_limit(self):
        w = fake(limit=10.0, effective=10.5)
        for cls in (se.LastQuarterSensor, se.TodayPeakSensor, se.MonthPeakSensor, se.QuarterForecastSensor):
            alt = sensor(cls, w).extra_state_attributes["chart_alt"]
            self.assertIn("Grenze 10,5 kW", alt, cls.__name__)
            self.assertNotIn("Grenze 10,0 kW", alt, cls.__name__)
        # 10.2 kW is above the set limit 10.0 but below the effective 10.5: not red, not counted
        self.assertIn("0 Tage über der Grenze", sensor(se.TodayPeakSensor, w).extra_state_attributes["chart_alt"])


class BrokenNumbersTests(unittest.TestCase):
    """Review 28.11.2026: a graphic that fails is left out, never the sensor; that holds for its numbers too. And the failure is
    logged once as a warning (debug only was never seen; every 20 s would fill the log)."""

    def test_a_failing_number_leaves_out_the_graphic_not_the_sensor(self):
        w = fake()

        def broken(now):
            raise ValueError("no limit")

        w.effective_limit = broken
        with self.assertLogs(se._LOGGER, logging.DEBUG):
            a = sensor(se.LastQuarterSensor, w).extra_state_attributes
            self.assertEqual(a["today_quarters"], [["00:00", 3.2], ["00:15", 10.2]])
            self.assertIsNone(a["chart"])
            a = sensor(se.QuarterForecastSensor, w).extra_state_attributes
            self.assertIsNone(a["chart"])
            for cls in (se.TodayPeakSensor, se.MonthPeakSensor):
                a = sensor(cls, w).extra_state_attributes
                self.assertIsNone(a["chart"], cls.__name__)
            self.assertIn("days", sensor(se.TodayPeakSensor, w).extra_state_attributes)   # the rest of the sensor stays

    def test_a_failing_graphic_is_logged_once_as_a_warning(self):
        se._WARNED.clear()
        s = sensor(se.LastQuarterSensor, fake())

        def boom(*args):
            raise RuntimeError("kaputt")

        with self.assertLogs(se._LOGGER, logging.DEBUG) as logs:
            for n in range(3):
                self.assertEqual(s._chart("test", boom, n), {"chart": None, "chart_alt": None})
        warnings = [r for r in logs.records if r.levelno == logging.WARNING]
        self.assertEqual(len(warnings), 1)
        self.assertEqual(len(logs.records), 3)


if __name__ == "__main__":
    unittest.main()
