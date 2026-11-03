"""Deferred starter UI with retained metadata through the actual admin carrier."""

from unittest.mock import patch
from uuid import uuid4

from playwright.async_api import expect

from tests_ha_browser.test_library import change, library_dialog, seed, select_category
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


async def template_request(workspace, request):
    """Seed/read existing backend state without exposing deferred UI controls."""
    return await workspace.evaluate(
        """async (element, request) => JSON.parse((await element.hass.callWS({
            type:'vestahome/templates', payload:JSON.stringify(request)
        })).payload)""",
        request,
    )


async def assert_starters_deferred(library):
    await expect(library.get_by_role("button", name="Templates", exact=True)).to_have_count(0)
    await expect(library.locator('[data-view="templates"]')).to_have_count(0)
    await expect(
        library.locator("[data-template-panel],[data-template-load],[data-template-initialize]")
    ).to_have_count(0)
    await expect(library.locator("[data-deleted-template]")).to_have_count(0)


async def test_deferred_starters_do_not_initialize_or_change_draft_and_current(
    installation, browser_page
):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page)
    await workspace.locator("[data-input]").focus()
    await page.keyboard.type("draft")
    draft = await workspace.evaluate("element=>element.draft.snapshot()")
    current = await workspace.locator("[data-current] .cell").all_text_contents()
    before = await template_request(workspace, {"op": "status"})
    assert before["state"] == "uninitialized"
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace, "graphics")
        await assert_starters_deferred(library)
        await library.locator('[data-view="deleted"]').click()
        await assert_starters_deferred(library)
        await library.locator("[data-close]").click()
        assert await workspace.evaluate("element=>element.draft.snapshot()") == draft
        assert await workspace.locator("[data-current] .cell").all_text_contents() == current
        assert await template_request(workspace, {"op": "status"}) == before
        publish.assert_not_called()


async def test_retained_starter_metadata_and_preview_survive_navigation_and_reload(
    installation, browser_page, hass
):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page)
    state = await template_request(workspace, {"op": "initialize"})
    await template_request(
        workspace,
        {
            "op": "hide",
            "request_id": str(uuid4()),
            "store_id": state["store_id"],
            "generation": state["generation"],
            "identities": ["warm-welcome"],
        },
    )
    retained = await template_request(workspace, {"op": "status"})
    assert retained["entries"][0]["hidden"] is True
    await seed(hass, "Retained board during deferral")
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace, "graphics")
        await assert_starters_deferred(library)
        await select_category(library, "Saved")
        await expect(
            library.get_by_role("button", name="Retained board during deferral", exact=True)
        ).to_be_visible()
        await page.reload()
        workspace = page.locator("vestahome-workspace")
        library = await library_dialog(workspace, "graphics")
        await assert_starters_deferred(library)
        await select_category(library, "Saved")
        await expect(
            library.get_by_role("button", name="Retained board during deferral", exact=True)
        ).to_be_visible()
        assert await template_request(workspace, {"op": "status"}) == retained
        preview = await template_request(
            workspace,
            {
                "op": "preview_deleted",
                "id": "warm-welcome",
                "parameters": retained["catalog"][0]["defaults"],
                "store_id": retained["store_id"],
                "generation": retained["generation"],
            },
        )
        assert len(preview["message"]["bits"]) == 6
        assert all(len(row) == 22 for row in preview["message"]["bits"])
        publish.assert_not_called()


async def test_deferred_starter_controls_leave_deleted_boards_and_current_intact(
    installation, browser_page, hass
):
    page, _ = browser_page
    workspace = await open_workspace(installation, browser_page)
    state = await template_request(workspace, {"op": "initialize"})
    created = await seed(hass, "Deleted board during deferral")
    identity, revision = created.references[0]
    await change(hass, "delete", identity, revision)
    current = await workspace.locator("[data-current] .cell").all_text_contents()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        library = await library_dialog(workspace, "deleted")
        await assert_starters_deferred(library)
        await expect(library.locator(f'[data-item="{identity}"]')).to_be_visible()
        await page.reload()
        workspace = page.locator("vestahome-workspace")
        library = await library_dialog(workspace, "deleted")
        await assert_starters_deferred(library)
        await expect(library.locator(f'[data-item="{identity}"]')).to_be_visible()
        assert await template_request(workspace, {"op": "status"}) == state
        assert await workspace.locator("[data-current] .cell").all_text_contents() == current
        publish.assert_not_called()
