"""Adding a base station and changing its address."""

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.nussbaum_thermcontrol.const import DOMAIN

from .conftest import HOST, SERIAL


async def start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_add_station(hass, station):
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: f" {HOST} "}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Therm-Control Ground"
    assert result["data"] == {CONF_HOST: HOST}
    assert result["result"].unique_id == SERIAL


@pytest.mark.parametrize(
    ("status", "error"),
    [(500, "cannot_connect"), (401, "password_protected"), (403, "password_protected")],
)
async def test_errors_can_be_corrected(hass, station, status, error):
    station.status = status
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    assert result["errors"] == {"base": error}
    station.status = 200
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_same_station_twice(hass, station, entry):
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    assert result["reason"] == "already_configured"


async def test_change_address(hass, station, entry):
    hass.config_entries.async_update_entry(entry, data={CONF_HOST: "192.0.2.99"})
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_HOST: HOST}


async def test_change_address_to_another_station(hass, station, entry):
    station.data["base-stations/"][0]["serialNumber"] = "2"
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    assert result["errors"] == {"base": "wrong_station"}
