"""Pause for some hours and 'device not reachable' (0.16.1) in the coordinator: start, end by hand and by itself (once), the store
after a restart, the charge plan pauses nothing during a pause, and a switch without a state announced once and once when back.
The coordinator's own methods with a fake Home Assistant. Needs Home Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_pause_guard_test.py
"""

from __future__ import annotations

import asyncio
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter.erreichbar import DELAY, Reach  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402
from custom_components.viertelstunden_waechter.pause import Pause  # noqa: E402

T0 = datetime(2027, 1, 4, 20, 0, tzinfo=timezone(timedelta(hours=1)))


def make(notify: bool = True):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    w.notify_intervention = notify
    w.pause, w.reach = Pause(), Reach()
    w.raw_devices = {"wp": {"id": "wp", "kind": "switch", "name": "Wärmepumpe", "switch_entity": "switch.wp"}}
    w.states = {"switch.wp": "on"}
    w.hass = types.SimpleNamespace(states=types.SimpleNamespace(
        get=lambda eid: types.SimpleNamespace(state=w.states[eid], attributes={}, last_changed=T0) if eid in w.states else None),
        config=types.SimpleNamespace(language="de"))
    w.lines, w.sent, w.saved = [], [], 0
    w._log = lambda act, shadow, **_: w.lines.append(act.text)
    w._unsub = None   # not started: no cycle after the select

    async def call(domain, service, data):
        w.sent.append(data.get("message"))

    w._call = call
    w.cfg = {"notify_services": "notify.handy"}

    def delay_save(fn, s):
        w.saved += 1

    w._store = types.SimpleNamespace(async_delay_save=delay_save)
    w.entry = types.SimpleNamespace(title="Wächter")
    return w


def run(coro):
    return asyncio.run(coro)


class PauseTests(unittest.TestCase):
    def setUp(self):
        self._now = co.dt_util.now
        co.dt_util.now = lambda: T0

    def tearDown(self):
        co.dt_util.now = self._now

    def test_start_end_by_hand_and_the_store(self):
        w = make()
        run(w.async_set_pause("2h"))
        self.assertTrue(w.pause.active(T0 + timedelta(minutes=119)))
        self.assertIn("Pause bis 22:00", w.lines[-1])
        self.assertEqual(len(w.sent), 1)
        self.assertEqual(w.saved, 1)
        again = Pause.from_dict(w.pause.to_dict())            # restart in the middle: the rest of the time goes on
        self.assertTrue(again.active(T0 + timedelta(hours=1)))
        run(w.async_set_pause("off"))
        self.assertFalse(w.pause.active(T0))
        self.assertIn("Pause beendet", w.lines[-1])

    def test_end_by_itself_once(self):
        w = make()
        run(w.async_set_pause("1h"))
        self.assertTrue(run(w._pause_step(T0 + timedelta(minutes=30))))
        self.assertFalse(run(w._pause_step(T0 + timedelta(hours=1, seconds=20))))
        self.assertFalse(run(w._pause_step(T0 + timedelta(hours=1, seconds=40))))
        self.assertEqual([x for x in w.lines if x.startswith("Pause vorbei")], ["Pause vorbei: Der Wächter arbeitet wieder wie vorher."])
        self.assertEqual(w.pause.option, "off")

    def test_status(self):
        w = make()
        w.mode = "active"
        w.guard = types.SimpleNamespace(state="ok", interventions={})
        self.assertEqual(w._status(True, True, True), "paused")
        self.assertEqual(w._status(True, True), "locked")
        w.mode = "off"
        self.assertEqual(w._status(False, True, True), "off")

    def test_the_charge_plan_pauses_nothing(self):
        w = make()
        w.plan_execute, w.plan_enabled, w.plan = True, True, {"status": "planned"}
        w._plan_paused, w._plan_cmd_at, w._plan_retry_at = False, None, None
        w._vehicle = lambda: {"stop_entity": "switch.wallbox", "stop_value": "off", "start_entity": "switch.wallbox", "start_value": "on"}
        calls = []

        async def set_entity(eid, value):
            calls.append((eid, value))

        w._set_entity = set_entity
        old = co.charging_allowed
        co.charging_allowed = lambda plan, now: False   # outside the windows: the plan would pause
        try:
            run(w.async_set_pause("4h"))
            run(w._execute_plan(T0))
            self.assertEqual(calls, [])
            self.assertFalse(w._plan_paused)
            run(w._execute_plan(T0 + timedelta(hours=4)))   # pause over: the plan works again
            self.assertEqual(calls, [("switch.wallbox", "off")])
        finally:
            co.charging_allowed = old


class ReachTests(unittest.TestCase):
    def test_a_switch_without_a_state(self):
        w = make()
        w._pw_seen = {}
        del w.states["switch.wp"]
        run(w._reach_step(T0, w._readings()))
        run(w._reach_step(T0 + DELAY, w._readings()))
        run(w._reach_step(T0 + DELAY + timedelta(minutes=1), w._readings()))
        self.assertEqual(w.lines, ["Wärmepumpe ist nicht erreichbar seit 20:00."])
        self.assertEqual(w.reach.names(), ["Wärmepumpe"])
        w.states["switch.wp"] = "on"
        run(w._reach_step(T0 + timedelta(hours=2), w._readings()))
        self.assertEqual(w.lines[-1], "Wärmepumpe ist wieder erreichbar (war weg seit 20:00).")
        self.assertEqual(len(w.sent), 2)

    def test_log_only_without_the_message_switch(self):
        w = make(notify=False)
        w._pw_seen = {}
        del w.states["switch.wp"]
        run(w._reach_step(T0, w._readings()))
        run(w._reach_step(T0 + DELAY, w._readings()))
        self.assertEqual(len(w.lines), 1)
        self.assertEqual(w.sent, [])


if __name__ == "__main__":
    unittest.main()
