"""Fresh installed catalog UX, separate from the explicit legacy Library suite."""

from unittest.mock import patch

from playwright.async_api import expect

from custom_components.vestahome.library_host import DATA_KEY
from tests_ha_browser.test_library import (
    change,
    confirm_shared_change,
    create_category,
    item_action,
    library_dialog,
    save_dialog,
    seed,
    select_category,
    shared_review,
)
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


async def color_field(library):
    await select_category(library, "Color")
    await library.locator('[data-view="graphics"]').click()
    await library.get_by_role("button", name="Color Field", exact=True).click()
    await expect(library.locator("[data-pattern-density]")).to_be_enabled()


async def assert_carousel_centerline(library):
    cards = await library.locator("[data-items] [data-item]").all()
    assert cards
    bounds = await cards[0].bounding_box()
    assert bounds is not None
    center = bounds["y"] + bounds["height"] / 2
    for control in [
        *cards,
        library.locator("[data-carousel-prev]"),
        library.locator("[data-carousel-next]"),
    ]:
        bounds = await control.bounding_box()
        assert bounds is not None
        assert abs(bounds["y"] + bounds["height"] / 2 - center) < 1


async def test_single_graphic_card_and_both_carousel_arrows_share_the_centerline(
    installation, browser_page
):
    workspace = await open_workspace(installation, browser_page)
    library = await library_dialog(workspace, "graphics")
    await color_field(library)
    await expect(library.locator("[data-items] [data-item]")).to_have_count(1)
    await assert_carousel_centerline(library)


async def test_library_stable_tabs_empty_graphics_divider_and_modal_category_creation(
    installation, browser_page
):
    workspace = await open_workspace(installation, browser_page)
    library = await library_dialog(workspace, "graphics")
    initial = await library.bounding_box()
    assert initial is not None
    await expect(library.locator(".outcome")).to_be_hidden()
    await expect(library.locator("[data-rename]")).to_be_hidden()
    await expect(library.locator("[data-move]")).to_be_hidden()
    thumbnails = await library.locator("[data-thumbnail]").all()
    widths = []
    for thumbnail in thumbnails:
        bounds = await thumbnail.bounding_box()
        assert bounds is not None and bounds["width"] > 50
        widths.append(bounds["width"])
    assert len(widths) == 4 and max(widths) - min(widths) < 1
    await assert_carousel_centerline(library)
    # Boards uses carousel/keyboard navigation; the extra metadata strip is hidden.
    await expect(library.locator("[data-library-paging]")).to_be_hidden()
    await expect(library.locator("[data-detail] .cell")).to_have_count(132)
    # Initial Library admission now selects and verifies the first graphic.
    await expect(library.locator("[data-items] [data-item]").first).to_have_attribute(
        "aria-pressed", "true"
    )
    await expect(library.locator("[data-load]")).to_be_enabled()
    separator = library.get_by_role("separator", name="Resize category sidebar", exact=True)
    await separator.press("End")
    await expect(separator).to_have_attribute("aria-valuenow", "360")
    await separator.press("Home")
    await expect(separator).to_have_attribute("aria-valuenow", "130")
    await separator.press("ArrowRight")
    await expect(separator).to_have_attribute("aria-valuenow", "140")
    for view in ("saved", "deleted", "graphics"):
        await library.locator(f'[data-view="{view}"]').click()
        await expect(library.locator("[data-refresh-library]")).to_be_enabled()
        bounds = await library.bounding_box()
        assert bounds is not None and abs(bounds["height"] - initial["height"]) < 1
        assert abs(bounds["width"] - initial["width"]) < 1
        if view != "graphics":
            await expect(library.locator("[data-library-sidebar]")).not_to_be_visible()
            await expect(separator).not_to_be_visible()
            # A one-page list hides its paging buttons but retains the layout strip.
            assert (
                await library.locator("[data-library-paging]").evaluate(
                    "element=>element.getBoundingClientRect().height"
                )
                >= 44
            )
    await library.locator("[data-add-category]").click()
    category = workspace.locator("[data-add-library-category]")
    await expect(category.locator("[data-category-name]")).to_be_focused()
    bounds = await category.bounding_box()
    assert bounds is not None and bounds["width"] <= 421 and bounds["height"] < initial["height"]
    await category.locator("[data-category-name]").fill(" Review category ")
    await category.locator("[data-category-name]").press("Enter")
    await expect(category).not_to_be_visible()
    await expect(library.locator("[data-category] option:checked")).to_have_text("Review category")
    await expect(library.locator("[data-detail] .cell")).to_have_count(132)
    await expect(library.locator("[data-load]")).to_be_disabled()
    await library.locator("[data-add-category]").click()
    await category.locator("[data-category-name]").fill(" REVIEW CATEGORY ")
    await category.locator("[data-submit]").click()
    await expect(category.locator("[data-error]")).to_contain_text("already exists")
    await expect(category.locator("[data-category-name]")).to_be_focused()
    await category.locator("[data-close]").click()
    await expect(library.locator("[data-add-category]")).to_be_focused()
    await library.locator("[data-add-category]").click()
    await expect(category.locator("[data-category-name]")).to_have_value("")
    await category.locator("[data-close]").click()


async def test_saved_extended_selection_review_cancel_archive_recover_and_reload(
    installation, browser_page, hass
):
    """Authored native coverage; requires the deferred isolated Linux runner."""
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for name in ("Personal first", "Personal second", "Unselected"):
        await seed(hass, name)
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    library = await library_dialog(workspace)
    first = library.get_by_role("button", name="Personal first", exact=True)
    second = library.get_by_role("button", name="Personal second", exact=True)
    await first.click()
    await expect(item_action(library, "delete")).to_be_enabled()
    await second.click(modifiers=["Control"])
    await expect(library.locator("[data-delete-selected]")).to_be_enabled()
    await expect(library.locator("[data-load]")).to_be_hidden()
    await library.locator("[data-delete-selected]").click()
    review = workspace.get_by_role("dialog", name="Delete saved boards?", exact=True)
    await expect(review.locator("[data-close]")).to_be_focused()
    await expect(review.locator("[data-recovery-items] li")).to_have_count(2)
    await expect(review.locator("[data-recovery-items]")).to_contain_text("Personal first")
    await expect(review.locator("[data-recovery-items]")).to_contain_text("Personal second")
    await review.locator("[data-close]").click()
    await expect(first).to_be_visible()
    await expect(second).to_be_visible()
    await library.locator("[data-delete-selected]").click()
    await review.locator("[data-submit]").click()
    await expect(library.locator("[data-status]")).to_contain_text(
        "Moved 2 saved boards to Deleted"
    )
    await expect(library.locator("[data-items] [data-item]")).to_have_count(1)
    await expect(library.get_by_role("button", name="Unselected", exact=True)).to_be_visible()
    await seed(hass, "Personal first")
    await library.locator('[data-view="deleted"]').click()
    await library.get_by_role("button", name="Personal first", exact=True).click()
    await expect(item_action(library, "restore")).to_be_enabled()
    await item_action(library, "restore").click()
    await expect(library.get_by_role("button", name="Personal first", exact=True)).to_have_count(0)
    await expect(library.locator("[data-status]")).to_have_text("")
    assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
    await page.reload()
    workspace = page.locator("vestahome-workspace")
    library = await library_dialog(workspace)
    await expect(library.locator("[data-items] [data-item]")).to_have_count(3)
    await expect(
        library.get_by_role("button", name="Personal first (restored 1)", exact=True)
    ).to_be_visible()
    await library.locator('[data-view="graphics"]').click()
    await select_category(library, "Birthday")
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()


async def test_saved_range_selection_clears_on_page_change(installation, browser_page, hass):
    workspace = await open_workspace(installation, browser_page)
    for index in range(34):
        await seed(hass, f"Batch {index:02}")
    library = await library_dialog(workspace)
    rows = library.locator("[data-items] [data-item]")
    await rows.nth(0).click()
    await expect(item_action(library, "delete")).to_be_enabled()
    await rows.nth(2).click(modifiers=["Shift"])
    await expect(library.locator('[data-items] [aria-pressed="true"]')).to_have_count(3)
    await library.locator("[data-next]").click()
    await expect(rows).to_have_count(2)
    await expect(library.locator("[data-delete-selected]")).to_be_hidden()
    await expect(library.locator("[data-recovery-selection]")).to_be_hidden()
    await expect(library.locator('[data-items] [aria-pressed="true"]')).to_have_count(0)
    await library.locator("[data-first]").click()
    await expect(library.locator('[data-items] [aria-pressed="true"]')).to_have_count(0)


async def preview_colors(library):
    # Selection reads finish asynchronously; do not compare the previous board.
    await expect(item_action(library, "load")).to_be_enabled()
    return await library.locator("[data-detail] .cell").evaluate_all(
        "cells=>cells.map(cell=>cell.dataset.color||'Blank')"
    )


async def test_saved_typeahead_and_viewport_keys_do_not_change_metadata_page(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for name in ("Alpine", "Apple", "Beta"):
        await seed(hass, name)
    library = await library_dialog(workspace)
    rows = library.locator("[data-items] [data-item]")
    await rows.first.focus()
    await page.keyboard.press("a")
    apple = library.get_by_role("button", name="Apple", exact=True)
    await expect(apple).to_be_focused()
    await expect(apple).to_be_enabled()
    await page.keyboard.press("p")
    await expect(apple).to_have_attribute("aria-pressed", "true")
    await page.keyboard.press("Shift+B")
    beta = library.get_by_role("button", name="Beta", exact=True)
    await expect(beta).to_be_focused()
    await expect(beta).to_be_enabled()
    await page.keyboard.press("PageDown")
    # An expanded inline preview changes the rendered viewport step. Require
    # forward movement on this metadata page, then use End for its exact endpoint.
    await expect(beta).not_to_be_focused()
    focused = library.locator("[data-items] [data-item]:focus")
    await expect(focused).to_have_count(1)
    await expect(focused).to_be_enabled()
    await expect(focused).to_have_attribute("aria-pressed", "true")
    await page.keyboard.press("End")
    await expect(rows.last).to_be_focused()
    await expect(rows.last).to_be_enabled()
    await page.keyboard.press("Shift+Home")
    await expect(rows.first).to_be_focused()
    await expect(rows.first).to_be_enabled()
    await expect(rows).to_have_count(3)
    await expect(library.locator('[data-items] [aria-pressed="true"]')).to_have_count(3)


async def test_saved_hover_tooltip_is_temporary_and_never_selects_or_loads(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    await seed(hass, "Hover only")
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    library = await library_dialog(workspace)
    row = library.get_by_role("button", name="Hover only", exact=True)
    await row.hover()
    tooltip = library.locator("[data-library-hover]")
    await expect(tooltip).to_be_visible()
    await expect(tooltip.locator(".cell")).to_have_count(132)
    await expect(row).to_have_attribute("aria-pressed", "false")
    assert await workspace.evaluate("element=>element.libraryPanel.selected") is None
    assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
    await page.keyboard.press("Escape")
    await expect(tooltip).to_be_hidden()
    await expect(library).to_be_visible()
    await row.click()
    await expect(row).to_have_attribute("aria-pressed", "true")
    await expect(tooltip).to_be_hidden()


async def test_carousel_keyboard_and_horizontal_wheel_cross_only_bounded_thumbnail_windows(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for index in range(7):
        await seed(hass, f"Carousel {index}")
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    library = await library_dialog(workspace, view="graphics")
    await select_category(library, "Saved")
    rows = library.locator("[data-items] [data-item]")
    await expect(rows).to_have_count(4)
    await rows.first.focus()
    await page.keyboard.press("End")
    await expect(rows).to_have_count(3)
    await expect(rows.last).to_be_focused()
    await expect(rows.last).to_have_attribute("aria-pressed", "true")
    await page.keyboard.press("Home")
    await expect(rows).to_have_count(4)
    await expect(rows.first).to_be_focused()
    await library.locator("[data-items]").hover()
    await page.mouse.wheel(400, 0)
    await expect(rows).to_have_count(3)
    await expect(rows.first).to_be_enabled()
    await expect(library.locator("[data-carousel-position]")).to_contain_text("5–7 of 7")
    await expect(library.locator("[data-carousel-next]")).to_be_disabled()
    assert await workspace.evaluate("element=>element.draft.snapshot()") == draft


async def test_deleted_rows_show_type_and_target_named_recovery_or_confirmed_purge(
    installation, browser_page, hass
):
    """Authored native mixed-row/cancel/reload evidence for the deferred runner."""
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for name in ("Recover target", "Purge target"):
        result = await seed(hass, name)
        identity, revision = result.references[0]
        await change(hass, "delete", identity, revision)
    await seed(hass, "Recover target")
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace, view="graphics")
        await select_category(library, "Birthday")
        await library.get_by_role("button", name="Candle", exact=True).click()
        await item_action(library, "delete").click()
        await confirm_shared_change(workspace)
        await expect(library.get_by_role("button", name="Candle", exact=True)).to_have_count(0)
        await select_category(library, "All categories")
        await library.locator('[data-view="deleted"]').click()
        original = library.locator('[data-deleted-row]:has([data-item][aria-label="Candle"])')
        target = library.locator('[data-deleted-row]:has([data-item][aria-label="Recover target"])')
        purge_target = library.locator(
            '[data-deleted-row]:has([data-item][aria-label="Purge target"])'
        )
        await expect(original.locator("[data-deleted-type]")).to_contain_text("deleted: ")
        await expect(target.locator("[data-deleted-type]")).to_contain_text("deleted: ")
        await expect(original.locator(".deleted-board-origin")).to_be_visible()
        await expect(target.locator(".deleted-board-origin")).to_have_count(0)
        assert await target.locator("[data-deleted-action]").evaluate_all(
            "nodes=>nodes.map(node=>node.dataset.deletedAction)"
        ) == ["purge", "restore"]
        assert await target.locator("button button").count() == 0
        await original.locator("[data-item]").click()
        await expect(original.locator('[data-deleted-action="restore"]')).to_be_enabled()
        await target.locator('[data-deleted-action="restore"]').click()
        await expect(target).to_have_count(0)
        await expect(library.locator("[data-status]")).to_have_text("")
        await expect(original).to_be_visible()
        await purge_target.locator('[data-deleted-action="purge"]').click()
        review = workspace.get_by_role("dialog", name="Delete permanently?", exact=True)
        await expect(review.locator("[data-close]")).to_be_focused()
        await expect(review.locator("[data-recovery-items]")).to_have_text("Purge target")
        await expect(review.locator("p").first).to_contain_text("cannot be recovered")
        await review.locator("[data-close]").click()
        await expect(purge_target).to_be_visible()
        await purge_target.locator('[data-deleted-action="purge"]').click()
        await review.locator("[data-submit]").click()
        await expect(purge_target).to_have_count(0)
        await expect(original).to_be_visible()
        await original.locator('[data-deleted-action="restore"]').click()
        original_review = workspace.get_by_role(
            "dialog", name="Restore bundled original?", exact=True
        )
        # An original without an active saved replacement restores directly.
        await expect(original).to_have_count(0)
        await expect(original_review).not_to_be_visible()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        await page.reload()
        library = await library_dialog(workspace, view="deleted")
        await expect(library.locator("[data-deleted-row]")).to_have_count(0)
        await library.locator('[data-view="saved"]').click()
        await expect(
            library.get_by_role("button", name="Recover target (restored 1)", exact=True)
        ).to_be_visible()
        await expect(
            library.get_by_role("button", name="Recover target", exact=True)
        ).to_be_visible()
        publish.assert_not_called()


async def exercise_list_keyboard(library, page, count):
    """Native key-default/focus checks authored for the deferred isolated runner."""
    rows = library.locator("[data-items] [data-item]")
    await expect(rows).to_have_count(count)
    await rows.first.focus()
    await page.keyboard.press("ArrowDown")
    await expect(rows.nth(1)).to_be_focused()
    await expect(rows.nth(1)).to_have_attribute("aria-pressed", "true")
    await page.keyboard.press("Shift+End")
    await expect(rows.last).to_be_focused()
    selected = library.locator('[data-items] [data-item][aria-pressed="true"]')
    await expect(selected).to_have_count(count - 1)
    await page.keyboard.press("Control+Home")
    await expect(rows.first).to_be_focused()
    await expect(selected).to_have_count(count - 1)
    await page.keyboard.press("Control+Space")
    await expect(rows.first).to_be_focused()
    await expect(selected).to_have_count(count)
    await page.keyboard.press(" ")
    await expect(selected).to_have_count(1)
    await expect(rows.first).to_be_focused()
    await page.keyboard.press("Delete")
    await expect(rows).to_have_count(count)
    await page.keyboard.press("Control+z")
    await expect(rows).to_have_count(count)


async def test_saved_keyboard_navigation_range_caret_and_space_stay_on_current_page(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for index in range(34):
        await seed(hass, f"Keyboard {index:02}")
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    library = await library_dialog(workspace)
    await exercise_list_keyboard(library, page, 32)
    await library.locator("[data-next]").click()
    await expect(library.locator("[data-items] [data-item]")).to_have_count(2)
    await expect(library.locator('[data-items] [aria-pressed="true"]')).to_have_count(0)
    await library.locator("[data-items] [data-item]").last.focus()
    await page.keyboard.press("ArrowDown")
    await expect(library.locator("[data-items] [data-item]").last).to_be_focused()
    await expect(library.locator("[data-items] [data-item]")).to_have_count(2)
    assert await workspace.evaluate("element=>element.draft.snapshot()") == draft


async def test_deleted_keyboard_navigation_changes_selection_not_storage_or_editor(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for index in range(3):
        result = await seed(hass, f"Deleted keyboard {index}")
        identity, revision = result.references[0]
        await change(hass, "delete", identity, revision)
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    library = await library_dialog(workspace, view="deleted")
    await exercise_list_keyboard(library, page, 3)
    assert await workspace.evaluate("element=>element.draft.snapshot()") == draft


async def test_saved_row_actions_target_unselected_row_and_preserve_draft_until_explicit_load(
    installation, browser_page, hass
):
    """Authored native action/layout coverage, not executed by the Windows gate."""
    workspace = await open_workspace(installation, browser_page)
    for name in ("Keep selected", "Edit or delete target", "Load target"):
        await seed(hass, name)
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        selected = library.get_by_role("button", name="Keep selected", exact=True)
        await selected.click()
        await expect(selected).to_have_attribute("aria-pressed", "true")
        target = library.locator(
            '[data-saved-row]:has([data-item][aria-label="Edit or delete target"])'
        )
        await expect(target.locator("[data-saved-category]")).to_have_text("Saved")
        captured = target.locator("[data-saved-captured]")
        assert await captured.get_attribute("datetime")
        assert await captured.inner_text()
        assert "library-saved-time-" in await target.locator("[data-item]").get_attribute(
            "aria-describedby"
        )
        actions = target.locator("[data-saved-action]")
        assert await actions.evaluate_all("nodes=>nodes.map(node=>node.dataset.savedAction)") == [
            "edit",
            "delete",
            "load",
        ]
        assert await target.locator("button button").count() == 0
        await expect(library.locator("footer [data-load]")).to_be_hidden()
        await expect(library.locator("footer [data-delete]")).to_be_hidden()
        row_bounds = await target.bounding_box()
        button_bounds = await actions.last.bounding_box()
        assert row_bounds and button_bounds
        assert button_bounds["x"] + button_bounds["width"] <= row_bounds["x"] + row_bounds["width"]
        await target.locator('[data-saved-action="edit"]').click()
        editor = target.locator("[data-saved-editor]")
        await expect(editor.locator("[data-library-name]")).to_have_value("Edit or delete target")
        await expect(editor.locator("[data-library-name]")).to_be_focused()
        await expect(target.locator("[data-saved-actions]")).to_be_hidden()
        await editor.locator("[data-inline-cancel]").click()
        await expect(target.locator("[data-item]")).to_be_focused()
        await expect(target.locator("[data-saved-actions]")).to_be_visible()
        await target.locator('[data-saved-action="delete"]').click()
        await expect(target).to_have_count(0)
        await expect(selected).to_be_visible()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await selected.click()
        await expect(selected).to_have_attribute("aria-pressed", "true")
        load_row = library.locator('[data-saved-row]:has([data-item][aria-label="Load target"])')
        await load_row.locator('[data-saved-action="load"]').click()
        await expect(library).not_to_be_visible()
        await expect(workspace.locator("[data-input]")).to_be_focused()
        publish.assert_not_called()


async def test_fresh_saved_counts_exclude_originals_and_category_removal_reviews_full_scope(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    library = await library_dialog(workspace)
    rail = library.locator("[data-category-rail]")
    await expect(library.locator("[data-items] [data-item]")).to_have_count(0)
    await expect(
        rail.get_by_role("button", name="All categories (0)", exact=True, include_hidden=True)
    ).to_have_count(1)
    await library.locator('[data-view="graphics"]').click()
    birthday = rail.get_by_role("button", name="Birthday (3)", exact=True)
    generation = await workspace.evaluate("element=>element.libraryPanel.pageScope.generation")
    await birthday.click(button="right")
    menu = workspace.locator("[data-library-context]")
    await menu.get_by_role("menuitem", name="Delete", exact=True).click()
    review = workspace.get_by_role("dialog", name="Remove category", exact=True)
    await expect(review.locator("[data-category-summary]")).to_contain_text(
        "includes bundled graphics and saved boards"
    )
    await expect(review.locator("[data-close]")).to_be_focused()
    await review.locator("[data-close]").click()
    assert (
        await workspace.evaluate("element=>element.libraryPanel.pageScope.generation") == generation
    )
    await library.locator('[data-view="graphics"]').click()
    await select_category(library, "Birthday")
    await expect(rail.get_by_role("button", name="Birthday (3)", exact=True)).to_be_visible()
    await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()


async def test_saved_user_pages_counts_tab_switching_and_reload_do_not_include_originals(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    for index in range(35):
        await seed(hass, f"Saved {index:02}")
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        rail = library.locator("[data-category-rail]")
        await expect(library.locator("[data-items] [data-item]")).to_have_count(32)
        await expect(
            rail.get_by_role("button", name="All categories (35)", exact=True, include_hidden=True)
        ).to_have_count(1)
        await expect(library.locator("[data-thumbnail]")).to_have_count(0)
        await library.locator("[data-next]").click()
        await expect(library.locator("[data-items] [data-item]")).to_have_count(3)
        await expect(library.locator("[data-next]")).to_be_disabled()
        await select_category(library, "Birthday")
        await expect(library.locator("[data-items] [data-item]")).to_have_count(0)
        await library.locator('[data-view="graphics"]').click()
        await expect(rail.get_by_role("button", name="Birthday (3)", exact=True)).to_be_visible()
        await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
        await library.locator('[data-view="saved"]').click()
        await expect(
            rail.get_by_role("button", name="Birthday (0)", exact=True, include_hidden=True)
        ).to_have_count(1)
        await expect(library.locator("[data-items] [data-item]")).to_have_count(0)
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await expect(library.locator("[data-items] [data-item]")).to_have_count(32)
        await expect(library.get_by_role("button", name="Candle", exact=True)).to_have_count(0)
        await library.locator("[data-next]").click()
        await expect(library.locator("[data-items] [data-item]")).to_have_count(3)
        publish.assert_not_called()


async def test_wpf_category_context_inline_edit_double_click_and_protected_saved(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    library = await library_dialog(workspace)
    await create_category(workspace, library, "Custom category")
    await library.locator('[data-view="graphics"]').click()
    rail = library.locator("[data-category-rail]")
    category = rail.get_by_role("button", name="Custom category (0)", exact=True)
    await expect(category).to_be_enabled()
    await workspace.evaluate("""element=>{
      element.testMenuTrace=[];const panel=element.libraryPanel;
      for(const type of ['scroll','contextmenu'])panel.library.addEventListener(type,event=>{
        if(element.testMenuTrace.length<16)element.testMenuTrace.push({type,target:event.target.className,working:panel.working,open:panel.contextMenu.open,choices:panel.contextChoices.children.length});
      },true);
      for(const type of ['close','focusin'])panel.contextMenu.addEventListener(type,()=>{
        if(element.testMenuTrace.length<16)element.testMenuTrace.push({type,open:panel.contextMenu.open,choices:panel.contextChoices.children.length});
      });
    }""")
    await category.click(button="right")
    menu = workspace.locator("[data-library-context]")
    try:
        await expect(menu.get_by_role("menuitem")).to_have_text(
            ["Edit", "Delete", "Category up", "Category down"]
        )
    finally:
        print(
            "Synthetic category menu trace:",
            await workspace.evaluate(
                "element=>({trace:element.testMenuTrace,error:element.libraryPanel.library.querySelector('[data-error]').textContent})"
            ),
        )
    await menu.get_by_role("menuitem", name="Edit", exact=True).click()
    editor = library.locator("[data-category-editor]")
    name = editor.get_by_role("textbox", name="Category name", exact=True)
    await expect(name).to_be_focused()
    await name.fill("   ")
    await expect(editor.get_by_role("button", name="save", exact=True)).to_be_disabled()
    await name.fill("Birthday")
    await name.press("Enter")
    await expect(library.locator("[data-error]")).to_have_text("That category already exists.")
    await expect(editor).to_be_visible()
    await name.press("Escape")
    await expect(editor).not_to_be_visible()
    await expect(category).to_be_focused()
    await category.dblclick()
    await expect(name).to_be_focused()
    await name.fill("Renamed category")
    await name.press("Enter")
    await expect(editor).not_to_be_visible()
    renamed = rail.get_by_role("button", name="Renamed category (0)", exact=True)
    await expect(renamed).to_be_focused()
    await renamed.click(button="right")
    await menu.get_by_role("menuitem", name="Delete", exact=True).click()
    await expect(renamed).not_to_be_visible()
    saved = rail.locator('[data-category-id="b34fa6e0-4d76-4fcb-9f82-51dad74a0001"]')
    await saved.click(button="right")
    await expect(menu).not_to_be_visible()


async def test_pattern_keyboard_modes_density_focus_and_cancel_have_no_backend_writes(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    current = await workspace.locator("[data-current]").inner_text()
    library = await library_dialog(workspace)
    await color_field(library)
    service = hass.data[DATA_KEY].service
    with patch.object(service, "async_request", wraps=service.async_request) as requests:
        blue = library.locator('[data-graphic-color="Blue"]')
        await blue.click()
        density = library.locator("[data-pattern-density]")
        handle = await density.element_handle()
        await density.focus()
        await density.press("Home")
        await expect(density).to_have_value("0")
        assert await preview_colors(library) == ["Blank"] * 132
        await density.press("End")
        await expect(density).to_have_value("100")
        assert await preview_colors(library) == ["Blue"] * 132
        await density.press("ArrowLeft")
        await expect(density).to_be_focused()
        await expect(density).to_have_value("99")
        assert await density.evaluate("(element,original)=>element===original", handle)
        await handle.dispose()
        solid = await preview_colors(library)
        random = library.locator('[data-pattern-mode="random"]')
        await random.check()
        await expect(random).to_be_checked()
        await expect(library.locator(".graphic-swatches")).to_be_hidden()
        mixed = await preview_colors(library)
        assert [value == "Blank" for value in mixed] == [value == "Blank" for value in solid]
        await library.locator('[data-pattern-mode="solid"]').check()
        await expect(blue).to_have_attribute("aria-pressed", "true")
        assert await preview_colors(library) == solid
        await random.check()
        assert await preview_colors(library) == mixed
        requests.assert_not_called()
    assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
    await expect(workspace.locator("[data-current]")).to_have_text(current)
    await library.locator("[data-close]").click()
    library = await library_dialog(workspace)
    await color_field(library)
    await expect(library.locator('[data-pattern-mode="random"]')).to_be_checked()
    await expect(library.locator("[data-pattern-density]")).to_have_value("99")
    assert await preview_colors(library) == mixed
    assert await workspace.evaluate("element=>element.draft.snapshot()") == draft


async def test_generated_pattern_load_save_reload_retains_exact_cells_and_original_default(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    before = await workspace.evaluate("element=>element.draft.snapshot()")
    current = await workspace.locator("[data-current]").inner_text()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        await color_field(library)
        await library.locator('[data-pattern-mode="random"]').check()
        await library.locator("[data-pattern-density]").press("ArrowLeft")
        captured = await preview_colors(library)
        assert len(captured) == 132
        await item_action(library, "load").click()
        await expect(library).not_to_be_visible()
        await expect(workspace.locator("[data-input]")).to_be_focused()
        assert (await workspace.evaluate("element=>element.draft.snapshot()"))["cells"] == captured
        await page.keyboard.press("Control+z")
        assert (await workspace.evaluate("element=>element.draft.snapshot()"))["cells"] == before[
            "cells"
        ]
        await page.keyboard.press("Control+y")
        assert (await workspace.evaluate("element=>element.draft.snapshot()"))["cells"] == captured
        save = await save_dialog(workspace)
        await save.locator("[data-library-name]").fill("Generated pattern")
        await save.locator("[data-submit]").click()
        await expect(save).not_to_be_visible()
        await expect(workspace.locator("[data-current]")).to_have_text(current)
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await library.get_by_role("button", name="Generated pattern", exact=True).click()
        assert await preview_colors(library) == captured
        await item_action(library, "edit").click()
        edit = library.locator("[data-saved-editor]")
        await edit.locator("[data-library-name]").fill("Renamed pattern")
        await edit.locator("[data-inline-save]").click()
        await expect(edit).to_have_count(0)
        await library.locator("[data-close]").click()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await expect(
            library.get_by_role("button", name="Generated pattern", exact=True)
        ).to_have_count(0)
        await library.get_by_role("button", name="Renamed pattern", exact=True).click()
        assert await preview_colors(library) == captured
        await color_field(library)
        await expect(library.locator('[data-pattern-mode="solid"]')).to_be_checked()
        await expect(library.locator("[data-pattern-density]")).to_have_value("100")
        assert await preview_colors(library) == ["Orange"] * 132
        publish.assert_not_called()


async def test_solid_pattern_color_preview_load_and_cancel_never_save_or_publish(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        await select_category(library, "Color")
        await library.locator('[data-view="graphics"]').click()
        await library.get_by_role("button", name="Color Field", exact=True).click()
        colors = library.locator(".graphic-colors")
        await expect(colors).to_be_visible()
        await expect(colors.locator("[data-graphic-color]")).to_have_count(8)
        blue = colors.get_by_role("button", name="Blue", exact=True)
        await blue.focus()
        # Enter keyboard modality; programmatic focus after clicking the carousel
        # intentionally does not match the keyboard-only :focus-visible rule.
        await blue.press("Tab")
        await browser_page[0].keyboard.press("Shift+Tab")
        await expect(blue).to_be_focused()
        await expect(blue.locator(".graphic-color-tooltip")).to_be_visible()
        await blue.click()
        await expect(blue).to_have_attribute("aria-pressed", "true")
        await expect(blue).to_be_focused()
        await expect(library.locator('[data-detail] .cell[data-color="Blue"]')).to_have_count(132)
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        library = await library_dialog(workspace)
        await select_category(library, "Color")
        await library.locator('[data-view="graphics"]').click()
        await library.get_by_role("button", name="Color Field", exact=True).click()
        await expect(library.locator('[data-graphic-color="Blue"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        await library.locator('[data-graphic-color="Blue"]').click()
        await item_action(library, "load").click()
        await expect(library).not_to_be_visible()
        await expect(workspace.locator("[data-input]")).to_be_focused()
        assert set((await workspace.evaluate("element=>element.draft.snapshot()"))["cells"]) == {
            "Blue"
        }
        publish.assert_not_called()


async def test_mixed_catalog_carousel_drag_order_move_and_new_category_survive_reload(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    created = await seed(hass, "Mixed saved")
    library = await library_dialog(workspace)
    birthday = await library.locator('[data-category] option:has-text("Birthday")').get_attribute(
        "value"
    )
    await change(hass, "move", *created.references[0], birthday)
    await library.locator("[data-refresh-library]").click()
    await select_category(library, "Birthday")
    await library.locator('[data-view="graphics"]').click()
    labels = library.locator("[data-items] .item-label")
    await expect(labels).to_have_count(4)
    initial = await labels.all_text_contents()
    assert initial[0] == "Mixed saved"
    candle = library.get_by_role("button", name="Candle", exact=True)
    saved = library.get_by_role("button", name="Mixed saved", exact=True)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await candle.click()
        original = await preview_colors(library)
        await expect(candle).to_have_attribute("draggable", "true")
        # Rounded corners are outside the button hit area in Firefox.
        await candle.drag_to(saved, target_position={"x": 12, "y": 12})
        ordered = ["Candle", *[name for name in initial if name != "Candle"]]
        await expect(labels).to_have_text(ordered)
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await select_category(library, "Birthday")
        await library.locator('[data-view="graphics"]').click()
        await expect(library.locator("[data-items] .item-label")).to_have_text(ordered)
        candle = library.get_by_role("button", name="Candle", exact=True)
        color_id = await library.locator('[data-category] option:has-text("Color")').get_attribute(
            "value"
        )
        destination = library.locator(f'[data-category-id="{color_id}"]')
        await expect(destination).to_have_accessible_name("Color (1)")
        await candle.drag_to(destination)
        await expect(destination).to_have_accessible_name("Color (2)")
        await destination.click()
        await candle.click()
        assert await preview_colors(library) == original
        await workspace.evaluate("""element=>{
          const panel=element.libraryPanel,dialog=panel.library;
          element.testDragTrace=[];
          for(const name of ['dragstart','dragover','drop','dragend'])dialog.addEventListener(name,event=>{
            const target=event.target.closest('[data-item],[data-add-category],[data-category-id]');
            const record={name,target:target?.hasAttribute('data-add-category')?'new':target?.hasAttribute('data-item')?'item':'other',working:panel.working,drag:!!panel.drag};
            if(name!=='dragover'||element.testDragTrace.at(-1)?.target!==record.target){
              if(element.testDragTrace.length<24)element.testDragTrace.push(record);
            }
          });
        }""")
        move_target = library.locator("[data-add-category]")
        await move_target.scroll_into_view_if_needed()
        await expect(move_target).to_be_in_viewport()
        await expect(candle).to_be_in_viewport()
        print(
            "Synthetic catalog drag bounds:",
            await candle.bounding_box(),
            await move_target.bounding_box(),
        )
        await candle.drag_to(move_target)
        print(
            "Synthetic catalog drag trace:",
            await workspace.evaluate("element=>element.testDragTrace"),
        )
        edit = workspace.get_by_role("dialog", name="Add Library category", exact=True)
        await expect(edit.locator("[data-library-name]")).to_be_focused()
        await edit.locator("[data-close]").click()
        await expect(destination).to_have_accessible_name("Color (2)")
        await candle.drag_to(library.locator("[data-add-category]"))
        await edit.locator("[data-library-name]").fill("Catalog moves")
        await edit.locator("[data-submit]").click()
        await expect(edit).not_to_be_visible()
        await expect(library.locator("[data-category] option:checked")).to_have_text(
            "Catalog moves"
        )
        await library.get_by_role("button", name="Candle", exact=True).click()
        assert await preview_colors(library) == original
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await select_category(library, "Catalog moves")
        await library.locator('[data-view="graphics"]').click()
        await library.get_by_role("button", name="Candle", exact=True).click()
        assert await preview_colors(library) == original
        publish.assert_not_called()


async def test_deleted_selected_saved_recovery_is_direct_and_preserves_colliding_names(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        for name in ("Recovery one", "Recovery two"):
            save = await save_dialog(workspace)
            await save.locator("[data-library-name]").fill(name)
            await save.locator("[data-submit]").click()
            await expect(save).not_to_be_visible()
        library = await library_dialog(workspace)
        for name in ("Recovery one", "Recovery two"):
            await library.get_by_role("button", name=name, exact=True).click()
            await item_action(library, "delete").click()
            await expect(library.get_by_role("button", name=name, exact=True)).to_have_count(0)
        # Saved-name collisions get a recovered name; only active bundled
        # replacements require the cancel-first original-restoration review.
        await seed(hass, "Recovery one")
        await library.locator('[data-view="deleted"]').click()
        first = library.get_by_role("button", name="Recovery one", exact=True)
        second = library.get_by_role("button", name="Recovery two", exact=True)
        await first.click()
        await second.click(modifiers=["Control"])
        await expect(first).to_have_attribute("aria-pressed", "true")
        await expect(second).to_have_attribute("aria-pressed", "true")
        await expect(library.locator("[data-restore]")).not_to_be_visible()
        await library.locator("[data-restore-selected]").click()
        review = workspace.get_by_role("dialog", name="Restore deleted items?", exact=True)
        await expect(first).to_have_count(0)
        await expect(second).to_have_count(0)
        await expect(review).not_to_be_visible()
        await expect(library.locator("[data-status]")).to_have_text("")
        await library.locator('[data-view="saved"]').click()
        await expect(library.get_by_role("button", name="Recovery one", exact=True)).to_be_visible()
        await expect(
            library.get_by_role("button", name="Recovery one (restored 1)", exact=True)
        ).to_be_visible()
        await expect(library.get_by_role("button", name="Recovery two", exact=True)).to_be_visible()
        publish.assert_not_called()


async def test_bulk_permanent_delete_cancel_confirm_and_reload_preserve_unselected_items(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    for name in ("Trash one", "Keep deleted"):
        created = await seed(hass, name)
        await change(hass, "delete", *created.references[0])
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        await select_category(library, "Birthday")
        await library.locator('[data-view="graphics"]').click()
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(item_action(library, "delete")).to_be_enabled()
        await item_action(library, "delete").click()
        await library.locator('[data-view="deleted"]').click()
        await select_category(library, "All categories")
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(library.locator('[data-view="saved"]')).to_be_enabled()
        await library.get_by_role("button", name="Trash one", exact=True).click(
            modifiers=["Control"]
        )
        await expect(library.locator("[data-purge-selected]")).to_be_visible()
        await expect(library.locator("[data-purge]")).to_be_hidden()
        generation = int(
            await workspace.evaluate("element=>element.libraryPanel.pageScope.generation")
        )
        await library.locator("[data-purge-selected]").click()
        review = workspace.get_by_role(
            "dialog", name="Permanently delete selected items?", exact=True
        )
        await expect(review.locator("[data-close]")).to_be_focused()
        await expect(review.locator("[data-recovery-items] li")).to_have_count(2)
        await expect(review.locator("[data-recovery-items]")).to_contain_text("Candle")
        await expect(review.locator("[data-recovery-items]")).to_contain_text("Trash one")
        await expect(review.locator("p").first).to_contain_text("cannot be recovered")
        await review.locator("[data-close]").click()
        await expect(library.get_by_role("button", name="Trash one", exact=True)).to_be_visible()
        assert (
            int(await workspace.evaluate("element=>element.libraryPanel.pageScope.generation"))
            == generation
        )
        await library.locator("[data-purge-selected]").click()
        await review.locator("[data-submit]").click()
        await expect(review).not_to_be_visible()
        await expect(library.locator("[data-status]")).to_contain_text("Permanently deleted 2")
        assert (
            int(await workspace.evaluate("element=>element.libraryPanel.pageScope.generation"))
            == generation + 1
        )
        await expect(library.get_by_role("button", name="Candle", exact=True)).to_have_count(0)
        await expect(library.get_by_role("button", name="Trash one", exact=True)).to_have_count(0)
        await expect(library.get_by_role("button", name="Keep deleted", exact=True)).to_be_visible()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await library.locator('[data-view="deleted"]').click()
        await expect(library.get_by_role("button", name="Trash one", exact=True)).to_have_count(0)
        await expect(library.get_by_role("button", name="Keep deleted", exact=True)).to_be_visible()
        publish.assert_not_called()


async def test_restore_all_bundled_without_replacements_restores_across_categories_directly(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        await library.locator('[data-view="graphics"]').click()
        for category, name in (("Birthday", "Candle"), ("Sports", "Scoreboard")):
            await select_category(library, category)
            await library.get_by_role("button", name=name, exact=True).click()
            await item_action(library, "delete").click()
            await confirm_shared_change(workspace)
            await expect(library.get_by_role("button", name=name, exact=True)).to_have_count(0)
        await library.locator('[data-view="deleted"]').click()
        await library.locator("[data-restore-bundled]").click()
        review = workspace.get_by_role("dialog", name="Restore deleted items?", exact=True)
        await expect(library.locator("[data-deleted-row]")).to_have_count(0)
        await expect(review).not_to_be_visible()
        await library.locator('[data-view="graphics"]').click()
        await select_category(library, "Birthday")
        await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
        await select_category(library, "Sports")
        await expect(library.get_by_role("button", name="Scoreboard", exact=True)).to_be_visible()
        publish.assert_not_called()


async def test_catalog_preview_confirmation_replacement_reload_and_original_restore(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    assert hass.data[DATA_KEY].service.catalog_supported
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        await expect(library.locator("[data-library-kind]")).to_contain_text("Bundled graphics")
        await select_category(library, "Birthday")
        await library.locator('[data-view="graphics"]').click()
        candle = library.get_by_role("button", name="Candle", exact=True)
        await candle.click()
        await expect(library.locator("[data-rename]")).not_to_be_visible()
        await expect(library.locator("[data-detail] .cell")).to_have_count(132)
        await library.locator("[data-close]").click()

        await workspace.locator("[data-input]").focus()
        await page.keyboard.insert_text("NEW")
        save = await save_dialog(workspace)
        await save.locator("[data-library-name]").fill("Candle")
        await save.locator("[data-submit]").click()
        overwrite = await shared_review(workspace)
        await expect(overwrite.locator("[data-before] .cell")).to_have_count(132)
        await expect(overwrite.locator("[data-after] .cell").first).to_have_text("N")
        await expect(overwrite.locator("[data-close]")).to_be_focused()
        await overwrite.locator("[data-close]").click()
        await expect(save).to_be_visible()
        await save.locator("[data-submit]").click()
        await confirm_shared_change(workspace)
        await expect(save).not_to_be_visible()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await select_category(library, "Birthday")
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(library.locator("[data-detail] .cell").first).to_have_text("N")

        await library.locator('[data-view="deleted"]').click()
        await library.get_by_role("button", name="Candle", exact=True).click()
        await item_action(library, "restore").click()
        restore = workspace.get_by_role("dialog", name="Restore bundled original?", exact=True)
        await expect(restore.locator("[data-close]")).to_be_focused()
        await restore.locator("[data-submit]").click()
        await expect(restore).not_to_be_visible()
        await library.locator('[data-view="saved"]').click()
        await expect(library.get_by_role("button", name="Candle", exact=True)).to_have_count(0)
        await library.locator('[data-view="graphics"]').click()
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(library.locator("[data-rename]")).not_to_be_visible()
        publish.assert_not_called()


async def test_wpf_carousel_context_delete_keyboard_cancel_and_session_undo(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    library = await library_dialog(workspace)
    await select_category(library, "Birthday")
    await library.locator('[data-view="graphics"]').click()
    candle = library.get_by_role("button", name="Candle", exact=True)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await candle.click(button="right")
        menu = workspace.locator("[data-library-context]")
        await expect(menu).to_be_visible()
        await expect(menu.get_by_role("menuitem")).to_have_text(
            ["Delete", "Move to new category…", "Item up", "Item down"]
        )
        await expect(candle).to_have_attribute("aria-pressed", "true")
        box = await menu.bounding_box()
        viewport = page.viewport_size
        assert box and viewport
        assert box["x"] >= 0 and box["y"] >= 0
        assert box["x"] + box["width"] <= viewport["width"]
        assert box["y"] + box["height"] <= viewport["height"]
        await menu.press("Escape")
        await expect(candle).to_be_focused()
        await candle.press("Shift+F10")
        await expect(menu.get_by_role("menuitem", name="Delete", exact=True)).to_be_focused()
        await menu.get_by_role("menuitem", name="Delete", exact=True).click()
        await confirm_shared_change(workspace)
        await expect(candle).not_to_be_visible()
        await expect(library.locator("[data-items] button:focus")).to_have_count(1)
        await page.keyboard.press("Control+z")
        await expect(candle).to_be_visible()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        publish.assert_not_called()
