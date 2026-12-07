"""Precautionary lock of a socket, findings of the second review of 0.16.2 (07.12.2026, docs REVIEW2_WAECHTER_0162_A/B):

- A1: the running entity *or* the measured power says "runs" (an entity that says off while the socket draws 2.2 kW never locks).
- A2: "ran last" is followed at the start of every step, also while the grid value is missing or the guard is not needed; a
  power sensor without a value counts as "ran" (never locked on an unknown ground).
- A3: never locked while *Switch on again only while* says no.
- A4/B2-1: the field *rest after the run* (default 30 min, 5 to 120) replaces the fixed 5 minutes; after the user switched the
  socket on during a lock the same rest holds. N1: the rest is counted in real (UTC) time, not on the wall clock.
- B2-2: the engine says "switched on again" only when the socket can be switched on (the coordinator writes the outcome).

Offline, no Home Assistant needed."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from sim import START, engine
from test_vorsorge_steckdose import LIMIT, MARGIN, Socket, kinds, texts

R = engine.Reading


def dev(**kw):
    d = {"id": "wm", "name": "Waschmaschine", "kind": "switch", "priority": 5, "start_kw": 2.5, "min_power_w": 5}
    d.update(kw)
    return engine.DeviceConfig.from_dict(d)


def run(guard, reading, house, minutes, t0=0.0, start=START, grid_ok=lambda t: True, enabled=lambda t: True, sock=None):
    """One cycle every 20 s. `reading(t)` gives the reading of the socket at minute t (or `sock` does); the grid is the house
    plus the socket. Returns [(minute, action)]."""
    log = []
    for i in range(int(round(minutes * 3))):
        tm = t0 + i / 3.0
        now = start + timedelta(minutes=tm)
        r = sock.reading(tm) if sock is not None else reading(tm)
        grid = house(tm) + (r.power_w or 0.0) / 1000.0 if grid_ok(tm) else None
        acts = guard.step(now, grid, None, {"wm": r}, LIMIT, MARGIN, enabled(tm))
        if sock is not None:
            sock.apply(acts)
        log += [(tm, a) for a in acts]
    return log


class FieldTests(unittest.TestCase):
    def test_the_rest_after_the_run_is_a_field_with_default_30_minutes(self):
        self.assertEqual(dev().start_idle_min, 30.0)
        self.assertEqual(dev(start_idle_min=10).start_idle_min, 10.0)
        self.assertEqual(dev(start_idle_min=1).start_idle_min, 5.0, "never below 5 minutes")
        self.assertEqual(dev(start_idle_min=500).start_idle_min, 120.0, "never above 120 minutes")
        self.assertEqual(dev(start_idle_min=None).start_idle_min, 30.0)
        self.assertFalse(hasattr(engine, "PC_IDLE_S"), "the fixed 5 minutes are gone")


def _src(name):
    from pathlib import Path
    return Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / name


class SetupTests(unittest.TestCase):
    def _switch_schema(self):
        import ast
        tree = ast.parse(_src("config_flow.py").read_text(encoding="utf-8"))
        schema = ast.unparse(next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_device_schema"))
        return schema[schema.index("elif kind == KIND_SWITCH"):schema.index("elif kind == KIND_SETTING")], schema

    def test_the_rest_field_at_the_switch_5_to_120_default_30(self):
        sw, _ = self._switch_schema()
        self.assertIn("vol.Required(D_START_IDLE, default=d.get(D_START_IDLE, 30))] = _num(5, 120, 1, 'min')", sw)
        import json
        for f in ("strings.json", "translations/de.json", "translations/en.json"):
            s = json.loads(_src(f).read_text(encoding="utf-8"))["config_subentries"]["switch"]["step"]
            for step in ("user", "reconfigure"):
                self.assertIn("start_idle_min", s[step]["data"], (f, step))
                self.assertIn("start_idle_min", s[step]["data_description"], (f, step))
        de = json.loads(_src("translations/de.json").read_text(encoding="utf-8"))["config_subentries"]["switch"]["step"]["user"]
        self.assertEqual(de["data"]["start_idle_min"], "Ruhezeit nach dem Lauf")
        self.assertIn("Läuft-Entität", de["data_description"]["start_idle_min"], "longer pauses only with a running entity")
        self.assertIn("Nur beobachten", de["data_description"]["start_idle_min"])

    def test_counts_as_running_above_has_steps_of_5_w(self):
        sw, schema = self._switch_schema()
        self.assertIn("vol.Required(D_MIN_POWER, default=d.get(D_MIN_POWER, 100))] = _num(0, 20000, 5, 'W')", sw)
        st = schema[schema.index("elif kind == KIND_SETTING"):schema.index("elif kind == KIND_THROTTLE")]
        self.assertIn("vol.Required(D_MIN_POWER, default=d.get(D_MIN_POWER, 100))] = _num(0, 20000, 5, 'W')", st)

    def test_the_start_power_hint_says_the_normal_control_may_still_switch_off(self):
        import json
        for f, words in (("translations/de.json", ("normale Regelung", "Priorität 10", "Ruhezeit")),
                         ("translations/en.json", ("normal control", "priority 10", "rest after the run"))):
            d = json.loads(_src(f).read_text(encoding="utf-8"))["config_subentries"]["switch"]["step"]["user"]["data_description"]
            for w in words:
                self.assertIn(w, d["start_kw"], (f, w))


class A1RunningEntityOrPower(unittest.TestCase):
    def test_entity_off_but_the_socket_draws_2_2_kw_is_never_switched_off(self):
        guard = engine.Guard([dev(start_idle_min=5)])
        log = run(guard, lambda t: R(power_w=2200.0, is_on=True, running=False), lambda t: 6.0, 40)
        self.assertEqual(kinds(log, "pc_switch_off"), [], texts(log))
        self.assertFalse(guard.precaution)

    def test_entity_on_without_power_still_counts_as_running(self):
        guard = engine.Guard([dev(start_idle_min=5)])
        log = run(guard, lambda t: R(power_w=0.0, is_on=True, running=True), lambda t: 8.5, 40)
        self.assertEqual(log, [], texts(log))

    def test_entity_off_and_no_power_is_locked(self):
        guard = engine.Guard([dev(start_idle_min=5)])
        log = run(guard, lambda t: R(power_w=1.0, is_on=True, running=False), lambda t: 8.5, 10)
        self.assertEqual(len(kinds(log, "pc_switch_off")), 1, texts(log))


class A2BusyFollowedInEveryStep(unittest.TestCase):
    """The machine runs 10 minutes, then something hides 10 minutes (it keeps running), then it is back in a pause of the
    program (3 W). Never switched off before the rest after the run has passed since the end of the run."""

    @staticmethod
    def _machine(pause_from):
        return lambda t: R(power_w=2200.0 if t < pause_from else 3.0, is_on=True)

    def _check(self, log, pause_from, idle):
        offs = kinds(log, "pc_switch_off")
        self.assertTrue(offs, texts(log))
        self.assertGreaterEqual(offs[0], pause_from - 1 / 3 + idle - 0.01, texts(log))

    def test_r2_the_grid_value_was_missing(self):
        guard = engine.Guard([dev(start_idle_min=5)])
        log = run(guard, self._machine(20), lambda t: 7.2 if t < 20 else 8.0, 40, grid_ok=lambda t: not 10 <= t < 20)
        self._check(log, 20, 5)

    def test_r3_the_guard_was_not_needed(self):
        guard = engine.Guard([dev(start_idle_min=5)])
        log = run(guard, self._machine(20), lambda t: 7.2 if t < 20 else 8.0, 40, enabled=lambda t: not 10 <= t < 20)
        self._check(log, 20, 5)

    def test_r5_the_power_sensor_had_no_value(self):
        guard = engine.Guard([dev(start_idle_min=5)])

        def reading(t):
            if 10 <= t < 16:
                return R(power_w=None, is_on=True)   # unavailable: the machine may still run
            return R(power_w=2200.0 if t < 10 else 3.0, is_on=True)
        log = run(guard, reading, lambda t: 7.2 if t < 16 else 8.0, 35)
        self._check(log, 16, 5)

    def test_without_start_power_nothing_is_followed(self):
        guard = engine.Guard([dev(start_kw=0)])
        run(guard, self._machine(20), lambda t: 7.2, 5, grid_ok=lambda t: False)
        self.assertEqual(guard._pc_busy, {})


class A3NeverLockedWhileTheScheduleSaysNo(unittest.TestCase):
    def test_restore_not_allowed_is_never_locked(self):
        guard = engine.Guard([dev(start_idle_min=5)])
        log = run(guard, lambda t: R(power_w=1.0, is_on=True, restore_allowed=False), lambda t: 8.5, 40)
        self.assertEqual(kinds(log, "pc_switch_off"), [], texts(log))

    def test_locked_again_once_it_allows(self):
        guard = engine.Guard([dev(start_idle_min=5)])
        log = run(guard, lambda t: R(power_w=1.0, is_on=True, restore_allowed=t >= 10), lambda t: 8.5, 20)
        offs = kinds(log, "pc_switch_off")
        self.assertEqual(len(offs), 1, texts(log))
        self.assertGreaterEqual(offs[0], 10.0)


class A4RestAfterTheRun(unittest.TestCase):
    def test_a_soaking_pause_of_15_minutes_is_protected_by_default(self):
        """B2-1: 10 min heating with 2.1 kW, then 15 min soaking at 3 W, the house goes up (cooker): no lock in the pause."""
        guard = engine.Guard([dev()])   # default rest 30 min
        power = lambda t: 2100.0 if t < 10 or 25 <= t < 35 else 3.0
        log = run(guard, lambda t: R(power_w=power(t), is_on=True), lambda t: 6.5 if t < 10 else 7.2 if t >= 25 else 8.0, 40)
        self.assertEqual(kinds(log, "pc_switch_off"), [], texts(log))

    def test_locked_only_after_the_rest_of_the_device(self):
        guard = engine.Guard([dev(start_idle_min=12)])
        log = run(guard, lambda t: R(power_w=2200.0 if t < 10 else 1.0, is_on=True), lambda t: 7.2 if t < 10 else 8.5, 30)
        offs = kinds(log, "pc_switch_off")
        self.assertEqual(len(offs), 1, texts(log))
        self.assertTrue(10 - 1 / 3 + 12 - 0.01 <= offs[0] <= 10 + 12 + 0.5, offs)

    def test_switched_on_by_the_user_the_rest_holds_then_locked_again(self):
        """R7: locked, the user switches the socket on to load the machine and does not start it yet: not off again within
        the rest; without a run in it, the lock holds again."""
        guard, sock = engine.Guard([dev(start_idle_min=30, start_gap_min=3)]), Socket()
        log = run(guard, None, lambda t: 8.5, 32, sock=sock)
        self.assertFalse(sock.on, texts(log))
        sock.on = True   # by the user, the machine is not started
        log = run(guard, None, lambda t: 8.5, 40, t0=32, sock=sock)
        notes = [t for t, a in log if "nicht vom Wächter" in a.text]
        self.assertEqual(len(notes), 1, texts(log))
        self.assertIn("30 min", next(a.text for _, a in log if "nicht vom Wächter" in a.text))
        offs = kinds(log, "pc_switch_off")
        self.assertEqual(len(offs), 1, texts(log))
        self.assertGreaterEqual(offs[0] - notes[0], 30.0 - 0.01, "not before the rest")
        self.assertLessEqual(offs[0] - notes[0], 30.5)

    def test_switched_on_by_the_user_and_started_late_in_the_rest_is_never_switched_off(self):
        guard, sock = engine.Guard([dev(start_idle_min=30, start_gap_min=3)]), Socket()
        run(guard, None, lambda t: 8.5, 32, sock=sock)
        sock.on = True
        log = run(guard, None, lambda t: 8.5, 20, t0=32, sock=sock)
        sock.wants = True   # started 20 minutes later
        log += run(guard, None, lambda t: 6.0, 30, t0=52, sock=sock)
        self.assertEqual(kinds(log, "pc_switch_off"), [], texts(log))
        self.assertTrue(sock.on)

    def test_after_a_restart_the_rest_counts_from_the_start(self):
        guard = engine.Guard([dev(start_idle_min=10)])
        guard.forget()
        log = run(guard, lambda t: R(power_w=1.0, is_on=True), lambda t: 8.5, 15)
        offs = kinds(log, "pc_switch_off")
        self.assertEqual(len(offs), 1, texts(log))
        self.assertGreaterEqual(offs[0], 10.0 - 0.01)


class N1RealTime(unittest.TestCase):
    def test_the_rest_is_real_time_over_the_change_to_summer_time(self):
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo("Europe/Vienna")
        except Exception:  # noqa: BLE001 - no time zone data on this system
            self.skipTest("no tz data")
        start_utc = datetime(2027, 3, 28, 0, 40, tzinfo=timezone.utc)   # 01:40 CET; at 02:00 CET the clock jumps to 03:00 CEST
        guard = engine.Guard([dev(start_idle_min=5)])
        offs = []
        for i in range(30 * 3):
            tm = i / 3.0
            now = (start_utc + timedelta(minutes=tm)).astimezone(tz)
            p = 2200.0 if tm < 19 else 3.0   # runs until 01:59 CET
            acts = guard.step(now, (7.2 if tm < 19 else 8.0) + p / 1000.0, None, {"wm": R(power_w=p, is_on=True)}, LIMIT, MARGIN, True)
            offs += [tm for a in acts if a.kind == "pc_switch_off"]
        self.assertTrue(offs)
        self.assertGreaterEqual(offs[0], 19 - 1 / 3 + 5 - 0.01, "5 real minutes, not 61 on the wall clock")


class B22EngineText(unittest.TestCase):
    def test_no_switched_on_again_while_the_schedule_says_no(self):
        guard = engine.Guard([dev(start_idle_min=5)])
        log = run(guard, lambda t: R(power_w=1.0 if t < 6 else 0.0, is_on=t < 6, restore_allowed=t < 15),
                  lambda t: 8.5 if t < 15 else 2.0, 25)
        ons = [a for _, a in log if a.kind == "pc_switch_on"]
        self.assertEqual(len(ons), 1, texts(log))
        self.assertNotIn("wieder eingeschaltet", ons[0].text)
        self.assertIn("Waschmaschine", ons[0].text)

    def test_switched_on_again_when_it_can(self):
        guard, sock = engine.Guard([dev(start_idle_min=5)]), Socket()
        log = run(guard, None, lambda t: 8.5 if t < 15 else 2.0, 25, sock=sock)
        ons = [a for _, a in log if a.kind == "pc_switch_on"]
        self.assertEqual(len(ons), 1, texts(log))
        self.assertIn("wieder eingeschaltet", ons[0].text)


if __name__ == "__main__":
    unittest.main()
