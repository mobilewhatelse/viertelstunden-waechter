"""Connects the decision engine with Home Assistant: reads states, runs the engine, executes actions."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CONDITION, CONF_GRID_ENERGY, CONF_GRID_INVERT, CONF_GRID_POWER, CONF_LIMIT, CONF_LOCK, CONF_MARGIN, CONF_VOLTAGE,
    CONF_NOTIFY, D_ALLOW, D_CURRENT, D_ID, D_KIND, D_NAME, D_OFF_SCRIPT, D_ON_SCRIPT, D_PHASE, D_PHASES, D_POWER, D_POWER_INVERT,
    D_RESTORE, D_SWITCH, DOMAIN, MODE_ACTIVE, MODE_OBSERVE, MODE_OFF, UPDATE_INTERVAL,
    D_BASE, D_EFFICIENCY, D_CAPACITY, D_CHARGE_MAX, D_CHARGE_MIN, D_CONNECTED, D_DEPARTURE, D_START, D_START_VALUE, D_STOP,
    D_STOP_VALUE, D_TARGET_ENTITY, D_TARGET_SOC, D_OBSERVE,
    D_COMFORT, D_MIN_SOC, D_REL1, D_REL1_VALUE, D_REL2, D_REL2_VALUE, D_RESTORE_ORIG, D_RESTORE_STEPWISE, D_SOC_STEP, D_RECHARGE_AT, D_RECHARGE_ENTITY, D_RECHARGE_VALUE, D_SOC, D_VALUE,
    CONF_AI_TASK, CONF_CHARGE_PLAN, CONF_MAX_AGE, CONF_OUTDOOR_TEMP, CONF_PLANNER, CONF_WEATHER, DEFAULT_MAX_AGE_S, D_RESERVE_ENTITY, D_RESERVE_LEAD, D_RESERVE_VALUE,
)
from .const import CONF_EVCC_BACKUP, CONF_EVCC_PASSWORD, CONF_EVCC_URL, D_EVCC_LOADPOINT, D_EVCC_ONE_PHASE, D_EVCC_PASSWORD, D_EVCC_URL
from .const import D_ART, D_BATTERY_POWER, D_MAX_CURRENT, D_POWER_W
from .const import D_RUNNING, D_START_KW, D_START_MAX, PRECAUTION_ENTITIES
from .const import D_MAY_PAUSE, D_WB_PAUSE, D_WB_PAUSE_VALUE, D_WB_RESUME, D_WB_RESUME_VALUE
from .const import D_RELEASE_SCRIPT
from . import autoakku as ak
from . import plugwhen_original as po
from . import berater
from . import geraete_check as gc
from . import nachrichten
from . import protokoll as pr
from . import wallbox_dienst as wdn
from .erreichbar import Reach
from .pause import Pause, find_partner, follow, until_text
from .evcc import (SOURCES_DIFFER_AFTER_S, EvccClient, GridDiffer, choose_grid, parse_grid_kw, parse_loadpoint, target_ceiling,
                   virtual_current)
from .explain import build_instructions, extract_text, plain_summary
from .messages import Messages, is_note_text, limit_note, mark_old_notes, log_line, notify_hint, notify_targets
from .export import days_csv, quarters_csv
from .forecast import (
    UNPLUGGED_HOUSE_ONLY_QUARTERS, max_kw_for, LoadModel, WeatherCurve, add_running_charge, apply_car_plan, combine, quiet_until, running_charge_hours, splice, wallbox_total_w, fit_curve, parse_plan_windows, hourly, reserve_kw, reserve_window, risk_windows, weekly_profile, frozen_value, is_freeze, recharge_due, recharge_done, recharge_ended_near, recharge_guess, recharge_measured_kw, recharge_wait,
    RECHARGE_CHARGING_KW, RECHARGE_LEARN_HOURS,
    PlanCache, reserve_plan, reserve_plan_attributes,
)
from .corrections import correct_quarter as _correct_quarter, remove_quarter as _remove_quarter
from . import rueckmeldung as rm
from . import wirkung as wi
from . import fehlerbericht as fb
from .plan import charging_allowed, make_plan
from .pricing import effective_limit as _effective_limit, monthly_cost
from .report import week_label, week_report
from .engine import (
    KIND_BATTERY, KIND_SCRIPT, KIND_SETTING, KIND_VEHICLE, KIND_SWITCH, KIND_THROTTLE, KIND_WALLBOX, STRATEGY_COMFORT, Action,
    DeviceConfig, Guard, Reading, KIND_EVCC, WALLBOX_KINDS, amps_of, largest_load, percent_of, pick_option, smoothed_forecast, step_down,
    POWER_GAP_KEEP, POWER_GAP_MIN_KW, power_gap, MISS_REST_MIN,
)

_LOGGER = logging.getLogger(__name__)
_BAD = (None, "", STATE_UNKNOWN, STATE_UNAVAILABLE)


def _same_value(state: str, wanted: str) -> bool:
    """Equal as text, or as numbers (so 800 and 800.0 are the same)."""
    if state == wanted:
        return True
    try:
        return abs(float(state) - float(wanted)) < 0.5
    except ValueError:
        return False


LAG_CYCLES = 6   # a battery setting may take this many cycles (20 s each) to report a new value before it counts as changed
RECHARGE_SETTLE_S = 120   # review B3: a recharge started this recently counts as load (the 2-minute average of the room)


def _iso_time(v: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


def _num(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


LOG_KEEP = 200
DAYS_KEEP = 400
QUARTERS_KEEP = 120 * 96   # quarter-hour history for the export: 120 days
MODEL_VERSION = 2          # 2: the house model is filled without the wallboxes (rebuilt once from 0.14.1)
AI_CALLS_PER_DAY = 4
EXPLAIN_AT_HOUR = 21
CALL_TIMEOUT_S = 15



SECRET_MARKERS = ("password", "token", "secret", "api_key")


def is_secret(key: Any) -> bool:
    """A setting that must never be shown (status attribute, diagnostics): an evcc password and the like."""
    return any(m in str(key).lower() for m in SECRET_MARKERS)


SUN_LOW_DEG = 5.0   # 0.16.2: below this sun elevation a PV sensor without a value is normal (many inverters sleep at night)


def load_news(raw: Any) -> dict[str, Any]:
    """The news part of the store (0.16.2, as in Plugwhen), whatever was kept: {"at", "items", "gesehen"} with the right
    types, else left out."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {}
    if isinstance(raw.get("at"), str):
        out["at"] = raw["at"]
    if isinstance(raw.get("items"), list):
        out["items"] = raw["items"]
    if isinstance(raw.get("gesehen"), dict):
        out["gesehen"] = raw["gesehen"]
    return out


RESTORE_RETRY = timedelta(minutes=1)     # 0.16.2: a failed restore is tried again at most once a minute
RESTORE_TELL = timedelta(minutes=10)     # ... its failure in the log at most every 10 minutes
RESTORE_GIVE_UP = timedelta(hours=24)    # ... and for 24 hours, then a repair asks to put it back by hand
# 0.16.2, socket (review 2): *Switch on again only while* not known at the end of a lock (restart: the template is not loaded):
# the decision waits for it this long, then the socket stays off as with "not allowed" (A3). A socket is switched on later only
# within the maximum time of a lock (its field, default 30 min), not up to 24 hours later (A5): then the repair asks
RESTORE_ASK_MAX = timedelta(minutes=10)


def _parse_dt(raw: Any, default: datetime) -> datetime:
    """A stored time, or `default` if there is none or it cannot be compared with `default`."""
    try:
        t = datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        return default
    return t if (t.tzinfo is None) == (default.tzinfo is None) else default


def load_restore_due(raw: Any) -> dict[str, dict[str, dict[str, Any]]]:
    """The restores still owed (0.16.2) from the store: device -> entity -> {"value", "release", "since", ...}; anything
    unreadable is left out (then nothing is written for it, as in 0.16.1)."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for dev_id, ents in (raw.items() if isinstance(raw, dict) else ()):
        if not isinstance(ents, dict):
            continue
        good = {str(e): dict(v) for e, v in ents.items()
                if isinstance(v, dict) and v.get("value") not in (None, "") and v.get("release") not in (None, "")}
        if good:
            out[str(dev_id)] = good
    return out


class SlowCall(TimeoutError):
    """A command took longer than CALL_TIMEOUT_S; it goes on in the background (not cancelled)."""


class Waechter:
    """One guard per config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.cfg: dict[str, Any] = {**entry.data, **entry.options}
        self.raw_devices: dict[str, dict[str, Any]] = {
            sid: {**sub.data, D_ID: sid, D_KIND: sub.subentry_type, D_NAME: sub.data.get(D_NAME) or sub.title}
            for sid, sub in entry.subentries.items()
        }
        self._evcc_lp: dict[str, dict[str, Any] | None] = {}   # device id -> loadpoint as read from evcc (None = not reachable)
        self._evcc_orig: dict[str, dict[str, float]] = {}      # device id -> ceiling and virtual current when a reduction began
        self._evcc_clients: dict[tuple[str, str], EvccClient] = {}
        self._evcc_session: Any = None   # the guard's own client session for evcc (its login cookie stays here)
        self._evcc_down: set[tuple[str, str]] = set()
        # 0.16.2 (experimental): wallboxes driven by services (wallbox_dienst.py), what was sent to each and what is still to send
        self._svc: dict[str, wdn.ServiceLink] = {
            sid: wdn.link_for(d) for sid, d in self.raw_devices.items() if d[D_KIND] == wdn.KIND}
        self._svc_unsub = None
        self.guard = Guard(
            [DeviceConfig.from_dict(self._engine_dict(d)) for d in self.raw_devices.values() if d[D_KIND] != KIND_VEHICLE], STRATEGY_COMFORT,
            float(self.cfg.get(CONF_VOLTAGE, 230.0)), hass.config.language,
        )
        self.t = Messages(hass.config.language)  # texts of the log lines and messages
        self.mode = MODE_OBSERVE
        self.limit_kw = float(self.cfg.get(CONF_LIMIT, 10.0))
        self.margin_kw = float(self.cfg.get(CONF_MARGIN, 0.5))
        self.status = "observing"
        self.executing = False
        self.log: list[dict[str, Any]] = []
        self.counts: dict[str, dict[str, int]] = {}
        self.month_peak: dict[str, Any] = {}
        self.day_peaks: dict[str, dict[str, Any]] = {}  # "2026-10-24": {"kw": 7.9, "at": "18:15"}
        self.last_quarter_kw: float | None = None
        # peak per month: {"2026-10": {"kw": actual peak, "ug": estimated peak without the guard}}
        self.months: dict[str, dict[str, float]] = {}
        # switchable features (default on) and the tariff prices
        self.paid_peak = True            # an already reached month peak above the limit raises the limit for the month
        self.notify_intervention = True  # message at the first intervention (at most every 30 minutes)
        self.predictive = False          # use the load forecast: lower the wallbox early in a risk quarter hour (default off)
        self._reserve_plan = PlanCache() # the reserve per quarter hour for Plugwhen (status attribute, display only)
        self.prewarn = False             # message before an intervention: the quarter hour heads for the limit (default off)
        self.forecast_smooth = False     # display only: the forecast leans on the typical value in the first 2 minutes (default off)
        self.largest_load: dict[str, Any] | None = None   # display only (0.16.2): the device with the highest power, {name, kw}
        self.saved_budget = False        # 0.16.2 (Beta, default off): raising may use the budget saved earlier in the quarter hour
        self.weekly_enabled = True       # weekly report on Monday morning
        self.share_usage = bool(self.cfg.get("share_usage"))   # voluntary anonymous usage statistics, weekly (default off, rueckmeldung.py)
        self.feedback_text = ""          # the text field for a feedback
        # advisor (stage 1, berater.py): only what the user tries out on the dashboard; never part of the control, not restored
        self.advisor_limit_kw: float | None = None   # *Test a limit*: None = the set limit
        self.advisor_day: str | None = None          # *Choose a day*: None = the highest day
        self._advisor_cache: tuple[Any, dict[str, Any]] | None = None
        self.diag_calls = fb.Calls()     # bug report: how fast and how often commands arrived or failed (only in memory)
        self._diag_lines = fb.Lines()    # bug report: the last warnings of the guard (only in memory)
        self._usage: dict[str, Any] = {}  # {"kennung", "gesendet"}: the random id of this installation and the last report
        self._usage_busy = False
        self.hint_hidden = False         # 0.16.2: switch *Hide the switch-over hint* (default off, restored by the switch)
        self._wirkung_failed = False     # 0.16.2: a failing count is logged once, never every cycle
        self.weekly: dict[str, Any] = {}  # the last report
        self._prewarn_q: datetime | None = None
        self._session: list[str] = []     # what the guard did since the first intervention (for the summary message)
        self._miss_push: dict[str, datetime] = {}
        self.costs_enabled = True        # compute cost and savings
        self.price_low = 0.0             # EUR per kW and year up to the threshold
        self.price_high = 0.0            # EUR per kW and year above the threshold
        self.price_threshold = 10.0      # kW
        self._last_push: datetime | None = None
        self._battery_orig: dict[str, dict[str, str]] = {}  # settings before the release, per battery device
        self._ratchet: dict[str, dict[str, Any]] = {}  # minimum SOC following the charge back up: entity, target, last
        self._restore_due: dict[str, dict[str, dict[str, Any]]] = {}  # 0.16.2: restores that failed, done later (stored)
        self._restore_shown: set[tuple[str, str]] = set()             # repairs of given-up restores shown since the start
        # 0.16.2, battery with *Script at release*: device -> start of the release whose script was started (once per release;
        # only in memory: a restart gives every release back first)
        self._rel_script: dict[str, str | None] = {}
        # charge plan for the car
        self.plan_enabled = True         # compute the plan (needs a vehicle entry)
        self.plan_execute = False        # also carry it out (always off after a restart)
        self.plan: dict[str, Any] = {"status": "no_vehicle"}
        self._plan_at: datetime | None = None
        self._plan_paused = False        # the plan has paused the charging (and must resume it)
        self._plan_cmd_at: datetime | None = None
        self._plan_retry_at: datetime | None = None   # after a failed command: not before this time again
        self._solar_cache: tuple[datetime, dict[datetime, float] | None] | None = None
        # load forecast: learned typical grid import per weekday and quarter hour
        self.forecast_enabled = True
        self.model = LoadModel()         # house without the wallbox (all of it without a wallbox entry)
        self.wb_model = LoadModel()      # the wallbox alone
        self.forecast: dict[str, Any] = {}
        self.grid_age: float | None = None   # seconds since the grid reading was written
        self.grid_stale = False              # True: the reading is older than allowed and counts as missing
        self.grid_source: str | None = None  # "sensor" or "evcc": where the grid import of this cycle came from
        self.grid_evcc_kw: float | None = None  # what evcc reports (None = not asked or no grid meter there)
        self.sources_differ = False          # sensor and evcc differ clearly (shown, never averaged)
        self._grid_differ = GridDiffer()      # lag-tolerant and only a lasting difference (0.15.1, evcc with cloud values)
        self._on_backup = False
        self.src_reach = Reach()                # drop counts of the set-up sources (grid counter, outdoor temperature ...), no messages
        self.grid_drops: dict[str, int] = {}    # drops of the grid sensor today (the guard took evcc), for the device check
        self.wallbox_twice: str | None = None   # "wallbox name / evcc name" while both seem to be the same wallbox
        self._twice_since: datetime | None = None
        self._twice_noted = False
        # weather correction of the house forecast (needs a temperature; the switch is on by default)
        self.weather_enabled = True
        self.curve = WeatherCurve()
        self.curve_info: dict[str, Any] = {"days": 0}
        self.days: dict[str, list[float]] = {}   # "YYYY-MM-DD" -> [sum kW, quarters, sum temperature, quarters with temperature]
        self._wx_hourly: dict[datetime, float] = {}  # expected outdoor temperature (deg C) per local hour
        self._wx_daily: dict[str, float] = {}        # ... per local day, when the entity has no hourly forecast
        self._wx_at: datetime | None = None
        self._wx_fetching = False
        self._curve_at: datetime | None = None
        self._days_bootstrapped = False
        self._wbq: dict[str, Any] = {"q": None, "kwh": 0.0, "t": None}  # wallbox energy of the running quarter hour
        self._wb_last: tuple[datetime, float] | None = None              # (start, kW) of the last finished quarter
        self._wb_kw_now = 0.0
        # battery reserve before a forecast peak (switch, default off)
        self.battery_reserve = False
        self._reserve: dict[str, dict[str, Any]] = {}   # battery devices held now: entity, original value, until
        self._pw_seen: dict[str, dict[str, Any]] = {}   # per device: last power change and the gaps between changes
        self._reserve_seen: dict[str, str] = {}         # observe mode: window already logged per device
        # quarter-hour history for the export
        self.quarters: list[list[Any]] = []
        self._quarters_store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.quarters")
        # AI explainer (switch, default off and off after every restart)
        self.ai_explainer = False
        self.explanation: dict[str, Any] = {}
        self._ai_calls: dict[str, int] = {}
        self._forecast_at: datetime | None = None
        self._bootstrapped = False
        self._bootstrapping = False
        self._bootstrap_failed = False
        self._rebuild = False            # 0.14.1: fill the house model once again without the wallboxes
        # device check (0.15): says when a connected device is not right any more; nothing is switched by it
        self.check = gc.DeviceCheck(float(self.cfg.get(CONF_VOLTAGE, 230.0)))
        self._check_store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.geraete")
        self._check_busy = False
        self._check_asked = False        # the note under Repairs for those who shared before 0.15 is shown
        self._check_saved: datetime | None = None
        self._check_synced = False
        # the first check after a start comes 5 to 60 minutes later (spreads the requests of all installations)
        import random
        self._check_next: datetime = dt_util.now() + timedelta(minutes=random.uniform(5, 60))
        # car battery in the device check (autoakku.py): read from the sensors of Plugwhen, kept here, never sent
        self.cars = ak.CarBatteries()
        self._cars_store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.autoakku")
        self._car_ids: dict[str, dict[str, str]] = {}
        self._car_names: dict[str, str] = {}
        self._car_scanned: datetime | None = None
        # local log (0.15.1): forecast against result per quarter hour and the starts of devices; stays here, never sent
        self.protokoll = pr.Protokoll()
        self.anlauf = pr.Anlauf(float(self.cfg.get(CONF_VOLTAGE, 230.0)))
        self._proto_store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.protokoll")          # all days, about once a day
        self._proto_recent_store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.protokoll_neu")  # last days, every 15 min
        self._proto_dirty = False
        self._proto_saved: datetime | None = None
        self._proto_failed = False
        self._model_store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.model")
        # pause for some hours (0.16.1) and devices without a state (0.16.1): both kept in the store, so a restart goes on
        self.pause = Pause()
        self.reach = Reach()
        # coupled with the pause of Plugwhen (0.16.1, only when both are installed): read only, never a service at Plugwhen
        self.pause_coupled = True   # switch, default on; without Plugwhen it does nothing
        self._partner_id: str | None = None
        self._partner_scanned: datetime | None = None
        self._partner_unsub = None
        # Plugwhen's lowered charging current is not the guard's original (plugwhen_original.py, review 01.12.2026, fund 1)
        self._pw_plans: list[str] = []
        self._pw_plans_scanned: datetime | None = None
        # news tile (0.16.2, nachrichten.py as in Plugwhen): own switch, default on, independent of sharing; {"at", "items",
        # "gesehen"} kept in the store. `_news_gen` counts the switch changes: a fetch begun before one keeps nothing (N4)
        self.news_on = True
        self._news: dict[str, Any] = {}
        self._news_busy = False
        self._news_has: set[str] = set()
        self._news_gen = 0
        self.news_now: list[dict[str, str]] = []
        # 0.16.2: gaps of the entered grid sensor, counted with and without evcc (a gap from the start is none)
        self._grid_seen = False
        self._grid_gone = False
        self._check_failed = False   # 0.16.2: the last device check did not reach the service (not "being checked" any more)
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._unsub = None
        self._lock = asyncio.Lock()

    @property
    def signal(self) -> str:
        return f"{DOMAIN}_{self.entry.entry_id}"

    # ---------- life cycle ----------

    async def async_start(self) -> None:
        logging.getLogger(__package__).addHandler(self._diag_lines)
        data = await self._store.async_load() or {}
        self.log = mark_old_notes(data.get("log", []))   # 0.16.3: old notices stored without the mark (the counts stay)
        self.counts = data.get("counts", {})
        self.month_peak = data.get("month_peak", {})
        self.day_peaks = data.get("day_peaks", {})
        self.months = data.get("months", {})
        self.weekly = data.get("weekly", {})
        self._battery_orig = data.get("battery_orig", {})
        self._ratchet = data.get("ratchet", {}) if isinstance(data.get("ratchet"), dict) else {}  # continues after a restart
        self._restore_due = load_restore_due(data.get("restore_due"))   # 0.16.2: a failed restore goes on after a restart
        self._evcc_orig = data.get("evcc_orig", {})
        self._svc_load(data.get("wallbox_dienst"))   # 0.16.2: owed give-backs and an own pause survive a restart
        self._plan_paused = bool(data.get("plan_paused"))  # resumed by the first cycle (the plan switch is off)
        self.pause = Pause.from_dict(data.get("pause"))   # a restart in the middle of a pause goes on with the rest of it
        self.reach = Reach.from_dict(data.get("reach"), dt_util.now())   # review 2: the time HA was off does not count
        self.src_reach = Reach.from_dict(data.get("src_reach"), dt_util.now())
        gd = data.get("grid_drops")
        self.grid_drops = {str(k): int(v) for k, v in gd.items()} if isinstance(gd, dict) else {}   # drops of the grid sensor today
        self._news = load_news(data.get("nachrichten"))   # 0.16.2: the first showings per news survive a restart
        if self.month_peak.get("month") and self.month_peak["month"] not in self.months:
            kw = float(self.month_peak.get("kw") or 0.0)  # taken over from version 0.2
            self.months[self.month_peak["month"]] = {"kw": kw, "ug": kw}
        self.last_quarter_kw = data.get("last_quarter_kw")
        model_data = await self._model_store.async_load() or {}
        self.model = LoadModel.from_dict(model_data)
        self.wb_model = LoadModel.from_dict(model_data.get("wallbox") or {})
        self.days = {k: [float(x) for x in v] for k, v in (model_data.get("days") or {}).items() if isinstance(v, list) and len(v) == 4}
        self._days_bootstrapped = bool(model_data.get("days_bootstrapped"))
        self.quarters = (await self._quarters_store.async_load() or {}).get("rows", [])
        self.check = gc.DeviceCheck.from_dict(await self._check_store.async_load(), float(self.cfg.get(CONF_VOLTAGE, 230.0)))
        self.check.forget(set(self.raw_devices))
        self._check_synced = False   # the repairs of stored warnings only after the first cycle knows sharing and consent
        try:
            self.cars = ak.CarBatteries(await self._cars_store.async_load())
        except Exception:  # noqa: BLE001 - an unreadable store: the car battery learns again, the guard goes on
            _LOGGER.debug("Car battery store not readable, starting again", exc_info=True)
            self.cars = ak.CarBatteries()
        try:
            self.protokoll = pr.Protokoll.from_store(await self._proto_store.async_load(), await self._proto_recent_store.async_load())
        except Exception:  # noqa: BLE001 - an unreadable log must never stop the guard: it starts again empty
            _LOGGER.exception("Local log not readable, starting a new one")
            self.protokoll = pr.Protokoll()
        self.explanation = data.get("explanation", {})
        self._ai_calls = data.get("ai_calls", {})
        self._usage = data.get("usage", {}) if isinstance(data.get("usage"), dict) else {}
        if not self._usage.get("seit"):   # only for the rough class "running since"; stays here, never sent as a date
            created = getattr(self.entry, "created_at", None)
            self._usage["seit"] = (created if isinstance(created, datetime) else dt_util.now()).isoformat()
        self.ask_usage_once()
        self.check_observe_only()
        self._reserve = data.get("reserve", {})
        if self._reserve:
            await self._end_reserve_all(self.t("r_restart"))  # restarted while a battery was held: give it back first
        self._bootstrapped = bool(model_data.get("bootstrapped"))
        # 0.14.1: a house model from before took the charging of the car into the first fill; build it once again, wallboxes taken off
        if (self._bootstrapped and int(model_data.get("model_version") or 1) < MODEL_VERSION and self._has_wallbox()
                and self.cfg.get(CONF_GRID_ENERGY)):
            self._bootstrapped, self._rebuild = False, True
        if data.get("executing") and (data.get("interventions") or data.get("precaution")):
            # Home Assistant restarted while the guard had changed devices: give them back first (precautionary locks too)
            self.guard.load({"interventions": data.get("interventions") or {}, "precaution": data.get("precaution") or {}})
            await self._poll_evcc()
            await self._run(self.guard.release_all(dt_util.now(), self._readings(), self.t("r_restart")), True)
        self.guard.forget()
        self.guard.load_day(data.get("precaution_day"))   # precautionary lock (draft): the hours locked today go on counting
        self.guard.resume_quarter(data.get("quarter"))   # a reload or restart within a quarter hour continues it instead of guessing
        self._unsub = async_track_time_interval(self.hass, self._tick, UPDATE_INTERVAL)
        if self._svc:   # 0.16.2: waiting and owed commands, the failsafe repetition (only with a wallbox driven by services)
            self._svc_unsub = async_track_time_interval(self.hass, self._svc_tick, timedelta(seconds=wdn.TICK_S))
        # the entities were added before the store was loaded: show what is stored now (the pause and its attributes, read by
        # Plugwhen for the coupling), not only after the first cycle
        async_dispatcher_send(self.hass, self.signal)

    async def async_stop(self) -> None:
        logging.getLogger(__package__).removeHandler(self._diag_lines)
        if self._unsub:
            self._unsub()
            self._unsub = None
        if self._svc_unsub:   # without the timer every command of the give-back below goes out at once
            self._svc_unsub()
            self._svc_unsub = None
        self._partner_forget()   # the listener on the pause of Plugwhen
        async with self._lock:
            self.plan_execute = False
            await self._execute_plan(dt_util.now())  # resume a charging the plan had paused
            if self.executing and (self.guard.interventions or self.guard.precaution):   # precautionary locks too (draft)
                await self._run(self.guard.release_all(dt_util.now(), self._readings(), self.t("r_unload")), True)
            await self._svc_flush()   # review 5 (M1, W1): waiting give-backs and an own pause go out now or stay owed (saved)
            await self._end_reserve_all(self.t("r_unload"))
            for dev_id in list(self._ratchet):   # reload or removal: the old minimum back (a restart continues instead)
                await self._step_finish(dev_id, self.t("r_unload"))
            self.executing = False
            self.guard.forget()
        if self._evcc_session is not None and not self._evcc_session.closed:
            self._evcc_session.detach()   # created with auto_cleanup=False: released with detach() (close() only warns in Home Assistant)
        self._evcc_session = None
        self._evcc_clients.clear()
        await self._store.async_save(self._data())
        # the quarter hours and the learned model are saved with a delay; a reload (e.g. after a change in the settings) within that
        # delay lost the last quarter hours of the export, while the last quarter-hour value (saved above) was kept
        await self._quarters_store.async_save({"rows": self.quarters})
        await self._model_store.async_save(self._model_data())
        await self._check_store.async_save(self.check.to_dict())
        await self._cars_store.async_save(self.cars.to_dict())
        await self._proto_recent_store.async_save(self.protokoll.recent_data())
        if self.protokoll.archive_due():
            await self._proto_store.async_save(self.protokoll.archive_data())

    async def async_set_mode(self, mode: str) -> None:
        self.mode = mode
        self.check_observe_only()
        if self._unsub is not None:
            await self._tick()

    async def async_set_pause(self, option: str) -> None:
        """Pause for some hours (0.16.1): 'off' ends a running pause, any other option starts one (the mode itself stays)."""
        now = dt_util.now()
        if option == "off":
            if self.pause.cancel(now):
                await self._announce(self.t("pause_cancel"))
        else:
            self.pause.start(now, option)
            if self.pause.until is not None:
                await self._announce(self.t("pause_start", until=until_text(self.pause.until, now)))
        self._store.async_delay_save(self._data, 1)
        if self._unsub is not None:
            await self._tick()

    def _off_reason(self, now: datetime) -> str:
        """Why the guard stops acting (for the log): a running pause, else the mode."""
        return self.t("r_pause" if self.pause.active(now) else "r_mode")

    async def _announce(self, text: str) -> None:
        """A line in the log and, with *Message on intervention* on, the same text as a message."""
        # 0.16.2 (field 11.12.2026): the line is a note, never "switched" - the message is sent in addition, without a second log line
        self._log(Action("", "log", None, text, False), False)
        if self.notify_intervention:
            await self._exec(Action("", "notify", None, text, False))

    async def _pause_step(self, now: datetime) -> bool:
        """True while a pause runs; its end is announced once (pushed only on the side where it was entered, else only logged)."""
        if self.pause.expire(now):
            if self.pause.source == "partner":
                self._log(Action("", "log", None, self.t("pause_end"), False), False)
            else:
                await self._announce(self.t("pause_end"))
        return self.pause.active(now)

    def _pause_partner(self, now: datetime) -> str | None:
        """The pause select of Plugwhen (0.16.1): a select of a Plugwhen config entry whose unique_id ends with `_pause` (no fixed
        entity id), looked up again every 10 minutes; None without Plugwhen. A listener on its state follows it at once."""
        if self._partner_scanned is not None and now - self._partner_scanned < timedelta(minutes=10):
            return self._partner_id
        self._partner_scanned = now
        found = None
        try:
            from homeassistant.helpers import entity_registry as er

            entries = self.hass.config_entries.async_entries(ak.PLATFORM)
            if entries:
                reg = er.async_get(self.hass)
                found = find_partner((e.entity_id, e.domain, e.unique_id, bool(e.disabled_by))
                                     for c in entries for e in er.async_entries_for_config_entry(reg, c.entry_id))
        except Exception:  # noqa: BLE001 - only the coupling: the guard goes on without it
            _LOGGER.debug("Pause of Plugwhen not found", exc_info=True)
        if found != self._partner_id:
            self._partner_forget()
            if found:
                self._partner_unsub = async_track_state_change_event(self.hass, [found], self._partner_changed)
            self._partner_id = found
        return found

    def _partner_forget(self) -> None:
        """Remove the listener on the pause of Plugwhen (another one found, or the guard is unloaded)."""
        if self._partner_unsub:
            self._partner_unsub()
        self._partner_unsub, self._partner_id = None, None

    @callback
    def _partner_changed(self, _event: Any) -> None:
        """The pause select of Plugwhen changed: a cycle reads it (and follows a later input); a running cycle reads it anyway."""
        if self._unsub is not None and self.pause_coupled:
            self.hass.async_create_task(self.async_refresh())

    def pause_linked(self) -> bool:
        """Coupled with a Plugwhen that is there (dashboard: 'at the same time in Plugwhen')."""
        return bool(self.pause_coupled and self._partner_id)

    def _couple_step(self, now: datetime) -> None:
        """Follow a later input of the pause in Plugwhen (pause.follow): only read, never written; only a line in the log."""
        pid = self._pause_partner(now)
        if not pid or not self.pause_coupled:
            return
        st = self.hass.states.get(pid)
        if st is None:
            return
        a = st.attributes or {}
        res = follow(self.pause, (a.get("pause_until"), a.get("pause_set_at"), a.get("pause_source")))
        if res is None:
            return
        self.pause.take(*res)
        if res[0] is None:
            text = self.t("pause_follow_end")
        else:
            try:
                over = res[0] <= now   # a pause that ended long ago (first coupling): taken for set_at, but nothing to say
            except TypeError:
                over = False
            if over:
                self._store.async_delay_save(self._data, 1)
                return
            text = self.t("pause_follow", until=until_text(dt_util.as_local(res[0]) if res[0].tzinfo else res[0], now))
        self._log(Action("", "log", None, text, False), False)
        self._store.async_delay_save(self._data, 1)

    async def _reach_step(self, now: datetime, readings: dict[str, Reading]) -> None:
        """Devices without a state for longer than 30 minutes: announced once, and once more when they are back."""
        devices = {dev_id: (self.raw_devices[dev_id].get(D_NAME, dev_id), r.available)
                   for dev_id, r in readings.items() if dev_id in self.raw_devices}
        before = sum(d["n"] for d in self.reach.drops.values())
        steps = self.reach.step(now, devices)
        if sum(d["n"] for d in self.reach.drops.values()) != before:
            self._store.async_delay_save(self._data, 30)   # the drop counts survive a restart
        for kind, name, since in steps:
            text = self.t(kind, name=name, since=since)
            if self.pause.active(now):   # review fund 4: no message in a pause (log and status stay), what is left is seen after it
                self._log(Action("", "log", None, text, False), False)
            else:
                await self._announce(text)

    def observe_only_names(self) -> list[str]:
        """Devices (not cars) that are set to 'observe only': the guard never acts on them, also in the mode 'active'."""
        return [d.get(D_NAME, i) for i, d in self.raw_devices.items() if d.get(D_OBSERVE) and d[D_KIND] != KIND_VEHICLE]

    def check_observe_only(self) -> None:
        """Mode 'active' but a device still on 'observe only': say so under Settings > Repairs (fixable there). Two switches with
        nearly the same name, so 'active' looked like it did not work (feedback 12.11.2026)."""
        from homeassistant.helpers import issue_registry as ir

        names = self.observe_only_names() if self.mode == MODE_ACTIVE else []
        if names:
            ir.async_create_issue(self.hass, DOMAIN, "observe_only_active", is_fixable=True, is_persistent=False,
                                  severity=ir.IssueSeverity.WARNING, translation_key="observe_only_active",
                                  translation_placeholders={"devices": ", ".join(names)})
        else:
            ir.async_delete_issue(self.hass, DOMAIN, "observe_only_active")

    async def async_refresh(self) -> None:
        if self._unsub is not None:
            await self._tick()

    # ---------- reading states ----------

    def _state(self, eid: str | None):
        if not eid:
            return None
        st = self.hass.states.get(eid)
        return None if st is None or st.state in _BAD else st

    def _float(self, eid: str | None) -> float | None:
        st = self._state(eid)
        try:
            return float(st.state) if st else None
        except ValueError:
            return None

    def _target(self, eid: str | None) -> float | None:
        """Target state of charge from a sensor, a number or a list (select: '80' or '80%', e.g. Fordpass)."""
        st = self._state(eid)
        return percent_of(st.state) if st is not None else None

    def _wallbox_current(self, eid: str | None) -> tuple[float | None, tuple[int, ...] | None]:
        """Charging current of a wallbox and, for a list (select: '6 A', '8 A' ...), the amps it offers."""
        if not eid or eid.split(".")[0] not in ("select", "input_select"):
            return self._float(eid), None
        st = self._state(eid)
        if st is None:
            return None, None
        steps = tuple(sorted({a for a in map(amps_of, st.attributes.get("options") or []) if a is not None}))
        cur = amps_of(st.state)
        return (float(cur) if cur is not None else None), (steps or None)

    def _power_kw(self, eid: str | None, invert: bool = False) -> float | None:
        """Power in kW, the unit converted; `invert` turns the sign round (a sensor that counts import or consumption as negative)."""
        v = self._float(eid)
        if v is None:
            return None
        if invert:
            v = -v
        unit = (self.hass.states.get(eid).attributes.get("unit_of_measurement") or "W").strip()
        return v * {"W": 0.001, "kW": 1.0, "MW": 1000.0}.get(unit, 0.001)

    def _energy_kwh(self, eid: str | None) -> float | None:
        v = self._float(eid)
        if v is None:
            return None
        unit = (self.hass.states.get(eid).attributes.get("unit_of_measurement") or "kWh").strip()
        return v * {"Wh": 0.001, "kWh": 1.0, "MWh": 1000.0}.get(unit, 1.0)

    def _grid_reading(self, now: datetime) -> float | None:
        """The grid import in kW, or None if it is missing or too old. A value that was not written for longer than the
        allowed age (default 2 minutes) is not a measurement any more: the guard then acts as without data (it gives
        everything back after 90 seconds) instead of steering by a stale number."""
        eid = self.cfg.get(CONF_GRID_POWER)
        grid = self._power_kw(eid, bool(self.cfg.get(CONF_GRID_INVERT))) if eid else None
        st = self._state(eid) if eid else None
        self.grid_age, self.grid_stale = None, False
        if grid is not None and st is not None:
            stamp = max(st.last_updated, getattr(st, "last_reported", st.last_updated))
            self.grid_age = round(max(0.0, (now - stamp).total_seconds()), 1)
            max_age = float(self.cfg.get(CONF_MAX_AGE, DEFAULT_MAX_AGE_S))
            if max_age > 0 and self.grid_age > max_age:
                self.grid_stale = True
                grid = None
        # the sensor the user entered wins; evcc fills the gap (no sensor entered, or reserve while the sensor has nothing usable)
        kw, source = choose_grid(grid, self.grid_evcc_kw, bool(eid), bool(self.cfg.get(CONF_EVCC_BACKUP, True)))
        self.grid_source = source
        self._watch_sources(grid, source, now)
        return kw

    def _watch_wallbox_twice(self, now: datetime, readings: dict[str, Reading]) -> None:
        """A wallbox device and an evcc loadpoint that charge at the same time with nearly the same power for two minutes are
        probably the same wallbox entered twice (two controllers on one wallbox). Say it once per episode; nothing is changed."""
        pair: tuple[str, str, float] | None = None
        for wid, wd in self.raw_devices.items():
            if wd.get(D_KIND) not in (KIND_WALLBOX, wdn.KIND):   # review 5 (M3): the wallbox driven by services too
                continue
            pw = (readings.get(wid) or Reading()).power_w or 0.0
            for eid, ed in self.raw_devices.items():
                if ed.get(D_KIND) != KIND_EVCC:
                    continue
                pe = (readings.get(eid) or Reading()).power_w or 0.0
                if pw > 1000 and pe > 1000 and abs(pw - pe) <= 0.15 * max(pw, pe):
                    pair = (str(wd.get(D_NAME)), str(ed.get(D_NAME)), max(pw, pe) / 1000.0)
        if pair is None:
            self._twice_since, self._twice_noted, self.wallbox_twice = None, False, None
            return
        if self._twice_since is None:
            self._twice_since = now
        elif (now - self._twice_since).total_seconds() >= SOURCES_DIFFER_AFTER_S:
            self.wallbox_twice = f"{pair[0]} / {pair[1]}"
            if not self._twice_noted:
                self._twice_noted = True
                self._log(Action("", "log", None, self.t("wb_twice", a=pair[0], b=pair[1], kw=pair[2]), False), False)

    def _watch_sources(self, sensor_kw: float | None, source: str | None, now: datetime) -> None:
        """Say it once when the reserve takes over or gives back, and once per episode when sensor and evcc differ clearly.
        Every gap of the entered grid sensor counts for the device check (0.16.2: also without evcc, before only when evcc
        took over)."""
        if self.cfg.get(CONF_GRID_POWER):
            self._count_grid_gap(sensor_kw is not None, now)
        if source == "evcc" and self.cfg.get(CONF_GRID_POWER) and not self._on_backup:
            self._on_backup = True
            self._log(Action("", "log", None, self.t("grid_backup_on", b=self.grid_evcc_kw or 0.0), False), False)
        elif source == "sensor" and self._on_backup:
            self._on_backup = False
            self._log(Action("", "log", None, self.t("grid_backup_off"), False), False)
        note = self._grid_differ.update(now, sensor_kw, self.grid_evcc_kw)
        self.sources_differ = self._grid_differ.differ
        if note:
            self._log(Action("", "log", None, self.t("grid_differ", a=sensor_kw or 0.0, b=self.grid_evcc_kw or 0.0), False), False)

    def _count_grid_gap(self, ok: bool, now: datetime) -> None:
        """The grid sensor has a usable value (`ok`) or not (missing or too old). A gap counts once, when it begins, and only
        once the sensor had a value in this run (a sensor that is not there yet after a start is no drop). Only today is kept."""
        if ok:
            self._grid_seen, self._grid_gone = True, False
            return
        if self._grid_seen and not self._grid_gone:
            self._grid_gone = True
            day = now.strftime("%Y-%m-%d")
            self.grid_drops = {day: self.grid_drops.get(day, 0) + 1}
            self._store.async_delay_save(self._data, 30)

    def _is_on(self, eid: str | None, unknown: bool) -> bool:
        if not eid:
            return unknown
        st = self._state(eid)
        return unknown if st is None else st.state == "on"

    # ---------- device check (0.15) ----------

    def _check_samples(self, readings: dict[str, Reading]) -> dict[str, gc.Sample]:
        """What the device check sees of every device in this cycle (from the readings the guard has anyway)."""
        out: dict[str, gc.Sample] = {}
        v = self._vehicle()
        car_soc = self._float(v.get(D_SOC)) if v else None
        if sum(1 for d in self.raw_devices.values() if d.get(D_KIND) in WALLBOX_KINDS) != 1:
            car_soc = None   # with several wallboxes it is not known which one charges the entered car
        for dev_id, r in readings.items():
            d = self.raw_devices.get(dev_id, {})
            kind = d.get(D_KIND)
            bw = self._power_kw(d.get(D_BATTERY_POWER)) if kind == KIND_BATTERY else None
            max_a = d.get(D_MAX_CURRENT)
            # a setting device had no power sensor before the precautionary lock (draft): the check stays as it was without one
            # 0.16.2: a wallbox driven by services is a wallbox for the device check (the service knows only wallbox and evcc;
            # so no new value is sent and the wallbox check applies)
            out[dev_id] = gc.Sample(
                kind=KIND_WALLBOX if kind == wdn.KIND else str(kind), art=d.get(D_ART) or None, power_w=None if kind == KIND_SETTING else r.power_w,
                current_a=r.current_a, phases=r.phases,
                max_current=float(max_a) if isinstance(max_a, (int, float)) else None, is_on=r.is_on,
                soc=car_soc if kind in WALLBOX_KINDS else r.soc, battery_w=bw * 1000.0 if bw is not None else None,
                intervened=self.executing and dev_id in self.guard.interventions)
        return out

    def _check_info(self) -> dict[str, dict[str, Any]]:
        """Maker and model per device, from the device registry of its power entity (for the comparison with the same devices)."""
        from homeassistant.helpers import device_registry as dr, entity_registry as er

        ents, devs = er.async_get(self.hass), dr.async_get(self.hass)
        out: dict[str, dict[str, Any]] = {}
        for dev_id, d in self.raw_devices.items():
            for key in (D_POWER, D_SWITCH, D_CURRENT, D_SOC, D_VALUE):
                if key in PRECAUTION_ENTITIES and d.get(D_KIND) == KIND_SETTING:
                    continue   # only for the precautionary lock (draft): the check sends nothing new
                e = ents.async_get(d.get(key) or "")
                dev = devs.async_get(e.device_id) if e and e.device_id else None
                if dev and (dev.manufacturer or dev.model):
                    out[dev_id] = {"hersteller": dev.manufacturer, "modell": dev.model}
                    break
        return out

    def check_devices(self) -> list[dict[str, Any]]:
        """Per device: name, status, what was found (as sentences), what is still being learned, what was measured."""
        out = []
        measured = self.check.measured()
        now = dt_util.now()
        drops = self.reach.drops_today(now)   # by device id (review 4): a renamed device keeps its count, same names stay apart
        for dev_id, d in self.raw_devices.items():
            if d.get(D_KIND) == KIND_VEHICLE:
                continue
            r = self.check.result.get(dev_id, {}) if self.share_usage and self.check_consent() else {}
            found = [{"level": b["level"], "text": self._finding_text({"device_id": dev_id, **b})} for b in r.get("befunde", [])]
            o = {"name": d.get(D_NAME, dev_id), "kind": d.get(D_KIND), "art": d.get(D_ART) or None, "status": r.get("status", "none"), "found": found,
                 "learning": r.get("lernt"),
                 # before the first answer "being checked"; after a failed try (0.16.2) "not reachable", not "being checked" for ever
                 "values": r.get("werte") or ({"grund": "failed" if self._check_failed else "pending"}
                                              if not self.check.checked_at and self.share_usage else {}),
                 "measured": measured.get(dev_id, {})}
            # a drop-out shows as a finding of the device's own row, not as a second row; a car or a deleted device gets none
            row = gc.unstable_row(str(o["name"]), drops.get(dev_id, 0), self.t.lang)
            if row:
                o["found"] = found + row["found"]
                o["status"] = "warn"
            out.append(o)
        return out + self.source_rows(now)

    def _sources(self) -> dict[str, tuple[str, str | None]]:
        """What the guard needs to be set up, as {key: (name, entity id or None for evcc)}: only what is set."""
        de = self.t.lang.startswith("de")
        src: dict[str, tuple[str, str | None]] = {}
        if self.cfg.get(CONF_GRID_POWER):
            src["grid"] = ("Netzbezug-Sensor" if de else "Grid import sensor", self.cfg[CONF_GRID_POWER])
        if self.cfg.get(CONF_GRID_ENERGY):
            src["energy"] = ("Netzbezug-Zähler" if de else "Grid import counter", self.cfg[CONF_GRID_ENERGY])
        if self.cfg.get(CONF_OUTDOOR_TEMP):
            src["temp"] = ("Außentemperatur" if de else "Outdoor temperature", self.cfg[CONF_OUTDOOR_TEMP])
        if self.cfg.get(CONF_EVCC_URL) or any(d.get(D_EVCC_URL) for d in self.raw_devices.values()):
            src["evcc"] = ("evcc", None)
        pv = self._plugwhen_pv()
        if pv:
            src["pv"] = ("PV-Leistung (Plugwhen)" if de else "PV power (Plugwhen)", pv)
        return src

    def _plugwhen_pv(self) -> str | None:
        """The PV power sensor set up in Plugwhen (its option), None without Plugwhen or without that option: read only."""
        try:
            for e in self.hass.config_entries.async_entries(ak.PLATFORM):
                pv = {**e.data, **e.options}.get("pv_power_entity")
                if isinstance(pv, str) and pv.startswith("sensor."):
                    return pv
        except Exception:  # noqa: BLE001 - display only
            _LOGGER.debug("PV sensor of Plugwhen not readable", exc_info=True)
        return None

    def _src_ok(self, key: str, eid: str | None) -> bool:
        if key == "grid":
            return self.grid_source is not None and not self.grid_stale and self.grid_source != "evcc"
        if key == "evcc":
            return not self._evcc_down
        st = self._state(eid) if eid else None
        if st is None and key == "pv" and self._sun_down():
            return True   # 0.16.2: at night many inverters send no value at all; that is normal, no warning and no drop
        return st is not None and st.state not in _BAD

    def _sun_down(self) -> bool:
        """The sun is down or low (below SUN_LOW_DEG), from `sun.sun`; without it: False (as before)."""
        sun = self.hass.states.get("sun.sun")
        if sun is None:
            return False
        if sun.state == "below_horizon":
            return True
        try:
            return float(sun.attributes.get("elevation")) < SUN_LOW_DEG
        except (TypeError, ValueError):
            return False

    def source_rows(self, now: datetime) -> list[dict[str, Any]]:
        """A row per set-up source for the device check (all fine included): no value now or dropping out often is a warning.
        The grid sensor with evcc as its reserve says that the guard took the value of evcc meanwhile (0.16.2)."""
        src = self._sources()
        drops = self.src_reach.drops_today(now)
        evcc_reserve = bool(self.cfg.get(CONF_EVCC_URL)) and bool(self.cfg.get(CONF_EVCC_BACKUP, True))
        out = []
        for key, (name, eid) in src.items():
            n = self.grid_drops.get(now.strftime("%Y-%m-%d"), 0) if key == "grid" else drops.get(key, 0)
            ok = self._src_ok(key, eid)
            row = gc.source_row(name, ok, n, self.t.lang)
            sensor = gc.grid_sensor_row(n, self.t.lang) if key == "grid" and ok and evcc_reserve else None
            if sensor:
                row = {**row, "status": sensor["status"], "found": sensor["found"]}
            out.append(row)
        return out

    def _src_step(self, now: datetime) -> None:
        """Count the drops of the set-up sources (the grid sensor is counted where the guard switches to evcc)."""
        devices = {k: (name, self._src_ok(k, eid)) for k, (name, eid) in self._sources().items() if k != "grid"}
        before = sum(d["n"] for d in self.src_reach.drops.values())
        self.src_reach.step(now, devices)
        if sum(d["n"] for d in self.src_reach.drops.values()) != before:
            self._store.async_delay_save(self._data, 30)

    def check_state(self) -> str:
        """Sensor state: without *Share anonymous data* there is no check."""
        if not self.share_usage:
            return "sharing_off"
        return self.check.state() if self.check_consent() else "confirm"

    def _ask_check_consent(self) -> None:
        """Shared already before 0.15: one quiet note under Repairs (no message, no pop-up). Until it is confirmed the usage
        statistics go on as before, but no measured values are sent for the device check."""
        from homeassistant.helpers import issue_registry as ir

        want = self.share_usage and not self.check_consent()
        if want == self._check_asked:
            return
        self._check_asked = want
        if want:
            ir.async_create_issue(self.hass, DOMAIN, "share_usage_check", is_fixable=True, is_persistent=False,
                                  severity=ir.IssueSeverity.WARNING, translation_key="share_usage_check")
        else:
            ir.async_delete_issue(self.hass, DOMAIN, "share_usage_check")

    def _plugwhen_cars(self, now: datetime) -> dict[str, dict[str, str]]:
        """The cars of Plugwhen (entity registry, platform `plugwhen`), looked up again every 10 minutes; {} without Plugwhen."""
        if self._car_scanned is not None and now - self._car_scanned < timedelta(minutes=10):
            return self._car_ids
        self._car_scanned = now
        from homeassistant.helpers import device_registry as dr, entity_registry as er
        from .dashboard import is_installed

        if not is_installed(self.hass.config_entries.async_entries(ak.PLATFORM)):
            self._car_ids, self._car_names = {}, {}
            return self._car_ids
        ents = er.async_get(self.hass)
        found = ak.find_cars((e.entity_id, e.unique_id, e.platform) for e in list(ents.entities.values())
                             if not e.disabled_by)
        devs = dr.async_get(self.hass)
        names: dict[str, str] = {}
        for car_id, ids in found.items():
            e = ents.async_get(ids["need"])
            dev = devs.async_get(e.device_id) if e and e.device_id else None
            if dev and (dev.name_by_user or dev.name):
                names[car_id] = str(dev.name_by_user or dev.name)
        self._car_ids, self._car_names = found, names
        return found

    def _car_step(self, now: datetime) -> None:
        """Car battery (autoakku.py): the state of charge and the last charge of every Plugwhen car; only read, only local.
        The charge plan switches of the guard and its devices are not touched."""
        readings: dict[str, dict[str, Any]] = {}
        for car_id, ids in self._plugwhen_cars(now).items():
            need, sun = self.hass.states.get(ids["need"]), self.hass.states.get(ids["sun"])
            if need is None:
                continue
            readings[car_id] = {"name": self._car_names.get(car_id), "soc": need.attributes.get("soc"),
                                "rated_per_pct": need.attributes.get("energy_per_pct_rated_kwh"),
                                "last": sun.attributes.get("last") if sun is not None else None}
        if readings and self.cars.observe(now, readings):
            self._cars_store.async_delay_save(self.cars.to_dict, 30)

    def car_battery_rows(self) -> list[dict[str, Any]]:
        """What the device check shows of the car batteries (only cars Plugwhen has now); [] without Plugwhen."""
        return self.cars.rows(dt_util.now(), list(self._car_ids))

    async def _check_step(self, now: datetime, readings: dict[str, Reading]) -> None:
        self._ask_check_consent()   # also when measuring fails: the note does not depend on it
        try:
            self._car_step(now)
        except Exception:  # noqa: BLE001 - the car battery must never stop the guard or the device check
            _LOGGER.debug("Car battery: reading Plugwhen failed", exc_info=True)
        try:
            self.check.step(now, self._check_samples(readings), self._temp_at(now))
        except Exception:  # noqa: BLE001 - the device check must never stop the guard
            _LOGGER.exception("Device check: measuring failed")
            return
        if self._check_saved is None or now - self._check_saved > timedelta(minutes=10):
            self._check_saved = now
            self._check_store.async_delay_save(self.check.to_dict, 5)
        if not self.share_usage or not self.check_consent():
            if self.check.result:   # switched off: no check any more, findings and repairs go away
                self.check.clear()
                self._sync_check_issues()
                async_dispatcher_send(self.hass, self.signal)
            self._check_synced = True
            return
        if not self._check_synced:   # first cycle with sharing and consent: the repairs of the stored warnings
            self._check_synced = True
            self._sync_check_issues()
        last = None
        try:
            last = datetime.fromisoformat(self.check.checked_at) if self.check.checked_at else None
        except ValueError:
            pass
        due = last is None or now - last >= timedelta(hours=gc.CHECK_EVERY_H)
        if due and now >= self._check_next and not self._check_busy:
            self._check_busy = True
            self._check_next = now + timedelta(hours=gc.RETRY_H)
            self.entry.async_create_background_task(self.hass, self._check_send(now), f"{DOMAIN} device check")

    async def _check_send(self, now: datetime) -> None:
        try:
            v, _ = self._version()
            # device counter (K4): `neu` once per device, only with consent to the data catalogue
            body = self.check.request(now, self._check_info(), v, count=self.consent_catalog() >= 1)
            async with asyncio.timeout(15):
                async with async_get_clientsession(self.hass).post(
                        gc.SERVICE_URL, json=body, headers={"User-Agent": f"{DOMAIN}/{v}"}) as r:
                    if r.status != 200:
                        _LOGGER.warning("Device check: service answered %s, next try in %s h", r.status, gc.RETRY_H)
                        self._check_failed = True
                        async_dispatcher_send(self.hass, self.signal)
                        return
                    answer = await r.json(content_type=None)
            before = set(self.check.findings())
            self.check.apply(now, answer)
            self._check_failed = False
            await self._check_store.async_save(self.check.to_dict())
            await self._announce_findings(before)
            self._sync_check_issues()
            async_dispatcher_send(self.hass, self.signal)
        except Exception as err:  # noqa: BLE001 - not reachable: the last result stays, the next try in some hours
            _LOGGER.warning("Device check not done (%s), next try in %s h", err or type(err).__name__, gc.RETRY_H)
            self._check_failed = True
            async_dispatcher_send(self.hass, self.signal)
        finally:
            self._check_busy = False

    def _finding_text(self, f: dict[str, Any]) -> str:
        name = self.raw_devices.get(f["device_id"], {}).get(D_NAME, f["device_id"])
        return gc.text(self.hass.config.language, f["key"], str(name), f.get("werte") or {})

    async def _announce_findings(self, before: set[str]) -> None:
        """A new finding is written to the log; a new warning also goes out as a message (if messages are set up)."""
        for k, f in self.check.findings().items():
            if k in before:
                continue
            txt = ("⚠ " if f["level"] == "warn" else "") + self._finding_text(f)
            self._log(Action("", "log", None, txt, False), False)
            if f["level"] == "warn" and self.notify_intervention:
                await self._exec(Action("", "notify", None, txt))

    def _sync_check_issues(self) -> None:
        """One repair per warning (with "ignore"); repairs of findings that ended are removed."""
        from homeassistant.helpers import issue_registry as ir

        prefix = f"device_check_{self.entry.entry_id}_"
        want = {}
        for k, f in self.check.findings().items():
            if f["level"] == "warn":
                want[prefix + k.replace(":", "_")] = f
        for (domain, issue_id) in list(ir.async_get(self.hass).issues):
            if domain == DOMAIN and issue_id.startswith(prefix) and issue_id not in want:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        for issue_id, f in want.items():
            name = self.raw_devices.get(f["device_id"], {}).get(D_NAME, f["device_id"])
            ir.async_create_issue(self.hass, DOMAIN, issue_id, is_fixable=False, is_persistent=False, severity=ir.IssueSeverity.WARNING,
                                  translation_key="device_check", translation_placeholders={"name": str(name), "detail": self._finding_text(f)})

    def _power_gap(self, dev_id: str, entity: str | None, kw: float | None) -> float | None:
        """Typical seconds between two new values of the device's power sensor while it draws power.

        A sensor that comes through a cloud may report a new value only every few minutes; the check whether a
        device followed a command must wait at least that long, or it reports a miss that is only a late report."""
        st = self._state(entity) if entity else None
        if st is None or kw is None:
            return None
        seen = self._pw_seen.setdefault(dev_id, {"at": None, "kw": None, "gaps": []})
        changed = st.last_changed
        if seen["at"] is not None and changed > seen["at"]:
            if (seen["kw"] or 0.0) >= POWER_GAP_MIN_KW:
                seen["gaps"] = (seen["gaps"] + [(changed - seen["at"]).total_seconds()])[-POWER_GAP_KEEP:]
        if seen["at"] is None or changed > seen["at"]:
            seen["at"], seen["kw"] = changed, kw
        return power_gap(seen["gaps"])

    def _readings(self) -> dict[str, Reading]:
        out: dict[str, Reading] = {}
        for dev_id, d in self.raw_devices.items():
            if d[D_KIND] == KIND_VEHICLE:
                continue
            r = Reading(allowed=self._is_on(d.get(D_ALLOW), False) if d.get(D_ALLOW) else True)
            p = self._power_kw(d.get(D_POWER), bool(d.get(D_POWER_INVERT)))
            r.power_w = p * 1000.0 if p is not None else None
            kind = d[D_KIND]
            if kind != KIND_EVCC:
                r.power_gap_s = self._power_gap(dev_id, d.get(D_POWER), p)
            if kind == KIND_EVCC:
                lp = self._evcc_lp.get(dev_id)
                if p is None and lp:
                    r.power_w = lp["power_w"]
                r.current_a = virtual_current(lp)
                r.available = r.current_a is not None
                if lp:
                    r.phases = lp["phases_active"]
                    r.mode = lp.get("mode")   # wallbox pause (0.16.0, Beta): remembered when paused, "off" = paused
                    r.paused = r.mode == "off" if r.mode is not None else None
                    if d.get(D_EVCC_ONE_PHASE) and lp["phases_switchable"] and lp["phases_configured"] is not None:
                        r.phase_option = str(lp["phases_configured"])
            elif kind == wdn.KIND:   # 0.16.2 (experimental): the current the guard sent while the box cannot show it yet
                why = self._svc_problem(d)
                r.available = why is None
                ts = dt_util.now().timestamp()
                r.current_a = self._svc[dev_id].shown(self._svc_sensor(d), ts)
                # review 5 (M4): a car charging on one phase at a box set to three is seen from power and current
                # review 14.12. (M1): estimated only with the sensor *set current* (without it the current is an assumption)
                r.phases = self._svc[dev_id].phases_now(d, r.power_w, r.current_a, ts, float(self.cfg.get(CONF_VOLTAGE, 230.0)),
                                                        has_sensor=self._svc[dev_id].estimates(self._svc_sensor(d)))   # round 2 (B3)
            elif kind == KIND_WALLBOX:
                r.current_a, r.current_steps = self._wallbox_current(d.get(D_CURRENT))
                r.available = r.current_a is not None
                st = self._state(d.get(D_PHASE))
                r.phase_option = st.state if st else None
                ph = self._float(d.get(D_PHASES))
                r.phases = int(ph) if ph is not None else None
                r.paused = self._wb_paused(d)
            elif kind == KIND_SWITCH:
                st = self._state(d.get(D_SWITCH))
                r.available = st is not None
                r.is_on = st is not None and st.state == "on"
                r.restore_allowed = self._is_on(d.get(D_RESTORE), False) if d.get(D_RESTORE) else True
                if d.get(D_RUNNING):   # precautionary lock of a socket (0.16.2): "running" entity, if set
                    st = self._state(d.get(D_RUNNING))
                    r.running = None if st is None else st.state in ("on", "true", "running", "1")
            elif kind == KIND_SCRIPT:
                r.available = self.hass.states.get(d.get(D_ON_SCRIPT) or "") is not None
            elif kind == KIND_THROTTLE:
                r.value = self._float(d.get(D_VALUE))
                r.available = r.value is not None
                r.soc = self._float(d.get(D_COMFORT))
            elif kind in (KIND_BATTERY, KIND_SETTING):
                r.soc = self._float(d.get(D_SOC) or d.get(D_COMFORT))
                r.available, r.releasable = self._release_state(d, self._battery_pairs(d))
                if kind == KIND_SETTING and d.get(D_RUNNING):   # precautionary lock (draft): "running" entity, if set
                    st = self._state(d.get(D_RUNNING))
                    r.running = None if st is None else st.state in ("on", "true", "running", "1")
            out[dev_id] = r
        self._outer_hints(out)
        return out

    def _plugwhen_plans(self, now: datetime) -> list[str]:
        """The charge plan sensors of Plugwhen (unique_id ends with `_charge_plan`), looked up again every 10 minutes; [] without
        Plugwhen (plugwhen_original.py)."""
        scanned = getattr(self, "_pw_plans_scanned", None)
        if scanned is not None and now - scanned < timedelta(minutes=10):
            return self._pw_plans
        self._pw_plans_scanned, found = now, []
        try:
            from homeassistant.helpers import entity_registry as er

            entries = self.hass.config_entries.async_entries(ak.PLATFORM)
            if entries:
                reg = er.async_get(self.hass)
                found = po.find_plans((e.entity_id, e.domain, e.unique_id, bool(e.disabled_by))
                                      for c in entries for e in er.async_entries_for_config_entry(reg, c.entry_id))
        except Exception:  # noqa: BLE001 - only the hint: the guard goes on without it
            _LOGGER.debug("Charge plans of Plugwhen not found", exc_info=True)
        self._pw_plans = found
        return found

    def _outer_hints(self, out: dict[str, Reading]) -> None:
        """Plugwhen's lowered charging current on a wallbox or number the guard holds (review 01.12.2026, fund 1): its value, its
        real original and whether its window runs, from the attribute `current` of Plugwhen's charge plan sensors. Only read,
        only while the guard holds a device; without Plugwhen nothing (plugwhen_original.py)."""
        ivs = getattr(getattr(self, "guard", None), "interventions", None)
        if not ivs:
            return
        try:
            now = dt_util.now()
            plans = self._plugwhen_plans(now)
            if not plans:
                return
            attrs = [st.attributes for st in (self.hass.states.get(e) for e in plans) if st is not None]
            for dev_id in ivs:
                d, r = self.raw_devices.get(dev_id) or {}, out.get(dev_id)
                eid = d.get(D_CURRENT) if d.get(D_KIND) == KIND_WALLBOX else d.get(D_VALUE) if d.get(D_KIND) == KIND_THROTTLE else None
                h = po.hint(attrs, eid, now, with_until=True) if r is not None and eid else None
                if h is not None:
                    r.outer_set, r.outer_orig, r.outer_hold, r.outer_until = h
        except Exception:  # noqa: BLE001 - only the hint: the guard goes on without it
            _LOGGER.debug("Charging current of Plugwhen not read", exc_info=True)

    def _wb_paused(self, d: dict[str, Any]) -> bool | None:
        """Wallbox pause (0.16.0, Beta): whether its pause command shows (the setting holds the pause value); None for a button, without
        a command or without a state (then a pause someone ended meanwhile cannot be seen)."""
        ent = d.get(D_WB_PAUSE)
        if not ent or str(ent).split(".")[0] == "button":
            return None
        st = self._state(ent)
        return None if st is None else _same_value(st.state, str(d.get(D_WB_PAUSE_VALUE) or ""))

    # ---------- main cycle ----------

    async def _tick(self, _now: datetime | None = None) -> None:
        if self._lock.locked():
            return
        async with self._lock:
            now = dt_util.now()
            await self._poll_evcc()
            await self._svc_step(now)   # 0.16.2: a current someone else set is seen before the engine decides
            readings = self._readings()
            # display only (0.16.2): the largest running load for the forecast card; the control never reads it
            self.largest_load = largest_load(readings, {i: d.get(D_NAME, i) for i, d in self.raw_devices.items()})
            if self.mode != MODE_OFF:
                await self._reach_step(now, readings)
                self._src_step(now)
            else:
                self.reach.forget_open()   # review fund 3: a gap from before is not announced at once after switching on again
                self.src_reach.forget_open()   # review 4: a source gone while the mode was off is no drop after switching on
            locked = self._is_on(self.cfg.get(CONF_LOCK), False)
            self._couple_step(now)   # the pause of Plugwhen (0.16.1): follow a later input there (read only)
            paused = await self._pause_step(now)   # a pause works like the mode off, the mode itself stays
            execute = self.mode == MODE_ACTIVE and not locked and not paused
            if execute != self.executing:
                if self.executing:  # leaving active mode: give back what was really changed
                    await self._run(self.guard.release_all(now, readings, self.t("r_pause" if paused else "r_mode")), True)
                self.guard.forget()  # interventions seen in observe mode never happened
                self.executing = execute
            self._wb_accumulate(now, readings)
            self._watch_wallbox_twice(now, readings)
            await self._check_step(now, readings)
            needed = self._is_on(self.cfg.get(CONF_CONDITION), True)
            grid = self._grid_reading(now)
            self.guard.real_effect = execute
            self.guard.use_saved_budget = bool(self.saved_budget)   # 0.16.2 (Beta): off = the code path of 0.16.1
            reserve, info = 0.0, None
            if self.predictive and self.forecast_enabled and self.mode != MODE_OFF and not paused:
                reserve, info = reserve_kw(self._view_now(), now, self.effective_limit(now) - self.margin_kw,
                                           temp=self._temp_at(now), curve=self.curve if self.weather_enabled else None)
            acts = self.guard.step(
                now,
                max(0.0, grid) if grid is not None else None,
                self._energy_kwh(self.cfg.get(CONF_GRID_ENERGY)),
                readings,
                self.effective_limit(now),
                self.margin_kw,
                self.mode != MODE_OFF and needed and not paused,
                reserve,
                self.t("why_forecast", high=info["high"], typ=info["typical"]) if info else "",
            )
            await self._run(acts, execute)
            if execute:
                await self._push_intervention(acts, now)
            await self._prewarning(now, needed and not paused)
            await self._weekly_due(now)
            self._usage_step(now)
            await self._news_step(now)   # 0.16.2: only starts a fetch in the background, never stops the cycle
            if self.guard.finished_quarter_kw is not None and self.guard.finished_estimated:
                self.last_quarter_kw = None   # began with a guess (the guard started in its middle): no peak, nothing learned
            elif self.guard.finished_quarter_kw is not None:
                self._quarter_done(self.guard.finished_quarter_kw, self.guard.finished_unguarded_kw, now)
            self._protokoll_step(now, readings, grid is not None)
            self._maybe_bootstrap()
            self._update_forecast(now)
            await self._update_plan(now)
            await self._execute_plan(now)
            await self._battery_step(now, execute)
            await self._restore_step(now)   # 0.16.2: a failed restore of our own write, in every mode (only while owed)
            await self._battery_reserve_step(now, execute)
            await self._explain_due(now)
            self.status = self._status(locked, needed, paused)
            self._wirkung_step(now)   # 0.16.2: switch-over hint and effect counts (only counted, the control never reads them)
            self._store.async_delay_save(self._data, 10)
        async_dispatcher_send(self.hass, self.signal)

    def _protokoll_step(self, now: datetime, readings: dict[str, Reading], has_grid: bool) -> None:
        """Local log (0.15.1, protokoll.py): only written down here, it changes nothing in the control and is never sent.
        Saved bundled: the small store at most every 15 minutes, the big one when a day is done (and when the guard stops)."""
        try:
            p, g = self.protokoll, self.guard
            changed = p.close_stale(now)
            if g.finished_quarter_kw is not None and g.quarter is not None:
                changed = p.quarter_end(g.quarter - timedelta(minutes=15), g.finished_quarter_kw, g.finished_estimated) or changed
            q = g.values.get("quarter")
            if q is not None and has_grid and g.state != "no_data":
                typ = hoch = h_typ = h_hoch = None
                if p.needs_forecast(q):
                    f = self.forecast.get("now") or {}
                    if f.get("t") == q:   # the forecast is worked out every 5 minutes: wait until it is the one of this quarter hour
                        typ, hoch = f.get("typical"), f.get("high")
                    if self.forecast_enabled:
                        a = self._wx_args()
                        house = self.model.predict(q, a["temp_at"](q) if a else None, a.get("curve"))
                        if house is not None:
                            h_typ, h_hoch = house[0], house[1]
                p.quarter_tick(now, q, g.values.get("forecast_kw"), typ, hoch, h_typ, h_hoch,
                               eingriff=self.executing and bool(g.interventions), geschaetzt=g.quarter_estimated)
            for dev_id, r in readings.items():
                d = self.raw_devices.get(dev_id, {})
                kind = d.get(D_KIND)
                if kind == wdn.KIND:   # a wallbox controlled by services counts its charges like any wallbox
                    kind = "wallbox"
                if kind not in pr.RUN_KINDS:
                    continue
                st = self._state(d.get(D_POWER)) if d.get(D_POWER) else None
                run = self.anlauf.sample(dev_id, str(kind), now, r.power_w, r.current_a, r.phases,
                                         self.executing and dev_id in g.interventions, st.last_changed if st is not None else None,
                                         r.power_gap_s)
                if run is not None:
                    p.add_run(dev_id, run)
                    changed = True
            self._proto_dirty = self._proto_dirty or changed
            if self._proto_dirty and (self._proto_saved is None or now - self._proto_saved >= timedelta(minutes=15)):
                self._proto_saved, self._proto_dirty = now, False
                self._proto_recent_store.async_delay_save(p.recent_data, 1)
                if p.archive_due():
                    self._proto_store.async_delay_save(p.archive_data, 5)
        except Exception:  # noqa: BLE001 - the local log must never stop the guard (said once, not every cycle)
            if not self._proto_failed:
                self._proto_failed = True
                _LOGGER.exception("Local log: writing failed")

    def forecast_shown(self) -> float | None:
        """What the sensor *Quarter-hour forecast* shows. Without the display option the projection of the guard; with it, in
        the first two minutes of a quarter hour mixed with the typical value of this quarter hour (only when the load forecast
        is the one of this quarter hour). The control, the early warning and the forecast log keep the projection itself."""
        v = self.guard.values
        raw, q = v.get("forecast_kw"), v.get("quarter")
        if not self.forecast_smooth or raw is None or q is None:
            return raw
        f = self.forecast.get("now") or {}
        typical = f.get("typical") if f.get("t") == q else None
        return smoothed_forecast(raw, typical, (self.guard._now - q).total_seconds())

    def _status(self, locked: bool, needed: bool, paused: bool = False) -> str:
        if self.mode == MODE_OFF:
            return "off"
        if self.guard.state == "no_data":
            return "no_data"
        if paused:
            return "paused"
        if self.mode == MODE_ACTIVE and locked:
            return "locked"
        if not needed:
            return "idle"
        if self.mode == MODE_OBSERVE:
            return "would_intervene" if self.guard.interventions else "observing"
        return "intervening" if self.guard.interventions else "ready"

    def effective_limit(self, now: datetime) -> float:
        """The limit the guard works with. With "use paid peak" a month peak above the limit raises it for the rest
        of the month: quarter hours below the peak that was already reached cost nothing extra."""
        return _effective_limit(self.limit_kw, self.months.get(now.strftime("%Y-%m"), {}).get("kw"), self.paid_peak)

    def limit_info(self, now: datetime) -> dict[str, Any]:
        """For the status sensor (0.16.0): the set limit, the effective one and a sentence when they differ (user case: 4 kW set,
        month peak 9.7 kW, the guard did not step in at 7 kW and nothing said why)."""
        eff = self.effective_limit(now)
        return {"limit_kw": self.limit_kw, "effective_limit_kw": round(eff, 3),
                "limit_note": limit_note(self.hass.config.language, self.limit_kw, eff)}

    def reserve_plan_attrs(self, now: datetime) -> dict[str, Any]:
        """For Plugwhen (display only, the control does not use it): `predictive`, `paused`, `reserve_plan` (per quarter hour of the
        next 24 hours the reserve the cycle would apply, with the same `reserve_kw`, model, temperature and curve, and the target
        `effective limit - margin`) and `reserve_plan_computed_at`. Worked out once per quarter hour or when switch, pause, mode,
        limit or margin change. Without the load forecast the cycle applies no reserve: then every value is 0."""
        cache = getattr(self, "_reserve_plan", None)
        if cache is None:
            cache = self._reserve_plan = PlanCache()
        paused = self.pause.active(now)
        key = (self.limit_kw, self.margin_kw, round(self.effective_limit(now), 3), self.paid_peak, self.forecast_enabled,
               self.weather_enabled)

        def compute() -> list[dict[str, Any]]:
            view = self._view_now() if self.forecast_enabled else LoadModel()
            return reserve_plan(view, now, lambda t: self.effective_limit(t) - self.margin_kw, temp_at=self._temp_at,
                                curve=self.curve if self.weather_enabled else None)

        # review 2 (01.12.2026): with the lock on, the mode active acts on nothing - no reserve applies, the list is empty
        mode = "locked" if self._is_on(self.cfg.get(CONF_LOCK), False) else self.mode
        return reserve_plan_attributes(cache, now, self.predictive, paused, mode, key, compute)

    def notify_hint(self) -> str | None:
        """0.16.0: *Message on intervention* on but no notify service entered (user case: waited for messages that could not come).
        Only a quiet status attribute and a dashboard line: the switch is on by default, a Repairs entry would stay for everybody
        who does not use messages. Goes away by itself with a service or with the switch off."""
        return notify_hint(self.hass.config.language, self.notify_intervention, self.cfg.get(CONF_NOTIFY))

    def cost(self, peak_kw: float) -> float:
        return monthly_cost(peak_kw, self.price_low, self.price_high, self.price_threshold)

    @property
    def prices_set(self) -> bool:
        return self.price_low > 0 or self.price_high > 0

    def month_costs(self, month: str) -> dict[str, float | None]:
        """Cost with the guard, without it (estimate) and the difference for one month."""
        m = self.months.get(month)
        if not m or not self.costs_enabled or not self.prices_set:
            return {"peak": m.get("kw") if m else None, "peak_without": m.get("ug") if m else None,
                    "cost": None, "cost_without": None, "saving": None}
        ug = max(float(m.get("ug") or 0.0), float(m["kw"]))
        cost, without = self.cost(float(m["kw"])), self.cost(ug)
        return {"peak": float(m["kw"]), "peak_without": ug, "cost": round(cost, 2),
                "cost_without": round(without, 2), "saving": round(max(0.0, without - cost), 2)}

    def year_saving(self, year: str) -> float | None:
        if not self.costs_enabled or not self.prices_set:
            return None
        return round(sum(self.month_costs(m)["saving"] or 0.0 for m in self.months if m.startswith(year)), 2)

    async def _push_intervention(self, acts: list[Action], now: datetime) -> None:
        """Messages about what the guard did: one at the first intervention (all steps of that cycle, at most every
        30 minutes) and a summary of everything it did when it has given everything back."""
        if not self.notify_intervention:
            self._session = []
            return
        shown = ("set_current", "set_phase", "turn_off", "turn_on", "script_on", "script_off", "battery_release",
                 "battery_restore", "set_value", "wb_pause", "wb_resume", "pc_switch_off", "pc_switch_on")
        done = [a for a in acts if a.text and a.kind in shown]
        reductions = [a for a in done if a.intervention]
        if self._session or reductions:
            self._session += [f"{now:%H:%M:%S} {a.text}" for a in done]
        paused = any(a.kind == "wb_pause" for a in reductions)   # a wallbox pause (0.16.0, Beta) is always worth a message
        if reductions and (paused or self._last_push is None or (now - self._last_push) >= timedelta(minutes=30)):
            self._last_push = now
            await self._exec(Action("", "notify", None, self.t("push_iv", text="; ".join(a.text for a in reductions))))
        if self._session and not self.guard.interventions:
            lines = self._session[:15] + ([f"... (+{len(self._session) - 15})"] if len(self._session) > 15 else [])
            await self._exec(Action("", "notify", None, self.t("push_done") + "\n" + "\n".join(lines)))
            self._session = []

    async def _prewarning(self, now: datetime, needed: bool) -> None:
        """Optional message before an intervention: once per quarter hour when the forecast of the running quarter
        reaches 90 % of the limit and the guard has not intervened yet (an intervention sends its own message)."""
        v = self.guard.values
        if not self.prewarn or self.mode == MODE_OFF or not needed or self.guard.state == "no_data":
            return
        fc, limit = v.get("forecast_kw"), v.get("limit_kw")
        q = v.get("quarter")
        if fc is None or not limit or q is None or self._prewarn_q == q or self.guard.interventions:
            return
        if fc >= 0.9 * float(limit):
            self._prewarn_q = q
            await self._exec(Action("", "notify", None,
                                    self.t("prewarn", fc=fc, limit=float(limit), now=float(v.get("grid_kw") or 0.0))))

    def build_week(self, start, days: int = 7) -> dict[str, Any]:
        month = (start + timedelta(days=days - 1)).strftime("%Y-%m")
        mp = self.months.get(month, {}).get("kw")
        try:   # the most important advice as one line (only when there is one); the advisor must never break the report
            line = berater.wochen_zeile(self.advisor().get("advice"), self.hass.config.language)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Advisor line of the weekly report left out", exc_info=True)
            line = None
        return week_report(self.day_peaks, self.counts, self.limit_kw, start, days, float(mp) if mp else None,
                           self.month_costs(month) if mp else None, self.hass.config.language, advice_line=line)

    # ---------- advisor (Spitzen-Berater, stage 1) ----------

    def advisor(self) -> dict[str, Any]:
        """Everything the sensor *Advisor* shows (berater.py). Only reads what is stored anyway: it never changes a setting and
        never takes part in the control. Worked out again only when its inputs change (the sensors are written every 20 s)."""
        now = dt_util.now()
        lang = self.hass.config.language
        month = now.strftime("%Y-%m")
        last_day = max(self.day_peaks) if self.day_peaks else None
        key = (now.date(), lang, len(self.day_peaks), last_day, repr(self.day_peaks.get(last_day)) if last_day else None,
               len(self.log), self.log[0].get("t") if self.log else None, repr(self.counts.get(now.strftime("%Y-%m-%d"))),
               self.limit_kw, self.advisor_limit_kw, self.advisor_day, self.price_low, self.price_high, self.price_threshold,
               self.costs_enabled, self.predictive, self.share_usage, len(self.quarters), self.protokoll.days_count(),
               repr(self.months.get(month)), repr(self.month_peak))
        if self._advisor_cache is not None and self._advisor_cache[0] == key:
            return self._advisor_cache[1]
        devices = [{"name": d.get(D_NAME), "priority": d.get("priority", 5), "kind": d.get(D_KIND)}
                   for d in self.raw_devices.values() if d.get(D_KIND) != KIND_VEHICLE]
        mp = self.month_peak or {}
        res = berater.berater(
            self.day_peaks, self.log, self.counts, devices, now.date(), limit_kw=self.limit_kw, test_kw=self.advisor_limit_kw,
            day=self.advisor_day, lang=lang, shared=self.share_usage,
            month_peak_kw=mp.get("kw") if mp.get("month") == month else None, months=self.months,
            prices=(self.price_low, self.price_high, self.price_threshold) if self.costs_enabled and self.prices_set else None,
            quarters=self.quarters, protokoll_rows=self.protokoll.rows, predictive=self.predictive,
            voltage=float(self.cfg.get(CONF_VOLTAGE, 230.0)))
        self._advisor_cache = (key, res)
        return res

    def advisor_changed(self) -> None:
        """A trial value of the advisor was changed on the dashboard: the entities are written again (nothing else happens)."""
        async_dispatcher_send(self.hass, self.signal)

    async def send_week_report(self, current: bool = False, push: bool = True) -> dict[str, Any]:
        """The last full week (Mon-Sun), or with `current` the running week so far."""
        today = dt_util.now().date()
        monday = today - timedelta(days=today.weekday())
        rep = self.build_week(monday if current else monday - timedelta(days=7), today.weekday() + 1 if current else 7)
        self.weekly = {**rep, "sent": dt_util.now().isoformat(timespec="seconds"), "partial": current}
        self._store.async_delay_save(self._data, 5)
        if push:
            await self._exec(Action("", "notify", None, rep["text"]))
        async_dispatcher_send(self.hass, self.signal)
        return rep

    async def _weekly_due(self, now: datetime) -> None:
        """Monday from 07:00: report the week that ended yesterday, once."""
        if not self.weekly_enabled or now.weekday() != 0 or now.hour < 7:
            return
        last_week = (now - timedelta(days=7)).date()
        label = week_label(last_week)
        if self.weekly.get("week") == label and not self.weekly.get("partial"):
            return
        rep = self.build_week(now.date() - timedelta(days=7))
        if rep["days_with_data"] == 0:
            self.weekly = {**rep, "sent": None, "partial": False}  # nothing to report (fresh installation)
            return
        await self.send_week_report(False, True)

    def _quarter_done(self, kw: float, unguarded_kw: float | None, now: datetime) -> None:
        self.last_quarter_kw = kw
        start = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0) - timedelta(minutes=15)
        # 0.16.2 (review 4, fund 1): the effective limit as it was at the start of this quarter hour, before it raises the month
        # peak below (with *Use the peak already reached* the limit would otherwise always be at least kw)
        limit_before = self.effective_limit(start)
        month = start.strftime("%Y-%m")
        m = self.months.setdefault(month, {"kw": 0.0, "ug": 0.0})
        m["kw"] = max(float(m.get("kw") or 0.0), kw)
        m["ug"] = max(float(m.get("ug") or 0.0), kw, unguarded_kw or 0.0)
        for k in sorted(self.months)[:-15]:
            del self.months[k]
        total = unguarded_kw if unguarded_kw is not None else kw
        wb_kw = self._wb_last[1] if self._wb_last is not None and self._wb_last[0] == start else None
        if self.forecast_enabled:  # learn what the load would be without the guard
            temp = self._temp_now() if self.weather_enabled else None
            mx = max_kw_for(max(self.limit_kw, limit_before))   # review 14.12. (M2): limits up to 100 kW
            if self._has_wallbox() and wb_kw is not None:
                house = max(0.0, kw - wb_kw)          # measured import minus measured wallbox
                self.model.add(start, house, temp, mx)
                self.wb_model.add(start, max(0.0, total - house), max_kw=mx)  # the wallbox, including what the guard held back
                self._day_add(start, house, temp)
            else:
                self.model.add(start, total, temp, mx)
                self._day_add(start, total, temp)
            self._model_store.async_delay_save(self._model_data, 120)
        self.quarters.append([start.isoformat(timespec="minutes"), round(kw, 3),
                              round(total, 3), round(wb_kw, 3) if wb_kw is not None else None])
        del self.quarters[:-QUARTERS_KEEP]
        self._quarters_store.async_delay_save(lambda: {"rows": self.quarters}, 300)
        if self.month_peak.get("month") != month or kw > float(self.month_peak.get("kw") or 0.0):
            self.month_peak = {"month": month, "kw": kw, "at": start.isoformat()}
        day = start.strftime("%Y-%m-%d")
        if kw > float(self.day_peaks.get(day, {}).get("kw") or 0.0):
            self.day_peaks[day] = {"kw": kw, "at": start.strftime("%H:%M")}
        for k in sorted(self.day_peaks)[:-DAYS_KEEP]:
            del self.day_peaks[k]
        self._wirkung_quarter(start, kw, limit_before)   # 0.16.2: a finished quarter hour above the limit (count only)

    # ---------- load forecast ----------

    def _model_data(self) -> dict[str, Any]:
        return {**self.model.to_dict(), "wallbox": self.wb_model.to_dict(), "bootstrapped": self._bootstrapped,
                "model_version": 1 if self._rebuild else MODEL_VERSION,
                "days": {k: [round(x, 3) for x in v] for k, v in self.days.items()}, "days_bootstrapped": self._days_bootstrapped}

    # ---------- weather correction ----------

    @staticmethod
    def _to_celsius(value: float | None, unit: str | None) -> float | None:
        if value is None:
            return None
        u = (unit or "").replace("\u00b0", "").strip().upper()
        c = (value - 32.0) * 5.0 / 9.0 if u == "F" else value - 273.15 if u == "K" else value
        return round(c, 1) if -60.0 <= c <= 60.0 else None

    def _temp_of(self, eid: str | None) -> float | None:
        st = self._state(eid)
        if st is None:
            return None
        try:
            if eid and eid.startswith("weather."):
                return self._to_celsius(float(st.attributes.get("temperature")), st.attributes.get("temperature_unit"))
            return self._to_celsius(float(st.state), st.attributes.get("unit_of_measurement"))
        except (TypeError, ValueError):
            return None

    def _temp_now(self) -> float | None:
        """Outdoor temperature now: the sensor if there is one, else the weather entity."""
        t = self._temp_of(self.cfg.get(CONF_OUTDOOR_TEMP))
        return t if t is not None else self._temp_of(self.cfg.get(CONF_WEATHER))

    def _temp_at(self, when: datetime) -> float | None:
        """Expected outdoor temperature (deg C) in the quarter hour `when`, None if the forecast does not reach it."""
        if not self.weather_enabled:
            return None
        v = self._wx_hourly.get(when.replace(minute=0, second=0, microsecond=0))
        return v if v is not None else self._wx_daily.get(when.strftime("%Y-%m-%d"))

    def _wx_args(self) -> dict[str, Any]:
        """Keyword arguments for `LoadModel.horizon` / `reserve_kw`: empty = no correction (no switch, no curve)."""
        if not self.weather_enabled or not self.curve.active:
            return {}
        return {"temp_at": self._temp_at, "curve": self.curve}

    def _day_add(self, start: datetime, kw: float, temp: float | None) -> None:
        d = self.days.setdefault(start.strftime("%Y-%m-%d"), [0.0, 0, 0.0, 0])
        d[0] += kw
        d[1] += 1
        if temp is not None:
            d[2] += temp
            d[3] += 1
        for k in sorted(self.days)[:-150]:
            del self.days[k]

    def _refit_curve(self, now: datetime) -> None:
        if self._curve_at is not None and (now - self._curve_at) < timedelta(hours=1):
            return
        self._curve_at = now
        today = now.strftime("%Y-%m-%d")
        rows = []
        for k, v in self.days.items():
            if k != today and v[1] >= 80 and v[3] >= 80:  # whole days with load and temperature
                rows.append((datetime.strptime(k, "%Y-%m-%d").weekday(), v[0] / v[1], v[2] / v[3]))
        self.curve, self.curve_info = fit_curve(rows)

    def _maybe_fetch_weather(self, now: datetime) -> None:
        eid = self.cfg.get(CONF_WEATHER)
        if not eid or not self.weather_enabled or self._wx_fetching:
            return
        if self._wx_at is not None and (now - self._wx_at) < timedelta(minutes=30):
            return
        self._wx_fetching = True
        self.entry.async_create_background_task(self.hass, self._fetch_weather(eid), f"{DOMAIN} weather")

    async def _fetch_weather(self, eid: str) -> None:
        try:
            st = self.hass.states.get(eid)
            unit = st.attributes.get("temperature_unit") if st else None
            for kind in ("hourly", "daily"):
                try:
                    resp = await self.hass.services.async_call(
                        "weather", "get_forecasts", {"entity_id": eid, "type": kind}, blocking=True, return_response=True)
                except Exception:  # noqa: BLE001 - this weather entity may not offer this kind
                    continue
                rows = ((resp or {}).get(eid) or {}).get("forecast") or []
                hours: dict[datetime, float] = {}
                days: dict[str, float] = {}
                for row in rows:
                    when = dt_util.parse_datetime(str(row.get("datetime")))
                    temp = row.get("temperature")
                    if when is None or temp is None:
                        continue
                    when = dt_util.as_local(when)
                    if kind == "hourly":
                        t = self._to_celsius(float(temp), unit)
                        if t is not None:
                            hours[when.replace(minute=0, second=0, microsecond=0)] = t
                    else:
                        low = row.get("templow")
                        mean = (float(temp) + float(low)) / 2.0 if low is not None else float(temp)
                        t = self._to_celsius(mean, unit)
                        if t is not None:
                            days[when.strftime("%Y-%m-%d")] = t
                if hours or days:
                    self._wx_hourly, self._wx_daily = hours, days
                    break
        except Exception as err:  # noqa: BLE001 - the weather is optional, the guard must not depend on it
            _LOGGER.debug("Weather forecast not available: %s", err)
        finally:
            self._wx_at = dt_util.now()
            self._wx_fetching = False
            self._forecast_at = None

    def _update_forecast(self, now: datetime) -> None:
        if not self.forecast_enabled:
            self.forecast = {}
            return
        if self._forecast_at is not None and (now - self._forecast_at) < timedelta(minutes=5):
            return
        self._forecast_at = now
        target = float(self.guard.values.get("target_kw") or (self.limit_kw - self.margin_kw))
        car = self._car_may_charge()
        unplugged = not car and self._car_unplugged()
        view = self._view_all() if car or unplugged else self.model
        self._refit_curve(now)
        self._maybe_fetch_weather(now)
        series = view.horizon(now, 24, **self._wx_args())
        if unplugged:   # not plugged in: cannot charge in the next hour, but may well be plugged in later today (the learned pattern)
            series = splice(self.model.horizon(now, 24, **self._wx_args()), series, UNPLUGGED_HOUSE_ONLY_QUARTERS)
        plan = self._car_plan(now)
        if plan is not None:  # a charge plan that is executed says when the car really charges: it replaces the learned wallbox
            # pattern until departure. A plan nobody executes (learn mode) only adds to the usual view, it never lowers it.
            series = apply_car_plan(self.model.horizon(now, 24, **self._wx_args()), series, plan[0], plan[1], plan[2])
        running = self._running_charge(now)
        if running is not None:   # a charge that runs now is in the forecast until its probable end, whatever was learned
            series = add_running_charge(self.model.horizon(now, 24, **self._wx_args()), series, running[0], running[1])
        highs = [q["high"] for q in series if q["high"] is not None]
        self.forecast = {
            "target": target,
            "now": series[0],
            "peak": max(highs) if highs else None,
            "windows": risk_windows(series, target),
            "hours": hourly(series),
            # the house alone (no wallbox, no running charge, no car plan): for a charge planner such as Plugwhen, which must not
            # count the car it plans as load in its own way
            "hours_house": hourly(self.model.horizon(now, 24, **self._wx_args())),
            "profile": weekly_profile(self._view_all()),
            "vehicle_included": car or (unplugged and "after_1h"),
            "car_plan": {
                "configured": len(self._plan_entities()),
                "used": plan is not None,
                "windows": len(plan[0]) if plan else 0,
                "until": plan[1].isoformat() if plan else None,
                "executed": plan[2] if plan else None,
            },
            "running_charge": {"kw": round(running[0], 2), "until": running[1].isoformat()} if running else None,
            "weather": {
                "enabled": self.weather_enabled,
                "configured": bool(self.cfg.get(CONF_WEATHER) or self.cfg.get(CONF_OUTDOOR_TEMP)),
                "active": bool(self._wx_args()) and any(self._temp_at(q["t"]) is not None for q in series),
                "temperature_now": self._temp_now(),
                "heat_kw_per_k": self.curve.heat_kw_per_k,
                "cool_kw_per_k": self.curve.cool_kw_per_k,
                "days": self.curve_info.get("days", 0),
                "days_recorded": len(self.days),
                "days_from_history": self._days_bootstrapped,
                "r2": self.curve_info.get("r2", 0.0),
                "forecast_hours": len(self._wx_hourly) or len(self._wx_daily) * 24,
            },
            "samples": self.model.samples,
            "slots": self.model.slots_with_data,
        }

    def _running_charge(self, now: datetime) -> tuple[float, datetime] | None:
        """(power in kW, probable end) of a charge that runs right now, or None. The end comes from the vehicle entry (state of
        charge up to the car's own limit, capacity); without one a usual duration is assumed."""
        p = self._wb_kw_now
        if p < 1.0:
            return None
        v = self._vehicle() or {}
        limit = self._target(v.get(D_TARGET_ENTITY))
        hours = running_charge_hours(p, self._float(v.get(D_SOC)), limit, v.get(D_CAPACITY), v.get(D_EFFICIENCY))
        return (p, now + timedelta(hours=hours)) if hours > 0 else None

    async def correct_quarter(self, start: str, kw: float | None = None) -> dict[str, Any]:
        """A quarter hour recorded wrong gets the value from the meter - or, without a value, is taken out of the record; the
        day's and the month's peak are worked out again and written to the log (service correct_quarter)."""
        if kw is None:
            result = _remove_quarter(self.quarters, self.day_peaks, self.months, self.month_peak, start)
        else:
            result = _correct_quarter(self.quarters, self.day_peaks, self.months, self.month_peak, start, kw)
        if self.last_quarter_kw is not None and abs(float(self.last_quarter_kw) - result["old_kw"]) < 1e-3:
            self.last_quarter_kw = result["new_kw"]
        when = result["start"][:16].replace("T", " ")
        text = (self.t("removed", start=when, old=result["old_kw"]) if kw is None
                else self.t("corrected", start=when, old=result["old_kw"], new=result["new_kw"]))
        self._log(Action("", "log", None, text, False), False)
        await self._store.async_save(self._data())
        await self._quarters_store.async_save({"rows": self.quarters})
        async_dispatcher_send(self.hass, self.signal)
        return result

    # ---------- voluntary usage statistics and feedback (rueckmeldung.py) ----------

    def setup_overview(self) -> dict[str, Any]:
        """What is set up, without names, entity ids or values: kinds of devices and the integrations their entities come from."""
        from homeassistant.helpers import entity_registry as er

        reg = er.async_get(self.hass)
        kinds: dict[str, int] = {}
        ids: list[str] = [x for x in (self.cfg.get(CONF_GRID_POWER), self.cfg.get(CONF_GRID_ENERGY)) if x]
        for d in self.raw_devices.values():
            kinds[d[D_KIND]] = kinds.get(d[D_KIND], 0) + 1
            ids += [v for k, v in d.items() if str(k).endswith("_entity") and isinstance(v, str)
                    and not (k in PRECAUTION_ENTITIES and (d[D_KIND] == KIND_SETTING or k == D_RUNNING))]   # draft: nothing new is sent

        def platform(eid: str) -> str | None:
            ent = reg.async_get(eid)
            return ent.platform if ent else None

        return {
            "geraete": kinds,
            "herkunft": rm.herkunft(ids, platform),
            "nur_beobachten": sum(1 for d in self.raw_devices.values() if d.get("observe_only")),
            "netzbezug": "beide" if self.cfg.get(CONF_GRID_POWER) and self.cfg.get(CONF_EVCC_URL)
                         else "evcc" if self.cfg.get(CONF_EVCC_URL) else "sensor",
            "vorzeichen_umgekehrt": bool(self.cfg.get(CONF_GRID_INVERT)),
            "betriebsart": self.mode,
            "planer": bool(self.cfg.get(CONF_PLANNER) or self.cfg.get(CONF_CHARGE_PLAN)),
            "prognose": bool(self.forecast_enabled), "wetter": bool(self.weather_enabled), "vorausschauend": bool(self.predictive),
        }

    def _version(self) -> tuple[str, str]:
        from homeassistant.const import __version__ as ha_version
        from homeassistant.loader import async_get_loaded_integration

        try:
            v = str(async_get_loaded_integration(self.hass, DOMAIN).version or "?")
        except Exception:  # noqa: BLE001
            v = "?"
        return v, ha_version

    def ask_usage_once(self) -> None:
        """An installation from before the question (set up without the last step of the assistant): ask once, in Settings >
        Repairs. Not again after an answer or after "ignore"."""
        from homeassistant.helpers import issue_registry as ir

        if "share_usage" in self.entry.options:
            self._usage["gefragt"] = True   # answered in the set-up; a later change of the settings must not ask again
            if self.entry.options.get("share_check") and self.entry.options.get("katalog") and not self._usage.get("katalog"):
                # the Yes of the set-up, kept here too: the settings dialog (gear icon) does not keep these options
                self._usage["check_ok"] = True
                self._usage["katalog"] = rm.katalog(self.entry.options)
                self._store.async_delay_save(self._data, 1)
            return
        if self._usage.get("gefragt") or self.share_usage:
            return
        ir.async_create_issue(self.hass, DOMAIN, "share_usage_question", is_fixable=True, is_persistent=False,
                              severity=ir.IssueSeverity.WARNING, translation_key="share_usage_question")

    def check_consent(self) -> bool:
        """Was the consent given with the text of 0.15 (the device check sends measured values)? Set up or asked from 0.15 on,
        the switch turned on from 0.15 on, or the note under Repairs confirmed."""
        return bool(self._usage.get("check_ok") or self.entry.options.get("share_check"))

    def consent_catalog(self) -> int:
        """Version of the data catalogue agreed to (rueckmeldung.KATALOG); 0 = agreed before the catalogue, or not at all."""
        return rm.katalog(self._usage) or (rm.katalog(self.entry.options) if self.entry.options.get("share_check") else 0)

    def confirm_check(self, share: bool) -> None:
        """Answer to the note under Repairs: keep sharing (with the device check) or switch sharing off."""
        if share:
            rm.zustimmung_merken(self._usage)   # check_ok and the version of the catalogue; nothing more is sent
            self._store.async_delay_save(self._data, 1)
            async_dispatcher_send(self.hass, self.signal)
        else:
            self.answer_usage(False)

    def answer_usage(self, share: bool) -> None:
        self.share_usage = bool(share)
        self._usage["gefragt"] = True
        if share:
            rm.zustimmung_merken(self._usage)   # the question of 0.15 describes the device check and links the catalogue
        self._store.async_delay_save(self._data, 1)
        from homeassistant.helpers.dispatcher import async_dispatcher_send

        async_dispatcher_send(self.hass, self.signal)

    def usage_classes(self, now: datetime) -> dict[str, Any] | None:
        """Rough classes of the household (only with the text of 0.15): peak of the last complete month with and without the
        guard, and interventions of the last 30 days. Never the values themselves."""
        def kw_class(kw: float | None) -> str | None:
            if kw is None or kw <= 0:
                return None
            for limit, name in ((5, "<5"), (8, "5-8"), (11, "8-11"), (15, "11-15")):
                if kw < limit:
                    return name
            return ">15"

        last = (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        m = self.months.get(last) or {}
        since = (now - timedelta(days=30)).strftime("%Y-%m-%d")
        n = sum(int(c.get("real", 0)) for d, c in self.counts.items() if d >= since and isinstance(c, dict))
        out: dict[str, Any] = {}
        if kw_class(m.get("kw")):
            out["spitze_kw"] = kw_class(m.get("kw"))
            out["spitze_ohne_kw"] = kw_class(max(float(m.get("ug") or 0.0), float(m.get("kw") or 0.0)))
        if self.executing or n:
            out["eingriffe_30_tage"] = "0" if n == 0 else "1-5" if n <= 5 else "6-20" if n <= 20 else ">20"
        return {"klassen": out} if out else None

    def _usage_step(self, now: datetime) -> None:
        """Weekly while the switch is on; 'delete' for every id after it was switched off, and once for the fixed id of older
        versions. Runs in the background, never blocks."""
        if self._usage_busy:
            return
        old = rm.zu_loeschen(self._usage, self.share_usage)
        if old:
            if not rm.loeschen_faellig(self._usage, now):
                return   # the last try failed a short while ago: no request on every cycle
            daten = rm.loeschen(DOMAIN, old)
        elif self.share_usage and rm.faellig(self._usage.get("gesendet"), now):
            v, ha = self._version()
            einrichtung = self.setup_overview()
            if self.check_consent():   # 0.16.2: rough classes of the effect counts, with the same consent as `zusatz`
                einrichtung["nutzung"] = wi.nutzung(self._usage, now, self.hint_hidden)
                # 0.16.2 "Which wallbox?": only the fixed classes keba/andere (counts), never a service name
                wb = wdn.klassen(self.raw_devices.values())
                if wb:
                    einrichtung["wallbox_dienst"] = wb
            daten = rm.statistik(DOMAIN, v, ha, rm.kennung_fuer(self._usage, now), self.hass.config.country,
                                 self.hass.config.language, einrichtung, rm.laeuft_seit(self._usage.get("seit"), now),
                                 self.usage_classes(now) if self.check_consent() else None)
            _LOGGER.debug("Viertelstunden-Waechter: usage statistics to send: %s", daten)
        else:
            return
        self._usage_busy = True
        self.entry.async_create_background_task(self.hass, self._usage_send(daten, now), f"{DOMAIN} usage")

    # ---------- switch-over hint and effect counts (0.16.2, wirkung.py): counted only, the control never reads them ----------

    def device_count(self, controllable: bool = True) -> int:
        """Devices set up (a car of the charge plan is none); `controllable`: only those not on *Observe only* (review 4, fund 2)."""
        return sum(1 for d in self.raw_devices.values()
                   if d.get(D_KIND) != KIND_VEHICLE and not (controllable and d.get("observe_only")))

    def _acts_really(self) -> bool:
        """A device the guard holds that is not on *Observe only* (the same rule in Observe and Active)."""
        return any(not (self.raw_devices.get(i) or {}).get("observe_only") for i in self.guard.interventions)

    def switch_hint(self, now: datetime) -> dict[str, Any] | None:
        """What the card *Switch-over hint* shows, only in the mode *Observe* (the guard never switches to *Active* itself). Case 2
        also says when all devices are on *Observe only*, and (review 4, fund 5) when a car planner such as Plugwhen is chosen."""
        k = wi.karte(self._usage, now, self.mode == MODE_OBSERVE, self.device_count(), self.device_count(False))
        if k is not None and k.get("fall") == "kein_geraet" and (self.cfg.get(CONF_PLANNER) or self.cfg.get(CONF_CHARGE_PLAN)):
            k["planer"] = True
        return k

    def _wirkung_step(self, now: datetime) -> None:
        """Once per cycle, after the status: in *Observe* the quarter hours the guard would have intervened in (status
        `would_intervene`) and the largest overshoot of the forecast; in *Active* (really executing) the quarter hours with a real
        intervention (a device with *Observe only* is none). Stays local; only its classes go out with *Share anonymous data*."""
        try:
            u = self._usage
            if self.mode == MODE_OBSERVE:
                would = self.status == "would_intervene" and self._acts_really()   # review 4, fund 2
                over = None
                if would:
                    fc = self.guard.values.get("forecast_kw")
                    over = float(fc) - self.effective_limit(now) if fc is not None else None
                wi.beobachten(u, now, would, over)
            elif self.mode == MODE_ACTIVE and self.executing:
                wi.aktiv_merken(u)
                real = self.status == "intervening" and self._acts_really()
                wi.eingriff(u, now, real)
            wi.hinweis_merken(u, self.switch_hint(now), self.hint_hidden)
        except Exception:  # noqa: BLE001 - only counted: never stops the guard
            if not getattr(self, "_wirkung_failed", False):
                self._wirkung_failed = True
                _LOGGER.exception("Switch-over hint: counting failed")

    def _wirkung_quarter(self, start: datetime, kw: float, limit_kw: float) -> None:
        """A finished quarter hour above the effective limit as it was at its start (in *Observe* and *Active*, not while off)."""
        try:
            if self.mode != MODE_OFF:
                wi.ueber_grenze(self._usage, start, kw, limit_kw)
        except Exception:  # noqa: BLE001 - only counted: never stops the guard
            if not getattr(self, "_wirkung_failed", False):
                self._wirkung_failed = True
                _LOGGER.exception("Switch-over hint: counting failed")

    async def _usage_send(self, daten: dict[str, Any], now: datetime) -> None:
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        try:
            ok = await rm.senden(async_get_clientsession(self.hass), rm.ZIEL_STATISTIK, daten)
            if daten.get("loeschen"):
                if ok:
                    rm.geloescht(self._usage, daten["kennung"])
            else:
                # sent or not: the next try comes in a week, never every cycle (an unreachable server must not cause traffic)
                self._usage["gesendet"] = now.isoformat()
            self._store.async_delay_save(self._data, 5)
        finally:
            self._usage_busy = False

    # ---------- news tile (0.16.2, nachrichten.py as in Plugwhen 0.11.0): a plain GET, chosen here, never disturbs ----------

    async def _news_needs(self) -> set[str]:
        """What is set up, for the `needs` of an entry (worked out here, never sent): wallbox, evcc, battery, pv."""
        has: set[str] = set()
        kinds = {d.get(D_KIND) for d in self.raw_devices.values()}
        if kinds & set(WALLBOX_KINDS):
            has.add("wallbox")
        if self.cfg.get(CONF_EVCC_URL) or KIND_EVCC in kinds or any(d.get(D_EVCC_URL) for d in self.raw_devices.values()):
            has.add("evcc")
        if KIND_BATTERY in kinds:
            has.add("battery")
        if self._plugwhen_pv():
            has.add("pv")
        try:   # the Energy dashboard: solar panels and a home battery
            from homeassistant.components.energy.data import async_get_manager

            manager = await async_get_manager(self.hass)
            sources = {s.get("type") for s in (manager.data or {}).get("energy_sources", [])}
            has |= {"pv"} if "solar" in sources else set()
            has |= {"battery"} if "battery" in sources else set()
        except Exception:  # noqa: BLE001 - without the Energy dashboard: only what the guard knows itself
            pass
        return has

    def _news_show(self, now: datetime) -> None:
        """Choose what to show today and keep the first showing per id (nachrichten.merken)."""
        today = dt_util.as_local(now).date()
        items, seen = self._news.get("items") or [], self._news.get("gesehen") or {}
        self.news_now = nachrichten.auswaehlen(items, today, "waechter", self._version()[0], self._news_has,
                                               self.hass.config.language, seen)
        new = nachrichten.merken(seen, self.news_now, items, today)
        if new != seen:
            self._news["gesehen"] = new
            self._store.async_delay_save(self._data, 5)

    async def _news_step(self, now: datetime) -> None:
        """Every cycle while the switch is on: choose again (the day may have changed) and, at most every 12 hours, start a
        fetch in the background. Nothing here may stop the cycle."""
        if not self.news_on or self._news_disabled():
            return
        try:
            self._news_has = await self._news_needs()
            self._news_show(now)
        except Exception as err:  # noqa: BLE001 - news never disturb the guard
            _LOGGER.debug("Viertelstunden-Waechter: news: %s", err)
            self.news_now = []
        if not self._news_busy and nachrichten.faellig(self._news.get("at"), now):
            self._news_busy = True
            self.entry.async_create_background_task(self.hass, self._news_run(now, self._news_gen), f"{DOMAIN} news")

    def _news_disabled(self) -> bool:
        """The entity *News* disabled in the entity list (review B-N4, 06.12.2026): its state is never restored, so news_on
        stays at the default on; a disabled switch must not fetch either."""
        try:
            from homeassistant.helpers import entity_registry as er

            reg = er.async_get(self.hass)
            eid = reg.async_get_entity_id("switch", DOMAIN, f"{self.entry.entry_id}_news")
            ent = reg.async_get(eid) if eid else None
            return bool(ent is not None and ent.disabled_by)
        except Exception:  # noqa: BLE001 - no registry (tests): as before
            return False

    async def _news_run(self, now: datetime, gen: int) -> None:
        """The fetch. Switched off (or off and on again) meanwhile: keeps nothing and sets no time, so a fetch after switching
        on again comes with the next cycle (review B of Plugwhen 0.11.0, N4)."""
        current = False
        try:
            items = await nachrichten.abrufen(async_get_clientsession(self.hass), agent="waechter")   # [] on any failure
            current = self.news_on and gen == self._news_gen
            if current:
                self._news["items"] = items
                self._news_show(now)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Viertelstunden-Waechter: news: %s", err)
            current = self.news_on and gen == self._news_gen
        finally:
            if current:
                self._news["at"] = now.isoformat()   # fetched or not: the next try in 12 hours
                self._store.async_delay_save(self._data, 5)
            self._news_busy = False
        async_dispatcher_send(self.hass, self.signal)

    def set_news(self, on: bool) -> None:
        """The switch *News*: off = the news gone at once and nothing fetched; the first showings stay (no comeback); on
        again = fetched with the next cycle."""
        on = bool(on)
        if on != self.news_on:
            self._news_gen += 1   # a fetch still running from before keeps nothing
        self.news_on = on
        if not on:
            self.news_now = []
            self._news = {"gesehen": self._news.get("gesehen") or {}}
            self._store.async_delay_save(self._data, 5)
        async_dispatcher_send(self.hass, self.signal)

    def news_attributes(self) -> dict[str, Any]:
        """At the switch: the news chosen for this house and the text of the dashboard card (plain text, nachrichten.sicher)."""
        news = self.news_now if self.news_on else []
        return {"news": news, "news_card": nachrichten.karte(news)}

    async def send_feedback(self, text: str, kontakt: str | None, mit_einrichtung: bool, bericht: dict[str, Any] | None = None) -> bool:
        """A feedback the user writes and sends himself (service send_feedback, or the text field and its button). With a bug
        report (button 'Send bug report') the text may be empty."""
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        if not str(text or "").strip():
            if bericht is None:
                return False
            text = "(Fehlerbericht)"
        v, ha = self._version()
        daten = rm.rueckmeldung(DOMAIN, v, ha, text, kontakt, self.setup_overview() if mit_einrichtung else None, bericht)
        return await rm.senden(async_get_clientsession(self.hass), rm.ZIEL_RUECKMELDUNG, daten)

    def build_report(self, now: datetime) -> dict[str, Any]:
        """Bug report (button 'Send bug report'): what is needed to find an error, anonymised in fehlerbericht.py."""
        from homeassistant.helpers import device_registry as dr, entity_registry as er

        reg, dreg = er.async_get(self.hass), dr.async_get(self.hass)
        names: list[str] = [self.hass.config.location_name or "", self.entry.title or ""]
        names += [str(d.get(D_NAME) or "") for d in self.raw_devices.values()]
        names += [str(lp.get("title") or "") for lp in self._evcc_lp.values() if isinstance(lp, dict)]   # evcc loadpoints ("Carport")
        keep: list[str] = ["wallbox", "evcc", "wallbox_service", "switch", "script", "battery", "setting", "vehicle", "throttle", "Viertelstunden-Wächter"]

        def num(x: Any) -> Any:
            return round(x, 3) if isinstance(x, float) else x

        def ent_text(eid: str) -> str:
            """Integration, model and firmware, what the entity says now and how its commands went - one line."""
            st = self.hass.states.get(eid)
            if st is not None and st.attributes.get("friendly_name"):
                names.append(str(st.attributes["friendly_name"]))
            e = reg.async_get(eid)
            parts: list[Any] = [e.platform if e else "ohne Registrierung"]
            if e:
                keep.append(e.platform)
            dev = dreg.async_get(e.device_id) if e and e.device_id else None
            if dev is not None:
                names.extend(x for x in (dev.name, dev.name_by_user) if x)
                keep.extend(x for x in (dev.manufacturer, dev.model) if x)
                parts += [x for x in (dev.manufacturer, dev.model, dev.sw_version and f"Firmware {dev.sw_version}") if x]
            state = fb.sensor_state(st, now)
            dom = eid.split(".")[0]
            if st is not None and dom in ("number", "input_number", "switch", "input_boolean"):
                state += f" {st.state}"
                if dom in ("number", "input_number"):
                    state += f" ({st.attributes.get('min')}..{st.attributes.get('max')} Schritt {st.attributes.get('step')})"
            elif st is not None and dom in ("select", "input_select"):   # options are free texts the names do not cover
                state += f" {fb.select_text(st.state, st.attributes.get('options'), keep)}"
            parts.append(state)
            calls = self.diag_calls.text(eid)
            if calls:
                parts.append(calls)
            return ", ".join(str(x) for x in parts)

        geraete = []
        for dev_id, d in sorted(self.raw_devices.items(), key=lambda x: int(x[1].get("priority", 5))):
            g: dict[str, Any] = {"art": d.get(D_KIND), "prioritaet": d.get("priority"), "nur_beobachten": bool(d.get("observe_only")),
                                 "eingriff_aktiv": dev_id in self.guard.interventions}
            iv = self.guard.interventions.get(dev_id)
            if isinstance(iv, dict):
                g["eingriff"] = {k: num(v) for k, v in iv.items() if isinstance(v, (int, float, str, bool)) and not str(k).endswith("at")}
                if isinstance(iv.get("paused"), dict):   # wallbox pause (0.16.0, Beta)
                    g["pausiert"] = {"seit": iv["paused"].get("since"), "modus_vorher": iv["paused"].get("mode")}
            if d.get(D_KIND) == KIND_EVCC:
                g["evcc_erreichbar"] = self._evcc_lp.get(dev_id) is not None
            for k, v in d.items():
                if not str(k).endswith("_entity"):
                    continue
                if isinstance(v, str) and v:
                    g[k] = ent_text(v)
                elif isinstance(v, list):
                    g[k] = "; ".join(ent_text(x) for x in v if isinstance(x, str))
            if dev_id in self._ratchet:
                g["mindest_ladestand_folgt"] = {k: v for k, v in self._ratchet[dev_id].items() if k != "entity"}
            if dev_id in self._reserve:
                g["reserve_aktiv"] = True
            gaps = (self._pw_seen.get(dev_id) or {}).get("gaps") or []
            if gaps:
                g["leistung_neuer_wert_alle_s"] = num(power_gap(gaps) or max(gaps))
                g["leistung_gemessene_abstaende"] = len(gaps)
            geraete.append(g)

        vals = {k: num(v) for k, v in self.guard.values.items() if k != "quarter"}
        zustand: dict[str, Any] = {
            "betriebsart": self.mode, "status": self.status, "strategie": self.guard.strategy, "ausfuehren": self.executing,
            "grenze_kw": self.limit_kw, "puffer_kw": self.margin_kw, "werte": vals,
            "netz_quelle": self.grid_source, "netz_alter_s": num(self.grid_age), "netz_zu_alt": self.grid_stale,
            "netz_evcc_kw": num(self.grid_evcc_kw), "quellen_weichen_ab": self.sources_differ, "wallbox_doppelt": bool(self.wallbox_twice),
            "letzte_viertelstunde_kw": num(self.last_quarter_kw), "monatsspitze_kw": (self.month_peak or {}).get("kw"),
            "nicht_bestaetigt": self.guard.misses,
            "netzsensor": ent_text(self.cfg[CONF_GRID_POWER]) if self.cfg.get(CONF_GRID_POWER) else None,
            "prognose": bool(self.forecast_enabled), "vorausschauend": bool(self.predictive), "akku_reserve": bool(self.battery_reserve),
            "ladeplan": (self.plan or {}).get("status"), "ladeplan_ausfuehren": bool(self.plan_execute),
            "protokoll_tage": self.protokoll.days_count(),   # only how many days: the rows (times of day, load) stay local
        }
        verlauf = []
        for x in self.log[:fb.MAX_LINES]:
            when = fb.rel_h(x.get("t"), now) or "?"
            verlauf.append(f"{when}{' [beobachten]' if x.get('shadow') else ''}: {x.get('text')}")
        fehler = {"evcc": f"{len(self._evcc_down)} evcc nicht erreichbar" if self._evcc_down else None}
        v, ha = self._version()
        overview = self.setup_overview()
        keep += [str(x) for x in overview.get("herkunft") or []]
        # 0.16.2 "Which wallbox?": the same field as in the weekly statistics, under the same consent (switch and text of 0.15)
        wb = wdn.klassen(self.raw_devices.values()) if self.share_usage and self.check_consent() else None
        if wb:
            overview["wallbox_dienst"] = wb
        return fb.bericht(v, ha, overview, zustand, geraete, verlauf, list(self._diag_lines.lines), fehler, names, keep)

    def _plan_entities(self) -> list[str]:
        """Charge plan sensors: those of the chosen car planner (all vehicles, found by their unique id) plus entities named by hand."""
        v = self.cfg.get(CONF_CHARGE_PLAN) or []
        found = [x for x in ([v] if isinstance(v, str) else list(v)) if x]
        entry_id = self.cfg.get(CONF_PLANNER)
        if entry_id:
            from homeassistant.helpers import entity_registry as er

            found += sorted(e.entity_id for e in er.async_entries_for_config_entry(er.async_get(self.hass), entry_id)
                            if e.domain == "sensor" and str(e.unique_id).endswith("_charge_plan"))
        return list(dict.fromkeys(found))

    def _car_plan(self, now: datetime) -> tuple[list[dict[str, Any]], datetime, bool] | None:
        """Planned car load from the charge plan sensors (optional): `(windows, last departure, executed)` or None if no
        plan is configured or usable (then the forecast works as before). A plan counts while its state is planned,
        not_needed or infeasible and its departure is ahead; several cars add up. `executed` is False as soon as one plan
        says with its attribute `executed: false` that nobody switches the wallbox by it (a missing attribute counts as
        executed, as before)."""
        windows: list[dict[str, Any]] = []
        until: datetime | None = None
        executed = True
        for eid in self._plan_entities():
            st = self.hass.states.get(eid)
            if st is None or st.state not in ("planned", "not_needed", "infeasible"):
                continue
            dep = dt_util.parse_datetime(str(st.attributes.get("departure") or ""))
            if dep is None or dep <= now:
                continue
            windows += parse_plan_windows(st.attributes.get("windows"), now.tzinfo)
            if st.attributes.get("executed") is False:
                executed = False
            else:   # an executed plan: nothing is charged before the planner's next need, so it covers the car until then
                dep = quiet_until(st.attributes.get("horizon"), dep, now, now.tzinfo)
            until = dep if until is None or dep > until else until
        return (windows, until, executed) if until is not None else None

    def _maybe_bootstrap(self) -> None:
        """Once: fill the model from the hourly statistics of the grid import counter (lower bounds). With an outdoor
        temperature sensor the temperatures of that time and the daily records for the weather curve come along; an
        installation that was filled before gets only the daily records."""
        if (not self.forecast_enabled or self._bootstrapping or self._bootstrap_failed
                or not self.cfg.get(CONF_GRID_ENERGY)):
            return
        need_days = not self._days_bootstrapped and self.weather_enabled and bool(self.cfg.get(CONF_OUTDOOR_TEMP))
        if self._bootstrapped and not need_days:
            return
        self._bootstrapping = True
        self.entry.async_create_background_task(self.hass, self._bootstrap(not self._bootstrapped, need_days),
                                                f"{DOMAIN} history")

    async def _bootstrap(self, need_model: bool = True, need_days: bool = False) -> None:
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            eid = self.cfg[CONF_GRID_ENERGY]
            st = self.hass.states.get(eid)
            unit = ((st.attributes.get("unit_of_measurement") if st else None) or "kWh").strip()
            factor = {"Wh": 0.001, "kWh": 1.0, "MWh": 1000.0}.get(unit, 1.0)
            end = dt_util.now()
            start = end - timedelta(days=84)
            recorder = get_instance(self.hass)
            stats = await recorder.async_add_executor_job(
                statistics_during_period, self.hass, start, end, {eid}, "hour", None, {"change"}
            )
            # the wallboxes are taken off the grid import hour by hour (their mean power), so that the house model does not learn
            # the charging of the car as house load; without a power sensor with statistics nothing can be taken off
            wb_hour: dict[float, float] = {}
            wb_src: dict[str, tuple[float, float]] = {}
            for d in self.raw_devices.values():
                pid = d.get(D_POWER)
                if d.get(D_KIND) in WALLBOX_KINDS and pid and pid not in wb_src:
                    pst = self.hass.states.get(pid)
                    punit = ((pst.attributes.get("unit_of_measurement") if pst else None) or "W").strip()
                    wb_src[pid] = ({"W": 0.001, "kW": 1.0, "MW": 1000.0}.get(punit, 0.001), -1.0 if d.get(D_POWER_INVERT) else 1.0)
            if wb_src:
                wstats = await recorder.async_add_executor_job(
                    statistics_during_period, self.hass, start, end, set(wb_src), "hour", None, {"mean"}
                )
                for pid, (pf, sign) in wb_src.items():
                    for row in wstats.get(pid, []):
                        if row.get("mean") is not None:
                            wb_hour[row["start"]] = wb_hour.get(row["start"], 0.0) + max(0.0, sign * float(row["mean"]) * pf)
            temps: dict[float, float | None] = {}
            outdoor = self.cfg.get(CONF_OUTDOOR_TEMP)
            if outdoor and self.weather_enabled:
                tst = self.hass.states.get(outdoor)
                tunit = tst.attributes.get("unit_of_measurement") if tst else None
                tstats = await recorder.async_add_executor_job(
                    statistics_during_period, self.hass, start, end, {outdoor}, "hour", None, {"mean"}
                )
                for row in tstats.get(outdoor, []):
                    temps[row["start"]] = self._to_celsius(row.get("mean"), tunit)
            fresh = LoadModel()
            mx = max_kw_for(max(self.limit_kw, self.effective_limit(dt_util.now())))   # review 14.12. (M2)
            boot_days: dict[str, list[float]] = {}
            for row in stats.get(eid, []):
                if row.get("change") is None:
                    continue
                kw = float(row["change"]) * factor
                kw = max(0.0, kw - wb_hour.get(row["start"], 0.0)) if 0.0 <= kw <= mx else kw
                t = temps.get(row["start"])
                local = dt_util.as_local(dt_util.utc_from_timestamp(row["start"]))
                if need_model:
                    fresh.add_hourly(local, kw, t, mx)
                if 0.0 <= kw <= mx:
                    d = boot_days.setdefault(local.strftime("%Y-%m-%d"), [0.0, 0, 0.0, 0])
                    d[0] += kw * 4
                    d[1] += 4
                    if t is not None:
                        d[2] += t * 4
                        d[3] += 4
            if need_model and self._rebuild:
                # rebuild (0.14.1): the old model may hold charging from the first fill; the quarter hours measured here say
                # how much of each was the wallbox, so they come on top in their order instead of the old samples
                for row in sorted(self.quarters, key=lambda r: r[0]):
                    try:
                        q = dt_util.as_local(dt_util.parse_datetime(row[0]))
                        house = max(0.0, float(row[1]) - float(row[3] or 0.0)) if len(row) > 3 else None
                    except (TypeError, ValueError, IndexError):
                        continue
                    if q is None or house is None or (row[3] is None and self._has_wallbox()):
                        continue
                    dd = self.days.get(q.strftime("%Y-%m-%d")) or boot_days.get(q.strftime("%Y-%m-%d"))
                    fresh.add(q, house, dd[2] / dd[3] if dd and dd[3] else None, mx)
                self.model = fresh
                self._rebuild = False
            elif need_model:
                for slot, values in self.model.slots.items():  # samples measured meanwhile are newer: keep them last
                    fresh.slots.setdefault(slot, []).extend(values)
                    fresh.temps.setdefault(slot, []).extend(self.model.temps.get(slot) or [None] * len(values))
                    del fresh.slots[slot][:-8]
                    del fresh.temps[slot][:-8]
                self.model = fresh
                self._bootstrapped = True
            if outdoor and self.weather_enabled:
                boot_days.update(self.days)  # days measured here are exact: they win
                self.days = boot_days
                self._days_bootstrapped = True
                self._curve_at = None
            self._forecast_at = None  # recompute with the filled model right away
            await self._model_store.async_save(self._model_data())
            _LOGGER.info("Load forecast: %s samples from the statistics, %s days for the weather curve",
                         self.model.samples, len(self.days))
        except Exception as err:  # noqa: BLE001 - the forecast is optional, the guard must not depend on it
            self._bootstrap_failed = True
            _LOGGER.warning("Load forecast: history could not be read: %s", err)
        finally:
            self._bootstrapping = False

    # ---------- house and wallbox apart ----------

    def _has_wallbox(self) -> bool:
        return any(d[D_KIND] in WALLBOX_KINDS for d in self.raw_devices.values())

    def _wb_accumulate(self, now: datetime, readings: dict[str, Reading]) -> None:
        """Energy of all wallboxes in the running quarter hour (for learning the house without the wallbox)."""
        p = wallbox_total_w([(r.power_w, bool(self.raw_devices[dev_id].get(D_OBSERVE))) for dev_id, r in readings.items()
                             if self.raw_devices.get(dev_id, {}).get(D_KIND) in WALLBOX_KINDS]) / 1000.0
        self._wb_kw_now = p
        q = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
        w = self._wbq
        if w["q"] != q:
            if w["q"] is not None and w["q"] == q - timedelta(minutes=15):
                self._wb_last = (w["q"], round(w["kwh"] / 0.25, 3))
            w.update({"q": q, "kwh": 0.0, "t": max(q, w["t"]) if w["t"] else now})
        if w["t"] is not None:
            w["kwh"] += p * max(0.0, min(60.0, (now - w["t"]).total_seconds())) / 3600.0
        w["t"] = now

    def _car_may_charge(self) -> bool:
        """False only if a vehicle entry says the car is full or not plugged in (and the wallbox is idle)."""
        if not self._has_wallbox() or self._wb_kw_now >= 1.0:
            return True
        v = self._vehicle()
        if v is None:
            return True
        if v.get(D_CONNECTED) and not self._is_on(v.get(D_CONNECTED), True):
            return False
        soc = self._float(v.get(D_SOC))
        target = self._target(v.get(D_TARGET_ENTITY))
        target = target if target is not None else float(v.get(D_TARGET_SOC, 80))
        return soc is None or soc < target - 0.5

    def _car_unplugged(self) -> bool:
        """True if a vehicle entry says the car is not plugged in (a full car is not 'unplugged': it does not charge today)."""
        v = self._vehicle()
        if v is None or not v.get(D_CONNECTED) or self._is_on(v.get(D_CONNECTED), True):
            return False
        soc = self._float(v.get(D_SOC))
        target = self._target(v.get(D_TARGET_ENTITY))
        target = target if target is not None else float(v.get(D_TARGET_SOC, 80))
        return soc is None or soc < target - 0.5

    def _view_all(self) -> LoadModel:
        return combine(self.model, self.wb_model) if self.wb_model.slots else self.model

    def _view_now(self) -> LoadModel:
        return self._view_all() if self._car_may_charge() else self.model

    # ---------- battery reserve before a forecast peak ----------

    async def _battery_reserve_step(self, now: datetime, execute: bool) -> None:
        """Before a forecast risk window keep the battery charged (one setting, e.g. low output power or a mode),
        afterwards put it back. Only batteries with a reserve setting, only with the switch on. A battery the guard
        has released for an emergency is left alone until it is given back."""
        windows = (self.forecast.get("windows") or []) if self.forecast_enabled else []
        for dev_id, d in self.raw_devices.items():
            if d[D_KIND] != KIND_BATTERY or not d.get(D_RESERVE_ENTITY) or d.get(D_RESERVE_VALUE) in (None, ""):
                continue
            if dev_id in self.guard.interventions or dev_id in self._ratchet:
                continue
            win = reserve_window(windows, now, float(d.get(D_RESERVE_LEAD, 60))) if (
                self.battery_reserve and self.mode != MODE_OFF) else None
            held = self._reserve.get(dev_id)
            name = d.get(D_NAME, dev_id)
            if win is not None and held is None:
                text = self.t("res_hold", name=name, start=f"{win['start']:%H:%M}", end=f"{win['end']:%H:%M}",
                              high=win["high_kw"])
                if not execute:
                    key = win["start"].isoformat()
                    if self._reserve_seen.get(dev_id) != key:
                        self._reserve_seen[dev_id] = key
                        self._log(Action(dev_id, "log", None, text, False), True)
                    continue
                ent, val = d[D_RESERVE_ENTITY], str(d[D_RESERVE_VALUE])
                st = self._state(ent)
                if is_freeze(val):   # "soc": hold at the state of charge now (rounded down, never below the value set now)
                    val = self._freeze_value(d, ent, st)
                    if val is None:
                        continue
                    text = self.t("res_freeze", name=name, value=val, start=f"{win['start']:%H:%M}", end=f"{win['end']:%H:%M}")
                try:
                    await self._set_entity(ent, val)
                except Exception as err:  # noqa: BLE001
                    self._log(Action(dev_id, "log", None, self.t("res_fail", name=name, err=self._err(err)), False), False)
                    continue
                self._reserve[dev_id] = {"entity": ent, "value": val, "orig": st.state if st else None,
                                         "until": win["end"].isoformat()}
                self._log(Action(dev_id, "log", None, text, False), False, switched=True)
            elif held is not None and (win is None or not execute):
                await self._end_reserve(dev_id, self.t("r_risk_over") if win is None else self._off_reason(now))

    def _freeze_value(self, d: dict[str, Any], ent: str, st: Any, current: float | None = None,
                      cap: float | None = None) -> str | None:
        """The value of a number setting (e.g. minimum SOC) that keeps the battery at its state of charge now.
        `current`: never at or below this (default: the value set now); `cap`: never above this (e.g. the old value).
        The step: the battery's own field *Step* if set (a Victron reports 5 % but takes every whole percent), else the setting's."""
        if ent.split(".")[0] not in ("number", "input_number"):
            return None
        soc_st = self._state(d.get(D_SOC)) if d.get(D_SOC) else None
        attrs = st.attributes if st is not None else {}
        hi = _num(attrs.get("max"))
        if cap is not None:
            hi = cap if hi is None else min(hi, cap)
        return frozen_value(_num(soc_st.state) if soc_st is not None else None,
                            current if current is not None else (_num(st.state) if st is not None else None),
                            _num(d.get(D_SOC_STEP)) or _num(attrs.get("step")), _num(attrs.get("min")), hi)

    # ---------- after a release: the minimum SOC follows the state of charge back up (0.15) ----------

    async def _step_start(self, dev_id: str, d: dict[str, Any], ent: str, before: str, st: Any,
                          now: datetime | None = None) -> bool:
        """Instead of jumping back to the old minimum (e.g. 15 -> 30 with the battery at 20 %, which makes a Victron ESS
        charge from the grid at once), set the minimum to the state of charge now and raise it with the charge.
        False: not for this setting, put the old value back as usual."""
        target = _num(before)
        if not d.get(D_RESTORE_STEPWISE) or target is None or not 0 <= target <= 100 or _num(st.state) is None:
            return False
        soc_st = self._state(d.get(D_SOC)) if d.get(D_SOC) else None
        if soc_st is None or _num(soc_st.state) is None or _num(soc_st.state) >= target:
            return False                                   # no charge known, or already full enough: back at once
        value = self._freeze_value(d, ent, st, cap=target)
        if value is not None and _num(value) >= target:
            return False
        if value is not None:
            await self._set_entity(ent, value)
        last = value if value is not None else st.state
        self._ratchet[dev_id] = {"entity": ent, "target": before, "last": last, "prev": st.state, "lag": 0,
                                 "back": (now or dt_util.now()).isoformat()}   # 0.16.3: no recharge in this quarter hour
        self._log(Action(dev_id, "log", None, self.t("step_start", name=d.get(D_NAME, dev_id), value=f"{_num(last):g}",
                                                     target=f"{target:g}"), False), False, switched=True)
        return True

    async def _battery_step(self, now: datetime, execute: bool) -> None:
        """Each cycle: raise a minimum SOC that follows the charge, until it is back at its old value. From the recharge
        time (if set) the old value is set at once and charged from the grid, with the recharge setting (e.g. a low
        maximum charge current) until it is reached."""
        for dev_id in list(self._ratchet):
            r = self._ratchet[dev_id]
            d = self.raw_devices.get(dev_id)
            if d is None:
                await self._recharge_back(dev_id, r)           # the recharge current is ours: put it back
                self._ratchet.pop(dev_id, None)               # device deleted: leave the minimum SOC alone
                continue
            if dev_id in self.guard.interventions:
                continue                                       # released again: the release keeps the old value
            name, ent, target = d.get(D_NAME, dev_id), r["entity"], _num(r["target"])
            st = self._state(ent)
            if st is None or st.state in _BAD:
                continue
            lagging = (r.get("prev") is not None and not _same_value(st.state, str(r["last"]))
                       and _same_value(st.state, str(r["prev"])))
            if lagging and int(r.get("lag", 0)) < LAG_CYCLES and target is not None:
                r["lag"] = int(r.get("lag", 0)) + 1            # the device has not reported the new value yet: wait
                continue
            if not _same_value(st.state, str(r["last"])) or target is None:
                # changed by someone else (or never taken): the minimum SOC is theirs now - but a recharge current the guard set
                # (e.g. the ESS maximum charge current at 40 A) is ours and goes back (field case 22.11.2026: the user set the
                # minimum SOC by hand during the recharge, the current stayed at 40 A all night)
                await self._recharge_back(dev_id, r)
                self._ratchet.pop(dev_id, None)
                self._log(Action(dev_id, "log", None, self.t("step_changed", name=name), False), False, switched=True)
                continue
            if not execute or not d.get(D_RESTORE_STEPWISE):
                await self._step_finish(dev_id, self._off_reason(now))
                continue
            soc_st = self._state(d.get(D_SOC)) if d.get(D_SOC) else None
            soc = _num(soc_st.state) if soc_st is not None else None
            if r.get("recharge") is not None:                  # charging from the grid: wait until the old value is reached
                self._recharge_measure(dev_id, d, r, now)
                # 0.16.3 (field case 15.12.2026, Victron ESS hysteresis): close below the old value and no longer charging
                # counts as reached - otherwise the reduced recharge current stays until someone steps in. Review B1: a slow
                # charge (whole percent) or a charging power on the battery power sensor still counts as charging.
                near = recharge_done(now, soc, target, r.setdefault("soc_mark", {}), charging=self._recharge_charging(d))
                if soc is not None and soc < target and near and await self._recharge_near_follow(dev_id, d, r, st, name,
                                                                                                   soc, target, now):
                    continue
                if soc is not None and (soc >= target or near):
                    self._recharge_finished(dev_id, r, now)
                    await self._recharge_back(dev_id, r)
                    self._ratchet.pop(dev_id, None)
                    if soc >= target:
                        self._log(Action(dev_id, "log", None, self.t("step_done", name=name, target=f"{target:g}"), False), False, switched=True)
                    else:
                        self._log(Action(dev_id, "log", None, self.t("recharge_near", name=name, soc=soc, target=f"{target:g}",
                                                                     value=f"{target:g}"), False), False, switched=True)
                continue
            if (d.get(D_RECHARGE_AT) and recharge_due(now, d[D_RECHARGE_AT])
                    and not recharge_ended_near(now, d[D_RECHARGE_AT], r.get("recharge_near_at"))):
                wait = self._recharge_wait(dev_id, d, r, now)
                r["recharge_wait"] = wait                      # shown in the diagnostics; meanwhile it follows the charge
                if wait is None:
                    await self._recharge_start(dev_id, d, r, name, target, now)
                    continue
            value = self._freeze_value(d, ent, st, current=_num(r["last"]), cap=target)
            if value is None:
                continue
            try:
                await self._set_entity(ent, value if _num(value) < target else str(r["target"]))
            except Exception as err:  # noqa: BLE001
                self._log(Action(dev_id, "log", None, self.t("step_fail", name=name, err=self._err(err)), False), False)
                continue
            if _num(value) >= target:
                self._ratchet.pop(dev_id, None)
                self._log(Action(dev_id, "log", None, self.t("step_done", name=name, target=f"{target:g}"), False), False, switched=True)
            else:
                r["prev"], r["last"], r["lag"] = r["last"], value, 0

    async def _recharge_near_follow(self, dev_id: str, d: dict[str, Any], r: dict[str, Any], st: Any, name: str, soc: float,
                                    target: float, now: datetime) -> bool:
        """Review 18.12.2026 (W1): the recharge ended close below the old minimum (forecast.recharge_done). Before, the recharge
        setting went back but the minimum SOC stayed at the old value above the state of charge and the following ended: when
        the charge fell further (or a slow charge had only paused), the inverter charged from the grid again with the full
        current, unwatched. Now: the minimum SOC first down to the state of charge (rounded down, as when following), then the
        recharge setting back, and the minimum follows the charge back up as after a release. No second recharge in this
        recharge window (recharge_ended_near); the next one tries once more. False: the setting does not take that value (or
        writing failed) - end as before."""
        value = self._freeze_value(d, r["entity"], st, current=-1.0, cap=target)
        if value is None or _num(value) >= target:
            return False
        try:
            await self._set_entity(r["entity"], value)
        except Exception as err:  # noqa: BLE001
            self._log(Action(dev_id, "log", None, self.t("step_fail", name=name, err=self._err(err)), False), False)
            return False
        self._recharge_finished(dev_id, r, now)
        await self._recharge_back(dev_id, r)
        r["prev"], r["last"], r["lag"] = r["last"], value, 0
        r["recharge_near_at"] = now.isoformat()
        r.pop("soc_mark", None)
        self._log(Action(dev_id, "log", None, self.t("recharge_near", name=name, soc=soc, target=f"{target:g}",
                                                     value=f"{_num(value):g}"), False), False, switched=True)
        return True

    def _recharge_wait(self, dev_id: str, d: dict[str, Any], r: dict[str, Any], now: datetime) -> str | None:
        """0.16.3 (field case 15.12.2026, the battery swung between release and recharge every 12-18 minutes): the recharge
        from the grid starts only from the next quarter hour after the take-back, while the guard holds no other device and with
        room for the expected charging power + 0.2 kW (forecast.recharge_wait). The expected charging power: the relief
        entered for the battery, or more if it learned more (see _recharge_learned).
        Review B3 (15.12.2026): the start of a recharge is no action of the guard and its room is not used up - a recharge of
        another battery that started in this cycle or less than RECHARGE_SETTLE_S ago (the average does not show it yet)
        counts as load, so two batteries do not start against the same room."""
        g = self.guard
        values = getattr(g, "values", None) or {}
        room = values.get("room_kw")
        need = max(float(d.get(D_POWER_W) or 800) / 1000.0, self._recharge_learned(dev_id, now))
        held = any(i != dev_id for i in g.interventions)
        room = float(room) if isinstance(room, (int, float)) else None
        if room is not None:
            for oid, o in self._ratchet.items():
                at = _iso_time(o.get("recharge_started_at"))
                try:
                    recent = at is not None and timedelta(0) <= now - at < timedelta(seconds=RECHARGE_SETTLE_S)
                except TypeError:   # naive and aware mixed (old stored value): not recent
                    recent = False
                if oid != dev_id and o.get("recharge") is not None and recent:
                    room -= float(o.get("recharge_need_kw") or 0.0)
        wait = recharge_wait(now, r.get("back"), room, need, held=held, idle=getattr(g, "state", None) == "idle")
        if wait is None:
            r["room_start"], r["recharge_need_kw"] = room, need   # released during this recharge: see _recharge_interrupted
        return wait

    def _recharge_learned(self, dev_id: str, now: datetime) -> float:
        """Expected charging power (kW) learned for a battery from our recharges from the grid (0 = nothing learned). Kept in
        memory only and, since review B2 (15.12.2026), only for RECHARGE_LEARN_HOURS: nothing stays until a restart."""
        e = self.__dict__.setdefault("_recharge_kw", {}).get(dev_id)
        if not e:
            return 0.0
        try:
            old = now - e["at"] > timedelta(hours=RECHARGE_LEARN_HOURS)
        except TypeError:   # naive and aware times mixed: treat as expired rather than keep for ever
            old = True
        if old:
            self._recharge_kw.pop(dev_id, None)
            return 0.0
        return float(e["kw"])

    def _recharge_learn(self, dev_id: str, kw: float, at: datetime | None, replace: bool = False) -> None:
        if at is None:
            return
        store = self.__dict__.setdefault("_recharge_kw", {})
        if replace or kw >= self._recharge_learned(dev_id, at):
            store[dev_id] = {"kw": float(kw), "at": at}

    def _recharge_interrupted(self, dev_id: str, stepping: dict[str, Any] | None) -> None:
        """Released again during our recharge from the grid. With a measurement of the battery power during this recharge it
        is learned already (_recharge_measure). Without one the recharge needed more than the room it started with - but the
        release may have had another reason (car, oven), so only one step more than it asked for (forecast.recharge_guess,
        review B2: before, the whole room at the start + 0.1 kW was learned, 8.5 kW at night, and the recharge never started
        again until a restart)."""
        if not stepping or stepping.get("recharge") is None or stepping.get("recharge_peak_kw") is not None:
            return
        room, need = stepping.get("room_start"), stepping.get("recharge_need_kw")
        if not isinstance(room, (int, float)) or not isinstance(need, (int, float)):
            return
        power_kw = float((self.raw_devices.get(dev_id) or {}).get(D_POWER_W) or 800) / 1000.0
        self._recharge_learn(dev_id, recharge_guess(float(room), float(need), power_kw),
                             _iso_time(stepping.get("recharge_started_at")))

    def _recharge_finished(self, dev_id: str, r: dict[str, Any], now: datetime) -> None:
        """A recharge ended without a release: what it measured replaces the learned value (review B2)."""
        if isinstance(r.get("recharge_peak_kw"), (int, float)):
            self._recharge_learn(dev_id, float(r["recharge_peak_kw"]), now, replace=True)

    def _battery_kw(self, d: dict[str, Any]) -> float | None:
        if not d.get(D_BATTERY_POWER):
            return None
        try:
            return self._power_kw(d[D_BATTERY_POWER])
        except Exception:  # noqa: BLE001 - only a better estimate, never stops the recharge
            return None

    def _recharge_charging(self, d: dict[str, Any]) -> bool | None:
        """Review B1: the battery power sensor says the battery charges (either sign, at least RECHARGE_CHARGING_KW); None =
        no sensor or no value (then the state of charge alone decides)."""
        kw = self._battery_kw(d)
        return None if kw is None else abs(kw) >= RECHARGE_CHARGING_KW

    def _recharge_measure(self, dev_id: str, d: dict[str, Any], r: dict[str, Any], now: datetime) -> None:
        """The charging power of this recharge from the battery power sensor, only the part from the grid (review B2: the
        recharge runs until the old value is reached, also into the morning, and a PV charge needs no room)."""
        values = getattr(self.guard, "values", None) or {}
        grid = values.get("grid_kw")
        kw = recharge_measured_kw(self._battery_kw(d), float(grid) if isinstance(grid, (int, float)) else None)
        if kw is None:
            return
        r["recharge_peak_kw"] = max(float(r.get("recharge_peak_kw") or 0.0), kw)
        self._recharge_learn(dev_id, kw, now)

    async def _recharge_start(self, dev_id: str, d: dict[str, Any], r: dict[str, Any], name: str, target: float,
                              now: datetime | None = None) -> None:
        """The recharge setting first (so the charging starts slowly), then the old minimum SOC."""
        rc: dict[str, Any] = {"entity": None, "value": None, "orig": None}
        ent2, val2 = d.get(D_RECHARGE_ENTITY), d.get(D_RECHARGE_VALUE)
        try:
            if ent2 and val2 not in (None, ""):
                st2 = self._state(ent2)
                if st2 is not None and st2.state not in _BAD and not _same_value(st2.state, str(val2)):
                    await self._set_entity(ent2, str(val2))
                    rc = {"entity": ent2, "value": str(val2), "orig": st2.state}
            r["recharge"] = rc
            await self._set_entity(r["entity"], str(r["target"]))
        except Exception as err:  # noqa: BLE001
            self._log(Action(dev_id, "log", None, self.t("step_fail", name=name, err=self._err(err)), False), False)
            return
        r["prev"], r["last"], r["lag"] = r["last"], str(r["target"]), 0
        r["recharge_started_at"] = (now or dt_util.now()).isoformat()   # review B3: load until the average shows it (stored)
        r.pop("recharge_peak_kw", None)
        r.pop("soc_mark", None)
        self._log(Action(dev_id, "log", None, self.t("recharge_start", name=name, target=f"{target:g}"), False), False, switched=True)

    async def _recharge_back(self, dev_id: str, r: dict[str, Any] | None) -> None:
        """Put the recharge setting back (only if it still holds the value the guard set)."""
        rc = (r or {}).pop("recharge", None) or {}
        if not rc.get("entity") or rc.get("orig") is None:
            return
        st = self._state(rc["entity"])
        if st is not None and _same_value(st.state, str(rc["value"])):
            try:
                await self._set_entity(rc["entity"], str(rc["orig"]))
            except Exception as err:  # noqa: BLE001
                name = self.raw_devices.get(dev_id, {}).get(D_NAME, dev_id)
                self._log(Action(dev_id, "log", None, self.t("step_fail", name=name, err=self._err(err)), False), False)

    async def _step_finish(self, dev_id: str, reason: str) -> None:
        """End the stepping at once: the old value back (only if the setting still holds the last step)."""
        r = self._ratchet.pop(dev_id, None)
        if not r:
            return
        await self._recharge_back(dev_id, r)
        name = self.raw_devices.get(dev_id, {}).get(D_NAME, dev_id)
        st = self._state(r["entity"])
        ours = st is not None and (_same_value(st.state, str(r["last"]))
                                   or (r.get("prev") is not None and _same_value(st.state, str(r["prev"]))))
        if ours:
            try:
                await self._set_entity(r["entity"], str(r["target"]))
            except Exception as err:  # noqa: BLE001
                self._log(Action(dev_id, "log", None, self.t("step_fail", name=name, err=self._err(err)), False), False)
                return
            self._log(Action(dev_id, "log", None, self.t("step_end", reason=reason, name=name,
                                                         target=f"{_num(r['target']):g}"), False), False, switched=True)

    async def _end_reserve(self, dev_id: str, reason: str) -> None:
        held = self._reserve.pop(dev_id, None)
        if not held:
            return
        name = self.raw_devices.get(dev_id, {}).get(D_NAME, dev_id)
        st = self._state(held["entity"])
        if held.get("orig") is not None and st is not None and _same_value(st.state, str(held["value"])):
            try:
                await self._set_entity(held["entity"], str(held["orig"]))
            except Exception as err:  # noqa: BLE001
                self._log(Action(dev_id, "log", None, self.t("res_back_fail", name=name, err=self._err(err)), False), False)
                return
            self._log(Action(dev_id, "log", None, self.t("res_end", reason=reason, name=name), False), False, switched=True)
        else:
            self._log(Action(dev_id, "log", None, self.t("res_end_changed", reason=reason, name=name), False), False)

    async def _end_reserve_all(self, reason: str) -> None:
        for dev_id in list(self._reserve):
            await self._end_reserve(dev_id, reason)

    # ---------- export ----------

    async def export_csv(self, kind: str = "quarters", days: int = 31, fmt: str = "standard") -> dict[str, Any]:
        """Write the quarter-hour load profile or the daily peaks as CSV to /config/viertelstunden_waechter/export/
        (not a public folder). Returns the path, the number of rows and - for small files - the CSV itself."""
        now = dt_util.now()
        since = now - timedelta(days=max(1, int(days)))
        if kind == "days":
            text, n = days_csv(self.day_peaks, fmt, since.strftime("%Y-%m-%d"))
            name = f"tagesspitzen_{since:%Y-%m-%d}_{now:%Y-%m-%d}.csv"
        else:
            text, n = quarters_csv(self.quarters, fmt, since)
            name = f"lastgang_{since:%Y-%m-%d}_{now:%Y-%m-%d}.csv"
        path = self.hass.config.path(DOMAIN, "export", name)

        def _write() -> None:
            import os

            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)

        await self.hass.async_add_executor_job(_write)
        return {"path": path, "rows": n, "csv": text if n <= 2000 else None}

    # ---------- AI explainer ----------

    async def explain_today(self, push: bool = False) -> dict[str, Any]:
        """A short explanation of today's interventions by the AI task chosen in the settings. Without interventions
        no AI is asked. At most AI_CALLS_PER_DAY calls per day; never switches anything."""
        now = dt_util.now()
        day = now.strftime("%Y-%m-%d")
        lines = self.log_lines(50, today_only=True)
        counts = self.counts.get(day, {})
        interventions = int(counts.get("real", 0)) + int(counts.get("shadow", 0))
        peak = self.day_peaks.get(day, {})
        peak_kw = float(peak["kw"]) if peak.get("kw") is not None else None
        lang = self.hass.config.language
        result: dict[str, Any] = {"date": day, "created": now.isoformat(timespec="seconds"), "source": "rule", "text": ""}
        entity = self.cfg.get(CONF_AI_TASK)
        if interventions == 0:
            result["text"] = plain_summary(lang, 0, peak_kw, self.limit_kw, now.strftime("%d.%m."), effective_kw=self.effective_limit(now))
        elif not entity:
            result.update({"source": "none", "error": "no AI task entity in the settings"})
        elif self._ai_calls.get(day, 0) >= AI_CALLS_PER_DAY:
            result.update({"source": "none", "error": f"limit of {AI_CALLS_PER_DAY} AI calls per day reached"})
        else:
            self._ai_calls = {day: self._ai_calls.get(day, 0) + 1}
            instructions = build_instructions(
                lang, now.strftime("%d.%m.%Y"), lines, self.limit_kw,
                float(self.guard.values.get("target_kw") or (self.limit_kw - self.margin_kw)), peak_kw, peak.get("at"),
                interventions, int(counts.get("miss", 0)), self.mode == MODE_OBSERVE, effective_kw=self.effective_limit(now),
            )
            try:
                async with asyncio.timeout(90):
                    resp = await self.hass.services.async_call(
                        "ai_task", "generate_data",
                        {"task_name": "Viertelstunden-Wächter", "instructions": instructions, "entity_id": entity},
                        blocking=True, return_response=True,
                    )
                result.update({"source": "ai", "entity": entity, "text": extract_text(resp)})
                if not result["text"]:
                    result.update({"source": "none", "error": "empty answer"})
            except Exception as err:  # noqa: BLE001 - the explainer is optional
                _LOGGER.warning("AI explainer failed: %s", err)
                result.update({"source": "none", "error": str(err)})
        self.explanation = result
        self._store.async_delay_save(self._data, 5)
        if push and result.get("text"):
            await self._exec(Action("", "notify", None, result["text"]))
        async_dispatcher_send(self.hass, self.signal)
        return result

    async def _explain_due(self, now: datetime) -> None:
        """Every evening once, with the switch on."""
        if not self.ai_explainer or now.hour < EXPLAIN_AT_HOUR:
            return
        if self.explanation.get("date") == now.strftime("%Y-%m-%d") and self.explanation.get("auto"):
            return
        await self.explain_today(push=True)
        self.explanation["auto"] = True  # once per evening, also after an error

    # ---------- charge plan ----------

    def _vehicle(self) -> dict[str, Any] | None:
        return next((d for d in self.raw_devices.values() if d[D_KIND] == KIND_VEHICLE), None)

    def _departure(self, entity_id: str | None, now: datetime) -> datetime | None:
        """Next departure from a time (next occurrence) or a date-time entity."""
        st = self._state(entity_id)
        if st is None:
            return None
        parsed = dt_util.parse_datetime(st.state)
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
            parsed = dt_util.as_local(parsed)
            return parsed if parsed > now else None
        t = dt_util.parse_time(st.state)
        if t is None:
            return None
        cand = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
        return cand if cand > now else cand + timedelta(days=1)

    async def _solar_kw(self, now: datetime) -> dict[datetime, float] | None:
        """PV forecast per quarter hour from whatever solar forecast the Energy dashboard uses (Forecast.Solar,
        Solcast, ...). None if there is none: the plan then works without the sun."""
        if self._solar_cache is not None and (now - self._solar_cache[0]) < timedelta(minutes=15):
            return self._solar_cache[1]
        series: dict[datetime, float] | None = None
        try:
            from homeassistant.components.energy.data import async_get_manager
            from homeassistant.components.energy.websocket_api import async_get_energy_platforms

            manager = await async_get_manager(self.hass)
            entries: list[str] = []
            for source in (manager.data or {}).get("energy_sources", []):
                if source.get("type") == "solar":
                    entries += source.get("config_entry_solar_forecast") or []
            if entries:
                platforms = await async_get_energy_platforms(self.hass)
                hourly_kw: dict[datetime, float] = {}
                for entry_id in entries:
                    ce = self.hass.config_entries.async_get_entry(entry_id)
                    if ce is None or ce.domain not in platforms:
                        continue
                    forecast = await platforms[ce.domain](self.hass, entry_id)
                    for iso, wh in ((forecast or {}).get("wh_hours") or {}).items():
                        t = dt_util.parse_datetime(iso)
                        if t is not None:
                            t = dt_util.as_local(t)
                            hourly_kw[t] = hourly_kw.get(t, 0.0) + float(wh) / 1000.0
                if hourly_kw:
                    series = {t.replace(minute=m): kw for t, kw in hourly_kw.items() for m in (0, 15, 30, 45)}
        except Exception as err:  # noqa: BLE001 - the sun is optional
            _LOGGER.debug("Solar forecast not available: %s", err)
            series = None
        self._solar_cache = (now, series)
        return series

    async def _update_plan(self, now: datetime) -> None:
        v = self._vehicle()
        if v is None:
            self.plan = {"status": "no_vehicle"}
            return
        if not self.plan_enabled:
            self.plan = {"status": "off"}
            return
        if self._plan_at is not None and (now - self._plan_at) < timedelta(minutes=5):
            return
        self._plan_at = now
        soc = self._float(v.get(D_SOC))
        departure = self._departure(v.get(D_DEPARTURE), now)
        if soc is None:
            self.plan = {"status": "no_data"}
            return
        if departure is None:
            self.plan = {"status": "no_departure", "soc": soc}
            return
        target = self._target(v.get(D_TARGET_ENTITY))
        target = target if target is not None else float(v.get(D_TARGET_SOC, 80))
        hours = max(2, min(48, int((departure - now).total_seconds() // 3600) + 2))
        series = self.model.horizon(now, hours, **self._wx_args())  # the house without the wallbox: the plan adds the car itself
        solar = await self._solar_kw(now)
        target_kw = float(self.guard.values.get("target_kw") or (self.limit_kw - self.margin_kw))
        plan = make_plan(
            now, departure, soc, target, float(v.get(D_CAPACITY, 60)), float(v.get(D_CHARGE_MAX, 11)),
            float(v.get(D_CHARGE_MIN, 1.4)), target_kw, series, solar, float(v.get(D_BASE, 0.5)),
            float(v.get(D_EFFICIENCY, 90.0)) / 100.0,
        )
        plan["soc"], plan["target_soc"] = soc, target
        self.plan = plan

    def _vehicle_connected(self, v: dict[str, Any]) -> bool:
        return self._is_on(v.get(D_CONNECTED), True) if v.get(D_CONNECTED) else True

    async def _vehicle_command(self, v: dict[str, Any], which: str) -> bool:
        """Run the configured start or stop command. False if none is configured."""
        ent, val = (v.get(D_START), v.get(D_START_VALUE)) if which == "start" else (v.get(D_STOP), v.get(D_STOP_VALUE))
        if not ent:
            return False
        await self._set_entity(ent, str(val if val is not None else ""))
        return True

    async def _execute_plan(self, now: datetime) -> None:
        """Pause the charging outside the planned windows and let it run inside - only with the switch on and only
        while the plan can reach the target. Everything else (switch off, plan infeasible, no departure, restart)
        lets the car charge normally."""
        v = self._vehicle()
        active = (v is not None and self.plan_execute and self.plan_enabled and self.plan.get("status") == "planned"
                  and self._vehicle_connected(v) and not self.pause.active(now))   # a pause pauses nothing
        want = charging_allowed(self.plan, now) if active else None
        paused_wanted = want is False
        if v is None or paused_wanted == self._plan_paused:
            return
        if self._plan_retry_at is not None and now < self._plan_retry_at:
            return  # a command failed shortly before: do not send it again every cycle (e.g. a slow cloud)
        if self._plan_cmd_at is not None and active and (now - self._plan_cmd_at) < timedelta(minutes=5):
            return  # at most one command per five minutes while the plan is running; resuming is never delayed
        try:
            if paused_wanted and not v.get(D_STOP):
                return  # nothing to pause with; the plan stays advice
            slow = False
            if paused_wanted or v.get(D_START):
                try:
                    await self._vehicle_command(v, "stop" if paused_wanted else "start")
                except SlowCall:
                    slow = True   # still on its way (a car waking up): counts as sent
            self._plan_paused = paused_wanted
            text = self.t("plan_pause" if paused_wanted else "plan_go")
            self._log(Action("", "log", None, text + (" " + self.t("slow_note") if slow else ""), False), False)
            self._plan_cmd_at, self._plan_retry_at = now, None
        except Exception as err:  # noqa: BLE001
            # pausing is tried again after 5 minutes; resuming sooner, so the car is not held back
            wait = 5 if paused_wanted else 1
            self._plan_retry_at = now + timedelta(minutes=wait)
            _LOGGER.warning("Charge plan command failed: %r", err)
            self._log(Action("", "log", None, self.t("plan_fail", err=self._err(err), min=wait), False), False)

    # ---------- executing ----------

    async def _run(self, acts: list[Action], execute: bool) -> None:
        for a in acts:
            # 0.16.2 (review 2, B2-2): the end of a socket lock is written by _pc_switch_on after its decision (switched on,
            # stays off, already on, done later), never "switched on again" before it
            if a.text and not (execute and a.kind == "pc_switch_on"):
                self._log(a, not execute)
            if a.kind == "unconfirmed" and execute:
                day = self.counts.setdefault(dt_util.now().strftime("%Y-%m-%d"), {"real": 0, "shadow": 0})
                day["miss"] = day.get("miss", 0) + 1
            if not execute or a.kind == "log":
                continue
            try:
                await self._exec(a)
            except SlowCall:
                self._log(Action(a.device_id, "log", None, self.t("slow", what=a.text or a.kind, s=CALL_TIMEOUT_S), False), False)
            except Exception as err:  # noqa: BLE001 - a failing device must not stop the guard
                _LOGGER.warning("Action %s for %s failed: %s", a.kind, a.device_id, err)
                self._log(Action(a.device_id, "log", None, self.t("error", what=a.text or a.kind, err=self._err(err)), False), False)

    def _err(self, err: BaseException) -> str:
        """Readable error text: a timeout or an error without text would otherwise show empty brackets."""
        if isinstance(err, SlowCall):
            return self.t("err_slow", s=CALL_TIMEOUT_S)
        if isinstance(err, TimeoutError):
            return self.t("err_timeout", s=CALL_TIMEOUT_S)
        return str(err).strip() or type(err).__name__

    async def _call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        """Send a command and wait at most CALL_TIMEOUT_S for it. A slower device (a car or wallbox through its cloud) is not
        cut off: Home Assistant would cancel the command itself, so it would never arrive. It goes on in the background,
        SlowCall tells the caller, and an error that comes later is still written to the log."""
        task = self.hass.async_create_task(
            self.hass.services.async_call(domain, service, data, blocking=True), f"{DOMAIN} {domain}.{service}")
        eid = data.get("entity_id")
        key = eid if isinstance(eid, str) else f"{domain}.{service}"
        started = asyncio.get_running_loop().time()

        def note(t: asyncio.Task) -> None:   # bug report: time and outcome of every command, also of a slow one that ends later
            err = None if t.cancelled() else t.exception()
            self.diag_calls.call(key, asyncio.get_running_loop().time() - started, err)

        task.add_done_callback(note)
        done, _ = await asyncio.wait({task}, timeout=CALL_TIMEOUT_S)
        if task in done:
            task.result()   # raises the device's error
            return
        what = f"{domain}.{service} {data.get('entity_id', '')}".strip()
        task.add_done_callback(lambda t: self._late_result(t, what))
        raise SlowCall(what)

    def _late_result(self, task: asyncio.Task, what: str) -> None:
        """A slow command has ended after all: only a failure is worth a line."""
        if task.cancelled():
            return
        err = task.exception()
        if err is not None:
            _LOGGER.warning("Slow command %s failed later: %r", what, err)
            self._log(Action("", "log", None, self.t("late_fail", what=what, err=self._err(err)), False), False)

    @staticmethod
    def _engine_dict(d: dict[str, Any]) -> dict[str, Any]:
        """What the engine gets of a device: an evcc loadpoint is a wallbox for it (one-phase option is the number of phases)."""
        if d.get(D_KIND) == wdn.KIND:
            return wdn.engine_dict(d)
        if d.get(D_KIND) != KIND_EVCC:
            if d.get(D_KIND) == KIND_WALLBOX and d.get(D_MAY_PAUSE) and not (d.get(D_WB_PAUSE) and d.get(D_WB_RESUME)):
                return {**d, D_MAY_PAUSE: False}   # pause (0.16.0, Beta) only with a way to pause and to allow again
            return d
        return {**d, D_KIND: KIND_WALLBOX, "one_phase_option": "1" if d.get(D_EVCC_ONE_PHASE) else None,
                "pause_by_mode": True}   # pause (0.16.0, Beta) with the evcc mode: only while it is known

    def _evcc_client(self, url: str, password: str) -> EvccClient:
        key = (url, password)
        if key not in self._evcc_clients:
            if self._evcc_session is None or self._evcc_session.closed:
                # one session per config entry, not Home Assistant's shared one: evcc's login cookie never reaches other
                # integrations (same point as the HACS review of Plugwhen, 17.11.2026). Closed when the entry is unloaded
                from homeassistant.helpers.aiohttp_client import async_create_clientsession

                self._evcc_session = async_create_clientsession(self.hass, auto_cleanup=False)
                self._evcc_clients.clear()
            self._evcc_clients[key] = EvccClient(self._evcc_session, url, password)
        return self._evcc_clients[key]

    async def _poll_evcc(self) -> None:
        """Read evcc once per address and keep the loadpoints of the devices (unreachable = None: the guard leaves the device alone)."""
        states: dict[tuple[str, str], dict[str, Any] | None] = {}

        async def read(key: tuple[str, str]) -> dict[str, Any] | None:
            if key not in states:
                try:
                    states[key] = await self._evcc_client(*key).state()
                    self._evcc_down.discard(key)
                except Exception as err:  # noqa: BLE001 - evcc being down must not stop the guard
                    states[key] = None
                    if key not in self._evcc_down:  # say it once, not every cycle
                        _LOGGER.warning("evcc at %s is not reachable: %s", key[0], err)
                        self._evcc_down.add(key)
            return states[key]

        for dev_id, d in self.raw_devices.items():
            if d.get(D_KIND) != KIND_EVCC:
                continue
            st = await read((str(d.get(D_EVCC_URL) or ""), str(d.get(D_EVCC_PASSWORD) or "")))
            self._evcc_lp[dev_id] = parse_loadpoint(st, int(d.get(D_EVCC_LOADPOINT) or 1)) if st else None
        site_url = str(self.cfg.get(CONF_EVCC_URL) or "")
        self.grid_evcc_kw = parse_grid_kw(await read((site_url, str(self.cfg.get(CONF_EVCC_PASSWORD) or "")))) if site_url else None

    async def _evcc_exec(self, a: Action, d: dict[str, Any]) -> None:
        client = self._evcc_client(str(d.get(D_EVCC_URL) or ""), str(d.get(D_EVCC_PASSWORD) or ""))
        loadpoint = int(d.get(D_EVCC_LOADPOINT) or 1)
        if a.kind == "set_phase":
            await client.set_phases(loadpoint, int(float(a.value)))
            return
        lp = self._evcc_lp.get(a.device_id)
        if a.kind == "wb_pause":   # 0.16.0 (Beta): the mode from before is in the intervention (saved like the others)
            await client.set_mode(loadpoint, "off")
            return
        if a.kind == "wb_resume":
            if lp is not None and lp.get("mode") not in (None, "off"):   # someone chose a mode meanwhile: it stays theirs
                self._log(Action(a.device_id, "log", None, self.t("wb_pause_kept", name=d.get(D_NAME, a.device_id)), False), False)
                return
            if not a.value:   # the mode from before is unknown: no guess ("now" would let a solar-only car charge from the grid)
                self._log(Action(a.device_id, "log", None, self.t("wb_mode_unknown", name=d.get(D_NAME, a.device_id)), False), False)
                return
            await client.set_mode(loadpoint, str(a.value))
            return
        orig = self._evcc_orig.get(a.device_id)
        if orig is None and a.intervention and lp and lp.get("ceiling") is not None:
            orig = {"ceiling": float(lp["ceiling"]), "virtual": float(virtual_current(lp) or lp["ceiling"])}
            self._evcc_orig[a.device_id] = orig
        amps, restored = target_ceiling(float(a.value), orig)
        await client.set_max_current(loadpoint, amps)
        if restored:
            self._evcc_orig.pop(a.device_id, None)

    # ---------- wallbox driven by services (0.16.2, experimental, wallbox_dienst.py) ----------

    def _svc_problem(self, d: dict[str, Any]) -> str | None:
        """Why the box cannot take a command now ('offline', 'unavailable'), or None."""
        def raw(eid: str | None) -> str | None:
            st = self.hass.states.get(eid) if eid else None
            return None if st is None else st.state

        return wdn.problem(raw(d.get(wdn.D_ONLINE)), raw(d.get(D_POWER)), raw(d.get(D_CURRENT)), bool(d.get(wdn.D_ONLINE)),
                           bool(d.get(D_CURRENT)))

    def _svc_load(self, svc: Any) -> None:
        """The stored state of every wallbox driven by services (checks older than wdn.CHECK_MAX_AGE_S are dropped, review 6 K2).
        Review 6 (K4): a removed device the guard still had disabled or throttled (a give-back owed) gets one line, so the user
        allows charging at the box; nothing is sent to it any more (its services are gone with the device)."""
        svc = svc if isinstance(svc, dict) else {}
        now = dt_util.now().timestamp()
        for dev_id, link in self._svc.items():
            link.load(svc.get(dev_id), now)
        for dev_id, st in svc.items():
            if dev_id in self._svc or not isinstance(st, dict):
                continue
            if st.get("disabled") or st.get("owed"):
                name = str(st.get("name") or "") or self.t("svc_removed_noname")
                self._log(Action(dev_id, "log", None, self.t("svc_removed_open", name=name), False), False)

    def _svc_sensor(self, d: dict[str, Any]) -> float | None:
        """The current the box shows (optional sensor *set current*); None without one."""
        return self._float(d.get(D_CURRENT)) if d.get(D_CURRENT) else None

    def _svc_line(self, dev_id: str, key: str, switched: bool = False, **values: Any) -> None:
        """A line of the wallbox driven by services. `switched` only for a command that really went out (review 7, K2)."""
        d = self.raw_devices.get(dev_id, {})
        self._log(Action(dev_id, "log", None, self.t(key, name=d.get(D_NAME, dev_id), **values), False), False, switched=switched)

    async def _svc_send(self, dev_id: str, d: dict[str, Any], cmd: str, value: Any, hold: bool, verify: bool = False) -> None:
        """One service call; afterwards the link knows what went out. A slow call counts as sent (it goes on in the background);
        a failure makes a give-back owed and is raised to the caller (the log line)."""
        link = self._svc[dev_id]
        call = wdn.service(d, cmd, value)
        if call is None:
            self._svc_line(dev_id, "svc_no_service", what=self.t("svc_what_" + cmd))
            return
        try:
            await self._call(*call)
        except SlowCall:
            link.sent(cmd, value, hold, dt_util.now().timestamp(), self._svc_sensor(d), verify)
            raise
        except Exception:
            wdn.failed(link, cmd, value, hold, dt_util.now().timestamp())
            raise
        link.sent(cmd, value, hold, dt_util.now().timestamp(), self._svc_sensor(d), verify)

    async def _svc_flush(self) -> None:
        """Review 5 (M1): the integration stops (no short timer any more). Waiting give-backs and an own pause become owed and go
        out at once when the box is there; what cannot go out stays owed and is saved (sent after the next start)."""
        now = dt_util.now().timestamp()
        for dev_id, link in getattr(self, "_svc", {}).items():
            d = self.raw_devices.get(dev_id) or {}
            link.flush(now)
            if self._svc_problem(d) is not None:
                continue
            for cmd, value in [list(x) for x in link.owed]:
                if cmd == wdn.ENABLE and not link.disabled:
                    continue
                try:
                    await self._svc_send(dev_id, d, cmd, value, False)
                except SlowCall:
                    pass
                except Exception as err:  # noqa: BLE001 - stays owed, sent after the next start
                    _LOGGER.warning("Service command %s for %s failed at the stop: %s", cmd, dev_id, err)

    def _svc_foreign(self, dev_id: str, d: dict[str, Any], zero: bool = False) -> None:
        """Someone else changed the current the guard held: it lets go, nothing is set back (as with the battery settings).
        Review 6 (M2): the device rests for MISS_REST_MIN (no back and forth with another control). Round 3 (M2): not after 0 A
        from outside (Plugwhen's stop): 0 is below every limit, there is no back and forth, and when charging starts again (the
        next window, "charge now") the guard must be able to throttle at once."""
        if zero:
            self.guard.let_go(dev_id)
            self._svc_line(dev_id, "svc_zero")
            return
        self.guard.let_go(dev_id, dt_util.now())
        cur = self._svc_sensor(d)
        self._svc_line(dev_id, "svc_foreign", a=cur if cur is not None else 0.0, min=MISS_REST_MIN)

    def _svc_charging(self, d: dict[str, Any]) -> bool | None:
        """Review 6 (M3): whether the box charges (binary sensors *Charging* and *Plug*, the power), for the check of the allow
        command; None when it cannot be told."""
        def raw(eid: str | None) -> str | None:
            st = self.hass.states.get(eid) if eid else None
            return None if st is None else st.state

        p = self._power_kw(d.get(D_POWER), bool(d.get(D_POWER_INVERT))) if d.get(D_POWER) else None
        return wdn.charging_state(raw(d.get(wdn.D_CHARGING)), raw(d.get(wdn.D_PLUG)), p * 1000.0 if p is not None else None)

    async def _svc_exec(self, a: Action, d: dict[str, Any]) -> None:
        dev_id = a.device_id
        link = self._svc.get(dev_id)
        if link is None:
            return
        hold = dev_id in self.guard.interventions
        if a.kind == "wb_pause":   # review 6 (M1): the pause is resumed on the phases set, never on the estimate
            wdn.pause_phases(self.guard.interventions.get(dev_id), d)
        why = self._svc_problem(d)
        out = wdn.decide(link, a.kind, a.value, hold, dt_util.now().timestamp(), why, self._svc_sensor(d),
                         immediate=self._svc_unsub is None)   # no timer (start, unload): no waiting
        if out[0] == "send":
            await self._svc_send(dev_id, d, out[1], out[2], hold)
        elif out[0] == "down" and out[2]:
            self._svc_line(dev_id, "svc_down", why=self.t("svc_why_" + out[1]))
        elif out[0] in ("foreign", "zero"):
            self._svc_foreign(dev_id, d, out[0] == "zero")

    async def _svc_tick(self, _now: datetime | None = None) -> None:
        """The short timer (every 5 s): waiting and owed commands, the repetition for the failsafe. Skipped while a cycle runs.
        Review 5 (K7): what changed is saved soon (a pause of the guard must survive a crash)."""
        if self._lock.locked():
            return
        async with self._lock:
            if await self._svc_step(dt_util.now()):
                self._store.async_delay_save(self._data, 10)

    async def _svc_step(self, now: datetime) -> bool:
        """One step of the short timer for every wallbox driven by services; True when something happened (to be saved)."""
        changed = False
        for dev_id, link in getattr(self, "_svc", {}).items():
            d = self.raw_devices.get(dev_id) or {}
            iv = self.guard.interventions.get(dev_id)
            holding = self.executing and iv is not None and not d.get(D_OBSERVE)
            why, sensor = self._svc_problem(d), self._svc_sensor(d)
            fs = d.get(wdn.D_FAILSAFE)
            # review 6 (W2): None without the sensor, off = the box cannot fall back, on = it can (no proof by itself)
            fs_state = self._state(fs)   # None without the sensor or without a state: not known
            link.failsafe_on = None if fs_state is None else fs_state.state == "on"
            paused = bool(isinstance(iv, dict) and iv.get("paused"))
            for ev in wdn.tick(link, now.timestamp(), holding, why, sensor, paused, self._svc_charging(d)):
                changed = True
                if ev[0] == "down":
                    self._svc_line(dev_id, "svc_down", why=self.t("svc_why_" + ev[1]))
                elif ev[0] == "back":
                    self._svc_line(dev_id, "svc_back")
                elif ev[0] == "unpaused":
                    self._svc_line(dev_id, "svc_unpaused")
                elif ev[0] == "failsafe":
                    self._svc_line(dev_id, "svc_failsafe", a=ev[1], held=link.held or 0)
                elif ev[0] in ("foreign", "zero"):
                    self._svc_foreign(dev_id, d, ev[0] == "zero")
                    holding = False
                elif ev[0] == "moot":   # review 6 (K2): the box shows another value meanwhile: the give-back is dropped
                    self._svc_line(dev_id, "svc_moot", a=sensor if sensor is not None else 0.0)
                elif ev[0] == "not_taken":
                    if ev[1] == wdn.ENABLE:   # review 6 (M3): checked at the charging state
                        self._svc_line(dev_id, "svc_not_charging", s=int(wdn.ENABLE_CHECK_S))
                    else:
                        self._svc_line(dev_id, "svc_not_taken", what=self.t("svc_what_" + ev[1]), s=int(wdn.LAG_S))
                elif ev[0] == "give_up":
                    await self._svc_give_up(dev_id, d, ev[1])
                elif ev[0] == "send":
                    _, cmd, value, kind = ev
                    try:
                        await self._svc_send(dev_id, d, cmd, value, holding and kind in ("queued", "repeat"), kind == "verify")
                    except SlowCall:
                        pass
                    except Exception as err:  # noqa: BLE001 - said once, tried again later (owed) or with the next repetition
                        if not link.fail_noted:   # review 14.12. (K1): one warning per disturbance, not one per attempt
                            _LOGGER.warning("Service command %s for %s failed: %s", cmd, dev_id, err)
                            link.fail_noted = True
                            key = "svc_repeat_fail" if kind == "repeat" else "svc_retry_fail"
                            self._svc_line(dev_id, key, err=self._err(err))
                        continue
                    if kind == "owed":   # review 7 (K2): a give-back sent later is a real command, like restore_done
                        self._svc_line(dev_id, "svc_owed_done", switched=True, what=self.t("svc_what_" + cmd))
        return changed

    async def _svc_give_up(self, dev_id: str, d: dict[str, Any], cmds: list[str]) -> None:
        """Review 5 (W2): owed give-backs tried GIVE_UP_TRIES times while the box was there: a line per command and a notification
        over the notify targets (like a device that does not follow), so the user can set the box by hand."""
        for cmd in cmds:
            key = "svc_give_up_enable" if cmd == wdn.ENABLE else "svc_give_up_current"
            self._svc_line(dev_id, key, n=wdn.GIVE_UP_TRIES)
            text = self.t(key, name=d.get(D_NAME, dev_id), n=wdn.GIVE_UP_TRIES)
            await self._exec(Action(dev_id, "notify", None, text, False))

    async def _exec(self, a: Action) -> None:
        d = self.raw_devices.get(a.device_id, {})
        if d.get(D_KIND) == KIND_EVCC and a.kind in ("set_current", "set_phase", "wb_pause", "wb_resume"):
            await self._evcc_exec(a, d)
        elif d.get(D_KIND) == wdn.KIND and a.kind in wdn.ACTION_CMD:
            await self._svc_exec(a, d)
        elif a.kind == "wb_pause":   # another wallbox (0.16.0, Beta): its pause command, as the charge plan pauses
            await self._set_entity(d[D_WB_PAUSE], str(d.get(D_WB_PAUSE_VALUE) or ""))
        elif a.kind == "wb_resume":
            if self._wb_paused(d) is False:   # the pause was ended otherwise meanwhile: nothing is sent
                self._log(Action(a.device_id, "log", None, self.t("wb_pause_kept", name=d.get(D_NAME, a.device_id)), False), False)
            else:
                await self._set_entity(d[D_WB_RESUME], str(d.get(D_WB_RESUME_VALUE) or ""))
        elif a.kind == "set_current":
            eid = d[D_CURRENT]
            domain = eid.split(".")[0]
            if domain in ("select", "input_select"):   # a list of currents: the entry with the wanted amps (or the next lower one)
                st = self._state(eid)
                options = list(st.attributes.get("options") or []) if st else []
                _cur, steps = self._wallbox_current(eid)
                want = step_down(int(float(a.value)), steps)
                option = pick_option(options, want, st.state if st else None)
                if option is None:
                    raise ValueError(f"no entry with {want} A in {eid}")
                await self._call(domain, "select_option", {"entity_id": eid, "option": option})
            else:
                await self._call(domain, "set_value", {"entity_id": eid, "value": a.value})
        elif a.kind == "set_phase":
            eid = d[D_PHASE]
            await self._call(eid.split(".")[0], "select_option", {"entity_id": eid, "option": a.value})
        elif a.kind in ("turn_off", "turn_on"):
            await self._call("homeassistant", a.kind, {"entity_id": d[D_SWITCH]})
        elif a.kind == "pc_switch_off":   # 0.16.2: precautionary lock of a switchable socket
            await self._pc_switch_off(a.device_id, d)
        elif a.kind == "pc_switch_on":
            await self._pc_switch_on(a.device_id, d, dt_util.now(), a)
        elif a.kind == "set_value":
            await self._set_entity(d[D_VALUE], str(a.value))
        elif a.kind == "battery_release":
            if self._has_release_script(d) and not await self._release_script(a, d):
                return   # 0.16.2: the script did not start, the release did not happen (nothing else is changed)
            orig: dict[str, str] = {}
            stepping = self._ratchet.pop(a.device_id, None)   # released again while following the charge back up
            self._recharge_interrupted(a.device_id, stepping)   # 0.16.3: during our recharge: it needs more room next time
            await self._recharge_back(a.device_id, stepping)   # a slow charging setting back first
            due = self._restore_due.get(a.device_id) or {}     # 0.16.2: a restore still owed from the release before
            for ent, val in self._battery_pairs(d):
                st = self._state(ent)
                back = st is not None and st.state not in _BAD
                if ent in due and (not back or _same_value(st.state, due[ent]["release"])):
                    orig[ent] = str(due[ent]["value"])            # the value from before the first release, not the release value
                elif ent in due and stepping is None:              # back with another value (by hand meanwhile): that one is
                    orig[ent] = st.state                          # kept and put back, never the old one (review A2, 06.12.2026)
                    if not _same_value(st.state, due[ent]["value"]):
                        self._log(Action(a.device_id, "log", None, self.t("restore_changed", name=d.get(D_NAME, a.device_id),
                                                                          entity=ent), False), False)
                elif stepping and stepping.get("entity") == ent:
                    orig[ent] = str(stepping["target"])           # the value from before the first release, not the step
                elif st is not None:
                    orig[ent] = st.state
                await self._set_entity(ent, val)
            self._battery_orig[a.device_id] = orig
            if due:
                self._restore_due.pop(a.device_id, None)         # now in the original values of this release
                self._restore_drop(a.device_id, due)
        elif a.kind == "battery_restore":
            await self._battery_restore(a.device_id, d, dt_util.now())
        elif a.kind == "script_on":
            await self._call("script", "turn_on", {"entity_id": d[D_ON_SCRIPT]})
        elif a.kind == "script_off" and d.get(D_OFF_SCRIPT):
            await self._call("script", "turn_on", {"entity_id": d[D_OFF_SCRIPT]})
        elif a.kind in ("notify", "unconfirmed"):
            if a.kind == "unconfirmed":  # a device that keeps ignoring commands must not send a message every cycle
                last = self._miss_push.get(a.device_id)
                if last is not None and (dt_util.now() - last) < timedelta(minutes=30):
                    return
                self._miss_push[a.device_id] = dt_util.now()
            for svc in notify_targets(self.cfg.get(CONF_NOTIFY)):
                domain, service = svc.split(".", 1)
                try:
                    await self._call(domain, service, {"title": self.entry.title, "message": a.text})
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("Notification via %s failed: %s", svc, err)

    @staticmethod
    def _battery_pairs(d: dict[str, Any]) -> list[tuple[str, str]]:
        return [(d[e], str(d[v])) for e, v in ((D_REL1, D_REL1_VALUE), (D_REL2, D_REL2_VALUE)) if d.get(e) and d.get(v) not in (None, "")]

    @staticmethod
    def _has_release_script(d: dict[str, Any]) -> bool:
        """0.16.2: a battery with *Script at release*. Without it every path is the one of 0.16.1."""
        return d.get(D_KIND) == KIND_BATTERY and bool(d.get(D_RELEASE_SCRIPT))

    def _release_state(self, d: dict[str, Any], pairs: list[tuple[str, str]]) -> tuple[bool, bool]:
        """(available, releasable) of a battery or setting device. With settings: as in 0.16.1 (a setting is there; one differs
        from its release value). 0.16.2, a battery with *Script at release* and no setting: available while the script is
        there, and always releasable - the engine takes it only when it does not hold it already (nothing to compare)."""
        if not pairs and self._has_release_script(d):
            st = self._state(d[D_RELEASE_SCRIPT])
            return st is not None and st.state not in _BAD, True
        return (any(self._state(e) is not None for e, _ in pairs),
                any(self._state(e) is not None and not _same_value(self._state(e).state, v) for e, v in pairs))

    async def _release_script(self, a: Action, d: dict[str, Any]) -> bool:
        """0.16.2: start *Script at release* (only `script.turn_on`, no variables) once per release - a repetition of the same
        release (the check after 60 s) does not start it again. Not reachable or the service fails: the release did not
        happen; the engine forgets it and leaves the battery alone for MISS_REST_MIN (no loop), the line says so, and no
        setting is changed. A slow start counts as started (it goes on in the background, a later error is logged)."""
        dev_id, ent, name = a.device_id, d[D_RELEASE_SCRIPT], d.get(D_NAME, a.device_id)
        since = (self.guard.interventions.get(dev_id) or {}).get("since")
        if since is not None and self._rel_script.get(dev_id) == since:
            return True
        st = self._state(ent)
        err = None
        if st is None or st.state in _BAD:
            err = self.t("err_unreachable")
        else:
            try:
                await self._call("script", "turn_on", {"entity_id": ent})
            except SlowCall:
                pass
            except Exception as e:  # noqa: BLE001 - the release did not happen, said in the log
                _LOGGER.warning("Script at release %s for %s failed: %s", ent, dev_id, e)
                err = self._err(e)
        if err is not None:
            self._rel_script.pop(dev_id, None)
            self.guard.release_failed(dev_id, dt_util.now())
            a.text = self.t("rel_script_fail", name=name, entity=ent, err=err, min=MISS_REST_MIN)
            a.intervention = False
            self._log(Action(dev_id, "log", None, a.text, False), False)
            return False
        self._rel_script[dev_id] = since
        self._log(Action(dev_id, "log", None, self.t("rel_script_on", name=name, entity=ent), False), False, switched=True)
        return True

    async def _off_script(self, dev_id: str, d: dict[str, Any], now: datetime) -> None:
        """*Script after taking back*. Without *Script at release* exactly as in 0.16.1 (a failure is an error of the action).
        0.16.2, with it: the script may be the only way back, so it is never forgotten - not reachable or failed, it is noted
        in `_restore_due` (stored) and started by `_restore_step` as soon as it can be."""
        ent = d[D_OFF_SCRIPT]
        if not self._has_release_script(d):
            await self._call("script", "turn_on", {"entity_id": ent})
            return
        st = self._state(ent)
        err = None
        if st is None or st.state in _BAD:
            err, wait = self.t("err_unreachable"), timedelta(0)
        else:
            try:
                await self._call("script", "turn_on", {"entity_id": ent})
            except SlowCall:
                pass
            except Exception as e:  # noqa: BLE001 - done later
                _LOGGER.warning("Script after taking back %s for %s failed: %s", ent, dev_id, e)
                err, wait = self._err(e), RESTORE_RETRY
        if err is None:
            return
        self._restore_due.setdefault(dev_id, {})[ent] = {
            "value": "script", "release": "script", "script": True, "name": d.get(D_NAME, dev_id), "since": now.isoformat(),
            "next": (now + wait).isoformat(), "told": now.isoformat()}
        self._log(Action(dev_id, "log", None, self.t("off_script_owed", name=d.get(D_NAME, dev_id), entity=ent, err=err), False),
                  False)

    async def _off_script_step(self, dev_id: str, d: dict[str, Any], ent: str, due: dict[str, Any], now: datetime) -> bool:
        """One owed *Script after taking back* (0.16.2): started once it is there, at most once a minute, a failure told at most
        every 10 minutes; after 24 hours a line asks to set the battery back by hand. True: done or given up (no longer owed)."""
        name = d.get(D_NAME, dev_id)
        if now - _parse_dt(due.get("since"), now) >= RESTORE_GIVE_UP:
            self._log(Action(dev_id, "log", None, self.t("off_script_give_up", name=name, entity=ent,
                                                         h=self._hours(RESTORE_GIVE_UP)), False), False)
            return True
        st = self._state(ent)
        if st is None or st.state in _BAD or now < _parse_dt(due.get("next"), now):
            return False
        due["next"] = (now + RESTORE_RETRY).isoformat()
        try:
            await self._call("script", "turn_on", {"entity_id": ent})
        except SlowCall:
            pass
        except Exception as err:  # noqa: BLE001 - tried again later
            if now - _parse_dt(due.get("told"), now - RESTORE_TELL) >= RESTORE_TELL:
                due["told"] = now.isoformat()
                self._log(Action(dev_id, "log", None, self.t("off_script_retry_fail", name=name, entity=ent, err=self._err(err)),
                                 False), False)
            return False
        self._log(Action(dev_id, "log", None, self.t("off_script_done", name=name, entity=ent), False), False, switched=True)
        return True

    @classmethod
    def _lock_pairs(cls, d: dict[str, Any]) -> list[tuple[str, str]]:
        """The entities a lock changes and their value for "locked": the settings of a battery or setting device; 0.16.2: the
        socket of a switchable device (off)."""
        if d.get(D_KIND) == KIND_SWITCH:
            return [(d[D_SWITCH], "off")] if d.get(D_SWITCH) else []
        return cls._battery_pairs(d)

    async def _pc_switch_off(self, dev_id: str, d: dict[str, Any]) -> None:
        """Precautionary lock of a socket (0.16.2): its state from before is remembered (stored like the settings of a setting
        device), then it is switched off. The engine locks only a socket that is on; an open restore of the socket from the
        lock before is taken over (it is on again, so nothing is owed any more)."""
        ent = d[D_SWITCH]
        st = self._state(ent)
        due = self._restore_due.pop(dev_id, None) or {}
        before = st.state if st is not None and st.state not in _BAD else None
        if ent in due and before in (None, "off"):
            before = str(due[ent]["value"])   # still locked from the last time: the value from before that one
        if due:
            self._restore_drop(dev_id, due)
        self._battery_orig[dev_id] = {ent: before} if before is not None else {}
        await self._call("homeassistant", "turn_off", {"entity_id": ent})

    async def _pc_switch_on(self, dev_id: str, d: dict[str, Any], now: datetime, a: Action | None = None) -> None:
        """End of the precautionary lock of a socket (0.16.2): switched on only if it was on before the lock, it is still off and
        `Switch on again only while` (if set) allows it. Switched on by someone meanwhile: theirs, nothing is sent. Not
        reachable or the command fails: noted and done later by `_restore_step`, like a setting (never against another value).
        Review 2: `Switch on again only while` not known yet (restart): the decision waits for it (A3); the log line is written
        here, after the decision, and `a.text` becomes it, so the message of the session tells the same (B2-2)."""
        ent = d[D_SWITCH]
        name = d.get(D_NAME, dev_id)

        def say(text: str) -> None:
            if a is not None:
                a.text = text
            self._log(Action(dev_id, "log", None, text, False), False)

        before = self._battery_orig.pop(dev_id, {}).get(ent)
        st = self._state(ent)
        if st is not None and st.state == "on":
            say(self.t("pc_sw_already", name=name))
            return
        rst = self._state(d[D_RESTORE]) if d.get(D_RESTORE) else None
        if before == "on" and d.get(D_RESTORE) and (rst is None or rst.state in _BAD):
            say(self._restore_owed(dev_id, d, ent, "on", "off", now, "", timedelta(0), ask=True))
            return
        if before != "on" or (d.get(D_RESTORE) and rst.state != "on"):
            say(self.t("pc_sw_stays", name=name))
            return
        if st is None or st.state in _BAD:
            say(self._restore_owed(dev_id, d, ent, "on", "off", now, self.t("err_unreachable"), timedelta(0)))
            return
        if st.state != "off":
            return
        try:
            await self._call("homeassistant", "turn_on", {"entity_id": ent})
        except SlowCall:
            say(self._restore_owed(dev_id, d, ent, "on", "off", now, self.t("err_slow", s=CALL_TIMEOUT_S)))
            return
        except Exception as err:  # noqa: BLE001 - tried again later
            _LOGGER.warning("Switching on %s for %s failed: %s", ent, dev_id, err)
            say(self._restore_owed(dev_id, d, ent, "on", "off", now, self._err(err)))
            return
        if a is not None:
            a.text = a.text or self.t("pc_back", name=name)
            self._log(a, False)   # switched on: the line of the engine, now that it is done

    async def _set_entity(self, entity_id: str, value: str) -> None:
        domain = entity_id.split(".")[0]
        if domain in ("number", "input_number"):
            await self._call(domain, "set_value", {"entity_id": entity_id, "value": float(value)})
        elif domain in ("select", "input_select"):
            await self._call(domain, "select_option", {"entity_id": entity_id, "option": value})
        elif domain in ("switch", "input_boolean", "light", "fan"):   # light, fan: a switchable device (0.16.2, socket restore)
            await self._call("homeassistant", "turn_on" if value == "on" else "turn_off", {"entity_id": entity_id})
        elif domain == "button":
            await self._call("button", "press", {"entity_id": entity_id})
        else:
            raise ValueError(f"unsupported entity {entity_id}")

    async def _battery_restore(self, dev_id: str, d: dict[str, Any], now: datetime | None = None) -> None:
        """Put the settings back that the release changed - but only those that still hold the release value.

        0.16.2: a setting that cannot be put back now (not reachable, the call fails or is slow) is not forgotten any more: it is
        noted in `_restore_due` and done later by `_restore_step` (only while it still holds the release value). Without such a
        failure the calls are exactly those of 0.16.1 (tests/install/coord_restore_retry_test.py compares them)."""
        orig = self._battery_orig.pop(dev_id, {})
        if self._has_release_script(d):
            self._rel_script.pop(dev_id, None)   # 0.16.2: the next release starts its script again
        now = now or dt_util.now()
        if d.get(D_RESTORE_ORIG, True):
            for ent, val in self._battery_pairs(d):
                before = orig.get(ent)
                if before is None:
                    continue
                st = self._state(ent)
                if st is None or st.state in _BAD:   # not reachable just now: the old value would be lost (Fronius over Modbus)
                    self._restore_owed(dev_id, d, ent, before, val, now, self.t("err_unreachable"), timedelta(0))
                    continue
                if not _same_value(st.state, val):
                    continue                         # changed meanwhile (by hand, the utility): theirs
                try:
                    if await self._step_start(dev_id, d, ent, before, st, now):
                        continue
                    await self._set_entity(ent, before)
                except SlowCall:                     # still on its way: checked in the next cycles
                    self._restore_owed(dev_id, d, ent, before, val, now, self.t("err_slow", s=CALL_TIMEOUT_S))
                except Exception as err:  # noqa: BLE001 - one failing setting must not keep the others (and the script) back
                    _LOGGER.warning("Restore of %s for %s failed: %s", ent, dev_id, err)
                    self._restore_owed(dev_id, d, ent, before, val, now, self._err(err))
        if d.get(D_OFF_SCRIPT):
            await self._off_script(dev_id, d, now)

    def _restore_owed(self, dev_id: str, d: dict[str, Any], ent: str, before: str, val: str, now: datetime, why: str,
                      wait: timedelta = RESTORE_RETRY, ask: bool = False) -> str:
        """Note a restore that did not happen (0.16.2): stored, so a restart goes on with it. Not reachable: tried as soon as it
        is back (`wait` 0); a failed or slow call: not again within a minute. `ask` (socket, review 2 A3): *Switch on again
        only while* is not known yet, the decision waits for it (at most RESTORE_ASK_MAX). Returns the line written to the log
        (the caller writes it nowhere else)."""
        due = {"value": str(before), "release": str(val), "since": now.isoformat(), "next": (now + wait).isoformat(),
               "told": now.isoformat()}
        name = d.get(D_NAME, dev_id)
        if ask:
            due["ask"] = True
            text = self.t("pc_sw_wait", name=name, min=int(RESTORE_ASK_MAX.total_seconds() // 60))
        else:
            text = self.t("restore_owed", name=name, entity=ent, value=self._word(before), err=why)
        self._restore_due.setdefault(dev_id, {})[ent] = due
        self._log(Action(dev_id, "log", None, text, False), False)
        return text

    @staticmethod
    def _give_up_after(d: dict[str, Any]) -> timedelta:
        """How long a failed restore is tried: 24 hours; a socket (review 2, A5) only as long as its lock could have lasted (its
        maximum time), so a machine never starts long after anyone expects it."""
        if d.get(D_KIND) == KIND_SWITCH:
            return timedelta(minutes=max(1.0, float(d.get(D_START_MAX) or 30)))
        return RESTORE_GIVE_UP

    @staticmethod
    def _hours(span: timedelta) -> str:
        """24 h, 30 min: how long a restore was tried (the log line of the give-up)."""
        minutes = int(round(span.total_seconds() / 60))
        return f"{minutes // 60} h" if minutes >= 60 and minutes % 60 == 0 else f"{minutes} min"

    def _word(self, value: Any) -> str:
        """A value for the log: "on"/"off" (a socket, a switch as setting) as words of the language (review 2, N2)."""
        v = str(value)
        return self.t("word_on") if v == "on" else self.t("word_off") if v == "off" else v

    async def _restore_step(self, now: datetime) -> None:
        """Each cycle (0.16.2): do the restores that failed. Only while the setting still holds the release value: another value
        is someone else's and stays. At most one try per minute, a failure in the log at most every 10 minutes; after 24 hours no
        further try, a repair asks to put it back by hand (it goes away by itself once the setting holds another value)."""
        for dev_id in list(self._restore_due):
            d = self.raw_devices.get(dev_id)
            if d is None:                               # device deleted: leave its settings alone
                self._restore_drop(dev_id, self._restore_due.pop(dev_id, None) or {}, tell=True)
                continue
            # set up anew meanwhile (another setting, *Restore previous values* off): the old setting is left alone (review A-N4)
            keep = {e for e, _v in self._lock_pairs(d)} if d.get(D_RESTORE_ORIG, True) else set()   # 0.16.2: a socket too
            script = d.get(D_OFF_SCRIPT) if self._has_release_script(d) else None   # 0.16.2: an owed script after taking back
            gone = {e: v for e, v in self._restore_due[dev_id].items()
                    if (e != script if isinstance(v, dict) and v.get("script") else e not in keep)}
            for e in gone:
                self._restore_due[dev_id].pop(e)
            self._restore_drop(dev_id, gone, tell=True)
            if not self._restore_due[dev_id]:
                self._restore_due.pop(dev_id, None)
                continue
            if self.executing and (dev_id in self.guard.interventions or dev_id in self.guard.precaution):
                continue                                # held again: its release took the old value over
            name = d.get(D_NAME, dev_id)
            owed = self._restore_due[dev_id]
            if d.get(D_KIND) == KIND_SWITCH and d.get(D_RESTORE):
                # 0.16.2, socket: only while *Switch on again only while* allows it. Review 2 A3: a release that waits for it to
                # be known decides once it is (off: stays off, as at the release) or after RESTORE_ASK_MAX (stays off)
                rst = self._state(d[D_RESTORE])
                known = rst is not None and rst.state not in _BAD
                for ent in [e for e, due in owed.items() if due.get("ask")]:
                    sst = self._state(ent)
                    if sst is not None and sst.state not in _BAD and not _same_value(sst.state, owed[ent]["release"]):
                        owed.pop(ent)                   # switched on meanwhile (by the user): theirs, nothing to decide
                    elif known and rst.state == "on":
                        owed[ent].pop("ask", None)
                    elif known or now - _parse_dt(owed[ent].get("since"), now) >= RESTORE_ASK_MAX:
                        owed.pop(ent)
                        self._log(Action(dev_id, "log", None, self.t("pc_sw_stays", name=name), False), False)
                if not owed:
                    self._restore_due.pop(dev_id, None)
                    continue
                if not known or rst.state != "on":
                    continue
            give_up = self._give_up_after(d)
            for ent in list(owed):
                due = owed[ent]
                if due.get("script"):
                    if await self._off_script_step(dev_id, d, ent, due, now):
                        owed.pop(ent)
                    continue
                st = self._state(ent)
                if st is None or st.state in _BAD:
                    pass                                # still not reachable: wait (the 24 hours below still count)
                elif not _same_value(st.state, due["release"]):
                    owed.pop(ent)
                    if due.get("gave_up"):
                        self._restore_repair(dev_id, ent, due, False)
                    elif not _same_value(st.state, due["value"]):
                        self._log(Action(dev_id, "log", None, self.t("restore_changed", name=name, entity=ent), False), False)
                    continue
                if due.get("gave_up"):
                    if (dev_id, ent) not in self._restore_shown:   # the repair again after a restart (it is not kept)
                        self._restore_shown.add((dev_id, ent))
                        self._restore_repair(dev_id, ent, due, True)
                    continue
                if now - _parse_dt(due.get("since"), now) >= give_up:
                    due["gave_up"] = True
                    self._restore_shown.add((dev_id, ent))
                    self._restore_repair(dev_id, ent, due, True)
                    self._log(Action(dev_id, "log", None, self.t("restore_give_up", name=name, entity=ent,
                                                                 value=self._word(due["value"]), cur=self._word(due["release"]),
                                                                 h=self._hours(give_up)), False), False)
                    continue
                if st is None or st.state in _BAD or now < _parse_dt(due.get("next"), now):
                    continue
                due["next"] = (now + RESTORE_RETRY).isoformat()
                try:
                    if not await self._step_start(dev_id, d, ent, due["value"], st):
                        await self._set_entity(ent, due["value"])
                except Exception as err:  # noqa: BLE001 - tried again later (a slow call too: checked by the next cycle)
                    if now - _parse_dt(due.get("told"), now - RESTORE_TELL) >= RESTORE_TELL:
                        due["told"] = now.isoformat()
                        self._log(Action(dev_id, "log", None, self.t("restore_retry_fail", name=name, entity=ent,
                                                                     err=self._err(err)), False), False)
                    continue
                owed.pop(ent)
                self._log(Action(dev_id, "log", None, self.t("restore_done", name=name, entity=ent, value=self._word(due["value"])),
                                 False), False, switched=True)
            if not owed:
                self._restore_due.pop(dev_id, None)

    def _restore_drop(self, dev_id: str, owed: dict[str, Any], tell: bool = False) -> None:
        """Open restores that are dropped without being done (a new release took them over, the device is gone): a repair
        shown for one of them goes too (review B1, 06.12.2026). `tell` (device deleted or set up anew, review 3 N2): an owed
        *Script after taking back* leaves a line, the battery stays as the script at release left it. Settings stay silent
        (review A-N4); taken over by a new release: nothing is lost, no line."""
        for ent, due in owed.items():
            if isinstance(due, dict) and due.get("gave_up"):
                self._restore_repair(dev_id, ent, due, False)
            self._restore_shown.discard((dev_id, ent))
            if tell and isinstance(due, dict) and due.get("script"):
                name = (self.raw_devices.get(dev_id) or {}).get(D_NAME) or due.get("name") or dev_id
                self._log(Action(dev_id, "log", None, self.t("off_script_dropped", name=name, entity=ent), False), False)

    def _restore_repair(self, dev_id: str, ent: str, due: dict[str, Any], on: bool) -> None:
        """The repair after 24 hours of failed restores (0.16.2); removed again once the setting holds another value."""
        from homeassistant.helpers import issue_registry as ir

        issue_id = f"restore_due_{self.entry.entry_id}_{dev_id}_{ent}".replace(".", "_")
        if not on:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        d = self.raw_devices.get(dev_id, {})
        span = self._give_up_after(d)
        ir.async_create_issue(self.hass, DOMAIN, issue_id, is_fixable=False, is_persistent=False, severity=ir.IssueSeverity.WARNING,
                              translation_key="restore_due", translation_placeholders={
                                  "name": str(d.get(D_NAME, dev_id)), "entity": ent, "current": self._word(due["release"]),
                                  "value": self._word(due["value"]), "span": self._hours(span)})

    def _log(self, a: Action, shadow: bool, switched: bool = False) -> None:
        now = dt_util.now()
        # `note`: a message of the guard (sensor back, hint), not a switch - the dashboard shows it as a notice (02.12.2026).
        # `switched`: the entry has kind "log" but tells a real write the coordinator did itself (battery step-wise raise and
        # return, battery reserve) - it stays "switched" (review 04.12.2026). An observed entry stays "observed".
        # Review 7 (K1): "limit cannot be held" (notify) and "command not carried out" (unconfirmed) switch nothing either.
        note = a.kind in ("log", "notify", "unconfirmed") and not switched and not shadow
        self.log = ([{"t": now.isoformat(timespec="seconds"), "text": a.text, "shadow": shadow, "note": note}] + self.log)[:LOG_KEEP]
        # 0.16.3: "limit cannot be held" (notify) and "command not carried out" (unconfirmed) switch nothing: no intervention in
        # the counts (week report, statistics class, advisor, explainer); an unconfirmed command has its own count `miss` (_run)
        if a.intervention and a.kind not in ("log", "notify", "unconfirmed"):
            day = self.counts.setdefault(now.strftime("%Y-%m-%d"), {"real": 0, "shadow": 0})
            day["shadow" if shadow else "real"] += 1
            for k in sorted(self.counts)[:-40]:
                del self.counts[k]
        _LOGGER.info("%s%s", "[observe] " if shadow else "", a.text)

    def _data(self) -> dict[str, Any]:
        return {
            "log": self.log,
            "counts": self.counts,
            "month_peak": self.month_peak,
            "months": self.months,
            "battery_orig": self._battery_orig,
            "ratchet": self._ratchet,
            **({"restore_due": self._restore_due} if self._restore_due else {}),   # 0.16.2: only while one is owed
            "evcc_orig": self._evcc_orig,
            # the name only for the line after a removal (review 6, K4); this store stays local, it is never sent
            "wallbox_dienst": {k: {**v.to_dict(), "name": str((self.raw_devices.get(k) or {}).get(D_NAME) or "")}
                               for k, v in getattr(self, "_svc", {}).items()},
            "plan_paused": self._plan_paused,
            "day_peaks": self.day_peaks,
            "weekly": self.weekly,
            "explanation": self.explanation,
            "ai_calls": self._ai_calls,
            "usage": self._usage,
            "reserve": self._reserve,
            "pause": self.pause.to_dict(),
            "reach": self.reach.to_dict(),
            "grid_drops": self.grid_drops,
            "src_reach": self.src_reach.to_dict(),
            "nachrichten": self._news,
            "last_quarter_kw": self.last_quarter_kw,
            "executing": self.executing,
            "interventions": self.guard.interventions if self.executing else {},
            "quarter": self.guard.quarter_state(),
            # precautionary lock (draft): only while one is held, so the store stays as before without it
            **({"precaution": self.guard.precaution} if self.executing and self.guard.precaution else {}),
            **({"precaution_day": day} if (day := self.guard.day_state()) else {}),   # daily limit, only with real locks
        }

    # ---------- for the entities ----------

    def log_entries(self, limit: int = 10, today_only: bool = False, notes: bool = False) -> list[tuple]:
        """The latest entries of the log as (stamp, text, observed): the dashboard graphic takes the `shadow` mark from here.
        With `notes` a fourth value says whether it was only a message of the guard (not a switch)."""
        today = dt_util.now().strftime("%Y-%m-%d")
        out = []
        for x in self.log:
            if today_only and not x["t"].startswith(today):
                continue
            t = dt_util.parse_datetime(x["t"])
            stamp = t.strftime("%H:%M:%S" if today_only else "%d.%m. %H:%M:%S") if t else x["t"]
            out.append((stamp, x["text"], bool(x.get("shadow"))) + ((bool(x["note"]) if "note" in x else is_note_text(x["text"]),) if notes else ()))
            if len(out) >= limit:
                break
        return out

    def log_lines(self, limit: int = 10, today_only: bool = False) -> list[str]:
        return [log_line(stamp, text, shadow, self.t.lang) for stamp, text, shadow in self.log_entries(limit, today_only)]

    def configuration(self) -> dict[str, Any]:
        """What is configured, for the status attribute, the dashboard and diagnostics."""
        devices = sorted(self.raw_devices.values(), key=lambda d: int(d.get("priority", 5)))
        return {
            "grid_power": self.cfg.get(CONF_GRID_POWER),
            "evcc_grid": bool(self.cfg.get(CONF_EVCC_URL)),
            "grid_energy": self.cfg.get(CONF_GRID_ENERGY),
            "condition": self.cfg.get(CONF_CONDITION),
            "lock": self.cfg.get(CONF_LOCK),
            "notify": self.cfg.get(CONF_NOTIFY),
            "devices": [{k: v for k, v in d.items() if k != D_ID and not is_secret(k)} for d in devices],   # never a password
        }

    def import_history(self, days: list[dict[str, Any]], months: list[dict[str, Any]]) -> dict[str, int]:
        """Seed the peaks from an earlier measurement (e.g. a spreadsheet or an older script). Only raises values:
        a day or month that already has a higher peak keeps it. Values from hourly data are lower bounds."""
        n_days = n_months = 0
        for d in days:
            date, kw = str(d.get("date", ""))[:10], float(d.get("kw", 0.0))
            if len(date) == 10 and kw > 0 and kw > float(self.day_peaks.get(date, {}).get("kw") or 0.0):
                self.day_peaks[date] = {"kw": round(kw, 3), "at": str(d.get("at") or "")}
                n_days += 1
        for k in sorted(self.day_peaks)[:-DAYS_KEEP]:
            del self.day_peaks[k]
        for m in months:
            month, kw = str(m.get("month", ""))[:7], float(m.get("peak_kw", 0.0))
            if len(month) == 7 and kw > 0:
                cur = self.months.setdefault(month, {"kw": 0.0, "ug": 0.0})
                if kw > float(cur.get("kw") or 0.0):
                    cur["kw"] = round(kw, 3)
                    n_months += 1
                cur["ug"] = max(float(cur.get("ug") or 0.0), float(cur["kw"]))
                if self.month_peak.get("month") == month and kw > float(self.month_peak.get("kw") or 0.0):
                    self.month_peak = {"month": month, "kw": round(kw, 3), "at": None}
        for k in sorted(self.months)[:-15]:
            del self.months[k]
        self._store.async_delay_save(self._data, 1)
        return {"days": n_days, "months": n_months}

    def today_quarters(self) -> list[list[Any]]:
        """Finished quarter hours of today as [HH:MM, kW] (for the phone view)."""
        today = dt_util.now().strftime("%Y-%m-%d")
        return [[str(r[0])[11:16], r[1]] for r in self.quarters if str(r[0]).startswith(today) and r[1] is not None]

    def recent_lines(self, limit: int = 6) -> list[str]:
        return self.log_lines(limit)

    def precaution_info(self) -> list[dict[str, Any]]:
        """Precautionary lock (0.15.1), per device of the kind *change a setting* that has a start power or measured starts:
        what is set, whether it is held now, and the measured start peak of the local log as a suggestion (never taken over).
        0.16.2: a switchable socket too, but only with a start power and without a suggestion (the peak of the first minutes is
        not the power that matters for a washing machine, it heats only later)."""
        out: list[dict[str, Any]] = []
        now = dt_util.now()
        for dev_id, d in self.raw_devices.items():
            kind = d.get(D_KIND)
            if kind not in (KIND_SETTING, KIND_SWITCH):   # extension point: other kinds once they can be locked in advance
                continue
            kw = float(d.get(D_START_KW) or 0.0)
            if kind == KIND_SWITCH and kw <= 0:
                continue
            try:
                sug = self.protokoll.start_peak(dev_id, now) if kind == KIND_SETTING else None
            except Exception:  # noqa: BLE001 - the local log must never break the status
                sug = None
            if kw <= 0 and sug is None:
                continue
            held = self.guard.precaution.get(dev_id)
            row = {
                "name": d.get(D_NAME, dev_id), "start_kw": kw or None,
                "locked": bool(held), "observed": bool(held and held.get("shadow")),
                "suggestion_kw": sug["kw"] if sug else None, "runs": sug["n"] if sug else 0,
                "suggestion": self.t("pc_suggest", kw=sug["kw"], n=sug["n"]) if sug else None,
            }
            if kw > 0:   # 0.16.2, for testers: today's locks (only with a start power; observed ones apart)
                today = self.guard.pc_day_info(dev_id, now) or {"n": 0, "min": 0.0, "longest_min": 0.0, "n_max": 0}
                row["today"] = today
                row["today_text"] = self.t("pc_today", n=today["n"], min=round(today["min"]), longest=round(today["longest_min"]))
                if (obs := self.guard.pc_day_info(dev_id, now, observed=True)) is not None:
                    row["today_observed"] = obs
            out.append(row)
        return out

    def paused_names(self) -> list[str]:
        """Wallboxes the guard has paused as the last measure (0.16.0, Beta): status attribute paused_by_guard and the dashboard, so
        a charge planner (Plugwhen) or the user sees why the car does not charge. Never in observe mode (nothing is really paused)."""
        if not self.executing:
            return []
        return [self.raw_devices[i].get(D_NAME, i) for i, iv in self.guard.interventions.items()
                if i in self.raw_devices and isinstance(iv, dict) and iv.get("paused")]

    def intervention_names(self) -> list[str]:
        return [self.raw_devices[i].get("name", i) for i in self.guard.interventions if i in self.raw_devices]
