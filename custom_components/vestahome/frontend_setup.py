"""Serve package-owned code only; all private board data stays on authenticated WS."""

from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.components.panel_custom import async_register_panel
from homeassistant.setup import async_when_setup

from .frontend_revision import asset_revision

STATIC_URL = "/vestahome-static"
_SETUP_KEY = "vestahome_frontend"


def async_schedule_frontend(hass):
    """Do not force an HTTP/frontend server into headless installations or tests."""
    if _SETUP_KEY in hass.data:
        return
    hass.data[_SETUP_KEY] = {"registered": False}
    async_when_setup(hass, "frontend", async_register_frontend)


async def async_register_frontend(hass, _component):
    state = hass.data[_SETUP_KEY]
    if state["registered"]:
        return
    directory = Path(__file__).parent / "frontend"
    revision = await hass.async_add_executor_job(asset_revision, directory)
    versioned_url = f"{STATIC_URL}/{revision}"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(versioned_url, str(directory), False),
            StaticPathConfig(STATIC_URL, str(directory), False),
        ]
    )
    await async_register_panel(
        hass,
        frontend_url_path="vestahome",
        webcomponent_name="vestahome-workspace",
        sidebar_title="VestaHome",
        sidebar_icon="mdi:alpha-v-box-outline",
        module_url=f"{versioned_url}/index.js",
        require_admin=True,
    )
    state["registered"] = True
