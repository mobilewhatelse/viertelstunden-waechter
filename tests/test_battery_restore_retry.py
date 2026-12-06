"""0.16.2: a failed restore is done later (concept 0.16.2 b). The behaviour runs with Home Assistant in
tests/install/coord_restore_retry_test.py (Docker); here, without Home Assistant, the wiring read from the source: stored and
loaded, run every cycle, the texts in both languages and the repair in all translation files."""

from __future__ import annotations

import ast
import json
import re
import unittest
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
from messages import MESSAGES

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
KEYS = ("err_unreachable", "restore_owed", "restore_done", "restore_changed", "restore_retry_fail", "restore_give_up")


def _method(name: str) -> str:
    src = (PKG / "coordinator.py").read_text(encoding="utf-8")
    cls = next(n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == "Waechter")
    return ast.unparse(next(n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name))


class WiringTests(unittest.TestCase):
    def test_stored_only_while_owed_and_loaded_before_the_restart_gives_back(self):
        self.assertIn("**({'restore_due': self._restore_due} if self._restore_due else {})", _method("_data"))
        start = _method("async_start")
        self.assertIn("self._restore_due = load_restore_due(data.get('restore_due'))", start)
        self.assertLess(start.index("load_restore_due"), start.index("release_all"), "a restore of the restart can be owed too")

    def test_every_cycle_in_every_mode(self):
        tick = _method("_tick")
        self.assertIn("await self._restore_step(now)", tick)
        self.assertNotIn("_restore_step(now, execute)", tick)

    def test_a_new_release_takes_the_old_value_over(self):
        ex = _method("_exec")
        self.assertIn("orig[ent] = str(due[ent]['value'])", ex)
        self.assertIn("self._restore_due.pop(a.device_id, None)", ex)


class TextTests(unittest.TestCase):
    def test_messages_in_both_languages_with_the_same_fields(self):
        for k in KEYS:
            de, en = MESSAGES["de"][k], MESSAGES["en"][k]
            self.assertEqual(sorted(re.findall(r"{(\w+)", de)), sorted(re.findall(r"{(\w+)", en)), k)

    def test_repair_in_every_translation_file(self):
        for f in ("strings.json", "translations/de.json", "translations/en.json"):
            issue = json.loads((PKG / f).read_text(encoding="utf-8"))["issues"]["restore_due"]
            for part in ("title", "description"):
                self.assertTrue(issue[part], (f, part))
            for ph in ("{entity}", "{current}", "{value}"):
                self.assertIn(ph, issue["description"], (f, ph))
        self.assertIn("Bitte stell", json.loads((PKG / "translations/de.json").read_text(encoding="utf-8"))["issues"]["restore_due"]["description"])

    def test_b_n3_the_value_shown_is_the_last_one_known(self):
        """Review B-N3: after 24 h not reachable the guard does not know the value now; the repair and the log line say
        "last at" / "zuletzt auf", never "still at" / "noch auf"."""
        for f, last in (("strings.json", "last at"), ("translations/de.json", "zuletzt auf"), ("translations/en.json", "last at")):
            desc = json.loads((PKG / f).read_text(encoding="utf-8"))["issues"]["restore_due"]["description"]
            self.assertIn(last, desc, f)
            self.assertNotIn("still at", desc, f)
            self.assertNotIn("noch auf", desc, f)
        self.assertIn("zuletzt", MESSAGES["de"]["restore_give_up"])
        self.assertNotIn("noch auf", MESSAGES["de"]["restore_give_up"])
        self.assertIn("last", MESSAGES["en"]["restore_give_up"])
        self.assertNotIn("still at", MESSAGES["en"]["restore_give_up"])


if __name__ == "__main__":
    unittest.main()
