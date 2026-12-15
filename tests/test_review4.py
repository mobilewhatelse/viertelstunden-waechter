"""Review 4 of 0.16.1 (04.12.2026): real writes stay 'switched' on the interventions card, start-up gaps are no drops, the weather
card says 'nothing to correct' only with temperature data, the drop warning is keyed by device id. coordinator.py imports Home
Assistant, so its functions are read from the source (ast) as in test_pause_koordinator."""

from __future__ import annotations

import ast
import asyncio  # noqa: F401  (before sim: the folder of the integration has a select.py)
import logging
import unittest
from datetime import timedelta
from types import SimpleNamespace

import sim  # noqa: F401  (puts the integration folder on sys.path)
import dashboard
import dashboard_bilder as bilder
import geraete_check as gc
from engine import Action
from erreichbar import DELAY, Reach
from test_dashboard import _render
from test_pause_koordinator import T0, _fn, _node, _src

# log keys of the coordinator that are written right after a real write of a device setting (battery step-wise raise and return,
# battery reserve): they must stay "switched", not "notice"
SWITCH_KEYS = ("step_start", "step_done", "step_changed", "recharge_start", "recharge_near", "step_end", "res_end")
# messages that switch nothing: they stay notices
NOTE_KEYS = ("grid_backup_on", "grid_backup_off", "grid_differ", "wb_twice", "res_end_changed", "step_fail", "pause_end")


def _log_calls(key: str) -> list[ast.Call]:
    """Every self._log(...) call of coordinator.py whose text is self.t(key, ...)."""
    out = []
    for n in ast.walk(ast.parse(_src("coordinator.py"))):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "_log":
            for c in ast.walk(n):
                if (isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr == "t" and c.args
                        and isinstance(c.args[0], ast.Constant) and c.args[0].value == key):
                    out.append(n)
                    break
    return out


def _switched(call: ast.Call) -> bool:
    return any(k.arg == "switched" and isinstance(k.value, ast.Constant) and k.value.value is True for k in call.keywords)


class NoteMarkTests(unittest.TestCase):
    """Finding 1: every entry of kind 'log' was a notice, also the battery steps that really write a setting."""

    def setUp(self):
        ns = {"dt_util": SimpleNamespace(now=lambda: T0), "LOG_KEEP": 100, "_LOGGER": logging.getLogger("test")}
        self.fn = _fn("coordinator.py", "_log", ns)
        self.w = SimpleNamespace(log=[], counts={})

    def entry(self, *args, **kw):
        self.fn(self.w, *args, **kw)
        return self.w.log[0]

    def test_a_message_is_a_notice(self):
        self.assertTrue(self.entry(Action("", "log", None, "Netzbezug: ...", False), False)["note"])

    def test_a_real_write_logged_as_log_stays_switched(self):
        self.assertFalse(self.entry(Action("bat", "log", None, "Akku: Mindest-SOC 30 %", False), False, switched=True)["note"])

    def test_an_observed_entry_stays_observed(self):
        e = self.entry(Action("bat", "log", None, "Akku: Reserve", False), True)
        self.assertFalse(e["note"])
        self.assertTrue(e["shadow"])

    def test_a_real_action_is_no_notice(self):
        self.assertFalse(self.entry(Action("wb", "set_current", 10, "Wallbox 16 A -> 10 A", True), False)["note"])

    def test_limit_lost_and_unconfirmed_are_notices(self):
        """Review 7, K1: 'limit cannot be held' (engine: notify) and 'command not carried out' (engine: unconfirmed) switch
        nothing; they stood as 'switched'."""
        for kind, text in (("notify", "Grenze nicht zu halten: Prognose 11,2 kW"),
                           ("unconfirmed", "Wallbox: Befehl nicht umgesetzt (Ladestrom bleibt 16 A)")):
            e = self.entry(Action("" if kind == "notify" else "wb", kind, None, text), False)
            self.assertTrue(e["note"], kind)
            self.assertFalse(e["shadow"], kind)
            e = self.entry(Action("" if kind == "notify" else "wb", kind, None, text), True)   # observed stays observed
            self.assertFalse(e["note"], kind)
            self.assertTrue(e["shadow"], kind)

    def test_every_real_command_stays_switched(self):
        """Review 7, K1: only log, notify and unconfirmed are notices; every kind that writes to a device stays 'switched'
        (a repeated command after a missed check keeps the kind of the command)."""
        for kind in ("set_current", "set_phase", "set_value", "turn_off", "turn_on", "script_on", "script_off",
                     "battery_release", "battery_restore", "wb_pause", "wb_resume", "pc_switch_off", "pc_switch_on"):
            for intervention in (True, False):
                e = self.entry(Action("dev", kind, 1, f"{kind} text", intervention), False)
                self.assertFalse(e["note"], (kind, intervention))
                self.assertFalse(e["shadow"], (kind, intervention))

    def test_the_counts_do_not_change(self):
        """0.16.3: 'limit cannot be held' is no intervention in the daily counts any more (up to 0.16.2 it counted)."""
        self.w.counts = {}
        self.entry(Action("", "notify", 11.2, "Grenze nicht zu halten"), False)
        self.entry(Action("", "notify", 11.2, "Grenze nicht zu halten"), True)
        self.assertEqual(self.w.counts, {})

    def test_the_battery_writes_are_marked_switched(self):
        for key in SWITCH_KEYS:
            calls = _log_calls(key)
            self.assertTrue(calls, key)
            self.assertTrue(all(_switched(c) for c in calls), key)

    def test_the_reserve_hold_is_marked_switched(self):
        node = _node("coordinator.py", "_battery_reserve_step")
        calls = [n for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "_log"]
        self.assertEqual(sum(_switched(c) for c in calls), 1, "the real hold, not the observed one nor the failure")

    def test_messages_stay_notices(self):
        for key in NOTE_KEYS:
            calls = _log_calls(key)
            self.assertTrue(calls, key)
            self.assertFalse(any(_switched(c) for c in calls), key)


def _gaps(r: Reach, t, dev="wb", name="Wallbox", n=3):
    """`n` short gaps of one device, five minutes apart; returns the time after them."""
    for _ in range(n):
        r.step(t, {dev: (name, False)})
        r.step(t + timedelta(seconds=20), {dev: (name, True)})
        t += timedelta(minutes=5)
    return t


class StartGapTests(unittest.TestCase):
    """Finding 2: an entity is unavailable until its integration has loaded after a restart, and the mode off forgets open gaps;
    both counted as a drop for the warning of three a day. A gap counts only once the device was seen reachable in this run."""

    def test_a_gap_at_the_start_is_no_drop(self):
        r = Reach()
        r.step(T0, {"wb": ("Wallbox", False)})                      # not loaded yet
        r.step(T0 + timedelta(seconds=20), {"wb": ("Wallbox", True)})
        self.assertEqual(r.drops_today(T0), {})

    def test_after_a_load_too(self):
        r = Reach()
        r.step(T0 - timedelta(minutes=1), {"wb": ("Wallbox", True)})
        _gaps(r, T0, n=1)
        r.step(T0 + timedelta(hours=1), {"wb": ("Wallbox", True)})
        r2 = Reach.from_dict(r.to_dict(), T0 + timedelta(hours=2))
        r2.step(T0 + timedelta(hours=2), {"wb": ("Wallbox", False)})   # restart: not loaded yet
        r2.step(T0 + timedelta(hours=2, seconds=20), {"wb": ("Wallbox", True)})
        self.assertEqual(r2.drops_today(T0 + timedelta(hours=2)), {"wb": 1}, "the old count stays, the start-up gap is not added")
        _gaps(r2, T0 + timedelta(hours=3), n=1)
        self.assertEqual(r2.drops_today(T0 + timedelta(hours=3)), {"wb": 2}, "a real gap after the start counts")

    def test_after_switching_the_mode_on_again(self):
        r = Reach()
        r.step(T0, {"wb": ("Wallbox", True)})
        r.forget_open()                                              # mode off
        r.step(T0 + timedelta(hours=1), {"wb": ("Wallbox", False)})   # on again, the device still gone
        r.step(T0 + timedelta(hours=1, seconds=20), {"wb": ("Wallbox", True)})
        self.assertEqual(r.drops_today(T0 + timedelta(hours=1)), {})

    def test_real_gaps_count_as_before(self):
        r = Reach()
        r.step(T0, {"wb": ("Wallbox", True)})
        t = _gaps(r, T0 + timedelta(minutes=1))
        self.assertEqual(r.drops_today(t), {"wb": 3})

    def test_the_30_minutes_of_not_reachable_are_unchanged(self):
        r = Reach()
        r.step(T0, {"wb": ("Wallbox", False)})                      # gone from the start: no drop, but still announced
        self.assertEqual(r.step(T0 + DELAY, {"wb": ("Wallbox", False)}), [("lost", "Wallbox", T0)])
        self.assertEqual(r.drops_today(T0 + DELAY), {})


class DropKeyTests(unittest.TestCase):
    """Finding 5: the drop warning was matched by name, and the counts of a deleted device stayed until midnight."""

    def test_two_devices_with_the_same_name_are_apart(self):
        r = Reach()
        r.step(T0, {"a": ("Pumpe", True), "b": ("Pumpe", True)})
        t = _gaps(r, T0 + timedelta(minutes=1), dev="a", name="Pumpe")
        self.assertEqual(r.drops_today(t), {"a": 3})

    def test_a_deleted_device_is_forgotten(self):
        r = Reach()
        r.step(T0, {"a": ("A", True)})
        t = _gaps(r, T0 + timedelta(minutes=1), dev="a", name="A")
        r.step(t, {"b": ("B", True)})
        self.assertEqual(r.drops_today(t), {})
        self.assertNotIn("a", r.to_dict()["drops"])

    def _check(self, raw, drops):
        ns = {"KIND_VEHICLE": "vehicle", "D_KIND": "kind", "D_NAME": "name", "D_ART": "art", "gc": gc,
              "dt_util": SimpleNamespace(now=lambda: T0)}
        fn = _fn("coordinator.py", "check_devices", ns)
        w = SimpleNamespace(raw_devices=raw, share_usage=False, check_consent=lambda: False, t=SimpleNamespace(lang="de"),
                            check=SimpleNamespace(measured=lambda: {}, result={}, checked_at=None),
                            reach=SimpleNamespace(drops_today=lambda now: dict(drops)), source_rows=lambda now: [],
                            _finding_text=lambda b: "")
        return fn(w)

    def test_the_warning_goes_to_the_device_by_id(self):
        rows = self._check({"a": {"name": "Pumpe", "kind": "switch"}, "b": {"name": "Pumpe", "kind": "switch"}}, {"b": 4})
        self.assertEqual([r["status"] for r in rows], ["none", "warn"])
        self.assertEqual(len(rows), 2, "no extra row")

    def test_a_renamed_device_keeps_its_count(self):
        rows = self._check({"a": {"name": "Neu", "kind": "switch"}}, {"a": 4})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "warn")
        self.assertIn("Neu", rows[0]["found"][-1]["text"])

    def test_no_row_for_a_car_or_a_device_gone(self):
        rows = self._check({"car": {"name": "Auto", "kind": "vehicle"}}, {"car": 5, "old": 6})
        self.assertEqual(rows, [])


WX = {"configured": True, "enabled": True, "active": False, "days": 74, "temperature_now": None}


class WeatherWaitTests(unittest.TestCase):
    """Finding 3: `active` is also False when a learned curve gets no temperature (no forecast, sensor gone); then the card said
    'nothing to correct, no effect of the temperature found'. That text needs a slope of 0; a learned slope without temperature
    says that it waits for the temperature."""

    def test_graphic_with_a_slope_and_no_temperature_waits(self):
        for lang, word, wrong in (("de", "wartet auf", "kein Einfluss"), ("en", "waiting for", "no effect")):
            svg, alt = bilder.wetter({**WX, "heat_kw_per_k": 0.21, "cool_kw_per_k": 0.0}, lang)
            self.assertIn(word, svg, lang)
            self.assertIn(word, alt, lang)
            self.assertNotIn(wrong, svg + alt, lang)
            self.assertIn("74", alt)

    def test_graphic_with_a_slope_of_0_is_flat_as_before(self):
        for extra in ({}, {"heat_kw_per_k": 0.0, "cool_kw_per_k": 0.0}):
            svg, alt = bilder.wetter({**WX, **extra}, "de")
            self.assertIn("kein Einfluss", svg)
            self.assertIn("keine Korrektur nötig", alt)

    def test_text_card(self):
        for lang, word, flat in (("de", "wartet auf", "kein Einfluss"), ("en", "waiting for", "no effect")):
            md = dashboard._weather_markdown({"forecast_now": "sensor.f"}, dashboard._t(lang))
            out = _render(md, attrs={"weather": {**WX, "heat_kw_per_k": 0.21, "cool_kw_per_k": 0.0}})
            self.assertIn(word, out, lang)
            self.assertNotIn(flat, out, lang)
            out = _render(md, attrs={"weather": {**WX, "heat_kw_per_k": 0.0, "cool_kw_per_k": 0.0}})
            self.assertIn(flat, out, lang)
            out = _render(md, attrs={"weather": dict(WX)})   # an attribute from before without the slopes
            self.assertIn(flat, out, lang)


def _svc_line_calls(key: str) -> list[ast.Call]:
    """Every self._svc_line(dev_id, key, ...) call of coordinator.py."""
    return [n for n in ast.walk(ast.parse(_src("coordinator.py")))
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "_svc_line" and len(n.args) > 1
            and isinstance(n.args[1], ast.Constant) and n.args[1].value == key]


class ServiceWallboxMarkTests(unittest.TestCase):
    """Review 7, K2: a give-back of the wallbox driven by services that is sent later ('allow charging again done later') is a
    real command, like restore_done and off_script_done: it stays 'switched'. Lines that only announce or report (offline, back,
    a re-send that is still to go out, a failure) stay notices."""

    NOTES = ("svc_down", "svc_back", "svc_unpaused", "svc_failsafe", "svc_foreign", "svc_zero", "svc_moot", "svc_not_charging",
             "svc_not_taken", "svc_no_service")   # failures and give-ups go through a variable key, they pass no `switched`

    def setUp(self):
        ns = {"dt_util": SimpleNamespace(now=lambda: T0), "LOG_KEEP": 100, "_LOGGER": logging.getLogger("test")}
        real_log = _fn("coordinator.py", "_log", ns)
        line = _fn("coordinator.py", "_svc_line", {"Action": Action, "D_NAME": "name"})

        class W:
            raw_devices = {"wb": {"name": "KEBA"}}
            _log = real_log
            _svc_line = line

            def t(self, key, **kw):
                return f"{kw.get('name')}: {key}"

        self.w = W()
        self.w.log, self.w.counts = [], {}

    def test_svc_line_passes_switched_on(self):
        self.w._svc_line("wb", "svc_back")
        self.assertTrue(self.w.log[0]["note"])
        self.w._svc_line("wb", "svc_owed_done", switched=True)
        self.assertFalse(self.w.log[0]["note"])
        self.assertFalse(self.w.log[0]["shadow"])

    def test_owed_done_is_marked_switched(self):
        calls = _svc_line_calls("svc_owed_done")
        self.assertTrue(calls)
        self.assertTrue(all(_switched(c) for c in calls))

    def test_the_other_lines_stay_notices(self):
        for key in self.NOTES:
            calls = _svc_line_calls(key)
            self.assertTrue(calls, key)
            self.assertFalse(any(_switched(c) for c in calls), key)


class AnnounceIsANoteTests(unittest.TestCase):
    """Field 11.12.2026: 'Stecker Küche ist nicht erreichbar seit 08:16' stood as 'geschaltet' on the interventions card: with
    *Message on intervention* on, _announce logged the message as a notify action (counts as a switch). It is a note, the message
    is sent in addition."""

    def _announce(self, notify: bool):
        logged, sent = [], []

        class W:
            notify_intervention = notify

            def _log(self, a, shadow, switched=False):
                logged.append((a.kind, shadow, switched))

            async def _exec(self, a):
                sent.append(a.kind)

            async def _run(self, acts, execute):
                for a in acts:
                    logged.append((a.kind, not execute))

        w = W()
        fn = _fn("coordinator.py", "_announce", {"Action": Action})
        asyncio.run(fn(w, "Stecker Küche ist nicht erreichbar seit 08:16."))
        return logged, sent

    def test_logged_as_a_note_with_and_without_message(self):
        for notify in (True, False):
            logged, _ = self._announce(notify)
            self.assertEqual(logged, [("log", False, False)], notify)

    def test_message_is_still_sent(self):
        self.assertEqual(self._announce(True)[1], ["notify"])
        self.assertEqual(self._announce(False)[1], [])

    def test_stored_entry_is_a_note_with_the_real_log(self):
        """Review 7, K6: _announce with the real _log - the stored entry has `note: True`, with and without the message."""
        ns = {"dt_util": SimpleNamespace(now=lambda: T0), "LOG_KEEP": 100, "_LOGGER": logging.getLogger("test")}
        real_log = _fn("coordinator.py", "_log", ns)
        for notify in (True, False):
            sent = []

            class W:
                notify_intervention = notify
                log: list = []
                counts: dict = {}
                _log = real_log

                async def _exec(self, a):
                    sent.append(a.kind)

            w = W()
            w.log, w.counts = [], {}
            fn = _fn("coordinator.py", "_announce", {"Action": Action})
            asyncio.run(fn(w, "Stecker Küche ist wieder erreichbar."))
            self.assertEqual(len(w.log), 1, notify)
            self.assertIs(w.log[0]["note"], True, notify)
            self.assertIs(w.log[0]["shadow"], False, notify)
            self.assertEqual(w.counts, {}, notify)
            self.assertEqual(sent, ["notify"] if notify else [], notify)



if __name__ == "__main__":
    unittest.main()
