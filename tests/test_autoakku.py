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


if __name__ == "__main__":
    unittest.main()
