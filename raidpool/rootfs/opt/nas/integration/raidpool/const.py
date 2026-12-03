"""Konstanten der RAIDPool-Integration."""

from collections.abc import Callable

from homeassistant.util.hass_dict import HassKey

DOMAIN = "raidpool"
CONF_TOKEN = "token"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8099

DATA_BACKUP_AGENT_LISTENERS: HassKey[list[Callable[[], None]]] = HassKey(
    f"{DOMAIN}.backup_agent_listeners"
)
