"""Fresh installed catalog UX, separate from the explicit legacy Library suite."""

from unittest.mock import patch

from playwright.async_api import expect

from custom_components.vestahome.library_host import DATA_KEY
from tests_ha_browser.test_library import library_dialog, save_dialog, select_category
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


async def test_solid_pattern_color_preview_load_and_cancel_never_save_or_publish(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        await select_category(library, "Color")
        await library.locator('[data-view="graphics"]').click()
        await library.get_by_role("button", name="Color field", exact=True).click()
        colors = library.locator(".graphic-colors")
        await expect(colors).to_be_visible()
        await expect(colors.locator("[data-graphic-color]")).to_have_count(8)
        blue = colors.get_by_role("button", name="Blue", exact=True)
        await blue.focus()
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
        await library.get_by_role("button", name="Color field", exact=True).click()
        await expect(library.locator('[data-graphic-color="Blue"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        await library.locator('[data-graphic-color="Blue"]').click()
        await library.locator("[data-load]").click()
        assert set((await workspace.evaluate("element=>element.draft.snapshot()"))["cells"]) == {
            "Blue"
        }
        publish.assert_not_called()


async def test_deleted_selected_recovery_reviews_exact_items_and_returns_real_names(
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
            await library.locator("[data-delete]").click()
            await expect(library.get_by_role("button", name=name, exact=True)).to_have_count(0)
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
        await expect(review.locator("[data-close]")).to_be_focused()
        await expect(review.locator("[data-recovery-items] li")).to_have_count(2)
        await review.locator("[data-close]").click()
        await expect(first).to_be_visible()
        await expect(second).to_be_visible()
        await library.locator("[data-restore-selected]").click()
        await review.locator("[data-submit]").click()
        await expect(review).not_to_be_visible()
        await expect(library.locator("[data-status]")).to_contain_text("Recovery one")
        await expect(library.locator("[data-status]")).to_contain_text("Recovery two")
        await library.locator('[data-view="saved"]').click()
        await expect(library.get_by_role("button", name="Recovery one", exact=True)).to_be_visible()
        await expect(library.get_by_role("button", name="Recovery two", exact=True)).to_be_visible()
        publish.assert_not_called()


async def test_restore_all_bundled_reviews_across_categories_not_only_visible_deletions(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace)
        await library.locator('[data-view="graphics"]').click()
        for category, name in (("Birthday", "Candle"), ("Color", "Color field")):
            await select_category(library, category)
            await library.get_by_role("button", name=name, exact=True).click()
            await library.locator("[data-delete]").click()
            await expect(library.get_by_role("button", name=name, exact=True)).to_have_count(0)
        await library.locator('[data-view="deleted"]').click()
        await library.locator("[data-restore-bundled]").click()
        review = workspace.get_by_role("dialog", name="Restore deleted items?", exact=True)
        await expect(review.locator("[data-recovery-items] li")).to_have_count(2)
        await expect(review.locator("[data-recovery-items]")).to_contain_text("Candle")
        await expect(review.locator("[data-recovery-items]")).to_contain_text("Color field")
        await expect(review.locator("[data-close]")).to_be_focused()
        await review.locator("[data-submit]").click()
        await expect(review).not_to_be_visible()
        await library.locator('[data-view="graphics"]').click()
        await select_category(library, "Birthday")
        await expect(library.get_by_role("button", name="Candle", exact=True)).to_be_visible()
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
        overwrite = workspace.get_by_role("dialog", name="Overwrite existing board", exact=True)
        await expect(overwrite.locator("[data-existing] .cell")).to_have_count(132)
        await expect(overwrite.locator("[data-close]")).to_be_focused()
        await overwrite.locator("[data-close]").click()
        await expect(save).to_be_visible()
        await save.locator("[data-submit]").click()
        await overwrite.locator("[data-submit]").click()
        await expect(save).not_to_be_visible()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await select_category(library, "Birthday")
        await library.get_by_role("button", name="Candle", exact=True).click()
        await expect(library.locator("[data-detail] .cell").first).to_have_text("N")

        await library.locator('[data-view="deleted"]').click()
        await library.get_by_role("button", name="Candle", exact=True).click()
        await library.locator("[data-restore]").click()
        restore = workspace.get_by_role("dialog", name="Restore bundled original?", exact=True)
        await expect(restore.locator("[data-close]")).to_be_focused()
        await restore.locator("[data-submit]").click()
        await expect(restore).not_to_be_visible()
        await library.locator('[data-view="saved"]').click()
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
        await expect(menu.get_by_role("menuitem")).to_have_text(["Delete"])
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
        await expect(candle).not_to_be_visible()
        await expect(library.locator("[data-items] button:focus")).to_have_count(1)
        await page.keyboard.press("Control+z")
        await expect(candle).to_be_visible()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        publish.assert_not_called()


async def test_wpf_category_context_inline_edit_double_click_and_protected_saved(
    installation, browser_page, hass
):
    workspace = await open_workspace(installation, browser_page)
    library = await library_dialog(workspace)
    await library.locator("[data-category-name]").fill("Custom category")
    await library.locator("[data-add-category]").click()
    rail = library.locator("[data-category-rail]")
    category = rail.get_by_role("button", name="Custom category (0)", exact=True)
    await expect(category).to_be_enabled()
    await category.click(button="right")
    menu = workspace.locator("[data-library-context]")
    await expect(menu.get_by_role("menuitem")).to_have_text(["Edit", "Delete"])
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
