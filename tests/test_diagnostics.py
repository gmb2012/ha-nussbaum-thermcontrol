"""Diagnostics must help with support without giving away private data."""

import json

from custom_components.nussbaum_thermcontrol.diagnostics import async_get_config_entry_diagnostics

from .conftest import HOST, SERIAL, setup


async def test_no_private_data(hass, station, entry):
    station.add_error(22, roomName="Living")
    await setup(hass, entry)
    station.failures["profile/mode/"] = 1
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["api"]["rooms/"][0]["temperature"] == 21
    assert result["api"]["settings/"]["errors"][0]["errorNr"] == 22
    assert result["api"]["profile/mode/"] == {"error": "ClientResponseError"}
    text = json.dumps(result, default=str)
    for private in (HOST, SERIAL, "Living", "Ground", "my-wifi"):
        assert private not in text
