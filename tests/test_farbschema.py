"""Farbschema der Grafiken (Option „Farbschema der Grafiken“, Rückmeldung 28.11.2026: im dunklen Thema zu blass).

`mittel` (Standard) = die bisherigen Farben: die erzeugten Bilder bleiben Zeichen für Zeichen gleich. `dunkel`: helle Schrift für
dunkle Themen, `hell`: dunkle Schrift für helle Themen, je mit einem Kontrast von mindestens 4,5:1 auf einem Beispiel-Kartenhintergrund.
Statusfarben und Alt-Texte bleiben in jedem Schema gleich.
"""

from __future__ import annotations

import hashlib
import re
import unittest

import sim  # noqa: F401  (puts the integration folder on sys.path)
import berater as b
import dashboard_bilder as bilder
import ui_bausteine as ui
from test_berater import HEUTE
from test_berater_bilder import result
from test_sensor_bilder import fake, se, sensor

ALT = {"TEXT_STARK": "#7a8599", "TEXT_LEISE": "#8a94a6", "FLAECHE": "#8a94a6"}   # the colours before the option
KARTE = {"dunkel": "#1e2a3d", "hell": "#ffffff"}                                    # an example card background
STATUS = (ui.OK, ui.INFO, ui.WARNUNG, ui.FEHLER, ui.AKZENT, ui.SONNE, ui.NETZ)


def _lum(hexfarbe: str) -> float:
    def ch(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, bb = (int(hexfarbe[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(bb)


def kontrast(a: str, c: str) -> float:
    hi, lo = sorted((_lum(a), _lum(c)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def bilder_alle(lang="de", scheme=None) -> list[tuple[str | None, str | None]]:
    """A broad set of graphics: the building blocks, the advisor and the sensors of Today and Week (they draw in the scheme of
    their option, `scheme`; the others in the scheme set around the call)."""
    long = "Ein sehr langer Text, der auf einem Handy nie über den Rand laufen darf, auch nicht bei 400 px"
    blocks = [
        ui.kacheln(4, [(9.8, "kW", "Spitze heute"), (12, "", "Eingriffe heute")]), ui.fortschritt(4, 30, 392, [(60, ui.AKZENT)], ziel=80),
        ui.zielmarke_hohl(4, 30, 392, 90), ui.stapel(4, 30, 392, [(2, ui.AKZENT), (1, ui.FEHLER)], 4), ui.spur(4, 396, 40, 70),
        ui.marke(396, 40, "über der Grenze", ui.FEHLER), ui.chips(4, 40, [("uhr", "ab 17:30", ui.AKZENT)]),
        ui.legende(4, 40, [("quadrat", ui.AKZENT, "typisch"), ("strich", ui.TEXT_STARK, "Grenze")]), ui.text(4, 20, "leise"),
    ]
    out = [(ui.svg(120, "Test", body), "Test") for body in blocks]
    out += [(ui.hinweis(long, ui.WARNUNG), "h"),
            (ui.zeitstrahl(long, [{"main": "Mo 17:30", "sub": "heute", "title": long, "line": long, "right": "9,8 kW",
                                   "right_sub": "Spitze", "mark": "now", "filled": True}]), "z")]
    r = result(lang, shared=True)
    out += [bilder.ratschlaege(r["advice"], r["status"], lang), bilder.spitzen_uhr(r["pattern"], lang),
            bilder.grenze_test(r["limit_test"], lang, "EUR"), bilder.tag_im_detail(r["day"], lang), bilder.flotte(r["fleet"], lang)]
    w = fake()
    if scheme:
        w.cfg = {"chart_scheme": scheme}
    for cls in (se.LastQuarterSensor, se.TodayPeakSensor, se.MonthPeakSensor, se.QuarterForecastSensor):
        a = sensor(cls, w).extra_state_attributes
        out.append((a.get("chart"), a.get("chart_alt")))
    return out


def fingerabdruck(items) -> str:
    return hashlib.sha256("\n".join(f"{s}\t{a}" for s, a in items).encode("utf-8")).hexdigest()


# the graphics of bilder_alle() drawn with the colours in ALT: before the option was added (28.11.2026) the fingerprint was
# 2174a7e7…; the peak clock then got its explanation and the most frequent window (same colours, new text): aabca0ab…
# (aabca0abf96f9d566aee1c8df1654c5184f49a2db4edc161d9b2e49ba4bd8178). The peak clock then got its colours (day parts on the
# ring, dots yellow to red, the window as an arc; user 28.11.2026 "more colour"): it was deliberately set anew, all the other
# graphics stay exactly as they were (OHNE_UHR, unchanged since aabca0ab…).
VORHER = "cb909a258c0874c28e073312e1df2e86e42668a7555fc2728ea2369d3dc35240"
OHNE_UHR = "6d99af0fbbaa688efb2048c37ff2f676201d4034a42f0c5c5b387b164777d78d"
# the peak clock alone (before its colours: ca1121b96dfb03f46a06d447f78b0ba35fc4baa4e9f532f7b1291f7577dbcc41)
UHR = "e90e2b1611b5b058caa9147981a97a4fc2be1bfbe7a3b0bb62190e6f0f187e81"
UHR_INDEX = 12                                                                      # its place in bilder_alle()


def ohne_uhr(items):
    return items[:UHR_INDEX] + items[UHR_INDEX + 1:]


class StandardTests(unittest.TestCase):
    def test_default_is_mittel_with_the_old_colours(self):
        self.assertEqual(ui.SCHEMA_STANDARD, "mittel")
        self.assertEqual(ui.FARBSCHEMATA["mittel"], ALT)
        for k, v in ALT.items():
            self.assertEqual(getattr(ui, k), v, k)

    def test_mittel_draws_exactly_as_before(self):
        with ui.im_farbschema("mittel"):
            items = bilder_alle()
            self.assertEqual(fingerabdruck(items), VORHER)
            self.assertEqual(fingerabdruck(ohne_uhr(items)), OHNE_UHR)
        self.assertEqual(fingerabdruck(bilder_alle()), VORHER)        # without any scheme set: the same

    def test_the_clock_is_at_its_place(self):
        r = result("de", shared=True)
        self.assertEqual(bilder_alle()[UHR_INDEX], bilder.spitzen_uhr(r["pattern"], "de"))
        self.assertEqual(fingerabdruck([bilder_alle()[UHR_INDEX]]), UHR)

    def test_mittel_uses_only_the_old_colours(self):
        allowed = {c.lower() for c in (*ALT.values(), *STATUS, "#ffffff", "#fafafa")}
        uhr = {c.lower() for c in (*bilder.UHR_HOEHE, *(f for *_, f in bilder.TAGESZEITEN))}
        for i, (svg, _) in enumerate(bilder_alle()):
            if svg:
                # only the peak clock has the colours of the day parts and of the height (and the others never)
                self.assertLessEqual({c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}", svg)},
                                     allowed | uhr if i == UHR_INDEX else allowed, svg[:120])

    def test_after_another_scheme_mittel_is_back(self):
        with ui.im_farbschema("dunkel"):
            self.assertEqual(ui.TEXT_STARK, ui.FARBSCHEMATA["dunkel"]["TEXT_STARK"])
        self.assertEqual(fingerabdruck(bilder_alle()), VORHER)

    def test_unknown_scheme_is_mittel(self):
        for name in (None, "", "lila", 3):
            with ui.im_farbschema(name):
                self.assertEqual(ui.TEXT_STARK, ALT["TEXT_STARK"], name)
        self.assertEqual(ui.farbschema_name(None), "mittel")


class KontrastTests(unittest.TestCase):
    def test_text_colours_read_on_their_card(self):
        for name, karte in KARTE.items():
            p = ui.FARBSCHEMATA[name]
            for k in ("TEXT_STARK", "TEXT_LEISE"):
                self.assertGreaterEqual(kontrast(p[k], karte), 4.5, (name, k, p[k]))
            self.assertGreaterEqual(kontrast(p["TEXT_STARK"], karte), kontrast(p["TEXT_LEISE"], karte), name)  # titles strongest

    def test_status_colours_stay(self):
        before = [c for c in STATUS]
        for name in ui.FARBSCHEMATA:
            with ui.im_farbschema(name):
                self.assertEqual([ui.OK, ui.INFO, ui.WARNUNG, ui.FEHLER, ui.AKZENT, ui.SONNE, ui.NETZ], before, name)

    def test_every_scheme_is_used_by_every_graphic(self):
        old = {v.lower() for v in ALT.values()}
        for name in ("dunkel", "hell"):
            with ui.im_farbschema(name):
                items = bilder_alle(scheme=name)
                akzent = set(ui.satt(ui.AKZENT))                            # a saturated chip in the accent: darkened
            new = {v.lower() for v in ui.FARBSCHEMATA[name].values()} | akzent
            for svg, _ in items:
                if not svg:
                    continue
                farben = {c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}", svg)}
                self.assertFalse(farben & old, (name, svg[:120]))           # no old grey left anywhere
                self.assertTrue(farben & new, (name, svg[:120]))

    def test_alt_texts_do_not_change(self):
        base = [a for _, a in bilder_alle()]
        for name in ("dunkel", "hell"):
            with ui.im_farbschema(name):
                self.assertEqual([a for _, a in bilder_alle(scheme=name)], base, name)


class TitelTests(unittest.TestCase):
    """Rückmeldung 28.11.2026: die Überschrift „Dein Tag: …“ war im dunklen Thema blass. Jede Berater-Grafik zeichnet ihren
    Titel in der starken Textfarbe des Schemas, fett, in Titelgröße."""

    def test_advisor_titles_in_the_strong_colour(self):
        for name in ui.FARBSCHEMATA:
            with ui.im_farbschema(name):
                r = result("de", shared=True)
                titles = {"Spitzen-Uhr": bilder.spitzen_uhr(r["pattern"], "de")[0],
                          "Grenze testen": bilder.grenze_test(r["limit_test"], "de", "EUR")[0],
                          "Dein Tag:": bilder.tag_im_detail(r["day"], "de")[0],
                          "Flotten-Vergleich": bilder.flotte(r["fleet"], "de")[0],
                          "Noch kein Rat": bilder.ratschlaege([], b.berater({}, [], {}, [], HEUTE)["status"], "de")[0]}
                for word, svg in titles.items():
                    m = re.search(r"<text [^>]*fill='(#[0-9a-f]{6})' font-weight='700' font-size='(\d+)'>" + re.escape(word), svg)
                    self.assertIsNotNone(m, (name, word))
                    self.assertEqual(m.group(1), ui.FARBSCHEMATA[name]["TEXT_STARK"], (name, word))
                    self.assertEqual(int(m.group(2)), ui.S_TITEL, (name, word))


def _hls(hexfarbe: str) -> tuple[float, float, float]:
    import colorsys
    return colorsys.rgb_to_hls(*(int(hexfarbe[i:i + 2], 16) / 255 for i in (1, 3, 5)))


def _rect_vor(svg: str, wort: str) -> str:
    """The last <rect …/> before the text `wort` (the background of its chip)."""
    i = svg.rindex(wort)
    return re.findall(r"<rect [^>]*/>", svg[:i])[-1]


def _fill(tag: str) -> str:
    return re.search(r"fill='(#[0-9a-fA-F]{6})'", tag).group(1)


def _textfarbe(svg: str, wort: str) -> str:
    return re.findall(r"<text [^>]*fill='(#[0-9a-fA-F]{6})'[^>]*>[^<]*" + re.escape(wort), svg)[-1]


class SattTests(unittest.TestCase):
    """Rückmeldung 28.11.2026: der Chip „✓ alles gut“ im Geräte-Check war in einem dunklen Thema ein fast graues Feld. In den
    Schemata `dunkel` und `hell` sind Chips, Kapseln und Statuskreise satt: der Hintergrund voll in der Statusfarbe, Text und
    Zeichen weiß oder sehr dunkel mit einem Kontrast von mindestens 4,5:1. `mittel` bleibt wie es war (Fingerabdruck oben)."""

    SATT = ("dunkel", "hell")
    FARBEN = (ui.OK, ui.INFO, ui.WARNUNG, ui.FEHLER, ui.AKZENT_WAECHTER, ui.AKZENT_PLUGWHEN, ui.SONNE, ui.NETZ)

    def test_mittel_has_no_saturated_chips(self):
        with ui.im_farbschema("mittel"):
            for f in (*self.FARBEN, ui.FLAECHE):
                self.assertIsNone(ui.satt(f), f)

    def test_every_chip_colour_reads(self):
        for name in self.SATT:
            with ui.im_farbschema(name):
                for f in (*self.FARBEN, ui.FLAECHE, ui.TEXT_LEISE, "#00ff00", "none"):
                    bg, fg = ui.satt(f)
                    self.assertGreaterEqual(kontrast(bg, fg), 4.5, (name, f, bg, fg))
                    self.assertEqual(ui.kontrast(bg, fg), kontrast(bg, fg))

    def test_the_colours_are_saturated(self):
        for name in self.SATT:
            p = ui.FARBSCHEMATA[name]
            for key, (h0, h1) in {"CHIP_OK": (90, 150), "CHIP_INFO": (180, 230), "CHIP_WARNUNG": (30, 55), "CHIP_FEHLER": (350, 370)}.items():
                h, l, s = _hls(p[key])
                hue = h * 360 if h * 360 >= 30 else h * 360 + 360
                self.assertGreaterEqual(s, 0.45, (name, key))                     # full colour, never a grey
                self.assertTrue(h0 <= hue <= h1 or h0 <= h * 360 <= h1, (name, key, hue))
            h, l, s = _hls(p["CHIP_NEUTRAL"])
            self.assertLess(s, 0.15, name)                                         # a clear mid grey
            self.assertTrue(0.3 <= l <= 0.55, (name, l))
            for card in KARTE.values():
                self.assertGreaterEqual(kontrast(p["CHIP_NEUTRAL"], card), 1.6, (name, card))   # stands out on the card
            with ui.im_farbschema(name):
                bg, _ = ui.satt(ui.AKZENT_WAECHTER)
            self.assertGreaterEqual(_hls(bg)[2], 0.45, name)                       # learning: a saturated blue-green

    def test_ok_chip_of_the_device_check(self):
        from test_dashboard_bilder import DEVICES
        for name in self.SATT:
            with ui.im_farbschema(name):
                svg, alt = bilder.geraete(DEVICES, "de")
                p = ui.FARBSCHEMATA[name]
                for wort, key in (("✓ alles gut", "CHIP_OK"), ("⚠ Warnung", "CHIP_WARNUNG"), ("kein Check", "CHIP_NEUTRAL")):
                    rect = _rect_vor(svg, wort)
                    self.assertEqual(_fill(rect), p[key], (name, wort))
                    self.assertNotIn("fill-opacity", rect, (name, wort))
                    self.assertGreaterEqual(kontrast(_fill(rect), _textfarbe(svg, wort)), 4.5, (name, wort))
                rect = _rect_vor(svg, "lernt noch")
                self.assertNotIn("fill-opacity", rect)
                self.assertGreaterEqual(kontrast(_fill(rect), _textfarbe(svg, "lernt noch")), 4.5, name)
                self.assertIn("✓ alles gut", svg)                                 # the sign stays: never colour alone

    def test_advisor_pills_and_status_marks(self):
        for name in self.SATT:
            with ui.im_farbschema(name):
                r = result("de", shared=True)
                svg, _ = bilder.ratschlaege(r["advice"], r["status"], "de")
                for wort in ("➜", "ⓘ Info"):
                    if wort in svg:
                        rect = _rect_vor(svg, wort)
                        self.assertNotIn("fill-opacity", rect, (name, wort))
                        self.assertGreaterEqual(kontrast(_fill(rect), _textfarbe(svg, wort)), 4.5, (name, wort))
                m = ui.marke(396, 40, "über der Grenze", ui.FEHLER)
                self.assertIn(f"fill='{ui.FARBSCHEMATA[name]['CHIP_FEHLER']}'", m)
                c = ui.chips(4, 40, [("uhr", "ab 17:30", ui.AKZENT)])
                self.assertNotIn("fill-opacity", c)
                self.assertGreaterEqual(kontrast(_fill(_rect_vor(c, "ab 17:30")), _textfarbe(c, "ab 17:30")), 4.5)
                z = ui.zeitstrahl("T", [{"main": "Mo", "title": "x", "right": "9,8 kW"}])
                self.assertGreaterEqual(kontrast(_fill(_rect_vor(z, "9,8 kW")), _textfarbe(z, "9,8 kW")), 4.5)
                for svg in (ui.hinweis("Achtung", ui.WARNUNG), bilder.jetzt(7.2, 9.5, 10.0, "de")[0],
                            bilder.spitzen_uhr(r["pattern"], "de")[0]):
                    for kreis in re.findall(r"<circle [^>]*r='(?:10|8)' fill='#[0-9a-f]{6}' fill-opacity[^>]*/>", svg):
                        self.fail((name, kreis))                                   # status discs: full colour


class SensorTests(unittest.TestCase):
    """The option is set in the sensor right before it draws, and only there; afterwards the default is back."""

    def test_the_option_colours_the_graphic_of_a_sensor(self):
        w = fake()
        s = sensor(se.LastQuarterSensor, w)
        default = s.extra_state_attributes["chart"]
        w.cfg = {"chart_scheme": "dunkel"}
        dark = s.extra_state_attributes["chart"]                      # the cache knows the scheme: drawn again
        self.assertNotEqual(dark, default)
        self.assertIn(ui.FARBSCHEMATA["dunkel"]["TEXT_STARK"], dark)
        self.assertEqual(ui.TEXT_STARK, ALT["TEXT_STARK"])            # the default is back after drawing
        w.cfg = {"chart_scheme": "mittel"}
        self.assertEqual(s.extra_state_attributes["chart"], default)
        w.cfg = {}
        self.assertEqual(s.extra_state_attributes["chart"], default)

    def test_the_advisor_graphics_follow_too(self):
        from test_berater_entities import guard
        w = guard()
        w.cfg = {"chart_scheme": "hell"}
        a = sensor(se.AdvisorSensor, w).extra_state_attributes
        for k in ("chart", "clock_chart", "limit_chart", "day_chart"):
            self.assertIn(ui.FARBSCHEMATA["hell"]["TEXT_STARK"], a[k], k)


class OptionTests(unittest.TestCase):
    """The option in the general settings of the guard, with its texts in every language."""

    def test_the_schemes_of_the_option_are_those_of_the_building_blocks(self):
        import const
        self.assertEqual(const.CHART_SCHEMES, list(ui.FARBSCHEMATA))
        self.assertEqual(const.CHART_SCHEME_DEFAULT, ui.SCHEMA_STANDARD)

    def test_the_option_is_in_the_settings(self):
        import inspect
        from pathlib import Path
        src = (Path(sim.__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "config_flow.py").read_text(encoding="utf-8")
        general = src[src.index("def _general_schema"):src.index("LOCAL_EVCC_URLS")]
        self.assertIn("CONF_CHART_SCHEME", general)
        self.assertIn("translation_key=CONF_CHART_SCHEME", general)
        init = (Path(sim.__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("im_farbschema", init)                    # the dashboard (sources graphic) is built in the scheme too

    def test_texts_in_every_language(self):
        import json
        from pathlib import Path
        pkg = Path(sim.__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
        names = {"strings.json": ("Colour scheme", "Mid tones", "Dark", "Light"), "translations/en.json": ("Colour scheme",),
                 "translations/de.json": ("Farbschema der Grafiken", "Mittel", "Dunkel", "Hell")}
        for f, words in names.items():
            d = json.loads((pkg / f).read_text(encoding="utf-8"))
            init = d["options"]["step"]["init"]
            label, desc = init["data"]["chart_scheme"], init["data_description"]["chart_scheme"]
            opts = d["selector"]["chart_scheme"]["options"]
            self.assertEqual(set(opts), {"mittel", "dunkel", "hell"}, f)
            text = " ".join([label, desc, *opts.values()])
            for w in words:
                self.assertIn(w, text, f)
            self.assertNotIn("HACS", text)
        self.assertEqual(json.loads((pkg / "strings.json").read_text(encoding="utf-8"))["selector"]["chart_scheme"],
                         json.loads((pkg / "translations/en.json").read_text(encoding="utf-8"))["selector"]["chart_scheme"])


if __name__ == "__main__":
    unittest.main()
