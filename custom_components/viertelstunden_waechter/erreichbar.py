"""Which devices are not reachable (0.16.2, pure Python): a device whose state is gone ("unavailable", no state) for longer than
`DELAY` is announced once ("not reachable since ..."), and once more when it is back. A short gap says nothing. Not reachable
is not the same as "does not work properly" (that is the device check): here only whether Home Assistant gets a state at all.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

DELAY = timedelta(minutes=30)


def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class Reach:
    def __init__(self) -> None:
        self.gone: dict[str, dict[str, Any]] = {}   # id -> {"since": datetime, "name": str, "said": bool}

    @classmethod
    def from_dict(cls, data: Any) -> "Reach":
        r = cls()
        raw = data.get("gone") if isinstance(data, dict) else None
        for dev, o in (raw.items() if isinstance(raw, dict) else []):
            since = _parse(o.get("since")) if isinstance(o, dict) else None
            if since is not None:
                r.gone[str(dev)] = {"since": since, "name": str(o.get("name") or dev), "said": bool(o.get("said"))}
        return r

    def to_dict(self) -> dict[str, Any]:
        return {"gone": {k: {"since": v["since"].isoformat(), "name": v["name"], "said": v["said"]} for k, v in self.gone.items()}}

    def step(self, now: datetime, devices: dict[str, tuple[str, bool]]) -> list[tuple[str, str, datetime]]:
        """`devices` = {id: (name, reachable)}. Returns [("lost" | "back", name, since)] for what is to be announced now."""
        out: list[tuple[str, str, datetime]] = []
        for dev in [k for k in self.gone if k not in devices]:
            del self.gone[dev]   # a deleted device is forgotten without a word
        for dev, (name, ok) in devices.items():
            g = self.gone.get(dev)
            if ok:
                if g is not None:
                    if g["said"]:
                        out.append(("back", g["name"], g["since"]))
                    del self.gone[dev]
                continue
            if g is None:
                g = self.gone[dev] = {"since": now, "name": name, "said": False}
            g["name"] = name
            if not g["said"] and now - g["since"] >= DELAY:
                g["said"] = True
                out.append(("lost", name, g["since"]))
        return out

    def names(self) -> list[str]:
        """The devices announced as not reachable (for the status and the dashboard)."""
        return [g["name"] for g in self.gone.values() if g["said"]]
