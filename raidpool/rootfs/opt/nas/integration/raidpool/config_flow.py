"""Einrichtung der RAIDPool-Integration (automatisch über die App gefunden oder von Hand)."""

from __future__ import annotations

from typing import Any

try:  # Home Assistant ab 2026.12
    import probatio as vol
except ImportError:  # ältere Versionen
    import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.hassio import HassioServiceInfo

from .api import RaidPoolAuthError, RaidPoolClient, RaidPoolError
from .const import CONF_TOKEN, DEFAULT_HOST, DEFAULT_PORT, DOMAIN


class RaidPoolConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config-Flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._server = "RAIDPool"

    async def _validate(self, data: dict[str, Any]) -> str | None:
        client = RaidPoolClient(async_get_clientsession(self.hass), data[CONF_HOST], data[CONF_PORT], data[CONF_TOKEN])
        try:
            info = await client.ping()
        except RaidPoolAuthError:
            return "invalid_auth"
        except RaidPoolError:
            return "cannot_connect"
        self._server = info.get("server") or "RAIDPool"
        return None

    async def async_step_hassio(self, discovery_info: HassioServiceInfo) -> ConfigFlowResult:
        """Von der RAIDPool-App gemeldet."""
        cfg = discovery_info.config
        self._data = {
            CONF_HOST: cfg.get("host", DEFAULT_HOST),
            CONF_PORT: int(cfg.get("port", DEFAULT_PORT)),
            CONF_TOKEN: cfg["token"],
        }
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured(updates=self._data)
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not (err := await self._validate(self._data)):
                return self.async_create_entry(title=f"RAIDPool ({self._server})", data=self._data)
            errors["base"] = err
        return self.async_show_form(step_id="hassio_confirm", errors=errors)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {CONF_HOST: user_input[CONF_HOST], CONF_PORT: int(user_input[CONF_PORT]),
                    CONF_TOKEN: user_input[CONF_TOKEN].strip()}
            if not (err := await self._validate(data)):
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured(updates=data)
                return self.async_create_entry(title=f"RAIDPool ({self._server})", data=data)
            errors["base"] = err
        schema = vol.Schema({
            vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
            vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
            vol.Required(CONF_TOKEN): str,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        return await self.async_step_user()
