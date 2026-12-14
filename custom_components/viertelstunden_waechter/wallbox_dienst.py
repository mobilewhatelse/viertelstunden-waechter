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
  box must show it after LAG_S, else it is owed again; without the sensor it is sent once more. The allow command is checked at
  the charging state when it is known (review 6, M3: car plugged in, not charging after ENABLE_CHECK_S = owed again, given up
  after GIVE_UP_TRIES with a notification), else sent once more.
- The guard disabled the box and the engine no longer holds a pause (a pause it could not confirm, a restart, an unload): the
  allow command is owed (review 5, W1). If it cannot be sent or does not show, the guard says so (line and notification).
- Someone else changes the current while the guard holds it (only seen with the sensor *set current*): the guard lets go and
  never sets it back (only what it set itself is taken back, as with the battery settings). A fall-back of the box to its
  failsafe current is no such change (review 5, M2): the held value goes out again - but only once per intervention, and the
  failsafe sensor alone is no proof (review 6, W2: else a lasting fight with an automation that sets a lower current).
- At a stop only waiting give-backs are owed, never a waiting lowering (review 6, W1).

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
ENABLE_CHECK_S = 90.0     # review 6 (M3): a car needs a while to start after the allow command; not charging after this = not taken
CHECK_MAX_AGE_S = 600.0   # review 6 (K2): a check older than this at a start (Home Assistant was off) is dropped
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
            m = model(d)
            if m in out:   # only the keys of ERLAUBT, whatever model() returns
                out[m] += 1
    return out if any(out.values()) else None

_BAD = (None, "unavailable", "unknown", "")
_SERVICE = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
_FIELD = re.compile(r"[a-z0-9_]{1,40}")


def valid_service(s: Any) -> bool:
    """`domain.service` in lower case (no template, no entity id with spaces, nothing else)."""
    return isinstance(s, str) and bool(_SERVICE.fullmatch(s.strip()))


# Review 7 (K3): services that act on Home Assistant or the system are never a wallbox command. The guard calls the service of a
# wallbox without an entity at every peak, so a typo or a wrong choice under Other (homeassistant.restart as *Pause*) would restart
# Home Assistant. Refused in the set-up dialog: these whole domains, the guard's own services and every reload service.
# script.* stays allowed (a script of your own is the way for Other).
BLOCKED_DOMAINS = frozenset({"homeassistant", "hassio", "backup", "recorder", "system_log", "logger", "persistent_notification",
                             "viertelstunden_waechter", "cloud"})


def blocked_service(s: Any) -> bool:
    """True for a `domain.service` the guard must never call as a wallbox command (see BLOCKED_DOMAINS)."""
    domain, _, name = str(s or "").strip().partition(".")
    return domain in BLOCKED_DOMAINS or name == "reload" or name.startswith("reload_")


def valid_field(s: Any) -> bool:
    return isinstance(s, str) and bool(_FIELD.fullmatch(s.strip()))


def service(d: dict[str, Any], cmd: str, value: Any = None) -> tuple[str, str, dict[str, Any]] | None:
    """(domain, service, data) of a command for device `d`; only the current carries a value, always a whole number of amps in
    CURRENT_RANGE (review 14.12., K2: never 0). None when the device has no such service (pause/allow are optional) or the
    service is refused (review 14.12., K3: `blocked_service` holds here too, not only in the set-up dialog)."""
    key = {CURRENT: D_SVC_CURRENT, DISABLE: D_SVC_PAUSE, ENABLE: D_SVC_RESUME}[cmd]
    svc = str(d.get(key) or (DEFAULTS[key] if cmd == CURRENT else "")).strip()
    if not valid_service(svc) or blocked_service(svc):
        return None
    domain, name = svc.split(".", 1)
    if cmd == CURRENT:
        field = str(d.get(D_SVC_PARAM) or DEFAULTS[D_SVC_PARAM]).strip()
        return domain, name, {field if valid_field(field) else DEFAULTS[D_SVC_PARAM]: clamp_range(value)}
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


def charging_state(charging: str | None, plug: str | None, power_w: float | None) -> bool | None:
    """Review 6 (M3): whether the box charges, for the check of the allow command. True: the binary sensor *Charging* is on or the
    power is above CHARGING_W. False: the car is plugged in (binary sensor *Plug* on) and neither. None: not known (no plug sensor,
    or the car is not plugged in) - then the allow command is only sent once more."""
    if charging == "on" or (power_w is not None and power_w > CHARGING_W):
        return True
    if plug == "on":
        return False
    return None


def pause_phases(iv: Any, d: dict[str, Any]) -> None:
    """Review 6 (M1): a pause of this wallbox is resumed on the phases set, never on the estimate (a three-phase car that charges
    with little power looks like a one-phase one; ending the pause on one phase would come too early). The same for an
    intervention made only for the pause. Called right after the engine paused the box."""
    p = iv.get("paused") if isinstance(iv, dict) else None
    if not isinstance(p, dict):
        return
    n = phases(d)
    p["phases"] = n
    if p.get("new_iv"):
        iv["phases"], iv["one_phase"] = n, n == 1


def _number(v: Any) -> bool:
    try:
        float(v)
    except (TypeError, ValueError):
        return False
    return True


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
        # the binary sensor *Failsafe mode* (the coordinator sets it before each step): None = no sensor, False = off (the box
        # cannot fall back: a lower value is always someone else), True = on (a fall-back is possible, not proven: review 6, W2)
        self.failsafe_on: bool | None = None
        self.held: int | None = None        # current the guard holds now (repeated for the failsafe)
        self.last: int | None = None        # last current sent
        self.before: float | None = None    # what the sensor showed before the last changed current (a box that did not follow)
        self.changed_at: float | None = None  # last changed command (current, enable, disable)
        self.sent_at: float | None = None   # last command of any kind, repetitions too
        self.disabled = False               # the guard sent `keba.disable` and no `keba.enable` since
        self.queue: list[list[Any]] = []    # [cmd, value, hold]: changed commands waiting for MIN_GAP_S; hold = a limit (review 6, W1)
        self.owed: list[list[Any]] = []     # [cmd, value]: give-back commands the box could not get yet
        self.owed_since: float | None = None
        self.owed_next: float | None = None
        self.tries = 0                      # attempts of owed give-backs since one worked (only while the box was there)
        self.again: set[str] = set()        # owed again because the box did not show it (no line "done later")
        self.nt_said: set[str] = set()      # the line "not taken" was written for this give-back (review 6, K10)
        self.checks: dict[str, list[Any]] = {}  # cmd -> [value, sent at, sensor before]: the last give-back, checked after LAG_S
        self.fs_used = False                # a failsafe fall-back was taken in this intervention (review 6, W2: only once)
        self.fs_resend = False              # the next current sent is the one after that fall-back (no `before` for it)
        self.seen_phases: int | None = None  # phases estimated from power and current while charging (review 5, M4)
        self.three_seen = False             # three phases were seen in this charge (review 6, M1: kept until it stops)
        self.down: str | None = None        # the reason the box was not usable, said once per outage
        self.fail_noted = False             # a failed repetition is said once until one works again
        self.failed_at: float | None = None  # review 14.12. (K1): a held current that failed is tried again only after a gap
        # review 14.12. (W1): the sensor *set current* is judged only once it showed a command of the guard (KEBA: the integration
        # sends the current in a way the sensor may not show). `probe` = [value sent, what the sensor showed before].
        self.mirrored = False
        self.probe: list[float] | None = None
        self.sensor_id: str | None = None   # round 2 (B2): the sensor `mirrored` belongs to (set by `link_for`)

    # ---------- persistence ----------

    def to_dict(self) -> dict[str, Any]:
        return {"held": self.held, "last": self.last, "before": self.before, "disabled": self.disabled, "owed": [list(x) for x in self.owed],
                "owed_since": self.owed_since, "tries": self.tries, "mirrored": self.mirrored, "sensor_id": self.sensor_id,
                "checks": [[cmd, c[0], c[2], c[1]] for cmd, c in self.checks.items()]}

    def load(self, d: Any, now: float | None = None) -> None:
        """What survives a restart: the last value, whether the guard disabled the box, what is still owed (with its attempts) and
        the give-backs still to check (checked LAG_S after the start). The repetition does not (a restart gives every limit back
        first). The time Home Assistant was off never counts towards giving up (review 5, W2). Review 6 (K2): a check older than
        CHECK_MAX_AGE_S is dropped (after a long outage the user may have set the box otherwise); an owed current is sent only
        while the box still shows the throttled value (see `moot`)."""
        if not isinstance(d, dict):
            return
        try:
            self.last = clamp_range(int(d["last"])) if d.get("last") is not None else None   # review 14.12. (K2): never 0
        except (TypeError, ValueError):
            self.last = None
        try:
            self.before = float(d["before"]) if d.get("before") is not None else None
        except (TypeError, ValueError):
            self.before = None
        self.disabled = bool(d.get("disabled"))
        self.owed = [[x[0], clamp_range(x[1]) if x[0] == CURRENT else None] for x in (d.get("owed") or [])
                     if isinstance(x, (list, tuple)) and len(x) == 2 and x[0] in (CURRENT, ENABLE, DISABLE)
                     and (x[0] != CURRENT or _number(x[1]))]
        # round 2 (B2): proven only for the same sensor; another one (or a store without the id) starts unproven
        self.mirrored = bool(d.get("mirrored")) and self.sensor_id is not None and d.get("sensor_id") == self.sensor_id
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
            if not (isinstance(c, (list, tuple)) and len(c) in (3, 4) and c[0] in (CURRENT, ENABLE)):
                continue
            try:
                value = clamp_range(c[1]) if c[0] == CURRENT else None
                before = float(c[2]) if c[2] is not None else None
                at = float(c[3]) if len(c) == 4 and c[3] is not None else None
            except (TypeError, ValueError):
                continue
            if now is not None and at is not None and now - at > CHECK_MAX_AGE_S:
                continue
            self.checks[c[0]] = [value, None, before]   # the time starts with the first tick after the start

    # ---------- what the engine sees ----------

    def clamp(self, value: Any) -> int:
        return max(self.min_a, min(self.max_a, clamp_range(value)))

    def _in_lag(self, now: float) -> bool:
        return self.changed_at is not None and now - self.changed_at < LAG_S

    def learn(self, sensor: float | None, now: float) -> None:  # noqa: ARG002 - now kept for the callers
        """Review 14.12. (W1): the sensor showed the current the guard sent (and something else before it): from now on it is
        judged (someone else, a fall-back, a give-back not taken). Kept across a restart. Also within the lag: showing the new
        value is proof enough."""
        if self.mirrored or self.probe is None or sensor is None:
            return
        if abs(sensor - self.probe[0]) <= 0.5:
            self.mirrored = True
            self.probe = None

    def trusted(self, sensor: float | None) -> float | None:
        """Review 14.12. (W1): the sensor value the guard judges by: None while the sensor never showed a command of the guard
        (it may show something else than the current set, e.g. a KEBA), and never 0 (no car, a full car: the box was not set to
        0 by anyone - the guard never sends it). Then the box is treated like one without the sensor."""
        if sensor is None or sensor <= 0.5 or not self.mirrored:
            return None
        return sensor

    def zero_foreign(self, sensor: float | None, now: float) -> bool:
        """Round 2 (B1): a sensor that showed the guard's commands shows 0 A while the guard holds a limit, after the lag: someone
        set 0 A (the user, Plugwhen's "0 A as stop"). That is someone else, as up to 0.16.2: let go, nothing given back. A sensor
        that never showed a command falls to 0 without meaning anything (W1): not judged."""
        return (self.mirrored and self.held is not None and sensor is not None and sensor <= 0.5
                and not self._in_lag(now))

    def estimates(self, sensor: float | None) -> bool:
        """Round 2 (B3): the phases are estimated only with a sensor the guard judges (`trusted`), never with the value sent."""
        return self.trusted(sensor) is not None

    def shown(self, sensor: float | None, now: float) -> float:
        """The current the guard works with: the last value sent while the box cannot show it yet, else the sensor; without a
        sensor the last value sent, before any command (and after giving up) the maximum. Review 14.12. (W1): after a command
        only a sensor that showed one of the guard's commands counts (`trusted`); before any command the sensor (above 0) says
        where the box stands."""
        s = self.trusted(sensor)
        if self.last is not None and (s is None or self._in_lag(now)):
            return float(self.last)
        if s is not None:
            return float(s)
        if sensor is not None and sensor > 0.5:
            return float(sensor)
        return float(self.max_a)

    def phases_now(self, d: dict[str, Any], power_w: float | None, amps: float | None, now: float, volts: float,
                   has_sensor: bool = True) -> int:
        """Review 5 (M4): the phases the engine works with. Set to 1: 1. Else, while the car charges, a power of about one phase
        times the current the box allows (PHASE_ONE) means the car charges on one phase (a one-phase car at a three-phase box);
        not judged while a changed current cannot show yet. Not charging: the last estimate, else the setting.
        Review 6 (M1): once three phases were seen in a charge they stay until it stops (a three-phase car that charges with
        little power at the end looks like a one-phase one). The estimate is for the lever only; a pause uses the setting
        (`pause_phases`). Review 14.12. (M1): without the sensor *set current* nothing is estimated (the current is only the
        maximum assumed, a three-phase car at a box set lower by its app would look one-phase): the setting counts."""
        n = phases(d)
        if n == 1 or not has_sensor:
            return n
        if power_w is not None and power_w > CHARGING_W and amps and volts > 0 and not self._in_lag(now):
            ratio = power_w / (amps * volts)
            if ratio > PHASE_ONE[1]:
                self.three_seen = True
            self.seen_phases = 1 if PHASE_ONE[0] <= ratio <= PHASE_ONE[1] and not self.three_seen else n
        elif power_w is not None and power_w <= CHARGING_W:
            self.three_seen = False   # the charge stopped: the next one (maybe another car) is estimated anew
        return self.seen_phases or n

    def _fallback_like(self, sensor: float | None, now: float) -> bool:
        """Review 5 (M2): the box shows less than the held current, and that looks like its failsafe fall-back - the value is its
        fallback current, or the repetition failed or is overdue. Review 6 (W2): only once per intervention (`fs_used`); the
        failsafe sensor *on* alone is no proof (it only says the failsafe is set up), *off* rules a fall-back out."""
        if self.held is None or sensor is None or sensor >= self.held - 0.5:
            return False
        if self.fs_used or self.failsafe_on is False:
            return False
        if self.fallback and abs(sensor - self.fallback) <= 0.5:
            return True
        return self.fail_noted or (self.refresh > 0 and self.sent_at is not None and now - self.sent_at > 2 * self.refresh)

    def _shows_held(self, sensor: float) -> bool:
        """The box shows the held value: it followed, so a later other value is no box that did not follow (review 6, W2)."""
        if self.held is not None and abs(sensor - self.held) <= 0.5:
            self.before = None
            return True
        return False

    def fell_back(self, sensor: float | None, now: float) -> bool:
        """True once per intervention when the box fell back to its failsafe current while the guard holds a limit: the held value
        goes out again (no foreign change). A second fall-back in the same intervention counts as someone else (review 6, W2)."""
        if self.held is None or sensor is None or self._in_lag(now):
            return False
        if self._shows_held(sensor) or not self._fallback_like(sensor, now):
            return False
        self.fs_used = True
        return True

    def foreign(self, sensor: float | None, now: float) -> bool:
        """True if someone else changed the current the guard holds: the sensor shows neither the held value nor the one from
        before the command (that would be a box that did not follow, the engine checks it), nor a failsafe fall-back, and the box
        had time to show it."""
        if self.held is None or sensor is None or self._in_lag(now):
            return False
        if self._shows_held(sensor):
            return False
        if self._fallback_like(sensor, now):
            return False
        return not (self.before is not None and abs(sensor - self.before) <= 0.5)

    def let_go(self) -> None:
        """Someone else took over: nothing of the guard's current is repeated, waits or is owed any more."""
        self.held = None
        self.fs_used = False
        self.queue = [q for q in self.queue if q[0] != CURRENT]
        self.owed = [o for o in self.owed if o[0] != CURRENT]
        self.checks.pop(CURRENT, None)
        self.nt_said.discard(CURRENT)
        if not self.owed:
            self.owed_since = self.owed_next = None

    def moot(self, sensor: float | None) -> int | None:
        """Review 6 (K2): an owed current is given back only while the box still shows the throttled value. Shows it something
        else (set by hand meanwhile, a box that restarted), it is dropped: what others set stays. Returns the dropped value. Not for
        a give-back the box did not take (`again`: it still shows the value from before)."""
        if sensor is None or self.last is None or CURRENT in self.again:
            return None
        own = [self.last] + ([self.before] if self.before is not None else [])   # the last value, or the one before it (not shown yet)
        for o in self.owed:
            if o[0] == CURRENT and o[1] is not None and int(o[1]) != self.last \
                    and all(abs(sensor - v) > 0.5 for v in own) and abs(sensor - int(o[1])) > 0.5:
                self._drop_owed(CURRENT)
                return int(o[1])
        return None

    def _drop_owed(self, cmd: str) -> None:
        self.owed = [o for o in self.owed if o[0] != cmd]
        if not self.owed:
            self.owed_since = self.owed_next = None
            if not self.checks:
                self.tries = 0

    # ---------- commands ----------

    def _change(self, cmd: str, value: Any) -> bool:
        if cmd == CURRENT:
            return self.last is None or int(value) != self.last
        if cmd == DISABLE:
            return not self.disabled
        return self.disabled

    def gap_ok(self, now: float) -> bool:
        return self.changed_at is None or now - self.changed_at >= MIN_GAP_S

    def request(self, cmd: str, value: Any, now: float, immediate: bool = False, hold: bool | None = None) -> bool:
        """True: send now. False: the command waits for MIN_GAP_S (a newer current replaces a waiting one; a waiting enable and a
        disable cancel each other). `immediate` (the integration stops: there is no timer any more) sends at once. `hold`: the
        command is a limit (review 6, W1: a waiting limit is never owed at a stop); default: disable yes, enable no."""
        if cmd == CURRENT:
            value = self.clamp(value)
        if hold is None:
            hold = cmd == DISABLE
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
        self.queue.append([cmd, value, bool(hold)])
        return False

    def sent(self, cmd: str, value: Any, hold: bool, now: float, sensor: float | None = None, verify: bool = False) -> None:
        """A command went out (a slow one counts as sent). `hold`: the guard holds a limit with it (repeated for the failsafe).
        A give-back (current without a limit, enable) is checked after LAG_S (`checks`), except the one sent again for that
        check (`verify`)."""
        # a current the box does not show yet counts as a change too (it has to show it first: lag, and `before` for the check) -
        # but never a repetition of the value held (review 6, W2: else the lag never ends while the box shows another value)
        repeat = cmd == CURRENT and hold and self.held is not None and self.last == int(value) == self.held
        if self._change(cmd, value) or (cmd == CURRENT and not repeat and sensor is not None and abs(sensor - int(value)) > 0.5):
            self.changed_at = now
            if cmd == CURRENT:
                # after a failsafe fall-back the box has to show the held value again: if it does not, that is someone else
                self.before = None if self.fs_resend else sensor
                if not self.mirrored and sensor is not None and sensor > 0.5 and abs(sensor - int(value)) > 0.5:
                    self.probe = [float(int(value)), float(sensor)]   # review 14.12. (W1): does the sensor show it?
        if cmd == CURRENT:
            self.fs_resend = False
        self.sent_at = now
        if cmd == CURRENT:
            self.failed_at = None
            self.last = int(value)
            self.held = int(value) if hold else None
            self.queue = [q for q in self.queue if q[0] != CURRENT]   # review 6 (W1): a newer current replaces a waiting one
            if not hold:
                self.fs_used = False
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
            self.nt_said.discard(ENABLE)
        elif cmd == CURRENT and hold:
            self.checks.pop(CURRENT, None)   # a new limit: the give-back is moot
            self.nt_said.discard(CURRENT)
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
            self.queue = [q for q in self.queue if q[0] != CURRENT]   # review 6 (W1): an older waiting step never goes out first

    def limit_while_down(self, value: int) -> None:
        """Review 6 (K1): the engine lowers while the box is gone: an older owed give-back is moot (the new limit replaces it) and
        the new value is held, so it goes out as soon as the box is back."""
        self._drop_owed(CURRENT)
        self.checks.pop(CURRENT, None)
        self.queue = [q for q in self.queue if q[0] != CURRENT]
        self.held = int(value)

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
        after the start); a waiting pause is dropped; a pause of the guard is taken back. Review 6 (W1): a waiting lowering is
        dropped, never owed (it would go out after the release and leave the box throttled)."""
        waiting, self.queue = self.queue, []
        for q in waiting:
            cmd, value, hold = q[0], q[1], (q[2] if len(q) > 2 else q[0] == DISABLE)
            if cmd == ENABLE or (cmd == CURRENT and not hold):
                self.owe(cmd, value, now)
        self.settle(False, now)

    def _not_taken(self, cmd: str, value: Any, now: float, wait: float = 0.0) -> tuple[Any, ...] | None:
        """Owed again because the box does not show it; ('not_taken', cmd, value) once per give-back (review 6, K10). Review
        14.12. (K4): sent again `wait` seconds later (at most every RETRY_S after the last attempt)."""
        self.again.add(cmd)
        if cmd == ENABLE:
            self.disabled = True   # the box is still disabled: the allow command is still due
        self.owe(cmd, value, now, wait)
        if cmd in self.nt_said:
            return None
        self.nt_said.add(cmd)
        return ("not_taken", cmd, value)

    def verify(self, sensor: float | None, now: float, charging: bool | None = None) -> tuple[Any, ...] | None:
        """Review 5 (W3): check the last give-back LAG_S after it went out. Current with a sensor: shown = done; still the value
        from before = not taken, owed again (('not_taken', cmd, value) the first time); another value = someone else or the
        failsafe, done. Without a sensor: sent once more ('send', ..., 'verify'). The allow command (review 6, M3): charging =
        done; car plugged in and not charging after ENABLE_CHECK_S = not taken, owed again; not known: sent once more."""
        for cmd, c in list(self.checks.items()):
            value, at, before = c
            if at is None:
                c[1] = now
                continue
            if cmd == ENABLE and charging:
                del self.checks[cmd]
                self.nt_said.discard(cmd)
                if not self.owed and not self.checks:
                    self.tries = 0
                continue
            wait = ENABLE_CHECK_S if cmd == ENABLE and charging is False else LAG_S
            if now - at < wait or self.queue:
                continue
            del self.checks[cmd]
            if cmd == ENABLE and charging is False:
                out = self._not_taken(cmd, value, now)
                if out is not None:
                    return out
                continue
            if cmd == CURRENT and sensor is not None:
                if abs(sensor - value) <= 0.5:
                    self.nt_said.discard(cmd)
                    if not self.owed and not self.checks:
                        self.tries = 0
                    continue
                if before is not None and abs(sensor - before) <= 0.5:
                    out = self._not_taken(cmd, value, now, max(0.0, RETRY_S - (now - at)))
                    if out is not None:
                        return out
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
        self.nt_said.clear()
        return dropped

    def next(self, now: float, holding: bool, usable: bool) -> tuple[str, Any, str] | None:
        """What the short timer sends now, as (cmd, value, why) with why 'queued', 'owed', 'again' (owed because the box did not
        show it) or 'repeat'; None = nothing. `holding`: the guard holds a limit on this box right now (really, not observed);
        `usable`: the box can take a command."""
        if not holding:
            self.held = None
            self.fs_used = False   # the intervention ended: a fall-back in the next one is taken once again
        if not usable:
            return None
        if self.queue and self.gap_ok(now):
            cmd, value = self.queue.pop(0)[:2]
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
        if self.failed_at is not None and now - self.failed_at < max(MIN_GAP_S, self.refresh):
            return None   # review 14.12. (K1): a failed held current is not called again at every tick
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
    ('zero',)             the same for 0 A set from outside (round 2 B1), let go without the rest (round 3 M2),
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
        elif cmd == CURRENT:
            link.limit_while_down(value)   # review 6 (K1): an older owed give-back never overrides this lowering
        new = link.down is None
        link.down = why
        return ("down", why, new)
    if cmd == CURRENT and not hold and link.zero_foreign(sensor, now):
        link.let_go()
        return ("zero",)   # round 3 (M2): 0 A from outside, the caller lets go without the rest
    if cmd == CURRENT and not hold and link.foreign(link.trusted(sensor), now):
        link.let_go()
        return ("foreign",)
    if not link.request(cmd, value, now, immediate, hold if cmd == CURRENT else None):
        return ("wait",)
    return ("send", cmd, value)


def link_for(d: dict[str, Any]) -> ServiceLink:
    """The link of device `d` as the coordinator builds it (round 2, B2: with the sensor `mirrored` belongs to)."""
    e = engine_dict(d)
    link = ServiceLink(e["min_current"], e["max_current"], refresh_s(d), fallback_a(d))
    link.sensor_id = str(d.get("current_entity") or "") or None
    return link


def failed(link: ServiceLink, cmd: str, value: Any, hold: bool, now: float) -> None:
    """The service call failed: a give-back is owed (tried again after RETRY_S); a reduction is not (the engine checks it).
    A failed repetition waits for the next interval like a sent one (no attempt and warning every 5 s)."""
    if cmd == ENABLE or (cmd == CURRENT and not hold):
        link.owe(cmd, value, now, RETRY_S)
    elif cmd == CURRENT:   # review 14.12. (K1): also right after "back" (last is None then), never again at the next tick
        link.sent_at = now
        link.failed_at = now


def tick(link: ServiceLink, now: float, holding: bool, why: str | None, sensor: float | None, paused: bool,
         charging: bool | None = None) -> list[tuple[Any, ...]]:
    """The short timer (every TICK_S) for one box. `paused`: the engine holds a pause of this box. `charging`: see
    `charging_state` (review 6, M3: the check of the allow command). Events, in order:
    ('unpaused',)          the guard disabled the box and holds no pause any more: enable is owed (review 5, W1),
    ('down', why)          the box became unusable while the guard needs it (said once per outage),
    ('back', why)          it is usable again: the held value is sent again at once, owed commands follow,
    ('failsafe', a)        the box fell back to its failsafe current `a`: the held value goes out again, once per intervention
                           (review 5 M2, review 6 W2),
    ('foreign',)           someone else changed the held current: let go (the caller drops the intervention of the engine),
    ('zero',)              someone else set 0 A (a sensor that showed the commands, after the lag): let go, no rest (round 3, M2),
    ('moot', v)            an owed give-back `v` is dropped: the box shows another value than the throttled one (review 6, K2),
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
    link.learn(sensor, now)
    raw, sensor = sensor, link.trusted(sensor)   # review 14.12. (W1): an unproven sensor and 0 are judged like no sensor
    back = link.down is not None
    if back:
        events.append(("back", link.down))
        link.down = None
        if holding and link.held is not None:
            link.last = None   # the box may have reset meanwhile: the held value goes out again at once, judged anew
            link.before = raw
    if holding and not paused and not back:   # just back: the held value goes out first, judged after the lag
        if link.zero_foreign(raw, now):   # round 2 (B1): 0 A set by someone else; round 3 (M2): let go without the rest
            link.let_go()
            events.append(("zero",))
            holding = False
        elif link.fell_back(sensor, now):
            events.append(("failsafe", sensor))
            link.last = None     # sent again as a change: the box gets LAG_S to show it
            link.before = None   # review 6 (W2): if it does not show it then, that counts as someone else
            link.fs_resend = True
        elif link.foreign(sensor, now):
            link.let_go()
            events.append(("foreign",))
            holding = False
    gone = link.moot(sensor)
    if gone is not None:
        events.append(("moot", gone))
    checked = link.verify(sensor, now, charging)   # also while a lowering is held: the allow command after a pause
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
