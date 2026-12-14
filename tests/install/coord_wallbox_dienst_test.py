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
FAILSAFE = "binary_sensor.keba_failsafe_mode"


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self, *_a, **_k):
        return self.now

    def add(self, s: float) -> datetime:
        self.now += timedelta(seconds=s)
        return self.now


def make(clock: Clock, may_pause: bool = False, sensor: bool = True, online: bool = True, mirrored: bool = True, **extra):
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
    w.states = {POWER: "11000", CURRENT: "16", ONLINE: "on", FAILSAFE: "off"}
    w.cfg = {"notify_services": "notify.handy"}
    w.entry = types.SimpleNamespace(title="Wächter", entry_id="e1")
    w._miss_push = {}
    w.hass = types.SimpleNamespace(states=types.SimpleNamespace(
        get=lambda eid: types.SimpleNamespace(state=w.states[eid], attributes={"unit_of_measurement": "W"} if eid == POWER else {},
                                              last_changed=T0) if eid in w.states else None),
        config=types.SimpleNamespace(language="de"))
    w.lines, w.calls, w.fail, w.lose = [], [], None, []

    async def call(domain, service, data):
        if w.fail and domain == "keba":
            raise w.fail
        w.calls.append((f"{domain}.{service}", dict(data)))
        if w.lose and service == "set_current" and data["current"] in w.lose:   # lost on the way (UDP without an answer)
            w.lose.remove(data["current"])
            return
        if service == "set_current" and sensor:   # the box shows it (here at once; the coordinator waits LAG_S before judging)
            w.states[CURRENT] = str(data["current"])

    w._call = call
    w._log = lambda a, shadow, **_: w.lines.append(a.text)
    w._lock = asyncio.Lock()
    w.guard = Guard([DeviceConfig.from_dict(w._engine_dict(d)) for d in w.raw_devices.values()], STRATEGY_ORDER, 230.0, "de")
    w._svc = {k: wd.ServiceLink(wd.engine_dict(d)["min_current"], wd.engine_dict(d)["max_current"], wd.refresh_s(d), wd.fallback_a(d))
              for k, d in w.raw_devices.items()}
    for link in w._svc.values():   # review 14.12. (W1): the sensor here shows the commands (judged only once it did)
        link.mirrored = mirrored and sensor
    w._store = mock.MagicMock()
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


def steps(case, w, seconds):
    for _ in range(int(seconds // 5)):
        case.clock.add(5)
        run(w._svc_step(case.clock.now))


def full(w):
    """What _data() and async_stop need besides the parts of make() (review 5, K9: the real store path, not a copy)."""
    w.log, w.counts, w.month_peak, w.months, w._battery_orig, w._ratchet, w._restore_due = [], {}, {}, {}, {}, {}, {}
    w._plan_paused, w.day_peaks, w.weekly, w.explanation, w._ai_calls, w._usage, w._reserve = False, {}, {}, {}, {}, {}, {}
    w.pause = w.reach = w.src_reach = mock.MagicMock(to_dict=lambda: {})
    w.grid_drops, w._news, w.last_quarter_kw = {}, {}, None
    w._diag_lines = __import__("logging").Handler()
    w._unsub = None
    w._partner_forget = lambda: None
    w._execute_plan = mock.AsyncMock()
    w._end_reserve_all = mock.AsyncMock()
    w.plan_execute = False
    w._evcc_session, w._evcc_clients = None, {}
    w._store = mock.MagicMock(async_save=mock.AsyncMock())
    for st in ("_quarters_store", "_model_store", "_check_store", "_cars_store", "_proto_recent_store", "_proto_store"):
        setattr(w, st, mock.MagicMock(async_save=mock.AsyncMock()))
    w.quarters, w._model_data = [], lambda: {}
    w.check, w.cars, w.protokoll = mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
    w.protokoll.archive_due.return_value = False
    return w


class Review5Tests(Base):
    """The findings of review 5 (REVIEW5_WAECHTER_0162_KEBA.md) in the coordinator."""

    def test_w1_unconfirmed_pause_enable_follows(self):
        w = make(self.clock, may_pause=True)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat(), "paused": {"since": self.clock.now.isoformat(), "new_iv": True}}
        run(w._exec(Action("keba", "wb_pause", None, "pausiert", False)))
        self.assertEqual(w.calls[-1], ("keba.disable", {}))
        self.clock.add(60)
        w.guard._pause_failed("keba", self.clock.now)   # the engine could not confirm it (power sensor stood still)
        self.assertNotIn("keba", w.guard.interventions)
        steps(self, w, 20)
        self.assertIn(("keba.enable", {}), w.calls, w.lines)
        self.assertTrue(any("erlaubt das Laden wieder" in ln for ln in w.lines), w.lines)
        self.assertFalse(w._svc["keba"].disabled)

    def test_w1_after_a_restart(self):
        w = make(self.clock)
        w._svc["keba"].sent("disable", None, True, self.clock.now.timestamp())
        stored = json.loads(json.dumps(w._svc["keba"].to_dict()))
        w2 = make(self.clock)
        w2._svc["keba"].load(stored)
        steps(self, w2, 10)
        self.assertIn(("keba.enable", {}), w2.calls)

    def test_w2_two_hours_offline_then_given_back(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 6, "6 A", False)))
        w.states[ONLINE] = "off"
        w.guard.interventions.pop("keba")
        self.clock.add(15)
        run(w._exec(Action("keba", "set_current", 16, "16 A", False)))
        steps(self, w, 2 * 3600)
        self.assertFalse(any("Versuchen" in ln for ln in w.lines), "never given up while the box is gone")
        w.states[ONLINE] = "on"
        steps(self, w, 10)
        self.assertEqual(self.amps(w), [6, 16])

    def test_w2_given_up_with_line_and_notification(self):
        w = make(self.clock)
        w._svc["keba"].sent("disable", None, True, self.clock.now.timestamp())
        w.fail = RuntimeError("keba antwortet nicht")
        steps(self, w, (wd.GIVE_UP_TRIES + 1) * wd.RETRY_S + 10)
        line = [ln for ln in w.lines if "nicht wieder erlauben" in ln]
        self.assertEqual(len(line), 1, w.lines)
        push = [c for c in w.calls if c[0] == "notify.handy"]
        self.assertEqual(len(push), 1, w.calls)
        self.assertIn("erlaube das Laden selbst", push[0][1]["message"])
        n = len(w.lines)
        steps(self, w, 600)
        self.assertEqual(len(w.lines), n, "no loop afterwards")

    def test_w3_lost_give_back_sent_again(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 6, "6 A", False)))
        w.guard.interventions.pop("keba")
        self.clock.add(40)
        w.lose = [16]
        run(w._exec(Action("keba", "set_current", 16, "16 A", False)))
        self.assertEqual(w.states[CURRENT], "6")
        steps(self, w, 75)   # review 14.12. (K4): sent again RETRY_S after the lost give-back, no longer right after the check
        self.assertEqual(self.amps(w), [6, 16, 16], w.lines)
        self.assertEqual(w.states[CURRENT], "16")
        self.assertTrue(any("zeigt Ladestrom setzen" in ln for ln in w.lines), w.lines)

    def test_w3_without_sensor_enable_sent_once_more(self):
        w = make(self.clock, sensor=False)
        w.states[POWER] = "0"   # paused; no plug sensor: the charging state is not known (review 6, M3), sent once more
        w._svc["keba"].sent("disable", None, True, self.clock.now.timestamp())
        self.clock.add(30)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "wb_resume", None, "erlaubt", False)))
        steps(self, w, 60)
        self.assertEqual(w.calls.count(("keba.enable", {})), 2, w.calls)

    def test_m1_stop_sends_waiting_give_backs(self):
        w = full(make(self.clock))
        w._svc["keba"].sent("disable", None, True, self.clock.now.timestamp())
        self.clock.add(3)
        run(w._exec(Action("keba", "wb_resume", None, "erlaubt", False)))   # waits for the gap
        self.assertNotIn(("keba.enable", {}), w.calls)
        w._svc_unsub = mock.MagicMock()
        run(w.async_stop())
        self.assertIn(("keba.enable", {}), w.calls, "sent at once, the timer is gone")
        self.assertIsNone(w._svc_unsub)

    def test_m1_stop_while_offline_keeps_it_owed_in_the_store(self):
        w = full(make(self.clock))
        w._svc["keba"].sent("disable", None, True, self.clock.now.timestamp())
        w.states[ONLINE] = "off"
        w._svc_unsub = mock.MagicMock()
        run(w.async_stop())
        data = json.loads(json.dumps(w._store.async_save.call_args[0][0]))
        self.assertEqual(data["wallbox_dienst"]["keba"]["owed"], [["enable", None]])
        link = wd.ServiceLink(6, 16, 15)
        link.load(data["wallbox_dienst"]["keba"])
        self.assertTrue(link.disabled)

    def test_m2_failsafe_fall_back_is_sent_again(self):
        """Review 6 (W2): the failsafe sensor on is no proof by itself - here a repetition failed before the box fell back."""
        w = make(self.clock, failsafe_entity=FAILSAFE)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 10, "10 A", False)))
        steps(self, w, 40)
        w.states[FAILSAFE] = "on"
        w.fail = RuntimeError("keba nicht erreichbar")
        steps(self, w, 15)               # a repetition fails
        w.fail = None
        w.states[CURRENT] = "6"          # the box fell back
        steps(self, w, 5)
        self.assertIn("keba", w.guard.interventions, "no foreign change")
        self.assertEqual(w.states[CURRENT], "10")
        self.assertTrue(any("Failsafe" in ln for ln in w.lines), w.lines)

    def test_m2_fallback_current_field(self):
        w = make(self.clock, fallback_current=6)
        w._svc = {"keba": wd.ServiceLink(6, 16, 15, wd.fallback_a(w.raw_devices["keba"]))}
        w._svc["keba"].mirrored = True   # review 14.12. (W1): a sensor that shows the commands
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 10, "10 A", False)))
        steps(self, w, 40)
        w.states[CURRENT] = "6"
        steps(self, w, 5)
        self.assertIn("keba", w.guard.interventions)
        steps(self, w, 40)
        w.states[CURRENT] = "13"
        steps(self, w, 5)
        self.assertNotIn("keba", w.guard.interventions, "a higher value is someone else")

    def test_m3_twice_with_an_evcc_loadpoint(self):
        w = make(self.clock)
        w.raw_devices["lp"] = {"id": "lp", "kind": "evcc", "name": "evcc Carport"}
        w._twice_since, w._twice_noted, w.wallbox_twice = None, False, None
        r1, r2 = co.Reading(), co.Reading()
        r1.power_w, r2.power_w = 11000.0, 10900.0
        w._watch_wallbox_twice(self.clock.now, {"keba": r1, "lp": r2})
        w._watch_wallbox_twice(self.clock.add(600), {"keba": r1, "lp": r2})
        self.assertEqual(w.wallbox_twice, "Carport / evcc Carport")

    def test_m4_one_phase_car(self):
        w = make(self.clock)
        w.states[POWER] = "3680"
        self.assertEqual(w._readings()["keba"].phases, 1)
        w.states[POWER] = "11040"
        self.assertEqual(w._readings()["keba"].phases, 3)

    def test_k7_timer_saves_after_a_change(self):
        w = make(self.clock)
        w._data = lambda: {}
        w._svc["keba"].sent("disable", None, True, self.clock.now.timestamp())
        self.clock.add(5)
        run(w._svc_tick())
        w._store.async_delay_save.assert_called()
        for _ in range(12):   # the allow command and its check (sent once more after 30 s)
            self.clock.add(5)
            run(w._svc_tick())
        w._store.reset_mock()
        for _ in range(4):
            self.clock.add(5)
            run(w._svc_tick())
        w._store.async_delay_save.assert_not_called()

    def test_k9_real_store_path(self):
        w = full(make(self.clock))
        w._svc["keba"].owe("current", 16, self.clock.now.timestamp())
        data = json.loads(json.dumps(co.Waechter._data(w)))
        self.assertEqual(data["wallbox_dienst"]["keba"]["owed"], [["current", 16]])
        w2 = make(self.clock)
        w2._svc_load(data["wallbox_dienst"])   # what async_start calls with this key
        self.assertEqual(w2._svc["keba"].owed, [["current", 16]])
        src = Path(co.__file__).read_text(encoding="utf-8")
        self.assertIn('self._svc_load(data.get("wallbox_dienst"))', src, "async_start loads this key")


PLUG, CHARGING = "binary_sensor.keba_plug", "binary_sensor.keba_charging_state"


class Review6Tests(Base):
    """The findings of review 6 (REVIEW6_WAECHTER_0162_KEBA.md) in the coordinator."""

    def test_w1_stop_with_a_waiting_lowering(self):
        w = full(make(self.clock))
        w.executing = True
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat(), "orig_current": 16}
        run(w._exec(Action("keba", "set_current", 10, "10 A", False)))
        self.clock.add(5)
        run(w._exec(Action("keba", "set_current", 8, "8 A", False)))   # waits for the gap
        self.assertEqual(self.amps(w), [10])
        w._svc_unsub = mock.MagicMock()
        run(w.async_stop())
        self.assertEqual(self.amps(w)[-1], 16, w.calls)
        self.assertNotIn(8, self.amps(w), "the waiting lowering never goes out")
        self.assertEqual(w.states[CURRENT], "16")
        data = json.loads(json.dumps(w._store.async_save.call_args[0][0]))
        self.assertFalse([o for o in data["wallbox_dienst"]["keba"]["owed"] if o[0] == "current" and o[1] < 16])

    def test_w2_automation_with_failsafe_sensor_on(self):
        w = make(self.clock, failsafe_entity=FAILSAFE)
        w.states[FAILSAFE] = "on"
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 10, "10 A", False)))
        steps(self, w, 40)
        orig = w._call

        async def automation(domain, service, data):   # an automation sets 8 A again after every command
            await orig(domain, service, data)
            if service == "set_current":
                w.states[CURRENT] = "8"

        w._call = automation
        w.states[CURRENT] = "8"
        n = len(self.amps(w))
        steps(self, w, 300)
        self.assertNotIn("keba", w.guard.interventions, "the guard lets go")
        self.assertLessEqual(len(self.amps(w)) - n, 2, self.amps(w)[n:])
        self.assertEqual(w.states[CURRENT], "8")

    def test_w2_failsafe_sensor_off_rules_out_a_fall_back(self):
        w = make(self.clock, failsafe_entity=FAILSAFE, fallback_current=6)
        w._svc = {"keba": wd.ServiceLink(6, 16, 15, 6)}
        w._svc["keba"].mirrored = True   # review 14.12. (W1): a sensor that shows the commands
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 10, "10 A", False)))
        steps(self, w, 40)
        w.states[CURRENT] = "6"
        steps(self, w, 5)
        self.assertIs(w._svc["keba"].failsafe_on, False)
        self.assertNotIn("keba", w.guard.interventions, "failsafe off: 6 A is someone else")

    def test_m1_pause_resumed_on_the_phases_set(self):
        w = make(self.clock, may_pause=True)
        now = self.clock.now.isoformat()
        w.guard.interventions["keba"] = {"since": now, "phases": 1, "one_phase": True,
                                         "paused": {"since": now, "phases": 1, "new_iv": True}}
        run(w._exec(Action("keba", "wb_pause", None, "pausiert", False)))
        iv = w.guard.interventions["keba"]
        self.assertEqual((iv["paused"]["phases"], iv["phases"], iv["one_phase"]), (3, 3, False))

    def test_m2_rest_after_someone_else(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 8, "8 A", False)))
        self.clock.add(40)
        w.states[CURRENT] = "12"
        run(w._svc_step(self.clock.now))
        self.assertNotIn("keba", w.guard.interventions)
        self.assertGreaterEqual(w.guard._rest_until["keba"], self.clock.now + timedelta(minutes=10))
        self.assertTrue(any("10 min in Ruhe" in ln for ln in w.lines), w.lines)

    def test_m3_enable_sent_again_until_the_box_charges(self):
        w = make(self.clock, online=False, plug_entity=PLUG, charging_entity=CHARGING)
        w.states.update({PLUG: "on", CHARGING: "off", POWER: "0"})
        w._svc["keba"].sent("disable", None, True, self.clock.now.timestamp())
        self.clock.add(30)
        run(w._exec(Action("keba", "wb_resume", None, "erlaubt", False)))
        steps(self, w, 200)                 # the box was gone (WLAN), both enable commands got lost
        self.assertGreater(w.calls.count(("keba.enable", {})), 2, w.calls)
        w.states.update({CHARGING: "on", POWER: "11000"})
        n = w.calls.count(("keba.enable", {}))
        steps(self, w, 300)
        self.assertLessEqual(w.calls.count(("keba.enable", {})), n + 1, "charging: done")
        self.assertFalse(w._svc["keba"].checks)

    def test_m3_enable_given_up_with_a_notification(self):
        w = make(self.clock, online=False, plug_entity=PLUG, charging_entity=CHARGING)
        w.states.update({PLUG: "on", CHARGING: "off", POWER: "0"})
        w._svc["keba"].sent("disable", None, True, self.clock.now.timestamp())
        self.clock.add(30)
        run(w._exec(Action("keba", "wb_resume", None, "erlaubt", False)))
        steps(self, w, 3600)
        push = [c for c in w.calls if c[0] == "notify.handy"]
        self.assertEqual(len(push), 1, w.lines)
        self.assertIn("erlaube das Laden selbst", push[0][1]["message"])

    def test_k2_owed_release_dropped_when_set_by_hand_meanwhile(self):
        w = make(self.clock)
        w.guard.interventions["keba"] = {"since": self.clock.now.isoformat()}
        run(w._exec(Action("keba", "set_current", 6, "6 A", False)))
        w.states[ONLINE] = "off"
        w.guard.interventions.pop("keba")
        run(w._exec(Action("keba", "set_current", 16, "16 A", False)))
        stored = json.loads(json.dumps({"keba": w._svc["keba"].to_dict()}))
        self.clock.add(3 * 86400)
        w2 = make(self.clock)
        w2._log = lambda a, shadow, **_: w2.lines.append(a.text)
        w2._svc_load(stored)
        w2.states[CURRENT] = "10"            # set by hand while Home Assistant was off
        steps(self, w2, 30)
        self.assertEqual(self.amps(w2), [], w2.lines)
        self.assertTrue(any("anders gesetzt" in ln for ln in w2.lines), w2.lines)

    def test_k4_removed_device_still_disabled_gets_a_line(self):
        w = make(self.clock)
        w._svc_load({"keba": {}, "alt": {"disabled": True, "owed": [["enable", None]], "name": "Garage"},
                     "ok": {"disabled": False, "owed": []}})
        lines = [ln for ln in w.lines if "entfernt" in ln]
        self.assertEqual(len(lines), 1, w.lines)
        self.assertIn("Garage", lines[0])

    def test_k4_name_kept_in_the_store(self):
        w = full(make(self.clock))
        data = json.loads(json.dumps(co.Waechter._data(w)))
        self.assertEqual(data["wallbox_dienst"]["keba"]["name"], "Carport")


def _data_svc(self):
    return {k: v.to_dict() for k, v in self._svc.items()}


co.Waechter._data_svc = _data_svc   # the part of _data() for this kind (the whole _data needs the full coordinator)


if __name__ == "__main__":
    unittest.main()
