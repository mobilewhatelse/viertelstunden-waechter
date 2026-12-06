"""Coordinator (0.16.2): the news tile (nachrichten.py, taken over from Plugwhen 0.11.0).

Own switch *News* (default on), independent of *Share anonymous data*: off = no fetch and the news gone at once; on = a plain
GET at most every 12 hours, in the background, with `waechter` as User-Agent. What is set up (wallbox, evcc, battery, pv) is
worked out here and never sent. The first showing per id is kept in the store (switch off and on, a restart or an outage never
resets it). Switched off and on again while a fetch runs: that fetch keeps nothing, and the next cycle fetches again (review B of
Plugwhen 0.11.0, N4). Runs in the Home Assistant image, found by tests/install/run_coordinator_tests.py:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/run_coordinator_tests.py
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co, nachrichten as nr  # noqa: E402

TZ = timezone(timedelta(hours=1))
T0 = datetime(2026, 12, 20, 9, 0, tzinfo=TZ)


def entry_item(**kw):
    e = {"id": "a", "until": "2027-01-15", "product": ["waechter"], "needs": ["wallbox"],
         "title": {"de": "Neu", "en": "New"}, "text": {"de": "Ein Text.", "en": "A text."}}
    e.update(kw)
    return e


def waechter(cfg=None, devices=None, share=False, pv=None):
    w = object.__new__(co.Waechter)
    w.hass = SimpleNamespace(config=SimpleNamespace(language="de"))
    w.tasks = []
    w.entry = SimpleNamespace(entry_id="w1", title="Wächter", options={},
                              async_create_background_task=lambda hass, coro, name: w.tasks.append(coro))
    w.cfg = cfg or {}
    w.raw_devices = devices if devices is not None else {"wb": {"kind": "wallbox", "name": "Wallbox"}}
    w.share_usage = share
    w.news_on = True
    w._news = {}
    w._news_busy = False
    w._news_has = set()
    w._news_gen = 0
    w.news_now = []
    w.saved = 0

    def save(*a, **k):
        w.saved += 1
    w._store = SimpleNamespace(async_delay_save=save)
    w._version = lambda: ("0.16.2", "2026.12.0")
    w._plugwhen_pv = lambda: pv
    return w


class Fetch:
    """Stands in for nachrichten.abrufen: counts the calls and answers with the given items."""

    def __init__(self, items):
        self.items, self.calls = items, []

    async def __call__(self, session, *a, **k):
        self.calls.append((session, a, k))
        return list(self.items)


def patches(fetch):
    return (mock.patch.object(co.nachrichten, "abrufen", fetch),
            mock.patch.object(co, "async_get_clientsession", lambda hass: "session"),
            mock.patch.object(co, "async_dispatcher_send", lambda *a: None))


def tick(w, now, fetch):
    """One cycle: the step, then the background fetch it started."""
    a, b, c = patches(fetch)
    with a, b, c:
        asyncio.run(w._news_step(now))
        while w.tasks:
            asyncio.run(w.tasks.pop(0))


def switch(w, on):
    with mock.patch.object(co, "async_dispatcher_send", lambda *a: None):
        w.set_news(on)


class NewsTests(unittest.TestCase):
    def test_fetched_and_shown_without_sharing(self):
        """Sharing anonymous data off: the news are still fetched (they are a switch of their own)."""
        w, f = waechter(share=False), Fetch([entry_item()])
        tick(w, T0, f)
        self.assertEqual(len(f.calls), 1)
        self.assertEqual(f.calls[0][0], "session")
        self.assertEqual(f.calls[0][1:], ((), {"agent": "waechter"}))     # the URL of the module, no parameters, own name
        self.assertEqual([n["id"] for n in w.news_now], ["a"])
        self.assertEqual(w.news_attributes()["news"][0]["title"], "Neu")
        self.assertIn("**Neu**", w.news_attributes()["news_card"])

    def test_only_entries_for_the_guard(self):
        w = waechter()
        tick(w, T0, Fetch([entry_item(product=["plugwhen"]), entry_item(id="b", product=["plugwhen", "waechter"])]))
        self.assertEqual([n["id"] for n in w.news_now], ["b"])

    def test_switch_off_no_fetch_and_gone_at_once(self):
        w, f = waechter(), Fetch([entry_item()])
        tick(w, T0, f)
        self.assertTrue(w.news_now)
        switch(w, False)
        self.assertEqual(w.news_now, [])                                 # at once, not with the next cycle
        self.assertEqual(w.news_attributes(), {"news": [], "news_card": ""})
        tick(w, T0 + timedelta(days=1), f)
        self.assertEqual(len(f.calls), 1)                                # off: no fetch
        self.assertEqual(w.news_now, [])

    def test_b_n4_entity_disabled_no_fetch(self):
        """Review B-N4 (06.12.2026): the entity *News* disabled in the entity list (not switched off): its state is never
        restored, news_on stays at the default on - but nothing is fetched and nothing shown."""
        from homeassistant.helpers import entity_registry as er

        def registry(disabled):
            ents = {"switch.wachter_nachrichten": SimpleNamespace(disabled_by="user" if disabled else None)}
            return SimpleNamespace(
                async_get_entity_id=lambda domain, platform, uid: "switch.wachter_nachrichten" if (domain, platform, uid) == (
                    "switch", co.DOMAIN, "w1_news") else None,
                async_get=lambda eid: ents.get(eid))

        w, f = waechter(), Fetch([entry_item()])
        with mock.patch.object(er, "async_get", lambda hass: registry(True)):
            tick(w, T0, f)
        self.assertEqual((f.calls, w.news_now), ([], []))
        with mock.patch.object(er, "async_get", lambda hass: registry(False)):
            tick(w, T0 + timedelta(minutes=1), f)
        self.assertEqual(len(f.calls), 1)

    def test_on_again_fetches_with_the_next_cycle(self):
        w, f = waechter(), Fetch([entry_item()])
        tick(w, T0, f)
        switch(w, False)
        switch(w, True)
        tick(w, T0 + timedelta(minutes=1), f)
        self.assertEqual(len(f.calls), 2)
        self.assertTrue(w.news_now)

    def test_off_and_on_while_a_fetch_runs(self):
        """N4 (review B of Plugwhen 0.11.0): the fetch that ran during off and on keeps nothing and sets no time, so the next
        cycle fetches again instead of waiting up to 12 hours."""
        w, f = waechter(), Fetch([entry_item()])
        a, b, c = patches(f)
        with a, b, c:
            asyncio.run(w._news_step(T0))
            self.assertEqual(len(w.tasks), 1)                            # the fetch is started, not yet done
            w.set_news(False)
            w.set_news(True)
            asyncio.run(w.tasks.pop(0))                                  # now it ends
        self.assertNotIn("at", w._news)
        self.assertEqual(w.news_now, [])
        self.assertFalse(w._news_busy)
        tick(w, T0 + timedelta(seconds=20), f)
        self.assertEqual(len(f.calls), 2)
        self.assertEqual([n["id"] for n in w.news_now], ["a"])
        self.assertIn("at", w._news)

    def test_switched_off_while_a_fetch_runs_keeps_nothing(self):
        w, f = waechter(), Fetch([entry_item()])
        a, b, c = patches(f)
        with a, b, c:
            asyncio.run(w._news_step(T0))
            w.set_news(False)
            asyncio.run(w.tasks.pop(0))
        self.assertEqual(w.news_now, [])
        self.assertNotIn("items", w._news)

    def test_at_most_every_twelve_hours_and_in_the_background(self):
        w, f = waechter(), Fetch([entry_item()])
        with mock.patch.object(co.nachrichten, "abrufen", f):
            asyncio.run(w._news_step(T0))
        self.assertEqual(len(w.tasks), 1)                               # started, not awaited by the step
        self.assertEqual(f.calls, [])
        w.tasks.pop().close()
        w._news_busy = False
        tick(w, T0, f)
        tick(w, T0 + timedelta(hours=6), f)
        self.assertEqual(len(f.calls), 1)
        tick(w, T0 + timedelta(hours=12), f)
        self.assertEqual(len(f.calls), 2)

    def test_a_failure_means_no_news_and_nothing_else(self):
        w = waechter()
        tick(w, T0, Fetch([entry_item()]))
        tick(w, T0 + timedelta(hours=13), Fetch([]))                    # abrufen answers [] for every failure
        self.assertEqual(w.news_now, [])

    def test_an_error_in_the_step_never_reaches_the_cycle(self):
        w = waechter()

        async def broken():
            raise RuntimeError("kaputt")
        w._news_needs = broken
        tick(w, T0, Fetch([entry_item()]))                               # no exception
        self.assertEqual(w.news_now, [])

    def test_needs_come_from_the_setup(self):
        self.assertEqual(asyncio.run(waechter()._news_needs()), {"wallbox"})
        self.assertEqual(asyncio.run(waechter(devices={})._news_needs()), set())
        evcc = waechter(devices={"lp": {"kind": "evcc", "name": "Ladepunkt", "evcc_url": "http://evcc:7070"}})
        self.assertEqual(asyncio.run(evcc._news_needs()), {"wallbox", "evcc"})
        self.assertEqual(asyncio.run(waechter(devices={}, cfg={co.CONF_EVCC_URL: "http://evcc:7070"})._news_needs()), {"evcc"})
        self.assertEqual(asyncio.run(waechter(devices={"b": {"kind": "battery", "name": "Akku"}})._news_needs()), {"battery"})
        self.assertEqual(asyncio.run(waechter(devices={}, pv="sensor.pv")._news_needs()), {"pv"})

    def test_battery_and_pv_from_the_energy_dashboard(self):
        w = waechter(devices={})

        async def manager(hass):
            return SimpleNamespace(data={"energy_sources": [{"type": "grid"}, {"type": "solar"}, {"type": "battery"}]})
        with mock.patch("homeassistant.components.energy.data.async_get_manager", manager):
            self.assertEqual(asyncio.run(w._news_needs()), {"pv", "battery"})

    def test_an_entry_for_pv_waits_without_pv(self):
        w, f = waechter(), Fetch([entry_item(needs=["pv"])])
        tick(w, T0, f)
        self.assertEqual(w.news_now, [])

    def test_days_kept_across_switch_off_on_restart_and_outage(self):
        w, f = waechter(), Fetch([entry_item(days=2)])
        tick(w, T0, f)
        tick(w, T0 + timedelta(days=1), f)
        self.assertTrue(w.news_now)
        stored = w._news
        self.assertEqual(stored["gesehen"]["a"]["erst"], "2026-12-20")
        switch(w, False)
        switch(w, True)
        self.assertIn("a", w._news["gesehen"])                           # off and on: the first showing stays
        q = waechter()
        q._news = co.load_news(stored)                                   # a restart: from the store
        tick(q, T0 + timedelta(days=2), Fetch([]))                       # an outage that day
        self.assertIn("a", q._news["gesehen"])
        tick(q, T0 + timedelta(days=3), f)                               # back: day 4, the 2 days are over
        self.assertEqual(q.news_now, [])

    def test_store_survives_broken_data(self):
        for raw in (None, "x", {"items": "x", "gesehen": 5}, {"at": 3}):
            with self.subTest(raw=raw):
                self.assertIsInstance(co.load_news(raw), dict)
        self.assertEqual(co.load_news({"at": "2026-12-20T09:00:00+01:00", "items": [], "gesehen": {}, "x": 1}),
                         {"at": "2026-12-20T09:00:00+01:00", "items": [], "gesehen": {}})

    def test_dashboard_never_runs_the_text_as_a_template(self):
        """The card shows the attribute; the text stays text, even one that slipped through (not possible after the check)."""
        import jinja2

        from custom_components.viertelstunden_waechter.dashboard import news_section

        card = news_section("switch.waechter_news", "de")["cards"][0]["card"]
        attrs = {"news_card": nr.karte([{"id": "x", "title": "{{ 7*7 }}", "text": "{% raw %}*fett*"}])}
        out = jinja2.Environment().from_string(card["content"]).render(state_attr=lambda e, a: attrs.get(a))
        self.assertNotIn("49", out)
        self.assertNotIn("*fett*", out)
        self.assertIn("&#123;&#123; 7&#42;7 &#125;&#125;", out)

    def test_the_switch_restores_and_defaults_on(self):
        from custom_components.viertelstunden_waechter.switch import NewsSwitch

        w = waechter()
        s = NewsSwitch(w)
        self.assertEqual(s._attr_unique_id, "w1_news")
        self.assertTrue(s.is_on)
        self.assertEqual(s.extra_state_attributes, {"news": [], "news_card": ""})


if __name__ == "__main__":
    unittest.main()
