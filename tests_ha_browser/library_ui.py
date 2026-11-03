"""Visible Library navigation shared by browser modules without fixture import cycles."""

from playwright.async_api import expect


async def select_category(library, name):
    """Select a category through the actual Boards rail, never hidden form state."""
    await expect(library.locator("[data-refresh-library]")).to_be_enabled()
    await library.locator('[data-view="graphics"]').click()
    await expect(library.locator("[data-refresh-library]")).to_be_enabled()
    option = library.get_by_role("option", name=name, exact=True, include_hidden=True)
    identity = await option.get_attribute("value")
    assert identity is not None
    row = library.locator("[data-category-rail]").locator(f'[data-category-id="{identity}"]')
    await row.click()
    await expect(row).to_have_attribute("aria-pressed", "true")
    await expect(row).to_be_enabled()
    await expect(library.locator("[data-refresh-library]")).to_be_enabled()
