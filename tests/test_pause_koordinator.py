"""E6 pause for some hours and E7 'device not reachable' (0.16.1) in the integration: status, texts, translations, the select, the
status attributes, the store and the cycle. coordinator.py and select.py import Home Assistant, so their functions are read from the
source (ast), as in test_wallbox_pause_setup; the whole coordinator runs in tests/install/coord_pause_guard_test.py (Docker)."""

from __future__ import annotations

import ast
import asyncio
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import sim  # noqa: F401  (puts the integration folder on sys.path)
import const
import messages
from dashboard import build_views
from engine import Action
from erreichbar import DELAY, Reach
from pause import OPTIONS, Pause, follow, until_text
from test_dashboard import IDS, _cards, _render, _view
from test_sensor_bilder import NOW, se, sensor

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
FILES = ("strings.json", "translations/de.json", "translations/en.json")
KEYS = ("pause_start", "pause_end", "pause_cancel", "r_pause", "lost", "back", "pause_follow", "pause_follow_end")
TZ = timezone(timedelta(hours=1))
T0 = datetime(2027, 1, 4, 20, 0, tzinfo=TZ)


def _src(module: str) -> str:
    return (PKG / module).read_text(encoding="utf-8")


def _node(module: str, name: str):
    tree = ast.parse(_src(module))
    return next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name)


def _fn(module: str, name: str, ns: dict):
    node = _node(module, name)
    node.decorator_list = []
    node.returns = None
    for a in node.args.args:
        a.annotation = None
    exec(compile(ast.Module(body=[node], type_ignores=[]), module, "exec"), ns)  # noqa: S102
    return ns[name]


def _code(module: str, name: str) -> str:
    return ast.get_source_segment(_src(module), _node(module, name))


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.fn = _fn("coordinator.py", "_status", {"MODE_OFF": "off", "MODE_OBSERVE": "observe", "MODE_ACTIVE": "active"})

    def status(self, mode="active", state="ok", locked=False, needed=True, paused=False, interventions=None):
        w = SimpleNamespace(mode=mode, guard=SimpleNamespace(state=state, interventions=interventions or {}))
        return self.fn(w, locked, needed, paused)

    def test_options_know_paused_behind_locked(self):
        self.assertIn("paused", const.STATUS_OPTIONS)
        self.assertEqual(const.STATUS_OPTIONS.index("paused"), const.STATUS_OPTIONS.index("locked") + 1)

    def test_pause_beats_locked_and_idle(self):
        self.assertEqual(self.status(paused=True), "paused")
        self.assertEqual(self.status(paused=True, locked=True), "paused")
        self.assertEqual(self.status(paused=True, needed=False), "paused")
        self.assertEqual(self.status(mode="observe", paused=True), "paused")

    def test_but_not_off_or_missing_readings(self):
        self.assertEqual(self.status(mode="off", paused=True), "off")
        self.assertEqual(self.status(state="no_data", paused=True), "no_data")

    def test_without_a_pause_as_before(self):
        self.assertEqual(self.status(), "ready")
        self.assertEqual(self.status(locked=True), "locked")
        self.assertEqual(self.status(needed=False), "idle")
        self.assertEqual(self.status(mode="observe"), "observing")
        self.assertEqual(self.fn(SimpleNamespace(mode="active", guard=SimpleNamespace(state="ok", interventions={})), True, True),
                         "locked", "the third argument is optional")


class TextTests(unittest.TestCase):
    def test_messages_in_both_languages_with_the_same_placeholders(self):
        for key in KEYS:
            de, en = messages.MESSAGES["de"][key], messages.MESSAGES["en"][key]
            self.assertEqual(set(re.findall(r"{(\w+)", de)), set(re.findall(r"{(\w+)", en)), key)

    def test_messages_read_well(self):
        t, e = messages.Messages("de"), messages.Messages("en")
        self.assertIn("Pause bis 22:00", t("pause_start", until="22:00"))
        self.assertIn("22:00", e("pause_start", until="22:00"))
        self.assertEqual(t("lost", name="Wallbox", since=T0), "Wallbox ist nicht erreichbar seit 20:00.")
        self.assertEqual(t("back", name="Wallbox", since=T0), "Wallbox ist wieder erreichbar (war weg seit 20:00).")
        self.assertEqual(e("lost", name="Wallbox", since=T0), "Wallbox not reachable since 20:00.")
        self.assertIn("gone since 20:00", e("back", name="Wallbox", since=T0))
        for key in ("pause_end", "pause_cancel"):
            self.assertIn("wieder wie vorher", t(key))
            self.assertIn("as before", e(key))

    def test_select_and_status_in_every_language(self):
        for f in FILES:
            s = json.loads((PKG / f).read_text(encoding="utf-8"))["entity"]
            sel = s["select"]["pause"]
            self.assertEqual(sel["name"], "Pause", f)
            self.assertEqual(set(sel["state"]), set(OPTIONS), f)
            status = s["sensor"]["status"]
            self.assertIn("paused", status["state"], f)
            self.assertEqual(set(status["state"]), set(const.STATUS_OPTIONS), f)
            for a in ("pause_until", "pause_remaining_min", "unreachable"):
                self.assertIn(a, status["state_attributes"], (f, a))

    def test_german_words(self):
        s = json.loads((PKG / "translations/de.json").read_text(encoding="utf-8"))["entity"]
        self.assertEqual(s["select"]["pause"]["state"], {"off": "Keine", "1h": "1 Stunde", "2h": "2 Stunden", "4h": "4 Stunden",
                                                         "8h": "8 Stunden", "24h": "24 Stunden"})
        self.assertEqual(s["sensor"]["status"]["state"]["paused"], "Pausiert")
        e = json.loads((PKG / "translations/en.json").read_text(encoding="utf-8"))["entity"]
        self.assertEqual(e["select"]["pause"]["state"]["off"], "None")
        self.assertEqual(e["select"]["pause"]["state"]["1h"], "1 hour")
        self.assertEqual(e["sensor"]["status"]["state"]["paused"], "Paused")

    def test_never_longer_than_a_day(self):
        self.assertEqual(max(OPTIONS.values()), 24)


class StoreTests(unittest.TestCase):
    def test_saved_and_loaded(self):
        keys = [k.value for k in next(n for n in ast.walk(_node("coordinator.py", "_data")) if isinstance(n, ast.Dict)).keys
                if isinstance(k, ast.Constant)]
        self.assertIn("pause", keys)
        self.assertIn("reach", keys)
        data = _code("coordinator.py", "_data")
        self.assertIn('"pause": self.pause.to_dict()', data)
        self.assertIn('"reach": self.reach.to_dict()', data)
        start = _code("coordinator.py", "async_start")
        self.assertIn('Pause.from_dict(data.get("pause"))', start)
        self.assertIn('Reach.from_dict(data.get("reach"), dt_util.now())', start)   # review 2: a gap counts from the load

    def test_entities_show_the_stored_pause_right_after_the_start(self):
        """The platforms are set up before the store is loaded (__init__.py): without a signal at the end of the start the select
        showed an empty pause for up to one cycle (20 s), and Plugwhen read empty attributes (install test 30.11.2026)."""
        start = _code("coordinator.py", "async_start")
        self.assertIn("async_dispatcher_send(self.hass, self.signal)", start)
        self.assertGreater(start.index("async_dispatcher_send(self.hass, self.signal)"), start.index('Pause.from_dict(data.get("pause"))'))
        init = _src("__init__.py")
        self.assertLess(init.index("async_forward_entry_setups"), init.index("await waechter.async_start()"))


class CycleTests(unittest.TestCase):
    """What _tick and the charge plan do with a pause (source), and the helpers themselves with a fake guard."""

    def test_tick_hands_back_and_keeps_the_mode(self):
        tick = _code("coordinator.py", "_tick")
        self.assertIn("paused = await self._pause_step(now)", tick)
        self.assertIn("execute = self.mode == MODE_ACTIVE and not locked and not paused", tick)
        self.assertIn('self.t("r_pause" if paused else "r_mode")', tick)
        self.assertIn("self.mode != MODE_OFF and needed and not paused,", tick)
        self.assertIn("self._status(locked, needed, paused)", tick)
        self.assertIsNone(re.search(r"self\.mode = ", tick), "the chosen mode is never changed")
        self.assertLess(tick.index("self._reach_step(now, readings)"), tick.index("locked = "))
        self.assertIn("if self.mode != MODE_OFF:\n                await self._reach_step(now, readings)", tick)

    def test_the_charge_plan_pauses_nothing_during_a_pause(self):
        self.assertIn("not self.pause.active(now)", _code("coordinator.py", "_execute_plan"))

    def _fake(self, notify=True, partner=None, coupled=True):
        ns = {"Action": Action, "D_NAME": "name", "until_text": until_text, "dt_util": SimpleNamespace(now=lambda: T0, as_local=lambda d: d), "follow": follow}
        w = SimpleNamespace(t=messages.Messages("de"), notify_intervention=notify, pause=Pause(), reach=Reach(),
                            raw_devices={"wb": {"name": "Wallbox"}, "wp": {"name": "Wärmepumpe"}},
                            lines=[], sent=[], ticks=0, saved=0, _unsub=object(), _data=dict, pause_coupled=coupled,
                            states={}, service_calls=[])
        w._partner_id = "select.plugwhen_pause" if partner else None
        if partner:
            w.states["select.plugwhen_pause"] = partner

        async def call(*a, **k):
            w.service_calls.append(a)

        w.hass = SimpleNamespace(states=SimpleNamespace(get=lambda eid: w.states.get(eid)),
                                 services=SimpleNamespace(async_call=call))
        w._pause_partner = lambda now: w._partner_id

        async def run(acts, execute):
            for a in acts:
                w.lines.append(a.text)
                if execute and a.kind == "notify":
                    w.sent.append(a.text)

        async def tick():
            w.ticks += 1

        def delay_save(fn, s):
            w.saved += 1

        async def exec_(a):   # _announce sends the message with _exec since 0.16.2 (the log line is written apart, as a note)
            if a.kind == "notify":
                w.sent.append(a.text)

        w._run, w._tick, w._exec = run, tick, exec_
        w._log = lambda a, shadow, **_: w.lines.append(a.text)
        w._store = SimpleNamespace(async_delay_save=delay_save)
        for name in ("_announce", "_pause_step", "_reach_step", "async_set_pause", "_couple_step", "pause_linked"):
            fn = _fn("coordinator.py", name, ns)
            setattr(w, name, (lambda f: lambda *a: f(w, *a))(fn))
        return w

    def test_start_and_end_by_hand(self):
        w = self._fake()
        asyncio.run(w.async_set_pause("2h"))
        self.assertTrue(w.pause.active(T0))
        self.assertEqual(w.sent, ["Pause bis 22:00: Der Wächter gibt alles zurück und greift nicht ein. "
                                  "Danach arbeitet er von selbst wieder wie vorher."])
        self.assertEqual((w.ticks, w.saved), (1, 1))
        asyncio.run(w.async_set_pause("off"))
        self.assertFalse(w.pause.active(T0))
        self.assertIn("Pause beendet", w.sent[-1])
        asyncio.run(w.async_set_pause("off"))   # nothing ran: no second message
        self.assertEqual(len(w.sent), 2)

    def test_end_by_itself_once(self):
        w = self._fake()
        asyncio.run(w.async_set_pause("1h"))
        self.assertTrue(asyncio.run(w._pause_step(T0 + timedelta(minutes=59))))
        self.assertFalse(asyncio.run(w._pause_step(T0 + timedelta(hours=1))))
        self.assertFalse(asyncio.run(w._pause_step(T0 + timedelta(hours=2))))
        self.assertEqual([s for s in w.sent if s.startswith("Pause vorbei")], ["Pause vorbei: Der Wächter arbeitet wieder wie vorher."])

    def test_messages_only_with_the_switch_the_log_always(self):
        w = self._fake(notify=False)
        asyncio.run(w.async_set_pause("4h"))
        self.assertEqual(w.sent, [])
        self.assertEqual(len(w.lines), 1)

    def test_not_reachable_once_and_back_once(self):
        w = self._fake()
        gone = {"wb": SimpleNamespace(available=False), "wp": SimpleNamespace(available=True)}
        asyncio.run(w._reach_step(T0, gone))
        asyncio.run(w._reach_step(T0 + DELAY, gone))
        asyncio.run(w._reach_step(T0 + DELAY + timedelta(minutes=5), gone))
        self.assertEqual(w.sent, ["Wallbox ist nicht erreichbar seit 20:00."])
        asyncio.run(w._reach_step(T0 + timedelta(hours=2), {"wb": SimpleNamespace(available=True), "wp": gone["wp"]}))
        self.assertEqual(w.sent[-1], "Wallbox ist wieder erreichbar (war weg seit 20:00).")
        self.assertEqual(len(w.sent), 2)

    def test_no_message_while_a_pause_runs_only_the_log(self):
        """Review fund 4 (02.12.2026): unplugging a device during a pause sent a push; now only the log line."""
        w = self._fake()
        asyncio.run(w.async_set_pause("4h"))
        w.sent.clear()
        w.lines.clear()
        gone = {"wb": SimpleNamespace(available=False), "wp": SimpleNamespace(available=True)}
        asyncio.run(w._reach_step(T0 + timedelta(minutes=1), gone))
        asyncio.run(w._reach_step(T0 + DELAY + timedelta(minutes=1), gone))
        self.assertEqual(w.sent, [])
        self.assertEqual(w.lines, ["Wallbox ist nicht erreichbar seit 20:01."])
        self.assertEqual(w.reach.names(), ["Wallbox"], "the status still shows it")
        asyncio.run(w._reach_step(T0 + timedelta(hours=1), {"wb": SimpleNamespace(available=True), "wp": gone["wp"]}))
        self.assertEqual(w.sent, [])
        self.assertIn("wieder erreichbar", w.lines[-1])

    def test_a_gap_from_before_the_mode_off_is_not_announced_after_switching_on(self):
        """Review fund 3: the mode off stops Reach; an old open gap must not be announced at once after switching on again."""
        r = Reach()
        r.step(T0, {"wb": ("Wallbox", False)})
        r.forget_open()   # what the cycle does in the mode off
        out = r.step(T0 + timedelta(hours=3), {"wb": ("Wallbox", False)})
        self.assertEqual(out, [])
        self.assertEqual(r.step(T0 + timedelta(hours=3) + DELAY, {"wb": ("Wallbox", False)}),
                         [("lost", "Wallbox", T0 + timedelta(hours=3))])

    def test_the_mode_off_forgets_open_gaps_but_not_announced_ones(self):
        r = Reach()
        r.step(T0, {"a": ("A", False), "b": ("B", False)})
        r.step(T0 + DELAY, {"a": ("A", False), "b": ("B", True)})   # a announced, b back
        r.step(T0 + DELAY, {"a": ("A", False), "c": ("C", False)})
        r.forget_open()
        self.assertEqual(r.names(), ["A"])
        self.assertNotIn("c", r.gone)

    def test_the_cycle_forgets_open_gaps_in_the_mode_off(self):
        tick = _code("coordinator.py", "_tick")
        self.assertIn("else:\n                self.reach.forget_open()", tick)

    def test_end_of_a_reserve_or_step_in_a_pause_says_pause(self):
        """Review fund 5: the reason was 'mode changed' although only a pause started."""
        w = self._fake()
        reason = _fn("coordinator.py", "_off_reason", {})
        asyncio.run(w.async_set_pause("2h"))
        self.assertEqual(reason(SimpleNamespace(t=w.t, pause=w.pause), T0), w.t("r_pause"))
        self.assertEqual(reason(SimpleNamespace(t=w.t, pause=Pause()), T0), w.t("r_mode"))
        self.assertIn("self._off_reason(now)", _code("coordinator.py", "_battery_step"))
        self.assertIn("self._off_reason(now)", _code("coordinator.py", "_battery_reserve_step"))

    def test_the_day_is_shown_when_the_pause_does_not_end_today(self):
        """Review fund 8: a pause of 24 h read 'bis 20:00' like 'already over'."""
        w = self._fake()
        asyncio.run(w.async_set_pause("24h"))
        self.assertIn("Pause bis 05.01. 20:00:", w.sent[0])
        w = self._fake()
        asyncio.run(w.async_set_pause("2h"))
        self.assertIn("Pause bis 22:00:", w.sent[0])
        self.assertEqual(until_text(T0 + timedelta(hours=5), T0), "05.01. 01:00")


def _partner(until=None, set_at=None, source="hand", option="off"):
    return SimpleNamespace(state=option, attributes={"pause_until": until and until.isoformat(),
                                                     "pause_set_at": set_at and set_at.isoformat(), "pause_source": source})


class CouplingTests(CycleTests):
    """The coupling with Plugwhen (0.16.1): read only, the last input wins, a message only on the side of the input."""

    def test_follows_a_later_input_of_plugwhen_without_a_message(self):
        w = self._fake(partner=_partner(T0 + timedelta(hours=2), T0, option="2h"))
        w._couple_step(T0 + timedelta(seconds=10))
        self.assertTrue(w.pause.active(T0 + timedelta(hours=1)))
        self.assertEqual((w.pause.until, w.pause.set_at, w.pause.source, w.pause.option),
                         (T0 + timedelta(hours=2), T0, "partner", "2h"))
        self.assertEqual(w.sent, [], "no push on the following side")
        self.assertEqual(w.lines, ["Pause aus Plugwhen übernommen: bis 22:00. Der Wächter gibt alles zurück und greift nicht ein."])
        self.assertEqual(w.saved, 1)
        w._couple_step(T0 + timedelta(seconds=20))   # the same input again: nothing (no echo)
        self.assertEqual(len(w.lines), 1)
        self.assertEqual(w.service_calls, [], "never a service at the partner")

    def test_an_old_expired_pause_of_plugwhen_is_taken_but_not_logged(self):
        """Review fund 7: 'taken over until 14:00' and at once 'pause over' for a pause that ended long ago."""
        w = self._fake(partner=_partner(T0 - timedelta(hours=5), T0 - timedelta(hours=8), option="2h"))
        w._couple_step(T0)
        self.assertEqual(w.pause.set_at, T0 - timedelta(hours=8), "taken, so that set_at is equal")
        self.assertEqual(w.pause.source, "partner")
        self.assertFalse(w.pause.active(T0))
        self.assertEqual(w.lines, [])
        self.assertEqual(w.saved, 1)

    def test_end_by_itself_only_in_the_log_when_followed(self):
        w = self._fake(partner=_partner(T0 + timedelta(hours=1), T0, option="1h"))
        w._couple_step(T0)
        self.assertFalse(asyncio.run(w._pause_step(T0 + timedelta(hours=1))))
        self.assertEqual(w.sent, [])
        self.assertEqual(w.lines[-1], "Pause vorbei: Der Wächter arbeitet wieder wie vorher.")

    def test_partner_ends_the_pause(self):
        w = self._fake()
        asyncio.run(w.async_set_pause("4h"))
        w.states["select.plugwhen_pause"] = _partner(None, T0 + timedelta(minutes=30))
        w._partner_id = "select.plugwhen_pause"
        w._couple_step(T0 + timedelta(minutes=31))
        self.assertFalse(w.pause.active(T0 + timedelta(minutes=31)))
        self.assertEqual((w.pause.set_at, w.pause.source), (T0 + timedelta(minutes=30), "partner"))
        self.assertEqual(len(w.sent), 1, "only the own start was pushed")
        self.assertEqual(w.lines[-1], "Pause in Plugwhen beendet: Der Wächter arbeitet wieder wie vorher.")

    def test_another_length_in_plugwhen_is_taken_over(self):
        w = self._fake()
        asyncio.run(w.async_set_pause("8h"))
        w.states["select.plugwhen_pause"] = _partner(T0 + timedelta(hours=1, minutes=5), T0 + timedelta(minutes=5), option="1h")
        w._partner_id = "select.plugwhen_pause"
        w._couple_step(T0 + timedelta(minutes=6))
        self.assertEqual((w.pause.until, w.pause.option), (T0 + timedelta(hours=1, minutes=5), "1h"))

    def test_an_earlier_input_of_plugwhen_changes_nothing(self):
        w = self._fake()
        asyncio.run(w.async_set_pause("2h"))
        w.states["select.plugwhen_pause"] = _partner(T0 + timedelta(hours=8), T0 - timedelta(hours=1), option="8h")
        w._partner_id = "select.plugwhen_pause"
        w._couple_step(T0)
        self.assertEqual((w.pause.until, w.pause.source), (T0 + timedelta(hours=2), "hand"))

    def test_switch_off_or_no_partner_nothing(self):
        w = self._fake(partner=_partner(T0 + timedelta(hours=2), T0), coupled=False)
        w._couple_step(T0)
        self.assertFalse(w.pause.active(T0))
        self.assertFalse(w.pause_linked())
        w = self._fake()
        w._couple_step(T0)
        self.assertEqual((w.pause.until, w.pause.set_at, w.lines), (None, None, []))
        self.assertFalse(w.pause_linked())
        w = self._fake(partner=_partner(T0 + timedelta(hours=2), T0))
        self.assertTrue(w.pause_linked())

    def test_partner_without_state_or_with_broken_attributes(self):
        w = self._fake(partner=_partner(T0 + timedelta(hours=2), T0))
        w.states.clear()
        w._couple_step(T0)
        w.states["select.plugwhen_pause"] = SimpleNamespace(state="unavailable", attributes={"pause_set_at": "kaputt"})
        w._couple_step(T0)
        self.assertEqual((w.pause.until, w.lines), (None, []))

    def test_own_input_is_hand_and_pushed(self):
        w = self._fake(partner=_partner(None, T0 - timedelta(hours=3)))
        asyncio.run(w.async_set_pause("1h"))
        self.assertEqual(w.pause.source, "hand")
        self.assertEqual(len(w.sent), 1)
        w._couple_step(T0)   # the partner is older: it stays
        self.assertTrue(w.pause.active(T0))

    def test_restart_keeps_the_followed_state(self):
        w = self._fake(partner=_partner(T0 + timedelta(hours=2), T0))
        w._couple_step(T0)
        again = Pause.from_dict(w.pause.to_dict())
        self.assertEqual((again.until, again.set_at, again.source), (T0 + timedelta(hours=2), T0, "partner"))

    def test_wired_into_the_cycle_the_store_and_the_stop(self):
        tick = _code("coordinator.py", "_tick")
        self.assertLess(tick.index("self._couple_step(now)"), tick.index("await self._pause_step(now)"))
        self.assertIn("self._partner_forget()", _code("coordinator.py", "async_stop"))
        self.assertIn("self._partner_unsub()", _code("coordinator.py", "_partner_forget"))
        finder = _code("coordinator.py", "_pause_partner")
        self.assertIn("find_partner(", finder)
        self.assertIn("async_track_state_change_event(", finder)
        self.assertIn("async_entries_for_config_entry", finder)
        for name in ("_couple_step", "_pause_partner", "_partner_changed"):
            self.assertNotIn("services.async_call", _code("coordinator.py", name), "the partner is only read")
            self.assertNotIn("_call(", _code("coordinator.py", name))


class SelectTests(unittest.TestCase):
    def test_select_entity(self):
        cls = _node("select.py", "PauseSelect")
        bases = [ast.unparse(b) for b in cls.bases]
        self.assertNotIn("RestoreEntity", bases, "the end of the pause is in the guard's store")
        code = _code("select.py", "PauseSelect")
        self.assertIn('super().__init__(w, "pause")', code)
        self.assertIn("_attr_options = list(PAUSE_OPTIONS)", code)
        self.assertIn("return self.waechter.pause.option", code)
        self.assertIn("await self.waechter.async_set_pause(option)", code)
        self.assertIn("PauseSelect(w)", _code("select.py", "async_setup_entry"))
        self.assertIn("from .pause import OPTIONS as PAUSE_OPTIONS", _src("select.py"))

    def test_attributes_are_the_interface(self):
        cls = _node("select.py", "PauseSelect")
        prop = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "extra_state_attributes")
        prop.decorator_list = []
        prop.returns = None
        ns = {}
        exec(compile(ast.Module(body=[prop], type_ignores=[]), "select.py", "exec"), ns)  # noqa: S102
        p = Pause()
        self.assertEqual(ns["extra_state_attributes"](SimpleNamespace(waechter=SimpleNamespace(pause=p))),
                         {"pause_until": None, "pause_set_at": None, "pause_source": None})
        p.start(T0, "2h")
        self.assertEqual(ns["extra_state_attributes"](SimpleNamespace(waechter=SimpleNamespace(pause=p))),
                         {"pause_until": (T0 + timedelta(hours=2)).isoformat(), "pause_set_at": T0.isoformat(), "pause_source": "hand"})


def _status_guard(pause: Pause, reach: Reach, linked: bool = False):
    return SimpleNamespace(
        mode="active", pause=pause, reach=reach, intervention_names=lambda: [], paused_names=lambda: [], pause_linked=lambda: linked,
        log_lines=lambda n, today_only=False: [], guard=SimpleNamespace(values={}), limit_info=lambda now: {},
        notify_hint=lambda: None, grid_age=None, grid_stale=False, grid_source=None, grid_evcc_kw=None, sources_differ=False,
        wallbox_twice=None, configuration=lambda: {}, precaution_info=lambda: [])


class StatusAttributeTests(unittest.TestCase):
    def test_only_while_there_is_something(self):
        a = sensor(se.StatusSensor, _status_guard(Pause(), Reach())).extra_state_attributes
        for k in ("pause_until", "pause_remaining_min", "unreachable"):
            self.assertNotIn(k, a)

    def test_pause_and_unreachable(self):
        p, r = Pause(), Reach()
        p.start(NOW - timedelta(minutes=30), "2h")
        r.step(NOW - DELAY, {"wb": ("Wallbox", False)})
        r.step(NOW, {"wb": ("Wallbox", False)})
        a = sensor(se.StatusSensor, _status_guard(p, r)).extra_state_attributes
        self.assertEqual(a["pause_until"], (NOW + timedelta(minutes=90)).isoformat())
        self.assertEqual(a["pause_remaining_min"], 90)
        self.assertEqual(a["unreachable"], ["Wallbox"])

    def test_linked_only_with_a_running_pause_and_a_partner(self):
        p = Pause()
        self.assertNotIn("pause_linked", sensor(se.StatusSensor, _status_guard(p, Reach(), True)).extra_state_attributes)
        p.start(NOW - timedelta(minutes=30), "2h")
        self.assertNotIn("pause_linked", sensor(se.StatusSensor, _status_guard(p, Reach(), False)).extra_state_attributes)
        self.assertIs(sensor(se.StatusSensor, _status_guard(p, Reach(), True)).extra_state_attributes["pause_linked"], True)

    def test_not_recorded(self):
        for k in ("pause_until", "pause_remaining_min", "unreachable", "pause_linked"):
            self.assertIn(k, se.StatusSensor._unrecorded_attributes)


class CouplingSwitchTests(unittest.TestCase):
    """The switch *Link pause with Plugwhen* (0.16.1): restored, default on, in every language, on the dashboard."""

    def test_switch_default_on_and_restored(self):
        code = _code("switch.py", "async_setup_entry")
        self.assertIn('FeatureSwitch(w, "pause_coupled", "pause_coupled", ', code)
        self.assertIn("RestoreEntity", [ast.unparse(b) for b in _node("switch.py", "FeatureSwitch").bases])
        self.assertIn("self.pause_coupled = True", _code("coordinator.py", "__init__"))

    def test_names(self):
        names = {f: json.loads((PKG / f).read_text(encoding="utf-8"))["entity"]["switch"]["pause_coupled"]["name"] for f in FILES}
        self.assertEqual(names, {"strings.json": "Link pause with Plugwhen", "translations/de.json": "Pause mit Plugwhen koppeln",
                                 "translations/en.json": "Link pause with Plugwhen"})

    def test_select_and_status_attributes_named_in_every_language(self):
        for f in FILES:
            e = json.loads((PKG / f).read_text(encoding="utf-8"))["entity"]
            attrs = e["select"]["pause"]["state_attributes"]
            self.assertEqual(set(attrs), {"pause_until", "pause_set_at", "pause_source"}, f)
            self.assertEqual(set(attrs["pause_source"]["state"]), {"hand", "partner"}, f)
            self.assertIn("pause_linked", e["sensor"]["status"]["state_attributes"], f)

    def test_entity_key(self):
        from dashboard import ENTITY_KEYS

        self.assertEqual(ENTITY_KEYS["pause_coupled"], "switch")


class DashboardTests(unittest.TestCase):
    def test_select_under_the_settings_right_after_the_mode(self):
        settings = [c.get("entity") for c in _cards([_view(build_views(IDS, "de"), "waechter")])]
        self.assertEqual(settings.index(IDS["pause"]), settings.index(IDS["mode"]) + 1)
        self.assertEqual(settings.index(IDS["pause_coupled"]), settings.index(IDS["pause"]) + 1, "the switch right below the pause")

    def test_switch_shown_with_its_name_and_not_without_plugwhen(self):
        for lang, name in (("de", "Pause mit Plugwhen koppeln"), ("en", "Link pause with Plugwhen")):
            cards = _cards([_view(build_views(IDS, lang), "waechter")])
            card = next(c for c in cards if c.get("entity") == IDS["pause_coupled"])
            self.assertEqual(card.get("name"), name, lang)
            self.assertNotIn(IDS["pause_coupled"], json.dumps(build_views(IDS, lang, plugwhen=False)), "Plugwhen known not to be there")
            self.assertIn(IDS["pause_coupled"], json.dumps(build_views(IDS, lang, plugwhen=True)))

    def test_line_at_the_same_time_in_plugwhen(self):
        for lang, line, plain in (("de", "Pause bis** 22:00, gleichzeitig in Plugwhen", "Pause bis** 22:00"),
                                  ("en", "Paused until** 22:00, at the same time in Plugwhen", "Paused until** 22:00")):
            now = next(c for c in _cards([_view(build_views(IDS, lang), "heute")])
                       if c.get("type") == "markdown" and "set hl" in c.get("content", ""))
            linked = _render(now["content"], "paused", {"pause_until": "2026-11-27T22:00:00+00:00", "pause_linked": True})
            self.assertIn(line, linked, lang)
            alone = _render(now["content"], "paused", {"pause_until": "2026-11-27T22:00:00+00:00"})
            self.assertIn(plain, alone, lang)
            self.assertNotIn("Plugwhen", alone.split(plain)[1].split("\n")[0], lang)
            self.assertNotIn("Plugwhen", _render(now["content"], "ready", {"pause_linked": True}), lang)
        self.assertNotIn(IDS["pause"], json.dumps(_view(build_views(IDS, "de"), "heute")), "no new card on Today")

    def test_headline_end_and_unreachable(self):
        for lang, head, until, gone in (("de", "## Pause: der Wächter greift nicht ein", "Pause bis** 22:00", "Nicht erreichbar:** Wallbox"),
                                        ("en", "## Paused: the guard does not intervene", "Paused until** 22:00", "Not reachable:** Wallbox")):
            now = next(c for c in _cards([_view(build_views(IDS, lang), "heute")])
                       if c.get("type") == "markdown" and "set hl" in c.get("content", ""))
            out = _render(now["content"], "paused", {"pause_until": "2026-11-27T22:00:00+00:00", "unreachable": ["Wallbox"]})
            self.assertIn(head, out, lang)
            self.assertIn(until, out, lang)
            self.assertIn(gone, out, lang)
            later = _render(now["content"], "paused", {"pause_until": "2026-11-28T14:00:00+00:00"})
            self.assertIn(until.split("**")[0] + "** 28.11. 14:00", later, lang)   # review fund 8: not today, so the day too
            plain = _render(now["content"], "ready", {})
            self.assertNotIn(until.split("**")[0], plain, lang)
            self.assertNotIn(gone.split(":**")[0], plain, lang)


if __name__ == "__main__":
    unittest.main()
