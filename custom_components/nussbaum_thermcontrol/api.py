"""Minimal client for the local REST API of a Nussbaum Therm-Control base station.

The base station (OEM hardware by Oblamatik) serves its web UI and a JSON API
under http://<host>/api/. Reads need no authentication. Writes need the
XSRF token that the web UI receives as cookie on GET /, sent back as
X-XSRF-TOKEN header together with the cookie.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import StrEnum
import random
from typing import Any
from urllib.parse import unquote

import aiohttp

from .const import REQUEST_TIMEOUT

XSRF_COOKIE = "XSRF-TOKEN"


class ThermControlError(Exception):
    """Raised when the base station cannot be reached or answers unexpectedly."""


class ThermControlAuthError(ThermControlError):
    """Raised when the base station asks for a login, which is not supported."""


@dataclass(frozen=True)
class BaseStation:
    """Identity of a base station."""

    id: int
    name: str
    serial_number: str
    version: str

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> BaseStation:
        return cls(
            id=int(raw["id"]),
            name=str(raw.get("name", "")).strip(),
            serial_number=str(raw["serialNumber"]),
            version=str(raw.get("versionInfo", "")),
        )


# Room ids are only unique within one base station: (base station id, room id).
type RoomKey = tuple[int, int]


@dataclass(frozen=True)
class Room:
    """State of one room as reported by GET /api/rooms/."""

    id: int
    base_station: int
    name: str
    target_temperature: float | None
    current_temperature: float | None
    battery_level: int | None
    signal_strength: int | None

    @property
    def key(self) -> RoomKey:
        return (self.base_station, self.id)

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Room:
        return cls(
            id=int(raw["id"]),
            base_station=int(raw["baseStation"]),
            name=str(raw.get("name", "")).strip(),
            target_temperature=_to_float(raw.get("temperature")),
            current_temperature=_to_float(raw.get("actualTemperature")),
            battery_level=_to_int(raw.get("thermostatBatteryLevel")),
            signal_strength=_to_int(raw.get("thermostatSignalStrength")),
        )


# Error numbers and texts as used by the station's own web UI. Faults are negative
# there, hints positive; some language variants of the UI list 22 as a fault.
ERROR_TEXTS = {
    1: "Weak connection to a room thermostat",
    -3: "Connection to at least one room thermostat interrupted",
    -4: "Fault on the actuator bus",
    -5: "Supply temperature fault",
    -6: "Return temperature fault",
    -7: "No further room thermostats can be registered",
    -9: "Insert the backup battery of the base station",
    -10: "Risk of condensation, supply temperature too low",
    -21: "No connection to the room thermostat",
    22: "Weak battery in the room thermostat",
    -22: "Weak battery in the room thermostat",
}
WEAK_BATTERY_CODES = frozenset({22, -22})
# The web UI never shows number 24 (weak connection, comes and goes).
IGNORED_ERROR_CODES = frozenset({24})


@dataclass(frozen=True)
class StationError:
    """One entry of the `errors` list in GET /api/settings/."""

    code: int
    base_station: int | None
    room_name: str | None

    @classmethod
    def from_api(cls, raw: Any) -> StationError | None:
        """None for entries of an unknown shape: they must never take the rooms down."""
        code = _to_int(raw.get("errorNr")) if isinstance(raw, dict) else None
        if code is None:
            return None
        return cls(
            code=code,
            base_station=_to_int(raw.get("baseStation")),
            room_name=str(raw.get("roomName") or "").strip() or None,
        )

    @property
    def text(self) -> str:
        text = ERROR_TEXTS.get(self.code, f"Unknown error {self.code}")
        return f"{text} ({self.room_name})" if self.room_name else text

    def concerns(self, room: Room) -> bool:
        """Match by name and station, the way the web UI does."""
        return self.room_name == room.name and self.base_station in (None, room.base_station)


class OperatingMode(StrEnum):
    """Global mode of a base station, as offered by the web UI's mode dialog."""

    HEATING = "heating"
    COOLING = "cooling"
    STANDBY = "standby"


class ProfileMode(StrEnum):
    """How a base station chooses room setpoints (GET /api/profile/mode/, field `mode`).

    In MANUAL the base station keeps each room's own manual setpoint, so an
    external scheduler (Home Assistant) has to set them.
    """

    MANUAL = "manual"
    PROFILE = "profile"
    SETBACK = "setback"


_PROFILE_MODE_CODES = {ProfileMode.MANUAL: 0, ProfileMode.PROFILE: 1, ProfileMode.SETBACK: 2}


@dataclass(frozen=True)
class ProfileSettings:
    """Profile mode plus the night window the web UI posts along with it."""

    mode: ProfileMode | None  # None: code unknown to this integration
    raw: dict[str, Any]

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> ProfileSettings:
        by_code = {value: key for key, value in _PROFILE_MODE_CODES.items()}
        return cls(mode=by_code.get(_to_int(raw.get("mode"))), raw=dict(raw))


@dataclass(frozen=True)
class Settings:
    """Global settings of a base station (GET /api/settings/)."""

    cooling: bool
    standby: bool
    errors: tuple[StationError, ...]
    raw: dict[str, Any]

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Settings:
        errors = raw.get("errors")
        parsed = [StationError.from_api(e) for e in errors] if isinstance(errors, list) else []
        return cls(
            cooling=bool(raw.get("cooling")),
            standby=bool(raw.get("standby")),
            errors=tuple(e for e in parsed if e and e.code not in IGNORED_ERROR_CODES),
            raw=dict(raw),
        )

    @property
    def operating_mode(self) -> OperatingMode:
        if self.standby:
            return OperatingMode.STANDBY
        return OperatingMode.COOLING if self.cooling else OperatingMode.HEATING

    def writable_fields(self) -> dict[str, str]:
        """Settings as the web UI posts them back (no error list, booleans lower-case)."""
        return {
            key: _form_bool(value) if isinstance(value, bool) else str(value)
            for key, value in self.raw.items()
            if key != "errors" and value is not None
        }


def _form_bool(value: bool) -> str:
    return "true" if value else "false"


def _to_float(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except TypeError, ValueError:
        return None


def _to_int(value: Any) -> int | None:
    try:
        return None if value is None else int(value)
    except TypeError, ValueError:
        return None


class ThermControlClient:
    """Async client for one base station."""

    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        self._session = session
        self._base = f"http://{host}"
        self._write_lock = asyncio.Lock()

    @staticmethod
    def _raise_for_status(resp: aiohttp.ClientResponse) -> None:
        if resp.status in (401, 403):
            raise ThermControlAuthError("The base station asks for a login")
        resp.raise_for_status()

    async def get_json(self, path: str) -> Any:
        """GET one API resource; `path` is relative to /api/."""
        url = f"{self._base}/api/{path}"
        try:
            async with self._session.get(
                url, timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
            ) as resp:
                self._raise_for_status(resp)
                return await resp.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise ThermControlError(f"GET {url} failed: {err}") from err

    async def get_base_stations(self) -> list[BaseStation]:
        """All base stations behind this address; normally exactly one."""
        data = await self.get_json("base-stations/")
        try:
            stations = [BaseStation.from_api(raw) for raw in data]
        except (KeyError, TypeError, ValueError) as err:
            raise ThermControlError(f"Unexpected base station response: {err!r}") from err
        if not stations:
            raise ThermControlError("No base station in response")
        return stations

    async def get_rooms(self) -> dict[RoomKey, Room]:
        data = await self.get_json("rooms/")
        try:
            rooms = [Room.from_api(raw) for raw in data]
        except (KeyError, TypeError, ValueError) as err:
            raise ThermControlError(f"Unexpected rooms response: {err!r}") from err
        return {room.key: room for room in rooms}

    async def _xsrf_cookie(self) -> str:
        """Load the web UI once so the base station hands out a fresh XSRF cookie."""
        async with self._session.get(
            f"{self._base}/", timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        ) as resp:
            self._raise_for_status(resp)
            cookie = resp.cookies.get(XSRF_COOKIE)
        if cookie is None:
            raise ThermControlError("Base station did not issue an XSRF token")
        return cookie.value

    async def get_settings(self) -> Settings:
        data = await self.get_json("settings/")
        if not isinstance(data, dict):
            raise ThermControlError("Unexpected settings response")
        return Settings.from_api(data)

    async def _post_form(self, path: str, payload: dict[str, Any]) -> None:
        """POST like the web UI: form-urlencoded, with the XSRF cookie echoed as header."""
        async with self._write_lock:
            try:
                cookie = await self._xsrf_cookie()
                headers = {
                    "Cookie": f"{XSRF_COOKIE}={cookie}",
                    "X-XSRF-TOKEN": unquote(cookie),
                }
                async with self._session.post(
                    f"{self._base}/api/{path}?q={random.random()}",
                    data=payload,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                ) as resp:
                    self._raise_for_status(resp)
            except (TimeoutError, aiohttp.ClientError) as err:
                raise ThermControlError(f"POST {path} failed: {err}") from err

    async def set_target_temperature(
        self, base_station: int, room_id: int, temperature: float
    ) -> None:
        """Set a room's target temperature, like the web UI's slider does."""
        await self._post_form(
            f"base-stations/{base_station}/rooms/{room_id}/update/",
            {
                "id": room_id,
                "baseStation": base_station,
                "temperature": temperature,
                "changed": 1,
            },
        )

    async def set_operating_mode(self, mode: OperatingMode) -> None:
        """Switch the whole base station between heating, cooling and standby.

        The web UI re-sends the complete settings object with only `cooling`
        and `standby` changed; do the same so no other setting is touched.
        """
        current = await self.get_settings()
        payload = {
            **current.writable_fields(),
            "cooling": _form_bool(mode is OperatingMode.COOLING),
            "standby": _form_bool(mode is OperatingMode.STANDBY),
        }
        await self._post_form("settings/update/", payload)

    async def get_profile_settings(self) -> ProfileSettings:
        data = await self.get_json("profile/mode/")
        if not isinstance(data, dict):
            raise ThermControlError("Unexpected profile mode response")
        return ProfileSettings.from_api(data)

    async def set_profile_mode(self, mode: ProfileMode) -> None:
        """Switch between manual, weekly profile and setback, like the web UI.

        The web UI posts the whole profile-mode object with only `mode` changed.
        """
        current = await self.get_profile_settings()
        payload = {
            **{
                key: _form_bool(value) if isinstance(value, bool) else str(value)
                for key, value in current.raw.items()
                if key in ("cooling", "beginNight", "endNight") and value is not None
            },
            "mode": str(_PROFILE_MODE_CODES[mode]),
        }
        await self._post_form("profile/update/", payload)
