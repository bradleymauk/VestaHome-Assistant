"""Permanent Library UI against isolated HA/SQLite; no owner's HA/keys/board."""

import re
from unittest.mock import patch

import pytest
from playwright.async_api import expect

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.note_playground import STORAGE_KEY
from tests.ha_browser.library_seed import connected_change
from tests.ha_browser.library_ui import carousel_window, select_category, settle_carousel
from tests.ha_browser.test_workspace import browser_engine as browser_engine
from tests.ha_browser.test_workspace import browser_page as browser_page
from tests.ha_browser.test_workspace import open_workspace


async def library_dialog(workspace, view="saved", *, direct=True):
    await workspace.locator("[data-library]").click()
    dialog = workspace.locator("[data-permanent-library]")
    await expect(dialog).to_be_visible()
    await expect(dialog.locator("[data-refresh-library]")).to_be_enabled()
    boards = dialog.locator('[data-view="boards"]')
    await expect(boards).to_be_enabled()
    if direct:
        # Direct physical boards open their Rotation draft before catalog navigation.
        await expect(dialog.locator("[data-rotation-tab]")).to_have_attribute(
            "aria-selected", "true"
        )
        await boards.click()
    await expect(boards).to_have_attribute("aria-pressed", "true")
    # Saved content is part of Boards; retained callers use the same live surface.
    if view == "saved":
        await select_category(dialog, "Saved")
        return dialog
    if view != "boards":
        await dialog.locator(f'[data-view="{view}"]').click()
    await expect(dialog.locator(f'[data-view="{view}"]')).to_be_enabled()
    return dialog


async def save_dialog(workspace):
    await workspace.locator("button[data-save-board]").click()
    dialog = workspace.locator("[data-permanent-save]")
    await expect(dialog.locator("[data-library-name]")).to_be_editable()
    await expect(dialog.locator("[data-library-name]")).to_be_focused()
    bounds = await dialog.bounding_box()
    assert bounds is not None and 300 <= bounds["width"] <= 421
    return dialog


async def reopen_library(workspace, library):
    """Use the visible entry point; healthy screens have no Refresh action."""
    await library.locator("[data-close]").click()
    await library_dialog(workspace, view="boards")


def item_action(library, action):
    """Saved/Deleted use the selected row; Graphics retains footer actions."""
    return library.locator(
        f'[data-saved-row]:has([data-item][aria-pressed="true"]) '
        f'[data-saved-action="{action}"], '
        f'[data-deleted-row]:has([data-item][aria-pressed="true"]) '
        f'[data-deleted-action="{action}"], footer [data-{action}]:not([hidden])'
    )


async def confirm_shared_change(workspace):
    """Assert direct intent; callers verify rows/receipts and permanent purge review."""
    await expect(
        workspace.get_by_role("dialog", name="Review Shared Library change", exact=True)
    ).not_to_be_visible()
    await expect(workspace.locator("dialog[data-save-review]")).not_to_be_visible()


async def seed(hass, name):
    return await change(hass, "create", name, SAVED_CATEGORY_ID, LogicalMessage.blank())


async def change(hass, *args, **kwargs):
    return await connected_change(hass, *args, **kwargs)


async def category_action(workspace, library, action):
    """Organization lives on Graphics category context menus, not hidden tool buttons."""
    identity = await library.locator("[data-category]").input_value()
    await library.locator('[data-view="boards"]').click()
    await library.locator(f'[data-category-id="{identity}"]').press("Shift+F10")
    await (
        workspace.locator("[data-library-context]")
        .get_by_role("menuitem", name=action.lower(), exact=True)
        .click()
    )


async def create_category(workspace, library, name):
    boards_selected = (
        await library.locator('[data-view="boards"]').get_attribute("aria-pressed") == "true"
    )
    if not boards_selected:
        await library.locator('[data-view="boards"]').click()
    await library.locator("[data-add-category]").click()
    dialog = workspace.locator("dialog[data-add-library-category][open]")
    await expect(dialog.locator("[data-category-name]")).to_be_focused()
    await dialog.locator("[data-category-name]").fill(name)
    await dialog.locator("[data-submit]").click()
    await expect(dialog).not_to_be_visible()
    if not boards_selected:
        await library.locator('[data-view="boards"]').click()


async def test_drag_reorder_cross_category_and_confirmed_new_category(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    for name in ("First", "Second", "Third"):
        await seed(hass, name)
    category = (await change(hass, "add_category", "Birthday")).references[0][0]
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    library = await library_dialog(workspace)
    await select_category(library, "Saved")
    first = library.get_by_role("button", name="First", exact=True)
    third = library.get_by_role("button", name="Third", exact=True)
    await expect(first).to_have_attribute("draggable", "true")
    await first.drag_to(third, target_position={"x": 12, "y": 12})
    await expect(library.locator("[data-items] .item-label")).to_have_text(
        ["First", "Third", "Second"]
    )
    await settle_carousel(library)
    await library.locator('[data-view="boards"]').click()
    await expect(library.locator("[data-thumbnail]")).to_have_count(3)
    second = library.get_by_role("button", name="Second", exact=True)
    box = await second.bounding_box()
    assert box is not None
    await first.drag_to(second, target_position={"x": box["width"] - 12, "y": 12})
    await expect(library.locator("[data-items] .item-label")).to_have_text(
        ["Third", "Second", "First"]
    )
    await settle_carousel(library)
    destination = library.locator(f'[data-category-id="{category}"]')
    expected_source = await first.get_attribute("data-item")
    await workspace.evaluate("""element=>{
      const dialog=element.shadowRoot.querySelector('[data-permanent-library]');
      element.syntheticDragSources=[];
      element.syntheticDragOrigins=[];
      dialog.addEventListener('pointerdown',event=>{
        const row=event.target.closest('[data-item]');
        if(row)element.syntheticDragOrigins.push({event:'pointerdown',id:row.dataset.item});
      });
      dialog.addEventListener('dragstart',event=>{
        const row=event.target.closest('[data-item]');
        if(row){element.syntheticDragSources.push(row.dataset.item);
          element.syntheticDragOrigins.push({event:'dragstart',id:row.dataset.item});}
      });
    }""")
    await first.drag_to(destination)
    assert await workspace.evaluate("element=>element.syntheticDragSources") == [expected_source], (
        await workspace.evaluate("element=>element.syntheticDragOrigins")
    )
    await expect(destination).to_have_accessible_name("Birthday (1)")
    await select_category(library, "Birthday")
    await expect(first).to_be_enabled()
    await first.drag_to(library.locator("[data-add-category]"))
    edit = workspace.get_by_role("dialog", name="Add Library category", exact=True)
    await expect(edit.locator("[data-library-name]")).to_be_focused()
    await edit.locator("[data-close]").click()
    await expect(destination).to_have_accessible_name("Birthday (1)")
    await expect(first).to_have_attribute("draggable", "true")
    await first.drag_to(library.locator("[data-add-category]"))
    await edit.locator("[data-library-name]").fill("Events")
    await edit.locator("[data-submit]").click()
    await expect(edit).not_to_be_visible()
    await expect(library.locator("[data-category] option:checked")).to_have_text("Events")
    await expect(
        library.locator("[data-category-rail]").get_by_role("button", name="Events (1)", exact=True)
    ).to_be_enabled()
    assert await workspace.evaluate("element=>element.draft.snapshot()") == draft


async def test_category_drag_saved_protection_and_external_drop_rejection(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    await seed(hass, "Candle")
    for name in ("Birthday", "Events"):
        await change(hass, "add_category", name)
    library = await library_dialog(workspace, "boards")
    rail = library.locator("[data-category-rail]")
    birthday = rail.get_by_role("button", name="Birthday (0)", exact=True)
    events = rail.get_by_role("button", name="Events (0)", exact=True)
    await events.drag_to(birthday, target_position={"x": 12, "y": 12})
    await expect(library.locator("[data-category] option")).to_have_text(
        ["All categories", "Color", "Events", "Birthday", "Saved"]
    )
    saved = rail.get_by_role("button", name="Saved (1)", exact=True)
    await expect(saved).to_have_attribute("draggable", "false")
    generation = await workspace.evaluate("element=>element.libraryPanel.categoryPage.generation")
    rejected = await workspace.evaluate("""element=>{
      const target=element.shadowRoot.querySelector('[data-category-id]'),data=new DataTransfer();
      data.setData('application/x-vestahome-library','internal');
      return target.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:data}));
    }""")
    assert rejected
    assert (
        await workspace.evaluate("element=>element.libraryPanel.categoryPage.generation")
        == generation
    )
    await library.locator('[data-view="deleted"]').click()
    # Deleted omits empty categories rather than showing an active drop target.
    await expect(rail.get_by_role("button", name="Events (0)", exact=True)).to_have_count(0)


async def test_category_rail_counts_selection_deletion_refresh_and_bounds(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    category = (await change(hass, "add_category", "Birthday")).references[0][0]
    await change(hass, "create", "Candle", category, LogicalMessage.blank())
    await seed(hass, "Saved item")
    original = await workspace.evaluate("element=>element.draft.snapshot()")
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._repository.repository
    )
    library = await library_dialog(workspace)
    with patch.object(
        type(repository), "_board_detail", autospec=True, side_effect=type(repository)._board_detail
    ) as reads:
        rail = library.locator("[data-category-rail]")
        await expect(
            rail.get_by_role("button", name="All categories (3)", exact=True, include_hidden=True)
        ).to_be_enabled()
        await expect(
            rail.get_by_role("button", name="Birthday (1)", exact=True, include_hidden=True)
        ).to_have_count(1)
        await expect(rail.locator("button").last).to_have_attribute(
            "data-category-id", SAVED_CATEGORY_ID
        )
        birthday = rail.get_by_role("button", name="Birthday (1)", exact=True, include_hidden=True)
        await select_category(library, "Birthday")
        await expect(birthday).to_have_attribute("aria-pressed", "true")
        await expect(library.locator("[data-items] [data-item]")).to_have_count(1)
        assert reads.call_count == 1  # The visible thumbnail, not a category/count payload scan.
        await library.get_by_role("button", name="Candle", exact=True).click()
        await item_action(library, "delete").click()
        await expect(
            rail.get_by_role("button", name="Birthday (0)", exact=True, include_hidden=True)
        ).to_be_enabled()
        await library.locator('[data-view="deleted"]').click()
        await expect(
            rail.get_by_role("button", name="Birthday (1)", exact=True, include_hidden=True)
        ).to_be_enabled()
        await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == original
        for width in (1280, 800):
            await page.set_viewport_size({"width": width, "height": 1100})
            bounds = await library.evaluate(
                "element=>({width:element.clientWidth,scroll:element.scrollWidth})"
            )
            assert bounds["scroll"] <= bounds["width"] + 1
        await library.locator("[data-close]").click()
        await expect(rail.locator("button")).to_have_count(0)


async def test_category_rail_fails_closed_when_item_and_count_generations_disagree(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    await seed(hass, "Candle")
    library = await library_dialog(workspace)
    await workspace.evaluate("""element=>{
      const panel=element.libraryPanel,original=panel.client.page.bind(panel.client);
      element.staleRailReads=0;
      // Keep the production retry budget and every read, advancing only the backoff clock.
      element.staleRailDelays=[];
      panel.waitForLibraryPageRetry=async attempt=>{element.staleRailDelays.push(attempt);};
      const stale=page=>{
        element.staleRailReads++;
        return {...page,generation:'9223372036854775807'};
      };
      panel.client.page=async(...args)=>{
        const result=await original(...args);
        if(args[0]==='page_categories')return stale(result);
        return result.category_page?{...result,category_page:stale(result.category_page)}:result;
      };
      panel.categoryPage=null;
    }""")
    await reopen_library(workspace, library)
    await expect(library.locator("[data-error]")).to_contain_text(
        re.compile(r"Library changed|could not be refreshed")
    )
    assert await workspace.evaluate("element=>element.staleRailReads") >= 15
    assert await workspace.evaluate("element=>element.staleRailDelays") == list(range(1, 14))
    await expect(library.locator("[data-items] [data-item]")).to_have_count(0)
    await expect(library.locator("[data-load]")).to_be_disabled()
    # An unadmitted first rail may be absent. No stale rows or counts may be usable.
    await expect(library.locator("[data-category-rail] button:enabled")).to_have_count(0)
    await expect(
        library.locator("[data-category-rail] .category-count").filter(has_text=re.compile(r"\d"))
    ).to_have_count(0)


async def test_graphics_fetches_only_visible_thumbnails_and_revalidates_selection(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for index in range(33):
        await seed(hass, f"Item {index:02}")
    message = LogicalMessage((("A", "Yellow") + ("Blank",) * 20,) + (("Blank",) * 22,) * 5)
    await change(hass, "create", "Rendered", SAVED_CATEGORY_ID, message)
    before = await workspace.locator("[data-draft]").inner_text()
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._repository.repository
    )
    # Admission recreates repository instances; observe the class boundary so
    # subsequent reads cannot escape the bounded-thumbnail assertion.
    with patch.object(
        type(repository), "_board_detail", autospec=True, side_effect=type(repository)._board_detail
    ) as reads:
        library = await library_dialog(workspace, view="boards")
        await select_category(library, "Saved")
        await expect(library.locator('[data-view="boards"]')).to_be_enabled()
        await expect(library.locator("[data-thumbnail]")).to_have_count(4)
        await expect(library.locator("[data-thumbnail] .cell")).to_have_count(528)
        # The verified initial selection reuses its admitted thumbnail.
        assert 4 <= reads.call_count <= 8
        initial_reads = reads.call_count
        rendered = library.get_by_role("button", name="Rendered", exact=True)
        await expect(rendered.locator(".cell").first).to_have_text("A")
        await expect(rendered.locator(".cell").nth(1)).to_have_attribute("data-color", "Yellow")
        await expect(rendered.locator("[data-thumbnail]")).to_have_attribute("aria-hidden", "true")
        await expect(library.locator("[data-carousel-prev]")).to_be_disabled()
        await carousel_window(library, "next", "5–8 of 32")
        await expect(library.locator("[data-carousel-position]")).to_contain_text("5–8 of 32")
        await expect(library.locator('[data-view="boards"]')).to_be_enabled()
        assert reads.call_count <= initial_reads + 4
        await expect(rendered).to_have_count(0)
        await carousel_window(library, "prev", "1–4 of 32")
        await expect(library.locator('[data-view="boards"]')).to_be_enabled()
        assert reads.call_count <= initial_reads + 8
        previous_reads = reads.call_count
        await rendered.click()
        await expect(item_action(library, "load")).to_be_enabled()
        assert reads.call_count <= previous_reads + 1
        await expect(library.locator("[data-detail] .cell").first).to_have_text("A")
        await expect(workspace.locator("[data-draft]")).to_have_text(before)
        await item_action(library, "load").click()
        await expect(library).not_to_be_visible()
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("A")
        await page.keyboard.press("Control+z")
        await expect(workspace.locator("[data-draft]")).to_have_text(before)
        library = await library_dialog(workspace)
        await library.locator('[data-view="boards"]').click()
        await expect(library.locator('[data-view="boards"]')).to_be_enabled()
        await library.locator("[data-items] [data-item]").first.press("End")
        await expect(library.locator('[data-view="boards"]')).to_be_enabled()
        # End opens the last bounded 32-record page, then its last four cards.
        await expect(library.locator("[data-thumbnail]")).to_have_count(4)
        await expect(library.locator("[data-carousel-position]")).to_contain_text("29–32 of 32")
        await expect(library.locator("[data-carousel-next]")).to_be_disabled()
        await library.locator('[data-view="deleted"]').click()
        await expect(library.locator("[data-carousel]")).not_to_be_visible()
        await expect(library.locator("[data-thumbnail]")).to_have_count(0)


async def test_graphics_overtaken_batch_revalidates_visible_frames_by_exact_revision(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    for index in range(4):
        await seed(hass, f"Item {index}")
    # Only the batch is stale. Point reads are safe when each revision and the
    # closing policy still agree. The rail mismatch case above must fail closed.
    await workspace.evaluate("""element=>{
      const client=element.libraryPanel.client,read=client.readRequest.bind(client);
      const trace=element.frameReads={batch:[],exact:[]};
      client.readRequest=async(request,...rest)=>{
        if(request.op==='get_boards'&&request.presentation&&!trace.batch.length){
          trace.batch=request.identities;
          request={...request,generation:String(BigInt(request.generation)-1n)};
        }
        if(request.expected_revision)trace.exact.push(request.identity);
        return read(request,...rest);
      };
    }""")
    library = await library_dialog(workspace, "boards")
    await expect(library.locator("[data-thumbnail] .cell")).to_have_count(528)
    reads = await workspace.evaluate("element=>element.frameReads")
    assert len(reads["batch"]) == 4
    assert set(reads["batch"]) <= set(reads["exact"])
    await expect(library.locator("[data-error]")).to_be_empty()


async def test_graphics_minimum_desktop_bounds_keyboard_delete_and_session_cleanup(
    installation, browser_page, hass
):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page, width=800)
    await page.set_viewport_size({"width": 800, "height": 800})
    for index in range(5):
        await seed(hass, f"Item {index}")
    library = await library_dialog(workspace)
    await library.locator('[data-view="boards"]').click()
    await expect(library.locator('[data-view="boards"]')).to_be_enabled()
    dimensions = await library.locator("[data-items]").evaluate(
        "element=>({client:element.clientWidth,scroll:element.scrollWidth})"
    )
    assert dimensions["client"] > 0
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    await library.locator("[data-items] [data-item]").first.press("End")
    row = library.get_by_role("button", name="Item 0", exact=True)
    await row.focus()
    await page.keyboard.press("Enter")
    await expect(item_action(library, "delete")).to_be_enabled()
    await row.press("Delete")
    await expect(row).to_have_count(0)
    await expect(library.locator('[data-view="boards"]')).to_be_enabled()
    await library.locator('[data-view="boards"]').focus()
    await page.keyboard.press("Control+z")
    await expect(row).to_be_visible()
    await expect(row).to_be_focused()
    await expect(library.locator("[data-status]")).to_be_empty()
    await expect(library.locator('[data-view="boards"]')).to_be_enabled()
    await library.press("Escape")
    await expect(library).not_to_be_visible()
    await expect(library.locator("[data-thumbnail]")).to_have_count(0)
    library = await library_dialog(workspace)
    await expect(library.locator('[data-view="boards"]')).to_have_attribute("aria-pressed", "true")
    await expect(library.locator("[data-thumbnail]")).to_have_count(4)
    await expect(library.locator("[data-carousel-position]")).to_contain_text("1–4 of 5")


async def test_library_defaults_to_graphics_and_save_enter_keeps_overwrite_cancel_safe(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    await seed(hass, "Existing keyboard board")
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._repository.repository
    )
    with patch.object(
        type(repository), "_board_detail", autospec=True, side_effect=type(repository)._board_detail
    ) as reads:
        library = await library_dialog(workspace, view="boards")
        await expect(library.locator("[data-thumbnail]")).to_have_count(2)
        await expect(library.locator("[data-thumbnail] .cell")).to_have_count(264)
        assert reads.call_count == 2  # Color field and the saved board each load once.
    await library.locator("[data-close]").click()
    save = await save_dialog(workspace)
    await save.locator("[data-library-name]").fill("Enter saved board")
    await expect(save.locator("[data-submit]")).to_be_enabled()
    await save.locator("[data-library-name]").press("Enter")
    await expect(save).not_to_be_visible()
    save = await save_dialog(workspace)
    await save.locator("[data-library-name]").fill("Existing keyboard board")
    await expect(save.locator("[data-submit]")).to_be_enabled()
    await save.locator("[data-library-name]").press("Enter")
    overwrite = workspace.get_by_role("dialog", name="Overwrite existing board", exact=True)
    await expect(overwrite.locator("[data-close]")).to_be_focused()
    await overwrite.locator("[data-close]").press("Enter")
    await expect(overwrite).not_to_be_visible()
    await expect(save).to_be_visible()
    await save.locator("[data-close]").click()
    library = await library_dialog(workspace, view="deleted")
    await expect(library.locator("[data-items] [data-item]")).to_have_count(0)


async def test_gallery_shortcuts_ignore_other_focus_modifiers_and_return_undo_focus(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    await seed(hass, "Keyboard parity")
    library = await library_dialog(workspace)
    row = library.get_by_role("button", name="Keyboard parity", exact=True)
    await row.click()
    await expect(item_action(library, "delete")).to_be_enabled()
    for shortcut in ("Shift+Delete", "Control+Delete", "Alt+Delete"):
        await row.press(shortcut)
        await expect(row).to_be_visible()
        await expect(row).to_have_attribute("aria-pressed", "true")
    await library.locator('[data-view="boards"]').focus()
    await page.keyboard.press("Delete")
    await expect(row).to_be_visible()
    await row.press("Delete")
    await expect(row).to_have_count(0)
    await expect(library.locator('[data-view="boards"]')).to_be_enabled()
    await library.locator('[data-view="boards"]').focus()
    await page.keyboard.press("Control+Shift+z")
    await expect(row).to_have_count(0)
    await page.keyboard.press("Control+z")
    await expect(row).to_be_visible()
    await expect(row).to_be_focused()


async def test_category_rename_protection_empty_removal_and_keep_items(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    category = await change(hass, "add_category", "Birthday")
    item = await seed(hass, "Candle")
    await change(hass, "move", item.references[0][0], 1, category.references[0][0])
    library = await library_dialog(workspace)
    await select_category(library, "Saved")
    for action in ("rename", "remove", "up", "down"):
        await expect(library.locator(f"[data-category-{action}]")).to_be_disabled()
    await select_category(library, "Birthday")
    category_row = library.locator(f'[data-category-id="{category.references[0][0]}"]')
    original_bounds = await category_row.bounding_box()
    await category_action(workspace, library, "Edit")
    rename = library.locator("[data-category-editor]")
    name = rename.get_by_role("textbox", name="Category name", exact=True)
    await expect(name).to_be_focused()
    await expect(category_row).to_be_hidden()
    editing_bounds = await rename.bounding_box()
    assert original_bounds is not None and editing_bounds is not None
    assert abs(original_bounds["y"] - editing_bounds["y"]) < 1
    assert editing_bounds["height"] >= original_bounds["height"]
    assert abs(original_bounds["width"] - editing_bounds["width"]) < 1
    await name.fill("   ")
    await expect(rename.locator("[data-category-inline-save]")).to_be_disabled()
    await name.fill(" saved ")
    await rename.locator("[data-category-inline-save]").click()
    await expect(library.locator("[data-error]")).to_have_text("Category already exists")
    await name.fill("  Celebrations  ")
    await rename.locator("[data-category-inline-save]").click()
    await expect(rename).not_to_be_visible()
    await select_category(library, "Celebrations")
    await category_action(workspace, library, "Delete")
    remove = workspace.get_by_role("dialog", name="Remove category", exact=True)
    await expect(remove.locator("[data-close]")).to_be_focused()
    await remove.press("Escape")
    await expect(remove).not_to_be_visible()
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
    await category_action(workspace, library, "Delete")
    await remove.locator("[data-keep-category]").click()
    await expect(remove).not_to_be_visible()
    await select_category(library, "Saved")
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
    await create_category(workspace, library, "Empty")
    await select_category(library, "Empty")
    await category_action(workspace, library, "Delete")
    await expect(library.locator("[data-category] option", has_text="Empty")).to_have_count(0)
    await expect(remove).not_to_be_visible()


async def test_category_stale_confirmation_archive_and_identity_safe_restore(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    category = await change(hass, "add_category", "Birthday")
    item = await seed(hass, "Candle")
    await change(hass, "move", item.references[0][0], 1, category.references[0][0])
    library = await library_dialog(workspace)
    await select_category(library, "Birthday")
    await category_action(workspace, library, "Delete")
    remove = workspace.get_by_role("dialog", name="Remove category", exact=True)
    await expect(remove.locator("[data-submit]")).to_be_enabled()
    await seed(hass, "Concurrent")
    await remove.locator("[data-submit]").click()
    await expect(remove.locator("[data-error]")).to_contain_text("The Library changed")
    await remove.locator("[data-close]").click()
    await reopen_library(workspace, library)
    await select_category(library, "Birthday")
    await expect(library.locator("[data-refresh-library]")).to_be_enabled()
    await category_action(workspace, library, "Delete")
    await remove.locator("[data-submit]").click()
    await expect(remove).not_to_be_visible()
    replacement = await change(hass, "add_category", "Birthday")
    await library.locator('[data-view="deleted"]').click()
    await library.get_by_role("button", name="Candle", exact=True).click()
    await expect(item_action(library, "restore")).to_be_enabled()
    await item_action(library, "restore").click()
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_have_count(0)
    await expect(library.locator("[data-status]")).to_be_empty()
    # The visible rail owns the active category list. The retired category and
    # the newly created namesake must remain separate, including after reload.
    rail = library.locator("[data-category-rail]")
    restored = rail.locator(f'[data-category-id="{category.references[0][0]}"]')
    namesake = rail.locator(f'[data-category-id="{replacement.references[0][0]}"]')
    await library.locator('[data-view="boards"]').click()
    await expect(restored).to_have_accessible_name("Birthday (restored 1) (1)")
    await expect(namesake).to_have_accessible_name("Birthday (0)")
    await restored.click()
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
    await namesake.click()
    await expect(library.locator("[data-items] [data-item]")).to_have_count(0)
    await library.locator("[data-close]").click()
    await browser_page[0].reload()
    library = await library_dialog(workspace, "boards")
    await expect(restored).to_have_accessible_name("Birthday (restored 1) (1)")
    await expect(namesake).to_have_accessible_name("Birthday (0)")


async def test_category_order_survives_reload_with_saved_tab(installation, browser_page, hass):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for name in ("First", "Second"):
        await change(hass, "add_category", name)
    library = await library_dialog(workspace)
    await select_category(library, "Second")
    rail = library.locator("[data-category-rail]")
    await rail.get_by_role("button", name="Second (0)", exact=True).drag_to(
        rail.get_by_role("button", name="First (0)", exact=True),
        target_position={"x": 12, "y": 12},
    )
    expected = ["All categories", "Color", "Second", "First", "Saved"]
    await expect(library.locator("[data-category] option")).to_have_text(expected)
    await library.locator("[data-close]").click()
    await page.reload()
    library = await library_dialog(workspace)
    await expect(library.locator("[data-category] option")).to_have_text(expected)
    await expect(library.locator('[data-view="saved"]')).to_have_count(1)


async def test_category_unknown_commit_reconciles_original_without_second_removal(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    category = await change(hass, "add_category", "Birthday")
    item = await seed(hass, "Candle")
    await change(hass, "move", item.references[0][0], 1, category.references[0][0])
    library = await library_dialog(workspace)
    await select_category(library, "Birthday")
    await category_action(workspace, library, "Delete")
    remove = workspace.get_by_role("dialog", name="Remove category", exact=True)
    await expect(remove).to_be_visible()
    await expect(remove.locator("[data-keep-category]")).to_be_enabled()
    await workspace.evaluate("""element=>{
      const client=element.libraryPanel.client,send=client.transport.bind(client);
      const trace=element.categoryReceipt={sent:[],checked:[]};
      client.transport=async(channel,request,...rest)=>{
        if(!request)return send(channel,request,...rest);
        const deleting=request.op==='execute'&&request.command==='delete_category';
        if(deleting)trace.sent.push(request.token);
        if(request.op==='reconcile')trace.checked.push(request.token);
        const result=await send(channel,request,...rest);
        if(deleting&&result?.generation)throw new Error('synthetic lost reply');
        return result;
      };
    }""")
    await remove.locator("[data-keep-category]").click()
    await expect(remove.locator("[data-error]")).to_contain_text("not confirmed")
    await expect(remove.locator("[data-submit]")).to_be_disabled()
    await expect(remove.locator("[data-keep-category]")).to_be_disabled()
    await remove.locator("[data-retry-library]").click()
    await expect(remove.locator("[data-status]")).to_contain_text("storage admitted")
    await remove.locator("[data-reconcile]").click()
    await expect(remove).not_to_be_visible()
    await select_category(library, "Saved")
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
    trace = await workspace.evaluate("element=>element.categoryReceipt")
    assert len(trace["sent"]) == 1
    assert trace["checked"] == trace["sent"]


async def test_permanent_save_collision_move_overwrite_reload_and_undoable_load(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    observed = await workspace.locator("[data-current]").inner_text()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await workspace.locator("[data-input]").focus()
        await page.keyboard.insert_text("OLD")
        save = await save_dialog(workspace)
        await expect(save.locator("[data-submit]")).to_be_disabled()
        await save.locator("[data-library-name]").fill("  Candle  ")
        await save.locator("[data-submit]").click()
        await expect(save).not_to_be_visible()
        library = await library_dialog(workspace)
        await create_category(workspace, library, "Birthday")
        await expect(library.locator("[data-add-category]")).to_be_enabled()
        await select_category(library, "Saved")
        destination = library.locator("[data-category-rail]").get_by_role(
            "button", name="Birthday (0)", exact=True
        )
        category_id = await destination.get_attribute("data-category-id")
        assert category_id is not None
        destination = library.locator(f'[data-category-rail] [data-category-id="{category_id}"]')
        await library.get_by_role("button", name="Candle", exact=True).drag_to(destination)
        await expect(destination).to_have_accessible_name("Birthday (1)")
        await library.locator("[data-close]").click()
        await workspace.locator("[data-clear]").click()
        await workspace.locator("[data-input]").focus()
        await workspace.locator("[data-input]").press("Home")
        await page.keyboard.insert_text("NEW")
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("N")
        save = await save_dialog(workspace)
        assert (
            await workspace.evaluate("element=>element.libraryPanel.capture.message.bits[0][0]")
            == "N"
        )
        await save.locator("[data-library-name]").fill("candle")
        await save.locator("[data-submit]").click()
        overwrite = workspace.locator("dialog[data-overwrite-review][open]")
        await expect(overwrite).to_have_accessible_name("Overwrite existing board")
        await expect(overwrite.locator("[data-summary]")).to_have_text("Candle:")
        await expect(overwrite.locator("[data-before] .cell").first).to_have_text("O")
        await expect(overwrite.locator("[data-after] .cell").first).to_have_text("N")
        await expect(overwrite.locator("[data-close]")).to_be_focused()
        await overwrite.press("Escape")
        await expect(overwrite).not_to_be_visible()
        await expect(save.locator("[data-library-name]")).to_have_value("candle")
        await save.locator("[data-submit]").click()
        await overwrite.locator("[data-submit]").click()
        await expect(overwrite).not_to_be_visible()
        await expect(save).not_to_be_visible()
        await expect(workspace.locator("button[data-save-board]")).to_be_enabled()
        await expect(workspace.locator("[data-current]")).to_have_text(observed)
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await select_category(library, "Birthday")
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(library.locator("[data-detail] .cell").first).to_have_text("N")
        await item_action(library, "load").click()
        await expect(library).not_to_be_visible()
        await expect(workspace.locator("[data-input]")).to_be_focused()
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("N")
        await page.keyboard.press("Control+z")
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text(" ")
        library = await library_dialog(workspace)
        await library.locator('[data-view="deleted"]').click()
        await library.get_by_role("button", name="Candle", exact=True).click()
        # Deleted renders the archived frame inline on the selected row.
        deleted = library.locator('[data-deleted-row]:has([data-item][aria-pressed="true"])')
        preview = deleted.get_by_role("img", name="Saved board preview. OLD")
        await expect(preview).to_be_visible()
        await expect(preview.locator(".cell").first).to_have_text("O")
        publish.assert_not_called()


async def test_permanent_delete_key_name_reuse_restore_and_confirmed_purge(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    await seed(hass, "Candle")
    library = await library_dialog(workspace)
    await library.locator('[data-view="boards"]').click()
    candle = library.get_by_role("button", name="Candle", exact=True)
    await candle.click()
    await expect(item_action(library, "delete")).to_be_enabled()
    await candle.press("Delete")
    await expect(candle).to_have_count(0)
    await expect(library.locator('[data-view="boards"]')).to_be_enabled()
    await seed(hass, "CANDLE")
    await library.locator('[data-view="boards"]').focus()
    await page.keyboard.press("Control+z")
    await expect(library.locator("[data-status]")).to_be_empty()
    recovered = library.get_by_role("button", name="Candle (restored 1)", exact=True)
    await expect(recovered).to_be_visible()
    await recovered.click()
    await expect(item_action(library, "delete")).to_be_enabled()
    await recovered.press("Delete")
    await expect(recovered).to_have_count(0)
    await library.locator('[data-view="deleted"]').click()
    await recovered.click()
    await expect(item_action(library, "purge")).to_be_enabled()
    await item_action(library, "purge").click()
    purge = workspace.locator("dialog[data-permanent-delete][open]")
    await expect(purge).to_have_accessible_name("Delete permanently?")
    await expect(purge.locator("footer [data-close]")).to_be_focused()
    await purge.locator("footer [data-submit]").click()
    await expect(purge).not_to_be_visible()
    await expect(recovered).to_have_count(0)
    await library.locator("[data-close]").click()
    await page.reload()
    await expect(workspace.locator("[data-library]")).to_be_enabled()
    library = await library_dialog(workspace)
    await expect(library.get_by_role("button", name="CANDLE", exact=True)).to_be_visible()
    await library.locator('[data-view="deleted"]').click()
    await expect(recovered).to_have_count(0)


@pytest.mark.parametrize("width", [1280, 800])
async def test_permanent_dialog_bounds_cancel_and_missing_board_recovery(
    installation, browser_page, hass, width
):
    workspace = await open_workspace(installation, browser_page, width)
    page, _ = browser_page
    _, _, _, entry_id = installation
    save = await save_dialog(workspace)
    await save.locator("[data-library-name]").fill("Not saved")
    await save.press("Escape")
    await expect(save).not_to_be_visible()
    library = await library_dialog(workspace)
    await expect(library.locator("[data-empty]")).to_have_text(
        "no Flagship boards in this category"
    )
    box = await library.bounding_box()
    viewport = page.viewport_size
    assert box["x"] >= 0 and box["y"] >= 0
    assert box["x"] + box["width"] <= viewport["width"] + 1
    assert box["y"] + box["height"] <= viewport["height"] + 1
    await expect(
        library.get_by_role("button", name="use in playground", exact=True)
    ).to_be_disabled()
    await library.press("Escape")
    await expect(workspace.locator("[data-library]")).to_be_focused()
    assert await hass.config_entries.async_unload(entry_id)
    await page.reload()
    board = workspace.get_by_role("combobox", name="Board", exact=True)
    await expect(board).to_contain_text("Playground Assistant Note")
    unavailable = workspace.locator("dialog.workspace-error")
    await expect(unavailable).not_to_be_visible()

    note = hass.data[STORAGE_KEY]
    await note.set_preferences((await note.snapshot())["revision"], visible=False)
    await page.reload()
    await expect(unavailable).to_be_visible()
    # With no visible fallback, the unloaded configured entry remains eligible for setup retry.
    await expect(unavailable).to_contain_text("VestaHome Assistant is waiting to start")
    await expect(unavailable.get_by_role("button", name="Check again")).to_be_enabled()


async def test_permanent_unknown_save_retains_receipt_and_reconciles_without_resave(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    save = await save_dialog(workspace)
    await save.locator("[data-library-name]").fill("Unknown reply")
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._repository.repository
    )
    original, calls = type(repository).execute, []

    def lose_reply(*args, **kwargs):
        calls.append(1)
        original(*args, **kwargs)
        raise RuntimeError("synthetic private lost reply")

    with patch.object(type(repository), "execute", new=lose_reply):
        await save.locator("[data-submit]").click()
        await expect(save.locator("[data-error]")).to_contain_text(
            "Library operation not confirmed"
        )
    await expect(save.locator("[data-submit]")).to_be_disabled()
    await expect(save.locator("[data-reconcile]")).to_be_visible()
    await expect(save.locator("[data-close]")).not_to_be_visible()
    await save.press("Escape")
    await expect(save).not_to_be_visible()
    save = await save_dialog(workspace)
    await expect(save.locator("[data-submit]")).to_be_disabled()
    await save.locator("[data-retry-library]").click()
    await expect(save.locator("[data-status]")).to_contain_text("Library storage admitted")
    await save.locator("[data-reconcile]").click()
    await expect(save).not_to_be_visible()
    library = await library_dialog(workspace)
    await expect(library.locator("[data-items] [data-item]")).to_have_count(1)
    await expect(library.get_by_role("button", name="Unknown reply", exact=True)).to_be_visible()
    assert calls == [1]


async def test_graphics_preserves_only_five_delete_undos(installation, browser_page, hass):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for index in range(6):
        await seed(hass, f"Item {index:02}")
    library = await library_dialog(workspace)
    for index in range(6):
        # The bounded Boards carousel replaces the old unbounded Saved list.
        await library.locator("[data-items] [data-item]").first.press("End")
        row = library.get_by_role("button", name=f"Item {index:02}", exact=True)
        await row.click()
        await expect(item_action(library, "delete")).to_be_enabled()
        await row.press("Delete")
        await expect(row).to_have_count(0)
        await expect(library.locator('[data-view="boards"]')).to_be_enabled()
    for index in range(5):
        await library.locator('[data-view="boards"]').focus()
        await page.keyboard.press("Control+z")
        restored = library.get_by_role("button", name=f"Item {5 - index:02}", exact=True)
        await expect(restored).to_be_visible()
        await expect(restored).to_be_focused()
        await expect(library.locator("[data-status]")).to_be_empty()
        await expect(library.locator('[data-view="boards"]')).to_be_enabled()
    await page.keyboard.press("Control+z")
    await library.locator('[data-view="deleted"]').click()
    await expect(library.locator("[data-items] [data-item]")).to_have_count(1)
    await expect(library.get_by_role("button", name="Item 00", exact=True)).to_be_visible()


async def test_stale_selection_clears_old_preview_and_destructive_target(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    await seed(hass, "First")
    second = await seed(hass, "Second")
    library = await library_dialog(workspace)
    await library.get_by_role("button", name="First", exact=True).click()
    await expect(item_action(library, "delete")).to_be_enabled()
    identity, revision = second.references[0]
    await change(hass, "rename", identity, revision, "Changed elsewhere")
    await library.get_by_role("button", name="Second", exact=True).click()
    await expect(library.locator("[data-error]")).to_have_text(
        "This board changed. Refresh and select it again."
    )
    await expect(library.locator("[data-delete]")).to_be_disabled()
    await expect(library.locator("[data-load]")).to_be_disabled()
    await expect(library.locator("[data-detail] .cell")).to_have_count(132)
    assert await library.locator("[data-detail] .cell").all_text_contents() == [" "] * 132
    await reopen_library(workspace, library)
    await expect(
        library.get_by_role("button", name="Changed elsewhere", exact=True)
    ).to_be_visible()
