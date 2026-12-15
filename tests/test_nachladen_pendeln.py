"""Field case 15.12.2026 (0.16.2/0.16.3): the battery swings between release and recharge.

The guard releases the battery (grid import over the target), takes it back after the hold, and in the same cycle the
recharge time of the coordinator started charging the battery from the grid again - without asking whether there is room
for it. House and car 3.2 kW + recharge 1.8 kW = 5.0 kW over the target of 4.5 kW: a new release, every 12-18 minutes.

Since 0.16.3 the recharge from the grid starts only (forecast.recharge_wait):
- not in the quarter hour in which the battery was taken back,
- not while the guard holds another device,
- only with room for the expected charging power plus 0.2 kW.
The coordinator side (coordinator._battery_step) is in tests/install/coord_step_test.py; here the rule itself and a
2-hour run of the house model with the real engine.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import sim
import forecast

engine = sim.engine
TZ = timezone(timedelta(hours=1))
T = datetime(2026, 12, 15, 22, 5, tzinfo=TZ)


def rule():
    """The rule of the coordinator; before 0.16.3 there was none (the recharge started as soon as it was due)."""
    return getattr(forecast, "recharge_wait", None) or (lambda *a, **k: None)


class RechargeWaitTests(unittest.TestCase):
    def test_not_in_the_quarter_hour_of_the_take_back(self):
        f = rule()
        back = T.isoformat()
        self.assertEqual(f(T + timedelta(minutes=9), back, 5.0, 1.0), "quarter")      # 22:14, taken back 22:05
        self.assertIsNone(f(T + timedelta(minutes=10), back, 5.0, 1.0))               # 22:15: the next quarter hour

    def test_only_with_room_for_the_charging_power_and_two_tenths(self):
        f = rule()
        self.assertEqual(f(T, None, 1.99, 1.8), "room")
        self.assertIsNone(f(T, None, 2.0, 1.8))
        self.assertEqual(f(T, None, None, 1.8), "room")          # room not known (grid value missing): wait
        self.assertEqual(f(T, None, -1.0, 1.8), "room")          # headroom not held yet after a change

    def test_not_while_the_guard_holds_another_device(self):
        self.assertEqual(rule()(T, None, 9.0, 1.8, held=True), "held")

    def test_guard_not_needed_no_room_asked(self):
        self.assertIsNone(rule()(T, None, None, 1.8, idle=True))
        self.assertEqual(rule()(T, T.isoformat(), None, 1.8, idle=True), "quarter")

    def test_bad_time_of_the_take_back_is_ignored(self):
        self.assertIsNone(rule()(T, "kaputt", 5.0, 1.0))


def swing(power_w: float, sensor: bool, minutes: int = 120):
    """House and car 3.2 kW, limit 5 kW, margin 0.5 kW, the battery recharges with 1.8 kW from the grid (running at the
    start). The battery part of the coordinator in short: a release stops the recharge, a take-back starts the following of
    the charge, the recharge starts again by the rule. Expected charging power = max(relief, measured while recharging)."""
    h = sim.House(base_kw=3.2, car=False, pool=False, heater=False, battery=True, soc=50.0)
    h.bat_kw, h.recharge_kw, h.recharging = 1.8, 1.8, True
    g = engine.Guard([engine.DeviceConfig(id="bat", name="Batterie", kind="battery", priority=10, power_w=power_w, min_soc=30)])
    st = {"back": None, "follow": True, "seen": 0.0, "releases": [], "starts": []}
    f = rule()

    def after(now, acts):
        for a in acts:
            if a.kind == "battery_release":
                st["releases"].append(now)
                h.recharging, st["follow"] = False, False
            elif a.kind == "battery_restore":
                st["back"], st["follow"] = now.isoformat(), True
        if h.recharging and sensor:
            st["seen"] = max(st["seen"], h.recharge_kw)
        if st["follow"] and not h.recharging and not h.bat_released:
            need = max(power_w / 1000.0, st["seen"])
            others = [i for i in g.interventions if i != "bat"]
            if f(now, st["back"], g.values.get("room_kw"), need, held=bool(others), idle=g.state == "idle") is None:
                h.recharging = True
                st["starts"].append(now)

    sim.run(h, g, minutes, limit=5.0, margin=0.5, after=after)
    return st


class SwingTests(unittest.TestCase):
    def check(self, st):
        rel = st["releases"]
        per_q = {}
        for t in rel:
            q = forecast.floor_quarter(t)
            per_q[q] = per_q.get(q, 0) + 1
        self.assertTrue(all(n <= 1 for n in per_q.values()), [t.strftime("%H:%M:%S") for t in rel])
        gaps = [(b - a).total_seconds() / 60 for a, b in zip(rel, rel[1:])]
        self.assertFalse([x for x in gaps if x <= 20], [t.strftime("%H:%M:%S") for t in rel])   # no swing every 10-15 min
        self.assertLessEqual(len(rel), 2, [t.strftime("%H:%M:%S") for t in rel])

    def test_relief_set_to_the_charging_power(self):
        self.check(swing(1800.0, sensor=False))

    def test_relief_lower_but_battery_power_sensor_measures_the_charge(self):
        self.check(swing(800.0, sensor=True))

    def test_relief_lower_without_sensor_at_most_one_release_per_quarter_hour(self):
        # without a better number the guard cannot know the 1.8 kW: the recharge may start in a later quarter hour and be
        # released again, but never twice in one quarter hour
        st = swing(800.0, sensor=False)
        per_q = {}
        for t in st["releases"]:
            per_q[forecast.floor_quarter(t)] = per_q.get(forecast.floor_quarter(t), 0) + 1
        self.assertTrue(all(n <= 1 for n in per_q.values()))


if __name__ == "__main__":
    unittest.main()
