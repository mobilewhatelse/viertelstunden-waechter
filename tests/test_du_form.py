"""User 2026-11-28: "durchgehend duzen". Every German text the user of the guard sees addresses them with "du" (du, dein,
dir, dich), never with "Sie". Checked: translations/de.json, every string literal in the package (the German tables of
messages.py, dashboard.py, the graphics in dashboard_bilder.py, the advisor, explanations, report, device check, buttons ...)
and the dashboard actually built by build_views(..., 'de') with every optional card switched on.

Rule: a capitalised "Sie" and every "Ihr", "Ihre", "Ihren", "Ihrem", "Ihrer", "Ihres", "Ihnen" as a word is a formal address.
Lower case "sie" (third person) is not looked at. A capitalised "Sie" that means "it/she/they" at the start of a sentence is
allowed only where it is listed in ALLOWED below, phrase by phrase, so a new formal address can never slip through."""

from __future__ import annotations

import ast
import json
import re
import unittest
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
from dashboard import ENTITY_KEYS, build_views
from messages import MESSAGES

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
FORMAL = re.compile(r"\b(Sie|Ihr|Ihre|Ihren|Ihrem|Ihrer|Ihres|Ihnen)\b")

# "Sie" as third person at the start of a sentence (not an address). Exact phrases, each with where it stands.
ALLOWED = (
    "Sie geht an den Autor",   # dashboard.py FEEDBACK_TEXT: "Sie" = die Rückmeldung
)


def formal_hits(text: str) -> list[str]:
    for phrase in ALLOWED:
        text = text.replace(phrase, "")
    return [text[max(0, m.start() - 30):m.end() + 30] for m in FORMAL.finditer(text)]


def _json_strings(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _json_strings(v, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _json_strings(v, f"{path}/{i}")
    elif isinstance(node, str):
        yield path, node


def _literal_strings(py: Path):
    """Every string constant of a module (also the parts of f-strings), without docstrings and comments (English)."""
    tree = ast.parse(py.read_text(encoding="utf-8"))
    docs = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docs.add(id(first.value))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            yield n.lineno, n.value


class RuleTests(unittest.TestCase):
    def test_the_rule_finds_formal_address(self):
        for text in ("Sie können ihn jederzeit ändern", "Bitte prüfen Sie das", "Ihr Sensor", "unter Ihrer Grenze",
                     "gefällt Ihnen?", "Laden Ihres E-Autos", "Ergänzen Sie beim Sensor"):
            self.assertTrue(formal_hits(text), text)

    def test_the_rule_leaves_du_and_third_person(self):
        for text in ("Du kannst ihn jederzeit ändern", "Bitte prüfe das", "Dein Sensor", "unter deiner Grenze",
                     "gefällt dir?", "damit sie das Haus versorgt", "Sie geht an den Autor; mitgesendet wird nur",
                     "Ihrig", "Siemens"):
            self.assertEqual(formal_hits(text), [], text)


class DuFormTests(unittest.TestCase):
    def test_translations_de(self):
        de = json.loads((PKG / "translations" / "de.json").read_text(encoding="utf-8"))
        hits = [(p, h) for p, s in _json_strings(de) for h in formal_hits(s)]
        self.assertEqual(hits, [])

    def test_every_string_in_the_package(self):
        hits = [(py.name, line, h) for py in sorted(PKG.glob("*.py")) for line, s in _literal_strings(py) for h in formal_hits(s)]
        self.assertEqual(hits, [])

    def test_messages_de(self):
        self.assertGreater(len(MESSAGES["de"]), 50)
        hits = [(k, h) for k, s in MESSAGES["de"].items() for h in formal_hits(s)]
        self.assertEqual(hits, [])

    def test_dashboard_de_with_every_card(self):
        ids = {k: f"{d}.guard_{k}" for k, d in ENTITY_KEYS.items()}
        ids["grid_power_sensor"] = "sensor.grid"
        planners = [{"name": "Plugwhen", "plan": "sensor.plugwhen_plan", "ready": "binary_sensor.plugwhen_ready"},
                    {"name": "Two", "plan": "sensor.two_plan", "ready": None}]
        for kw in ({}, {"evcc": True, "plugwhen": False, "precaution": True}, {"planners": planners, "plugwhen": True}):
            text = json.dumps(build_views(ids, "de", **kw), ensure_ascii=False)
            self.assertIn("Rückmeldung", text)
            self.assertEqual(formal_hits(text), [], kw)


if __name__ == "__main__":
    unittest.main()
