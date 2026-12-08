"""Wallbox controlled by services (0.16.2): "Which wallbox?" in the weekly statistics and the bug report of the coordinator.
Only the fixed classes keba/andere, never a service name, only with *Share anonymous data* and the consent of 0.15 (check_consent);
no new consent (catalogue 1, no new note under Repairs). Runs in the Home Assistant image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_wallbox_auswahl_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[2]))

import coord_wallbox_dienst_test as base  # noqa: E402
from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter import rueckmeldung as rm  # noqa: E402

SECRET = "meine_box.strom_fuer_carport_mustermann"


def prep(w, share: bool, consent: bool):
    w = base.full(w)
    w.raw_devices["andere"] = {"id": "andere", "kind": "wallbox_service", "name": "Garage", "priority": 2, "box_model": "andere",
                               "service_current": SECRET, "service_current_field": "ampere", "power_entity": base.POWER}
    w.share_usage = share
    w._usage = {"gefragt": True, **({"check_ok": True, "katalog": 1} if consent else {})}
    w.entry = types.SimpleNamespace(title="Wächter", entry_id="e1", options={},
                                    async_create_background_task=lambda hass, coro, name: asyncio.run(coro))
    w.hass.config.country, w.hass.config.location_name = "AT", "Zuhause"
    w._usage_busy, w.hint_hidden = False, False
    w.setup_overview = lambda: {"geraete": {"wallbox_service": 2}, "herkunft": ["keba"]}
    w._version = lambda: ("0.16.2", "2026.12.0")
    w.sent = []

    async def send(daten, now):
        w.sent.append(json.loads(json.dumps(daten)))
        w._usage_busy = False

    w._usage_send = send
    return w


def report_ready(w):
    w.diag_calls = mock.MagicMock(text=lambda eid: "")
    w.guard.values = {}
    w.mode, w.status, w.limit_kw, w.margin_kw = "active", "ok", 10.0, 0.5
    w.grid_source, w.grid_age, w.grid_stale, w.grid_evcc_kw, w.sources_differ = "sensor", 1.0, False, None, False
    w.wallbox_twice, w.forecast_enabled, w.predictive, w.battery_reserve, w.plan, w.plan_execute = None, False, False, False, None, False
    w.protokoll.days_count.return_value = 1
    w._evcc_down, w._reserve, w._pw_seen = set(), {}, {}
    w._diag_lines = types.SimpleNamespace(lines=[])
    return w


class StatisticsTests(base.Base):
    def test_sent_with_switch_and_consent(self):
        w = prep(base.make(self.clock), share=True, consent=True)
        w._usage_step(self.clock.now)
        self.assertEqual(len(w.sent), 1)
        self.assertEqual(w.sent[0]["einrichtung"]["wallbox_dienst"], {"andere": 1, "keba": 1})
        self.assertNotIn("mustermann", json.dumps(w.sent[0]))
        self.assertNotIn("keba.set_current", json.dumps(w.sent[0]))

    def test_not_without_the_consent_of_0_15(self):
        w = prep(base.make(self.clock), share=True, consent=False)
        w._usage_step(self.clock.now)
        self.assertEqual(len(w.sent), 1, "the statistics go on as before")
        self.assertNotIn("wallbox_dienst", w.sent[0]["einrichtung"])

    def test_nothing_without_the_switch(self):
        w = prep(base.make(self.clock), share=False, consent=True)
        w._usage_step(self.clock.now)
        self.assertEqual(w.sent, [])

    def test_no_new_note_under_repairs_after_the_update(self):
        w = prep(base.make(self.clock), share=True, consent=True)
        self.assertTrue(w.check_consent())
        self.assertEqual(rm.KATALOG, 1)
        self.assertFalse(rm.katalog_fehlt(w.share_usage, w._usage, w.entry.options))
        w._check_asked = False
        with mock.patch("homeassistant.helpers.issue_registry.async_create_issue") as create:
            w._ask_check_consent()
        create.assert_not_called()


class ReportTests(base.Base):
    def report(self, share, consent):
        w = report_ready(prep(base.make(self.clock), share=share, consent=consent))
        reg = mock.MagicMock()
        reg.async_get.return_value = None
        with mock.patch("homeassistant.helpers.entity_registry.async_get", return_value=reg), \
                mock.patch("homeassistant.helpers.device_registry.async_get", return_value=reg):
            return co.Waechter.build_report(w, self.clock.now)

    def test_same_field_as_the_statistics(self):
        b = self.report(True, True)
        self.assertEqual(b["einrichtung"]["wallbox_dienst"], {"andere": 1, "keba": 1})
        text = json.dumps(b, ensure_ascii=False)
        self.assertNotIn("mustermann", text, "never a service name")
        self.assertNotIn("strom_fuer", text)

    def test_not_without_consent(self):
        self.assertNotIn("wallbox_dienst", self.report(True, False)["einrichtung"])
        self.assertNotIn("wallbox_dienst", self.report(False, True)["einrichtung"])


if __name__ == "__main__":
    unittest.main()
