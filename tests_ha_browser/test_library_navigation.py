"""Boards, Saved, and Deleted navigation with isolated Library data."""

from unittest.mock import patch

from playwright.async_api import expect

from tests_ha_browser.test_library import library_dialog, seed, select_category
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


async def test_saved_boards_are_available_in_boards_and_in_saved(installation, browser_page, hass):
    await seed(hass, "Navigation first")
    await seed(hass, "Navigation second")
    workspace = await open_workspace(installation, browser_page)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace, view="graphics")
        await expect(library.locator('[data-rotation-tab] + [data-view="saved"]')).to_be_visible()
        await expect(library.locator('[data-view="graphics"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        await select_category(library, "Saved")
        await expect(
            library.get_by_role("button", name="Navigation first", exact=True)
        ).to_be_visible()
        await expect(
            library.get_by_role("button", name="Navigation second", exact=True)
        ).to_be_visible()
        await expect(library.locator("[data-detail] .cell")).to_have_count(132)
        await library.locator('[data-view="saved"]').click()
        await expect(library.locator('[data-view="saved"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        first = library.locator("[data-saved-row]").filter(has_text="Navigation first")
        await first.locator("[data-item]").click()
        await expect(first.locator("[data-inline-board-preview] .cell")).to_have_count(132)
        await expect(
            first.locator('[data-board-category] > [data-board-status="synced"]')
        ).to_be_visible()
        await expect(first.locator('[data-saved-action="load"]')).to_be_enabled()
        await expect(first.locator('[data-saved-action="delete"]')).to_be_enabled()
        publish.assert_not_called()


async def test_boards_deleted_navigation_and_reload_preserve_saved_content_and_draft(
    installation, browser_page, hass
):
    await seed(hass, "Persistent navigation board")
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace, view="graphics")
        await library.locator('[data-view="deleted"]').click()
        await expect(library.locator('[data-view="deleted"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        await library.locator('[data-view="graphics"]').click()
        await select_category(library, "Saved")
        await expect(
            library.get_by_role("button", name="Persistent navigation board", exact=True)
        ).to_be_visible()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        await page.reload()
        workspace = page.locator("vestahome-workspace")
        library = await library_dialog(workspace, view="graphics")
        await expect(library.locator('[data-view="saved"]')).to_be_visible()
        await select_category(library, "Saved")
        await expect(
            library.get_by_role("button", name="Persistent navigation board", exact=True)
        ).to_be_visible()
        publish.assert_not_called()


async def test_saved_shift_navigation_appends_rows_and_keeps_the_continuous_range(
    installation, browser_page, hass
):
    for index in range(34):
        await seed(hass, f"Keyboard page {index:02d}")
    workspace = await open_workspace(installation, browser_page)
    page, _ = browser_page
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace, view="graphics")
        await library.locator('[data-view="saved"]').click()
        choices = library.locator("[data-items] [data-item]")
        selected = library.locator('[data-items] [data-item][aria-pressed="true"]')
        await expect(choices).to_have_count(32)
        first_page = await choices.evaluate_all("rows=>rows.map(row=>row.dataset.item)")
        await choices.first.click()
        await expect(choices.first).to_have_attribute("aria-pressed", "true")
        await page.keyboard.press("Shift+End")
        await expect(selected).to_have_count(32)
        # End selected the loaded endpoint. Scrolling it into view may already
        # append the next chunk, so a dynamic .last is no longer that endpoint.
        endpoint = library.locator(f'[data-items] [data-item="{first_page[-1]}"]')
        await expect(endpoint).to_be_focused()
        await page.keyboard.press("Shift+ArrowDown")
        await expect(choices).to_have_count(34)
        await expect(choices.nth(32)).to_be_focused()
        await expect(selected).to_have_count(33)
        assert (
            await choices.evaluate_all("rows=>rows.slice(0,32).map(row=>row.dataset.item)")
            == first_page
        )
        await page.keyboard.press("Shift+ArrowDown")
        await expect(selected).to_have_count(34)
        await expect(choices.last).to_be_focused()
        await page.keyboard.press("Shift+ArrowUp")
        await expect(choices).to_have_count(34)
        await expect(choices.nth(32)).to_be_focused()
        await expect(selected).to_have_count(33)
        await choices.first.click()
        await expect(selected).to_have_count(1)
        assert await selected.first.get_attribute("data-item") == first_page[0]
        await expect(library.locator("[data-items]")).to_have_attribute("tabindex", "-1")
        publish.assert_not_called()
