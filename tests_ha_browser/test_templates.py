"""Authored installed starter UI checks, using isolated HA and fake provider I/O."""

from playwright.async_api import expect

from tests_ha_browser.test_library import change, library_dialog, seed
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


async def test_starters_parameters_undoable_transfer_and_current_separation(
    installation, browser_page
):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page)
    before = await workspace.evaluate("element=>element.draft.snapshot()")
    current = await workspace.locator("[data-current]").inner_text()
    library = await library_dialog(workspace, "graphics")
    bounds = await library.bounding_box()
    await library.locator('[data-view="templates"]').click()
    panel = library.locator("[data-template-panel]")
    await expect(panel.locator("[data-template-id]")).to_have_count(4)
    await expect(panel.locator("[data-template-board] .cell")).to_have_count(132)
    assert await library.bounding_box() == bounds
    await panel.locator("[data-template-message]").fill("HELLO HOME")
    await expect(library.locator("[data-template-load]")).to_be_disabled()
    await panel.locator("[data-template-message]").press("Enter")
    await expect(library.locator("[data-template-load]")).to_be_enabled()
    await expect(panel.locator("[data-template-preview]")).to_be_focused()
    await library.locator("[data-template-load]").click()
    await expect(library).not_to_be_visible()
    await expect(workspace.locator("[data-current]")).to_have_text(current)
    assert await workspace.evaluate("element=>element.draft.snapshot()") != before
    await page.keyboard.press("Control+z")
    assert await workspace.evaluate("element=>element.draft.snapshot()") == before


async def test_starter_lifecycle_reload_keyboard_and_cancel_first_review(
    installation, browser_page
):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page)
    library = await library_dialog(workspace, "graphics")
    await library.locator('[data-view="templates"]').click()
    panel = library.locator("[data-template-panel]")
    await panel.locator("[data-template-initialize]").click()
    await expect(panel.locator("[data-template-initialize]")).to_be_hidden()
    first = panel.locator('[data-template-id="warm-welcome"]')
    await first.press("ArrowDown")
    await expect(panel.locator('[data-template-id="birthday-greeting"]')).to_be_focused()
    await panel.locator('[data-template-id="birthday-greeting"]').press("Home")
    await library.locator("[data-template-delete]").click()
    await expect(first).to_have_count(0)
    await page.reload()
    workspace = page.locator("vestahome-workspace")
    library = await library_dialog(workspace, "deleted")
    await expect(
        library.get_by_role("button", name="restore template — Warm welcome", exact=True)
    ).to_be_visible()
    await library.get_by_role(
        "button", name="Permanently delete template — Warm welcome", exact=True
    ).click()
    review = workspace.get_by_role("dialog", name="Permanently delete template?", exact=True)
    await expect(review.locator("[data-template-cancel]")).to_be_focused()
    await review.locator("[data-template-cancel]").click()
    await library.get_by_role("button", name="restore template — Warm welcome", exact=True).click()
    await library.locator('[data-view="templates"]').click()
    await expect(library.locator('[data-template-id="warm-welcome"]')).to_be_visible()


async def test_mixed_selection_cancel_first_review_and_atomic_restore_survive_reload(
    hass, installation, browser_page
):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page)
    current = await workspace.locator("[data-current]").inner_text()
    created = await seed(hass, "Synthetic mixed recovery")
    identity, revision = created.references[0]
    await change(hass, "delete", identity, revision)
    library = await library_dialog(workspace, "templates")
    await library.locator("[data-template-initialize]").click()
    await expect(library.locator("[data-template-initialize]")).to_be_hidden()
    await library.locator("[data-template-delete]").click()
    await library.locator('[data-view="deleted"]').click()
    board = library.locator(f'[data-item="{identity}"]')
    starter = library.locator('[data-deleted-template="warm-welcome"]')
    await board.click()
    await starter.click(modifiers=["Control"])
    await expect(library.locator("[data-recovery-selection]")).to_have_text(
        "2 selected on this page."
    )
    await library.locator("[data-purge-selected]").click()
    review = workspace.get_by_role("dialog", name="Permanently delete selected items?", exact=True)
    await expect(review.locator("[data-mixed-cancel]")).to_be_focused()
    await expect(review.locator("[data-mixed-review-list] li")).to_have_count(2)
    await review.locator("[data-mixed-cancel]").click()
    await expect(board).to_have_attribute("aria-pressed", "true")
    await expect(starter).to_have_attribute("aria-pressed", "true")
    await library.locator("[data-restore-selected]").click()
    restore = workspace.get_by_role("dialog", name="Restore deleted items?", exact=True)
    await expect(restore.locator("[data-mixed-cancel]")).to_be_focused()
    await restore.locator("[data-mixed-submit]").click()
    await expect(restore).not_to_be_visible()
    await expect(library.locator("[data-status]")).to_contain_text("2 items")
    await page.reload()
    workspace = page.locator("vestahome-workspace")
    library = await library_dialog(workspace, "saved")
    await expect(library.locator(f'[data-item="{identity}"]')).to_be_visible()
    await library.locator('[data-view="templates"]').click()
    await expect(library.locator('[data-template-id="warm-welcome"]')).to_be_visible()
    await library.locator("[data-close]").click()
    await expect(workspace.locator("[data-current]")).to_have_text(current)
