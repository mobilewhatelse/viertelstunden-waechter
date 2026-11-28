"""Die Grafiken des Beraters (dashboard_bilder.py): Spitzen-Uhr, Grenze testen, Dein Tag im Detail, Ratschlag-Kacheln und
Flotten-Vergleich. Jede: 400 px breit, keine Schrift unter 13 px, gültiges SVG mit Titel und Alt-Text mit den Zahlen, Farbe nie
allein (Zeichen oder Beschriftung dazu); ohne Daten keine Grafik oder ein Satz, warum noch nicht."""

from __future__ import annotations

import re
import unittest
from datetime import datetime, timedelta

import sim  # noqa: F401  (puts the integration folder on sys.path)
import berater as b
import dashboard_bilder as bilder
import ui_bausteine as ui
from test_berater import DEVICES, HEUTE, TZ, episodes_log, log_entry, peaks
from test_ui_bausteine import check_image


def result(lang="de", **kw):
    args = dict(limit_kw=10.0, test_kw=8.0, lang=lang, month_peak_kw=12.0,
                months={"2026-10": {"kw": 13.6, "ug": 14.0}, "2026-11": {"kw": 12.0, "ug": 12.0}}, prices=(40.0, 80.0, 5.0))
    args.update(kw)
    return b.berater(peaks(56), episodes_log(6), {}, DEVICES, HEUTE, **args)


class UhrTests(unittest.TestCase):
    def test_clock_with_the_window(self):
        for lang, words in (("de", ("Spitzen-Uhr", "zwischen 02:45 und 06:00", "14 von 14")),
                            ("en", ("Peak clock", "between 02:45 and 06:00", "14 of 14"))):
            svg, alt = bilder.spitzen_uhr(result(lang)["pattern"], lang)
            check_image(self, svg)
            for w in words:
                self.assertIn(w, alt, lang)
            self.assertIn(ui.STATUS_ZEICHEN[ui.WARNUNG], svg)          # the critical time has a sign, not only a colour
            for h in (">0<", ">6<", ">12<", ">18<"):
                self.assertIn(h, svg)
            self.assertEqual(svg.count("<circle") >= 14, True)

    def test_without_cluster_the_points_are_rings_and_no_sign(self):
        p = {(HEUTE - timedelta(days=i)).isoformat(): {"kw": 10.0 + i * 0.1, "at": f"{(i * 5) % 24:02d}:00"} for i in range(28)}
        svg, alt = bilder.spitzen_uhr(b.zeit_muster(p, HEUTE), "de")
        check_image(self, svg)
        self.assertNotIn(ui.STATUS_ZEICHEN[ui.WARNUNG], svg)
        self.assertIn("keine klare Häufung", alt)

    def test_clock_explains_itself(self):
        """Rückmeldung 28.11.2026: die Spitzen-Uhr war nicht verständlich."""
        for lang, words, gone in (("de", ("Jeder Kreis ist einer deiner 14 höchsten Tage.",
                                          "Die Richtung zeigt die Uhrzeit der Spitze, weiter außen heißt höher.",
                                          "Spitze (je Tag)", "im Fenster"), "außerhalb"),
                                  ("en", ("Each circle is one of your 14 highest days.",
                                          "The direction shows the time of the peak, farther out means higher.",
                                          "peak (per day)", "in the window"), "outside")):
            svg, alt = bilder.spitzen_uhr(result(lang)["pattern"], lang)
            check_image(self, svg)
            plain = " ".join(re.findall(r">([^<]+)</text>", svg))
            for w in words[2:]:
                self.assertIn(w, plain, lang)
            self.assertNotIn(gone, plain)
            self.assertIn(words[0], alt, lang)
            self.assertIn(words[1], alt, lang)
            self.assertIn(words[0].split()[0], plain)               # the sentence is on the image too (wrapped)

    def test_without_cluster_the_most_frequent_window_and_no_lone_dash(self):
        p = {(HEUTE - timedelta(days=i)).isoformat(): {"kw": 10.0 + i * 0.1, "at": f"{(i * 5) % 24:02d}:00"} for i in range(28)}
        m = b.zeit_muster(p, HEUTE)
        best = m["best"]
        for lang, words in (("de", (f"Am häufigsten zwischen {best['start']} und {best['end']} ({best['n']} von {best['of']} Tagen)",
                                    "noch keine klare Häufung")),
                            ("en", (f"Most often between {best['start']} and {best['end']} ({best['n']} of {best['of']} days)",
                                    "no clear cluster yet"))):
            svg, alt = bilder.spitzen_uhr(m, lang)
            check_image(self, svg)
            for w in words:
                self.assertIn(w, alt, lang)
            self.assertNotIn(">–<", svg)                             # the middle shows the window, not a dash
            self.assertIn(best["start"], " ".join(re.findall(r">([^<]+)</text>", svg)))
            self.assertNotIn("im Fenster", svg)
            self.assertNotIn(ui.STATUS_ZEICHEN[ui.WARNUNG], svg)    # a finding, no warning

    def test_no_data_no_clock(self):
        for m in (None, {}, b.zeit_muster({}, HEUTE), {"top": "x"}, {"top": [None, {"slot": "x"}]}):
            self.assertEqual(bilder.spitzen_uhr(m, "de"), (None, None), m)


class GrenzeTests(unittest.TestCase):
    def test_limit_test_graphic(self):
        for lang, words in (("de", ("Grenze testen", "über 8,0 kW", "10,0 kW", "ohne die Wirkung des Wächters neu zu rechnen")),
                            ("en", ("Test a limit", "above 8.0 kW", "10.0 kW", "without working out the effect"))):
            svg, alt = bilder.grenze_test(result(lang)["limit_test"], lang, "EUR")
            check_image(self, svg)
            for w in words:
                self.assertIn(w, alt, lang)
            self.assertIn("€", alt)
            self.assertIn("✕", svg)                                   # days above the test limit have a cross

    def test_without_prices_no_money(self):
        svg, alt = bilder.grenze_test(result(prices=None)["limit_test"], "de", "EUR")
        check_image(self, svg)
        self.assertNotIn("€", alt)

    def test_same_value_one_label(self):
        svg, alt = bilder.grenze_test(result(test_kw=10.0)["limit_test"], "de", "EUR")
        check_image(self, svg)

    def test_too_few_days_no_graphic(self):
        lt = b.grenze_testen(peaks(10), 8.0, 10.0, HEUTE)
        self.assertEqual(bilder.grenze_test(lt, "de", "EUR"), (None, None))
        self.assertEqual(bilder.grenze_test(None, "de", "EUR"), (None, None))


class TagTests(unittest.TestCase):
    def test_day_with_quarters_log_and_protocol(self):
        day = "2026-11-25"
        quarters = [[f"{day}T{h:02d}:{m:02d}+01:00", 2.0 + (h % 5), 0, None] for h in range(24) for m in (0, 15, 30, 45)]
        quarters.append([f"{day}T03:15+01:00", 12.4, 0, None])
        t = datetime(2026, 11, 25, 3, 16, tzinfo=TZ)
        log = [log_entry(t, "Wallbox 16 A -> 12 A (3-phasig, 1.2 kW zu viel)"), log_entry(t, "Pool aus (750 W, 0.6 kW zu viel)", True)]
        rows = [{"slot": 13, "zeit": "03:15", "m5": 11.8, "typ": 4.0, "hoch": 9.0, "ende": 12.4, "flags": 1}]
        d = b.tag_detail(day, {day: {"kw": 12.4, "at": "03:15"}}, quarters, log, rows, 10.0, "de")
        svg, alt = bilder.tag_im_detail(d, "de")
        check_image(self, svg)
        for w in ("25.11.2026", "12,4 kW", "03:15", "Wallbox", "11,8"):
            self.assertIn(w, alt)
        self.assertIn("✕", svg)
        self.assertIn("beobachtet", svg)

    def test_day_says_what_is_missing(self):
        d = b.tag_detail("2026-05-01", {"2026-05-01": {"kw": 9.0, "at": ""}}, [], [], [], 10.0, "en")
        svg, alt = bilder.tag_im_detail(d, "en")
        check_image(self, svg)
        self.assertIn("only the peak", alt)
        self.assertIn(ui.STATUS_ZEICHEN[ui.INFO], svg)

    def test_imported_day_one_hint_and_dashes_instead_of_zero(self):
        """Rückmeldung 28.11.2026: vier Hinweise und „0 Eingriffe“ für einen Tag, von dem nur die Spitze bekannt ist."""
        for lang in ("de", "en"):
            d = b.tag_detail("2026-09-24", {"2026-09-24": {"kw": 12.1}}, [], [], [], 10.0, lang)
            svg, alt = bilder.tag_im_detail(d, lang)
            check_image(self, svg)
            self.assertEqual(svg.count(ui.STATUS_ZEICHEN[ui.INFO]), 1, lang)       # one hint, not four
            self.assertEqual(svg.count(">–<"), 2, lang)                           # real and observed unknown
            self.assertNotIn("font-size='22'>0<", svg)
            self.assertNotIn(" 0 ", alt)

    def test_alt_text_says_where_the_days_come_from(self):
        for lang, w in (("de", "10 höchsten Tage der letzten 90 Tage"), ("en", "10 highest days of the last 90 days")):
            d = b.tag_detail("2026-09-24", {"2026-09-24": {"kw": 12.1}}, [], [], [], 10.0, lang)
            self.assertIn(w, bilder.tag_im_detail(d, lang)[1])

    def test_recorded_day_without_interventions_shows_zero(self):
        day = "2026-11-25"
        d = b.tag_detail(day, {day: {"kw": 12.4, "at": "03:15"}}, [[f"{day}T03:15+01:00", 12.4, 0, None]], [], [{"slot": 13}], 10.0, "de")
        svg, alt = bilder.tag_im_detail(d, "de")
        self.assertEqual(svg.count("font-size='22'>0<"), 2)          # the two tiles (the axis has a 0 too)
        self.assertNotIn(ui.STATUS_ZEICHEN[ui.INFO], svg)                         # nothing missing: no hint

    def test_no_day_no_graphic(self):
        self.assertEqual(bilder.tag_im_detail(None, "de"), (None, None))
        self.assertEqual(bilder.tag_im_detail(b.tag_detail(None, {}, [], [], [], 10.0), "de"), (None, None))


class RatTests(unittest.TestCase):
    def test_advice_tiles(self):
        for lang, words in (("de", ("Zeit-Muster", "Vorschlag", "trage es selbst ein", "Priorität")),
                            ("en", ("Time pattern", "Suggestion", "enter it yourself", "priority"))):
            r = result(lang)
            svg, alt = bilder.ratschlaege(r["advice"], r["status"], lang)
            check_image(self, svg)
            for w in words:
                self.assertIn(w, alt, lang)

    def test_without_advice_the_reasons(self):
        r = b.berater({}, [], {}, [], HEUTE, limit_kw=10.0, lang="de")
        svg, alt = bilder.ratschlaege(r["advice"], r["status"], "de")
        check_image(self, svg)
        self.assertIn("Noch kein Rat", alt)
        self.assertIn("14 Tage", alt)
        self.assertEqual(bilder.ratschlaege([], [], "de"), (None, None))
        self.assertEqual(bilder.ratschlaege(None, None, "de"), (None, None))
        self.assertEqual(bilder.ratschlaege([None, {"x": 1}], "kaputt", "de"), (None, None))


class FlotteTests(unittest.TestCase):
    def test_placeholder(self):
        for lang, word in (("de", "Vergleich folgt, sobald genug Daten da sind"), ("en", "Comparison follows once there is enough data")):
            svg, alt = bilder.flotte(b.flotten_vergleich(True, 12.3), lang)
            check_image(self, svg)
            self.assertIn(word, alt)
            self.assertIn("12,3" if lang == "de" else "12.3", alt)

    def test_with_fleet_values(self):
        f = b.flotten_vergleich(True, 12.3, {"median_kw": 9.0, "p25_kw": 7.0, "p75_kw": 11.0, "households": 42})
        svg, alt = bilder.flotte(f, "de")
        check_image(self, svg)
        for w in ("42", "9,0", "12,3"):
            self.assertIn(w, alt)

    def test_not_shared_no_graphic(self):
        self.assertEqual(bilder.flotte(b.flotten_vergleich(False, 12.3), "de"), (None, None))
        self.assertEqual(bilder.flotte(None, "de"), (None, None))


if __name__ == "__main__":
    unittest.main()
