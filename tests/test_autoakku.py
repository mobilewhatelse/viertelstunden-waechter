"""Car battery in the device check (user 29.11.2026): measured from the values of Plugwhen, shown only as a trend against the
car's own starting value, no note in the first twelve months, nothing sent."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import sim  # noqa: F401  (puts the integration folder on sys.path)
import autoakku as ak

TZ = timezone(timedelta(hours=1))
T0 = datetime(2026, 11, 20, 18, 0, tzinfo=TZ)


def charge(car: ak.CarBattery, start: datetime, soc0: float, soc1: float, kwh: float, hours: float = 4.0,
           rated: float | None = 0.74, late_min: int = 30) -> datetime:
    """A whole charge as the guard sees it: the state of charge every 15 minutes, Plugwhen's `last` after the end, then the
    cycles until the end value is taken (two hours later). Returns the time after it."""
    t = start - timedelta(hours=1)
    car.observe(t, soc0, None, rated)
    steps = int(hours * 4)
    for k in range(steps + 1):
        t = start + timedelta(minutes=15 * k)
        car.observe(t, soc0 + (soc1 - soc0) * k / steps, None, rated)
    end = t
    last = {"s": start.isoformat(timespec="minutes"), "e": end.isoformat(timespec="minutes"), "kwh": kwh}
    t = end + timedelta(minutes=late_min)
    car.observe(t, soc1, last, rated)
    t = end + timedelta(hours=2, minutes=5)
    car.observe(t, soc1, last, rated)
    return t


class FindTests(unittest.TestCase):
    def test_cars_by_platform_and_unique_id(self):
        entries = [
            ("sensor.mercedes_zu_ladende_energie", "abc_need_charge", "plugwhen"),
            ("sensor.mercedes_sonnenanteil", "abc_sun_share", "plugwhen"),
            ("sensor.zoe_zu_ladende_energie", "zz_need_charge", "plugwhen"),     # no sun share sensor: left out
            ("sensor.other_need_charge", "x_need_charge", "other"),                # another integration
            ("switch.abc_need_charge", "abc2_need_charge", "plugwhen"),           # not a sensor
            ("sensor.nothing", None, "plugwhen"),
            ("sensor.bare", "_need_charge", "plugwhen"),
        ]
        self.assertEqual(ak.find_cars(entries), {"abc": {"need": "sensor.mercedes_zu_ladende_energie",
                                                         "sun": "sensor.mercedes_sonnenanteil"}})
        self.assertEqual(ak.find_cars([]), {})
        self.assertEqual(ak.find_cars(None), {})


class MeasureTests(unittest.TestCase):
    def test_a_big_swing_is_one_measurement(self):
        car = ak.CarBattery()
        charge(car, T0, 37, 84, 25.7)
        self.assertEqual(len(car.hubs), 1)
        self.assertAlmostEqual(car.hubs[0][0], 25.7 / 47 * 100, places=1)
        self.assertEqual(car.hubs[0][1], 47)
        self.assertEqual(car.since, "2026-11-20")

    def test_small_swings_and_small_charges_do_not_count(self):
        car = ak.CarBattery()
        t = charge(car, T0, 60, 95, 18.0)               # 35 points
        t = charge(car, t + timedelta(hours=10), 50, 95, 4.0, rated=None)   # under MIN_KWH
        self.assertEqual(car.hubs, [])
        self.assertEqual(car.pending, [])

    def test_waits_two_hours_for_the_end_value_of_the_cloud(self):
        car = ak.CarBattery()
        start = T0
        car.observe(start - timedelta(minutes=5), 30, None)
        car.observe(start + timedelta(hours=4), 80, None)       # during the charge, then no new value until late
        last = {"s": start.isoformat(), "e": (start + timedelta(hours=4)).isoformat(), "kwh": 33.0}
        car.observe(start + timedelta(hours=4, minutes=10), 80, last)
        self.assertEqual(len(car.pending), 1)
        car.observe(start + timedelta(hours=5), 94, last)        # the cloud gives the end value late
        self.assertEqual(car.hubs, [])
        car.observe(start + timedelta(hours=6, minutes=5), 94, last)
        self.assertEqual(len(car.hubs), 1)
        self.assertEqual(car.hubs[0][1], 64)

    def test_the_same_charge_is_measured_once(self):
        car = ak.CarBattery()
        t = charge(car, T0, 20, 90, 37.0)
        last = {"s": T0.isoformat(timespec="minutes"), "e": (T0 + timedelta(hours=4)).isoformat(timespec="minutes"), "kwh": 37.0}
        for k in range(5):
            car.observe(t + timedelta(hours=k), 90, last)
        self.assertEqual(len(car.hubs), 1)

    def test_without_state_of_charge_before_the_start_nothing(self):
        car = ak.CarBattery()
        start = T0
        last = {"s": start.isoformat(), "e": (start + timedelta(hours=4)).isoformat(), "kwh": 30.0}
        car.observe(start + timedelta(hours=4, minutes=5), 90, last)
        car.observe(start + timedelta(hours=7), 90, last)
        self.assertEqual(car.hubs, [])
        self.assertEqual(car.pending, [])

    def test_a_late_lower_start_value_counts(self):
        car = ak.CarBattery()
        car.observe(T0 - timedelta(hours=8), 70, None)          # before the drive home
        car.observe(T0 + timedelta(minutes=10), 30, None)       # the cloud reports the arrival only after the start
        car.observe(T0 + timedelta(hours=4), 90, None)
        last = {"s": T0.isoformat(), "e": (T0 + timedelta(hours=4)).isoformat(), "kwh": 31.8}
        car.observe(T0 + timedelta(hours=6, minutes=5), 90, last)
        self.assertEqual(car.hubs[0][1], 60)

    def test_implausible_energy_per_point_is_dropped(self):
        car = ak.CarBattery()
        charge(car, T0, 20, 80, 10.0, rated=0.74)          # 0.17 kWh per point: charged elsewhere or a jump
        self.assertEqual(car.hubs, [])
        charge(car, T0 + timedelta(days=1), 20, 80, 10.0, rated=None)   # no rated value from Plugwhen: kept
        self.assertEqual(len(car.hubs), 1)

    def test_garbage_does_not_raise(self):
        car = ak.CarBattery()
        for soc, last in ((None, None), ("unknown", "x"), (float("nan"), {"s": "x", "e": None, "kwh": "a"}), (150, {}),
                          (-3, {"s": T0.isoformat(), "e": "kaputt", "kwh": 3})):
            car.observe(T0, soc, last, "x")
        self.assertEqual(car.soc, [])
        self.assertEqual(car.hubs, [])

    def test_store_round_trip_and_broken_store(self):
        car = ak.CarBattery()
        charge(car, T0, 30, 94, 33.9)
        car.name = "Mercedes"
        again = ak.CarBattery(car.to_dict())
        self.assertEqual(again.to_dict(), car.to_dict())
        broken = ak.CarBattery({"soc": [[1, 2, 3], "x", [None, 4]], "pending": ["x", {"s": "nein"}], "hubs": [[1]], "seen": None,
                                "since": 5, "name": 7})
        self.assertEqual(broken.to_dict(), {"soc": [], "pending": [], "hubs": [], "seen": [], "since": None, "name": None})
        self.assertEqual(ak.CarBatteries({"cars": "x"}).cars, {})
        self.assertEqual(ak.CarBatteries(None).cars, {})


def _hubs(car: ak.CarBattery, values: list[float], first: str = "2026-11-20") -> None:
    car.hubs = [[v, 50, first] for v in values]
    car.since = first


class StatusTests(unittest.TestCase):
    NOW = datetime(2026, 12, 20, 12, 0, tzinfo=TZ)

    def test_learning_until_three(self):
        car = ak.CarBattery()
        self.assertEqual(car.status(self.NOW), {"level": "learning", "hubs": 0, "need": 3, "pct": None, "quiet": True})
        _hubs(car, [54.0, 53.0])
        st = car.status(self.NOW)
        self.assertEqual((st["level"], st["hubs"], st["need"], st["pct"]), ("learning", 2, 3, None))

    def test_three_give_the_starting_value_100_percent(self):
        car = ak.CarBattery()
        _hubs(car, [54.0, 53.0, 55.0])
        st = car.status(self.NOW)
        self.assertEqual((st["level"], st["pct"], st["quiet"]), ("ok", 100, True))

    def test_trend_median_of_the_latest_against_the_median_of_the_first_five(self):
        car = ak.CarBattery()
        _hubs(car, [50, 52, 54, 56, 58] + [45, 99, 46, 47, 10])   # outliers: the median holds
        st = car.status(self.NOW)
        self.assertEqual(st["pct"], round(46 / 54 * 100))
        self.assertEqual(st["level"], "ok")                       # in the first twelve months never a note
        self.assertTrue(st["quiet"])

    def test_a_note_only_after_twelve_months_and_more_than_ten_percent(self):
        car = ak.CarBattery()
        _hubs(car, [50, 50, 50, 50, 50, 46, 46, 46], first="2025-11-01")
        later = datetime(2026, 11, 20, 12, 0, tzinfo=TZ)
        st = car.status(later)
        self.assertEqual((st["level"], st["pct"], st["quiet"]), ("ok", 92, False))   # 92 %: not below 90
        _hubs(car, [50, 50, 50, 50, 50, 44, 44, 44], first="2025-11-01")
        self.assertEqual(car.status(later)["level"], "hint")      # 88 %
        _hubs(car, [50, 50, 50, 50, 50, 44, 44, 44], first="2026-01-10")
        self.assertEqual(car.status(later)["level"], "ok")        # not yet twelve months

    def test_status_has_no_absolute_kwh(self):
        car = ak.CarBattery()
        _hubs(car, [54.0, 53.0, 55.0])
        self.assertEqual(set(car.status(self.NOW)), {"level", "hubs", "need", "pct", "quiet"})


class AllCarsTests(unittest.TestCase):
    def test_observe_and_rows_only_for_cars_plugwhen_has(self):
        cars = ak.CarBatteries()
        self.assertTrue(cars.observe(T0, {"abc": {"name": "Mercedes", "soc": 40, "last": None, "rated_per_pct": 0.74}}))
        self.assertEqual(cars.rows(T0, ["abc"]), [{"car": "abc", "name": "Mercedes", "level": "learning", "hubs": 0, "need": 3,
                                                   "pct": None, "quiet": True}])
        self.assertEqual(cars.rows(T0, []), [])
        self.assertEqual(cars.rows(T0, ["unknown"]), [])
        again = ak.CarBatteries(cars.to_dict())
        self.assertEqual(again.rows(T0, ["abc"]), cars.rows(T0, ["abc"]))


# ---------- the device check cards (dashboard_bilder), the sensor and the dashboard ----------

import json  # noqa: E402

import dashboard_bilder as bilder  # noqa: E402
import ui_bausteine as ui  # noqa: E402
from dashboard import build_views  # noqa: E402
from test_dashboard import SVG, _render, _view  # noqa: E402
from test_du_form import formal_hits  # noqa: E402
from test_farbschema import _fill, _rect_vor, _textfarbe, kontrast  # noqa: E402
from test_geraete_heute import IDS, OK1, WARN, HINT  # noqa: E402
from test_ui_bausteine import check_image  # noqa: E402

CAR_LEARN = {"car": "abc", "name": "Mercedes", "level": "learning", "hubs": 1, "need": 3, "pct": None, "quiet": True}
CAR_OK = {"car": "abc", "name": "Mercedes", "level": "ok", "hubs": 6, "need": 3, "pct": 98, "quiet": True}
CAR_HINT = {"car": "abc", "name": "Mercedes", "level": "hint", "hubs": 30, "need": 3, "pct": 87, "quiet": False}


class GraphicTests(unittest.TestCase):
    def test_the_line_car_battery_with_its_chip(self):
        for car, chip in ((CAR_LEARN, "lernt noch, 1 von 3"), (CAR_OK, "✓ 98 % vom Ausgangswert"),
                          (CAR_HINT, "ⓘ 87 % vom Ausgangswert")):
            for devices in ([], [OK1], [OK1, WARN]):
                for fn in (bilder.geraete_heute, bilder.geraete):
                    svg, alt = fn(devices, "de", [car])
                    check_image(self, svg)
                    self.assertIn(">Autoakku<", svg)
                    self.assertIn(chip, svg)
                    self.assertIn("Schätzung, jahreszeitabhängig.", svg)
                    self.assertIn("Autoakku: " + chip, alt)
                    self.assertNotIn("kWh", svg + alt)              # never absolute kWh as health
                    self.assertNotIn("Mercedes", svg)                # one car: just "Autoakku"
                    self.assertEqual(formal_hits(svg + alt), [])
        svg, alt = bilder.geraete_heute([], "en", [CAR_LEARN])
        self.assertIn("still learning, 1 of 3", svg)
        self.assertIn("Estimate, depends on the season.", svg)
        self.assertIn(">Car battery<", svg)

    def test_learning_says_what_it_counts(self):
        svg, _ = bilder.geraete_heute([], "de", [CAR_LEARN])
        self.assertIn("Zählt Ladungen ab 40 Prozentpunkten", svg)
        self.assertIn("lernt noch, 3 von 3", bilder.geraete_heute([], "de", [{**CAR_LEARN, "hubs": 7}])[0])

    def test_without_plugwhen_the_cards_stay_as_they_were(self):
        for devices in ([], [OK1, WARN, HINT]):
            for fn in (bilder.geraete_heute, bilder.geraete):
                self.assertEqual(fn(devices, "de", []), fn(devices, "de"))
                self.assertEqual(fn(devices, "de", None), fn(devices, "de"))
                self.assertEqual(fn(devices, "de", [{"level": "kaputt"}, "x"]), fn(devices, "de"))
        self.assertEqual(bilder.geraete_heute([], "de", []), (None, None))

    def test_only_the_car_has_no_head_line_about_devices(self):
        svg, _ = bilder.geraete_heute([], "de", [CAR_OK])
        self.assertNotIn("Kein Gerät geprüft", svg)
        self.assertNotIn("Alles gut", svg)

    def test_a_note_of_the_car_counts_in_the_head_line(self):
        svg, alt = bilder.geraete_heute([OK1], "de", [CAR_HINT])
        self.assertIn("ⓘ 1 Hinweis", svg)
        self.assertNotIn("✓ Alles gut", svg)
        self.assertIn("deutlich weniger auf als am Anfang", alt)
        svg, _ = bilder.geraete_heute([OK1], "de", [CAR_OK])
        self.assertIn("✓ Alles gut", svg)
        self.assertIn("1 Gerät geprüft", svg)                     # the car is no device of the guard

    def test_several_cars_get_their_names(self):
        svg, _ = bilder.geraete_heute([], "de", [CAR_OK, {**CAR_LEARN, "car": "z", "name": "Zoe"}])
        self.assertIn("Autoakku Mercedes", svg)
        self.assertIn("Autoakku Zoe", svg)

    def test_saturated_chips_read_in_every_scheme(self):
        for name in ui.FARBSCHEMATA:
            with ui.im_farbschema(name):
                p = ui.FARBSCHEMATA[name]
                if "CHIP_OK" not in p:
                    continue
                for car, chip, key in ((CAR_OK, "✓ 98 % vom Ausgangswert", "CHIP_OK"),
                                       (CAR_HINT, "ⓘ 87 % vom Ausgangswert", "CHIP_INFO"),
                                       (CAR_LEARN, "lernt noch, 1 von 3", None)):
                    svg, _ = bilder.geraete_heute([OK1], "de", [car])
                    rect = _rect_vor(svg, chip)
                    if key:
                        self.assertEqual(_fill(rect), p[key], (name, chip))
                    self.assertGreaterEqual(kontrast(_fill(rect), _textfarbe(svg, chip)), 4.5, (name, chip))


class SensorAndDashboardTests(unittest.TestCase):
    def _sensor(self, state, checked_at, devices, cars):
        from types import SimpleNamespace
        from test_sensor_bilder import fake, se, sensor
        w = fake()
        w.check_devices = lambda: devices
        w.check = SimpleNamespace(checked_at=checked_at)
        w.check_state = lambda: state
        if cars is not None:
            w.car_battery_rows = cars if callable(cars) else (lambda: cars)
        return sensor(se.DeviceCheckSensor, w)

    def test_the_car_battery_belongs_to_the_device_check_only_with_sharing(self):
        # 03.12.2026 (user): the device check only with shared data; without it only the hint, no car battery either
        for state in ("sharing_off", "confirm"):
            a = self._sensor(state, None, [OK1], [CAR_OK]).extra_state_attributes
            self.assertEqual(a["car_battery"], [], state)
            self.assertIsNone(a["today_chart"], state)
        s = self._sensor("ok", "2026-11-29T08:05", [OK1], [CAR_OK])
        a = s.extra_state_attributes
        self.assertEqual(a["car_battery"], [CAR_OK])
        self.assertIn("vom Ausgangswert", a["today_chart"])
        self.assertIn("Wallbox", a["today_chart"])
        self.assertIn("car_battery", s._unrecorded_attributes)

    def test_without_plugwhen_or_when_it_fails_nothing_changes(self):
        for cars in (None, [], lambda: 1 / 0, lambda: "x"):
            a = self._sensor("sharing_off", None, [OK1], cars).extra_state_attributes
            self.assertEqual(a["car_battery"], [])
            self.assertIsNone(a["today_chart"])
        a = self._sensor("ok", "2026-11-29T08:05", [OK1], None).extra_state_attributes
        self.assertIn("Wallbox", a["today_chart"])

    def test_the_today_card_shows_the_car_while_sharing_is_off_or_to_be_confirmed(self):
        md = [c for s in _view(build_views(IDS, "de"), "heute")["sections"] if IDS["device_check"] in json.dumps(s)
              for c in s["cards"] if c.get("type") == "markdown"][0]
        a = {"today_chart": SVG, "today_chart_alt": "Geräte-Check: Autoakku"}
        out = _render(md["content"], "sharing_off", a)
        self.assertIn("data:image", out)
        self.assertIn("nur mit *Anonyme Daten teilen*", out)
        out = _render(md["content"], "confirm", a)
        self.assertIn("data:image", out)
        self.assertIn("/config/repairs", out)
        self.assertNotIn("data:image", _render(md["content"], "sharing_off", {}))
        self.assertEqual(_render(md["content"], "unavailable", a).strip(), "")


class NothingIsSentTests(unittest.TestCase):
    def test_the_check_request_knows_nothing_of_the_car(self):
        import geraete_check as gc
        body = json.dumps(gc.DeviceCheck().request(T0, {}, "0.16.1")).lower()
        self.assertNotIn("auto", body)
        self.assertNotIn("car", body)

    def test_the_module_has_no_network_and_no_home_assistant(self):
        from pathlib import Path
        src = (Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "autoakku.py").read_text(encoding="utf-8")
        code = src.split('"""', 2)[2]
        for word in ("aiohttp", "SERVICE_URL", "requests", "urllib", "import homeassistant", "from homeassistant"):
            self.assertNotIn(word, code, word)


if __name__ == "__main__":
    unittest.main()
