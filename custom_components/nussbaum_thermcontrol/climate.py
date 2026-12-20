"""Climate entity per room: current temperature and target setpoint."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import OperatingMode, RoomKey, ThermControlError
from .const import DEFAULT_MAX_TEMP, DEFAULT_MIN_TEMP, DOMAIN, TEMP_STEP
from .coordinator import ThermControlConfigEntry, ThermControlCoordinator
from .entity import ThermControlRoomEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermControlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        ThermControlClimate(coordinator, room_key) for room_key in coordinator.data.rooms
    )


_HVAC_BY_MODE = {
    OperatingMode.HEATING: HVACMode.HEAT,
    OperatingMode.COOLING: HVACMode.COOL,
    OperatingMode.STANDBY: HVACMode.OFF,
}


class ThermControlClimate(ThermControlRoomEntity, ClimateEntity):
    """Floor-heating/-cooling room.

    With the profile mode "manual" the setpoint stays as set from Home Assistant;
    otherwise the station's own weekly profile overwrites it at its next switching time.

    Heating/cooling/standby is global per base station, so it is switched with
    the base station's select entity; the room only reports the current mode.
    """

    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_target_temperature_step = TEMP_STEP
    _attr_min_temp = DEFAULT_MIN_TEMP
    _attr_max_temp = DEFAULT_MAX_TEMP

    def __init__(self, coordinator: ThermControlCoordinator, room_key: RoomKey) -> None:
        super().__init__(coordinator, room_key)
        self._attr_unique_id = f"{self._uid_prefix}_climate"

    @property
    def native_current_temperature(self) -> float | None:
        return self.room.current_temperature if self.room else None

    @property
    def native_target_temperature(self) -> float | None:
        return self.room.target_temperature if self.room else None

    @property
    def hvac_mode(self) -> HVACMode:
        return _HVAC_BY_MODE[self.coordinator.data.settings.operating_mode]

    @property
    def hvac_modes(self) -> list[HVACMode]:
        return [self.hvac_mode]

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Mode is global per base station; use its operating-mode select."""
        if hvac_mode != self.hvac_mode:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="mode_is_global"
            )

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None or self.room is None:
            return
        try:
            await self.coordinator.client.set_target_temperature(
                self.room.base_station, self.room.id, float(temperature)
            )
        except ThermControlError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.coordinator.async_request_refresh()
