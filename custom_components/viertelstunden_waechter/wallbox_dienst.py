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
  as soon as the box is there again (at most every RETRY_S, given up after GIVE_UP_TRIES attempts while the box was there, with
  a line and a notification); a reduction is never owed (the engine checks it and leaves the device alone for a while).
- The last give-back is checked (review 5, W3: the library sends by UDP without an answer): with the sensor *set current* the
  box must show it after LAG_S, else it is owed again; without the sensor, and for the allow command, it is sent once more.
- The guard disabled the box and the engine no longer holds a pause (a pause it could not confirm, a restart, an unload): the
  allow command is owed (review 5, W1) - the box is never left disabled by the guard.
- Someone else changes the current while the guard holds it (only seen with the sensor *set current*): the guard lets go and
  never sets it back (only what it set itself is taken back, as with the battery settings). A fall-back of the box to its
  failsafe current is no such change (review 5, M2): the held value goes out again.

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
GIVE_UP_TRIES = 10      # review 5 (W2): given up only after this many attempts while the box was there (time while it is gone,
#                         or Home Assistant is off, never counts); a line and a notification ask to check the box
PHASE_ONE = (0.75, 1.25)  # review 5 (M4): power / (current x volts) in this range while charging = the car charges on one phase
CHARGING_W = 1000.0       # ... judged only above this power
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
D_FAILSAFE = "failsafe_entity"            # binary sensor *Failsafe mode* (optional, review 5 M2): on = the box falls back on its own
D_FALLBACK = "fallback_current"           # the fallback current of the box in A (optional, 0 = unknown, review 5 M2)
DEFAULTS = {D_SVC_CURRENT: "keba.set_current", D_SVC_PARAM: "current", D_SVC_PAUSE: "keba.disable", D_SVC_RESUME: "keba.enable"}

# "Which wallbox?" (0.16.2): only for troubleshooting and the statistics, never for the control. KEBA fills in the services above,
# Other leaves them empty. Sent only as these fixed classes (counts), never a service name (those may be free text of the user),
# only with *Share anonymous data* and the consent of 0.15 (coordinator: _usage_step, build_report).
D_MODEL = "box_model"
MODEL_KEBA, MODEL_OTHER = "keba", "andere"
MODELS = (MODEL_KEBA, MODEL_OTHER)
ERLAUBT = frozenset(MODELS)   # the only keys of `einrichtung.wallbox_dienst` (a test keeps them)


def model(d: dict[str, Any]) -> str:
    """The class of a device: its choice; a device from before the choice (or with an unreadable one) counts as KEBA when its
    service for the current is one of the keba integration or not set (the default then), else as Other. Nothing is rewritten."""
    m = d.get(D_MODEL)
    if m in MODELS:
        return str(m)
    svc = str(d.get(D_SVC_CURRENT) or DEFAULTS[D_SVC_CURRENT]).strip()
    return MODEL_KEBA if svc.split(".", 1)[0] == "keba" else MODEL_OTHER


def prefill(m: Any) -> dict[str, Any]:
    """What the set-up dialog shows after the choice: KEBA with the services of the keba integration, Other without services."""
    m = m if m in MODELS else MODEL_KEBA
    return {D_MODEL: m, **DEFAULTS} if m == MODEL_KEBA else {D_MODEL: m}


def klassen(devices: Any) -> dict[str, int] | None:
    """`einrichtung.wallbox_dienst`: how many wallboxes driven by services are KEBA and how many Other - exactly the keys of
    ERLAUBT, only counts, never a service name. None without such a wallbox (nothing is sent then)."""
    out = dict.fromkeys(sorted(ERLAUBT), 0)
    for d in devices:
        if isinstance(d, dict) and d.get("kind") == KIND:
            out[model(d)] += 1
    return out if any(out.values()) else None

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


def fallback_a(d: dict[str, Any]) -> int:
    """The fallback current of the box entered by the user (0 = unknown)."""
    try:
        a = int(round(float(d.get(D_FALLBACK) or 0)))
    except (TypeError, ValueError):
        return 0
    return a if CURRENT_RANGE[0] <= a <= CURRENT_RANGE[1] else 0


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

    def __init__(self, min_a: int = DEFAULT_MIN_A, max_a: int = DEFAULT_MAX_A, refresh: float = REFRESH_DEFAULT_S,
                 fallback: int = 0) -> None:
        self.min_a, self.max_a, self.refresh = int(min_a), int(max_a), float(refresh)
        self.fallback = int(fallback or 0)  # the failsafe current of the box (0 = unknown)
        self.failsafe_on = False            # the binary sensor *Failsafe mode* is on (the coordinator sets it before each step)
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
        self.tries = 0                      # attempts of owed give-backs since one worked (only while the box was there)
        self.again: set[str] = set()        # owed again because the box did not show it (no line "done later")
        self.checks: dict[str, list[Any]] = {}  # cmd -> [value, sent at, sensor before]: the last give-back, checked after LAG_S
        self.fs_said = False                # a failsafe fall-back was seen and the held value sent again (until the box shows it)
        self.seen_phases: int | None = None  # phases estimated from power and current while charging (review 5, M4)
        self.down: str | None = None        # the reason the box was not usable, said once per outage
        self.fail_noted = False             # a failed repetition is said once until one works again

    # ---------- persistence ----------

    def to_dict(self) -> dict[str, Any]:
        return {"held": self.held, "last": self.last, "disabled": self.disabled, "owed": [list(x) for x in self.owed],
                "owed_since": self.owed_since, "tries": self.tries,
                "checks": [[cmd, c[0], c[2]] for cmd, c in self.checks.items()]}

    def load(self, d: Any) -> None:
        """What survives a restart: the last value, whether the guard disabled the box, what is still owed (with its attempts) and
        the give-backs still to check (checked LAG_S after the start). The repetition does not (a restart gives every limit back
        first). The time Home Assistant was off never counts towards giving up (review 5, W2)."""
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
        try:
            self.tries = max(0, min(GIVE_UP_TRIES, int(d.get("tries") or 0))) if self.owed else 0
        except (TypeError, ValueError):
            self.tries = 0
        self.checks = {}
        for c in d.get("checks") or []:
            if not (isinstance(c, (list, tuple)) and len(c) == 3 and c[0] in (CURRENT, ENABLE)):
                continue
            try:
                value = int(c[1]) if c[0] == CURRENT else None
                before = float(c[2]) if c[2] is not None else None
            except (TypeError, ValueError):
                continue
            self.checks[c[0]] = [value, None, before]   # the time starts with the first tick after the start

    # ---------- what the engine sees ----------

    def clamp(self, value: Any) -> int:
        return max(self.min_a, min(self.max_a, clamp_range(value)))

    def _in_lag(self, now: float) -> bool:
        return self.changed_at is not None and now - self.changed_at < LAG_S

    def shown(self, sensor: float | None, now: float) -> float:
        """The current the guard works with: the last value sent while the box cannot show it yet, else the sensor; without a
        sensor the last value sent, before any command (and after giving up) the maximum."""
        if self.last is not None and (sensor is None or self._in_lag(now)):
            return float(self.last)
        if sensor is not None:
            return float(sensor)
        return float(self.max_a)

    def phases_now(self, d: dict[str, Any], power_w: float | None, amps: float | None, now: float, volts: float) -> int:
        """Review 5 (M4): the phases the engine works with. Set to 1: 1. Else, while the car charges, a power of about one phase
        times the current the box allows (PHASE_ONE) means the car charges on one phase (a one-phase car at a three-phase box);
        not judged while a changed current cannot show yet. Not charging: the last estimate, else the setting."""
        n = phases(d)
        if n == 1:
            return 1
        if power_w is not None and power_w > CHARGING_W and amps and volts > 0 and not self._in_lag(now):
            ratio = power_w / (amps * volts)
            self.seen_phases = 1 if PHASE_ONE[0] <= ratio <= PHASE_ONE[1] else n
        return self.seen_phases or n

    def _fallback_like(self, sensor: float | None, now: float) -> bool:
        """Review 5 (M2): the box shows less than the held current, and that looks like its failsafe fall-back - the value is its
        fallback current, its failsafe is on, or the repetition failed or is overdue (no failsafe hint entered)."""
        if self.held is None or sensor is None or sensor >= self.held - 0.5:
            return False
        if self.fallback and abs(sensor - self.fallback) <= 0.5:
            return True
        if self.failsafe_on:
            return True
        return self.fail_noted or (self.refresh > 0 and self.sent_at is not None and now - self.sent_at > 2 * self.refresh)

    def fell_back(self, sensor: float | None, now: float) -> bool:
        """True once per episode when the box fell back to its failsafe current while the guard holds a limit: the held value goes
        out again (no foreign change). The episode ends when the box shows the held value again."""
        if self.held is None or sensor is None or self._in_lag(now):
            return False
        if abs(sensor - self.held) <= 0.5:
            self.fs_said = False
            return False
        if self.fs_said or not self._fallback_like(sensor, now):
            return False
        self.fs_said = True
        return True

    def foreign(self, sensor: float | None, now: float) -> bool:
        """True if someone else changed the current the guard holds: the sensor shows neither the held value nor the one from
        before the command (that would be a box that did not follow, the engine checks it), nor a failsafe fall-back, and the box
        had time to show it."""
        if self.held is None or sensor is None or self._in_lag(now):
            return False
        if abs(sensor - self.held) <= 0.5:
            return False
        if self._fallback_like(sensor, now):
            return False
        return not (self.before is not None and abs(sensor - self.before) <= 0.5)

    def let_go(self) -> None:
        """Someone else took over: nothing of the guard's current is repeated, waits or is owed any more."""
        self.held = None
        self.queue = [q for q in self.queue if q[0] != CURRENT]
        self.owed = [o for o in self.owed if o[0] != CURRENT]
        self.checks.pop(CURRENT, None)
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

    def sent(self, cmd: str, value: Any, hold: bool, now: float, sensor: float | None = None, verify: bool = False) -> None:
        """A command went out (a slow one counts as sent). `hold`: the guard holds a limit with it (repeated for the failsafe).
        A give-back (current without a limit, enable) is checked after LAG_S (`checks`), except the one sent again for that
        check (`verify`)."""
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
        n = len(self.owed)
        self.owed = [o for o in self.owed if o[0] != cmd and not (cmd == CURRENT and o[0] == CURRENT)]
        if cmd == ENABLE:
            self.owed = [o for o in self.owed if o[0] != DISABLE]
        if len(self.owed) != n:
            self.owed_next = None   # review 5 (K6): the next owed command after the gap, not after RETRY_S
        if not self.owed:
            self.owed_since = self.owed_next = None
        self.again.discard(cmd)
        if cmd == DISABLE:
            self.checks.pop(ENABLE, None)
        elif cmd == CURRENT and hold:
            self.checks.pop(CURRENT, None)   # a new limit: the give-back is moot
        elif not verify:
            self.checks[cmd] = [int(value) if cmd == CURRENT else None, now, sensor if cmd == CURRENT else None]
        if not self.owed and not self.checks:
            self.tries = 0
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

    def settle(self, paused: bool, now: float) -> bool:
        """Review 5 (W1): the guard disabled the box, but the engine holds no pause any more (a pause it could not confirm, a
        restart, an unload, the switch to observe): the allow command is owed. A pause still waiting is dropped. True when
        enable became owed here (the caller writes a line)."""
        if paused:
            return False
        self.queue = [q for q in self.queue if q[0] != DISABLE]
        if self.disabled and not any(x[0] == ENABLE for x in self.queue + self.owed):
            self.owe(ENABLE, None, now)
            return True
        return False

    def flush(self, now: float) -> None:
        """Review 5 (M1): the integration stops. Waiting give-backs become owed (they are saved and sent at once by the caller, or
        after the start); a waiting pause is dropped; a pause of the guard is taken back."""
        for cmd, value in self.queue:
            if cmd != DISABLE:
                self.owe(cmd, value, now)
        self.queue = []
        self.settle(False, now)

    def verify(self, sensor: float | None, now: float) -> tuple[Any, ...] | None:
        """Review 5 (W3): check the last give-back LAG_S after it went out. Current with a sensor: shown = done; still the value
        from before = not taken, owed again (('not_taken', cmd, value) the first time); another value = someone else or the
        failsafe, done. Without a sensor, and for the allow command (no sensor shows it): sent once more ('send', ..., 'verify')."""
        for cmd, c in list(self.checks.items()):
            value, at, before = c
            if at is None:
                c[1] = now
                continue
            if now - at < LAG_S or self.queue:
                continue
            del self.checks[cmd]
            if cmd == CURRENT and sensor is not None:
                if abs(sensor - value) <= 0.5:
                    if not self.owed and not self.checks:
                        self.tries = 0
                    continue
                if before is not None and abs(sensor - before) <= 0.5:
                    first = self.tries == 0
                    self.again.add(cmd)
                    self.owe(cmd, value, now)
                    if first:
                        return ("not_taken", cmd, value)
                continue
            return ("send", cmd, value, "verify")
        return None

    def give_up(self, now: float) -> list[str]:
        """The owed commands once they were tried GIVE_UP_TRIES times while the box was there and the next try is due: dropped
        (the caller writes the line and the notification). The state of the box is unknown now: no throttled value is kept as the
        one from before, and no allow command keeps being owed."""
        if not (self.owed and self.tries >= GIVE_UP_TRIES and (self.owed_next is None or now >= self.owed_next)):
            return []
        dropped = [o[0] for o in self.owed]
        self.owed, self.owed_since, self.owed_next = [], None, None
        if CURRENT in dropped:
            self.last = None
        if ENABLE in dropped:
            self.disabled = False
        self.tries, self.checks = 0, {}
        self.again.clear()
        return dropped

    def next(self, now: float, holding: bool, usable: bool) -> tuple[str, Any, str] | None:
        """What the short timer sends now, as (cmd, value, why) with why 'queued', 'owed', 'again' (owed because the box did not
        show it) or 'repeat'; None = nothing. `holding`: the guard holds a limit on this box right now (really, not observed);
        `usable`: the box can take a command."""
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
                self.tries += 1
                return cmd, value, "again" if cmd in self.again else "owed"
        if holding and self.held is not None and (self.refresh > 0 or self.last is None) and not self.queue:
            if self.sent_at is None or self.last is None or now - self.sent_at >= self.refresh:
                # review 5 (K5): a repetition that is a change (the box was gone, a failsafe fall-back) keeps the gap too
                if self.gap_ok(now) or not self._change(CURRENT, self.held):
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
    """The short timer (every TICK_S) for one box. `paused`: the engine holds a pause of this box. Events, in order:
    ('unpaused',)          the guard disabled the box and holds no pause any more: enable is owed (review 5, W1),
    ('down', why)          the box became unusable while the guard needs it (said once per outage),
    ('back', why)          it is usable again: the held value is sent again at once, owed commands follow,
    ('failsafe', a)        the box fell back to its failsafe current `a`: the held value goes out again (review 5, M2),
    ('foreign',)           someone else changed the held current: let go (the caller drops the intervention of the engine),
    ('not_taken', cmd, v)  the box does not show the last give-back: owed again (said once, review 5, W3),
    ('give_up', [cmds])    owed commands tried GIVE_UP_TRIES times while the box was there: dropped, the caller asks to check the box,
    ('send', cmd, value, why)  send this now ('queued', 'owed', 'again', 'repeat', 'verify').
    Time while the box is gone never counts towards giving up (review 5, W2)."""
    events: list[tuple[Any, ...]] = []
    if link.settle(paused, now):
        events.append(("unpaused",))
    if why is not None:
        if link.down is None and (link.owed or link.queue or (holding and link.held is not None)):
            link.down = why
            events.append(("down", why))
        link.next(now, holding, False)
        return events
    if link.down is not None:
        events.append(("back", link.down))
        link.down = None
        if holding and link.held is not None:
            link.last = None   # the box may have reset meanwhile: the held value goes out again at once, judged anew
            link.before = sensor
    if holding and not paused:
        if link.fell_back(sensor, now):
            events.append(("failsafe", sensor))
            link.last = None   # sent again as a change: the box gets LAG_S to show it
            link.before = sensor
        elif link.foreign(sensor, now):
            link.let_go()
            events.append(("foreign",))
            holding = False
    checked = link.verify(sensor, now)   # also while a lowering is held: the allow command after a pause
    if checked is not None:
        events.append(checked)
    dropped = link.give_up(now)
    if dropped:
        events.append(("give_up", dropped))
    if checked is not None and checked[0] == "send":
        return events
    nxt = link.next(now, holding, True)
    if nxt is not None:
        events.append(("send", *nxt))
    return events
