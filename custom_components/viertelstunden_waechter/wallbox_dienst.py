"""Wallbox controlled by services (0.16.2, EXPERIMENTAL): a wallbox without a number entity for the charging current, driven
through actions (services) of Home Assistant - one that sets the current, optionally one that pauses and one that allows charging
again. The services are fields of the device; the defaults are those of the `keba` integration of Home Assistant (KEBA P20/P30:
`keba.set_current` with `current` in A, `keba.disable`, `keba.enable`), the only box known so far for this kind, taken from the
Home Assistant documentation and confirmed by a user - not tested on hardware. The guard never sends 0 A.

For the decision engine it is a wallbox (the same steps down to the minimum current, the pause as the last measure, the
give-back after 120 s of headroom). This module keeps what is special about such a box:

- *Failsafe*: a box with a failsafe falls back to its fallback current when no current command arrives in time. While the
  guard holds a limit it repeats the value every `refresh_s` seconds (0 = never).
- At least MIN_GAP_S between two *changed* commands (the rate limit of the box is unknown); a command that comes too early waits
  and is sent by the short timer of the coordinator. A repetition of the same value is no change.
- A command the box could not get (offline, entity without a state, the service failed) while giving back is *owed* and sent
  as soon as the box is there again (at most every RETRY_S, given up after GIVE_UP_S with a line in the log); a reduction is
  never owed (the engine checks it and leaves the device alone for a while).
- Someone else changes the current while the guard holds it (only seen with the sensor *set current*): the guard lets go and
  never sets it back (only what it set itself is taken back, as with the battery settings).

Pure Python without Home Assistant imports, so it can be tested offline. Times are POSIX seconds.
"""

from __future__ import annotations

import re
from typing import Any

KIND = "wallbox_service"   # the kind of the device (subentry type); deliberately not named after a brand
MIN_GAP_S = 10.0        # at least this long between two changed commands
LAG_S = 30.0            # a changed current shows in the sensor only after some reads (keba: every 5 s): not judged before
TICK_S = 5              # the short timer of the coordinator (waiting commands, failsafe repetition, owed commands)
REFRESH_DEFAULT_S = 15  # repetition while the guard holds a limit (the failsafe timeout of a KEBA is 30 s by default)
REFRESH_RANGE = (0, 300)  # 0 = no repetition (no failsafe at the box)
REFRESH_MIN_S = 5       # a repetition never more often than this
RETRY_S = 60.0          # an owed command is tried again at most this often
GIVE_UP_S = 3600.0      # ... and given up after this long (a line asks to check the box)
CURRENT_RANGE = (6, 62)  # amps the guard ever sends: never 0 (a pause goes through the pause service); keba.set_current
#                          accepts only 0 or 6 <= x < 63 (schema of the Home Assistant integration, read from its source)
DEFAULT_MIN_A, DEFAULT_MAX_A, DEFAULT_PHASES = 6, 16, 3

CURRENT, ENABLE, DISABLE = "current", "enable", "disable"

# device fields
D_SVC_CURRENT = "service_current"         # service that sets the current, e.g. keba.set_current
D_SVC_PARAM = "service_current_field"     # ... its field for the amps, e.g. current
D_SVC_PAUSE = "service_pause"             # service that pauses charging (optional), e.g. keba.disable
D_SVC_RESUME = "service_resume"           # service that allows it again (optional), e.g. keba.enable
D_REFRESH = "repeat_s"                    # repetition while a limit is held (s, 0 = never)
D_PHASES_N = "box_phases"                 # phases the box charges with (1 or 3)
D_ONLINE = "online_entity"                # binary sensor *Online* (optional)
D_PLUG = "plug_entity"                    # binary sensor *Plug* (optional, only shown in the bug report)
D_CHARGING = "charging_entity"            # binary sensor *Charging* (optional, only shown in the bug report)
DEFAULTS = {D_SVC_CURRENT: "keba.set_current", D_SVC_PARAM: "current", D_SVC_PAUSE: "keba.disable", D_SVC_RESUME: "keba.enable"}

_BAD = (None, "unavailable", "unknown", "")
_SERVICE = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
_FIELD = re.compile(r"[a-z0-9_]{1,40}")


def valid_service(s: Any) -> bool:
    """`domain.service` in lower case (no template, no entity id with spaces, nothing else)."""
    return isinstance(s, str) and bool(_SERVICE.fullmatch(s.strip()))


def valid_field(s: Any) -> bool:
    return isinstance(s, str) and bool(_FIELD.fullmatch(s.strip()))


def service(d: dict[str, Any], cmd: str, value: Any = None) -> tuple[str, str, dict[str, Any]] | None:
    """(domain, service, data) of a command for device `d`; only the current carries a value, always a whole number of amps.
    None when the device has no such service (pause/allow are optional)."""
    key = {CURRENT: D_SVC_CURRENT, DISABLE: D_SVC_PAUSE, ENABLE: D_SVC_RESUME}[cmd]
    svc = str(d.get(key) or (DEFAULTS[key] if cmd == CURRENT else "")).strip()
    if not valid_service(svc):
        return None
    domain, name = svc.split(".", 1)
    if cmd == CURRENT:
        field = str(d.get(D_SVC_PARAM) or DEFAULTS[D_SVC_PARAM]).strip()
        return domain, name, {field if valid_field(field) else DEFAULTS[D_SVC_PARAM]: int(value)}
    return domain, name, {}


def can_pause(d: dict[str, Any]) -> bool:
    return service(d, DISABLE) is not None and service(d, ENABLE) is not None


def engine_dict(d: dict[str, Any]) -> dict[str, Any]:
    """What the decision engine gets: a wallbox without phase switching that may pause (its own switch, Beta like the other
    wallboxes) only with both services for pausing and allowing again."""
    return {**d, "kind": "wallbox", "one_phase_option": None, "may_pause": bool(d.get("may_pause")) and can_pause(d),
            "pause_by_mode": False,
            "min_current": clamp_range(d.get("min_current", DEFAULT_MIN_A)),
            "max_current": clamp_range(d.get("max_current", DEFAULT_MAX_A))}


def clamp_range(v: Any) -> int:
    try:
        a = int(round(float(v)))
    except (TypeError, ValueError):
        a = DEFAULT_MAX_A
    return max(CURRENT_RANGE[0], min(CURRENT_RANGE[1], a))


def phases(d: dict[str, Any]) -> int:
    try:
        n = int(float(d.get(D_PHASES_N) or DEFAULT_PHASES))
    except (TypeError, ValueError):
        n = DEFAULT_PHASES
    return 1 if n < 2 else 2 if n == 2 else 3


def refresh_s(d: dict[str, Any]) -> float:
    """Seconds between two repetitions while the guard holds a limit; 0 = never, else never below REFRESH_MIN_S."""
    try:
        s = float(d.get(D_REFRESH, REFRESH_DEFAULT_S))
    except (TypeError, ValueError):
        s = REFRESH_DEFAULT_S
    if s <= 0:
        return 0.0
    return max(float(REFRESH_MIN_S), min(float(REFRESH_RANGE[1]), s))


def problem(online: str | None, power: str | None, current: str | None, has_online: bool, has_current: bool) -> str | None:
    """Why the box cannot be used now, or None. `online`/`power`/`current` are the states (None = entity missing):
    'offline' when the binary sensor *Online* is off, 'unavailable' when an entered entity has no state."""
    if has_online:
        if online in _BAD:
            return "unavailable"
        if online != "on":
            return "offline"
    if power in _BAD or (has_current and current in _BAD):
        return "unavailable"
    return None


def as_amps(state: str | None) -> float | None:
    try:
        return float(state) if state not in _BAD else None
    except (TypeError, ValueError):
        return None


class ServiceLink:
    """What the guard sent to one box, and what has to be sent next (the short timer asks `next`)."""

    def __init__(self, min_a: int = DEFAULT_MIN_A, max_a: int = DEFAULT_MAX_A, refresh: float = REFRESH_DEFAULT_S) -> None:
        self.min_a, self.max_a, self.refresh = int(min_a), int(max_a), float(refresh)
        self.held: int | None = None        # current the guard holds now (repeated for the failsafe)
        self.last: int | None = None        # last current sent
        self.before: float | None = None    # what the sensor showed before the last changed current (a box that did not follow)
        self.changed_at: float | None = None  # last changed command (current, enable, disable)
        self.sent_at: float | None = None   # last command of any kind, repetitions too
        self.disabled = False               # the guard sent `keba.disable` and no `keba.enable` since
        self.queue: list[list[Any]] = []    # [cmd, value]: changed commands waiting for MIN_GAP_S
        self.owed: list[list[Any]] = []     # [cmd, value]: give-back commands the box could not get yet
        self.owed_since: float | None = None
        self.owed_next: float | None = None
        self.down: str | None = None        # the reason the box was not usable, said once per outage
        self.fail_noted = False             # a failed repetition is said once until one works again

    # ---------- persistence ----------

    def to_dict(self) -> dict[str, Any]:
        return {"held": self.held, "last": self.last, "disabled": self.disabled, "owed": [list(x) for x in self.owed],
                "owed_since": self.owed_since}

    def load(self, d: Any) -> None:
        """What survives a restart: the last value, whether the guard disabled the box, and what is still owed. The repetition does
        not (a restart gives every limit back first)."""
        if not isinstance(d, dict):
            return
        try:
            self.last = int(d["last"]) if d.get("last") is not None else None
        except (TypeError, ValueError):
            self.last = None
        self.disabled = bool(d.get("disabled"))
        self.owed = [list(x) for x in (d.get("owed") or []) if isinstance(x, (list, tuple)) and len(x) == 2
                     and x[0] in (CURRENT, ENABLE, DISABLE)]
        try:
            self.owed_since = float(d["owed_since"]) if self.owed and d.get("owed_since") is not None else None
        except (TypeError, ValueError):
            self.owed_since = None
        self.owed_next = None

    # ---------- what the engine sees ----------

    def clamp(self, value: Any) -> int:
        return max(self.min_a, min(self.max_a, clamp_range(value)))

    def _in_lag(self, now: float) -> bool:
        return self.changed_at is not None and now - self.changed_at < LAG_S

    def shown(self, sensor: float | None, now: float) -> float:
        """The current the guard works with: the last value sent while the box cannot show it yet, else the sensor; without a
        sensor the last value sent, before any command the maximum."""
        if self.last is not None and (sensor is None or self._in_lag(now)):
            return float(self.last)
        if sensor is not None:
            return float(sensor)
        return float(self.max_a)

    def foreign(self, sensor: float | None, now: float) -> bool:
        """True if someone else changed the current the guard holds: the sensor shows neither the held value nor the one from
        before the command (that would be a box that did not follow, the engine checks it), and the box had time to show it."""
        if self.held is None or sensor is None or self._in_lag(now):
            return False
        if abs(sensor - self.held) <= 0.5:
            return False
        return not (self.before is not None and abs(sensor - self.before) <= 0.5)

    def let_go(self) -> None:
        """Someone else took over: nothing of the guard's current is repeated, waits or is owed any more."""
        self.held = None
        self.queue = [q for q in self.queue if q[0] != CURRENT]
        self.owed = [o for o in self.owed if o[0] != CURRENT]
        if not self.owed:
            self.owed_since = self.owed_next = None

    # ---------- commands ----------

    def _change(self, cmd: str, value: Any) -> bool:
        if cmd == CURRENT:
            return self.last is None or int(value) != self.last
        if cmd == DISABLE:
            return not self.disabled
        return self.disabled

    def gap_ok(self, now: float) -> bool:
        return self.changed_at is None or now - self.changed_at >= MIN_GAP_S

    def request(self, cmd: str, value: Any, now: float, immediate: bool = False) -> bool:
        """True: send now. False: the command waits for MIN_GAP_S (a newer current replaces a waiting one; a waiting enable and a
        disable cancel each other). `immediate` (the integration stops: there is no timer any more) sends at once."""
        if cmd == CURRENT:
            value = self.clamp(value)
        if immediate or not self._change(cmd, value) and not self.queue or self.gap_ok(now) and not self.queue:
            return True
        if cmd == CURRENT:
            self.queue = [q for q in self.queue if q[0] != CURRENT]
        else:
            other = ENABLE if cmd == DISABLE else DISABLE
            if any(q[0] == other for q in self.queue):
                self.queue = [q for q in self.queue if q[0] != other]
                return False
            self.queue = [q for q in self.queue if q[0] != cmd]
        self.queue.append([cmd, value])
        return False

    def sent(self, cmd: str, value: Any, hold: bool, now: float, sensor: float | None = None) -> None:
        """A command went out (a slow one counts as sent). `hold`: the guard holds a limit with it (repeated for the failsafe)."""
        # a current the box does not show yet counts as a change too (it has to show it first: lag, and `before` for the check)
        if self._change(cmd, value) or (cmd == CURRENT and sensor is not None and abs(sensor - int(value)) > 0.5):
            self.changed_at = now
            if cmd == CURRENT:
                self.before = sensor
        self.sent_at = now
        if cmd == CURRENT:
            self.last = int(value)
            self.held = int(value) if hold else None
        elif cmd == DISABLE:
            self.disabled = True
        else:
            self.disabled = False
        self.owed = [o for o in self.owed if o[0] != cmd and not (cmd == CURRENT and o[0] == CURRENT)]
        if cmd == ENABLE:
            self.owed = [o for o in self.owed if o[0] != DISABLE]
        if not self.owed:
            self.owed_since = self.owed_next = None
        self.fail_noted = False

    def owe(self, cmd: str, value: Any, now: float, wait: float = 0.0) -> None:
        """A give-back the box could not get: sent when it can be - at once when the box is back (`wait` 0, it was offline), or
        after `wait` seconds (the service failed)."""
        self.owed = [o for o in self.owed if o[0] != cmd]
        self.owed.append([cmd, self.clamp(value) if cmd == CURRENT else None])
        if self.owed_since is None:
            self.owed_since = now
        self.owed_next = now + wait
        if cmd == CURRENT:
            self.held = None

    def give_up(self, now: float) -> bool:
        """True once an owed command waited longer than GIVE_UP_S: it is dropped (the caller writes the line)."""
        if self.owed and self.owed_since is not None and now - self.owed_since >= GIVE_UP_S:
            self.owed, self.owed_since, self.owed_next = [], None, None
            return True
        return False

    def next(self, now: float, holding: bool, usable: bool) -> tuple[str, Any, str] | None:
        """What the short timer sends now, as (cmd, value, why) with why 'queued', 'owed' or 'repeat'; None = nothing.
        `holding`: the guard holds a limit on this box right now (really, not observed); `usable`: the box can take a command."""
        if not holding:
            self.held = None
        if not usable:
            return None
        if self.queue and self.gap_ok(now):
            cmd, value = self.queue.pop(0)
            return cmd, value, "queued"
        if self.owed and (self.owed_next is None or now >= self.owed_next) and not self.queue:
            cmd, value = self.owed[0]
            if cmd == ENABLE and not self.disabled:   # allowed again meanwhile: nothing left to do
                self.owed.pop(0)
                if not self.owed:
                    self.owed_since = self.owed_next = None
                return self.next(now, holding, usable)
            if self.gap_ok(now) or not self._change(cmd, value):
                self.owed_next = now + RETRY_S
                return cmd, value, "owed"
        if holding and self.held is not None and (self.refresh > 0 or self.last is None) and not self.queue:
            if self.sent_at is None or self.last is None or now - self.sent_at >= self.refresh:
                return CURRENT, self.held, "repeat"
        return None


ACTION_CMD = {"set_current": CURRENT, "wb_pause": DISABLE, "wb_resume": ENABLE}


def decide(link: ServiceLink, kind: str, value: Any, hold: bool, now: float, why: str | None, sensor: float | None,
           immediate: bool = False) -> tuple[Any, ...]:
    """What to do with an action of the engine (set_current, wb_pause, wb_resume):
    ('send', cmd, value)  send it now (then `link.sent`, or on an error `failed`),
    ('wait',)             it waits for MIN_GAP_S (the short timer sends it),
    ('down', why, new)    the box cannot take it; a give-back is owed (sent when the box is back), `new` = say it (once per outage),
    ('foreign',)          someone else changed the current meanwhile: the guard lets go and sets nothing back,
    ('skip',)             nothing to do (allowing again a box the guard never disabled).
    `hold`: after this action the guard holds a limit on the box (the engine kept the intervention)."""
    cmd = ACTION_CMD[kind]
    if cmd == CURRENT:
        value = link.clamp(value)
    if cmd == ENABLE and not link.disabled:
        if any(q[0] == DISABLE for q in link.queue):   # the pause never went out: it is simply dropped
            link.queue = [q for q in link.queue if q[0] != DISABLE]
        return ("skip",)
    if why is not None:
        if cmd == ENABLE or (cmd == CURRENT and not hold):
            link.owe(cmd, value, now)
        new = link.down is None
        link.down = why
        return ("down", why, new)
    if cmd == CURRENT and not hold and link.foreign(sensor, now):
        link.let_go()
        return ("foreign",)
    if not link.request(cmd, value, now, immediate):
        return ("wait",)
    return ("send", cmd, value)


def failed(link: ServiceLink, cmd: str, value: Any, hold: bool, now: float) -> None:
    """The service call failed: a give-back is owed (tried again after RETRY_S); a reduction is not (the engine checks it).
    A failed repetition waits for the next interval like a sent one (no attempt and warning every 5 s)."""
    if cmd == ENABLE or (cmd == CURRENT and not hold):
        link.owe(cmd, value, now, RETRY_S)
    elif cmd == CURRENT and value == link.last:
        link.sent_at = now


def tick(link: ServiceLink, now: float, holding: bool, why: str | None, sensor: float | None, paused: bool) -> list[tuple[Any, ...]]:
    """The short timer (every TICK_S) for one box. Events, in order:
    ('down', why)          the box became unusable while the guard needs it (said once per outage),
    ('back', why)          it is usable again: the held value is sent again at once, owed commands follow,
    ('foreign',)           someone else changed the held current: let go (the caller drops the intervention of the engine),
    ('give_up',)           an owed command waited GIVE_UP_S: dropped, the caller asks to check the box,
    ('send', cmd, value, why)  send this now ('queued', 'owed', 'repeat')."""
    events: list[tuple[Any, ...]] = []
    if why is not None:
        if link.down is None and (link.owed or link.queue or (holding and link.held is not None)):
            link.down = why
            events.append(("down", why))
        link.next(now, holding, False)
        if link.give_up(now):
            events.append(("give_up",))
        return events
    if link.down is not None:
        events.append(("back", link.down))
        link.down = None
        if holding and link.held is not None:
            link.last = None   # the box may have reset meanwhile: the held value goes out again at once, judged anew
            link.before = sensor
    if holding and not paused and link.foreign(sensor, now):
        link.let_go()
        events.append(("foreign",))
        holding = False
    if link.give_up(now):
        events.append(("give_up",))
    nxt = link.next(now, holding, True)
    if nxt is not None:
        events.append(("send", *nxt))
    return events
