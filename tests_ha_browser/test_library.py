"""Permanent Library UI against isolated HA/SQLite; no owner's HA/keys/board."""

from pathlib import Path
from unittest.mock import patch

import pytest
from playwright.async_api import expect

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.library_initialization import InstallationLibrary
from tests_ha_browser.library_seed import connected_change
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


@pytest.fixture(autouse=True)
async def existing_user_only_library(hass):
    """Exercise legacy UI compatibility explicitly, not a fresh catalog install."""
    await hass.async_add_executor_job(
        InstallationLibrary(Path(hass.config.path("vestahome", "library.sqlite3"))).validate_startup
    )


async def library_dialog(workspace, view="saved"):
    await workspace.locator("[data-library]").click()
    dialog = workspace.locator("[data-permanent-library]")
    await expect(dialog).to_be_visible()
    await expect(dialog.locator('[data-view="graphics"]')).to_be_enabled()
    await expect(dialog.locator('[data-view="graphics"]')).to_have_attribute("aria-pressed", "true")
    # Tests needing the Saved list select it explicitly; opening Library matches WPF Graphics.
    if view != "graphics":
        await dialog.locator(f'[data-view="{view}"]').click()
    await expect(dialog.locator(f'[data-view="{view}"]')).to_be_enabled()
    return dialog


async def save_dialog(workspace):
    await workspace.locator("[data-save-board]").click()
    dialog = workspace.locator("[data-permanent-save]")
    await expect(dialog.locator("[data-library-name]")).to_be_editable()
    await expect(dialog.locator("[data-library-name]")).to_be_focused()
    bounds = await dialog.bounding_box()
    assert bounds is not None and 300 <= bounds["width"] <= 321
    return dialog


def item_action(library, action):
    """Saved/Deleted use the selected row; Graphics retains footer actions."""
    return library.locator(
        f'[data-saved-row]:has([data-item][aria-pressed="true"]) '
        f'[data-saved-action="{action}"], '
        f'[data-deleted-row]:has([data-item][aria-pressed="true"]) '
        f'[data-deleted-action="{action}"], footer [data-{action}]:not([hidden])'
    )


async def shared_review(workspace):
    """Exercise the actual role-bound prepared-change review, never bypass its checkbox."""
    review = workspace.get_by_role("dialog", name="Review Shared Library change", exact=True)
    await expect(review).to_be_visible()
    await expect(review.locator("[data-close]")).to_be_focused()
    await expect(review.locator("[data-submit]")).to_be_disabled()
    await expect(review.locator("[data-confirm]")).not_to_be_checked()
    return review


async def confirm_shared_change(workspace):
    review = await shared_review(workspace)
    await review.locator("[data-confirm]").check()
    await review.locator("[data-submit]").click()
    await expect(review).not_to_be_visible()


async def seed(hass, name):
    return await change(hass, "create", name, SAVED_CATEGORY_ID, LogicalMessage.blank())


@pytest.mark.parametrize("view", ["saved", "deleted"])
async def test_selected_board_expands_inline_and_multi_selection_removes_it(
    installation, browser_page, hass, view
):
    workspace = await open_workspace(installation, browser_page)
    for name in ("Inline first", "Inline second"):
        result = await seed(hass, name)
        if view == "deleted":
            identity, revision = result.references[0]
            await change(hass, "delete", identity, revision)
    library = await library_dialog(workspace, view)
    rows = library.locator("[data-item]")
    preview = library.locator("[data-inline-board-preview]")
    await rows.first.click()
    await expect(preview).to_have_count(1)
    await expect(preview).to_be_visible()
    await expect(preview.locator(".cell")).to_have_count(132)
    bounds = await rows.first.bounding_box()
    expanded = await preview.bounding_box()
    assert bounds is not None and expanded is not None
    assert expanded["y"] >= bounds["y"] + bounds["height"]
    await rows.nth(1).click(modifiers=["Control"])
    await expect(preview).to_have_count(0)
    await rows.nth(1).click(modifiers=["Control"])
    await expect(preview).to_have_count(1)
    await expect(preview).to_be_visible()


async def change(hass, *args, **kwargs):
    owner = hass.data[DATA_KEY]
    if owner.connected_library is not None:
        return await connected_change(hass, *args, **kwargs)
    service = owner.service
    reserved = await service.async_prepare(*args, **kwargs)
    return await service.async_execute(reserved, *args, **kwargs)


async def select_category(library, name):
    """Categories are selected through the visible Graphics rail, never hidden form state."""
    await library.locator('[data-view="graphics"]').click()
    option = library.get_by_role("option", name=name, exact=True, include_hidden=True)
    identity = await option.get_attribute("value")
    assert identity is not None
    row = library.locator("[data-category-rail]").locator(f'[data-category-id="{identity}"]')
    await row.click()
    await expect(row).to_have_attribute("aria-pressed", "true")
    await expect(row).to_be_enabled()


async def category_action(workspace, library, action):
    """Organization lives on Graphics category context menus, not hidden tool buttons."""
    identity = await library.locator("[data-category]").input_value()
    await library.locator('[data-view="graphics"]').click()
    await library.locator(f'[data-category-id="{identity}"]').press("Shift+F10")
    await (
        workspace.locator("[data-library-context]")
        .get_by_role("menuitem", name=action, exact=True)
        .click()
    )


async def create_category(workspace, library, name):
    graphics = (
        await library.locator('[data-view="graphics"]').get_attribute("aria-pressed") == "true"
    )
    if not graphics:
        await library.locator('[data-view="graphics"]').click()
    await library.locator("[data-add-category]").click()
    dialog = workspace.locator("[data-add-library-category]")
    await expect(dialog.locator("[data-category-name]")).to_be_focused()
    await dialog.locator("[data-category-name]").fill(name)
    await dialog.locator("[data-submit]").click()
    await expect(dialog).not_to_be_visible()
    if not graphics:
        await library.locator('[data-view="saved"]').click()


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
    await expect(library.locator("[data-items] [data-item]")).to_have_text(
        ["First", "Third", "Second"]
    )
    await library.locator('[data-view="graphics"]').click()
    await expect(library.locator("[data-thumbnail]")).to_have_count(3)
    second = library.get_by_role("button", name="Second", exact=True)
    box = await second.bounding_box()
    assert box is not None
    await first.drag_to(second, target_position={"x": box["width"] - 12, "y": 12})
    await expect(library.locator("[data-items] .item-label")).to_have_text(
        ["Third", "Second", "First"]
    )
    destination = library.locator(f'[data-category-id="{category}"]')
    await first.drag_to(destination)
    await expect(destination).to_have_accessible_name("Birthday (1)")
    await destination.click()
    await expect(first).to_be_enabled()
    await first.drag_to(library.locator("[data-add-category]"))
    edit = workspace.get_by_role("dialog", name="Add Library category", exact=True)
    await expect(edit.locator("[data-library-name]")).to_be_focused()
    await edit.locator("[data-close]").click()
    await expect(destination).to_have_accessible_name("Birthday (1)")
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
    library = await library_dialog(workspace, "graphics")
    rail = library.locator("[data-category-rail]")
    birthday = rail.get_by_role("button", name="Birthday (0)", exact=True)
    events = rail.get_by_role("button", name="Events (0)", exact=True)
    await events.drag_to(birthday, target_position={"x": 12, "y": 12})
    await expect(library.locator("[data-category] option")).to_have_text(
        ["All categories", "Events", "Birthday", "Saved"]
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
    await expect(rail.get_by_role("button", name="Events (0)", exact=True)).to_have_attribute(
        "draggable", "false"
    )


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
    with patch.object(repository, "get", wraps=repository.get) as reads:
        rail = library.locator("[data-category-rail]")
        await expect(
            rail.get_by_role("button", name="All categories (2)", exact=True, include_hidden=True)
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
        assert reads.call_count == 0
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
      panel.client.page=async(operation,options)=>{const result=await original(operation,options);
        return operation==='page_categories'?{...result,generation:'9223372036854775807'}:result;};
      panel.categoryPage=null;
    }""")
    await library.locator("[data-refresh-library]").click()
    await expect(library.locator("[data-error]")).to_contain_text("Library changed")
    await expect(library.locator("[data-items] [data-item]")).to_have_count(0)
    await expect(library.locator("[data-load]")).to_be_disabled()
    await expect(library.locator("[data-category-rail] button").first).to_be_disabled()
    await expect(library.locator("[data-category-rail] .category-count").first).to_have_text("—")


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
    library = await library_dialog(workspace)
    with patch.object(repository, "get", wraps=repository.get) as reads:
        await expect(library.locator("[data-items] [data-item]")).to_have_count(32)
        assert reads.call_count == 0
        await library.locator('[data-view="graphics"]').click()
        await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
        await expect(library.locator("[data-thumbnail]")).to_have_count(4)
        await expect(library.locator("[data-thumbnail] .cell")).to_have_count(528)
        assert reads.call_count == 4
        rendered = library.get_by_role("button", name="Rendered", exact=True)
        await expect(rendered.locator(".cell").first).to_have_text("A")
        await expect(rendered.locator(".cell").nth(1)).to_have_attribute("data-color", "Yellow")
        await expect(rendered.locator("[data-thumbnail]")).to_have_attribute("aria-hidden", "true")
        await expect(library.locator("[data-carousel-prev]")).to_be_disabled()
        await library.locator("[data-carousel-next]").click()
        await expect(library.locator("[data-carousel-position]")).to_contain_text("5–8 of 32")
        await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
        assert reads.call_count == 8
        await expect(rendered).to_have_count(0)
        await library.locator("[data-carousel-prev]").click()
        await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
        assert reads.call_count == 12
        await rendered.click()
        await expect(item_action(library, "load")).to_be_enabled()
        assert reads.call_count == 13  # Never trust a thumbnail as the mutation/load target.
        await expect(library.locator("[data-detail] .cell").first).to_have_text("A")
        await expect(workspace.locator("[data-draft]")).to_have_text(before)
        await item_action(library, "load").click()
        await expect(library).not_to_be_visible()
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("A")
        await page.keyboard.press("Control+z")
        await expect(workspace.locator("[data-draft]")).to_have_text(before)
        library = await library_dialog(workspace)
        await library.locator('[data-view="graphics"]').click()
        await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
        await library.locator("[data-next]").click()
        await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
        await expect(library.locator("[data-thumbnail]")).to_have_count(2)
        await expect(library.locator("[data-carousel-next]")).to_be_disabled()
        await library.locator('[data-view="deleted"]').click()
        await expect(library.locator("[data-carousel]")).not_to_be_visible()
        await expect(library.locator("[data-thumbnail]")).to_have_count(0)


async def test_graphics_changed_generation_clears_batch_and_requires_refresh(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    for index in range(4):
        await seed(hass, f"Item {index}")
    library = await library_dialog(workspace)
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._repository.repository
    )
    original, changed = repository.get, []

    def change_during_read(identity):
        item = original(identity)
        if not changed:
            changed.append(identity)
            repository.rename(identity, item.revision, "Changed elsewhere")
        return item

    with patch.object(repository, "get", new=change_during_read):
        await library.locator('[data-view="graphics"]').click()
        await expect(library.locator("[data-error]")).to_contain_text("The Library changed")
    await expect(library.locator("[data-thumbnail]")).to_have_count(0)
    await expect(library.locator("[data-detail] .cell")).to_have_count(0)
    for row in await library.locator("[data-item]").all():
        await expect(row).to_be_disabled()
    for action in ("load", "delete", "rename", "move"):
        await expect(library.locator(f"[data-{action}]")).to_be_disabled()
    await library.locator("[data-refresh-library]").click()
    await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    await expect(
        library.get_by_role("button", name="Changed elsewhere", exact=True)
    ).to_be_enabled()
    await expect(library.locator("[data-thumbnail]")).to_have_count(4)


async def test_graphics_minimum_desktop_bounds_keyboard_delete_and_session_cleanup(
    installation, browser_page, hass
):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page, width=800)
    await page.set_viewport_size({"width": 800, "height": 800})
    for index in range(5):
        await seed(hass, f"Item {index}")
    library = await library_dialog(workspace)
    await library.locator('[data-view="graphics"]').click()
    await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    dimensions = await library.locator("[data-items]").evaluate(
        "element=>({client:element.clientWidth,scroll:element.scrollWidth})"
    )
    assert dimensions["scroll"] <= dimensions["client"] + 1
    row = library.get_by_role("button", name="Item 4", exact=True)
    await row.focus()
    await page.keyboard.press("Enter")
    await expect(item_action(library, "delete")).to_be_enabled()
    await row.press("Delete")
    await expect(row).to_have_count(0)
    await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    await library.locator('[data-view="graphics"]').focus()
    await page.keyboard.press("Control+z")
    await expect(library.locator("[data-status]")).to_have_text("Restored: Item 4")
    await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    await library.press("Escape")
    await expect(library).not_to_be_visible()
    await expect(library.locator("[data-thumbnail]")).to_have_count(0)
    library = await library_dialog(workspace)
    await expect(library.locator('[data-view="saved"]')).to_have_attribute("aria-pressed", "true")
    await expect(library.locator("[data-thumbnail]")).to_have_count(0)
    await expect(library.locator("[data-items] [data-item]")).to_have_count(5)


async def test_saved_inline_edit_cancel_duplicate_atomic_save_and_reload(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    destination = (await change(hass, "add_category", "Destination")).references[0][0]
    await seed(hass, "Before edit")
    await seed(hass, "Taken")
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        row = library.get_by_role("button", name="Before edit", exact=True)
        await row.dblclick()
        editor = library.locator("[data-saved-editor]")
        await expect(editor.locator("[data-library-name]")).to_be_focused()
        await editor.locator("[data-library-name]").fill("Discarded")
        await editor.locator("[data-category]").select_option(destination)
        await editor.press("Escape")
        await expect(editor).to_have_count(0)
        await expect(row).to_be_focused()
        await row.dblclick()
        await editor.locator("[data-library-name]").fill("Taken")
        await editor.locator("[data-category]").select_option(destination)
        await editor.locator("[data-inline-save]").click()
        await expect(library.locator("[data-error]")).to_contain_text("Choose a different name")
        await expect(editor.locator("[data-library-name]")).to_have_value("Taken")
        await expect(editor.locator("[data-category]")).to_have_value(destination)
        await editor.locator("[data-library-name]").fill("After edit")
        generation = int(
            await workspace.evaluate("element=>element.libraryPanel.pageScope.generation")
        )
        await editor.locator("[data-inline-save]").click()
        await expect(editor).to_have_count(0)
        after = library.get_by_role("button", name="After edit", exact=True)
        await expect(after).to_be_focused()
        assert (
            int(await workspace.evaluate("element=>element.libraryPanel.pageScope.generation"))
            == generation + 1
        )
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await expect(library.get_by_role("button", name="Before edit", exact=True)).to_have_count(0)
        await library.get_by_role("button", name="After edit", exact=True).click()
        await expect(item_action(library, "edit")).to_be_enabled()
        assert (
            await workspace.evaluate("element=>element.libraryPanel.selected.category_id")
            == destination
        )
        publish.assert_not_called()


async def test_library_defaults_to_graphics_and_save_enter_keeps_overwrite_cancel_safe(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    await seed(hass, "Existing keyboard board")
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._repository.repository
    )
    with patch.object(repository, "get", wraps=repository.get) as reads:
        library = await library_dialog(workspace, view="graphics")
        await expect(library.locator("[data-thumbnail]")).to_have_count(1)
        assert reads.call_count == 1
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
    await row.press("Delete")
    await expect(row).to_be_visible()  # Saved does not own the gallery shortcut.
    await library.locator('[data-view="graphics"]').click()
    await row.click()
    await expect(item_action(library, "delete")).to_be_enabled()
    for shortcut in ("Shift+Delete", "Control+Delete", "Alt+Delete"):
        await row.press(shortcut)
        await expect(row).to_be_visible()
        await expect(row).to_have_attribute("aria-pressed", "true")
    await library.locator('[data-view="graphics"]').focus()
    await page.keyboard.press("Delete")
    await expect(row).to_be_visible()
    await row.press("Delete")
    await expect(row).to_have_count(0)
    await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    await library.locator('[data-view="graphics"]').focus()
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
    assert abs(original_bounds["height"] - editing_bounds["height"]) < 1
    await name.fill("   ")
    await expect(rename.locator("[data-category-inline-save]")).to_be_disabled()
    await name.fill(" saved ")
    await rename.locator("[data-category-inline-save]").click()
    await expect(library.locator("[data-error]")).to_have_text("That category already exists.")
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
    await category_action(workspace, library, "Delete")
    await remove.locator("[data-submit]").click()
    await expect(remove).not_to_be_visible()
    await change(hass, "add_category", "Birthday")
    await library.locator('[data-view="deleted"]').click()
    await library.get_by_role("button", name="Candle", exact=True).click()
    await expect(item_action(library, "restore")).to_be_enabled()
    await item_action(library, "restore").click()
    await expect(library.locator("[data-status]")).to_have_text("Restored: Candle")
    await library.locator('[data-view="saved"]').click()
    await library.locator("[data-category-first]").click()
    await select_category(library, "Birthday (restored 1)")
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
    await select_category(library, "Birthday")
    await expect(library.locator("[data-items] [data-item]")).to_have_count(0)


async def test_complete_item_order_crosses_pages_and_category_order_survives_reload(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for name in ("First", "Second"):
        await change(hass, "add_category", name)
    for index in range(66):
        await seed(hass, f"Item {index:02}")
    library = await library_dialog(workspace)
    await select_category(library, "Second")
    await category_action(workspace, library, "Category up")
    await expect(library.locator("[data-status]")).to_contain_text("Order saved")
    assert await library.locator("[data-category] option").all_text_contents() == [
        "All categories",
        "Second",
        "First",
        "Saved",
    ]
    await select_category(library, "Saved")
    await library.locator('[data-view="saved"]').click()
    await library.get_by_role("button", name="Item 34", exact=True).click()
    await library.get_by_role("button", name="Item 34", exact=True).press("Shift+F10")
    await (
        workspace.locator("[data-library-context]")
        .get_by_role("menuitem", name="Item down", exact=True)
        .click()
    )
    await expect(library.locator("[data-status]")).to_contain_text("Order saved")
    await expect(library.locator("[data-items] [data-item]").last).to_have_text("Item 33")
    await library.locator("[data-next]").click()
    await expect(library.locator("[data-items] [data-item]").first).to_have_text("Item 34")
    await page.reload()
    await expect(workspace.locator("[data-library]")).to_be_enabled()
    library = await library_dialog(workspace)
    await select_category(library, "Saved")
    await library.locator("[data-next]").click()
    await expect(library.locator("[data-items] [data-item]").first).to_have_text("Item 34")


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
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._repository.repository
    )
    original, calls = repository.execute, []

    def lose_reply(*args, **kwargs):
        calls.append(1)
        original(*args, **kwargs)
        raise RuntimeError("synthetic lost reply")

    with patch.object(repository, "execute", new=lose_reply):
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
    assert calls == [1]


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
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(item_action(library, "edit")).to_be_enabled()
        await item_action(library, "edit").click()
        edit = library.locator("[data-saved-editor]")
        await expect(edit.locator("[data-category]")).to_be_enabled()
        await edit.locator("[data-category]").select_option(label="Birthday")
        await edit.locator("[data-inline-save]").click()
        await expect(edit).to_have_count(0)
        await library.locator("[data-close]").click()
        await workspace.locator("[data-clear]").click()
        await workspace.locator("[data-input]").focus()
        await page.keyboard.insert_text("NEW")
        save = await save_dialog(workspace)
        await save.locator("[data-library-name]").fill("candle")
        await save.locator("[data-submit]").click()
        overwrite = workspace.get_by_role("dialog", name="Overwrite existing board", exact=True)
        await expect(overwrite.locator("[data-existing-name]")).to_have_text("Candle · Birthday")
        await expect(overwrite.locator("[data-existing] .cell").first).to_have_text("O")
        await expect(overwrite.locator("[data-close]")).to_be_focused()
        await overwrite.press("Escape")
        await expect(overwrite).not_to_be_visible()
        await expect(save.locator("[data-library-name]")).to_have_value("candle")
        await save.locator("[data-submit]").click()
        await overwrite.locator("[data-submit]").click()
        await expect(save).not_to_be_visible()
        await expect(workspace.locator("[data-current]")).to_have_text(observed)
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(library.locator("[data-detail] .cell").first).to_have_text("N")
        await item_action(library, "load").click()
        await expect(library).not_to_be_visible()
        await expect(workspace.locator("[data-input]")).to_be_focused()
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("N")
        await page.keyboard.press("Control+z")
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("")
        library = await library_dialog(workspace)
        await library.locator('[data-view="deleted"]').click()
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(library.locator("[data-detail] .cell").first).to_have_text("O")
        publish.assert_not_called()


async def test_permanent_delete_key_name_reuse_restore_and_confirmed_purge(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    await seed(hass, "Candle")
    library = await library_dialog(workspace)
    await library.locator('[data-view="graphics"]').click()
    candle = library.get_by_role("button", name="Candle", exact=True)
    await candle.click()
    await expect(item_action(library, "delete")).to_be_enabled()
    await candle.press("Delete")
    await expect(candle).to_have_count(0)
    await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    await seed(hass, "CANDLE")
    await library.locator('[data-view="graphics"]').focus()
    await page.keyboard.press("Control+z")
    await expect(library.locator("[data-status]")).to_have_text("Restored: Candle (restored 1)")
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
    purge = workspace.get_by_role("dialog", name="Delete permanently?", exact=True)
    await expect(purge.locator("[data-close]")).to_be_focused()
    await purge.locator("[data-submit]").click()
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
async def test_permanent_dialog_bounds_cancel_and_no_board_requirement(
    installation, browser_page, hass, width
):
    workspace = await open_workspace(installation, browser_page, width)
    page, _ = browser_page
    _, _, _, entry_id = installation
    await hass.config_entries.async_unload(entry_id)
    await page.reload()
    await expect(workspace.locator("[data-library]")).to_be_enabled()
    save = await save_dialog(workspace)
    await save.locator("[data-library-name]").fill("Not saved")
    await save.press("Escape")
    await expect(save).not_to_be_visible()
    library = await library_dialog(workspace)
    await expect(library.locator("[data-empty]")).to_have_text("No saved boards in this view.")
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


async def test_permanent_unknown_save_retains_receipt_and_reconciles_without_resave(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    save = await save_dialog(workspace)
    await save.locator("[data-library-name]").fill("Unknown reply")
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._repository.repository
    )
    original, calls = repository.execute, []

    def lose_reply(*args, **kwargs):
        calls.append(1)
        original(*args, **kwargs)
        raise RuntimeError("synthetic private lost reply")

    with patch.object(repository, "execute", new=lose_reply):
        await save.locator("[data-submit]").click()
        await expect(save.locator("[data-error]")).to_contain_text(
            "Library operation not confirmed"
        )
    await expect(save.locator("[data-submit]")).to_be_disabled()
    await expect(save.locator("[data-reconcile]")).to_be_visible()
    await save.locator("[data-close]").click()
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


async def test_permanent_bounded_pages_and_five_delete_undos(installation, browser_page, hass):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for index in range(34):
        await seed(hass, f"Item {index:02}")
    library = await library_dialog(workspace)
    await expect(library.locator("[data-items] [data-item]")).to_have_count(32)
    await library.locator("[data-next]").click()
    await expect(library.locator("[data-items] [data-item]")).to_have_count(2)
    await expect(library.locator("[data-next]")).to_be_disabled()
    await library.locator("[data-first]").click()
    await expect(library.locator("[data-items] [data-item]")).to_have_count(32)
    for index in range(6):
        row = library.get_by_role("button", name=f"Item {index:02}", exact=True)
        # Oldest items may be on the second page until prior deletes shorten it.
        if not await row.count():
            await library.locator("[data-next]").click()
        await row.click()
        await expect(item_action(library, "delete")).to_be_enabled()
        # Saved uses its explicit Delete action; the keyboard shortcut is gallery-only.
        await item_action(library, "delete").click()
        await expect(row).to_have_count(0)
        await expect(library.locator('[data-view="saved"]')).to_be_enabled()
    await library.locator('[data-view="graphics"]').click()
    for index in range(5):
        await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
        await library.locator('[data-view="graphics"]').focus()
        await page.keyboard.press("Control+z")
        await expect(library.locator("[data-status]")).to_have_text(
            f"Restored: Item {5 - index:02}"
        )
        await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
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
    service = hass.data[DATA_KEY].service
    args = ("rename", second.references[0][0], 1, "Changed elsewhere")
    token = await service.async_prepare(*args)
    await service.async_execute(token, *args)
    await library.get_by_role("button", name="Second", exact=True).click()
    await expect(library.locator("[data-error]")).to_contain_text("This item changed")
    await expect(library.locator("[data-delete]")).to_be_disabled()
    await expect(library.locator("[data-load]")).to_be_disabled()
    await expect(library.locator("[data-detail] .cell")).to_have_count(0)
    await library.locator("[data-refresh-library]").click()
    await expect(
        library.get_by_role("button", name="Changed elsewhere", exact=True)
    ).to_be_visible()
