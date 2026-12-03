"""Eigener Eintrag „Dateien“ in der HA-Seitenleiste: der RAIDPool-Dateimanager ohne Umweg über RAIDPool."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

PANEL_URL = "raidpool-dateien"
STATIC_URL = "/raidpool_static"
DATA_STATIC = f"{DOMAIN}_panel_static"
DATA_PANEL = f"{DOMAIN}_panel_slug"


async def async_update_panel(hass: HomeAssistant, slug: str | None, enabled: bool, ingress_url: str | None = None) -> None:
    """Eintrag anlegen, anpassen oder entfernen – je nach Einstellung in RAIDPool."""
    want = (slug, ingress_url) if (enabled and slug) else None
    have = hass.data.get(DATA_PANEL)
    if want == have:
        return
    if have:
        async_remove_panel(hass)
    if not want:
        return
    if not hass.data.get(DATA_STATIC):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), False)]
        )
        hass.data[DATA_STATIC] = True
    frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)   # Rest von vorher
    lang = (hass.config.language or "en").split("-")[0]
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="raidpool-files-panel",
        sidebar_title="Dateien" if lang == "de" else "Files",
        sidebar_icon="mdi:folder-multiple",
        module_url=f"{STATIC_URL}/raidpool-panel.js?v=5",
        config={"slug": want[0], "ingress_url": want[1]},
        require_admin=False,   # alle Benutzer; HA-Ordner und Terminal sieht nur, wer Admin ist
    )
    hass.data[DATA_PANEL] = want


def async_remove_panel(hass: HomeAssistant) -> None:
    """Eintrag aus der Seitenleiste nehmen."""
    if hass.data.pop(DATA_PANEL, None):
        frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
