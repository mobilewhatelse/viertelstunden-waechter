"""0.16.2: precautionary lock of a switchable socket (washing machine) in the coordinator: switched off with its state from before
remembered, switched on again only if it was on and is still off, never against the user; a failed switch-on is done later
like a setting (`_restore_due`). The coordinator's own methods with a fake state machine (as coord_restore_retry_test). Needs
Home Assistant, so it runs in its image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_steckdose_sperre_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter.engine import Action, DeviceConfig, Guard, Reading  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402

SOCKET = "switch.waschmaschine"
POWER = "sensor.waschmaschine_leistung"
SCHEDULE = "binary_sensor.waschen_erlaubt"
T0 = datetime(2026, 12, 7, 12, 0)


class FakeGuard:
    def __init__(self) -> None:
        self.interventions: dict = {}
        self.precaution: dict = {}


def make(states: dict | None = None, **dev):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    w.guard = FakeGuard()
    w.executing = True
    w._ratchet, w._battery_orig, w._restore_due, w.lines, w.calls, w.repairs = {}, {}, {}, [], [], []
    w.fail: set[str] = set()
    w.raw_devices = {"wm": {"kind": "switch", "name": "Waschmaschine", "switch_entity": SOCKET, "power_entity": POWER,
                            "min_power_w": 5, "start_kw": 2.5, **dev}}
    w.states = {SOCKET: "on", POWER: "1"} if states is None else states

    def state(eid):
        if eid not in w.states:
            return None
        return types.SimpleNamespace(state=w.states[eid], attributes={})

    async def call(domain, service, data):
        eid = data.get("entity_id")
        w.calls.append((domain, service, eid))
        if eid in w.fail:
            raise RuntimeError("Zigbee timeout")
        if service in ("turn_on", "turn_off"):
            w.states[eid] = "on" if service == "turn_on" else "off"

    w._state = state
    w._call = call
    w._log = lambda act, shadow, **_: w.lines.append(act.text)
    w._restore_shown = set()
    w._restore_repair = lambda dev_id, ent, due, on: w.repairs.append((dev_id, ent, due["value"], due["release"], on))
    return w


def run(coro):
    return asyncio.run(coro)


def lock(w):
    run(w._exec(Action("wm", "pc_switch_off", None, "x", False)))


def free(w):
    run(w._exec(Action("wm", "pc_switch_on", None, "x", False)))


def step(w, now):
    run(w._restore_step(now))


class SocketTests(unittest.TestCase):
    def test_off_and_on_again(self):
        w = make()
        lock(w)
        self.assertEqual((w.states[SOCKET], w._battery_orig["wm"]), ("off", {SOCKET: "on"}))
        free(w)
        self.assertEqual(w.states[SOCKET], "on")
        self.assertEqual(w.calls, [("homeassistant", "turn_off", SOCKET), ("homeassistant", "turn_on", SOCKET)])
        self.assertEqual((w._battery_orig, w._restore_due), ({}, {}))

    def test_off_before_the_lock_stays_off(self):
        """Shadow value: the socket was off when the lock came (a race: the engine locks only a socket that is on)."""
        w = make({SOCKET: "off"})
        lock(w)
        self.assertEqual(w._battery_orig["wm"], {SOCKET: "off"})
        free(w)
        self.assertEqual(w.states[SOCKET], "off")
        self.assertEqual(w.calls, [("homeassistant", "turn_off", SOCKET)], "never switched on")
        self.assertIn("bleibt aus", w.lines[-1])

    def test_nothing_remembered_stays_off(self):
        w = make({SOCKET: "off"})
        free(w)
        self.assertEqual(w.calls, [])
        self.assertIn("bleibt aus", w.lines[-1])

    def test_switched_on_meanwhile_is_left_alone(self):
        w = make()
        lock(w)
        w.states[SOCKET] = "on"   # by the user
        free(w)
        self.assertEqual(len(w.calls), 1)
        self.assertEqual(len(w.lines), 1, "review 2, B2-2: one line that says what is (nothing sent)")
        self.assertIn("schon an", w.lines[0])

    def test_schedule_off_keeps_it_off(self):
        w = make({SOCKET: "on", SCHEDULE: "off"}, restore_entity=SCHEDULE)
        lock(w)
        free(w)
        self.assertEqual(w.states[SOCKET], "off")
        self.assertIn("bleibt aus", w.lines[-1])

    def test_not_reachable_at_the_release_is_done_later(self):
        w = make()
        lock(w)
        w.states[SOCKET] = "unavailable"
        free(w)
        self.assertEqual(w._restore_due["wm"][SOCKET]["value"], "on")
        self.assertIn("nicht erreichbar", w.lines[-1])
        stored = json.loads(json.dumps(w._restore_due))   # survives a restart
        w._restore_due = co.load_restore_due(stored)
        w.states[SOCKET] = "off"   # back, still off
        step(w, T0)
        self.assertEqual((w.states[SOCKET], w._restore_due), ("on", {}))
        self.assertIn("nachgeholt", w.lines[-1])

    def test_not_reachable_and_back_on_writes_nothing(self):
        w = make()
        lock(w)
        w.states[SOCKET] = "unavailable"
        free(w)
        w.states[SOCKET] = "on"
        n = len(w.calls)
        step(w, T0)
        self.assertEqual((len(w.calls), w._restore_due), (n, {}))

    def test_the_command_fails_then_works(self):
        w = make()
        lock(w)
        w.fail.add(SOCKET)
        free(w)
        self.assertIn(SOCKET, w._restore_due["wm"])
        self.assertIn("Zigbee timeout", w.lines[-1])
        w.fail.clear()
        step(w, T0 + timedelta(minutes=2))
        self.assertEqual((w.states[SOCKET], w._restore_due), ("on", {}))

    def test_while_the_schedule_says_no_the_restore_waits(self):
        w = make({SOCKET: "on", SCHEDULE: "on"}, restore_entity=SCHEDULE)
        lock(w)
        w.states[SOCKET] = "unavailable"
        free(w)
        w.states[SOCKET], w.states[SCHEDULE] = "off", "off"
        step(w, T0)
        self.assertEqual(w.states[SOCKET], "off")
        w.states[SCHEDULE] = "on"
        step(w, T0 + timedelta(minutes=1))
        self.assertEqual(w.states[SOCKET], "on")

    def test_a_new_lock_takes_the_open_restore_over(self):
        w = make()
        lock(w)
        w.states[SOCKET] = "unavailable"
        free(w)
        w.states[SOCKET] = "off"
        lock(w)   # locked again before the restore step: the value from before the first lock
        self.assertEqual((w._battery_orig["wm"], w._restore_due), ({SOCKET: "on"}, {}))
        free(w)
        self.assertEqual(w.states[SOCKET], "on")

    def test_a_light_or_fan_socket_is_restored_too(self):
        w = make({"light.lampe": "off"}, switch_entity="light.lampe")
        w._restore_due = {"wm": {"light.lampe": {"value": "on", "release": "off", "since": T0.isoformat()}}}
        step(w, T0)
        self.assertEqual(w.states["light.lampe"], "on")

    def test_the_running_entity_is_read(self):
        w = make({SOCKET: "on", POWER: "1", "binary_sensor.wm_laeuft": "on"}, running_entity="binary_sensor.wm_laeuft")
        w._power_kw = lambda eid, inv=False: 0.001
        w._power_gap = lambda *a: None
        w._outer_hints = lambda out: None
        r = w._readings()["wm"]
        self.assertEqual((r.is_on, r.running), (True, True))
        w.raw_devices["wm"].pop("running_entity")
        self.assertIsNone(w._readings()["wm"].running)


ENGINE_TEXT = "Vorsorgliche Sperre: Waschmaschine wieder eingeschaltet (Spielraum 6,5 kW)"


def make_logging(states=None, **dev):
    """As make(), the log also notes how many commands had been sent when a line was written."""
    w = make(states, **dev)
    w.when = []

    def log(act, shadow, **_):
        w.lines.append(act.text)
        w.when.append(len(w.calls))
    w._log = log
    return w


def free_run(w, text=ENGINE_TEXT):
    a = Action("wm", "pc_switch_on", None, text, False)
    run(w._run([a], True))
    return a


class Review2Text(unittest.TestCase):
    """B2-2: the log says what the coordinator did, written after its decision (no "switched on again" for a socket that
    stays off)."""

    def test_schedule_off_no_switched_on_again(self):
        w = make_logging({SOCKET: "on", SCHEDULE: "on"}, restore_entity=SCHEDULE)
        lock(w)
        w.states[SCHEDULE] = "off"
        a = free_run(w)
        self.assertEqual(w.states[SOCKET], "off")
        self.assertFalse([x for x in w.lines if "wieder eingeschaltet" in x], w.lines)
        self.assertIn("bleibt aus", w.lines[-1])
        self.assertIn("bleibt aus", a.text, "the message of the session tells the same")

    def test_switched_on_the_text_comes_after_the_command(self):
        w = make_logging()
        lock(w)
        free_run(w)
        self.assertEqual(w.states[SOCKET], "on")
        self.assertEqual(w.lines.count(ENGINE_TEXT), 1, w.lines)
        self.assertEqual(w.when[w.lines.index(ENGINE_TEXT)], 2, "written after turn_on was sent")

    def test_on_already(self):
        w = make_logging()
        lock(w)
        w.states[SOCKET] = "on"
        free_run(w)
        self.assertFalse([x for x in w.lines if "wieder eingeschaltet" in x], w.lines)
        self.assertIn("schon an", w.lines[-1])

    def test_not_reachable_no_switched_on_again(self):
        w = make_logging()
        lock(w)
        w.states[SOCKET] = "unavailable"
        a = free_run(w)
        self.assertFalse([x for x in w.lines if "wieder eingeschaltet" in x], w.lines)
        self.assertIn("nachgeholt", w.lines[-1])
        self.assertNotIn("alter Wert on", w.lines[-1], "words, not the raw state (N2)")
        self.assertEqual(a.text, w.lines[-1])

    def test_observe_mode_writes_the_text_as_before(self):
        w = make_logging()
        a = Action("wm", "pc_switch_on", None, ENGINE_TEXT, False)
        run(w._run([a], False))
        self.assertEqual((w.lines, w.calls), ([ENGINE_TEXT], []))


class Review2ScheduleUnknown(unittest.TestCase):
    """A3: *Switch on again only while* not known yet (restart: the template is not loaded) at the release: not "stays off",
    the decision waits for it, at most RESTORE_ASK_MAX; still unknown then: stays off as with "not allowed"."""

    def _locked(self, sched=None):
        w = make_logging({SOCKET: "on", SCHEDULE: "on"}, restore_entity=SCHEDULE)
        lock(w)
        w.states.pop(SCHEDULE)
        if sched is not None:
            w.states[SCHEDULE] = sched
        free_run(w)
        return w

    def test_unknown_then_on_switches_on(self):
        w = self._locked()
        self.assertEqual(w.states[SOCKET], "off")
        self.assertFalse([x for x in w.lines if "bleibt aus" in x], w.lines)
        self.assertIn(SOCKET, w._restore_due["wm"])
        step(w, T0)
        self.assertEqual(w.states[SOCKET], "off", "still unknown: waits")
        w.states[SCHEDULE] = "on"
        step(w, T0 + timedelta(minutes=1))
        self.assertEqual((w.states[SOCKET], w._restore_due), ("on", {}))
        self.assertFalse([x for x in w.lines if x.endswith(" on") or " on)" in x], "words, not the raw state (N2)")
        self.assertIn("wieder an", w.lines[-1])

    def test_unavailable_counts_as_unknown(self):
        w = self._locked("unavailable")
        self.assertIn(SOCKET, w._restore_due["wm"])
        w.states[SCHEDULE] = "on"
        step(w, T0)
        self.assertEqual(w.states[SOCKET], "on")

    def test_unknown_then_off_stays_off(self):
        w = self._locked()
        w.states[SCHEDULE] = "off"
        step(w, T0)
        self.assertEqual((w.states[SOCKET], w._restore_due), ("off", {}))
        self.assertIn("bleibt aus", w.lines[-1])
        w.states[SCHEDULE] = "on"
        step(w, T0 + timedelta(minutes=1))
        self.assertEqual(w.states[SOCKET], "off", "decided: never switched on later")

    def test_still_unknown_after_the_limit_stays_off(self):
        w = self._locked()
        since = co.dt_util.parse_datetime(w._restore_due["wm"][SOCKET]["since"])
        step(w, since + co.RESTORE_ASK_MAX + timedelta(seconds=1))
        self.assertEqual((w.states[SOCKET], w._restore_due), ("off", {}))
        self.assertIn("bleibt aus", w.lines[-1])
        self.assertEqual(w.repairs, [])


class Review2CatchUp(unittest.TestCase):
    """A5: a socket is switched on later only within the maximum time of a lock, not 24 hours later (the machine would
    start long after anyone expects it); after that the repair asks."""

    def test_back_after_the_maximum_time_is_not_switched_on(self):
        w = make(start_max_min=30)
        lock(w)
        w.states[SOCKET] = "unavailable"
        free(w)
        since = co.dt_util.parse_datetime(w._restore_due["wm"][SOCKET]["since"])
        w.states[SOCKET] = "off"
        step(w, since + timedelta(minutes=31))
        self.assertEqual(w.states[SOCKET], "off")
        self.assertEqual(len(w.repairs), 1)
        self.assertEqual(w.repairs[0][4], True)

    def test_back_within_the_maximum_time_is_switched_on(self):
        w = make(start_max_min=30)
        lock(w)
        w.states[SOCKET] = "unavailable"
        free(w)
        since = co.dt_util.parse_datetime(w._restore_due["wm"][SOCKET]["since"])
        w.states[SOCKET] = "off"
        step(w, since + timedelta(minutes=20))
        self.assertEqual(w.states[SOCKET], "on")

    def test_changed_by_hand_meanwhile_does_nothing(self):
        w = make()
        lock(w)
        w.states[SOCKET] = "unavailable"
        free(w)
        w.states[SOCKET] = "on"   # by the user
        step(w, T0)
        w.states[SOCKET] = "off"  # and off again
        step(w, T0 + timedelta(minutes=2))
        self.assertEqual((w.states[SOCKET], w._restore_due), ("off", {}))


class WithTheEngine(unittest.TestCase):
    """Engine and coordinator together: the washing machine is kept off and switched on again once the start fits."""

    def test_a_whole_lock(self):
        w = make()
        guard = Guard([DeviceConfig.from_dict({**w.raw_devices["wm"], "id": "wm", "start_idle_min": 5})])   # the shortest rest
        start = datetime(2026, 12, 7, 17, 0)
        seen = []
        for i in range(25 * 3):
            now = start + timedelta(seconds=20 * i)
            house = 8.5 if i < 15 * 3 else 3.0
            on = w.states[SOCKET] == "on"
            r = Reading(power_w=1.0 if on else 0.0, is_on=on)
            for a in guard.step(now, house + (r.power_w or 0) / 1000.0, None, {"wm": r}, 10.0, 0.5, True):
                seen.append(a.kind)
                if a.kind != "log":
                    run(w._exec(a))
        self.assertEqual([k for k in seen if k != "log"], ["pc_switch_off", "pc_switch_on"])
        self.assertEqual(w.states[SOCKET], "on")
        self.assertEqual(w.calls, [("homeassistant", "turn_off", SOCKET), ("homeassistant", "turn_on", SOCKET)])


if __name__ == "__main__":
    unittest.main()
