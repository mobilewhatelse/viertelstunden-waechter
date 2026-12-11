"""0.16.3: die Grenze geht bis 100 kW (Gewerbe). Zahl, Probewert des Beraters und das Formular der Einrichtung nehmen 70 und 100 kW;
Berater und Diagramme zeichnen damit gültige Bilder; eine alte Grenze bleibt beim Update, wie sie war. Bis 50 kW ändert sich nichts."""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from types import SimpleNamespace

import sim  # noqa: F401  (puts the integration folder on sys.path)
import berater as b
import const
import dashboard_bilder as bilder
from test_berater import DEVICES, HEUTE, episodes_log, peaks
from test_berater_entities import _load, guard, run
from test_dashboard_bilder import TODAY, hours, quarters
from test_ui_bausteine import check_image

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"


def _scaled(f=7.0):
    """The peaks of the house of the tests times f: a business with 70 to 90 kW."""
    return {d: {**v, "kw": v["kw"] * f} for d, v in peaks(56).items()}


def _entities():
    num = _load("number")
    w = guard()
    w.hass = SimpleNamespace(config=SimpleNamespace(currency="EUR"))
    got = []
    run(num.async_setup_entry(None, SimpleNamespace(runtime_data=w), got.extend))
    return num, w, got


class NumberTests(unittest.TestCase):
    def test_the_limit_and_the_trial_value_go_to_100_kw(self):
        self.assertEqual(const.LIMIT_MAX_KW, 100.0)
        num, w, got = _entities()
        limit = next(e for e in got if getattr(e, "_attr", None) == "limit_kw")
        self.assertEqual((limit._attr_native_min_value, limit._attr_native_max_value), (1.0, 100.0))
        self.assertEqual(num.AdvisorLimitNumber._attr_native_max_value, 100.0)
        margin = next(e for e in got if getattr(e, "_attr", None) == "margin_kw")
        self.assertEqual(margin._attr_native_max_value, 5.0)          # the safety margin stays as it is
        for v in (70.0, 100.0):
            run(limit.async_set_native_value(v))
            self.assertEqual(w.limit_kw, v)
            adv = next(e for e in got if isinstance(e, num.AdvisorLimitNumber))
            run(adv.async_set_native_value(v))
            self.assertEqual(w.advisor_limit_kw, v)
            self.assertEqual(w.limit_kw, v)                          # the trial value never touches the limit

    def test_an_old_limit_is_restored_unchanged(self):
        num, w, got = _entities()
        limit = next(e for e in got if getattr(e, "_attr", None) == "limit_kw")

        async def added(self):
            return None

        async def last(self):
            return SimpleNamespace(native_value=9.5)

        base = num.RestoreNumber
        base.async_added_to_hass, base.async_get_last_number_data = added, last
        try:
            w.limit_kw = 10.0
            run(limit.async_added_to_hass())
            self.assertEqual(w.limit_kw, 9.5)
        finally:
            del base.async_added_to_hass, base.async_get_last_number_data


class FormTests(unittest.TestCase):
    def test_the_setup_form_takes_up_to_100_kw(self):
        src = (PKG / "config_flow.py").read_text(encoding="utf-8")
        m = re.search(r"vol\.Required\(CONF_LIMIT, default=10\.0\): _num\(([^)]*)\)", src)
        self.assertIsNotNone(m)
        lo, hi = (a.strip() for a in m.group(1).split(",")[:2])
        self.assertEqual(lo, "1")
        self.assertEqual(hi, "LIMIT_MAX_KW")
        self.assertIn("LIMIT_MAX_KW", re.search(r"from \.const import \(([^)]*)\)", src).group(1))


class BeraterUndBilderTests(unittest.TestCase):
    def test_the_advisor_with_70_and_100_kw(self):
        for limit in (70.0, 100.0):
            for lang in ("de", "en"):
                r = b.berater(_scaled(), episodes_log(6), {}, DEVICES, HEUTE, limit_kw=limit, test_kw=limit - 5.0, lang=lang,
                              month_peak_kw=84.0, months={"2026-11": {"kw": 84.0, "ug": 84.0}}, prices=(40.0, 80.0, 50.0))
                svg, alt = bilder.grenze_test(r["limit_test"], lang, "EUR")
                check_image(self, svg)
                self.assertTrue(alt)

    def test_the_charts_with_70_and_100_kw(self):
        q = [[t, v * 7.0] for t, v in quarters()]
        h = [{**x, "typical": x["typical"] * 7.0, "high": x["high"] * 7.0} for x in hours()]
        p = {d: 60.0 + (i % 6) * 5.0 for i, d in enumerate(sorted(_scaled()))}
        for limit in (70.0, 100.0):
            for lang in ("de", "en"):
                for svg, alt in (bilder.jetzt(65.0, limit, limit + 0.5, lang),
                                 bilder.viertelstunden(q, limit, lang, spitze_heute=78.4, spitze_monat=78.4, eingriffe=3),
                                 bilder.prognose(h, limit, lang),
                                 bilder.tagesspitzen(p, limit, TODAY, lang)):
                    check_image(self, svg)
                    self.assertTrue(alt)
                    self.assertIn(f"{limit:.0f}", svg + alt)


if __name__ == "__main__":
    unittest.main()
