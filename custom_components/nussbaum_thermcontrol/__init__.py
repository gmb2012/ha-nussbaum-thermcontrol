"""Nussbaum Therm-Control (local REST API) integration."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ThermControlAuthError, ThermControlClient, ThermControlError
from .const import DOMAIN
from .coordinator import ThermControlConfigEntry, ThermControlCoordinator
from .entity import base_station_device_info

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CLIMATE, Platform.SELECT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ThermControlConfigEntry) -> bool:
    client = ThermControlClient(async_get_clientsession(hass), entry.data[CONF_HOST])
    try:
        base_stations = await client.get_base_stations()
    except ThermControlAuthError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="password_protected"
        ) from err
    except ThermControlError as err:
        raise ConfigEntryNotReady(str(err)) from err

    base_station = next((s for s in base_stations if s.serial_number == entry.unique_id), None)
    if base_station is None:
        # The address now belongs to another base station, e.g. after a DHCP change.
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key="wrong_station")

    # Register the base stations first so their rooms can point to them (via_device_id).
    device_registry = dr.async_get(hass)
    station_device_ids = {
        station.serial_number: device_registry.async_get_or_create_from_info(
            config_entry_id=entry.entry_id, device_info=base_station_device_info(station)
        ).id
        for station in base_stations
    }
    coordinator = ThermControlCoordinator(
        hass, entry, client, base_station, base_stations, station_device_ids
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ThermControlConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
