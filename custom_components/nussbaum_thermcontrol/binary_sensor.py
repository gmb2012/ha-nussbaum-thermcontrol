"""Problems reported by the base station and weak thermostat batteries."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import WEAK_BATTERY_CODES, RoomKey
from .coordinator import ThermControlConfigEntry, ThermControlCoordinator
from .entity import ThermControlRoomEntity, ThermControlStationEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermControlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            ProblemSensor(coordinator),
            *(WeakBatterySensor(coordinator, room_key) for room_key in coordinator.data.rooms),
        ]
    )


class ProblemSensor(ThermControlStationEntity, BinarySensorEntity):
    """On while the base station lists at least one error."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ThermControlCoordinator) -> None:
        super().__init__(coordinator, "problem")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.settings.errors)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        errors = self.coordinator.data.settings.errors
        return {
            "errors": [error.text for error in errors],
            "codes": [error.code for error in errors],
        }


class WeakBatterySensor(ThermControlRoomEntity, BinarySensorEntity):
    """On while the base station reports a weak battery for this room's thermostat."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ThermControlCoordinator, room_key: RoomKey) -> None:
        super().__init__(coordinator, room_key)
        self._attr_unique_id = f"{self._uid_prefix}_weak_battery"

    @property
    def is_on(self) -> bool | None:
        if (room := self.room) is None:
            return None
        return any(
            error.code in WEAK_BATTERY_CODES and error.concerns(room)
            for error in self.coordinator.data.settings.errors
        )
