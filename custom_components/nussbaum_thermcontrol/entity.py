"""Base entity: one HA device per room, linked to its base station."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import BaseStation, Room, RoomKey
from .const import DOMAIN, MANUFACTURER
from .coordinator import ThermControlCoordinator


class ThermControlRoomEntity(CoordinatorEntity[ThermControlCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: ThermControlCoordinator, room_key: RoomKey) -> None:
        super().__init__(coordinator)
        self._room_key = room_key
        room = coordinator.data.rooms[room_key]
        station = coordinator.station_of(room)
        self._uid_prefix = f"{station.serial_number}_{room.id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._uid_prefix)},
            name=f"{room.name} ({station.name})",
            manufacturer=MANUFACTURER,
            model="Therm-Control room thermostat",
            via_device_id=coordinator.station_device_id(station),
        )

    @property
    def room(self) -> Room | None:
        return self.coordinator.data.rooms.get(self._room_key)

    @property
    def available(self) -> bool:
        return super().available and self.room is not None


class ThermControlStationEntity(CoordinatorEntity[ThermControlCoordinator]):
    """Entity of the base station the config entry was set up with."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ThermControlCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_station.serial_number}_{key}"
        self._attr_device_info = base_station_device_info(coordinator.base_station)


def base_station_device_info(station: BaseStation) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, station.serial_number)},
        name=f"Therm-Control {station.name}",
        manufacturer=MANUFACTURER,
        model="Therm-Control base station",
        sw_version=station.version,
        serial_number=station.serial_number,
    )
