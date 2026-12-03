"""RAIDPool: die NAS-App als Backup-Speicherort für Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from datetime import timedelta

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .api import RaidPoolAuthError, RaidPoolClient, RaidPoolError
from .const import CONF_TOKEN, DATA_BACKUP_AGENT_LISTENERS

type RaidPoolConfigEntry = ConfigEntry[RaidPoolClient]


async def async_setup_entry(hass: HomeAssistant, entry: RaidPoolConfigEntry) -> bool:
    """RAIDPool verbinden."""
    client = RaidPoolClient(
        async_get_clientsession(hass), entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_TOKEN]
    )
    try:
        info = await client.ping()
    except RaidPoolAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except RaidPoolError as err:
        raise ConfigEntryNotReady(str(err)) from err
    entry.runtime_data = client
    # Freigabe-Links unter https://<ha>/raidpool-share/ – immer bereitstellen, Ziel regelmäßig auffrischen
    from .share import async_setup_share  # noqa: PLC0415

    async_setup_share(hass, entry.data[CONF_HOST], int(info.get("share_port") or 38098))
    # Eigener Eintrag „Dateien“ in der Seitenleiste (Dateimanager, nur Admins)
    from .panel import async_remove_panel, async_update_panel  # noqa: PLC0415

    await async_update_panel(hass, info.get("slug"), bool(info.get("files_panel", True)), info.get("ingress_url"))
    entry.async_on_unload(lambda: async_remove_panel(hass))

    async def _refresh(_now=None) -> None:
        try:
            data = await client.ping()
        except RaidPoolError:
            return
        if data.get("share_port"):
            async_setup_share(hass, entry.data[CONF_HOST], int(data["share_port"]))
        if "files_panel" in data:   # ältere App-Versionen kennen den Eintrag noch nicht
            await async_update_panel(hass, data.get("slug"), bool(data["files_panel"]), data.get("ingress_url"))

    entry.async_on_unload(async_track_time_interval(hass, _refresh, timedelta(minutes=1)))

    def _notify_backup_listeners() -> None:
        for listener in hass.data.get(DATA_BACKUP_AGENT_LISTENERS, []):
            listener()

    entry.async_on_unload(entry.async_on_state_change(_notify_backup_listeners))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RaidPoolConfigEntry) -> bool:
    """RAIDPool trennen."""
    return True
