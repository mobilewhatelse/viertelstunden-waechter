"""Wallbox controlled by services (0.16.2): the choice "Which wallbox?" (KEBA / Other), only for troubleshooting and the statistics
(AUFTRAG_WAECHTER_0162_WALLBOX_AUSWAHL.md).

- set-up: KEBA fills in the services of the keba integration, Other leaves them empty (the service for the current is required);
  devices from before the choice count as KEBA when their service is a keba one, else as Other (nothing is rewritten, nothing lost)
- sent only as a fixed class with exactly the keys `keba` and `andere` (counts), never a service name, only with *Share anonymous
  data* and the consent of 0.15 (`check_consent`), in the weekly statistics and the bug report; not in the feedback
- no new consent: the catalogue stays at version 1, a consent given already raises no new note under Repairs

config_flow.py and coordinator.py import Home Assistant: their parts are read from the source (ast), the rest is tested directly.
"""

from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
import const
import rueckmeldung as rm
import wallbox_dienst as wd

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
FILES = {"strings.json": "en", "translations/en.json": "en", "translations/de.json": "de"}


def _src(name: str) -> str:
    return (PKG / name).read_text(encoding="utf-8")


def _method(src: str, cls: str, name: str) -> str:
    tree = ast.parse(src)
    c = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    node = next(n for n in c.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    return ast.get_source_segment(src, node)


class ModelTest(unittest.TestCase):
    def test_choice_and_its_prefill(self):
        self.assertEqual(wd.MODELS, ("keba", "andere"))
        keba = wd.prefill("keba")
        self.assertEqual(keba[wd.D_MODEL], "keba")
        for k, v in wd.DEFAULTS.items():
            self.assertEqual(keba[k], v)
        other = wd.prefill("andere")
        self.assertEqual(other, {wd.D_MODEL: "andere"}, "Other: no service filled in")
        self.assertEqual(wd.prefill("quatsch")[wd.D_MODEL], "keba")

    def test_devices_from_before_the_choice(self):
        self.assertEqual(wd.model({"service_current": "keba.set_current"}), "keba")
        self.assertEqual(wd.model({}), "keba", "the default of 0.16.2 before the choice was KEBA")
        self.assertEqual(wd.model({"service_current": "easee.set_charger_dynamic_limit"}), "andere")
        self.assertEqual(wd.model({"box_model": "andere", "service_current": "keba.set_current"}), "andere", "the choice wins")
        self.assertEqual(wd.model({"box_model": "<script>", "service_current": "x.y"}), "andere", "nothing else is ever a class")


class ClassesTest(unittest.TestCase):
    def devs(self):
        return [{"kind": "wallbox_service", "box_model": "keba", "service_current": "keba.set_current"},
                {"kind": "wallbox_service", "service_current": "meine_box.strom_setzen_fuer_herrn_mustermann"},
                {"kind": "wallbox", "current_entity": "number.x"}, {"kind": "switch"}]

    def test_fixed_classes_only(self):
        k = wd.klassen(self.devs())
        self.assertEqual(k, {"keba": 1, "andere": 1})
        self.assertEqual(set(k), set(wd.ERLAUBT))
        self.assertEqual(wd.ERLAUBT, frozenset({"keba", "andere"}))
        self.assertNotIn("mustermann", json.dumps(k), "never a service name")
        self.assertNotIn("set_current", json.dumps(k))

    def test_nothing_without_such_a_wallbox(self):
        self.assertIsNone(wd.klassen([{"kind": "wallbox"}, {"kind": "evcc"}]))


class SetupTest(unittest.TestCase):
    def schema(self, d):
        from test_wallbox_dienst_einrichtung import _fn_schema
        return _fn_schema()(d)

    def test_keba_prefilled(self):
        s = self.schema(wd.prefill("keba"))
        self.assertEqual(s["box_model"], "keba")
        self.assertEqual((s["service_current"], s["service_current_field"], s["service_pause"], s["service_resume"]),
                         ("keba.set_current", "current", "keba.disable", "keba.enable"))

    def test_other_left_empty(self):
        s = self.schema(wd.prefill("andere"))
        self.assertEqual(s["box_model"], "andere")
        for key in ("service_current", "service_pause", "service_resume"):
            self.assertIn(s[key], (None, ""), key)
        src = _src("config_flow.py").replace(chr(13), "")
        self.assertIn("for key in (wdn.D_SVC_CURRENT, wdn.D_SVC_PARAM):" + chr(10) + "        s[vol.Required(key", src,
                      "the service for the current stays required")

    def test_change_dialog_shows_the_derived_choice(self):
        s = self.schema({"kind": "wallbox_service", "name": "Box", "service_current": "easee.set_charger_dynamic_limit"})
        self.assertEqual(s["box_model"], "andere")
        s = self.schema({"kind": "wallbox_service", "name": "Box", "service_current": "keba.set_current"})
        self.assertEqual(s["box_model"], "keba")

    def test_two_steps_for_a_new_device(self):
        src = _src("config_flow.py")
        user = _method(src, "ServiceWallboxFlow", "async_step_user")
        self.assertIn("wdn.D_MODEL", user)
        self.assertIn("async_step_details", user)
        details = _method(src, "ServiceWallboxFlow", "async_step_details")
        self.assertIn("wdn.prefill(", details)


class TextTest(unittest.TestCase):
    def test_steps_and_options_in_every_language(self):
        from test_wallbox_dienst_einrichtung import FIELDS
        for f, lang in FILES.items():
            j = json.loads((PKG / f).read_text(encoding="utf-8"))
            sub = j["config_subentries"]["wallbox_service"]["step"]
            self.assertIn("box_model", sub["user"]["data"], f)
            self.assertIn("box_model", sub["user"]["data_description"], f)
            for step in ("details", "reconfigure"):
                for key in FIELDS + ("box_model",):
                    self.assertIn(key, sub[step]["data"], (f, step, key))
            opts = j["selector"]["box_model"]["options"]
            self.assertEqual(set(opts), {"keba", "andere"}, f)
            self.assertIn("KEBA", opts["keba"])
            text = sub["user"]["data_description"]["box_model"]
            self.assertIn("Statisti" if lang == "de" else "statistic", text, f)


class PrivacyTest(unittest.TestCase):
    def test_statistics_only_with_switch_and_consent(self):
        body = _method(_src("coordinator.py"), "Waechter", "_usage_step")
        self.assertIn("self.share_usage and rm.faellig", body)
        block = body[body.index("if self.check_consent():"):body.index("daten = rm.statistik(")]
        self.assertIn('einrichtung["wallbox_dienst"]', block, "only under check_consent()")

    def test_bug_report_with_the_same_field(self):
        body = _method(_src("coordinator.py"), "Waechter", "build_report")
        self.assertIn('overview["wallbox_dienst"]', body)
        self.assertIn("self.share_usage and self.check_consent()", body)

    def test_not_in_the_overview_of_the_feedback(self):
        body = _method(_src("coordinator.py"), "Waechter", "setup_overview")
        self.assertNotIn("wallbox_dienst", body)
        self.assertNotIn("klassen", body)

    def test_no_new_consent(self):
        self.assertEqual(rm.KATALOG, 1, "the catalogue version stays: nobody is asked again")
        self.assertFalse(rm.katalog_fehlt(True, {"check_ok": True, "katalog": 1}), "no new note under Repairs after the update")
        self.assertEqual(rm.ZUSTIMMUNG, 2)

    def test_service_names_never_sent(self):
        src = _src("coordinator.py")
        for name in ("_usage_step", "build_report"):
            body = _method(src, "Waechter", name)
            self.assertNotIn("D_SVC_", body, name)

    def test_whitelist_used(self):
        body = Path(wd.__file__).read_text(encoding="utf-8")
        self.assertIn("ERLAUBT", body[body.index("def klassen"):])


if __name__ == "__main__":
    unittest.main()
