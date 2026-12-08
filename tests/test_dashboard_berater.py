"""Der Berater im Dashboard: Reiter *Woche* (Ratschläge, Spitzen-Uhr, Grenze testen mit Regler, Dein Tag im Detail mit Auswahl,
Flotten-Vergleich nur mit *Anonyme Daten teilen*, sonst die Hinweiskarte) und ein Hinweis auf *Heute*. Vorhandene Entitäten,
Pfade und Einstellkacheln bleiben, wie sie sind."""

from __future__ import annotations

import json
import unittest

import sim  # noqa: F401  (puts the integration folder on sys.path)
from dashboard import ENTITY_KEYS, build_views
from test_dashboard import IDS, SVG, _cards, _markdowns, _render, _view

# the entities of the dashboard before the advisor: none of them may change
BEFORE = {
    "mode": "select", "strategy": "select",
    "limit": "number", "margin": "number", "price_low": "number", "price_high": "number", "price_threshold": "number",
    "paid_peak": "switch", "notify_intervention": "switch", "prewarn": "switch", "forecast_smooth": "switch", "predictive": "switch",
    "battery_reserve": "switch", "ai_explainer": "switch", "ai_explanation": "sensor", "weekly_report_enabled": "switch",
    "weekly_report": "sensor", "costs_enabled": "switch", "forecast_enabled": "switch", "weather_enabled": "switch",
    "status": "sensor", "forecast": "sensor", "allowed": "sensor", "quarter_energy": "sensor", "last_quarter": "sensor",
    "today_peak": "sensor", "month_peak": "sensor", "interventions_today": "sensor", "cost_month": "sensor",
    "cost_without": "sensor", "savings_month": "sensor", "savings_year": "sensor", "saved_now": "sensor",
    "forecast_now": "sensor", "forecast_peak": "sensor", "next_risk": "sensor",
    "charge_plan": "sensor", "charge_plan_enabled": "switch", "charge_plan_execute": "switch",
    "feedback_text": "text", "feedback_send": "button", "feedback_report": "button", "share_usage": "switch", "device_check": "sensor",
}
ADVISOR = IDS["advisor"]


def week(lang="de"):
    return _view(build_views(IDS, lang), "statistik")


def berater_sections(lang="de"):
    return [s for s in week(lang)["sections"] if any(ADVISOR in json.dumps(c) or IDS["advisor_limit"] in json.dumps(c)
                                                     or IDS["advisor_day"] in json.dumps(c) for c in s["cards"])]


class EntityTests(unittest.TestCase):
    def test_old_entities_stay_and_three_new_ones(self):
        for k, d in BEFORE.items():
            self.assertEqual(ENTITY_KEYS[k], d, k)
        later = {"pause": "select", "pause_coupled": "switch",   # 0.16.1: pause and its coupling (tests/test_pause_koordinator.py)
                 "news": "switch",   # 0.16.2: the switch *News* (tests/test_dashboard_nachrichten.py)
                 "saved_budget": "switch",   # 0.16.2 (Beta): on the settings card (tests/test_nachtrag_0162.py)
                 "switch_hint": "sensor", "hint_hidden": "switch"}   # 0.16.2: switch-over hint (tests/test_dashboard_umstieg.py)
        self.assertEqual({k: d for k, d in ENTITY_KEYS.items() if k not in BEFORE and k not in later},
                         {"advisor": "sensor", "advisor_limit": "number", "advisor_day": "select"})

    def test_paths_stay(self):
        self.assertEqual([v["path"] for v in build_views(IDS, "de")], ["heute", "statistik", "waechter"])

    def test_the_trial_controls_are_only_on_week_and_no_setting(self):
        views = build_views(IDS, "de")
        for path in ("heute", "waechter"):
            text = json.dumps(_view(views, path))
            self.assertNotIn(IDS["advisor_limit"], text, path)
            self.assertNotIn(IDS["advisor_day"], text, path)
        settings = [c.get("entity") for c in _cards([_view(views, "waechter")])]
        self.assertIn(IDS["limit"], settings)                 # the real limit stays a setting on Settings


class WeekTests(unittest.TestCase):
    def test_four_advisor_sections_first_on_week(self):
        for lang, heads in (("de", ["Berater", "Grenze testen", "Dein Tag im Detail", "Flotten-Vergleich"]),
                            ("en", ["Advisor", "Test a limit", "Your day in detail", "Fleet comparison"])):
            secs = week(lang)["sections"]
            self.assertEqual([s["cards"][0]["heading"] for s in secs[:4]], heads, lang)
            self.assertEqual(len(berater_sections(lang)), 4)

    def test_graphics_from_the_advisor_sensor(self):
        text = json.dumps(week(), ensure_ascii=False)
        for attr in ("chart", "clock_chart", "limit_chart", "day_chart", "fleet_chart"):
            self.assertIn(f"state_attr('{ADVISOR}', '{attr}')", text, attr)
            self.assertIn(f"state_attr('{ADVISOR}', '{attr}_alt')", text, attr)   # alt text for a screen reader

    def test_regler_and_selection_next_to_their_graphic(self):
        cards = [c for s in berater_sections() for c in s["cards"]]
        num = next(c for c in cards if c.get("entity") == IDS["advisor_limit"])
        self.assertEqual(num["type"], "tile")
        self.assertEqual(num["features"][0]["type"], "numeric-input")
        sel = next(c for c in cards if c.get("entity") == IDS["advisor_day"])
        self.assertEqual(sel["features"][0]["type"], "select-options")
        for c in (num, sel):
            self.assertNotEqual(c.get("grid_options"), {"columns": "full"})   # no setting: Settings keeps those
        secs = berater_sections()
        self.assertIn("'limit_chart'", json.dumps(next(s for s in secs if IDS["advisor_limit"] in json.dumps(s))))
        self.assertIn("'day_chart'", json.dumps(next(s for s in secs if IDS["advisor_day"] in json.dumps(s))))
        self.assertIn("echte Grenze bleibt", json.dumps(secs, ensure_ascii=False))

    def test_fleet_only_when_sharing_else_the_hint(self):
        share = IDS["share_usage"]
        for lang, words in (("de", ("Ohne geteilte Daten siehst du den Flotten-Vergleich nicht. So schaltest du es ein:",
                                    "*Einstellungen*", "*Anonyme Daten teilen*")),
                            ("en", ("Without shared data you do not see the fleet comparison. To switch it on:",
                                    "*Settings*", "*Share anonymous data*"))):
            sec = next(s for s in berater_sections(lang) if s["cards"][0]["heading"] in ("Flotten-Vergleich", "Fleet comparison"))
            fleet = next(c for c in sec["cards"] if "'fleet_chart'" in c.get("content", ""))
            self.assertEqual(fleet["visibility"], [{"condition": "state", "entity": share, "state": "on"}])
            hint = next(c for c in sec["cards"] if c is not fleet and c.get("type") == "markdown")
            self.assertEqual(hint["visibility"], [{"condition": "state", "entity": share, "state_not": "on"}])
            for w in words:
                self.assertIn(w, hint["content"], lang)
            self.assertIn("datenschutz", hint["content"])
            self.assertNotIn("{%", hint["content"])                 # plain text, works without the sensor

    def test_cards_render_with_and_without_the_sensor(self):
        full = {"chart": SVG, "chart_alt": "Rat [1]", "clock_chart": SVG, "clock_chart_alt": "Uhr", "limit_chart": SVG,
                "limit_chart_alt": "Grenze", "day_chart": SVG, "day_chart_alt": "Tag", "fleet_chart": SVG, "fleet_chart_alt": "Flotte"}
        for lang in ("de", "en"):
            for c in [c for s in berater_sections(lang) for c in s["cards"] if c.get("type") == "markdown"]:
                if "{%" not in c["content"]:
                    continue
                self.assertEqual(_render(c["content"], "unavailable").strip(), "", c["content"][:60])
                out = _render(c["content"], "3", full)
                self.assertIn("data:image/svg+xml", out)
                self.assertNotIn("[1]", out)                          # a ] would end the image link
                learning = _render(c["content"], "0", {})
                self.assertNotIn("None", learning)
                if "fleet_chart" not in c["content"]:
                    self.assertTrue(learning.strip(), c["content"][:60])  # says why there is nothing yet

    def test_every_card_says_what_is_behind_it(self):
        """Rückmeldung 28.11.2026: man erkannte nicht, dass nur die 10 höchsten Tage der letzten 90 Tage zur Auswahl stehen."""
        for lang, words in (("de", {"Berater": ("8 Wochen", "14 Tagen", "5 Eingriffen"),
                                    "Grenze testen": ("8 Wochen", "28 Tagen", "12 Monate"),
                                    "Dein Tag im Detail": ("10 höchsten Tage der letzten 90 Tage", "selbst aufgezeichnet"),
                                    "Flotten-Vergleich": ("10 Haushalten",)}),
                            ("en", {"Advisor": ("8 weeks", "14 days", "5 interventions"),
                                    "Test a limit": ("8 weeks", "28 days", "12 months"),
                                    "Your day in detail": ("10 highest days of the last 90 days", "recorded itself"),
                                    "Fleet comparison": ("10 households",)})):
            for sec in berater_sections(lang):
                head = sec["cards"][0]["heading"]
                plain = [c for c in sec["cards"] if c.get("type") == "markdown" and "{%" not in c["content"]
                         and "visibility" not in c]
                text = " ".join(c["content"] for c in plain)
                for w in words[head]:
                    self.assertIn(w, text, (lang, head))
                for c in plain:
                    self.assertLessEqual(len(c["content"]), 330, (lang, head))      # short, the card does not grow much

    def test_the_day_explanation_is_above_the_selection(self):
        for lang in ("de", "en"):
            sec = next(s for s in berater_sections(lang) if IDS["advisor_day"] in json.dumps(s))
            kinds = [("select" if c.get("entity") == IDS["advisor_day"] else c.get("type")) for c in sec["cards"]]
            self.assertEqual(kinds[:3], ["heading", "markdown", "select"], lang)

    def test_no_small_text_and_marketplace(self):
        text = json.dumps(berater_sections("de") + berater_sections("en"), ensure_ascii=False)
        self.assertNotIn("<small", text)
        self.assertNotIn("HACS", text)


class TodayTests(unittest.TestCase):
    def test_hint_on_today_only_with_advice(self):
        today = _view(build_views(IDS, "de"), "heute")
        card = next(c for c in _markdowns([today]) if f"states('{ADVISOR}')" in c["content"])
        self.assertIs(card["show_empty"], False)
        self.assertEqual(_render(card["content"], "0").strip(), "")
        self.assertEqual(_render(card["content"], "unavailable").strip(), "")
        self.assertIn("2 Ratschläge", _render(card["content"], "2"))
        self.assertIn("1 Rat ", _render(card["content"], "1"))
        self.assertIn("*Woche*", _render(card["content"], "1"))
        en = next(c for c in _markdowns([_view(build_views(IDS, "en"), "heute")]) if f"states('{ADVISOR}')" in c["content"])
        self.assertIn("2 pieces of advice", _render(en["content"], "2"))
        self.assertIn("*Week*", _render(en["content"], "2"))


if __name__ == "__main__":
    unittest.main()
