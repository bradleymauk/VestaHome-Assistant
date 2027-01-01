# Library behavior: first shared naming subset

The Library title bar centers the active product filter, `Flagship` or
`Note`, in the theme's primary text color across all tabs.

On a fresh install, the Flagship and Note Libraries each show a product-sized
[Color Field](graphic-catalog.md) as their sole bundled Board.

Deleted Board browsing uses a bounded row window with verified category
counts. Selected rows carry their restore and purge permissions, and their
exact revisions fence writes and original-outcome recovery. Color Field is
protected and cannot enter Deleted.

## Record name navigation

Saved/Deleted Boards and Rotations accept committed printable name input from a
record or its row actions. Search only the current loaded metadata, using the
Library's ordinal-ignore-case naming behavior. A prefix is bounded to 80 UTF-16
units and expires after one second; a repeated single character cycles matches.
A match replaces selection and becomes the anchor for subsequent Shift navigation.
Never interpret editor, password, composition or modified shortcut input as a
name jump. Pointer/category/tab/scope retirement clears the prefix. Unload/disable
must prevent late text handlers from changing selection. Existing verified append
continuations and permission/receipt owners remain unchanged; name lookup must
not trigger an unbounded category download or retain authority.

## Advanced source work bounds

Advanced source admission is limited to 131,072 UTF-16 code units in WPF and HA
(the existing HA editor's 128-K limit, now explicitly approved for WPF). Reject
oversize input before compilation, Format/Repair or transfer; never truncate or
publish a partial result. WPF retains rejected text for correction and disables
its expensive highlighting; HA insertion/model admission preserves the previous
draft and its history. Oversize formatted output cannot replace the input.
JSON preview/formatting nesting is at most 64, matching the existing .NET parser;
quoted brackets are text, not nesting. Syntax/duplicate/value admission remains
with the real compiler/parser, not the budget scanner.

Each Advanced mode has independent Undo/Redo with at most 25 top-level edit
groups/snapshots, using the existing Playground history capacity. Switching modes
does not apply another mode's source. Format/Repair is one undoable replacement.
View/session retirement releases histories; this is a group-count policy, not a
claim of a fixed heap budget for a preserved rejected buffer. Existing stale-draft
and session fences still protect the single undoable transfer into Playground.

Equivalent Advanced formatting labels (Horizontal, Vertical, Unsupported
characters), the displayed Saved root and Rooms without a floor caption are
common AppText supplied to HA through authenticated text import. The displayed
Saved caption does not rename internal Rotations identities or stored categories.
Absent room icons use mdi:map-marker-outline in both presentations. A configured
HA icon always takes precedence; No room remains an explicit unassignment, not
an invented room or floor. Preserve native registry identity and ordering.

WPF and HA carousel arrows repeat their existing page action while held with the
left pointer button (250-ms initial delay, then 25-ms repeats). Release, capture loss,
disablement or unload stops repeating; keyboard activation keeps its existing
behavior. Repeats do not perform Library reads or modify selection authority.

WPF record-list Up/Down and Shift+Up/Down commit selection immediately, while
coalescing viewport realization and focus onto the latest target after queued
input. Repeated keys advance from the pending target. An unrelated pointer/focus
change, unload, behavior disablement or stale item cancels pending focus. A
deferred focus must preserve the committed extended range even after Shift is
released. Selection permission filtering and commit-time authorization remain
with their existing owners; deferred reveal never starts a read or mutation.

The WPF Library connection-settings notice represents loss of the live
connection, not temporary policy verification. Its presentation waits one second
and is cancelled immediately when the connection returns, avoiding transient
settings-popup flashes. Protected content and write authority still retire
immediately; error details and original-outcome recovery remain available.

HA Rotation draft publication follows the main composer: Now fills the area
occupied by inline date/time and recurrence actions in Schedule mode. Mode
changes retain footer geometry and entered timing. The shared schedule writer
owns authorization, quiet-hours review, receipts and original recovery. Draft,
timing, target and connection changes invalidate admission. Browse-row Schedule
may still open the captured record editor without replacing the current draft.

The Library targets the WPF desktop application and HA in a desktop browser.
The owner excludes mobile use: preserve desktop navigation and validate ordinary
desktop resizing rather than introducing phone-specific layouts. AI remains
outside the current HA parity pass.

Owner refresh update (2026-11-04): WPF and HA refresh collection/status data
automatically on entry and admitted change notifications (or existing polling).
Do not require an always-visible Refresh button for normal use. Place Retry
beside a failed read and keep manual refresh in the relevant screen menu.
This supersedes the earlier footer Refresh placement. Refresh retains dirty
drafts where valid, clears unauthorized captures, and never repeats mutations
or publication; uncertain operations keep their original-result lookup path.
Saved and Deleted expose **Refresh Library** with failed list reads. Enable the
action when the current authority permits a new read. Connection settings and
original-outcome review remain available through their existing recovery controls.
When Library recovery owns the reconnect action, its panel replaces the
ordinary Library connection notice on that surface.

## Advanced source editing

Advanced exposes Text, VBML and Logical JSON. The owner-deferred Template source
and catalog Templates surfaces remain hidden; the existing official VBML examples
remain available, with unsupported board dimensions disabled.
Each mode has its own in-session source. Format and Compact preserve JSON values;
Repair accepts only comments and trailing commas and never guesses missing syntax
or resolves duplicate members. Compilation returns a complete logical board or
validation feedback; overflow never truncates. Use in Playground requires the
current validated source and performs one undoable editor transfer, closes Library,
and never publishes or saves a Library record. Leaving Advanced discards its
unapplied session, editor history and adornments. Late responses and stale native
close events cannot replace or clear a newer session.

Advanced captures Text horizontal/vertical alignment and unsupported-character
policy when it opens (default Center/Center/AutoReplace). WPF captures existing
Playground options; HA's one-shot Playground alignment does not define a persistent
formatting mode. Both expose session-local Text options Left/Center/Right,
Top/Center/Bottom and AutoReplace/Reject. Changing these validates the current
source without modifying the Playground. HELLO defaults to row 3, columns 9-13;
Right/Bottom places it in row 6, columns 18-22. Explicit VBML/JSON placement is
unchanged. A changed originating draft, target/presentation or retired Library
session disables transfer; revalidation cannot renew a stale session. Reopen it
from the current Playground. Successful transfer retains the existing undo owner.

HA reuses its existing Python compilers through an administrator-only, read-only
source-preview command. Compilation stays off the HA event loop, one request per
connection. Disconnect, demotion or principal replacement suppresses late results.
Source, parser text and exception payloads are never logged or stored. The owning
frontend documentation records the bounded request and editor presentation limits.

## Keyboard and record presentation parity

HA tab groups use manual activation: horizontal Left/Right or vertical Up/Down,
plus Home/End, move focus among enabled tabs; Enter/Space invokes the existing
activation handler. Arrow exploration must not switch panels, start reads or
retire drafts. Composition and modified keys stay with their owners.

Record-list navigation works from both the row choice and its action buttons,
while text fields, selects and editable content retain their own keys. Enter in
an eligible Saved metadata form invokes its existing Save once; composition,
repeats, modified keys, busy/retired forms and unresolved originals cannot submit.

Saved Board and Rotation rows use the shared record header in each app. The
desktop header reserves 150 units for category metadata, including 26 for the
privacy badge. WPF Saved and Deleted headers reserve 205 units for this column
in both Board and Rotation rows. The action column reserves its measured width when the controls
are hidden by multi-selection (246 units for 46-unit trash, 46-unit pencil,
138-unit primary, and two 8-unit gaps). Hidden controls cannot receive focus or
input. Category text is ellipsized within its column and cannot extend behind
actions. The shared card uses one separator between rows. Rotation previews
fit within each record, and the occurrence focus ring remains unobscured.
Selected Deleted Board Restore uses the window background and accent border
without requiring hover. The built-in rotation root is displayed as
Saved in navigation, forms, paths and reassignment copy; its persisted name
Rotations and stable identity remain unchanged.


## Protected original and edit actions

In Saved, both WPF and HA provide a pencil for Boards and Rotations that edits
the saved record's name and category directly, without opening the content editor
or navigating to Browse. Single-row actions are trash, pencil, then the existing
primary action (`use in playground` for Boards; `use in editor` for Rotations).
Multiple selection hides these single-item actions. The pencil is the explicit
metadata-edit entry point. WPF uses a bounded content overlay; HA uses the existing
inline form, with accessible field names and Save/Cancel. Escape or deselecting
an edited row cancels its unsaved name/category draft in both products. Replacing
the selection or expanding it to a range also cancels that draft. Category and
inline schedule row editors follow the same cancellation rule. Focus movement
within the editor does not cancel it. A submitted save remains owned by the
existing operation and original-receipt recovery; cancellation must not replay,
abandon or reinterpret an uncertain write.

Save preserves content/definition, identity and protected metadata through the
current edit owners. Existing board Saved-edit date/revision semantics remain;
rotation creation time remains unchanged. Cancel writes nothing. Duplicate names
retain a correctable draft. Changed authority/revision/session cannot redirect an
edit. An uncertain submitted draft is retired and only its original receipt can
be resolved; no replay is introduced.

On first use, Saved has no user-created Boards. The protected Color Field
remains available under Color in both products. An independent copy follows
the ordinary naming, category, publication and lifecycle rules for user
Boards. Carousel Edit opens the selected saved Board's name
editor. Cancel before save discards a Saved draft. Settings category editing likewise shows cancel
before a right-aligned save in fixed action slots so the count does not shift.
The individual `delete` and `overwrite` actions use lowercase in both products.

## Saved and Deleted empty presentation

Saved and Deleted reuse one record-list presentation per client. WPF names its
shared view LibraryRecordsView and its owner LibraryRecordsWorkspaceViewModel;
Assistant uses LibraryRecordRotations and the shared board-row presentation.
Lifecycle actions, dates and permission checks remain mode-specific. A private
record shows a shield badge immediately before its category in the collapsed
header, without a visible Private label. The badge retains an accessible name
and tooltip; expanding a preview does not remove the header badge.

WPF category deletion uses the same remove-category/cancel confirmation for
non-empty board and rotation categories. The board confirmation offers no
delete-all-contents action; removing it reassigns its boards to Saved. Empty
categories retain immediate removal. A connected confirmation captures its scope
and rechecks current authority and revisions before the existing receipt-backed
write; cancellation never prepares a mutation.

Assistant Saved and Deleted use the same author/name/date structure, row insets,
category width, selection/preview layout and scrolling behavior. Only lifecycle
actions and date wording vary. Reserve the privacy icon's 24-pixel category slot
for public and private records alike; the icon never shifts the category text.
Use the same action-slot widths across these lists. Assistant's preferred Library
width is 1175 desktop CSS pixels, clamped within the current viewport.
WPF uses the same preferred logical dimensions, 1175 by 900 DIPs, with a
600-by-600-DIP minimum instead of fixing the minimum height to the preferred
height. HA retains its viewport-bounded preferred and minimum dimensions.

Changing Library tabs must not paint the previous tab's rows in the new layout.
Only tab transitions conceal old rows; verified deferred refreshes retain their
current frame, selection, focus and scroll. Rotation publication mode selects
Publish or Schedule for the primary action; choosing a mode does not execute it.

On entering a Board category in Boards or in the Rotations source carousel,
preview the first visible authorized Board in filtered carousel order.
With no Board, clear source selection and show a blank in the active product's
dimensions. A synthetic Rotation blank requires explicit selection. A late
page or frame must respect a newer choice, scope change or withdrawal of
access. Refreshing the same category preserves a still-valid choice. Preview
alone never applies a frame, adds an occurrence or changes Rotation timing.
This rule is independent of the bulk record lists below.

An accepted change of Rotation destination within the same product and
Library authority keeps the window, tab and compatible draft open. Rebind
the preview and future commands to the accepted destination. A rejected
change keeps the previous destination. Pending originals always belong to
their issuing scope. Retire inaccessible content when authority changes.

Use `no [product] [records] in this category` in an empty category,
`no saved [product] [records]` in the empty Saved collection, and
`no deleted [product] [records]` in the empty Deleted collection. Substitute
`Flagship` or `Note` and `boards` or `rotations`. Display the message centered
horizontally and vertically inside the collection surface, in secondary text,
not beneath it. Show it only for a successfully loaded empty view; loading and
failure feedback must not imply the store is empty. This is presentation only,
not a storage, paging, recovery or synchronization change.

## Bulk deletion presentation

In both WPF and HA, changing record-list pages clears selection, range anchors
and prior-page action targets. Switching Library tabs, Board/Rotation sections,
or categories clears selection and range anchors even when the same record
appears in the destination. Never carry a selection or Shift range into a
different page. This applies to actual page transitions; scrolling or incremental
loading within a continuous list is not a page transition. Verified bulk batching
and original-outcome recovery retain their existing authorization and receipt checks.
WPF holds foreground Library admission through each large selection's verified
write sequence, then releases it before refreshing the visible rows. Rotation
previews use their own admission and verify the current snapshot before display.
When a WPF action queues behind an admitted preview, its handoff reservation
ends with that projection. The action uses its own admission after rechecking
the captured selection and authority. The record category and section stay
fixed while that action is queued so navigation cannot change its target.

Scheduled, Saved and Deleted rows hide individual actions during a multi-selection
while retaining their layout space. Returning to a single selection restores
the row actions. Scheduled exposes only the bulk cancellation action for a
multi-selection; permission and commit checks remain authoritative. Deleted
provides a trash-icon action on every single-selection row, disabled when purge
is not permitted, and a bulk trash action for an eligible multi-selection.

Board-only bulk-deletion actions use `Delete selected boards`, with
`Delete selected boards?` as their confirmation heading. Their explanatory
copy identifies the affected collection and retains irreversibility/recovery
semantics. Mixed template/board actions keep generic item wording so they do
not misrepresent templates as boards. Technical identifiers are unchanged.

## Library row metadata and category editing

Saved timestamps are indented ten presentation units from the name's left edge
(WPF DIPs / HA CSS pixels). Deleted's secondary line uses the actual deletion
date with the same indentation. Its category occupies the same separate column
as Saved. Legacy records without a known deletion time remain undated and sort
after dated records; never substitute a capture time. Saved sorts newest save
first; Deleted sorts most recently deleted first, independently of carousel
order. Equal dates use stable identity order. Archived user boards retain their category name
at deletion even if that category is subsequently renamed or removed. Metadata
list reads must not load board payloads just to render this line.

This order applies to both Boards and Rotations in Saved and Deleted. Connected
and standalone WPF projections use the same recorded capture/creation or deletion
time as HA; carousel positions and alphabetical names are not substitutes. Rotation
summary reads carry dates without hydrating occurrence messages. Undated records
sort last, and equal dates use canonical identity order.

Create the [current Library layout](release-compatibility.md) on first use.
Reopening an existing store verifies its identity and preserves links, receipts,
ordering and Current. Reject unsupported or incomplete storage without converting,
resetting or replacing it. Startup cannot replay pending writes.

Save Board and the inline Saved row share a category dropdown ending with an
orange divider and a centered `add` action styled like Add Board, with no idle
button outline. The action
is not a selectable category and restores the prior selection before opening
category creation. Save Board inputs are indented beneath their labels.
That action opens the existing category-creation modal, whose primary action is
`add`; other Add category launchers retain their contextual wording. Opening or
cancelling category creation retains the unsaved row name/category. A successful
category creation persists the category and selects it only in the draft; the
board does not move or rename until explicit row Save. Stale/conflicting row
changes must not be silently rebased or overwritten. Nothing is published.

Selection-specific commands belong at the right of the Library window footer.
Library action-row trash
buttons use the shared icon width, independent of which tab owns them.
WPF Saved and Deleted show the inline board preview for a single selected row.
An Admin can reorder shared board categories directly on the WPF Boards and
Rotation editor source rails. The confirmed order retains the dragged
category selection. The rail displays the proposed order while verification
runs and uses the authoritative order when the write settles. All categories
and Saved remain pinned. The Saved Boards and Rotations rails remember their
own categories. The first opening of Saved Rotations selects All Rotations.

### Add Library category popup

Boards defines the Add Library category popup for Boards, Rotations, Saved,
drop-to-create, save pickers and Settings. Use a 420-unit desktop card, the
Category name field, inline validation, and right-aligned cancel and add
actions. Show “Category already exists” while typing an existing name,
including capitalization or surrounding-space differences. Keep the dialog
open, disable Add and block Enter until the name changes. A category created by a
concurrent client is still rejected by the authoritative writer. Cancel and
Escape leave the invoking draft and saved records intact.
Enter in the name field invokes the enabled Add action once. A held key or
an input-composition confirmation does not submit the category.

### Saved category drag parity

The Saved pointer preview represents the grabbed board or the first board of
the grabbed rotation, including for a multi-selection. Presentation-only
preview reads retire with the gesture. Add category rejects existing sibling
names using the Library name comparison and keeps the dialog open for
correction. Authoritative category creation and receipt verification still
precede any item move.

In WPF and HA, Saved supports dragging one or multiple selected Boards or
Rotations into another category of the same kind. Dragging a selected member
preserves the current multi-selection; a normal click still replaces it.
Action buttons and editing fields retain their own input. All is a filter,
never a destination. The protected Saved category accepts moves but cannot be
drag-sorted; it remains last. Empty categories remain visible as destinations.

Both Saved expanders support the same category sorting as their Browse rails:
board order follows the authoritative category owner, while rotation order is
the existing computer/browser-local identity preference, never reparenting.
Each expanded section has an `add category` button/drop target fixed below its
scrolling category rows. Clicking creates a category only. Dropping captures the
exact selection, asks for a name, verifies creation, then moves those same
revisions into the verified new destination. Cancel sends no write. An admitted
category remains if the subsequent move cannot proceed.

The gesture is scoped to its original view, section, category, connection and
authority. Before the first move, verify every selected record; subsequent
bounded writes use fresh admission and exact expected revisions/generations.
At most 1,000 loaded identities belong to one gesture. Stop on stale authority,
revision conflict, cancellation or an uncertain receipt; preserve committed
prefixes and the original recovery owner without storing/replaying a suffix.
Pending move rows are hidden. Escape, drag cancellation, navigation, close and
retirement clear gesture marks and unsubmitted category drafts. In WPF, switching
Library tabs after a Saved drop is admitted leaves the batch running with fresh
admission for each write. Preview refresh stays with the active view.
In WPF and HA Deleted, the protected Saved category is last in both the Boards
and Rotations filters and appears only when it contains deleted records.
Moving changes category metadata only, preserving content/definition, identity,
name, privacy and unrelated metadata under the existing write contracts.

For connected Saved moves of two or more items to an existing category, WPF
Debug and HA debug logging record one redacted summary. Measure elapsed
milliseconds from the accepted drop through the first and last verified
receipts and settlement, with requested and verified totals and a settled or
incomplete outcome. Record the first render opportunity for final category
counts when the applicable rail is available. The render value is null when
the counts cannot be observed. It does not measure monitor presentation.
For a matched performance sample, use the same records and start and
destination categories, wait for settlement between runs, and leave the
category rail visible. Use the per-stage WPF timing log and HA's
`?vestahome_timing=1` console markers for prepare, receipt and refresh attribution.

The Library's Graphics navigation and related visible references are now Boards,
preserving existing capitalization; technical preset/command identifiers stay
unchanged. Manage window titles are `VestaHome
Schedule` and `VestaHome Assistant Schedule`. The November 4 refresh update above
supersedes the earlier visible left-footer placement: menu fallback and inline
Retry replace routine Refresh buttons. It is not a navigation tab.
HA Saved selection and keyboard
focus enclose the whole row, while nested editors/actions retain their own input.
Add category uses a dotted drag affordance and dotted outline/filled drop target.
WPF keeps the current category selected after a board drop and returns keyboard
focus to that category when the Add category dialog closes. A board with
pending sync cannot start a drag or be dropped if sync starts mid-gesture.
In connected WPF, dropping a board on Add Category opens the category dialog
when the current user can both create a category and move that board. Confirming
creates and verifies the category first, then moves the same board revision
using the verified destination and current authorization. If the second step
cannot run, the created category remains. An uncertain write uses existing
original recovery and never automatically advances to the move.
The immediate move can reuse the category delta's verified policy when its
lease, policy revision and Library generation are current. The Assistant still
authorizes preparation and commit, and the client verifies the move receipt
and refreshes the Library. An unverified delta uses the normal policy read.
WPF can open the Add Category dialog during brief Library work so the user can
enter a name. Submitting still requires current write authority and resolution
of any pending original. If a category creation leaves an unresolved original,
the Add Category dialog closes so the Library's recovery controls are accessible.
While that connected dialog or its write is active, WPF retains background board
display refresh hints and processes them when the category action ends. Board
target metadata and Library recovery still follow their existing checks.

Connected WPF board moves and saves reserve foreground access to the approved
connection from the live policy check through verified refresh. Admitted work
finishes, and ordinary queued reads wait between write exchanges. If the write
requires user confirmation, WPF releases priority during review and reacquires
it for commit. Receipt verification, pending original recovery, and the
verified full refresh fallback still apply.

An unlinked Saved Board rename and category change commits together. HA updates
the exact SQLite metadata row, preserving the stored frame and tags. It may
return the single changed Board in the verified receipt delta. WPF checks
both permissions and the requested destination, preserves the exact frame
and ownership, and updates the Saved row and category counts. Linked edits
can affect the original and use the verified full refresh. Original lookup
returns the stored outcome even when a delta is unavailable.
The paired Note Saved window uses the same receipt identity and generation
proof for a rename or a combined rename and move. It applies the updated row,
preview and category counts together when the existing window still has a valid boundary. Otherwise it reads the affected
page again under current authority.

Once a second distinct carousel move or soft delete is accepted into the WPF
board or Rotation Browse queue, its workspace keeps new background merge applies
deferred across transaction and notification handoffs. Each item retains its own
fresh authorization, revision checks, original, verified receipt and delta/full
refresh settlement. This is not a batch transaction or a permission cache.
Already admitted work drains normally and original recovery remains available.
The extra scope ends when the queue drains, cannot proceed under its current
authority/review/recovery state, is cancelled/invalidated, or is disposed. A later
dispatch must revalidate the existing captured intent; recovery never resumes
or resends a retired burst.

Switching Library tabs during an admitted Saved Board or Rotation move keeps
the captured batch running while authority, target revisions and receipts remain
valid. WPF retires the old presentation and loads the destination through its
normal read owner. In Saved and Deleted, the Boards and Rotations expanders
and their category rails also accept navigation during the move. HA loads
the latest tab, expander, or category choice between verified receipts on
the same carrier, before admitting the next item. Reopening the source
rebuilds it from verified data.
An active Saved destination shows individually verified moved rows as they
settle. The incremental projection uses committed Board content or a verified
unchanged Rotation definition under the current authority. Keep unresolved
rows out of the destination. Where a verified row projection is unavailable,
the final authorized read supplies it and reconciles the complete list.
Visible Saved category counts continue to advance after verified receipts
when the user changes category. Saved row actions remain disabled during
the batch while ordinary browsing stays available.
HA highlights a requested Board category immediately and can filter a complete
verified All categories window while the new read waits. When that window
cannot answer the request, show loading. The pending projection cannot submit
row actions. Saved and Deleted reads interrupted by a changing peer generation
restart at the first page with bounded backoff and the same authority.
An overlapping background observation can wait for
a foreground projection read under the same cache, lease and policy scope.
The observer rechecks authority and reads only a verified cache entry; a failed
foreground read supplies no result or authority to the observer.

WPF captures the selected board, its revision, and submitted edit values
before waiting for a Library refresh. Rename, category edits, privacy, delete,
restore, and purge recheck the captured target and current authority before
dispatch. If the target changed or access was lost while waiting, the command
reports that the Library changed before the write.

Settings category reordering must display the proposed order immediately in
both Boards and Rotations while persistence is pending, retaining the dragged
row's identity and selection. The board projection is presentation-only and
applies only to its exact captured category baseline; verified metadata replaces
it. Rotation preference order remains provisional until its save succeeds.
Failure removes either preview and restores the current verified/persisted order.
An order preview must not switch a separate Browse category before its rows can
be read; a failed preference save retains that prior Browse selection.
This visual handoff does not change authorization, source records, receipt
verification or recovery and does not require a full Library refresh.

Save Board captures the submitted content, name, category, privacy choice,
and source before waiting. A name lookup uses that submission throughout.
Closing the editor before lookup completes withdraws the submission. Saving a
duplicate name prompts for explicit overwrite of the admitted existing board.
Confirmation applies to the captured board revision and review.

A rotation create or overwrite can return an authorized metadata delta with
its verified receipt. A content overwrite that creates a recovery copy
includes both revisions in the receipt and both rows in the delta. Clients
check collection, generation, policy, identity, revision, category, ownership,
and privacy before adopting the projection. A missing, stale, or unverifiable
projection uses the verified full read. The projection carries metadata only.

## Use in Playground shortcuts

In WPF and HA, left double-clicking an admitted Library carousel board or its
board preview invokes the existing `use in playground` action with the same
eligibility, current-target validation and draft-replacement safeguards. A Saved
board's visible inline preview supports the same shortcut. Deleted boards are
not eligible. Saved board name/metadata/padding double-click invokes the same
primary action; Saved rotation double-click invokes `use in editor`, including
the existing dirty-draft review. It never starts metadata editing. Nested action
buttons, hyperlinks, carousel controls and editors keep their own input behavior.
Stop nested double-click propagation and coalesce an exact pending selection
intent so the click/double-click sequence cannot dispatch twice. Single-click
selection and carousel dragging remain unchanged. HA may wait for the exact
first-click selection read to finish, but must discard the shortcut if its row,
session, view or generation becomes obsolete. Activation never publishes,
schedules, saves, restores or deletes Library content.

While WPF awaits an admitted carousel move in the same workspace, another
exact, currently verified Board preview remains available for local draft use.
The moving Board and queued targets remain blocked. If the move leaves an
unresolved original, the existing recovery guard blocks draft use until the
original is settled.

## Naming scope

HA-003 adopts this bounded naming subset for the user-saved Library design.
Existing Windows behavior is
the compatibility baseline; neither runtime may silently substitute locale rules.

## Naming version 1

`library-naming-v1.json` freezes the trim code points, 80 UTF-16-unit name limit
and one-scalar ordinal-uppercase mappings. A pair contains Unicode scalar values,
not Vestaboard API codes. Well-formed Unicode names are trimmed at both ends;
interior spaces/spelling remain. The resulting name must contain 1–80 UTF-16 code
units. Supplementary characters occupy two units. No NFC/NFKC normalization,
accent folding, locale casing or multi-character expansion occurs.

For comparison, replace each scalar using the frozen mapping or itself and compare
the resulting Unicode strings exactly. Trim-only names fail validation. Empty
names, unpaired surrogate code units and non-string public inputs are rejected
before mutation. Request/resource limits are separate from this name-length rule.
The comparison key is derived/versioned metadata, never the display name.

The mappings were enumerated from invariant Rune uppercase candidates admitted by
StringComparison.OrdinalIgnoreCase, excluding pairs that comparer does not accept.
The .NET contract consumer verifies all Unicode scalars against the actual pinned
runtime, and checks frozen trim points against Char.IsWhiteSpace. A runtime change
that changes this baseline must fail review, not silently rewrite the table.
Python must not substitute str.casefold/upper or SQLite NOCASE for these mappings.

`test-vectors/library-naming-v1.json` contains independently authored expected
normalization, UTF-16 boundaries and comparison outcomes. It includes Turkish I,
long s, sharp s, Greek sigma, Deseret, precomposed/decomposed accents and whitespace
that is deliberately not trimmed. Consumers use the expectations directly.

## Library namespace and mutation requirements

HA board context menus offer only `edit` and `delete` for saved
boards/replacements. Board menus omit Move to new category and Item up/down;
category organization remains separate. Saved rows use the direct name/category form described above. Carousel
name-only Save validates the existing namespace and retains the captured date
and board contents. Cancel/Escape discards that draft; Enter saves it.

Display dates use `MMMM d, yyyy at h:mm tt` (for example, October 25, 2026 at
2:51 PM), in the existing local display zone. History dates use Saved's 10px
indentation beneath their row title. WPF History starts at Library's default
window width; expanding or focusing a row must not shift its icon or title.
Published History row titles show the board name without `Published to `;
existing stored generated labels remain intact. Observed titles retain their
source wording.
Selecting one History entry expands its read-only board preview beneath the
row, using Saved's preview sizing and active board appearance. Multiple
selection or clearing selection collapses the preview; selecting an entry
does not load the Playground or publish it. In WPF Scheduled, selecting a row
also expands its read-only board or rotation preview beneath the row when the
current session can read that content. Timing-only rows never fetch or display
the private content. HA History omits the selection
instruction, preview caption and selection-count caption. Selected and focused
HA board rows enclose their action buttons within the whole-row treatment;
scrollable lists reserve balanced horizontal space for the scrollbar.
A carousel scrollbar owns its thumb, track and arrow gestures. Using the
scrollbar leaves row selection and item drag admission alone.
In WPF Saved and Deleted, Ctrl+A selects eligible Boards or Rotations in the
current category after all matching pages have been verified. Connected Board selection
loads metadata in bounded pages and uses the same cap for Flagship and Note.
Apply the selection only if its original scope, selection and keyboard focus
still match. A cold catalog can hand off to a verified editing snapshot for
the exact same generation and authority.
Ctrl+A selects eligible records in multi-select Library, Scheduled and History
lists. Text inputs and single-select lists retain their native behavior.
A loaded rotation with zero board entries displays `no boards included`
centered in the carousel space.
HA Saved Board pencil and Rotations Browse copy actions use selected-row
contrast without requiring hover and return to their idle styling on deselection.
HA Deleted Boards uses the primary style for Restore.
Collapsed Saved and Deleted board rows show privacy, synchronization and
category name in that order. Keep the badges and category out of the action
column. WPF reserves three additional logical pixels after the synchronization
badge. Wrap the name to two lines, then use an ellipsis. The tooltip shows the
full name.
During a WPF Saved category move, row actions keep their reserved space and
stay disabled through verified settlement. The record viewport remains
scrollable and category navigation remains available. Board categories filter
the verified projection immediately. A newly selected rotation category loads
after the admitted move settles. In HA, Up and Down can still select loaded
Saved and Deleted rows. Returning to Saved keeps the captured moving rows
hidden. Valid moves retain the reviewed scope, and uncertainty stops the batch
and exposes recovery for the original operation.
Connected WPF Saved moves release foreground Library admission between items.
Each committed delta is verified against fresh authority. Intermediate verified
deltas can stay in memory. The final move and full-download fallback persist
the verified projection through the normal cache owner.
For HA Saved moves without a separate confirmation, the prepared reservation
binds the reviewed policy revision as well as the collection and generation.
The transaction rechecks the reservation's policy, item revision and authorization
before executing. This permits one fewer client policy read per item while
retaining receipt verification and original-only recovery.
Saved category drops update the source and destination counts as each move is
verified, before preview hydration or the final catalog repaint. Failed or
uncertain moves do not increase the destination count.
This applies to Board and Rotation drops started by either HA or WPF. Both
clients keep Library tabs, expanders, and category navigation usable during the
move. A newly opened view shows its verified categories, counts, and rows as
soon as they are available. Preview hydration follows independently. A
pending preview cannot block navigation, row paint, or the next move receipt.
When the same authority and row revision still apply, retain the verified
preview while refreshing. An overtaken read must retry under the current
navigation scope without a whole-view blank, a manual Refresh Library prompt,
or a connection-state change. Authority loss, true disconnection, and an
uncertain write still take their normal recovery paths.

While a bulk move owns foreground admission, clients may fill a bounded
visible Rotation page progressively. Each preview read binds the current
policy and the exact Rotation revision in one server transaction. An unrelated
Board write does not invalidate that proof. Clients discard replies for retired
navigation or replaced rows. A preview reply authorizes display. Actions still
require the current collection and the usual write and receipt proofs.

In WPF Saved and Deleted, the Library scroll viewport retains a next-page
request while the current metadata projection is pending. Switching tabs,
changing categories, or scrolling away retires that request. When the verified
projection is ready, its category count determines whether to extend the
visible window. A pending preview does not delay that extension.

HA Rotation browsing reads its category and row metadata together in a bounded
Library observation. Oversized results continue with ordinary checked cursors.
The browse request can retry or retire independently of tab navigation. An
overtaken Rotation cursor is a retryable stale page.

During Rotation category moves, opening a Board view can publish counts,
rows and previews from an authorized Board snapshot. Saved and Deleted Board
expanders use the same read boundary as the main Boards view. Rotation
receipts do not change Board category membership. The client still requires
current authority and an exact target proof for any Board change.

One verified Library update feeds the view projections. HA can share an
active Rotation metadata snapshot and its in-flight request between the main
Rotations view and Saved Rotations when collection, policy, session and
generation match. Deleted admission remains separately scoped. A move
receipt is recorded once and can be projected onto an older compatible
view. A snapshot that already includes it cannot count it again. WPF's
connected Board views use the shared authorized Board membership, and
connected Saved counts are derived from the verified Board or Rotation
snapshot after each receipt. Each view owns its filters, selection, scroll
position, and bounded preview loading. Browse metadata does not grant
permission to change an item.
Deleted uses the Saved row's name, indented date and category placement. Its
second line is `deleted: ` followed by the local deletion date/time (empty when
no deletion timestamp is known). Saved and Settings category editors give cancel a contrasting surface
and visible border, with sufficient action width to show its complete label.
WPF category dropdown add rows use the board dropdown's orange divider,
centered orange link text and transparent idle surface. The add action is a
footer outside the scrollable category items.

Category name editors save on Enter. In a manageable Library category rail,
Edit in the context menu opens the row's inline rename editor. The Boards rail
also supports a left double-click to rename. The context menu offers Edit and
Delete for eligible rows. Ordering
continues to use the surface's existing ordering gestures. Settings category
rows also enter edit mode on double-click. A rejected duplicate keeps the draft open and gives its name
field a red border and red focus treatment. Save Board and Add Library category
use the same field error treatment. Typing clears the stale field error. HA
Saved editors omit visible Name/Category headers while retaining accessible names.

`library-identities-v1.json` admits only the protected Saved category identity
from the existing candidate registry. It does not adopt the other catalog IDs,
sync revisions, collection epochs or protocol envelopes. New user categories and
saved items use nonempty canonical lowercase UUIDs independent of their names.

Active saved-board names share one namespace across all categories for each
device family. A category move cannot evade a name collision. Configured physical
board names have a separate owner and do not participate. New/renamed categories
share a collection-wide namespace, including protected Saved and admitted catalog
categories. Stable identities, not display names, own record/category references.

Duplicate Save requires explicit preview and confirmation of the existing ID and
revision; it never picks an arbitrary match. Overwrite retains the target identity,
category and order while atomically retaining the prior complete payload as a new
recoverable Deleted record. Rename rejects collisions. Recovery preserves the
restored ID and allocates an unused bounded ` (restored N)` suffix when necessary,
without overwriting the newer item or splitting a Unicode character.

Automatic local-to-shared merging follows `connected-local-merge.md` instead of
the manual duplicate-Save confirmation flow: colliding incoming boards receive
an author suffix and, if necessary, an automatic numeric suffix. Preserve the
existing shared record and require no merge interaction. This does not change
explicit Save/overwrite confirmation or the separate restored-name policy.

`test-vectors/library-recovery-v1.json` admits recovery-name allocation independently
of storage and transport. Each name/expected value is an ordered array of
`[text, repetitionCount]` parts, concatenated without separators. Each occupied
entry uses the same notation. This keeps UTF-16 boundary cases countable without
deriving expected names from implementation. Compare against active names across
categories for the same device family, and select the first available positive
suffix; gaps are reused. Shorten the base by Unicode scalar boundary, not by
grapheme cluster; preserve complete scalars even when the result uses 79 rather
than all 80 units. A free original name is trimmed but receives no suffix.
Allocation must be rechecked atomically by the eventual persistent command owner.
These cases do not establish durable transaction or catalog-replacement parity.

`library-lifecycle.md` admits the user-only category/recovery/local-order reference
semantics and identifies the current HA-only trace consumer. It does not claim
complete Windows category parity or freeze transport/storage fields.

The exact lifecycle/command schema, catalog replacement links and identity registry
are still separate admission work. This naming subset does not adopt or extend
the unfinished content-sync schemas. No Library operation may read/send a device,
execute a template or publish as a side effect.

## Confirmation and field-feedback presentation

In WPF Library action dialogs, unmodified Enter invokes the enabled primary
action once, including from Cancel within a confirmation. The visible record
deletion review also owns Enter if focus has returned to the containing window.
Required confirmation inputs and command admission still apply. A nested editor
or menu retains its own keyboard behavior.

Carousel rename is headed `edit board` in both products, independently of the
physical Vestaboard settings editor. Name collisions use the current WPF owner
copy, pinned in HA's local presentation labels; imported/generated contract
snapshots are unchanged. HA Add Library category and carousel rename put the
error directly beneath the name field and before the action footer, mark that
field invalid, and return focus to its red error treatment. Typing clears the
stale error. Error brushes include a fallback when the HA theme omits its error
color. Validation never implies that a mutation succeeded.

Saved bulk deletion uses `Move the {count} selected saved boards to Deleted?`.
Permanent Deleted-board deletion uses `Delete the {count} selected board(s)?`,
with ordinary singular/plural grammar. Both show the exact selected board names
as bullets without a saved-board suffix. WPF summaries bind to the staged
selection, retain it while the current selection changes, and clear on cancel
or completion. Existing original protection, recovery and mutation guards remain.
A confirmed selection carries approval into each admitted exact batch. If the
server asks for confirmation on a single Delete without an existing review,
show the exact review before retaining a durable client original or dispatching.
After the client observes a newer Library generation, the older window may
seed a verified refill. It cannot admit a write. A committed receipt still
settles its original, and the current view can adopt its verified delta.
When an unrelated Saved move advances the Library, a reviewed Deleted Board or
Rotation mutation may use the new generation after verifying the same authority
and unchanged captured targets. In both apps a Deleted action can wait for an
admitted Saved move to settle. Permanent deletion presents its own confirmation
and dismisses it immediately on confirmation. Tab navigation remains available
while the confirmed action waits. HA admits one recovery intent during a Saved
move and continues tab reads between verified receipts on its existing carrier.
HA may also queue one disjoint ordinary Deleted Board action behind an active
single Restore. A changed target, retired session or unresolved original stops
dispatch.

Desktop record lists share row geometry, focus paint and reserved action space
within each app. Each row supplies its metadata and preview. Focus and
selection keep the action slot in place. Extended selection uses plain click
to replace, Ctrl-click to toggle and Shift to extend from the anchor.
Each collection supplies its operation eligibility. Board Browse tiles and
rotation occurrence carousels retain their tile layouts.

History deletion is headed `Delete history?` and says `This permanently removes
the selected publishes from history` in both products. Schedule/Deleted
confirmations retain their own heading and description. WPF Schedule uses a
calendar with an X for canceling a publish. The confirmation says
`Cancel publish?` and `Cancel the 1 selected publish?`, with a plural prompt for
bulk selection. The actions are `keep publish` and `cancel publish`.
In connected WPF and HA, the missed-publish reason appears beneath recurrence
and status in the schedule row's metadata, including when the preview is
collapsed. A successful schedule edit briefly shows a white checkmark on
green on the row's Edit action. Board
Save, Rotation Save and Test Connection use the shared confirmation
treatment. Board Save shows it on the main window button after the save completes.
Routine read refresh follows the menu/Retry rule above rather than requiring a
success-feedback button in the footer.
HA confirmations use
the shared right-aligned cancel/delete footer and ordinary destructive text
button treatment. No deletion or scheduling semantics change.

HA carousel context actions use plain lowercase edit/delete text, without the
filled red trash-button treatment. Extra item-page controls are hidden in the
carousel; its own thumbnail navigation and keyboard paging remain. A completed
move/order no longer adds the redundant status sentence. Saved/Deleted/History/
Schedule focus and selection enclose complete rows, including action buttons;
inner summary hover/focus must not leave a second outline around metadata only.
HA collection rows share divider and padding treatment across Saved, Deleted,
History and Schedule. Hover tooltips show only the board, retaining an accessible
name. Paragraphs preserve WPF help-copy line breaks. Clicking outside an idle
inline Saved/category edit cancels its draft without persisting or consuming the
destination action; admitted/unresolved work and nested category dialogs retain
ownership. Settings Vestaboards retain local selection and whole-card focus.
In WPF and HA, the Saved board and rotation pencil replaces the edited row
with an inline Name and Category form. Cancel and Save sit in their own
right-hand action area, vertically centered on the fields. In Rotations Browse,
Delete invokes the selected row's delete action and Enter invokes its edit action.
A focused editor or an explicitly focused alternate action retains its own keys.
Leave room for the category picker and hide the
ordinary row glyphs and category label while editing. A whole-rotation drag
uses the first board in the definition when available. Reordering one board
within a rotation uses the grabbed board.
Duplicate names in the record's ownership namespace keep the inline draft
and category intact, focus the name field, and show one thick red outline
on the field and one on the row without a message or stacked accent rings.
Connected namespace and retained-record rules are defined in
[Connected Library v2](connected-library-v2.md). The Saved category picker
uses the same divider and Add action as the save form. Adding a category
selects it in the retained draft. Saving the row remains a separate action.
The picker trigger keeps its surface on hover, and Cancel stays outlined.
Settings category edits highlight the whole row, report name errors with red
field focus and retain keyed rows through confirmed reorder refreshes. Motion
respects reduced-motion preferences; no optimistic mutation or replay is added.
WPF category dropdowns use pixel scrolling to avoid a trailing whole-item gap.
Category action groups retain count alignment and use shared action spacing.

WPF History shows the publisher in the row header. The board preview badge
shows the last known saver and a date-only tooltip for that save. Creating
a saved copy records its saver. Replacing saved board content updates the
saver. Renaming, moving and publishing a board preserve its save attribution.
History and Schedule carry the last known saver captured with the board
content independently of the publisher. Draft edits, undo, redo and target
draft restore carry that saver with the content. Unattributed replacement
content clears the previous saver.
On a cold connected WPF read, Boards, Saved, and Deleted can show an authorized
first page and category counts before catalog continuation or command snapshot
verification finishes. The first page contains at most 32 records per view.
Boards starts in rank order and Saved and Deleted start newest first. Exact
Board frames may fill independently. The continuation and complete command
snapshot still use the same collection, policy, and generation checks.
The Flagship cold reader consumes the category pages returned with the first
Board and Saved pages. It requests only outstanding category continuations,
or a category page if the transport omitted the embedded page. A verified
empty Deleted list needs no item read. WPF also reuses a complete Deleted
page in the command snapshot when HA supplies the catalog ranks. Deleted
continues to display newest first. Receipt positions use catalog rank order.
A partial page or missing rank proof for multiple records keeps the scoped
rank read.

### Bounded background prefetch

Home Assistant and WPF show the first authorized metadata window and verified
category counts for Boards, Rotations, Saved, and Deleted. Selection and
visible previews can load as soon as their metadata is available.

After that first window, the active view may warm one next metadata page and
a bounded batch of nearby previews. Prefetch stops at that boundary until
navigation makes a new window active. A foreground selection, edit, bulk
action, or original lookup takes priority over queued warming. An admitted
prefetch may drain, but it cannot publish into a retired view. Prefetched
data can satisfy a foreground request without another read when its proof
still matches.

Key cached pages to the active authority, product, view, filter, ordering,
and cursor revision. Reuse a frame or Rotation definition only at its verified
record revision and under current display permission. Cancel queued work on
navigation, discard retired replies, and retire unauthorized cache entries on
connection or policy change. Verified move, delete, and restore deltas update
loaded rows and counts. Discard a continuation if the change invalidates its
anchor. Keep exact command authorization and original recovery independent
of prefetch and cache residency.

### Verified restart cache

Paired WPF keeps a small protected cache per HA pairing for Flagship and Note.
Store the first authorized Library pages, verified category counts, and a
bounded set of previews. Key each entry to the collection, authorization
scope, product, view, filter, ordering, and generation. Keep speculative pages
in memory until a view consumes them.

After a restart, verify the current HA session and policy before displaying
cached paired content. Matching generations can render directly. A newer
generation can catch up by applying verified deltas to the cached generation.
Update counts and loaded records together, and refill visible windows whose
cursors are invalidated. If the delta is unavailable or the authority no
longer matches, fetch the first authorized window and its counts. Writes,
selection reviews, and original-outcome recovery still require their exact
server proofs.

During the paired Flagship edit-snapshot fallback, an older protected
snapshot under the same verified policy can supply Board frames. Fresh
metadata must confirm the exact record revision, category, name, lifecycle
state, and ownership before reuse. Only the live catalog supplies rows and
counts. Reads for changed and missing frames use the current generation.

Connected Library board reads may include last-saver display metadata. Content
saves stamp the admitted server actor and save time without changing ownership.
Metadata edits retain that stamp, and overwrite recovery retains the previous
content's saver. Older records without a stamp retain their legacy presentation.
The Author is the last content saver. The Deleter is the actor who explicitly
deleted the board. The Publisher is the actor responsible for publication.
Deleted board rows show the Deleter separately from the Author. Overwrite
recovery alone creates no explicit Deleter.
The connected publication-saver capability lets a computer submit the source
Library identity with an immediate publish or a new single-board schedule.
The server captures the saver only for an authorized, matching source and
keeps it independently of the publisher in acknowledged History. Connected
schedules retain the saver captured at creation. Rotation schedules capture
it for each matching source occurrence before execution. Later source
changes do not rewrite captured attribution.

## WPF Save popup privacy

WPF connected Board and Rotation Save forms place Private to the right of the
Category picker and reserve a fixed-height error area below the row. Standalone Board
and Rotation forms omit Private entirely and retain the fixed error area. New
content defaults unchecked. Controls disabled by current authority explain why
in a tooltip, including when disabled. This presentation change is WPF-only;
ordinary HA controller creation remains public. The controller can manage
private records without releasing them or taking ownership.

Connected Board creation/copy uses the existing linked-group private flag and
authority for both Note and Flagship. Copies belong to the copying group
and inherit the source's visibility unless the creator explicitly changes it.
Only the warned public peer overwrite transfers ownership under the
[shared role rules](connected-computer-roles-and-privacy.md#3-permission-matrix).
Overwrite retains the
target's private flag and locks this checkbox, with separate Library privacy
editing unchanged. A new unchecked default never publicizes an existing private
target. Standalone Board records currently have no privacy field; no Private
control is shown. This does not introduce a schema or change automatic local
merge defaults.

WPF connected board context menus, including the Rotation editor's source-board
carousel, add a divider and checkable `private` action for saved boards.
The Boards menu centers `delete`
and retains the checkbox alignment for `private`.
The flag reflects the admitted record; toggling calls the existing SetPrivacy
operation directly, without opening Save or replacing content/identity. The
right-clicked record is captured independently of selection. Current linked-group,
role, protected original, tombstone, revision and pending-original checks remain
mandatory. A pending/failed/unknown reply cannot optimistically change the check
or issue a second mutation; original lookup/receipt recovery stays authoritative.
This source-library action does not add per-occurrence privacy controls or edit
captured rotation content; existing source-refresh and private-floor rules remain.

When a WPF Boards gesture crosses the category-drag threshold, native ListBox
drag-selection and edge auto-scroll end before accepting or rejecting the drag.
A rejected drag preserves the clicked preview and selection. Cleanup releases
only capture owned by that source list; it must not take capture from interactive
descendants or weaken admission, permission or retained-original checks.

WPF Library action footers contain their normal page actions. Persistence errors,
merge recovery, and retained-original review entry points belong in a Library-body
overlay, not extra rows around those actions. Active foreground work must not
flash its normally retained original as a recovery prompt. Routine workspace
statuses stay hidden; genuine failures and required recovery remain available.
Both AI tabs are explicitly excluded pending their separate owner-directed AI
work and retain their existing feedback/footer presentation.
