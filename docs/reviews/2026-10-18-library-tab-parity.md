# Desktop Library parity review — 2026-10-18

HA-003 source/screenshot review and first implementation pass. AI tabs, provider
calls and AI-generated content are excluded. TODO.md owns priority and completion.

For the current cross-product gap inventory, use
[the 2026-10-19 audit](2026-10-19-desktop-parity-audit.md). The historical table
below predates the product Templates and mixed/global recovery implementation.

## Superseding production-UI follow-up

The owner subsequently prohibited parallel demo interfaces. The earlier comparison
below records why the disconnected adapter was inadequate; it is no longer a live
UI. Review now mounts index.js's product LibraryPanel/LibraryClient against the
production catalog wire and repository in one disposable local store. Saved and
Deleted are the same metadata/action/edit/selection components as the product,
not reimplemented demo rows. The catalog is loaded; reload retains synthetic saves
for this server lifetime. No schema, installed HA, credentials or board is involved.
The previous scheduling UI is archived/test-only; actual scheduling stays disabled.

Direct local checks exercised Save, inline rename, reload retention, soft delete,
Deleted purge-review Cancel, restoration and explicit Playground load/Undo with
unchanged Current and zero simulated sends. Corrected product Saved text stacking,
primary transfer styling and misplaced color controls consuming list space.
The visible grip works at the owner's 654px preview width. The shared gallery
message no longer moves the preview: populated/empty local bounds were identical.
A real HTML drag attempt did not open the move review; handler tests are not native
drag proof. Installed HA/auth/browser acceptance remains pending.

Remaining product/WPF differences include bounded paging/navigation and auxiliary
chrome. The owner subsequently approved bounded Templates; TEMPLATE_PRESETS.md
documents its implementation and the remaining mixed-store recovery limitation.
The owner also approved updating the Saved
editor's date on future explicit edits; the implementation below changes only that
command, not existing records or standalone organization commands. New fixes belong only in
production components. Current static packaging has fifteen files; static hosting
cannot supply the loopback fixture backend and never falls back to another UI.

Follow-up: Restore all bundled now follows the production client's global bounded
deleted-originals snapshot at the current page generation, matching WPF's
HasDeletedBundledAssets rule. Empty/user-only Deleted views hide it; a filter or
page containing no originals does not hide it when originals exist elsewhere.
Refresh failures invalidate prior availability. The action still re-reads and
opens the exact named Cancel-first recovery review; no recovery semantics changed.

2026-10-19 width follow-up: the product layout now remembers completed divider
changes in a versioned browser-local scalar preference. Invalid/denied storage
falls back safely; temporary viewport clamps never overwrite the preference.
This is browser-profile/origin-local, unlike WPF's application setting. No Library
content is browser-persisted and no HA database/schema or sync was introduced.
The historical comparison table below predates this follow-up.

2026-10-19 carousel chrome follow-up: production Previous/Next buttons now flank
the thumbnail track using WPF's 32 x 72px dimensions. Window-position status is
screen-reader available without a visible extra row. Separate First/Next metadata
controls appear only for a multi-page result, with cursor/busy/uncertain gating.
Four-thumbnail reads and existing scope/focus fences are unchanged. Continuous
cross-metadata-page navigation and native geometry verification remain pending;
this code-only pass does not establish full carousel parity.

Subsequent continuous-navigation follow-up: Previous/Next and boundary Left/Right
now cross 32-summary pages in both directions through read-only reverse keyset
paging. No visited-page stack or whole-collection payload cache is retained.
Selection/focus hand-off requires generation, scope, session and exact admitted
page identity. Home/End remain current-page commands; native browser geometry,
focus and installed HA acceptance remain pending, not implied by offline tests.

Endpoint follow-up: Graphics Home/End now selects the first/last item of the active
category across the collection using a bounded first/tail read, without scanning
intervening pages. Tail is the existing reverse query without an anchor; its
generation must still match the admitted UI scope. Pointed selection and exact
page/session checks are reused. Saved/Deleted selection remains page-bounded.
Scale probes now measure tail/reverse reads under the unchanged existing guards.

Saved/Deleted paging follow-up: Previous items now complements First/Next using
the existing bounded reverse query. Previous/Next preserve scope/projection and
reject changed generations; selection and range anchors clear before the read.
Modal/busy/unresolved/drag admission and first-page disabling prevent unintended
navigation, with usable-button or new-row focus return. No off-page bulk selection
or mutation is introduced. Graphics retains its own backward carousel control.
Native browser focus/layout acceptance remains pending.

Keyboard page-boundary follow-up: plain Saved/Deleted Up/Down and PageUp/PageDown
now use the same bounded paging owner, then point-validate one newly selected row.
Viewport distance carries into one adjacent page and clamps there. Ctrl/Meta/Shift
navigation and range selection remain page-bounded, with no hidden off-page bulk
targets. Late page/session/scope changes and failed point reads cannot acquire a
new selection. Home/End remains the next endpoint-parity slice for these views.

Saved/Deleted endpoint follow-up: plain Home/End now reaches the category/view's
first/last item through one bounded first/tail read, reusing current metadata at
an already-admitted endpoint. Existing lifecycle/projection, generation, session,
exact-page and pointed-read checks are retained through a shared selection finish
owner. Modified-key ranges/focus stay page-bounded. No schema/query change or new
payload cache; native keyboard acceptance remains pending.

Desktop follow-up (2026-10-19): metadata paging now keeps a 44px strip while
loading or showing a single page, so invalidated cursors cannot move the list or
preview. Graphics thumbnails fill their tracks rather than shrinking to label
width. The main dialog supports viewport-bounded desktop resizing; secondary
dialogs remain compact. Graphics footer now follows Delete/use in playground
plus browser Close. Healthy recovery chrome and single-page category controls
are hidden; error/unresolved recovery remains available. Saved/Deleted use filled
row icons and a compact count with full accessible keyboard guidance.

The explicit Saved `edit` command refreshes its date atomically, including a
metadata-identical Save when time advances. Receipt replay cannot recapture.
Existing rows are not rewritten, and imported standalone rename/move lifecycle
semantics remain unchanged. Invalid-clock and rollback/replay tests cover both
legacy and catalog stores. No schema, upgrade or migration is introduced.

Rendered checks used a separate disposable product-UI fixture on port 8767, never
the owner's existing review store. Save by Enter, Saved inline edit/Cancel,
single soft deletion and restoration were exercised without any simulated sends.
Payload-free temporary instrumentation found that the native drag starts and
admits its source, but the current driver delivers no final dragover/drop at the
add-category target; dragend hit-testing correctly identifies that button. The
instrumentation was removed. No native drag success, product-side cause or full
desktop-parity closure is claimed. Installed/browser-specific
and screen-reader acceptance remain separate from offline checks.

## Evidence and limits

Reviewed current VestaHome source at 1671875 (UnifiedLibraryWindow/View,
GraphicsLibraryView, AddLibraryCategoryView, SavedLibraryView,
DeletedLibraryView, TemplatesLibraryView and PlaygroundViewModel), the owner's
three screenshots, HA library-panel.js/library-review.js/styles and existing
tests. The Windows application was running elevated: a Graphics screenshot was
readable, but no tab-driving, setting, saved-data or privilege change was attempted.
Firefox automation stopped because that browser's URL-policy enforcement was
unsupported; it was not bypassed. No live HA, keys or board were accessed.

The follow-up implementation was visually exercised in a NEW in-app browser tab
against tools/frontend_review.py, bound only to 127.0.0.1:8765 with synthetic
memory-only state. This is not the owner's Firefox session or hosted Green demo.
At 1280 x 900, the Library measured 960 x 800 across Graphics/Saved/Deleted;
the empty Graphics preview contained all 132 Blank cells. Keyboard and native
pointer drag changed the divider, including 170 to 230 pixels by mouse. Add
category measured 420 x 254.5 pixels, focused its name field, accepted Enter,
selected the new category, rejected a trimmed case-insensitive duplicate without
closing, and returned focus on Cancel. A too-tall secondary modal found during
this check was fixed with content-sized height, separate from the fixed main shell.
These observations establish the tested demo states, not installed HA/browser,
populated catalog, screen-reader or complete cross-browser parity.
The follow-up synthetic browser check also verified removal of More actions,
right-click and Shift+F10 menus, Escape returning focus to the originating row,
category reordering and Cancel on an item's Move to new category. Nothing was
published. Permanent installed geometry/menu cases remain authored but unexecuted.

## Tab-by-tab comparison

| Area | WPF reference | HA permanent implementation | Disconnected demo / result |
| --- | --- | --- | --- |
| Shell and tabs | Stable user-resizable window; Graphics/Templates/Saved left, Deleted far right; AI excluded here | Content-dependent dialog size and fixed sidebar before this pass | Shared library-layout.js now fixes the main viewport-bounded geometry, left-aligns tabs and puts Deleted at the right; secondary dialogs remain compact. WPF manual whole-window resizing is not replicated |
| Graphics empty/selection state | Read-only preview remains present; transfer disabled without compatible selection | clearSelection formerly removed every preview cell | Now paints a complete blank board when unselected; demo no longer hides it. Both retain the preview label; demo now uses the same shared lower-case label |
| Graphics navigation | Compact horizontal carousel, adjacent arrows, selected outline; user and bundled assets coexist | Four-thumbnail paging/navigation, catalog originals/variants, category ordering and exact-identity drag/move exist | Demo remains a simple horizontal collection of user-created synthetic boards, without the bundled catalog. Different data is not evidence that permanent catalog loading is missing. Smooth carousel geometry versus paged navigation remains a presentation gap |
| Graphics colors | Logical palette, random/solid choices and density; controls depend on selected graphic | Catalog variant/color-pattern controls and shared logical generator already exist | The demo lacks these catalog/pattern controls. Do not claim its empty screenshot represents the permanent graphics collection |
| Category rail/divider | Counts, protected Saved last; 130–360 width, default 170; WPF persists width | Fixed 190px rail before this pass | Both HA surfaces now share bounded keyboard/mouse resizing, default 170, and a bottom add-category entry. Width is component-local, retained while that component lives, not durable across reload/restart |
| Add category | Compact modal, name focus, Cancel/Add, Enter, duplicate validation; selects created category; drag-to-new-category is separate | Persistent name field/button and supplementary move/order controls before this pass | Both now use a compact modal, clear on close, select the created identity and retain established validation. Permanent creation still uses existing receipts/worker transactions; uncertain replies reconcile the original request, not a new mutation. Owner-approved follow-up removes More actions: supplementary move/order commands are in context menus, and add category is also the explicit drag-to-new-category entry |
| Saved rows | Name/date/category, compact inline Edit/Delete/use in playground, inline name/category editing; extended selection, keyboard navigation and hover preview | Those workflows already exist, including bounded page selection, exact revision reads, type-ahead, hover and bulk actions | Demo uses thumbnails and one selected item, with no equivalent row-edit/date/hover/extended-selection UI. Those are demo gaps, not missing permanent backend features. This pass does not reimplement them |
| Saved scope/layout | Flat full-width list for current board family; no Graphics category sidebar | Category sidebar across tabs before this pass | Owner-approved follow-up makes Saved/Deleted full-width without the category sidebar/divider. Permanent filtering/paging is retained under Browse categories in the content area; it returns to the Graphics rail on tab change. This optional navigation remains an HA addition. Large always-present detail preview is hidden outside Graphics; existing permanent hover preview remains |
| Deleted | Flat metadata rows with type/date, inline recovery/permanent delete, multi-select footer and Restore all bundled; no transfer/publish side effect | Existing metadata rows, exact-set recovery/purge, bounded selection, bundled restore, receipts and collision-safe naming | Demo exposes only simple single-item recovery/purge controls. It cannot validate durable recovery, receipt expiry or restart. Permanent category filtering/paging differs from WPF; keep destructive confirmation and original-request safety intact |
| Templates (non-AI) | Dedicated preset list, parameter editing, rendered preview, apply/delete/recovery | No Templates tab; backend template/VBML compilers do not constitute that UX | A real gap, but the owner deferred HA Advanced Workbench/template-source/data editors. Do not add an empty tab or silently resume deferred editors. Decide a bounded preset/parameter interface separately before implementing |
| Close/reopen and transfer | Clears transient workflows; explicit use in playground is one undoable change, closes Library, never publishes | Existing lifecycle/draft/session fences and exact point reads remain | This pass preserves those boundaries. Demo data remains memory-only and page reload discards it; that is explicitly labelled, not permanent-storage behavior |

## Implemented boundary versus remaining work

This pass implements the four owner-reported issues in both HA surfaces: empty
Graphics preview, stable main size, adjustable divider and modal Add category.
Category names and counts are separate fields on both surfaces: names align
left, counts align right with tabular digits, and long names wrap without
pushing the count outside the row. The demo no longer centers a combined
name-and-count string.
No schema, catalog identity, persistence/retention, deletion semantics or WPF
runtime code changes are made by this presentation pass. The latest static
module graph initially gained library-layout.js; the later replacement above
removes the retired scheduling module from future static graphs. Older prepared
packages/backups remain unchanged and identifiable.

Follow-up also implements the permanent Saved/Deleted flat-list shell and moves
ancillary organization actions into context menus. The next HA-003 presentation
work now belongs in the product's carousel/remaining parity listed above. Retain
category/ordering access and bounded paging while doing so. Native rendered HA
checks remain necessary; offline DOM doubles do not establish focus/geometry.
Templates need an explicit non-Workbench scope decision, not AI enablement.
Durable sidebar-width preference is separate from the current session-only control.
