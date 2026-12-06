"""The graphics of the dashboard at the sensors (attributes `chart`, `chart_alt`; dashboard in the design of Plugwhen). Needs Home
Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_dashboard_test.py
"""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.append(str(Path(__file__).resolve().parents[2]))

from homeassistant.util import dt as dt_util  # noqa: E402

from custom_components.viertelstunden_waechter import sensor as se  # noqa: E402


def fake(language="de", empty=False):
    now = dt_util.now()
    today = now.strftime("%Y-%m-%d")
    month = now.strftime("%Y-%m")
    hours = [] if empty else [{"t": now + timedelta(hours=i), "typical": 2.0 + i % 3, "high": 4.0 + i % 5} for i in range(24)]
    profile = [] if empty else [{"day": d, "typical": [1.0 + h / 10 for h in range(24)], "high": [2.0 + h / 8 for h in range(24)]}
                                for d in range(7)]
    cost = {"peak": 9.1, "peak_without": 10.2, "cost": None, "cost_without": None, "saving": None}
    w = SimpleNamespace(
        hass=SimpleNamespace(config=SimpleNamespace(language=language, currency="EUR")),
        guard=SimpleNamespace(values={"target_kw": 9.5, "forecast_kw": 7.1}),
        forecast_smooth=False, forecast_shown=lambda: None if empty else 7.1, effective_limit=lambda n: 10.0, limit_kw=10.0,
        today_quarters=lambda: [] if empty else [["00:00", 3.2], ["00:15", 11.0]],
        month_peak={} if empty else {"month": month, "kw": 11.0, "at": None},
        day_peaks={} if empty else {today: {"kw": 11.0, "at": "00:15"}},
        counts={} if empty else {today: {"real": 2, "shadow": 1}},
        forecast={"hours": hours, "target": 9.5, "profile": profile, "now": {},
                  "weather": {} if empty else {"configured": True, "enabled": True, "active": False, "days": 4}},
        protokoll=SimpleNamespace(days_count=lambda: 0), _bootstrapped=True,
        months={} if empty else {month: {}}, month_costs=lambda m: cost,
        log_lines=lambda n, today_only=False: [] if empty else ["00:15:02  Wallbox 16 → 10 A"],
        log_entries=lambda n, today_only=False, notes=False: [] if empty else [("00:15:02", "Wallbox 16 → 10 A", False),
                                                                   ("00:10:00", "Poolpumpe aus", True)],
        check=SimpleNamespace(checked_at=None if empty else now.isoformat()),
        check_devices=lambda: [] if empty else [{"name": "Akku", "kind": "battery", "status": "learning", "found": [], "learning": [2, 15]}],
        check_state=lambda: "learning",
        weekly={} if empty else {"week": "2026-W47", "peak_kw": 9.1, "days_over": 1, "interventions": 4, "text": "x"},
    )
    return w


def sensor(cls, w):
    s = object.__new__(cls)
    s.waechter = w
    if cls is se.QuarterForecastSensor:
        s._value_key = "forecast_kw"
    return s


CLASSES = (se.QuarterForecastSensor, se.LastQuarterSensor, se.ForecastPeakSensor, se.ForecastNowSensor, se.TodayPeakSensor,
           se.MonthPeakSensor, se.InterventionsTodaySensor, se.DeviceCheckSensor, se.WeeklyReportSensor)


class ChartAttributeTests(unittest.TestCase):
    def test_every_sensor_has_its_graphic(self):
        for lang in ("de", "en"):
            w = fake(lang)
            for cls in CLASSES:
                a = sensor(cls, w).extra_state_attributes
                self.assertTrue(a["chart"].startswith("<svg"), cls.__name__)
                self.assertTrue(a["chart_alt"], cls.__name__)
            a = sensor(se.ForecastNowSensor, w).extra_state_attributes
            self.assertTrue(a["weather_chart"].startswith("<svg"))

    def test_without_data_no_graphic_and_no_error(self):
        w = fake(empty=True)
        for cls in CLASSES:
            a = sensor(cls, w).extra_state_attributes
            self.assertIsNone(a["chart"], cls.__name__)

    def test_drawn_again_only_when_the_numbers_change(self):
        w = fake()
        s = sensor(se.LastQuarterSensor, w)
        first = s.extra_state_attributes["chart"]
        self.assertIs(s.extra_state_attributes["chart"], first)       # cached
        w.today_quarters = lambda: [["00:00", 3.2], ["00:15", 11.0], ["00:30", 5.0]]
        self.assertIsNot(s.extra_state_attributes["chart"], first)

    def test_a_failing_graphic_never_breaks_the_sensor(self):
        w = fake()
        s = sensor(se.MonthPeakSensor, w)
        orig = se.bilder.monate
        se.bilder.monate = lambda *a: 1 / 0
        try:
            a = s.extra_state_attributes
        finally:
            se.bilder.monate = orig
        self.assertIsNone(a["chart"])
        self.assertTrue(a["months"])

    def test_graphics_are_not_recorded(self):
        for cls in CLASSES:
            combined = getattr(cls, "_Entity__combined_unrecorded_attributes", None)
            if combined is None:
                self.skipTest("Home Assistant keeps the unrecorded attributes elsewhere")
            self.assertIn("chart", combined, cls.__name__)
            self.assertIn("chart_alt", combined, cls.__name__)
        self.assertIn("weather_chart", se.ForecastNowSensor._Entity__combined_unrecorded_attributes)


class LargestLoadAttributeTests(unittest.TestCase):
    """0.16.2: the forecast sensor carries the largest running load for one line on the card, only while there is one."""

    def test_with_a_running_load(self):
        w = fake()
        w.largest_load = {"name": "go-e", "kw": 10.96}
        a = sensor(se.QuarterForecastSensor, w).extra_state_attributes
        self.assertEqual((a["largest_load_name"], a["largest_load_kw"]), ("go-e", 10.96))
        self.assertTrue(a["chart"].startswith("<svg"))

    def test_without_one_no_attribute(self):
        for ll in (None, "missing"):
            w = fake()
            if ll != "missing":
                w.largest_load = ll
            a = sensor(se.QuarterForecastSensor, w).extra_state_attributes
            self.assertNotIn("largest_load_name", a)
            self.assertNotIn("largest_load_kw", a)

    def test_not_recorded(self):
        combined = getattr(se.QuarterForecastSensor, "_Entity__combined_unrecorded_attributes", None)
        if combined is None:
            self.skipTest("Home Assistant keeps the unrecorded attributes elsewhere")
        self.assertIn("largest_load_name", combined)
        self.assertIn("largest_load_kw", combined)


class SavedBudgetOnTheDashboardTests(unittest.TestCase):
    """0.16.2 (Beta): *Create dashboard* in Home Assistant finds the switch by its unique id like every other entity and puts it on
    the settings card, also while it is off (the dashboard does not look at its state)."""

    def _create(self, language):
        import asyncio
        from unittest import mock

        from custom_components.viertelstunden_waechter import _create_dashboard
        from custom_components.viertelstunden_waechter.const import DOMAIN

        entry = SimpleNamespace(entry_id="e1", data={}, options={}, title="Guard", runtime_data=SimpleNamespace(raw_devices={}))
        calls = []

        async def call(*a, **kw):
            calls.append(a)

        hass = SimpleNamespace(
            config=SimpleNamespace(language=language),
            config_entries=SimpleNamespace(async_entries=lambda d: [entry] if d == DOMAIN else [],
                                           async_get_entry=lambda i: None),
            services=SimpleNamespace(async_call=call),
            states=SimpleNamespace(get=lambda e: None))
        reg = SimpleNamespace(async_get_entity_id=lambda domain, platform, uid: f"{domain}.my_{uid.split('_', 1)[1]}")
        with mock.patch("homeassistant.helpers.entity_registry.async_get", return_value=reg):
            config = asyncio.run(_create_dashboard(hass))
        self.assertTrue(calls)
        return config

    def test_switch_on_the_settings_card(self):
        for lang, word in (("de", "Beta, mehr Risiko von Spitzen"), ("en", "Beta, more risk of peaks")):
            views = self._create(lang)["views"]
            settings = next(v for v in views if v["path"] == "waechter")["sections"][0]["cards"]
            tiles = [c for c in settings if c.get("entity") == "switch.my_saved_budget"]
            self.assertEqual(len(tiles), 1, lang)
            self.assertIn(word, tiles[0]["name"])
            self.assertNotIn("visibility", tiles[0])


if __name__ == "__main__":
    unittest.main()
