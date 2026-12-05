"""Dashboard (0.16.2): the news card on Today (only when there is something), the switch *News* in the settings, DE/EN.

The server's text is shown as an attribute: never evaluated as a template, and (nachrichten.sicher) never Markdown or HTML."""

from __future__ import annotations

import asyncio  # noqa: F401  (before sim: the folder of the integration has a select.py)
import json
import unittest
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
import nachrichten as nr
from dashboard import ENTITY_KEYS, build_views, news_section

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
IDS = {k: f"{d}.guard_{k}" for k, d in ENTITY_KEYS.items()}
NEWS = IDS["news"]


def cards(node):
    out = []

    def walk(x):
        if isinstance(x, dict):
            if "type" in x:
                out.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(node)
    return out


def render(content: str, attrs: dict | None) -> str:
    try:
        import jinja2
    except ImportError:   # python:3.13-slim without jinja2: the structure tests still run
        raise unittest.SkipTest("jinja2 missing")

    return jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(content).render(
        state_attr=lambda e, a: (attrs or {}).get(a))


class NewsDashboardTests(unittest.TestCase):
    def test_entity_list(self):
        self.assertEqual(ENTITY_KEYS["news"], "switch")

    def test_card_on_today_only_while_on(self):
        for lang, head in (("de", "Neuigkeiten"), ("en", "News")):
            today = build_views(IDS, lang)[0]["sections"]
            found = [s for s in today if NEWS in json.dumps(s)]
            self.assertEqual(len(found), 1)
            cond = found[0]["cards"][0]
            self.assertEqual(cond["type"], "conditional")
            self.assertEqual(cond["conditions"], [{"condition": "state", "entity": NEWS, "state": "on"}])
            md = cond["card"]
            self.assertEqual((md["type"], md["show_empty"]), ("markdown", False))
            self.assertIn(f"state_attr('{NEWS}', 'news_card')", md["content"])
            self.assertIn(head, md["content"])

    def test_right_below_what_is_going_on(self):
        today = build_views(IDS, "de")[0]["sections"]
        self.assertIn("_status", json.dumps(today[0]))          # first: what is going on now
        self.assertIn(NEWS, json.dumps(today[1]))               # then the news (hidden while there are none)

    def test_empty_without_news(self):
        md = news_section(NEWS, "de")["cards"][0]["card"]["content"]
        self.assertEqual(render(md, {}).strip(), "")
        self.assertEqual(render(md, {"news_card": ""}).strip(), "")
        self.assertEqual(render(md, None).strip(), "")

    def test_shows_the_card_text(self):
        md = news_section(NEWS, "en")["cards"][0]["card"]["content"]
        out = render(md, {"news_card": nr.karte([{"id": "a", "title": "New", "text": "Hello."}])})
        self.assertIn("**New**", out)
        self.assertIn("Hello&#46;", out)

    def test_server_text_is_never_a_template(self):
        """Even an attribute holding template code (impossible after the check) is only text in the output."""
        md = news_section(NEWS, "de")["cards"][0]["card"]["content"]
        out = render(md, {"news_card": "{{ 7*7 }} {% if true %}JA{% endif %}"})
        self.assertIn("{{ 7*7 }}", out)
        self.assertNotIn("49", out)
        self.assertIn("{% if true %}JA{% endif %}", out)

    def test_server_text_is_never_markdown_or_html(self):
        md = news_section(NEWS, "de")["cards"][0]["card"]["content"]
        out = render(md, {"news_card": nr.karte([{"id": "a", "title": "# Groß", "text": "*fett* _k_ ~~d~~ | t | a@b.de &amp; 1. x"}])})
        body = out.split("**", 2)[-1]   # after our own bold title
        for ch in "#*_~|@&.":
            self.assertNotIn(ch, body.replace("&#", "").replace(";", ""), ch)

    def test_switch_in_the_settings(self):
        for lang, name in (("de", "Nachrichten"), ("en", "News")):
            settings = cards(build_views(IDS, lang)[2])
            rows = [e for c in settings if c["type"] == "entities" for e in c["entities"] if e.get("entity") == NEWS]
            self.assertEqual([r["name"] for r in rows], [name])

    def test_ids_without_the_news_switch_still_build(self):
        """A caller with the ids of before (no `news`): no card, no switch, no error."""
        text = json.dumps(build_views({k: v for k, v in IDS.items() if k != "news"}, "de"))
        self.assertNotIn("news_card", text)
        self.assertNotIn("guard_news", text)

    def test_du_form(self):
        de = json.dumps(news_section(NEWS, "de"), ensure_ascii=False)
        for word in (" Sie ", " Ihre ", " Ihnen "):
            self.assertNotIn(word, de)


class NewsEntityTests(unittest.TestCase):
    FILES = {"strings": PKG / "strings.json", "en": PKG / "translations" / "en.json", "de": PKG / "translations" / "de.json"}

    def test_names(self):
        names = {n: json.loads(p.read_text(encoding="utf-8"))["entity"]["switch"]["news"]["name"] for n, p in self.FILES.items()}
        self.assertEqual(names, {"strings": "News", "en": "News", "de": "Nachrichten"})

    def test_switch_keeps_the_texts_out_of_the_database(self):
        src = (PKG / "switch.py").read_text(encoding="utf-8")
        self.assertIn("NewsSwitch(w)", src)
        self.assertIn('_unrecorded_attributes = frozenset({"news", "news_card"})', src)
        self.assertIn("news_attributes()", src)


if __name__ == "__main__":
    unittest.main()
