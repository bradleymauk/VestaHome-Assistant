"""Boards, Saved, and Deleted navigation with isolated Library data."""

from unittest.mock import patch

from playwright.async_api import expect

from tests.ha_browser.test_library import library_dialog, seed, select_category
from tests.ha_browser.test_playground import open_virtual_workspace
from tests.ha_browser.test_playground import virtual_entry as virtual_entry
from tests.ha_browser.test_workspace import browser_engine as browser_engine
from tests.ha_browser.test_workspace import browser_page as browser_page
from tests.ha_browser.test_workspace import open_workspace


async def test_library_tabs_keep_rail_alignment_and_content_insets(
    virtual_entry, browser_page, hass
):
    # Direct physical composition intentionally hides the two section headers.
    await seed(hass, "Layout check")
    workspace = await open_virtual_workspace(browser_page, virtual_entry)
    library = await library_dialog(workspace, view="boards", direct=False)
    splitter = library.locator("[data-library-splitter]")
    first_heading = None
    for tab in ("boards", "rotations", "saved", "deleted"):
        if tab != "boards":
            selector = "[data-rotation-tab]" if tab == "rotations" else f'[data-view="{tab}"]'
            await library.locator(selector).click()
            await expect(library.locator(selector)).to_have_attribute("aria-selected", "true")
        await expect(library.locator("[data-refresh-library]")).to_be_enabled()
        if tab != "boards":
            heading = library.locator('[data-library-section="boards"]:visible')
            await expect(heading).to_be_visible()
            await heading.hover()
            await heading.focus()
            top, clearance = await heading.evaluate(
                """header => {
                    const box = header.getBoundingClientRect();
                    const shell = header.closest('[data-library-layout]').getBoundingClientRect();
                    const icon = header.querySelector('svg').getBoundingClientRect();
                    return [box.top - shell.top, icon.left - box.left
                        - parseFloat(getComputedStyle(header).outlineWidth)];
                }"""
            )
            assert clearance > 0
            if first_heading is None:
                first_heading = top
            assert abs(top - first_heading) < 1
        gaps = await splitter.evaluate(
            """bar => {
                const layout = bar.parentElement;
                const bounds = layout.getBoundingClientRect();
                const pane = bar.nextElementSibling;
                const rect = pane.getBoundingClientRect();
                const left = rect.left + parseFloat(getComputedStyle(pane).paddingLeft);
                return [left - bar.getBoundingClientRect().right,
                    bounds.left + layout.clientLeft + layout.clientWidth - rect.right,
                    rect.top - bounds.top - layout.clientTop,
                    bounds.top + layout.clientTop + layout.clientHeight - rect.bottom];
            }"""
        )
        assert abs(gaps[0] - gaps[1]) < 1
        if tab in ("saved", "deleted"):
            assert max(gaps) - min(gaps) < 1


async def test_saved_boards_are_available_in_boards_and_in_saved(installation, browser_page, hass):
    await seed(hass, "Navigation first")
    await seed(hass, "Navigation second")
    workspace = await open_workspace(installation, browser_page)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace, view="boards")
        await expect(library.locator('[data-rotation-tab] + [data-view="saved"]')).to_be_visible()
        await expect(library.locator('[data-view="boards"]')).to_have_attribute(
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
        library = await library_dialog(workspace, view="boards")
        await library.locator('[data-view="deleted"]').click()
        await expect(library.locator('[data-view="deleted"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        await library.locator('[data-view="boards"]').click()
        await select_category(library, "Saved")
        await expect(
            library.get_by_role("button", name="Persistent navigation board", exact=True)
        ).to_be_visible()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        await library.locator("[data-close]").click()
        await page.reload()
        workspace = page.locator("vestahome-workspace")
        library = await library_dialog(workspace, view="boards")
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
        library = await library_dialog(workspace, view="boards")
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
