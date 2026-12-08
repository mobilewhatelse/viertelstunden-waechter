"""0.16.2: the card *Switch-over hint* on Today (part A, local only).

Only in the mode *Observe*: case 1 (a device, from 3 days observed and 1 "would have intervened" quarter hour in 7 days) tells in
how many quarter hours the guard would have intervened and how to switch it to *Active*; case 2 (no device) how to add one. The
switch *Hide the hint* (default off) hides it; the guard never switches itself. German with decimal comma and "du", English.
The card sits in the section right below *What is going on* (with the news), so Today keeps at most seven sections."""

from __future__ import annotations

import json
import unittest

import sim  # noqa: F401  (puts the integration folder on sys.path)
from dashboard import ENTITY_KEYS, build_views
from test_dashboard import _render

IDS = {k: f"{d}.guard_{k}" for k, d in ENTITY_KEYS.items()}
HINT, HIDDEN = IDS["switch_hint"], IDS["hint_hidden"]


def hint_cards(lang, ids=IDS):
    today = build_views(ids, lang)[0]
    return [c for s in today["sections"] for c in s["cards"] if HINT in json.dumps(c)]


def markdown(lang):
    return next(c for c in hint_cards(lang) if c["type"] == "markdown")["content"]


class EntityTests(unittest.TestCase):
    def test_entity_keys(self):
        self.assertEqual(ENTITY_KEYS["switch_hint"], "sensor")
        self.assertEqual(ENTITY_KEYS["hint_hidden"], "switch")


class PlaceTests(unittest.TestCase):
    def test_in_the_section_below_what_is_going_on(self):
        for lang in ("de", "en"):
            today = build_views(IDS, lang)[0]["sections"]
            self.assertIn(HINT, json.dumps(today[1]), lang)
            self.assertIn(IDS["news"], json.dumps(today[1]), lang)       # the news card stays the first card there
            self.assertEqual(today[1]["cards"][0]["type"], "conditional")
            self.assertNotIn(HINT, json.dumps(today[0]))

    def test_markdown_and_switch_visible_only_while_there_is_a_hint_and_not_hidden(self):
        want = [{"condition": "state", "entity": HINT, "state": ["suggest_active", "no_device"]},
                {"condition": "state", "entity": HIDDEN, "state": "off"}]
        for lang, name in (("de", "Hinweis ausblenden"), ("en", "Hide this hint")):
            cards = hint_cards(lang)
            self.assertEqual([c["type"] for c in cards], ["markdown", "tile"], lang)
            for c in cards:
                self.assertEqual(c["visibility"], want, lang)
            tile = cards[1]
            self.assertEqual((tile["entity"], tile["name"]), (HIDDEN, name))
            self.assertEqual(tile["tap_action"], {"action": "toggle"})

    def test_not_on_week_or_settings(self):
        views = build_views(IDS, "de")
        self.assertNotIn(HINT, json.dumps(views[1:]))

    def test_ids_of_before_still_build(self):
        """A caller with the ids of before (no switch_hint, no hint_hidden): no hint card, no error; the news stay."""
        ids = {k: v for k, v in IDS.items() if k not in ("switch_hint", "hint_hidden")}
        text = json.dumps(build_views(ids, "de"))
        self.assertNotIn("switch_hint", text)
        self.assertIn(IDS["news"], text)
        ids.pop("news")
        json.dumps(build_views(ids, "de"))

    def test_today_keeps_at_most_seven_sections(self):
        for kwargs in ({}, {"plugwhen": False}):
            self.assertLessEqual(len(build_views(IDS, "de", **kwargs)[0]["sections"]), 7)


class TextTests(unittest.TestCase):
    def test_case_1_german(self):
        out = _render(markdown("de"), "suggest_active", {"quarters": 5, "max_over_kw": 2.34, "days": 4})
        self.assertIn("in den letzten 7 Tagen in **5 Viertelstunden** eingegriffen", out)
        self.assertIn("größte Überschreitung 2,3 kW", out)
        self.assertNotIn("2.3", out)
        self.assertIn("*Aktiv*", out)
        self.assertIn("nie selbst", out)

    def test_case_1_english(self):
        out = _render(markdown("en"), "suggest_active", {"quarters": 5, "max_over_kw": 2.34, "days": 4})
        self.assertIn("in **5 quarter hours** in the last 7 days", out)
        self.assertIn("largest overshoot 2.3 kW", out)
        self.assertIn("*Active*", out)

    def test_one_quarter_hour_and_no_overshoot(self):
        de = _render(markdown("de"), "suggest_active", {"quarters": 1, "max_over_kw": 0.0, "days": 3})
        self.assertIn("**1 Viertelstunde**", de)
        self.assertNotIn("Überschreitung", de)
        en = _render(markdown("en"), "suggest_active", {"quarters": 1, "max_over_kw": 0.0, "days": 3})
        self.assertIn("**1 quarter hour**", en)
        self.assertNotIn("overshoot", en)

    def test_case_2(self):
        for lang, words in (("de", ("Noch kein Gerät angelegt", "Wallbox", "/config/integrations/integration/viertelstunden_waechter")),
                            ("en", ("No device set up yet", "wallbox", "/config/integrations/integration/viertelstunden_waechter"))):
            out = _render(markdown(lang), "no_device", {})
            for w in words:
                self.assertIn(w, out, lang)

    def test_case_2_all_devices_observe_only(self):
        for lang, want, wrong in (("de", "Alle deine Geräte stehen auf *Nur beobachten*", "Noch kein Gerät angelegt"),
                                  ("en", "All your devices are on *Observe only*", "No device set up yet")):
            out = _render(markdown(lang), "no_device", {"all_observe_only": True})
            self.assertIn(want, out, lang)
            self.assertNotIn(wrong, out, lang)

    def test_case_2_with_a_planner(self):
        for lang, want in (("de", "Wenn dein Auto-Planer die Wallbox schon steuert"), ("en", "If your car planner already controls the wallbox")):
            self.assertIn(want, _render(markdown(lang), "no_device", {"planner": True}), lang)
            self.assertNotIn(want, _render(markdown(lang), "no_device", {}), lang)

    def test_nothing_without_a_hint(self):
        for lang in ("de", "en"):
            for st in ("none", "unavailable", "unknown"):
                self.assertEqual(_render(markdown(lang), st, {}).strip(), "", (lang, st))

    def test_du_form(self):
        de = json.dumps(hint_cards("de"), ensure_ascii=False)
        for word in (" Sie ", " Ihre ", " Ihnen ", " Ihr "):
            self.assertNotIn(word, de)


if __name__ == "__main__":
    unittest.main()
