"""Wallbox controlled by services (0.16.2, EXPERIMENTAL) in the coordinator: the readings, the service calls of the defaults
(keba.set_current / keba.disable / keba.enable), the minimum gap between two changed commands, the failsafe repetition, the
give-back at a restart (maximum current, never 0), observe mode without calls, an offline box (one line, no loop, state
determined again afterwards), a failing service, a current someone else set, the store. The coordinator's own methods with a fake
Home Assistant state machine; the service calls are recorded. Needs Home Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_wallbox_dienst_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter import wallbox_dienst as wd  # noqa: E402
from custom_components.viertelstunden_waechter.engine import STRATEGY_ORDER, Action, DeviceConfig, Guard  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402

T0 = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)
POWER, CURRENT, ONLINE = "sensor.keba_charging_power", "sensor.keba_max_current", "binary_sensor.keba_online"


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self, *_a, **_k):
        return self.now

    def add(self, s: float) -> datetime:
        self.now += timedelta(seconds=s)
        return self.now


def make(clock: Clock, may_pause: bool = False, sensor: bool = True, online: bool = True, **extra):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    dev = {"id": "keba", "kind": wd.KIND, "name": "Carport", "priority": 1, "min_current": 6, "max_current": 16,
           "power_entity": POWER, "box_phases": 3, "repeat_s": 15, **wd.DEFAULTS, **extra}
    if sensor:
        dev["current_entity"] = CURRENT
    if online:
        dev["online_entity"] = ONLINE
    if may_pause:
        dev["may_pause"] = True
    w.raw_devices = {"keba": dev}
    w._evcc_lp, w._evcc_orig, w._pw_seen = {}, {}, {}
    w.states = {POWER: "11000", CURRENT: "16", ONLINE: "on"}
    w.hass = types.SimpleNamespace(states=types.SimpleNamespace(
        get=lambda eid: types.SimpleNamespace(state=w.states[eid], attributes={"unit_of_measurement": "W"} if eid == POWER else {},
                                              last_changed=T0) if eid in w.states else None),
        config=types.SimpleNamespace(language="de"))
    w.lines, w.calls, w.fail = [], [], None

    async def call(domain, service, data):
        if w.fail:
            raise w.fail
        w.calls.append((f"{domain}.{service}", dict(data)))
        if service == "set_current" and sensor:   # the box shows it (here at once; the coordinator waits LAG_S before judging)
            w.states[CURRENT] = str(data["current"])

    w._call = call
    w._log = lambda a, shadow, **_: w.lines.append(a.text)
    w._lock = asyncio.Lock()
    w.guard = Guard([DeviceConfig.from_dict(w._engine_dict(d)) for d in w.raw_devices.values()], STRATEGY_ORDER, 230.0, "de")
    w._svc = {k: wd.ServiceLink(wd.engine_dict(d)["min_current"], wd.engine_dict(d)["max_current"], wd.refresh_s(d))
              for k, d in w.raw_devices.items()}
    w._svc_unsub = object()   # the short timer runs
    w.executing = True
    return w


def run(coro):
    return asyncio.run(coro)


class Base(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        p = mock.patch.object(co.dt_util, "now", self.clock)
        p.start()
        self.addCleanup(p.stop)

    def cycle(self, w, grid_kw: float, n: int = 1, execute: bool = True):
        """n cycles of the guard (20 s each, limit 10 kW, margin 0.5), the short timer every 5 s in between."""
        acts = []
        for _ in range(n):
            if execute:
                run(w._svc_step(self.clock.now))
            a = w.guard.step(self.clock.now, grid_kw, None, w._readings(), 10.0, 0.5, True)
            run(w._run(a, execute))
            acts += a
            for _ in range(4):
                self.clock.add(5)
                run(w._svc_step(self.clock.now))
        return acts

    def amps(self, w):
        return [c[1]["current"] for c in w.calls if c[0] == "keba.set_current"]


class ReadingTests(Base):
    def test_reading(self):
        w = make(self.clock)
        r = w._readings()["keba"]
        self.assertTrue(r.available)
        self.assertEqual((r.current_a, r.phases), (16, 3))

    def test_offline_not_available(self):
        w = make(self.clock)
        w.states[ONLINE] = "off"
        self.assertFalse(w._readings()["keba"].available)
        w.states[ONLINE] = "on"
        w.states[POWER] = "unavailable"
        self.assertFalse(w._readings()["keba"].available)

    def test_engine_sees_a_wallbox(self):
        w = make(self.clock, may_pause=True)
        e = w._engine_dict(w.raw_devices["keba"])
        self.assertEqual(e["kind"], "wallbox")
        self.assertTrue(e["may_pause"])
        self.assertFalse(w._engine_dict({**w.raw_devices["keba"], "service_pause": "", "service_resume": ""})["may_pause"])


class ControlTests(Base):
    def test_reduce_with_the_service_never_below_min(self):
        w = make(self.clock)
        self.cycle(w, 14.0, 12)
        amps = self.amps(w)
        self.assertTrue(amps, w.lines)
        self.assertTrue(all(6 <= a <= 16 for a in amps), amps)
        self.assertNotIn(0, amps)
        self.assertEqual(w.calls[0][0], "keba.set_current")
        self.assertEqual(set(w.calls[0][1]), {"current"}, "only the field of the service, no entity")

    def test_min_gap_between_changed_commands(self):
        """A second changed command right after the first waits and is sent by the short timer 10 s later."""
        self.assertGreaterEqual(wd.MIN_GAP_S, 10)
        w2 = make(self.clock)
        w2.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w2._exec(Action("keba", "set_current", 12, "12 A", False)))
        run(w2._exec(Action("keba", "set_current", 10, "10 A", False)))
        self.assertEqual(self.amps(w2), [12])
        self.clock.add(5)
        run(w2._svc_step(self.clock.now))
        self.assertEqual(self.amps(w2), [12])
        self.clock.add(5)
        run(w2._svc_step(self.clock.now))
        self.assertEqual(self.amps(w2), [12, 10])

    def test_failsafe_repeats_while_holding(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 8, "8 A", False)))
        for _ in range(6):   # 30 s
            self.clock.add(5)
            run(w._svc_step(self.clock.now))
        self.assertEqual(self.amps(w), [8, 8, 8], "every 15 s while held")
        w.guard.interventions.pop("keba")
        n = len(w.calls)
        for _ in range(6):
            self.clock.add(5)
            run(w._svc_step(self.clock.now))
        self.assertEqual(len(w.calls), n, "no repetition after letting go")

    def test_pause_and_enable(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "wb_pause", None, "pausiert", False)))
        self.assertEqual(w.calls[-1], ("keba.disable", {}))
        self.clock.add(15)
        run(w._exec(Action("keba", "wb_resume", None, "erlaubt", False)))
        self.assertEqual(w.calls[-1], ("keba.enable", {}))

    def test_enable_only_after_own_disable(self):
        w = make(self.clock)
        run(w._exec(Action("keba", "wb_resume", None, "erlaubt", False)))
        self.assertNotIn(("keba.enable", {}), w.calls, "the guard never paused it: nothing to take back")


class ReleaseTests(Base):
    def test_restart_gives_back_the_maximum_at_once(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 6, "6 A", False)))
        stored = json.loads(json.dumps({"interventions": w.guard.interventions, "svc": w._data_svc()}))
        self.clock.add(3)
        w2 = make(self.clock)
        w2._svc["keba"].load(stored["svc"]["keba"])
        w2._svc_unsub = None   # at the start the short timer does not run yet: nothing waits
        w2.guard.load({"interventions": stored["interventions"]})
        w2.states[CURRENT] = "6"
        run(w2._run(w2.guard.release_all(self.clock.now, w2._readings(), "Neustart"), True))
        self.assertEqual(self.amps(w2), [16], w2.lines)

    def test_unload_gives_back_without_waiting(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 6, "6 A", False)))
        w._svc_unsub = None   # async_stop removes the timer before the give-back
        run(w._run(w.guard.release_all(self.clock.now, w._readings(), "Entladen"), True))
        self.assertEqual(self.amps(w), [6, 16])

    def test_observe_mode_calls_nothing(self):
        w = make(self.clock)
        w.executing = False
        self.cycle(w, 14.0, 10, execute=False)
        run(w._svc_step(self.clock.now))
        self.assertEqual(w.calls, [])

    def test_observe_only_device_no_repetition(self):
        w = make(self.clock, observe_only=True)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        w._svc["keba"].held, w._svc["keba"].last = 8, 8
        for _ in range(6):
            self.clock.add(5)
            run(w._svc_step(self.clock.now))
        self.assertEqual(w.calls, [])


class TroubleTests(Base):
    def test_offline_one_line_no_loop_then_back(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 8, "8 A", False)))
        w.states[ONLINE] = "off"
        n = len(w.calls)
        for _ in range(24):   # two minutes
            self.clock.add(5)
            run(w._svc_step(self.clock.now))
        self.assertEqual(len(w.calls), n, "nothing is sent to a box that is offline")
        down = [ln for ln in w.lines if "nicht erreichbar" in ln or "offline" in ln.lower()]
        self.assertEqual(len(down), 1, w.lines)
        w.states[ONLINE] = "on"
        self.clock.add(5)
        run(w._svc_step(self.clock.now))
        self.assertEqual(len([ln for ln in w.lines if ln not in down]), 1, w.lines)   # the line that it is back
        self.assertGreater(len(w.calls), n, "afterwards the held value is sent again (state determined anew)")
        self.assertEqual(self.amps(w)[-1], 8)

    def test_offline_give_back_is_owed(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 6, "6 A", False)))
        w.states[ONLINE] = "off"
        w.guard.interventions.pop("keba")
        self.clock.add(15)
        run(w._exec(Action("keba", "set_current", 16, "16 A", False)))
        self.assertEqual(self.amps(w), [6])
        w.states[ONLINE] = "on"
        for _ in range(3):
            self.clock.add(5)
            run(w._svc_step(self.clock.now))
        self.assertEqual(self.amps(w), [6, 16], w.lines)

    def test_failing_service_said_once(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 8, "8 A", False)))
        w.fail = RuntimeError("keba nicht erreichbar")
        before = len(w.lines)
        for _ in range(12):
            self.clock.add(5)
            run(w._svc_step(self.clock.now))
        self.assertEqual(len(w.lines) - before, 1, w.lines[before:])

    def test_failing_reduction_goes_to_the_log(self):
        w = make(self.clock)
        w.fail = RuntimeError("Dienst fehlgeschlagen")
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._run([Action("keba", "set_current", 8, "Carport 16 A -> 8 A", False)], True))
        self.assertTrue(any("Dienst fehlgeschlagen" in ln for ln in w.lines), w.lines)

    def test_someone_else_changes_the_current(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 8, "8 A", False)))
        self.clock.add(40)   # after the lag
        w.states[CURRENT] = "12"
        run(w._svc_step(self.clock.now))
        self.assertNotIn("keba", w.guard.interventions, "the guard lets go")
        self.assertTrue(any("12" in ln for ln in w.lines), w.lines)
        n = len(w.calls)
        for _ in range(6):
            self.clock.add(5)
            run(w._svc_step(self.clock.now))
        self.assertEqual(len(w.calls), n, "nothing set back, no repetition")


class StoreTests(Base):
    def test_store_round_trip(self):
        w = make(self.clock)
        w._svc["keba"].owe("current", 16, self.clock.now.timestamp())
        data = json.loads(json.dumps(w._data_svc()))
        link = wd.ServiceLink(6, 16, 15)
        link.load(data["keba"])
        self.assertEqual(link.owed, w._svc["keba"].owed)


def _data_svc(self):
    return {k: v.to_dict() for k, v in self._svc.items()}


co.Waechter._data_svc = _data_svc   # the part of _data() for this kind (the whole _data needs the full coordinator)


if __name__ == "__main__":
    unittest.main()
