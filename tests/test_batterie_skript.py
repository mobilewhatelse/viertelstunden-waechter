"""0.16.2: script at the release of a battery (user wish, Marstek Venus E: to release the storage the mode must change, a timer
be activated and the power be set - more than the two settings of the device *Battery* can do). A battery may have the
optional field *Script at release* (`release_script`): it is started when the guard releases the battery, in addition to the
settings 1 and 2 or alone (then both settings may stay empty, but *Script after taking back* is needed, so the release has an
end). Every condition of before still holds (state of charge, minimum, maximum time, expected relief, priority, observe mode,
*Only while*). The guard passes no variables to the script.

Offline, no Home Assistant: the engine, the texts, the translation files and the wiring of config_flow/coordinator read from
the source. The behaviour of the coordinator runs in tests/install/coord_batterie_skript_test.py (Home Assistant image)."""

from __future__ import annotations

import ast
import json
import re
import unittest
from datetime import timedelta
from pathlib import Path

from sim import START, engine
import const
from messages import MESSAGES

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
R = engine.Reading
LIMIT, MARGIN = 10.0, 0.5
SCRIPT, BACK = "script.marstek_freigeben", "script.marstek_zuruecksetzen"
KEYS = ("rel_script_on", "rel_script_fail", "off_script_owed", "off_script_done", "off_script_retry_fail", "off_script_give_up")


def marstek(**kw):
    d = {"id": "bat", "name": "Marstek", "kind": "battery", "priority": 10, "power_w": 2000, "min_soc": 20,
         "release_script": SCRIPT, "off_script": BACK}
    d.update(kw)
    return engine.DeviceConfig.from_dict(d)


def drive(guard, minutes, grid=12.0, soc=80.0, start=START, releasable=True):
    out = []
    for i in range(int(round(minutes * 3))):
        t = start + timedelta(seconds=20 * i)
        out += [(i / 3.0, a) for a in guard.step(t, grid, None, {"bat": R(soc=soc, releasable=releasable)}, LIMIT, MARGIN, True)]
    return out


def kinds(log, kind):
    return [t for t, a in log if a.kind == kind]


class DeviceConfigTests(unittest.TestCase):
    def test_script_only_and_with_settings(self):
        alone = marstek()
        self.assertTrue(alone.release_script)
        self.assertTrue(alone.script_only)
        both = marstek(release_entity_1="select.marstek_mode", release_value_1="manual")
        self.assertTrue(both.release_script)
        self.assertFalse(both.script_only, "with a setting there is something to compare")

    def test_without_the_field_nothing_changes(self):
        plain = engine.DeviceConfig.from_dict({"id": "bat", "name": "Akku", "kind": "battery", "release_entity_1": "number.x",
                                               "release_value_1": "10"})
        self.assertFalse(plain.release_script)
        self.assertFalse(plain.script_only)

    def test_only_a_battery_has_it(self):
        for kind in ("setting", "script", "switch"):
            dev = engine.DeviceConfig.from_dict({"id": "x", "name": "X", "kind": kind, "release_script": SCRIPT})
            self.assertFalse(dev.release_script, kind)
            self.assertFalse(dev.script_only, kind)


class EngineTests(unittest.TestCase):
    def test_released_once_and_not_repeated_by_the_check(self):
        """Script alone: no setting to compare, so the check after 60 s must not send the release again (the script would run
        twice) and must not report the battery as not following."""
        guard = engine.Guard([marstek()], engine.STRATEGY_ORDER)
        log = drive(guard, 6)
        self.assertEqual(len(kinds(log, "battery_release")), 1, [a.text for _, a in log])
        self.assertEqual(kinds(log, "unconfirmed"), [])
        self.assertIn("bat", guard.interventions)
        self.assertEqual(guard.misses, 0)

    def test_with_settings_the_check_stays_as_before(self):
        """Script plus a setting: the setting is compared as in 0.16.1 (a release not taken over is sent once more)."""
        guard = engine.Guard([marstek(release_entity_1="select.marstek_mode", release_value_1="manual")], engine.STRATEGY_ORDER)
        log = drive(guard, 4)
        self.assertEqual(len(kinds(log, "battery_release")), 2, "the repetition of the check, as before")
        self.assertEqual(len(kinds(log, "unconfirmed")), 1)

    def test_not_below_the_minimum_state_of_charge(self):
        log = drive(engine.Guard([marstek()], engine.STRATEGY_ORDER), 5, soc=15.0)
        self.assertEqual(kinds(log, "battery_release"), [])

    def test_given_back_when_the_state_of_charge_falls(self):
        guard = engine.Guard([marstek()], engine.STRATEGY_ORDER)
        drive(guard, 2)
        log = drive(guard, 1, soc=10.0, start=START + timedelta(minutes=2))
        self.assertEqual(len(kinds(log, "battery_restore")), 1)
        self.assertNotIn("bat", guard.interventions)

    def test_maximum_time(self):
        guard = engine.Guard([marstek(max_off_min=5)], engine.STRATEGY_ORDER)
        log = drive(guard, 8)
        self.assertEqual(len(kinds(log, "battery_release")), 1)
        back = kinds(log, "battery_restore")
        self.assertEqual(len(back), 1)
        self.assertTrue(5.0 <= back[0] - kinds(log, "battery_release")[0] <= 5.5, back)

    def test_observe_only_at_the_device_never_releases(self):
        log = drive(engine.Guard([marstek(observe_only=True)], engine.STRATEGY_ORDER), 5)
        self.assertEqual(kinds(log, "battery_release"), [])
        self.assertTrue(any("Nur beobachten: Marstek" in (a.text or "") for _, a in log))

    def test_given_back_when_the_power_falls(self):
        guard = engine.Guard([marstek()], engine.STRATEGY_ORDER)
        drive(guard, 2)
        log = drive(guard, 10, grid=3.0, start=START + timedelta(minutes=2))
        self.assertEqual(len(kinds(log, "battery_restore")), 1)

    def test_a_failed_start_counts_as_no_release_and_waits(self):
        """The script could not be started: the release did not happen (no intervention to give back), and the next try comes
        at the earliest after the rest of a device that did not follow (no loop every cycle)."""
        guard = engine.Guard([marstek()], engine.STRATEGY_ORDER)
        log = drive(guard, 1)
        t_rel = kinds(log, "battery_release")[0]
        now = START + timedelta(seconds=round(t_rel * 60))
        guard.release_failed("bat", now)
        self.assertNotIn("bat", guard.interventions)
        later = drive(guard, engine.MISS_REST_MIN - 1, start=START + timedelta(minutes=1))
        self.assertEqual(kinds(later, "battery_release"), [], "not within the rest")
        self.assertEqual(kinds(later, "battery_restore"), [], "nothing to give back")
        again = drive(guard, 3, start=now + timedelta(minutes=engine.MISS_REST_MIN))
        self.assertEqual(len(kinds(again, "battery_release")), 1)

    def test_release_failed_for_an_unknown_device_does_nothing(self):
        guard = engine.Guard([marstek()], engine.STRATEGY_ORDER)
        guard.release_failed("nope", START)
        self.assertEqual(guard.interventions, {})


class ConfigFlowTests(unittest.TestCase):
    @staticmethod
    def _fn(name):
        tree = ast.parse((PKG / "config_flow.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        node.returns = None
        for a in node.args.args:
            a.annotation = None
        ns = dict(vars(const))
        exec(compile(ast.Module(body=[node], type_ignores=[]), "config_flow.py", "exec"), ns)  # noqa: S102
        return ns[name]

    def test_constant(self):
        self.assertEqual(const.D_RELEASE_SCRIPT, "release_script")

    def test_a_setting_or_a_script_is_needed(self):
        fn = self._fn("_battery_release_errors")
        self.assertEqual(fn({}), {"release_entity_1": "release_needed"})
        self.assertEqual(fn({"release_entity_1": "number.x", "release_value_1": "10"}), {}, "as before")
        self.assertEqual(fn({"release_entity_2": "number.x", "release_value_2": "10"}), {})
        self.assertEqual(fn({"release_script": SCRIPT, "off_script": BACK}), {}, "the script alone")
        self.assertEqual(fn({"release_script": SCRIPT}), {"release_script": "release_script_needs_off"},
                         "alone only with a script after taking back, so a release has an end")
        self.assertEqual(fn({"release_script": SCRIPT, "release_entity_1": "number.x", "release_value_1": "10"}), {},
                         "with a setting the values from before are put back")

    def test_battery_validates_both(self):
        src = (PKG / "config_flow.py").read_text(encoding="utf-8")
        cls = next(n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == "BatteryFlow")
        body = ast.unparse(cls)
        self.assertIn("_validate_pairs(self.hass, u) or _battery_release_errors(u)", body)

    def test_field_only_at_the_battery(self):
        src = (PKG / "config_flow.py").read_text(encoding="utf-8")
        self.assertEqual(src.count("_opt(D_RELEASE_SCRIPT, d)"), 1)
        battery = src[src.index("elif kind == KIND_BATTERY:\n        s[vol.Required(D_SOC"):src.index("    else:\n        s[vol.Required(D_ON_SCRIPT")]
        self.assertIn("s[_opt(D_RELEASE_SCRIPT, d)] = _ent(\"script\")", battery)
        self.assertIn("s[_opt(D_REL1, d)]", battery, "the first setting is optional now (a script may do it alone)")

    def test_device_title(self):
        tree = ast.parse((PKG / "config_flow.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "device_title")
        node.returns = None
        for a in node.args.args:
            a.annotation = None
        ns = {**vars(const), **{k: getattr(engine, k) for k in dir(engine) if k.startswith("KIND_")}}
        exec(compile(ast.Module(body=[node], type_ignores=[]), "config_flow.py", "exec"), ns)  # noqa: S102
        fn = ns["device_title"]
        plain = {"kind": "battery", "name": "Akku", "priority": 10, "min_soc": 30, "power_w": 800}
        self.assertEqual(fn(plain), "10 · Akku · Batterie ab 30 %, ≈ 800 W", "without the field as before")
        self.assertEqual(fn({**plain, "release_script": SCRIPT}), "10 · Akku · Batterie ab 30 %, ≈ 800 W, mit Skript")


class TranslationTests(unittest.TestCase):
    def test_field_and_errors_in_every_file(self):
        for f in ("strings.json", "translations/de.json", "translations/en.json"):
            sub = json.loads((PKG / f).read_text(encoding="utf-8"))["config_subentries"]
            bat = sub["battery"]
            for step in ("user", "reconfigure"):
                self.assertIn("release_script", bat["step"][step]["data"], (f, step))
                desc = bat["step"][step]["data_description"]["release_script"]
                self.assertTrue(desc, (f, step))
                self.assertRegex(desc, r"[Vv]ariable", (f, step, "says that no variables are passed"))
            for err in ("release_needed", "release_script_needs_off"):
                self.assertTrue(bat["error"].get(err), (f, err))
            for other in ("setting", "script", "switch", "throttle", "wallbox"):
                self.assertNotIn("release_script", sub[other]["step"]["user"]["data"], (f, other))
        de = json.loads((PKG / "translations/de.json").read_text(encoding="utf-8"))["config_subentries"]["battery"]
        self.assertEqual(de["step"]["user"]["data"]["release_script"], "Skript beim Freigeben")


class TextTests(unittest.TestCase):
    def test_both_languages_with_the_same_fields(self):
        for k in KEYS:
            de, en = MESSAGES["de"][k], MESSAGES["en"][k]
            self.assertEqual(sorted(re.findall(r"{(\w+)", de)), sorted(re.findall(r"{(\w+)", en)), k)

    def test_the_wording(self):
        self.assertIn("Skript beim Freigeben gestartet", MESSAGES["de"]["rel_script_on"])
        self.assertIn("script at release started", MESSAGES["en"]["rel_script_on"])
        self.assertIn("Freigabe nicht erfolgt", MESSAGES["de"]["rel_script_fail"])
        self.assertIn("wird nachgeholt", MESSAGES["de"]["off_script_owed"])


class WiringTests(unittest.TestCase):
    @staticmethod
    def _method(name):
        src = (PKG / "coordinator.py").read_text(encoding="utf-8")
        cls = next(n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == "Waechter")
        return ast.unparse(next(n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name))

    def test_release_starts_the_script_before_any_setting(self):
        ex = self._method("_exec")
        rel = ex[ex.index("elif a.kind == 'battery_release'"):ex.index("elif a.kind == 'battery_restore'")]
        self.assertIn("await self._release_script(a, d)", rel)
        self.assertLess(rel.index("_release_script"), rel.index("_set_entity"), "a failed script changes no setting")

    def test_restore_forgets_the_start(self):
        self.assertIn("self._rel_script.pop(dev_id, None)", self._method("_battery_restore"))

    def test_readings_use_the_script_alone(self):
        self.assertIn("self._release_state(d", self._method("_readings"))


if __name__ == "__main__":
    unittest.main()
