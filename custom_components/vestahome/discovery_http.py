"""HA-hosted, credential-free product presence, not a pairing endpoint."""

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.setup import async_when_setup

from .discovery import PATH, RESPONSE

_KEY = "vestahome_discovery"


def async_schedule_discovery(hass):
    """Register only after HTTP setup; never start a server for discovery."""
    if _KEY in hass.data:
        return
    hass.data[_KEY] = {"registered": False, "ready": False}
    async_when_setup(hass, "http", _async_register)


async def _async_register(hass, _component):
    state = hass.data[_KEY]
    if not state["registered"]:
        hass.http.register_view(DiscoveryView(hass))
        state["registered"] = True


def async_set_discovery_ready(hass, ready):
    """Only completed integration setup may expose presence; stop always denies."""
    hass.data[_KEY]["ready"] = ready


class DiscoveryView(HomeAssistantView):
    """Expose only a constant package/protocol marker without authentication."""

    url = PATH
    name = "api:vestahome:discovery"
    requires_auth = False

    def __init__(self, hass):
        self._hass = hass

    async def get(self, _request):
        ready = self._hass.data.get(_KEY, {}).get("ready", False)
        if self._hass.is_stopping or not ready:
            return web.Response(status=503, headers={"Cache-Control": "no-store"})
        return web.Response(
            body=RESPONSE,
            content_type="application/json",
            headers={"Cache-Control": "no-store"},
        )
