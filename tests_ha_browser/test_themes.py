"""HA-selected themes through real authenticated services, never injected CSS tokens."""

from unittest.mock import patch

import pytest
from playwright.async_api import expect

from tests_ha_browser.test_workspace import (
    browser_engine as browser_engine,
)
from tests_ha_browser.test_workspace import (
    browser_page as browser_page,
)
from tests_ha_browser.test_workspace import (
    configure_dashboard,
    measure_workspace_contrast,
    open_workspace,
)

PALETTES = {
    "light": {
        "card-background-color": "#f4f7fa",
        "primary-text-color": "#152332",
        "secondary-text-color": "#3c5060",
        "primary-color": "#005ea8",
        "text-primary-color": "#ffffff",
        "error-color": "#a61b1b",
    },
    "dark": {
        "card-background-color": "#14202b",
        "primary-text-color": "#ffffff",
        "secondary-text-color": "#d7e5ef",
        "primary-color": "#86c8ff",
        "text-primary-color": "#102332",
        "error-color": "#ffb4ab",
    },
}
ALTERNATE = {
    "light": {**PALETTES["light"], "card-background-color": "#eef5ff", "primary-color": "#0056a3"},
    "dark": {**PALETTES["dark"], "card-background-color": "#132b23", "primary-color": "#a3e6bf"},
}
THEME = "VestaHome synthetic modes"
OTHER_THEME = "VestaHome synthetic alternate"
COLOR_FORMS = {
    "VestaHome synthetic named": ("rebeccapurple", "#663399"),
    "VestaHome synthetic hsl": ("hsl(270 50% 40%)", "#663399"),
    "VestaHome synthetic invalid": ("not-a-color", "#18bcf2"),
    "VestaHome synthetic transparent": ("transparent", "#18bcf2"),
}


@pytest.fixture
def frontend_themes():
    """Only this module opts into two named, mode-aware HA config themes."""
    return {
        THEME: {"modes": {mode: dict(tokens) for mode, tokens in PALETTES.items()}},
        OTHER_THEME: {"modes": {mode: dict(tokens) for mode, tokens in ALTERNATE.items()}},
        **{name: {"primary-color": value} for name, (value, _expected) in COLOR_FORMS.items()},
    }


def rgb(value):
    return "rgb(" + ", ".join(str(int(value[index : index + 2], 16)) for index in (1, 3, 5)) + ")"


async def select_backend_theme(component, name):
    # This is the installed HA object's ordinary authenticated service channel.
    # No replacement hass object, CSS write, profile token or theme file is used.
    await component.evaluate(
        """(element, name) => element.hass.callService(
            'frontend', 'set_theme', {name, name_dark:name}
        )""",
        name,
    )


async def assert_workspace_theme(workspace, expected_accent):
    # Product surfaces stay dark; HA supplies the accent, with a contrast-safe
    # foreground role independently derived for text on those fixed surfaces.
    tokens = {
        "card-background-color": "#1b1e21",
        "primary-text-color": "#f6f1e8",
        "secondary-text-color": "#a8a29a",
        "error-color": "#f04747",
    }
    await expect(workspace.locator("[data-send]")).to_have_css(
        "background-color", rgb(expected_accent)
    )
    await workspace.evaluate(
        "element=>new Promise(resolve=>element.ownerDocument.defaultView.requestAnimationFrame(resolve))"
    )
    foreground = await workspace.evaluate(
        "element=>getComputedStyle(element).getPropertyValue('--vh-text-accent').trim()"
    )
    on_accent = await workspace.evaluate(
        "element=>getComputedStyle(element).getPropertyValue('--vh-text-on-accent').trim()"
    )
    await expect(workspace.locator(".panel").first).to_have_css(
        "background-color", rgb(tokens["card-background-color"])
    )
    await expect(workspace).to_have_css("color", rgb(tokens["primary-text-color"]))
    await expect(workspace.locator("[data-health]")).to_have_css(
        "color", rgb(tokens["secondary-text-color"])
    )
    await expect(workspace.locator("main [data-error]")).to_have_css(
        "color", rgb(tokens["error-color"])
    )
    for region in await workspace.locator(".durable-library [data-error]").all():
        await expect(region).to_have_css("color", rgb(tokens["error-color"]))
    await expect(workspace.locator("[data-send]")).to_have_css(
        "background-color", rgb(expected_accent)
    )
    await expect(workspace.locator("[data-send]")).to_have_css("color", rgb(on_accent))
    await expect(workspace.locator(".edit")).to_have_css("outline-color", foreground)


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 800])
async def test_ha_theme_selection_preserves_product_semantics_draft_focus_and_finish(
    installation, browser_page, mode, width
):
    page, _ = browser_page
    await page.emulate_media(color_scheme=mode)
    workspace = await open_workspace(installation, browser_page, width)
    themes = await workspace.evaluate(
        "element => element.hass.callWS({type:'frontend/get_themes'})"
    )
    assert set(themes["themes"]) == {THEME, OTHER_THEME, *COLOR_FORMS}
    assert themes["themes"][THEME]["modes"][mode] == PALETTES[mode]
    capture = workspace.locator("[data-input]")
    cells = workspace.locator("[data-draft] .cell")
    current = await workspace.locator("[data-current] .cell").all_text_contents()
    initial = await workspace.locator(".panel").first.evaluate(
        "element => getComputedStyle(element).backgroundColor"
    )
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        # Finish remains a renderer concern, not a workspace control.
        await workspace.evaluate("element=>element.setAttribute('finish','White')")
        await workspace.locator("[data-input]").focus()
        await page.keyboard.type("draft")
        draft = await cells.all_text_contents()
        for name in (THEME, OTHER_THEME):
            await select_backend_theme(workspace, name)
            await assert_workspace_theme(
                workspace, (PALETTES if name == THEME else ALTERNATE)[mode]["primary-color"]
            )
            contrast = await measure_workspace_contrast(workspace)
            assert all(value >= 4.5 for value in contrast.values()), contrast
            await expect(capture).to_be_focused()
            await expect(workspace.locator("[data-draft]")).to_have_css(
                "background-color", "rgb(255, 255, 255)"
            )
            assert await cells.all_text_contents() == draft
            assert await workspace.locator("[data-current] .cell").all_text_contents() == current
        await select_backend_theme(workspace, "default")
        await expect(workspace.locator(".panel").first).to_have_css("background-color", initial)
        await expect(capture).to_be_focused()
        await page.keyboard.type("x")
        await expect(cells.nth(5)).to_have_text("X")
        await workspace.locator("[data-input]").press("Control+z")
        assert await cells.all_text_contents() == draft
        assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        publish.assert_not_awaited()


@pytest.mark.parametrize("mode", ["light", "dark"])
async def test_dashboard_and_compose_retain_product_colors_under_host_themes(
    installation, browser_page, mode
):
    page, origin = browser_page
    await page.emulate_media(color_scheme=mode)
    await page.set_viewport_size({"width": 800, "height": 1000})
    await configure_dashboard(installation)
    await page.goto(origin + "/synthetic-board/board")
    card = page.locator("vestahome-board-card")
    await expect(card.locator("[data-current] .cell")).to_have_count(132)
    observed = await card.locator("[data-current] .cell").all_text_contents()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await select_backend_theme(card, THEME)
        await expect(card).to_have_css("color", rgb("#f6f1e8"))
        await expect(card.locator("ha-card")).to_have_css("background-color", rgb("#1b1e21"))
        await expect(card.locator("[data-compose]")).to_have_css(
            "background-color", rgb(PALETTES[mode]["primary-color"])
        )
        assert await card.locator("[data-current] .cell").all_text_contents() == observed
        await card.locator("[data-compose]").click()
        workspace = page.locator("vestahome-workspace")
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        await workspace.locator("[data-input]").focus()
        await assert_workspace_theme(workspace, PALETTES[mode]["primary-color"])
        await expect(workspace.locator("[data-draft]")).to_have_css(
            "background-color", "rgb(0, 0, 0)"
        )
        assert (
            await workspace.evaluate("element => element.draft.snapshot().cells") == ["Blank"] * 132
        )
        # The backend's canonical Blank display glyph is a space, not absent text.
        assert await workspace.locator("[data-draft] .cell").all_text_contents() == [" "] * 132
        publish.assert_not_awaited()


async def choose_profile_theme(page, name):
    """Use the real picker field and visible option, never dispatch a selection event."""
    picker = page.locator("ha-pick-theme-row ha-theme-picker")
    await expect(picker).to_be_visible()
    await picker.locator("ha-picker-field").click()
    await page.get_by_role("dialog", name="Theme", exact=True).get_by_text(name, exact=True).click()
    expected = "default" if name == "Home Assistant" else name
    await expect(picker).to_have_js_property("value", expected)
    profile = page.locator("ha-profile-dashboard")
    # HA applies locally before its asynchronous preference save completes.
    # Observe both states before navigating; never add a blind delay or write
    # the preference directly on the test's behalf.
    await page.wait_for_function(
        """async ({element, name}) => {
            const {value} = await element.hass.callWS({type:'frontend/get_user_data', key:'theme'});
            return element.hass.selectedTheme?.theme === name && value?.theme === name;
        }""",
        arg={"element": await profile.element_handle(), "name": expected},
        polling=100,
        timeout=15_000,
    )


@pytest.mark.parametrize("width", [1280, 800])
async def test_profile_theme_picker_mode_reload_and_reset(installation, browser_page, width):
    page, origin = browser_page
    _, _, _, entry_id = installation
    await page.emulate_media(color_scheme="light")
    workspace = await open_workspace(installation, browser_page, width)
    initial = await workspace.locator(".panel").first.evaluate(
        "element => getComputedStyle(element).backgroundColor"
    )
    observed = await workspace.locator("[data-current] .cell").all_text_contents()
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await page.goto(origin + "/profile")
        profile_initial = await page.locator("ha-profile-dashboard ha-card").first.evaluate(
            "element => getComputedStyle(element).backgroundColor"
        )
        await choose_profile_theme(page, THEME)
        profile = page.locator("ha-profile-dashboard")
        await profile.get_by_role("radio", name="Dark", exact=True).click()
        await expect(profile.locator("ha-card").first).to_have_css(
            "background-color", rgb(PALETTES["dark"]["card-background-color"])
        )
        await page.goto(f"{origin}/vestahome?entry_id={entry_id}")
        workspace = page.locator("vestahome-workspace")
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        await workspace.locator("[data-input]").focus()
        await assert_workspace_theme(workspace, PALETTES["dark"]["primary-color"])
        await page.keyboard.type("draft")
        await expect(workspace.locator("[data-draft] .cell").first).to_have_text("D")
        await page.reload()
        workspace = page.locator("vestahome-workspace")
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        await workspace.locator("[data-input]").focus()
        await assert_workspace_theme(workspace, PALETTES["dark"]["primary-color"])
        # Navigation/reload deliberately discards component-local drafts; theme
        # persistence must not be mistaken for unapproved durable draft storage.
        assert (
            await workspace.evaluate("element => element.draft.snapshot().cells") == ["Blank"] * 132
        )
        assert await workspace.locator("[data-current] .cell").all_text_contents() == observed
        await page.goto(origin + "/profile")
        profile = page.locator("ha-profile-dashboard")
        await profile.get_by_role("radio", name="Light", exact=True).click()
        await choose_profile_theme(page, OTHER_THEME)
        await expect(profile.locator("ha-card").first).to_have_css(
            "background-color", rgb(ALTERNATE["light"]["card-background-color"])
        )
        await page.goto(f"{origin}/vestahome?entry_id={entry_id}")
        workspace = page.locator("vestahome-workspace")
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        await workspace.locator("[data-input]").focus()
        await assert_workspace_theme(workspace, ALTERNATE["light"]["primary-color"])
        await expect(workspace.locator("[data-draft]")).to_have_css(
            "background-color", "rgb(0, 0, 0)"
        )
        await page.goto(origin + "/profile")
        await choose_profile_theme(page, "Home Assistant")
        await expect(page.locator("ha-profile-dashboard ha-card").first).to_have_css(
            "background-color", profile_initial
        )
        await page.goto(f"{origin}/vestahome?entry_id={entry_id}")
        workspace = page.locator("vestahome-workspace")
        await expect(workspace.locator("[data-send]")).to_be_enabled()
        await expect(workspace.locator(".panel").first).to_have_css("background-color", initial)
        assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        publish.assert_not_awaited()


@pytest.mark.parametrize("name", COLOR_FORMS)
async def test_native_theme_color_forms_keep_fill_and_foreground_consistent(
    installation, browser_page, name
):
    workspace = await open_workspace(installation, browser_page, 1280)
    with patch("custom_components.vestahome.coordinator.async_publish_message") as publish:
        await workspace.locator("[data-input]").focus()
        await select_backend_theme(workspace, name)
        await assert_workspace_theme(workspace, COLOR_FORMS[name][1])
        contrast = await measure_workspace_contrast(workspace)
        assert all(value >= 4.5 for value in contrast.values()), contrast
        assert await workspace.locator("[data-draft] .cell").count() == 132
        publish.assert_not_awaited()
