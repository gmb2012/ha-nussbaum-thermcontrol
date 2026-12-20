"""Entities and the commands they send."""

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import pytest

from .conftest import TOKEN, setup

CLIMATE = "climate.living_ground"
OPERATING_MODE = "select.therm_control_ground_operating_mode"
PROFILE_MODE = "select.therm_control_ground_profile_mode"
PROBLEM = "binary_sensor.therm_control_ground_problem"


async def test_room_values(hass, station, entry):
    await setup(hass, entry)
    climate = hass.states.get(CLIMATE)
    assert climate.state == "heat"
    assert climate.attributes["temperature"] == 21
    assert climate.attributes["current_temperature"] == 22.5
    assert hass.states.get("sensor.living_ground_battery_level").state == "3"


async def test_set_temperature(hass, station, entry):
    await setup(hass, entry)
    await hass.services.async_call(
        "climate", "set_temperature", {"entity_id": CLIMATE, "temperature": 22.5}, blocking=True
    )
    path, data, headers = station.posts[0]
    assert path == "base-stations/1/rooms/1/update/"
    assert data == {"id": 1, "baseStation": 1, "temperature": 22.5, "changed": 1}
    assert headers == {"Cookie": f"XSRF-TOKEN={TOKEN}", "X-XSRF-TOKEN": "abc="}


@pytest.mark.parametrize(
    ("domain", "service", "data"),
    [
        ("climate", "set_temperature", {"entity_id": CLIMATE, "temperature": 20}),
        ("select", "select_option", {"entity_id": OPERATING_MODE, "option": "cooling"}),
        ("select", "select_option", {"entity_id": PROFILE_MODE, "option": "profile"}),
    ],
)
async def test_rejected_commands_raise(hass, station, entry, domain, service, data):
    await setup(hass, entry)
    station.cookie = False
    with pytest.raises(HomeAssistantError, match="did not accept"):
        await hass.services.async_call(domain, service, data, blocking=True)
    station.cookie = True
    station.status = 500
    with pytest.raises(HomeAssistantError, match="did not accept"):
        await hass.services.async_call(domain, service, data, blocking=True)


async def test_room_cannot_switch_the_global_mode(hass, station, entry):
    await setup(hass, entry)
    await hass.services.async_call(
        "climate", "set_hvac_mode", {"entity_id": CLIMATE, "hvac_mode": "heat"}, blocking=True
    )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "climate", "set_hvac_mode", {"entity_id": CLIMATE, "hvac_mode": "cool"}, blocking=True
        )
    assert station.posts == []


@pytest.mark.parametrize(
    ("option", "cooling", "standby"),
    [("heating", "false", "false"), ("cooling", "true", "false"), ("standby", "false", "true")],
)
async def test_operating_mode(hass, station, entry, option, cooling, standby):
    await setup(hass, entry)
    await hass.services.async_call(
        "select", "select_option", {"entity_id": OPERATING_MODE, "option": option}, blocking=True
    )
    path, data, _ = station.posts[0]
    assert path == "settings/update/"
    assert (data["cooling"], data["standby"]) == (cooling, standby)
    # Everything else is sent back unchanged, like the web UI does.
    assert data["minimalVorrunTemperature"] == "16"
    assert "errors" not in data and "unused" not in data


@pytest.mark.parametrize(
    ("cooling", "standby", "state"),
    [(True, False, "cool"), (False, True, "off")],
)
async def test_room_shows_global_mode(hass, station, entry, cooling, standby, state):
    station.data["settings/"].update(cooling=cooling, standby=standby)
    await setup(hass, entry)
    assert hass.states.get(CLIMATE).state == state


async def test_profile_mode(hass, station, entry):
    await setup(hass, entry)
    assert hass.states.get(PROFILE_MODE).state == "manual"
    await hass.services.async_call(
        "select", "select_option", {"entity_id": PROFILE_MODE, "option": "setback"}, blocking=True
    )
    assert station.posts[0][:2] == (
        "profile/update/",
        {"mode": "2", "cooling": "1", "beginNight": "22:00", "endNight": "06:00"},
    )


async def test_unknown_profile_mode(hass, station, entry):
    station.data["profile/mode/"]["mode"] = 9
    await setup(hass, entry)
    assert hass.states.get(PROFILE_MODE).state == "unknown"


async def test_no_errors(hass, station, entry):
    await setup(hass, entry)
    assert hass.states.get(PROBLEM).state == "off"
    assert hass.states.get("binary_sensor.living_ground_battery").state == "off"


async def test_weak_battery_only_for_its_room(hass, station, entry):
    station.add_error(22, baseStation=1, roomName="Living ")
    await setup(hass, entry)
    assert hass.states.get("binary_sensor.living_ground_battery").state == "on"
    assert hass.states.get("binary_sensor.bath_ground_battery").state == "off"
    problem = hass.states.get(PROBLEM)
    assert problem.state == "on"
    assert problem.attributes["errors"] == ["Weak battery in the room thermostat (Living)"]


async def test_error_texts(hass, station, entry):
    station.add_error("-10")
    station.add_error(-99)
    station.add_error(None)
    await setup(hass, entry)
    attributes = hass.states.get(PROBLEM).attributes
    assert attributes["codes"] == [-10, -99]
    assert attributes["errors"] == [
        "Risk of condensation, supply temperature too low",
        "Unknown error -99",
    ]


@pytest.mark.parametrize("errors", [["x"], [22], [None], {"1": {"errorNr": 22}}, 5, None])
async def test_unknown_error_shape_keeps_rooms(hass, station, entry, errors):
    station.data["settings/"]["errors"] = errors
    await setup(hass, entry)
    assert hass.states.get(CLIMATE).state == "heat"
    assert hass.states.get(PROBLEM).state == "off"


async def test_hint_hidden_by_the_web_ui_is_ignored(hass, station, entry):
    station.add_error(24)
    await setup(hass, entry)
    assert hass.states.get(PROBLEM).state == "off"


async def test_unreadable_numbers_are_unknown(hass, station, entry):
    station.data["rooms/"][0].update(temperature=None, thermostatBatteryLevel="?")
    station.data["rooms/"][0]["actualTemperature"] = "?"
    await setup(hass, entry)
    assert hass.states.get(CLIMATE).attributes["temperature"] is None
    assert hass.states.get(CLIMATE).attributes["current_temperature"] is None
    assert hass.states.get("sensor.living_ground_battery_level").state == "unknown"
