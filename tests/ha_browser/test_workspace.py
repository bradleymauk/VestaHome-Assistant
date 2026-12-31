"""Real reviewed browsers + installed HA frontend; synthetic auth and board I/O only."""

import asyncio
import json
import re
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from aiohttp import web
from playwright.async_api import async_playwright, expect
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.presentation import review_metadata
from tests.ha_browser.library_ui import dismiss_tooltip, select_category
from tools.bootstrap_ha_browser import browser_entries, check_browser_review
from tools.build_private_preview import MODULES, review_module_path
from tools.run_ha_browser_tests import browser_engines

ROOT = Path(__file__).parents[2]


def allowed_url(url, origin, websocket=False):
    value, target = urlsplit(url), urlsplit(origin)
    return (
        value.scheme == ("ws" if websocket else "http")
        and value.hostname == "127.0.0.1"
        and value.port == target.port
        and not value.username
        and not value.password
    )


@pytest.fixture(params=browser_engines())
def browser_engine(request):
    return request.param


@pytest.fixture
async def browser_page(installation, tmp_path, closed_auth_responses, browser_engine):
    _, origin, token, _ = installation
    report = check_browser_review()
    reviewed = next(
        browser for browser in browser_entries(report) if browser["engine"] == browser_engine
    )
    failures, blocked, command_errors = [], [], []
    async with async_playwright() as playwright:
        options = (
            {
                "chromium_sandbox": False,
                "args": ["--disable-background-networking", "--disable-component-update"],
            }
            if browser_engine == "chromium"
            else {}
        )
        browser = await getattr(playwright, browser_engine).launch(
            executable_path=str(ROOT / "artifacts/browser-bin" / reviewed["executable"]),
            headless=True,
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "TMPDIR": str(tmp_path)},
            **options,
        )
        context = None
        try:
            assert browser.version == reviewed["version"]
            context = await browser.new_context(
                service_workers="block", viewport={"width": 1280, "height": 1000}
            )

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
            try:
                if "page" in locals() and not page.is_closed():
                    workspace = page.locator("vestahome-workspace")
                    if await workspace.count():
                        print(
                            "Synthetic workspace ownership:",
                            await workspace.evaluate("""element=>{
                              const p=element.libraryPanel,r=element.shadowRoot;
                              return {view:p?.view,working:p?.working,unresolved:p?.client.unresolved,
                                pendingPhase:p?.client.pending?.phase,pendingCommand:p?.client.pending?.command,
                                inlineCategory:Boolean(p?.inlineCategory),inlineSaved:Boolean(p?.inlineSaved),
                                selectedCount:p?.deletedSelection?.size,savedCount:p?.savedSelection?.size,
                                pageSize:p?.pageEntries.length,offset:p?.galleryOffset,drag:Boolean(p?.drag),
                                epoch:p?.epoch,activeTag:r.activeElement?.tagName,
                                dialogs:[...r.querySelectorAll('dialog[open]')].map(d=>d.className)};
                            }"""),
                        )
                    failures.extend(
                        json.dumps(item)
                        for item in await page.evaluate("window.__syntheticRejections || []")
                    )
            finally:
                try:
                    if context is not None:
                        await context.close()
                finally:
                    await browser.close()
    assert not blocked, "Browser attempted a destination outside its disposable HA origin."
    if command_errors:
        print("Synthetic WebSocket negative replies:", json.dumps(command_errors))
    assert not failures, (
        "Browser JavaScript errors: "
        + "; ".join(failures)
        + "; command codes: "
        + json.dumps(command_errors)
    )


@pytest.mark.parametrize("width", [1280, 800])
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
        await expect(workspace.get_by_role("button", name="Library", exact=True)).to_be_enabled()
        current = workspace.locator("[data-current]")
        preview = workspace.locator("[data-draft]")
        await expect(current.locator(".cell")).to_have_count(132)
        await expect(preview.locator(".cell")).to_have_count(132)
        assert (await current.bounding_box())["y"] < (await preview.bounding_box())["y"]
        assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        observed = await current.inner_text()
        await workspace.locator("[data-input]").focus()
        await page.keyboard.insert_text("HI")
        await expect(preview.locator(".cell").nth(0)).to_have_text("H")
        await expect(preview.locator(".cell").nth(1)).to_have_text("I")
        await workspace.locator("[data-input]").press("Control+z")
        await expect(preview.locator(".cell").nth(0)).to_have_text("")
        await workspace.locator("[data-input]").press("Control+y")
        await expect(preview.locator(".cell").nth(0)).to_have_text("H")
        publish.assert_not_awaited()
        await workspace.locator("[data-send]").click()
        await expect(workspace.locator("main [data-notice]")).not_to_be_visible()
        await expect(workspace.locator("main [data-refresh]")).to_be_enabled()
        # An acknowledged physical send remains fenced during observed readback.
        assert await workspace.evaluate(
            "element=>!element.session.busy&&element.session.state.publish_status==='acknowledged'"
        )
        publish.assert_awaited_once()
        assert publish.call_args.args[2].bits[0][:2] == ("H", "I")
        assert await current.inner_text() == observed


@pytest.fixture
async def product_review_store():
    """Disposable production owners, never a second Library model or live HA."""
    from tools.review_library import ReviewLibrary

    owner = ReviewLibrary()
    await asyncio.to_thread(owner.__enter__)
    try:
        yield owner
    finally:
        await asyncio.to_thread(owner.__exit__, None, None, None)


async def test_synthetic_library_save_overwrite_recovery_and_undoable_load(
    installation, browser_page, product_review_store
):
    page, origin = browser_page
    prefix = "/synthetic-library-review/"
    template = (ROOT / "tests/frontend/workspace-review.html").read_text(encoding="utf-8")
    html = (
        template.replace(
            "__TYPING_METADATA__", json.dumps(review_metadata()).replace("<", "\\u003c")
        )
        .replace("__PREVIEW_VERSION__", "product-review-test")
        .replace("__REVIEW_LIBRARY_TOKEN__", product_review_store.token)
    )
    assets = {"index.html": html}
    for name in MODULES:
        assets[name] = (ROOT / review_module_path(name)).read_text(encoding="utf-8")

    async def synthetic_asset(route):
        name = urlsplit(route.request.url).path.removeprefix(prefix)
        await route.fulfill(
            status=200 if name in assets else 404,
            content_type="text/html" if name == "index.html" else "text/javascript",
            body=assets.get(name, "Not found"),
        )

    transport = asyncio.Lock()
    library_versions = set()

    async def production_transport(route):
        request = route.request
        assert request.method == "POST"
        assert product_review_store.authorizes(request.headers.get("x-vestahome-review"))
        # This boundary owns one disposable synchronous review worker. Serialize
        # its HTTP bridge; it has no HA LibraryWork request-admission queue.
        command = json.loads(request.post_data)
        if command["type"] == "vestahome/library" and command["action"] == "request":
            library_versions.add(json.loads(command["payload"]).get("version"))
        async with transport:
            result = await asyncio.to_thread(product_review_store.request, command)
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(result))

    await page.route(origin + prefix + "**", synthetic_asset)
    await page.route(origin + "/__review/library", production_transport)
    await page.set_viewport_size({"width": 1280, "height": 1100})
    await page.goto(origin + prefix + "index.html")
    workspace = page.locator("vestahome-workspace")
    capture = workspace.locator("[data-input]")
    current = await workspace.locator("[data-current]").inner_text()
    await capture.focus()
    await page.keyboard.insert_text("HELLO")
    await workspace.locator("button[data-save-board]").click()
    save = workspace.locator("[data-permanent-save]")
    name = save.locator("[data-library-name]")
    await expect(save.get_by_role("button", name="save", exact=True)).to_be_disabled()
    await name.fill("CI recovery board")
    await save.get_by_role("button", name="save", exact=True).click()
    await expect(save).not_to_be_visible()
    await page.reload()
    await workspace.locator("[data-library]").click()
    library = workspace.locator("[data-permanent-library]")
    await select_category(library, "Saved")
    item = library.locator("[data-item]").filter(has_text="CI recovery board")
    await item.click()
    preview = library.locator("[data-detail]")
    await expect(preview.locator(".cell").first).to_have_text("H")
    # Boards uses its responsive preview; the retired Saved inline width is
    # no longer a cross-surface geometry reference for the Schedule editor.
    bounds = await preview.bounding_box()
    container = await library.locator("[data-library-detail]").bounding_box()
    assert bounds is not None and container is not None
    assert bounds["width"] <= container["width"]
    await library.locator("[data-load]").click()
    await expect(capture).to_be_focused()
    await capture.press("Home")
    await page.keyboard.insert_text("WORLD")
    await workspace.locator("[data-library]").click()
    await select_category(library, "Saved")
    await item.click()
    await library.locator("[data-load]").click()
    await expect(workspace.locator("[data-draft] .cell").first).to_have_text("H")
    await capture.press("Control+z")
    await expect(workspace.locator("[data-draft] .cell").first).to_have_text("W")
    await workspace.locator("button[data-save-board]").click()
    await name.fill("CI RECOVERY BOARD")
    await save.get_by_role("button", name="save", exact=True).click()
    overwrite = workspace.locator("dialog[data-overwrite-review][open]")
    await expect(overwrite).to_have_accessible_name("Overwrite existing board")
    await expect(overwrite.locator("[data-summary]")).to_have_text("CI recovery board:")
    await expect(overwrite.locator("[data-before] .cell").first).to_have_text("H")
    await expect(overwrite.locator("[data-after] .cell").first).to_have_text("W")
    await expect(overwrite.locator("[data-close]")).to_be_focused()
    await page.keyboard.press("Escape")
    await expect(overwrite).not_to_be_visible()
    await expect(save).to_be_visible()
    await expect(name).to_have_value("CI RECOVERY BOARD")
    await save.get_by_role("button", name="save", exact=True).click()
    await overwrite.locator("[data-submit]").click()
    await expect(overwrite).not_to_be_visible()
    await expect(save).not_to_be_visible()
    await workspace.locator("[data-library]").click()
    await library.locator('[data-view="deleted"]').click()
    await library.locator("[data-item]").filter(has_text="CI recovery board").click()
    await expect(library.locator("[data-inline-board-preview] .cell").first).to_have_text("H")
    await library.locator('[data-deleted-action="restore"]').click()
    await select_category(library, "Saved")
    await expect(
        library.locator("[data-item]").filter(has_text="CI recovery board (restored 1)")
    ).to_be_visible()
    await library.get_by_role("button", name="Close", exact=True).click()
    await verify_schedule_review(page, workspace, current)
    assert library_versions == {2}


async def verify_schedule_review(page, workspace, current):
    """Use actual SchedulePanel/SQL; no publish command, timer or alternative rows."""
    await workspace.locator("[data-open-manage]").click()
    manage = workspace.locator(".manage-panel")
    await manage.get_by_role("tab", name="Schedule", exact=True).click()
    scheduling = workspace.locator(".schedule-panel")
    # Opening the embedded Note journal initializes the installation ledger.
    await expect(scheduling.locator('[data-rows][data-list-state="empty"]')).to_be_visible()
    await expect(scheduling.locator("[data-initialize]")).not_to_be_visible()
    await dismiss_tooltip(workspace, page)
    await manage.get_by_role("tab", name="Schedule", exact=True).press("Escape")
    await expect(manage).not_to_be_visible()
    await workspace.locator(".publish-group [data-schedule]").click()
    timing = workspace.locator(".publish-group")
    await expect(timing).to_have_attribute("data-schedule-mode", "true")
    await expect(workspace.locator(".schedule-editor")).not_to_be_visible()
    date_button = timing.get_by_role("button", name="Choose schedule date and time", exact=False)
    for width in (1280, 900):
        await page.set_viewport_size({"width": width, "height": 1100})
        bounds = await date_button.bounding_box()
        assert bounds is not None and bounds["x"] >= 0
        assert bounds["x"] + bounds["width"] <= width
    # Exercise the visible calendar; its hidden datetime input is an adapter,
    # not a second schedule editor or a way to bypass user input validation.
    await date_button.click()
    calendar = timing.locator(".schedule-calendar:popover-open")
    await calendar.get_by_role("button", name="Next month", exact=True).click()
    await calendar.locator(".schedule-calendar-days button").first.click()
    await calendar.get_by_role("button", name="Apply", exact=True).click()
    await timing.locator("[data-repeat]").select_option("weekly")
    await workspace.locator("[data-send]").click()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await workspace.locator("[data-open-manage]").click()
    await manage.get_by_role("tab", name="Schedule", exact=True).click()
    await expect(scheduling.locator(".schedule-row")).to_have_count(1)
    await dismiss_tooltip(workspace, page)
    await page.keyboard.press("Escape")
    await expect(manage).not_to_be_visible()
    assert await workspace.locator("[data-current]").inner_text() == current
    await expect(page.locator("#count")).to_contain_text("0 simulated sends")


async def configure_dashboard(installation):
    """Create only this fixture's explicit synthetic dashboard through real HA commands."""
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


async def test_real_dashboard_card_loads_and_compose_opens_workspace(installation, browser_page):
    await configure_dashboard(installation)
    _, origin, _, _ = installation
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


async def open_workspace(installation, browser_page, width=1280):
    """Wait for authenticated readiness, without forcing clicks or changing UI state."""
    _, _, _, entry_id = installation
    page, origin = browser_page
    await page.set_viewport_size({"width": width, "height": 1000})
    await page.goto(f"{origin}/vestahome?entry_id={entry_id}")
    workspace = page.locator("vestahome-workspace")
    await expect(workspace.locator("[data-send]")).to_be_enabled(timeout=15000)
    return workspace


async def test_local_settings_save_cancel_reload_and_deferred_templates(installation, browser_page):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    settings_button = workspace.get_by_role("button", name="Settings", exact=True)
    await settings_button.click()
    settings = workspace.get_by_role("dialog", name="Settings", exact=True)
    await expect(settings.get_by_role("tab", name="Vestaboards", exact=True)).to_have_attribute(
        "aria-selected", "true"
    )
    await settings.get_by_role("tab", name="Application", exact=True).click()
    await expect(settings.get_by_role("tab", name="Vestaboards", exact=True)).to_be_visible()
    speed = settings.get_by_role("spinbutton", name="Flap animation speed (1–5)", exact=True)
    enabled = settings.get_by_role(
        "checkbox", name="Use physical flap animation for previews", exact=True
    )
    await expect(speed).to_have_value("4")
    await expect(enabled).to_be_checked()
    await speed.fill("2")
    await enabled.uncheck()
    await expect(speed).to_be_disabled()
    await settings.get_by_role("button", name="save", exact=True).click()
    await expect(settings.locator("[data-save]")).to_have_attribute("data-saved-feedback", "")
    await expect(settings.locator("[data-status]")).to_be_empty()
    await enabled.check()
    await expect(speed).to_be_enabled()
    await speed.fill("5")
    await expect(settings.locator("[data-status]")).to_have_text("")
    await dismiss_tooltip(workspace, page)
    await speed.press("Escape")
    await expect(settings).not_to_be_visible()
    await expect(settings_button).to_be_focused()
    await settings_button.click()
    await settings.get_by_role("tab", name="Application", exact=True).click()
    await expect(speed).to_have_value("2")
    await expect(enabled).not_to_be_checked()
    await expect(speed).to_be_disabled()
    await enabled.check()
    await speed.fill("3")
    await settings.get_by_role("button", name="cancel", exact=True).click()
    await settings_button.click()
    await settings.get_by_role("tab", name="Application", exact=True).click()
    await expect(speed).to_have_value("2")
    await expect(enabled).not_to_be_checked()
    await settings.get_by_role("tab", name="Quiet Hours", exact=True).click()
    await expect(settings.locator("#settings-scheduling h3")).to_have_text("Quiet Hours")
    await expect(settings.locator("[data-shared-quiet]")).to_contain_text(
        "An end earlier than the start is the following morning."
    )
    await expect(settings.get_by_role("button", name="Close", exact=True)).to_be_visible()
    await expect(settings.get_by_role("tabpanel")).to_have_accessible_name("Quiet Hours")
    await settings.get_by_role("button", name="Close", exact=True).click()
    await expect(settings_button).to_be_focused()
    await page.reload()
    await settings_button.click()
    await settings.get_by_role("tab", name="Application", exact=True).click()
    await expect(speed).to_have_value("2")
    await expect(enabled).not_to_be_checked()
    await expect(
        settings.get_by_role("combobox", name="Board appearance", exact=True)
    ).to_have_count(0)
    await settings.get_by_role("button", name="Close", exact=True).click()
    await workspace.get_by_role("button", name="Library", exact=True).click()
    library = workspace.get_by_role("dialog", name="VestaHome Assistant library", exact=True)
    await expect(library.get_by_role("button", name="Templates", exact=True)).to_have_count(0)


async def test_board_preferences_save_cancel_escape_and_reload_without_publication(
    installation, browser_page
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    _, _, _, entry_id = installation
    before = await workspace.locator("[data-draft]").inner_html()
    settings_button = workspace.get_by_role("button", name="Settings", exact=True)
    await settings_button.click()
    settings = workspace.get_by_role("dialog", name="Settings", exact=True)
    row = settings.locator(f'[data-board-id="{entry_id}"]')
    preferred = row.locator(".settings-board-default")
    await expect(preferred).to_be_enabled()
    if await preferred.get_attribute("aria-pressed") != "true":
        await preferred.click()
    await row.locator(".edit-button").click()
    editor = workspace.locator(".settings-board-editor")
    white = editor.get_by_role("button", name="White", exact=True)
    black = editor.get_by_role("button", name="Black", exact=True)
    await workspace.evaluate("""element=>{
      const panel=element.settingsPanel.boards;
      for(const [owner,key,phase] of [[panel.client,'save','native'],[panel.metadata,'synchronize','metadata']]){
        const original=owner[key].bind(owner);
        owner[key]=async(...args)=>{try{return await original(...args);}catch(error){
          element.syntheticBoardSaveFailure={phase,family:error.name,reason:error.message};throw error;}};
      }
    }""")
    await white.click()
    await editor.get_by_role("button", name="save board", exact=True).click()
    try:
        await expect(editor).not_to_be_visible(timeout=15000)
    finally:
        if await editor.is_visible():
            print(
                "Synthetic board save stage:",
                await workspace.evaluate("""element=>{
                  const panel=element.settingsPanel.boards;
                  return {failure:element.syntheticBoardSaveFailure,busy:panel.busy,
                    uncertain:panel.client.uncertain,metadataState:panel.metadata.client.current?.state,
                    metadataPending:Boolean(panel.metadata.client.pending)};
                }"""),
            )
    await expect(workspace).to_have_attribute("finish", "White")
    assert await workspace.locator("[data-draft]").inner_html() == before
    await row.locator(".edit-button").click()
    await black.click()
    await editor.get_by_role("button", name="cancel", exact=True).click()
    await preferred.click()
    await settings.locator("[data-board-cancel]").click()
    await settings_button.click()
    await expect(preferred).to_have_attribute("aria-pressed", "true")
    await row.locator(".edit-button").click()
    await expect(white).to_have_attribute("aria-pressed", "true")
    await black.click()
    await dismiss_tooltip(workspace, page)
    await black.press("Escape")
    await expect(editor).not_to_be_visible()
    await expect(settings).to_be_visible()
    await settings.get_by_role("button", name="Close", exact=True).click()
    await page.reload()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace).to_have_attribute("finish", "White")
    await settings_button.click()
    await expect(preferred).to_have_attribute("aria-pressed", "true")
    await row.locator(".edit-button").click()
    await expect(white).to_have_attribute("aria-pressed", "true")


async def test_settings_categories_diagnostics_about_share_library_and_preserve_draft(
    installation, browser_page
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    before = await workspace.locator("[data-draft]").inner_html()
    settings_button = workspace.get_by_role("button", name="Settings", exact=True)
    await settings_button.click()
    settings = workspace.get_by_role("dialog", name="Settings", exact=True)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await settings.get_by_role("tab", name="Categories", exact=True).click()
        await settings.locator("#settings-category-boards-body [data-category-add]").click()
        create = workspace.locator("dialog[data-compact-category]:has([data-create-cancel])")
        await create.get_by_role("textbox").fill("Settings category")
        await create.get_by_role("button", name="add", exact=True).click()
        row = settings.get_by_role("group", name="Settings category", exact=True)
        await expect(row).to_be_visible()
        await row.get_by_role("button", name="edit — Settings category", exact=True).click()
        await row.get_by_role("textbox").fill("Unsaved category")
        await dismiss_tooltip(workspace, page)
        await row.get_by_role("textbox").press("Escape")
        await expect(settings).to_be_visible()
        await expect(row.get_by_role("textbox")).to_have_count(0)
        await row.get_by_role("button", name="edit — Settings category", exact=True).click()
        await row.get_by_role("textbox").fill("Settings renamed")
        await row.get_by_role("button", name="save", exact=True).click()
        await expect(
            settings.get_by_role("group", name="Settings renamed", exact=True)
        ).to_be_visible()
        saved = settings.get_by_role("group", name="Saved", exact=True)
        await expect(saved).to_have_count(0)
        await settings.get_by_role("tab", name="Diagnostics", exact=True).click()
        data_tab = settings.get_by_role("tab", name="Data", exact=True)
        await expect(data_tab).to_have_attribute("aria-selected", "true")
        data = settings.get_by_role("tabpanel", name="Data", exact=True)
        await expect(data.get_by_role("heading", name="Attribution capacity")).to_be_visible()
        await expect(data.get_by_role("rowheader", name="Total")).to_be_visible()
        storage = settings.locator("[data-storage-toolbar]")
        refresh = storage.get_by_role("button", name="refresh", exact=True)
        captured = storage.get_by_role("status")
        await expect(refresh).to_be_enabled()
        await expect(captured).to_contain_text("Snapshot at")
        await settings.get_by_role("tab", name="Schema", exact=True).click()
        schema = settings.get_by_role("tabpanel", name="Schema", exact=True)
        await expect(schema.get_by_role("rowheader", name="Library", exact=True)).to_be_visible()
        await expect(refresh).to_be_enabled()
        await expect(captured).to_contain_text("Snapshot at")
        await settings.get_by_role("tab", name="Library", exact=True).click()
        await expect(storage).to_be_hidden()
        await expect(settings.locator("[data-diagnostics-rows]")).to_contain_text("Library")
        await expect(settings.locator("[data-diagnostics-refresh]")).to_be_enabled()
        await expect(settings.locator("[data-diagnostics-status]")).to_be_empty()
        await expect(
            settings.locator("[data-diagnostics-rows]")
            .get_by_text("Library", exact=True)
            .locator("xpath=following-sibling::dd[1]")
        ).to_have_text("ready")
        await settings.get_by_role("tab", name="About", exact=True).click()
        await expect(
            settings.get_by_role("link", name="Official Vestaboard website")
        ).to_have_attribute("href", "https://www.vestaboard.com/")
        await expect(settings.locator("[data-about-info]")).to_contain_text("frontend package")
        await expect(workspace.locator("[data-draft]")).to_have_js_property("innerHTML", before)
        publish.assert_not_awaited()
    await page.keyboard.press("Escape")
    await expect(settings).not_to_be_visible()
    await expect(settings_button).to_be_focused()
    await page.reload()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await settings_button.click()
    await settings.get_by_role("tab", name="Categories", exact=True).click()
    await expect(settings.get_by_role("group", name="Settings renamed", exact=True)).to_be_visible()


async def select_last_cell(workspace):
    """Use the editor's public keyboard navigation, not removed selectors."""
    await workspace.locator("[data-input]").press("End")
    await expect(workspace.locator("#position")).to_contain_text("Row 6, column 22")


@pytest.mark.parametrize("width", [1280, 800])
async def test_accessible_status_and_focus_recovery(installation, browser_page, width):
    workspace = await open_workspace(installation, browser_page, width)
    await expect(workspace.get_by_role("region", name="Live board", exact=True)).to_have_count(1)
    current = workspace.get_by_role("img")
    await expect(current).to_have_accessible_name(re.compile(r"^Synthetic room\.(?:\s*\.){5}$"))
    await expect(current).to_have_attribute("aria-describedby", "read-health")
    health = workspace.locator("[data-health]")
    notice = workspace.locator("main [data-notice]")
    for status in (health, notice):
        await expect(status).to_have_attribute("role", "status")
        await expect(status).to_have_attribute("aria-atomic", "true")
    capture = workspace.get_by_role("textbox", name="Editable preview board.", exact=False)
    await expect(capture).to_have_attribute("aria-describedby", "position")
    await workspace.locator("[data-input]").focus()
    page, _ = browser_page
    await page.keyboard.type("a")
    draft = await workspace.locator("[data-draft] .cell").all_text_contents()
    with patch(
        "custom_components.vestahome.coordinator.async_verify_connection",
        return_value=LogicalMessage.blank(),
    ):
        await workspace.get_by_role("button", name="Refresh current board", exact=True).click()
        await expect(
            workspace.get_by_role("button", name="Refresh current board", exact=True)
        ).to_be_focused()
        await expect(notice).not_to_be_visible()
    # Repeated unrelated status rendering must neither replace live-region text
    # nodes nor steal focus from the editor after completion.
    await workspace.locator("[data-input]").focus()
    assert await workspace.evaluate("""element => {
        const node=element.health.firstChild;
        element.update(); element.update();
        return node===element.health.firstChild;
    }""")
    await expect(capture).to_be_focused()
    # Exercise the actual connection-loss callback without stopping the owner's
    # HA, closing its sockets, changing credentials or publishing any content.
    await workspace.evaluate("element => element.session.onLost()")
    await expect(health).to_have_text("Reconnecting · last observed board")
    await expect(notice).to_contain_text("Connection lost")
    await expect(workspace.locator("[data-send]")).to_be_disabled()
    reconnect = workspace.get_by_role("alertdialog", name="Reconnecting to VestaHome")
    await expect(reconnect.get_by_role("heading")).to_be_focused()
    assert await workspace.locator("[data-draft] .cell").all_text_contents() == draft
    await reconnect.get_by_role("button", name="Reconnect", exact=True).click()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(reconnect).not_to_be_visible()
    await expect(capture).to_be_focused()
    assert await workspace.locator("[data-draft] .cell").all_text_contents() == draft


async def test_host_theme_tokens_preserve_product_contrast_and_focus(installation, browser_page):
    workspace = await open_workspace(installation, browser_page, 800)
    # Explicit accessible synthetic custom theme, not certification of arbitrary
    # user-provided color combinations. No external theme package is installed.
    await workspace.evaluate("""element => {
        const tokens={'--card-background-color':'#14202b','--primary-text-color':'#ffffff',
          '--secondary-text-color':'#d7e5ef','--primary-color':'#86c8ff',
          '--text-primary-color':'#102332','--error-color':'#ffb4ab'};
        const host=element.getRootNode().host;
        for(const [key,value] of Object.entries(tokens)) host.style.setProperty(key,value);
        element.hass=element.hass;
    }""")
    contrast = await measure_workspace_contrast(workspace)
    assert all(value >= 4.5 for value in contrast.values()), contrast
    await workspace.locator("[data-input]").focus()
    await expect(workspace.locator(".edit")).to_have_css("outline-color", "rgb(134, 200, 255)")
    await expect(workspace.locator(".panel").first).to_have_css(
        "background-color", "rgb(27, 30, 33)"
    )


async def measure_workspace_contrast(workspace):
    """Measure actual computed text/action colors, not only configured theme tokens."""
    return await workspace.evaluate("""element => {
        const luminance=color => {
          const channels=color.match(/[\\d.]+/g).slice(0,3).map(Number).map(v=>v/255)
            .map(v=>v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4);
          return channels[0]*0.2126+channels[1]*0.7152+channels[2]*0.0722;
        };
        const ratio=(a,b) => { const x=luminance(a),y=luminance(b); return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05); };
        const root=element.shadowRoot, panel=getComputedStyle(root.querySelector('.panel')).backgroundColor;
        const send=getComputedStyle(root.querySelector('[data-send]'));
        return {
          text:ratio(getComputedStyle(root.querySelector('h2')).color,panel),
          help:ratio(getComputedStyle(root.querySelector('[data-health]')).color,panel),
          error:ratio(getComputedStyle(root.querySelector('[data-error]')).color,panel),
          action:ratio(send.color,send.backgroundColor)
        };
    }""")


@pytest.mark.parametrize("width", [1280, 800])
async def test_target_change_retains_draft_and_keyboard_owner(
    hass, installation, browser_page, width
):
    second = MockConfigEntry(
        domain="vestahome",
        title="Second synthetic room",
        data={"origin": "http://second.synthetic.invalid:7000", "api_key": "synthetic-second"},
        pref_disable_polling=True,
    )
    second.add_to_hass(hass)
    with patch(
        "custom_components.vestahome.coordinator.async_verify_connection",
        return_value=LogicalMessage.blank(),
    ):
        assert await hass.config_entries.async_setup(second.entry_id)
    try:
        workspace = await open_workspace(installation, browser_page, width)
        _, _, _, original = installation
        cells = workspace.locator("[data-draft] .cell")
        blank = await cells.all_text_contents()
        await workspace.locator("[data-input]").focus()
        page, _ = browser_page
        await page.keyboard.type("draft")
        draft = await cells.all_text_contents()
        assert draft != blank
        picker = workspace.get_by_role("combobox", name="Board", exact=True)
        with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
            await picker.click()
            await workspace.locator(
                f'.board-target-options [data-area-value="{second.entry_id}"]'
            ).click()
            await expect(picker).to_contain_text("Second synthetic room")
            await expect(workspace.locator("[data-send]")).to_be_enabled()
            await expect(picker).to_be_focused()
            await expect(workspace.locator("main [data-notice]")).not_to_be_visible()
            # Each board owns its draft. Switching back restores the original edits.
            await expect(cells).to_have_text(blank)
            await picker.press("Enter")
            await workspace.locator(f'.board-target-options [data-area-value="{original}"]').press(
                "Enter"
            )
            await expect(picker).to_contain_text("Synthetic room")
            await expect(workspace.locator("[data-send]")).to_be_enabled()
            await expect(picker).to_be_focused()
            await expect(cells).to_have_text(draft)
            publish.assert_not_awaited()
    finally:
        assert await hass.config_entries.async_unload(second.entry_id)
        await hass.async_block_till_done()


@pytest.mark.parametrize("width", [1280, 800])
async def test_keyboard_navigation_history_focus_and_boundaries(installation, browser_page, width):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page, width)
    capture = workspace.locator("[data-input]")
    cells = workspace.locator("[data-draft] .cell")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await expect(workspace.locator(".tools")).to_have_count(0)
        for selector in (
            "[data-row]",
            "[data-column]",
            "[data-type]",
            "[data-undo]",
            "[data-redo]",
        ):
            await expect(workspace.locator(selector)).to_have_count(0)
        await expect(
            workspace.get_by_role("button", name="Copy Preview", exact=True)
        ).to_have_count(0)
        assert await workspace.locator("#position").evaluate(
            "element => getComputedStyle(element).clipPath === 'inset(50%)'"
        )
        await workspace.locator("[data-input]").focus()
        await expect(capture).to_be_focused()
        await page.keyboard.press("ArrowLeft")
        await page.keyboard.type("ab")
        await expect(cells.nth(0)).to_have_text("A")
        await expect(cells.nth(1)).to_have_text("B")
        await page.keyboard.press("ArrowLeft")
        await page.keyboard.press("Delete")
        await expect(cells.nth(1)).to_have_text("")
        await expect(workspace.locator("#position")).to_contain_text("Row 1, column 3")
        await page.keyboard.press("Backspace")
        await expect(cells.nth(0)).to_have_text("A")
        await expect(workspace.locator("#position")).to_contain_text("Row 1, column 2")
        await page.keyboard.press("Control+z")
        await expect(cells.nth(1)).to_have_text("B")
        await page.keyboard.press("Control+Shift+z")
        await expect(cells.nth(1)).to_have_text("")
        await page.keyboard.press("Enter")
        await expect(workspace.locator("#position")).to_contain_text("Row 2, column 1")
        await page.keyboard.press("ArrowUp")
        await expect(workspace.locator("#position")).to_contain_text("Row 1, column 1")
        # Native sequential navigation must escape the board, not trap focus.
        await page.keyboard.press("Tab")
        await expect(
            workspace.get_by_role("button", name="Playground guide", exact=True)
        ).to_be_focused()
        await page.keyboard.press("Tab")
        await expect(workspace.locator("[data-clear]")).to_be_focused()
        await page.keyboard.press("Tab")
        await expect(workspace.locator("[data-copy-live]")).to_be_focused()
        await page.keyboard.press("Tab")
        await expect(workspace.locator("[data-library]")).to_be_focused()
        for mode in ("board", "row"):
            await page.keyboard.press("Tab")
            await expect(workspace.get_by_role("button", name=mode, exact=True)).to_be_focused()
        await page.keyboard.press("Tab")
        await expect(workspace.get_by_role("button", name="Align top", exact=True)).to_be_focused()
        for mode in ("row", "board"):
            await page.keyboard.press("Shift+Tab")
            await expect(workspace.get_by_role("button", name=mode, exact=True)).to_be_focused()
        await page.keyboard.press("Shift+Tab")
        await expect(workspace.locator("[data-library]")).to_be_focused()
        await page.keyboard.press("Shift+Tab")
        await expect(workspace.locator("[data-copy-live]")).to_be_focused()
        await page.keyboard.press("Shift+Tab")
        await expect(workspace.locator("[data-clear]")).to_be_focused()
        await page.keyboard.press("Shift+Tab")
        await expect(
            workspace.get_by_role("button", name="Playground guide", exact=True)
        ).to_be_focused()
        await page.keyboard.press("Shift+Tab")
        await expect(capture).to_be_focused()
        await select_last_cell(workspace)
        await workspace.locator("[data-input]").focus()
        await page.keyboard.press("Enter")
        await expect(workspace.locator("main [data-error]")).to_be_empty()
        await expect(workspace.locator("#position")).to_contain_text("Row 6, column 22")
        await expect(capture).to_be_focused()
        publish.assert_not_awaited()


async def dispatch_paste(capture, text):
    """Exercise the DOM paste handler, not the system clipboard or a saved profile."""
    await capture.evaluate(
        """(element, text) => {
        const clipboardData = new DataTransfer();
        clipboardData.setData('text/plain', text);
        // Gecko's constructor uses dataType/data for synthetic events, whereas
        // Chromium accepts clipboardData. Assert the payload before exercising
        // the shared handler; neither path accesses the system clipboard.
        const event = new ClipboardEvent('paste', {
            clipboardData, dataType:'text/plain', data:text, bubbles:true, cancelable:true
        });
        if (event.clipboardData?.getData('text/plain') !== text)
            throw new Error('Synthetic ClipboardEvent did not retain its test payload.');
        element.dispatchEvent(event);
    }""",
        text,
    )


async def test_desktop_editing_parity_colors_cut_final_cell_and_25_undos(
    installation, browser_page
):
    """Real DOM/keyboard routing; synthetic clipboard channel, never a real board."""
    workspace = await open_workspace(installation, browser_page)
    capture = workspace.locator("[data-input]")
    cells = workspace.locator("[data-draft] .cell")
    observed = await workspace.locator("[data-current]").inner_text()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await workspace.locator("[data-clear]").click()
        await expect(capture).to_be_focused()
        await capture.focus()
        await capture.press("Home")
        await capture.press("Shift+r")
        await expect(cells.nth(0)).to_have_attribute("data-color", "Red")
        await capture.press("Home")
        await capture.press("Shift+ArrowRight")
        await capture.press("Shift+ArrowDown")
        await capture.press("Shift+b")
        for index in (0, 1, 22, 23):
            await expect(cells.nth(index)).to_have_attribute("data-color", "Blue")
        copied = await capture.evaluate("""element=>{
            const event=new ClipboardEvent('cut',{clipboardData:new DataTransfer(),
                dataType:'text/plain',data:'',bubbles:true,cancelable:true});
            element.dispatchEvent(event);return event.clipboardData.getData('text/plain');
        }""")
        assert json.loads(copied)["bits"] == [["Blue", "Blue"], ["Blue", "Blue"]]
        for index in (0, 1, 22, 23):
            await expect(cells.nth(index)).not_to_have_attribute("data-color", "Blue")
        await capture.press("Control+z")
        await expect(workspace.locator("[data-draft] .selected")).to_have_count(4)
        await expect(cells.nth(23)).to_have_attribute("data-color", "Blue")
        await select_last_cell(workspace)
        await capture.focus()
        await capture.press("a")
        await capture.press("b")
        await capture.press("Enter")
        await expect(cells.nth(131)).to_have_text("A")
        await expect(workspace.locator("main [data-error]")).to_be_empty()
        await expect(workspace.locator("#position")).to_contain_text("Row 6, column 22")
        await capture.press("Shift+F10")
        palette = workspace.get_by_role("dialog", name="Bit color", exact=True)
        await expect(palette.get_by_role("button", name="Red", exact=True)).to_be_focused()
        await palette.get_by_role("button", name="Green", exact=True).click()
        await expect(cells.nth(131)).to_have_attribute("data-color", "Green")
        await expect(capture).to_be_focused()
        await workspace.locator("[data-clear]").click()
        await capture.focus()
        await capture.press("Home")
        for index in range(30):
            await capture.press("Shift+r" if index % 2 == 0 else "Shift+b")
        assert await workspace.evaluate("element=>element.draft.undoStack.length") == 25
        for _ in range(25):
            await capture.press("Control+z")
        assert (
            await workspace.evaluate(
                "element=>element.draft.cells.filter(value=>value!=='Blank').length"
            )
            == 5
        )
        assert await workspace.locator("[data-current]").inner_text() == observed
        publish.assert_not_awaited()


async def test_desktop_copy_fallback_snapshot_focus_and_round_trip(installation, browser_page):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    # Force the unavailable-API path without touching the runner's clipboard.
    await page.evaluate(
        "Object.defineProperty(navigator, 'clipboard', {configurable:true, value:undefined})"
    )
    capture = workspace.locator("[data-input]")
    cells = workspace.locator("[data-draft] .cell")
    observed = await workspace.locator("[data-current]").inner_text()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await workspace.locator("[data-input]").focus()
        await page.keyboard.insert_text("HELLO")
        # A synthetic copy without a data channel exercises the explicit fallback
        # without reading or writing the CI machine's clipboard.
        await capture.press("Home")
        await capture.evaluate("element => element.oncopy({preventDefault(){}})")
        dialog = workspace.get_by_role("dialog", name="Copy selection", exact=True)
        await expect(dialog).to_be_visible()
        text = dialog.get_by_role("textbox", name="Board text", exact=True)
        await expect(text).to_be_focused()
        content = await text.input_value()
        assert content == "H"
        assert await text.evaluate("element=>element.selectionEnd-element.selectionStart") == len(
            content
        )
        await page.keyboard.press("Escape")
        await expect(dialog).not_to_be_visible()
        await expect(workspace.locator("[data-copy-text]")).to_have_value("")
        await expect(capture).to_be_focused()
        await capture.press("Home")
        await dispatch_paste(capture, content)
        await expect(workspace.locator("main [data-error]")).to_be_empty()
        await expect(cells.nth(0)).to_have_text("H")
        await expect(cells.nth(4)).to_have_text("O")
        await workspace.get_by_role("button", name="Copy Live", exact=True).click()
        await expect(capture).to_be_focused()
        assert await workspace.locator("[data-draft]").inner_text() == observed
        await capture.press("Control+z")
        await expect(cells.nth(0)).to_have_text("H")
        assert await workspace.locator("[data-current]").inner_text() == observed
        publish.assert_not_awaited()


async def test_desktop_color_context_copy_event_and_transition_picker(installation, browser_page):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    capture = workspace.locator("[data-input]")
    cells = workspace.locator("[data-draft] .cell")
    observed = await workspace.locator("[data-current]").inner_text()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await workspace.locator("[data-input]").focus()
        await page.keyboard.insert_text("HELLO")
        await capture.press("Home")
        copied = await capture.evaluate("""element=>{
            const event=new ClipboardEvent('copy',{clipboardData:new DataTransfer(),dataType:'text/plain',data:'',bubbles:true,cancelable:true});
            element.dispatchEvent(event);
            return {prevented:event.defaultPrevented,text:event.clipboardData.getData('text/plain')};
        }""")
        assert copied["prevented"]
        assert copied["text"] == "H"
        last = await cells.nth(131).bounding_box()
        await page.mouse.click(last["x"] + last["width"] / 2, last["y"] + last["height"] / 2)
        await dispatch_paste(capture, copied["text"])
        await expect(cells.nth(131)).to_have_text("H")
        await expect(workspace.locator("main [data-error]")).to_be_empty()
        await capture.press("Control+z")
        await expect(cells.nth(131)).to_have_text("")
        await expect(workspace.locator("[data-send]")).to_have_text("Publish")
        await expect(workspace.locator(".publish-group [data-now]")).to_have_text("now")
        await expect(workspace.locator(".publish-group [data-schedule]")).to_have_text("schedule")
        await capture.press("Home")
        await capture.focus()
        await page.keyboard.press("Shift+F10")
        palette = workspace.get_by_role("dialog", name="Bit color", exact=True)
        await expect(palette).to_be_visible()
        await palette.get_by_role("button", name="Red", exact=True).click()
        await expect(cells.nth(0)).to_have_attribute("data-color", "Red")
        await expect(capture).to_be_focused()
        await page.keyboard.press("Control+z")
        await expect(cells.nth(0)).to_have_text("H")
        rect = await cells.nth(2).bounding_box()
        await page.mouse.click(
            rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2, button="right"
        )
        await expect(palette).to_be_visible()
        await palette.get_by_role("button", name="Blue", exact=True).click()
        await expect(cells.nth(2)).to_have_attribute("data-color", "Blue")
        picker = workspace.locator(".transition-group .transition-picker")
        await picker.locator("summary").click()
        await expect(picker.locator(".transition-options button")).to_have_count(7)
        await expect(picker.locator(".transition-options .transition-graphic span")).to_have_count(
            462
        )
        await picker.locator('[data-value="reverse-column"]').click()
        await expect(picker.locator("summary")).to_contain_text("Drift")
        await expect(workspace.locator(".transition-group [data-strategy]")).to_have_value(
            "reverse-column"
        )
        await picker.locator("summary").click()
        await page.keyboard.press("Escape")
        await expect(picker).not_to_have_attribute("open", "")
        await workspace.get_by_role("button", name="Align right", exact=True).click()
        await expect(cells.nth(17)).to_have_text("H")
        await expect(cells.nth(19)).to_have_attribute("data-color", "Blue")
        await workspace.get_by_role("button", name="Align bottom", exact=True).click()
        await expect(cells.nth(127)).to_have_text("H")
        await workspace.locator("[data-input]").press("Control+z")
        await expect(cells.nth(17)).to_have_text("H")
        assert await workspace.locator("[data-current]").inner_text() == observed
        publish.assert_not_awaited()


async def test_desktop_rectangular_selection_color_copy_paste_and_history(
    installation, browser_page
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    capture = workspace.locator("[data-input]")
    cells = workspace.locator("[data-draft] .cell")
    observed = await workspace.locator("[data-current]").inner_text()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        first, last = await cells.nth(0).bounding_box(), await cells.nth(23).bounding_box()
        await page.mouse.move(first["x"] + first["width"] / 2, first["y"] + first["height"] / 2)
        await page.mouse.down()
        await page.mouse.move(
            last["x"] + last["width"] / 2, last["y"] + last["height"] / 2, steps=8
        )
        await page.mouse.up()
        await expect(workspace.locator("[data-draft] .selected")).to_have_count(4)
        await page.keyboard.press("Shift+F10")
        await (
            workspace.get_by_role("dialog", name="Bit color", exact=True)
            .get_by_role("button", name="Green", exact=True)
            .click()
        )
        for index in (0, 1, 22, 23):
            await expect(cells.nth(index)).to_have_attribute("data-color", "Green")
        copied = await capture.evaluate("""element=>{
            const event=new ClipboardEvent('copy',{clipboardData:new DataTransfer(),dataType:'text/plain',data:'',bubbles:true,cancelable:true});
            element.dispatchEvent(event);return event.clipboardData.getData('text/plain');
        }""")
        document = json.loads(copied)
        assert (document["rows"], document["columns"]) == (2, 2)
        assert document["bits"] == [["Green", "Green"], ["Green", "Green"]]
        await capture.press("Escape")
        await capture.press("Home")
        await capture.press("ArrowDown")
        await capture.press("ArrowDown")
        await dispatch_paste(capture, copied)
        for index in (44, 45, 66, 67):
            await expect(cells.nth(index)).to_have_attribute("data-color", "Green")
        await capture.press("Control+z")
        await expect(cells.nth(44)).not_to_have_attribute("data-color", "Green")
        await capture.press("Control+y")
        await expect(cells.nth(44)).to_have_attribute("data-color", "Green")
        await capture.press("Control+a")
        await expect(workspace.locator("[data-draft] .selected")).to_have_count(132)
        await capture.press("Delete")
        await expect(workspace.locator('[data-draft] [data-color="Green"]')).to_have_count(0)
        await capture.press("Control+z")
        await expect(workspace.locator('[data-draft] [data-color="Green"]')).to_have_count(8)
        await capture.press("Escape")
        await capture.press("Home")
        await capture.press("Shift+ArrowRight")
        await capture.press("Shift+ArrowDown")
        await expect(workspace.locator("[data-draft] .selected")).to_have_count(4)
        await page.keyboard.type("a")
        for index in (0, 1, 22, 23):
            await expect(cells.nth(index)).to_have_text("A")
        await capture.press("Control+a")
        await dispatch_paste(capture, "HELLO")
        await expect(cells.nth(0)).to_have_text("H")
        await expect(cells.nth(4)).to_have_text("O")
        await capture.press("Control+z")
        await expect(cells.nth(0)).to_have_text("A")
        assert await workspace.locator("[data-current]").inner_text() == observed
        publish.assert_not_awaited()


async def test_desktop_transition_tuning_local_preview_cancel_and_explicit_send(
    installation, browser_page
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    capture = workspace.locator("[data-input]")
    picker = workspace.locator(".transition-group .transition-picker")
    size, delay = workspace.locator("[data-step-size]"), workspace.locator("[data-step-delay]")
    play = workspace.locator("[data-play]")
    observed = await workspace.locator("[data-current]").inner_text()
    await expect(picker.locator("summary")).to_contain_text("Classic")
    await expect(size).to_be_disabled()
    await expect(delay).to_be_disabled()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await capture.focus()
        await page.keyboard.type("hello")
        await picker.locator("summary").click()
        await picker.locator('[data-value="column"]').click()
        await size.fill("2")
        await delay.fill("10000")
        draft = await workspace.evaluate("element=>element.draft.snapshot()")
        await workspace.evaluate(
            "element=>element.reviewCurrentBit=element.current.firstElementChild"
        )
        await play.click()
        await expect(play).to_have_text("Stop / Reset")
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        assert await workspace.evaluate(
            "element=>element.reviewCurrentBit===element.current.firstElementChild"
        )
        assert await workspace.locator("[data-current]").inner_text() == observed
        await play.click()
        await expect(play).to_have_text("Preview transition")
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("H")
        await play.click()
        await capture.press("Home")
        await expect(play).to_have_text("Preview transition")
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("H")
        await play.click()
        assert await workspace.evaluate("""element=>{
            const parent=element.parentNode,next=element.nextSibling;
            element.remove();const stopped=!element.player.active&&element.player.timer===undefined;
            parent.insertBefore(element,next);return stopped;
        }""")
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        await expect(play).to_have_text("Preview transition")
        await picker.locator("summary").click()
        await picker.locator('[data-value="row"]').click()
        await expect(size).to_have_attribute("max", "6")
        await size.fill("7")
        await workspace.locator("[data-send]").click()
        await expect(workspace.get_by_role("alert")).to_contain_text("whole-number")
        publish.assert_not_awaited()
        await size.fill("2")
        await page.keyboard.type("e-.")
        await expect(size).to_have_value("2")
        await delay.fill("25")
        await workspace.locator("[data-send]").click()
        await expect(workspace.locator("main [data-refresh]")).to_be_enabled()
        await expect(workspace.locator("main [data-notice]")).not_to_be_visible()
        publish.assert_awaited_once()
        assert publish.call_args.kwargs == {
            "strategy": "row",
            "step_size": 2,
            "step_interval_ms": 25,
        }
        assert await workspace.locator("[data-current]").inner_text() == observed


@pytest.mark.parametrize("width", [1280, 800])
async def test_dom_paste_atomic_errors_and_composition_commit(installation, browser_page, width):
    workspace = await open_workspace(installation, browser_page, width)
    capture = workspace.locator("[data-input]")
    cells = workspace.locator("[data-draft] .cell")
    current = await workspace.locator("[data-current]").inner_text()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await workspace.locator("[data-input]").focus()
        await dispatch_paste(capture, "ab\r\ncd")
        await expect(cells.nth(0)).to_have_text("A")
        await expect(cells.nth(1)).to_have_text("B")
        await expect(cells.nth(22)).to_have_text("C")
        await expect(cells.nth(23)).to_have_text("D")
        before = await cells.all_text_contents()
        await dispatch_paste(capture, "E\U0001f680")
        await expect(workspace.get_by_role("alert")).to_contain_text("Unsupported character")
        assert await cells.all_text_contents() == before
        await select_last_cell(workspace)
        await dispatch_paste(capture, "EF")
        await expect(workspace.get_by_role("alert")).to_contain_text("Not enough cells")
        assert await cells.all_text_contents() == before
        await capture.press("Home")
        # Use real DOM constructors so the driver's generic-event fallback cannot
        # silently discard CompositionEvent/InputEvent/KeyboardEvent properties.
        await capture.evaluate("""element => {
            element.dispatchEvent(new CompositionEvent('compositionstart', {data:'', bubbles:true}));
            element.value='z';
            element.dispatchEvent(new InputEvent('input', {
                data:'z', inputType:'insertCompositionText', isComposing:true, bubbles:true
            }));
            element.dispatchEvent(new KeyboardEvent('keydown', {
                key:'ArrowRight', isComposing:true, bubbles:true, cancelable:true
            }));
        }""")
        assert await workspace.evaluate("element => element.composing") is True
        assert await cells.all_text_contents() == before
        await expect(workspace.locator("#position")).to_contain_text("Row 1, column 1")
        await capture.evaluate("""element => element.dispatchEvent(
            new CompositionEvent('compositionend', {data:'z', bubbles:true})
        )""")
        assert await workspace.evaluate("element => element.composing") is False
        await expect(cells.nth(0)).to_have_text("Z")
        await expect(capture).to_have_value("")
        # A trailing input notification must not replay an already consumed commit.
        await capture.evaluate("""element => element.dispatchEvent(
            new InputEvent('input', {data:'z', inputType:'insertText', bubbles:true})
        )""")
        await expect(cells.nth(1)).to_have_text("B")
        await expect(workspace.locator("#position")).to_contain_text("Row 1, column 2")
        await workspace.locator("[data-input]").press("Control+z")
        assert await cells.all_text_contents() == before
        await capture.evaluate("""element => {
            element.dispatchEvent(new CompositionEvent('compositionstart', {bubbles:true}));
            element.value='x';
        }""")
        # Navigation can detach the panel before compositionend ever arrives.
        # Reattach the same node to verify cleanup, retained draft and admission.
        await workspace.evaluate("""element => {
            const parent=element.parentNode, next=element.nextSibling;
            element.remove(); parent.insertBefore(element, next);
        }""")
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        assert await workspace.evaluate("element => element.composing") is False
        await expect(capture).to_have_value("")
        assert await cells.all_text_contents() == before
        await workspace.locator("[data-input]").focus()
        page, _ = browser_page
        await page.keyboard.type("q")
        await expect(cells.nth(0)).to_have_text("Q")
        await expect(cells.nth(1)).to_have_text("B")
        assert await workspace.locator("[data-current]").inner_text() == current
        publish.assert_not_awaited()


@pytest.mark.parametrize(
    ("background", "foreground"),
    [("rgb(250, 250, 250)", "rgb(25, 25, 25)"), ("rgb(25, 25, 25)", "rgb(245, 245, 245)")],
)
async def test_host_theme_tokens_and_physical_finish_are_independent(
    installation, browser_page, background, foreground
):
    workspace = await open_workspace(installation, browser_page, 800)
    # Synthetic inherited HA tokens, not proof of every installed/custom HA theme.
    await workspace.evaluate(
        """(element, colors) => {
        const host=element.getRootNode().host;
        for (const [key, value] of Object.entries(colors)) host.style.setProperty(key, value);
        element.hass=element.hass;
    }""",
        {
            "--card-background-color": background,
            "--primary-text-color": foreground,
            "--primary-color": "rgb(0, 100, 200)",
        },
    )
    # Host accent fills remain independent of fixed product surfaces/board finish.
    await workspace.evaluate("element=>new Promise(requestAnimationFrame)")
    accent = await workspace.evaluate(
        "element=>getComputedStyle(element.shadowRoot.querySelector('h2')).color"
    )
    contrast = await measure_workspace_contrast(workspace)
    assert all(value >= 4.5 for value in contrast.values()), contrast
    await expect(workspace.locator(".panel").first).to_have_css(
        "background-color", "rgb(27, 30, 33)"
    )
    await expect(workspace).to_have_css("color", "rgb(246, 241, 232)")
    await expect(workspace.locator("[data-send]")).to_have_css(
        "background-color", "rgb(0, 100, 200)"
    )
    await workspace.locator("[data-input]").focus()
    await expect(workspace.locator(".edit")).to_have_css("outline-color", accent)
    await expect(workspace.locator(".edit")).to_have_css("outline-style", "solid")
    await expect(workspace.locator(".edit")).to_have_css("outline-width", "2px")
    page, _ = browser_page
    for name in (
        "Playground guide",
        "Clear",
        "Copy Live",
        "Library",
        "board",
        "row",
        "Align top",
        "Align middle",
        "Align bottom",
    ):
        await page.keyboard.press("Tab")
        control = workspace.get_by_role("button", name=name, exact=True)
        await expect(control).to_be_focused()
        await expect(control).to_have_css("outline-color", "rgb(0, 100, 200)")
        await expect(control).to_have_css("outline-style", "solid")
        await expect(control).to_have_css("outline-width", "2px")
    board = workspace.locator("[data-draft]")
    await expect(board).to_have_css("background-color", "rgb(0, 0, 0)")
    # The owner removed the finish selector; exercise the renderer's public
    # appearance attribute rather than inventing a replacement settings UI.
    await workspace.evaluate("element=>element.setAttribute('finish','White')")
    await expect(board).to_have_css("background-color", "rgb(255, 255, 255)")
    await expect(workspace.locator(".panel").first).to_have_css(
        "background-color", "rgb(27, 30, 33)"
    )
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
