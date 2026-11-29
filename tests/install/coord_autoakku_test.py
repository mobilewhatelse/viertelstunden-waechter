"""Car battery in the device check (autoakku.py) in the coordinator: the Plugwhen cars are found in the entity registry (platform
`plugwhen`), their state of charge and last charge are only read; without Plugwhen nothing happens and nothing fails; the charge
plan switches and the devices of the guard stay untouched. Needs Home Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_autoakku_test.py
"""

from __future__ import annotations

import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.append(str(Path(__file__).resolve().parents[2]))

from homeassistant.helpers import device_registry as dr, entity_registry as er  # noqa: E402

from custom_components.viertelstunden_waechter import autoakku as ak  # noqa: E402
from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402

T0 = datetime(2026, 11, 29, 18, 0, tzinfo=timezone(timedelta(hours=1)))
NEED, SUN = "sensor.mercedes_zu_ladende_energie", "sensor.mercedes_sonnenanteil"


class Entry:
    def __init__(self, entity_id, unique_id, platform, device_id=None, disabled_by=None):
        self.entity_id, self.unique_id, self.platform, self.device_id, self.disabled_by = (entity_id, unique_id, platform,
                                                                                           device_id, disabled_by)


class Registry:
    def __init__(self, entries):
        self.entities = {e.entity_id: e for e in entries}

    def async_get(self, eid):
        return self.entities.get(eid)


class Devices:
    def async_get(self, device_id):
        return types.SimpleNamespace(name="Mercedes EQE", name_by_user=None) if device_id == "dev1" else None


def make(installed=True, entries=None):
    w = object.__new__(co.Waechter)
    w.cars = ak.CarBatteries()
    w._car_ids, w._car_names, w._car_scanned = {}, {}, None
    w.saves = []
    w._cars_store = types.SimpleNamespace(async_delay_save=lambda fn, delay: w.saves.append(fn()))
    w.states = {}
    w.hass = types.SimpleNamespace(
        states=types.SimpleNamespace(get=lambda eid: w.states.get(eid)),
        config_entries=types.SimpleNamespace(async_entries=lambda domain: [types.SimpleNamespace(state=types.SimpleNamespace(
            value="loaded"))] if installed and domain == "plugwhen" else []))
    w.registry = Registry(entries if entries is not None else [
        Entry(NEED, "sub1_need_charge", "plugwhen", "dev1"), Entry(SUN, "sub1_sun_share", "plugwhen", "dev1"),
        Entry("sensor.other", "sub1_need_charge", "other"), Entry("switch.guard_plan", "x_charge_plan_execute", "viertelstunden_waechter")])
    return w


def st(**attrs):
    return types.SimpleNamespace(state="1", attributes=attrs)


class CoordinatorCarTests(unittest.TestCase):
    def _patch(self, w):
        return mock.patch.multiple(er, async_get=lambda hass: w.registry), mock.patch.multiple(dr, async_get=lambda hass: Devices())

    def test_finds_the_car_and_measures_a_charge(self):
        w = make()
        p1, p2 = self._patch(w)
        with p1, p2:
            w.states = {NEED: st(soc=30.0, energy_per_pct_rated_kwh=0.74), SUN: st(last=None)}
            w._car_step(T0 - timedelta(hours=1))
            self.assertEqual(w._car_ids, {"sub1": {"need": NEED, "sun": SUN}})
            for k in range(1, 17):
                w.states[NEED] = st(soc=30.0 + 4 * k, energy_per_pct_rated_kwh=0.74)
                w._car_step(T0 + timedelta(minutes=15 * k))
            last = {"s": T0.isoformat(), "e": (T0 + timedelta(hours=4)).isoformat(), "kwh": 33.9}
            w.states[SUN] = st(last=last)
            w._car_step(T0 + timedelta(hours=6, minutes=5))
        car = w.cars.cars["sub1"]
        self.assertEqual(car.name, "Mercedes EQE")
        self.assertEqual(len(car.hubs), 1)
        self.assertEqual(car.hubs[0][1], 64)
        self.assertTrue(w.saves)
        with mock.patch.object(co.dt_util, "now", lambda: T0 + timedelta(hours=7)):
            rows = w.car_battery_rows()
        self.assertEqual([(r["name"], r["level"], r["hubs"], r["need"]) for r in rows], [("Mercedes EQE", "learning", 1, 3)])

    def test_without_plugwhen_nothing_and_no_error(self):
        w = make(installed=False)
        p1, p2 = self._patch(w)
        with p1, p2:
            w._car_step(T0)
        self.assertEqual(w._car_ids, {})
        self.assertEqual(w.cars.cars, {})
        self.assertEqual(w.saves, [])
        self.assertEqual(w.car_battery_rows(), [])

    def test_plugwhen_without_the_sensors_or_disabled_ones(self):
        w = make(entries=[Entry(NEED, "sub1_need_charge", "plugwhen", "dev1"),
                          Entry(SUN, "sub1_sun_share", "plugwhen", "dev1", disabled_by="user")])
        p1, p2 = self._patch(w)
        with p1, p2:
            w._car_step(T0)
        self.assertEqual(w._car_ids, {})

    def test_the_registry_is_read_only_every_ten_minutes(self):
        w = make()
        calls = []
        p1 = mock.patch.multiple(er, async_get=lambda hass: calls.append(1) or w.registry)
        p2 = mock.patch.multiple(dr, async_get=lambda hass: Devices())
        with p1, p2:
            for m in range(0, 25, 1):
                w._plugwhen_cars(T0 + timedelta(minutes=m))
        self.assertEqual(len(calls), 3)

    def test_only_reads_never_writes(self):
        w = make()
        w.hass.services = mock.MagicMock()
        p1, p2 = self._patch(w)
        with p1, p2:
            w.states = {NEED: st(soc=50.0), SUN: st(last=None)}
            w._car_step(T0)
        w.hass.services.async_call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
