"""Existing isolated browsers: virtual publication and WPF-style command geometry."""

from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from playwright.async_api import expect
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID
from custom_components.vestahome.domain.message import LogicalMessage

# Reuse the existing browser lifecycle owner and both required engine fixtures.
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


@pytest.fixture
async def virtual_workspace(installation, browser_page, hass):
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
            yield workspace, entry
            send.assert_not_called()
            read.assert_not_called()
        finally:
            if entry.state is ConfigEntryState.LOADED:
                assert await hass.config_entries.async_unload(entry.entry_id)


async def install_current_clock(workspace):
    await workspace.evaluate("""element=>{
      const clock=element.reviewCurrentClock={time:0,next:0,timers:new Map()};
      element.currentVisual.player.clock={now:()=>clock.time,set:callback=>{clock.timers.set(++clock.next,callback);return clock.next;},clear:id=>clock.timers.delete(id)};
      clock.advance=ms=>{clock.time+=ms;const pending=[...clock.timers.values()];clock.timers.clear();pending.forEach(callback=>callback());};
    }""")


async def test_history_preview_transfer_and_undo_never_republish(virtual_workspace):
    workspace, _ = virtual_workspace
    capture = workspace.locator("[data-input]")
    await capture.focus()
    await capture.press("A")
    await workspace.locator("[data-send]").click()
    await expect(workspace.locator("[data-notice]")).to_contain_text("Published locally")
    await workspace.locator("[data-clear]").click()
    await workspace.locator("[data-history]").click()
    history = workspace.locator("[data-publish-history]")
    await expect(history).to_be_visible()
    rows = history.get_by_role("option")
    await expect(rows).to_have_count(1)
    await rows.first.click()
    await expect(history.locator("[data-detail]")).to_be_visible()
    assert await workspace.evaluate("element=>element.draft.cells[0]") == "Blank"
    await history.locator("[data-load]").click()
    await expect(history).not_to_be_visible()
    assert await workspace.evaluate("element=>element.draft.cells[0]") == "A"
    await expect(capture).to_be_focused()
    await capture.press("Control+z")
    assert await workspace.evaluate("element=>element.draft.cells[0]") == "Blank"
    await workspace.locator("[data-history]").click()
    await expect(history.get_by_role("option")).to_have_count(1)


async def test_virtual_current_acceptance_supersession_and_reduced_motion(
    virtual_workspace, browser_page
):
    workspace, entry = virtual_workspace
    page, _ = browser_page
    await install_current_clock(workspace)
    await workspace.locator(".transition-picker summary").click()
    await workspace.locator('.transition-picker [data-value="column"]').click()
    await workspace.locator("[data-step-size]").fill("2")
    await workspace.locator("[data-step-delay]").fill("100")
    capture = workspace.locator("[data-input]")
    await capture.focus()
    await page.keyboard.insert_text("A")
    await workspace.locator("[data-send]").click()
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "true")
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    assert await workspace.evaluate("element=>element.session.state.current.bits[0][0]") == "A"
    assert await workspace.evaluate("element=>element.session.state.playground_transition") == {
        "strategy": "column",
        "step_size": 2,
        "step_interval_ms": 100,
    }
    await expect(workspace.locator("[data-current] .cell").first).to_have_text("")
    await workspace.evaluate("element=>element.reviewCurrentClock.advance(18)")
    await expect(workspace.locator("[data-current] .cell").first).to_have_attribute(
        "data-color", "White"
    )
    await workspace.evaluate(
        "element=>{element.reviewOldCurrentTick=[...element.reviewCurrentClock.timers.values()][0];element.reviewCurrentGeneration=element.currentVisual.player.generation;}"
    )
    await capture.press("Home")
    await page.keyboard.insert_text("B")
    assert await workspace.evaluate(
        "element=>element.currentVisual.player.generation===element.reviewCurrentGeneration"
    )
    await workspace.locator("[data-send]").click()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace.locator("[data-notice]")).to_contain_text("Published locally")
    assert await workspace.evaluate("element=>element.session.state.current.bits[0][0]") == "B"
    assert await workspace.evaluate(
        """element=>{const before=element.currentVisual.cells.join();element.reviewOldCurrentTick();return before===element.currentVisual.cells.join()&&element.reviewCurrentClock.timers.size===1;}"""
    )
    await workspace.evaluate("element=>element.reviewCurrentClock.advance(5000)")
    await expect(workspace.locator("[data-current] .cell").first).to_have_text("B")
    await expect(workspace.locator("[data-current]")).to_have_attribute("aria-busy", "false")
    await expect(workspace.locator("[data-draft] .cell").first).to_have_text("B")
    await capture.press("Home")
    await page.keyboard.insert_text("C")
    await workspace.locator("[data-send]").click()
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "true")
    await page.emulate_media(reduced_motion="reduce")
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "false")
    await expect(workspace.locator("[data-current] .cell").first).to_have_text("C")
    await page.emulate_media(reduced_motion="no-preference")
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "false")
    assert entry.runtime_data.data.bits[0][0] == "C"


async def test_virtual_current_external_publish_detach_target_change_and_unload(
    virtual_workspace, installation, hass
):
    workspace, entry = virtual_workspace
    await install_current_clock(workspace)
    await entry.runtime_data.async_publish(
        LogicalMessage([["A"] * 22 for _ in range(6)]),
        strategy="row",
        step_size=2,
        step_interval_ms=100,
    )
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "true")
    await expect(workspace.locator("[data-strategy]")).to_have_value("")
    assert await workspace.evaluate("""element=>{
      const clock=element.reviewCurrentClock,old=[...clock.timers.values()][0],parent=element.parentNode,next=element.nextSibling;
      element.remove();old();const stopped=!element.currentVisual.player.active&&clock.timers.size===0&&element.motionQuery===null;
      parent.insertBefore(element,next);return stopped;
    }""")
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "false")
    await expect(workspace.locator("[data-current] .cell").first).to_have_text("A")
    await expect(workspace.locator("[data-draft] .cell").first).to_have_text("")
    await workspace.locator("[data-picker]").select_option(installation[3])
    await expect(workspace.get_by_role("heading", name="Current board", exact=True)).to_be_visible()
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "false")
    await workspace.locator("[data-picker]").select_option(entry.entry_id)
    await expect(
        workspace.get_by_role("heading", name="Playground board", exact=True)
    ).to_be_visible()
    await entry.runtime_data.async_publish(LogicalMessage([["B"] * 22 for _ in range(6)]))
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "true")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "false")
    await expect(workspace.locator("[data-notice]")).to_contain_text("unavailable")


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
    await expect(workspace.get_by_role("heading", name="Playground", exact=True)).to_be_visible()
    geometry = await workspace.evaluate("""element=>{
      const root=element.shadowRoot,bar=root.querySelector('.command-bar');
      const rect=selector=>{const box=root.querySelector(selector).getBoundingClientRect();return {x:box.x,y:box.y,width:box.width,height:box.height,bottom:box.bottom,right:box.right};};
      return {bar:{client:bar.clientWidth,scroll:bar.scrollWidth},library:rect('[data-library]'),align:rect('[data-alignment-group]'),transition:rect('.transition-group'),publish:rect('.publish-group'),summary:rect('.transition-picker summary'),size:rect('.transition-field:first-child .integer-stepper'),delay:rect('.transition-field:last-child .integer-stepper'),stepper:rect('.integer-stepper-buttons button'),preview:rect('[data-play]'),send:rect('[data-send]'),rail:['[data-history]','[data-save-board]','[data-settings]'].map(rect),headingActions:root.querySelector('[data-draft]').closest('section').querySelector('.heading').querySelectorAll('button,a').length};
    }""")
    assert geometry["bar"]["scroll"] <= geometry["bar"]["client"] + 1
    assert geometry["headingActions"] == 0
    assert geometry["library"]["x"] < geometry["align"]["x"] < geometry["transition"]["x"]
    assert (
        max(geometry[key]["y"] for key in ("summary", "size", "delay"))
        - min(geometry[key]["y"] for key in ("summary", "size", "delay"))
        < 2
    )
    assert abs(geometry["preview"]["bottom"] - geometry["summary"]["bottom"]) < 2
    assert abs(geometry["preview"]["x"] - geometry["size"]["x"]) < 2
    assert abs(geometry["preview"]["right"] - geometry["delay"]["right"]) < 2
    assert geometry["preview"]["y"] >= geometry["size"]["bottom"]
    assert geometry["preview"]["y"] >= geometry["delay"]["bottom"]
    assert abs(geometry["size"]["width"] - geometry["delay"]["width"]) < 2
    assert geometry["stepper"]["width"] >= 32
    assert geometry["stepper"]["height"] >= 26
    preview_border = await workspace.locator("[data-play]").evaluate("""element=>{
      const style=getComputedStyle(element);
      return {width:style.borderTopWidth,style:style.borderTopStyle};
    }""")
    assert preview_border == {"width": "1px", "style": "solid"}
    rail = geometry["rail"]
    assert max(item["x"] for item in rail) - min(item["x"] for item in rail) < 1
    assert rail[0]["y"] < rail[1]["y"] < rail[2]["y"]
    assert all(abs(item["width"] - 44) < 1 and abs(item["height"] - 44) < 1 for item in rail)
    assert rail[0]["x"] >= geometry["transition"]["right"]
    if width > 1100:
        assert abs(geometry["preview"]["bottom"] - geometry["send"]["bottom"]) < 2
        assert abs(geometry["send"]["bottom"] - geometry["summary"]["bottom"]) < 2
        assert abs(geometry["send"]["y"] - geometry["preview"]["y"]) < 2
    assert abs(geometry["send"]["height"] - 44) < 2
    for selector in ("[data-step-size]", "[data-step-delay]"):
        assert (
            await workspace.locator(selector).evaluate(
                "element=>getComputedStyle(element).textAlign"
            )
            == "right"
        )
    await expect(workspace.locator("[data-library]")).to_be_enabled()
    await expect(workspace.locator("[data-save-board]")).to_be_enabled()
    await expect(workspace.locator("[data-history]")).to_be_enabled()
    await expect(workspace.locator(".action-rail svg")).to_have_count(3)
    increase = workspace.get_by_role("button", name="Increase Step size", exact=True)
    await expect(increase).to_be_disabled()
    await workspace.locator(".transition-picker summary").click()
    menu = await workspace.locator(".transition-options").bounding_box()
    assert menu is not None
    assert menu["width"] >= 350
    assert menu["width"] > geometry["summary"]["width"]
    assert menu["x"] >= 0 and menu["x"] + menu["width"] <= width
    await workspace.locator('.transition-picker [data-value="row"]').click()
    await increase.click()
    await expect(workspace.locator("[data-step-size]")).to_have_value("2")
    await workspace.get_by_role("button", name="Decrease Step size", exact=True).click()
    await expect(workspace.locator("[data-step-size]")).to_have_value("1")
    await workspace.get_by_role("button", name="Decrease Step size", exact=True).click()
    await expect(workspace.locator("[data-step-size]")).to_have_value("1")
    await workspace.get_by_role("button", name="Increase Step delay (ms)", exact=True).click()
    await expect(workspace.locator("[data-step-delay]")).to_have_value("1")
