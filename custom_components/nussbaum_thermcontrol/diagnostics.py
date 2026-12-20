"""Diagnostics: the raw API answers, without names, serial numbers and addresses."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .api import ThermControlError
from .coordinator import ThermControlConfigEntry

TO_REDACT = {
    CONF_HOST,
    "ip",
    "name",
    "roomName",
    "serialNumber",
    "thermostatId",
    "title",
    "unique_id",
    "wlanName",
}
RESOURCES = ("base-stations/", "rooms/", "settings/", "profile/mode/")


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ThermControlConfigEntry
) -> dict[str, Any]:
    client = entry.runtime_data.client
    api: dict[str, Any] = {}
    for resource in RESOURCES:
        try:
            api[resource] = async_redact_data(await client.get_json(resource), TO_REDACT)
        except ThermControlError as err:
            # Only the type: the message contains the address of the station.
            api[resource] = {"error": type(err.__cause__ or err).__name__}
    return {"entry": async_redact_data(entry.as_dict(), TO_REDACT), "api": api}
