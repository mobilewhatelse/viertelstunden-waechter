"""0.16.3: der Kontakt bei der Rückmeldung ist deutlicher erklärt (wie Plugwhen 0.11.0): freiwillig, nur für Rückfragen und eine
Antwort, nicht weitergegeben, nicht veröffentlicht, ohne Kontakt keine Antwort. Nur Texte, kein neues Feld."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
from dashboard import feedback_section

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
IDS = {"feedback_text": "text.f", "feedback_send": "button.f", "feedback_report": "button.r", "share_usage": "switch.s"}
NEEDLES = {
    "de": ("freiwillig", "Rückfragen", "Antwort", "nicht weitergegeben", "nicht veröffentlicht", "Ohne Kontakt ist keine Antwort möglich"),
    "en": ("own free will", "follow-up questions", "answer", "never passed on", "never published", "Without a contact no answer is possible"),
}


class KontaktHinweisTests(unittest.TestCase):
    def test_the_feedback_card_explains_the_contact(self):
        for lang, needles in NEEDLES.items():
            text = json.dumps(feedback_section(IDS, lang), ensure_ascii=False)
            for n in needles:
                self.assertIn(n, text, lang)

    def test_the_field_of_the_action_explains_the_contact(self):
        for name, lang in (("strings.json", "en"), ("translations/en.json", "en"), ("translations/de.json", "de")):
            field = json.loads((PKG / name).read_text(encoding="utf-8"))["services"]["send_feedback"]["fields"]["contact"]
            for n in NEEDLES[lang]:
                self.assertIn(n.lower(), field["description"].lower(), name)
            self.assertIn("optional", field["name"], name)

    def test_no_new_field(self):
        fields = json.loads((PKG / "strings.json").read_text(encoding="utf-8"))["services"]["send_feedback"]["fields"]
        self.assertEqual(sorted(fields), sorted(["text", "contact", "include_setup"]))


if __name__ == "__main__":
    unittest.main()
