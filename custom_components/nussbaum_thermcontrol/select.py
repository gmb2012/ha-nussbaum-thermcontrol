"""Operating mode (heating / cooling / standby) and profile mode of a base station."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import OperatingMode, ProfileMode, ThermControlError
from .const import DOMAIN
from .coordinator import ThermControlConfigEntry, ThermControlCoordinator
from .entity import ThermControlStationEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermControlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [OperatingModeSelect(entry.runtime_data), ProfileModeSelect(entry.runtime_data)]
    )


class OperatingModeSelect(ThermControlStationEntity, SelectEntity):
    """Switches all rooms of the base station, like the web UI's mode dialog."""

    _attr_translation_key = "operating_mode"
    _attr_icon = "mdi:sun-snowflake-variant"

    def __init__(self, coordinator: ThermControlCoordinator) -> None:
        super().__init__(coordinator, "operating_mode")
        self._attr_options = [mode.value for mode in OperatingMode]

    @property
    def current_option(self) -> str:
        return self.coordinator.data.settings.operating_mode.value

    async def async_select_option(self, option: str) -> None:
        try:
            await self.coordinator.client.set_operating_mode(OperatingMode(option))
        except (ThermControlError, ValueError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.coordinator.async_request_refresh()


class ProfileModeSelect(ThermControlStationEntity, SelectEntity):
    """Manual / weekly profile / setback. In manual, Home Assistant runs the schedule."""

    _attr_translation_key = "profile_mode"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator: ThermControlCoordinator) -> None:
        super().__init__(coordinator, "profile_mode")
        self._attr_options = [mode.value for mode in ProfileMode]

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.profile is not None

    @property
    def current_option(self) -> str | None:
        profile = self.coordinator.data.profile
        return profile.mode.value if profile and profile.mode else None

    async def async_select_option(self, option: str) -> None:
        try:
            await self.coordinator.client.set_profile_mode(ProfileMode(option))
        except (ThermControlError, ValueError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.coordinator.async_request_refresh()
