"""Selects: operating mode (off / observe / active), strategy, a pause for some hours, and the day the advisor shows."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import WaechterEntry
from .const import CONF_STARTUP_MODE, MODE_OBSERVE, MODES, STARTUP_RESTORE
from .engine import STRATEGY_COMFORT, STRATEGY_ORDER
from .entity import WaechterEntity
from .pause import OPTIONS as PAUSE_OPTIONS


async def async_setup_entry(hass: HomeAssistant, entry: WaechterEntry, add: AddEntitiesCallback) -> None:
    w = entry.runtime_data
    add([ModeSelect(w), StrategySelect(w), PauseSelect(w), AdvisorDaySelect(w)])


NO_DAY = "–"


class AdvisorDaySelect(WaechterEntity, SelectEntity):
    """*Choose a day* (advisor, stage 1): one of the highest days of the last 90 days, shown in the card *Your day in detail*.
    Display only: it changes nothing at the guard and is not restored after a restart (then the highest day)."""

    _attr_icon = "mdi:calendar-search"

    def __init__(self, w) -> None:
        super().__init__(w, "advisor_day")

    def _days(self) -> list[dict]:
        try:
            return [o for o in self.waechter.advisor().get("days") or [] if o.get("label") and o.get("date")]
        except Exception:  # noqa: BLE001 - display only
            return []

    @property
    def options(self) -> list[str]:
        return [o["label"] for o in self._days()] or [NO_DAY]

    @property
    def current_option(self) -> str | None:
        try:
            day = (self.waechter.advisor().get("day") or {}).get("date")
        except Exception:  # noqa: BLE001 - display only
            day = None
        return next((o["label"] for o in self._days() if o["date"] == day), NO_DAY if not self._days() else None)

    async def async_select_option(self, option: str) -> None:
        day = next((o["date"] for o in self._days() if o["label"] == option), None)
        if day is None:
            return
        self.waechter.advisor_day = day   # only what the advisor shows, nothing at the guard
        self.waechter.advisor_changed()
        self.async_write_ha_state()


class ModeSelect(WaechterEntity, SelectEntity, RestoreEntity):
    _attr_options = MODES
    _attr_icon = "mdi:shield-sync"

    def __init__(self, w) -> None:
        super().__init__(w, "mode")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        startup = self.waechter.cfg.get(CONF_STARTUP_MODE, STARTUP_RESTORE)
        mode = MODE_OBSERVE
        if startup == STARTUP_RESTORE:
            last = await self.async_get_last_state()
            if last is not None and last.state in MODES:
                mode = last.state
        elif startup in MODES:
            mode = startup
        self.waechter.mode = mode
        self.waechter.check_observe_only()   # the start checked before the mode was back: a restart must not hide the hint

    @property
    def current_option(self) -> str:
        return self.waechter.mode

    async def async_select_option(self, option: str) -> None:
        await self.waechter.async_set_mode(option)
        self.async_write_ha_state()


class PauseSelect(WaechterEntity, SelectEntity):
    """*Pause* (0.16.1): the guard gives everything back and does not intervene for some hours, then works as before by itself.
    Not restored by the entity: the end of the pause is kept in the guard's store."""

    _attr_options = list(PAUSE_OPTIONS)
    _attr_icon = "mdi:pause-circle-outline"

    def __init__(self, w) -> None:
        super().__init__(w, "pause")

    @property
    def current_option(self) -> str:
        return self.waechter.pause.option

    @property
    def extra_state_attributes(self) -> dict:
        """The interface of the coupling with Plugwhen (0.16.1): end, time of the original input and source (hand or partner)."""
        p = self.waechter.pause
        return {"pause_until": p.until.isoformat() if p.until else None,
                "pause_set_at": p.set_at.isoformat() if p.set_at else None, "pause_source": p.source}

    async def async_select_option(self, option: str) -> None:
        await self.waechter.async_set_pause(option)
        self.async_write_ha_state()


class StrategySelect(WaechterEntity, SelectEntity, RestoreEntity):
    _attr_options = [STRATEGY_COMFORT, STRATEGY_ORDER]
    _attr_icon = "mdi:sort-variant"

    def __init__(self, w) -> None:
        super().__init__(w, "strategy")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state in self._attr_options:
            self.waechter.guard.strategy = last.state

    @property
    def current_option(self) -> str:
        return self.waechter.guard.strategy

    async def async_select_option(self, option: str) -> None:
        self.waechter.guard.strategy = option
        self.async_write_ha_state()
