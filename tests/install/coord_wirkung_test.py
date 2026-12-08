"""Coordinator (0.16.2): switch-over hint "observe -> active" and the voluntary effect counts (wirkung.py).

Part A: in the mode *Observe* the cycle counts the quarter hours with the status `would_intervene` (each once) and the largest
overshoot of the forecast over the effective limit; never in *Active* or *Off*. The card (sensor *Switch-over hint*): case 1 with a
device, case 2 without one (a car of the charge plan is no device of the guard), only in *Observe*; the guard never switches to
*Active* itself. Part B: the weekly statistics carry `einrichtung.nutzung` (only the allowed keys) only with *Share anonymous
data* and the consent of 0.15, never without; the feedback keeps the plain overview. Runs in the Home Assistant image, found by
tests/install/run_coordinator_tests.py:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/run_coordinator_tests.py
"""

from __future__ import annotations

import inspect
import sys
import textwrap
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co, wirkung as wi  # noqa: E402

TZ = timezone(timedelta(hours=1))
T0 = datetime(2026, 12, 10, 18, 0, 20, tzinfo=TZ)


def waechter(mode="observe", status="would_intervene", devices=None, interventions=None, forecast=11.3, share=False,
             consent=True, executing=None):
    w = object.__new__(co.Waechter)
    w.hass = SimpleNamespace(config=SimpleNamespace(language="de", country="AT"))
    w.tasks = []
    w.entry = SimpleNamespace(entry_id="w1", title="Wächter", options={"share_check": True} if consent else {},
                              async_create_background_task=lambda hass, coro, name: w.tasks.append(coro))
    w.cfg = {}
    w.mode = mode
    w.status = status
    w.executing = (mode == "active") if executing is None else executing
    w.raw_devices = devices if devices is not None else {"wb": {"kind": "wallbox", "name": "Wallbox"},
                                                         "wp": {"kind": "switch", "name": "Pumpe", "observe_only": True}}
    w.guard = SimpleNamespace(interventions=interventions if interventions is not None else {"wb": {}},
                              values={"forecast_kw": forecast, "limit_kw": 10.0})
    w.effective_limit = lambda now: 10.0
    w.share_usage = share
    w.hint_hidden = False
    w._usage = {"seit": "2026-11-01T00:00:00+01:00"}
    w._usage_busy = False
    w._version = lambda: ("0.16.2", "2026.12.0")
    w.setup_overview = lambda: {"geraete": {"wallbox": 1}, "betriebsart": w.mode}
    w.usage_classes = lambda now: None

    async def send(daten, now):
        w.sent.append(daten)
    w.sent = []
    w._usage_send = send
    return w


def run_tasks(w):
    import asyncio

    while w.tasks:
        asyncio.run(w.tasks.pop(0))


class ObserveCountTests(unittest.TestCase):
    def test_would_intervene_counts_once_per_quarter_hour(self):
        w = waechter()
        for s in (0, 120, 600):
            w._wirkung_step(T0 + timedelta(seconds=s))
        self.assertEqual(w._usage["beobachtet"]["2026-12-10"], {"viertel": 1, "max_ueber_kw": 1.3})
        w._wirkung_step(T0 + timedelta(minutes=15))
        self.assertEqual(w._usage["beobachtet"]["2026-12-10"]["viertel"], 2)

    def test_observing_counts_the_day_only(self):
        w = waechter(status="observing", interventions={})
        w._wirkung_step(T0)
        self.assertEqual(w._usage["beobachtet"]["2026-12-10"], {"viertel": 0, "max_ueber_kw": 0.0})

    def test_not_in_active_or_off(self):
        for mode, status in (("active", "intervening"), ("active", "ready"), ("off", "off")):
            w = waechter(mode=mode, status=status)
            w._wirkung_step(T0)
            self.assertNotIn("beobachtet", w._usage, mode)

    def test_active_counts_real_interventions_only(self):
        w = waechter(mode="active", status="intervening")
        w._wirkung_step(T0)
        w._wirkung_step(T0 + timedelta(minutes=5))
        self.assertEqual(w._usage["wirkung"]["2026-12-10"]["eingriffe"], 1)
        self.assertTrue(w._usage["schon_aktiv"])
        # only a device with *Observe only* holds something: nothing was really done
        w = waechter(mode="active", status="intervening", interventions={"wp": {}})
        w._wirkung_step(T0)
        self.assertNotIn("wirkung", w._usage)
        self.assertTrue(w._usage["schon_aktiv"])
        # mode active but locked or paused (not executing): not counted, not "was active"
        w = waechter(mode="active", status="locked", executing=False)
        w._wirkung_step(T0)
        self.assertNotIn("wirkung", w._usage)
        self.assertNotIn("schon_aktiv", w._usage)

    def test_a_failure_never_stops_the_cycle(self):
        w = waechter()
        w._usage = None   # broken: the step must swallow it
        w._wirkung_step(T0)

    def test_observe_only_device_does_not_count_in_observe(self):
        """Review 4, fund 2: the same rule as in Active - only a device without *Observe only* counts."""
        w = waechter(interventions={"wp": {}})
        w._wirkung_step(T0)
        self.assertEqual(w._usage["beobachtet"]["2026-12-10"], {"viertel": 0, "max_ueber_kw": 0.0})
        w = waechter(interventions={"wp": {}, "wb": {}})
        w._wirkung_step(T0)
        self.assertEqual(w._usage["beobachtet"]["2026-12-10"]["viertel"], 1)

    def test_quarter_over_the_limit(self):
        w = waechter(mode="active", status="ready")
        start = T0.replace(minute=0, second=0)
        w._wirkung_quarter(start, 10.6, 10.0)
        w._wirkung_quarter(start, 10.6, 10.0)
        w._wirkung_quarter(start + timedelta(minutes=15), 9.0, 10.0)
        self.assertEqual(w._usage["wirkung"]["2026-12-10"]["ueber"], 1)
        w = waechter(mode="off", status="off")
        w._wirkung_quarter(start, 12.0, 10.0)
        self.assertNotIn("wirkung", w._usage)


def quarter_waechter(month_kw=None, paid_peak=True, limit=10.0):
    """For _quarter_done with the real effective_limit (review 4, fund 1): no forecast, no wallbox."""
    w = waechter(mode="active", status="ready")
    del w.effective_limit                        # the real method of the class
    w.limit_kw, w.paid_peak = limit, paid_peak
    w.months = {"2026-12": {"kw": month_kw, "ug": month_kw}} if month_kw else {}
    w.forecast_enabled = w.weather_enabled = False
    w._wb_last = None
    w.quarters = []
    w._quarters_store = SimpleNamespace(async_delay_save=lambda *a: None)
    w.month_peak, w.day_peaks, w.last_quarter_kw = {}, {}, None
    return w


class QuarterDoneTests(unittest.TestCase):
    """Review 4, fund 1: over the limit is judged against the effective limit at the START of the quarter hour, before the
    finished quarter hour raised the month peak (with *Use the peak already reached*, on by default, it was never counted)."""

    END = datetime(2026, 12, 10, 18, 15, 5, tzinfo=TZ)   # the quarter hour 18:00-18:15 is done

    def ueber(self, w):
        return w._usage.get("wirkung", {}).get("2026-12-10", {}).get("ueber", 0)

    def test_new_peak_above_the_limit_counts_with_paid_peak(self):
        w = quarter_waechter()
        w._quarter_done(12.4, None, self.END)
        self.assertEqual(self.ueber(w), 1)
        self.assertEqual(w.months["2026-12"]["kw"], 12.4)          # the month peak is still kept as before

    def test_below_a_peak_already_paid_does_not_count(self):
        w = quarter_waechter(month_kw=13.0)
        w._quarter_done(12.4, None, self.END)
        self.assertEqual(self.ueber(w), 0)

    def test_above_the_effective_limit_counts(self):
        w = quarter_waechter(month_kw=11.0)
        w._quarter_done(12.4, None, self.END)
        self.assertEqual(self.ueber(w), 1)

    def test_without_paid_peak_the_set_limit(self):
        w = quarter_waechter(month_kw=13.0, paid_peak=False)
        w._quarter_done(12.4, None, self.END)
        self.assertEqual(self.ueber(w), 1)
        w = quarter_waechter(paid_peak=False)
        w._quarter_done(9.9, None, self.END)
        self.assertEqual(self.ueber(w), 0)

    def test_tick_calls_the_step_after_the_status(self):
        src = textwrap.dedent(inspect.getsource(co.Waechter._tick))
        self.assertLess(src.index("self.status = self._status("), src.index("self._wirkung_step(now)"))


class CardTests(unittest.TestCase):
    def fill(self, w, days=3):
        for d in range(days):
            w._wirkung_step(T0 - timedelta(days=days - 1 - d))

    def test_case_1(self):
        w = waechter()
        self.fill(w, 2)
        self.assertIsNone(w.switch_hint(T0))
        self.fill(w, 3)
        self.assertEqual(w.switch_hint(T0)["fall"], "aktiv_vorschlag")
        self.assertEqual(w.mode, "observe")          # never switched by itself

    def test_case_2_all_devices_observe_only(self):
        """Review 4, fund 2: devices there, all on *Observe only*: case 2 with its own sentence, never 'set Active'."""
        w = waechter(devices={"wp": {"kind": "switch", "name": "Pumpe", "observe_only": True},
                              "auto": {"kind": "vehicle", "name": "Auto"}}, interventions={"wp": {}})
        for d in range(4):
            w._wirkung_step(T0 - timedelta(days=3 - d))
        self.assertEqual(w.switch_hint(T0), {"fall": "kein_geraet", "nur_beobachten": True})

    def test_case_2_with_a_planner(self):
        """Review 4, fund 5: a car planner (Plugwhen) is chosen - the card says to look at the device list first."""
        w = waechter(devices={}, interventions={})
        w.cfg = {co.CONF_PLANNER: "plugwhen_entry"}
        self.assertEqual(w.switch_hint(T0), {"fall": "kein_geraet", "planer": True})

    def test_case_2_a_car_is_no_device(self):
        w = waechter(devices={"auto": {"kind": "vehicle", "name": "Auto"}}, interventions={})
        self.assertEqual(w.switch_hint(T0), {"fall": "kein_geraet"})
        w = waechter(devices={}, interventions={})
        self.assertEqual(w.switch_hint(T0), {"fall": "kein_geraet"})

    def test_not_in_active(self):
        w = waechter()
        self.fill(w, 4)
        w.mode = "active"
        self.assertIsNone(w.switch_hint(T0))
        self.assertIsNone(waechter(mode="active", devices={}).switch_hint(T0))

    def test_shown_is_remembered_hidden_is_not(self):
        w = waechter(devices={}, interventions={}, status="observing")
        w.hint_hidden = True
        w._wirkung_step(T0)
        self.assertNotIn("hinweis_gezeigt", w._usage)
        w.hint_hidden = False
        w._wirkung_step(T0)
        self.assertTrue(w._usage["hinweis_gezeigt"])


class EntityTests(unittest.TestCase):
    def sensor(self, w):
        from custom_components.viertelstunden_waechter import sensor as se

        s = object.__new__(se.SwitchHintSensor)
        s.waechter = w
        return s

    def test_sensor_states_and_attributes(self):
        w = waechter()
        for d in range(4):
            w._wirkung_step(T0 - timedelta(days=3 - d))
        from custom_components.viertelstunden_waechter import sensor as se

        s = self.sensor(w)
        with mock.patch.object(se.dt_util, "now", lambda: T0):
            self.assertEqual(s.native_value, "suggest_active")
            self.assertEqual(s.extra_state_attributes, {"quarters": 4, "max_over_kw": 1.3, "days": 4})
            self.assertEqual(self.sensor(waechter(devices={})).native_value, "no_device")
            self.assertEqual(self.sensor(waechter(devices={})).extra_state_attributes, {})
            w2 = waechter(devices={"wp": {"kind": "switch", "observe_only": True}}, interventions={})
            w2.cfg = {co.CONF_CHARGE_PLAN: ["sensor.plan"]}
            self.assertEqual(self.sensor(w2).native_value, "no_device")
            self.assertEqual(self.sensor(w2).extra_state_attributes, {"all_observe_only": True, "planner": True})
            self.assertEqual(self.sensor(waechter(mode="active")).native_value, "none")
        self.assertEqual(set(s.options), {"none", "suggest_active", "no_device"})

    def test_sensor_never_fails(self):
        w = waechter()
        w._usage = None
        self.assertEqual(self.sensor(w).native_value, "none")

    def test_hide_switch_is_off_by_default_and_a_config_switch(self):
        from homeassistant.const import EntityCategory

        from custom_components.viertelstunden_waechter import switch as sw

        self.assertTrue(issubclass(sw.HintHiddenSwitch, sw.OffByDefaultSwitch))
        self.assertEqual(object.__new__(sw.HintHiddenSwitch).entity_category, EntityCategory.CONFIG)


class ReportTests(unittest.TestCase):
    def test_nothing_sent_without_sharing(self):
        w = waechter(share=False)
        w._wirkung_step(T0)
        w._usage_step(T0)
        run_tasks(w)
        self.assertEqual(w.sent, [])

    def test_classes_in_the_weekly_statistics(self):
        w = waechter(share=True)
        for d in range(5):
            w._wirkung_step(T0 - timedelta(days=4 - d))
        w._usage_step(T0)
        run_tasks(w)
        self.assertEqual(len(w.sent), 1)
        n = w.sent[0]["einrichtung"]["nutzung"]
        self.assertEqual(set(n), wi.ERLAUBT)
        self.assertEqual(n["tage_beobachtet"], "4-14")
        self.assertEqual(n["haette_eingegriffen_7d"], "1-5")
        self.assertEqual(n["schon_aktiv_gewesen"], False)
        self.assertNotIn("nutzung", w.setup_overview())   # the feedback keeps the plain overview

    def test_without_the_consent_of_0_15_no_classes(self):
        w = waechter(share=True, consent=False)
        w._wirkung_step(T0)
        w._usage_step(T0)
        run_tasks(w)
        self.assertEqual(len(w.sent), 1)
        self.assertNotIn("nutzung", w.sent[0]["einrichtung"])

    def test_only_allowed_keys_in_the_report(self):
        """Key whitelist of the whole weekly statistics of 0.16.2: nothing new slips in by accident."""
        w = waechter(share=True)
        w._wirkung_step(T0)
        w._usage_step(T0)
        run_tasks(w)
        d = w.sent[0]
        self.assertLessEqual(set(d), {"schema", "integration", "version", "ha_version", "kennung", "land", "sprache", "einrichtung",
                                      "laeuft_seit", "zusatz"})
        self.assertEqual(set(d["einrichtung"]) - set(w.setup_overview()), {"nutzung"})


if __name__ == "__main__":
    unittest.main()
