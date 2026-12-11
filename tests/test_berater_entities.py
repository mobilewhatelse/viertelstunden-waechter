"""Die Entitäten des Beraters ohne Home Assistant (Stellvertreter für die wenigen Namen aus Home Assistant): der Sensor *Berater*,
die Zahl *Grenze testen* und die Auswahl *Tag wählen*. Beide Bedienelemente ändern nur, was der Berater zeigt: nie die echte Grenze,
nie die Regelung."""

from __future__ import annotations

import importlib.util
import json
import logging
import sys
import types
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import sim  # noqa: F401  (puts the integration folder on sys.path)
import berater as b
import const
from test_berater import DEVICES, HEUTE, episodes_log, peaks
from test_sensor_bilder import fake, se, sensor

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"


def run(coro):
    """Runs a coroutine that awaits nothing (no asyncio: the folder of the integration on sys.path has a select.py, which hides the
    module of the same name that asyncio needs)."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value
    raise AssertionError("the coroutine waited for something")


class _Names:
    def __getattr__(self, name):
        return name


def _load(module: str):
    """number.py or select.py in a package of its own with stand-ins for Home Assistant; sys.modules is left as it was."""
    def base(name):
        return type(name, (), {})

    class WaechterEntity:
        def __init__(self, w, key):
            self.waechter, self._key = w, key
            self.written = 0

        def async_write_ha_state(self):
            self.written += 1

    stubs = {
        "homeassistant": types.ModuleType("homeassistant"),
        "homeassistant.components": types.ModuleType("homeassistant.components"),
        "homeassistant.components.number": SimpleNamespace(NumberDeviceClass=_Names(), NumberEntity=base("NumberEntity"),
                                                          NumberMode=_Names(), RestoreNumber=base("RestoreNumber")),
        "homeassistant.components.select": SimpleNamespace(SelectEntity=base("SelectEntity")),
        "homeassistant.const": SimpleNamespace(UnitOfPower=_Names()),
        "homeassistant.core": SimpleNamespace(HomeAssistant=object),
        "homeassistant.helpers": types.ModuleType("homeassistant.helpers"),
        "homeassistant.helpers.entity_platform": SimpleNamespace(AddEntitiesCallback=object),
        "homeassistant.helpers.restore_state": SimpleNamespace(RestoreEntity=base("RestoreEntity")),
    }
    name = f"vw_{module}_pkg"
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(PKG)]
    pkg.WaechterEntry = object
    pkg.entity = SimpleNamespace(WaechterEntity=WaechterEntity)
    stubs.update({name: pkg, f"{name}.entity": pkg.entity, f"{name}.const": const})
    saved = {k: sys.modules.get(k) for k in stubs}
    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location(f"{name}.{module}", PKG / f"{module}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    return mod


def guard(result=None):
    w = fake()
    w.limit_kw = 10.0
    w.advisor_limit_kw = None
    w.advisor_day = None
    w.changed = 0

    def changed():
        w.changed += 1

    w.advisor_changed = changed
    r = result if result is not None else b.berater(peaks(56), episodes_log(6), {}, DEVICES, HEUTE, limit_kw=10.0, lang="de")
    w.advisor = lambda: r
    return w


class SensorTests(unittest.TestCase):
    def test_state_is_the_number_of_advice_and_the_attributes_are_not_recorded(self):
        s = sensor(se.AdvisorSensor, guard())
        self.assertEqual(s.native_value, 3)
        a = s.extra_state_attributes
        for k in ("chart", "clock_chart", "limit_chart", "day_chart"):
            self.assertTrue(a[k].startswith("<svg"), k)
            self.assertTrue(a[k + "_alt"], k)
            self.assertIn(k, se.AdvisorSensor._unrecorded_attributes)
            self.assertIn(k + "_alt", se.AdvisorSensor._unrecorded_attributes)
        self.assertIsNone(a["fleet_chart"])                     # not shared: no fleet graphic
        for k in ("advice", "pattern", "interventions", "limit_test", "day", "days", "fleet", "status", "fleet_chart"):
            self.assertIn(k, se.AdvisorSensor._unrecorded_attributes, k)
        self.assertNotIn("series", a["limit_test"])            # the bars are in the graphic, not twice in the state
        self.assertEqual(len(a["advice"]), 3)
        json.dumps(a)                                           # a state attribute must be serialisable

    def test_a_failing_advisor_leaves_the_sensor_empty(self):
        w = guard()

        def boom():
            raise RuntimeError("kaputt")

        w.advisor = boom
        s = sensor(se.AdvisorSensor, w)
        with self.assertLogs(se._LOGGER, logging.DEBUG):
            self.assertEqual(s.native_value, 0)
            a = s.extra_state_attributes
        self.assertEqual(a["advice"], [])
        self.assertIsNone(a["chart"])

    def test_fresh_installation(self):
        s = sensor(se.AdvisorSensor, guard(b.berater({}, [], {}, [], HEUTE, limit_kw=10.0, lang="de")))
        self.assertEqual(s.native_value, 0)
        a = s.extra_state_attributes
        self.assertIn("Noch kein Rat", a["chart_alt"])          # the advice card says why not yet
        self.assertIsNone(a["clock_chart"])
        self.assertIsNone(a["day"])


class NumberTests(unittest.TestCase):
    num = _load("number")

    def test_shows_the_set_limit_until_moved_and_never_changes_it(self):
        w = guard()
        n = self.num.AdvisorLimitNumber(w)
        self.assertEqual(n.native_value, 10.0)
        run(n.async_set_native_value(7.5))
        self.assertEqual(n.native_value, 7.5)
        self.assertEqual(w.advisor_limit_kw, 7.5)
        self.assertEqual(w.limit_kw, 10.0)                      # the real limit stays
        self.assertEqual(w.changed, 1)
        self.assertEqual(n.written, 1)
        w.limit_kw = 11.0                                       # not moved since: shows the set limit ...
        w.advisor_limit_kw = None
        self.assertEqual(n.native_value, 11.0)

    def test_not_restored_and_a_range_like_the_limit(self):
        self.assertNotIn("Restore", " ".join(c.__name__ for c in self.num.AdvisorLimitNumber.__mro__))
        self.assertEqual((self.num.AdvisorLimitNumber._attr_native_min_value, self.num.AdvisorLimitNumber._attr_native_max_value),
                         (1.0, const.LIMIT_MAX_KW))   # like the limit: up to 100 kW since 0.16.3


class SelectTests(unittest.TestCase):
    sel = _load("select")

    def test_highest_days_and_choosing_one(self):
        w = guard()
        s = self.sel.AdvisorDaySelect(w)
        r = w.advisor()
        self.assertEqual(s.options, [o["label"] for o in r["days"]])
        self.assertEqual(s.current_option, r["days"][0]["label"])
        run(s.async_select_option(r["days"][3]["label"]))
        self.assertEqual(w.advisor_day, r["days"][3]["date"])
        self.assertEqual(w.changed, 1)
        run(s.async_select_option("gibt es nicht"))     # an unknown option changes nothing
        self.assertEqual(w.advisor_day, r["days"][3]["date"])
        self.assertEqual(w.changed, 1)

    def test_default_is_a_day_with_data_and_fits_the_options(self):
        p = dict(peaks(56))
        imp = (HEUTE - timedelta(days=70)).isoformat()
        p[imp] = {"kw": 15.0}                                   # from the history import: only the peak
        w = guard(b.berater(p, [], {}, [], HEUTE, limit_kw=10.0, lang="de"))
        s = self.sel.AdvisorDaySelect(w)
        self.assertIn(s.current_option, s.options)
        self.assertTrue(s.options[0].endswith(" · nur Spitze"))
        self.assertNotEqual(s.current_option, s.options[0])
        run(s.async_select_option(s.options[0]))              # the imported day stays choosable
        self.assertEqual(w.advisor_day, imp)

    def test_no_days_yet(self):
        s = self.sel.AdvisorDaySelect(guard(b.berater({}, [], {}, [], HEUTE, limit_kw=10.0)))
        self.assertEqual(s.options, ["–"])
        self.assertEqual(s.current_option, "–")

    def test_a_failing_advisor_does_not_break_the_selection(self):
        w = guard()

        def boom():
            raise RuntimeError("kaputt")

        w.advisor = boom
        s = self.sel.AdvisorDaySelect(w)
        self.assertEqual(s.options, ["–"])
        self.assertEqual(s.current_option, "–")


class SeparationTests(unittest.TestCase):
    """Der Berater greift nirgends in die Regelung ein und ändert nie selbst Einstellungen."""

    def test_the_control_does_not_know_the_advisor(self):
        src = (PKG / "engine.py").read_text(encoding="utf-8")
        self.assertNotIn("advisor", src)
        self.assertNotIn("berater", src)

    def test_the_trial_values_are_only_set_by_their_own_entities(self):
        for f in PKG.glob("*.py"):
            src = f.read_text(encoding="utf-8")
            for word in ("advisor_limit_kw =", "advisor_day ="):
                if word in src:
                    self.assertIn(f.name, ("coordinator.py", "number.py", "select.py"), (f.name, word))
            if f.name == "coordinator.py":
                # only the start values (None) in the coordinator
                for line in src.splitlines():
                    if "self.advisor_limit_kw =" in line or "self.advisor_day =" in line:
                        self.assertIn("= None", line)

    def test_new_entities_in_every_translation(self):
        for f in ("strings.json", "translations/en.json", "translations/de.json"):
            d = json.loads((PKG / f).read_text(encoding="utf-8"))["entity"]
            self.assertTrue(d["sensor"]["advisor"]["name"], f)
            self.assertTrue(d["number"]["advisor_limit"]["name"], f)
            self.assertTrue(d["select"]["advisor_day"]["name"], f)
        de = json.loads((PKG / "translations/de.json").read_text(encoding="utf-8"))["entity"]
        self.assertEqual(de["sensor"]["advisor"]["name"], "Berater")
        self.assertEqual(de["number"]["advisor_limit"]["name"], "Grenze testen (Berater)")
        self.assertEqual(de["select"]["advisor_day"]["name"], "Tag wählen (Berater)")


class WeeklyReportTests(unittest.TestCase):
    def test_one_line_with_the_most_important_advice(self):
        from report import week_report

        r = b.berater(peaks(56), episodes_log(6), {}, DEVICES, HEUTE, limit_kw=10.0, lang="de")
        line = b.wochen_zeile(r["advice"], "de")
        rep = week_report(peaks(56), {}, 10.0, HEUTE.replace(day=16), lang="de", advice_line=line)
        self.assertEqual(rep["text"].splitlines()[-1], line)
        without = week_report(peaks(56), {}, 10.0, HEUTE.replace(day=16), lang="de")
        self.assertNotIn("Rat des Beraters", without["text"])
        self.assertEqual(rep["text"].splitlines()[:-1], without["text"].splitlines())


if __name__ == "__main__":
    unittest.main()
