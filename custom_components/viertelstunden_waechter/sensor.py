"""Sensors: status, running quarter hour, last quarter hour, month peak, interventions."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import WaechterEntry
from . import dashboard_bilder as bilder
from .const import CHART_SCHEME_DEFAULT, CONF_CHART_SCHEME, STATUS_OPTIONS
from .entity import WaechterEntity

_LOGGER = logging.getLogger(__name__)
CHART_ATTRS = frozenset({"chart", "chart_alt"})
_WARNED: set[str] = set()   # graphics whose failure was logged as a warning (once; afterwards debug, the sensors run every 20 s)


def _chart_failed(name: str) -> None:
    if name in _WARNED:
        _LOGGER.debug("Graphic %s of the dashboard could not be drawn", name, exc_info=True)
        return
    _WARNED.add(name)
    _LOGGER.warning("Graphic %s of the dashboard could not be drawn; the card is shown without it (logged once)", name,
                    exc_info=True)


class ChartMixin:
    """The graphic of the dashboard as the attributes `chart` (SVG) and `chart_alt` (its numbers as text); not recorded.
    Drawn again only when its numbers change (the sensors are written every 20 s); a graphic that fails is left out, never
    the sensor. `make` gathers the numbers inside the guard as well (a failing number leaves out the graphic only)."""

    def _chart(self, name: str, fn, *args, prefix: str = "chart", make=None) -> dict[str, Any]:
        if make is not None:
            try:
                args = tuple(make())
            except Exception:  # noqa: BLE001 - display only
                _chart_failed(name)
                return {prefix: None, f"{prefix}_alt": None}
        scheme = self._chart_scheme
        key = repr((scheme, args))
        cache = self.__dict__.setdefault("_charts", {})
        if name not in cache or cache[name][0] != key:
            try:
                with bilder.ui.im_farbschema(scheme):   # the option "Colour scheme of the graphics", only while drawing
                    svg, alt = fn(*args)
            except Exception:  # noqa: BLE001 - display only
                _chart_failed(name)
                svg, alt = None, None
            cache[name] = (key, {prefix: svg, f"{prefix}_alt": alt})
        return cache[name][1]

    @property
    def _chart_scheme(self) -> str:
        cfg = getattr(self.waechter, "cfg", None)
        return (cfg.get(CONF_CHART_SCHEME) if isinstance(cfg, dict) else None) or CHART_SCHEME_DEFAULT

    @property
    def _lang(self) -> str:
        return self.waechter.hass.config.language or "en"


async def async_setup_entry(hass: HomeAssistant, entry: WaechterEntry, add: AddEntitiesCallback) -> None:
    w = entry.runtime_data
    add([
        StatusSensor(w),
        ValueSensor(w, "quarter_energy", "quarter_energy_kwh", UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY, 3),
        QuarterForecastSensor(w, "forecast", "forecast_kw", UnitOfPower.KILO_WATT, SensorDeviceClass.POWER, 2),
        ValueSensor(w, "allowed", "allowed_kw", UnitOfPower.KILO_WATT, SensorDeviceClass.POWER, 2),
        ValueSensor(w, "saved_now", "saved_kw", UnitOfPower.KILO_WATT, SensorDeviceClass.POWER, 2),
        CostSensor(w, "cost_month", "cost"),
        CostSensor(w, "cost_without", "cost_without"),
        CostSensor(w, "savings_month", "saving"),
        SavingsYearSensor(w),
        ChargePlanSensor(w),
        ForecastNowSensor(w),
        ForecastPeakSensor(w),
        NextRiskSensor(w),
        LastQuarterSensor(w),
        TodayPeakSensor(w),
        MonthPeakSensor(w),
        InterventionsTodaySensor(w),
        WeeklyReportSensor(w),
        ExplanationSensor(w),
        DeviceCheckSensor(w),
        AdvisorSensor(w),
        SwitchHintSensor(w),   # 0.16.2
    ])


ADVISOR_CHARTS = ("clock_chart", "limit_chart", "day_chart", "fleet_chart")


class AdvisorSensor(ChartMixin, WaechterEntity, SensorEntity):
    """Spitzen-Berater (stage 1, berater.py): the state is the number of pieces of advice; the attributes hold them and the
    graphics (advice tiles, peak clock, limit test, the chosen day, fleet comparison). Nothing of it is recorded. It only reads:
    it never changes a setting and never takes part in the control."""

    _unrecorded_attributes = (frozenset({"advice", "pattern", "interventions", "limit_test", "day", "days", "fleet", "status"})
                              | CHART_ATTRS | frozenset(a + s for a in ADVISOR_CHARTS for s in ("", "_alt")))
    _attr_icon = "mdi:lightbulb-on-outline"

    def __init__(self, w) -> None:
        super().__init__(w, "advisor")

    def _result(self) -> dict[str, Any]:
        try:
            r = self.waechter.advisor()
        except Exception:  # noqa: BLE001 - display only: a failing advisor leaves the sensor empty, never the guard
            _chart_failed("advisor")
            return {}
        return r if isinstance(r, dict) else {}

    @property
    def native_value(self) -> int:
        return len(self._result().get("advice") or [])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        r, lang = self._result(), self._lang
        lt = {k: v for k, v in (r.get("limit_test") or {}).items() if k != "series"}   # the bars are in the graphic
        day = {k: v for k, v in (r.get("day") or {}).items() if k != "quarters"} if r.get("day") else None
        currency = getattr(self.waechter.hass.config, "currency", "EUR")
        return {
            "advice": r.get("advice") or [], "status": r.get("status") or [], "pattern": r.get("pattern"),
            "interventions": r.get("interventions"), "limit_test": lt or None, "days": [o.get("label") for o in r.get("days") or []],
            "day": day, "fleet": r.get("fleet"),
            **self._chart("advice", bilder.ratschlaege, r.get("advice"), r.get("status"), lang),
            **self._chart("clock", bilder.spitzen_uhr, r.get("pattern"), lang, prefix="clock_chart"),
            **self._chart("limit", bilder.grenze_test, r.get("limit_test"), lang, currency, prefix="limit_chart"),
            **self._chart("day", bilder.tag_im_detail, r.get("day"), lang, prefix="day_chart"),
            **self._chart("fleet", bilder.flotte, r.get("fleet"), lang, prefix="fleet_chart"),
        }


class DeviceCheckSensor(ChartMixin, WaechterEntity, SensorEntity):
    """Device check (0.15): ok / hint / warning / learning / no check / sharing off; per device what was found."""

    _unrecorded_attributes = frozenset({"devices", "checked_at", "car_battery", "today_chart", "today_chart_alt"}) | CHART_ATTRS
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["ok", "hint", "warn", "learning", "none", "sharing_off", "confirm"]
    _attr_icon = "mdi:stethoscope"

    def __init__(self, w) -> None:
        super().__init__(w, "device_check")

    @property
    def native_value(self) -> str:
        return self.waechter.check_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self.waechter
        devices = w.check_devices()
        state_ok = w.check_state() not in ("sharing_off", "confirm")
        shown = state_ok   # also before the first server answer: the set-up sources and drop-out warnings are local (user 03.12.2026)
        # the car battery from Plugwhen (autoakku.py) is part of the device check, so only with *Share anonymous data* (user 03.12.2026:
        # "the device check only if data is shared"); local, never part of the check request
        cars = _cars(w) if state_ok else []
        return {"checked_at": w.check.checked_at, "devices": devices, "car_battery": cars,
                **self._chart("check", bilder.geraete, devices if shown else [], self._lang, cars),
                # the small one for the tab Today (drawn again only when the numbers change)
                **self._chart("check_today", bilder.geraete_heute, devices if shown else [], self._lang, cars, prefix="today_chart")}


def _cars(w) -> list[dict[str, Any]]:
    """The car battery rows of the guard, [] without Plugwhen or when reading them fails (the device check stays as it was)."""
    rows = getattr(w, "car_battery_rows", None)
    if not callable(rows):
        return []
    try:
        out = rows()
    except Exception:  # noqa: BLE001 - display only
        _chart_failed("car_battery")
        return []
    return out if isinstance(out, list) else []


def _reserve_plan(w, now) -> dict[str, Any]:
    """The reserve per quarter hour for Plugwhen, {} for a guard without it or when working it out fails (the status stays)."""
    attrs = getattr(w, "reserve_plan_attrs", None)
    if not callable(attrs):
        return {}
    try:
        out = attrs(now)
    except Exception:  # noqa: BLE001 - display only
        _chart_failed("reserve_plan")
        return {}
    return out if isinstance(out, dict) else {}


HINT_STATES = {"aktiv_vorschlag": "suggest_active", "kein_geraet": "no_device"}


class SwitchHintSensor(WaechterEntity, SensorEntity):
    """Switch-over hint (0.16.2, wirkung.py), only in the mode *Observe*: `suggest_active` (a device, from 3 days observed and at
    least 1 quarter hour in the last 7 days in which the guard would have intervened; attributes `quarters`, `max_over_kw`,
    `days`), `no_device` (no device set up) or `none`. Local only; the guard never switches to *Active* by itself."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["none", *HINT_STATES.values()]
    _attr_icon = "mdi:lightbulb-on-outline"

    def __init__(self, w) -> None:
        super().__init__(w, "switch_hint")

    def _hint(self) -> dict[str, Any] | None:
        try:
            return self.waechter.switch_hint(dt_util.now())
        except Exception:  # noqa: BLE001 - display only
            _chart_failed("switch_hint")
            return None

    @property
    def native_value(self) -> str:
        h = self._hint()
        return HINT_STATES.get((h or {}).get("fall"), "none")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        h = self._hint() or {}
        if h.get("fall") == "kein_geraet":   # review 4: all devices on *Observe only*, a car planner (Plugwhen) chosen
            return {**({"all_observe_only": True} if h.get("nur_beobachten") else {}), **({"planner": True} if h.get("planer") else {})}
        if h.get("fall") != "aktiv_vorschlag":
            return {}
        return {"quarters": h.get("viertel"), "max_over_kw": h.get("max_ueber_kw"), "days": h.get("tage")}


class StatusSensor(WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"profile", "hours", "hours_house", "windows", "days", "months", "peaks_by_day", "today", "recent", "configuration", "text", "precaution", "limit_note", "notify_hint", "pause_until", "pause_remaining_min", "unreachable", "pause_linked", "reserve_plan", "reserve_plan_computed_at"})
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUS_OPTIONS
    _attr_icon = "mdi:shield-half-full"

    def __init__(self, w) -> None:
        super().__init__(w, "status")

    @property
    def native_value(self) -> str:
        return self.waechter.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self.waechter
        now = dt_util.now()
        return {
            "mode": w.mode,
            # 0.16.1: a running pause and the devices without a state for a while (only while there is one)
            **({"pause_until": w.pause.until.isoformat(), "pause_remaining_min": w.pause.remaining_min(now)}
               if w.pause.active(now) else {}),
            # 0.16.1: the same pause in Plugwhen (coupled, Plugwhen there), for the line on the dashboard
            **({"pause_linked": True} if w.pause.active(now) and w.pause_linked() else {}),
            **({"unreachable": u} if (u := w.reach.names()) else {}),
            "interventions": w.intervention_names(),
            # 0.16.0 (Beta): wallboxes paused by the guard as the last measure (only while there is one), for Plugwhen and the dashboard
            **({"paused_by_guard": pz} if (pz := w.paused_names()) else {}),
            "recent": w.log_lines(10),
            "today": w.log_lines(50, today_only=True),
            "room_kw": w.guard.values.get("room_kw"),
            # 0.16.2 (Beta): only with the switch *Use the saved budget of the quarter hour* on
            **({"budget_extra_kw": w.guard.values.get("budget_extra_kw")} if getattr(w, "saved_budget", False) else {}),
            "forecast_reserve_kw": w.guard.values.get("reserve_kw"),
            "target_kw": w.guard.values.get("target_kw"),
            **w.limit_info(now),   # 0.16.0: limit_kw, effective_limit_kw, limit_note (a sentence when they differ)
            "notify_hint": w.notify_hint(),   # 0.16.0: message switch on, but no notify service entered
            "grid_age_s": w.grid_age,
            "grid_stale": w.grid_stale,
            "grid_source": w.grid_source,
            "grid_evcc_kw": w.grid_evcc_kw,
            "sources_differ": w.sources_differ,
            "wallbox_twice": w.wallbox_twice,
            "configuration": w.configuration(),
            # precautionary lock (draft): only when a setting device or (0.16.2) a switchable socket has a start power
            **({"precaution": pc} if (pc := w.precaution_info()) else {}),
            # Unreleased, for Plugwhen: predictive, paused, reserve_plan, reserve_plan_computed_at (display only)
            **_reserve_plan(w, now),
        }


class ExplanationSensor(WaechterEntity, SensorEntity):
    """The explanation of the day (AI explainer, or a plain sentence on a day without interventions)."""

    _unrecorded_attributes = frozenset({"text"})
    _attr_icon = "mdi:robot-outline"

    def __init__(self, w) -> None:
        super().__init__(w, "ai_explanation")

    @property
    def native_value(self) -> str | None:
        return self.waechter.explanation.get("date")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        keep = ("text", "source", "entity", "created", "error")
        return {k: v for k, v in self.waechter.explanation.items() if k in keep}


class WeeklyReportSensor(ChartMixin, WaechterEntity, SensorEntity):
    """The last weekly report: the state is the week, the attribute `text` the message."""

    _unrecorded_attributes = frozenset({"text"}) | CHART_ATTRS
    _attr_icon = "mdi:calendar-week"

    def __init__(self, w) -> None:
        super().__init__(w, "weekly_report")

    @property
    def native_value(self) -> str | None:
        return self.waechter.weekly.get("week")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        keep = ("text", "peak_kw", "peak_day", "days_over", "days_with_data", "interventions", "observed", "unconfirmed", "sent", "partial")
        out = {k: v for k, v in self.waechter.weekly.items() if k in keep}
        return {**out, **self._chart("week", bilder.wochenbericht, {**out, "week": self.waechter.weekly.get("week")}, self._lang)}


class ValueSensor(WaechterEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, w, key: str, value_key: str, unit: str, device_class, digits: int) -> None:
        super().__init__(w, key)
        self._value_key = value_key
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_suggested_display_precision = digits
        if device_class == SensorDeviceClass.ENERGY:
            self._attr_state_class = SensorStateClass.TOTAL  # restarts every quarter hour

    @property
    def native_value(self) -> float | None:
        return self.waechter.guard.values.get(self._value_key)

    @property
    def last_reset(self):
        return self.waechter.guard.values.get("quarter") if self._value_key == "quarter_energy_kwh" else None


class QuarterForecastSensor(ChartMixin, ValueSensor):
    """Quarter-hour forecast: the projection of the guard, or with the display option *smooth at the quarter start* (0.15.1)
    the smoothed value; then the attribute `projection_kw` keeps the projection itself. The graphic: this value against the
    target and the effective limit."""

    # 0.16.2: the largest running load changes every cycle (display only, not worth a row in the database)
    _unrecorded_attributes = CHART_ATTRS | frozenset({"largest_load_name", "largest_load_kw"})

    @property
    def native_value(self) -> float | None:
        return self.waechter.forecast_shown()

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        w = self.waechter
        out = self._chart("now", bilder.jetzt, make=lambda: (w.forecast_shown(), w.guard.values.get("target_kw"),
                                                             round(w.effective_limit(dt_util.now()), 3), self._lang))
        # 0.16.2: the device of the guard with the highest power now, for one line on the forecast card (only while there is one)
        ll = getattr(w, "largest_load", None)
        if ll:
            out = {**out, "largest_load_name": ll["name"], "largest_load_kw": ll["kw"]}
        if not w.forecast_smooth:
            return out
        return {"projection_kw": w.guard.values.get("forecast_kw"), **out}


PLAN_STATES = ["off", "no_vehicle", "no_data", "no_departure", "not_needed", "planned", "infeasible"]


class ChargePlanSensor(WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"profile", "hours", "hours_house", "windows", "days", "months", "peaks_by_day", "today", "recent", "configuration", "text"})
    """Charge plan for the car: when to charge so that the car is ready at departure."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = PLAN_STATES
    _attr_icon = "mdi:ev-station"

    def __init__(self, w) -> None:
        super().__init__(w, "charge_plan")

    @property
    def native_value(self) -> str:
        return self.waechter.plan.get("status", "no_vehicle")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self.waechter
        p = w.plan
        german = (w.hass.config.language or "").startswith("de")

        def iso(x):
            return x.isoformat() if x is not None else None

        windows = [{"start": iso(x["start"]), "end": iso(x["end"]), "energy_kwh": x["energy_kwh"],
                    "solar_kwh": x["solar_kwh"], "peak_kw": x["peak_kw"]} for x in p.get("windows", [])]
        text = [f"{x['start'].strftime('%H:%M')}–{x['end'].strftime('%H:%M')} · {x['energy_kwh']:.1f} kWh"
                + (f" (☀ {x['solar_kwh']:.1f})" if x["solar_kwh"] > 0.05 else "") for x in p.get("windows", [])]
        hint = None
        if p.get("status") in ("planned", "infeasible", "not_needed") and not p.get("solar_used"):
            hint = ("Keine Solarprognose gefunden (Energie-Dashboard, Solarproduktion, Prognose): Geplant wird nur nach dem erwarteten Netzbezug."
                    if german else "No solar forecast found (Energy dashboard, solar production, forecast): the plan only uses the expected grid import.")
        return {
            "windows": windows, "text": text, "needed_kwh": p.get("needed_kwh"), "planned_kwh": p.get("planned_kwh"),
            "solar_kwh": p.get("solar_kwh"), "grid_kwh": p.get("grid_kwh"), "shortfall_kwh": p.get("shortfall_kwh"),
            "ready_at": iso(p.get("ready_at")), "latest_start": iso(p.get("latest_start")), "departure": iso(p.get("departure")),
            "soc": p.get("soc"), "target_soc": p.get("target_soc"), "solar_used": p.get("solar_used"),
            "executing": w.plan_execute, "paused_by_plan": w._plan_paused, "hint": hint,
        }


class ForecastNowSensor(ChartMixin, WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"profile", "hours", "hours_house", "windows", "days", "months", "peaks_by_day", "today", "recent", "configuration", "text",
                                        "weather_chart", "weather_chart_alt"}) | CHART_ATTRS
    """Typical grid import for the running quarter hour, learned from the same weekday and time of day."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:chart-timeline-variant"

    def __init__(self, w) -> None:
        super().__init__(w, "forecast_now")

    @property
    def native_value(self) -> float | None:
        return (self.waechter.forecast.get("now") or {}).get("typical")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        f = self.waechter.forecast
        now = f.get("now") or {}
        return {"high_kw": now.get("high"), "samples_here": now.get("n"), "samples_total": f.get("samples"),
                "learned_slots": f.get("slots"), "history_read": self.waechter._bootstrapped,
                "profile": f.get("profile", []), "weather": f.get("weather", {}), "car_plan": f.get("car_plan", {}),
                "protocol_days": self.waechter.protokoll.days_count(),
                **self._chart("profile", bilder.profil, f.get("profile", []), f.get("target"), self._lang),
                **self._chart("weather", bilder.wetter, f.get("weather", {}), self._lang, prefix="weather_chart")}


class ForecastPeakSensor(ChartMixin, WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"profile", "hours", "hours_house", "windows", "days", "months", "peaks_by_day", "today", "recent", "configuration", "text"}) | CHART_ATTRS
    """Highest expected quarter hour in the next 24 hours; attributes: risk windows and hourly series."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:chart-bell-curve"

    def __init__(self, w) -> None:
        super().__init__(w, "forecast_peak")

    @property
    def native_value(self) -> float | None:
        return self.waechter.forecast.get("peak")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        f = self.waechter.forecast
        hours = [{"t": x["t"].isoformat(), "typical": x["typical"], "high": x["high"]} for x in f.get("hours", [])]
        return {
            **self._chart("forecast", bilder.prognose, hours, f.get("target"), self._lang),
            "target_kw": f.get("target"),
            "windows": [{"start": x["start"].isoformat(), "end": x["end"].isoformat(),
                         "high_kw": x["high_kw"], "typical_kw": x["typical_kw"]} for x in f.get("windows", [])],
            "hours": hours,
            "hours_house": [{"t": x["t"].isoformat(), "typical": x["typical"], "high": x["high"]} for x in f.get("hours_house", [])],
        }


class NextRiskSensor(WaechterEntity, SensorEntity):
    """Start of the next (or running) window in which a peak is to be expected."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:alert-circle-outline"

    def __init__(self, w) -> None:
        super().__init__(w, "next_risk")

    def _window(self):
        windows = self.waechter.forecast.get("windows") or []
        return windows[0] if windows else None

    @property
    def native_value(self):
        w = self._window()
        return w["start"] if w else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self._window()
        return {"until": w["end"].isoformat(), "high_kw": w["high_kw"], "typical_kw": w["typical_kw"]} if w else {}

class CostSensor(WaechterEntity, SensorEntity):
    """Cost of this month's peak with the guard, without it (estimate) or the difference. Needs the prices."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, w, key: str, field: str) -> None:
        super().__init__(w, key)
        self._field = field
        self._attr_native_unit_of_measurement = w.hass.config.currency

    @property
    def native_value(self) -> float | None:
        return self.waechter.month_costs(dt_util.now().strftime("%Y-%m"))[self._field]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.waechter.month_costs(dt_util.now().strftime("%Y-%m"))
        return {"peak_kw": c["peak"], "peak_without_kw": c["peak_without"], "prices_set": self.waechter.prices_set}


class SavingsYearSensor(WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"profile", "hours", "hours_house", "windows", "days", "months", "peaks_by_day", "today", "recent", "configuration", "text"})
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:piggy-bank"

    def __init__(self, w) -> None:
        super().__init__(w, "savings_year")
        self._attr_native_unit_of_measurement = w.hass.config.currency

    @property
    def native_value(self) -> float | None:
        return self.waechter.year_saving(dt_util.now().strftime("%Y"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self.waechter
        year = dt_util.now().strftime("%Y")
        return {"months": {m: w.month_costs(m)["saving"] for m in sorted(w.months) if m.startswith(year)}}


class LastQuarterSensor(ChartMixin, WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"today_quarters"}) | CHART_ATTRS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_suggested_display_precision = 2

    def __init__(self, w) -> None:
        super().__init__(w, "last_quarter")

    @property
    def native_value(self) -> float | None:
        return self.waechter.last_quarter_kw

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self.waechter
        qs = w.today_quarters()

        def numbers() -> tuple:
            now = dt_util.now()
            mp = w.month_peak or {}
            month = mp.get("kw") if mp.get("month") == now.strftime("%Y-%m") else None
            today = w.day_peaks.get(now.strftime("%Y-%m-%d"), {}).get("kw")
            ivs = int(w.counts.get(now.strftime("%Y-%m-%d"), {}).get("real", 0))
            return qs, round(w.effective_limit(now), 3), self._lang, today, month, ivs

        return {"today_quarters": qs, **self._chart("quarters", bilder.viertelstunden, make=numbers)}


class TodayPeakSensor(ChartMixin, WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"profile", "hours", "hours_house", "windows", "days", "months", "peaks_by_day", "today", "recent", "configuration", "text"}) | CHART_ATTRS
    """Highest quarter hour today; attribute `days` lists the peaks of the last 31 days (for a table or chart)."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:calendar-today"

    def __init__(self, w) -> None:
        super().__init__(w, "today_peak")

    @property
    def native_value(self) -> float:
        return float(self.waechter.day_peaks.get(dt_util.now().strftime("%Y-%m-%d"), {}).get("kw") or 0.0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self.waechter
        days = [{"date": d, **w.day_peaks[d]} for d in sorted(w.day_peaks, reverse=True)[:31]]
        peaks = {d: v["kw"] for d, v in w.day_peaks.items()}
        return {"days": days, "days_over_limit": sum(1 for x in days if x["kw"] > w.limit_kw), "peaks_by_day": peaks,
                # against the effective limit, like the quarter hours and the top of the dashboard (review 28.11.2026)
                **self._chart("daily", bilder.tagesspitzen, make=lambda: (
                    peaks, round(w.effective_limit(dt_util.now()), 3), dt_util.now().date(), self._lang))}


class MonthPeakSensor(ChartMixin, WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"profile", "hours", "hours_house", "windows", "days", "months", "peaks_by_day", "today", "recent", "configuration", "text"}) | CHART_ATTRS
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:chart-bell-curve-cumulative"

    def __init__(self, w) -> None:
        super().__init__(w, "month_peak")

    @property
    def native_value(self) -> float | None:
        mp = self.waechter.month_peak
        if not mp or mp.get("month") != dt_util.now().strftime("%Y-%m"):
            return 0.0 if mp else None
        return mp.get("kw")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self.waechter
        months = []
        for m in sorted(w.months)[-12:]:
            c = w.month_costs(m)
            months.append({"month": m, "peak_kw": c["peak"], "peak_without_kw": c["peak_without"], "cost": c["cost"],
                           "cost_without": c["cost_without"], "saving": c["saving"]})
        return {"month": w.month_peak.get("month"), "quarter_start": w.month_peak.get("at"), "months": months,
                **self._chart("months", bilder.monate, make=lambda: (months, round(w.effective_limit(dt_util.now()), 3), self._lang))}


class InterventionsTodaySensor(ChartMixin, WaechterEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"profile", "hours", "hours_house", "windows", "days", "months", "peaks_by_day", "today", "recent", "configuration", "text"}) | CHART_ATTRS
    _attr_icon = "mdi:counter"

    def __init__(self, w) -> None:
        super().__init__(w, "interventions_today")

    @property
    def native_value(self) -> int:
        day = self.waechter.counts.get(dt_util.now().strftime("%Y-%m-%d"), {})
        return int(day.get("real", 0))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self.waechter
        day = w.counts.get(dt_util.now().strftime("%Y-%m-%d"), {})
        days = [{"date": d, "real": int(w.counts[d].get("real", 0)), "observed": int(w.counts[d].get("shadow", 0))}
                for d in sorted(w.counts, reverse=True)[:14]]
        return {"observed": int(day.get("shadow", 0)), "days": days,
                **self._chart("interventions", bilder.eingriffe, w.log_entries(6, today_only=True, notes=True), self._lang)}
