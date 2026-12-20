"""Config flow: one entry per base station, identified by its serial number."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .api import BaseStation, ThermControlAuthError, ThermControlClient, ThermControlError
from .const import DOMAIN

SCHEMA = vol.Schema({vol.Required(CONF_HOST): str})


class ThermControlConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _async_read_stations(self, host: str) -> tuple[list[BaseStation], dict[str, str]]:
        client = ThermControlClient(async_get_clientsession(self.hass), host)
        try:
            return await client.get_base_stations(), {}
        except ThermControlAuthError:
            return [], {"base": "password_protected"}
        except ThermControlError:
            return [], {"base": "cannot_connect"}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            stations, errors = await self._async_read_stations(host)
            if stations:
                await self.async_set_unique_id(stations[0].serial_number)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(
                    title=f"Therm-Control {stations[0].name}", data={CONF_HOST: host}
                )
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of a base station that is already set up."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            stations, errors = await self._async_read_stations(host)
            if any(station.serial_number == entry.unique_id for station in stations):
                return self.async_update_reload_and_abort(entry, data_updates={CONF_HOST: host})
            if stations:
                errors = {"base": "wrong_station"}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input or entry.data),
            errors=errors,
        )
