"""0.16.2: small display faults seen while filming 0.16.1 and left over from its review (UEBERGABE 04./05.12.2026).

- "Wirksame Grenze 7.0 kW": a point in the German dashboard (every number the dashboard formats itself)
- "Prognose-Protokoll: 1 Tage"
- the small device check on Today (and the long one under Settings) cut a sentence after three lines
- the English advisor title "Time pattern of your pea..." was cut
- a gap of the grid sensor was only counted when evcc took over (without evcc never; `grid_sensor_row` had no caller)
- the PV row of the device check said "no value" at night
- "being checked" stayed after a failed check
Nothing here changes the control. coordinator.py imports Home Assistant, so its functions are read from the source (ast)."""

from __future__ import annotations

import asyncio
import logging
import re
import unittest
from datetime import timedelta
from types import SimpleNamespace

import sim  # noqa: F401  (puts the integration folder on sys.path)
import dashboard
import dashboard_bilder as bilder
import geraete_check as gc
from dashboard import ENTITY_KEYS, build_views
from evcc import GridDiffer
from test_dashboard import _markdowns, _render
from test_pause_koordinator import T0, _fn

IDS = {k: f"{d}.guard_{k}" for k, d in ENTITY_KEYS.items()}


def _body(svg: str) -> str:
    """The drawn part of a graphic (the <title> holds the whole text anyway)."""
    return re.sub(r"<title>.*?</title>", "", svg or "", flags=re.S)


class DecimalCommaTests(unittest.TestCase):
    """The German dashboard writes 7,0 kW, the English one 7.0 kW."""

    def _card(self, lang, needle):
        return next(c["content"] for c in _markdowns(build_views(IDS, lang)) if needle in c["content"])

    def test_effective_limit_in_the_headline_card(self):
        for lang, want, wrong in (("de", "Wirksame Grenze 7,0 kW", "7.0"), ("en", "Effective limit 7.0 kW", "7,0")):
            out = _render(self._card(lang, "## {{ hl[st] }}"), "ready", {"effective_limit_kw": 7.0})
            self.assertIn(want, out, lang)
            self.assertNotIn(wrong, out, lang)

    def test_effective_limit_in_the_settings(self):
        out = _render(self._card("de", "'limit_note'"), "ready", {"effective_limit_kw": 9.66})
        self.assertIn("9,7 kW", out)
        self.assertNotIn("9.7", out)
        self.assertIn("9.7 kW", _render(self._card("en", "'limit_note'"), "ready", {"effective_limit_kw": 9.66}))

    def test_next_risk(self):
        out = _render(self._card("de", "'high_kw'"), "2026-11-27T17:00:00+00:00",
                      {"until": "2026-11-27T19:00:00+00:00", "high_kw": 11.25})
        self.assertIn("11,2 kW", out)

    def test_weather_slopes(self):
        md = dashboard._weather_markdown({"forecast_now": "sensor.f"}, dashboard._t("de"))
        w = {"configured": True, "enabled": True, "active": True, "days": 20, "temperature_now": 3.5, "forecast_hours": 24,
             "heat_kw_per_k": 0.21, "cool_kw_per_k": 0.0, "r2": 0.64}
        out = _render(md, attrs={"weather": w})
        for want in ("0,21 kW/K", "0,00 kW/K", "0,64", "3,5 °C"):
            self.assertIn(want, out)
        out = _render(dashboard._weather_markdown({"forecast_now": "sensor.f"}, dashboard._t("en")), attrs={"weather": w})
        self.assertIn("0.21 kW/K", out)
        self.assertIn("3.5 °C", out)

    def test_charge_plan_shortfall_and_start_power(self):
        plan = self._card("de", "'paused_by_plan'")
        self.assertIn("2,5 kWh", _render(plan, "planned", {"shortfall_kwh": 2.5, "soc": 40, "target_soc": 80}))
        md = dashboard._precaution_markdown(IDS, dashboard._t("de"))
        self.assertIn("Anlauf 2,5 kW", _render(md, attrs={"precaution": [{"name": "WP", "start_kw": 2.5, "locked": False,
                                                                           "observed": False, "suggestion": None}]}))

    def test_no_formatted_number_with_a_point_is_left_in_german(self):
        """Every number the dashboard formats itself goes through the decimal comma in German."""
        text = "".join(c["content"] for c in _markdowns(build_views(IDS, "de", evcc=True, precaution=True)))
        for m in re.finditer(r"'%\.\df' \| format\([^{}]*?\)( \}\}|\) \| replace)", text):
            self.assertTrue(m.group(1).endswith("replace"), m.group(0))


class DaysWordTests(unittest.TestCase):
    def test_one_day_and_more_days(self):
        for lang, one, many in (("de", "1 Tag*", "3 Tage*"), ("en", "1 day*", "3 days*")):
            md = dashboard._weather_card({"forecast_now": "sensor.f"}, dashboard._t(lang))
            self.assertIn(one, _render(md, attrs={"protocol_days": 1, "weather": {}}), lang)
            self.assertIn(many, _render(md, attrs={"protocol_days": 3, "weather": {}}), lang)


class WholeSentenceTests(unittest.TestCase):
    """The device check cut a finding after three lines (the drop sentence of a device with a long name)."""

    ROWS = [gc.unstable_row("Wärmepumpe im Keller", 4, "de"), gc.grid_sensor_row(5, "de")]

    def test_today_shows_the_whole_sentence(self):
        svg, _alt = bilder.geraete_heute(self.ROWS, "de")
        body = _body(svg)
        self.assertNotIn("…", body)
        self.assertIn("selbst.", body)
        self.assertIn("Wechselrichter).", body)

    def test_settings_show_the_whole_sentence(self):
        svg, _alt = bilder.geraete(self.ROWS, "de")
        body = _body(svg)
        self.assertNotIn("…", body)
        self.assertIn("selbst.", body)

    def test_english_too(self):
        rows = [gc.unstable_row("Heat pump in the cellar", 4, "en"), gc.grid_sensor_row(5, "en")]
        for fn in (bilder.geraete_heute, bilder.geraete):
            self.assertNotIn("…", _body(fn(rows, "en")[0]))


class AdvisorTitleTests(unittest.TestCase):
    ADVICE = [{"id": "time_pattern", "level": "suggestion", "title": "Time pattern of your peaks", "value": "12 of 20",
               "unit": "days", "reason": "Most daily peaks fall into the same two hours."}]

    def test_english_title_whole(self):
        svg, _alt = bilder.ratschlaege(self.ADVICE, [], "en")
        body = _body(svg)
        self.assertNotIn("…", body)
        words = re.findall(r">([^<>]*)</text>", body)
        self.assertIn("peaks", " ".join(words))
        self.assertIn("Time pattern", " ".join(words))

    def test_german_title_still_one_line(self):
        advice = [{**self.ADVICE[0], "title": "Zeit-Muster deiner Spitzen", "value": "12 von 20", "unit": "Tage",
                   "reason": "Die meisten Tagesspitzen fallen in dieselben zwei Stunden."}]
        svg, _alt = bilder.ratschlaege(advice, [], "de")
        self.assertIn(">Zeit-Muster deiner Spitzen</text>", svg)


# ------------------------------------------------------------------------------------------------- coordinator, read from the source

def _grid_guard(cfg):
    """`_watch_sources` and `_count_grid_gap` of the coordinator on a stand-in."""
    from engine import Action

    ns = {"CONF_GRID_POWER": "grid_power", "dt_util": SimpleNamespace(now=lambda: T0), "Action": Action}
    watch = _fn("coordinator.py", "_watch_sources", dict(ns))
    count = _fn("coordinator.py", "_count_grid_gap", dict(ns))
    w = SimpleNamespace(cfg=cfg, _on_backup=False, grid_evcc_kw=None, _grid_differ=GridDiffer(), sources_differ=False,
                        grid_drops={}, _grid_seen=False, _grid_gone=False, lines=[], saved=0,
                        t=lambda key, **kw: key, _data=lambda: {})
    w._log = lambda act, shadow, **_: w.lines.append(act.text)
    w._store = SimpleNamespace(async_delay_save=lambda fn, s: setattr(w, "saved", w.saved + 1))
    w._count_grid_gap = lambda ok, now: count(w, ok, now)
    return w, lambda kw, source, now=T0: watch(w, kw, source, now)


class GridSensorCountTests(unittest.TestCase):
    def test_counted_without_evcc(self):
        w, step = _grid_guard({"grid_power": "sensor.netz"})
        for k, kw in enumerate((1.0, None, None, 1.2, None, 1.1, None, 0.9)):
            step(kw, "sensor" if kw is not None else None, T0 + timedelta(seconds=20 * k))
        self.assertEqual(w.grid_drops, {T0.strftime("%Y-%m-%d"): 3})   # one gap of two cycles counts once

    def test_a_gap_at_the_start_is_no_drop(self):
        w, step = _grid_guard({"grid_power": "sensor.netz"})
        step(None, None)
        step(None, None)
        step(2.0, "sensor")
        self.assertEqual(w.grid_drops, {})

    def test_with_evcc_counted_once_as_before(self):
        w, step = _grid_guard({"grid_power": "sensor.netz", "evcc_site_url": "http://evcc"})
        w.grid_evcc_kw = 1.0
        step(1.0, "sensor")
        step(None, "evcc")
        step(None, "evcc")
        step(1.0, "sensor")
        self.assertEqual(sum(w.grid_drops.values()), 1)
        self.assertIn("grid_backup_on", w.lines)
        self.assertIn("grid_backup_off", w.lines)

    def test_without_a_grid_sensor_nothing_is_counted(self):
        w, step = _grid_guard({"evcc_site_url": "http://evcc"})
        step(None, "evcc")
        step(None, None)
        step(None, "evcc")
        self.assertEqual(w.grid_drops, {})


def _rows(cfg, drops=3, ok=None):
    ns = {"gc": gc, "CONF_EVCC_URL": "evcc_site_url", "CONF_EVCC_BACKUP": "evcc_backup"}
    fn = _fn("coordinator.py", "source_rows", ns)
    ok = ok or {}
    w = SimpleNamespace(cfg=cfg, t=SimpleNamespace(lang="de"), grid_drops={T0.strftime("%Y-%m-%d"): drops},
                        src_reach=SimpleNamespace(drops_today=lambda now: {}),
                        _sources=lambda: {"grid": ("Netzbezug-Sensor", "sensor.netz"), "pv": ("PV-Leistung (Plugwhen)", "sensor.pv")},
                        _src_ok=lambda key, eid: ok.get(key, True))
    return fn(w, T0)


class GridRowTests(unittest.TestCase):
    def test_without_evcc_the_general_sentence(self):
        grid = _rows({"grid_power": "sensor.netz"})[0]
        self.assertEqual(grid["status"], "warn")
        self.assertIn("3-mal kurz ausgefallen", grid["found"][0]["text"])
        self.assertNotIn("evcc", grid["found"][0]["text"])

    def test_with_evcc_as_reserve_it_says_evcc_helped(self):
        grid = _rows({"grid_power": "sensor.netz", "evcc_site_url": "http://evcc"})[0]
        self.assertEqual(grid["status"], "warn")
        self.assertEqual(grid["name"], "Netzbezug-Sensor")
        self.assertIn("Wert von evcc", grid["found"][0]["text"])

    def test_evcc_without_reserve_the_general_sentence(self):
        grid = _rows({"grid_power": "sensor.netz", "evcc_site_url": "http://evcc", "evcc_backup": False})[0]
        self.assertNotIn("evcc", grid["found"][0]["text"])

    def test_no_value_now_wins(self):
        grid = _rows({"grid_power": "sensor.netz", "evcc_site_url": "http://evcc"}, ok={"grid": False})[0]
        self.assertIn("liefert gerade keinen Wert", grid["found"][0]["text"])

    def test_few_drops_fine(self):
        self.assertEqual(_rows({"grid_power": "sensor.netz"}, drops=2)[0]["status"], "ok")


def _src_ok(sun):
    ns = {"_BAD": (None, "", "unknown", "unavailable"), "SUN_LOW_DEG": 5.0}
    ok = _fn("coordinator.py", "_src_ok", dict(ns))
    sun_down = _fn("coordinator.py", "_sun_down", dict(ns))
    states = {"sun.sun": sun} if sun is not None else {}
    w = SimpleNamespace(hass=SimpleNamespace(states=SimpleNamespace(get=lambda e: states.get(e))),
                        _state=lambda eid: None, grid_source="sensor", grid_stale=False, _evcc_down=set())
    w._sun_down = lambda: sun_down(w)
    return lambda key, eid: ok(w, key, eid)


class PvAtNightTests(unittest.TestCase):
    def test_no_value_at_night_is_fine(self):
        self.assertTrue(_src_ok(SimpleNamespace(state="below_horizon", attributes={"elevation": -20.0}))("pv", "sensor.pv"))

    def test_low_sun_is_fine_too(self):
        self.assertTrue(_src_ok(SimpleNamespace(state="above_horizon", attributes={"elevation": 2.0}))("pv", "sensor.pv"))

    def test_by_day_no_value_is_a_warning(self):
        self.assertFalse(_src_ok(SimpleNamespace(state="above_horizon", attributes={"elevation": 30.0}))("pv", "sensor.pv"))

    def test_without_the_sun_as_before(self):
        self.assertFalse(_src_ok(None)("pv", "sensor.pv"))

    def test_other_sources_at_night_still_warn(self):
        self.assertFalse(_src_ok(SimpleNamespace(state="below_horizon", attributes={}))("temp", "sensor.aussen"))


def _check_rows(failed, checked_at=None):
    ns = {"KIND_VEHICLE": "vehicle", "D_KIND": "kind", "D_NAME": "name", "D_ART": "art", "gc": gc,
          "dt_util": SimpleNamespace(now=lambda: T0)}
    fn = _fn("coordinator.py", "check_devices", ns)
    w = SimpleNamespace(raw_devices={"p": {"name": "Pumpe", "kind": "switch"}}, share_usage=True, check_consent=lambda: True,
                        t=SimpleNamespace(lang="de"), _check_failed=failed,
                        check=SimpleNamespace(measured=lambda: {}, result={}, checked_at=checked_at),
                        reach=SimpleNamespace(drops_today=lambda now: {}), source_rows=lambda now: [], _finding_text=lambda b: "")
    return fn(w)


class CheckFailedTests(unittest.TestCase):
    def test_pending_before_the_first_try(self):
        self.assertEqual(_check_rows(False)[0]["values"], {"grund": "pending"})

    def test_failed_after_a_failed_try(self):
        self.assertEqual(_check_rows(True)[0]["values"], {"grund": "failed"})

    def test_the_graphic_says_why(self):
        for lang, word, pend in (("de", "nicht erreichbar", "wird geprüft"), ("en", "not reachable", "checking")):
            row = {"name": "Pumpe", "kind": "switch", "status": "none", "found": [], "values": {"grund": "failed"}}
            for fn in (bilder.geraete_heute, bilder.geraete):
                svg, alt = fn([row], lang)
                self.assertIn(word, svg, (lang, fn.__name__))
                self.assertNotIn(pend, svg, (lang, fn.__name__))

    def _send(self, status=200, error=None):
        class Resp:
            async def __aenter__(self):
                if error:
                    raise error
                return self

            async def __aexit__(self, *a):
                return False

            async def json(self, content_type=None):
                return {"ergebnis": []}

        Resp.status = status
        ns = {"asyncio": asyncio, "gc": gc, "DOMAIN": "viertelstunden_waechter", "_LOGGER": logging.getLogger("t"),
              "async_get_clientsession": lambda hass: SimpleNamespace(post=lambda *a, **k: Resp()),
              "async_dispatcher_send": lambda *a: None}
        fn = _fn("coordinator.py", "_check_send", ns)

        async def nop(*a):
            return None
        w = SimpleNamespace(_version=lambda: ("0.16.2", "x"), _check_info=lambda: {}, consent_catalog=lambda: 1, hass=None,
                            check=SimpleNamespace(request=lambda *a, **k: {}, findings=lambda: {}, apply=lambda *a: None,
                                                  to_dict=lambda: {}),
                            _check_store=SimpleNamespace(async_save=nop), _announce_findings=nop, _sync_check_issues=lambda: None,
                            signal="s", _check_busy=True, _check_failed=False)
        asyncio.run(fn(w, T0))
        return w

    def test_send_marks_a_failure_and_a_success(self):
        with self.assertLogs("t", "WARNING"):
            self.assertTrue(self._send(status=503)._check_failed)
        with self.assertLogs("t", "WARNING"):
            self.assertTrue(self._send(error=OSError("weg"))._check_failed)
        self.assertFalse(self._send()._check_failed)


if __name__ == "__main__":
    unittest.main()
