"""Diagnostic sensors per room: thermostat battery and radio signal level."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import Room, RoomKey
from .coordinator import ThermControlConfigEntry, ThermControlCoordinator
from .entity import ThermControlRoomEntity


@dataclass(frozen=True, kw_only=True)
class RoomSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Room], int | None]


# The controller reports both as small levels (observed: battery 3, signal 2),
# not as percent or dBm, so they are exposed as raw levels.
SENSORS = (
    RoomSensorDescription(
        key="battery_level",
        translation_key="battery_level",
        icon="mdi:battery",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda room: room.battery_level,
    ),
    RoomSensorDescription(
        key="signal_strength",
        translation_key="signal_strength",
        icon="mdi:signal",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda room: room.signal_strength,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermControlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        ThermControlSensor(coordinator, room_key, description)
        for room_key in coordinator.data.rooms
        for description in SENSORS
    )


class ThermControlSensor(ThermControlRoomEntity, SensorEntity):
    entity_description: RoomSensorDescription

    def __init__(
        self,
        coordinator: ThermControlCoordinator,
        room_key: RoomKey,
        description: RoomSensorDescription,
    ) -> None:
        super().__init__(coordinator, room_key)
        self.entity_description = description
        self._attr_unique_id = f"{self._uid_prefix}_{description.key}"

    @property
    def native_value(self) -> int | None:
        return self.entity_description.value_fn(self.room) if self.room else None
