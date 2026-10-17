"""Existing isolated browsers: virtual publication and WPF-style command geometry."""

from unittest.mock import patch

import pytest
from playwright.async_api import expect
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID

# Reuse the existing browser lifecycle owner and both required engine fixtures.
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


async def test_real_playground_publish_reopen_and_clear_undo(installation, browser_page, hass):
    _, origin, _, _ = installation
    page, _ = browser_page
    entry = MockConfigEntry(
        domain="vestahome",
        title="Playground",
        unique_id=PLAYGROUND_UNIQUE_ID,
        data={CONF_PLAYGROUND: True},
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vestahome.coordinator.async_publish_message") as send,
        patch("custom_components.vestahome.coordinator.async_verify_connection") as read,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        try:
            await page.goto(f"{origin}/vestahome?entry_id={entry.entry_id}")
            workspace = page.locator("vestahome-workspace")
            await expect(workspace.locator("[data-send]")).to_be_enabled()
            await expect(
                workspace.get_by_role("heading", name="Playground board", exact=True)
            ).to_be_visible()
            capture = workspace.locator("[data-input]")
            await capture.focus()
            await page.keyboard.insert_text("HELLO")
            await workspace.locator("[data-send]").click()
            await expect(workspace.locator("[data-current] .cell").first).to_have_text("H")
            await expect(workspace.locator("[data-notice]")).to_contain_text(
                "no hardware contacted"
            )
            await page.reload()
            await expect(workspace.locator("[data-send]")).to_be_enabled()
            await expect(workspace.locator("[data-current] .cell").first).to_have_text("H")
            await expect(workspace.locator("[data-draft] .cell").first).to_have_text("")
            await capture.focus()
            await page.keyboard.insert_text("EDIT")
            await workspace.locator("[data-clear]").click()
            await expect(workspace.locator("[data-draft] .cell").first).to_have_text("")
            await capture.focus()
            await capture.press("Control+z")
            await expect(workspace.locator("[data-draft] .cell").first).to_have_text("E")
            await expect(workspace.locator("[data-current] .cell").first).to_have_text("H")
            send.assert_not_called()
            read.assert_not_called()
        finally:
            assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("width", [1280, 1024, 800])
async def test_command_layout_matches_wpf_action_placement(installation, browser_page, width):
    workspace = await open_workspace(installation, browser_page, width)
    geometry = await workspace.evaluate("""element=>{
      const root=element.shadowRoot,bar=root.querySelector('.command-bar');
      const rect=selector=>{const box=root.querySelector(selector).getBoundingClientRect();return {x:box.x,y:box.y,width:box.width,height:box.height,bottom:box.bottom,right:box.right};};
      return {bar:{client:bar.clientWidth,scroll:bar.scrollWidth},library:rect('[data-library]'),align:rect('[data-alignment-group]'),transition:rect('.transition-group'),publish:rect('.publish-group'),summary:rect('.transition-picker summary'),size:rect('[data-step-size]'),delay:rect('[data-step-delay]'),preview:rect('[data-play]'),send:rect('[data-send]'),rail:['[data-history]','[data-save-board]','[data-settings]'].map(rect),headingActions:root.querySelector('[data-draft]').closest('section').querySelector('.heading').querySelectorAll('button,a').length};
    }""")
    assert geometry["bar"]["scroll"] <= geometry["bar"]["client"] + 1
    assert geometry["headingActions"] == 0
    assert geometry["library"]["x"] < geometry["align"]["x"] < geometry["transition"]["x"]
    assert (
        max(geometry[key]["y"] for key in ("summary", "size", "delay"))
        - min(geometry[key]["y"] for key in ("summary", "size", "delay"))
        < 2
    )
    rail = geometry["rail"]
    assert max(item["x"] for item in rail) - min(item["x"] for item in rail) < 1
    assert rail[0]["y"] < rail[1]["y"] < rail[2]["y"]
    assert all(abs(item["width"] - 44) < 1 and abs(item["height"] - 44) < 1 for item in rail)
    assert rail[0]["x"] >= geometry["transition"]["right"]
    if width > 1100:
        assert abs(geometry["preview"]["bottom"] - geometry["send"]["bottom"]) < 2
    await expect(workspace.locator("[data-library]")).to_be_disabled()
    await expect(workspace.locator("[data-save-board]")).to_be_disabled()
    await expect(workspace.locator("[data-history]")).to_be_disabled()
    await expect(workspace.locator(".action-rail svg")).to_have_count(3)
