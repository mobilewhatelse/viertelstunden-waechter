"""0.16.2: German message and log texts (messages.py) show numbers with a decimal comma, English keeps the point. Only the
text: stored values and number attributes stay as they are. The advisor reads amounts back out of log lines (berater._menge):
it must read the comma of new lines and the point of lines written before. Offline, no Home Assistant needed."""

from __future__ import annotations

import re
import string
import unittest
from datetime import datetime, timedelta

from sim import START, engine  # noqa: I001  (puts the integration folder on sys.path first)

import berater
from messages import MESSAGES, Messages

DOT_NUMBER = re.compile(r"\d\.\d")


def _sample(lang: str, key: str) -> str:
    """The text with a number with decimals in every numeric field (a time where the field wants one)."""
    values = {}
    for _, field, spec, _ in string.Formatter().parse(MESSAGES[lang][key]):
        if field is None:
            continue
        name = field.split(".")[0].split("[")[0]
        if spec and "%" in spec:
            values[name] = datetime(2026, 12, 6, 7, 5)
        elif spec and spec[-1] == "d":
            values[name] = 3
        elif spec:
            values[name] = 1.25
        else:
            values.setdefault(name, "Wärmepumpe")
    return Messages(lang)(key, **values)


class CommaTests(unittest.TestCase):
    def test_the_example_of_the_order(self):
        self.assertEqual(Messages("de")("pc_suggest", kw=4.6, n=3), "Gemessene Anlaufspitze: 4,6 kW (Median aus 3 Läufen)")
        self.assertEqual(Messages("en")("pc_suggest", kw=4.6, n=3), "Measured start peak: 4.6 kW (median of 3 runs)")

    def test_no_german_text_with_a_point_in_a_number(self):
        for key in MESSAGES["de"]:
            self.assertIsNone(DOT_NUMBER.search(_sample("de", key)), (key, _sample("de", key)))

    def test_english_keeps_the_point(self):
        hits = [k for k in MESSAGES["en"] if DOT_NUMBER.search(_sample("en", k))]
        self.assertGreater(len(hits), 20)

    def test_number_given_as_text_too_but_not_names_or_entities(self):
        t = Messages("de")
        self.assertEqual(t("restore_done", name="Fronius 2.0", entity="number.min_soc", value="20.5"),
                         "Fronius 2.0: Zurückstellen nachgeholt, number.min_soc wieder 20,5")
        self.assertEqual(t("step_done", name="Victron", target="30"), "Victron: Mindest-Ladestand wieder 30 %")

    def test_times_and_whole_numbers_unchanged(self):
        t = Messages("de")
        self.assertEqual(t("lost", name="WP", since=datetime(2026, 12, 6, 7, 5)), "WP ist nicht erreichbar seit 07:05.")
        self.assertEqual(t("wb3_up", name="Wallbox", cur=8, new=10), "Wallbox 8 A -> 10 A (wieder mehr Luft)")

    def test_a_log_line_of_the_guard(self):
        dev = engine.DeviceConfig.from_dict({"id": "hp", "name": "Wärmepumpe", "kind": "setting", "priority": 10, "start_kw": 5.0,
                                             "min_power_w": 100})
        g = engine.Guard([dev])
        acts = []
        for i in range(3):
            acts += g.step(START + timedelta(seconds=20 * i), 5.5, None, {"hp": engine.Reading(power_w=5.0)}, 8.0, 0.5, True)
        texts = [a.text for a in acts if a.text]
        self.assertIn("Vorsorgliche Sperre: Wärmepumpe gesperrt (Spielraum 2,0 kW, Anlauf 5,0 kW)", texts)
        self.assertIsInstance(g.precaution["hp"]["room"], float, "the stored value stays a number")


class AdvisorReadsBack(unittest.TestCase):
    def test_both_the_new_comma_and_the_old_point(self):
        for text in ("Pool um 1,5 kW gesenkt (2,3 kW zu viel)", "Pool um 1.5 kW gesenkt (2.3 kW zu viel)"):
            self.assertEqual(berater._menge(text[len("Pool"):]), (1.5, False), text)
        self.assertEqual(berater._menge(" würde pausiert (0,9 kW zu viel, Mindeststrom reicht nicht); vorher 4,2 kW)"), (4.2, False))
        self.assertEqual(berater._menge(" (−0,7 kW, 1,2 kW zu viel)"), (0.7, False))


if __name__ == "__main__":
    unittest.main()
