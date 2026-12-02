"""Tests for the measuring part of the device check (the judgement is made by the check service and tested there)."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
from geraete_check import ART_HEAT_PUMP, ART_PUMP, ART_WATER_HEATER, DeviceCheck, Sample, grid_sensor_row, source_row, text, unstable_row

TZ = timezone(timedelta(hours=1))
T0 = datetime(2027, 1, 4, 8, 0, tzinfo=TZ)
STEP = timedelta(seconds=20)


def charge(c: DeviceCheck, start: datetime, minutes: int, power_w: float, amps: float = 16, phases: int = 3,
           soc: float | None = 50, temp: float | None = 5.0, intervened: bool = False, max_a: float = 16) -> datetime:
    t = start
    for _ in range(int(minutes * 3)):
        c.step(t, {"wb": Sample("wallbox", power_w=power_w, current_a=amps, phases=phases, soc=soc, max_current=max_a,
                                intervened=intervened)}, temp)
        t += STEP
    for _ in range(60):
        c.step(t, {"wb": Sample("wallbox", power_w=0.0, current_a=amps, phases=phases, soc=soc, max_current=max_a)}, temp)
        t += STEP
    return t


def sessions(c: DeviceCheck) -> list:
    return c.dev["wb"]["wb"]["sessions"]


class WallboxTests(unittest.TestCase):
    def test_share_of_the_setting(self):
        c = DeviceCheck()
        charge(c, T0, 40, 7300)
        s = sessions(c)
        self.assertEqual(len(s), 1)
        self.assertAlmostEqual(s[0][1], 7300 / 11040, places=2)
        self.assertAlmostEqual(s[0][2], 7.3, places=1)   # at the highest setting: full power

    def test_throttled_setting_measured_against_setting(self):
        c = DeviceCheck()
        charge(c, T0, 40, 6 * 3 * 230 * 0.97, amps=6)
        s = sessions(c)
        self.assertAlmostEqual(s[0][1], 0.97, places=2)
        self.assertIsNone(s[0][2])                        # not the highest setting

    def test_not_measured_full_car_cold_intervention_short(self):
        c = DeviceCheck()
        t = charge(c, T0, 40, 4000, soc=92)
        t = charge(c, t, 40, 4000, temp=-5)
        t = charge(c, t, 40, 4000, intervened=True)
        charge(c, t, 8, 4000)
        self.assertEqual(sessions(c), [])

    def test_full_power_is_the_mean_of_the_last_three_like_the_service(self):
        """Field 30.11.2026: two weak and three full charges gave 7.36 kW here (mean of up to 10) and 10.61 kW at the
        service (mean of the last 3). Both now show the mean of the last 3 charges at full current."""
        c = DeviceCheck()
        t = T0
        for w in (2500, 2500, 10600, 10600, 10600):
            t = charge(c, t, 40, w) + timedelta(hours=2)
        full = [r[2] for r in sessions(c)]
        self.assertEqual(len(full), 5)
        self.assertAlmostEqual(c.measured()["wb"]["full_kw"], round(sum(full[-3:]) / 3, 2))
        self.assertAlmostEqual(c.measured()["wb"]["full_kw"], 10.6, places=1)

    def test_request_days_ago_without_date(self):
        c = DeviceCheck()
        charge(c, T0, 40, 7300)
        charge(c, T0 + timedelta(days=2), 40, 7300)
        r = c.request(T0 + timedelta(days=3), {}, "0.15.0")
        self.assertEqual([x[0] for x in r["geraete"][0]["ladungen"]], [3, 1])
        self.assertNotIn("2027", json.dumps(r))


def swing(c: DeviceCheck, t: datetime, soc_from: float, soc_to: float, kwh: float, minutes: int = 120) -> datetime:
    n = minutes * 3
    p = kwh / (minutes / 60) * 1000
    for i in range(n + 1):
        soc = soc_from + (soc_to - soc_from) * i / n
        c.step(t, {"bat": Sample("battery", soc=soc, battery_w=p if soc_to > soc_from else -p)}, 5.0)
        t += STEP
    return t


class BatteryTests(unittest.TestCase):
    def run_swings(self, n: int, cap: float = 1.5) -> DeviceCheck:
        c, t, soc, up = DeviceCheck(), T0, 10.0, True
        for _ in range(n):
            to = 90.0 if up else 10.0
            t = swing(c, t, soc, to, cap * 0.8)
            soc, up = to, not up
        swing(c, t, soc, 50.0 if soc > 50 else 40.0, 0.1, minutes=20)
        return c

    def test_capacity_per_swing(self):
        c = self.run_swings(4)
        b = c.dev["bat"]["bat"]
        self.assertEqual(len(b["base"]), 4)
        for cap, direction, span in b["base"]:
            self.assertAlmostEqual(cap, 1.5, places=1)
            self.assertIn(direction, (1, -1))
            self.assertGreaterEqual(span, 75)

    def test_base_kept_for_good(self):
        c = self.run_swings(60)
        b = c.dev["bat"]["bat"]
        self.assertEqual(len(b["base"]), 10)
        self.assertEqual(len(b["swings"]), 40)            # the newest only
        r = c.request(T0, {}, "x")["geraete"][0]
        self.assertEqual(len(r["grund"]), 10)

    def test_small_swings_ignored(self):
        c, t = DeviceCheck(), T0
        for i in range(10):
            t = swing(c, t, 40, 70, 0.3) if i % 2 == 0 else swing(c, t, 70, 40, 0.3)
        self.assertEqual(c.dev["bat"]["bat"]["base"], [])


def runs(c: DeviceCheck, t: datetime, n: int, power: float, minutes: int = 30) -> datetime:
    for _ in range(n):
        for _ in range(minutes * 3):
            c.step(t, {"pool": Sample("switch", power_w=power, is_on=True)}, 10.0)
            t += STEP
        for _ in range(30):
            c.step(t, {"pool": Sample("switch", power_w=0.0, is_on=False)}, 10.0)
            t += STEP
    return t


class SwitchTests(unittest.TestCase):
    def test_runs_and_quiet_time(self):
        c = DeviceCheck()
        t = runs(c, T0, 22, 635)
        self.assertEqual(c.dev["pool"]["sw"]["runs"], [635.0] * 22)
        for _ in range(int(2.1 * 3600 / 20)):
            c.step(t, {"pool": Sample("switch", power_w=2.0, is_on=True)}, 10.0)
            t += STEP
        g = c.request(t, {}, "x")["geraete"][0]
        self.assertGreaterEqual(g["an_ohne_strom_min"], 125)
        self.assertGreaterEqual(g["zog_wenn_an"], 0.99)   # from before the quiet spell
        runs(c, t, 1, 640)
        self.assertEqual(c.request(t, {}, "x")["geraete"][0]["an_ohne_strom_min"], 0)

    def test_switched_off_by_guard_is_not_quiet(self):
        c = DeviceCheck()
        t = runs(c, T0, 22, 635)
        for _ in range(400):
            c.step(t, {"pool": Sample("switch", power_w=0.0, is_on=True, intervened=True)}, 10.0)
            t += STEP
        self.assertEqual(c.request(t, {}, "x")["geraete"][0]["an_ohne_strom_min"], 0)


def days(c: DeviceCheck, start: datetime, values: list[tuple[float, float]], dev: str = "boiler") -> datetime:
    t = start
    for kwh, temp in values:
        p = kwh / 24 * 1000
        for _ in range(24 * 180):
            c.step(t, {dev: Sample("switch", art=ART_WATER_HEATER, power_w=p, is_on=True)}, temp)
            t += STEP
    c.step(t, {dev: Sample("switch", art=ART_WATER_HEATER, power_w=0.0, is_on=True)}, 0.0)
    return t


def days_fast(c: DeviceCheck, start: datetime, values: list[tuple[float, float]], dev: str, art: str) -> datetime:
    """Whole days with constant power, one step every 2 minutes (the longest step that is still integrated)."""
    t, step = start, timedelta(minutes=2)
    for kwh, temp in values:
        for _ in range(720):
            c.step(t, {dev: Sample("switch", art=art, power_w=kwh / 24 * 1000, is_on=True)}, temp)
            t += step
    c.step(t, {dev: Sample("switch", art=art, power_w=0.0, is_on=True)}, 0.0)
    return t


class ComparableValuesTests(unittest.TestCase):
    """Values that do not depend on the size of the house, for the comparison with the same devices of others."""

    def test_battery_percent_of_base_and_age(self):
        c, t, soc, up = DeviceCheck(), T0, 10.0, True
        for _ in range(14):
            to = 90.0 if up else 10.0
            t = swing(c, t, soc, to, 1.5 * 0.8)
            soc, up = to, not up
        c.step(t + timedelta(days=1), {"bat": Sample("battery", soc=soc, battery_w=0.0)}, 5.0)
        rows = [d for d in c.new_days if "kapazitaet_pct" in d]
        self.assertTrue(rows)
        self.assertAlmostEqual(rows[-1]["kapazitaet_pct"], 100.0, delta=3)
        self.assertEqual(c.request(T0 + timedelta(days=3), {}, "x")["geraete"][0]["alter_halbjahre"], 0)
        self.assertEqual(c.request(T0 + timedelta(days=400), {}, "x")["geraete"][0]["alter_halbjahre"], 2)

    def test_heat_pump_against_own_curve_and_shape(self):
        c = DeviceCheck()
        temps = [0, 3, 6, 9, 12, 2, 5, 8, 11, 1, 4, 7, 10, 0, 6, 12, 3, 9, 2, 8, 5, 11, 4]
        values = [(30 - 1.5 * x, float(x)) for x in temps] + [(1.3 * (30 - 1.5 * 5), 5.0)]
        days_fast(c, datetime(2027, 1, 1, tzinfo=TZ), values, "wp", ART_HEAT_PUMP)
        last = [d for d in c.new_days if d["dev"] == "wp"][-1]
        self.assertAlmostEqual(last["rel_kurve"], 1.3, delta=0.03)
        g = c.request(datetime(2027, 2, 1, tzinfo=TZ), {}, "x")["geraete"][0]
        self.assertAlmostEqual(g["form_kalt_mild"], 2.0, delta=0.1)   # 30 kWh at 0 deg C against 15 kWh at 10 deg C

    def test_heat_pump_too_few_days_no_value(self):
        c = DeviceCheck()
        days_fast(c, datetime(2027, 1, 1, tzinfo=TZ), [(20.0, float(x)) for x in range(10)], "wp", ART_HEAT_PUMP)
        self.assertFalse(any("rel_kurve" in d for d in c.new_days))
        self.assertNotIn("form_kalt_mild", c.request(datetime(2027, 2, 1, tzinfo=TZ), {}, "x")["geraete"][0])

    def test_water_heater_against_own_mean(self):
        c = DeviceCheck()
        days_fast(c, datetime(2027, 1, 1, tzinfo=TZ), [(3.0, 5.0)] * 15 + [(6.0, 5.0)], "boiler", ART_WATER_HEATER)
        last = [d for d in c.new_days if d["dev"] == "boiler"][-1]
        self.assertAlmostEqual(last["rel_kurve"], 2.0, delta=0.05)


class DayAndPrivacyTests(unittest.TestCase):
    def test_day_rows(self):
        c = DeviceCheck()
        days(c, datetime(2027, 1, 1, tzinfo=TZ), [(3.0, 5.0), (4.0, 2.0)])
        g = c.request(datetime(2027, 1, 3, 1, tzinfo=TZ), {}, "x")["geraete"][0]
        self.assertEqual(len(g["tage"]), 2)
        self.assertAlmostEqual(g["tage"][0][0], 3.0, places=1)
        self.assertAlmostEqual(g["tage"][1][1], 2.0, places=1)

    def test_request_is_anonymous_and_new_days_go_once(self):
        c = DeviceCheck()
        days(c, datetime(2027, 1, 1, tzinfo=TZ), [(3.0, 5.0)] * 2, dev="mein-boiler-keller")
        now = datetime(2027, 1, 3, 1, tzinfo=TZ)
        r = c.request(now, {"mein-boiler-keller": {"hersteller": "X", "modell": "Y"}}, "0.15.0")
        raw = json.dumps(r)
        self.assertNotIn("2027", raw)
        self.assertNotIn("keller", raw)
        self.assertEqual([t["nr"] for t in r["neue_tage"]], [0, 0])
        self.assertEqual(r["geraete"][0]["hersteller"], "X")
        c.apply(now, {"geraete": [{"nr": 0, "status": "learning", "befunde": [], "lernt": [2, 20]}]})
        self.assertEqual(c.request(now, {}, "x")["neue_tage"], [])

    def test_a_day_closed_while_the_request_waits_is_kept(self):
        c = DeviceCheck()
        days(c, datetime(2027, 1, 1, tzinfo=TZ), [(3.0, 5.0)] * 2)
        now = datetime(2027, 1, 3, 1, tzinfo=TZ)
        self.assertEqual(len(c.request(now, {}, "x")["neue_tage"]), 2)
        c.new_days.append({"dev": "d", "kwh": 1.0, "max_kw": 1.0, "laufzeit_h": 1.0, "temp_c": 3.0})   # closed meanwhile
        c.apply(now, {"geraete": []})
        self.assertEqual(len(c.new_days), 1)


class AnswerTests(unittest.TestCase):
    def setUp(self):
        self.c = DeviceCheck()
        charge(self.c, T0, 40, 7300)
        runs(self.c, T0 + timedelta(hours=3), 2, 600)
        self.c.request(T0 + timedelta(days=1), {}, "x")   # numbers: 0 = wb, 1 = pool

    def test_apply_maps_numbers_back(self):
        self.c.apply(T0, {"geraete": [
            {"nr": 0, "status": "warn", "befunde": [{"level": "warn", "key": "wb_phase", "werte": {"anteil_pct": 66, "band": "2/3", "ladungen": 3}}]},
            {"nr": 1, "status": "learning", "befunde": [], "lernt": [2, 20]}]})
        self.assertEqual(set(self.c.findings()), {"wb:wb_phase"})
        self.assertEqual(self.c.state(), "warn")
        self.assertEqual(self.c.result["pool"]["lernt"], [2, 20])

    def test_bad_answer_is_ignored(self):
        self.c.apply(T0, {"geraete": [{"nr": 7, "status": "warn"}, {"nr": "x"}, {"nr": 0, "status": "kaputt",
                                       "befunde": [{"level": "boese", "key": "x"}, "nein"]}]})
        self.assertEqual(self.c.findings(), {})
        self.assertEqual(self.c.result["wb"]["status"], "none")

    def test_states(self):
        self.assertEqual(self.c.state(), "none")
        self.c.apply(T0, {"geraete": [{"nr": 0, "status": "learning"}, {"nr": 1, "status": "learning"}]})
        self.assertEqual(self.c.state(), "learning")
        self.c.apply(T0, {"geraete": [{"nr": 0, "status": "ok"}, {"nr": 1, "status": "hint", "befunde": [{"level": "hint", "key": "sw_more"}]}]})
        self.assertEqual(self.c.state(), "hint")
        self.c.clear()
        self.assertEqual(self.c.state(), "none")

    def test_round_trip(self):
        self.c.apply(T0, {"geraete": [{"nr": 0, "status": "warn", "befunde": [{"level": "warn", "key": "wb_low", "werte": {}}]}]})
        c2 = DeviceCheck.from_dict(json.loads(json.dumps(self.c.to_dict())))
        self.assertEqual(set(c2.findings()), {"wb:wb_low"})
        self.assertEqual(c2.measured()["wb"]["charges"], 1)

    def test_forget_removed_device(self):
        self.c.forget({"wb"})
        self.assertEqual(set(self.c.dev), {"wb"})


FIXTURE_0150 = Path(__file__).resolve().parent / "fixtures" / "geraete_anfrage_0.15.0.json"
PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"


def contract_request(c: DeviceCheck, count: bool = False) -> dict:
    """The measured values of the contract test of the service (energie-cloud tests/vertraege/erzeugen.py, version 0.15.0)."""
    tz = timezone(timedelta(hours=1))
    t0 = datetime(2026, 11, 2, 8, 0, tzinfo=tz)

    def charge_(start, minutes, power_w):
        t = start
        for _ in range(int(minutes * 3)):
            c.step(t, {"wb": Sample("wallbox", power_w=power_w, current_a=16, phases=3, soc=50, max_current=16)}, 5.0)
            t += STEP
        for _ in range(60):
            c.step(t, {"wb": Sample("wallbox", power_w=0.0, current_a=16, phases=3, soc=50, max_current=16)}, 5.0)
            t += STEP
        return t

    t = charge_(t0, 40, 10700)
    for d in range(1, 4):
        t = charge_(t0 + timedelta(days=d), 40, 7300)
    soc, up = 10.0, True
    for _ in range(3):
        to = 90.0 if up else 10.0
        for i in range(361):
            c.step(t, {"bat": Sample("battery", soc=soc + (to - soc) * i / 360, battery_w=4000 if up else -4000)}, 5.0)
            t += STEP
        soc, up = to, not up
    for _ in range(22):
        for _ in range(90):
            c.step(t, {"pool": Sample("switch", art=ART_PUMP, power_w=800.0, is_on=True)}, 10.0)
            t += STEP
        for _ in range(30):
            c.step(t, {"pool": Sample("switch", art=ART_PUMP, power_w=0.0, is_on=False)}, 10.0)
            t += STEP
    info = {"wb": {"hersteller": "go-e", "modell": "Gemini"},
            "bat": {"hersteller": "Huawei", "modell": "LUNA2000", "nennkapazitaet_kwh": 10.0}}
    return c.request(t, info, "0.15.0", count=count)


def answered(c: DeviceCheck, r: dict) -> None:
    """The service answers the request."""
    c.apply(T0, {"geraete": [{"nr": g["nr"], "status": "learning"} for g in r["geraete"]]})


def new_nrs(r: dict) -> list:
    return [g["nr"] for g in r["geraete"] if g.get("neu") is True]


class DeviceCounterTests(unittest.TestCase):
    """Device counter K4: `neu: true` once per device and installation, in the first check after the consent to the catalogue."""

    def setUp(self):
        self.c = DeviceCheck()
        charge(self.c, T0, 40, 7300)
        runs(self.c, T0 + timedelta(hours=3), 2, 600)   # devices wb (nr 0) and pool (nr 1)
        self.now = T0 + timedelta(days=1)
        self.info = {"wb": {"hersteller": "go-e", "modell": "Gemini"}}

    def ask(self, info=None, count=True, now=None):
        return self.c.request(now or self.now, self.info if info is None else info, "x", count=count)

    def test_first_request_new_second_not(self):
        r = self.ask()
        self.assertEqual(new_nrs(r), [0, 1])
        answered(self.c, r)
        r2 = self.ask()
        self.assertTrue(all("neu" not in g for g in r2["geraete"]))

    def test_failed_request_sends_new_again(self):
        self.assertEqual(new_nrs(self.ask()), [0, 1])   # no answer: apply is not called
        self.assertEqual(self.c.counted, {})
        r = self.ask()
        self.assertEqual(new_nrs(r), [0, 1])
        answered(self.c, r)
        self.assertEqual(new_nrs(self.ask()), [])

    def test_bad_answer_does_not_mark(self):
        self.ask()
        with self.assertRaises(AttributeError):
            self.c.apply(self.now, "kaputt")   # in the coordinator caught; the next try sends `neu` again
        self.assertEqual(self.c.counted, {})

    def test_no_new_without_consent_to_catalogue(self):
        r = self.ask(count=False)
        self.assertEqual(new_nrs(r), [])
        answered(self.c, r)
        self.assertEqual(self.c.counted, {})   # not counted: the first check with consent sends it
        self.assertEqual(new_nrs(self.ask()), [0, 1])

    def test_device_added_later(self):
        answered(self.c, self.ask())
        self.c.step(self.now, {"akku": Sample("battery", soc=50, battery_w=0)}, 5.0)
        r = self.ask()
        self.assertEqual(new_nrs(r), [2])
        answered(self.c, r)
        self.assertEqual(new_nrs(self.ask()), [])

    def test_deleted_and_entered_again_is_new(self):
        answered(self.c, self.ask())
        self.c.forget({"pool"})                     # wallbox deleted
        self.assertEqual(set(self.c.counted), {"pool"})
        charge(self.c, T0 + timedelta(days=2), 40, 7300)   # entered again under the same id
        r = self.ask(now=self.now + timedelta(days=2))
        self.assertEqual([g["geraet"] for g in r["geraete"] if g.get("neu")], ["wallbox"])

    def test_other_model_under_same_id_is_new(self):
        answered(self.c, self.ask())
        self.assertEqual(new_nrs(self.ask({"wb": {"hersteller": "Fronius", "modell": "Wattpilot"}})), [0])

    def test_survives_restart(self):
        answered(self.c, self.ask())
        c2 = DeviceCheck.from_dict(json.loads(json.dumps(self.c.to_dict())))
        self.assertEqual(new_nrs(c2.request(self.now, self.info, "x", count=True)), [])
        old = self.c.to_dict()
        old.pop("counted")                          # store of 0.15.0: nothing counted yet
        self.assertEqual(new_nrs(DeviceCheck.from_dict(old).request(self.now, self.info, "x", count=True)), [0, 1])

    def test_mark_and_ids_stay_local(self):
        raw = json.dumps(self.ask())
        self.assertNotIn("pool", raw)
        self.assertNotIn("counted", raw)
        self.assertNotIn("|", raw)

    def test_request_format_as_in_0_15_0(self):
        want = json.loads(FIXTURE_0150.read_text(encoding="utf-8"))["anfrage"]
        self.assertEqual(contract_request(DeviceCheck()), want)   # without consent: exactly as 0.15.0
        got = contract_request(DeviceCheck(), count=True)
        self.assertEqual([g.get("neu") for g in got["geraete"]], [True, True, True])
        for g in got["geraete"]:
            self.assertEqual(list(g)[-1], "neu")
            del g["neu"]
        self.assertEqual(got, want)                 # nothing else changed: same fields, order and values

    def test_coordinator_counts_only_with_catalogue_and_reports_nothing(self):
        src = (PKG / "coordinator.py").read_text(encoding="utf-8")
        self.assertIn("count=self.consent_catalog() >= 1", src)
        for name in ("diagnostics.py", "fehlerbericht.py"):
            s = (PKG / name).read_text(encoding="utf-8")
            self.assertNotIn("counted", s)
            self.assertNotIn("check.to_dict", s)


class TextTests(unittest.TestCase):
    def test_texts(self):
        de = text("de-AT", "wb_phase", "Wallbox", {"anteil_pct": 66, "band": "2/3", "ladungen": 3})
        self.assertIn("66 %", de)
        self.assertIn("Phase", de)
        en = text("en", "bat_low", "Battery", {"jetzt_kwh": 1.2, "grund_kwh": 1.5, "pct": 80})
        self.assertIn("1.2 kWh", en)
        self.assertIn("?", text("de", "sw_more", "Pumpe", {}))          # missing values never break
        self.assertTrue(text("de", "neu_im_server", "X", {}).startswith("X"))


if __name__ == "__main__":
    unittest.main()


class GridSensorRowTests(unittest.TestCase):
    """02.12.2026: the grid sensor dropped out six times in an afternoon; the device check said nothing. A row for it, only
    when it happens repeatedly (one drop now and then is normal)."""

    def test_no_row_for_a_single_drop(self):
        self.assertIsNone(grid_sensor_row(0, "de"))
        self.assertIsNone(grid_sensor_row(2, "de"))

    def test_a_warning_row_from_three_drops(self):
        row = grid_sensor_row(3, "de")
        self.assertEqual((row["name"], row["status"]), ("Netzbezug-Sensor", "warn"))
        self.assertEqual(row["found"][0]["level"], "warn")
        self.assertIn("3", row["found"][0]["text"])
        self.assertIn("evcc", row["found"][0]["text"])
        self.assertEqual(grid_sensor_row(5, "en")["name"], "Grid import sensor")


class UnstableRowTests(unittest.TestCase):
    def test_a_device_that_drops_often_gets_a_warning_row(self):
        self.assertIsNone(unstable_row("Wallbox", 2, "de"))
        row = unstable_row("Wallbox", 5, "de")
        self.assertEqual((row["name"], row["status"]), ("Wallbox", "warn"))
        self.assertIn("5", row["found"][0]["text"])
        self.assertIn("5", unstable_row("Wallbox", 5, "en")["found"][0]["text"])


class SourceRowTests(unittest.TestCase):
    """03.12.2026 (user): everything the guard needs to be set up (grid sensor, counter, evcc, outdoor temperature) belongs to the
    device check - a row each, "all fine" included, a warning when it has no value now or keeps dropping out."""

    def test_fine(self):
        row = source_row("Netzbezug-Sensor", True, 0, "de")
        self.assertEqual((row["name"], row["status"], row["found"]), ("Netzbezug-Sensor", "ok", []))
        self.assertEqual(row["kind"], "source")

    def test_no_value_now_is_a_warning(self):
        row = source_row("Netzbezug-Sensor", False, 0, "de")
        self.assertEqual(row["status"], "warn")
        self.assertIn("liefert", row["found"][0]["text"])

    def test_dropping_often_is_a_warning(self):
        row = source_row("Netzbezug-Sensor", True, 4, "de")
        self.assertEqual(row["status"], "warn")
        self.assertIn("4", row["found"][0]["text"])
        self.assertIn("4", source_row("Grid import sensor", True, 4, "en")["found"][0]["text"])
