"""Real reviewed browsers + installed HA frontend; synthetic auth and board I/O only."""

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
from tools.bootstrap_ha_browser import browser_entries, check_browser_review
from tools.build_private_preview import MODULES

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


@pytest.fixture(params=["chromium", "firefox"])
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
        await expect(workspace.locator("[data-notice]")).to_contain_text("Checking observed board")
        publish.assert_awaited_once()
        assert publish.call_args.args[2].bits[0][:2] == ("H", "I")
        assert await current.inner_text() == observed


async def test_synthetic_library_save_overwrite_recovery_and_undoable_load(
    installation, browser_page
):
    page, origin = browser_page
    prefix = "/synthetic-library-review/"
    metadata = review_metadata()
    template = (ROOT / "tests_frontend/review.html").read_text(encoding="utf-8")
    html = template.replace(
        "__TYPING_METADATA__", json.dumps(metadata).replace("<", "\\u003c")
    ).replace("__PREVIEW_VERSION__", "synthetic-library-test")
    assets = {"index.html": html}
    for name in MODULES:
        assets[name] = (ROOT / "custom_components/vestahome/frontend" / name).read_text(
            encoding="utf-8"
        )

    async def synthetic_asset(route):
        name = urlsplit(route.request.url).path.removeprefix(prefix)
        if name not in assets:
            await route.fulfill(status=404, body="Not found")
            return
        await route.fulfill(
            status=200,
            content_type="text/html" if name == "index.html" else "text/javascript",
            body=assets[name],
        )

    # Same isolated origin and unchanged external-route guard. Fulfilled assets
    # contain only committed code/synthetic metadata, not a real HA Library API.
    await page.route(origin + prefix + "**", synthetic_asset)
    await page.set_viewport_size({"width": 1280, "height": 1100})
    await page.goto(origin + prefix + "index.html")
    workspace = page.locator("vestahome-workspace")
    open_library = workspace.get_by_role("button", name="Library", exact=True)
    await expect(open_library).to_be_visible()
    capture = workspace.locator("[data-input]")
    current = await workspace.locator("[data-current]").inner_text()
    await capture.focus()
    await page.keyboard.insert_text("HELLO")
    await workspace.get_by_role("button", name="save", exact=True).click()
    save = workspace.get_by_role("dialog", name="Save board", exact=True)
    await expect(save.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    name = save.get_by_role("textbox", name="Saved board name", exact=True)
    await expect(name).to_be_focused()
    await name.fill(" Candle ")
    await save.get_by_role("button", name="Save", exact=True).click()
    await expect(save).not_to_be_visible()
    await open_library.click()
    library = workspace.get_by_role("dialog", name="Library", exact=True)
    await expect(library).to_contain_text("lost on page reload")
    await library.get_by_role("button", name="Candle", exact=True).click()
    await expect(library.locator("[data-detail] .cell").first).to_have_text("H")
    await library.get_by_role("textbox", name="New category name", exact=True).fill("Holiday")
    await library.get_by_role("button", name="Add category", exact=True).click()
    await library.get_by_role("button", name="Close", exact=True).click()
    await capture.press("Home")
    await page.keyboard.insert_text("WORLD")
    await open_library.click()
    await library.get_by_role("button", name="Candle", exact=True).click()
    await library.get_by_role("button", name="use in playground", exact=True).click()
    await expect(capture).to_be_focused()
    await expect(workspace.locator("[data-draft] .cell").first).to_have_text("H")
    await capture.press("Control+z")
    await expect(workspace.locator("[data-draft] .cell").first).to_have_text("W")
    await workspace.get_by_role("button", name="save", exact=True).click()
    await name.fill("CANDLE")
    await save.get_by_role("combobox", name="Save category", exact=True).select_option(index=0)
    await save.get_by_role("button", name="Save", exact=True).click()
    overwrite = workspace.get_by_role("dialog", name="Overwrite existing board", exact=True)
    await expect(overwrite).to_contain_text("Candle · Saved")
    await expect(overwrite.locator("[data-existing] .cell").first).to_have_text("H")
    await expect(overwrite.get_by_role("button", name="Cancel", exact=True)).to_be_focused()
    await page.keyboard.press("Escape")
    await expect(name).to_have_value("CANDLE")
    await save.get_by_role("button", name="Save", exact=True).click()
    await overwrite.get_by_role("button", name="Overwrite", exact=True).click()
    await expect(save).not_to_be_visible()
    await open_library.click()
    await library.get_by_role("button", name="Deleted", exact=True).click()
    await library.get_by_role("button", name="Candle", exact=True).click()
    await expect(library.locator("[data-detail] .cell").first).to_have_text("H")
    await library.get_by_role("button", name="Restore", exact=True).click()
    await library.get_by_role("button", name="Saved", exact=True).click()
    await expect(
        library.get_by_role("button", name="Candle (restored 1)", exact=True)
    ).to_be_visible()
    await library.get_by_role("button", name="Candle", exact=True).click()
    await expect(library.locator("[data-detail] .cell").first).to_have_text("W")
    await page.keyboard.press("Delete")
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_have_count(0)
    await page.keyboard.press("Control+z")
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
    await page.set_viewport_size({"width": 900, "height": 900})
    bounds = await library.bounding_box()
    assert bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= 900
    await library.get_by_role("button", name="Close", exact=True).click()
    assert await workspace.evaluate("element=>element.reviewLibrary.undo.length") == 0
    assert await workspace.locator("[data-current]").inner_text() == current
    await expect(page.locator("#count")).to_contain_text("0 simulated sends")
    await verify_schedule_review(page, workspace, current)


async def verify_schedule_review(page, workspace, current):
    """Review-only scheduling never sends, changes Current or registers a timer."""
    await page.set_viewport_size({"width": 1280, "height": 1100})
    geometry = await workspace.evaluate("""element=>{
      const root=element.shadowRoot,bar=root.querySelector('.command-bar');
      return {labels:[...bar.querySelectorAll('.command-group>h3')].map(node=>node.getBoundingClientRect().top),
        controls:[root.querySelector('.transition-picker summary'),root.querySelector('[data-step-size]'),root.querySelector('[data-step-delay]')].map(node=>node.getBoundingClientRect().top),
        actions:[root.querySelector('[data-play]'),root.querySelector('[data-send]')].map(node=>node.getBoundingClientRect().bottom),
        grid:getComputedStyle(bar).display,overflow:bar.scrollWidth>bar.clientWidth};
    }""")
    assert geometry["grid"] == "grid" and not geometry["overflow"]
    for key in ("labels", "controls", "actions"):
        assert max(geometry[key]) - min(geometry[key]) < 2
    trigger = workspace.locator("[data-schedule]")
    await expect(trigger).to_be_enabled()
    await trigger.click()
    dialog = workspace.get_by_role("dialog", name="Schedule preview", exact=True)
    when = await dialog.locator("[data-when]").bounding_box()
    repeat = await dialog.locator("[data-repeat]").bounding_box()
    assert when is not None and repeat is not None
    assert abs(when["y"] - repeat["y"]) < 2
    assert when["x"] + when["width"] < repeat["x"]
    assert when["width"] > repeat["width"]
    await expect(dialog).to_contain_text("Nothing will run or be sent")
    await expect(dialog.locator("[data-captured] .cell")).to_have_count(132)
    await expect(dialog.locator("[data-captured] .cell").first).to_have_text("W")
    await expect(dialog.locator("[data-when]")).to_be_focused()
    await dialog.locator("[data-when]").fill("2020-01-01T12:00")
    await expect(dialog.locator("[data-keep]")).to_be_disabled()
    await expect(dialog.locator("[data-error]")).to_contain_text("future date")
    await page.keyboard.press("Escape")
    await expect(trigger).to_be_focused()
    await trigger.click()
    await dialog.locator("[data-repeat]").select_option("Weekly")
    await dialog.locator("[data-target]").select_option("demo-studio")
    await dialog.locator("[data-keep]").click()
    manage = workspace.locator("[data-manage-schedules]")
    await expect(manage).to_have_attribute("aria-label", "Demo schedules (1)")
    await manage.click()
    listing = workspace.get_by_role("dialog", name="Demo schedules", exact=True)
    await expect(listing).to_contain_text("DEMO Studio")
    await expect(listing).to_contain_text("Weekly")
    await expect(listing).to_contain_text("Draft only · will not run")
    await listing.get_by_role("button", name="Edit draft").click()
    await expect(dialog.locator("[data-target]")).to_have_value("demo-studio")
    await expect(dialog.locator("[data-repeat]")).to_have_value("Weekly")
    await dialog.locator("[data-cancel]").click()
    await listing.get_by_role("button", name="Delete draft", exact=True).click()
    confirm = workspace.get_by_role("dialog", name="Delete demo schedule?", exact=True)
    await expect(confirm.get_by_role("button", name="Cancel")).to_be_focused()
    await page.keyboard.press("Escape")
    await expect(listing).to_contain_text("DEMO Studio")
    await listing.get_by_role("button", name="Delete draft", exact=True).click()
    await confirm.locator("[data-delete]").click()
    await expect(listing).to_contain_text("No temporary schedule drafts")
    await listing.get_by_role("button", name="Close", exact=True).click()
    for width in (900, 700):
        await page.set_viewport_size({"width": width, "height": 1000})
        assert await workspace.locator(".command-bar").evaluate(
            "node=>node.scrollWidth<=node.clientWidth"
        )
    assert await workspace.locator("[data-current]").inner_text() == current
    await expect(page.locator("#count")).to_contain_text("0 simulated sends")
    await expect(workspace.locator("[data-now]")).to_have_attribute("aria-pressed", "true")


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
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    return workspace


async def select_last_cell(workspace):
    """Use the editor's public keyboard navigation, not removed selectors."""
    await workspace.locator("[data-input]").press("End")
    await expect(workspace.locator("#position")).to_contain_text("Row 6, column 22")


@pytest.mark.parametrize("width", [1280, 390])
async def test_accessible_status_and_focus_recovery(installation, browser_page, width):
    workspace = await open_workspace(installation, browser_page, width)
    await expect(workspace.get_by_role("region", name="Current board", exact=True)).to_have_count(1)
    current = workspace.get_by_role("img")
    await expect(current).to_have_accessible_name(re.compile(r"Last observed board\."))
    await expect(current).to_have_attribute("aria-describedby", "read-health")
    health = workspace.locator("[data-health]")
    notice = workspace.locator("[data-notice]")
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
        await workspace.get_by_role("button", name="Refresh", exact=True).click()
        await expect(workspace.get_by_role("button", name="Reconnect", exact=True)).to_be_focused()
        await expect(notice).to_contain_text("Board refreshed")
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
    await expect(health).to_contain_text("Unavailable")
    await expect(notice).to_contain_text("Connection lost")
    await expect(workspace.locator("[data-send]")).to_be_disabled()
    await expect(capture).to_be_focused()
    assert await workspace.locator("[data-draft] .cell").all_text_contents() == draft
    await workspace.get_by_role("button", name="Reconnect", exact=True).click()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace.get_by_role("button", name="Reconnect", exact=True)).to_be_focused()


async def test_custom_theme_text_action_and_focus_contrast(installation, browser_page):
    workspace = await open_workspace(installation, browser_page, 390)
    # Explicit accessible synthetic custom theme, not certification of arbitrary
    # user-provided color combinations. No external theme package is installed.
    await workspace.evaluate("""element => {
        const tokens={'--card-background-color':'#14202b','--primary-text-color':'#ffffff',
          '--secondary-text-color':'#d7e5ef','--primary-color':'#86c8ff',
          '--text-primary-color':'#102332','--error-color':'#ffb4ab'};
        for(const [key,value] of Object.entries(tokens)) element.parentElement.style.setProperty(key,value);
    }""")
    contrast = await measure_workspace_contrast(workspace)
    assert all(value >= 4.5 for value in contrast.values()), contrast
    await workspace.locator("[data-input]").focus()
    await expect(workspace.locator(".edit")).to_have_css("outline-color", "rgb(134, 200, 255)")
    await expect(workspace.locator(".panel").first).to_have_css(
        "background-color", "rgb(20, 32, 43)"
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


@pytest.mark.parametrize("width", [1280, 390])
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
        await workspace.locator("[data-input]").focus()
        page, _ = browser_page
        await page.keyboard.type("draft")
        draft = await workspace.locator("[data-draft] .cell").all_text_contents()
        picker = workspace.get_by_role("combobox", name="Board", exact=True)
        # Derive the option index; the pinned driver's value argument has a
        # documented serialization mismatch, so do not rely on DOM order.
        index = await picker.evaluate(
            "(element, value) => [...element.options].findIndex(option=>option.value===value)",
            second.entry_id,
        )
        assert index >= 0
        with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
            await picker.focus()
            await picker.select_option(index=index)
            await expect(workspace.locator("[data-name]")).to_have_text("Second synthetic room")
            await expect(workspace.locator("[data-send]")).to_be_enabled()
            await expect(picker).to_be_focused()
            await expect(workspace.locator("[data-notice]")).to_contain_text("Target changed")
            assert await workspace.locator("[data-draft] .cell").all_text_contents() == draft
            publish.assert_not_awaited()
    finally:
        assert await hass.config_entries.async_unload(second.entry_id)
        await hass.async_block_till_done()


@pytest.mark.parametrize("width", [1280, 390])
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
        await expect(workspace.locator("[data-clear]")).to_be_focused()
        await page.keyboard.press("Tab")
        await expect(workspace.locator("[data-library]")).to_be_focused()
        await page.keyboard.press("Tab")
        await expect(workspace.get_by_role("button", name="Align top", exact=True)).to_be_focused()
        await page.keyboard.press("Shift+Tab")
        await expect(workspace.locator("[data-library]")).to_be_focused()
        await page.keyboard.press("Shift+Tab")
        await expect(workspace.locator("[data-clear]")).to_be_focused()
        await page.keyboard.press("Shift+Tab")
        await expect(capture).to_be_focused()
        await select_last_cell(workspace)
        await workspace.locator("[data-input]").focus()
        await page.keyboard.press("Enter")
        await expect(workspace.get_by_role("alert")).to_be_empty()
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
        await expect(workspace.get_by_role("alert")).to_be_empty()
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
        await expect(workspace.get_by_role("alert")).to_be_empty()
        await expect(cells.nth(0)).to_have_text("H")
        await expect(cells.nth(4)).to_have_text("O")
        await workspace.get_by_role("button", name="Copy Current", exact=True).click()
        current_dialog = workspace.get_by_role("dialog", name="Copy Current text", exact=True)
        await expect(current_dialog).to_be_visible()
        assert not (
            await current_dialog.get_by_role("textbox", name="Board text").input_value()
        ).startswith("HELLO")
        await current_dialog.get_by_role("button", name="Close", exact=True).click()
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
        await expect(workspace.locator("[data-now]")).to_have_text("now")
        await expect(workspace.locator("[data-schedule]")).to_have_text("schedule")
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
        picker = workspace.locator(".transition-picker")
        await picker.locator("summary").click()
        await expect(picker.locator(".transition-options button")).to_have_count(7)
        await expect(picker.locator(".transition-options .transition-graphic span")).to_have_count(
            462
        )
        await picker.locator('[data-value="reverse-column"]').click()
        await expect(picker.locator("summary")).to_contain_text("Drift")
        await expect(workspace.locator("[data-strategy]")).to_have_value("reverse-column")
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
    picker = workspace.locator(".transition-picker")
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
        await expect(play).to_have_text("Stop / reset")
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
        await expect(workspace.locator("[data-notice]")).to_contain_text("Checking observed board")
        publish.assert_awaited_once()
        assert publish.call_args.kwargs == {
            "strategy": "row",
            "step_size": 2,
            "step_interval_ms": 25,
        }
        assert await workspace.locator("[data-current]").inner_text() == observed


@pytest.mark.parametrize("width", [1280, 390])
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
async def test_inherited_theme_tokens_and_physical_finish_are_independent(
    installation, browser_page, background, foreground
):
    workspace = await open_workspace(installation, browser_page, 390)
    # Synthetic inherited HA tokens, not proof of every installed/custom HA theme.
    await workspace.evaluate(
        """(element, colors) => {
        for (const [key, value] of Object.entries(colors)) element.parentElement.style.setProperty(key, value);
    }""",
        {
            "--card-background-color": background,
            "--primary-text-color": foreground,
            "--primary-color": "rgb(0, 100, 200)",
        },
    )
    await expect(workspace.locator(".panel").first).to_have_css("background-color", background)
    await expect(workspace).to_have_css("color", foreground)
    await expect(workspace.locator("[data-send]")).to_have_css(
        "background-color", "rgb(0, 100, 200)"
    )
    await workspace.locator("[data-input]").focus()
    await expect(workspace.locator(".edit")).to_have_css("outline-color", "rgb(0, 100, 200)")
    await expect(workspace.locator(".edit")).to_have_css("outline-style", "solid")
    await expect(workspace.locator(".edit")).to_have_css("outline-width", "2px")
    page, _ = browser_page
    for name in ("Clear", "Library", "Align top", "Align middle", "Align bottom"):
        await page.keyboard.press("Tab")
        control = workspace.get_by_role("button", name=name, exact=True)
        await expect(control).to_be_focused()
        await expect(control).to_have_css("outline-color", "rgb(0, 100, 200)")
        await expect(control).to_have_css("outline-style", "solid")
        await expect(control).to_have_css("outline-width", "2px")
    board = workspace.locator("[data-draft]")
    await expect(board).to_have_css("background-color", "rgb(19, 21, 22)")
    await workspace.locator("[data-finish]").select_option("White")
    await expect(board).to_have_css("background-color", "rgb(212, 211, 203)")
    await expect(workspace.locator(".panel").first).to_have_css("background-color", background)
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
