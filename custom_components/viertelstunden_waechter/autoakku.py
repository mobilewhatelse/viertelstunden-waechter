"""Car battery in the device check (user 29.11.2026): a trend of the car's effective capacity, from the values of Plugwhen.

Only where the car planner Plugwhen runs. The guard creates no vehicle device and touches neither of its charge plan switches; it
only reads two public sensors of every Plugwhen car (found in the entity registry by the platform `plugwhen` and the end of the
unique id, `<car>_need_charge` and `<car>_sun_share`):

- `sensor.<car>_..._need_charge`, attribute `soc` (the car's state of charge, %) and `energy_per_pct_rated_kwh` (Plugwhen's
  energy per percentage point from the rated capacity, only used to drop a charge that cannot be right)
- `sensor.<car>_..._sun_share`, attribute `last` (the last charge of Plugwhen's charge log with its start `s`, end `e` and energy
  `kwh` at the wallbox)

Per charge with a rise of the state of charge of at least `HUB_MIN` points the energy per 100 % (kWh at the wallbox) is one
measurement. It is no absolute health: charging losses, heating and the car's state of charge make it a rough number (in the
user's car 74 % of the rated capacity). Shown is only the trend against the car's own starting value: the median of the first
`BASE_HUBS` charges against the median of the latest ones, in percent, with "estimate, depends on the season". No note in the
first `QUIET_DAYS` days (the season alone moves the value), afterwards only below `100 - DROP_PCT` percent.

Everything stays local: nothing of it goes into the device check request, the usage statistics or the bug report. Pure Python,
no Home Assistant imports (the coordinator reads the states and the registry).
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from statistics import median
from typing import Any, Iterable

PLATFORM = "plugwhen"
NEED_SUFFIX = "_need_charge"
SUN_SUFFIX = "_sun_share"

HUB_MIN = 40.0                 # a charge counts from a rise of 40 percentage points
MIN_KWH = 6.0                  # and at least this energy (one point of rounding is a lot on a small charge)
BASE_MIN = 3                   # charges before the starting value is given (until then: learning, n of 3)
BASE_HUBS = 5                  # the starting value: the median of the first five charges (fixed afterwards)
RECENT_HUBS = 5                # the value now: the median of the latest five charges after them
QUIET_DAYS = 365               # no note in the first twelve months: the season alone moves the value
DROP_PCT = 10.0                # afterwards a note only below 90 % of the starting value
AFTER_S = 2 * 3600             # the state of charge after a charge: the highest of the next two hours (the car cloud is late)
LATE_START_S = 15 * 60         # a lower state of charge reported this soon after the start still counts as the start
SOC_KEEP_S = 36 * 3600         # how long state-of-charge values are kept (a charge in the night, the value of the evening)
SOC_MAX_ROWS = 600
PER_PCT_RANGE = (0.5, 2.0)     # energy per point against Plugwhen's rated value: outside it the charge is dropped
KEEP_HUBS = 60
KEEP_SEEN = 20

LEARNING, OK, HINT = "learning", "ok", "hint"


def _num(value: Any) -> float | None:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _parse(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def find_cars(entries: Iterable[tuple[str, str | None, str | None]]) -> dict[str, dict[str, str]]:
    """The Plugwhen cars from the entity registry: entries (entity_id, unique_id, platform) -> {car id: {"need": entity_id,
    "sun": entity_id}}. Only sensors of the platform `plugwhen`; a car needs both sensors (else it is left out)."""
    cars: dict[str, dict[str, str]] = {}
    for eid, uid, platform in entries or ():
        if platform != PLATFORM or not isinstance(eid, str) or not eid.startswith("sensor.") or not isinstance(uid, str):
            continue
        for key, suffix in (("need", NEED_SUFFIX), ("sun", SUN_SUFFIX)):
            if uid.endswith(suffix) and len(uid) > len(suffix):
                cars.setdefault(uid[: -len(suffix)], {})[key] = eid
    return {k: v for k, v in cars.items() if "need" in v and "sun" in v}


class CarBattery:
    """One car: the states of charge of the last hours, the charges that wait for their end value, the measured charges."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        d = data if isinstance(data, dict) else {}
        self.soc: list[list] = [list(r) for r in d.get("soc") or [] if isinstance(r, (list, tuple)) and len(r) == 2
                                and _num(r[0]) is not None and _num(r[1]) is not None]
        self.pending: list[dict[str, Any]] = [p for p in d.get("pending") or [] if isinstance(p, dict) and _parse(p.get("s"))]
        self.hubs: list[list] = [list(h) for h in d.get("hubs") or [] if isinstance(h, (list, tuple)) and len(h) == 3]
        self.seen: list[str] = [str(x) for x in d.get("seen") or []][-KEEP_SEEN:]
        self.since: str | None = d.get("since") if isinstance(d.get("since"), str) else None
        self.name: str | None = d.get("name") if isinstance(d.get("name"), str) else None

    def to_dict(self) -> dict[str, Any]:
        return {"soc": self.soc, "pending": self.pending, "hubs": self.hubs, "seen": self.seen, "since": self.since,
                "name": self.name}

    # ---------- measuring ----------

    def observe(self, now: datetime, soc: Any, last: Any, rated_per_pct: Any = None) -> bool:
        """One cycle: the state of charge now, Plugwhen's last charge (`{s, e, kwh}`), its rated energy per point. True if a
        charge was measured or dropped (the store should be saved)."""
        ts = now.timestamp()
        s = _num(soc)
        if s is not None and 0.0 <= s <= 100.0 and (not self.soc or self.soc[-1][1] != s):
            self.soc.append([round(ts), s])
        self.soc = [r for r in self.soc if ts - r[0] <= SOC_KEEP_S][-SOC_MAX_ROWS:]
        changed = False
        if isinstance(last, dict):
            start, end, kwh = _parse(last.get("s")), _parse(last.get("e")), _num(last.get("kwh"))
            key = f"{last.get('s')}|{last.get('e')}"
            if start is not None and end is not None and kwh is not None and key not in self.seen:
                self.seen = (self.seen + [key])[-KEEP_SEEN:]
                self.pending.append({"s": start.isoformat(), "e": end.isoformat(), "kwh": kwh})
                changed = True
        keep = []
        for p in self.pending:
            end = _parse(p.get("e"))
            if end is None:
                changed = True
                continue
            if ts - end.timestamp() < AFTER_S:
                keep.append(p)
                continue
            self._measure(now, p, _num(rated_per_pct))
            changed = True
        self.pending = keep
        return changed

    def _soc_at_start(self, start: float) -> float | None:
        before = [r[1] for r in self.soc if r[0] <= start]
        late = [r[1] for r in self.soc if start < r[0] <= start + LATE_START_S]
        vals = ([before[-1]] if before else []) + late
        return min(vals) if vals else None

    def _soc_after(self, end: float) -> float | None:
        vals = [r[1] for r in self.soc if end - 60 <= r[0] <= end + AFTER_S]
        before = [r[1] for r in self.soc if r[0] < end - 60]
        if before:
            vals.append(before[-1])   # no new value after the end: the last one during the charge
        return max(vals) if vals else None

    def _measure(self, now: datetime, p: dict[str, Any], rated: float | None) -> None:
        start, end = _parse(p["s"]), _parse(p["e"])
        kwh = _num(p.get("kwh"))
        if start is None or end is None or kwh is None or kwh < MIN_KWH:
            return
        a, b = self._soc_at_start(start.timestamp()), self._soc_after(end.timestamp())
        if a is None or b is None or b - a < HUB_MIN:
            return
        per_pct = kwh / (b - a)
        if rated and rated > 0 and not PER_PCT_RANGE[0] <= per_pct / rated <= PER_PCT_RANGE[1]:
            return   # charged elsewhere too, a state of charge that jumped: no measurement
        self.hubs.append([round(per_pct * 100.0, 2), round(b - a), start.date().isoformat()])
        del self.hubs[:-KEEP_HUBS]
        if self.since is None:
            self.since = start.date().isoformat()

    # ---------- the result ----------

    def base_kwh(self) -> float | None:
        base = [h[0] for h in self.hubs[:BASE_HUBS]]
        return median(base) if len(base) >= BASE_MIN else None

    def now_kwh(self) -> float | None:
        later = [h[0] for h in self.hubs[BASE_HUBS:]][-RECENT_HUBS:]
        if not later:
            return self.base_kwh()
        return median(later)

    def status(self, now: datetime) -> dict[str, Any]:
        """{level: learning|ok|hint, hubs, need, pct (trend against the starting value, % rounded), quiet (still in the first
        twelve months)}. No absolute kWh: they are no health of the battery."""
        n = len(self.hubs)
        base, cur = self.base_kwh(), self.now_kwh()
        out: dict[str, Any] = {"level": LEARNING, "hubs": n, "need": BASE_MIN, "pct": None, "quiet": True}
        if base is None or cur is None or base <= 0:
            return out
        pct = cur / base * 100.0
        since = _parse(self.since) if self.since else None
        quiet = since is None or now.replace(tzinfo=None) - since.replace(tzinfo=None) < timedelta(days=QUIET_DAYS)
        out.update(pct=round(pct), quiet=quiet, level=HINT if (not quiet and pct < 100.0 - DROP_PCT) else OK)
        return out


class CarBatteries:
    """All Plugwhen cars of this Home Assistant (kept in a store of its own, never sent)."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        d = data if isinstance(data, dict) else {}
        cars = d.get("cars") if isinstance(d.get("cars"), dict) else {}
        self.cars: dict[str, CarBattery] = {str(k): CarBattery(v) for k, v in cars.items()}

    def to_dict(self) -> dict[str, Any]:
        return {"cars": {k: v.to_dict() for k, v in self.cars.items()}}

    def observe(self, now: datetime, readings: dict[str, dict[str, Any]]) -> bool:
        """readings: car id -> {name, soc, last, rated_per_pct}. Cars that are no longer there keep their values (Plugwhen
        updated or restarted); only the status leaves them out. True if something should be saved."""
        changed = False
        for car_id, r in (readings or {}).items():
            car = self.cars.setdefault(car_id, CarBattery())
            if r.get("name") and r.get("name") != car.name:
                car.name = str(r["name"])
                changed = True
            changed = car.observe(now, r.get("soc"), r.get("last"), r.get("rated_per_pct")) or changed
        return changed

    def rows(self, now: datetime, present: Iterable[str]) -> list[dict[str, Any]]:
        """What the device check shows per car that Plugwhen has now: {name, ...status}."""
        out = []
        for car_id in present:
            car = self.cars.get(car_id)
            if car is not None:
                out.append({"car": car_id, "name": car.name, **car.status(now)})
        return out
