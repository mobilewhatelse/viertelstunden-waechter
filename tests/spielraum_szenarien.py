"""Scenarios for the switch *Use the saved budget of the quarter hour (Beta)* (0.16.2, concept 0.16.2 a): the same house runs
with any engine module, so the trace of 0.16.1 (tests/fixtures/spielraum_0161.json, made once with the engine of 0.16.1) can be
compared action for action with the switch off. Load jumps, a slow wallbox, a restart in the quarter hour, missing values."""

from __future__ import annotations

from datetime import timedelta

STEP_S = 20


def _house_kw(name: str, t_min: float) -> float:
    """The house without the car and without the devices of the guard."""
    q = t_min % 15
    if name == "jump":                       # +4 kW from minute 12 of every quarter hour
        return 1.2 + (4.0 if q >= 12 else 0.0)
    if name == "cycle":                      # a 2 kW heat pump in a 7/8-minute cycle, base 0.6 to 2.5 kW
        base = 0.6 + 1.9 * ((int(t_min * 7) % 23) / 22.0)
        return base + (2.0 if int(t_min) % 15 < 7 else 0.0)
    if name == "early":                      # quiet first half, 3 kW more in the second half
        return 0.8 + (3.0 if q >= 7 else 0.0)
    return 1.5


def run(engine, name: str, minutes: int = 120, *, slow_wb: bool = False, gap: tuple[float, float] | None = None,
        restart_at: float | None = None, reserve: float = 0.0, saved_budget: bool = False, limit: float = 10.0,
        margin: float = 0.2, start=None, with_wb: bool = True, with_switch: bool = False, gap_known: bool = True):
    """One car (16 A three-phase, always wants more) behind the guard; returns (actions as text, quarter averages, guard).
    `gap_known`: the guard has measured the interval of the wallbox's power sensor (60 s slow, 20 s otherwise); False as after a
    start, without a power sensor or with evcc (an evcc loadpoint is a wallbox for the engine, its interval is never measured)."""
    D, R = engine.DeviceConfig, engine.Reading
    devs = []
    if with_wb:
        devs.append(D(id="wb", name="Wallbox", kind="wallbox", priority=1))
    if with_switch:
        devs.append(D(id="pool", name="Pool", kind="switch", priority=2, min_power_w=150, power_w=2500))

    def make():
        g = engine.Guard(devs, engine.STRATEGY_COMFORT, engine.V1, "en")   # English: the trace does not depend on German number formats
        if saved_budget:
            g.use_saved_budget = True
        return g

    guard = make()
    cur, car_kw, pool_on, reported = 16, 0.0, True, (-1e9, 0.0)
    counter = 1000.0
    out, quarters = [], []
    q_e, q_start = 0.0, start
    for i in range(int(minutes * 60 / STEP_S)):
        t = i * STEP_S / 60.0
        now = start + timedelta(minutes=t)
        if now - q_start >= timedelta(minutes=15):
            quarters.append(round(q_e / 0.25, 3))
            q_e, q_start = 0.0, q_start + timedelta(minutes=15)
        if restart_at is not None and abs(t - restart_at) < 1e-9:
            saved = guard.quarter_state()
            iv = guard.to_dict()
            guard = make()
            guard.load(iv)
            guard.resume_quarter(saved)
        car_kw += (cur * engine.V3 / 1000.0 - car_kw) * 0.7
        grid = _house_kw(name, t) + car_kw + (2.5 if with_switch and pool_on else 0.0)
        counter += grid * STEP_S / 3600.0
        q_e += grid * STEP_S / 3600.0
        if slow_wb and i * STEP_S - reported[0] >= 60:
            reported = (i * STEP_S, car_kw)
        wb_kw = reported[1] if slow_wb else car_kw
        readings = {}
        if with_wb:
            readings["wb"] = R(power_w=wb_kw * 1000.0, current_a=cur, phases=3, power_gap_s=(60.0 if slow_wb else float(STEP_S)) if gap_known else None)
        if with_switch:
            readings["pool"] = R(power_w=2500.0 if pool_on else 0.0, is_on=pool_on)
        missing = gap is not None and gap[0] <= t < gap[1]
        acts = guard.step(now, None if missing else grid, None if missing else counter, readings, limit, margin, True,
                          reserve, "Prognose" if reserve else "")
        for a in acts:
            if a.device_id == "wb" and a.kind == "set_current":
                cur = int(a.value)
            elif a.device_id == "pool" and a.kind in ("turn_off", "turn_on"):
                pool_on = a.kind == "turn_on"
            out.append(f"{t:7.2f} {a.device_id} {a.kind} {a.value} | {a.text}")
    quarters.append(round(q_e / 0.25, 3))
    return out, quarters, guard


# the scenarios of the comparison with 0.16.1: name -> keyword arguments of run()
CASES = {
    "jump": {"name": "jump"},
    "jump_slow": {"name": "jump", "slow_wb": True},
    "cycle": {"name": "cycle"},
    "cycle_slow": {"name": "cycle", "slow_wb": True},
    "early": {"name": "early"},
    "gap": {"name": "cycle", "gap": (31.0, 33.0)},
    "gap_long": {"name": "cycle", "gap": (50.0, 52.0)},
    "restart": {"name": "early", "restart_at": 37.0},
    "reserve": {"name": "cycle", "reserve": 0.8},
    "switch_only": {"name": "jump", "with_wb": False, "with_switch": True, "limit": 5.0},
    "wb_and_switch": {"name": "cycle", "with_switch": True},
}
