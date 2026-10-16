"""Real Chromium + installed HA frontend; synthetic auth and board I/O only."""

import json
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from aiohttp import web
from playwright.async_api import async_playwright, expect

from custom_components.vestahome.domain.message import LogicalMessage
from tools.bootstrap_ha_browser import check_browser_review

ROOT = Path(__file__).parents[1]


def allowed_url(url, origin, websocket=False):
    value, target = urlsplit(url), urlsplit(origin)
    return (
        value.scheme == ("ws" if websocket else "http")
        and value.hostname == "127.0.0.1"
        and value.port == target.port
        and not value.username
        and not value.password
    )


@pytest.fixture
async def browser_page(installation, tmp_path, closed_auth_responses):
    _, origin, token, _ = installation
    report = check_browser_review()
    failures, blocked, command_errors = [], [], []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=str(ROOT / "artifacts/browser-bin" / report["browser"]["executable"]),
            headless=True,
            chromium_sandbox=False,
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "TMPDIR": str(tmp_path)},
            args=["--disable-background-networking", "--disable-component-update"],
        )
        assert browser.version == report["browser"]["version"]
        context = await browser.new_context(
            service_workers="block", viewport={"width": 1280, "height": 1000}
        )
        try:

            async def route_request(route):
                if allowed_url(route.request.url, origin):
                    await route.continue_()
                else:
                    blocked.append(urlsplit(route.request.url).hostname)
                    await route.abort()

            async def route_socket(route):
                if allowed_url(route.url, origin, websocket=True):
                    route.connect_to_server()
                else:
                    blocked.append(urlsplit(route.url).hostname)
                    await route.close()

            await context.route("**/*", route_request)
            await context.route_web_socket("**/*", route_socket)
            # Pinned HA token_storage.ts accepts this in-memory cache. This is a
            # generated synthetic-user token, never a local key or saved profile.
            tokens = {
                "hassUrl": origin,
                "clientId": origin,
                "access_token": token,
                "refresh_token": "synthetic-unused",
                "expires_in": 1800,
                "expires": int(time.time() * 1000) + 1_800_000,
            }
            await context.add_init_script(
                "if(location.origin==="
                + json.dumps(origin)
                + ")window.__tokenCache="
                + json.dumps({"tokens": tokens, "writeEnabled": False})
                + ";"
            )
            await context.add_init_script("""
                window.__syntheticRejections = [];
                addEventListener('unhandledrejection', event => {
                  const reason = event.reason;
                  window.__syntheticRejections.push({code:reason?.code, message:reason?.message});
                });
            """)
            page = await context.new_page()
            page.set_default_timeout(15_000)
            page.on("pageerror", lambda error: failures.append(str(error)))

            def observe_socket(socket):
                commands = {}

                def sent(payload):
                    message = json.loads(payload)
                    if isinstance(message, dict) and "id" in message:
                        commands[message["id"]] = message.get("type")

                def received(payload):
                    decoded = json.loads(payload)
                    for message in decoded if isinstance(decoded, list) else [decoded]:
                        if message.get("success") is False:
                            command_errors.append(
                                {
                                    "type": commands.get(message.get("id")),
                                    "code": message.get("error", {}).get("code"),
                                }
                            )

                socket.on("framesent", sent)
                socket.on("framereceived", received)

            page.on("websocket", observe_socket)
            prepare = web.WebSocketResponse.prepare

            async def track_response(response, request):
                if not any(response is previous for previous in closed_auth_responses):
                    closed_auth_responses.append(response)
                return await prepare(response, request)

            # Reuse only the documented pinned-upstream closed-heartbeat cleanup
            # after server drain; never patch browser/HA lifecycle behavior.
            with patch.object(web.WebSocketResponse, "prepare", track_response):
                yield page, origin
        finally:
            if "page" in locals() and not page.is_closed():
                failures.extend(
                    json.dumps(item)
                    for item in await page.evaluate("window.__syntheticRejections || []")
                )
            await context.close()
            await browser.close()
    assert not blocked, "Browser attempted a destination outside its disposable HA origin."
    assert not failures, (
        "Browser JavaScript errors: "
        + "; ".join(failures)
        + "; command codes: "
        + json.dumps(command_errors)
    )


@pytest.mark.parametrize("width", [1280, 390])
async def test_real_workspace_typing_undo_send_keeps_observed_current(
    installation, browser_page, width
):
    _, _, _, entry_id = installation
    page, origin = browser_page
    await page.set_viewport_size({"width": width, "height": 1000})
    with (
        patch(
            "custom_components.vestahome.coordinator.async_verify_connection",
            return_value=LogicalMessage.blank(),
        ),
        patch("custom_components.vestahome.coordinator.async_publish_message") as publish,
    ):
        await page.goto(f"{origin}/vestahome?entry_id={entry_id}")
        workspace = page.locator("vestahome-workspace")
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        current = workspace.locator("[data-current]")
        preview = workspace.locator("[data-draft]")
        await expect(current.locator(".cell")).to_have_count(132)
        await expect(preview.locator(".cell")).to_have_count(132)
        assert (await current.bounding_box())["y"] < (await preview.bounding_box())["y"]
        assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        observed = await current.inner_text()
        await workspace.locator("[data-type]").click()
        await page.keyboard.insert_text("HI")
        await expect(preview.locator(".cell").nth(0)).to_have_text("H")
        await expect(preview.locator(".cell").nth(1)).to_have_text("I")
        await workspace.locator("[data-undo]").click()
        await expect(preview.locator(".cell").nth(0)).to_have_text("")
        await workspace.locator("[data-redo]").click()
        await expect(preview.locator(".cell").nth(0)).to_have_text("H")
        publish.assert_not_awaited()
        await workspace.locator("[data-send]").click()
        await expect(workspace.locator("[data-notice]")).to_contain_text("Checking observed board")
        publish.assert_awaited_once()
        assert publish.call_args.args[2].bits[0][:2] == ("H", "I")
        assert await current.inner_text() == observed


async def test_real_dashboard_card_loads_and_compose_opens_workspace(installation, browser_page):
    client, origin, token, entry_id = installation
    async with client.ws_connect(origin + "/api/websocket") as websocket:
        assert (await websocket.receive_json())["type"] == "auth_required"
        await websocket.send_json({"type": "auth", "access_token": token})
        assert (await websocket.receive_json())["type"] == "auth_ok"
        config = {
            "views": [
                {
                    "title": "Synthetic board",
                    "path": "board",
                    "cards": [
                        {
                            "type": "custom:vestahome-board-card",
                            "entry_id": entry_id,
                            "finish": "Black",
                        }
                    ],
                }
            ]
        }
        for identifier, command in enumerate(
            [
                {
                    "type": "lovelace/resources/create",
                    "res_type": "module",
                    "url": "/vestahome-static/index.js",
                },
                {
                    "type": "lovelace/dashboards/create",
                    "title": "Synthetic dashboard",
                    "url_path": "synthetic-board",
                },
                {
                    "type": "lovelace/config/save",
                    "url_path": "synthetic-board",
                    "config": config,
                },
            ],
            1,
        ):
            await websocket.send_json({"id": identifier, **command})
            assert (await websocket.receive_json())["success"]
    page, _ = browser_page
    await page.goto(origin + "/synthetic-board/board")
    card = page.locator("vestahome-board-card")
    await expect(card).to_have_count(1)
    await expect(card.locator("[data-current] .cell")).to_have_count(132)
    await expect(card.locator("[data-name]")).to_have_text("Synthetic room")
    assert await card.locator("[data-input]").count() == 0
    await card.locator("[data-compose]").click()
    await expect(page.locator("vestahome-workspace [data-send]")).to_be_enabled()
    assert urlsplit(page.url).path == "/vestahome"
