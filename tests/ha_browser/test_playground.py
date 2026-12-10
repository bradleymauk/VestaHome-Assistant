"""Existing isolated browsers: virtual publication and WPF-style command geometry."""

import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import area_registry
from playwright.async_api import expect
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.history_repository import SCHEMA_V1, HistoryRepository
from custom_components.vestahome.note_playground import STORAGE_KEY, TARGET_ID
from tests.ha_browser.library_ui import dismiss_tooltip

# Reuse the existing browser lifecycle owner and both required engine fixtures.
from tests.ha_browser.test_workspace import browser_engine as browser_engine
from tests.ha_browser.test_workspace import browser_page as browser_page
from tests.ha_browser.test_workspace import open_workspace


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
            await expect(workspace.locator("[data-send]")).to_be_enabled(timeout=15000)
            yield workspace, entry
            send.assert_not_called()
            read.assert_not_called()
        finally:
            if entry.state is ConfigEntryState.LOADED:
                assert await hass.config_entries.async_unload(entry.entry_id)


async def install_current_clock(workspace):
    await workspace.evaluate("""element=>{
      const clock=element.reviewCurrentClock={time:0,next:0,timers:new Map()};
      element.currentVisual.player.clock={now:()=>clock.time,set:(callback,delay)=>{clock.delay=delay;clock.timers.set(++clock.next,callback);return clock.next;},clear:id=>clock.timers.delete(id)};
      clock.advance=ms=>{clock.time+=ms;const pending=[...clock.timers.values()];clock.timers.clear();pending.forEach(callback=>callback());};
    }""")


@pytest.mark.parametrize("drop_reply", [False, True])
async def test_note_profile_survives_publication_and_original_review(
    installation, browser_page, hass, drop_reply
):
    room = area_registry.async_get(hass).async_create("Note Office")
    owner = hass.data[STORAGE_KEY]
    review = await owner.snapshot()
    saved = await owner.set_preferences(
        review["revision"], profile={"appearance": "White", "area_id": room.id}
    )
    assert saved["committed"]

    workspace = await open_workspace(installation, browser_page)
    picker = workspace.get_by_role("combobox", name="Board", exact=True)
    await picker.click()
    await workspace.locator(f'.board-target-options [data-area-value="{TARGET_ID}"]').click()
    await expect(picker).to_contain_text("Note Office")
    await expect(workspace).to_have_attribute("finish", "White")
    await workspace.evaluate(
        """(element, dropReply)=>{
          const note=element.notePlayground, getHass=note.getHass, changed=note.changed;
          const trace=element.notePublicationReview={sends:0,originals:0,profiles:[]};
          note.getHass=()=>{
            const hass=getHass();
            return {...hass,callWS:async command=>{
              if(command.type==='vestahome/current'&&command.operation)trace.originals++;
              if(command.type!=='vestahome/send')return hass.callWS(command);
              trace.sends++;
              const reply=await hass.callWS(command);
              if(dropReply)throw new Error('Synthetic dropped Note publication reply');
              return reply;
            }};
          };
          note.changed=()=>{
            if(note.snapshot)trace.profiles.push(note.snapshot.profile??null);
            changed();
          };
        }""",
        drop_reply,
    )

    capture = workspace.locator("[data-input]")
    await capture.focus()
    await capture.press("A")
    await workspace.locator("[data-send]").click()
    notice = workspace.locator("main [data-notice]")
    if drop_reply:
        await expect(notice).to_contain_text("original Note publication could not be verified")
        await workspace.locator("main [data-refresh]").click()
    await expect(notice).to_contain_text("Published to Playground Assistant Note")
    await expect(workspace).to_have_attribute("finish", "White")
    await expect(picker).to_contain_text("Note Office")
    trace = await workspace.evaluate("element=>element.notePublicationReview")
    assert trace["sends"] == 1
    assert trace["originals"] == int(drop_reply)
    assert trace["profiles"] and all(profile == saved["profile"] for profile in trace["profiles"])


async def test_copy_live_layout_and_tabbed_guide(virtual_workspace):
    workspace, _ = virtual_workspace
    capture = workspace.locator("[data-input]")
    await expect(workspace.locator("select[data-finish],input[data-finish]")).to_have_count(0)
    await expect(workspace.locator("#current-heading")).to_have_count(0)
    await expect(workspace.locator("[data-schedules]")).to_have_count(0)
    await expect(workspace.get_by_role("combobox", name="Board", exact=True)).to_be_visible()
    await capture.focus()
    await capture.press("A")
    await workspace.locator("[data-send]").click()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await workspace.locator("[data-clear]").click()
    await workspace.locator("[data-copy-live]").click()
    await expect(capture).to_be_focused()
    assert await workspace.evaluate("element=>element.draft.cells[0]") == "A"
    await capture.press("Control+z")
    assert await workspace.evaluate("element=>element.draft.cells[0]") == "Blank"
    bounds = await workspace.evaluate("""element=>{
      const root=element.shadowRoot,current=root.querySelector('[data-current]').getBoundingClientRect(),
        draft=root.querySelector('[data-draft]').getBoundingClientRect(),
        rails=[root.querySelector('[data-refresh]'),root.querySelector('[data-guide]'),root.querySelector('[data-open-manage]')],
        gaps=['[data-current]','[data-draft]'].map(selector=>{
          const node=root.querySelector(selector),board=node.getBoundingClientRect(),
            panel=node.closest('section').getBoundingClientRect();
          return [board.left-panel.left,panel.right-board.right];
        });
      return {current:current.width,draft:draft.width,gaps,rails:rails.map(node=>node.getBoundingClientRect().left)};
    }""")
    assert abs(bounds["current"] - bounds["draft"]) < 1
    assert max(bounds["rails"]) - min(bounds["rails"]) < 1
    for left, right in bounds["gaps"]:
        assert abs(left - right) < 1
    await workspace.locator("[data-guide]").click()
    guide = workspace.locator(".playground-guide")
    await expect(guide.get_by_role("tab")).to_have_text(
        ["Keyboard Map", "Selection", "Copy/Paste", "History"]
    )
    await expect(guide.locator(".guide-keymap table")).to_have_count(3)
    rows = await guide.locator(".guide-keymap table").evaluate_all("""tables=>tables.map(table=>
      [...table.rows].map(row=>[...row.cells].map(cell=>{
        const bounds=cell.getBoundingClientRect();return {top:bounds.top,bottom:bounds.bottom};
      })))""")
    for table in rows:
        for index, (bit, shortcut) in enumerate(table):
            assert abs(bit["top"] - shortcut["top"]) < 1
            assert abs(bit["bottom"] - shortcut["bottom"]) < 1
            assert abs(bit["bottom"] - bit["top"] - 40) < 1
            if index < len(rows[0]):
                assert abs(bit["bottom"] - rows[0][index][0]["bottom"]) < 1
    await guide.get_by_role("tab", name="History", exact=True).click()
    await expect(guide.locator("#guide-page-0")).not_to_be_visible()
    await guide.get_by_role("tab", name="History", exact=True).press("Home")
    await expect(guide.get_by_role("tab", name="Keyboard Map", exact=True)).to_be_focused()
    await guide.get_by_role("tab", name="Keyboard Map", exact=True).press("Escape")
    await expect(guide).not_to_be_visible()
    await expect(workspace.locator("[data-guide]")).to_be_focused()


async def test_history_preview_transfer_and_undo_never_republish(virtual_workspace):
    workspace, _ = virtual_workspace
    capture = workspace.locator("[data-input]")
    await capture.focus()
    await capture.press("A")
    await workspace.locator("[data-send]").click()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace.locator("main [data-notice]")).not_to_be_visible()
    await workspace.locator("[data-clear]").click()
    await workspace.locator("[data-open-manage]").click()
    history = workspace.locator("[data-publish-history]")
    await expect(history).to_be_visible()
    rows = history.get_by_role("option")
    await expect(rows).to_have_count(1)
    await rows.first.click()
    await expect(history.locator("[data-detail]")).to_be_visible()
    assert await workspace.evaluate("element=>element.draft.cells[0]") == "Blank"
    await expect(history.locator("[data-load]")).to_be_hidden()
    await history.locator('[data-row-action="load"]').click()
    await expect(history).not_to_be_visible()
    assert await workspace.evaluate("element=>element.draft.cells[0]") == "A"
    await expect(capture).to_be_focused()
    await capture.press("Control+z")
    assert await workspace.evaluate("element=>element.draft.cells[0]") == "Blank"
    await workspace.locator("[data-open-manage]").click()
    await expect(history.get_by_role("option")).to_have_count(1)
    manager = workspace.locator(".manage-panel")
    await expect(manager.get_by_role("tab")).to_have_text(["Schedule", "History"])
    await expect(manager).to_have_accessible_name("VestaHome Assistant History")
    await manager.get_by_role("tab", name="Schedule").click()
    await expect(manager).to_have_accessible_name("VestaHome Assistant Schedule")
    await manager.get_by_role("tab", name="History").click()
    await expect(manager).to_have_accessible_name("VestaHome Assistant History")
    await history.get_by_role("option").first.click()
    preview = await history.locator("[data-preview]").bounding_box()
    assert preview is not None and preview["width"] <= 641
    await dismiss_tooltip(workspace, workspace.page)
    await history.get_by_role("option").first.press("Escape")
    await expect(manager).not_to_be_visible()
    await expect(workspace.locator("[data-open-manage]")).to_be_focused()


async def test_history_extended_selection_cancel_delete_and_adjacent_focus(virtual_workspace):
    workspace, _ = virtual_workspace
    capture = workspace.locator("[data-input]")
    for character in ("A", "B", "C"):
        await capture.focus()
        await capture.press(character)
        await workspace.locator("[data-send]").click()
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        await expect(workspace.locator("main [data-notice]")).not_to_be_visible()
        await expect(workspace.locator("[data-send]")).to_be_enabled()
    original = await workspace.evaluate(
        "element=>({current:element.session.state.current,draft:[...element.draft.cells],revision:element.draft.revision})"
    )
    await workspace.locator("[data-open-manage]").click()
    history = workspace.locator("[data-publish-history]")
    rows = history.get_by_role("option")
    await expect(rows).to_have_count(3)
    await rows.nth(0).click()
    await expect(history.locator("[data-refresh]")).to_be_enabled()
    await rows.nth(1).click(modifiers=["Shift"])
    await expect(history.locator("[data-refresh]")).to_be_enabled()
    await expect(history.get_by_role("option", selected=True)).to_have_count(2)
    await expect(history.locator("[data-count]")).to_be_empty()
    await expect(history.locator("[data-detail]")).not_to_be_visible()
    await expect(history.locator("[data-row-action]:visible")).to_have_count(0)
    await expect(history.locator("[data-load]")).to_be_disabled()
    await rows.nth(1).press("Delete")
    confirmation = workspace.locator('dialog[aria-labelledby="history-initialize-title"]')
    await expect(confirmation.locator("[data-cancel]")).to_be_focused()
    await expect(confirmation.locator("[data-cancel]")).to_have_text("cancel")
    await confirmation.locator("[data-cancel]").press("Escape")
    await expect(confirmation).not_to_be_visible()
    await expect(workspace.locator(".manage-panel")).to_be_visible()
    await expect(rows).to_have_count(3)
    await history.locator("[data-delete-selected]").click()
    await confirmation.locator("[data-confirm]").click()
    await expect(rows).to_have_count(1)
    await expect(rows.first).to_be_focused()
    await expect(history.locator("[data-detail]")).not_to_be_visible()
    assert (
        await workspace.evaluate(
            "element=>({current:element.session.state.current,draft:[...element.draft.cells],revision:element.draft.revision})"
        )
        == original
    )
    await workspace.locator(".manage-panel > .dialog-titlebar [data-dialog-dismiss]").click()
    await workspace.locator("[data-open-manage]").click()
    await expect(history.get_by_role("option")).to_have_count(1)


@pytest.mark.parametrize("reconnect", [False, True])
async def test_history_lost_committed_reply_checks_exact_original_without_redelete(
    virtual_workspace, reconnect
):
    workspace, _ = virtual_workspace
    capture = workspace.locator("[data-input]")
    await capture.focus()
    await capture.press("A")
    await workspace.locator("[data-send]").click()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace.locator("main [data-notice]")).not_to_be_visible()
    await workspace.locator("[data-open-manage]").click()
    history = workspace.locator("[data-publish-history]")
    await history.get_by_role("option").first.click()
    delete = history.locator('[data-row-action="delete"]').first
    await expect(delete).to_be_enabled()
    original = await workspace.evaluate(
        "element=>({current:element.session.state.current,draft:[...element.draft.cells],revision:element.draft.revision})"
    )
    await workspace.evaluate("""element=>{
      const panel=element.historyPanel,original=panel.client.hass,requests=element.reviewHistoryDeletes=[];
      const wrapper=Object.create(original);wrapper.callWS=async request=>{
        const payload=request.type==='vestahome/history'?JSON.parse(request.payload):null;
        if(payload?.op==='delete')requests.push(payload);
        const result=await original.callWS(request);
        if(payload?.op==='delete'&&requests.length===1)throw new Error('Synthetic reply lost after committed deletion');
        return result;
      };element.reviewHistoryHass=wrapper;panel.connect(wrapper);
    }""")
    await delete.click()
    confirmation = workspace.locator('dialog[aria-labelledby="history-initialize-title"]')
    await confirmation.locator("[data-confirm]").click()
    await expect(history.locator("[data-notice]")).to_contain_text("outcome is not confirmed")
    await expect(history.locator("[data-delete-selected]")).to_be_disabled()
    if reconnect:
        await workspace.evaluate(
            "element=>{element.historyPanel.disconnect();element.historyPanel.connect(element.reviewHistoryHass);}"
        )
        await workspace.locator("[data-open-manage]").click()
    check_original = history.get_by_role("button", name="Check original deletion")
    await expect(check_original).to_be_visible()
    await check_original.click()
    await expect(check_original).not_to_be_visible()
    await expect(history.locator("[data-notice]")).to_be_empty()
    await expect(history.get_by_role("option")).to_have_count(0)
    await expect(workspace.locator('[data-manage-tab="history"]')).to_be_focused()
    assert await workspace.evaluate(
        """element=>{
          const requests=element.reviewHistoryDeletes;
          if(requests.length!==2)return false;
          const [submitted,{original_only,...reviewed}]=requests;
          return original_only===true&&!Object.hasOwn(submitted,'original_only')
            &&JSON.stringify(submitted)===JSON.stringify(reviewed);
        }"""
    )
    assert (
        await workspace.evaluate(
            "element=>({current:element.session.state.current,draft:[...element.draft.cells],revision:element.draft.revision})"
        )
        == original
    )


def legacy_history_fixture(path):
    """Explicit disposable-HA fixture only; never a runtime downgrade/repair path."""
    repository = HistoryRepository(path)
    state = repository.validate_startup()
    assert state.revision == 0 and repository.list_metadata()[1] == ()
    with closing(sqlite3.connect(path, autocommit=True)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("DROP TABLE state")
        connection.execute("DROP TABLE deletions")
        connection.execute("DROP TABLE entries")
        connection.execute(SCHEMA_V1[1])
        connection.execute(SCHEMA_V1[0])
        connection.execute("INSERT INTO state VALUES(1,?,0)", (state.store_id,))
        connection.execute("PRAGMA user_version=1")
        connection.execute("COMMIT")
    assert HistoryRepository(path).validate_startup().schema_version == 1
    return path.read_bytes()


async def test_legacy_history_upgrade_is_explicit_cancel_first_and_preserves_identity(
    virtual_workspace, hass
):
    workspace, _ = virtual_workspace
    # hass.config is the existing isolated temporary installation fixture, not
    # a path discovered on the owner's machine or a running production store.
    path = Path(hass.config.path("vestahome", "history.sqlite3"))
    before = await hass.async_add_executor_job(legacy_history_fixture, path)
    await workspace.locator("[data-open-manage]").click()
    history = workspace.locator("[data-publish-history]")
    await expect(history.locator("[data-upgrade]")).to_be_visible()
    identity = await workspace.evaluate("element=>element.historyPanel.scope.store_id")
    await history.locator("[data-upgrade]").click()
    confirmation = workspace.locator('dialog[aria-labelledby="history-initialize-title"]')
    await expect(confirmation.locator("[data-cancel]")).to_be_focused()
    await confirmation.locator("[data-cancel]").click()
    assert await hass.async_add_executor_job(path.read_bytes) == before
    await history.locator("[data-upgrade]").click()
    await confirmation.locator("[data-confirm]").click()
    await expect(history.locator("[data-upgrade]")).not_to_be_visible()
    await expect(history.locator("[data-notice]")).to_be_empty()
    assert await workspace.evaluate(
        "element=>({id:element.historyPanel.scope.store_id,revision:element.historyPanel.scope.revision,schema:element.historyPanel.scope.schema_version})"
    ) == {"id": identity, "revision": "1", "schema": 3}
    await workspace.locator(".manage-panel > .dialog-titlebar [data-dialog-dismiss]").click()
    await workspace.locator("[data-open-manage]").click()
    await expect(history.locator("[data-upgrade]")).not_to_be_visible()


async def test_virtual_current_acceptance_supersession_and_reduced_motion(
    virtual_workspace, browser_page
):
    workspace, entry = virtual_workspace
    page, _ = browser_page
    await install_current_clock(workspace)
    await workspace.locator(".transition-group .transition-picker summary").click()
    await workspace.locator('.transition-group .transition-picker [data-value="column"]').click()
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
    await workspace.evaluate(
        "element=>element.reviewCurrentClock.advance(element.reviewCurrentClock.delay)"
    )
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
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace.locator("main [data-notice]")).not_to_be_visible()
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
    await expect(workspace.locator(".transition-group [data-strategy]")).to_have_value("")
    assert await workspace.evaluate("""element=>{
      const clock=element.reviewCurrentClock,old=[...clock.timers.values()][0],parent=element.parentNode,next=element.nextSibling;
      element.remove();old();const stopped=!element.currentVisual.player.active&&clock.timers.size===0&&element.motionQuery===null;
      parent.insertBefore(element,next);return stopped;
    }""")
    await expect(workspace.locator("[data-send]")).to_be_enabled()
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "false")
    await expect(workspace.locator("[data-current] .cell").first).to_have_text("A")
    await expect(workspace.locator("[data-draft] .cell").first).to_have_text("")
    await workspace.get_by_role("combobox", name="Board", exact=True).click()
    # Reproduce the retained metadata update that previously replaced the open
    # popup between pointer-down and selection, using the real read owner.
    popup = workspace.locator(".board-target-options:popover-open")
    retained = await popup.element_handle()
    await workspace.evaluate("""async element=>{
      const current=element.hass;
      element.hass={...current,devices:{...current.devices},areas:{...current.areas}};
      await element.nativeRoomRefresh.task;
    }""")
    assert await popup.evaluate("(element,original)=>element===original", retained)
    await retained.dispose()
    await workspace.locator(f'.board-target-options [data-area-value="{installation[3]}"]').click()
    await expect(workspace.get_by_role("region", name="Live board", exact=True)).to_be_visible()
    await expect(workspace.locator("[data-picker]")).to_have_value(installation[3])
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "false")
    await workspace.get_by_role("combobox", name="Board", exact=True).click()
    await workspace.locator(f'.board-target-options [data-area-value="{entry.entry_id}"]').click()
    await expect(workspace.get_by_role("region", name="Live board", exact=True)).to_be_visible()
    await entry.runtime_data.async_publish(LogicalMessage([["B"] * 22 for _ in range(6)]))
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "true")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await expect(workspace.locator("[data-picker]")).to_have_value(installation[3])
    await expect(workspace.locator("[data-current]")).to_have_attribute("data-animating", "false")
    await expect(workspace.locator("[data-current] .cell").first).not_to_have_text("B")
    await expect(workspace.get_by_role("region", name="Live board", exact=True)).to_be_visible()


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
            await expect(workspace.locator("[data-send]")).to_be_enabled(timeout=15000)
            await expect(
                workspace.get_by_role("region", name="Live board", exact=True)
            ).to_be_visible()
            capture = workspace.locator("[data-input]")
            await capture.focus()
            await page.keyboard.insert_text("HELLO")
            await workspace.locator("[data-send]").click()
            await expect(workspace.locator("[data-current] .cell").first).to_have_text("H")
            await expect(workspace.locator("[data-send]")).to_be_enabled()
            await expect(workspace.locator("main [data-notice]")).not_to_be_visible()
            await page.reload()
            await expect(workspace.locator("[data-send]")).to_be_enabled(timeout=15000)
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
      return {bar:{client:bar.clientWidth,scroll:bar.scrollWidth},library:rect('[data-library]'),align:rect('[data-alignment-group]'),transition:rect('.transition-group'),publish:rect('.publish-group'),summary:rect('.transition-picker summary'),size:rect('.transition-field:first-child .integer-stepper'),delay:rect('.transition-field:last-child .integer-stepper'),stepper:rect('.integer-stepper-buttons button'),preview:rect('[data-play]'),send:rect('[data-send]'),rail:['[data-open-manage]','[data-save-board]','[data-settings]'].map(rect),headingActions:root.querySelector('[data-draft]').closest('section').querySelector('.heading').querySelectorAll('button,a').length};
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
    assert abs(geometry["stepper"]["height"] - 20) < 1
    preview_border = await workspace.locator("[data-play]").evaluate("""element=>{
      const style=getComputedStyle(element);
      return {width:style.borderTopWidth,style:style.borderTopStyle};
    }""")
    assert preview_border == {"width": "1px", "style": "solid"}
    rail = geometry["rail"]
    assert max(item["x"] for item in rail) - min(item["x"] for item in rail) < 1
    assert rail[0]["y"] < rail[1]["y"] < rail[2]["y"]
    assert all(abs(item["width"] - 36) < 1 and abs(item["height"] - 36) < 1 for item in rail)
    assert rail[0]["x"] >= geometry["transition"]["right"]
    if width > 1100:
        assert abs(geometry["preview"]["bottom"] - geometry["send"]["bottom"]) < 2
        assert abs(geometry["send"]["bottom"] - geometry["summary"]["bottom"]) < 2
        assert geometry["send"]["y"] < geometry["preview"]["y"]
    # Now fills the shared date/recurrence area, as explicitly required for WPF parity.
    assert abs(geometry["send"]["height"] - 96) < 2
    for selector in ("[data-step-size]", "[data-step-delay]"):
        assert (
            await workspace.locator(selector).evaluate(
                "element=>getComputedStyle(element).textAlign"
            )
            == "right"
        )
    await expect(workspace.locator("[data-library]")).to_be_enabled()
    await expect(workspace.locator("button[data-save-board]")).to_be_enabled()
    await expect(workspace.locator("[data-open-manage]")).to_be_enabled()
    await expect(workspace.locator(".action-rail svg")).to_have_count(3)
    increase = workspace.get_by_role("button", name="Increase Step size", exact=True)
    await expect(increase).to_be_disabled()
    await workspace.locator(".transition-group .transition-picker summary").click()
    await expect(workspace.locator(".transition-group .transition-options")).to_be_visible()
    menu = await workspace.locator(".transition-group .transition-options").bounding_box()
    assert menu is not None
    assert menu["width"] >= 350
    assert menu["width"] > geometry["summary"]["width"]
    assert menu["x"] >= 0 and menu["x"] + menu["width"] <= width
    await workspace.locator('.transition-group .transition-picker [data-value="row"]').click()
    await increase.click()
    await expect(workspace.locator("[data-step-size]")).to_have_value("2")
    await workspace.get_by_role("button", name="Decrease Step size", exact=True).click()
    await expect(workspace.locator("[data-step-size]")).to_have_value("1")
    await workspace.get_by_role("button", name="Decrease Step size", exact=True).click()
    await expect(workspace.locator("[data-step-size]")).to_have_value("1")
    await workspace.get_by_role("button", name="Increase Step delay (ms)", exact=True).click()
    await expect(workspace.locator("[data-step-delay]")).to_have_value("25")
