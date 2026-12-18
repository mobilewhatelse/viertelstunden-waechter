"""Load forecast: the typical grid import per weekday and quarter hour, learned from the past (pure Python).

Every finished quarter hour adds a sample (kW) to its slot (weekday x quarter of the day). A slot keeps the last
`MAX_SAMPLES` samples, so the model follows the habits of the last weeks. The history can be bootstrapped from
hourly statistics (an hourly mean is a lower bound for its four quarters, so peaks are underestimated at first).

Per slot:  typical = median,  high = second highest sample (the highest if fewer than four samples).
A quarter hour is a *risk* if its `high` exceeds the target and at least `MIN_SAMPLES` samples exist.

With a wallbox the guard learns two models from the same quarter hours: the house without the wallbox and the wallbox
alone. `combine()` adds them sample by sample (the total as before); when the car is full or not plugged in, the house
model alone is the forecast, so a usual evening charging does not show as a risk on a day it cannot happen.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any

SLOTS_PER_DAY = 96
MAX_SAMPLES = 8
MIN_SAMPLES = 2
MAX_PLAUSIBLE_KW = 60.0
PLAUSIBLE_LIMITS = 4.0   # as engine.plausible_kw: an average of more than this many times the limit is no measurement


def max_kw_for(limit_kw: float | None) -> float:
    """0.16.3 (review 14.12., M2): the highest quarter-hour average the load model learns. 60 kW as before, with a limit above
    15 kW (up to 100 kW since 0.16.3) four times the limit, so a business with 65-90 kW peaks is learned."""
    try:
        lim = float(limit_kw or 0.0)
    except (TypeError, ValueError):
        lim = 0.0
    return max(MAX_PLAUSIBLE_KW, PLAUSIBLE_LIMITS * lim)

HEAT_BELOW_C = 15.0      # heating starts to add load below this outdoor temperature
COOL_ABOVE_C = 22.0      # air conditioning starts to add load above it
FIT_MIN_DAYS = 14
FIT_MIN_SPREAD = 20.0    # sum of squared degrees below/above the balance point needed to fit a slope


@dataclass(frozen=True)
class WeatherCurve:
    """Extra house load (kW, mean over the day) per kelvin below `heat_below` and above `cool_above`."""

    heat_kw_per_k: float = 0.0
    cool_kw_per_k: float = 0.0
    heat_below: float = HEAT_BELOW_C
    cool_above: float = COOL_ABOVE_C

    def extra(self, temp: float) -> float:
        return (self.heat_kw_per_k * max(0.0, self.heat_below - temp)
                + self.cool_kw_per_k * max(0.0, temp - self.cool_above))

    @property
    def active(self) -> bool:
        return self.heat_kw_per_k > 0.0 or self.cool_kw_per_k > 0.0


def fit_curve(days: list[tuple[int, float, float]]) -> tuple[WeatherCurve, dict[str, Any]]:
    """Fit the weather curve from daily records (weekday, mean house kW, mean outdoor temperature).

    The weekday mean is removed first (the weekly habit is the model's job), then the rest is regressed on the heating
    degrees (`HEAT_BELOW_C - T`) and the cooling degrees (`T - COOL_ABOVE_C`). Slopes are never negative. A slope is
    only fitted if the days show enough spread in its range; otherwise it stays 0 (no correction)."""
    info: dict[str, Any] = {"days": len(days), "heat": 0.0, "cool": 0.0, "r2": 0.0}
    if len(days) < FIT_MIN_DAYS:
        return WeatherCurve(0.0, 0.0), info
    # within-weekday regression: remove each weekday's mean from the load AND from the degrees
    groups: dict[int, list[tuple[float, float, float]]] = {}
    for wd, kw, t in days:
        groups.setdefault(wd, []).append((max(0.0, HEAT_BELOW_C - t), max(0.0, t - COOL_ABOVE_C), kw))
    rows = []
    for g in groups.values():
        mh, mc, my = (sum(x[i] for x in g) / len(g) for i in range(3))
        rows += [(h - mh, c - mc, y - my) for h, c, y in g]
    shh = sum(h * h for h, _, _ in rows)
    scc = sum(c * c for _, c, _ in rows)
    shc = sum(h * c for h, c, _ in rows)
    shy = sum(h * y for h, _, y in rows)
    scy = sum(c * y for _, c, y in rows)
    use_h = shh >= FIT_MIN_SPREAD
    use_c = scc >= FIT_MIN_SPREAD
    a = b = 0.0
    if use_h and use_c:
        det = shh * scc - shc * shc
        if abs(det) > 1e-9:
            a, b = (shy * scc - scy * shc) / det, (scy * shh - shy * shc) / det
        else:
            a = shy / shh
    elif use_h:
        a = shy / shh
    elif use_c:
        b = scy / scc
    a, b = max(0.0, a), max(0.0, b)
    ss_tot = sum(y * y for _, _, y in rows)
    ss_res = sum((y - a * h - b * c) ** 2 for h, c, y in rows)
    info.update({"heat": round(a, 4), "cool": round(b, 4), "r2": round(1 - ss_res / ss_tot, 3) if ss_tot > 0 else 0.0})
    return WeatherCurve(round(a, 4), round(b, 4)), info


def slot_of(when: datetime) -> int:
    return when.weekday() * SLOTS_PER_DAY + (when.hour * 60 + when.minute) // 15


def floor_quarter(when: datetime) -> datetime:
    return when.replace(minute=(when.minute // 15) * 15, second=0, microsecond=0)


class LoadModel:
    def __init__(self, slots: dict[int, list[float]] | None = None,
                 temps: dict[int, list[float | None]] | None = None) -> None:
        self.slots: dict[int, list[float]] = slots or {}
        # outdoor temperature at each sample, same order and length as `slots` (None = not known);
        # only used by the weather correction
        self.temps: dict[int, list[float | None]] = dict(temps or {})
        for k, v in self.slots.items():
            t = self.temps.get(k, [])
            self.temps[k] = ([None] * (len(v) - len(t)) + list(t))[-len(v):] if v else []

    # ---------- learning ----------

    def add(self, when: datetime, kw: float, temp: float | None = None, max_kw: float | None = None) -> None:
        if kw is None or kw < 0 or kw > (max_kw if max_kw is not None else MAX_PLAUSIBLE_KW):
            return  # counter jumps after an outage are not real load
        k = slot_of(when)
        lst = self.slots.setdefault(k, [])
        tl = self.temps.setdefault(k, [None] * len(lst))
        lst.append(round(float(kw), 3))
        tl.append(round(float(temp), 1) if temp is not None else None)
        del lst[:-MAX_SAMPLES]
        del tl[:-MAX_SAMPLES]

    def add_hourly(self, hour_start: datetime, kw: float, temp: float | None = None, max_kw: float | None = None) -> None:
        for q in range(4):
            self.add(hour_start + timedelta(minutes=15 * q), kw, temp, max_kw)

    @property
    def samples(self) -> int:
        return sum(len(v) for v in self.slots.values())

    @property
    def slots_with_data(self) -> int:
        return sum(1 for v in self.slots.values() if v)

    # ---------- predicting ----------

    def predict(self, when: datetime, temp: float | None = None,
                curve: WeatherCurve | None = None) -> tuple[float, float, int] | None:
        """(typical, high, number of samples) for the quarter hour containing `when`, or None without data.

        With a weather curve and the expected outdoor temperature every sample is moved to that temperature first
        (`kw + extra(expected) - extra(temperature at the sample)`); samples without a temperature stay as they are."""
        k = slot_of(when)
        values = self.slots.get(k)
        if not values:
            return None
        if curve is not None and curve.active and temp is not None:
            ts = self.temps.get(k) or [None] * len(values)
            now_extra = curve.extra(temp)
            values = [max(0.0, v + now_extra - curve.extra(t)) if t is not None else v for v, t in zip(values, ts)]
        s = sorted(values)
        return round(median(s), 3), round(s[-2] if len(s) >= 4 else s[-1], 3), len(s)

    def horizon(self, now: datetime, hours: int = 24, temp_at: Callable[[datetime], float | None] | None = None,
                curve: WeatherCurve | None = None) -> list[dict[str, Any]]:
        start = floor_quarter(now)
        out = []
        for i in range(hours * 4):
            t = start + timedelta(minutes=15 * i)
            p = self.predict(t, temp_at(t) if temp_at else None, curve)
            out.append({"t": t, "typical": p[0] if p else None, "high": p[1] if p else None, "n": p[2] if p else 0})
        return out

    # ---------- persistence ----------

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"slots": {str(k): v for k, v in self.slots.items() if v}}
        temps = {str(k): v for k, v in self.temps.items() if v and any(x is not None for x in v)}
        if temps:
            d["temps"] = temps
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> LoadModel:
        slots: dict[int, list[float]] = {}
        for k, v in (d.get("slots") or {}).items():
            try:
                slots[int(k)] = [float(x) for x in v][-MAX_SAMPLES:]
            except (TypeError, ValueError):
                continue
        temps: dict[int, list[float | None]] = {}
        for k, v in (d.get("temps") or {}).items():
            try:
                temps[int(k)] = [None if x is None else float(x) for x in v][-MAX_SAMPLES:]
            except (TypeError, ValueError):
                continue
        return cls(slots, temps)


RESERVE_CAP_KW = 3.0
RESERVE_MIN_KW = 0.5
RESERVE_MIN_SAMPLES = 3


def reserve_kw(model: LoadModel, when: datetime, target_kw: float, cap: float = RESERVE_CAP_KW,
               temp: float | None = None, curve: WeatherCurve | None = None) -> tuple[float, dict[str, Any] | None]:
    """Headroom the guard keeps free in a risk quarter hour (the forecast `high` exceeds the target): the usual
    spike on top of the typical value (`high - typical`, at most `cap`). 0 for a normal quarter hour or too little data."""
    p = model.predict(when, temp, curve)
    if p is None or p[2] < RESERVE_MIN_SAMPLES or p[1] <= target_kw:
        return 0.0, None
    spike = min(cap, max(0.0, p[1] - p[0]))
    if spike < RESERVE_MIN_KW:
        return 0.0, None
    return round(spike, 2), {"typical": p[0], "high": p[1], "n": p[2]}


PLAN_HOURS = 24


def reserve_plan(model: LoadModel, now: datetime, target_at: Callable[[datetime], float],
                 temp_at: Callable[[datetime], float | None] | None = None, curve: WeatherCurve | None = None,
                 hours: int = PLAN_HOURS) -> list[dict[str, Any]]:
    """For Plugwhen (display only): per quarter hour of the next `hours` hours, from the current one, the reserve the guard would
    apply there (`reserve_kw` with the target of that quarter hour) and that target. Steps of 15 real minutes, also over the
    change of time (the wall time of each step is that of its own offset)."""
    start = floor_quarter(now)
    tz = start.tzinfo
    base = start.astimezone(timezone.utc) if tz is not None else start
    out: list[dict[str, Any]] = []
    for i in range(hours * 4):
        t = base + timedelta(minutes=15 * i)
        t = t.astimezone(tz) if tz is not None else t
        target = float(target_at(t))
        r, _ = reserve_kw(model, t, target, temp=temp_at(t) if temp_at else None, curve=curve)
        out.append({"start": t.isoformat(), "reserve_kw": float(r), "target_kw": round(target, 3)})
    return out


class PlanCache:
    """The last reserve plan: worked out again only in a new quarter hour or when the inputs (`key`) change."""

    def __init__(self) -> None:
        self.key: Any = None
        self.quarter: datetime | None = None
        self.computed_at: datetime | None = None
        self.plan: list[dict[str, Any]] = []

    def get(self, now: datetime, key: Any, compute: Callable[[], list[dict[str, Any]]]) -> tuple[list[dict[str, Any]], datetime]:
        q = floor_quarter(now)
        if self.computed_at is None or key != self.key or q != self.quarter:
            self.plan, self.key, self.quarter, self.computed_at = list(compute()), key, q, now
        return self.plan, self.computed_at


def reserve_plan_attributes(cache: PlanCache, now: datetime, predictive: bool, paused: bool, mode: str, key: Any,
                            compute: Callable[[], list[dict[str, Any]]]) -> dict[str, Any]:
    """Status attributes for Plugwhen: the switch, the pause and the plan; the plan is empty without the switch, in a pause and
    outside the mode active (then the guard applies no reserve)."""
    on = bool(predictive) and not paused and mode == "active"
    plan, at = cache.get(now, (on, key) if on else (on,), compute if on else list)
    return {"predictive": bool(predictive), "paused": bool(paused), "reserve_plan": [dict(p) for p in plan],
            "reserve_plan_computed_at": at.isoformat()}


def combine(house: LoadModel, wallbox: LoadModel) -> LoadModel:
    """House plus wallbox, sample by sample. Both learn the same quarter hours, so the lists are aligned at their end;
    older house samples without a wallbox part (history import, data from before the split) are totals already."""
    slots: dict[int, list[float]] = {}
    temps: dict[int, list[float | None]] = {}
    for slot in set(house.slots) | set(wallbox.slots):
        h = house.slots.get(slot, [])
        w = wallbox.slots.get(slot, [])
        n = max(len(h), len(w))
        h = [0.0] * (n - len(h)) + h
        w = [0.0] * (n - len(w)) + w
        slots[slot] = [round(a + b, 3) for a, b in zip(h, w)][-MAX_SAMPLES:]
        ht = house.temps.get(slot, [])
        temps[slot] = ([None] * (n - len(ht)) + list(ht))[-MAX_SAMPLES:]  # the correction is additive: the house part carries it
    return LoadModel(slots, temps)


UNPLUGGED_HOUSE_ONLY_QUARTERS = 4   # an unplugged car cannot charge right now: the first hour is the house alone


def splice(first: list[dict[str, Any]], rest: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    """The first `n` quarter hours from `first`, the others from `rest` (both series start at the same quarter hour)."""
    return [a if i < n else b for i, (a, b) in enumerate(zip(first, rest))]


def wallbox_total_w(items: list[tuple[float | None, bool]]) -> float:
    """Power of all wallboxes in W; `items` = (power in W, observe only). A device set to observe only that shows nearly the same
    power as a real wallbox is the same wallbox entered a second time (e.g. directly and as an evcc loadpoint): it counts once."""
    real = [float(p or 0.0) for p, observed in items if not observed]
    total = sum(real)
    for p, observed in items:
        if not observed:
            continue
        p = float(p or 0.0)
        if any(r > 1000.0 and abs(p - r) <= 0.15 * max(p, r) for r in real):
            continue
        total += p
    return total


RUNNING_CHARGE_UNKNOWN_H = 2.0   # a running charge whose end is not known is assumed to go on this long
RUNNING_CHARGE_MAX_H = 12.0


def running_charge_hours(power_kw: float, soc: float | None, limit_soc: float | None, capacity_kwh: float | None,
                         efficiency_pct: float | None = 90.0) -> float:
    """How long a charge that runs right now will probably go on: the energy still missing up to the car's limit, at the present
    power. Without a state of charge or capacity a usual duration is assumed."""
    if power_kw <= 0:
        return 0.0
    if soc is None or not capacity_kwh:
        return RUNNING_CHARGE_UNKNOWN_H
    limit = 100.0 if limit_soc is None else float(limit_soc)
    missing = max(0.0, (limit - float(soc)) / 100.0 * float(capacity_kwh)) / max(0.5, float(efficiency_pct or 90.0) / 100.0)
    return min(RUNNING_CHARGE_MAX_H, missing / power_kw)


def add_running_charge(house: list[dict[str, Any]], series: list[dict[str, Any]], power_kw: float, until: datetime) -> list[dict[str, Any]]:
    """The car charges right now: until `until` the forecast is at least the house plus the present charging power - the learned
    pattern does not know about a charge that began at an unusual time. Never lowers the forecast."""
    out: list[dict[str, Any]] = []
    for h, v in zip(house, series):
        if h["t"] >= until or h["typical"] is None or h["high"] is None:
            out.append(v)
            continue
        typical, high = round(h["typical"] + power_kw, 3), round(h["high"] + power_kw, 3)
        out.append({**v, "typical": max(typical, v["typical"]) if v["typical"] is not None else typical,
                    "high": max(high, v["high"]) if v["high"] is not None else high})
    return out


def parse_plan_windows(windows: Any, tz) -> list[dict[str, Any]]:
    """Windows `{start, end, energy_kwh, peak_kw}` of a charge plan with real times; broken entries are skipped."""
    out: list[dict[str, Any]] = []
    if not isinstance(windows, list):
        return out
    for w in windows:
        if not isinstance(w, dict):
            continue
        try:
            start, end = datetime.fromisoformat(str(w["start"])), datetime.fromisoformat(str(w["end"]))
            energy, peak = float(w.get("energy_kwh") or 0.0), float(w.get("peak_kw") or 0.0)
        except (KeyError, TypeError, ValueError):
            continue
        start = start if start.tzinfo else start.replace(tzinfo=tz)
        end = end if end.tzinfo else end.replace(tzinfo=tz)
        if end <= start or (energy <= 0 and peak <= 0):
            continue
        hours = (end - start).total_seconds() / 3600.0
        out.append({"start": start, "end": end, "avg_kw": energy / hours if energy > 0 else peak, "peak_kw": peak or energy / hours})
    return out


def quiet_until(horizon: Any, departure: datetime, now: datetime, tz) -> datetime:
    """Until when an executed plan covers the car: the planner's look-ahead says when charging is needed next (the start of the
    home window of its first need). Before that nothing is charged, so the learned wallbox pattern does not count there either.
    Without a usable look-ahead it is the departure, as before."""
    if not isinstance(horizon, dict) or horizon.get("status") != "ok":
        return departure
    first = horizon.get("first_need")
    if first is None:
        return max(departure, now + timedelta(hours=24))
    try:
        start = datetime.fromisoformat(str(first.get("window_start")))
    except (AttributeError, ValueError):
        return departure
    if start.tzinfo is None:
        start = start.replace(tzinfo=tz)
    return max(departure, start)


def apply_car_plan(house: list[dict[str, Any]], view: list[dict[str, Any]], windows: list[dict[str, Any]],
                   until: datetime, executed: bool = True) -> list[dict[str, Any]]:
    """Forecast series with the planned car load. Up to `until` (the departure) the forecast is the house alone plus what
    the plan says the car takes in that quarter hour (average for `typical`, peak for `high`); the learned pattern of the
    wallbox does not count there. After `until` the usual view stays. Quarter hours without house data stay unknown.

    `executed=False`: the planner only recommends and nobody switches the wallbox by its plan (a learn mode). The car may
    then charge at any time, so the plan must not lower the forecast: the higher of the plan and the usual view counts."""
    out: list[dict[str, Any]] = []
    for h, v in zip(house, view):
        t = h["t"]
        if t >= until:
            out.append(v)
            continue
        if h["typical"] is None or h["high"] is None:
            out.append(h)
            continue
        avg = peak = 0.0
        for w in windows:
            if w["start"] <= t < w["end"]:
                avg += w["avg_kw"]
                peak += w["peak_kw"]
        typical, high = round(h["typical"] + avg, 3), round(h["high"] + peak, 3)
        if not executed:
            typical = max(typical, v["typical"]) if v["typical"] is not None else typical
            high = max(high, v["high"]) if v["high"] is not None else high
        out.append({**h, "typical": typical, "high": high})
    return out


def reserve_window(windows: list[dict[str, Any]], now: datetime, lead_min: float) -> dict[str, Any] | None:
    """The risk window that is running or starts within `lead_min` minutes, else None."""
    for w in windows:
        if w["start"] - timedelta(minutes=lead_min) <= now < w["end"]:
            return w
    return None


FREEZE_WORDS = ("soc", "ladestand", "current", "aktuell")   # reserve value: hold the battery at its state of charge now


def is_freeze(value: Any) -> bool:
    return str(value or "").strip().lower() in FREEZE_WORDS


def frozen_value(soc: float | None, current: float | None, step: float | None = None, lo: float | None = None,
                 hi: float | None = None) -> str | None:
    """The minimum-SOC value that freezes the battery where it is now, or None when there is nothing to set.

    Rounded DOWN to the setting's step: a minimum above the state of charge makes some inverters (e.g. Victron ESS)
    charge the battery from the grid, a new peak. Never below the value that is set now: holding must not release.
    Always whole percent (a Victron only takes whole percent): a step below 1 counts as 1, others are rounded up."""
    if soc is None or not 0 <= soc <= 100:
        return None
    st = float(max(1, math.ceil(step - 1e-9))) if step and step > 0 else 1.0
    base = float(math.ceil(lo - 1e-9)) if lo is not None else 0.0
    v = base + math.floor((soc - base) / st + 1e-9) * st
    if hi is not None:
        v = min(v, hi)
    if lo is not None and v < lo:
        return None
    if current is not None and v <= current:
        return None
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:g}"


def recharge_due(now: datetime, at: Any, hours: float = 12.0) -> bool:
    """True from the time `at` ("22:00" or "22:00:00") for `hours` hours, also across midnight."""
    try:
        h, m = (int(x) for x in str(at).split(":")[:2])
    except (TypeError, ValueError):
        return False
    if not (0 <= h < 24 and 0 <= m < 60):
        return False
    since = (now.hour * 60 + now.minute - (h * 60 + m)) % 1440
    return since < hours * 60


RECHARGE_MARGIN_KW = 0.2   # the recharge from the grid starts only with this much more room than its charging power


def recharge_wait(now: datetime, back: Any, room_kw: float | None, need_kw: float, held: bool = False,
                  idle: bool = False) -> str | None:
    """Why the recharge from the grid must not start now; None = it may (0.16.3, field case 15.12.2026: released, taken back
    and in the same cycle charged from the grid again, a new release every 12-18 minutes).
    "quarter": the battery was taken back (`back`, ISO time) in this quarter hour; "held": the guard holds another device
    (its room comes first); "room": the room of the guard (`room_kw`, None = not known) is below the expected charging power
    plus RECHARGE_MARGIN_KW. `idle`: the guard is not needed now (its condition): no room is asked."""
    try:
        b = datetime.fromisoformat(str(back)) if back else None
    except ValueError:
        b = None
    if b is not None and floor_quarter(b) == floor_quarter(now):
        return "quarter"
    if idle:
        return None
    if held:
        return "held"
    if room_kw is None or room_kw < need_kw + RECHARGE_MARGIN_KW:
        return "room"
    return None


# 0.16.3 (field case 15.12.2026, Victron ESS): 37 % after a release, old minimum SOC 40 %. The Victron does not charge for a
# difference that small (its own hysteresis), the state of charge never reached 40 % and the reduced recharge current stayed.
RECHARGE_NEAR_PCT = 3.0   # the recharge counts as done this close below the old minimum SOC (percentage points) ...
RECHARGE_STILL_MIN = 10   # ... when the battery has not charged for this many minutes
# Review B1 (15.12.2026): "rising" was at least 0.5 points within 10 minutes - a 10.2 kWh battery recharging with 0.5 kW and a
# sensor in whole percent shows a new value only every ~12 minutes, so the recharge "ended" while it still charged.
RECHARGE_CHARGING_KW = 0.05   # a battery power sensor showing at least this (either sign) = charging
RECHARGE_STILL_MAX_MIN = 30   # without one: after a seen rise, 1.5 times the time between its steps, 10 to 30 minutes
RECHARGE_STILL_FACTOR = 1.5


def _iso(v: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


def recharge_done(now: datetime, soc: float | None, target: float, mark: dict[str, Any],
                  charging: bool | None = None) -> bool:
    """While recharging from the grid: True = done although the old minimum `target` is not reached (0.16.3, field case
    15.12.2026: a Victron ESS does not charge for a small difference). Done: the state of charge is below `target` by at most
    RECHARGE_NEAR_PCT and the battery has not charged for the still time. `mark` keeps the state between the cycles (highest
    state of charge `best`, ISO time `since` the battery last charged, number of `rises`, time of the last rise `rise_at`,
    minutes between the last two rises `gap`).
    Charged: every new highest state of charge; with a battery power sensor (`charging` not None) also a charging power of
    at least RECHARGE_CHARGING_KW while the state of charge did not fall (a stuck sensor or whole percent at a slow charge).
    The still time: RECHARGE_STILL_MIN with a power sensor or when nothing rose (the Victron case); without a power value
    after a seen rise RECHARGE_STILL_FACTOR times the time between the rises (one rise: unknown, RECHARGE_STILL_MAX_MIN), at
    least RECHARGE_STILL_MIN, at most RECHARGE_STILL_MAX_MIN. A missing state of charge keeps the mark and ends nothing."""
    if soc is None:
        return False
    best, since = mark.get("best"), _iso(mark.get("since"))
    if best is None or since is None:
        mark.update(best=soc, since=now.isoformat(), rises=0, rise_at=None, gap=None)
        return False
    if soc > best:
        last = _iso(mark.get("rise_at"))
        rises = int(mark.get("rises") or 0) + 1
        mark.update(best=soc, since=now.isoformat(), rises=rises, rise_at=now.isoformat(),
                    gap=(now - last).total_seconds() / 60.0 if last is not None else None)
        return False
    if charging and soc >= best:
        mark["since"] = now.isoformat()
        return False
    still = float(RECHARGE_STILL_MIN)
    if charging is None and int(mark.get("rises") or 0) > 0:
        gap = mark.get("gap")
        still = RECHARGE_STILL_MAX_MIN if gap is None else min(RECHARGE_STILL_MAX_MIN, RECHARGE_STILL_FACTOR * float(gap))
        still = max(float(RECHARGE_STILL_MIN), still)
    near = 0 <= target - soc <= RECHARGE_NEAR_PCT
    return near and now - since >= timedelta(minutes=still)


def recharge_ended_near(now: datetime, at: Any, near_at: Any, hours: float = 12.0) -> bool:
    """Review 18.12.2026 (W1): True = a recharge already ended close below the old minimum (`near_at`, ISO time) in the
    recharge window that is running now (from `at` for `hours` hours): no second recharge in this window (it would stop
    close below again, every quarter hour). The next window tries once more. Bad or mixed values block nothing."""
    near = _iso(near_at)
    if near is None or not recharge_due(now, at, hours):
        return False
    h, m = (int(x) for x in str(at).split(":")[:2])
    since = (now.hour * 60 + now.minute - (h * 60 + m)) % 1440
    start = now.replace(second=0, microsecond=0) - timedelta(minutes=since)
    try:
        return near >= start
    except TypeError:   # naive and aware mixed (old stored value)
        return False


# Review B2 (15.12.2026): a release during the recharge for another reason (car, oven) learned the whole room at the start
# + 0.1 kW as charging power (8.5 kW at night); the next recharge never found that much room again until a restart.
RECHARGE_LEARN_STEP_KW = 0.5   # a release without a measurement: at most this much more than asked for ...
RECHARGE_LEARN_MAX_KW = 1.0    # ... and never more than this over the relief entered for the battery
RECHARGE_LEARN_HOURS = 24      # a learned charging power expires after this


def recharge_guess(room_start: float, need_start: float, power_kw: float) -> float:
    """Expected charging power after a release during our recharge without a measurement of the battery power: it needed
    more than the room it started with (+0.1 kW, the guard intervenes from 0.1 kW over) - but the release may have had
    another reason, so at most one step over what it asked for and at most RECHARGE_LEARN_MAX_KW over the relief."""
    return min(room_start + 0.1, need_start + RECHARGE_LEARN_STEP_KW, power_kw + RECHARGE_LEARN_MAX_KW)


def recharge_measured_kw(battery_kw: float | None, grid_kw: float | None) -> float | None:
    """The charging power of a recharge from the grid as measured: the battery power (either sign), but only the part the
    grid delivers (a PV charge in the morning needs no room). None: grid import not known - no measurement rather than a
    wrong one."""
    if battery_kw is None or grid_kw is None:
        return None
    return max(0.0, min(abs(battery_kw), grid_kw))


def risk_windows(series: list[dict[str, Any]], target_kw: float, min_samples: int = MIN_SAMPLES) -> list[dict[str, Any]]:
    """Merge consecutive risk quarter hours into windows (start, end, highest `high`, highest typical)."""
    windows: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for q in series:
        risky = q["high"] is not None and q["n"] >= min_samples and q["high"] > target_kw
        if risky:
            end = q["t"] + timedelta(minutes=15)
            if cur is not None and cur["end"] == q["t"]:
                cur["end"] = end
                cur["high_kw"] = max(cur["high_kw"], q["high"])
                cur["typical_kw"] = max(cur["typical_kw"], q["typical"])
            else:
                cur = {"start": q["t"], "end": end, "high_kw": q["high"], "typical_kw": q["typical"]}
                windows.append(cur)
        else:
            cur = None
    return windows


def hourly(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Condense the quarter-hour series to hours: mean of the typical values, maximum of the high values."""
    out: list[dict[str, Any]] = []
    for i in range(0, len(series), 4):
        chunk = [q for q in series[i:i + 4] if q["typical"] is not None]
        if not chunk:
            out.append({"t": series[i]["t"], "typical": None, "high": None})
            continue
        out.append({"t": series[i]["t"], "typical": round(sum(q["typical"] for q in chunk) / len(chunk), 2),
                    "high": round(max(q["high"] for q in chunk), 2)})
    return out


def weekly_profile(model: LoadModel) -> list[dict[str, Any]]:
    """Per weekday (0 = Monday) 24 hourly values: `typical` = mean of the four typical quarter hours, `high` = highest
    `high` of the four. Hours without data are None. For sparkline-like displays of the usual week."""
    out: list[dict[str, Any]] = []
    for wd in range(7):
        typical: list[float | None] = []
        high: list[float | None] = []
        for h in range(24):
            tv: list[float] = []
            hv: list[float] = []
            for q in range(4):
                values = model.slots.get(wd * SLOTS_PER_DAY + h * 4 + q)
                if values:
                    s = sorted(values)
                    tv.append(median(s))
                    hv.append(s[-2] if len(s) >= 4 else s[-1])
            typical.append(round(sum(tv) / len(tv), 2) if tv else None)
            high.append(round(max(hv), 2) if hv else None)
        out.append({"day": wd, "typical": typical, "high": high})
    return out
