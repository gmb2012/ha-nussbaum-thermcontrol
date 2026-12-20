"""Setup, polling and devices."""

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest

from custom_components.nussbaum_thermcontrol.const import DOMAIN

from .conftest import SERIAL, room, setup


async def test_setup_and_unload(hass, station, entry):
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    devices = dr.async_get(hass)
    parent = devices.async_get_device_by_identifier((DOMAIN, SERIAL), entry.entry_id)
    child = devices.async_get_device_by_identifier((DOMAIN, f"{SERIAL}_1"), entry.entry_id)
    assert child.via_device_id == parent.id
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_no_deprecated_home_assistant_methods(hass, station, entry, caplog):
    await setup(hass, entry)
    assert "stop working in Home Assistant" not in caplog.text


async def test_unique_ids_stay_as_in_0_1_0(hass, station, entry):
    """Changing them would orphan the entities of existing installations."""
    await setup(hass, entry)
    ids = {e.unique_id for e in er.async_get(hass).entities.values()}
    assert {
        f"{SERIAL}_1_climate",
        f"{SERIAL}_1_battery_level",
        f"{SERIAL}_1_signal_strength",
        f"{SERIAL}_operating_mode",
        f"{SERIAL}_profile_mode",
    } <= ids


@pytest.mark.parametrize(
    ("status", "state"),
    [(500, ConfigEntryState.SETUP_RETRY), (401, ConfigEntryState.SETUP_ERROR)],
)
async def test_setup_failures(hass, station, entry, status, state):
    station.status = status
    await setup(hass, entry)
    assert entry.state is state


async def test_other_station_at_this_address(hass, station, entry):
    station.data["base-stations/"][0]["serialNumber"] = "2"
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert "different base station" in entry.reason


@pytest.mark.parametrize("answer", [[], [{"id": 1}], None])
async def test_unexpected_station_answer(hass, station, entry, answer):
    station.data["base-stations/"] = answer
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_single_failure_is_retried(hass, station, entry):
    await setup(hass, entry)
    station.failures["rooms/"] = 1
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.last_update_success


@pytest.mark.parametrize(
    ("path", "answer"),
    [("rooms/", [{"id": 1}]), ("settings/", []), ("rooms/", None)],
)
async def test_repeated_failure_makes_rooms_unavailable(hass, station, entry, path, answer):
    await setup(hass, entry)
    station.data[path] = answer
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("climate.living_ground").state == STATE_UNAVAILABLE


async def test_missing_profile_mode_keeps_rooms(hass, station, entry):
    station.data["profile/mode/"] = []
    await setup(hass, entry)
    assert hass.states.get("climate.living_ground").state == "heat"
    assert hass.states.get("select.therm_control_ground_profile_mode").state == STATE_UNAVAILABLE


async def test_removed_room_becomes_unavailable(hass, station, entry):
    await setup(hass, entry)
    station.data["rooms/"].pop()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("climate.bath_ground").state == STATE_UNAVAILABLE


async def test_two_stations_behind_one_address(hass, station, entry):
    """Room ids repeat per station; rooms must end up at their own station."""
    second = {**station.data["base-stations/"][0], "id": 2, "name": "Upper", "serialNumber": "2"}
    station.data["base-stations/"].append(second)
    station.data["rooms/"].append(room(1, "Attic", station=2, temperature=18))
    await setup(hass, entry)
    assert hass.states.get("climate.living_ground").attributes["temperature"] == 21
    assert hass.states.get("climate.attic_upper").attributes["temperature"] == 18
    devices = dr.async_get(hass)
    parent = devices.async_get_device_by_identifier((DOMAIN, "2"), entry.entry_id)
    attic = devices.async_get_device_by_identifier((DOMAIN, "2_1"), entry.entry_id)
    assert attic.via_device_id == parent.id

    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": "climate.attic_upper", "temperature": 20},
        blocking=True,
    )
    assert station.posts[0][0] == "base-stations/2/rooms/1/update/"
