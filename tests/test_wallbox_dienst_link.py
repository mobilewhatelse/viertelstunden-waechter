"""Wallbox controlled by services (0.16.2, experimental; defaults = the `keba` integration, KEBA P20/P30): the command logic of
wallbox_dienst.py without Home Assistant.

python -m unittest discover tests

Rules (order sheet AUFTRAG_WAECHTER_0162_KEBA.md): current only via the service for the current (keba.set_current by default, never 0 A), pause and allow
again with their services (keba.disable / keba.enable); at least 10 s between two *changed* commands; while a limit is held the value is repeated for the
failsafe (default every 15 s, 0 = never); a box that is gone gets nothing, a give-back is owed and sent when it is back; a current
someone else set is never set back.
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "wallbox_dienst_under_test", Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "wallbox_dienst.py")
wd = importlib.util.module_from_spec(_spec)
sys.modules["wallbox_dienst_under_test"] = wd
_spec.loader.exec_module(wd)

T = 1_800_000_000.0   # POSIX seconds


def link(**kw):
    # review 14.12. (W1): these tests describe a sensor *set current* that shows the guard's commands (judged only then)
    k = wd.ServiceLink(kw.get("min_a", 6), kw.get("max_a", 16), kw.get("refresh", 15))
    k.mirrored = kw.get("mirrored", True)
    k.sensor_id = "sensor.set_current"   # round 2 (B2): `mirrored` belongs to this sensor (kept across a restart)
    return k


class ServiceTest(unittest.TestCase):
    def test_the_three_services(self):
        d = dict(wd.DEFAULTS)
        self.assertEqual(wd.service(d, wd.CURRENT, 10.0), ("keba", "set_current", {"current": 10}))
        self.assertEqual(wd.service(d, wd.DISABLE), ("keba", "disable", {}))
        self.assertEqual(wd.service(d, wd.ENABLE), ("keba", "enable", {}))

    def test_other_services_for_another_box(self):
        d = {"service_current": "easee.set_charger_dynamic_limit", "service_current_field": "current",
             "service_pause": "easee.pause", "service_resume": "easee.resume"}
        self.assertEqual(wd.service(d, wd.CURRENT, 8), ("easee", "set_charger_dynamic_limit", {"current": 8}))
        self.assertEqual(wd.service(d, wd.DISABLE), ("easee", "pause", {}))

    def test_without_pause_services_never_paused(self):
        self.assertIsNone(wd.service({}, wd.DISABLE))
        self.assertEqual(wd.service({}, wd.CURRENT, 7), ("keba", "set_current", {"current": 7}), "the current has a default")
        d = wd.engine_dict({"id": "k", "kind": "wallbox_service", "name": "Box", "may_pause": True})
        self.assertFalse(d["may_pause"], "a pause needs a way back")

    def test_only_plain_service_names(self):
        self.assertTrue(wd.valid_service("keba.set_current"))
        for bad in ("keba", "keba.set current", "{{ x }}.y", "Keba.Set", "a.b.c", "", None):
            self.assertFalse(wd.valid_service(bad), bad)
        self.assertIsNone(wd.service({"service_current": "kaputt"}, wd.CURRENT, 8))

    def test_engine_sees_a_wallbox_without_phase_switching(self):
        d = wd.engine_dict({"id": "k", "kind": "wallbox_service", "name": "Box", "min_current": 6, "max_current": 16, "may_pause": True,
                           **wd.DEFAULTS})
        self.assertEqual((d["kind"], d["one_phase_option"], d["may_pause"], d["pause_by_mode"]), ("wallbox", None, True, False))
        d = wd.engine_dict({"id": "k", "kind": "wallbox_service", "name": "Box", "min_current": 0, "max_current": 80})
        self.assertEqual((d["min_current"], d["max_current"], d["may_pause"]), (6, 62, False),
                         "never 0 A; keba.set_current accepts only 6 <= x < 63 (schema of the HA integration)")

    def test_clamp_never_below_minimum_never_above_maximum_never_zero(self):
        k = link(min_a=6, max_a=16)
        self.assertEqual([k.clamp(v) for v in (0, 3, 6, 9.6, 16, 32)], [6, 6, 6, 10, 16, 16])

    def test_phases_and_refresh_fields(self):
        self.assertEqual([wd.phases({"box_phases": p}) for p in (1, 2, 3, None)], [1, 2, 3, 3])
        self.assertEqual(wd.refresh_s({}), 15.0)
        self.assertEqual(wd.refresh_s({"repeat_s": 0}), 0.0, "0 = no repetition (failsafe off)")
        self.assertEqual(wd.refresh_s({"repeat_s": 2}), 5.0, "never more often than every 5 s")


class ProblemTest(unittest.TestCase):
    def test_online_off_and_unavailable(self):
        self.assertIsNone(wd.problem("on", "3500", "16", True, True))
        self.assertEqual(wd.problem("off", "0", "16", True, True), "offline")
        self.assertEqual(wd.problem("unavailable", "0", "16", True, True), "unavailable")
        self.assertEqual(wd.problem(None, "unavailable", None, False, False), "unavailable")
        self.assertEqual(wd.problem(None, "100", "unknown", False, True), "unavailable")
        self.assertIsNone(wd.problem(None, "100", None, False, False), "without online and current sensor the power decides")


class GapTest(unittest.TestCase):
    def test_changed_commands_at_least_10_s_apart(self):
        k = link()
        self.assertEqual(wd.decide(k, "set_current", 12, True, T, None, 16.0), ("send", "current", 12))
        k.sent("current", 12, True, T, 16.0)
        self.assertEqual(wd.decide(k, "set_current", 8, True, T + 4, None, 16.0), ("wait",))
        self.assertIsNone(k.next(T + 9, True, True), "nothing before 10 s")
        self.assertEqual(k.next(T + 10, True, True), ("current", 8, "queued"))

    def test_a_newer_current_replaces_a_waiting_one(self):
        k = link()
        k.sent("current", 12, True, T, 16.0)
        wd.decide(k, "set_current", 10, True, T + 2, None, 16.0)
        wd.decide(k, "set_current", 8, True, T + 3, None, 16.0)
        self.assertEqual(k.queue, [["current", 8, True]], "review 6 (W1): a waiting limit is marked as one")

    def test_a_repetition_of_the_same_value_is_no_change(self):
        k = link()
        k.sent("current", 10, True, T, 16.0)
        self.assertEqual(wd.decide(k, "set_current", 10, True, T + 1, None, 10.0), ("send", "current", 10))

    def test_enable_and_disable_count_as_changes(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        self.assertEqual(wd.decide(k, "wb_pause", None, True, T + 3, None, 6.0), ("wait",))
        self.assertEqual(k.next(T + 10, True, True), ("disable", None, "queued"))

    def test_allowing_again_a_pause_that_still_waits_drops_it(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        wd.decide(k, "wb_pause", None, True, T + 3, None, 6.0)
        self.assertEqual(wd.decide(k, "wb_resume", None, False, T + 5, None, 6.0), ("skip",))
        self.assertEqual(k.queue, [])

    def test_immediate_when_the_integration_stops(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        self.assertEqual(wd.decide(k, "set_current", 16, False, T + 1, None, 8.0, immediate=True), ("send", "current", 16))


class FailsafeTest(unittest.TestCase):
    def test_held_value_repeated_every_15_s(self):
        k = link(refresh=15)
        k.sent("current", 8, True, T, 16.0)
        self.assertIsNone(k.next(T + 14, True, True))
        self.assertEqual(k.next(T + 15, True, True), ("current", 8, "repeat"))
        k.sent("current", 8, True, T + 15, 8.0)
        self.assertEqual(k.changed_at, T, "a repetition is no change: the gap counts from the real change")
        self.assertEqual(k.next(T + 30, True, True), ("current", 8, "repeat"))

    def test_no_repetition_without_a_limit_or_with_0(self):
        k = link(refresh=15)
        k.sent("current", 16, False, T, 8.0)
        self.assertIsNone(k.next(T + 60, False, True), "released: nothing is repeated")
        k = link(refresh=0)
        k.sent("current", 8, True, T, 16.0)
        self.assertIsNone(k.next(T + 60, True, True))

    def test_held_forgotten_when_the_guard_no_longer_holds(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        self.assertIsNone(k.next(T + 20, False, True))
        self.assertIsNone(k.held)


class OfflineTest(unittest.TestCase):
    def test_reduction_while_offline_is_not_sent_and_not_owed(self):
        k = link()
        self.assertEqual(wd.decide(k, "set_current", 8, True, T, "offline", None), ("down", "offline", True))
        self.assertEqual(k.owed, [])
        self.assertEqual(wd.decide(k, "set_current", 6, True, T + 40, "offline", None), ("down", "offline", False),
                         "said once per outage, no loop")

    def test_give_back_while_offline_is_owed_and_sent_when_back(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        self.assertEqual(wd.decide(k, "set_current", 16, False, T + 60, "offline", None)[0], "down")
        self.assertEqual(k.owed, [["current", 16]])
        self.assertEqual(wd.tick(k, T + 65, False, "offline", None, False), [], "said already by decide")
        ev = wd.tick(k, T + 300, False, None, 8.0, False)
        self.assertEqual(ev, [("back", "offline"), ("send", "current", 16, "owed")])
        k.sent("current", 16, False, T + 300, 8.0)
        self.assertEqual(k.owed, [])
        self.assertEqual(wd.tick(k, T + 400, False, None, 16.0, False), [])

    def test_down_said_once_in_the_timer(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        self.assertEqual(wd.tick(k, T + 20, True, "unavailable", None, False), [("down", "unavailable")])
        self.assertEqual(wd.tick(k, T + 25, True, "unavailable", None, False), [])
        self.assertEqual(wd.tick(k, T + 30, True, "unavailable", None, False), [])

    def test_back_sends_the_held_value_again_and_judges_anew(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        wd.tick(k, T + 20, True, "offline", None, False)
        ev = wd.tick(k, T + 200, True, None, 16.0, False)
        self.assertEqual(ev, [("back", "offline"), ("send", "current", 8, "repeat")])
        k.sent("current", 8, True, T + 200, 16.0)
        self.assertFalse(k.foreign(16.0, T + 210), "the box shows its old value for a while: no foreign change")
        self.assertFalse(k.foreign(16.0, T + 260), "it did not follow (before = 16): the engine checks that, not foreign")

    def test_owed_command_not_given_up_while_the_box_is_gone(self):
        """Review 5 (W2): before, an owed give-back was dropped after an hour offline without a single try."""
        k = link()
        wd.decide(k, "set_current", 16, False, T, "offline", None)
        self.assertEqual(wd.tick(k, T + 3600, False, "offline", None, False), [])
        self.assertEqual(k.owed, [["current", 16]])

    def test_failed_give_back_retried_after_a_minute(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        out = wd.decide(k, "set_current", 16, False, T + 60, None, 8.0)
        self.assertEqual(out, ("send", "current", 16))
        wd.failed(k, "current", 16, False, T + 60)
        self.assertIsNone(k.next(T + 100, False, True), "not in a loop")
        self.assertEqual(k.next(T + 120, False, True), ("current", 16, "owed"))
        self.assertIsNone(k.next(T + 125, False, True), "the next try a minute later")

    def test_failed_reduction_is_not_owed(self):
        k = link()
        wd.failed(k, "current", 8, True, T)
        self.assertEqual(k.owed, [])

    def test_failed_repetition_waits_for_the_next_interval(self):
        """A failing repetition is not tried every 5 s (no warning loop): the next one after the repetition interval."""
        k = link()
        k.sent("current", 8, True, T, 16.0)
        self.assertEqual(k.next(T + 15, True, True), ("current", 8, "repeat"))
        wd.failed(k, "current", 8, True, T + 15)
        self.assertIsNone(k.next(T + 20, True, True))
        self.assertIsNone(k.next(T + 25, True, True))
        self.assertEqual(k.next(T + 30, True, True), ("current", 8, "repeat"))


class ForeignTest(unittest.TestCase):
    def test_someone_else_changes_the_held_current(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        self.assertFalse(k.foreign(16.0, T + 10), "within the lag the old value is normal")
        self.assertFalse(k.foreign(16.0, T + 40), "the value from before: the box did not follow")
        self.assertTrue(k.foreign(11.0, T + 40))
        self.assertFalse(k.foreign(8.0, T + 40))
        self.assertTrue(k.foreign(16.0, T + 45), "review 6: the box showed 8 A, so 16 A later is someone else")
        ev = wd.tick(k, T + 40, True, None, 11.0, False)
        self.assertEqual(ev, [("foreign",)])
        self.assertIsNone(k.held)
        self.assertIsNone(k.next(T + 60, False, True), "nothing repeated over the other value")

    def test_give_back_after_a_foreign_change_sends_nothing(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        self.assertEqual(wd.decide(k, "set_current", 16, False, T + 120, None, 13.0), ("foreign",))

    def test_not_judged_without_sensor_or_while_paused(self):
        k = link()
        k.sent("current", 8, True, T, 16.0)
        self.assertFalse(k.foreign(None, T + 100))
        self.assertEqual(wd.tick(k, T + 100, True, None, 11.0, True), [("send", "current", 8, "repeat")])

    def test_shown_current(self):
        k = link()
        self.assertEqual(k.shown(None, T), 16.0, "before any command, without sensor: the maximum")
        self.assertEqual(k.shown(13.0, T), 13.0)
        k.sent("current", 8, True, T, 13.0)
        self.assertEqual(k.shown(13.0, T + 5), 8.0, "the box shows it only after some reads")
        self.assertEqual(k.shown(8.0, T + 40), 8.0)
        self.assertEqual(k.shown(None, T + 40), 8.0)


class EnableTest(unittest.TestCase):
    def test_enable_only_after_own_disable(self):
        k = link()
        self.assertEqual(wd.decide(k, "wb_resume", None, False, T, None, 6.0), ("skip",))
        k.sent("current", 6, True, T, 16.0)
        self.assertEqual(wd.decide(k, "wb_pause", None, True, T + 20, None, 6.0), ("send", "disable", None))
        k.sent("disable", None, True, T + 20)
        self.assertTrue(k.disabled)
        self.assertEqual(wd.decide(k, "wb_resume", None, False, T + 400, None, 6.0), ("send", "enable", None))
        k.sent("enable", None, False, T + 400)
        self.assertFalse(k.disabled)

    def test_enable_owed_while_offline(self):
        k = link()
        k.sent("disable", None, True, T)
        self.assertEqual(wd.decide(k, "wb_resume", None, False, T + 400, "offline", None)[0], "down")
        self.assertEqual(k.owed, [["enable", None]])
        self.assertEqual(wd.tick(k, T + 500, False, None, 6.0, False)[-1], ("send", "enable", None, "owed"))


class StoreTest(unittest.TestCase):
    def test_owed_and_disabled_survive_a_restart(self):
        k = link()
        k.sent("disable", None, True, T)
        wd.decide(k, "set_current", 16, False, T + 20, "offline", None)
        k2 = link()
        k2.load(k.to_dict())
        self.assertTrue(k2.disabled)
        self.assertEqual(k2.owed, [["current", 16]])
        self.assertIsNone(k2.held, "a restart gives every limit back first: nothing is repeated")
        k2.load({"owed": [["rm -rf", 1], "x"], "last": "zz"})
        self.assertEqual((k2.owed, k2.last), ([], None), "nothing unreadable is taken over")


if __name__ == "__main__":
    unittest.main()
