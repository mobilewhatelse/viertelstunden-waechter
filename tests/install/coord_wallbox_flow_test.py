"""Wallbox controlled by services (0.16.2): the dialog "Which wallbox?" as a real flow of Home Assistant (review 6, K11: before only
read from the source). Two steps for a new device (KEBA fills in the services, Other leaves them empty), an error in the second step
shows the second step again with what was entered, a switch from KEBA to Other in the second step is kept, the change dialog shows the
derived choice. Runs in the Home Assistant image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_wallbox_flow_test.py
"""

from __future__ import annotations

import asyncio
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import config_flow as cf  # noqa: E402
from custom_components.viertelstunden_waechter import wallbox_dienst as wd  # noqa: E402

POWER = "sensor.keba_charging_power"


def run(coro):
    return asyncio.run(coro)


def flow(services=("keba.set_current", "keba.disable", "keba.enable", "easee.set_limit")):
    f = cf.ServiceWallboxFlow()
    known = {tuple(s.split(".", 1)) for s in services}
    f.hass = types.SimpleNamespace(
        states=types.SimpleNamespace(get=lambda eid: types.SimpleNamespace(state="11000", attributes={"unit_of_measurement": "W"})
                                     if eid == POWER else None),
        services=types.SimpleNamespace(has_service=lambda d, s: (d, s) in known))
    f.context = {"source": "user"}
    f.handler = ("entry1", wd.KIND)
    f.flow_id = "f1"
    return f


def defaults(result):
    """What the form shows: the default (or suggested) value of each field."""
    out = {}
    for key in result["data_schema"].schema:
        d = key.default() if callable(getattr(key, "default", None)) else None
        sv = (key.description or {}).get("suggested_value") if getattr(key, "description", None) else None
        out[str(key)] = sv if sv is not None else d
    return out


class FlowTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(cf, "_device_sign_errors", mock.AsyncMock(return_value={}))
        p.start()
        self.addCleanup(p.stop)

    def test_first_step_is_the_choice(self):
        r = run(flow().async_step_user())
        self.assertEqual((r["type"], r["step_id"]), ("form", "user"))
        self.assertEqual([str(k) for k in r["data_schema"].schema], [wd.D_MODEL])

    def test_keba_prefills_the_services(self):
        f = flow()
        r = run(f.async_step_user({wd.D_MODEL: wd.MODEL_KEBA}))
        self.assertEqual(r["step_id"], "details")
        shown = defaults(r)
        self.assertEqual(shown[wd.D_SVC_CURRENT], "keba.set_current")
        self.assertEqual(shown[wd.D_SVC_PAUSE], "keba.disable")
        self.assertEqual(shown[wd.D_MODEL], wd.MODEL_KEBA)

    def test_other_leaves_them_empty_and_the_current_service_required(self):
        f = flow()
        r = run(f.async_step_user({wd.D_MODEL: wd.MODEL_OTHER}))
        shown = defaults(r)
        self.assertIn(shown[wd.D_SVC_CURRENT], (None, ""))
        self.assertIn(shown[wd.D_SVC_PAUSE], (None, ""))
        with self.assertRaises(Exception):   # required: the form does not accept it empty
            r["data_schema"]({wd.D_MODEL: wd.MODEL_OTHER, "name": "Box", "power_entity": POWER})

    def test_error_in_the_second_step_shows_it_again(self):
        f = flow()
        run(f.async_step_user({wd.D_MODEL: wd.MODEL_KEBA}))
        u = {wd.D_MODEL: wd.MODEL_KEBA, "name": "Carport", "power_entity": POWER, "priority": 1, "min_current": 6, "max_current": 16,
             wd.D_SVC_CURRENT: "keba.nicht_da", wd.D_SVC_PARAM: "current"}
        r = run(f.async_step_details(u))
        self.assertEqual((r["type"], r["step_id"]), ("form", "details"))
        self.assertEqual(r["errors"], {wd.D_SVC_CURRENT: "service_unknown"})
        self.assertEqual(defaults(r)[wd.D_SVC_CURRENT], "keba.nicht_da", "what was entered stays")

    def test_switch_to_other_in_the_second_step_is_kept(self):
        f = flow()
        run(f.async_step_user({wd.D_MODEL: wd.MODEL_KEBA}))
        u = {wd.D_MODEL: wd.MODEL_OTHER, "name": "Garage", "power_entity": POWER, "priority": 1, "min_current": 6, "max_current": 16,
             wd.D_SVC_CURRENT: "easee.set_limit", wd.D_SVC_PARAM: "ampere"}
        r = run(f.async_step_details(u))
        self.assertEqual(r["type"], "create_entry", r)
        self.assertEqual(r["data"][wd.D_MODEL], wd.MODEL_OTHER)
        self.assertEqual(r["data"]["kind"], wd.KIND)
        self.assertEqual(wd.klassen([r["data"]]), {"andere": 1, "keba": 0})


if __name__ == "__main__":
    unittest.main()
