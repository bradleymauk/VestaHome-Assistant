# HA-003 frontend implementation and validation boundary

The first dependency-free ES-module frontend lives entirely under
`custom_components/vestahome/frontend/`. It is not the historical design fragment.
It consumes the authenticated logical commands; it never receives board keys,
origins or native character codes. It does not use external scripts, npm packages,
browser storage, telemetry, source-text/VBML editors or implicit publishing.

## Packaging and access

When HA's frontend is configured, the integration registers code-only static assets
at `/vestahome-static` and an administrator-only `/vestahome` sidebar workspace.
Headless setup does not start HTTP/frontend. The panel remains registered for the
integration's process lifetime, even with no loaded boards; entry unload detaches
streams and disables sending. Static JavaScript contains no private data and is
not itself an authentication boundary. Every data/action command still requires HA
administrator authentication. Browser/HA debug logging caveats in ARCHITECTURE.md apply.

The module also defines `custom:vestahome-board-card`. Dashboard configuration is
explicit, not an automatic edit of the user's dashboard/resource storage. In a
separately authorized disposable installation, add this module resource:

```yaml
url: /vestahome-static/index.js
type: module
```

Then add a card with the selected integration config-entry ID (not device ID,
hostname or key), obtainable from the integration's authenticated capabilities
response or HA config-entry UI:

```yaml
type: custom:vestahome-board-card
entry_id: YOUR_CONFIG_ENTRY_ID
finish: Black
```

`finish` is an optional local visual Black/White choice, not discovered hardware
metadata. Workspace has a transient Board finish selector with the same meaning.
Screen color tiles are visual approximations, not firmware color facts.
Compose opens `/vestahome?entry_id=...`; the compact card is read-only.
Reload the browser after updating frontend source; no HACS publication is implied.

## Direct board typing

Shared command-bar wording and case come from generated `shared-labels.js`:
Publish, now, schedule, Alignment, Transitions, Step size, Step delay (ms),
Preview transition and Stop / reset. `tools/import_contracts.py` authenticates a
small literal-only subset of WPF AppText at the lock's committed revision and
generates the module; offline checks reject drift. WPF remains the label owner.
Updating WPF does not silently change an installed HA frontend: explicitly review
and import a new pinned revision, validate and redeploy. HA-specific statuses,
accessibility explanations and demo warnings stay separately owned. No .NET or
neighboring-checkout dependency exists at runtime. Demo packaging versions and
includes this module alongside the existing files. The permanent Library modules
expand newly built review bundles to eleven static files; prior eight-file update
approval does not authorize replacing the expanded package on HA Green.
The same pinned allowlist now supplies Clear, Library, save, Settings and the
schedules/history action's accessible name. Do not hand-edit generated labels or
import uncommitted WPF edits.

The desktop command bar follows WPF placement: Clear/Library on the left;
Alignment, Transitions and Publish in the center; schedules/history, save and
Settings in one vertical icon rail on the right. Library/save do not also appear
in the Preview heading. Shared CSS Grid/subgrid tracks own headings, field labels,
actual controls and action bottoms, not independent flex wrappers. The transition
Type control and both equal-width number controls start together. Preview
transition occupies only the space below Step size/Delay, not a full-width footer.
Its button uses the theme divider border and secondary background, matching the
other secondary commands without changing its shared action track or focus ring.
The local Preview transition player stretches its simulation timeline by three
for readability. Logical recipes, accepted virtual Current interpolation and
publication parameters are unchanged; this is not a physical motor-speed claim.
The dropdown spans the input and Preview rows; its bottom matches Preview and the
shorter inline Publish button. Shared grid tracks own these bottoms, rather than
independent height/margin adjustments. Publish occupies only the 44-pixel bottom
action track, with now/schedule directly above in the input track; this avoids
inflating the shared label track. Wrapped Publish is also 44 pixels high. Numeric
values are right-aligned. The expanded transition menu is at least the closed
picker width and otherwise 360 pixels, capped by viewport space, so graphic-left
descriptions need not wrap into a narrow column. Explicit 32-by-26-pixel up/down buttons
replace tiny browser-native spinners, with Increase/Decrease accessible names,
keyboard activation and the same min/max/whole-number rules. Classic disables
both inputs and their steppers. Alignment width includes its divider and
all three 44-pixel controls. Narrow desktop layouts move Publish below explicitly,
without horizontal overflow or overlapping the right rail.

Clear changes only the draft as one undoable edit. Installed Library/save now open
the permanent Library panel. Schedules/history remain visibly disabled with an
explanation; they are not fake successful actions. Settings links
to HA's VestaHome integration configuration. The synthetic review reuses those
same Library/save slots and the right-hand schedules icon for its existing
memory-only dialogs, not extra heading/Publish-footer buttons. Its Settings link
is disabled because the disconnected demo has no HA configuration owner.
Browser geometry checks compare visible summary/control edges, equal tuning
widths, stepper target dimensions, action bottoms and
rail rectangles at 1280/1024/800 desktop widths, not just wrapper coordinates.
Rail icons are inline SVG, so the disconnected static review does not depend on
HA loading its ha-icon component. Icon borders/theme fallbacks keep all actions
visible, including disabled configuration. The closed transition picker shows
graphic/name only; descriptions remain in the open options, matching WPF.
The editable board heading uses the pinned WPF AppText.Playground label
("Playground"), not "Preview". Transition Preview and Library item Preview retain
their separate action/presentation meanings.
The temporary schedule review resolves transition names from the same TRANSITIONS
list as the picker, not raw strategy identifiers. Shared tuning labels, explicit
delay units and wrapping summary segments with 20-pixel horizontal gaps keep the
captured settings readable; no execution or persistence is added.
The schedule dialog keeps Board full width, then Date and time on the left and
Repeat on the right in a shared 2:1 grid row. Very narrow viewports stack these
fields to avoid clipping the native date/time input; mobile control remains deferred.

## Library command client

The private `library-client.js` adapter is mounted by `library-panel.js` in the
workspace. It uses only the independent authenticated Library
command. One bounded local request is admitted with no queue. Save arguments are
cloned/frozen before prepare; revisions/generations/token counters remain decimal
strings. No operation or payload is saved to browser storage or logged. Modal
closure must not discard unresolved tokens: explicit reconciliation checks the
original receipt, and only a pending receipt permits an explicit retry of the
same descriptor/token. Unknown/expired/foreign-token outcomes never create a new
save. Connection replacement fences old replies without forgetting uncertain
execution. It never automatically retries a mutation.

## Permanent Save and Library

Fresh installations create the catalog-backed schema-five Library. Existing
schema-four stores stay user-only, without migration or catalog-name reservation.
The panel follows its fully admitted owner's explicit capability. Status/retry
advertises a content-free `catalog` boolean. The client clears it on connection
replacement and keeps catalog/user page types and continuation scopes distinct.
Legacy responses without the field remain user-only.

Catalog-enabled pages identify immutable originals versus user saves. The same
four-visible-thumbnail limit, independent selection read and generation fence
apply to mixed pages. Save checks reserved bundled names across categories first,
shows the actual captured original/current-replacement board, and requires
explicit Overwrite before submitting the exact review plus captured draft.
Repeated overwrite retains the prior replacement in Deleted. Generic create or
user overwrite cannot bypass that confirmation. Lost replies retain the same
operation token and captured content for explicit reconciliation/retry.

Original Delete/Move/Purge/Restore and drag-to-new-category use dedicated commands
with the captured generation; original names cannot be edited. Mixed ordering
still submits the complete coherent identity permutation. Restoring an original
uses Cancel-first confirmation explaining that an active saved replacement moves
to Deleted. Five Library-session deletion undos retain typed identity/revision
references, never payloads; original undo revalidates visibility/revision/link
and refuses to archive a newer replacement implicitly. Browsing/organization never
publishes or changes the Playground draft.

This catalog branch has offline client/panel tests, not installed HA/browser
evidence. Fresh catalog first-use/reopen has separate disposable SQL/worker tests;
isolated installed-interface verification remains required. The hosted demo remains memory-only. The
user-only behavior below remains supported for existing stores.

The installed workspace mounts the panel independently of selected/healthy board
entries, using shared authenticated naming metadata. The demo explicitly selects
its separate review adapter before assigning hass; it never mounts this panel or
calls permanent commands. `library-names.js` centralizes the admitted trim/UTF-16/
ordinal rules for both frontends; backend validation remains authoritative.

Save uses a compact 320-pixel responsive dialog in both permanent and demo modes,
about one-third of the previous 960-pixel width. Other Library dialogs keep their
existing widths. The combined native date/time picker remains unchanged by owner
choice; its browser-owned calendar/time popup is not app-styled.
Save captures the complete immutable draft/revision, starts with protected Saved,
and stays open on error. Blank names disable Save. Cross-category collision lookup
previews the existing complete board and category; explicit overwrite uses that
identity/revision and preserves its name/category/position. Cancel/Escape before
submission changes nothing. Controls/Escape are disabled during an admitted local
request; detachment/reconnect fences late UI updates without cancelling SQL.
Uncertain outcomes expose Retry Library, Check original outcome and, only after
pending reconciliation, Retry original action. Closing preserves the unresolved
token in the mounted client, not browser storage; fresh-page navigation discards
that transient token and requires inspecting durable content, never automatic
new-token replay. Expired/foreign receipts remain explicit unresolved outcomes.

Library offers a user-only Graphics thumbnail carousel, Saved/Deleted lists,
a category rail/filter with lifecycle counts and one detailed rendered Preview. Item/category pages are 32
summaries; First/Next controls visit larger collections without list-all or append
caches. Graphics displays a four-item window within that page, with explicit
Previous/Next thumbnails controls and a page-relative position label. It is
another view of the same user identities, not a shipped bundled catalog.
The picker retains protected Saved and at most the current page plus one selected
category. Saved/Deleted do not prefetch board contents. Graphics loads only the
visible window sequentially through the existing client/service admission, then
checks the collection generation before rendering any thumbnail. At most four
complete payloads are temporarily retained; there is no payload cache, background
loader, new worker/queue or browser persistence. A stale revision, identity,
lifecycle/category mismatch, generation change or failed/detached read cannot
render a partial batch or leave an old selected destructive target. Refresh is
explicit. Thumbnails use the canonical read-only board renderer, with hidden
decorative cells and an accessible name on each keyboard-focusable item button.
The detailed board remains labeled Preview. Selection fetches/revalidates again,
never trusting a thumbnail payload as a mutation/transfer target.
Selection never edits the draft. `use in playground` revalidates the
selected identity/revision and loads one undoable edit, without publish/readback.
The category sidebar keeps All categories first, the current ordered page, at
most one retained off-page selection and protected Saved last. Counts follow
active Graphics/Saved versus Deleted; All includes Deleted items whose original
category was removed. Saved totals remain available even when Saved is off-page.
Unknown off-page counts show an em dash, never an invented zero. The existing
bounded category picker and First/More navigation remain available in the rail.
Counts are optional metadata on authenticated page_categories reads, canonical
decimal strings from existing indexes in the same SQL snapshot; Save/Move pickers
and ordering scans do not request them. No collection-wide payload/count cache or
background refresh is introduced. Category and item generations must agree before
enabling rail selection; failed/stale reads invalidate counts and selected targets.
Rail selection changes only the Library filter, preserving the editor draft and
returning focus to the selected category after a successful refresh. Close/reset
clears the rail's transient metadata. At narrow widths the sidebar stacks rather
than overflowing. The separate synthetic demo is not a permanent-storage test.
Rename and Move are separate revision-checked actions, not a partial two-command
Apply. Category creation has empty-name prevention and duplicate feedback.

Delete key or Delete archives one selected user item. Up to five deletion undo
references live only while Library remains open; inputs retain native text undo.
Restore reports the actual collision-safe recovered name. Permanent deletion uses
a separate Cancel-first confirmation and retains the backend's minimal marker.
Modal close clears transient selection, messages, input drafts and previews;
connection changes cannot return focus or private content into an obsolete panel.

Category Rename captures the selected identity/revision and preserves references.
Saved cannot be renamed, removed or moved; pickers keep it last. Empty category
removal uses the backend's generation-fenced empty-only command without another
confirmation. Nonempty removal captures revision/generation and offers Cancel
first, Keep items (move active boards to Saved), or Delete items (archive them).
Already-Deleted content is unchanged; group archive is not five single-item undos.
Stale confirmations change nothing and must be reopened. Recovery uses the same
original receipt and refreshes categories before closing the nested modal.

Category and selected-item Up/Down buttons are keyboard accessible. Item ordering
requires an active category, not All/Deleted. Each action gathers only metadata
in coherent 64-summary pages and submits one exact identity permutation with its
captured generation; Saved remains last. The bounded scratch list contains at
most 5000 identities (the existing mutation request budget), never board payloads.
Oversized, stale, duplicate or interrupted scans never submit a partial order;
this is not a Library capacity cap. Item selection revisions are checked before
reordering. No-op edge movement performs no mutation. Normal lists still retain
only their current 32-summary page.

Desktop drag now reorders visible user items within an explicitly selected active
category and categories within the rail. Pointer position chooses before/after;
the final command still includes the full metadata-only category permutation,
not just the current page/window. Saved cannot be dragged or placed before other
categories. All/Deleted are not implicit item-order scopes. Dropping a user item
on another category explicitly moves it while retaining rank. Dropping on Move
to new category opens a naming dialog; Cancel changes nothing, and Apply uses
one atomic category-create/item-move receipt, not two partial successes. The same
button is keyboard accessible for a selected item; existing Move and Up/Down
remain available. No optimistic DOM order, implicit publish or draft edit occurs.
External drops, stale source/target revisions or generations, unresolved actions
and oversized complete orders are rejected. New work, modal close, view changes,
disconnect and drag end clear transient drag state/indicators. Isolated browser
cases are present but remain unexecuted while hosted verification is deferred.
The disconnected review adapter now demonstrates the same user drag gestures in
Graphics: item/category ordering, existing-category drops and a Cancel-first
new-category naming dialog. Keyboard movement controls remain available. Its
small in-memory model reuses the insertion helper but is not the SQL owner or
an oracle for permanent receipts/rollback. All demo records still vanish on reload;
no bundled catalog or permanent storage is implied by these visual interactions.

Bundled catalog first-use/host admission and installed checks remain follow-ups
(see LIBRARY_CATALOG_ADMISSION.md); neither UI branch claims complete Windows parity.
No Library invalidation stream or automatic background refresh is added: stale
pages/revisions require explicit Refresh/First. No search/mobile/sync/scheduling
execution/History/AI feature is added. Isolated browser tests cover persistence
across page reload, cross-category overwrite, load undo, delete/restore/name reuse,
purge/reload, category rename/protection/removal/dispositions, stale group
confirmation, category-name reuse recovery, ordering across pages/reload,
lost reply reconciliation, paging/five undos, visible-only thumbnail reads,
cross-window navigation, changed-generation batch rejection, no-board use, focus,
Cancel/Escape and bounds at normal/minimum desktop sizes. These are not installed
Green, actual clipboard/screen-reader or filesystem-power-loss evidence.

### WPF desktop Library interaction alignment

Use the current WPF UX as the close layout/gesture/wording reference, not merely
functional inspiration. Retain HA-native configuration and browser-required
differences explicitly rather than silently inventing a different workflow.
The existing pinned AppText snapshots now also generate the menu Edit/Delete,
Category name, use in playground and lowercase preview labels. No source revision,
contract bytes or logical behavior changed to admit these additional literals.

The active carousel/item context menu contains only Delete, matching WPF.
Right-click first selects/revalidates that item and renders its own Preview;
it cannot delete a previously selected neighbor. Category menus contain Edit and
Delete and target the invoked category without silently changing the active
filter. Saved and All have no application menu, nor does the Deleted view.
Shift+F10/the context-menu key opens the same menu; arrows/Home/End navigate,
native Enter/Space choose, and Escape/Tab/outside click dismiss. The compact themed
popup has no dim backdrop and is bounded to the viewport. Dismissal restores its
still-connected origin; scroll, resize, new work, close and disconnect clear
targets/listeners. No private payload enters the menu state or DataTransfer.

Edit and category double-click open one inline rail editor with selected name,
shared lowercase save and Enter-to-save. The existing category-rename action
uses this same inline path. Escape cancels before admission. Blank names disable
save; duplicate/stale errors retain the draft. An admitted request cannot be
cancelled by Escape. Category rows retain DOM identity through count/selection
refresh so native double-click/focus can survive; the second click does not start
a competing selection read. During that read only its originating category stays
clickable for the native second click, with dragging/actions still blocked. One
bounded edit intent may finish after that read; failure, changed generation/view/
session, close or detach discards it. It is neither a mutation queue nor a retry.
Saving uses the existing expected-revision receipt,
and unknown completion retains the original token for explicit reconciliation.
Saved cannot enter editing. Refresh/close/disconnect discards an unsaved editor.

Every menu action rechecks identity/revision, original ownership, lifecycle,
category, page generation and mounted session before its existing command path.
Category deletion retains its prior empty/nonempty confirmation rules. Item
deletion preserves a valid visible thumbnail window within the refreshed metadata
page and returns focus to a remaining gallery item (or empty gallery), keeping
Delete/Ctrl+Z usable. It does not create a collection cache or prefetch another
window. The existing bounded page navigation is not a claim of WPF's continuous
carousel scrolling parity.

Offline DOM doubles cover routing, captured targets, cancellation, keyboard
ownership, row reuse and window bounds. Installed Chromium/Firefox cases are
authored for the actual popup, focus, inline editing, double-click, undo and
duplicate feedback, but remain unexecuted locally. Those doubles do not prove
native focus/geometry or complete WPF visual parity. The hosted memory-only demo
is unchanged; it does not mount this permanent Library panel.

## Virtual Playground

The owner approved board-free onboarding as Playground, matching WPF's virtual
board concept. Setup offers Playground or a verified physical Flagship connection.
Playground has no address/key fields, provider call, connection entity or polling.
One stable virtual entry per HA installation shares the domain-owned private store;
real boards can be added separately and still require a successful verification
read. Removing/recreating Playground does not erase its Current or saved Library.

Preview is still the independent editable draft. Explicit Publish commits the
complete logical message to the virtual Current board before acknowledging; it
does not create a saved item, History record or scheduled job. Virtual Current
survives entry reload and HA restart through the bounded SQLite singleton.
Refresh reads that local state, never a physical board. Browser reload discards
the component-local draft, not the durable virtual Current. Known rollback keeps
the prior Current; unknown/lost acknowledgement requires explicit Refresh, not
automatic republishing. A cancelled caller cannot release the admitted write;
unload/stop drain the retained task without cancelling SQL or closing the Library.

Authenticated capability/state responses explicitly label the target virtual.
The heading, accessible image name, health and publication messages distinguish
Playground/local persistence from physical observation, delivery and readback.
Existing color, alignment, clipboard, undo and simulated transition-preview
controls remain available. Current now visually interpolates accepted virtual
publications using the same logical timeline and cancellable player as Preview.
Stored Current and Copy Current always use the complete accepted snapshot, never
an intermediate frame or unsent draft. One separate visual owner/timer keeps
status updates and editing from restarting the plan; a newer target begins at
the last rendered frame. Initial load/reconnect, target/finish replacement and
reduced-motion mode show the final accepted board immediately. Detach/unload,
unavailable streams and connection changes cancel/fence old callbacks; media
preference listeners are released on detach/connection replacement. Current marks
itself aria-busy during simulated playback. Physical observations remain immediate.

Virtual snapshots optionally carry a defensive copy of the last committed
publication's existing transition options. This bounded in-memory hint is
paired with accepted Current, not emitted for a pending/failed commit, not stored
or synced, and cleared by startup/explicit Refresh. Missing hints use Classic.
Existing API options beyond the UI simulation budget still show the entire
accepted target without playback; they are not clipped or rejected as board data.
Timing remains simulated, not firmware/motor evidence. Scheduling and
History remain deferred. The static hosted demo is still memory-only: none of
these changes installs a private store/integration on the owner's Green.

## Synthetic Library and scheduling review

The synthetic review alone imports schedule-review.js for a temporary scheduling
UX: Now/Schedule, captured board/transition preview, explicit target, future local
date/time, Once/Daily/Weekly recurrence, visible demo scheduler zone, and editable/
deletable memory-only drafts. No timers, background tasks, storage, HA commands,
retry or scheduled send exist. A draft acknowledgement says only that the demo
retained it in memory; reload clears it. DST/quiet-hours/durable execution remain
unimplemented and are stated in the dialog. The installed workspace's Schedule
action remains disabled, with an explanation, until an admitted backend exists.
This UI request does not resume schedule sync, failover or live execution.

The synthetic review alone imports library-review.js for temporary Save/Library
dialogs. Installed index.js does not import or mount it. These prototype actions
create no browser/HA durable storage, issue no Library/device API calls and retain
no data across reload. They demonstrate category selection, duplicate review,
recoverable overwrite, Deleted/Restore, five session deletion undos and an explicit
one-step-undoable transfer into the workspace draft. Naming checks independently
consume the frozen shared rules. Category rename/delete/reordering, catalog data,
durability, receipts/authenticated Library commands and full lifecycle parity
remain implementation gates in LIBRARY_DESIGN.md; no production Library is claimed.

Current appears above the editable Preview on desktop/mobile. Current always
means the last complete read and is retained/marked stale across read failure or
connection loss. Send/acknowledgement never overwrites it. A preview begins blank;
it is not implicitly copied from private observed content.

- Click a cell to select it. A native text-capture control overlays the board;
  there is no separate message editor or auxiliary Row/Column/Type/Copy Preview/
  Undo/Redo control row. Arrow keys navigate; Home/End select the first/last bit.
  Selected-cell descriptions remain screen-reader accessible, not visually shown.
- Characters overwrite the selected cell and advance, wrapping at row edges. The
  end-of-board sentinel rejects additional typing rather than overwriting cell 132.
  Arrow keys navigate; Enter selects the next row and fails at the bottom edge.
  Backspace erases the previous cell; Delete erases the selected cell.
- Backend-generated typing metadata reuses the public Python glyph parser. The
  initial direct editor rejects unsupported characters visibly. It never expands
  case mappings into multiple cells, substitutes native codes or silently clips.
- Paste is atomic. CR/CRLF normalize to newline and tabs to spaces. A newline
  starts at column one of the next row; insufficient rows/cells reject the whole
  operation. Leading/trailing spaces are actual editable cells, not trimmed.
- Undo/redo retain at most 50 complete snapshots. New editing discards redo.
  Composition events defer native input consumption until committed; real IME
  and touchscreen-keyboard validation remain required before release.
  Detaching the workspace cancels its uncommitted capture/composition state while
  retaining the committed in-memory draft if that same component is reattached.
- Keyboard-focused buttons, selectors and links use a shared visible HA-primary-
  colored outline. The board capture uses its containing preview outline, because
  the native text-capture control itself is visually transparent.
- Drafts exist only in the current component's memory. Target changes retain the
  visible draft with an explicit target-change notice. Refresh does not edit it.
  Page reload/navigation may discard drafts; durable/multi-target draft storage
  is not introduced by this slice.

The Preview copy shortcut exports the selected rectangle; Copy Current exports an immutable snapshot of the
last observed content, including retained stale content, never a send result.
Current copy is disabled when no observation exists. Plain text preserves all
six 22-character rows; non-text/color tiles become spaces and cannot round-trip
as graphics. Explicit button clicks attempt clipboard write only in a supported
secure context. Denied/unavailable access (including ordinary HTTP) opens a native
modal with selected read-only text for Ctrl+C/Command+C, not a false success.
Close/Escape clears the temporary text and restores the initiating control's
focus when possible; detach clears it and fences late clipboard replies. No
clipboard read, network action, source logging, selection/cut mode or automatic
copy occurs. Full-width rows followed by newlines paste without skipping a row;
overflow/unsupported input still rejects atomically. Mobile control is deferred.

Browser API reference: https://developer.mozilla.org/en-US/docs/Web/API/Clipboard/writeText

With one bit selected, native Ctrl+C/Command+C exports a 1x1 logical rectangle
through the copy event's write-only channel. Multiple bits export the selected
rectangle in the same canonical logical JSON, preserving colors and blanks. Ctrl+V
accepts text or this bounded rectangle, without programmatic clipboard reads or cut.
Copy Current retains its HTTP fallback; Preview uses the
same fallback if a native copy event lacks a writable data channel. Closing that
fallback returns focus to the board. Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z retain history
without visible Undo/Redo buttons.

Desktop drag, Shift-click and Shift-arrows extend a rectangular selection. Ctrl+A
selects all 132 bits; Escape collapses to the active bit. Pointer capture owns a
drag until release/cancellation; detach clears the active drag. Color, Delete and
single-character typing fill the selection in one undo step. Undo/redo restore
the previous content, anchor and caret. Multi-character text starts at selection
top-left and retains atomic typing rules; alignment still moves the entire board,
not just the selected rectangle.

Rectangle copy uses the existing Windows `version/rows/columns/bits` JSON shape
with logical names, never native codes. Paste validates geometry, exact vocabulary,
field allowlist and canonical JSON spelling before changing content. Canonical
form rejects duplicate members; pretty-printed/escaped alternative spellings are
not admitted by this clipboard-only parser. Up to 8192 characters and 132 cells
are allowed; overflow rejects atomically. Rectangles paste from selection top-left
and become the new selection. This is not a new storage/sync wire protocol.

Desktop right-click selects the bit under the pointer and opens a color palette
with the eight existing colors plus Blank. Shift+F10/the context-menu key opens
it for the current caret; arrows/Home/End navigate choices. Right-click within an
existing rectangle preserves that selection. A choice changes the selected bits,
retains the caret and creates one undo step; choosing their existing value
is a no-op. Escape/Cancel changes no content and returns focus to typing. It does
not change Current or publish. Mobile gestures remain deferred.

The transition disclosure replaces the plain native selector with seven themed
choices, descriptions and static 6x11 illustrations matching Windows' ordering
visuals. Keyboard Enter/Space opens it, Tab/arrows navigate, Enter selects, Escape
closes and restores the trigger. Classic is initially selected and omits all
provider transition overrides; it is not a new strategy string. Other choices
expose integer step size and delay, with semantic size maxima matching Windows
(6 row, 27 diagonal, 132 random, 22 otherwise) and a product delay range 0–10000 ms.
These are product bounds, not claimed firmware maxima. Zero delay is omitted for
device default. Classic disables tuning. Invalid/empty/fractional settings block
Send/preview with a visible error; non-integer keystrokes/paste are prevented.
The complete message/target/options snapshot binds before the awaited send.

Preview transition is a local cancellable forward-flap simulation from observed
Current (Blank if unavailable) to the immutable draft snapshot. It uses canonical
Python logical flap-order metadata, not API code order, and the existing shared
activation recipes. Blank/Filled aliases follow the selected finish. The visual
flap interval is 18 ms; omitted group delay uses Windows' 75 ms preview default.
Classic activates all bits together. Neither default represents measured hardware
timing. Preview owns at most one timer; Stop, editing, target/connection-object or
finish changes and detach invalidate/clear it. Late callbacks are fenced, late
frames catch up without accumulating timers, and completion restores the editable
draft. It never changes draft/history, observed Current or sends any command.

Protocol source rechecked 2026-10-16 (documentation only):
https://docs.vestaboard.com/docs/local-api/endpoints/

Six desktop alignment buttons move the entire draft's occupied bounding rectangle
left/center/right or top/middle/bottom, matching Windows' logical alignment helper.
Only Blank is unoccupied: color tiles (including Black/White), internal gaps and
relative row positions are preserved. The other axis is unchanged; odd centering
padding favors top/left. Each changed alignment is one undo step, with no content
history entry for no-ops. The caret resets to the first bit as in Windows. This is
not per-line text reformatting, selection alignment or publication.

## Send and lifecycle

Current/read health and delivery notices use atomic polite status regions. The
Current image is described by its read-health region; the editor is described by
its selected cell/row/column. Unchanged status text nodes are retained so unrelated
draft updates do not repeatedly announce the same connection/read outcome.
If Refresh, Send or target selection disables its own focused control, focus moves
to Reconnect. Editor history shortcuts keep focus on the board; no history-button
focus recovery is required. Later replies never restore focus over a user's newer choice;
connection loss while typing leaves the editor and unsent draft intact.

The isolated browser suite includes accessible-name/status relationships, focused
Refresh admission, authenticated target changes, connection-loss/reconnect and unchanged live-text-node checks
at desktop/mobile widths. An explicitly accessible synthetic custom-theme palette
checks 4.5:1 text/help/error/action contrast and inherited focus tokens. This is not
certification of arbitrary user theme colors, actual screen-reader speech, a native
mobile keyboard, or a complete custom-theme-selection/browser matrix.

Additional installed-browser tests configure two named mode-aware themes through
the disposable HA frontend configuration. Selection and reset use the installed
HA object's authenticated `frontend.set_theme` service, with theme definitions
verified through `frontend/get_themes`; they do not inject CSS tokens or replace
the HA object. Light/dark and desktop/390px cases check live propagation, computed
text/help/error/action contrast, editor focus, retained draft/undo and unchanged
Current/physical finish without publishing. Dashboard cases exercise the same
theme through the actual HA card and Compose navigation. TODO.md owns execution
evidence. This covers backend-preferred theme selection, not profile-settings UI,
arbitrary third-party themes, native mobile/IME or additional browser engines.

Profile UI cases additionally use HA's actual theme picker and Light/Dark radio
controls at desktop/390px widths, navigate back to VestaHome and reload to check
theme preference retention. Selection/reset uses visible controls, not synthetic
theme events or CSS writes. HA's own preference storage is confined to this
disposable synthetic user/browser context. Page navigation/reload still discards
component-local drafts by contract; theme persistence is not draft persistence.
Current and explicit-send boundaries remain asserted. TODO.md owns passing evidence.

The isolated browser fixture now requires the same cases on reviewed Chromium and
Firefox engines, including profile UI. Both use temporary contexts, synthetic HA
auth and fake board I/O. No default or locally installed browser is used and no
engine failures are skipped. Additional Safari/WebKit and native-device evidence
remain distinct; Linux Firefox automation is not a claim about iOS Safari.

WEBKIT_VALIDATION_PLAN.md owns the assessed third-engine admission sequence and
Apple-device evidence boundary. It recommends an isolated Linux WebKit lane after
artifact/system-library review; it is not an installed engine or Safari result.
That additional-engine work is now deferred by owner; retain the existing two
engines rather than expanding browser infrastructure before a usable preview.
PRIVATE_PREVIEW.md owns the disconnected, board-free demo package and the separate
manual integration installation/removal instructions. The demo is not an HA
config entry or proof of production connectivity; no setup verification is bypassed.

Send binds an immutable complete logical snapshot, explicit target and transition
before awaiting. One local action is admitted at a time; server-side admission
remains authoritative. Sending is disabled before a valid current subscription,
on disconnected/unhealthy read state, during an action or while readback is pending.
Delivery-uncertain state prompts before an explicit new attempt. Reconnect only
resubscribes; it never replays Send. Failure text does not echo upstream exceptions.

Stream/target generations fence old events and late read/send replies. Deferred
unsubscribe functions are released even after component removal or target change;
unsubscribe failures are consumed. Detach removes connection event handlers and
cached Current. A closed stream requires Reconnect; last observed content remains
visibly unavailable until a valid new snapshot arrives. No new polling loop exists.

## Verification and remaining gates

Run both local gates from the repository root:

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate.py
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate_frontend.py
```

Frontend validation requires exact Node `.node-version`, no npm installation.
It checks all shipped JS syntax and uses Node's built-in tests with no skipped,
cancelled or todo tests/warnings. Node permissions deny file writes, child process,
addon/worker capabilities; reviewed preload guards block ordinary socket/DNS/
HTTP/fetch/WebSocket access. Guard regressions are required. These controls are
defense in depth for reviewed tests, not an OS sandbox for arbitrary code.
Python validation still requires its own pinned tools and unchanged no-network gate.

For disconnected browser review only, run `python -B tools/frontend_review.py` with
the pinned private Python. It binds loopback and serves only known source/review
paths; its fake HA object has synthetic boards and counts demo sends without I/O.
Stop that task-owned server after review. It does not load HA or configuration.

Pure JS tests cover atomic editing/overflow, geometry, history, snapshot binding,
stale replies, disconnect/reconnect, duplicate admission and cleanup. HA tests
cover metadata/refresh auth and registration calls with fake HTTP/panel adapters.
Additional HA-001 tests exercise the actual HA static router, packaged module
paths, missing/traversal rejection, panel registry and administrator filtering,
including registration before/after frontend readiness and repeated setup.
These construct a non-listening HTTP application and resolve requests in memory;
they do not start HA's HTTP component or load HA UI assets. Missing-file response
preparation uses only aiohttp's in-memory writer/transport doubles, not sockets.
Hosted execution evidence belongs in TODO.md, not this description of coverage.
Manual browser review covers typing, undo/redo, target changes, no optimistic
Current update, disconnect gating and 360px responsive bounds. That disconnected
review alone is not an end-to-end disposable HA install, a complete screen-reader/
a11y audit, native touch/IME evidence, HA theme/browser matrix or physical-board proof. HA-001 owns
installation validation; remaining HA-003 input/a11y checks must precede release.

Disposable HTTP validation uses the reviewed optional HA frontend-assets wheel
and separate loopback-only harness described below. The original runtime runner
continues to forbid all socket binding; neither gate relaxes its policy.
Actual browser execution uses separately reviewed browser/driver pins and a bounded
isolated runner. No live HA or board key is needed for that work. Never
retrieve a locally stored HA key; live testing requires separate authorization
and a key explicitly supplied by the owner for that task.

The new optional Chromium gate has its own reviewed pins and loopback-only Linux
network namespace; see HA_TEST_ENVIRONMENT.md. It executes the installed HA shell,
dashboard card and workspace against the real authenticated backend, with synthetic
auth and fake board reads/publishes. TODO.md distinguishes authored tests from hosted
passing evidence. Desktop/mobile-width automation is not native mobile IME or an
accessibility certification, and does not close the remaining HA-003 release gates.

Additional installed-interface cases exercise native keyboard navigation, deletion,
Enter/boundary errors, shortcut history, Tab escape and return-to-typing focus at
desktop/390px widths. Synthetic DOM ClipboardEvent/CompositionEvent/InputEvent
sequences test atomic multiline paste, unsupported/overflow rejection and deferred
composition commit without implicit Send or Current changes. These do not read the
system clipboard or prove a particular operating system's native IME sequence.
Inherited synthetic light/dark HA color tokens verify panel/text/action/focus
styling independently from Black/White board finish; custom HA theme selection,
contrast certification and screen-reader output remain separate release checks.

The separate disposable HTTP gate now has a reviewed optional asset installer
and tests for actual HA frontend setup, HTML navigation, shipped module bytes/MIME,
missing assets, real authenticated WebSocket panel/capability/Current commands,
and explicitly configured dashboard resource/card round-trips. Setup must leave
dashboard resources untouched until that explicit synthetic user action.
It uses synthetic auth and fake board reads; execution evidence is in TODO.md.
This does not execute JavaScript in a browser or prove touchscreen/a11y behavior.
See HA_TEST_ENVIRONMENT.md for the independent loopback-only policy. The separate
browser gate above checks rendering; stored card config alone does not
prove the custom element executes successfully.

## Permanent Deleted selection and bulk recovery

Multiple Deleted selection also exposes a trash action before Restore all selected,
matching WPF's action order. It opens an exact named current-page review, focuses
Cancel and warns that saved contents cannot be recovered. Nothing is removed until
explicit confirmation. The frozen 1–64-ID/generation request is atomic; bundled
originals lose their Deleted overlay, not their installed package/reserved name.
Active replacements and unselected items remain unchanged. There is no purge-all
or cross-page implicit selection. Confirmed purges remove only matching entries
from the five-deletion undo stack; stale IDs still cannot resurrect payloads.
Receipt reconciliation reports its original affected count without reading purged
payloads. A later display-refresh failure explicitly says deletion committed and
must not be repeated. No automatic retry, Save/Publish or board request is added.
The authored installed cancel/confirm/reload case remains unexecuted while CI is
deferred; offline DOM checks are not native focus/layout proof.

Deleted supports native-button Ctrl-click toggles and Shift-click ranges on its
current metadata page. Pressed state and a selection-count/instruction status are
explicit. Changing page, category, tab, connection or closing Library discards the
selection; there is no hidden cross-page selection. More than one selection hides
single-item Restore/Purge/Load and shows WPF's shared `restore all selected` label.
The catalog-only `restore all bundled` action takes a separate fixed-original
metadata snapshot across all categories, not just the visible filter/page. It does
not traverse or load the user's whole Deleted collection. An empty snapshot makes
no mutation. Single-item restoration remains available through its existing path.

Both restoration actions open an exact named-item list with Cancel focused. Original
recovery warns that an active replacement may be archived, not erased; user copies
get free recovery names rather than overwriting newer items. The authenticated
command captures immutable ordered IDs and exact generation. One transaction
restores the whole selection or none, processing originals before user copies so
jointly selected linked copies remain restored under unused names. The 64-item
request bound is not a Library capacity limit; current pages contain at most 32
items, and the admitted catalog has thirty originals. The receipt returns an exact
affected count, never an unbounded reference array or board payload.

Unknown replies retain the existing original-descriptor/token reconciliation path;
new actions are blocked and nothing is automatically retried. A committed count
is distinguished from a later refresh failure, with no second restore offered.
Normal completion refreshes metadata and reads at most the captured selection's
current names, one point read at a time. The five single-deletion undos are not
enlarged or populated by bulk recovery. No Save/Publish, browser storage or provider
call is attached. The static demo is unchanged. Complete native WPF extended-list
arrow-key/screen-reader behavior is not established by offline button tests; the
authored installed browser review/cancel/selection/global-scope cases remain a
separate unexecuted gate.

## Permanent catalog color-pattern selection

The Graphics view mirrors WPF's distinction between its Color field pattern and
ordinary artwork. Only the active admitted Color field original displays pattern
controls above the detailed board. The group uses shared WPF Colors/random/solid
labels, eight ordered logical-color swatches, pressed state and larger hover/focus
previews with the color name beneath. Its empty configuration track is retained
for other selections to limit preview movement. Saved/Deleted items and other
artwork do not gain guessed recoloring controls.

The catalog worker's explicit `get_original_variant` point read accepts only
identity and one admitted color. The response contains one complete frozen board,
bounded color metadata and existing overlay identity/revision/lifecycle; it does
not modify SQL, receipts, ordering or original defaults. The client validates
ownership, color order and requested color. The panel rechecks the captured
selection, overlay/category/link and page generation before replacing only its
preview. Use in playground remains explicit and undoable; neither selection nor
loading is a Save or Publish. Use in playground re-reads the selected admitted
color variant, not the original default, and rechecks identity, ownership,
revision, category, replacement link, lifecycle, mounted selection and page
generation before loading. Ordinary user boards retain their separate typed
point-read path.

Random/solid mode and a 0–100% density slider now use the separately imported
`spec/color-pattern.md` contract. Independent Python and browser generators consume
all seventeen shared complete-board cases. Mode/color changes retain the seed;
an actual density change renews it. Random mode hides but retains the solid color.
Controls remain mounted during interaction. These options survive Library
close/reopen within the mounted client, and reset on disconnect/target reset.
Gestures generate only a local preview: no SQL, API request, Save or Publish.
Explicit use in playground re-reads and fences the original's identity, revision,
category, replacement link, lifecycle, palette and generation before regenerating
the captured options as one complete undoable board. Immutable catalog defaults
remain unchanged. No new backend pattern command is introduced.
The memory-only static demo is unchanged. Offline DOM tests do not
prove native tooltip/focus/rendering; the authored installed browser case still
requires separate execution.

Authored installed catalog regressions now include native range Home/End/arrow
keys, unchanged slider node/focus, random/solid occupancy and retained color,
zero backend requests during gestures, cancellation/session retention, exact
generated-board load/undo/redo/save/rename/reload, and unchanged bundled defaults.
Mixed original/user carousel ordering, cross-category moves and confirmed new
categories are checked across reloads. Existing cases cover overwrite/original
recovery and category inline editing. These cases require the reviewed isolated
Linux HA/browser runner; lint/source checks on Windows are not browser evidence.
Desktop category navigation/commands have an independently bounded scroll area.
Revealing the new-category drop target must leave the carousel source in view;
native drag tests assert both bounds rather than synthesizing a successful drop.
Private page cursors retain their server ordering semantics: category positions
start at zero, while item ranks start at one. Both still require canonical bounded
decimal strings and matching collection/generation/scope. The same validation
applies to legacy and catalog pages, including context-menu generation probes.

## Remaining native input and spoken-output checks (HA-003)

Owner scope: mobile/iPhone control is optional bottom-of-backlog work, not a
requirement or desktop acceptance/release gate. The device-specific touch/mobile
steps below are retained only for that optional future work. Desktop keyboard,
IME, focus and screen-reader verification remain applicable. HA AI is deferred
until WPF AI is finished; it is not part of these checks or the Library pilot.

Use a separately approved disposable HA/test-device arrangement, synthetic users
and fake board I/O. A physical phone cannot reach CI's loopback-only namespace;
this checklist does not authorize exposing that runner, opening LAN ports,
installing on the owner's HA or retrieving a locally stored key. Record the
tested commit, OS/browser/device, keyboard/IME and screen-reader versions in the
owning TODO evidence, without tokens, private content or production profiles.

1. Tap first/middle/final cells on a real touchscreen. The native keyboard opens,
   selection targets the tapped cell, and the active row remains usable above the
   keyboard in portrait/landscape. Dismiss/reopen must not publish or lose the draft.
2. Type across a row boundary and the last board cell. No extra input overwrites
   cell 132; arrows, Enter, Backspace and Delete retain their documented rules.
3. Commit and cancel actual native composition. Supported committed characters
   apply once; intermediate/cancelled composition does not edit cells. Unsupported
   committed text reports an error without partial edits or cursor advancement.
4. Paste supported multiline text through the device's real paste UI. Unsupported
   content and edge overflow reject the entire paste. Undo/redo preserve each
   admitted edit and do not change Current or invoke Send.
5. With the real screen reader enabled, identify Current versus editable Preview,
   stale read health, selected row/column and each action's enabled/disabled state.
   Read/connection and delivery outcomes must be announced meaningfully without
   repeating unchanged statuses after unrelated typing. Recorded DOM attributes
   alone do not establish what was actually spoken.
6. Navigate without a pointer: visible focus, arrow/Home/End navigation, picker
   entry/exit and return to typing must work. Failed Refresh/Send and simulated
   connection loss retain the draft and must not leave focus on disabled controls.
7. Exercise profile themes/modes on the actual device. Physical Black/White finish
   stays independent, controls remain legible and touch targets usable. Page
   navigation/reload may discard the component-local draft; changing tokens on the
   mounted workspace must not. No test may publish to a physical board implicitly.

Native Safari/VoiceOver or other supported device combinations require their own
recorded results; Linux browser automation is complementary evidence, not a substitute.

Sources verified 2026-10-16 (documentation only):

- https://contributors.home-assistant.io/frontend/custom-ui/panel/
- https://developers.home-assistant.io/blog/2024/06/18/async_register_static_paths/
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/panel_custom/__init__.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/setup.py
- https://github.com/home-assistant/home-assistant-js-websocket/blob/master/lib/connection.ts
