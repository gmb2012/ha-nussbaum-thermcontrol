"""Shared fixtures: a fake base station answering on HTTP level, no real network."""

from __future__ import annotations

from collections.abc import Generator
import json
import re
from typing import Any
from unittest.mock import patch

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse as Response,
)

from custom_components.nussbaum_thermcontrol.const import DOMAIN

HOST = "192.0.2.10"
SERIAL = "1000000001"
TOKEN = "abc%3D"


def room(room_id: int, name: str, station: int = 1, **changes: Any) -> dict[str, Any]:
    return {
        "id": room_id,
        "baseStation": station,
        "name": name,
        "temperature": 21,
        "actualTemperature": 22.5,
        "powerLevel": None,
        "thermostatSignalStrength": 2,
        "thermostatBatteryLevel": 3,
        "order": room_id - 1,
        "bothTemperatures": True,
        **changes,
    }


class FakeStation:
    """State of the fake station; tests change it and inspect `posts`."""

    def __init__(self, mocker: AiohttpClientMocker) -> None:
        self.mocker = mocker
        self.status = 200
        self.cookie = True
        self.failures: dict[str, int] = {}
        self.data: dict[str, Any] = {
            "base-stations/": [
                {
                    "id": 1,
                    "name": "Ground",
                    "serialNumber": SERIAL,
                    "versionInfo": "4.3-6.10",
                    "ip": HOST,
                    "order": 0,
                }
            ],
            "rooms/": [room(1, "Living "), room(2, "Bath")],
            "settings/": {
                "id": 1,
                "cooling": False,
                "standby": False,
                "wlanName": "my-wifi",
                "minimalVorrunTemperature": 16,
                "passwordSet": False,
                "unused": None,
                "errors": [],
            },
            "profile/mode/": {"mode": 0, "cooling": 1, "beginNight": "22:00", "endNight": "06:00"},
        }

    def add_error(self, number: Any, **extra: Any) -> None:
        self.data["settings/"]["errors"].append({"id": 1, "errorNr": number, **extra})

    @property
    def posts(self) -> list[tuple[str, dict[str, Any], dict[str, str]]]:
        """Path, data and headers of every command the station received."""
        return [
            (url.path.removeprefix("/api/"), data, headers)
            for method, url, data, headers in self.mocker.mock_calls
            if method.lower() == "post"
        ]

    async def answer(self, method: str, url: Any, data: Any) -> Response:
        path = url.path.removeprefix("/api/")
        if method.lower() == "post":
            return Response(method, url, status=self.status)
        if path == "/":
            cookies = {"XSRF-TOKEN": TOKEN} if self.cookie else {}
            return Response(method, url, status=self.status, cookies=cookies)
        if self.failures.get(path, 0) > 0:
            self.failures[path] -= 1
            return Response(method, url, status=500)
        return Response(method, url, status=self.status, text=json.dumps(self.data[path]))


@pytest.fixture(autouse=True)
def no_retry_delay() -> Generator[None]:
    with patch("custom_components.nussbaum_thermcontrol.coordinator.RETRY_DELAY_SECONDS", 0):
        yield


@pytest.fixture
def station(aioclient_mock: AiohttpClientMocker) -> FakeStation:
    fake = FakeStation(aioclient_mock)
    pattern = re.compile(rf"^http://{re.escape(HOST)}/")
    aioclient_mock.get(pattern, side_effect=fake.answer)
    aioclient_mock.post(pattern, side_effect=fake.answer)
    return fake


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    config_entry = MockConfigEntry(
        domain=DOMAIN, title="Therm-Control Ground", data={CONF_HOST: HOST}, unique_id=SERIAL
    )
    config_entry.add_to_hass(hass)
    return config_entry


async def setup(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
