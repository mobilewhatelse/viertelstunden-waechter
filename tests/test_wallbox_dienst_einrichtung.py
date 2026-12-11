"""Wallbox controlled by services (0.16.2, experimental): set-up dialog, its checks and texts.

config_flow.py imports Home Assistant, so its functions are read from the source (ast), as in test_wallbox_pause_setup."""

from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
import const
import engine
import wallbox_dienst as wd

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
FILES = {"strings.json": "en", "translations/en.json": "en", "translations/de.json": "de"}
FIELDS = ("name", "priority", "power_entity", "power_invert", "current_entity", "online_entity", "plug_entity", "charging_entity",
          "failsafe_entity", "fallback_current", "min_current", "max_current", "box_phases", "repeat_s", "service_current", "service_current_field", "service_pause",
          "service_resume", "may_pause", "hold_min", "pause_min", "allow_entity", "observe_only")
ERRORS = ("min_above_max", "not_power", "looks_inverted", "service_name", "service_unknown", "service_field", "service_pair",
          "pause_needs_services", "fallback_range", "service_blocked")


def _fn(name: str):
    tree = ast.parse((PKG / "config_flow.py").read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    node.returns = None
    for a in node.args.args:
        a.annotation = None
    ns = {**vars(const), **{k: getattr(engine, k) for k in dir(engine) if k.startswith("KIND_")}, "wdn": wd, "Any": object}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "config_flow.py", "exec"), ns)  # noqa: S102
    return ns[name]


def _fn_schema():
    """_service_fields with stand-ins for voluptuous and the selectors: key -> suggested value (or default)."""
    tree = ast.parse((PKG / "config_flow.py").read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_service_fields")
    node.returns = None
    for a in node.args.args:
        a.annotation = None

    class Key(str):
        def __new__(cls, key, default=None, description=None):
            k = super().__new__(cls, key)
            k.value = (description or {}).get("suggested_value", default)
            return k

    vol_ = type("vol", (), {"Required": Key, "Optional": Key, "UNDEFINED": None})
    ns = {**vars(const), "wdn": wd, "Any": object, "vol": vol_, "TextSelector": lambda *a, **k: None,
          "_ent": lambda *a, **k: None, "SelectSelector": lambda *a, **k: None, "SelectSelectorConfig": lambda *a, **k: None, "_num": lambda *a, **k: None, "_pause_fields": lambda *a, **k: None,
          "_opt": lambda key, d: Key(key, description={"suggested_value": d.get(key)})}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "config_flow.py", "exec"), ns)  # noqa: S102

    def run(d):
        s = {}
        ns["_service_fields"](s, d)
        return {str(k): k.value for k in s}
    return run


KNOWN = {("keba", "set_current"), ("keba", "enable"), ("keba", "disable"), ("easee", "set_charger_dynamic_limit"),
         ("script", "turn_on"), ("script", "wallbox_pause"), ("homeassistant", "restart"), ("homeassistant", "stop"),
         ("homeassistant", "reload_core_config"), ("homeassistant", "reload_all"), ("hassio", "host_reboot"),
         ("system_log", "clear"), ("persistent_notification", "create"), ("recorder", "purge"), ("backup", "create"),
         ("logger", "set_level"), ("automation", "reload"), ("script", "reload"), ("viertelstunden_waechter", "create_dashboard")}


def has(domain, name):
    return (domain, name) in KNOWN


GOOD = {"min_current": 6, "max_current": 16, **wd.DEFAULTS}


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.fn = _fn("_service_errors")

    def test_defaults_pass(self):
        self.assertEqual(self.fn(GOOD, has), {})
        self.assertEqual(self.fn({**GOOD, "may_pause": True}, has), {})

    def test_limits(self):
        self.assertEqual(self.fn({**GOOD, "min_current": 10, "max_current": 8}, has), {"min_current": "min_above_max"})

    def test_service_names(self):
        self.assertEqual(self.fn({**GOOD, "service_current": "keba set_current"}, has), {"service_current": "service_name"})
        self.assertEqual(self.fn({**GOOD, "service_current": "{{ x }}"}, has), {"service_current": "service_name"})
        self.assertEqual(self.fn({**GOOD, "service_current": ""}, has), {"service_current": "service_name"}, "setting the current is required")
        self.assertEqual(self.fn({**GOOD, "service_current": "keba.set_currents"}, has), {"service_current": "service_unknown"})
        self.assertEqual(self.fn({**GOOD, "service_current_field": "Strom A"}, has), {"service_current_field": "service_field"})

    def test_other_box_with_other_services(self):
        u = {**GOOD, "service_current": "easee.set_charger_dynamic_limit", "service_current_field": "current",
             "service_pause": "", "service_resume": ""}
        self.assertEqual(self.fn(u, has), {})

    def test_pause_services_belong_together(self):
        self.assertEqual(self.fn({**GOOD, "service_resume": ""}, has), {"service_resume": "service_pair"})
        self.assertEqual(self.fn({**GOOD, "service_pause": "", "service_resume": "", "may_pause": True}, has),
                         {"may_pause": "pause_needs_services"})
        self.assertEqual(self.fn({**GOOD, "service_pause": "", "service_resume": ""}, has), {}, "without pause: fine")


    def test_k3_dangerous_services_are_refused(self):
        """Review 7 (K3): a service that acts on Home Assistant or the system is never a wallbox command, even if it exists
        (a typo or a wrong choice under Other: homeassistant.restart as *Pause* would restart Home Assistant at a peak)."""
        for svc in ("homeassistant.restart", "homeassistant.stop", "homeassistant.reload_core_config", "homeassistant.reload_all",
                    "hassio.host_reboot", "system_log.clear", "persistent_notification.create", "recorder.purge", "backup.create",
                    "logger.set_level", "automation.reload", "script.reload", "viertelstunden_waechter.create_dashboard"):
            self.assertEqual(self.fn({**GOOD, "service_current": svc}, has), {"service_current": "service_blocked"}, svc)
            self.assertEqual(self.fn({**GOOD, "service_pause": svc}, has), {"service_pause": "service_blocked"}, svc)
            self.assertEqual(self.fn({**GOOD, "service_resume": svc}, has), {"service_resume": "service_blocked"}, svc)
            self.assertTrue(wd.blocked_service(svc), svc)
        self.assertEqual(self.fn({**GOOD, "service_current": "homeassistant.nope"}, has), {"service_current": "service_blocked"},
                         "refused before asking Home Assistant whether it exists")

    def test_k3_scripts_and_wallbox_services_stay_allowed(self):
        self.assertEqual(self.fn({**GOOD, "service_pause": "script.wallbox_pause", "service_resume": "script.turn_on"}, has), {})
        for svc in ("keba.set_current", "keba.disable", "easee.set_charger_dynamic_limit", "script.wallbox_pause", "script.turn_on"):
            self.assertFalse(wd.blocked_service(svc), svc)

    def test_fallback_current(self):
        """Review 5 (M2): 0 = unknown, else a current the box can have."""
        self.assertEqual(self.fn({**GOOD, "fallback_current": 0}, has), {})
        self.assertEqual(self.fn({**GOOD, "fallback_current": 6}, has), {})
        self.assertEqual(self.fn({**GOOD, "fallback_current": 3}, has), {"fallback_current": "fallback_range"})


class FlowSourceTests(unittest.TestCase):
    def setUp(self):
        self.src = (PKG / "config_flow.py").read_text(encoding="utf-8")

    def test_subentry_registered(self):
        self.assertIn("KIND_WB_SERVICE: ServiceWallboxFlow", self.src)
        self.assertIn("class ServiceWallboxFlow(_DeviceFlow)", self.src)
        self.assertIn("_service_errors(u, self.hass.services.has_service)", self.src)
        self.assertEqual(engine.KIND_WB_SERVICE, wd.KIND)
        self.assertEqual(wd.KIND, "wallbox_service", "generic, not named after a brand")

    def test_fields_in_schema(self):
        tree = ast.parse(self.src)
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_service_fields")
        body = ast.get_source_segment(self.src, node)
        for name in ("D_POWER", "D_CURRENT", "wdn.D_ONLINE", "wdn.D_PLUG", "wdn.D_CHARGING", "wdn.D_FAILSAFE", "wdn.D_FALLBACK", "D_MIN_CURRENT", "D_MAX_CURRENT",
                     "wdn.D_PHASES_N", "wdn.D_REFRESH", "wdn.D_SVC_CURRENT", "wdn.D_SVC_PARAM", "wdn.D_SVC_PAUSE", "wdn.D_SVC_RESUME",
                     "_pause_fields(s, d, commands=False)"):
            self.assertIn(name, body, name)
        self.assertIn('vol.Required(D_POWER', body, "power sensor is required")
        self.assertIn("wdn.REFRESH_DEFAULT_S", body, "15 s suggested")

    def test_k3_emptied_services_not_suggested_again(self):
        """Review 5 (K3): the keba defaults only for a new device (after the choice KEBA); when changing, an emptied service stays empty."""
        fn = _fn_schema()
        new = fn(wd.prefill("keba"))
        self.assertEqual(new["service_pause"], "keba.disable")
        edit = fn({"kind": "wallbox_service", "name": "Box", "service_current": "keba.set_current"})
        self.assertIsNone(edit["service_pause"])
        self.assertIsNone(edit["service_resume"])

    def test_defaults(self):
        self.assertEqual(wd.DEFAULTS, {"service_current": "keba.set_current", "service_current_field": "current",
                                       "service_pause": "keba.disable", "service_resume": "keba.enable"})
        self.assertEqual((wd.DEFAULT_MIN_A, wd.DEFAULT_MAX_A, wd.DEFAULT_PHASES, wd.REFRESH_DEFAULT_S), (6, 16, 3, 15))

    def test_title(self):
        fn = _fn("device_title")
        d = {"kind": "wallbox_service", "name": "Carport", "priority": 1, "min_current": 6, "max_current": 16}
        self.assertEqual(fn(d), "1 · Carport · Dienste · 16→6 A · experimentell")
        self.assertIn("darf pausieren", fn({**d, "may_pause": True}))
        self.assertIn("nur beobachten", fn({**d, "observe_only": True}))


class TextTests(unittest.TestCase):
    def test_every_field_and_error_in_every_language(self):
        for f in FILES:
            sub = json.loads((PKG / f).read_text(encoding="utf-8"))["config_subentries"]["wallbox_service"]
            for step in ("details", "reconfigure"):   # 0.16.2: "user" only asks "Which wallbox?" (test_wallbox_auswahl)
                st = sub["step"][step]
                for key in FIELDS:
                    self.assertIn(key, st["data"], (f, step, key))
                for key in set(FIELDS) - {"name"}:
                    self.assertIn(key, st["data_description"], (f, step, key))
            for key in ERRORS:
                self.assertIn(key, sub["error"], (f, key))

    def test_names_and_experimental(self):
        for f, lang in FILES.items():
            sub = json.loads((PKG / f).read_text(encoding="utf-8"))["config_subentries"]["wallbox_service"]
            name = "Wallbox mit Dienst-Steuerung" if lang == "de" else "Wallbox controlled by services"
            self.assertEqual(sub["entry_type"], name, f)
            self.assertEqual(sub["step"]["user"]["title"], name, f)
            self.assertIn("EXPERIMENTELL" if lang == "de" else "EXPERIMENTAL", sub["step"]["user"]["description"], f)
            self.assertEqual(sub["step"]["details"]["title"], name, f)
            desc = sub["step"]["details"]["description"]
            self.assertIn("EXPERIMENTELL" if lang == "de" else "EXPERIMENTAL", desc, f)
            self.assertIn("evcc", desc, "keep evcc running until tested")
            self.assertIn("KEBA P20/P30", desc, "the only box known so far, named as compatibility")
            self.assertNotIn("KEBA", sub["entry_type"], "not named after a brand")
            # review 5 (K8): the trademark note in the user interface too; (M3) no "keep evcc running" next to it
            self.assertIn("Marke der KEBA AG" if lang == "de" else "trademark of KEBA AG", desc, f)
            self.assertNotIn("weiterlaufen" if lang == "de" else "Keep an existing control", desc, f)
            dd = sub["step"]["details"]["data_description"]
            self.assertNotIn("Dieser Wert wird bei der Freigabe gesetzt", dd["max_current"], "review 5 K1")
            self.assertIn("Auto" if lang == "de" else "car", dd["box_phases"], "review 5 M4: the phases of the car")

    def test_k3_blocked_text_names_the_reason(self):
        for f, lang in FILES.items():
            text = json.loads((PKG / f).read_text(encoding="utf-8"))["config_subentries"]["wallbox_service"]["error"]["service_blocked"]
            self.assertIn("Home Assistant", text, f)
            self.assertIn("script.", text, f)
            self.assertIn("Neustart" if lang == "de" else "restart", text, f)

    def test_de_uses_du(self):
        sub = json.loads((PKG / "translations/de.json").read_text(encoding="utf-8"))["config_subentries"]["wallbox_service"]
        text = json.dumps(sub, ensure_ascii=False)
        for word in (" Sie ", " Ihre ", " Ihr "):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
