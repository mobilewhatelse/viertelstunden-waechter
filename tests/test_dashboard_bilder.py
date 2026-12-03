"""The graphics of the dashboard, drawn in Python at the sensors (dashboard_bilder.py) with the shared building blocks.

Each graphic: 400 px wide, no text below 13 px, valid SVG with a title and an alt text with the numbers, nothing outside the
picture, status never by colour alone; without data no graphic (the card says "still learning" or stays away).
"""

from __future__ import annotations

import re
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import sim  # noqa: F401  (puts the integration folder on sys.path)
import dashboard_bilder as bilder
import messages
import ui_bausteine as ui
from test_ui_bausteine import check_image

TODAY = date(2026, 11, 27)   # a Friday


def quarters(n=60, peak_at=40, peak=11.2):
    out = []
    for i in range(n):
        h, m = divmod(i * 15, 60)
        out.append([f"{h:02d}:{m:02d}", peak if i == peak_at else 2.0 + (i % 8) * 0.6])
    return out


def hours(high_at=18, high=11.0):
    start = datetime(2026, 11, 27, 13, 0)
    out = []
    for i in range(24):
        t = start + timedelta(hours=i)
        out.append({"t": t.isoformat(), "typical": 2.5 + (i % 5) * 0.4, "high": high if t.hour == high_at else 4.0 + (i % 4)})
    return out


def peaks(days=50, over=(3, 10)):
    return {(TODAY - timedelta(days=i)).isoformat(): (11.5 if i in over else 5.0 + (i % 6) * 0.5) for i in range(days)}


def profile():
    return [{"day": d, "typical": [None if h < 2 and d == 0 else 1.0 + h / 10 for h in range(24)],
             "high": [None if h < 2 and d == 0 else (10.8 if (d, h) == (2, 18) else 2.0 + h / 8) for h in range(24)]}
            for d in range(7)]


def months():
    return [{"month": f"2026-{m:02d}", "peak_kw": 8.0 + m / 10 + (3 if m == 10 else 0), "peak_without_kw": 10.5 if m > 6 else None,
             "cost": None, "saving": None} for m in range(1, 12)]


# in the real format of the log (coordinator.log_lines through messages.log_line): an observed line carries "(beobachtet)"
LOG = [messages.log_line("18:15:02", "Wallbox Garage 16 → 10 A, Prognose 10,4 kW über dem Ziel 9,5 kW und noch ein langer Rest",
                         False, "de"),
       messages.log_line("17:00:10", "Poolpumpe aus", True, "de"), messages.log_line("16:45:00", "Poolpumpe wieder an", False, "de")]
WEATHER = {"configured": True, "enabled": True, "active": True, "days": 20, "temperature_now": -3.4, "forecast_hours": 48,
           "heat_kw_per_k": 0.21, "cool_kw_per_k": 0.0, "r2": 0.61}
DEVICES = [
    {"name": "Jackery", "kind": "battery", "art": None, "status": "learning", "found": [], "learning": [3, 15]},
    {"name": "Wärmepumpe mit einem sehr langen Namen im Keller", "kind": "setting", "art": "heat_pump", "status": "warn",
     "found": [{"level": "warn", "text": "Die Wärmepumpe braucht seit einer Woche deutlich mehr Strom als sonst bei gleicher "
                                         "Temperatur, bitte die Einstellungen und den Filter prüfen."}], "learning": None},
    {"name": "Wallbox", "kind": "wallbox", "status": "ok", "found": [], "learning": None},
    {"name": "Skript", "kind": "script", "status": "none", "found": [], "learning": None},
]


ALL = {
    "jetzt": lambda lang: bilder.jetzt(7.2, 9.5, 10.0, lang),
    "viertelstunden": lambda lang: bilder.viertelstunden(quarters(), 10.0, lang, spitze_heute=11.2, spitze_monat=11.2, eingriffe=3),
    "prognose": lambda lang: bilder.prognose(hours(), 9.5, lang),
    "tagesspitzen": lambda lang: bilder.tagesspitzen(peaks(), 10.0, TODAY, lang),
    "profil": lambda lang: bilder.profil(profile(), 9.5, lang),
    "monate": lambda lang: bilder.monate(months(), 10.0, lang),
    "eingriffe": lambda lang: bilder.eingriffe(LOG, lang),
    "wetter": lambda lang: bilder.wetter(WEATHER, lang),
    "geraete": lambda lang: bilder.geraete(DEVICES, lang),
    "wochenbericht": lambda lang: bilder.wochenbericht({"week": "2026-W47", "peak_kw": 9.1, "days_over": 1, "interventions": 4}, lang),
}


def numbers(s):
    return [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", s)]


class ImageTests(unittest.TestCase):
    def test_every_graphic_is_a_valid_400_px_image_without_small_text(self):
        for name, make in ALL.items():
            for lang in ("de", "en"):
                svg, alt = make(lang)
                self.assertTrue(svg, name)
                root = check_image(self, svg)
                self.assertTrue(alt and len(alt) > 10, name)
                self.assertEqual(root.find("{http://www.w3.org/2000/svg}title").text, alt, name)
                self.assertNotIn("None", svg + alt, name)
                self.assertNotIn("nan", svg + alt, name)

    def test_nothing_outside_the_picture(self):
        """x of every rect, line and text stays within 0..400 (a phone must never cut a graphic)."""
        for name, make in ALL.items():
            svg, _ = make("de")
            root = ET.fromstring(svg)
            h = float(root.get("viewBox").split()[3])
            for el in root.iter():
                tag = el.tag.split("}")[1]
                if tag == "rect":
                    x, w, y = float(el.get("x")), float(el.get("width")), float(el.get("y"))
                    self.assertGreaterEqual(x, -0.1, (name, el.attrib))
                    self.assertLessEqual(x + w, ui.BREITE + 0.1, (name, el.attrib))
                    self.assertLessEqual(y, h, (name, el.attrib))
                    self.assertGreaterEqual(w, 0, (name, el.attrib))
                elif tag == "text":
                    x, y = float(el.get("x")), float(el.get("y"))
                    size = float(el.get("font-size"))
                    width = ui.breite_von(el.text or "", size, el.get("font-weight") == "700")   # bold runs wider
                    left = {"start": x, "middle": x - width / 2, "end": x - width}[el.get("text-anchor")]
                    self.assertGreaterEqual(left, -1, (name, el.text))
                    self.assertLessEqual(left + width, ui.BREITE + 1, (name, el.text))
                    self.assertLessEqual(y, h, (name, el.text))
                    self.assertGreaterEqual(y - size, -1, (name, el.text))

    def test_accent_is_petrol_and_no_old_colours(self):
        for name, make in ALL.items():
            svg, _ = make("de")
            if name in ("viertelstunden", "prognose", "tagesspitzen", "profil", "monate", "eingriffe"):   # the bar of this
                # quarter hour takes the colour of its status (with its sign); tiles and status rows have no accent
                self.assertIn(ui.AKZENT_WAECHTER, svg, name)
            for old in ("#5b8fd6", "#8a97a8", "#e57373", "#ffffff", "720"):
                self.assertNotIn(old, svg, name)

    def test_german_numbers_with_a_comma(self):
        _, alt = bilder.jetzt(7.26, 9.5, 10.0, "de")
        self.assertIn("7,3 kW", alt)
        self.assertIn("9,5 kW", alt)
        _, alt = bilder.jetzt(7.26, 9.5, 10.0, "en")
        self.assertIn("7.3 kW", alt)


class WithoutDataTests(unittest.TestCase):
    def test_no_graphic_without_data(self):
        cases = [
            bilder.jetzt(None, 9.5, 10.0, "de"),
            bilder.viertelstunden([], 10.0, "de", spitze_heute=0.0),
            bilder.prognose([], 9.5, "de"),
            bilder.prognose(None, 9.5, "de"),
            bilder.tagesspitzen({}, 10.0, TODAY, "de"),
            bilder.tagesspitzen({"2020-01-01": 5.0}, 10.0, TODAY, "de"),   # nothing in the last six weeks
            bilder.profil([], 9.5, "de"),
            bilder.profil([{"day": 0, "typical": [None] * 24, "high": [None] * 24}], 9.5, "de"),
            bilder.monate([], 10.0, "de"),
            bilder.monate([{"month": "2026-11", "peak_kw": None}], 10.0, "de"),
            bilder.eingriffe([], "de"),
            bilder.eingriffe(None, "de"),
            bilder.wetter({}, "de"),
            bilder.wetter({"configured": True, "enabled": False, "days": 20}, "de"),
            bilder.wetter({"configured": False, "enabled": True}, "de"),
            bilder.geraete([], "de"),
            bilder.wochenbericht({}, "de"),
            bilder.wochenbericht({"week": "2026-W47", "peak_kw": None}, "de"),
        ]
        for svg, alt in cases:
            self.assertIsNone(svg)
            self.assertIsNone(alt)

    def test_missing_target_or_limit_still_draws(self):
        for svg, _ in (bilder.jetzt(7.0, None, None, "de"), bilder.prognose(hours(), None, "de"),
                       bilder.viertelstunden(quarters(), None, "de"), bilder.monate(months(), None, "de"),
                       bilder.tagesspitzen(peaks(), None, TODAY, "de"), bilder.profil(profile(), None, "de")):
            check_image(self, svg)

    def test_broken_values_never_raise(self):
        self.assertIsNone(bilder.viertelstunden([["xx", None], ["25:99", "a"]], 10.0, "de")[0])
        bilder.prognose([{"t": "kaputt", "typical": None, "high": "x"}], 9.5, "de")
        bilder.monate([{"month": "2026", "peak_kw": "x"}], 10.0, "de")


class StatusTests(unittest.TestCase):
    def test_now_status_by_sign_and_colour(self):
        cases = ((5.0, ui.OK, "✓"), (9.8, ui.WARNUNG, "⚠"), (10.5, ui.FEHLER, "✕"))
        for value, colour, sign in cases:
            svg, alt = bilder.jetzt(value, 9.5, 10.0, "de")
            self.assertIn(colour, svg)
            self.assertIn(sign, svg)
            self.assertIn(sign, alt)

    def test_over_the_limit_is_red_with_a_cross(self):
        svg, alt = bilder.tagesspitzen(peaks(), 10.0, TODAY, "de")
        self.assertIn(ui.FEHLER, svg)
        self.assertEqual(svg.count(">✕<"), 2)
        self.assertIn("2 Tage über der Grenze", alt)
        svg, alt = bilder.tagesspitzen(peaks(over=()), 10.0, TODAY, "de")
        self.assertNotIn(ui.FEHLER, svg)
        svg, alt = bilder.monate(months(), 10.0, "de")
        self.assertIn(ui.FEHLER, svg)
        self.assertIn("✕", svg)
        svg, alt = bilder.viertelstunden(quarters(), 10.0, "de")
        self.assertIn(ui.FEHLER, svg)
        self.assertIn("✕", svg)

    def test_forecast_red_only_above_the_target(self):
        svg, _ = bilder.prognose(hours(high=8.0), 9.5, "de")
        self.assertNotIn(ui.FEHLER, svg)
        svg, alt = bilder.prognose(hours(high=11.0), 9.5, "de")
        self.assertIn(ui.FEHLER, svg)
        self.assertIn("11,0 kW", alt)
        self.assertIn("18", alt)

    def test_limit_is_dashed_not_a_red_line(self):
        for name in ("jetzt", "viertelstunden", "prognose", "tagesspitzen", "monate"):
            svg, _ = ALL[name]("de")
            dashed = re.findall(r"<line[^>]*stroke-dasharray='3 2'[^>]*/>", svg)
            self.assertTrue(dashed, name)
            for line in dashed:
                self.assertNotIn(ui.FEHLER, line, name)


class TextToGraphicTests(unittest.TestCase):
    """User 27.11.2026: more graphics than text and lists. What was a list or text is now a graphic with the same numbers."""

    def test_interventions_as_a_timeline(self):
        svg, alt = bilder.eingriffe(LOG, "de")
        self.assertIn(">18:15<", svg)
        self.assertIn("stroke-dasharray='3 2'", svg)        # the observed one: dashed mark
        self.assertIn("beobachtet", svg)
        self.assertIn("noch ein langer Rest", alt)           # whole in the alt text

    def test_observed_lines_of_the_real_log_are_marked_observed(self):
        """Review 28.11.2026: the log writes '(beobachtet)' / '(observed)' with brackets; such a line was shown as 'geschaltet'."""
        for lang in ("de", "en"):
            word = messages.MESSAGES[lang]["observed"]
            line = f"17:00:10  {word} Poolpumpe aus"          # exactly as coordinator.log_lines writes it
            self.assertEqual(line, messages.log_line("17:00:10", "Poolpumpe aus", True, lang))
            svg, alt = bilder.eingriffe([line], lang)
            self.assertIn(">" + bilder.T[lang]["iv_obs"] + "<", svg, lang)
            self.assertNotIn(">" + bilder.T[lang]["iv_real"] + "<", svg, lang)
            self.assertIn("stroke-dasharray='3 2'", svg, lang)
            self.assertNotIn(word, svg.split("</title>", 1)[1], lang)   # the mark replaces the bracket word
            self.assertIn("17:00 Poolpumpe aus", alt, lang)
        # the shadow mark handed through (stamp, text, shadow) counts too, whatever the language of the line
        svg, _ = bilder.eingriffe([("17:00:10", "Poolpumpe aus", True), ("16:45:00", "Poolpumpe an", False)], "de")
        self.assertEqual(svg.count(">beobachtet<"), 1)
        self.assertEqual(svg.count(">geschaltet<"), 1)
        # a line written in the other language is still recognised
        svg, _ = bilder.eingriffe([messages.log_line("17:00:10", "pool pump off", True, "en")], "de")
        self.assertIn(">beobachtet<", svg)

    def test_a_note_is_no_intervention_and_its_text_is_readable(self):
        """02.12.2026 (phone): the sensor messages stood as "geschaltet" in green and were cut after one line with "...";
        a note is shown as a notice, in the warning colour, and its text runs over several lines."""
        text = ("Netzbezug: Dein Sensor liefert nichts Brauchbares, der Wächter nimmt vorübergehend den Wert von evcc (0.8 kW).")
        svg, alt = bilder.eingriffe([("17:27:24", text, False, True), ("17:20:00", "Poolpumpe aus", False, False)], "de")
        self.assertEqual(svg.count(">geschaltet<"), 1)
        self.assertEqual(svg.count(">Hinweis<"), 1)
        self.assertNotIn("…", svg)                                   # the whole text fits into the lines
        for part in ("liefert nichts", "vorübergehend", "evcc (0.8 kW)"):
            self.assertIn(part, svg)
        self.assertIn(bilder.IV_NOTE, svg)                              # orange like the warnings of Plugwhen
        self.assertIn("<path d='M0 -7.5L7.5 5.5H-7.5Z'/>", svg)       # warning triangle: never colour alone

    def test_weather_learning_and_working(self):
        svg, alt = bilder.wetter({"configured": True, "enabled": True, "active": False, "days": 5}, "de")
        self.assertIn("5 von 14", svg)
        self.assertIn("lernt", svg)
        svg, alt = bilder.wetter(WEATHER, "de")
        self.assertIn("0,21", svg)
        self.assertIn("-3,4 °C", svg)

    def test_weather_enough_days_but_no_slope_is_not_called_learning(self):
        """0.16.1 (feedback 01.12.2026: 'learns 74 of 14 days'): from 14 days the curve is not 'still learning'; a slope of 0
        means that the temperature shows no effect, and the card says so."""
        svg, alt = bilder.wetter({"configured": True, "enabled": True, "active": False, "days": 74}, "de")
        self.assertNotIn("74 von 14", svg)
        self.assertNotIn("Wetterkorrektur lernt", svg)
        self.assertIn("74", svg)
        self.assertIn("keine Korrektur nötig", alt)
        _, alt_en = bilder.wetter({"configured": True, "enabled": True, "active": False, "days": 74}, "en")
        self.assertIn("no correction needed", alt_en)
        svg, _ = bilder.wetter({"configured": True, "enabled": True, "active": False, "days": 13}, "de")
        self.assertIn("13 von 14", svg)                            # below 14 days it still learns

    def test_device_check_names_what_is_counted(self):
        svg, alt = bilder.geraete(DEVICES, "de")
        self.assertIn("3 von 15 Ladehüben ab 40 %", svg)
        self.assertIn("⚠ Warnung", svg)
        self.assertIn("✓ alles gut", svg)
        self.assertIn("Filter prüfen", alt)
        _, alt_en = bilder.geraete(DEVICES, "en")
        self.assertIn("3 of 15 charge swings of 40 %+", alt_en)

    def test_weekly_report_tiles(self):
        svg, alt = bilder.wochenbericht({"week": "2026-W47", "peak_kw": 9.1, "days_over": 1, "interventions": 4}, "de")
        self.assertIn(">9,1<", svg)
        self.assertIn("Eingriffe", svg)


class ContentTests(unittest.TestCase):
    def test_quarters_have_tiles_and_96_slots(self):
        svg, alt = bilder.viertelstunden(quarters(n=96), 10.0, "de", spitze_heute=11.2, spitze_monat=12.0, eingriffe=3)
        for word in ("Spitze heute", "Spitze im Monat", "Eingriffe heute"):
            self.assertIn(f">{word}<", svg)      # whole, not cut with …
        svg_en, _ = bilder.viertelstunden(quarters(n=96), 10.0, "en", spitze_heute=11.2, spitze_monat=12.0, eingriffe=3)
        for word in ("Peak today", "Peak this month", "Actions today"):   # review 28.11.2026: "today" as in German
            self.assertIn(f">{word}<", svg_en)
        self.assertIn("11,2", svg)
        self.assertIn("1 Viertelstunde über der Grenze", alt)
        # a tile without a value is left out, never shown as 0 or None
        svg, _ = bilder.viertelstunden(quarters(), 10.0, "de", spitze_heute=11.2, spitze_monat=None, eingriffe=None)
        self.assertNotIn("Spitze im Monat", svg)

    def test_week_profile_has_seven_rows_in_two_panels(self):
        svg, alt = bilder.profil(profile(), 9.5, "de")
        for d in ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"):
            self.assertEqual(svg.count(f">{d}<"), 2, d)
        self.assertIn("Mi 18 Uhr", alt)
        self.assertIn(ui.FEHLER, svg)   # 10.8 kW above the target 9.5

    def test_months_with_estimate_without_the_guard(self):
        svg, alt = bilder.monate(months(), 10.0, "de")
        self.assertIn("stroke-dasharray='4 3'", svg)   # the estimate without the guard as an outline
        self.assertIn("Okt", svg)
        self.assertIn("Okt 2026: 12,0 kW", alt)
        _, alt_en = bilder.monate(months(), 10.0, "en")
        self.assertIn("Oct 2026: 12.0 kW", alt_en)

    def test_daily_marks_the_mondays(self):
        svg, _ = bilder.tagesspitzen(peaks(), 10.0, TODAY, "de")
        mondays = [TODAY - timedelta(days=i) for i in range(42) if (TODAY - timedelta(days=i)).weekday() == 0]
        shown = [m for m in mondays if m.strftime("%d.%m.") in svg]
        self.assertGreaterEqual(len(shown), 4)


class ReviewTests(unittest.TestCase):
    """Smaller findings of the review of 28.11.2026."""

    def test_red_bars_carry_a_cross_like_the_legend(self):
        """The legend says ✕, so the red bars carry it (colour never alone): one cross per run of red quarter hours."""
        q = quarters(n=60, peak_at=40, peak=11.2)
        self.assertEqual(bilder.viertelstunden(q, 10.0, "de")[0].count(">✕<"), 1)
        q[41][1] = q[50][1] = 10.8
        self.assertEqual(bilder.viertelstunden(q, 10.0, "de")[0].count(">✕<"), 2)   # 40+41 one run, 50 another
        self.assertEqual(bilder.viertelstunden(quarters(peak=9.0), 10.0, "de")[0].count("✕"), 0)
        svg, _ = bilder.prognose(hours(high=11.0), 9.5, "de")
        self.assertEqual(svg.count(">✕<"), 1)
        self.assertEqual(bilder.prognose(hours(high=8.0), 9.5, "de")[0].count("✕"), 0)

    def test_target_of_zero_or_below_draws_no_broken_rectangle(self):
        for z in (0.0, -1.0):
            svg, _ = bilder.prognose(hours(), z, "de")
            root = check_image(self, svg)
            for el in root.iter("{http://www.w3.org/2000/svg}rect"):
                self.assertGreaterEqual(float(el.get("height")), 0, (z, el.attrib))
            self.assertNotIn(ui.FEHLER, svg, z)    # no target: nothing is "above the target"

    def test_profile_alt_without_highest_values(self):
        only_typical = [{"day": d, "typical": [1.0 + h / 10 for h in range(24)], "high": [None] * 24} for d in range(7)]
        _, alt = bilder.profil(only_typical, 9.5, "de")
        self.assertNotIn("Mo 0 Uhr", alt)
        self.assertNotIn("0,0", alt)
        self.assertIn("3,3 kW", alt)
        only_high = [{"day": d, "typical": [None] * 24, "high": [2.0 + h / 8 for h in range(24)]} for d in range(7)]
        _, alt = bilder.profil(only_high, 9.5, "en")
        self.assertNotIn("0.0", alt)
        self.assertIn("4.9 kW", alt)

    def test_weather_alt_without_tiles_ends_cleanly(self):
        _, alt = bilder.wetter({"configured": True, "enabled": True, "active": True, "days": 20}, "de")
        self.assertFalse(alt.rstrip().endswith(";"), alt)
        self.assertNotIn("; ", alt)

    def test_axis_below_5_kw_with_one_decimal(self):
        small = [[f"{i // 4:02d}:{i % 4 * 15:02d}", 1.0] for i in range(8)]
        svg, _ = bilder.viertelstunden(small, None, "de")
        self.assertIn(">1,1<", svg)          # 1.1 kW at the top, not "1"
        svg, _ = bilder.viertelstunden(small, None, "en")
        self.assertIn(">1.1<", svg)
        svg, _ = bilder.viertelstunden(quarters(), 10.0, "de")
        self.assertIn(">12<", svg)           # from 5 kW whole numbers as before

    def test_twelve_months_do_not_overlap(self):
        twelve = [{"month": f"2026-{m:02d}", "peak_kw": 10.0 + m / 10, "peak_without_kw": None} for m in range(1, 13)]
        svg, alt = bilder.monate(twelve, 10.0, "de")
        root = ET.fromstring(svg)
        slot = (bilder.R - bilder.L) / 12
        values = [t for t in root.iter("{http://www.w3.org/2000/svg}text")
                  if re.fullmatch(r"\d+(,\d)?", t.text or "") and t.get("text-anchor") == "middle"]
        self.assertEqual(len(values), 12)
        for t in values:
            bold = t.get("font-weight") == "700"
            self.assertGreaterEqual(float(t.get("font-size")), 13)
            self.assertLessEqual(ui.breite_von(t.text, float(t.get("font-size")), bold) + 4, slot, t.text)
        self.assertIn("Dez 2026: 11,2 kW", alt)    # the alt text keeps the decimal
        svg, _ = bilder.monate(months()[:3], 10.0, "de")
        self.assertIn(">8,1<", svg)                # few months: with the decimal


if __name__ == "__main__":
    unittest.main()


class LegacyNoteTests(unittest.TestCase):
    """02.12.2026: log entries written before the mark `note` existed showed the sensor messages as "switched"."""

    def test_old_sensor_messages_are_notes(self):
        for text in ("Netzbezug: Dein Sensor liefert wieder, der Wächter regelt wieder damit.",
                     "Grid import: your sensor is delivering again, the guard works with it again."):
            self.assertTrue(messages.is_note_text(text), text)
        self.assertFalse(messages.is_note_text("Wallbox Garage 16 A -> 10 A (3-phasig, 8.4 kW zu viel)"))
        self.assertFalse(messages.is_note_text(""))
