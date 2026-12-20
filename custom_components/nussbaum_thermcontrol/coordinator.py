"""Polling coordinator for one Nussbaum Therm-Control base station."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    BaseStation,
    ProfileSettings,
    Room,
    RoomKey,
    Settings,
    ThermControlClient,
    ThermControlError,
)
from .const import DOMAIN, RETRY_DELAY_SECONDS, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

type ThermControlConfigEntry = ConfigEntry[ThermControlCoordinator]


@dataclass(frozen=True)
class ThermControlData:
    rooms: dict[RoomKey, Room]
    settings: Settings
    profile: ProfileSettings | None  # None: profile mode could not be read


class ThermControlCoordinator(DataUpdateCoordinator[ThermControlData]):
    """Polls rooms, global settings (operating mode) and profile mode of one base station."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ThermControlConfigEntry,
        client: ThermControlClient,
        base_station: BaseStation,
        base_stations: list[BaseStation],
        station_device_ids: dict[str, str],
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {base_station.name}",
            update_interval=SCAN_INTERVAL,
        )
        self.client = client
        self.base_station = base_station
        self._stations_by_id = {station.id: station for station in base_stations}
        self._station_device_ids = station_device_ids

    def station_of(self, room: Room) -> BaseStation:
        """The base station a room belongs to."""
        return self._stations_by_id.get(room.base_station, self.base_station)

    def station_device_id(self, station: BaseStation) -> str:
        return self._station_device_ids[station.serial_number]

    async def _async_update_data(self) -> ThermControlData:
        try:
            return await self._fetch()
        except ThermControlError as err:
            _LOGGER.debug("%s: %s, retrying in %s s", self.name, err, RETRY_DELAY_SECONDS)
        await asyncio.sleep(RETRY_DELAY_SECONDS)
        try:
            return await self._fetch()
        except ThermControlError as err:
            raise UpdateFailed(str(err)) from err

    async def _fetch(self) -> ThermControlData:
        rooms, settings, profile = await asyncio.gather(
            self.client.get_rooms(),
            self.client.get_settings(),
            self.client.get_profile_settings(),
            return_exceptions=True,
        )
        for result in (rooms, settings):
            if isinstance(result, BaseException):
                raise result
        if isinstance(profile, BaseException):
            # Only the profile-mode select depends on it; keep the rooms available.
            _LOGGER.debug("%s: profile mode not readable: %s", self.name, profile)
            profile = None
        return ThermControlData(rooms=rooms, settings=settings, profile=profile)
