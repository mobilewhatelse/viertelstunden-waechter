"""0.16.2 addendum (06.12.2026), display only, the control does not change:

1. Feedback (mode observe, go-e wallbox): "10.96 kW, I had no such use in the last 24 hours." The forecast of the quarter hour is
   the projection of the guard (engine.Guard.step): (energy of the quarter hour so far + mean grid import of the last minute x rest
   of the quarter hour) / 0.25 h. No reserve, no history of the last hours. A charge with 11 kW counts at once for the whole rest.
   The card on Today says so (DE/EN) and names the largest running load among the guard's devices, only when there is one.
2. The Beta switch *Use the saved budget of the quarter hour* also on the settings card of the dashboard, among the other switches
   of the control, labelled "Beta, more risk of peaks"; found like every other entity (ENTITY_KEYS), shown also while it is off.

Offline, no Home Assistant needed; coordinator.py and sensor.py import Home Assistant, so they are read as source."""

from __future__ import annotations

import copy
import json
import types
import unittest
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
import spielraum_szenarien as sz
from dashboard import ENTITY_KEYS, build_views
from sim import START, engine
from test_dashboard import SVG, _markdowns, _render, _view

IDS = {k: f"{d}.guard_{k}" for k, d in ENTITY_KEYS.items()}
PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
TRACE = json.loads((Path(__file__).resolve().parent / "fixtures" / "spielraum_0161.json").read_text(encoding="utf-8"))["cases"]


def _forecast_card(lang, ids=IDS):
    return next(c["content"] for c in _markdowns(build_views(ids, lang)) if f"state_attr('{ids['forecast']}', 'chart')" in c["content"])


class ForecastBasisTextTests(unittest.TestCase):
    def test_says_running_load_plus_rest_not_the_last_hours(self):
        for lang, want in (("de", ("Basis:", "laufende Last", "Rest der Viertelstunde", "nicht der Verlauf der letzten Stunden",
                                   "Hochrechnung", "Prognose am Anfang glätten")),
                           ("en", ("Basis:", "running load", "rest of the quarter hour", "not the history of the last hours",
                                   "projection", "Smooth forecast at the start"))):
            c = _forecast_card(lang)
            for w in want:
                self.assertIn(w, c, (lang, w))

    def test_the_sentence_is_whole_and_the_card_may_wrap(self):
        for lang, end in (("de", "glätten“.*"), ("en", "start”.*")):
            views = build_views(IDS, lang)
            card = next(c for c in _markdowns(views) if f"state_attr('{IDS['forecast']}', 'chart')" in c["content"])
            self.assertTrue(card["content"].removesuffix("{% endif %}").endswith(end), lang)
            self.assertNotIn("…", card["content"])
            self.assertNotIn("grid_options", card)   # no fixed rows: the card grows with the text

    def test_rendered_with_the_largest_load(self):
        for lang, want, wrong in (("de", "go-e 10,9 kW", "10.9"), ("en", "go-e 10.9 kW", "10,9")):
            out = _render(_forecast_card(lang), "10.96", {"chart": SVG, "chart_alt": "x",
                                                         "largest_load_name": "go-e", "largest_load_kw": 10.94})
            self.assertIn(want, out, lang)
            self.assertNotIn(wrong, out, lang)
            self.assertIn("**", out)

    def test_no_load_named_without_one(self):
        for lang, label in (("de", "Größte laufende Last"), ("en", "Largest running load")):
            self.assertIn(label, _forecast_card(lang))
            out = _render(_forecast_card(lang), "1.2", {"chart": SVG, "chart_alt": "x"})
            self.assertNotIn(label, out, lang)
            self.assertIn("Basis:", out, lang)
            out = _render(_forecast_card(lang), "1.2", {"chart": SVG, "chart_alt": "x", "largest_load_name": "go-e",
                                                        "largest_load_kw": None})
            self.assertNotIn(label, out, lang)


class LargestLoadTests(unittest.TestCase):
    R = engine.Reading
    NAMES = {"wb": "go-e", "pool": "Pool", "wp": "Wärmepumpe"}

    def test_the_largest_positive_power(self):
        r = {"wb": self.R(power_w=10960.0), "pool": self.R(power_w=900.0), "wp": self.R(power_w=None)}
        self.assertEqual(engine.largest_load(r, self.NAMES), {"name": "go-e", "kw": 10.96})

    def test_none_without_a_running_load(self):
        self.assertIsNone(engine.largest_load({}, self.NAMES))
        self.assertIsNone(engine.largest_load({"wb": self.R(power_w=None), "pool": self.R(power_w=0.0)}, self.NAMES))
        self.assertIsNone(engine.largest_load({"wb": self.R(power_w=50.0)}, self.NAMES))        # below 0.1 kW: not running
        self.assertIsNone(engine.largest_load({"wb": self.R(power_w=-3000.0)}, self.NAMES))     # feeding in is no load

    def test_unknown_name_falls_back_to_the_id(self):
        self.assertEqual(engine.largest_load({"x": self.R(power_w=2000.0)}, {}), {"name": "x", "kw": 2.0})

    def test_the_readings_stay_untouched(self):
        r = {"wb": self.R(power_w=10960.0, current_a=16), "pool": self.R(power_w=900.0, is_on=True)}
        before = copy.deepcopy(r)
        engine.largest_load(r, self.NAMES)
        self.assertEqual(r, before)


class ControlUnchangedTests(unittest.TestCase):
    """The largest load is looked at in every cycle: the actions stay those of 0.16.1, action for action."""

    def test_every_case_action_for_action(self):
        seen = []

        class Guard(engine.Guard):
            def step(self, now, grid_kw, counter_kwh, readings, *a, **kw):
                seen.append(engine.largest_load(readings, {"wb": "Wallbox", "pool": "Pool"}))
                return super().step(now, grid_kw, counter_kwh, readings, *a, **kw)

        proxy = types.SimpleNamespace(**{k: getattr(engine, k) for k in dir(engine) if not k.startswith("__")})
        proxy.Guard = Guard
        for name, kw in sz.CASES.items():
            acts, quarters, _ = sz.run(proxy, start=START, **kw)
            self.assertEqual(acts, TRACE[name]["actions"], name)
            self.assertEqual(quarters, TRACE[name]["quarters"], name)
        self.assertTrue([s for s in seen if s])


class LargestLoadWiringTests(unittest.TestCase):
    """coordinator.py and sensor.py need Home Assistant: their wiring is read from the source (behaviour: coord_dashboard_test)."""

    def test_coordinator_keeps_it_from_the_readings_of_the_cycle(self):
        src = (PKG / "coordinator.py").read_text(encoding="utf-8")
        self.assertIn("self.largest_load: dict[str, Any] | None = None", src)
        self.assertIn("self.largest_load = largest_load(readings,", src)

    def test_sensor_attribute_not_recorded(self):
        src = (PKG / "sensor.py").read_text(encoding="utf-8")
        self.assertIn('"largest_load_name"', src)
        self.assertIn('"largest_load_kw"', src)


class SavedBudgetSwitchTests(unittest.TestCase):
    def _tiles(self, views):
        return [c for s in _view(views, "waechter")["sections"] for c in s["cards"] if c.get("entity") == IDS["saved_budget"]]

    def test_found_like_the_others(self):
        self.assertEqual(ENTITY_KEYS.get("saved_budget"), "switch")
        init = (PKG / "__init__.py").read_text(encoding="utf-8")
        self.assertIn('f"{entries[0].entry_id}_{key}"', init)   # the unique id of every key, no entity id written in

    def test_on_the_settings_card_with_beta_and_risk(self):
        for lang, words in (("de", ("Gespartes Budget der Viertelstunde nutzen", "Beta, mehr Risiko von Spitzen")),
                            ("en", ("Use the saved budget of the quarter hour", "Beta, more risk of peaks"))):
            views = build_views(IDS, lang)
            tiles = self._tiles(views)
            self.assertEqual(len(tiles), 1, lang)
            t = tiles[0]
            for w in words:
                self.assertIn(w, t["name"], (lang, w))
            self.assertEqual(t["tap_action"], {"action": "toggle"})
            self.assertNotIn("visibility", t)              # also while it is off
            settings = _view(views, "waechter")["sections"][0]["cards"]
            self.assertIn(t, settings)                     # the card with the switches of the control
            keys = [c.get("entity") for c in settings]
            self.assertLess(keys.index(IDS["paid_peak"]), keys.index(IDS["saved_budget"]))
            self.assertLess(keys.index(IDS["saved_budget"]), keys.index(IDS["notify_intervention"]))

    def test_without_the_switch_the_dashboard_is_unchanged(self):
        ids = {k: v for k, v in IDS.items() if k != "saved_budget"}
        for lang in ("de", "en"):
            with_it = build_views(IDS, lang)
            without = build_views(ids, lang)
            self.assertFalse(self._tiles(without))
            settings = _view(with_it, "waechter")["sections"][0]["cards"]
            _view(with_it, "waechter")["sections"][0]["cards"] = [c for c in settings if c.get("entity") != IDS["saved_budget"]]
            self.assertEqual(json.dumps(with_it, ensure_ascii=False), json.dumps(without, ensure_ascii=False), lang)

    def test_label_matches_the_entity_name(self):
        for f, lang in (("translations/de.json", "de"), ("translations/en.json", "en"), ("strings.json", "en")):
            name = json.loads((PKG / f).read_text(encoding="utf-8"))["entity"]["switch"]["saved_budget"]["name"]
            self.assertEqual(self._tiles(build_views(IDS, lang))[0]["name"], name, f)


if __name__ == "__main__":
    unittest.main()
