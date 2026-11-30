"""Pause for some hours (0.16.2): the guard hands everything back, watches nothing and comes back by itself (pure Python).

For a party, guests who charge, a test. The pause ends at its time (or by hand) and never stays on by mistake: the end is stored,
so a restart in between goes on with the rest of the time. While it runs, the guard behaves as in the mode *off*; the chosen
mode itself is not changed.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

OPTIONS: dict[str, int] = {"off": 0, "1h": 1, "2h": 2, "4h": 4, "8h": 8, "24h": 24}   # hours; the longest is one day on purpose


def until_for(now: datetime, option: str) -> datetime | None:
    hours = OPTIONS.get(option, 0)
    return now + timedelta(hours=hours) if hours else None


def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class Pause:
    def __init__(self, until: datetime | None = None, option: str = "off") -> None:
        self.until = until
        self.option = option if until is not None and option in OPTIONS else "off"

    @classmethod
    def from_dict(cls, data: Any) -> "Pause":
        d = data if isinstance(data, dict) else {}
        until = _parse(d.get("until"))
        return cls(until, str(d.get("option") or "off"))

    def to_dict(self) -> dict[str, Any]:
        return {"until": self.until.isoformat() if self.until else None, "option": self.option}

    def start(self, now: datetime, option: str) -> None:
        self.until = until_for(now, option)
        self.option = option if self.until is not None else "off"

    def active(self, now: datetime) -> bool:
        return self.until is not None and now < self.until

    def remaining_min(self, now: datetime) -> int | None:
        if not self.active(now):
            return None
        return round((self.until - now).total_seconds() / 60.0)

    def cancel(self) -> bool:
        """End it by hand. True if a pause was running (or waiting to be announced)."""
        was = self.until is not None
        self.until, self.option = None, "off"
        return was

    def expire(self, now: datetime) -> str | None:
        """'expired' once, when the time has passed (the caller says so in the log and a message); then back to none."""
        if self.until is not None and now >= self.until:
            self.until, self.option = None, "off"
            return "expired"
        return None
