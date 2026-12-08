"""0.16.2: switch-over hint "observe -> active" and the voluntary effect counts (wirkung.py).

Part A (local only, nothing is sent): in the mode *Observe* the guard counts per day in how many quarter hours it would have
intervened (`viertel`) and the largest forecast overshoot (`max_ueber_kw`), kept 30 days, each quarter hour once. A card on the
dashboard (case 1: a device, at least 3 days observed and at least 1 such quarter hour in the last 7 days; case 2: no device).
Part B (only with *Share anonymous data*): rough classes of these counts in `einrichtung.nutzung`, never values, never times.
"""

from __future__ import annotations

import asyncio  # noqa: F401 - load before the path change: the integration has its own select.py
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"))

import wirkung as wi  # noqa: E402

TZ = timezone(timedelta(hours=1))


def at(d=10, h=12, m=0, s=0):
    return datetime(2026, 12, d, h, m, s, tzinfo=TZ)


class ObservedCountTest(unittest.TestCase):
    def test_a_quarter_hour_counts_once(self):
        u = {}
        self.assertTrue(wi.beobachten(u, at(10, 12, 0, 20), True, 1.24))
        wi.beobachten(u, at(10, 12, 3), True, 0.5)
        wi.beobachten(u, at(10, 12, 14, 59), True, 2.06)
        self.assertEqual(u["beobachtet"]["2026-12-10"]["viertel"], 1)
        self.assertEqual(u["beobachtet"]["2026-12-10"]["max_ueber_kw"], 2.1)   # the largest of the quarter hour, to 0.1 kW
        wi.beobachten(u, at(10, 12, 15), True, 0.3)
        self.assertEqual(u["beobachtet"]["2026-12-10"]["viertel"], 2)
        self.assertEqual(u["beobachtet"]["2026-12-10"]["max_ueber_kw"], 2.1)

    def test_a_pause_in_the_quarter_hour_does_not_count_twice(self):
        u = {}
        wi.beobachten(u, at(10, 12, 1), True, 1.0)
        wi.beobachten(u, at(10, 12, 5), False, None)
        wi.beobachten(u, at(10, 12, 9), True, 1.0)
        self.assertEqual(u["beobachtet"]["2026-12-10"]["viertel"], 1)

    def test_a_day_observed_without_intervention_is_kept_with_zero(self):
        u = {}
        wi.beobachten(u, at(10), False, None)
        self.assertEqual(u["beobachtet"], {"2026-12-10": {"viertel": 0, "max_ueber_kw": 0.0}})

    def test_negative_or_missing_overshoot_is_zero(self):
        u = {}
        wi.beobachten(u, at(10), True, -0.4)       # intervened for the margin: the forecast was below the limit
        wi.beobachten(u, at(10, 13), True, None)
        self.assertEqual(u["beobachtet"]["2026-12-10"], {"viertel": 2, "max_ueber_kw": 0.0})

    def test_day_change(self):
        u = {}
        wi.beobachten(u, at(10, 23, 50), True, 1.0)
        wi.beobachten(u, at(11, 0, 5), True, 3.0)
        self.assertEqual(u["beobachtet"]["2026-12-10"], {"viertel": 1, "max_ueber_kw": 1.0})
        self.assertEqual(u["beobachtet"]["2026-12-11"], {"viertel": 1, "max_ueber_kw": 3.0})

    def test_kept_30_days(self):
        u = {}
        start = at(1)
        for i in range(40):
            wi.beobachten(u, start + timedelta(days=i), True, 1.0)
        days = sorted(u["beobachtet"])
        self.assertEqual(len(days), 30)
        self.assertEqual(days[-1], (start + timedelta(days=39)).strftime("%Y-%m-%d"))
        self.assertEqual(days[0], (start + timedelta(days=10)).strftime("%Y-%m-%d"))

    def test_after_a_restart_the_stored_state_goes_on(self):
        u = {}
        wi.beobachten(u, at(10, 12, 1), True, 1.0)
        stored = json.loads(json.dumps(u))   # as the store keeps it
        wi.beobachten(stored, at(10, 12, 8), True, 1.0)   # same quarter hour after the restart: not again
        self.assertEqual(stored["beobachtet"]["2026-12-10"]["viertel"], 1)
        wi.beobachten(stored, at(10, 12, 16), True, 1.0)
        self.assertEqual(stored["beobachtet"]["2026-12-10"]["viertel"], 2)

    def test_summer_and_winter_time(self):
        """The hour 02:00-03:00 twice at the end of October: two real quarter hours (other offsets), both counted, one day."""
        summer, winter = timezone(timedelta(hours=2)), timezone(timedelta(hours=1))
        u = {}
        wi.beobachten(u, datetime(2026, 10, 25, 2, 16, tzinfo=summer), True, 1.0)
        wi.beobachten(u, datetime(2026, 10, 25, 2, 20, tzinfo=summer), True, 1.0)
        wi.beobachten(u, datetime(2026, 10, 25, 2, 16, tzinfo=winter), True, 1.0)
        self.assertEqual(u["beobachtet"], {"2026-10-25": {"viertel": 2, "max_ueber_kw": 1.0}})
        # spring: 02:00 is skipped, 01:45 (+01:00) and 03:00 (+02:00) are neighbours, each counted once
        u = {}
        wi.beobachten(u, datetime(2026, 3, 29, 1, 50, tzinfo=winter), True, 1.0)
        wi.beobachten(u, datetime(2026, 3, 29, 3, 1, tzinfo=summer), True, 1.0)
        self.assertEqual(u["beobachtet"]["2026-03-29"]["viertel"], 2)
        # the 7-day window across the change counts the days, not 24-hour blocks
        u = {}
        for d in range(7):
            wi.beobachten(u, datetime(2026, 10, 22 + d, 12, tzinfo=summer if 22 + d < 25 else winter), True, 1.0)
        self.assertEqual(wi.karte(u, datetime(2026, 10, 28, 13, tzinfo=winter), True, 1)["viertel"], 7)

    def test_broken_store_is_started_again(self):
        for broken in ({"beobachtet": "x"}, {"beobachtet": {"2026-12-10": "x"}}, {"beobachtet": {"2026-12-10": {"viertel": "a"}}},
                       {"gezaehlt": "x"}, {"gezaehlt": {"beobachtet": "kein Datum"}}):
            u = dict(broken)
            wi.beobachten(u, at(10), True, 1.0)
            self.assertEqual(u["beobachtet"]["2026-12-10"]["viertel"], 1, broken)


class EffectCountTest(unittest.TestCase):
    def test_interventions_once_per_quarter_hour_kept_7_days(self):
        u = {}
        wi.eingriff(u, at(10, 12, 1), True)
        wi.eingriff(u, at(10, 12, 7), True)
        wi.eingriff(u, at(10, 12, 20), False)
        wi.eingriff(u, at(10, 12, 31), True)
        self.assertEqual(u["wirkung"]["2026-12-10"]["eingriffe"], 2)
        for i in range(1, 12):
            wi.eingriff(u, at(10) + timedelta(days=i), True)
        self.assertEqual(len(u["wirkung"]), 7)

    def test_over_the_limit_per_finished_quarter_hour(self):
        u = {}
        q = at(10, 12, 0)
        self.assertTrue(wi.ueber_grenze(u, q, 10.4, 10.0))
        self.assertFalse(wi.ueber_grenze(u, q, 10.4, 10.0))            # the same quarter hour only once
        wi.ueber_grenze(u, q + timedelta(minutes=15), 9.9, 10.0)       # below: no count
        wi.ueber_grenze(u, q + timedelta(minutes=30), 10.0, 10.0)      # at the limit: not over it
        self.assertEqual(u["wirkung"]["2026-12-10"]["ueber"], 1)

    def test_was_active_once(self):
        u = {}
        self.assertFalse(wi.schon_aktiv(u))
        self.assertTrue(wi.aktiv_merken(u))
        self.assertFalse(wi.aktiv_merken(u))
        self.assertTrue(wi.schon_aktiv(u))


class ClassTest(unittest.TestCase):
    def test_days(self):
        for n, k in ((0, "0"), (1, "1-3"), (3, "1-3"), (4, "4-14"), (14, "4-14"), (15, ">14"), (30, ">14")):
            self.assertEqual(wi.klasse_tage(n), k, n)

    def test_quarter_hours(self):
        for n, k in ((0, "0"), (1, "1-5"), (5, "1-5"), (6, "6-20"), (20, "6-20"), (21, ">20"), (672, ">20")):
            self.assertEqual(wi.klasse_viertel(n), k, n)


def observed(u, days, quarters_per_day=1, end=at(10), over=1.5):
    for i in range(days):
        day = end - timedelta(days=days - 1 - i)
        for q in range(quarters_per_day):
            wi.beobachten(u, day.replace(hour=12) + timedelta(minutes=15 * q), True, over)


class CardTest(unittest.TestCase):
    def test_case_1_from_3_days_and_one_quarter_hour(self):
        u = {}
        observed(u, 2, end=at(9))
        self.assertIsNone(wi.karte(u, at(9), True, 1))           # only 2 days observed
        observed(u, 1, end=at(10))
        k = wi.karte(u, at(10), True, 1)
        self.assertEqual(k, {"fall": "aktiv_vorschlag", "viertel": 3, "max_ueber_kw": 1.5, "tage": 3})

    def test_case_1_needs_a_quarter_hour_in_the_last_7_days(self):
        u = {}
        observed(u, 3, end=at(1))                                 # 3 days, long ago
        for i in range(9):
            wi.beobachten(u, at(2) + timedelta(days=i), False, None)
        self.assertIsNone(wi.karte(u, at(10), True, 2))
        wi.beobachten(u, at(10, 18), True, 0.7)
        self.assertEqual(wi.karte(u, at(10, 19), True, 2)["viertel"], 1)
        self.assertEqual(wi.karte(u, at(10, 19), True, 2)["max_ueber_kw"], 0.7)

    def test_only_the_last_7_days_are_summed(self):
        u = {}
        observed(u, 10, quarters_per_day=2)
        self.assertEqual(wi.karte(u, at(10), True, 1)["viertel"], 14)
        self.assertEqual(wi.karte(u, at(10), True, 1)["tage"], 10)

    def test_old_days_count_no_more_without_new_counts(self):
        """Switched to Active 40 days ago: the store was not cut since, but those days are no longer 'observed'."""
        u = {}
        observed(u, 5, end=at(1))
        self.assertEqual(wi.nutzung(u, at(1) + timedelta(days=40), False)["tage_beobachtet"], "0")
        self.assertEqual(wi.nutzung(u, at(1), False)["tage_beobachtet"], "4-14")

    def test_case_2_no_device(self):
        self.assertEqual(wi.karte({}, at(10), True, 0), {"fall": "kein_geraet"})
        self.assertEqual(wi.karte({}, at(10), True, 0, 0), {"fall": "kein_geraet"})

    def test_case_2_all_devices_observe_only(self):
        """Review 4, fund 2: devices set up, but all on *Observe only*: case 2 with its own sentence, never 'set Active'."""
        u = {}
        observed(u, 5)
        self.assertEqual(wi.karte(u, at(10), True, 0, 2), {"fall": "kein_geraet", "nur_beobachten": True})
        self.assertEqual(wi.karte(u, at(10), True, 1, 2)["fall"], "aktiv_vorschlag")

    def test_never_outside_observe(self):
        u = {}
        observed(u, 5)
        self.assertIsNone(wi.karte(u, at(10), False, 1))
        self.assertIsNone(wi.karte({}, at(10), False, 0))

    def test_hint_remembered(self):
        u = {}
        self.assertFalse(wi.hinweis_merken(u, None, False))
        self.assertEqual(wi.nutzung(u, at(10), False)["hinweis"], "nie")
        self.assertTrue(wi.hinweis_merken(u, {"fall": "kein_geraet"}, False))
        self.assertFalse(wi.hinweis_merken(u, {"fall": "kein_geraet"}, False))
        self.assertEqual(wi.nutzung(u, at(10), False)["hinweis"], "gezeigt")
        self.assertEqual(wi.nutzung(u, at(10), True)["hinweis"], "ausgeblendet")

    def test_a_hidden_card_is_not_counted_as_shown(self):
        u = {}
        wi.hinweis_merken(u, {"fall": "kein_geraet"}, True)
        self.assertEqual(wi.nutzung(u, at(10), False)["hinweis"], "nie")


class ReportTest(unittest.TestCase):
    def test_only_the_allowed_keys_and_only_classes(self):
        u = {}
        observed(u, 20, quarters_per_day=3)
        for i in range(5):
            wi.eingriff(u, at(10, 8) + timedelta(minutes=15 * i), True)
        wi.ueber_grenze(u, at(10, 9), 11.0, 10.0)
        wi.aktiv_merken(u)
        n = wi.nutzung(u, at(10), False)
        self.assertEqual(set(n), wi.ERLAUBT)
        self.assertEqual(wi.ERLAUBT, {"tage_beobachtet", "haette_eingegriffen_7d", "eingriffe_7d", "ueber_grenze_7d",
                                      "schon_aktiv_gewesen", "hinweis"})
        self.assertEqual(n, {"tage_beobachtet": ">14", "haette_eingegriffen_7d": ">20", "eingriffe_7d": "1-5",
                             "ueber_grenze_7d": "1-5", "schon_aktiv_gewesen": True, "hinweis": "nie"})
        for k, v in n.items():   # never a number, never a time or a date
            self.assertIsInstance(v, (str, bool), k)
            self.assertNotRegex(str(v), r"\d{4}-\d\d|\d\d:\d\d|\.", k)

    def test_empty_store(self):
        self.assertEqual(wi.nutzung({}, at(10), False), {"tage_beobachtet": "0", "haette_eingegriffen_7d": "0", "eingriffe_7d": "0",
                                                         "ueber_grenze_7d": "0", "schon_aktiv_gewesen": False, "hinweis": "nie"})

    def test_values_stay_local(self):
        u = {}
        observed(u, 4, over=3.33)
        text = json.dumps(wi.nutzung(u, at(10), False))
        self.assertNotIn("3.3", text)
        self.assertNotIn("2026", text)


if __name__ == "__main__":
    unittest.main()
