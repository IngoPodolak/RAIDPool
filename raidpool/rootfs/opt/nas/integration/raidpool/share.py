"""Freigabe-Links über die Home-Assistant-Adresse erreichbar machen.

https://<ha>/raidpool-share/… wird ohne HA-Anmeldung an den Link-Server der RAIDPool-App
(Port 38098) weitergereicht. Der Link-Server prüft selbst, wer was darf; Verwaltungsfunktionen
gibt es dort nicht. So funktionieren Links mit jedem Fernzugriff, den HA schon hat
(Cloudflare, Home Assistant Cloud, Portfreigabe, Tailscale …).
"""

from __future__ import annotations

from aiohttp import ClientError, ClientTimeout, web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN

PREFIX = "/raidpool-share"
DATA_SHARE = f"{DOMAIN}_share_target"
TIMEOUT = ClientTimeout(connect=10, total=None, sock_read=900)
REQ_HEADERS = ("Content-Type", "Content-Length", "Range", "Cookie", "X-RP", "Accept", "If-Range",
               "Accept-Language", "User-Agent", "CF-Visitor")
RESP_HEADERS = ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Content-Disposition",
                "Location", "Cache-Control", "Content-Security-Policy", "X-Content-Type-Options",
                "X-Frame-Options", "Referrer-Policy", "Cross-Origin-Opener-Policy")


class RaidPoolShareView(HomeAssistantView):
    """Öffentliche Weiterleitung zum RAIDPool-Link-Server."""

    url = PREFIX + "/{path:.*}"
    extra_urls = [PREFIX]
    name = "raidpool:share"
    requires_auth = False
    max_body_size = 100 * 1024 * 1024

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def _proxy(self, request: web.Request, path: str = "") -> web.StreamResponse:
        target = self.hass.data.get(DATA_SHARE)
        if not target:
            return web.Response(status=503, text="RAIDPool ist nicht verbunden")
        if request.path == PREFIX:
            raise web.HTTPFound(PREFIX + "/")
        url = f"http://{target[0]}:{target[1]}{request.rel_url}"
        headers = {h: request.headers[h] for h in REQ_HEADERS if h in request.headers}
        headers["X-Forwarded-Prefix"] = PREFIX
        headers["X-Forwarded-For"] = request.remote or ""
        headers["X-Forwarded-Proto"] = request.scheme
        headers["X-Forwarded-Host"] = request.host
        data = request.content.iter_chunked(1 << 20) if request.body_exists else None
        session = async_get_clientsession(self.hass)
        try:
            async with session.request(request.method, url, headers=headers, data=data, allow_redirects=False,
                                       timeout=TIMEOUT, auto_decompress=False) as resp:
                out = web.StreamResponse(status=resp.status)
                for h in RESP_HEADERS:
                    if h in resp.headers:
                        out.headers[h] = resp.headers[h]
                for cookie in resp.headers.getall("Set-Cookie", []):
                    out.headers.add("Set-Cookie", cookie)
                await out.prepare(request)
                async for chunk in resp.content.iter_chunked(1 << 20):
                    await out.write(chunk)
                await out.write_eof()
                return out
        except ClientError:
            return web.Response(status=502, text="RAIDPool ist nicht erreichbar")

    get = post = put = delete = head = _proxy


def async_setup_share(hass: HomeAssistant, host: str, port: int) -> None:
    """View einmalig registrieren; das Ziel kann sich später ändern."""
    hass.data[DATA_SHARE] = (host, port)
    if not hass.data.get(f"{DATA_SHARE}_registered"):
        hass.http.register_view(RaidPoolShareView(hass))
        hass.data[f"{DATA_SHARE}_registered"] = True
