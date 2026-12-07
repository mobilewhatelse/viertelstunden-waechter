"""Precautionary lock for a switchable socket (0.16.2, user wish: "a washing machine may only be switched on while the power is
below about 8 to 9 kW"). A device of the kind *switchable* with a start power > 0: while it does not run and the headroom is
smaller than its start power, the guard keeps the socket off, and switches it on again once the start fits. Never while the
device runs (power of the socket above *counts as running above*). Offline, no Home Assistant needed."""

from __future__ import annotations

import unittest
from datetime import timedelta

from sim import START, engine

R = engine.Reading
LIMIT, MARGIN = 10.0, 0.5   # target 9.5 kW
IDLE = 5.0   # minutes a socket must have been idle before its first lock (field *rest after the run*, the shortest; default 30)


def wm(**kw):
    d = {"id": "wm", "name": "Waschmaschine", "kind": "switch", "priority": 5, "start_kw": 2.5, "min_power_w": 5,
         "start_idle_min": IDLE}
    d.update(kw)
    return engine.DeviceConfig.from_dict(d)


class Socket:
    """The washing machine at a socket with power measurement. `on` = the socket, `wants` = the program was started at the
    machine (it runs only while the socket is on). `power(t)` overrides the power of a running machine (program pauses)."""

    def __init__(self, on=True, wants=False, follows=True, power=None, has_sensor=True):
        self.on, self.wants, self.follows, self.power, self.has_sensor = on, wants, follows, power, has_sensor
        self.calls: list[str] = []

    def reading(self, t=0.0):
        run_w = self.power(t) if self.power else 2200.0
        w = (run_w if self.wants else 1.0) if self.on else 0.0
        return R(power_w=w if self.has_sensor else None, is_on=self.on)

    def apply(self, acts):
        for a in acts:
            if a.device_id != "wm":
                continue
            if a.kind in ("pc_switch_off", "turn_off"):
                self.calls.append(a.kind)
                if self.follows:
                    self.on = False
            elif a.kind in ("pc_switch_on", "turn_on"):
                self.calls.append(a.kind)
                self.on = True


def drive(guard, sock, house_kw, minutes, start=START, log=None, t0=0.0):
    log = [] if log is None else log
    for i in range(int(round(minutes * 3))):
        t = start + timedelta(seconds=20 * i)
        tm = t0 + i / 3.0
        r = sock.reading(tm)
        grid = house_kw(tm) + (r.power_w or 0.0) / 1000.0
        acts = guard.step(t, grid, None, {"wm": r}, LIMIT, MARGIN, True)
        sock.apply(acts)
        log += [(tm, a) for a in acts]
    return log


def texts(log):
    return [a.text for _, a in log if a.text]


def kinds(log, *k):
    return [t for t, a in log if a.kind in k]


class SocketLockTests(unittest.TestCase):
    def test_kept_off_while_the_start_does_not_fit_and_on_again_when_it_does(self):
        guard, sock = engine.Guard([wm()]), Socket()
        log = drive(guard, sock, lambda t: 8.5 if t < 15 else 3.0, 25)
        offs, ons = kinds(log, "pc_switch_off"), kinds(log, "pc_switch_on")
        self.assertEqual(len(offs), 1, texts(log))
        self.assertTrue(IDLE <= offs[0] <= IDLE + 0.5, offs)
        off_text = next(a.text for _, a in log if a.kind == "pc_switch_off")
        self.assertIn("Vorsorgliche Sperre: Waschmaschine ausgeschaltet (Spielraum 1,0 kW, Anlauf 2,5 kW)", off_text)
        self.assertEqual(len(ons), 1, texts(log))
        self.assertTrue(17.0 <= ons[0] <= 18.5, ons)
        self.assertIn("wieder eingeschaltet (Spielraum", next(a.text for _, a in log if a.kind == "pc_switch_on"))
        self.assertTrue(sock.on)
        self.assertFalse(guard.interventions, "the normal control is not involved")
        self.assertTrue(all(not a.intervention for _, a in log), "no reduction: no push, no count")
        self.assertNotIn("Sperrkontakt", " ".join(texts(log)))

    def test_the_machine_started_at_the_device_runs_once_the_socket_is_on(self):
        guard, sock = engine.Guard([wm()]), Socket()
        drive(guard, sock, lambda t: 8.5, 8)
        self.assertFalse(sock.on)
        sock.wants = True   # program chosen at the machine (start time / remote start): it waits for the socket
        drive(guard, sock, lambda t: 8.5, 5, start=START + timedelta(minutes=8), t0=8)
        self.assertFalse(sock.on, "no room: stays off")
        log = drive(guard, sock, lambda t: 3.0, 6, start=START + timedelta(minutes=13), t0=13)
        self.assertTrue(sock.on)
        self.assertEqual(sock.reading().power_w, 2200.0)
        # running now: never switched off by the precautionary lock, even when the house goes up again
        log = drive(guard, sock, lambda t: 6.5, 20, start=START + timedelta(minutes=19), t0=19)
        self.assertEqual(kinds(log, "pc_switch_off"), [], texts(log))

    def test_a_running_machine_is_never_switched_off_in_advance(self):
        guard, sock = engine.Guard([wm()]), Socket(wants=True)
        log = drive(guard, sock, lambda t: 6.0, 30)   # 6 + 2.2 kW: room 1.3 kW < 2.5 kW, but it runs
        self.assertEqual(log, [], texts(log))
        self.assertFalse(guard.precaution)

    def test_a_pause_in_the_program_below_counts_as_running_is_no_reason_to_switch_off(self):
        # the machine runs, then pauses for 4 minutes at 3 W (soaking, pumping), then goes on: never locked in between
        power = lambda t: 3.0 if 10 <= t < 14 else 2200.0
        guard, sock = engine.Guard([wm()]), Socket(wants=True, power=power)
        # 7.2 + 2.2 kW stays below the target (no normal control); in the pause the room is 2.3 kW < 2.5 kW
        log = drive(guard, sock, lambda t: 7.2, 25)
        self.assertEqual(log, [], texts(log))
        # ... but after a longer stillness (the program has ended) it is
        sock.power = lambda t: 2200.0 if t < 30 else 1.0
        log = drive(guard, sock, lambda t: 7.2 if t < 30 else 8.5, 20, start=START + timedelta(minutes=25), t0=25)
        offs = kinds(log, "pc_switch_off")
        self.assertEqual(len(offs), 1, texts(log))
        self.assertGreaterEqual(offs[0], 30 - 1 / 3 + IDLE - 0.01, "5 minutes after the last cycle in which it ran")

    def test_a_socket_that_was_off_is_never_touched(self):
        guard, sock = engine.Guard([wm()]), Socket(on=False)
        log = drive(guard, sock, lambda t: 8.5 if t < 20 else 2.0, 40)
        self.assertEqual(log, [])
        self.assertEqual(sock.calls, [])
        self.assertFalse(sock.on, "never switched on by itself")

    def test_switched_on_by_the_user_during_the_lock_goes_off_again_after_the_rest(self):
        guard, sock = engine.Guard([wm(start_gap_min=3)]), Socket()
        log = drive(guard, sock, lambda t: 8.5, 8)
        self.assertFalse(sock.on)
        sock.on = True   # switched on at the socket or in the app, the machine is not started
        log = drive(guard, sock, lambda t: 8.5, 6, start=START + timedelta(minutes=8), t0=8)
        notes = [(t, a) for t, a in log if "nicht vom Wächter" in a.text]
        self.assertEqual(len(notes), 1, texts(log))
        self.assertNotIn(notes[0][1].kind, ("pc_switch_on",), "nothing is sent for it: the socket is on already")
        offs = kinds(log, "pc_switch_off")
        self.assertEqual(len(offs), 1, texts(log))
        self.assertGreaterEqual(offs[0] - notes[0][0], IDLE - 0.01, "only after the rest after the run (review 2, A4)")
        self.assertFalse(sock.on)

    def test_switched_on_by_the_user_and_started_is_never_switched_off(self):
        guard, sock = engine.Guard([wm(start_gap_min=3)]), Socket()
        drive(guard, sock, lambda t: 8.5, 8)
        sock.on, sock.wants = True, True   # switched on and the program started right away
        log = drive(guard, sock, lambda t: 6.0, 30, start=START + timedelta(minutes=8), t0=8)
        self.assertEqual(kinds(log, "pc_switch_off"), [], texts(log))
        self.assertTrue(sock.on)
        self.assertFalse(guard.precaution)

    def test_observe_mode_sends_nothing(self):
        guard, sock = engine.Guard([wm()]), Socket()
        guard.real_effect = False
        log = drive(guard, sock, lambda t: 8.5 if t < 10 else 2.0, 20)
        self.assertTrue(log)
        self.assertTrue(all(a.kind == "log" for _, a in log), [a.kind for _, a in log])
        self.assertIn("hätte vorsorglich ausgeschaltet (Spielraum 1,0 kW, Anlauf 2,5 kW)", " ".join(texts(log)))
        self.assertIn("hätte wieder eingeschaltet", " ".join(texts(log)))
        self.assertTrue(sock.on)
        self.assertEqual(sock.calls, [])

    def test_observe_only_at_the_device(self):
        guard, sock = engine.Guard([wm(observe_only=True)]), Socket()
        log = drive(guard, sock, lambda t: 8.5, 10)
        self.assertTrue(all(a.kind == "log" for _, a in log))
        self.assertTrue(sock.on)

    def test_never_longer_than_the_maximum_time(self):
        guard, sock = engine.Guard([wm(start_max_min=30)]), Socket()
        log = drive(guard, sock, lambda t: 8.5, 80)
        offs, ons = kinds(log, "pc_switch_off"), kinds(log, "pc_switch_on")
        self.assertEqual(ons[0] - offs[0], 30.0, texts(log))
        self.assertTrue(any("Höchstdauer (30 min)" in x for x in texts(log)))
        self.assertEqual(len(offs), 2)
        self.assertGreaterEqual(offs[1] - ons[0], 30.0, "a pause of the same length")

    def test_daily_limit(self):
        guard, sock = engine.Guard([wm(start_max_min=240, start_day_h=1)]), Socket()
        log = drive(guard, sock, lambda t: 8.5, 120)
        offs, ons = kinds(log, "pc_switch_off"), kinds(log, "pc_switch_on")
        self.assertEqual(len(offs), 1)
        self.assertAlmostEqual(ons[0] - offs[0], 60.0, delta=0.4)
        self.assertEqual(sum("Tagesgrenze (1 h)" in x for x in texts(log)), 1)
        self.assertTrue(sock.on)
        self.assertAlmostEqual(guard.day_state()["wm"]["s"], 3600, delta=20)

    def test_gap_between_lock_and_release(self):
        guard, sock = engine.Guard([wm(start_gap_min=4)]), Socket()
        log = drive(guard, sock, lambda t: 8.5 if t < IDLE + 0.4 else 2.0, 15)
        offs, ons = kinds(log, "pc_switch_off"), kinds(log, "pc_switch_on")
        self.assertEqual((len(offs), len(ons)), (1, 1), texts(log))
        self.assertGreaterEqual(ons[0] - offs[0], 4.0 - 0.01)

    def test_a_lock_that_does_not_show_is_given_up(self):
        guard, sock = engine.Guard([wm()]), Socket(follows=False)
        log = drive(guard, sock, lambda t: 8.5, 12)
        self.assertTrue(any("nicht übernommen" in x for x in texts(log)), texts(log))
        self.assertEqual(len(kinds(log, "pc_switch_off")), 1, "not tried again every cycle")
        self.assertFalse(any("nicht vom Wächter" in x for x in texts(log)), "it never went off: no user")

    def test_restart_gives_the_socket_back(self):
        guard, sock = engine.Guard([wm()]), Socket()
        drive(guard, sock, lambda t: 8.5, 8)
        saved = guard.to_dict()
        self.assertIn("wm", saved["precaution"])
        fresh = engine.Guard([wm()])
        fresh.load(saved)
        acts = fresh.release_all(START + timedelta(minutes=9), {"wm": sock.reading()}, "Neustart")
        self.assertEqual([a.kind for a in acts], ["log", "pc_switch_on"])
        fresh.forget()
        self.assertFalse(fresh.precaution)

    def test_condition_entity_off_frees_and_never_locks(self):
        guard, sock = engine.Guard([wm()]), Socket()
        drive(guard, sock, lambda t: 8.5, 8)
        self.assertFalse(sock.on)
        acts = []
        for i in range(3):
            r = sock.reading()
            r.allowed = False
            acts += guard.step(START + timedelta(minutes=8, seconds=20 * i), 8.5, None, {"wm": r}, LIMIT, MARGIN, True)
            sock.apply(acts)
        self.assertIn("pc_switch_on", [a.kind for a in acts])
        guard2, sock2 = engine.Guard([wm()]), Socket()
        acts = []
        for i in range(30):
            r = sock2.reading()
            r.allowed = False
            acts += guard2.step(START + timedelta(seconds=20 * i), 8.5, None, {"wm": r}, LIMIT, MARGIN, True)
        self.assertEqual(acts, [])

    def test_running_entity_wins_over_the_power(self):
        guard = engine.Guard([wm()])
        acts = []
        for i in range(40):
            acts += guard.step(START + timedelta(seconds=20 * i), 8.5, None, {"wm": R(power_w=0.0, is_on=True, running=True)},
                               LIMIT, MARGIN, True)
        self.assertEqual(acts, [])

    def test_without_power_sensor_never_locked_said_once(self):
        guard, sock = engine.Guard([wm()]), Socket(has_sensor=False)
        log = drive(guard, sock, lambda t: 8.5, 10)
        self.assertEqual([a.kind for _, a in log], ["log"])
        self.assertIn("keinen Leistungssensor", log[0][1].text)

    def test_after_the_normal_control_gave_it_back_the_gap_counts(self):
        guard, sock = engine.Guard([wm(start_gap_min=3, hold_min=5)]), Socket(wants=True)
        # running and too much: the normal control switches it off (an intervention), gives it back when there is room
        log = drive(guard, sock, lambda t: 9.0 if t < 8 else 1.0, 20)
        self.assertIn("turn_off", [a.kind for _, a in log])
        ons = kinds(log, "turn_on")
        self.assertTrue(ons, texts(log))
        sock.wants = False   # the machine finished meanwhile
        log2 = drive(guard, sock, lambda t: 8.5, 15, start=START + timedelta(minutes=20), t0=20)
        offs = kinds(log2, "pc_switch_off")
        self.assertTrue(offs, texts(log2))
        self.assertGreaterEqual(offs[0] - ons[-1], 3.0)

    def test_start_power_0_is_the_behaviour_of_before(self):
        """Field 0 or missing at a switch: the same actions and values as before, the new code is never reached."""
        def scenario(dev):
            guard = engine.Guard([dev], engine.STRATEGY_ORDER)
            sock = Socket(wants=True)
            out = []
            for i in range(90):
                t = START + timedelta(seconds=20 * i)
                r = sock.reading()
                grid = (9.0 if i < 30 else 2.0 if i < 60 else 8.8) + (r.power_w or 0.0) / 1000.0
                acts = guard.step(t, grid, None, {"wm": r}, LIMIT, MARGIN, True)
                sock.apply(acts)
                if i == 70:
                    sock.wants = False
                out += [(a.kind, a.text) for a in acts]
            return out, guard
        base = {"id": "wm", "name": "WM", "kind": "switch", "priority": 2, "min_power_w": 100}
        old, g_old = scenario(engine.DeviceConfig.from_dict(base))
        off, g_off = scenario(engine.DeviceConfig.from_dict({**base, "start_kw": 0}))
        self.assertEqual(old, off)
        self.assertTrue(any(k == "turn_off" for k, _ in old))
        self.assertNotIn("precaution", g_off.values)
        self.assertEqual(g_off.to_dict(), {"interventions": g_off.interventions})

    def test_other_kinds_are_still_not_locked(self):
        th = engine.DeviceConfig.from_dict({"id": "wm", "name": "Heizstab", "kind": "throttle", "start_kw": 5.0})
        guard = engine.Guard([th])
        acts = []
        for i in range(40):
            acts += guard.step(START + timedelta(seconds=20 * i), 8.5, None, {"wm": R(power_w=0.0, value=100.0)}, LIMIT, MARGIN, True)
        self.assertFalse([a for a in acts if a.device_id == "wm" and a.kind != "log"])
        self.assertIn(engine.KIND_SWITCH, engine.PC_KINDS)

    def test_the_wish_9_kw_maps_to_the_start_power(self):
        """The user's wish 'only while the house is below about 9 kW': limit 10 kW, margin 0.5 kW (target 9.5 kW) and a start
        power of 0.5 kW keep the socket off while more than about 9 kW flow, and give it free below."""
        guard, sock = engine.Guard([wm(start_kw=0.5)]), Socket()
        log = drive(guard, sock, lambda t: 9.2 if t < 15 else 8.0, 25)
        self.assertEqual(len(kinds(log, "pc_switch_off")), 1, texts(log))
        self.assertEqual(len(kinds(log, "pc_switch_on")), 1, texts(log))


class ShadowTests(unittest.TestCase):
    """The socket was off before: never switched on by itself (the engine never locks it, so nothing is to be given back)."""

    def test_off_before_no_lock_and_nothing_to_give_back(self):
        guard = engine.Guard([wm()])
        acts = []
        for i in range(60):
            acts += guard.step(START + timedelta(seconds=20 * i), 8.5, None, {"wm": R(power_w=0.0, is_on=False)}, LIMIT, MARGIN, True)
        self.assertEqual(acts, [])
        self.assertEqual(guard.release_all(START + timedelta(minutes=21), {"wm": R(power_w=0.0, is_on=False)}, "x"), [])


def _src(name):
    from pathlib import Path
    return Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / name


class ConfigFlowTests(unittest.TestCase):
    def test_the_switch_has_the_fields_in_both_languages_and_is_validated(self):
        import ast
        import json
        for f in ("strings.json", "translations/de.json", "translations/en.json"):
            s = json.loads(_src(f).read_text(encoding="utf-8"))["config_subentries"]["switch"]
            for step in ("user", "reconfigure"):
                data, desc = s["step"][step]["data"], s["step"][step]["data_description"]
                for key in ("start_kw", "running_entity", "start_max_min", "start_gap_min", "start_day_h", "start_idle_min"):
                    self.assertIn(key, data, (f, step, key))
                    self.assertIn(key, desc, (f, step, key))
                for key in ("power_entity", "min_power_w"):   # the power of the socket itself, no second sensor
                    self.assertIn(key, data, (f, step, key))
                    self.assertIn(key, desc, (f, step, key))
            self.assertIn("start_needs_sensor", s["error"])
            self.assertIn("start_day_range", s["error"])
        de = json.loads(_src("translations/de.json").read_text(encoding="utf-8"))["config_subentries"]["switch"]["step"]["user"]
        self.assertIn("vorwählen", de["data_description"]["start_kw"], "the user must know to choose the program at the machine")
        self.assertIn("Höchstdauer", de["data_description"]["start_kw"])
        en = json.loads(_src("translations/en.json").read_text(encoding="utf-8"))["config_subentries"]["switch"]["step"]["user"]
        self.assertIn("maximum duration", en["data_description"]["start_kw"])
        tree = ast.parse(_src("config_flow.py").read_text(encoding="utf-8"))
        flow = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SwitchFlow")
        self.assertIn("_precaution_errors(u)", ast.unparse(flow))
        schema = ast.unparse(next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_device_schema"))
        sw = schema[schema.index("elif kind == KIND_SWITCH"):schema.index("elif kind == KIND_SETTING")]
        for key in ("D_START_KW", "D_RUNNING", "D_START_MAX", "D_START_GAP", "D_START_DAY", "D_START_IDLE"):
            self.assertIn(key, sw)
        self.assertEqual(sw.count("D_POWER,"), 1, "the power sensor of the socket is the one of the device (not a second field)")

    def test_validation_of_the_switch(self):
        import ast
        tree = ast.parse(_src("config_flow.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_precaution_errors")
        node.returns = None
        node.args.args[0].annotation = None
        ns = {"D_START_KW": "start_kw", "D_POWER": "power_entity", "D_RUNNING": "running_entity",
              "D_RESTORE_ORIG": "restore_original", "D_OFF_SCRIPT": "off_script", "D_START_DAY": "start_day_h"}
        exec(compile(ast.Module(body=[node], type_ignores=[]), "config_flow.py", "exec"), ns)  # noqa: S102
        fn = ns["_precaution_errors"]
        self.assertEqual(fn({"switch_entity": "switch.wm", "start_kw": 0}), {})
        self.assertEqual(fn({"switch_entity": "switch.wm", "start_kw": 2.5}), {"start_kw": "start_needs_sensor"})
        self.assertEqual(fn({"switch_entity": "switch.wm", "start_kw": 2.5, "power_entity": "sensor.wm_power"}), {})


class InfoTests(unittest.TestCase):
    def _info(self, raw):
        import ast
        from datetime import datetime
        from types import SimpleNamespace

        import messages
        import protokoll as pr
        tree = ast.parse(_src("coordinator.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Waechter")
        node = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "precaution_info")
        node.returns = None
        node.args.args[0].annotation = None
        now = datetime(2026, 12, 7, 8, 0)
        ns = {"Any": object, "KIND_SETTING": "setting", "KIND_SWITCH": "switch", "D_KIND": "kind", "D_NAME": "name",
              "D_START_KW": "start_kw", "dt_util": SimpleNamespace(now=lambda: now)}
        exec(compile(ast.Module(body=[node], type_ignores=[]), "coordinator.py", "exec"), ns)  # noqa: S102
        p = pr.Protokoll()
        for i in range(3):   # runs of the socket: no suggestion (a washing machine heats only minutes after its start)
            p.add_run("wm", {"start": now - timedelta(hours=5 - i), "spitze_w": 300, "dauer_w": 2000, "flags": 0})
        w = SimpleNamespace(protokoll=p, guard=engine.Guard([wm()]), t=messages.Messages("de"), raw_devices=raw)
        return ns["precaution_info"](w)

    def test_a_socket_with_a_start_power_shows_on_the_card(self):
        info = self._info({"wm": {"kind": "switch", "name": "Waschmaschine", "start_kw": 2.5}})
        self.assertEqual(len(info), 1)
        self.assertEqual(info[0]["name"], "Waschmaschine")
        self.assertEqual(info[0]["start_kw"], 2.5)
        self.assertIsNone(info[0]["suggestion"])
        self.assertIn("today_text", info[0])

    def test_a_socket_without_start_power_stays_out(self):
        self.assertEqual(self._info({"wm": {"kind": "switch", "name": "Waschmaschine", "start_kw": 0}}), [])
        self.assertEqual(self._info({"wm": {"kind": "switch", "name": "Waschmaschine"}}), [])


if __name__ == "__main__":
    unittest.main()
