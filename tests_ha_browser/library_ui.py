"""Visible Library navigation shared by browser modules without fixture import cycles."""

import asyncio

from playwright.async_api import expect


async def dismiss_tooltip(workspace, page):
    """Retire the visible tooltip before testing the enclosing Escape owner."""
    tooltip = workspace.locator(".themed-tooltip:popover-open")
    if await tooltip.count():
        await page.keyboard.press("Escape")
        await expect(tooltip).to_have_count(0)


async def carousel_window(library, direction, position):
    """Scroll the admitted four cards before expecting another bounded read."""
    status = library.locator("[data-carousel-position]")
    arrow = library.locator(f"[data-carousel-{direction}]")
    for _ in range(5):
        if await status.inner_text() == position:
            return
        await arrow.click()
        await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    await expect(status).to_have_text(position)


async def settle_carousel(library):
    """Native follow-up drags target painted rows, not their earlier FLIP positions."""
    await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    await asyncio.wait_for(
        library.locator("[data-items]").evaluate("""async list=>{
          const animations=list.getAnimations({subtree:true}).filter(animation=>
            Number.isFinite(animation.effect?.getComputedTiming().endTime));
          await Promise.all(animations.map(animation=>animation.finished.catch(()=>{})));
        }"""),
        timeout=15,
    )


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
    # The initiating row stays enabled so native double-click can finish while
    # its read is pending. It is not the completion signal for the next action.
    await expect(library.locator('[data-view="graphics"]')).to_be_enabled()
    await expect(library).not_to_have_attribute("aria-busy", "true")
    await expect(library.locator("[data-refresh-library]")).to_be_enabled()
