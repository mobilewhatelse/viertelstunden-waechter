"""The building blocks of the dashboard graphics (ui_bausteine.py, a copy of the Plugwhen file with the accent petrol).

Rules of docs/DESIGN_DASHBOARD.md (Plugwhen) that also hold for the guard: 400 px wide, no text below 13 px, valid SVG, a
block without data gives "" (the card leaves it out), status never by colour alone.
"""

from __future__ import annotations

import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
import ui_bausteine as ui

HERE = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "ui_bausteine.py"
PLUGWHEN = Path(__file__).resolve().parents[2] / "plugwhen" / "custom_components" / "plugwhen" / "ui_bausteine.py"
SVG_NS = "{http://www.w3.org/2000/svg}"


def text_sizes(svg: str) -> list[float]:
    """The font size of every text element (a text without its own size would inherit the 12 px of the root)."""
    root = ET.fromstring(svg)
    sizes = []
    for t in root.iter(SVG_NS + "text"):
        sizes.append(float(t.get("font-size") or 0))
    return sizes


def check_image(case: unittest.TestCase, svg: str) -> ET.Element:
    root = ET.fromstring(svg)                      # valid XML
    case.assertEqual(root.tag, SVG_NS + "svg")
    case.assertEqual(root.get("width"), str(ui.BREITE))
    case.assertTrue(root.get("viewBox").startswith(f"0 0 {ui.BREITE} "), root.get("viewBox"))
    case.assertIsNotNone(root.find(SVG_NS + "title"), "every image has a title for a screen reader")
    for size in text_sizes(svg):
        case.assertGreaterEqual(size, ui.MIN_SCHRIFT, svg[:200])
    return root


def wrap(body: str, h: float = 120) -> str:
    return ui.svg(h, "Test", body)


class CopyTests(unittest.TestCase):
    def test_accent_is_petrol(self):
        self.assertEqual(ui.AKZENT, ui.AKZENT_WAECHTER)
        self.assertEqual(ui.AKZENT, "#26a69a")

    def test_only_the_accent_differs_from_plugwhen(self):
        """The file is a copy: a change in Plugwhen is taken over as it is, only the line of the accent stays ours."""
        if not PLUGWHEN.exists():
            self.skipTest("Plugwhen repository not next to this one")
        ours = HERE.read_text(encoding="utf-8").splitlines()
        theirs = PLUGWHEN.read_text(encoding="utf-8").splitlines()
        if not any(line.startswith("FARBSCHEMATA") for line in theirs):
            # the colour schemes (28.11.2026) were added here first: until Plugwhen has taken the file over the copies differ
            # on purpose; afterwards the check is strict again (earlier marker: _STEUERZEICHEN, review 28.11.2026)
            self.skipTest("Plugwhen has not taken over the ui_bausteine.py with the colour schemes yet")
        self.assertEqual(len(ours), len(theirs))
        diff = [(a, b) for a, b in zip(ours, theirs) if a != b]
        self.assertEqual(len(diff), 1, diff)
        self.assertTrue(diff[0][0].startswith("AKZENT = AKZENT_WAECHTER"))

    def test_no_home_assistant_imports(self):
        src = HERE.read_text(encoding="utf-8")
        self.assertNotIn("homeassistant", src)
        self.assertIsNone(re.search(r"^from \.", src, re.M))


class FontTests(unittest.TestCase):
    def test_text_is_never_below_13_px(self):
        for size in (6, 9, 11, 12, 13, 20):
            t = ui.text(4, 20, "x", size=size)
            self.assertGreaterEqual(float(re.search(r"font-size='([0-9.]+)'", t).group(1)), 13)

    def test_every_block_keeps_13_px(self):
        long = "Ein sehr langer Text, der auf einem Handy nie über den Rand laufen darf, auch nicht bei 400 px"
        bodies = [
            ui.kacheln(4, [(9.8, "kW", "Spitze heute"), (12, "", "Eingriffe heute"), ("7,2", "kW", long), (None, "kW", "fehlt")]),
            ui.fortschritt(4, 30, 392, [(60, ui.AKZENT)], ziel=80),
            ui.zielmarke_hohl(4, 30, 392, 90),
            ui.stapel(4, 30, 392, [(2, ui.AKZENT), (1, ui.FEHLER)], 4),
            ui.spur(4, 396, 40, 70),
            ui.marke(396, 40, "über der Grenze", ui.FEHLER),
            ui.chips(4, 40, [("uhr", "ab 17:30", ui.AKZENT), ("blitz", long, ui.WARNUNG)]),
            ui.legende(4, 40, [("quadrat", ui.AKZENT, "typisch"), ("strich", ui.TEXT_STARK, "Grenze"), ("kreis", ui.FEHLER, long)]),
        ]
        for body in bodies:
            check_image(self, wrap(body))
        check_image(self, ui.hinweis(long, ui.WARNUNG))
        check_image(self, ui.zeitstrahl(long, [{"main": "Mo 17:30", "sub": "heute", "title": long, "line": long, "right": "9,8 kW",
                                               "right_sub": "Spitze", "mark": "now", "filled": True}]))

    def test_root_font_size_is_13(self):
        """A text without its own size inherits the size of the root: never below 13 px (review 28.11.2026)."""
        root = ET.fromstring(wrap(""))
        self.assertGreaterEqual(float(root.get("font-size")), ui.MIN_SCHRIFT)

    def test_bold_text_is_measured_wider(self):
        self.assertAlmostEqual(ui.breite_von("abcd", 13), 4 * 13 * 0.56)
        self.assertAlmostEqual(ui.breite_von("abcd", 13, True), 4 * 13 * 0.62)
        s = "Wärmepumpe mit einem sehr langen Namen"
        bold, plain = ui.fit(s, 15, 200, True), ui.fit(s, 15, 200)
        self.assertLess(len(bold), len(plain))
        self.assertLessEqual(ui.breite_von(bold, 15, True), 200)

    def test_control_characters_never_break_the_image(self):
        """A name with a control character (from a device name or a log line) must not make the SVG invalid."""
        bad = "Pool\x01pumpe\x0b\x1f aus\tund\nan"
        svg = ui.svg(40, bad, ui.text(4, 20, bad))
        root = ET.fromstring(svg)
        self.assertEqual(root.find(SVG_NS + "title").text, "Poolpumpe aus\tund\nan")
        self.assertEqual(root.find(SVG_NS + "text").text, "Poolpumpe aus\tund\nan")

    def test_long_texts_are_cut(self):
        s = ui.fit("x" * 200, ui.MIN_SCHRIFT, 100)
        self.assertTrue(s.endswith("…"))
        self.assertLessEqual(ui.breite_von(s, ui.MIN_SCHRIFT), 100 + ui.MIN_SCHRIFT)


class EmptyTests(unittest.TestCase):
    def test_blocks_without_data_are_empty(self):
        self.assertEqual(ui.text(0, 0, None), "")
        self.assertEqual(ui.text(0, 0, ""), "")
        self.assertEqual(ui.kachel(0, 0, 100, None, "kW", "x"), "")
        self.assertEqual(ui.kacheln(0, [(None, "kW", "x")]), "")
        self.assertEqual(ui.marke(100, 10, "", ui.OK), "")
        self.assertEqual(ui.hinweis(""), "")
        self.assertEqual(ui.zielmarke_hohl(0, 0, 100, None), "")
        self.assertEqual(ui.fortschritt(0, 0, 100, [], maximum=0), "")

    def test_status_never_by_colour_alone(self):
        for colour in (ui.OK, ui.INFO, ui.WARNUNG, ui.FEHLER):
            self.assertIn(colour, ui.STATUS_ZEICHEN)
            self.assertIn(ui.STATUS_ZEICHEN[colour], ui.hinweis("Text", colour))


if __name__ == "__main__":
    unittest.main()
