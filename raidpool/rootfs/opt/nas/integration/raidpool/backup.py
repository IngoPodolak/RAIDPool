"""RAIDPool als Backup-Speicherort (Backup-Agent)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Coroutine
import logging
from typing import Any

from homeassistant.components.backup import (
    AgentBackup,
    BackupAgent,
    BackupAgentError,
    BackupNotFound,
)
from homeassistant.core import HomeAssistant, callback

from . import RaidPoolConfigEntry
from .api import RaidPoolError, RaidPoolNotFound
from .const import DATA_BACKUP_AGENT_LISTENERS, DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_get_backup_agents(hass: HomeAssistant) -> list[BackupAgent]:
    """Backup-Agenten liefern."""
    entries: list[RaidPoolConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    return [RaidPoolBackupAgent(hass, entry) for entry in entries]


@callback
def async_register_backup_agents_listener(
    hass: HomeAssistant, *, listener: Callable[[], None], **kwargs: Any
) -> Callable[[], None]:
    """Benachrichtigen, wenn Agenten hinzukommen oder wegfallen."""
    hass.data.setdefault(DATA_BACKUP_AGENT_LISTENERS, []).append(listener)

    @callback
    def remove_listener() -> None:
        hass.data[DATA_BACKUP_AGENT_LISTENERS].remove(listener)
        if not hass.data[DATA_BACKUP_AGENT_LISTENERS]:
            del hass.data[DATA_BACKUP_AGENT_LISTENERS]

    return remove_listener


class RaidPoolBackupAgent(BackupAgent):
    """Backups im RAIDPool-Pool speichern."""

    domain = DOMAIN

    def __init__(self, hass: HomeAssistant, entry: RaidPoolConfigEntry) -> None:
        super().__init__()
        self._hass = hass
        self._client = entry.runtime_data
        self.name = entry.title
        self.unique_id = entry.entry_id

    async def async_download_backup(self, backup_id: str, **kwargs: Any) -> AsyncIterator[bytes]:
        try:
            return await self._client.download(backup_id)
        except RaidPoolNotFound as err:
            raise BackupNotFound(f"Backup {backup_id} nicht gefunden") from err
        except RaidPoolError as err:
            raise BackupAgentError(str(err)) from err

    async def async_upload_backup(
        self,
        *,
        open_stream: Callable[[], Coroutine[Any, Any, AsyncIterator[bytes]]],
        backup: AgentBackup,
        on_progress: Callable[..., None] | None = None,
        **kwargs: Any,
    ) -> None:
        stream = await open_stream()

        async def _counted() -> AsyncIterator[bytes]:
            sent = 0
            async for chunk in stream:
                sent += len(chunk)
                if on_progress is not None:
                    on_progress(bytes_uploaded=sent)
                yield chunk

        try:
            await self._client.upload(_counted(), backup.as_dict(), backup.size)
        except RaidPoolError as err:
            raise BackupAgentError(str(err)) from err

    async def async_delete_backup(self, backup_id: str, **kwargs: Any) -> None:
        try:
            await self._client.delete_backup(backup_id)
        except RaidPoolNotFound as err:
            raise BackupNotFound(f"Backup {backup_id} nicht gefunden") from err
        except RaidPoolError as err:
            raise BackupAgentError(str(err)) from err

    async def async_list_backups(self, **kwargs: Any) -> list[AgentBackup]:
        try:
            items = await self._client.list_backups()
        except RaidPoolError as err:
            raise BackupAgentError(str(err)) from err
        res = []
        for item in items:
            try:
                res.append(AgentBackup.from_dict(item))
            except (KeyError, TypeError, ValueError) as err:
                _LOGGER.warning("Backup-Metadaten ungültig: %s", err)
        return res

    async def async_get_backup(self, backup_id: str, **kwargs: Any) -> AgentBackup:
        try:
            return AgentBackup.from_dict(await self._client.get_backup(backup_id))
        except RaidPoolNotFound as err:
            raise BackupNotFound(f"Backup {backup_id} nicht gefunden") from err
        except RaidPoolError as err:
            raise BackupAgentError(str(err)) from err
