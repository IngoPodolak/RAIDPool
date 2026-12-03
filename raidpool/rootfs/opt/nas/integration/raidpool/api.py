"""Kleiner HTTP-Client für die RAIDPool-App (Backup-Schnittstelle)."""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator
import json
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

TIMEOUT = ClientTimeout(total=30)
INTEGRATION_VERSION = "1.1.2"
TRANSFER_TIMEOUT = ClientTimeout(connect=15, total=12 * 3600, sock_read=600)


class RaidPoolError(Exception):
    """Fehler beim Zugriff auf RAIDPool."""


class RaidPoolAuthError(RaidPoolError):
    """Token ungültig."""


class RaidPoolNotFound(RaidPoolError):
    """Backup nicht vorhanden."""


class RaidPoolClient:
    """Zugriff auf http://127.0.0.1:8099/api/hab/…"""

    def __init__(self, session: ClientSession, host: str, port: int, token: str) -> None:
        self._session = session
        self._base = f"http://{host}:{port}/api/hab"
        self._headers = {"X-RAIDPool-Token": token, "X-RAIDPool-Integration": INTEGRATION_VERSION}

    async def _check(self, resp) -> None:
        if resp.status == 401:
            raise RaidPoolAuthError("Token ungültig")
        if resp.status == 404:
            raise RaidPoolNotFound("Nicht gefunden")
        if resp.status >= 400:
            try:
                msg = (await resp.json()).get("error")
            except (ClientError, ValueError):
                msg = None
            raise RaidPoolError(msg or f"HTTP {resp.status}")

    async def _get_json(self, path: str, **params: str) -> Any:
        try:
            async with self._session.get(
                f"{self._base}/{path}", params=params, headers=self._headers, timeout=TIMEOUT
            ) as resp:
                await self._check(resp)
                return await resp.json()
        except (ClientError, TimeoutError) as err:
            raise RaidPoolError(f"RAIDPool nicht erreichbar: {err}") from err

    async def ping(self) -> dict[str, Any]:
        return await self._get_json("ping")

    async def list_backups(self) -> list[dict[str, Any]]:
        return await self._get_json("list")

    async def get_backup(self, backup_id: str) -> dict[str, Any]:
        return await self._get_json("info", id=backup_id)

    async def delete_backup(self, backup_id: str) -> None:
        try:
            async with self._session.delete(
                f"{self._base}/backup", params={"id": backup_id}, headers=self._headers, timeout=TIMEOUT
            ) as resp:
                await self._check(resp)
        except (ClientError, TimeoutError) as err:
            raise RaidPoolError(f"RAIDPool nicht erreichbar: {err}") from err

    async def upload(self, stream: AsyncIterator[bytes], meta: dict[str, Any], size: int) -> None:
        headers = dict(self._headers)
        headers["X-RAIDPool-Meta"] = base64.b64encode(json.dumps(meta).encode()).decode()
        headers["Content-Type"] = "application/x-tar"
        headers["Content-Length"] = str(size)
        try:
            async with self._session.put(
                f"{self._base}/upload", data=stream, headers=headers, timeout=TRANSFER_TIMEOUT
            ) as resp:
                await self._check(resp)
        except (ClientError, TimeoutError) as err:
            raise RaidPoolError(f"Upload zu RAIDPool fehlgeschlagen: {err}") from err

    async def download(self, backup_id: str) -> AsyncIterator[bytes]:
        try:
            resp = await self._session.get(
                f"{self._base}/download", params={"id": backup_id}, headers=self._headers,
                timeout=TRANSFER_TIMEOUT,
            )
        except (ClientError, TimeoutError) as err:
            raise RaidPoolError(f"RAIDPool nicht erreichbar: {err}") from err
        try:
            await self._check(resp)
        except RaidPoolError:
            resp.release()
            raise

        async def _iter() -> AsyncIterator[bytes]:
            try:
                async for chunk in resp.content.iter_chunked(1 << 20):
                    yield chunk
            except (ClientError, TimeoutError) as err:
                raise RaidPoolError(f"Download abgebrochen: {err}") from err
            finally:
                resp.release()

        return _iter()
