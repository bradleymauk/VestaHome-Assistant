"""Real HA registries and static handlers, without binding a socket or loading UI assets."""

import asyncio
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import HomeAssistantHTTP
from homeassistant.components.http.cors import setup_cors
from homeassistant.const import EVENT_COMPONENT_LOADED

from custom_components.vestahome import async_setup
from custom_components.vestahome.frontend_revision import asset_revision
from custom_components.vestahome.frontend_setup import (
    CARD_RESOURCE_URL,
    STATIC_URL,
    WORKSPACE_LOADER_URL,
    WORKSPACE_REVISION_URL,
    async_register_frontend,
)
from tests.ha.ws_helpers import connection


@pytest.fixture
async def registered_http(hass):
    """Use the actual router/CORS setup, never HTTP component setup (which binds)."""
    http = HomeAssistantHTTP(
        hass,
        ssl_certificate=None,
        ssl_peer_certificate=None,
        ssl_key=None,
        server_host=["127.0.0.1"],
        server_port=0,
        trusted_proxies=[],
        ssl_profile="modern",
    )
    previous = hass.http
    hass.http = http
    setup_cors(http.app, [])
    hass.data[frontend.DATA_PANELS_CONFIG] = {}
    yield http
    await http.app.cleanup()
    hass.http = previous


@pytest.mark.parametrize("already_loaded", [False, True])
async def test_real_registration_handles_both_frontend_startup_orders(
    hass, registered_http, already_loaded
):
    if already_loaded:
        hass.config.components.add("frontend")
    assert await async_setup(hass, {})
    if not already_loaded:
        assert not frontend.async_panel_exists(hass, "vestahome")
        assert not list(registered_http.app.router.resources())
        hass.config.components.add("frontend")
        hass.bus.async_fire_internal(EVENT_COMPONENT_LOADED, {"component": "frontend"})
    await hass.async_block_till_done()
    panel = hass.data[frontend.DATA_PANELS]["vestahome"]
    assert panel.require_admin
    assert panel.sidebar_title == "VestaHome"
    revision = asset_revision(Path(__file__).parents[2] / "custom_components/vestahome/frontend")
    assert panel.config["_panel_custom"]["module_url"] == WORKSPACE_LOADER_URL
    assert panel.config["_panel_custom"]["name"] == "vestahome-workspace-loader"
    router = registered_http.app.router
    request = make_mocked_request("GET", WORKSPACE_REVISION_URL, app=registered_http.app)
    match = await router.resolve(request)
    response = await match.handler(request)
    assert response.text == revision
    assert response.headers["Cache-Control"] == "no-store"
    retry_path = f"{STATIC_URL}/{revision}-retry-1/session.js"
    request = make_mocked_request("GET", retry_path, app=registered_http.app)
    match = await router.resolve(request)
    response = await match.handler(
        make_mocked_request("GET", retry_path, app=registered_http.app, match_info=match)
    )
    assert isinstance(response, web.FileResponse)
    assert response._path.name == "session.js"
    resources = tuple(registered_http.app.router.resources())
    assert await async_setup(hass, {})
    await async_register_frontend(hass, "frontend")
    await hass.async_block_till_done()
    assert tuple(registered_http.app.router.resources()) == resources
    assert hass.data[frontend.DATA_PANELS]["vestahome"] is panel
    assert registered_http.runner is None


@pytest.mark.parametrize("asset", ["index.js", "editor.js", "session.js", "styles.js"])
@pytest.mark.parametrize("versioned", [False, True])
async def test_actual_static_handler_resolves_packaged_module(
    hass, registered_http, asset, versioned
):
    hass.config.components.add("frontend")
    assert await async_setup(hass, {})
    await hass.async_block_till_done()
    revision = asset_revision(Path(__file__).parents[2] / "custom_components/vestahome/frontend")
    base = f"{STATIC_URL}/{revision}" if versioned else STATIC_URL
    path = f"{base}/{asset}"
    match = await registered_http.app.router.resolve(
        make_mocked_request("GET", path, app=registered_http.app)
    )
    request = make_mocked_request("GET", path, app=registered_http.app, match_info=match)
    response = await match.handler(request)
    if path == CARD_RESOURCE_URL:
        assert response.content_type == "text/javascript"
        assert response.headers["Cache-Control"] == "no-store"
        assert response.text == f'import "{STATIC_URL}/{revision}/dashboard-card.js";\n'
        return
    assert isinstance(response, web.FileResponse)
    # FileResponse does not read the file until transport preparation. Inspect
    # its pinned aiohttp path here; starting a transport would violate isolation.
    expected = Path(__file__).parents[2] / "custom_components/vestahome/frontend" / asset
    assert response._path.resolve() == expected.resolve()
    assert expected.is_file()
    assert "Cache-Control" not in response.headers


@pytest.mark.parametrize("asset", ["missing.js", "../manifest.json", "%2e%2e/manifest.json"])
@pytest.mark.parametrize("versioned", [False, True])
async def test_static_handler_rejects_missing_and_outside_assets(
    hass, registered_http, asset, versioned
):
    hass.config.components.add("frontend")
    assert await async_setup(hass, {})
    await hass.async_block_till_done()
    revision = asset_revision(Path(__file__).parents[2] / "custom_components/vestahome/frontend")
    base = f"{STATIC_URL}/{revision}" if versioned else STATIC_URL
    path = f"{base}/{asset}"
    match = await registered_http.app.router.resolve(
        make_mocked_request("GET", path, app=registered_http.app)
    )
    request = make_mocked_request("GET", path, app=registered_http.app, match_info=match)
    try:
        response = await match.handler(request)
    except web.HTTPNotFound, web.HTTPForbidden:
        return
    else:
        assert isinstance(response, web.FileResponse)
        directory = Path(__file__).parents[2] / "custom_components/vestahome/frontend"
        assert response._path.resolve().is_relative_to(directory.resolve())
        # aiohttp defers missing-file stat/404 until prepare. The writer and
        # transport here are make_mocked_request's in-memory doubles, no sockets.
        request = make_mocked_request(
            "GET",
            path,
            app=registered_http.app,
            match_info=match,
            loop=asyncio.get_running_loop(),
        )
        # Normally AppRunner freezes signals before serving. Reproduce that
        # lifecycle step without creating its server or any listening socket.
        registered_http.app.freeze()
        await response.prepare(request)
        assert response.status == 404


@pytest.mark.parametrize("admin", [False, True])
async def test_real_panel_listing_respects_admin_permission(hass, registered_http, admin):
    hass.config.components.add("frontend")
    assert await async_setup(hass, {})
    await hass.async_block_till_done()
    websocket_api.async_register_command(hass, frontend.websocket_get_panels)
    client, replies = connection(hass, admin=admin)
    client.async_handle({"id": 1, "type": "get_panels"})
    assert replies[0]["success"]
    assert ("vestahome" in replies[0]["result"]) is admin
