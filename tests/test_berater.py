"""Spitzen-Berater, Stufe 1 (berater.py): reine Funktionen ohne Home Assistant.

Jeder Rat mit Beispieldaten; zu wenig Daten = kein Rat; None, leere, negative und kaputte Werte und die Sommerzeit sauber. Der
Berater rechnet nur und schlägt vor: er ändert nie eine Einstellung und greift nie in die Regelung ein.
"""

from __future__ import annotations

import copy
import re
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
import berater as b
from pricing import monthly_cost

HEUTE = date(2026, 11, 28)
TZ = timezone(timedelta(hours=1))
PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"


def peaks(n=30, hoch_at=("03:00", "03:15", "04:00", "04:30", "05:00", "05:45", "02:45", "03:30", "04:15", "05:15", "03:45"),
          ende=HEUTE):
    """`n` Tage bis `ende`: jeder dritte Tag ein hoher Tag (Wallbox nachts), die anderen niedrig am Abend."""
    out = {}
    k = 0
    for i in range(n):
        d = (ende - timedelta(days=i)).isoformat()
        if i % 3 == 0:
            out[d] = {"kw": 12.0 + (i % 5) * 0.4, "at": hoch_at[k % len(hoch_at)]}
            k += 1
        else:
            out[d] = {"kw": 2.0 + (i % 4) * 0.3, "at": "19:15"}
    return out


def log_entry(t, text, shadow=False):
    return {"t": t.isoformat(timespec="seconds"), "text": text, "shadow": shadow}


DEVICES = [{"name": "Pool", "priority": 2, "kind": "switch"}, {"name": "Wallbox", "priority": 5, "kind": "wallbox"},
           {"name": "Wallbox Garage", "priority": 6, "kind": "wallbox"}]


def episodes_log(n=6, start=datetime(2026, 11, 20, 3, 0, tzinfo=TZ), shadow=False):
    """`n` Eingriffe, je einer pro Tag: zuerst der Pool (0,75 kW), 30 s später die Wallbox (16 A -> 12 A, dreiphasig)."""
    out = []
    for i in range(n):
        t = start + timedelta(days=i)
        out.append(log_entry(t, "Pool aus (750 W, 0.6 kW zu viel)", shadow))
        out.append(log_entry(t + timedelta(seconds=30), "Wallbox 16 A -> 12 A (3-phasig, 1.2 kW zu viel)", shadow))
        out.append(log_entry(t + timedelta(minutes=20), "Wallbox wieder 16 A", shadow))
        out.append(log_entry(t + timedelta(minutes=21), "Pool wieder an", shadow))
    return list(reversed(out))   # the guard keeps its log newest first


class ModuleTests(unittest.TestCase):
    def test_no_home_assistant_imports(self):
        src = (PKG / "berater.py").read_text(encoding="utf-8")
        self.assertNotIn("homeassistant", src)

    def test_never_touches_the_control(self):
        """Der Berater liest nur: kein Import der Regelung, keine Dienstaufrufe, keine Einstellungen."""
        src = (PKG / "berater.py").read_text(encoding="utf-8")
        for word in ("engine", "async_", "services", "set_value", "turn_on", "turn_off"):
            self.assertNotIn(word, src, word)


class ZeitMusterTests(unittest.TestCase):
    def test_cluster_of_the_highest_days(self):
        m = b.zeit_muster(peaks(56), HEUTE)
        self.assertTrue(m["enough"])
        self.assertEqual(m["days"], 56)
        self.assertEqual(len(m["top"]), 14)
        w = m["window"]
        self.assertIsNotNone(w)
        self.assertEqual(w["of"], 14)
        self.assertGreaterEqual(w["n"], 9)              # at least 60 % of the top days
        self.assertEqual((w["start"], w["end"]), ("02:45", "06:00"))
        self.assertLessEqual(w["slots"], b.MUSTER_MAX_SLOTS)

    def test_too_few_days_no_pattern_and_no_advice(self):
        m = b.zeit_muster(peaks(13), HEUTE)
        self.assertFalse(m["enough"])
        self.assertIsNone(m["window"])
        self.assertEqual(m["top"], [])
        self.assertEqual(b.ratschlaege(m, b.eingriffe_auswerten([], {}, DEVICES, HEUTE), DEVICES, False, "de"), [])

    def test_exactly_fourteen_days_is_enough_with_half_of_them_as_top(self):
        m = b.zeit_muster(peaks(14), HEUTE)
        self.assertTrue(m["enough"])
        self.assertEqual(len(m["top"]), 7)

    def test_days_without_time_are_counted_but_not_used(self):
        p = peaks(20)
        for d in list(p)[:10]:
            p[d] = {"kw": 13.0, "at": ""}           # imported history has no time of day
        m = b.zeit_muster(p, HEUTE)
        self.assertEqual(m["without_time"], 10)
        self.assertEqual(m["days"], 10)
        self.assertFalse(m["enough"])                  # 10 days with a time are fewer than 14

    def test_broken_values(self):
        p = {"2026-11-27": None, "2026-11-26": {"kw": None, "at": "03:00"}, "2026-11-25": {"kw": -3.0, "at": "03:00"},
             "kaputt": {"kw": 5.0, "at": "03:00"}, "2026-11-24": {"kw": "x", "at": "03:00"}, "2026-11-23": {"kw": 4.0, "at": "25:00"},
             "2026-11-22": {"kw": 4.0, "at": None}, "2026-11-21": "9.0", "2027-01-01": {"kw": 9.0, "at": "03:00"}}
        m = b.zeit_muster(p, HEUTE)
        self.assertEqual(m["days"], 0)
        self.assertEqual(m["without_time"], 2)        # 25:00 and None: a peak, but no usable time
        self.assertFalse(m["enough"])
        self.assertFalse(b.zeit_muster(None, HEUTE)["enough"])
        self.assertFalse(b.zeit_muster({}, HEUTE)["enough"])
        self.assertFalse(b.zeit_muster([1, 2], HEUTE)["enough"])

    def test_window_across_midnight(self):
        p = {}
        times = ["23:30", "23:45", "00:00", "00:15", "00:30", "23:15", "00:45"]
        for i in range(28):
            d = (HEUTE - timedelta(days=i)).isoformat()
            p[d] = {"kw": 11.0 + i * 0.01, "at": times[i % len(times)]} if i < 14 else {"kw": 2.0, "at": f"{8 + i % 10:02d}:00"}
        w = b.zeit_muster(p, HEUTE)["window"]
        self.assertEqual((w["start"], w["end"]), ("23:15", "01:00"))
        self.assertEqual(w["n"], 14)

    def test_no_cluster_no_window_no_advice(self):
        p = {}
        for i in range(28):
            p[(HEUTE - timedelta(days=i)).isoformat()] = {"kw": 10.0 + i * 0.1, "at": f"{(i * 5) % 24:02d}:00"}
        m = b.zeit_muster(p, HEUTE)
        self.assertTrue(m["enough"])
        self.assertIsNone(m["window"])
        self.assertEqual([a for a in b.ratschlaege(m, b.eingriffe_auswerten([], {}, [], HEUTE), [], False, "de")
                          if a["id"] == "time_pattern"], [])

    def test_without_cluster_the_most_frequent_window_as_a_finding(self):
        """Auch unter 60 %: das häufigste 6-Stunden-Fenster wird genannt (nur Befund, kein Rat)."""
        p = {}
        for i in range(28):
            p[(HEUTE - timedelta(days=i)).isoformat()] = {"kw": 10.0 + i * 0.1, "at": f"{(i * 5) % 24:02d}:00"}
        m = b.zeit_muster(p, HEUTE)
        best = m["best"]
        self.assertIsNotNone(best)
        self.assertLess(best["n"], 0.6 * best["of"])
        self.assertLessEqual(best["slots"], b.MUSTER_MAX_SLOTS)
        line = " ".join(b.status_zeilen(m, b.eingriffe_auswerten([], {}, [], HEUTE), "de"))
        self.assertIn(f"am häufigsten zwischen {best['start']} und {best['end']} ({best['n']} von {best['of']} Tagen)", line)
        self.assertIn("noch keine klare Häufung", line)
        en = " ".join(b.status_zeilen(m, b.eingriffe_auswerten([], {}, [], HEUTE), "en"))
        self.assertIn(f"most often between {best['start']} and {best['end']} ({best['n']} of {best['of']} days)", en)
        # with a cluster best and window are the same
        m = b.zeit_muster(peaks(56), HEUTE)
        self.assertEqual(m["best"], m["window"])
        self.assertIsNone(b.zeit_muster({}, HEUTE)["best"])

    def test_daylight_saving_days(self):
        """Am Tag der Umstellung (29.03. eine Stunde weniger, 25.10. eine doppelt): die Uhrzeit ist Ortszeit 'HH:MM' und zählt
        wie an jedem anderen Tag; eine Uhrzeit aus der doppelten Stunde fällt in dieselbe Viertelstunde."""
        p = {}
        for i in range(20):
            p[(date(2026, 10, 31) - timedelta(days=i)).isoformat()] = {"kw": 12.0 + i * 0.01, "at": "02:15"}
        p["2026-10-25"] = {"kw": 14.0, "at": "02:30"}
        m = b.zeit_muster(p, date(2026, 10, 31))
        self.assertEqual(m["top"][0]["date"], "2026-10-25")
        self.assertEqual(m["window"]["start"], "02:15")
        spring = {(date(2026, 4, 5) - timedelta(days=i)).isoformat(): {"kw": 9.0, "at": "03:00"} for i in range(14)}
        self.assertEqual(b.zeit_muster(spring, date(2026, 4, 5))["window"]["start"], "03:00")

    def test_only_the_last_eight_weeks(self):
        old = peaks(30, ende=HEUTE - timedelta(days=100))
        self.assertFalse(b.zeit_muster(old, HEUTE)["enough"])


class EingriffeTests(unittest.TestCase):
    def test_first_device_and_mean_amount(self):
        e = b.eingriffe_auswerten(episodes_log(6), {}, DEVICES, HEUTE)
        self.assertTrue(e["enough"])
        self.assertEqual(e["basis"], "real")
        self.assertEqual(e["episodes_real"], 6)
        self.assertEqual(e["episodes_observed"], 0)
        dev = {d["name"]: d for d in e["devices"]}
        self.assertEqual(dev["Pool"]["first_real"], 6)
        self.assertEqual(dev["Wallbox"]["first_real"], 0)
        self.assertAlmostEqual(dev["Pool"]["mean_kw"], 0.75)
        self.assertAlmostEqual(dev["Wallbox"]["mean_kw"], 4 * 3 * 230 / 1000, places=3)   # 4 A x 3 phases x 230 V
        self.assertTrue(dev["Wallbox"]["estimated"])
        self.assertNotIn("Wallbox Garage", [d["name"] for d in e["devices"] if d["lines_real"]])

    def test_longest_name_wins(self):
        log = [log_entry(datetime(2026, 11, 20, 3, 0, tzinfo=TZ) + timedelta(days=i), "Wallbox Garage aus (2000 W, 1.0 kW zu viel)")
               for i in range(5)]
        e = b.eingriffe_auswerten(log, {}, DEVICES, HEUTE)
        dev = {d["name"]: d for d in e["devices"]}
        self.assertEqual(dev["Wallbox Garage"]["first_real"], 5)
        self.assertEqual(dev["Wallbox"]["first_real"], 0)

    def test_real_and_observed_separately(self):
        log = episodes_log(3) + episodes_log(6, start=datetime(2026, 11, 10, 3, 0, tzinfo=TZ), shadow=True)
        e = b.eingriffe_auswerten(log, {}, DEVICES, HEUTE)
        self.assertEqual((e["episodes_real"], e["episodes_observed"]), (3, 6))
        self.assertEqual(e["basis"], "observed")       # 3 real ones are too few, 6 observed are enough
        dev = {d["name"]: d for d in e["devices"]}
        self.assertEqual((dev["Pool"]["first_real"], dev["Pool"]["first_observed"]), (3, 6))

    def test_observe_only_lines_and_ahead_lines(self):
        t0 = datetime(2026, 11, 20, 3, 0, tzinfo=TZ)
        log = []
        for i in range(5):
            t = t0 + timedelta(days=i)
            log.append(log_entry(t, "Nur beobachten: Pool würde um 0.8 kW gesenkt (1.0 kW zu viel), es wurde nichts gesendet "
                                    "(beim Gerät ist „Nur beobachten“ an)"))
            log.append(log_entry(t + timedelta(seconds=20), "Vorausschauend (laut Prognose Spitzen bis 12.0 kW, typisch 9.0 kW): "
                                                            "Wallbox 16 A -> 10 A (3-phasig, 2.0 kW zu viel)"))
            log.append(log_entry(t + timedelta(seconds=40), "Observe only: Wallbox would be limited from 16 A to 10 A (−4.1 kW, "
                                                            "2.0 kW too much), nothing was sent (Observe only is on at the device)"))
        e = b.eingriffe_auswerten(log, {}, DEVICES, HEUTE)
        dev = {d["name"]: d for d in e["devices"]}
        self.assertEqual(dev["Pool"]["lines_observed"], 5)
        self.assertEqual(dev["Wallbox"]["lines_real"], 5)
        self.assertEqual(dev["Wallbox"]["lines_observed"], 5)
        self.assertAlmostEqual(dev["Pool"]["mean_kw"], 0.8)

    def test_amounts_from_every_kind_of_line(self):
        cases = [("Pool aus (750 W, 0.6 kW zu viel)", 0.75, False), ("Pool off (750 W, 0.6 kW too much)", 0.75, False),
                 ("Wallbox 16 A -> 12 A (2-phasig, 1.0 kW zu viel)", 4 * 2 * 0.23, True),
                 ("Wallbox paused (1.2 kW too much, the minimum current is not enough, every other lever used; before 4.2 kW)", 4.2, False),
                 ("Wallbox pausiert (1.2 kW zu viel, Mindeststrom reicht nicht, alle anderen Hebel ausgeschöpft; vorher 4.2 kW)", 4.2, False),
                 ("Wallbox: Batterie freigegeben (1.0 kW zu viel)", None, False), ("Wallbox 12 A -> 16 A (3-phasig, 1.0 kW zu viel)", None, False),
                 ("Wallbox auf 1-phasig 16 A (2.0 kW zu viel), kurze Ladepause durch Phasenwechsel", None, False)]
        for text, kw, est in cases:
            got, g_est = b._menge(text.split(" ", 1)[1], 230.0)
            if kw is None:
                self.assertIsNone(got, text)
            else:
                self.assertAlmostEqual(got, kw, places=3, msg=text)
                self.assertEqual(g_est, est, text)

    def test_too_few_interventions_no_advice(self):
        e = b.eingriffe_auswerten(episodes_log(4), {}, DEVICES, HEUTE)
        self.assertFalse(e["enough"])
        self.assertEqual(b.ratschlaege(b.zeit_muster({}, HEUTE), e, DEVICES, False, "de"), [])

    def test_lines_close_together_are_one_intervention(self):
        t = datetime(2026, 11, 20, 3, 0, tzinfo=TZ)
        log = [log_entry(t + timedelta(minutes=5 * i), "Pool aus (750 W, 0.6 kW zu viel)") for i in range(6)]   # 25 min, gaps 5 min
        self.assertEqual(b.eingriffe_auswerten(log, {}, DEVICES, HEUTE)["episodes_real"], 1)

    def test_counts_of_the_last_days(self):
        counts = {(HEUTE - timedelta(days=i)).isoformat(): {"real": 2, "shadow": 1} for i in range(50)}
        counts["kaputt"] = {"real": "x"}
        e = b.eingriffe_auswerten([], counts, DEVICES, HEUTE)
        self.assertEqual(e["counts"], {"real": 60, "observed": 30, "days": 30})

    def test_broken_log(self):
        log = [None, "text", {"t": None, "text": "Pool aus (750 W, 0.6 kW zu viel)"}, {"t": "kaputt", "text": "Pool aus (7 W, 1 kW zu viel)"},
               {"t": "2026-11-20T03:00:00", "text": None}, {"t": "2026-11-20T03:00:00+01:00", "text": "Unbekannt aus (750 W, 0.6 kW zu viel)"},
               {"t": "2026-11-21T03:00:00", "text": "Pool aus (750 W, 0.6 kW zu viel)"}]   # naive time: still read
        e = b.eingriffe_auswerten(log, None, [{"name": ""}, None, {"priority": 3}, *DEVICES], HEUTE)
        self.assertEqual(e["episodes_real"], 1)
        self.assertFalse(e["enough"])
        self.assertEqual(b.eingriffe_auswerten(None, None, None, HEUTE)["episodes_real"], 0)


class RatschlagTests(unittest.TestCase):
    def advice(self, lang="de", predictive=False, devices=DEVICES, log=None):
        return b.ratschlaege(b.zeit_muster(peaks(56), HEUTE),
                             b.eingriffe_auswerten(episodes_log(6) if log is None else log, {}, devices, HEUTE), devices, predictive, lang)

    def test_time_pattern_advice(self):
        a = {x["id"]: x for x in self.advice()}["time_pattern"]
        self.assertEqual(a["level"], "suggestion")
        self.assertRegex(a["value"], r"^\d+ von 14$")
        self.assertIn("zwischen 02:45 und 06:00", a["reason"])
        self.assertIn("8 Wochen", a["reason"])
        self.assertIn("Vorausschauend drosseln", a["suggestion"])
        self.assertEqual(a["setting"], "Vorausschauend drosseln")
        self.assertIn("trage es selbst ein", a["suggestion"])
        on = {x["id"]: x for x in self.advice(predictive=True)}["time_pattern"]
        self.assertNotIn("Vorausschauend drosseln", on["suggestion"])   # already on: the start time of the big consumer
        self.assertIn("trage es selbst ein", on["suggestion"])

    def test_first_device_and_priority(self):
        a = {x["id"]: x for x in self.advice()}
        first = a["first_device"]
        self.assertEqual(first["level"], "info")
        self.assertEqual(first["value"], "6 von 6")
        self.assertIn("Pool", first["reason"])
        self.assertIn("geschätzt", first["reason"])
        prio = a["priority"]
        self.assertEqual(prio["level"], "suggestion")
        self.assertIn("geschätzt", prio["reason"])
        self.assertIn("Wallbox", prio["suggestion"])
        self.assertIn("Priorität", prio["setting"])
        self.assertIn("trage es selbst ein", prio["suggestion"])

    def test_no_priority_advice_when_it_is_already_so(self):
        devices = [{"name": "Pool", "priority": 6, "kind": "switch"}, {"name": "Wallbox", "priority": 5, "kind": "wallbox"}]
        self.assertNotIn("priority", [x["id"] for x in self.advice(devices=devices)])

    def test_no_priority_advice_with_too_few_amounts(self):
        log = [x for x in episodes_log(6) if "Wallbox 16 A" not in x["text"]]
        self.assertNotIn("priority", [x["id"] for x in self.advice(log=log)])

    def test_english(self):
        a = {x["id"]: x for x in self.advice("en")}
        self.assertIn("between 02:45 and 06:00", a["time_pattern"]["reason"])
        self.assertIn("enter it yourself", a["time_pattern"]["suggestion"])
        self.assertIn("estimated", a["first_device"]["reason"])
        self.assertEqual(a["first_device"]["value"], "6 of 6")
        self.assertIn("Priority", a["priority"]["setting"])

    def test_every_advice_has_its_fields_and_one_sentence_reason(self):
        for lang in ("de", "en"):
            for x in self.advice(lang):
                for k in ("id", "level", "title", "value", "unit", "reason", "suggestion", "setting", "days"):
                    self.assertIn(k, x)
                self.assertTrue(x["title"] and x["reason"])
                self.assertEqual(len(re.findall(r"[.!?](\s|$)", x["reason"])), 1, x["reason"])

    def test_the_inputs_stay_as_they_were(self):
        p, log, dev, counts = peaks(56), episodes_log(6), copy.deepcopy(DEVICES), {"2026-11-27": {"real": 1, "shadow": 0}}
        before = copy.deepcopy((p, log, dev, counts))
        b.berater(p, log, counts, dev, HEUTE, limit_kw=10.0, test_kw=8.0)
        self.assertEqual(before, (p, log, dev, counts))


class GrenzeTestenTests(unittest.TestCase):
    PRICES = (40.0, 80.0, 5.0)

    def test_days_over_the_test_limit_and_the_set_one(self):
        g = b.grenze_testen(peaks(56), 8.0, 10.0, HEUTE)
        self.assertTrue(g["enough"])
        self.assertEqual(g["days"], 56)
        self.assertEqual(g["over_test"], 19)            # every third day is high (12-13.6 kW)
        self.assertEqual(g["over_limit"], 19)
        g = b.grenze_testen(peaks(56), 13.0, 10.0, HEUTE)
        self.assertLess(g["over_test"], g["over_limit"])
        self.assertEqual(g["test_kw"], 13.0)
        self.assertEqual(len(g["series"]), 56)

    def test_cost_with_the_formula_of_the_guard(self):
        months = {"2026-10": {"kw": 13.6, "ug": 14.0}, "2026-11": {"kw": 10.2, "ug": 12.0}, "2025-01": {"kw": 9.0, "ug": 9.0}}
        g = b.grenze_testen(peaks(56), 8.0, 10.0, HEUTE, months=months, prices=self.PRICES)
        c = g["cost"]
        self.assertEqual([m["month"] for m in g["months"]], ["2026-10", "2026-11"])   # only the last 12 months
        want_test = monthly_cost(8.0, *self.PRICES) * 2
        want_limit = monthly_cost(10.0, *self.PRICES) * 2
        self.assertAlmostEqual(c["test"], round(want_test, 2))
        self.assertAlmostEqual(c["limit"], round(want_limit, 2))
        self.assertAlmostEqual(c["difference"], round(want_test - want_limit, 2))
        self.assertIsNone(c["per_year"])                # fewer than 3 months: no projection
        # the peak a month needed without the guard (ug) decides: 12 kW in November, a test limit of 13 kW costs 12 kW
        g = b.grenze_testen(peaks(56), 13.0, 10.0, HEUTE, months=months, prices=self.PRICES)
        nov = next(m for m in g["months"] if m["month"] == "2026-11")
        self.assertAlmostEqual(nov["cost_test"], round(monthly_cost(12.0, *self.PRICES), 2))

    def test_projection_over_a_year_from_three_months(self):
        months = {m: {"kw": 12.0, "ug": 12.0} for m in ("2026-09", "2026-10", "2026-11")}
        c = b.grenze_testen(peaks(56), 8.0, 10.0, HEUTE, months=months, prices=self.PRICES)["cost"]
        self.assertAlmostEqual(c["per_year"], round(c["difference"] / 3 * 12, 2))

    def test_months_from_the_daily_peaks_when_none_are_given(self):
        g = b.grenze_testen(peaks(56), 8.0, 10.0, HEUTE, prices=self.PRICES)
        self.assertEqual([m["month"] for m in g["months"]], ["2026-10", "2026-11"])
        self.assertIsNotNone(g["cost"])

    def test_without_prices_no_cost(self):
        for prices in (None, (0.0, 0.0, 5.0), ("x", None, 5)):
            self.assertIsNone(b.grenze_testen(peaks(56), 8.0, 10.0, HEUTE, prices=prices)["cost"])

    def test_too_few_days(self):
        g = b.grenze_testen(peaks(27), 8.0, 10.0, HEUTE)
        self.assertFalse(g["enough"])
        self.assertIsNone(g["over_test"])
        self.assertIsNone(g["cost"])

    def test_broken_test_values_fall_back_to_the_set_limit(self):
        for x in (None, -2.0, 0.0, "x", float("nan")):
            self.assertEqual(b.grenze_testen(peaks(56), x, 10.0, HEUTE)["test_kw"], 10.0, x)
        self.assertIsNone(b.grenze_testen(peaks(56), None, None, HEUTE)["over_test"])

    def test_note_says_how_it_was_counted(self):
        self.assertIn("ohne die Wirkung des Wächters neu zu rechnen", b.text("de", "lt_note"))
        self.assertIn("without working out the effect of the guard again", b.text("en", "lt_note"))


class TagTests(unittest.TestCase):
    def test_highest_days_to_choose(self):
        opts = b.tage_auswahl(peaks(56), HEUTE, "de")
        self.assertEqual(len(opts), b.TAG_ANZAHL)
        self.assertEqual(opts, sorted(opts, key=lambda o: -o["kw"]))
        self.assertRegex(opts[0]["label"], r"^\d\d\.\d\d\.2026 · \d+,\d kW$")
        self.assertRegex(b.tage_auswahl(peaks(56), HEUTE, "en")[0]["label"], r"^2026-\d\d-\d\d · \d+\.\d kW$")
        self.assertEqual(b.tage_auswahl({}, HEUTE, "de"), [])
        self.assertEqual(b.tage_auswahl(None, HEUTE, "de"), [])

    def test_detail_with_everything_stored(self):
        day = "2026-11-25"
        p = {day: {"kw": 12.4, "at": "03:15"}}
        quarters = [["2026-11-25T03:00+01:00", 6.0, 6.0, None], ["2026-11-25T03:15+01:00", 12.4, 13.0, 9.0],
                    ["2026-11-24T03:15+01:00", 1.0, 1.0, None], ["kaputt"], None]
        t = datetime(2026, 11, 25, 3, 16, tzinfo=TZ)
        log = [log_entry(t, "Wallbox 16 A -> 12 A (3-phasig, 1.2 kW zu viel)"), log_entry(t, "Pool aus (750 W, 0.6 kW zu viel)", True),
               log_entry(t + timedelta(days=1), "Pool aus (750 W, 0.6 kW zu viel)")]
        rows = [{"slot": 13, "zeit": "03:15", "m5": 11.8, "typ": 4.0, "hoch": 9.0, "ende": 12.4, "flags": 1},
                {"slot": 12, "zeit": "03:00", "m5": None, "typ": None, "hoch": None, "ende": 6.0, "flags": 0}]
        d = b.tag_detail(day, p, quarters, log, rows, 10.0, "de")
        self.assertEqual((d["peak_kw"], d["at"]), (12.4, "03:15"))
        self.assertEqual(d["quarters"], [["03:00", 6.0], ["03:15", 12.4]])
        self.assertTrue(d["quarters_stored"])
        self.assertEqual(d["interventions"], {"real": 1, "observed": 1})
        self.assertEqual(len(d["log"]), 2)
        self.assertTrue(d["protocol"]["stored"])
        self.assertEqual(d["protocol"]["flagged"], 1)
        self.assertEqual(d["protocol"]["peak"]["m5"], 11.8)
        # the counts of the guard (kept 40 days) win over the log (200 lines)
        d = b.tag_detail(day, p, quarters, log, rows, 10.0, "de", counts={day: {"real": 4, "shadow": 2}})
        self.assertEqual(d["interventions"], {"real": 4, "observed": 2})

    def test_detail_says_what_is_missing(self):
        d = b.tag_detail("2026-05-01", {"2026-05-01": {"kw": 9.0, "at": ""}}, [], [], [], 10.0, "de")
        self.assertIsNone(d["at"])
        self.assertFalse(d["quarters_stored"])
        self.assertFalse(d["protocol"]["stored"])
        self.assertEqual(d["log"], [])
        self.assertTrue(d["missing"])
        for m in d["missing"]:
            self.assertTrue(m.endswith("."))
        unknown = b.tag_detail(None, {}, None, None, None, None, "en")
        self.assertFalse(unknown["known"])

    def test_double_hour_in_october(self):
        """25.10.: die Stunde 02:00-03:00 kommt zweimal; je Viertelstunde zählt der höhere Wert."""
        day = "2026-10-25"
        quarters = [[f"{day}T02:15+02:00", 3.0, 3.0, None], [f"{day}T02:15+01:00", 9.0, 9.0, None]]
        rows = [{"slot": 9, "zeit": "02:15", "ende": 3.0, "m5": 2.0, "flags": 0}, {"slot": 9, "zeit": "02:15", "ende": 9.0, "m5": 8.0, "flags": 0}]
        d = b.tag_detail(day, {day: {"kw": 9.0, "at": "02:15"}}, quarters, [], rows, 10.0, "de")
        self.assertEqual(d["quarters"], [["02:15", 9.0]])
        self.assertEqual(d["protocol"]["peak"]["ende"], 9.0)


def mit_import(p=None, kw=15.0, vor=70):
    """Tage des Wächters plus ein höherer Tag aus dem Verlaufsimport (nur die Spitze, keine Uhrzeit)."""
    p = dict(peaks(56) if p is None else p)
    day = (HEUTE - timedelta(days=vor)).isoformat()
    p[day] = {"kw": kw}
    return p, day


class TagVorgabeTests(unittest.TestCase):
    """Rückmeldung 28.11.2026 am Handy: vorgewählt war ein importierter Tag, von dem nur die Spitze bekannt ist."""

    def test_imported_days_say_peak_only_in_the_label(self):
        p, imp = mit_import()
        for lang, tail in (("de", " · nur Spitze"), ("en", " · peak only")):
            opts = b.tage_auswahl(p, HEUTE, lang)
            self.assertEqual(opts[0]["date"], imp)                       # still the highest and choosable
            self.assertTrue(opts[0]["label"].endswith(tail), opts[0]["label"])
            self.assertFalse(opts[0]["details"])
            for o in opts[1:]:
                self.assertFalse(o["label"].endswith(tail), o["label"])
                self.assertTrue(o["details"])

    def test_default_is_the_highest_day_with_data(self):
        p, imp = mit_import()
        r = b.berater(p, [], {}, [], HEUTE, limit_kw=10.0, lang="de")
        self.assertNotEqual(r["day"]["date"], imp)
        self.assertEqual(r["day"]["date"], next(o["date"] for o in r["days"] if o["details"]))
        self.assertIn(r["day"]["date"], [o["date"] for o in r["days"]])     # options and default fit together
        self.assertEqual(r["days"][0]["date"], imp)                         # the imported day stays in the list

    def test_a_chosen_imported_day_is_kept(self):
        p, imp = mit_import()
        r = b.berater(p, [], {}, [], HEUTE, limit_kw=10.0, day=imp)
        self.assertEqual(r["day"]["date"], imp)

    def test_only_imported_days_the_highest(self):
        p = {(HEUTE - timedelta(days=i)).isoformat(): {"kw": 5.0 + i * 0.1} for i in range(20)}
        r = b.berater(p, [], {}, [], HEUTE, limit_kw=10.0)
        self.assertEqual(r["day"]["date"], r["days"][0]["date"])
        self.assertFalse(r["days"][0]["details"])

    def test_data_without_a_time_counts_too(self):
        """Ein Tag ohne Uhrzeit, aber mit Viertelstunden (oder Zählung, Protokoll): er hat Daten."""
        p, imp = mit_import()
        quarters = [[f"{imp}T03:00+01:00", 15.0, 0, None]]
        r = b.berater(p, [], {}, [], HEUTE, limit_kw=10.0, quarters=quarters)
        self.assertEqual(r["day"]["date"], imp)
        self.assertTrue(r["days"][0]["details"])
        self.assertFalse(r["days"][0]["label"].endswith("nur Spitze"))
        r = b.berater(p, [], {}, [], HEUTE, limit_kw=10.0, protokoll_rows=lambda d: [{"slot": 12}] if d == imp else [])
        self.assertEqual(r["day"]["date"], imp)
        r = b.berater(p, [], {imp: {"real": 1, "shadow": 0}}, [], HEUTE, limit_kw=10.0)
        self.assertEqual(r["day"]["date"], imp)

    def test_a_broken_forecast_log_does_not_break_the_default(self):
        p, imp = mit_import()

        def boom(day):
            raise RuntimeError("kaputt")

        r = b.berater(p, [], {}, [], HEUTE, limit_kw=10.0, protokoll_rows=boom)
        self.assertNotEqual(r["day"]["date"], imp)


class TagHinweisTests(unittest.TestCase):
    """Ein Satz je Lage statt vier einzelner Hinweise; Eingriffe ohne Daten unbekannt (None), nicht 0."""

    def test_peak_only_one_sentence_and_no_interventions(self):
        for lang, words in (("de", ("nur die Spitze bekannt", "Verlaufsimport", "seit der Aufzeichnung")),
                            ("en", ("only the peak", "history import", "since the guard records"))):
            d = b.tag_detail("2026-09-24", {"2026-09-24": {"kw": 12.1}}, [], [], [], 10.0, lang)
            self.assertEqual(len(d["missing"]), 1, d["missing"])
            for w in words:
                self.assertIn(w, d["missing"][0], lang)
            self.assertFalse(d["details"])
            self.assertEqual(d["interventions"], {"real": None, "observed": None})

    def test_only_what_is_missing_in_one_sentence(self):
        day = "2026-11-25"
        quarters = [[f"{day}T03:15+01:00", 12.4, 0, None]]
        d = b.tag_detail(day, {day: {"kw": 12.4, "at": "03:15"}}, quarters, [], [], 10.0, "de")
        self.assertTrue(d["details"])
        self.assertEqual(d["interventions"], {"real": 0, "observed": 0})   # data there, no intervention: 0
        self.assertEqual(len(d["missing"]), 1)
        self.assertIn("Prognose-Protokoll", d["missing"][0])
        for w in ("Viertelstunden", "Uhrzeit", "nur die Spitze"):
            self.assertNotIn(w, d["missing"][0])
        d = b.tag_detail(day, {day: {"kw": 12.4}}, quarters, [], [], 10.0, "en")
        self.assertEqual(len(d["missing"]), 1)
        self.assertIn("time of the peak", d["missing"][0])
        self.assertIn(" and ", d["missing"][0])                           # two parts in one sentence
        self.assertTrue(d["missing"][0].endswith("."))

    def test_nothing_missing_no_hint(self):
        day = "2026-11-25"
        t = datetime(2026, 11, 25, 3, 16, tzinfo=TZ)
        d = b.tag_detail(day, {day: {"kw": 12.4, "at": "03:15"}}, [[f"{day}T03:15+01:00", 12.4, 0, None]],
                         [log_entry(t, "Pool aus (750 W, 0.6 kW zu viel)")], [{"slot": 13, "ende": 12.4}], 10.0, "de")
        self.assertEqual(d["missing"], [])

    def test_no_log_lines_are_only_missing_with_interventions(self):
        day = "2026-11-25"
        base = (day, {day: {"kw": 12.4, "at": "03:15"}}, [[f"{day}T03:15+01:00", 12.4, 0, None]], [], [{"slot": 13}], 10.0, "de")
        self.assertEqual(b.tag_detail(*base)["missing"], [])                 # no intervention, no line: nothing missing
        d = b.tag_detail(*base, counts={day: {"real": 2, "shadow": 0}})
        self.assertEqual(len(d["missing"]), 1)
        self.assertIn("Protokoll", d["missing"][0])


class FlotteTests(unittest.TestCase):
    def test_placeholder_with_the_real_structure(self):
        f = b.flotten_vergleich(True, 12.3)
        self.assertEqual(f["shared"], True)
        self.assertFalse(f["available"])
        self.assertEqual(f["your_peak_kw"], 12.3)
        for k in ("median_kw", "p25_kw", "p75_kw", "households", "min_households"):
            self.assertIn(k, f)
        self.assertIsNone(f["median_kw"])

    def test_with_data_later(self):
        f = b.flotten_vergleich(True, 12.3, {"median_kw": 9.0, "p25_kw": 7.0, "p75_kw": 11.0, "households": 42})
        self.assertTrue(f["available"])
        self.assertFalse(b.flotten_vergleich(True, 12.3, {"median_kw": 9.0, "households": 3})["available"])   # fewer than 10

    def test_not_shared_no_comparison(self):
        f = b.flotten_vergleich(False, 12.3, {"median_kw": 9.0, "p25_kw": 7.0, "p75_kw": 11.0, "households": 42})
        self.assertFalse(f["shared"])
        self.assertFalse(f["available"])
        self.assertIsNone(f["median_kw"])


class GesamtTests(unittest.TestCase):
    def test_everything_together(self):
        r = b.berater(peaks(56), episodes_log(6), {}, DEVICES, HEUTE, limit_kw=10.0, test_kw=8.0, day=None, lang="de",
                      shared=False, month_peak_kw=12.0)
        self.assertEqual({a["id"] for a in r["advice"]}, {"time_pattern", "first_device", "priority"})
        self.assertEqual(r["day"]["date"], r["days"][0]["date"])     # no day chosen: the highest
        self.assertEqual(r["limit_test"]["test_kw"], 8.0)
        self.assertFalse(r["fleet"]["shared"])
        self.assertEqual(r["status"], [])

    def test_fresh_installation(self):
        r = b.berater({}, [], {}, [], HEUTE, limit_kw=10.0, lang="de")
        self.assertEqual(r["advice"], [])
        self.assertTrue(r["status"])                    # says why there is no advice yet
        self.assertIn("14", " ".join(r["status"]))
        self.assertIsNone(r["day"])

    def test_chosen_day_outside_the_list_stays_choosable(self):
        p = peaks(56)
        low = min(p, key=lambda d: p[d]["kw"])
        r = b.berater(p, [], {}, [], HEUTE, limit_kw=10.0, day=low)
        self.assertEqual(r["day"]["date"], low)
        self.assertIn(low, [o["date"] for o in r["days"]])
        r = b.berater(p, [], {}, [], HEUTE, limit_kw=10.0, day="2020-01-01")   # not stored: the highest day
        self.assertEqual(r["day"]["date"], r["days"][0]["date"])

    def test_weekly_line(self):
        r = b.berater(peaks(56), episodes_log(6), {}, DEVICES, HEUTE, limit_kw=10.0, lang="de")
        line = b.wochen_zeile(r["advice"], "de")
        self.assertTrue(line.startswith("Rat des Beraters: "))
        self.assertIn("Zeit-Muster", line)
        self.assertIsNone(b.wochen_zeile([], "de"))
        self.assertIsNone(b.wochen_zeile(None, "en"))
        self.assertTrue(b.wochen_zeile(r["advice"], "en").startswith("Advisor: "))


if __name__ == "__main__":
    unittest.main()
