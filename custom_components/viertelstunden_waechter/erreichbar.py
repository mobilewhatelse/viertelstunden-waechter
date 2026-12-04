"""Which devices are not reachable (0.16.1, pure Python): a device whose state is gone ("unavailable", no state) for longer than
`DELAY` is announced once ("not reachable since ..."), and once more when it is back. A short gap says nothing. Not reachable
is not the same as "does not work properly" (that is the device check): here only whether Home Assistant gets a state at all.
Review 2 (01.12.2026): the time Home Assistant was off does not count (a gap not announced yet starts anew at the load), and a
device is announced at most once in `QUIET` (a flickering one: no new pair of messages each time; the status still shows it).
Review 4 (04.12.2026): a gap counts as a drop (device check) only once the device was seen reachable in this run - since the
start or load and since the mode went on again (`forget_open`). An entity is unavailable until its integration has loaded after
a restart of Home Assistant; that is no drop. The drops are kept per device id (a renamed device keeps its count, two devices of
the same name stay apart) and forgotten with the device.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

DELAY = timedelta(minutes=30)
QUIET = timedelta(hours=6)


def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class Reach:
    def __init__(self) -> None:
        self.gone: dict[str, dict[str, Any]] = {}   # id -> {"since": datetime, "name": str, "said": bool, "quiet": bool}
        self.last: dict[str, datetime] = {}          # id -> when "not reachable" was announced last
        self.drops: dict[str, dict[str, Any]] = {}   # id -> {"day": "YYYY-MM-DD", "n": int, "name": str}: how often it dropped out today
        self.seen: set[str] = set()                  # ids seen reachable in this run (not stored): only their gaps are drops

    @classmethod
    def from_dict(cls, data: Any, now: datetime | None = None) -> "Reach":
        """`now`: the load time - a gap not announced yet counts from here (the time Home Assistant was off does not count)."""
        r = cls()
        raw = data.get("gone") if isinstance(data, dict) else None
        for dev, o in (raw.items() if isinstance(raw, dict) else []):
            since = _parse(o.get("since")) if isinstance(o, dict) else None
            if since is not None:
                said = bool(o.get("said"))
                r.gone[str(dev)] = {"since": since if said or now is None else now, "name": str(o.get("name") or dev),
                                    "said": said, "quiet": bool(o.get("quiet"))}
        last = data.get("last") if isinstance(data, dict) else None
        for dev, at in (last.items() if isinstance(last, dict) else []):
            if _parse(at) is not None:
                r.last[str(dev)] = _parse(at)
        drops = data.get("drops") if isinstance(data, dict) else None
        for dev, o in (drops.items() if isinstance(drops, dict) else []):
            if isinstance(o, dict) and isinstance(o.get("day"), str):
                r.drops[str(dev)] = {"day": o["day"], "n": int(o.get("n") or 0), "name": str(o.get("name") or dev)}
        return r

    def to_dict(self) -> dict[str, Any]:
        return {"gone": {k: {"since": v["since"].isoformat(), "name": v["name"], "said": v["said"], "quiet": v.get("quiet", False)}
                         for k, v in self.gone.items()},
                "last": {k: v.isoformat() for k, v in self.last.items()}, "drops": self.drops}

    def step(self, now: datetime, devices: dict[str, tuple[str, bool]]) -> list[tuple[str, str, datetime]]:
        """`devices` = {id: (name, reachable)}. Returns [("lost" | "back", name, since)] for what is to be announced now."""
        out: list[tuple[str, str, datetime]] = []
        for dev in [k for k in self.gone if k not in devices]:
            del self.gone[dev]   # a deleted device is forgotten without a word
        for dev in [k for k in self.last if k not in devices]:
            del self.last[dev]
        for dev in [k for k in self.drops if k not in devices]:
            del self.drops[dev]
        self.seen &= set(devices)
        for dev, (name, ok) in devices.items():
            g = self.gone.get(dev)
            if ok:
                self.seen.add(dev)
                if g is not None:
                    if g["said"] and not g.get("quiet"):
                        out.append(("back", g["name"], g["since"]))
                    del self.gone[dev]
                continue
            if g is None:
                g = self.gone[dev] = {"since": now, "name": name, "said": False}
                if dev in self.seen:   # a new gap: counted for the device check (short ones too), not one from the start
                    day = now.strftime("%Y-%m-%d")
                    d = self.drops.get(dev)
                    self.drops[dev] = {"day": day, "n": (d["n"] + 1) if d and d["day"] == day else 1, "name": name}
            g["name"] = name
            if not g["said"] and now - g["since"] >= DELAY:
                g["said"] = True
                last = self.last.get(dev)
                try:
                    g["quiet"] = last is not None and now - last < QUIET
                except TypeError:   # one with and one without a time zone
                    g["quiet"] = False
                if not g["quiet"]:
                    self.last[dev] = now
                    out.append(("lost", name, g["since"]))
        return out

    def drops_today(self, now: datetime) -> dict[str, int]:
        """{device id: number of times it dropped out today}."""
        day = now.strftime("%Y-%m-%d")
        return {k: d["n"] for k, d in self.drops.items() if d["day"] == day and d["n"] > 0}

    def forget_open(self) -> None:
        """The mode off stops `step`: a gap not announced yet would be old when it goes on again (false alarm), so it starts anew then.
        Like at the start, a gap counts as a drop again only once the device was seen reachable after switching on."""
        for dev in [k for k, g in self.gone.items() if not g["said"]]:
            del self.gone[dev]
        self.seen.clear()

    def names(self) -> list[str]:
        """The devices announced as not reachable (for the status and the dashboard)."""
        return [g["name"] for g in self.gone.values() if g["said"]]
