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
        if h.recharging and sensor:   # measured in every cycle while the recharge runs (before this cycle's release)
            st["seen"] = max(st["seen"], h.recharge_kw)
        for a in acts:
            if a.kind == "battery_release":
                st["releases"].append(now)
                if h.recharging and st.get("room_start") is not None and not sensor:   # released during our recharge:
                    # needs more room - since review B2 one step over what it asked for (forecast.recharge_guess)
                    st["seen"] = max(st["seen"], forecast.recharge_guess(st["room_start"], st["need_start"], power_w / 1000.0))
                h.recharging, st["follow"] = False, False
            elif a.kind == "battery_restore":
                st["back"], st["follow"] = now.isoformat(), True
        if st["follow"] and not h.recharging and not h.bat_released:
            need = max(power_w / 1000.0, st["seen"])
            others = [i for i in g.interventions if i != "bat"]
            if f(now, st["back"], g.values.get("room_kw"), need, held=bool(others), idle=g.state == "idle") is None:
                h.recharging, st["room_start"], st["need_start"] = True, g.values.get("room_kw"), need
                st["starts"].append(now)

    sim.run(h, g, minutes, limit=5.0, margin=0.5, after=after)
    return st


class SwingTests(unittest.TestCase):
    def check(self, st, most: int):
        """At most one release per quarter hour, at most `most` in 2 hours (before 0.16.3: 8, one every 15 minutes), and the
        last hour without any (no swing every 10-15 minutes)."""
        rel = st["releases"]
        shown = [t.strftime("%H:%M:%S") for t in rel]
        per_q: dict = {}
        for t in rel:
            per_q[forecast.floor_quarter(t)] = per_q.get(forecast.floor_quarter(t), 0) + 1
        self.assertTrue(all(n <= 1 for n in per_q.values()), shown)
        self.assertLessEqual(len(rel), most, shown)
        self.assertFalse([t for t in rel if t >= sim.START + timedelta(hours=1)], shown)

    def test_relief_set_to_the_charging_power(self):
        self.check(swing(1800.0, sensor=False), 1)

    def test_relief_lower_but_battery_power_sensor_measures_the_charge(self):
        self.check(swing(800.0, sensor=True), 1)

    def test_relief_lower_without_sensor(self):
        # the default relief of 800 W and no battery power sensor: the guard cannot know the 1.8 kW beforehand. The first
        # recharge in a later quarter hour may be released once more; then it asks for more room than it started with.
        self.check(swing(800.0, sensor=False), 2)


if __name__ == "__main__":
    unittest.main()
