"""Switches for the optional features. All default to ON; the last state is restored after a restart."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import WaechterEntry
from .entity import WaechterEntity


async def async_setup_entry(hass: HomeAssistant, entry: WaechterEntry, add: AddEntitiesCallback) -> None:
    w = entry.runtime_data
    add([
        FeatureSwitch(w, "paid_peak", "paid_peak", "mdi:cash-check"),
        FeatureSwitch(w, "notify_intervention", "notify_intervention", "mdi:bell-ring"),
        FeatureSwitch(w, "pause_coupled", "pause_coupled", "mdi:link-variant"),   # 0.16.1: only with Plugwhen it does something
        FeatureSwitch(w, "costs_enabled", "costs_enabled", "mdi:currency-eur"),
        FeatureSwitch(w, "forecast_enabled", "forecast_enabled", "mdi:chart-timeline-variant"),
        FeatureSwitch(w, "weather_enabled", "weather_enabled", "mdi:weather-partly-cloudy"),
        OffByDefaultSwitch(w, "predictive", "predictive", "mdi:crystal-ball"),
        OffByDefaultSwitch(w, "battery_reserve", "battery_reserve", "mdi:battery-lock"),
        ExecuteSwitch(w, "ai_explainer", "ai_explainer", "mdi:robot-outline"),
        OffByDefaultSwitch(w, "prewarn", "prewarn", "mdi:bell-alert-outline"),
        OffByDefaultSwitch(w, "forecast_smooth", "forecast_smooth", "mdi:chart-bell-curve-cumulative"),
        OffByDefaultSwitch(w, "saved_budget", "saved_budget", "mdi:timer-sand-complete"),   # 0.16.2, Beta
        FeatureSwitch(w, "weekly_report_enabled", "weekly_enabled", "mdi:calendar-week"),
        FeatureSwitch(w, "charge_plan_enabled", "plan_enabled", "mdi:ev-station"),
        ExecuteSwitch(w, "charge_plan_execute", "plan_execute", "mdi:play-circle-outline"),
        ShareSwitch(w, "share_usage", "share_usage", "mdi:chart-donut"),
        NewsSwitch(w),   # 0.16.2
        HintHiddenSwitch(w),   # 0.16.2: hide the switch-over hint
    ])


class FeatureSwitch(WaechterEntity, SwitchEntity, RestoreEntity):
    def __init__(self, w, key: str, attr: str, icon: str) -> None:
        super().__init__(w, key)
        self._attr = attr
        self._attr_icon = icon

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        setattr(self.waechter, self._attr, last is None or last.state != "off")  # default on

    @property
    def is_on(self) -> bool:
        return bool(getattr(self.waechter, self._attr))

    async def async_turn_on(self, **kwargs) -> None:
        setattr(self.waechter, self._attr, True)
        self.async_write_ha_state()
        await self.waechter.async_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        setattr(self.waechter, self._attr, False)
        self.async_write_ha_state()
        await self.waechter.async_refresh()


class OffByDefaultSwitch(FeatureSwitch):
    """An optional feature that is off until it is switched on; the last state is restored after a restart."""

    async def async_added_to_hass(self) -> None:
        await WaechterEntity.async_added_to_hass(self)
        last = await self.async_get_last_state()
        setattr(self.waechter, self._attr, last is not None and last.state == "on")


class ExecuteSwitch(FeatureSwitch):
    """Always OFF after a restart: carry out the charge plan (a plan that pauses charging must be switched on on
    purpose; turning it off lets the car charge normally again) and the AI explainer (it may cost money)."""

    async def async_added_to_hass(self) -> None:
        await WaechterEntity.async_added_to_hass(self)
        setattr(self.waechter, self._attr, False)


class ShareSwitch(FeatureSwitch):
    """The voluntary usage statistics: as chosen in the last step of the set-up (default off), afterwards the last state."""

    async def async_added_to_hass(self) -> None:
        await WaechterEntity.async_added_to_hass(self)
        last = await self.async_get_last_state()
        if last is not None:
            self.waechter.share_usage = last.state == "on"

    async def async_turn_on(self, **kwargs) -> None:
        """Switched on from 0.15 on (the card next to it says what the device check sends): that is the consent to it."""
        self.waechter.confirm_check(True)
        await super().async_turn_on(**kwargs)


class NewsSwitch(WaechterEntity, SwitchEntity, RestoreEntity):
    """*News* (0.16.2, default on, independent of *Share anonymous data*; nachrichten.py as in Plugwhen): on = the short
    texts of our server are fetched at most every 12 hours (a plain GET, nothing is sent) and the ones for this house shown on
    the dashboard; off = no fetch and the news gone at once. The texts stay out of the recorder."""

    _attr_icon = "mdi:newspaper-variant-outline"
    _unrecorded_attributes = frozenset({"news", "news_card"})

    def __init__(self, w) -> None:
        super().__init__(w, "news")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        self.waechter.news_on = last is None or last.state != "off"   # default on

    @property
    def is_on(self) -> bool:
        return bool(self.waechter.news_on)

    @property
    def extra_state_attributes(self) -> dict:
        return self.waechter.news_attributes()

    async def async_turn_on(self, **kwargs) -> None:
        self.waechter.set_news(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        self.waechter.set_news(False)
        self.async_write_ha_state()


class HintHiddenSwitch(OffByDefaultSwitch):
    """*Hide the switch-over hint* (0.16.2, wirkung.py, default off): hides the card on Today. It never changes the mode; the
    hint itself shows only in the mode *Observe*. A configuration switch (device page), on the card only while there is a hint."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, w) -> None:
        super().__init__(w, "hint_hidden", "hint_hidden", "mdi:eye-off-outline")
