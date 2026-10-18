"""Fresh installed catalog UX, separate from the explicit legacy Library suite."""

from unittest.mock import patch

from playwright.async_api import expect

from custom_components.vestahome.library_host import DATA_KEY
from tests_ha_browser.test_library import change, library_dialog, save_dialog, seed, select_category
from tests_ha_browser.test_workspace import browser_engine as browser_engine
from tests_ha_browser.test_workspace import browser_page as browser_page
from tests_ha_browser.test_workspace import open_workspace


async def color_field(library):
    await select_category(library, "Color")
    await library.locator('[data-view="graphics"]').click()
    await library.get_by_role("button", name="Color field", exact=True).click()
    await expect(library.locator("[data-pattern-density]")).to_be_enabled()


async def preview_colors(library):
    # Selection reads finish asynchronously; do not compare the previous board.
    await expect(library.locator("[data-load]")).to_be_enabled()
    return await library.locator("[data-detail] .cell").evaluate_all(
        "cells=>cells.map(cell=>cell.dataset.color||'Blank')"
    )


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
        await expect(menu.get_by_role("menuitem")).to_have_text(["Edit", "Delete"])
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
        await library.locator("[data-load]").click()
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
        await select_category(library, "Saved")
        await library.get_by_role("button", name="Generated pattern", exact=True).click()
        assert await preview_colors(library) == captured
        await library.locator("[data-rename]").click()
        edit = workspace.get_by_role("dialog", name="Edit saved board", exact=True)
        await edit.locator("[data-library-name]").fill("Renamed pattern")
        await edit.locator("[data-submit]").click()
        await expect(edit).not_to_be_visible()
        await library.locator("[data-close]").click()
        await page.reload()
        await expect(workspace.locator("[data-library]")).to_be_enabled()
        library = await library_dialog(workspace)
        await select_category(library, "Saved")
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
        await library.get_by_role("button", name="Color field", exact=True).click()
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
        await library.get_by_role("button", name="Color field", exact=True).click()
        await expect(library.locator('[data-graphic-color="Blue"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        await library.locator('[data-graphic-color="Blue"]').click()
        await library.locator("[data-load]").click()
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
            const target=event.target.closest('[data-item],[data-item-new-category],[data-category-id]');
            const record={name,target:target?.hasAttribute('data-item-new-category')?'new':target?.hasAttribute('data-item')?'item':'other',working:panel.working,drag:!!panel.drag};
            if(name!=='dragover'||element.testDragTrace.at(-1)?.target!==record.target){
              if(element.testDragTrace.length<24)element.testDragTrace.push(record);
            }
          });
        }""")
        move_target = library.locator("[data-item-new-category]")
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
        edit = workspace.get_by_role("dialog", name="Move to new category", exact=True)
        await expect(edit.locator("[data-library-name]")).to_be_focused()
        await edit.locator("[data-close]").click()
        await expect(destination).to_have_accessible_name("Color (2)")
        await candle.drag_to(library.locator("[data-item-new-category]"))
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
        await expect(library.locator("[data-delete]")).to_be_enabled()
        await library.locator("[data-delete]").click()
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
