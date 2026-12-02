"""Pause for some hours (0.16.1): the guard hands everything back, watches nothing and comes back by itself (pure Python).

For a party, guests who charge, a test. The pause ends at its time (or by hand) and never stays on by mistake: the end is stored,
so a restart in between goes on with the rest of the time. While it runs, the guard behaves as in the mode *off*; the chosen
mode itself is not changed.

Coupled with Plugwhen (0.16.1, only when both are installed): each side keeps its pause as (until, set_at, source) and shows the
three values as attributes of its pause select. The last input wins, the other side follows by reading only (`follow`), never by a
service call, so there is no loop. `set_at` is the time of the original input, `source` is `hand` (entered here) or `partner`.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Iterable

OPTIONS: dict[str, int] = {"off": 0, "1h": 1, "2h": 2, "4h": 4, "8h": 8, "24h": 24}   # hours; the longest is one day on purpose


def until_for(now: datetime, option: str) -> datetime | None:
    hours = OPTIONS.get(option, 0)
    return now + timedelta(hours=hours) if hours else None


def until_text(until: datetime, now: datetime) -> str:
    """The end of a pause for a message: only the time when it ends today, else with the day (a pause of 24 h read like 'over')."""
    try:
        if until.tzinfo is not None and now.tzinfo is not None:
            until = until.astimezone(now.tzinfo)
        if until.date() == now.date():
            return f"{until:%H:%M}"
    except (TypeError, ValueError):
        pass
    return f"{until:%d.%m. %H:%M}"


def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


SOURCES = ("hand", "partner")


def option_for(until: datetime | None, set_at: datetime | None) -> str:
    """The option a followed pause shows: the one of its length, else the nearest; 'off' without an end."""
    if until is None:
        return "off"
    if set_at is None:
        return "24h"
    try:
        hours = (until - set_at).total_seconds() / 3600.0
    except TypeError:
        return "24h"
    return min((k for k in OPTIONS if OPTIONS[k]), key=lambda k: (abs(OPTIONS[k] - hours), OPTIONS[k]))


class Pause:
    def __init__(self, until: datetime | None = None, option: str = "off", set_at: datetime | None = None,
                 source: str | None = None) -> None:
        self.until = until
        self.option = option if until is not None and option in OPTIONS else "off"
        self.set_at = set_at
        self.source = source if source in SOURCES else None

    @classmethod
    def from_dict(cls, data: Any) -> "Pause":
        d = data if isinstance(data, dict) else {}
        until = _parse(d.get("until"))
        return cls(until, str(d.get("option") or "off"), _parse(d.get("set_at")), d.get("source") if d.get("source") in SOURCES else None)

    def to_dict(self) -> dict[str, Any]:
        return {"until": self.until.isoformat() if self.until else None, "option": self.option,
                "set_at": self.set_at.isoformat() if self.set_at else None, "source": self.source}

    def start(self, now: datetime, option: str) -> None:
        self.until = until_for(now, option)
        self.option = option if self.until is not None else "off"
        self.set_at, self.source = now, "hand"

    def take(self, until: datetime | None, set_at: datetime | None, source: str) -> None:
        """Take over what `follow` returned (the time of the original input stays, no new one)."""
        self.until, self.set_at = until, set_at
        self.source = source if source in SOURCES else "partner"
        self.option = option_for(until, set_at)

    def active(self, now: datetime) -> bool:
        return self.until is not None and now < self.until

    def remaining_min(self, now: datetime) -> int | None:
        if not self.active(now):
            return None
        return round((self.until - now).total_seconds() / 60.0)

    def cancel(self, now: datetime) -> bool:
        """End it by hand (an input too: the partner follows). True if a pause was running (or waiting to be announced)."""
        was = self.until is not None
        self.until, self.option = None, "off"
        self.set_at, self.source = now, "hand"
        return was

    def expire(self, now: datetime) -> str | None:
        """'expired' once, when the time has passed (the caller says so in the log and a message); then back to none.
        Not an input: the time of the input and the source stay, so the partner (with the same end) does not follow anything."""
        if self.until is not None and now >= self.until:
            self.until, self.option = None, "off"
            return "expired"
        return None


def follow(own: Any, partner: Any) -> tuple[datetime | None, datetime, str] | None:
    """The rule of the coupling, the same in the guard and in Plugwhen: the last input wins, the other side follows.

    `own` and `partner`: (until, set_at, source) as a tuple, a dict or an object with these attributes; times as ISO text or datetime,
    `until` empty = no pause. Returns (until, set_at, "partner") to take over when the partner's input is later than the own one,
    else None (partner missing, same or earlier input, an invalid or empty time). The partner's `set_at` is kept, so afterwards both
    are equal and nothing goes back and forth."""

    def three(x: Any) -> tuple[Any, Any, Any] | None:
        if isinstance(x, dict):
            return x.get("until"), x.get("set_at"), x.get("source")
        if isinstance(x, (tuple, list)):
            return (x[0], x[1], x[2]) if len(x) == 3 else None
        if x is None or isinstance(x, (str, bytes, int, float)):
            return None
        if all(hasattr(x, k) for k in ("until", "set_at", "source")):
            return x.until, x.set_at, x.source
        return None

    def when(v: Any) -> datetime | None:
        if isinstance(v, datetime):
            return v
        if not isinstance(v, str) or not v:
            return None
        try:
            return datetime.fromisoformat(v)
        except ValueError:
            return None

    o, p = three(own), three(partner)
    if o is None or p is None:
        return None
    p_set = when(p[1])
    if p_set is None:
        return None
    p_until = when(p[0])
    if p_until is None and p[0] not in (None, ""):
        return None   # an end that cannot be read: rather nothing than ending a pause by mistake
    o_set = when(o[1])
    try:
        if o_set is not None and p_set <= o_set:
            return None
    except TypeError:
        return None   # one time with a zone, one without: not comparable
    return p_until, p_set, "partner"


def find_partner(rows: Iterable[tuple[str, str, str | None, bool]]) -> str | None:
    """The pause select of the partner from the entity registry: rows (entity_id, domain, unique_id, disabled) of its config entries.
    A select whose unique_id ends with `_pause` (never a fixed entity id); with two, the first by entity id. None without one."""
    found = sorted(eid for eid, domain, uid, disabled in rows
                   if domain == "select" and isinstance(uid, str) and uid.endswith("_pause") and not disabled)
    return found[0] if found else None
