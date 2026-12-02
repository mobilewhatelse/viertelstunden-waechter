"""User 29.11.2026: the device check was hidden on the tab Settings. Now a small card sits on the tab Today (attribute
`today_chart` of the sensor, drawn by `dashboard_bilder.geraete_heute`); the long card stays under Settings. Both cards say
why a device has "no check" (`values.grund == "unsteady"`: changing devices on one socket)."""

from __future__ import annotations

import json
import re
import unittest
import xml.etree.ElementTree as ET

import sim  # noqa: F401  (puts the integration folder on sys.path)
import dashboard_bilder as bilder
import ui_bausteine as ui
from dashboard import ENTITY_KEYS, build_views
from test_dashboard import SVG, _cards, _env, _render, _view
from test_du_form import formal_hits
from test_farbschema import KARTE, _fill, _rect_vor, _textfarbe, kontrast
from test_ui_bausteine import check_image

IDS = {k: f"{d}.guard_{k}" for k, d in ENTITY_KEYS.items()}

WARN = {"name": "Wärmepumpe", "kind": "setting", "art": "heat_pump", "status": "warn", "learning": None,
        "found": [{"level": "warn", "text": "Die Wärmepumpe braucht seit einer Woche deutlich mehr Strom als sonst."}]}
HINT = {"name": "Boiler", "kind": "setting", "art": "water_heater", "status": "hint", "learning": None,
        "found": [{"level": "hint", "text": "Der Boiler läuft öfter als sonst."}]}
OK1 = {"name": "Wallbox", "kind": "wallbox", "status": "ok", "found": [], "learning": None}
OK2 = {"name": "Hausakku", "kind": "battery", "status": "ok", "found": [], "learning": None}
LEARN = {"name": "Pumpe", "kind": "switch", "status": "learning", "found": [], "learning": [3, 20]}
NONE_UNSTEADY = {"name": "Stecker Küche", "kind": "switch", "status": "none", "found": [], "learning": None,
                 "values": {"laeufe": 55, "grund": "unsteady"}, "measured": {"usual_w": 215}}
NONE_OTHER = {"name": "Skript", "kind": "script", "status": "none", "found": [], "learning": None, "values": {}}
NONE_BARE = {"name": "Skript 2", "kind": "script", "status": "none", "found": [], "learning": None}


def make(devices, lang="de"):
    return bilder.geraete_heute(devices, lang)


class TodayGraphicTests(unittest.TestCase):
    def test_every_state_is_a_valid_image_without_small_text(self):
        cases = {"ok": [OK1, OK2], "warn": [OK1, WARN, HINT], "hint": [OK1, HINT], "learning": [LEARN, LEARN],
                 "mixed": [OK1, LEARN], "none": [NONE_UNSTEADY, NONE_OTHER, NONE_BARE], "all": [WARN, HINT, OK1, OK2, LEARN, NONE_UNSTEADY]}
        for name, devices in cases.items():
            for lang in ("de", "en"):
                svg, alt = make(devices, lang)
                root = check_image(self, svg)
                self.assertEqual(root.find("{http://www.w3.org/2000/svg}title").text, alt, name)
                self.assertNotIn("None", svg + alt, name)
                h = float(root.get("viewBox").split()[3])
                for el in root.iter():
                    tag = el.tag.split("}")[1]
                    if tag == "rect":
                        x, w = float(el.get("x")), float(el.get("width"))
                        self.assertGreaterEqual(x, -0.1, (name, el.attrib))
                        self.assertLessEqual(x + w, ui.BREITE + 0.1, (name, el.attrib))
                        self.assertLessEqual(float(el.get("y")) + float(el.get("height")), h + 0.1, (name, el.attrib))
                    elif tag == "text":
                        x, size = float(el.get("x")), float(el.get("font-size"))
                        width = ui.breite_von(el.text or "", size, el.get("font-weight") == "700")
                        left = {"start": x, "middle": x - width / 2, "end": x - width}[el.get("text-anchor")]
                        self.assertGreaterEqual(left, -1, (name, el.text))
                        self.assertLessEqual(left + width, ui.BREITE + 1, (name, el.text))
                        self.assertLessEqual(float(el.get("y")), h, (name, el.text))

    def test_nothing_to_show_no_graphic(self):
        self.assertEqual(make([], "de"), (None, None))
        self.assertEqual(make(None, "de"), (None, None))
        self.assertEqual(make([{"name": ""}], "de"), (None, None))

    def test_all_fine_says_so_with_the_count_and_a_sign(self):
        svg, alt = make([OK1, OK2, LEARN, LEARN], "de")
        self.assertIn("✓ Alles gut", svg)
        self.assertIn("2 Geräte geprüft", svg)
        self.assertIn("2 Geräte lernen noch", svg)             # only the number, no bar
        self.assertNotIn("3 von 20", svg)
        self.assertIn("✓ Wallbox", svg)
        self.assertIn("Alles gut", alt)
        self.assertIn("2 Geräte geprüft", alt)
        svg, alt = make([OK1], "en")
        self.assertIn("✓ All fine", svg)
        self.assertIn("1 device checked", svg)

    def test_a_warning_comes_first_with_its_sentence(self):
        svg, alt = make([OK1, HINT, WARN], "de")
        self.assertIn("⚠ 1 Warnung", svg)
        self.assertIn("ⓘ 1 Hinweis", svg)
        self.assertNotIn("Alles gut", svg)
        self.assertLess(svg.index("Wärmepumpe"), svg.index("Boiler"))     # warning before note
        self.assertLess(svg.index("Boiler"), svg.index("✓ Wallbox"))      # findings before the devices that are fine
        self.assertIn("Die Wärmepumpe braucht seit einer Woche deutlich mehr Strom als sonst.", alt)
        self.assertIn("3 Geräte geprüft", svg)
        svg, _ = make([WARN, WARN], "de")
        self.assertIn("2 Warnungen", svg)
        svg, _ = make([HINT, HINT], "de")
        self.assertIn("2 Hinweise", svg)
        svg, alt = make([HINT, WARN], "en")
        self.assertIn("1 warning", svg)
        self.assertIn("1 note", svg)

    def test_only_learning_says_the_number(self):
        svg, alt = make([LEARN, LEARN], "de")
        self.assertIn("2 Geräte lernen noch", svg)
        self.assertNotIn("geprüft", svg)
        self.assertNotIn("Alles gut", svg)
        svg, _ = make([LEARN], "en")
        self.assertIn("1 device still learning", svg)

    def test_many_ok_devices_stay_in_two_rows(self):
        devices = [{"name": f"Gerät Nummer {n}", "kind": "switch", "status": "ok", "found": [], "learning": None} for n in range(14)]
        svg, alt = make(devices, "de")
        root = check_image(self, svg)
        ys = {float(r.get("y")) for r in root.iter("{http://www.w3.org/2000/svg}rect") if float(r.get("height")) == ui.CHIP_H}
        self.assertLessEqual(len(ys), 2)
        self.assertIn("weitere", svg)
        self.assertIn("Gerät Nummer 13", alt)                    # all of them in the alt text

    def test_no_check_names_the_reason(self):
        svg, alt = make([NONE_UNSTEADY], "de")
        self.assertIn("kein Check", svg)
        self.assertIn("Leistung zu unterschiedlich (wechselnde Geräte an dieser Steckdose)", re.sub(r"</text><text[^>]*>", " ", svg))
        self.assertIn("Leistung zu unterschiedlich (wechselnde Geräte an dieser Steckdose)", alt)
        self.assertIn("Ein Gerät je Steckdose gibt einen Check", alt)
        _, alt = make([NONE_UNSTEADY], "en")
        self.assertIn("Power too uneven (changing devices on this socket)", alt)
        self.assertIn("One device per socket gives a check", alt)
        for dev in (NONE_OTHER, NONE_BARE):
            _, alt = make([dev], "de")
            self.assertIn("Zu unterschiedlich oder nichts zu prüfen", alt)
            self.assertNotIn("Steckdose", alt)
            _, alt = make([dev], "en")
            self.assertIn("Too varied or nothing to check", alt)

    def test_the_long_card_names_the_reason_too(self):
        svg, alt = bilder.geraete([NONE_UNSTEADY], "de")
        self.assertIn("Leistung zu unterschiedlich (wechselnde Geräte an dieser Steckdose)", alt)
        self.assertIn("Ein Gerät je Steckdose gibt einen Check", alt)
        check_image(self, svg)
        _, alt = bilder.geraete([NONE_UNSTEADY], "en")
        self.assertIn("Power too uneven (changing devices on this socket)", alt)
        _, alt = bilder.geraete([NONE_OTHER], "de")
        self.assertIn("Zu unterschiedlich oder nichts zu prüfen", alt)
        _, alt = bilder.geraete([NONE_BARE], "de")                  # no `values` at all
        self.assertIn("Zu unterschiedlich oder nichts zu prüfen", alt)
        # a device that is fine or learning gets no reason
        _, alt = bilder.geraete([OK1, LEARN], "de")
        self.assertNotIn("unterschiedlich", alt)

    def test_the_texts_use_du(self):
        for d in ([NONE_UNSTEADY, WARN, OK1, LEARN],):
            self.assertEqual(formal_hits(make(d, "de")[1] + make(d, "de")[0]), [])

    def test_alt_text_is_the_same_in_every_colour_scheme(self):
        base = make([WARN, HINT, OK1, LEARN, NONE_UNSTEADY], "de")[1]
        for name in ui.FARBSCHEMATA:
            with ui.im_farbschema(name):
                self.assertEqual(make([WARN, HINT, OK1, LEARN, NONE_UNSTEADY], "de")[1], base, name)


class ContrastTests(unittest.TestCase):
    def test_chips_and_pills_read_in_dark_and_light(self):
        for name in ("dunkel", "hell"):
            with ui.im_farbschema(name):
                p = ui.FARBSCHEMATA[name]
                svg, _ = make([OK1, OK2], "de")
                for wort, key in (("✓ Alles gut", "CHIP_OK"), ("✓ Wallbox", "CHIP_OK")):
                    rect = _rect_vor(svg, wort)
                    self.assertEqual(_fill(rect), p[key], (name, wort))
                    self.assertGreaterEqual(kontrast(_fill(rect), _textfarbe(svg, wort)), 4.5, (name, wort))
                svg, _ = make([WARN, HINT], "de")
                for wort, key in (("⚠ 1 Warnung", "CHIP_WARNUNG"), ("ⓘ 1 Hinweis", "CHIP_INFO")):
                    rect = _rect_vor(svg, wort)
                    self.assertEqual(_fill(rect), p[key], (name, wort))
                    self.assertGreaterEqual(kontrast(_fill(rect), _textfarbe(svg, wort)), 4.5, (name, wort))
                svg, _ = make([NONE_UNSTEADY], "de")
                rect = _rect_vor(svg, "kein Check")
                self.assertGreaterEqual(kontrast(_fill(rect), _textfarbe(svg, "kein Check")), 4.5, name)
                # sentences are in the strong text colour: readable on the card
                svg, _ = make([WARN], "de")
                self.assertGreaterEqual(kontrast(p["TEXT_STARK"], KARTE[name]), 4.5, name)
                self.assertIn(f"fill='{p['TEXT_STARK']}'", svg)


def _today_cards(lang="de"):
    return [s for s in _view(build_views(IDS, lang), "heute")["sections"]
            if IDS["device_check"] in json.dumps(s)]


class DashboardTests(unittest.TestCase):
    def test_today_has_the_card_after_the_last_interventions(self):
        for lang, heading in (("de", "Geräte-Check"), ("en", "Device check")):
            sections = _view(build_views(IDS, lang), "heute")["sections"]
            idx = [i for i, s in enumerate(sections) if IDS["device_check"] in json.dumps(s)]
            self.assertEqual(len(idx), 1, lang)
            sec = sections[idx[0]]
            self.assertEqual(sec["cards"][0]["heading"], heading)
            self.assertEqual(sec["cards"][0]["icon"], "mdi:stethoscope")
            iv = [i for i, s in enumerate(sections) if IDS["interventions_today"] in json.dumps(s)][0]
            self.assertEqual(idx[0], iv + 1, lang)               # right after "Letzte Eingriffe"

    def test_the_card_is_hidden_without_the_sensor(self):
        for card in _today_cards()[0]["cards"]:
            self.assertEqual(card["visibility"], [{"condition": "state", "entity": IDS["device_check"], "state_not": "unavailable"}])

    def test_the_long_card_stays_under_settings(self):
        settings = json.dumps(_view(build_views(IDS, "de"), "waechter"))
        self.assertIn("state_attr('" + IDS["device_check"] + "', 'chart')", settings)
        self.assertIn(IDS["share_usage"], settings)

    def _md(self, lang="de"):
        return [c for c in _today_cards(lang)[0]["cards"] if c.get("type") == "markdown"][0]

    def test_markdown_states(self):
        d = self._md("de")
        self.assertIs(d["show_empty"], False)
        a = {"today_chart": SVG, "today_chart_alt": "Geräte-Check: Alles gut [1]", "checked_at": "2026-11-29T08:05"}
        out = _render(d["content"], "ok", a)
        self.assertIn("![Geräte-Check: Alles gut (1)](data:image/svg+xml", out)       # alt text without square brackets
        self.assertIn("Reiter *Einstellungen*", out)
        for st in ("warn", "hint", "learning"):
            self.assertIn("data:image", _render(d["content"], st, a), st)
        # sharing off: one quiet line with the way to switch it on
        out = _render(d["content"], "sharing_off", {})
        self.assertIn("nur mit *Anonyme Daten teilen*", out)
        self.assertIn("Reiter *Einstellungen* → Karte *Rückmeldung und Daten teilen* (oder *Geräte-Check*) → Schalter *Anonyme Daten teilen*", out)
        self.assertNotIn("data:image", out)
        out = _render(self._md("en")["content"], "sharing_off", {})
        self.assertIn("only with *Share anonymous data*", out)
        self.assertIn("tab *Settings* → card *Feedback and data sharing* (or *Device check*) → switch on *Share anonymous data*", out)
        # not yet checked, to be confirmed, no graphic, sensor away
        self.assertIn("nächsten Stunde", _render(d["content"], "none", {}))
        self.assertIn("/config/repairs", _render(d["content"], "confirm", {}))
        out = _render(d["content"], "none", {"checked_at": "2026-11-29T08:05"})
        self.assertNotIn("data:image", out)
        self.assertTrue(out.strip())
        self.assertEqual(_render(d["content"], "unavailable", {}).strip(), "")

    def test_the_off_line_uses_du(self):
        out = _render(self._md("de")["content"], "sharing_off", {})
        self.assertEqual(formal_hits(out), [])
        self.assertIn("schaltest du", out)

    def test_every_entity_still_there_and_paths(self):
        views = build_views(IDS, "de")
        self.assertEqual([v["path"] for v in views], ["heute", "statistik", "waechter"])

    def test_the_long_card_text_gives_the_reason_for_no_check(self):
        for lang, unsteady, general in (("de", "Leistung zu unterschiedlich (wechselnde Geräte an dieser Steckdose)", "zu unterschiedlich oder nichts zu prüfen"),
                                        ("en", "Power too uneven (changing devices on this socket)", "too uneven or nothing to check")):
            card = [c for c in _cards(build_views(IDS, lang)) if c.get("type") == "markdown" and "'devices'" in c["content"]][0]
            for values, want in (({"grund": "unsteady"}, unsteady), ({}, general), (None, general)):
                dev = {"name": "Stecker", "status": "none", "found": []}
                if values is not None:
                    dev["values"] = values
                attrs = {"checked_at": "2026-11-29T08:05", "devices": [dev]}
                env = _env()
                env.globals.update(states=lambda e: "none", state_attr=lambda e, a: attrs.get(a))
                out = env.from_string(card["content"]).render()
                self.assertIn(want, out, (lang, values))


class SensorTests(unittest.TestCase):
    """The sensor hands the small graphic out as its own attribute, not recorded, none while sharing is off."""

    def _attrs(self, state, checked_at, devices):
        from types import SimpleNamespace
        from test_sensor_bilder import fake, se, sensor
        w = fake()
        w.check_devices = lambda: devices
        w.check = SimpleNamespace(checked_at=checked_at)
        w.check_state = lambda: state
        return sensor(se.DeviceCheckSensor, w), se.DeviceCheckSensor

    def test_today_chart_attribute(self):
        s, cls = self._attrs("warn", "2026-11-29T08:05", [WARN, OK1])
        a = s.extra_state_attributes
        self.assertTrue(a["today_chart"].startswith("<svg"))
        self.assertIn("Geräte-Check", a["today_chart_alt"])
        self.assertTrue(a["chart"].startswith("<svg"))                       # the long one stays
        self.assertLess(len(a["today_chart"]), 8000)                         # small: it is part of every state write
        for k in ("today_chart", "today_chart_alt", "chart", "chart_alt"):
            self.assertIn(k, cls._unrecorded_attributes)

    def test_no_graphic_while_sharing_is_off_or_not_yet_checked(self):
        for state, at in (("sharing_off", None), ("sharing_off", "2026-11-29T08:05"), ("confirm", "2026-11-29T08:05")):
            s, _ = self._attrs(state, at, [OK1])
            a = s.extra_state_attributes
            self.assertIsNone(a["today_chart"], (state, at))
            self.assertIsNone(a["today_chart_alt"], (state, at))

    def test_local_rows_show_before_the_first_server_answer(self):
        # 03.12.2026: sharing switched on again -> the set-up sources show at once, not only after the first check
        s, _ = self._attrs("none", None, [OK1])
        self.assertTrue(s.extra_state_attributes["today_chart"].startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
