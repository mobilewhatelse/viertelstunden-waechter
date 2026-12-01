"""Plugwhen's lowered charging current is not the guard's original (review 01.12.2026, fund 1; pure Python, no Home Assistant).

Plugwhen lowers the charging current to its planned power in a grid window (e.g. 16 A -> 10 A) and gives its original back at
the window's end. When the guard throttles in that window, the value at its start is Plugwhen's (10 A), and the guard gave back
only to that value. The guard therefore reads Plugwhen's attribute `current` of the charge plan sensor
(`sensor.<car>_..._charge_plan`, unique_id ending with `_charge_plan`): {"entity", "written_a", "orig_a", "window_until", "why"}.

* `written_a` is on the entity when the guard begins (or is the guard's original): Plugwhen's value; `orig_a` is the real
  original (stored with the intervention as `orig_outer`, so it stays when Plugwhen forgets its value);
* while Plugwhen's window runs (`window_until` later than now, `why` not `restore_pending`) the guard gives back only to
  Plugwhen's value, as before; afterwards up to the real original (never above the device's maximum).

Only read, nothing is written at Plugwhen. Without Plugwhen, or with an attribute that does not fit, nothing changes.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Iterable

PLAN_SUFFIX = "_charge_plan"
# review 2 (01.12.2026), fund 2: Plugwhen's states that only come while its window runs - they hold whatever `window_until` says
# (with a give-back still waiting Plugwhen showed the old window's end in the next window)
RUNNING = frozenset({"set", "same", "too_soon", "waiting", "foreign", "below_max"})
_AMPS = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*A?\s*$", re.IGNORECASE)


def find_plans(rows: Iterable[tuple[str, str, str | None, bool]]) -> list[str]:
    """The charge plan sensors of Plugwhen from the entity registry: rows (entity_id, domain, unique_id, disabled) of its config
    entries. Sensors whose unique_id ends with `_charge_plan`, sorted."""
    return sorted(eid for eid, domain, uid, disabled in rows
                  if domain == "sensor" and isinstance(uid, str) and uid.endswith(PLAN_SUFFIX) and not disabled)


def _amps(x: Any) -> float | None:
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    m = _AMPS.match(str(x)) if x is not None else None
    return float(m.group(1).replace(",", ".")) if m else None


def _time(x: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(x)) if x else None
    except ValueError:
        return None


def hint(attributes: Iterable[Any], entity_id: str | None, now: datetime,
         with_until: bool = False) -> tuple[Any, ...] | None:
    """(Plugwhen's value, its original, its window still runs) for `entity_id` from the attributes of Plugwhen's charge plan
    sensors; None if no car of Plugwhen holds a value on it. `with_until`: the window's end as a fourth value (None: unknown),
    stored with the intervention (review 2, fund 1)."""
    if not entity_id:
        return None
    for attrs in attributes or ():
        cur = attrs.get("current") if isinstance(attrs, dict) else None
        if not isinstance(cur, dict) or cur.get("entity") != entity_id:
            continue
        written, orig = _amps(cur.get("written_a")), _amps(cur.get("orig_a"))
        if written is None or orig is None:
            continue
        until = _time(cur.get("window_until"))
        try:
            ended = until is not None and until <= now
        except TypeError:   # one with and one without a time zone
            ended = False
        why = cur.get("why")
        hold = why != "restore_pending" and (not ended or why in RUNNING)
        return (written, orig, hold, until) if with_until else (written, orig, hold)
    return None
