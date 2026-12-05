"""Tests for the generated dashboard (structure, template syntax and rendering against sample states, no Home Assistant
needed). The graphics themselves are tested in test_dashboard_bilder.py."""

from __future__ import annotations

import json
import unittest
from enum import Enum
from pathlib import Path
from types import SimpleNamespace

import sim  # noqa: F401  (puts the integration folder on sys.path)
from dashboard import ENTITY_KEYS, PLUGWHEN_LINK, build_views, is_installed

IDS = {k: f"{d}.guard_{k}" for k, d in ENTITY_KEYS.items()}


def _cards(views):
    for v in views:
        for s in v["sections"]:
            yield from s["cards"]


def _view(views, path):
    return next(v for v in views if v["path"] == path)


def _markdowns(views):
    """Every markdown card, also inside a conditional card."""
    for c in _cards(views):
        if c.get("type") == "markdown":
            yield c
        elif c.get("type") == "conditional" and c.get("card", {}).get("type") == "markdown":
            yield c["card"]


def _env():
    try:
        import jinja2
    except ImportError:  # the templates are checked against Home Assistant in the installation test
        raise unittest.SkipTest("jinja2 not installed")
    return jinja2.Environment(undefined=jinja2.StrictUndefined)   # like the strict mode of Home Assistant


SVG = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 40' width='400'><title>t</title></svg>"


def _render(content, state="unavailable", attrs=None):
    """Render one card with sample states: `attrs` per attribute name (the same for every entity)."""
    from datetime import datetime, timezone

    attrs = attrs or {}
    env = _env()
    env.filters["as_local"] = lambda d: d
    env.globals.update(
        # the next risk is a timestamp sensor: a timestamp or unknown, never another state
        states=lambda e: (state if state in ("unknown", "unavailable") or "T" in state else "2026-11-27T17:00:00+00:00")
        if e.endswith("next_risk") else state,
        state_attr=lambda e, a: attrs.get(a), state_translated=lambda e: "Aktiv",
        is_state=lambda e, s: state == s, now=lambda: datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc),
        as_datetime=lambda v: datetime.fromisoformat(v))
    return env.from_string(content).render()


class DashboardTests(unittest.TestCase):
    def test_three_tabs_in_the_order_today_week_settings_with_the_old_paths(self):
        """Three tabs like Plugwhen; the paths of before stay so that links keep working (docs/MIGRATION_DASHBOARD.md)."""
        for lang, titles in (("de", ["Heute", "Woche", "Einstellungen"]), ("en", ["Today", "Week", "Settings"]),
                             ("de_AT", ["Heute", "Woche", "Einstellungen"])):
            views = build_views(IDS, lang)
            self.assertEqual([v["path"] for v in views], ["heute", "statistik", "waechter"])
            self.assertEqual([v["title"] for v in views], titles)
            for v in views:
                self.assertEqual(v["type"], "sections")
                self.assertLessEqual(v["max_columns"], 2)
                self.assertTrue(v["icon"].startswith("mdi:"))
            json.dumps(views)  # must be serialisable for the storage

    def test_few_cards_on_today(self):
        """Today: at most seven sections (with the Plugwhen card; the small device check of 29.11.2026 is the sixth, the news
        card of 0.16.2 the seventh, hidden while there is none), each with few cards."""
        for kwargs in ({}, {"plugwhen": False}, {"evcc": True, "precaution": True}):
            today = build_views({**IDS, "grid_power_sensor": "sensor.grid"}, "de", **kwargs)[0]
            self.assertLessEqual(len(today["sections"]), 7)
            for s in today["sections"]:
                self.assertLessEqual(len(s["cards"]), 6)

    def test_every_entity_is_used_and_nothing_else_is_referenced(self):
        """Every entity except the intermediate values left out on purpose (fewer cards, graphics first)."""
        hidden = {"allowed", "quarter_energy", "cost_without", "saved_now"}
        views = build_views(IDS, "en")
        text = json.dumps(views)
        for key, entity_id in IDS.items():
            if key in hidden:
                self.assertNotIn(entity_id, text, key)
            else:
                self.assertIn(entity_id, text, key)
        import re

        used = set(re.findall(r"\b(?:sensor|number|select|switch)\.[a-z0-9_]+", text))
        self.assertLessEqual(used, set(IDS.values()))

    def test_grid_import_now_right_below_the_status(self):
        """Feedback 13.11.2026: the current grid import was missing. With the measured sensor it is a tile after the status."""
        for lang, name in (("de", "Netzbezug jetzt"), ("en", "Grid import now")):
            views = build_views({**IDS, "grid_power_sensor": "sensor.netz"}, lang)
            cards = [c for sec in _view(views, "heute")["sections"] for c in sec["cards"]]
            ents = [c.get("entity") for c in cards]
            i = ents.index("sensor.netz")
            self.assertEqual(ents[i - 1], IDS["status"])
            self.assertEqual(cards[i]["name"], name)
            self.assertEqual(cards[i]["grid_options"], {"columns": 6})   # side by side with the status
        without = json.dumps(build_views(IDS, "de"))
        self.assertNotIn("Netzbezug jetzt", without)   # no sensor (only evcc): no empty tile

    def test_markdown_templates_parse(self):
        env = _env()
        for planners in (None, [{"name": "Car", "plan": "sensor.car_charge_plan", "ready": None}]):
            for card in _markdowns(build_views({**IDS, "grid_power_sensor": "sensor.g"}, "de", planners, evcc=True,
                                               plugwhen=False, precaution=True)):
                env.parse(card["content"])

    def test_weather_text_without_graphic_does_not_say_learning_after_14_days(self):
        """0.16.1: the text version of the weather card has its own sentence for 14 or more days with a slope of 0."""
        for lang, flat, learn in (("de", "keine Korrektur nötig", "lernt noch"), ("en", "no correction needed", "still learning")):
            text = json.dumps(build_views(IDS, lang), ensure_ascii=False)
            self.assertIn(flat, text)
            self.assertIn(learn, text)
            self.assertIn("w.get('days', 0) >= 14", text)

    def test_forecast_card_explains_its_basis(self):
        """0.16.1 (feedback 0.14.5: 'where does 10.96 come from, I had no such use in the last 24 hours'): below the forecast of
        the quarter hour one sentence says that it is a projection of the running load, and how to calm it."""
        for lang, basis, switch in (("de", "Hochrechnung", "Prognose am Anfang glätten"), ("en", "projection", "Smooth forecast at the start")):
            views = build_views(IDS, lang)
            cards = [c["content"] for c in _markdowns(views) if f"state_attr('{IDS['forecast']}', 'chart')" in c["content"]]
            self.assertTrue(cards, lang)
            for c in cards:
                self.assertIn(basis.lower(), c.lower())
                self.assertIn(switch, c)

    def test_graphics_come_from_the_sensors(self):
        """Graphics instead of tables: every graphic is an attribute of a sensor (drawn in Python), the card only shows it."""
        views = build_views(IDS, "de")
        want = {"heute": ("forecast", "last_quarter", "forecast_peak", "interventions_today"),
                "statistik": ("today_peak", "forecast_now", "month_peak", "weekly_report"),
                "waechter": ("device_check",)}
        for path, keys in want.items():
            charts = [c["content"] for s in _view(views, path)["sections"] for c in s["cards"]
                      if c.get("type") == "markdown" and "'chart')" in c["content"]]
            for k in keys:
                self.assertTrue([c for c in charts if f"state_attr('{IDS[k]}', 'chart')" in c], (path, k))
        text = json.dumps(build_views(IDS, "de", evcc=True), ensure_ascii=False)
        self.assertIn("'weather_chart'", text)
        self.assertNotIn("|---", text)                     # no markdown table any more
        self.assertNotIn("viewBox='0 0 720", text)         # the old 720 px template graphics are gone
        self.assertNotIn("```", text)                      # no block-character graphics either

    def test_cards_without_content_are_hidden_or_say_still_learning(self):
        views = build_views(IDS, "de")
        charts = [c for c in _cards(views) if c.get("type") == "markdown" and "'chart')" in c["content"]
                  and "device_check" not in c["content"] and "weekly_report" not in c["content"]]
        self.assertGreaterEqual(len(charts), 7)
        for c in charts:
            self.assertIs(c["show_empty"], False)
            self.assertEqual(_render(c["content"], "unavailable").strip(), "", c["content"][:80])   # sensor away: nothing
            out = _render(c["content"], "3.2")                                                       # no graphic yet
            self.assertNotIn("None", out)
            self.assertNotIn("data:image", out)
            out = _render(c["content"], "3.2", {"chart": SVG, "chart_alt": "Zahlen [1]"})
            self.assertIn("![Zahlen (1)](data:image/svg+xml;utf8,%3Csvg", out)
        learning = [c for c in charts if "{% elif" in c["content"]]
        self.assertGreaterEqual(len(learning), 5)
        for c in learning:
            self.assertRegex(_render(c["content"], "3.2"), "Lernt noch|lernt noch|noch keine Eingriffe|Noch keine fertige")

    def test_still_learning_while_the_sensor_has_no_value_yet(self):
        """Review 28.11.2026: a new installation showed only the headings of 'The next 24 hours' and 'Typical weekly profile':
        while the forecast learns, forecast_now and forecast_peak are exactly `unknown`. The same for the last quarter hour
        before the first one is finished. And 'Next risk: none' must not stand there while there is no forecast yet."""
        for lang, words in (("de", {"forecast_peak": "Die Prognose lernt noch", "forecast_now": "Die Prognose lernt noch",
                                    "last_quarter": "Noch keine fertige Viertelstunde heute"}),
                            ("en", {"forecast_peak": "The forecast is still learning", "forecast_now": "The forecast is still learning",
                                    "last_quarter": "No finished quarter hour today yet"})):
            views = build_views(IDS, lang)
            for key, word in words.items():
                card = next(c for c in _cards(views) if c.get("type") == "markdown"
                            and f"state_attr('{IDS[key]}', 'chart')" in c["content"])
                for attrs in ({}, {"samples_total": 0, "learned_slots": 0}):
                    self.assertIn(word, _render(card["content"], "unknown", attrs), (lang, key))
                self.assertEqual(_render(card["content"], "unavailable").strip(), "", (lang, key))
            risk = next(c for c in _markdowns(views) if f"'{IDS['next_risk']}'" in c["content"])
            out = _render(risk["content"], "unknown")
            self.assertNotIn("keines" if lang == "de" else "none in", out, lang)
            self.assertIn("17:00", _render(risk["content"], "9.1", {"until": "2026-11-27T19:00:00+00:00", "high_kw": 11.0}))

    def test_forecast_cards_only_with_the_load_forecast(self):
        views = build_views(IDS, "de")
        for c in _cards(views):
            if "forecast_peak', 'chart'" in json.dumps(c) or "forecast_now', 'chart')" in json.dumps(c):
                self.assertEqual(c["visibility"], [{"condition": "state", "entity": IDS["forecast_enabled"], "state": "on"}])
        costs = [c for c in _cards(views) if c.get("entity") in (IDS["cost_month"], IDS["savings_month"], IDS["savings_year"])]
        self.assertEqual(len(costs), 3)
        for c in costs:
            self.assertEqual(c["visibility"][0]["entity"], IDS["costs_enabled"])

    def test_every_card_renders_with_and_without_sensors(self):
        """Strict mode, like the installation test: no error, no 'None', with an empty and with a filled installation."""
        full = {"chart": SVG, "chart_alt": "a", "weather_chart": SVG, "weather_chart_alt": "w", "effective_limit_kw": 9.7,
                "limit_note": "Wirksam 9,7 kW", "notify_hint": "kein Dienst", "paused_by_guard": ["eGolf"],
                "interventions": ["Wallbox"], "text": "Woche\nZeile", "checked_at": "2026-11-27T08:05", "devices": [],
                "protocol_days": 3, "until": "2026-11-27T19:00:00+00:00", "high_kw": 11.0, "weather": {}, "today": [],
                "precaution": [], "windows": [], "configuration": None}
        views = build_views({**IDS, "grid_power_sensor": "sensor.g"}, "de", evcc=False, plugwhen=False, precaution=True)
        for card in _markdowns(views):
            for state, attrs in (("unavailable", {}), ("unknown", {}), ("intervening", full), ("2026-11-27T17:00:00+00:00", full)):
                try:
                    out = _render(card["content"], state, attrs)
                except unittest.SkipTest:
                    raise   # no jinja2 (GitHub): skip, not a failure
                except Exception as err:  # noqa: BLE001
                    self.fail(f"{card['content'][:80]!r} with {state}: {err}")
                self.assertNotIn("None", out, card["content"][:80])

    def test_now_says_what_is_going_on(self):
        card = next(c for c in _markdowns(build_views(IDS, "de")) if "'hl" not in c["content"] and "## {{ hl[st] }}" in c["content"])
        out = _render(card["content"], "intervening", {"interventions": ["Wallbox"], "effective_limit_kw": 9.7,
                                                       "paused_by_guard": ["eGolf"]})
        self.assertIn("## Der Wächter greift ein", out)
        self.assertIn("Wallbox", out)
        self.assertIn("Wirksame Grenze 9,7 kW", out)   # 0.16.2: decimal comma in German
        self.assertIn("vom Wächter pausiert", out)
        self.assertIn("## Alles im Rahmen", _render(card["content"], "ready", {}))
        self.assertIn("lädt noch", _render(card["content"], "unavailable", {}))

    def test_headlines_with_an_apostrophe_do_not_break_the_template(self):
        """Review 28.11.2026: the headlines were Jinja literals in '…': an apostrophe in a text broke the whole card."""
        import dashboard

        old = dashboard.TEXTS["en"]["hl_idle"]
        dashboard.TEXTS["en"]["hl_idle"] = "Nothing to do – it's quiet"
        try:
            card = next(c for c in _markdowns(build_views(IDS, "en")) if "## {{ hl[st] }}" in c["content"])
            self.assertIn("## Nothing to do – it's quiet", _render(card["content"], "idle", {}))
            self.assertIn('## "Active" is locked', _render(card["content"], "locked", {}))
        finally:
            dashboard.TEXTS["en"]["hl_idle"] = old

    def test_alt_texts_without_square_brackets(self):
        """Review 28.11.2026: a ] in the alt text ends the image link of the markdown; like every other graphic card."""
        for key, attr in (("forecast_now", "weather_chart"), ("weekly_report", "chart"), ("device_check", "chart")):
            card = next(c for c in _markdowns(build_views(IDS, "de")) if f"state_attr('{IDS[key]}', '{attr}')" in c["content"])
            out = _render(card["content"], "3.2", {attr: SVG, attr + "_alt": "Zahlen [1]", "text": "x"})
            self.assertIn("![Zahlen (1)](data:image/svg+xml", out, key)

    def test_mode_can_be_switched_on_today(self):
        """Review 28.11.2026: the manual says the mode can be switched on the go; the tile was only under Settings. One narrow
        tile with its options on Today (like 0.16.0), the full-width one stays under Settings."""
        for lang, name in (("de", "Betriebsart"), ("en", "Mode")):
            for extra in ({}, {"grid_power_sensor": "sensor.g"}):
                views = build_views({**IDS, **extra}, lang)
                tiles = [c for c in _cards([_view(views, "heute")]) if c.get("entity") == IDS["mode"]]
                self.assertEqual(len(tiles), 1, (lang, extra))
                self.assertEqual(tiles[0]["type"], "tile")
                self.assertEqual(tiles[0]["name"], name)
                self.assertEqual(tiles[0]["features"], [{"type": "select-options"}])
                self.assertEqual(tiles[0]["grid_options"], {"columns": 6})
                self.assertTrue([c for c in _cards([_view(views, "waechter")]) if c.get("entity") == IDS["mode"]])

    def test_no_font_below_13_px_in_the_template_graphic(self):
        import re

        text = json.dumps(build_views({**IDS, "grid_power_sensor": "sensor.g"}, "de", evcc=True), ensure_ascii=False)
        sizes = [float(x) for x in re.findall(r"font-size='([0-9.]+)'", text)]
        self.assertTrue(sizes)
        self.assertGreaterEqual(min(sizes), 13)
        self.assertIn("viewBox='0 0 400 84' width='400'", text)

    def test_no_small_text_in_any_markdown_card(self):
        """Review 28.11.2026: `<small>` makes the text smaller than 13 px on a phone. Italic or plain text instead."""
        import re

        for lang in ("de", "en", "fr"):
            for kwargs in ({}, {"evcc": True, "precaution": True, "plugwhen": False},
                           {"planners": [{"name": "Car", "plan": "sensor.car_charge_plan", "ready": None}]}):
                for card in _markdowns(build_views({**IDS, "grid_power_sensor": "sensor.g"}, lang, **kwargs)):
                    self.assertIsNone(re.search(r"<\s*/?\s*small\b", card["content"], re.I), (lang, card["content"][:120]))

    def test_weekly_report_keeps_its_markdown_lists(self):
        """Review 28.11.2026: with `<br>` instead of line breaks the lists of the report were lost (0.16.0: two spaces and a
        line break)."""
        report = IDS["weekly_report"]
        card = next(c for c in _markdowns(build_views(IDS, "de")) if f"state_attr('{report}', 'text')" in c["content"])
        out = _render(card["content"], "2026-W47", {"text": "Woche 47\n- Spitze 9,1 kW\n- 4 Eingriffe"})
        self.assertIn("Woche 47  \n- Spitze 9,1 kW  \n- 4 Eingriffe", out)
        self.assertNotIn("<br>", out)

    def test_sources_graphic_without_unresolved_placeholders(self):
        import re

        import dashboard_charts as charts

        content = charts.sources({**IDS, "grid_power_sensor": "sensor.g"}, "T", "Own", "evcc", "counts", "reserve", "d", "t", "x")
        self.assertIn("data:image/svg+xml", content)
        self.assertIsNone(re.search(r"@[A-Z0-9]+@", content), content[:200])
        _env().parse(content)

    def test_with_a_car_planner_its_plan_is_shown_and_the_own_plan_steps_back(self):
        planners = [{"name": "Car", "plan": "sensor.car_charge_plan", "ready": "sensor.car_ready"}]
        for lang in ("de", "en"):
            settings = json.dumps(_view(build_views(IDS, lang, planners), "waechter"), ensure_ascii=False)
            self.assertIn("sensor.car_charge_plan", settings)
            self.assertNotIn("sensor.car_ready", settings)                         # readiness is on the planner's own dashboard
            self.assertNotIn(f'"entity": "{IDS["charge_plan"]}"', settings)       # the own plan tile is gone
            self.assertNotIn(IDS["charge_plan_enabled"], settings)                 # either the planner or the guard
            self.assertNotIn(IDS["charge_plan_execute"], settings)
        env = _env()
        for card in _cards(build_views(IDS, "de", planners + [{"name": "Two", "plan": "sensor.two_plan", "ready": None}])):
            if card["type"] == "markdown":
                env.parse(card["content"])

    def test_without_a_planner_the_dashboard_is_as_before(self):
        self.assertEqual(json.dumps(build_views(IDS, "en", [])), json.dumps(build_views(IDS, "en")))
        self.assertIn(f'"entity": "{IDS["charge_plan"]}"', json.dumps(build_views(IDS, "en")))

    def test_settings_are_full_width_tiles_so_the_names_are_not_cut_off(self):
        """Field 17.11.2026 (phone): in entities rows the names were cut off ('Leistungspreis bis z…'). Now one full-width tile per
        setting with a short name; numbers with +/-, selections with their options, switches toggle on a tap. All settings
        stay, now in the tab Settings."""
        keys = ("mode", "strategy", "limit", "margin", "paid_peak", "notify_intervention", "costs_enabled", "forecast_enabled",
                "predictive", "battery_reserve", "ai_explainer", "prewarn", "forecast_smooth", "weekly_report_enabled", "price_low", "price_high",
                "price_threshold", "weather_enabled", "share_usage", "charge_plan_enabled", "charge_plan_execute")
        for lang in ("de", "en"):
            views = build_views(IDS, lang)
            cards = list(_cards([_view(views, "waechter")]))
            for k in keys:
                tiles = [c for c in cards if c.get("type") == "tile" and c.get("entity") == IDS[k]]
                self.assertTrue(tiles, k)
                for t in tiles:
                    self.assertEqual(t["grid_options"], {"columns": "full"}, k)
                    self.assertLessEqual(len(t["name"]), 32, t["name"])
                    kind = IDS[k].split(".")[0]
                    if kind == "number":
                        self.assertEqual(t["features"][0]["type"], "numeric-input", k)
                    elif kind == "select":
                        self.assertEqual(t["features"][0]["type"], "select-options", k)
                    else:
                        self.assertEqual(t["tap_action"], {"action": "toggle"}, k)
            # no setting in the other tabs: today and week only show
            for path in ("heute", "statistik"):
                for c in _cards([_view(views, path)]):
                    self.assertNotEqual(c.get("grid_options"), {"columns": "full"}, (path, c.get("entity")))
            # the feedback card keeps its short list (text field, send buttons, sharing): a text field needs an entities row
            self.assertFalse([c for c in cards if c.get("type") == "entities"
                              and not any(e.get("entity", "").startswith("text.") for e in c.get("entities", []))
                              and any(e.get("entity") in [IDS[k] for k in keys] for e in c.get("entities", []))])

    def test_the_0_16_lines_stay(self):
        """0.16.0: the effective limit with its reason, the hint 'no notify service' right below that switch, the paused wallbox."""
        settings = _view(build_views(IDS, "de"), "waechter")
        cards = [c for s in settings["sections"] for c in s["cards"]]
        i = next(n for n, c in enumerate(cards) if c.get("entity") == IDS["notify_intervention"])
        self.assertIn("notify_hint", cards[i + 1]["content"])
        for word in ("effective_limit_kw", "limit_note", "paused_by_guard"):
            self.assertIn(word, cards[i + 1]["content"])
        today = json.dumps(_view(build_views(IDS, "de"), "heute"), ensure_ascii=False)
        self.assertIn("effective_limit_kw", today)
        self.assertIn("paused_by_guard", today)

    def test_titled_entities_cards_have_no_header_toggle(self):
        """The header toggle of an entities card flips all its switches at once (it could switch on "carry out the plan")."""
        for planners in (None, [{"name": "Car", "plan": "sensor.car_charge_plan", "ready": None}]):
            for card in _cards(build_views(IDS, "en", planners)):
                if card["type"] == "entities" and card.get("title"):
                    self.assertIs(card.get("show_header_toggle"), False, card["title"])

    def test_german_text_in_german_installations(self):
        self.assertEqual(build_views(IDS, "de")[0]["title"], "Heute")
        self.assertEqual(build_views(IDS, "en")[0]["title"], "Today")

    def test_marketplace_never_the_other_word(self):
        for lang in ("de", "en"):
            text = json.dumps(build_views(IDS, lang, plugwhen=False), ensure_ascii=False)
            self.assertIn("Marketplace", text)
            self.assertNotIn("HACS", text)


class MissingSensorTests(unittest.TestCase):
    """18.11.2026: right after a restart the dashboard drew before the status sensor was back - 'None' has no attribute
    'attributes' in the log. `is defined` does not help (a missing entity is None, which is defined): the guard must test it."""

    def test_no_unguarded_attribute_access(self):
        import re

        text = json.dumps(build_views(IDS, "de", evcc=True))
        self.assertNotIn("is defined else {}", text)
        bare = [m.group(0) for m in re.finditer(r"states(\[[^\]]+\]|\.[a-z_]+\.[a-z0-9_]+)\.attributes(?! if states)", text)]
        self.assertEqual(bare, [])


if __name__ == "__main__":
    unittest.main()


class SourcesCardTests(unittest.TestCase):
    """User 2026-11-09: the card 'Sources compared' is shipped, but only shown when evcc is entered."""

    @staticmethod
    def _sources(views):
        return [c for c in _cards(views) if c.get("type") == "markdown" and ("Quellen im Vergleich" in c["content"] or "Sources compared" in c["content"])]

    def test_without_evcc_there_is_no_card(self):
        for lang in ("de", "en"):
            self.assertEqual(self._sources(build_views(IDS, lang)), [])

    def test_with_evcc_there_is_exactly_one_card(self):
        for lang, word in (("de", "Dein Sensor"), ("en", "Your sensor")):
            cards = self._sources(build_views({**IDS, "grid_power_sensor": "sensor.grid"}, lang, evcc=True))
            self.assertEqual(len(cards), 1)
            self.assertIn(word, cards[0]["content"])
            self.assertIn("grid_evcc_kw", cards[0]["content"])

    def test_with_evcc_but_without_own_sensor_the_card_still_builds(self):
        cards = self._sources(build_views(IDS, "de", evcc=True))
        self.assertEqual(len(cards), 1)
        self.assertNotIn("@GP@", cards[0]["content"])


class PlugwhenHintTests(unittest.TestCase):
    """The quiet card 'Goes well with: Plugwhen': only while the car planner is known not to be installed."""

    def test_card_only_while_plugwhen_is_missing(self):
        for lang, head, after in (("de", "Passt dazu: Plugwhen", "Dashboard neu erstellen"),
                                  ("en", "Goes well with: Plugwhen", "create the dashboard again")):
            views = build_views(IDS, lang, plugwhen=False)
            overview = views[0]["sections"]
            card = [s for s in overview if s["cards"][0].get("heading") == head]
            self.assertEqual(len(card), 1)
            text = json.dumps(card[0], ensure_ascii=False)
            self.assertIn("repository=plugwhen", text)              # straight into the marketplace
            self.assertIn("aiwhatelse.eu/plugwhen", text)
            self.assertIn(after, text)
            self.assertEqual(overview[-1]["cards"][0]["heading"], views[0]["sections"][-1]["cards"][0]["heading"])
            for v in views[1:]:
                self.assertNotIn("Plugwhen", json.dumps(v, ensure_ascii=False))   # only once, in the overview
        json.dumps(build_views(IDS, "de", plugwhen=False))          # serialisable for the storage

    def test_no_card_when_installed_unknown_or_chosen_as_planner(self):
        planner = [{"name": "Car", "plan": "sensor.p", "ready": "sensor.r"}]
        for kwargs in ({"plugwhen": True}, {"plugwhen": None}, {}, {"plugwhen": False, "planners": planner}):
            for lang in ("de", "en"):
                text = json.dumps(build_views(IDS, lang, **kwargs), ensure_ascii=False).replace("Plugwhen)", "")
                for coupling in ("Pause mit Plugwhen koppeln", "gleichzeitig in Plugwhen", "Link pause with Plugwhen",
                                 "at the same time in Plugwhen"):   # 0.16.1: the pause coupled with Plugwhen, not the hint card
                    text = text.replace(coupling, "")
                self.assertNotIn("Plugwhen", text)

    def _hint_text(self, lang, predictive="on", **kwargs):
        """The markdown of the card, rendered (the switch 'throttle ahead by forecast' has the state `predictive`)."""
        head = {"de": "Passt dazu: Plugwhen", "en": "Goes well with: Plugwhen"}[lang]
        views = build_views(IDS, lang, plugwhen=False, **kwargs)
        card = [s for s in views[0]["sections"] if s["cards"][0].get("heading") == head]
        self.assertEqual(len(card), 1)
        content = card[0]["cards"][1]["content"]
        try:
            import jinja2
        except ImportError:
            raise unittest.SkipTest("jinja2 not installed")
        env = jinja2.Environment()
        env.globals["is_state"] = lambda eid, st: eid == IDS["predictive"] and st == predictive
        return env.from_string(content).render()

    @staticmethod
    def _bullets(text):
        return [ln for ln in text.splitlines() if ln.startswith("- ")]

    def test_without_a_wallbox_a_short_general_list(self):
        for lang, keys in (("de", ("Sonne", "Ladeplan", "Pause", "Kosten")), ("en", ("Sun", "charge plan", "Pause", "Cost"))):
            text = self._hint_text(lang)
            bullets = self._bullets(text)
            self.assertEqual(len(bullets), 4, bullets)
            for key in keys:
                self.assertTrue(any(key in b for b in bullets), (lang, key))
            for no in ("Reserve", "reserve", "Wallbox", "wallbox", "evcc"):
                self.assertNotIn(no, "\n".join(bullets))
            self.assertIn("repository=plugwhen", text)

    def test_with_a_wallbox_the_list_names_it_and_follows_the_throttle_switch(self):
        for lang, word, reserve in (("de", "genau diese Wallbox", "Reserve"), ("en", "exactly this wallbox", "reserve")):
            on = self._bullets(self._hint_text(lang, "on", wallbox="wallbox"))
            off = self._bullets(self._hint_text(lang, "off", wallbox="wallbox"))
            self.assertTrue(word in on[0] and word in off[0])
            self.assertEqual((len(on), len(off)), (6, 5))                  # 4 to 6 points
            self.assertTrue(any(reserve in b for b in on))
            self.assertFalse(any(reserve in b for b in off))               # the switch is off: no reserve point
            self.assertNotIn("evcc", "\n".join(on))

    def test_with_evcc_and_with_a_battery(self):
        for lang, evcc, sun_batt in (("de", "Plugwhen schreibt den Plan in evcc", "Speicher"),
                                     ("en", "Plugwhen writes the plan into evcc", "battery")):
            text = self._hint_text(lang, wallbox="evcc")
            self.assertIn(evcc, text)
            self.assertNotIn(sun_batt, text)
            self.assertNotIn("genau diese Wallbox", text)
            with_battery = self._hint_text(lang, wallbox="evcc", battery=True)
            self.assertIn(sun_batt, with_battery)
            self.assertLessEqual(len(self._bullets(with_battery)), 6)
            # a battery alone does not make a wallbox list
            self.assertNotIn(sun_batt, self._hint_text(lang, battery=True))

    def test_no_list_without_the_card_and_no_hacs_in_the_texts(self):
        for lang in ("de", "en"):
            for kwargs in ({"plugwhen": True, "wallbox": "wallbox"}, {"plugwhen": None}):
                text = json.dumps(build_views(IDS, lang, **kwargs), ensure_ascii=False)
                self.assertNotIn("Plugwhen**", text)
                self.assertNotIn("Sonne zuerst", text)
                self.assertNotIn("Sun first", text)
            for kw in ({}, {"wallbox": "wallbox"}, {"wallbox": "evcc", "battery": True}):
                visible = self._hint_text(lang, **kw).replace(PLUGWHEN_LINK, "")
                self.assertNotIn("hacs", visible.lower())
                self.assertIn("Marketplace", visible)

    def test_points_that_come_with_plugwhen_0_11_say_so(self):
        """Reserve, earlier start, linked pause and cost are in Plugwhen 0.11 (not released yet): the list says from which version."""
        for lang, marker in (("de", "ab Plugwhen 0.11"), ("en", "from Plugwhen 0.11")):
            bullets = self._bullets(self._hint_text(lang, "on", wallbox="wallbox"))
            for key in (("Reserve", "Pause", "Kosten") if lang == "de" else ("reserve", "Pause", "Cost")):
                hit = [b for b in bullets if key in b]
                self.assertEqual(len(hit), 1, (lang, key))
                self.assertIn(marker, hit[0], (lang, key))
            for key in (("Sonne", "Ladeplan") if lang == "de" else ("Sun", "charge plan")):
                self.assertNotIn(marker, [b for b in bullets if key in b][0])

    def test_the_dashboard_service_passes_the_set_up(self):
        src = (Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "__init__.py").read_text(
            encoding="utf-8")
        self.assertIn("wallbox=wallbox", src)
        self.assertIn('battery="battery" in kinds', src)

    def test_the_card_sits_at_the_end_of_today_and_the_feedback_at_the_end_of_the_settings(self):
        """Like Plugwhen: 'Goes well with' at the end of the first tab, the feedback at the end of the settings."""
        views = build_views(IDS, "de", plugwhen=False)
        self.assertEqual(views[0]["sections"][-1]["cards"][0].get("heading"), "Passt dazu: Plugwhen")
        self.assertEqual(_view(views, "waechter")["sections"][-2]["cards"][0].get("heading"), "Rückmeldung und Daten teilen")
        self.assertEqual(_view(views, "waechter")["sections"][-1]["cards"][0].get("heading"), "Fehlerbericht")


class FeedbackLikePlugwhenTests(unittest.TestCase):
    """Wunsch 28.11.2026: die Rückmeldung sieht aus wie in Plugwhen. Zwei Abschnitte am Ende der Einstellungen: „Rückmeldung und
    Daten teilen“ (Erklärung, Text, Senden, Anonyme Daten teilen) und „Fehlerbericht“ (eine Karte mit Fehlerbericht senden)."""

    HEADS = {"de": ("Rückmeldung und Daten teilen", "Fehlerbericht", "Text", "Senden", "Anonyme Daten teilen", "Fehlerbericht senden"),
             "en": ("Feedback and data sharing", "Bug report", "Text", "Send", "Share anonymous data", "Send bug report")}

    def test_two_sections_in_the_order_of_plugwhen(self):
        for lang, (h1, h2, n_text, n_send, n_share, n_report) in self.HEADS.items():
            sections = _view(build_views(IDS, lang), "waechter")["sections"]
            fb, bug = sections[-2]["cards"], sections[-1]["cards"]
            self.assertEqual(fb[0], {"type": "heading", "heading": h1, "icon": "mdi:message-text-outline"}, lang)
            self.assertEqual([c["type"] for c in fb], ["heading", "markdown", "entities"], lang)
            self.assertEqual(fb[2]["entities"], [{"entity": IDS["feedback_text"], "name": n_text},
                                                 {"entity": IDS["feedback_send"], "name": n_send},
                                                 # 0.16.2: the switch *News* (as in Plugwhen)
                                                 {"entity": IDS["news"], "name": "Nachrichten" if lang == "de" else "News"}],
                             lang)   # the sharing switch sits under the device check (03.12.2026)
            self.assertEqual(bug[0], {"type": "heading", "heading": h2, "icon": "mdi:bug-outline"}, lang)
            self.assertEqual(bug[1:], [{"type": "entities", "show_header_toggle": False,
                                        "entities": [{"entity": IDS["feedback_report"], "name": n_report}]}], lang)

    def test_the_text_explains_sending_and_sharing(self):
        for lang, words in {"de": ("was gesendet wurde", "*Anonyme Daten teilen*", "Entitäts-IDs"),
                            "en": ("what was sent", "*Share anonymous data*", "entity ids")}.items():
            text = _view(build_views(IDS, lang), "waechter")["sections"][-2]["cards"][1]["content"]
            for w in words:
                self.assertIn(w, text, lang)
            self.assertNotIn("HACS", text)

    def test_without_the_report_button_no_bug_report_section(self):
        ids = {k: v for k, v in IDS.items() if k != "feedback_report"}
        sections = _view(build_views(ids, "de"), "waechter")["sections"]
        self.assertEqual(sections[-1]["cards"][0]["heading"], "Rückmeldung und Daten teilen")
        self.assertNotIn("Fehlerbericht", [s["cards"][0].get("heading") for s in sections])

    def test_the_device_check_keeps_its_switch_and_every_entity_stays(self):
        views = build_views(IDS, "de")
        check = next(s for s in _view(views, "waechter")["sections"] if s["cards"][0].get("icon") == "mdi:stethoscope")
        self.assertIn(IDS["share_usage"], json.dumps(check))
        dump = json.dumps(views)
        not_shown = {"allowed", "cost_without", "quarter_energy", "saved_now"}   # never on the dashboard (as before)
        self.assertEqual({k for k, eid in IDS.items() if eid not in dump}, not_shown)
        self.assertEqual([v["path"] for v in views], ["heute", "statistik", "waechter"])

    def test_the_fleet_hint_names_the_new_heading(self):
        import dashboard
        self.assertIn("*Rückmeldung und Daten teilen*", dashboard.TEXTS["de"]["adv_fleet_hint"])
        self.assertIn("*Feedback and data sharing*", dashboard.TEXTS["en"]["adv_fleet_hint"])


class CheckLearningTests(unittest.TestCase):
    """User 21.11.2026: "Jackery: lernt noch (0/15)" was read as days. The card now says per device what the service counts."""

    @staticmethod
    def _render(lang, device):
        try:
            import jinja2
        except ImportError:
            raise unittest.SkipTest("jinja2 not installed")
        card = [c for c in _cards(build_views(IDS, lang)) if c.get("type") == "markdown" and "state_attr(s, 'devices')" in c["content"]]
        attrs = {"checked_at": "2026-11-21T08:05", "devices": [{"name": "Gerät", "status": "learning", "found": [], **device}]}
        env = jinja2.Environment()
        env.globals.update(states=lambda e: "learning", state_attr=lambda e, a: attrs.get(a))
        return env.from_string(card[0]["content"]).render().splitlines()[0]

    def test_every_kind_names_what_is_counted(self):
        cases = [
            ({"kind": "battery", "art": None, "learning": [0, 15]},
             "lernt noch (0 von 15 Ladehüben ab 40 %)", "still learning (0 of 15 charge swings of 40 %+)"),
            ({"kind": "switch", "art": "pump", "learning": [3, 20]},
             "lernt noch (3 von 20 Läufen ab 10 Minuten)", "still learning (3 of 20 runs of 10 min+)"),
            ({"kind": "setting", "art": None, "learning": [1, 20]},
             "lernt noch (1 von 20 Läufen ab 10 Minuten)", "still learning (1 of 20 runs of 10 min+)"),
            ({"kind": "throttle", "learning": [2, 20]},
             "lernt noch (2 von 20 Läufen ab 10 Minuten)", "still learning (2 of 20 runs of 10 min+)"),
            ({"kind": "script", "learning": [4, 20]},
             "lernt noch (4 von 20 Läufen ab 10 Minuten)", "still learning (4 of 20 runs of 10 min+)"),
            ({"kind": "wallbox", "art": None, "learning": [1, 3]},
             "lernt noch (1 von 3 gemessenen Ladungen)", "still learning (1 of 3 measured charges)"),
            ({"kind": "evcc", "learning": [0, 3]},
             "lernt noch (0 von 3 gemessenen Ladungen)", "still learning (0 of 3 measured charges)"),
            ({"kind": "setting", "art": "heat_pump", "learning": [3, 21]},
             "lernt noch (3 von 21 Heiztagen unter 15 °C)", "still learning (3 of 21 heating days below 15 °C)"),
            ({"kind": "switch", "art": "water_heater", "learning": [5, 20]},
             "lernt noch (5 von 20 Tagen mit Verbrauch)", "still learning (5 of 20 days with use)"),
            ({"kind": "something_new", "learning": [2, 7]}, "lernt noch (2/7)", "still learning (2/7)"),
            ({"learning": [2, 7]}, "lernt noch (2/7)", "still learning (2/7)"),   # attributes of an older version: no kind, no art
        ]
        for device, de, en in cases:
            self.assertEqual(self._render("de", device), "- **Gerät**: " + de, device)
            self.assertEqual(self._render("en", device), "- **Gerät**: " + en, device)

    def test_the_device_list_carries_the_type_of_device(self):
        src = (Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "coordinator.py").read_text(
            encoding="utf-8")
        self.assertIn('"kind": d.get(D_KIND), "art": d.get(D_ART) or None,', src)


class InstalledTests(unittest.TestCase):
    """'Goes well with': Plugwhen counts as installed only with a loaded config entry. A disabled entry or one that failed to set
    up does nothing, so the card stays."""

    class State(Enum):   # like homeassistant.config_entries.ConfigEntryState
        LOADED = "loaded"
        NOT_LOADED = "not_loaded"
        SETUP_ERROR = "setup_error"
        SETUP_RETRY = "setup_retry"

    def entries(self, *states):
        return [SimpleNamespace(state=s) for s in states]

    def test_only_a_loaded_entry_counts(self):
        S = self.State
        self.assertFalse(is_installed([]))
        self.assertFalse(is_installed(None))
        self.assertFalse(is_installed(self.entries(S.NOT_LOADED)))          # disabled
        self.assertFalse(is_installed(self.entries(S.SETUP_ERROR, S.SETUP_RETRY)))
        self.assertTrue(is_installed(self.entries(S.NOT_LOADED, S.LOADED)))
        self.assertTrue(is_installed(self.entries("loaded")))
        self.assertFalse(is_installed([SimpleNamespace()]))                   # no state at all

    def test_the_dashboard_service_uses_it(self):
        src = (Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "__init__.py").read_text(
            encoding="utf-8")
        self.assertIn('plugwhen=is_installed(hass.config_entries.async_entries("plugwhen"))', src)
        self.assertNotIn('bool(hass.config_entries.async_entries("plugwhen"))', src)
