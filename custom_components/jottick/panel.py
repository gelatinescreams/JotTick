import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

PANEL_URL = "jottick"
STATIC_URL = "/jottick_static"
FRONTEND_DIR = Path(__file__).parent / "frontend"
_STATIC_FLAG = f"{DOMAIN}_static_registered"


async def async_register_panel(hass: HomeAssistant, version: str) -> None:
    base_url = f"{STATIC_URL}/{version}"
    registered = hass.data.setdefault(_STATIC_FLAG, set())
    if base_url not in registered:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(base_url, str(FRONTEND_DIR), True)]
        )
        registered.add(base_url)
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, PANEL_URL)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="jottick-panel",
        sidebar_title="JotTick",
        sidebar_icon="mdi:notebook-check-outline",
        module_url=f"{base_url}/jottick-panel.js",
        embed_iframe=False,
        require_admin=False,
        config={"version": version},
    )


def async_remove_panel(hass: HomeAssistant) -> None:
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, PANEL_URL)
