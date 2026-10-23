"""Real HA view objects with synthetic hosts only; no socket or real configuration."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from custom_components.vestahome.discovery import PATH, RESPONSE
from custom_components.vestahome.discovery_http import (
    DiscoveryView,
    _async_register,
    async_schedule_discovery,
    async_set_discovery_ready,
)


def test_schedule_is_lazy_and_idempotent():
    hass = SimpleNamespace(data={})
    with patch("custom_components.vestahome.discovery_http.async_when_setup") as when:
        async_schedule_discovery(hass)
        async_schedule_discovery(hass)
    when.assert_called_once_with(hass, "http", _async_register)
    assert not hass.data["vestahome_discovery"]["ready"]


async def test_registration_and_presence_require_completed_setup_and_deny_stop():
    register = Mock()
    hass = SimpleNamespace(data={}, is_stopping=False, http=SimpleNamespace(register_view=register))
    with patch("custom_components.vestahome.discovery_http.async_when_setup"):
        async_schedule_discovery(hass)
    await _async_register(hass, "http")
    await _async_register(hass, "http")
    register.assert_called_once()
    view = register.call_args.args[0]
    assert isinstance(view, DiscoveryView)
    assert view.url == PATH and view.requires_auth is False
    assert (await view.get(None)).status == 503
    async_set_discovery_ready(hass, True)
    response = await view.get(None)
    assert response.status == 200 and response.body == RESPONSE
    assert response.content_type == "application/json"
    assert response.headers["Cache-Control"] == "no-store"
    async_set_discovery_ready(hass, False)
    assert (await view.get(None)).status == 503
    async_set_discovery_ready(hass, True)
    hass.is_stopping = True
    assert (await view.get(None)).status == 503
