"""Wallbox controlled by services (0.16.2, experimental): the findings of review 6 (REVIEW6_WAECHTER_0162_KEBA.md), each first as a
test that shows it, then fixed. Pure wallbox_dienst.py plus the decision engine; the coordinator: tests/install/coord_wallbox_dienst_test.py.

python -m unittest discover tests

W1  a lowering that waits at a stop is never sent after the release (nor owed as a "release")
W2  no lasting fight with an automation that sets a lower current: a repetition does not extend the lag, the fall-back is taken once
    per intervention, the failsafe sensor alone is no proof
M1  a three-phase car that charges with little power is not taken for a one-phase car; a pause is resumed on the phases set
M2  after "someone else" the device rests (no back and forth with many commands)
M3  enable without an online sensor: checked at the charging state, sent again until it shows (then given up with a notification)
K1  an old owed release never overrides a newer lowering
K2  checks and owed currents do not outlive a long outage
K10 the line "not taken" also while other attempts run
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import timedelta
from pathlib import Path

from sim import START, engine

_spec = importlib.util.spec_from_file_location(
    "wallbox_dienst_r6_under_test", Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "wallbox_dienst.py")
wd = importlib.util.module_from_spec(_spec)
sys.modules["wallbox_dienst_r6_under_test"] = wd
_spec.loader.exec_module(wd)

T = 1_800_000_000.0


def link(**kw):
    # review 14.12. (W1): these tests describe a sensor *set current* that shows the guard's commands (judged only then)
    k = wd.ServiceLink(kw.get("min_a", 6), kw.get("max_a", 16), kw.get("refresh", 15), kw.get("fallback_a", 0))
    k.mirrored = kw.get("mirrored", True)
    k.sensor_id = "sensor.set_current"   # round 2 (B2): `mirrored` belongs to this sensor (kept across a restart)
    return k


def sends(events):
    return [e[1:3] for e in events if e[0] == "send"]


# ---------------------------------------------------------------- W1


class WaitingLoweringAtStopTest(unittest.TestCase):
    def lowered_with_a_waiting_step(self):
        k = link()
        self.assertEqual(wd.decide(k, "set_current", 10, True, T, None, 16.0), ("send", "current", 10))
        k.sent("current", 10, True, T, 16.0)
        self.assertEqual(wd.decide(k, "set_current", 8, True, T + 5, None, 16.0), ("wait",), "the next step waits for the gap")
        return k

    def test_release_then_flush_sends_nothing_lower(self):
        """The scenario of the review: release_all (immediate) gives 16 A back, then _svc_flush. Before, the waiting 8 A became
        owed and went out after the release: the box stayed throttled."""
        k = self.lowered_with_a_waiting_step()
        self.assertEqual(wd.decide(k, "set_current", 16, False, T + 7, None, 16.0, immediate=True), ("send", "current", 16))
        k.sent("current", 16, False, T + 7, 16.0)
        k.flush(T + 7)
        self.assertEqual(k.queue, [])
        self.assertFalse([o for o in k.owed if o[0] == "current" and o[1] < 16], k.owed)
        for s in range(5, 120, 5):
            for e in wd.tick(k, T + 7 + s, False, None, 16.0, False):
                self.assertFalse(e[0] == "send" and e[1] == "current" and e[2] < 16, e)

    def test_box_offline_at_the_stop_keeps_the_release(self):
        """Offline at the stop: the release (16 A) is owed; the waiting lowering must not replace it."""
        k = self.lowered_with_a_waiting_step()
        self.assertEqual(wd.decide(k, "set_current", 16, False, T + 7, "offline", None, immediate=True)[0], "down")
        k.flush(T + 7)
        self.assertEqual(k.owed, [["current", 16]])
        k2 = link()
        k2.load(k.to_dict(), T + 60)
        self.assertIn(("current", 16), sends(wd.tick(k2, T + 60, False, None, 10.0, False)))

    def test_a_sent_current_drops_a_waiting_one(self):
        k = self.lowered_with_a_waiting_step()
        k.sent("current", 16, False, T + 7, 16.0)
        self.assertEqual([q for q in k.queue if q[0] == "current"], [])

    def test_owing_a_release_drops_a_waiting_lowering(self):
        k = self.lowered_with_a_waiting_step()
        wd.decide(k, "set_current", 16, False, T + 7, "offline", None)
        self.assertEqual([q for q in k.queue if q[0] == "current"], [], "else the old step goes out first and the release is lost")

    def test_a_waiting_release_is_still_owed_at_a_stop(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        self.assertEqual(wd.decide(k, "set_current", 16, False, T + 3, None, 6.0), ("wait",))
        k.flush(T + 4)
        self.assertEqual(k.owed, [["current", 16]])


# ---------------------------------------------------------------- W2


def fight(k, start, seconds, sensor_a):
    """An automation sets `sensor_a` again right after each command of the guard (the sensor never shows the guard's value).
    Returns (currents sent, foreign seen)."""
    holding, sent, foreign = True, [], False
    for s in range(0, seconds, 5):
        now = start + s
        for e in wd.tick(k, now, holding, None, sensor_a, False):
            if e[0] == "foreign":
                foreign, holding = True, False
            if e[0] == "send" and e[1] == "current":
                sent.append(e[2])
                k.sent("current", e[2], holding and e[3] in ("queued", "repeat"), now, sensor_a)
    return sent, foreign


class FightTest(unittest.TestCase):
    def held(self, **kw):
        k = link(**kw)
        k.sent("current", 10, True, T, 16.0)
        k.sent("current", 10, True, T + 40, 10.0)   # the box showed it
        return k

    def test_failsafe_sensor_on_automation_sets_8(self):
        k = self.held()
        k.failsafe_on = True
        sent, foreign = fight(k, T + 45, 300, 8.0)
        self.assertTrue(foreign, "the guard lets go")
        self.assertLessEqual(len(sent), 2, sent)

    def test_fallback_current_equal_to_the_automation(self):
        k = self.held(fallback_a=8)
        sent, foreign = fight(k, T + 45, 300, 8.0)
        self.assertTrue(foreign)
        self.assertLessEqual(len(sent), 3, sent)

    def test_failed_repetition_then_automation(self):
        k = self.held()
        k.fail_noted = True
        sent, foreign = fight(k, T + 45, 300, 8.0)
        self.assertTrue(foreign)
        self.assertLessEqual(len(sent), 3, sent)

    def test_repetition_does_not_extend_the_lag(self):
        k = link()
        k.sent("current", 10, True, T, 16.0)
        k.sent("current", 10, True, T + 15, 16.0)
        k.sent("current", 10, True, T + 30, 16.0)
        self.assertFalse(k._in_lag(T + 31), "the box had 30 s: a repetition of the same value is no change")

    def test_a_real_fall_back_still_sent_once_then_let_go(self):
        k = self.held(fallback_a=6)
        ev = wd.tick(k, T + 60, True, None, 6.0, False)
        self.assertIn(("failsafe", 6.0), ev)
        k.sent("current", 10, True, T + 60, 6.0)
        for e in wd.tick(k, T + 92, True, None, 10.0, False):   # shown again
            self.assertEqual(e[0], "send", e)
            k.sent(e[1], e[2], True, T + 92, 10.0)
        ev = wd.tick(k, T + 120, True, None, 6.0, False)
        self.assertIn(("foreign",), ev, "a second fall-back in the same intervention counts as someone else")
        self.assertNotIn(("failsafe", 6.0), ev)

    def test_fall_back_again_in_a_new_intervention(self):
        k = self.held(fallback_a=6)
        wd.tick(k, T + 60, True, None, 6.0, False)
        k.sent("current", 10, True, T + 60, 6.0)
        k.next(T + 100, False, True)               # the intervention ended
        k.sent("current", 10, True, T + 200, 16.0)
        k.sent("current", 10, True, T + 240, 10.0)
        self.assertIn(("failsafe", 6.0), wd.tick(k, T + 260, True, None, 6.0, False))

    def test_failsafe_sensor_off_never_a_fall_back(self):
        k = self.held(fallback_a=6)
        k.failsafe_on = False
        self.assertIn(("foreign",), wd.tick(k, T + 60, True, None, 6.0, False))


# ---------------------------------------------------------------- M1


class PhasesTest(unittest.TestCase):
    def test_three_phases_seen_stay_for_the_charge(self):
        k = link()
        d = {"box_phases": 3}
        self.assertEqual(k.phases_now(d, 11040.0, 16.0, T, 230.0), 3)
        self.assertEqual(k.phases_now(d, 3450.0, 16.0, T + 600, 230.0), 3, "three-phase car with 5 A at the end: still three")
        k.phases_now(d, 0.0, 16.0, T + 900, 230.0)   # unplugged / done
        self.assertEqual(k.phases_now(d, 3680.0, 16.0, T + 1200, 230.0), 1, "a new charge: estimated anew")

    def test_pause_marker_uses_the_setting(self):
        iv = {"since": "x", "one_phase": True, "phases": 1, "paused": {"phases": 1, "new_iv": True}}
        wd.pause_phases(iv, {"box_phases": 3})
        self.assertEqual(iv["paused"]["phases"], 3)
        self.assertEqual((iv["phases"], iv["one_phase"]), (3, False))
        iv = {"since": "x", "paused": {"phases": 1, "new_iv": True}}
        wd.pause_phases(iv, {"box_phases": 1})
        self.assertEqual(iv["paused"]["phases"], 1, "set to one phase: one")

    def test_resume_needs_three_phases_of_room(self):
        """The review: a three-phase car with little power counted as one-phase, and the pause was ended at 6 x 230 W of room."""
        dev = engine.DeviceConfig.from_dict(wd.engine_dict({"id": "wb", "kind": "wallbox_service", "name": "Box", "min_current": 6,
                                                            "max_current": 16, "may_pause": True, **wd.DEFAULTS}))
        g = engine.Guard([dev], engine.STRATEGY_ORDER, 230.0, "de")
        r = engine.Reading()
        r.available, r.power_w, r.current_a, r.phases = True, 1380.0, 6.0, 1   # the estimate says one phase
        now = START + timedelta(hours=1)
        g.real_effect = True
        g._pause(dev, r, now, 2.0)
        wd.pause_phases(g.interventions["wb"], {"box_phases": 3})
        r.power_w = 0.0
        later = now + timedelta(minutes=30)
        self.assertEqual(g._resume_due(dev, r, 3.0, later), [], "3 kW of room is not enough for 6 A on three phases")
        self.assertTrue(g._resume_due(dev, r, 5.0, later))


# ---------------------------------------------------------------- M2


class RestAfterForeignTest(unittest.TestCase):
    def test_let_go_rests_the_device(self):
        dev = engine.DeviceConfig.from_dict(wd.engine_dict({"id": "wb", "kind": "wallbox_service", "name": "Box", "min_current": 6,
                                                            "max_current": 16, **wd.DEFAULTS}))
        g = engine.Guard([dev], engine.STRATEGY_ORDER, 230.0, "de")
        now = START + timedelta(hours=1)
        g.interventions["wb"] = {"since": now.isoformat()}
        g.let_go("wb", now)
        self.assertNotIn("wb", g.interventions)
        self.assertGreaterEqual(g._rest_until["wb"], now + timedelta(minutes=engine.MISS_REST_MIN))

    def test_no_back_and_forth(self):
        from test_wallbox_dienst_regelung import Loop
        lp = Loop(house_kw=8.0)
        lp.cycle(6)
        self.assertLess(lp.box.current, 16, lp.lines)
        n = len(lp.lines)
        for i in range(30):            # ten minutes: an automation sets 13 or 14 A whenever the box shows the guard's lowering
            if lp.box.current < 13 and lp.box.shown_a < 13:
                lp.box.current = (13, 14)[i % 2]
            lp.cycle(1)
        lowered = [ln for ln in lp.lines[n:] if "-> 6 A" in ln]
        self.assertLessEqual(len(lowered), 1, lp.lines[n:])


# ---------------------------------------------------------------- M3


class EnableCheckedTest(unittest.TestCase):
    def test_not_charging_with_the_car_plugged_in_sends_again_until_given_up(self):
        k = link()
        k.sent("disable", None, True, T)
        k.sent("enable", None, False, T + 400)
        now, enables, gave = T + 400, 0, None
        for _ in range(400):
            now += 5
            for e in wd.tick(k, now, False, None, 6.0, False, charging=False):
                if e[0] == "send" and e[1] == "enable":
                    enables += 1
                    k.sent("enable", None, False, now, 6.0, verify=e[3] == "verify")
                if e[0] == "give_up":
                    gave = e
        self.assertGreater(enables, 2, "more than once: the box may have been gone")
        self.assertEqual(gave, ("give_up", ["enable"]))

    def test_charging_shows_it_is_done(self):
        k = link()
        k.sent("disable", None, True, T)
        k.sent("enable", None, False, T + 400)
        for s in range(5, 300, 5):
            self.assertEqual(sends(wd.tick(k, T + 400 + s, False, None, 6.0, False, charging=True)), [])
        self.assertFalse(k.checks)

    def test_car_starts_late(self):
        k = link()
        k.sent("disable", None, True, T)
        k.sent("enable", None, False, T + 400)
        self.assertEqual(sends(wd.tick(k, T + 435, False, None, 6.0, False, charging=False)), [], "a car needs a while to start")
        self.assertEqual(sends(wd.tick(k, T + 470, False, None, 6.0, False, charging=True)), [])
        self.assertFalse(k.checks)


# ---------------------------------------------------------------- small


class SmallTest(unittest.TestCase):
    def test_k1_old_owed_release_does_not_override_a_newer_lowering(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        wd.decide(k, "set_current", 16, False, T + 20, "offline", None)       # release while gone: owed
        self.assertEqual(k.owed, [["current", 16]])
        wd.decide(k, "set_current", 8, True, T + 60, "offline", None)          # lowered again while still gone
        ev = wd.tick(k, T + 80, True, None, 6.0, False)
        self.assertNotIn(("current", 16), sends(ev), "the old release must not go out")
        self.assertIn(("current", 8), sends(ev))

    def test_k2_old_checks_dropped_after_a_long_outage(self):
        k = link()
        k.sent("disable", None, True, T)
        k.sent("enable", None, False, T + 400)
        k2 = link()
        k2.load(k.to_dict(), T + 3 * 86400)
        self.assertFalse(k2.checks)
        self.assertEqual(sends(wd.tick(k2, T + 3 * 86400 + 60, False, None, 6.0, False)), [])

    def test_k2_recent_checks_kept(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.sent("current", 16, False, T + 100, 6.0)
        k2 = link()
        k2.load(k.to_dict(), T + 130)
        self.assertIn("current", k2.checks)

    def test_k2_owed_current_not_sent_when_set_by_hand_meanwhile(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        wd.decide(k, "set_current", 16, False, T + 20, "offline", None)
        k2 = link()
        k2.load(k.to_dict(), T + 3 * 86400)
        ev = wd.tick(k2, T + 3 * 86400, False, None, 10.0, False)   # someone set 10 A meanwhile
        self.assertEqual(sends(ev), [])
        self.assertEqual(k2.owed, [])

    def test_k2_owed_current_sent_while_still_throttled(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        wd.decide(k, "set_current", 16, False, T + 20, "offline", None)
        k2 = link()
        k2.load(k.to_dict(), T + 3 * 86400)
        self.assertIn(("current", 16), sends(wd.tick(k2, T + 3 * 86400, False, None, 6.0, False)))

    def test_k2_box_still_on_an_earlier_step_of_the_guard(self):
        """16 -> 10 shown, 10 -> 8 sent, then gone before the box took 8: it still shows 10, the guard's own value - given back."""
        k = link()
        k.sent("current", 10, True, T, 16.0)
        k.sent("current", 8, True, T + 40, 10.0)
        wd.decide(k, "set_current", 16, False, T + 45, "offline", None)
        k2 = link()
        k2.load(k.to_dict(), T + 600)
        self.assertIn(("current", 16), sends(wd.tick(k2, T + 600, False, None, 10.0, False)))

    def test_k10_not_taken_said_while_other_attempts_run(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.tries = 1                                  # attempts of an allow command run
        k.sent("current", 16, False, T + 100, 6.0)
        self.assertIn(("not_taken", "current", 16), wd.tick(k, T + 135, False, None, 6.0, False))

    def test_k10_said_once_per_release(self):
        k = link()
        k.sent("current", 6, True, T, 16.0)
        k.sent("current", 16, False, T + 100, 6.0)
        said, now = 0, T + 100
        for _ in range(60):
            now += 5
            for e in wd.tick(k, now, False, None, 6.0, False):
                said += e[0] == "not_taken"
                if e[0] == "send":
                    k.sent(e[1], e[2], False, now, 6.0, verify=e[3] == "verify")
        self.assertEqual(said, 1)


ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "viertelstunden_waechter"


def _text(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class TextTest(unittest.TestCase):
    """The texts of review 6: nothing stronger than what is known (M1, M3, K3, K6, K7), the English grammar (K8), the brand note in
    the first step (K9), the decision on the catalogue (M4), the note before going back to 0.16.1 (K5)."""

    import json as _json

    def lang_files(self):
        return {f: self._json.loads((PKG / f).read_text(encoding="utf-8")) for f in ("strings.json", "translations/en.json", "translations/de.json")}

    def test_k7_k8_fallback_field(self):
        for f, j in self.lang_files().items():
            sub = j["config_subentries"]["wallbox_service"]["step"]
            for step in ("details", "reconfigure"):
                text = sub[step]["data_description"]["fallback_current"]
                self.assertNotIn("6 A", text, (f, step, "no hardware value without a source"))
                self.assertNotIn("Shows the sensor", text, (f, step))

    def test_k9_brand_note_in_the_first_step(self):
        for f, j in self.lang_files().items():
            self.assertIn("KEBA AG", j["config_subentries"]["wallbox_service"]["step"]["user"]["description"], f)

    def test_k3_k6_m1_docs(self):
        for rel in ("docs/ANLEITUNG.md", "docs/MANUAL.md", "CHANGELOG.md"):
            t = _text(rel)
            for bad in ("das schadet nicht", "that does no harm", "Die Box bleibt nie durch den Wächter gesperrt",
                        "The guard never leaves the box disabled", "kann kurz als einphasig", "can count as one-phase for a while",
                        "always allowed again"):
                self.assertNotIn(bad, t, (rel, bad))

    def test_k5_note_before_going_back(self):
        t = _text("CHANGELOG.md")
        head = t[:t.index("## 0.16.1")] if "## 0.16.1" in t else t[:20000]
        self.assertIn("Before going back to 0.16.1", head)

    def test_m4_catalogue_decision_in_the_comment(self):
        src = (PKG / "rueckmeldung.py").read_text(encoding="utf-8")
        line = src[src.index("KATALOG = 1"):src.index("DATENSCHUTZ =")]
        self.assertIn("08.12.2026", line)


if __name__ == "__main__":
    unittest.main()
