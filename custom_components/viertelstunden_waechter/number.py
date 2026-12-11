"""Numbers: limit and safety margin in kW, the prices, and the trial limit of the advisor."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode, RestoreNumber
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WaechterEntry
from .const import LIMIT_MAX_KW
from .entity import WaechterEntity


async def async_setup_entry(hass: HomeAssistant, entry: WaechterEntry, add: AddEntitiesCallback) -> None:
    w = entry.runtime_data
    add([
        KwNumber(w, "limit", "limit_kw", 1.0, LIMIT_MAX_KW),
        KwNumber(w, "margin", "margin_kw", 0.0, 5.0),
        PriceNumber(w, "price_low", "price_low", 0.0, 5000.0, f"{w.hass.config.currency}/kW/a", 0.01),
        PriceNumber(w, "price_high", "price_high", 0.0, 5000.0, f"{w.hass.config.currency}/kW/a", 0.01),
        PriceNumber(w, "price_threshold", "price_threshold", 1.0, 100.0, "kW", 0.1),
        AdvisorLimitNumber(w),
    ])


class AdvisorLimitNumber(WaechterEntity, NumberEntity):
    """*Test a limit* (advisor, stage 1): a what-if value for the graphic of the advisor. It is NOT the limit: the guard never
    reads it, the real limit stays as it is. Until it is moved it shows the set limit; after a restart it is the set limit again
    (not restored on purpose)."""

    _attr_mode = NumberMode.BOX
    _attr_native_step = 0.5
    _attr_native_min_value = 1.0
    _attr_native_max_value = LIMIT_MAX_KW
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_icon = "mdi:flask-outline"

    def __init__(self, w) -> None:
        super().__init__(w, "advisor_limit")

    @property
    def native_value(self) -> float:
        w = self.waechter
        return w.advisor_limit_kw if w.advisor_limit_kw is not None else w.limit_kw

    async def async_set_native_value(self, value: float) -> None:
        self.waechter.advisor_limit_kw = float(value)   # only the trial value of the advisor, never limit_kw
        self.waechter.advisor_changed()
        self.async_write_ha_state()


class PriceNumber(WaechterEntity, RestoreNumber):
    """Tariff prices (EUR per kW and year) and the threshold between the two prices."""

    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:currency-eur"

    def __init__(self, w, key: str, attr: str, lo: float, hi: float, unit: str, step: float) -> None:
        super().__init__(w, key)
        self._attr = attr
        self._attr_native_min_value = lo
        self._attr_native_max_value = hi
        self._attr_native_unit_of_measurement = unit
        self._attr_native_step = step

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            setattr(self.waechter, self._attr, float(last.native_value))

    @property
    def native_value(self) -> float:
        return getattr(self.waechter, self._attr)

    async def async_set_native_value(self, value: float) -> None:
        setattr(self.waechter, self._attr, float(value))
        self.async_write_ha_state()
        await self.waechter.async_refresh()


class KwNumber(WaechterEntity, RestoreNumber):
    _attr_mode = NumberMode.BOX
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_device_class = NumberDeviceClass.POWER

    def __init__(self, w, key: str, attr: str, lo: float, hi: float) -> None:
        super().__init__(w, key)
        self._attr = attr
        self._attr_native_min_value = lo
        self._attr_native_max_value = hi

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            setattr(self.waechter, self._attr, float(last.native_value))

    @property
    def native_value(self) -> float:
        return getattr(self.waechter, self._attr)

    async def async_set_native_value(self, value: float) -> None:
        setattr(self.waechter, self._attr, float(value))
        self.async_write_ha_state()
