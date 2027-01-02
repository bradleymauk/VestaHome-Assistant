# HA-003 frontend implementation and validation boundary

`ManagePanel` owns the single Schedule and History modal, its recovery footer, tab activation and return focus.
The tabs refresh only while open. A refresh never opens a modal. Inline editing
and separate confirmation dialogs keep their own cancellation. Each History review
captures the client, generation, HA user and connection. Recheck those owners
after waiting for a preview or observation. A replaced client cannot inherit a
deletion or convert its original check into a new request. Mixed History uses
`rotation_history_hide` and native History uses `delete`. Each verifies its
own receipt and recovery adds only `original_only`.
Both editors use the installation’s mixed History readiness. Opening the list
is read-only. Only a current HA administrator can confirm initialization.

Registry events update visible Flagship and physical Note rooms immediately.
A newer registry event retires an older workspace reply while the existing
read loop collects the latest authoritative Settings snapshot.

Guide and Board previews share the delay and dismissal behavior in
`DelayedHover`. Board hover still validates late reads. Rotation menus use
`LibraryContextMenu` for construction and focus return. The surface that
opened the menu decides whether its target is still current.

LibraryPanel opens the Board list and routes surface actions for both products.
The catalog adapter retains bundled graphics and their variants. The typed
record adapter retains its frame reader. Both use the same Board cursor
format, with product explicit even for Flagship. Both feed the same
category menu, exact revision check, policy check and writer. A replaced rail,
changed policy or new generation invalidates the review before dispatch.
Shared category originals stay with their issuing client across product changes.
Delete, Restore and Purge use the same selection checks whether the Boards fit
in one batch of 64 or require several. The visible rows must prove identity,
revision and permission. When that proof is incomplete, the client reads
permission pages through the last selected Board and rechecks authority.
Select All still reads the entire category. Only a confirmed receipt advances
the next batch. Recovery settles the submitted batch and leaves the rest unsent.

The Board page and selected preview share the same view admission for Note
and Flagship. Switching tabs, products, or expanders retires the prior
presentation even if the user returns before the earlier reply arrives.
Collection, policy, and exact row revision still determine which content the
active presentation can use. The Rotation list can establish its own read
authority while the first Board page is still in flight.
The connected Library writer retains an unresolved original under its
authenticated actor, product, and verified collection. Opening another
collection leaves the old original available to its owner without applying
that hold to the new collection or replaying the write.
Before Execute, the browser verifies that this tab can retain and read the
reservation, expected receipt and kind of content under review. It stores no
proposal, name or preview there. A same-tab reload can therefore recover the
exact original. A new browser session has no such guarantee. If the checkpoint
cannot be verified, Execute stays unsent.

An absent or expired receipt requires explicit review of the currently visible
Saved and Deleted records for that operation. The review checks Board frames
or Rotation definitions against exact revisions and both lifecycle counts.
Shared category changes also show the full current hierarchy, including empty
categories, and membership for both products. All reads share one time, byte
and request budget. A partial read never permits acknowledgment. Confirmation
checks the exact original again and revalidates the collection, policy and
generation. A late receipt takes precedence. No recovery path sends the
operation or the remainder of a bulk selection again.

Shared Board and Rotation folder commits invalidate both product views once
after SQLite commit. A rolled-back write or original lookup emits no change.

On Boards and Saved, Add category becomes available as soon as the current
page and category counts agree and the active user can edit them. Both
products refresh action availability when loading ends. Closing the dialog,
switching targets, or an unresolved write must prevent a late reply from
enabling the action for a stale view.

Flagship and Note use the Quiet Hours editor in Settings. The Schedule list
still shows policy conflicts and approvals on individual rows and requires
explicit approval where the policy allows an override.

Native Home Assistant Add Integration and VestaHome Settings use the same
physical setup flow. Choose Flagship or Note before entering the address and
credential. Setup verifies the exact product frame before saving the entry.
Note keeps Heart fixed. Reconfigure and reauthenticate use the entry's saved
product and preserve its identity. The native setup menu also offers Playground
and configuration-file import.

The virtual Note uses the existing Vestaboard Settings editor. Administrators
can change its name. Color choices use a proportional Note preview, and the room
picker uses the Home Assistant area catalog. Heart stays fixed. Settings saves
verify the reviewed Note revision before committing the color and room together.
An appearance-only edit may keep a removed room reference. A new room choice
must still exist at commit. Changing the signed-in user or administrator status
retires Settings and its pending replies even when the socket stays connected.
The Vestaboard Settings loader lets the board-management read settle before
starting the Note read because both requests use one server lease. A failed
board-management read can still leave Note Settings available.
Vestaboards Physical and Virtual tabs use the Library tab strip. An empty
Physical list centers the pinned secondary text "no physical Vestaboards
configured yet". Both products show the board name in the decorative Settings
preview, independent of the room and published message. A device rename
also updates the accessible Current label without replacing the frame cells.
An empty Rotation editor hides Clear until there is content to reset.

If a Flagship edit is pending, Note recovery refreshes only Note settings and
retains the Flagship draft. Board management read failures retain a known,
sanitized code and give recovery guidance for that failure. The authenticated
Note profile supplies the dashboard card, handoff, and Playground picker.
The current Note profile is projected from the same authorized snapshot as
the frame on both a publication reply and an original-outcome lookup.
Dashboard cards for configured physical Notes use the same native board
discovery, cached observation stream and manual refresh as physical Flagships.
The card admits the exact Note target and validates its 3 × 15 frame. Its
Compose link opens the same target in the workspace. Hiding or losing
administrator access retires the displayed card and its saved target remains
available for automatic recovery if that board is shown again.

Schedule keeps the selected row visible when its revision changes. It discards
the old preview and fetches the new revision while peer metadata updates
continue. A superseded reply cannot repaint or clear a newer selection.
An HA-only physical board can schedule a Rotation in the existing editor.
Opening Library from a direct board opens the Rotation draft. Add snapshots
of the editable draft and verified Current, choose each slot's transition,
and submit through the native Schedule ledger. Enable scheduling in Manage
on first use. Connected installations continue to use their authorized
Library sources and target bindings. Check Original reviews the exact
uncertain native run and fresh Current before acknowledging it. It sends no
frame and never repeats a slot.
An equivalent verified Schedule refresh retains the current preview read.
Note and Flagship Schedule lists share the latest-request admission check.
Within the same browser authority and store, a Note list cannot replace a
newer verified generation. Preview and original-receipt checks still use
the exact reviewed revision.
Note Manage shows Boards and Rotations together in Schedule. Each row keeps
its reviewed authority, generation and original-outcome scope. A bulk
cancellation stays within one scope so the confirmation covers one verified
operation.
On a browser user or administrator-status change, the workspace retires
Library, History, and Schedule even when Home Assistant reuses the socket.
An original outcome remains associated with the authority that started it.

The Library dialog owns one active tab and one navigation intent for Note and
Flagship. Its title bar centers the active product name in the primary text
color. Its carousel owns wheel, button, and keyboard navigation. The active
Board projection supplies its verified page window and record actions. A delayed
Save launcher can open only for the intent that requested it.
One Board presentation owner drives preparation, admission, and publication
for catalog and typed Board windows. The adapters supply their queries and
surface bindings. The owner keeps incoming metadata staged until the page,
category rail, and authority checks pass. It then adopts the view state and
reconciles rows. A retired window cannot paint or settle a newer view. Original-outcome review still uses its exact retained receipt.

Direct physical Note Rotation Publish Now uses the native Rotation runtime and
the same captured draft as Schedule. Quiet Hours requires explicit approval for
the first send. Original review looks up the retained operation for the same
admin and target. An uncertain slot still requires an exact Current review,
and recovery never dispatches the captured Rotation again. A start still in progress keeps its checkpoint. Archived terminal evidence remains available to the original actor. Stop uses the same target gate and checks the exact run revision. If its reply is lost, Check Original reads the retained run without stopping a replacement. Only the newest admitted physical Note Current read can repaint the frame.

Saved and Deleted share the splitter, scroll
panes, category rail, row templates, and keyboard handler. The active
product supplies its client and query options. A newer collection generation can trigger a metadata retry within the current
view. Reconciliation
keeps unchanged rows in place and reuses an admitted preview only for the
same identity and revision under the current authority. The Note frame uses
the same board painter and hover lifecycle as other board previews.
The page query selects the cursor and the record set for peer counts.
Deleted uses the product's default when the view omits the user-only filter.
Move and rename observations use the selected product's generation history.
Rows, thumbnails and review labels use the same privacy badge rule for
Flagship ownership and the Note permission flag. A missing badge grants no
permission. Visibility and mutation checks remain on the server.
Board refresh and handoff share a browser authority, selection and stream
check. A reconnect retires pending Note reads even on a reused HA socket.
The dashboard card, its editor and alternate Rotation targets share a
revisioned Current watcher. A replaced target cannot adopt a held reply.
The selected editor uses the same subscription with its own draft and
receipt lifecycle. Connected publication recovery reviews the original
permit and Current together, rechecking both before acknowledgment
without repeating the publication.

BoardObservation keeps a previous frame available to paint during a refresh
but blocks Publish and Schedule until the selected or borrowed read settles.
Missing originals use the workspace review with the actual board name and
typed Current frame for both direct and connected delivery. A hidden snapshot
cannot authorize acknowledgement.

Live Note rendering and Copy require a visible Current snapshot. Hide clears
the rendered frame. Observed reads, manual refresh and original review reject
revisions older than the last verified Current or Settings change.
A physical Note refresh can retain the last
verified frame after a retryable failure with unchanged authority. Publication
and scheduling wait for fresh Current. A failure to observe Current after an
acknowledged publication reports both outcomes independently.

Selected Board previews share a latest-selection reader. A dispatched read
can drain while intermediate selections disappear from the waiting slot.
Only the active selection may publish a frame or start preview recovery.
An unaffected Board selected during a move can use the preview lane while
receipts update the same category. Exact row and display authority checks
still apply. A stale selected frame refreshes the current category window,
with one verified replacement read if the selection survives.
Either product can reuse a frame on its still-mounted, matching Library row
after rechecking the current display policy. A newer revision or a retired
row drops the cached frame. Loading a Board into Playground keeps its own
selection and read checks.
The Rotation source galleries share guarded frame publication. Closing the
Boards expander retires outstanding tile reads for either product. Opening it
again fills missing tiles without replacing authorized metadata or ready frames.
Rotation Edit and Saved or History transfers use the same verified
occurrence-to-draft projection. Source checks use the active product's
Library client and stop when their owning read retires.
The Saved and Deleted Rotation expanders use one controller for both products.
That controller borrows the current product session and publishes admitted
category counts and rows before filling a bounded preview window. Recovery
reopens the affected Rotation view after checking the original receipt.
Rotation Browse uses one gesture queue. Each job captures the active product
client, its generation and the reviewed row. A retired client or unresolved
original stops the queue before the next write. Verified move receipts publish
rows before the queue fills deferred previews.
Saved and Deleted append a verified Board page through the same continuous
list controller and closing policy proof for both products. The append leaves existing rows, focus and
exact-revision previews in place. The Save form admits both products through
one name lookup and rechecks the captured dialog before preparing a write.
Positioned Board reads share one window fallback. An invalid cursor restarts
the same category at its first page. A retired read cannot publish that fallback.
Schedule and History show all authorized installation rows on either product.
The selected editor determines the destination for new inline schedules and
compatible History transfers. The reviewed page identifies
the journal for each row. Virtual Note Boards have a revisioned journal.
Rotations, other Boards and Quiet Hours use the installation journal.
`scheduleRecovery` selects the retained checkpoint and `readScheduleResult`
rebuilds the same combined list after either a change or an original lookup.
Both journals use one execution-status read. Uninitialized installation
storage does not hide existing virtual schedules or close a valid draft.
Before sending a connected or virtual Note Schedule edit, the panel verifies
that the current administrator can recover its operation ID in this tab.
If the storage slot is occupied or the browser cannot save and read back the
reference, the change stays unsent. The panel keeps the reviewed rows and
editor available and explains the storage problem. After a lost reply,
reloading the same tab lets the same administrator check the retained
operation. A new browser session has no such guarantee.
The Manage dialog uses the same Schedule rows, editor,
confirmation, and preview lifecycle for Note and Flagship. The administrator
schedule endpoint preserves the revision check for virtual Note Boards.
Native Publish Now includes missed recurring snapshots without admitting
edits to those snapshots. Shared browser lists do not grant manual delivery.
Multi-selection cancellation checks each revision in a single Schedule scope.
Connected installation schedules use the role-scoped Library bridge.
The shared recovery controls can look up a schedule action by its retained
operation ID after a lost reply. If the receipt is unavailable, acknowledging
requires a fresh review of the current revision. Neither path resends the action.

Board Settings renders the Playground Assistant Note in the same board card
as other targets. Its reads and absolute visibility and favorite changes use
the administrator Board Settings endpoint and its authority lease. A change
requires the reviewed Note revision. A lost reply requires a fresh read before
another preference change. The editor, Library, History, Board Settings, and
Schedule share logical Note frame validation.
The selected session owns refresh and Publish for both sizes. The editor
supplies the typed frame. The selected target supplies publication authority.
Connected delivery uses a one-use permit and original lookup. Direct delivery
uses the administrator endpoint. Virtual Note requires an additional reviewed
snapshot revision. Streamed targets have one recovery path independent of the
typed editor. Refresh never repeats a send.

After a Core restart, the stable admin panel loader displays a reconnect
dialog while it fetches the current public asset revision. Failed workspace
imports retry the full versioned module graph at a fresh URL so cached import
failures do not keep the panel blank. After mounting, the workspace retries
initial capabilities and can restore its read subscription after reconnect.
Retry budgets are bounded and expose a manual action. Recovery retains the
in-memory draft and does not replay writes or publications.
The startup card carries its own reconnect styling and diagnostic links so
it can match the mounted workspace dialog before the versioned styles load.
Only the mounted workspace has an in-memory draft to report as retained.
When Home Assistant recreates the panel mid-reconnect, each physical and
virtual board can recover its own draft, including undo and redo history.
`SelectedBoardSession` binds one editor draft at a time. A document handoff
expires after five minutes and requires the same administrator, panel URL
and exact board binding with fresh product capabilities. Hidden or rebound
targets lose their retained edits. Virtual Note waits for verified visibility
before restoration. No draft is written to browser storage.

The workspace uses the Draft revision to track the Saved Board source. A
replacement edit retires that source for Schedule and publication. LibraryPanel
captures the active draft before asynchronous category or page reads, verifies
the same draft, revision and load at submission, and uses submitLibraryBoard
for the name lookup and create or overwrite decision. The scoped page writer
retains its generation proof and the bundled catalog retains its reserved-name
review. Each writer checks its original after an uncertain outcome without
repeating the operation.

The editor owns one selected board session for Current, Refresh, Reconnect,
and review of an uncertain outcome. All native streams, including physical
Note, use their own verified frame and publication state directly. Repeated
Current events must not overwrite an unfinished transition edit, rebuild the
picker, or replace an unchanged preview. A late result cannot request
confirmation or restore focus after the session changes. Only the revisioned
virtual Note uses the values-free invalidation watcher. Reopening the same
snapshot binding resumes its watcher. A disconnect retires pending reads
and changing boards releases the watcher.

The parent VestaHome presentation review and TODO slices 64, 65, 66 and 68
own the current lifecycle, text, row-style and paint-work findings. Keep one
close/retire owner per mounted Library opening so late close or observer
callbacks cannot affect the next opening. Reuse the record row's semantic
tracks and button state rules. Verify the effective cascade for each
collection before deleting overrides. Review copy by action and outcome
using the AppText importer, keeping HA-native guidance under its own owner.

The Library lifecycle now retires layout capture and resize observation on
close, reset and reopening. A retired observer cannot update a newly mounted
view. Saved and Deleted Rotation category rows retain their nodes when counts
change. Single-selection changes leave unchanged actions and carousel layout
alone. The record row stylesheet supplies the shared primary-action width.
Advanced source actions and duplicate-category feedback consume reviewed
AppText. The carousel caption and the editor creation instruction have separate
keys. Tests use disposable data and exercise the existing authorization and
receipt owners.

Saved Boards/Rotations support single and selected multi-drag between their own
categories. LibrarySavedDrag captures the loaded identities/revisions plus view,
section, category, epoch, session and authority; client/writer owners retain
fresh admission, receipt verification and original-only recovery. Before the
first move all targets are rechecked; bounded sequential writes stop on a
conflict or uncertainty without retaining a continuation. No content is edited.
For a direct move of n items, the coordinator reads policy once at preflight
and once at completion. The writer reads fresh policy for each direct command
and checks caller retirement before dispatch. With usable receipt deltas
and no other reads, this totals n + 2 policy reads. An authorized refill
checks its own policy independently.
Board sorting delegates the existing category owner; rotation sorting reuses
RotationCategoryOrder. Both expanders expose empty destinations and keep their
add-category targets outside the scrolling rail. Drop-to-create borrows the
existing naming/creation dialog; cancel writes nothing, and verified creation
precedes any move. Pending Saved Board rows stay visible with actions disabled.
Remove each source Board only after its matching move receipt verifies.
Both products apply the same Board move journal to the active list and rail.
A move receipt can advance the reviewed row without a wire delta because it
proves the revision and records the reviewed destination. Retain the frame and
ownership from the admitted source. Refill the affected window when membership,
counts or authority no longer match. A held preview cannot delay settlement.

Both catalog and typed Board lists dispatch Delete, Restore and Purge through
the same batch coordinator. Each compact receipt must match the reviewed
identities, revisions, collection, policy and next generation before the
list drops rows. Resolve a lost reply by the original operation only. Never
continue an unsubmitted suffix after recovery. Keep catalog-specific Saved
totals and protected original review with the catalog adapter.


Pending Rotation rows also remain visible and inactive in their original list.
For both products, a verified move within All Rotations updates the visible
row and its counts together. The list keeps the selection and reuses the
preview only with unchanged definition and matching ownership evidence.
The new revision is no longer pending. A missing delta leaves the writer
receipt intact and requires a scoped catalog read at settlement. A changed
view still owns its own authorized read and destination projection.
While a Saved move is awaiting its normal receipt, switching to Deleted keeps
mutation recovery controls out of the list. An uncertain receipt still exposes
original-outcome recovery and stops the remaining moves.
Up and Down navigate verified rows already loaded in Saved or Deleted during a
Saved move. Both tabs also accept Boards and Rotations expander and category
changes between verified receipts. The latest navigation request takes
precedence and uses the normal authorized read path. A Board category highlights
immediately and filters a complete verified All categories window in place.
An incomplete window shows a loading state while the authoritative read waits.
The active Saved category rail continues counting each verified receipt after
a category switch. An eligible Use in Playground or Use in editor action
captures the exact row and waits for successful settlement before it loads
with fresh authorization. Navigation can retire the queued action. Local
Rotation draft changes and timing remain available during an admitted move.
Shared writes and publication still require their normal admission.
The visible destination list applies the verified move projection after each
receipt. Board rows keep their capture-time order. Rotation previews reuse
loaded definitions only when the projection proves the definition is unchanged.
If the server omits a usable projection, the closing authorized read supplies
the missing rows.
Returning to Saved
keeps captured moving rows hidden. The queued
Deleted action retains its captured targets even when selection changes.
A Boards, Saved or Deleted read superseded by a peer generation retries from the first
page under the same authority, including observation refreshes. Backoff caps
at four seconds. The read stops if the view retires, authority changes, or the
14-retry budget runs out. This path submits no writes.

In Boards, Library change notifications also coalesce a count-only read.
The HA controller reads the two category totals and all other active counts
in one authorized SQL snapshot. The rail applies a newer count snapshot
without adopting its generation for row actions or waiting on thumbnail
reads. Counts from retired sessions, older generations or changed authority
are discarded. `?vestahome_timing=1` reports adopted count-read durations
as `peer-board-counts`.

During a peer refresh, Boards stages retries before replacing its last
verified rail, gallery or selected preview. It only replaces them after
the page, thumbnails and any retained draft pass closing verification.
Ordinary content-generation advances leave the verified counts visible.
Verified receipts and peer observations schedule the same visible Library
refresh. Local receipts also supply an immediate count overlay while the
authorized page catches up. The server's bounded journal identifies consecutive
Board-only and Rotation-only category moves. Board-only moves leave admitted
Rotation rows in place. Rotation-only moves keep matching Rotation definitions
and occurrence previews as verified metadata changes category. A journal gap
or another mutation uses the ordinary authorized refresh. Returning to the
Board picker reads fresh Board membership before its actions become available.
Counts and catalog metadata have their own bounded read lane, so a held
Rotation preview cannot delay either.

Library tab navigation and verified preview gestures use presentation admission.
Draft-only Rotation gestures share the same check across keyboard, buttons,
menus and drag. Loading a new source into the draft, changing shared Library
records, and publishing retain their own admission and authority checks.
Failures during catalog observation keep the last verified view under the same
authority and offer a retry for the visible view. Rotation read retries have a
finite budget. Confirmed authority loss and failed private-draft visibility
proof still retire affected content and preserve original-outcome recovery.

The HA peer adapter requests an authenticated move delta for a provably
move-only generation interval. Compact moves can span up to 128 generations.
Other metadata deltas are limited to 32 identities. A retained Rotation
catalog or a complete Saved Board page can apply a verified delta without
requesting the catalog again. An incomplete or unsupported interval falls back
to a scoped read of the visible window. Board-only bursts can reuse an
admitted Rotation catalog. Rotation-only bursts can advance an admitted,
unchanged Saved or Deleted Board projection and its verified cursors.
Local receipts update the count model at verification. Optional row painting
runs independently of the remaining writes and retires with its move.

For comparable bulk-move profiling, enable VestaHome Assistant debug logging,
keep both Saved category counts visible, and move items between existing
categories. Core logs a version 1 `Saved bulk move browser timing` writer
summary with the product, collection kind, requested and verified counts,
receipts carrying a delta, first and last receipt times, settlement and
final count readiness. The writer observes verified replies before local
checkpoint cleanup. A delta in a reply does not prove the view applied it.
Only report count readiness when all affected labels have the expected
numeric values in the same visible, current view at the rendering opportunity.
Missing evidence is null. A rendering opportunity cannot prove display latency.
The `?vestahome_timing=1` URL also prints the summary and per-phase detail to the
browser console. The summary contains no record or category IDs.

For workspace timings, add `vestahome_timing=1` to the panel URL before
loading it. Look for `VestaHome workflow timing: ` in the browser console.
Each version 1 JSON sample identifies the client, operation, product scope,
outcome and monotonic elapsed milliseconds. Library peer and preview samples
also identify the content kind. There is no server upload for these samples.
Only compare ready samples with the same start point, end point and scope.
Failed, cancelled and superseded attempts belong in separate counts.

* Startup starts on the first admitted workspace load and includes discovery
  retries. Reconnect starts on observed loss after a usable workspace. Both
  finish when loading and recovery stop and Current is verified. Note requires
  a completed read with a snapshot and no read failure. Flagship requires a
  successful, non-stale observation on the ready subscription.
  Verified frames report `milestone=current` and the product. An all-hidden
  workspace reports `milestone=workspace` and product `all`. A socket
  outage has its own `milestone=transport` reconnect sample from observed
  disconnect until socket readiness. It never completes the Current timer.
  Group by milestone before calculating percentiles. These
  durations do not measure Core boot, module download, a fresh physical
  observation or the time for an unrelated tab to repaint.
* Schedule measures a foreground list read after waiting for any previous
  request to drain, through adoption. The general list is `all`. A Note list
  represents one physical target or the joined virtual Board and Rotation
  scopes. Keep those fixtures separate.
* History measures a foreground read through accepted timeline adoption,
  including any reader drain within that operation. The shared timeline is
  `all` regardless of the active editor. A rejected older revision is
  superseded. Background observation, initialization and mutations are
  separate from these list reads.

For connected Saved Board multi-moves, the browser verifies the full
captured selection in generation-scoped reads of up to 16 Boards before
preparing the first move. The server still admits every write separately and
the browser checks every original receipt before updating rows and counts.
During a Saved Board or Rotation move, pending source rows stay visible and
inactive. A verified receipt replaces the matching revision in place when
the Rotation remains visible, or removes it from the source list. Opening
the Rotations section from the Rotations tab during a Saved move uses the same
navigation as switching Library tabs. A receipt can start the newest pending
browse without pausing the next write. The owned move writer and the browse
each use bounded carrier admission and verify their own results. A newer browse
retires its predecessor. A stale browse can wait for the settling read while
verified writes continue. Each receipt updates the count model once. A Library
session keeps one verified active Board count observation across the Boards
tab and both Rotation expanders. The two Board rails use that observation and
the same receipt projection. Saved and Deleted apply their own filters to the
relevant metadata. A Rotation draft refresh does not block category navigation
in a catalog already admitted under the current authority. Rotation views
publish admitted row metadata before the authorized preview reads.
Boards, Rotations, Saved, Deleted, Schedule and History use the same
connection and request lifetime check before painting a response. The owner
supplies its active view, category or selection and its display proof. Preview
retention requires matching authority and row or definition evidence. Write
admission and recovery remain with each operation owner.
Saved record drags use the grabbed board or the grabbed rotation's first board
as the pointer preview. A compact name is used while authorized pixels are
unavailable. The late preview is discarded when its gesture retires. Add
category keeps duplicate names in the dialog and sends no create or move for
known matches using the existing name normalization rules.
Boards, Rotations, Saved and category Settings use one duplicate-name warning
and invalid-field presentation. The Library popup revalidates after its dialog
lifecycle clears the previous input error. Each category owner still supplies
its own name scope and retains its existing write and recovery checks.
The add-category layouts reserve space for the warning so editing a name
keeps the dialog and action buttons in place.
Enter in a category name field invokes the same enabled Add action as clicking
it. Holding Enter does not repeat the action, and input composition can finish
without submitting the name.

Picking a rotation in Browse updates selection and publication controls without
resyncing the category expanders. Browse rows reserve their full carousel and
timing height in the scrolling list. Library, History and Schedule record rows
draw a single separator. Deleted Board Restore uses selected-row contrast
before hover, including when selection comes from the keyboard.
Shared record headers reserve the action column when multi-selection hides
individual actions, keeping the category label in the same position.
Rotation carousel tiles size to the fitted board, caption and status. Inner
padding keeps the board clear of the inset keyboard focus ring.

The shared Schedule and History dialog uses the active tab in its visible
heading and accessible name. Its workspace toolbar action opens History.
Each tab owns its retry command and reports control changes once to
`ManagePanel`. The manager presents the active retry in the shared footer.
When the retry is hidden, focus returns to the active tab. An unresolved
History mutation retains its own original-outcome action.

Rotation Browse, Saved and Deleted request a first page of Rotation metadata
for the active product, lifecycle, category and order. Scrolling continues
that scope. A bad cursor or generation gap discards the continuation and
refreshes only the affected scope. An explicit select-all can read the
remaining metadata for its reviewed selection without loading all previews.
Verified moves advance counts and the continuation together.

Rotation Browse holds previously admitted row metadata when a preview is
overtaken or busy. Previews and their actions await a fresh matching read.
An authority failure clears the view. Library page retry logic belongs to
the navigation owner, with authorization and mutations kept in their clients.

Schedule/History places `view calendars` at the far right of its shared pill
header, outside the two-tab ARIA tablist. It uses the same native external-link
builder as Advanced official references and Settings About: plain text,
`target=_blank`, `rel=noopener noreferrer`. Callers select trusted destinations;
the helper owns DOM construction only. Calendar navigation retains the current
panel, drafts, selection and recovery owners instead of closing the workspace.

Both editor formats open Save directly. The captured draft, revision, and
Library client own category continuation, overwrite review and original
lookup. Opening Save never requires loading the Library gallery. Category
writes use the shared catalog client. The opening control only restores
focus. A page may replace a closing policy read only when it proves its
product and policy revision and matches the admitted scope. Continuous
appends always recheck policy.

The connected Library creates schema 24 (optimized) with product-aware rows.
Rotation Category Settings uses paged category counts from SQLite. Delete and
drop review read an exact category and either its visible count or the selected
Rotation's metadata under the displayed collection, policy and generation.
Neither review needs a Rotation item-page drain. The shared
receipt and lifecycle transactions bind paging and counts to the requested
product. Requests without an explicit product see Flagship boards and ownership.
The database enforces product boundaries for bulk writes as well. Note requests admit
item pages, category counts, exact board detail, and the Save, Delete and
Restore lifecycle. Those requests use the same role checks, product-bound
cursors, and prepare, execute, and reconcile flow. The original receipt is
bound to the actor and product. After a lost response the client checks the
original outcome without submitting a second write.
A verified Board receipt ends recovery without enumerating Board content.
When an original is missing, review needs both active and Deleted totals,
all corresponding metadata pages and exact Board details. The client checks
the product, visibility, generation, identities, counts and cursor progression.
It refuses incomplete evidence and checks the original again before releasing
the pending operation.

Both browser editors read and delete against the same mixed History snapshot.
Rows for both products remain previewable. Original checks preserve the exact
scope of the submitted deletion, even after switching editors. Use in Playground
requires a compatible frame and the editor that opened History. The active
draft, target generation and reviewed revision must still match after the
exact read. Both products transfer a Board through one undoable edit and
return focus to the input after a successful load. Dismissal returns focus
to the opener.

Scheduled virtual Note publications commit the frame, History, publisher,
occurrence and original together in `publication.sqlite3`. Paired Note and
Flagship use the shared list and point operations with collection, store,
revision, and product checks. The mixed browser History observes both products
through the same connection subscription.

Stable original IDs select labels;
category mapping also requires the unchanged logical name. Renamed categories,
user boards and unknown identities retain their names. The exact text allowlist
and reviewed Playground snapshot/hash are updated together. Logical names,
artwork/IDs and catalog revisions remain unchanged; presentation keys are not new
wire fields. Parent BACK-132 owns separate installed visual acceptance.

LibraryListKeyboard owns Saved/Deleted board-list key interpretation; its state
getters and callbacks borrow the current panel's selection, verified append and
mutation/recovery owners. Pure helpers remain re-exported by library-panel.js.
Saved/Deleted rotation rows reuse the name-prefix helper, retiring its state on
pointer selection, category/catalog change and close. Row actions participate in
name jumps like record bodies. Editors, IME and shortcuts stay excluded. Search
uses loaded metadata only; it grants no permissions or independent writes.

Advanced Template mode uses the existing read-only compiler route for either
product. Its local source and JSON data are bounded independently, and editing
either retires the previous preview. The Apply action uses the same admitted
draft, authorization and undo path as other Advanced modes. Saved Templates
navigation stays deferred.

Advanced's source limit is 131,072 UTF-16 units, matching the owner-approved WPF
limit. Both client/model and backend enforce it; rejected model edits cannot
enter the source or undo history, and late replies cannot validate an old source.
A subsequent admitted edit/mode change retires the rejection. Explicit Validate
can re-admit the retained safe source after a rejected insertion; automatic preview
cannot retry that oversized insertion. JSON work depth is
64, with string-aware pre-admission followed by the unchanged real parser. Format
expansion beyond the source limit cannot replace the draft. The common size-error
label is authenticated AppText, not independent HA copy. Undo/Redo remains 25
snapshots per mode and retires on close. No source enters a writer or publication
command merely by editing, validating or formatting it.

record-row.js owns record frame, selection and collection styles as well as the
record component. styles.js emits those extracted rules at their original
cascade positions; this does not silently remove later state-specific overrides.
library-board-rows.js owns retained Saved/Deleted board-row reconciliation using
the current Library callbacks, context and records. It does not own admission,
selection, writes or pending-original recovery. Metadata refresh keeps existing
buttons/handlers only for the same original and row context.

The Rotation editor, Browse, Saved, Deleted and category Settings submit
Library changes through `rotation-commands.js`. Every write carries the
reviewed collection, policy revision, generation and a current-view check.
A paged category rail may need a fresh read after commit. It still supplies
the full write guard. The owned writer remains responsible for preparation,
transaction receipts and original lookup. A combined rename and move is one
metadata operation. An overwrite requires the same privacy flag before and
after confirmation and preserves the private status of the draft or target.

Inline Saved Board edits use one command selection and projection contract
in `library-client.js`, `library-policy-watch.js` and `library-move-projection.js`. A peer rename identified only by ID and revision
cannot prove the local edit. Both presenters must verify the reviewed name,
destination, unchanged frame, current authority and page before adopting a
receipt. Rename retains valid cursors. Membership and capture-time changes
require a complete window with reconciled rail counts. Missing proof triggers
a bounded read, never another write. Exercise rename, move, combined edits,
late or mismatched evidence and lost replies through the presenters.

For Note and Flagship, `rotation-receipt.js` checks the optional Rotation
projection against the settled references and reviewed scope. Editor Save,
overwrite, rename, move and delete close the policy read before changing
navigation. Saved uses the same closing policy read for inline edits and the same metadata check for individual moves and
renames. The Board presenter retains its cursor format and preview lifetime.
`captureBoardPage` in `library-move-projection.js` guards both presenters'
page identity, rail and cursors across the read. Only metadata-only edits
can carry the previous definition to a revised row. A content save into a
filtered or paged Rotation window, missing proof or changed scope requires a
read. The committed receipt remains settled. A lost reply goes through the
owned writer's original lookup. Count-based bulk receipts remain separate.

Both Board presenters publish the current page, category rail and selection
through the same Saved move session. Each verified receipt advances the
reviewed row and counts in order. Ownership comes from admitted metadata.
A partial destination or missing count requires a scoped refill, and a
late renderer cannot make a later receipt part of an earlier page.
The typed record surface retains its own DOM bindings and preview lifetime.
Both surfaces use `LibraryRecovery` for lifecycle batches and original
lookup. After an uncertain reply, recovery never dispatches a remaining row.

Saved moves and lifecycle operations verify exact ordered targets with the
same bounded metadata reader on both products. Lifecycle batches may reuse
an admitted catalog at the verified generation. `rotation-lifecycle.js`
binds each batch to its review and chooses the appropriate receipt delta.
Both product views use `LibraryRecovery.recoverOriginal` to settle the
interrupted batch once. A lost reply leaves later batches unsubmitted.
The panel passes its live rows and page scope directly to `LibraryRecovery`.
The client captured for the batch also verifies the projection. Check outcome
and Review current Library keep the admitted client through adoption, even
when a shared category receipt releases the catalog client. After reload
the checkpoint has a review scope without the original row payload. Use
that scope to refill the visible Rotation section without reading hidden
Board pages. Recovered commands never resume dispatch.

After a verified original rotation-delete receipt, RotationDraftRefresh's narrow
detachment helper retires only the matching saved identity/revision link. Saved
single/bulk deletion, Browse deletion and original-only recovery use that same
helper. Current editable occurrences and the dirty baseline remain; fresh source
admission still runs before retaining/revealing pixels. Uncertain, rejected or
unrelated/newer-revision results cannot detach a saved link. An externally deleted
or no-longer-viewable source still follows the ordinary fail-closed retirement.
This prevents a successful own deletion from becoming a spurious permission
error when Library refresh checks the now-deleted saved-record link.

Advanced formatting labels, Saved root display and Rooms without a floor use
generated shared labels from the exact AppText importer allowlist. The reviewed
working-text hash mode promotes only Playground/Settings snapshots; all other
contract pins/hashes remain unchanged. Missing room icons use map-marker-outline;
configured HA icon tokens and registry ordering take precedence. See the parent
docs/validation/PRODUCTION_OWNER_FIXES_2026-11-25.md for gates and preview limits.

Escape or deselecting a row cancels its unsaved inline edit, including Saved
Boards/Rotations and categories. Replacing or extending selection retires that
draft; focus movement inside its controls does not. Submitted saves retain
their existing writer and original-receipt recovery; cancellation never replays
or discards uncertain operations.

Saved Boards and Rotations offer trash, pencil, primary action in that order.
Pencil opens the existing inline name/category form without loading content into
Playground/the rotation editor. Multiple selection hides single-row actions.
Saved board double-click uses the existing Playground action; Saved rotation
double-click uses the existing editor transfer and dirty-draft protection.
Controls/editors stop double-click propagation. Exact pending board selection
intent may finish once; stale row/session/generation intent is discarded.

Rotation metadata forms check the opening and closing policy and the reviewed
row revision. The writer rechecks scope, revision and permissions in the
transaction. Rename and move submit only the changed name or category with
the exact row identity and revision. A combined change submits both fields.
Cancel writes nothing; uncertain submitted forms retire rather than replaying.
Verified fresh editor adoption clears only the obsolete saved-record-changed
notice, preserving real uncertain-publication feedback. No live HA acceptance or
deployment follows from offline/source/browser-preview evidence.

Saved/Deleted Boards form one continuous logical view: append verified 32-row
metadata chunks near the scroll boundary or when keyboard navigation needs the
next row. Earlier rows, focus and Shift anchors remain within that view; category
or tab changes clear selection. There are no separately navigated board pages.
Each continuation has fresh opening/closing policy proofs and matching signed
cursor scope, collection, revision and generation. Reject duplicates, stalled
cursors and retired reads. Refresh revalidates the visible window through bounded
reads; continuation does not cache authority or own writes/receipts/recovery.
Initial reads, rebuilt windows, and scroll appends use the same Board page
admission, including for the first page and the cursor returned to the view.
A stale scroll continuation restarts the current Board window. A temporary
read failure leaves verified rows in place while their display authority is
valid. Authority loss retires the affected projection.
Optional lifecycle flags in metadata are validated when supplied; the admitted
request and signed cursor own the lifecycle filter. The explicit private-preview
module closure includes library-continuous-boards.js.
Note and Flagship use the same row reconciliation for Saved and Deleted.
Recategorization and renaming keep the matching row and its action targets
within the admitted presentation scope.
HA uses the same Note row publication path after a local receipt and a peer
delta, including selection retention and replacement of an obsolete preview.
Both products use the same empty-state labels. A move receipt may show the
empty state only when the complete Board window is known.
A locally verified Note Board move can insert an arriving row in a complete
Saved destination window immediately. The admitted source row supplies its
metadata and the receipt supplies its exact new revision. A partial window
still uses a scoped read. A category-only edit of a Saved Rotation uses the
same revision-bound move command as dragging it to a category. If its receipt
cannot update the current window, only that Rotation projection is refreshed.
When a verified Rotation-only receipt updates the Rotation window, the
unchanged Board window can advance using its existing scope and cursor checks.
Deferred visibility validation checks an open Rotation editor against Rotation
metadata, with the same opening and closing authority proofs.
Note preview replies, including cached gallery frames, require the current
read lifetime and exact row revision. A rejected authority check retires the
affected Note projection, and a retired selection silently drops its reply.
Board selection and refresh use the same range, eligibility and anchor rules.
Toggling back to one selected Board reads and previews that surviving Board.
The shared Library dialog retires its preceding product session before a new
opening. A delayed native close cannot retire the newly selected product.

Saved/Deleted Rotations already use a complete metadata projection with bounded
deferred previews. Scheduled records already present their complete projection.
History remains continuous within its last-30 projection; Boards Browse remains
a carousel. Record geometry matches WPF: 56px collapsed body, 5px divider region,
4px vertical margins (69px pitch), 8px padding, 36px actions, 46px destructive and
138px primary/restore widths. Expanded preview sizing remains independent.

Saved/Deleted bulk delete, History and Schedule cancellation reviews accept
unmodified Enter on the enabled confirmation, including initial Cancel focus.
The shared dialog helper delegates to the existing click action once. It
consumes Enter while the designated action is disabled and leaves composition,
editable controls, nested dialogs and modified keys with their own handlers.
Multiple-choice and original-outcome review dialogs require an explicit choice.
History opens one confirmation for a row or the selection. Keyboard Delete
and row actions check eligibility before changing selection. Neither can
replace an open review or change its selection during recovery.
Schedule captures the identity and revision of every row under review.
If any row changes or leaves its eligible scope before confirmation, the
entire cancellation is withheld. Existing authorization, editor, claim and
original-only recovery checks still apply.

Dashboard headers show the shared native room icon/name at the upper right on
the board-name row. They reuse public board/HA area metadata and the same No room
fallback as board identities. Area-name/icon changes refresh that label without
new transport reads or changing board ownership, room assignment or publication.

The dashboard setup guide derives its resource URL from the current public
content-version directory, matching the workspace panel. Versioning just the
index query does not change relative stylesheet/module cache URLs. After a code
deployment/restart, update the existing HA JavaScript resource through native
Resources to that current directory and reload the dashboard. Setup admission
requires the same-origin, current module path; it does not silently write HA
resource/dashboard configuration or grant publication authority. File-based
offline fixtures retain the stable unversioned path.

Dashboard Compose requires the administrator's visible, verified current
target on both products. A retained frame during reconnect does not count as
current. Refresh can still request the first frame for an eligible target.

Dashboard cards retain their natural content size and the user's native grid
configuration. The existing 8 px top gap, 24 px empty notice and 18 px bottom
padding are redistributed as 25 px above and below the status/action row. This
centers read status and compose/refresh actions in the existing below-board space
without changing typography, board size or 36 px action targets. Empty notice
spacers are suppressed; nonempty failure notices keep the original separate row
and spacing. Status and compose text retain their existing 12.6/14.7 px sizes.

Rotation Browse and Saved/Deleted records with no occurrences center their empty message
across the full carousel grid, including its arrow tracks, rather than placing
it in the first arrow column. Deferred previews remain distinct from admitted
empty definitions; row selection, timing, actions and read/recovery owners stay
unchanged.

Selected Library rows apply their contrast fill and border to secondary and
icon actions from the row's selection state. This covers Saved board and
rotation edit actions, Rotation Browse copy, and Deleted Board Restore.
Board category creation and drag-to-add use the same live duplicate feedback
and block both Add and Enter for a known duplicate. The write still checks the
current category namespace and authority.
Saved Boards and Rotations retire a previous drag when a new gesture
starts, including when the new source is rejected. Leaving a marked
category or Add Category target clears its highlight even inside the
Library. Movement between children of the same target keeps the highlight.
An event without drag transfer data cannot admit a move.

Advanced source uses WPF-equivalent Consolas at 13 logical pixels on the existing
light source canvas. A presentation-only mirror colors quoted strings (Sienna),
numbers (DarkBlue), keywords/literals (Blue), and comments (Green), following
AvalonEdit's [JavaScript color definitions](https://github.com/icsharpcode/AvalonEdit/blob/master/ICSharpCode.AvalonEdit/Highlighting/Resources/JavaScript-Mode.xshd).
The dependency-free tokenizer is independently implemented; no third-party code
or dependency is added. Source is rendered through textContent, never HTML.
The native textarea alone owns editing, selection, caret, IME and undo; the mirror
is aria-hidden and cannot receive input. Scroll and caret updates reuse nodes.
Highlighting is limited to 128 KiB, 4,096 lines and 8,192 scanned parts; larger or
fragmented input falls back to visible native text without changing validation
limits. Forced-colors mode likewise retains native visible text. Retirement clears
both source owners and disconnects resize observation. Compiler, format/repair,
history, publication and authorization owners are unchanged. Installed desktop
zoom/wrap/caret visual acceptance remains separate from isolated source checks.

Library carousel holds match WPF's 250 ms initial delay and 25 ms repeat. A
navigation read still completes before another repeat can start; release,
hidden controls, lost capture, disabled endpoints and retired sessions stop work.
Rotation Browse provides Edit / Copy to editor / Delete through the shared themed
context menu, including ContextMenu and Shift+F10 keyboard access. The menu invokes
the existing row action owners, rechecks current projection/authority/session,
omits unavailable Edit and keeps unauthorized Delete disabled. Disabled menu
items are skipped during keyboard navigation. Closing or replacing the view
retires the menu; no menu snapshot grants authorization or receipt recovery.
With focus on a Browse record, Enter edits the selected rotation and Delete
requests deletion through the same actions. Editable fields and explicitly
focused row buttons keep their own Enter behavior.
Saved/Deleted rotation chronology preserves canonical fractional date precision
below milliseconds, equivalent UTC offsets, identity ties and undated-last order.
Date keys are computed once per admitted metadata row; no occurrence payload is
read for sorting and no stored ordering or record is rewritten.
Repository Issues own live WPF/HA Library parity status under BACK-150 /
HA-003. VestaHome TODO retains the numbered inventory as historical evidence;
do not duplicate open-item status here.

Board rendering retains unchanged preview-marker/accessibility attributes.
For either product, a device rename updates the workspace Current image label
and publication tooltips using the same device name as the target picker.
When board data omits a room, the card and picker look up the room by that
same device identifier. The two Playgrounds share a configuration entry,
so selecting its first device can display the other board's room. An explicit
No room selection takes precedence over registry fallback.
The image describes the visible cells, including a transition in progress.
Renaming a board leaves the animation, cell nodes and draft intact.
Accessible text is still derived from current logical cells, the current glyph
map and source on each applicable render; changed content or external attribute
replacement is corrected. This does not cache message/authority decisions or
alter cell ownership/caret selection. The owned synthetic DOM probe is
`tools/retained_attribute_probe.mjs`; it reports writes separately from timings.

Selected secondary row actions paint their contrast surface/accent border from
selection, without a first hover, across Saved/Deleted boards/rotations, History,
Scheduled and Settings. Primary/destructive actions keep their semantic colors.
Automatic Reads uses two lines with the verified board's actual polling interval.
The shared main/rotation calendar hour field is at least 96 px; time options do
not wrap. Quiet Hours uses the existing themed popup and explicitly hides its
native draft input, preserving saved policy values.

Checkbox captions are part of the native toggle/focus hit area. Activities names
use explicit label associations; other Settings checkboxes retain wrapped labels.
Quiet Hours skips its scroll frame in Tab order, keeps saved times unchanged and
uses a single primary-colored SVG clock button for each field. Its themed hour/
minute popup is built only on first open and applies to the draft on Apply.
The fourteen fields share one bounded locale formatter, never policy/authority
state. Row redraw/close disposes picker listeners; busy/recovery locks disable
the trigger and retire an open popup. Save retains its revision/receipt fences.
New policy initialization uses unchecked 23:00–06:00 days; it does not migrate
existing policies. Editor caret accents override the subtle cell-outline rule,
so pointer selection keeps its visible active cell and keyboard capture focus.

Board finish follows VestaHome/spec/graphics.md: blank/letter faces and the board
surface are pure black or white. Only editable boards and Playground keyboard
samples have a subtle gray inset outline. The outline does not affect layout or
hit testing. Keyboard samples capture the current finish explicitly. Space and
Delete remain logical Blank, with no native mapping or color-palette change.
Shared History deletion remains Admin-authorized with snapshot/revision/receipt
verification; native target IDs are not required for shared entries. The mixed
History regression covers single/bulk hide, lost replies and execution retention.

Home Assistant Settings has Scripts, Automation and Activities tabs using Library
tab presentation. The dialog is 975 × 810 logical pixels, capped by the desktop
viewport. Existing script controls retain their owner; Automation uses accessible
Enabled/Disabled glyphs; Activities supports mixed per-board preferences and
explicit baseline-checked saves. See [ACTIVITY.md](ACTIVITY.md) for defaults,
device feed semantics, discovery limits and uncertain-save recovery.
Activities keeps unsaved choices per board while the board selector changes.
All boards edits apply only the changed choice to every currently configured
board; mixed checkboxes reflect both saved preferences and pending choices.
Save applies to the selected scope and retains other boards' pending edits with
their original revision fences. Restore defaults affects only the selected scope.
Explicit refresh and closing settings discard pending choices; an uncertain save
still requires a fresh verified read and never replays automatically. The scope,
mixed choices, Save, defaults and refresh use the workspace themed tooltip owner.
All three Automation disclosures use the shared themed expander summary and
Library icon; only Automations using VestaHome is initially expanded. Their
content shares a 16px inset; event descriptions indent another 15px beneath their
event names. The empty discovery message is centered secondary text. Open
automations shares the help-note line inside How to use an event, outside the
fixed footer. Trigger Copy uses the existing secure clipboard helper; on HTTP
or a refused clipboard it selects a readonly example for explicit keyboard copy.
Late copy replies cannot change another tab or steal its focus.
Activities keeps its instructions, board selector and table header outside the
independently scrolling table body. Switching tabs retains the shared header and
footer ownership; only the activity rows scroll.
Home Assistant page subtext uses the shared Settings content inset. Both its
page scroller and activity rows reserve an 8px gap around the scrollbar; the
Future Activity note is centered horizontally and vertically, using secondary
text, in a fixed minimum-height note area. Automation expanders and the complete
Activities content share Categories' 15px section inset token; the Activities
instructions, board selector, table and note remain within that common inset.

Diagnostics uses Connection, Board activity, Library and admin-only Data and Schema
tabs. Each tab labels its action `refresh`. Connection and Board activity
refresh session presentation and Library refresh reads the existing status.
Data and Schema share one read-only snapshot and refresh action. Switching
tabs reuses it. Schema shows each verified store's installed version, including
zero. Absent and unreadable files have separate states. Late responses are
discarded on closure, connection or administrator changes. Data
explains attribution and reports the snapshot time, database-file sizes in
decimal mb or kb, active and recoverable saved record counts, and attribution
capacity. The inset is 30px beyond the base panel spacing. Table cells use
5px inline padding, detail labels are indented, and the Total row uses a
lighter accent background.

Settings action-footers remain silent during routine board/category reads and
board-save progress; disabled/busy controls still convey admission state. Errors,
unsaved-draft/persistence warnings and pending-original recovery notices/actions
remain visible. Explicit user connection tests retain their result: prefix both
success and failure with the captured board display name (including HA's device
name override), and omit the redundant publication disclaimer. Late results from
a retired connection/page remain unable to replace current feedback. Suppress
routine producers rather than hiding the footer's errors or recovery controls.

Unsupported Note product-choice illustrations contain exactly 45 cells in a
3-by-15 grid; the decorative Note Array contains four such Notes in a 2-by-2
layout. These illustrations remove the measured Flagship positioning marker and
extra cells instead of hiding the tail of a 6-by-22 board. They retain the shared
bit surfaces without inheriting Flagship absolute cell positions. This changes
illustrations only: Note/Array setup, transport and publication remain disabled.

Script Ready glyphs use the green success token in both Settings → Home Assistant
and the script picker, independently of selection and hover styling.

The dashboard card editor reuses the workspace board identity/popover selector,
including native device-name overrides, room icons and type/finish metadata.
Selected identity and config-changed remain HA-owned; no board is silently chosen
when an existing choice becomes unavailable. Disconnection retires pending reads
and popover handlers. New card suggestions/configurations carry only the board
identity, with no fallback-finish control or finish override. The selected board's
configured appearance owns its display; an old finish field cannot override it.

Pending board and rotation category moves hide their source rows without removing
logical records, queue entries or recovery originals. A rejected or cancelled move
reveals the retained row. Hidden rotation rows are excluded from range/arrow and
roving-focus navigation; the selected saved preview follows a visible peer or
clears. Included editor occurrences remain visible when their source changes
category. Other mutation types keep existing pending feedback. Permissions,
generation checks, receipt verification and unresolved-original recovery remain
on their existing production paths.

Add to HA dashboard is a house-plus icon in the live-board right action rail,
above Favorite and Refresh, sharing their fixed dimensions and spacing. Its
accessible name and enabled tooltip remain Add to HA dashboard. The existing
selected-board guide and administrator/connection/busy checks are preserved.
The action stays visible; a resource or pending card suggestion is not proof of
a saved placement. Existing dashboard placement does not hide the action;
placement detection and automatic hiding are not required.

Native initial setup_retry with no loaded boards owns a bounded read-only
capabilities recovery sequence. It retries after 1/2/4/8 seconds, then up to
eight times at ten-second intervals. The scheduled delays total 95 seconds
apart from read time. One read may be outstanding, with a 15-second deadline.
The sequence stops on a read timeout, denied access, permanent setup failure,
missing configuration, changed connection/generation/target or exhausted budget.
An offline interval on the same Home Assistant connection consumes the normal
retry budget without sending reads or adopting a board while disconnected.
The exact explicit/active/requested target is preserved; only otherwise may the
fresh startup preference choose a board. Adoption updates the existing metadata
object and connects that native read stream without rebuilding the editor or
Library. Foreground work and unresolved originals defer adoption. Manual reload
and detachment retire the owner and late results cannot clear its replacement.

Current snapshots skip an unchanged settled paint while observing stream,
physical/virtual identity, appearance, special bit and mutable display glyphs.
An active animation still settles when motion is disabled. Playground draft
painting separately observes current cells, caret/selection, display, variant,
appearance, renderer and host; an external clear forces painting. One bounded
capture is retired after preview-stop callbacks during detachment. Main Current,
Playground and Library explicitly retain their cells using retainBoardCells;
unmarked renderer users keep replacement ownership. This caches no authorization,
receipt, publication or scheduling decision and does not alter either AI tab.

Library-owned board rendering retains the existing cell tree and updates current
glyphs, colors, selection and accessible text without storing message or authority
decisions. External clears require fresh composition; current badge owners
reinstall decorations. Unmarked renderer users retain the default replacement
lifecycle. tools/library_board_paint_probe.mjs measures this production boundary
at 64, 128 and 200 changed paints with a synthetic DOM, excluding browser layout.

BoardSession owns one pending read subscription per generation/stream; closure
retires its callbacks before bounded read-only resume. Native metadata refresh
owners are retired on disconnect so an old held read cannot block a replacement.
Picker disposal fences old handlers without clearing replacement ownership.

Rotation and editor selection are independent for both board formats. A Rotation
borrows the editor's Current only for an exact target match. An alternate target
owns a read-only observation scoped to the selection, signed-in user and open
Library. Changing the Rotation target retires that observation without changing
the main picker, draft, or stream.

Rotation target choices track fresh native metadata. A missing previously known
current target may trigger one coalesced read-only capabilities refresh, bounded
to three attempts per current session scope and distinct observed stream state.
Connection, stream/generation, Library session, selection, foreground work and
unresolved originals are checked before and after that read. Only a unique exact
native mapping is adopted; ambiguity remains unavailable. No publication is sent
or replayed, and permissions/receipt/revision checks are not cached or relaxed.

Verified row reconciliation measures every retained row's final position before
starting any animation. This avoids interleaving animation writes with the next
row's bounds read. Animation distances/duration, cancellation, explicit origins,
selection, focus, both scroll axes and reduced-motion behavior are unchanged.
Closed opt-in timings distinguish rotation row state capture, construction,
reconciliation and focus restoration; none includes content or identities.

Rotation control profiling separately attributes footer, browser-control, target
preview, board painting and diagnostic work, using closed opt-in labels only.
These spans overlap and must not be summed. Editor-wide synchronization owns
one footer pass; standalone browser synchronization still updates its footer.

The live rotation target preview resolves the exact native mapping and session
on every update. Unchanged presentation retains its cells; content/display
changes (including mutation in place), target/name/special-bit changes, session
or connection changes, stale/readiness state and close/reopen invalidate that
presentation. The status dot uses the main view's friendly date formatter and
last observation. Timestamp-only updates refresh its tooltip without repainting
the board. Picker availability still synchronizes on every call. Disconnection
clears the live capture. This does not reuse authority or command decisions.

Row reconciliation skips geometry reads for identical ordered nodes unless a
caller supplies explicit pre-update animation origins. Nonanimated/reduced-motion
reconciliation never measures bounds; newly inserted rows have no old animation
origin. Retained moving rows still animate, with focus and both scroll axes kept.

Queued rotation category moves retain the verified visible rows while further
moves are waiting. Each exact receipt still closes against fresh policy and
generation; replacement previews are batched into the last successful move.
If a queued suffix stops, the existing foreground-aware preview scheduler fills
the remaining gaps after draining, only when connected, authorized and free of
an unresolved original. Closing, newer navigation and obsolete reads retain
their existing retirement/fallback behavior. Selection, focus and both scroll
axes are retained. Ordinary deletes keep their existing settlement path.

Rotation browser controls have one final availability owner. The generic Library
busy pass leaves its active host to RotationBrowser.sync, which still recomputes
authority, pending-receipt and queue guards on every call. Identical property
writes are skipped; no permission decision is cached. Carousel geometry/edge
checks still run, including when availability is unchanged.

Rotation metadata settlement retains category buttons and saved-selector options
by identity, updating fresh names, counts and selection without detaching stable
hit targets. Clearing authority discards the attached choices. Opt-in timings
separate navigation, browser preview wire/DOM work and queue notification/action/
drain spans; these nested stages must not be summed.

Fully fenced, no-dialog `rotation_move` uses the same bounded execution-authority
path as selected actions: fresh write-policy admission and Prepare remain; Execute
checks current policy, approval, global generation, exact source revision and the
reservation inside its transaction. Only the redundant client pre-Execute policy
exchange is omitted. Existing immediate prepared-intent acknowledgment can mark
that synchronous handoff; a delayed callback or dialog cannot mark it. Missing
fences, missing delta, malformed target/revision or asynchronous review keep the
prior request. Receipt verification and original-only
recovery are unchanged; no permission decision is cached.

Occurrence preview proofs may advance by exactly one generation only after the
verified Rotation rename or move, its unchanged-definition flag and fresh
closing policy match the browser's existing collection/policy/base generation.
The Saved pencil and unchanged linked draft use the reviewed metadata for
both products. They send the new name and optional destination in one
`rotation_rename` command or just the destination in `rotation_move`.
An editor Delete and Browse Delete both request a verified row delta.
This prevents re-reading unchanged occurrence annotations after a metadata edit.
Fresh browser closing policy still runs; missing/stale proofs and every other
generation change keep their existing reads and refresh fallback.
Active native rotation reads skip deletion-attribution loading only when no
returned record is trashed; the decorator already ignores those active rows.
Deleted attribution and all existing point/batch limits and fallbacks remain.

A deferred Library refresh owns its failure only until another verified context
or explicit cancellation supersedes it. Late failures cannot revoke the newer
page/session. Current-context failures and terminal authority changes still
retire the view immediately. Controlled regressions distinguish all four cases;
this does not by itself identify every historical live reset (BACK-150/BACK-158).

The administrator-only `vestahome_timing=1&vestahome_move_benchmark=1` diagnostic
can review up to three current Browse rotations as well as Boards. Rotation
requests enter the existing `RotationCategories.move` / `RotationBrowser.enqueue`
path; the diagnostic does not prepare, execute or recover writes itself. It
recaptures the browser's asynchronous metadata publication and rejects replaced
records, retired policy, changed category/epoch/session and unresolved originals.
Rotation diagnostics admit moves only, never Delete or Purge. Normal URLs expose
none of these controls. The existing three-board comparison keeps its separate
isolated/coalesced settlement option; rotation diagnostics use production settlement.

Library foreground actions capture the predecessor observation before control
notifications. A separate observation revision retires optional staged refresh
steps after the active reply drains. It does not cancel the carrier, change the
authority/session epoch, clear a retained original or authorize a write from the
old page. Foreground preparation still uses the production authorization and
receipt path. Obsolete staging returns without publishing an error or adopting
late rows. Network-denied regressions cover sixteen repeated handoffs, unchanged
drafts/receipts, failure recovery and authority retirement. The parent BACK-150 /
BACK-158 report owns measurements and deployment status.

The main workspace's Clear, Copy Live, Library and Now/Schedule mode controls
use 32px border-box buttons; the mode housing includes its two border pixels
for a total of 34px. Its owning command label/mode row has a 34px minimum and
can still grow for wrapped text. This compacts only these five secondary
desktop controls. Publication, datetime/recurrence, steppers, action rails and
Library/Rotation controls retain their existing geometry, keyboard focus,
disabled and semantic state styling. The pinned frontend gate passes 1,561
tests; native command-row geometry remains separate deployment evidence.
Frontend `f3e84b308e2fb9a25437ae2e` is deployed with 465 installed-file and
140 served-module hashes verified after one authenticated restart. At the
native 925x1003 desktop viewport, all five buttons measure 32px (previously
44px), the mode housing is 34px (46px), the full command bar is 386px (398px)
and the publication group is 177px (189px). Other controls still determine
the 184px shared left container, while its three-button stack shrinks from
148px to 112px. The 44px steppers and 96px Now Publish area are unchanged.
Evidence is in the parent `artifacts/ha-command-density-20261122/` and its
paired pre-change geometry in `artifacts/ha-bit-hit-testing-20261122/`.

Playground pointer selection uses the same fitted Flagship face centers and
pitches as board rendering. It normalizes viewport pointer coordinates against
the current housing rectangle, including fractional desktop zoom/size changes;
it does not divide housing margins into uniform cells or multiply by device
pixel ratio. Gaps choose the nearest bit, captured drags clamp to the edge, and
selection/context-menu paths share the same mapper. Each pointer event measures
one housing rectangle rather than reading every bit face from the DOM.
Frontend `70281770f778cfc620c548bd` is installed after one authenticated
restart with all 465 installed-file and 140 served-module hashes verified.
The pinned frontend gate passes 1,559 cases; 15 package/import cases pass.
The deployment and synthetic hit comparison are recorded in the parent
`artifacts/ha-bit-hit-testing-20261122/`; native browser acceptance is separate.
Native face-center clicks after a full document reload selected the intended
indices 131, 110, 21, 22, 65 and 0, with caret 0 and the blank draft restored.
HA SPA navigation alone can retain an older registered custom-element class;
served asset hashes do not replace a fresh-document acceptance check.
The mapper is unchanged in the later compact-controls frontend above.

HA integer steppers share one 44-pixel field and a 32-pixel button column.
Increase/decrease buttons occupy full 20-pixel rows separated by a 4-pixel
noninteractive spacer, with the decrease button aligned to the value field's
bottom edge. Border-box sizing, zero margins/padding and line-height one keep
the existing 16-pixel glyphs inside their complete buttons. Main transitions,
rotation transitions/timing, animation settings and board polling inherit the
same geometry; former 18/22/26-pixel overrides are removed. Numeric entry,
keyboard behavior, labels, disabled state and scoped accent resources retain
their existing owners. Main publication tracks are 44 pixels too, reducing the
datetime-to-bottom-actions gap from 16 to 8 pixels without changing recurrence
or the Publish-now span. Deployed frontend `9aa52711809790f63fa8f4ac` passes the
1,555-case frontend gate and 15 import/package tests; all 140 served module
hashes were verified after one restart. Runtime changes are CSS only in
`styles.js` and `board-details-editor.js`.

Native qualification at 1394×1060 confirms input/wrapper heights reduced from
52 to 44 pixels, buttons from 26 to complete 20×32-pixel targets with a four-pixel
gap, and matching value/decrease-button bottom edges. The datetime/action gap is
eight pixels, down from sixteen. An unpublished Wave draft accepted Up from one
to two and Down back to one, with visible solid orange keyboard focus. Restoring
Classic disabled the input/buttons; Now mode, the draft and temporary viewport
override were restored. No publish or configuration API write occurred.
Root-owned evidence is `artifacts/ha-stepper-density-20261122/native-geometry.json`
and the visually reviewed `steppers-1394x1060.jpg` in the parent checkout. These
native checks supplement, rather than replace, offline fractional-scale vectors.

Saved/Deleted rotation lists accept held Shift+Up/Down and range navigation from
the currently focused row even before pointer selection. Navigation keeps its
anchor, filters action-ineligible rows and reveals the endpoint without resetting
the list. Text inputs, IME composition, row actions and disabled/retired authority
retain ownership; repeated Delete never starts another destructive action.

Board housing/bit-face geometry derives from the hash-pinned measured Flagship
profile in `contracts/locks/preview-geometry-contracts.lock.json`. The independent JS fit matches
WPF's 90% measured gaps and halved vertical housing margins, with centered faces
inside the 888:329 housing. CSS coordinates scale with the housing; author/privacy
badges remain overlays and do not participate in the board dimensions. Empty
carousel frames reserve the same aspect before content paints. The normal
contract check verifies the generated geometry module and authenticated snapshot.

Standalone desktop Live and Playground displays occupy at most 96% of their
centered board column. Their rows use the actual proportional housing height
instead of the legacy asymmetric pseudo-element spacer. On desktops at least
1,100 CSS pixels wide, both displays also share a viewport-height cap, reserving
528 pixels for the measured header/card/control chrome. That height cap has a
400-pixel minimum housing width to keep minimum-size glyphs within their bit
faces. Shorter wide windows retain that floor and normal main-page scrolling;
narrower desktop windows retain natural column fitting and scrolling for wrapped
controls. The editable capture stays
aligned to the full Playground housing; action rails and command controls keep
their normal sizes. Library and embedded preview geometry is unchanged. The
offline budget model is based on the native 1394×1060 pre-change measurement.
Native acceptance of deployed frontend `e81c88926ae5e77a7664c04b` at that same
desktop viewport measured main client/scroll height **1000/1000 pixels**, down
from **1000/1125** before: the 125-pixel overflow is eliminated. Both Live and
Playground housing rectangles measure 717.953125×265.984375 pixels, retaining
their shared proportions; all bottom controls are visible without a vertical
scrollbar. Only `styles.js` changed at runtime. The 1,552-case frontend gate
passes, and all 140 served module hashes match. Root-owned evidence is
`artifacts/ha-workspace-heightcap-20261122/desktop-fit.json` and the visually
reviewed `desktop-fit-1394x1060.jpg` in the parent checkout. Native fallback
checks also passed: at 1394×800, main client/scroll height is 740/753 pixels and
the housing retains its 400×148.1875-pixel readable floor. At 1000×768, main
client/scroll height is 708/1015 pixels and the housing naturally fits at
490.546875×181.734375 pixels. Both keep `overflow-y:auto` and zero horizontal
overflow (scroll/client widths 1085/1085 and 729/729 respectively), preserving
access to controls rather than hiding overflow. `desktop-fallbacks.json` records
these checks; the temporary viewport override was reset. Qualification covers
these measured desktop cases, not every viewport or zoom combination.

Boards and rotation carousel arrows retain their existing click/keyboard action.
Pointer holds add repeats after 250 ms and every 50 ms afterward, with one active
timer. An asynchronous navigation temporarily disables its own arrow while its
verified thumbnail window loads. The hold waits for that exact Promise before
scheduling another 50-ms repeat, never overlaps navigation requests and stops if
the settled endpoint remains disabled. Release, cancellation, capture loss, blur,
hidden/unmounted controls and teardown retire even an in-flight hold; its late
completion cannot restart another gesture. The trailing pointer click does not
add another move.
Drop targets use a 2px solid primary-accent outline, -2px offset and 4px radius,
without replacing selection fill or text color. Eligibility and drop authority
remain product-owned; invalid hover/drop and cancellation clear the outline.

During an uncertain selected-rotation write, the matching bulk original retains
its exact receipt hold. Deferred visibility hides cached rotation payloads while
preserving the Rotations section, category and scroll; it does not expose the
hidden Boards section or enumerate unrelated Board pages. The opening/closing
policy proofs and other retained draft validations remain mandatory. Actual
authority loss still retires the projection, and original recovery retains its
verified-delta/full-refresh fallback.

The existing administrator-only `vestahome_timing=1&vestahome_move_benchmark=1`
diagnostic also offers **Queue reviewed deletes** for the same at-most-three
reviewed current-page rows. It ignores the move destination, rechecks each Delete
permission and context, and calls the ordinary recoverable delete queue. It has
no permanent-delete, authentication, receipt, artificial-delay or protocol bypass.

Descriptive
scope remains in headings/tooltips; older imported aliases retain their historic
pins but do not drive the action caption. The separate AI template-master reset
keeps its descriptive label.

An explicit Save/Move/Edit action supplies consent only for its exact frozen,
currently prepared writer intent, without the redundant generic shared-change
popup. Prepare/execute permission/revision/policy checks, reservation-token
correlation, receipt verification and original-only recovery are unchanged.
Permanent deletion and explicitly reviewed bulk destructive actions keep their
confirmation. A different descriptor, purge or unknown original cannot borrow
ordinary-action consent.

The Rotation composer layout owns Clear visibility through the full editor
refresh. An empty new draft with default timing hides Clear. A name, a changed
duration or frequency, an included Board or an existing saved draft makes it
available in the Library editor. Direct mode keeps it hidden.

Main Rotations Browse scrolls instead of exposing record-page buttons. Its row
preview and centered timing span the full record width; Delete/Copy/Edit are
accessible icon actions. One fixed composer/publication footer remains visible
for both Boards and Rotations expanders. Saved timing is read-only and does not
alter draft snapshots. Publishing and inline scheduling use the verified saved
selection in Browse and the draft in editor mode. Growing the list reads only
missing definitions through the existing bounded reader and closing proof;
foreground deferral, stale-read retirement and refresh/recovery remain intact.

Boards, Saved and Deleted can load item metadata plus the first 64 categories
and counts in one verified presentation request. `LibraryClient` validates
both products before the rail, dropdown or embedded category list receives
rows. Category identity, name, revision, counts, cursor scope and generation
must agree with the requested page. Remaining
category pages and explicit null supplements use `readLibraryCategories` under
the same closing proof. A category cache is reused only at the admitted
generation and user-only scope. The change does not bypass pending-original
recovery or alter mutation, thumbnail or authorization paths.

An administrator can explicitly opt into the reviewed move diagnostic with both
`vestahome_timing=1` and `vestahome_move_benchmark=1` on the workspace URL.
The diagnostic lists up to three eligible ordinary boards from the verified
current page, allows excluding rows, and requires choosing a destination and
clicking **Queue reviewed moves**. It invokes the production carousel queue;
each write retains its normal authorization, revision, receipt and recovery path.
It never automatically runs, persists credentials or logs board names/identities.
For matched measurements only, `vestahome_move_settlement=isolated` disables
page/thumbnail coalescing; it does not weaken any verification. Without both
opt-ins and current administrator authority, this mode has no effect and the
diagnostic UI is absent. Remove the query parameters after testing. A depth of
three means one active write and two waiting gestures, not parallel commits.

For administrator-reviewed live queue diagnostics only, open the page with both
`vestahome_timing=1` and `vestahome_move_benchmark=1`. The Library displays up to
three ordinary movable board names with explicit checkboxes and a destination
picker. Only **Queue reviewed moves** calls the production carousel admission
path; it does not bypass Prepare, authorization, revisions, receipts or recovery.
The panel reports accepted/depth counts without logging identities or content.
`vestahome_move_settlement=isolated` disables only page/thumbnail coalescing for a
matched baseline, and only while both diagnostic opt-ins and administrator status
remain valid. Default navigation has no diagnostic controls or changed behavior.
Unchecked rows permit reversible fixture cleanup without moving unrelated items.

Consecutive ordinary board moves out of the same filtered carousel page apply
each verified receipt delta and fresh policy proof immediately, retaining counts,
survivor rows, category, focus and scroll. While another eligible move waits,
page and thumbnail settlement is deferred. The final move (or stale-successor
drain) reads one affected page and only missing visible thumbnails, then checks
the closing collection/generation/policy proof before publishing. Navigation/session
retirement discards deferred presentation; unknown originals still hold writes.
Malformed or stale projections retain the ordinary full-read fallback. The queue
holds only gestures during both Prepare and Execute for its own active item;
each subsequent write still prepares and authorizes separately after dispatch.

An unknown owned original is reviewed using complete active and Deleted board
payloads from the existing verified detail reader, in batches of at most 16,
for the active Flagship or Note Library.
Each result must match the catalog identity, original/saved kind, category and
revision. Review retains its 30-second, 32-MiB and 1024-request limits, checks
connection/original ownership after reads, and requires the closing collection,
generation and policy proof. A complete review does not itself release the
original or prove commit/rollback; explicit acknowledgement rechecks authority.
Closing or replacing the reviewed view also retires its acknowledgment.
Prepared-change consent shares the same Board and Rotation prompts. A reviewed
batch may supply consent only for its own client and exact descriptor.
Review budget exhaustion uses `library_review_limit` and never resends a write.

Connected Schedule adoption keeps keyed rows only for the current verified
catalog, store/executor/policy, session/connection and painter. Copied metadata,
target and display signatures preserve the existing unchanged-page fast path
and rebuild only changed row content. Wrappers, choice/action targets and
unchanged selected preview nodes remain; callbacks always bind the new entry,
index and page. Claimed, redacted, edit/retime/cancel and pending states still
derive from the newly verified metadata and existing command owners.

Cancellation selection/anchor survive only for present, still-cancellable rows.
Reconciliation and foreground cleanup keep focus and native scroll bounds;
removed/disabled focus gets a surviving choice. A selected preview survives
only while its entry, authority and display inputs match. Changed content,
redaction or display retires it until an ordinary verified read. Late preview
replies cannot publish or focus a retired page/selection. Close, disconnect,
current read failure and not-ready state release retained rows and previews.
Receipt verification, original recovery, foreground admission and refresh
fallback remain outside rendering. Standalone Schedule retains eager rebuilds.

Saved/Deleted board lists reconcile the current admitted page by record identity.
Wrappers, selection buttons and action controls survive same-view/scope refreshes;
unchanged rows allocate no replacement markup. A changed row uses the existing
product builder for its metadata while retaining its action/focus targets.
Names, date/category labels, author/private badges and accessibility labels come
from current entries. No permission outcome or operation intent is cached.
Action closures resolve the current page/generation and retain commit checks.

A same-category, already verified staged refresh may keep the selected inline
preview until publication. Its copied cells, revision, display, special-bit mode,
painter and current view/session/authority context determine decorative reuse;
attribution and status update independently. A fresh point always replaces the
preview's action target even when its pixels stay. Surviving single/multi
selection, anchors, action focus and both scroll axes persist; removed targets
lose selection or focus safely. Current failures still invalidate the surface.
Only the admitted page and one preview are retained. Page/view replacement,
direct deletion, close, reset and authority loss retire records. Receipt recovery
and full-refresh fallback are unchanged. No new payload or policy read shortcut
is introduced.

Saved board selection retains its verified range and preview while the pointed
detail and generation proof are read. The next range, single-item preview and
anchor are staged together, then adopted without clearing unchanged highlights.
Current failed verification invalidates selection; an obsolete selection read
cannot clear or replace a newer frame. Native hidden/disabled row actions keep
their accessibility behavior. Saved rows reserve the two-button action track
even in multi-select, so privacy/category alignment does not move. Inline editors
retain their expanded width and existing narrow desktop-window rules still apply.

Board carousel settlement retains the current frame's thumbnail nodes when the
live view/session/epoch, collection/policy/category scope, record kind/revision,
copied logical cells, display map, special-bit mode and painter still match.
This rendering-only reuse does not admit reads or authorize content. Fresh
payload correlation and existing closing proofs still precede adoption. Labels,
author attribution and privacy/pending/sync badges update independently; no
collection-wide content cache or new read shortcut is introduced. At most one
four-tile frame is retained. Removed queued tiles retire their records at once;
close/reset/authority invalidation clears them all.

Verified board moves/deletes retain a surviving selected board and its current
preview, keyed tile focus and both scroll axes. A revised visible selection
adopts its verified thumbnail payload; unavailable or removed selections clear
normally. Removed focused tiles/attribution fall back to the list without scroll,
including interim queued removals. Foreground focus cleanup retains scroll for
Library targets. Navigation, malformed proofs and full-refresh fallback keep
their existing owners and verification; this does not preserve invalid authority.

Long Browse and Saved/Deleted rotation carousels opt into deferred offscreen bit
painting. All occurrence buttons, labels, badges, order and native scroll geometry
remain in the DOM. Only the measured viewport plus one-card overscan and any
selected/focused occurrences retain full 132-cell boards. Unmeasured containers
paint two initially; their admitted layout/resize callback fills the real window.
Two-entry rotations stay eager without a resize observer. Composer, History,
Schedule and review carousels retain their existing eager presentation.

Scroll/focus/resize synchronously prepare newly exposed previews. Container
and occurrence nodes remain keyed so focus and both scroll axes survive normal
rendering. Resize observers and coalesced animation-frame callbacks are disposed
on row/page replacement, payload-window removal, authority failure and clear;
retired callbacks cannot restore private pixels. Full definitions and all
authorization, generation, receipt and recovery checks remain outside this
display-only optimization. No source data is truncated or fetched by scrolling.

`board-renderer.js` owns the existing logical board painter without application
registration side effects. `index.js` re-exports its existing public renderBoard
entry point. The development-only tools/rotation_render_probe.mjs uses that same
painter and carousel with controlled DOM/geometry boundaries. Its counts/timings
do not establish native browser layout, GPU paint, memory usage or live latency.

Main Rotations Browse uses a background reader for page/category preview intent.
It owns one admitted request and one latest pending request. Page buttons and
category navigation remain available while replacement definitions stage; Next
and Previous reflect the requested offset so a newer gesture can supersede it.
An already dispatched exchange drains normally. Foreground Library admission
retires the continuation, and guarded batch/single/closing-policy reads cannot
dispatch after a wait or retry once retired. Pending intent resumes after work,
the mutation queue or a canceled drag becomes eligible again. Explicit snapshot
hydration and mutation-following verified reads retain their foreground owner.

Retained rows remain actionable only while their last verified collection,
policy revision and generation match the navigation snapshot. A background
aria-busy announcement alone does not disable those rows or acquire global
Library busy state. A changed generation or authority leaves them inert until a
new closing proof succeeds. Definitions still validate IDs, revisions, lifecycle,
category, edit permission, shape and exact generation before any adoption.
Current malformed/authority failures clear protected Browse pixels and retain
the existing error presentation; generation drift retains the read-only refresh
fallback. Superseded failures cannot blank newer rows or unlock foreground work.
Navigation-scope retirement is quiet; it does not enter the foreground failure
owner. Old rows remain inert if their generation no longer matches navigation.

Same-page adoption retains the current selection, keyed rows, latest scroll
offsets and keyboard focus, including the rehosted target selector. When paging
replaces a focused row/control, focus follows its surviving identity or a usable
new row. A pending category may narrow the hidden saved-identity selector before
the old rows disappear; selecting a still-authorized retained row keeps that
exact identity available for Edit. No draft adoption, publication, receipt or
recovery state belongs to the preview reader, and no routine messages are added.
Native desktop layout/zoom/compositor acceptance remains separate.

Saved/Deleted rotation scroll previews have a view-owned background reader, not
the foreground Library run/busy owner. It retains one admitted window and one
latest requested window (20-definition initial batches, 24-definition retained
window). Scroll/category replacements retire obsolete staging. Existing rows
remain until a replacement category's definitions and closing policy prove it;
returning to the current category cancels a staged switch. No routine status
messages are added.

Foreground Library admission retires the preview continuation before waiting
for its own transport turn. An admitted read exchange drains normally; no further
obsolete batch, retry or closing-policy read may dispatch. Guarded read requests
recheck their view owner after carrier waits/backoff and before dispatch/delivery.
They have independent request ownership rather than sharing an unrelated
reader's cancellation guard. Ordinary identical unguarded reads still coalesce.
There is no transport cancellation, writer retry or receipt-state change.

Preview work defers behind foreground work, gestures and the existing mutation
queue, retaining only its latest requested window. Eligibility wakeups resume it
after foreground cleanup. Publication requires the same view/session/epoch,
category and metadata scope, exact payload validation, and a closing live policy
and generation proof. Late retired failures cannot invalidate or unlock another
owner. Current malformed/unauthorized replies still retire protected pixels;
generation drift keeps the existing verified refresh fallback. Failures remain
available through Library error/recovery presentation. Preview-only adoption
does not run foreground focus cleanup and retains selection, category and both
scroll axes. Native desktop layout/compositor acceptance remains separate from
the controlled DOM/transport tests.

Carousel publication belongs to the exact admitted read and render, not just
the open Library session. A newer item read retires the earlier read's failure
and loading cleanup; a newer render, page projection, category, view, frame or
session retires late thumbnail publication. Obsolete work cannot replace rows,
preview caches or readiness, or invalidate a newer authorized view. Prepared
thumbnails must also match visible IDs, revisions, category and lifecycle before
publication. Current failures retain their existing invalidation/recovery paths.
A newer user selection also retires a staged quiet refresh rather than restoring
the older preview over that choice.

Quiet refreshes stage the surviving selected board's current preview before
the closing policy/generation proof. A visible thumbnail supplies it directly;
an offscreen changed revision needs one bounded detail batch, while an unchanged
revision can retain its already verified payload. Row and preview adoption use
the same prepared projection. Surviving item/category focus uses preventScroll;
keyed reconciliation retains scroll subject to native bounds. These offline
production-path tests cover publication and renderer inputs, not native GPU
compositing or installed desktop paint acceptance.

Deferred Library refreshes retain the current metadata-page query boundary and
direction, including a backwards read from the end. After fresh collection/policy
admission, an old boundary may supply only a positional hint for a new-generation
read. Its original collection, generation and query must match the old authorized
scope; the returned authorized page must share a surviving identity/original kind
with the old window. No old cursor or content grants authority. Every new page,
category, thumbnail and selected-preview payload still belongs to the fresh
generation and closing policy proof.

A missing/mismatched boundary, removed category, empty/unrelated window or rejected
cursor uses the existing coherent first-page refresh, at most once per admitted
refresh. Transport failures and generation changes retire the read instead of
triggering that fallback. A valid retained page needs only one metadata-page read;
the fallback needs at most one additional page read. Later navigation retains the
adopted cursor/direction, rather than silently starting from the first page.
Surviving single/bulk selection, inline previews, category, frame offset, focus and
both scroll axes remain. A fallback resets position and gives list focus when the
old focused row disappeared. Navigating to another page/frame retires the quiet
read before it can publish. Installed desktop clamping/compositing remains separate.

On HA connection loss, recovery stays inside the VestaHome panel. Only the
workspace controls and their open dialogs pause. Home Assistant navigation
remains usable by mouse and keyboard. Keep the draft through reconnection
without resending an action or stealing focus from the sidebar. Note and
Flagship both observe the HA transport directly.

The browser stores the Playground Assistant Note startup selection through the
same Board Settings transaction as configured Boards. Workspace startup uses
that shared preference and checks the selected virtual Note's visibility.
The live star and Settings read one startup selection. Current replies carry
no separate Note favorite.
Hiding the virtual Note retires its startup default even after Show or restart.
The hide commits its visibility revision with the Note and schedules. Board
Settings compares the saved startup selection to that revision, leaving existing
transaction and publication originals intact. A confirmed Settings snapshot
updates the picker for both products before choosing a visible replacement.

When entering Saved or Deleted, the rail keeps its labels and scroll position.
The outgoing rail is inert and suppresses its counts until the verified
destination rows are ready. The disclosure headings retain their styling during
that read. Schedule refreshes and verified Rotation Browse reads keep the
appearance of controls that were enabled when temporarily locking them.
Settings keeps unchanged Board cards mounted through refresh.

The Library category rail animates only a reorder within the same view and
unchanged row membership. Returning filtered categories on a tab switch settles
immediately, so an old transform cannot move the intended category away from a
resolved pointer target. Reconciliation cancels only its own previous row
animations, keeps keyed nodes and category focus, and restores both scroll axes
after DOM anchoring (subject to native clamping). Async category focus and quiet
refresh focus use preventScroll. Tab filter/reset rules and authorization,
revision, loading and obsolete-handler checks remain unchanged. Seven offline
regressions cover the reproduced Deleted-to-Boards displacement, cancellation,
anchoring, async focus, stale handlers, count updates and explicit reordering.
These controlled DOM/animation boundary tests do not replace installed browser
verification when HA becomes available.

Carousel arrows use rendered card edges when available, so fractional desktop
zoom and trailing padding cannot strand an enabled arrow at a clamped offset.
The next frame/page is admitted only once the current cards are visible.
Opt-in Library timings distinguish policy/delete wire waits, response validation
and event-loop-turn delay; ordinary operation emits none of these messages.
With `vestahome_timing=1`, a stale-page retry logs its view, read reason,
classified outcome and duration. It omits record and connection identifiers.

A verified ordinary delete may leave a shorter first carousel page instead of
immediately refilling its metadata. The current frame must remain full and the
page's last-row continuation must be unchanged. This preserves category focus,
scroll and surviving row order while the next page still starts after the same
boundary. The authorized thumbnail batch and closing proof remain; unproved
boundaries and page edges use the existing read/refresh fallback.

Linked-computer rows use the same outlined approval-status badges and semantic
success/warning/error colors as the computer cards, with friendly names and
accessible status text. Pending pairing and unpairing retain their distinct
states instead of being reduced to an Approved suffix.

Settings Vestaboard cards reserve fixed delete, edit and startup-default columns,
with shared action spacing and border-box button sizing. Physical-only actions
leave their slots empty on virtual boards; edit/default stay vertically aligned
across cards. The automatic-read status and test-connection rows also retain
their space when absent. The live-board footer itself reserves one text line
even before a read or when the virtual target has no label. Desktop resize/zoom
and installed visual acceptance remain separate from offline checks.
Library recovery feedback uses one bounded overlay over the content area, outside
the list's scrolling surface. General errors/status, read Refresh/Retry, original
receipt controls and the active rotation's uncertainty notice share this surface.
Existing live nodes and handlers move intact; it never dispatches an action,
clears a pending original or replays a write by appearing. The action footer's
geometry stays fixed. Empty/retired notices disappear, and resolving a notice
returns focus to the active tab only if focus would otherwise remain hidden.
Fresh permissions, revisions, receipt verification and recovery remain owned by
their existing clients. Installed clipping/zoom/focus acceptance remains separate
from offline DOM and recovery tests.

In VestaHome computer settings, a failed access list read after a confirmed
change shows Refresh in the settings footer. If the change itself is still
unconfirmed, Check original result remains the recovery action.

BACK-155 exposes immutable `blank` only in Rotation's All source category. The
source uses a dedicated stable identity and the closed `rotation_blank_source`
read, never ordinary Library get/create/replace. The response supplies canonical
132 Blank values and generation-fenced exclusion metadata for Color Field. The
Rotation-only page/count projection adds blank once on the first All page and
excludes Color Field; ordinary Boards/categories and stored counts stay intact.
Repeated blank occurrences retain independent occurrence IDs and normal timing,
transition and two-occurrence rules. Reconnect/observation revalidates the source
through the same scoped read. Source identity cannot carry nonblank pixels.
The Library backend reserves the blank board name against new saves, renames,
replacement and import; retained conflicting content remains readable.

BACK-150 uses the existing HA connection for a shared, values-free observation
subscription negotiated by observation_version in native capabilities. A WeakMap
multiplexes Library, Schedule, History, Boards and Computers listeners across
cards/panels, retaining actual subscription/unsubscribe drainage across owner
replacement. Strict sequence validation and one outstanding server event bound
backpressure. ACK confirms a retained dirty bit, never mutation permission.

Views coalesce authorized reads without entering foreground working state.
When a quiet read declines work, it retains its dirty state for the next
invalidation or explicit view wake. A new signal during an admitted read can
schedule one follow-up. A local panel callback failure retires that panel's
read path and leaves sibling delivery, disconnect cleanup and the shared ACK
available.
Hidden/blocked views retain dirty state until visible or their explicit action
settles; actions drain existing observations before dispatch. Old servers retain
the existing visible-owner read fallback, while a supported failed subscription
fails closed. Reconnect takes a new snapshot; a successful foreground read can
renew a failed stream. Terminal authority changes clear protected panels and
review dialogs immediately, including while a read or confirmation is pending.
Unresolved operation receipts survive; no mutation is replayed.

Library changed-generation reads stage board/category/thumbnail metadata before
adoption and preserve surviving selection, focus and authorized dirty Rotation
drafts. Actual Rotation source revalidation temporarily guards its affected
controls and validates cached/baseline sources before retaining them. An open
inline editor defers content adoption while bounded presentation reads revalidate
every captured/visible source. A prepared confirmation is retired on an incoming
change signal so it cannot hold stale private previews indefinitely. The large
Deleted catalog hides its cached surface until its usual bounded read commits.
Authority loss is never deferred. Hover owners explicitly wake retained dirty
observations after their complete preview pipeline drains. Schedule
and History keep surviving selection/previews when their exact record metadata
is unchanged. Native board refresh retains dirty Settings drafts with the existing
changed-state guidance. Manual refresh UX remains deferred under BACK-151.

Managed History/Schedule help is linked with aria-describedby rather than a
container title, so child controls and author badges do not inherit an extra
native tooltip. HA loading copy uses lowercase platform labels without rewriting
the imported shared text snapshot.

Periodic History observation retains one read/drain without changing action
disabled states for unchanged data. Explicit actions take normal busy ownership,
drain observation before dispatch and recheck connection/generation. Late reads
cannot replace a changed selection, preview, confirmation or retired view. Genuine
read failures still invalidate the view; writes retain original-outcome recovery.

New virtual boards start with No room. Use the individual board editor in
Settings or edit the device in Home Assistant to change that assignment.
The workspace and Settings open without a separate first-use prompt.
Registry updates coalesce fresh native metadata reads without polling.
Room renames, floor changes and device assignments refresh presentation
while preserving unsaved Settings drafts and showing refresh guidance.

Rotation category lists reserve a stable scrollbar gutter plus an 8-pixel row
gap; keyboard focus outlines remain inside the row. Read-only Library navigation
failures use refresh guidance. They do not claim that a mutation has an unknown
outcome; write uncertainty retains the existing original-result guidance.

BACK-125 recognizes HA's inherited primary-color accent only. VestaHome retains
its fixed dark surfaces/text and dark controls; light-theme implementation and
host surface inheritance are outside owner scope. Review and remaining acceptance
are recorded in THEME_INTEGRATION_REVIEW_2026-11-06.md.
Shared accent text/title contrast is checked against Window, Card, Inset and
Action surfaces. Raw primary accent fills keep their separate foreground role;
surface changes invalidate the coalesced refresh even when the accent is stable.

The standalone HA workspace fills the desktop viewport with its fixed dark Window
surface and scrolls its main content internally. It uses viewport height rather
than relying on a percentage height resolving through HA's custom-panel wrapper;
otherwise short content can expose the wrapper's different background below it.
Dashboard cards retain their existing content-based sizing.

Board and shared Rotation carousels explicitly use the dark control color scheme,
thin scrollbars, action-surface thumbs and inset-surface tracks. Browser/native
scrollbar defaults must not introduce a bright white thumb into the dark workspace.

Workspace display text, including Settings navigation, Library labels and shared
rotation captions, does not permit browser text selection. Inputs, textareas,
editable content and Diagnostics/About detail values retain text selection.
Occurrence tooltips and accessible names start with the same ordinal/transition/
step/delay caption shown underneath the preview, followed by the optional name.

The graphics carousel records whether its admitted rows were filtered for the
Rotation source picker. Returning to Boards rebuilds that projection even when
the underlying Library view is already graphics, retaining the selected category
and selecting its first admitted board. Color Field stays excluded from Rotation
sources; a category containing only that source displays the normal empty text.
Library/Deleted/Settings disclosure headers share WPF Theme.Inputs' 18-DIP circle,
4-by-8 chevron, 8-DIP label gap and bold accent label, with a downward chevron when
expanded. Native details keyboard behavior and button aria-expanded are retained.

HA labels the board room field Home Assistant Room. Configuration imports select
a uniquely matching native room name automatically. Missing or ambiguous names
require an explicit Room or No room choice in the existing floor/icon picker.
Cancel cancels the transient import and clears credentials. Native setup
revalidates the selected room or the explicit No room acknowledgment before
saving. An empty registry can still accept an explicit No room choice.
The broader Device/Entity lifecycle verification is parent BACK-148.

Escape collapses an editor selection to its original anchor in either selection
direction, preserving content/history and existing dialog/preview keyboard owners.

Settings, target selectors and native calendars use the current HA device
name. The default names are Playground Assistant and Playground Assistant Note.
Each board retains its own device identity and room when renamed. An explicit
Settings Save verifies the reviewed name and device before changing the label.

Board and Rotation category navigation has no hover titles. Same-session reads
retain the last admitted category counts and Rotation composer geometry, including
empty Board categories, while controls remain busy. Fresh authority/generation
checks still precede adoption; denial or failed reads retire the old projection.
The live board and dashboard card each use one action slot. It refreshes the
board when the session is ready and reconnects when the session is unavailable.
A stale board reading on a ready session can still be refreshed from that slot.
Workspace Save and any open save confirmation pause while the Home Assistant
connection is down. The draft and any pending save outcome are retained.
Hovering a badge takes over from the card title.

Category activation selects and previews the first freshly verified Board without
loading it into the editable Playground or changing a Rotation draft. Empty
categories remain unselected and use secondary text. A source-page read inside
Rotations cannot mark the outer Boards tab active while Rotation checks await.

Owned Saved/Deleted metadata and Deleted Rotations admit retained Python
microseconds or .NET ticks without rewriting their timestamps. Other malformed
dates/fraction lengths still fail admission; legacy timestamp rules stay strict.
Read failures use the dedicated Refresh Library action in one footer row. The
older Retry control remains available for unresolved outcomes, whose original
operation recovery must never be replaced with an automatic resend.

Saved/user board carousel thumbnails show their recorded author badge with the
record's captured date formatted without time. Reuse the existing author/date
tooltip and attribution rules; do not infer missing authors. HA has no client synchronization badge because it
reads the canonical Library. Its controller still omits private records entirely;
a missing private badge is not permission to expose private names or previews.

Shared tooltip and action text is generated from explicitly reviewed, hash-pinned
WPF AppText snapshots, including Rotation, Quiet Hours, refresh and unknown-author
wording. Updating these presentation hashes does not move the protocol Git
baseline. HA-specific time-zone, browser and connection help stays local. Remove
only confirmed dead resources: dynamically constructed Advanced help keys and
server-returned error-code maps remain live consumers.

Managed Schedule/History tabs use accessible activation gating without native
disabled fading or focus loss. Their existing operation owners refuse a second
activation. The existing list surfaces show explicit loading text until fresh
admission, with stable card/footer geometry. Failed reads keep their recovery
owners and never initialize storage or adopt an empty successful collection.

HA keeps the chosen host accent for filled actions and divider tint. The sole
text-theme owner derives readable heading/accent foregrounds on the fixed product
surface and chooses a contrasting filled-action foreground. It preserves an
already legible accent and the existing warm-dark action foreground where valid.
Theme refresh coalesces on one animation frame, skips unchanged writes and retires
on detach. Fixed red destructive/stop fills retain their own readable foreground.
This does not add profile/theme controls or change physical-board colors.

Rotation History's use in library action reads every acknowledged occurrence page
at one run revision, with exact cursor/total/timing checks, unique occurrence IDs,
ordered published slots and unchanged enclosing policy. It then uses the existing
Cancel/Save/Overwrite draft review and validates current source access. It resolves
the editor body's and rehosted footer's destination controls before replacing the
draft. Transfer produces a detached dirty draft; it never saves, activates a target
or publishes. Cancellation, stale authority and incomplete reads leave the prior
draft intact. The History owner closes only after successful adoption and returns
focus to the Rotation tab.

Saved Rotation reads retain the verified disabled page until complete point reads
and fresh authority agree; unchanged rows/carousels and scroll position survive
adoption. Deleted refresh similarly preserves selection and a bounded visible
payload window. Changed authority/read failures clear retained content. Category
and record keyboard paging borrows the existing navigation/read owners. Close
retires Rotation drag state. Manager/History/Schedule ignore old close events after
reopen, retain admitted work through actual drainage and fence a new open against
connection retirement. Timer and drag retirement have 100-cycle synthetic checks.

Empty Rotation includes a visible blank carousel drop surface beside the existing
minimum guidance. Opening from another tab holds intermediate content hidden in
the fixed dialog until the validated projection is complete. Its target dropdown
gains35px with matching footer allocation; the location icon has a20px host and
HA icon size. Transition labels/fields align at44px and their thumbnail fits inside
that selector. Main Manage uses WPF ManageGeometry, Save retains SaveGeometry,
and the36px rail has18px icons with a bounded portable Settings gear. Script cards
omit last-start subtext, add15px after the badge and use46px icon-only trash actions.
Native import separates credential availability from temporary busy lock state.
Copy requires a valid entered key; configuration Save retains both required
credentials and the existing file format. Credential help belongs to inputs,
not enclosing labels containing action buttons, so each action has one themed
tooltip. No stored credential is read or exposed by these presentation changes.

Schedule and History retain their original readers, writers, frozen receipts and
privacy rules inside the shared manager. Tabs identify their corresponding
tabpanel and use roving keyboard focus. Schedule has single row selection,
Up/Down/Home/End/Page navigation and Delete-to-confirm cancellation; Ctrl/Command
navigation moves focus without changing selection. Timing-only private rows can
be selected without fetching content. Double-click waits for its admitted preview
read before opening the existing editor, and retirement discards that intent.
Replacement metadata retains the selected identity or adjacent surviving row;
no message is retained after close or a denied connected read.

Schedule actions form one right-aligned group: edit, reschedule for missed jobs,
and calendar-X cancel publish. Connected views omit unsupported Publish now.
Cancellation wording comes from authenticated WPF text; the glyph follows its
reviewed Theme.ApplicationLayout geometry. Missed reasons are centered above
previews; rotation timing is below its carousel. History adds page navigation and
Command selection while preserving exact-snapshot multi-delete confirmation.
Failed reads focus the conditional footer recovery action; healthy focus never
targets its hidden original Refresh. Narrow layouts keep identities and actions
inside the collection. The complete BACK-130 transfer follows the owner above.

Board selectors and confirmation/script identities show the first supported
logical character of the configured board name, including P for Playground
Assistant; branding stays in the application header. The identity bit follows
Black/White finish and keeps a theme-derived frame. Shared action-icons.js pins
the WPF Save/History geometries and portable vector counterparts of its
font-backed Information/Settings glyphs, without a Windows font dependency.
Schedule/History empty messages come directly from authenticated current WPF
AppText constants, not local overrides.

Setup imports use the transparent WPF-style link action. Authentication uses a
header-offset token action and an adjacent key/copy/save action row with real
columns, rather than overlaying key buttons inside the field. Imported Location
has15px additional top spacing. Floor headings have accent-derived banding and
all floor/room icons use HA primary color; credential tooltips belong only to
credential controls, never the Location container.

Opening Rotation is read-only: it refreshes native capability metadata and Library
sources without targets_activate, ledger initialization or scheduler handoff.
Fresh native entries remain selectable before portable execution identities exist.
Publish/Schedule performs explicit activation and rechecks the selected native
entry, current view and admitted portable catalog before handing off to the
existing action owner. Target changes or retired authority cancel the handoff;
an uncertain original is not reactivated or resent. Metadata failure before source
revalidation closes incomplete UI while retaining its draft.

Rotation review uses verified Current for either physical product. It may
offer explicit activation before a shared ID exists. Inline Board Schedule
and ordinary Publish still require their own binding. A native activation
checks the collection, selection revision, native entry and any previous
shared ID through metadata refresh and picker adoption. The format-1
catalog lists Flagship targets. Note uses the refreshed native binding
and typed Current read. An existing binding cannot be silently replaced.

The Current refresh remains an icon button in the board action rail. Only an
accepted current-generation refresh triggers the shared one-second green check;
failed/retired reads do not. A healthy virtual Playground hides Reconnect and
the redundant local-publication health line; loss of readiness restores recovery.
Clear/Copy Live successes update the board without routine result notices.
Necessary workspace notices are centered below the bottom Playground card.
Native checkbox/radio accents inherit HA's configured primary color.
Clear and Copy Live are both blocked while transition preview is active.
Copy Live clears selection and the previous Saved reference even when the
cells match. Physical refresh reports success only after original recovery
has succeeded. Cancelling review leaves the checkpoint available.

Schedule validates the reviewed fields after the final policy wait. Once
submitted, recovery uses the operation and authority even if the draft
changes. The same edit policy governs the button and the command. A missed
one-off can be rescheduled, while a recurring snapshot remains historical.

The parent spec/transitions-v1.json is the common ordered name/description/API
code source. WPF embeds it; import_transition_catalog.py verifies an explicitly
reviewed SHA256 pin and generates the HA picker/backend vocabulary. Normal checks
cannot advance the pin. The collapsed picker tooltip uses the chosen description.

Library category/item/policy/content reads can wait through library_busy using
eight bounded attempts over at most 2.95 seconds of backoff. This handles shared
WebSocket/worker admission during opening, preserves connection-generation checks
and propagates non-busy errors immediately. Only an explicit idempotent read
allowlist enters that path. Setup retry, prepare, execute and original mutations
retain their existing one-attempt/uncertain-outcome behavior.

All LibraryClient metadata entry points, including raw rotation tab requests,
use the same admitted read path. Metadata reads wait for an existing client
request before dispatch; mutation operations do not enter that read queue or
retry path. One exhausted busy policy probe preserves the verified view for one
scheduled probe; repeated failures still fail closed. Actual collection or
policy changes continue to invalidate immediately. The loopback review transport
preserves native request overlap rather than serializing it, so it cannot hide
tab/policy contention from product-browser verification.

The native Library owner schedules at most four readers or one exclusive writer,
with bounded FIFO admission shared by every caller. Frontend backoff alone cannot
coordinate independent HA participants. Waiting never replays a write. Within one
client/connection/view epoch, identical in-flight reads share one request and each
consumer gets its own copy. Results are removed on settlement; this is no data or
authority cache. View retirement cancels queued reads and delivery immediately,
while an already dispatched transport retains its actual completion and admission.
Pending mutations and their original outcome evidence are unaffected.
A failed Rotation tab activation closes the incomplete tab and clears its pending
indicator while retaining draft values; a later explicit tab open can retry setup.
An old completion cannot close a newly opened tab with a different editor epoch.

Computer management supports the current role-based protocol only. There are no
legacy installations to migrate. The retired per-computer publishing/scheduling
editor, manual Existing data migration page, legacy decoder and Save footer are
removed. A failed initial read remains an unavailable current screen; it cannot
fall back to old permissions or advertise an unconfirmed mode. Role management,
pending original-operation evidence and restored-backup review remain current features.

## Workspace setup failure

An integration-wide setup failure significantly dims/disables the workspace
behind a native alert dialog. The centered 28px heading uses the shared Error
text role; keyboard/pointer access stays within the recovery surface. It links
to HA Settings > System > Logs and the integration settings, explains the
VH-SETUP-FAILED/reference investigation path and retains the Playground draft.
Open logs and Integration settings are Secondary buttons; Check again is the
Primary action. Logs opens /config/logs?filter=vestahome. Both navigation actions
open a new tab so diagnosis/settings navigation cannot discard the retained draft.
The visible guidance is
short, with detailed search/reference help in the log button tooltip. HA's
configured --primary-color feeds the centralized semantic accent role, including
primary actions and title/focus states; physical bit colors remain independent.
Check again reuses the existing capabilities/subscription load owner and disables
while checking. Healthy reload closes the overlay. Disconnect retires its native
dialog. Setup retry and unconfigured instructions stay distinct from fatal setup;
a single unavailable physical board does not disable other loaded boards.

The workspace header is a fixed flex sibling of the main content scroller.
Compact outer/panel padding and collapsed empty notices avoid excess top/bottom
space without reducing standard control sizes. A first accepted read clears
obsolete setup-availability text, while uncertain-send feedback remains retained.
The shorter desktop keeps its title visible while only main content scrolls.

## Standalone Library visual parity

Advanced reuses the current WPF source/preview hierarchy and its 115-DIP transfer
from Source to Preview, within desktop viewport bounds. The reusable SourceEditor
keeps native accessible textarea editing, a light canvas, logical line numbers,
caret position and a separately scrolling gutter. Decoration is bounded to 4096
logical lines; larger source remains fully editable without allocating an
unbounded adornment tree. It never truncates source. Mode-specific Undo/Redo uses
the existing 25-entry editor history bound. Source/history/adornments retire on
tab exit or Library close, and stale close events cannot clear a new session.
The footer contains only the standard Primary Use in Playground action.
Only its tab exists before first activation; hidden Advanced content is not
built or repainted. Reset/disconnect retires the source owner synchronously,
independently of queued native close events. Request processing drains through
one iterative owner rather than retaining recursive frames during sustained
typing. Rendering notification faults cannot strand busy state or start work
after retirement. Fixed request/reply/presentation stages remain available for
investigation without retaining exception payloads or invoking error getters.
Existing official VBML examples are copied from the WPF catalog, including the
3 × 15 Note example. Saved Templates and AI remain deferred.

The native admin command `vestahome/source_preview` accepts mode
(`text`, `vbml`, `template`, `logical_json`), source and action (`preview`,
`format`, `compact`, `repair`). Template preview requires `template_data` as a
JSON object encoded as text. Text and Template accept optional `text_options`.
That object requires exactly
`horizontal_alignment` (Left/Center/Right), `vertical_alignment` (Top/Center/Bottom)
and `unsupported_character_policy` (AutoReplace/Reject). Missing options default
to Center/Center/AutoReplace; malformed options fail closed. Advanced snapshots
these session-local settings and exposes labeled choices without changing the
Playground or explicit VBML/JSON placement. Source and formatted output are limited
to 131072 characters. Preview
returns a complete logical message and replacement count; formatting returns
source only and requires fresh preview before applying changed content. Repair
removes comments/trailing commas only; duplicate members remain errors.
The pure source_preview owner reuses format_text, compile_vbml and LogicalMessage.
Its responder uses HA's executor, a connection-owned single-flight lease and
principal/retirement fences; no publisher, Library store or scheduler is involved.
Cancelling the handler suppresses its reply while retaining admission until the
independent executor worker finishes. Late worker exceptions are observed without
raw event-loop logging; a new request remains busy until actual drainage.
The browser likewise serializes requests and validates only the latest source.
No draft, parser payload or arbitrary upstream error code enters persistence or
diagnostics. Synthetic review changes only the transport/executor boundary.

It covers drafts, browse, Deleted and History without adding wire fields or
fetching private source payloads for decorations. Drag images remove those badges
and retain the existing board-only preview.

Only the scrolling rail owns a scrollbar gutter. Native details
content joins its parent's flex layout so its footer really centers and anchors.
The ordinary Boards footer has Delete and Use in Playground at the right, with
no extra Save a copy action. The owner's subsequent cross-platform refresh rule
supersedes the left-aligned manual button: automatic entry/change refresh and a
conditional far-left recovery action after failed reads, with no Refresh menu. Audit existing
lifecycle and error ownership before removing a button. Normal Playground Save
retains the existing captured-draft, collision and guarded writer owners.
The main dialog defaults to at most 1100 by 835 CSS pixels and remains bounded
by its viewport. The owner specifies desktop use only; retain WPF's desktop
category rail and validate ordinary desktop window resizing and desktop zoom.
This applies to the entire frontend, including Settings and Quiet Hours: no
phone/mobile-specific UX, phone reviews, mobile emulation or phone-sized viewport
checks. Mobile scope requires explicit owner resumption. Existing phone review
artifacts are historical evidence, not acceptance requirements.
The BACK-130 Issue tracks tab ordering, progress and installed acceptance.
Recovery Refresh rehosts each screen's existing read action at the far left of
the black action row, only when needed. There are no title-bar Refresh menus.
The helper starts no separate read loop
or retries writes. Manage observes History metadata only while visible, stops
on close, and preserves selection/preview for equal metadata. Schedules retains
its existing watch. Dirty Settings editors block reload until saved or canceled;
uncertain saves retain their original-result recovery path. Confirmation dialogs
return keyboard focus to a visible recovery action or the current tab.
All Library tabs share one 900 CSS pixel default height, constrained by the
viewport and owner resizing; entering Rotations never changes window size.
The full-width publication footer and scrolling draft remain separate. Compact
Transitions use normal rows rather than inheriting the main composer's subgrid.
The source track remains explicitly visible during composition. Minimum-two
guidance belongs to the empty draft and disabled action tooltips, not a duplicate
line beneath the frame. Timing steppers and Now/Schedule share consistent theme
treatment. The target selector reuses the main board identity/selection picker.
Its target/timing/publish/save arrangement follows WPF;
ordinary Library tabs keep their action footer. Shared carousel occurrence
nodes retain identity and use the existing confirmed-projection motion helper.

Library layout also owns the existing confirmed-order motion helper reused by
Settings and category/card rails. Retained nodes animate only after a confirmed
projection; reduced motion suppresses that animation. Same-session category
navigation and confirmed reorder retain the last verified carousel/counts while
interaction is disabled, then adopt freshly validated content. This is an inert
presentation, never permission or a mutation baseline. Initial reads, known
authority loss, failed reads and changed collection/policy clear affected pixels.
The existing policy/source/revision checks and no-replay rules remain mandatory.
Board drag visuals contain the 210 by 70 preview alone;
existing category targets use a solid outline, while Add uses the dotted/filled
affordance. Escape retires both the visual and the drag owner. Long-name category tracks
have an explicit zero minimum so labels truncate without widening hit targets.

Native HA rotation metadata supplies explicit can_restore/can_purge flags through
the established controller principal and Restore/Purge policy. can_edit still
means active editing and remains false for trashed records. Portable desktop
metadata keeps its existing shape; commands retain normal prepare/execute guards.
Deleted revalidates the selected lifecycle capability before each command and
checks metadata/detail agreement. Unknown actors and dates remain explicit.

## Rotation editor and records

Add, double-click, drag and menu actions use the same insertion decision.
Live sources use the preview target's verified frame. A draft uses its own
frame. Saved sources require the exact visible Library revision and a current
scope on completion. An obsolete preview cannot supply replacement content.

Browser publication records a minimal recovery reference before preparing a
draft or Saved Rotation. Tab session storage isolates the reference by caller
and target context. It contains no message, permit or draft. Validate each
phase against the reviewed request and recheck authority before execution.
An ambiguous reply leaves the original available for exact lookup after reload.
Only a known unsent request or verified resolution releases that protection.

The Rotation picker admits compatible Note destinations in the editor's
current execution mode. Publication and scheduling capture the selection and
recheck it after review. Switching destinations leaves the editor's Board
selection alone and does not reuse its current frame for a different Board.
Saved and Deleted use one section-navigation lifetime. The active Board
projection provides the scoped read when the section or a receipt needs it.

Normal board setup/edit is the only HA configuration interface. The redundant
Shared board settings panel, its enable/refresh actions and unused UI labels are
retired. NativeBoardMetadataSync derives metadata from confirmed native results,
reuses guarded target activation, current server registration candidates and
actor-bound profile receipts, and copies no keys. It matches exact physical Board
IDs, retains existing portable identities and checks UI/connection/collection
retirement. Lost metadata results use original lookup before further changes;
there is no native-save replay or physical apply/publication. Legacy unshared
content remains native. Retiring the panel does not delete shared settings/data.

Opening Rotation reads native target metadata only; explicit Publish/Schedule
activates and rechecks its existing target/executor owner. A standalone HA
administrator needs no enrolled computer. Native target metadata refresh keeps
live preview mapping current without rebuilding or replacing the draft. Activation
retains existing native schedules/receipts and never catches up work.

Boards exposes its category rail directly; Rotation immediately follows Boards,
with the same underline treatment. Rotation's Boards/Rotations headings appear
only when saved rotations exist, retain exactly one open section and cancel idle
category edits when switching. Background metadata refresh preserves that section
while revalidating the draft. On the Rotations tab, only the Rotations expander
offers Add category. The Boards expander remains a source for the editor.
Explicit hidden rules prevent layout display styles
from resurrecting inactive Rotation or Deleted navigation. Deleted retains its
own exclusive sections, shared category spacing and Secondary counts. Rotation's
footer responds to the actual editor width, including a resized category rail.

Native browser Library admission failures produce unauthorized, distinct from
storage failure. Browser administrator review still excludes dedicated/long-lived
API tokens; these cannot certify normal-browser standalone acceptance. Standalone
Library, rotations and schedules do not require a paired Windows computer. Their
installed visual/functionality acceptance remains in the parent BACK-130/066.

The resumed WPF parity pass uses functionality and visual hierarchy together.
rotation-draft-review.js supplies the shared cancel/save/overwrite decision and
blank-name save modal over the editor's existing lifetime and guarded writer.
The new dialogs use explicit Primary/Secondary action families, Accent headings,
25px indented Primary help/fields and right-aligned footer actions. Browse
selection does not hydrate a definition; pencil Edit and double-click share the
same captured-revision load. Collision cancellation retains the entered name
and category; new save openings discard old input. Successful saving uses the
existing transient button feedback, with no routine success status message.
Collision review uses the existing RotationCarousel and logical board renderer
over a validated current point read. All Rotations spans the category tree;
empty folders remain visible and numeric counts share a right-aligned Secondary
column independently of the folder label.
The rotation browser replaces the visible native saved selector with
record-row.js headers and real RotationCarousel previews. Preview windows
bound content retention independently of metadata paging. Header dates omit
time. Author, date and name columns and
upper-right trash/pencil actions share geometry. Rows and nested carousels keep
single selection with pointer modifiers and keyboard navigation. Selected-row
Publish/Schedule use captured saved content, leaving the draft untouched; the
target selector is shared and returns to its original composer order on exit.
Existing original/uncertainty review remains accessible from the browser.
An eligible rotation can be dragged from its name button or row. An empty
rotation follows the pointer as a compact name label. A populated rotation
uses its first board preview when available.

The Save category picker reuses the Board picker's Add footer. The rail, Save
picker and drag-to-create share rotation-category-creation.js: blank naming,
top-level creation, fresh collection/authority/root checks, guarded commit and
confirmed identity. Nested Add retains the parent's input; the editor tracks
every open review dialog so close/retirement dismisses the whole stack. A committed
category remains if Save is cancelled or the subsequent move fails. Unknown
creation never starts the dependent write. Drop-to-create uses a dotted eligible
target and filled Accent hover, reads only drag types on hover and checks the
scoped payload on drop. The move revalidates the exact source revision, permission
and destination. Neither dependent write is automatically replayed.

rotation-composer-layout.js rehosts existing timing, publication and Save controls
into a responsive footer. Name/category fields live only in the Save modal; hidden
state controls remain under the draft owner. The add button uses a centered
vector chevron in its own row. Tab switches return the Board category list to
its destination expander before layout. Only the category lists scroll, keeping
the disclosure headers in place. The lower carousel has the shared empty prompt/preview caption; three old
move/remove text buttons are hidden. Upper activation/context Add and lower
double-click/context Remove act on the clicked identity. Alt+Left/Right and Delete
retain occurrence identity, pixels and transitions, with busy/unresolved/lifetime
guards. Color Field is refused before a source read. Zero/one-board drafts and
retained saved rotations cannot Save/Publish/Schedule; disabled controls explain
the minimum, while retained content stays readable.

rotation-target-preview.js borrows the main selector and current BoardSession.
Native capabilities optionally project shared_board from trusted available
bindings, never names. Exact shared/native identities link the selectors. The
footer paints cached pixels, a logical initial/name and themed connectivity dot
with a stale/connected tooltip. It opens no subscription or polling loop.
Note and Flagship use one status update for the preview title, visual dot
and accessible label. Virtual targets omit the physical observation time.
Disconnecting clears the frame and its connected status together. Recheck
the selected identity and visibility before displaying the preview again.
Unmapped/ambiguous targets, retirement or a session belonging to another native
entry clear old pixels. Portable schedule/desktop target schemas are unchanged.

record-identity.js supplies the name/date stack for rotation rows, History,
Schedule and Deleted board rows. Formatting and actor selection stay with their
existing owners. Schedule repeat/state/zone/ownership/Quiet Hours chips sit
outside that stack and wrap independently. History's publication-kind description
remains accessible without entering its date text. Schedule/History rotation
previews share one timing-caption helper.

Deleted uses separate Boards/Rotations category sections with exactly one open.
The original Board rail is rehosted, retaining its existing recovery owner; both
sections share the Library's adjustable category width. deleted-rotations.js owns
rotation navigation, metadata selection and a bounded definition window, not the
editable draft. Initial refresh stages eight previews before adopting the view.
Scrolling loads missing definitions in batches of eight within a 24-record
window; metadata row shells and selection survive window changes. Category
changes retain current rows until fresh previews pass the owning policy proof.
There are no rotation record-page controls or outer horizontal scrollbar.

Rows use record-row.js with an attribution badge, deletion date/time and real
occurrence carousels. The date does not repeat the actor's name. Board and
rotation previews center independently of the badge, and both lists use the
same top inset. An absent actor remains Unknown author and an
absent historical date remains unavailable; creator, last saver and current user
are never substituted. The connected projection resolves retained Rotation
deletion attribution. Ctrl/Shift and keyboard selection span
metadata rows beyond the preview window. Multiple selection replaces per-row
actions with footer trash/restore; single selection retains row actions.

Restore and cancel-first permanent deletion preflight every captured identity,
revision and permission before the first write. Each existing writer operation
also checks expected collection, policy revision and generation. Only confirmed
results advance the batch generation; uncertainty, denial or changed authority
stops the remaining set without replay. Original receipts remain with LibraryClient.
Refresh delegates to the permanent Library owner and preserves unrelated drafts.
Close, disconnect and refresh retire cached rows, dialogs and selection; both late
successes and errors are fenced from a reopened view. The legacy Rotation Deleted
checkbox/controller is removed. Board scroll-layout parity and native geometry/
focus acceptance remain separate. Repository Issues track implementation and acceptance.

Library rotation categories use the same inline Cancel/Save editor and context
menu as Boards. Outside clicks and section collapse cancel idle edits. Add uses
a fresh naming modal and the top-level root. Empty removal skips confirmation;
nonempty removal uses the shared styled decision with counts. Drag-to-category
uses the first board as its pointer-following preview, scoped identity transfer,
Accent eligible/hover states and exact metadata/revision/generation checks.
Confirmed category actions stay quiet. Section summaries have a five-pixel gap
and a divider. The permanent rename/reparent sidebar fields have been removed.

Ordinary Library generation updates now refresh the catalog without replacing
rotation entry pixels/order, timing or name. A Secondary loading notice replaces
draft/browser previews during source validation, with no routine success message.
The current draft and its dirty baseline are both subject to source visibility
checks. A changed collection/policy, lost source access or unconfirmed validation
still clears the cached draft and its previews. Changed public originals retain
edits without silently rebinding their overwrite revision. Refresh retains pending
operation receipts, restores focus only in its own lifetime and performs no write
or publication. The same checks apply to inactive drafts and explicit refresh.

DOM tests cover state and semantic roles; installed responsive geometry, focus
and screenshot acceptance remain separate under parent BACK-066. The BACK-130
Issue tracks remaining work, sequencing and acceptance. HA AI remains deferred.

rotation-editor.js owns a cancellable Library presentation draft over the normal
Library source carousel, categories and Color Field controls. Its writer is the
existing owned Library writer. Boards/Rotations navigation, independent categories,
ordered occurrences, per-entry transitions and plus/minus timing controls remain
presentation responsibilities. rotation-components.js supplies the same actual
carousel to drafts, schedule previews/reviews and acknowledged History.
Physical targets are explicitly selected; missing targets never select a fallback.
The existing Schedule editor retains wall time, zone, recurrence and original
recovery. The HA editor schedules public Rotations with public Boards publicly.
A private Rotation or included Board requires a private schedule. The editor
retains that floor across drafts and edits, and the server reviews it again.
Only Assistant-owned private entries expose content to the authenticated HA
controller. Other groups' private schedules show timing and a placeholder.
`mixed-history.js` reads the ordered Board and Rotation timeline and supplies acknowledged run pages to the
History tab. Boards and rotations share ordering, keyboard/range
selection and confirmed deletion. Visibility deletion retains exact-operation
recovery after lost replies and never removes execution evidence. Each run page
contains at most 16 acknowledged occurrences with previous/next navigation;
future/uncertain entries never become previews. Close/disconnect retires detached
callbacks. Selecting a publication target also discovers an owned server-side
uncertain hold, without preparing or executing any content.
Rotation element selectors are scoped separately from the owning Library's
category, delete and status controls. A committed metadata write refreshes the
source generation before the existing Library watcher resumes. Central styles
retain source-gallery grid geometry and provide scrollable editor content;
explicit thumbnail dimensions prevent schedule-preview rules collapsing grids.
These offline contracts do not establish native drag geometry or installed HA
runtime/device acceptance; the parent backlog owns those checks.

RotationManagement now exposes show deleted, restore, confirmed permanent
deletion and folder rename/reparent/remove through existing mutation commands.
It clears retained names/metadata on authority invalidation. The actual
disposable browser review exercised save/delete/restore/reload and folder
rename/reparent, including an explicit accessible parent-selector label.
Folder counts/selections use one metadata index per refresh. These changes
do not grant content rights, hydrate Trash or own execution/recovery storage.

## Connected Schedule lists

The Schedule client selects the pending operation for the current scope after
outstanding work drains. An explicitly requested tab takes precedence over
implicit recovery navigation. Reopening the view never resubmits the command.

On the main workspace, Schedule switches the publish controls to inline date,
time, and recurrence. Submitting schedules the current draft for the selected
workspace board. The Playground and Rotations publication controls share the
inline date/time and recurrence builder. Both create schedules through the
existing schedule writer. Existing-schedule edits appear below the visible
Schedule list, with browsing suspended and the selection preview replaced.
The workspace-style board picker remains restricted to admitted targets.
After the verified change is applied, the editor closes and the row's Edit
button briefly confirms the save. Multi-selection hides row actions while
preserving their width. The Schedule summary stays transparent when focused or
selected, so the row itself provides the selection and focus treatment. The
secondary Edit action uses the selected-row button contrast.
Ctrl-click adds or removes a cancellable row from the current selection.
Multiple selected schedules collapse the preview. When one remains, only that
row's verified preview can appear. Clearing the selection hides the preview.

The normal Schedule screen detects connected host status and reads strict v2
`schedules`/`schedule_get` through the existing controller Library carrier.
Read activation never initializes, hands off or mutates schedules and cannot
downgrade to legacy scheduling on the same connection. Missing composition shows
unavailable, without a misleading standalone Enable action.
Metadata-only rows use current linked Name/Accent and role-based action guidance.
HA system ownership uses its fixed Assistant name. Private peer entries retain
timing/recurrence/state and a generic placeholder; creator, author/accent, reason,
message and options cannot enter the UI. They cannot request a preview.
Public previews bind to the captured row/generation and unchanged live policy.
Active lists refresh every two seconds without taking focus; changed authority,
failed reads, close or disconnect retire previews. Shared edits reuse the existing versioned writer and original-recovery owner;
Assistant-created schedules retain their fixed Assistant identity. Reading alone
never initializes or transfers schedules.
Below 700 pixels, schedule summaries and action rows stack without squeezing the
name/date or introducing horizontal scrolling; the same layout serves standalone
and connected Schedule rows.

The `--shared-targets` review explicitly composes real connected scheduling
with disposable synthetic role/settings/binding participants and future entries.
It never starts an unattended scheduler or contacts a board. Normal product setup
does not infer these participants from the review fixture.

## Shared tab theme

Minimize repainting across the desktop panel. Keep stable containers and
controls mounted while their identity and scope remain valid. Update only
changed properties and contents. Skip measurements for inactive views and
avoid reassigning unchanged style values. Preserve focus and scroll where
the same interaction still applies. Retire stale or unauthorized content
immediately, including while a replacement read is pending.

Library installs navigation once on its retained tab strip. Selecting the
active tab is a no-op. During a read, keep the controls stable and apply only
the latest valid destination when the read completes. Changing scope or
entering a protected write invalidates stale navigation. Saved and Deleted
retain their rounded surface during a read. Hide stale rows, empty copy and
scrolling until the new result owns the view.

The HA-only Customization page uses the shared Settings header, scroller and
black footer. Its VestaHome Assistant author badge and name are read-only.
Simple and Realistic preview cards stage a browser-local presentation choice;
explicit Save persists it, while Cancel discards it. Existing preferences default
to Realistic without a storage write. This choice changes bit shading only,
independently of physical board finish and logical colors; no color customization
is offered. Failed persistence restores the previous rendered preference.

Workspace branding is SVG geometry with a primary-theme frame, including the
compact target selector. UI chrome, focus, hover and tooltip borders derive from
the HA primary color; logical White bits and physical White finish remain data.
ThemedTitles delegates legacy title rendering to one view-owned popover and
restores title/accessibility ownership on close or teardown. Author and script
state badges use the same tooltip surface without native title chrome.

Main publication feedback is error-only, red and separated by 10px. Schedule and
History retain their existing admission/execution owners while sharing transparent
record selectors, theme-aware destination bits, inline previews and icon actions.
This is a presentation increment, not complete schedule-feature parity.

Script Attach/Replace uses the common board identity, native script-category
groups, configured script icons and direct/device Area metadata. Optional registry
reads are bounded, read-only and fenced by the popup catalog, generation and
connection. They never change script availability or saved registry identity.
Rows use primary-theme selection; status is a right-aligned tooltip badge.
Attach/Replace are primary actions and removal is an explicit preceding trash
icon. Browsing, selecting and attaching never start the script.

`tab-theme.js` owns tab text, selection, unselected transparency and keyboard
focus across Settings, Sharing, Playground guide, Manage and Library tabs.
Library, Advanced, Manage, Settings, HA subtabs and Playground guide share its
manual-activation keyboard owner: one roving Tab stop, wrapping Left/Right
(Up/Down for vertical Settings/guide) and Home/End focus movement,
and native Enter/Space activation through the existing guarded click handlers.
Arrow movement never reads, changes selection, retires drafts or executes actions.
Hidden/disabled tabs are skipped; modified keys, composition and editor input stay
with their owners. Selected state and stable tab/panel labels follow actual
activation, including asynchronous/busy updates, without stealing focus.

Saved record rows reserve their actual visible action width, rather than a
two-button constant; metadata clips with ellipsis within its own column. Enter
submits the current Saved metadata form once through its existing save owner;
composition, repeat, modifiers, busy/disabled or retired forms cannot replay it.
Row navigation also accepts action-button descendants while actual editors retain
their keys. Rotation-root presentation is Saved; original metadata identity/name
remain unchanged. This pass's Quiet Hours locale-choice changes were reverted
at the owner's request; its pre-pass implementation remains.
Panels retain layout only. Unselected tabs use Primary text over a transparent
surface; selected tabs retain their HA-blue edge/underline and selected surface.
Numeric steppers use HA-blue + and − glyphs in Playground and Settings.

## Shared board form and semantic text

board-details-editor.js composes Add/Edit/Playground fields; hosts retain
authentication, persistence, immutable ID display and modal actions.
Add and Edit both check the entered address and TCP port from Home Assistant.
The plug works before entering a Board ID, keeps the hostname and stays on
Details. Next validates the complete draft and repeats the same check before
authentication. Only Flagship submits special_bit. A failed address check keeps
the draft editable. Show validation errors on the existing form and focus
the invalid address. Ignore stale server defaults so the ID, name, address,
room, appearance, special bit and monitoring choice survive correction.
Do not cache or log rejected input. A successful check still uses the fresh
normalized endpoint from the current setup flow.
Only the active form is mounted so the board name never shares a form with
password controls. Use HTTPS for the Home Assistant session when entering
credentials. This is independent of the board's Local API address.
The shared address action aligns to the input's right edge and starts 20px
above it, with a centered 20px glyph in a 29 by 26px button.
field-validation.js centralizes safe messages, aria-invalid/description and
bold red external labels. Correcting a field clears only that field's error.
text-theme.js owns shared semantic roles from the parent
spec/semantic-text-theme.md. HA headings use blue; the VestaHome settings
heading is explicitly orange. Physical bit colors remain independent.

All product text CSS consumes the canonical --vh-text-* variables directly;
text-theme.js is their only definition owner. The old primary/secondary/error
text-variable names are removed. Filled primary/error actions use OnAccent text;
the darker success-feedback fill uses Primary text, with measured contrast tests.
field-validation.js also handles existing implicit and for/id captions, allowing
Library/category validation to share bold-red captions without inserting wrappers.
settings-text.js owns computer/settings/diagnostics/board-settings messages;
common Save/Cancel/refresh actions retain pinned labels. Distinct authenticated
WPF snapshots are not regenerated as part of this local presentation refactor.

## BACK-055 gateway management

Settings / Sharing uses the product ComputerPanel and GatewayManagementPanel,
with implicit Shared Library, per-computer publishing/scheduling choices and
explicit default-off auto-approval. The retained approval workflow still requires
independent normal-browser consent and original-result reconciliation. Normal
managed setup replaces the separate Library enablement wizard; setup failures and
restore review remain explicit in Recovery. SETTINGS.md owns interaction details;
ARCHITECTURE.md owns authority, commit and lifecycle boundaries. Synthetic browser
acceptance remains separate from installed HA/Linux acceptance.

GatewayCheckpointPanel is part of that same product component, not a parallel
preview implementation. It performs no automatic checkpoint I/O. Explicit
Inspect retires admission, unchecked consent gates Review, and a distinct
one-use Confirm performs recovery or coordinator activation. Strict response
admission compares the original identity/hash/generation snapshot and exact
prepared successor, without rendering submitted HTML. Mode-specific footer actions
reuse shared geometry and do not grow the reserved footer. SETTINGS.md and
ARCHITECTURE.md own review/revocation/recovery limits. Computed checkpoint-state
minimum/maximized/theme/focus acceptance is still required; fake DOM/state tests
are not rendered evidence.

## Shared setup and Save presentation

Local API authentication uses generated AppText labels for shared controls,
backup guidance, verification failures and board layout mismatches. The HA
contract lock records the source commit and file hashes. Frontend tests verify
the generated labels reach the board setup UI. The deployment candidate command
refreshes the pin from an approved WPF commit. Regular builds use the existing
pin.

The token-request external-link icon sits above the token textbox, at its right
edge. Selecting `I already have a Local API key` preserves and continues requiring
the token, reveals the key textbox and copy/save icons, and changes the action
to `Validate and Save`. Backup and submit actions require both valid current
fields; the product fields have WPF's 512-character limit. Only the current key
is copied/downloaded, never a saved credential. Existing-key setup verifies
communication without repeating enablement. HA-specific storage/security help
remains accurate; the token is not persisted. Dismissal, Back and submission
clear secret fields. The existing new-key confirmation/recovery flow stays owned
by HA's native config flow; no stored key is displayed.

Add Board begins with Vestaboard, Note and Note Array cards. Each preview
occupies the same sized slot so the three names share a baseline.
Note and Note Array remain disabled with `not yet supported`. A separate
`use playground` action retains the virtual flow. No device support is implied
by the decorative unavailable cards.

Saved Board and Rotation metadata editing replaces the display row with one
center-aligned name, category, Cancel and Save row. Its category picker reuses
the themed picker and matches the WPF 260-pixel category scroll region with a
fixed Add footer. Escape closes the picker first, then cancels the draft when
the picker is closed. Category selection still feeds the existing draft owner.

Save Board and inline Saved editing use the same category Add footer, separated
from real categories by a divider. Choosing Add restores the prior selection;
creation only updates the draft. Saved Boards and Rotations replace the read-only
row content with one editor row. Name and category align with the right-side
Cancel and Save actions. Save becomes available when valid metadata changes.
Save Board fields have symmetric label insets,
inline category editors retain focus-outline clearance, and Add category has
the WPF textbox-to-actions gap. Diagnostic Refresh joins the common far-left
footer placement. Routine refresh success remains silent.

Verified inline Saved edits and Library category/item reorders also leave the
status region empty, including recovered Saved edits. They do not post routine
saved/order notices. A committed edit whose display refresh fails still explains
that it committed and must not be repeated. Rejected or uncertain operations keep
their errors, pending-original reviews and retry/reconcile controls; suppressing
routine success copy does not change receipt verification or recovery ownership.

Saved/Deleted board and rotation rows and History share appendRecordListFrame:
author/name/date choice, metadata slot and sibling actions. The common style
reserves a 150-pixel metadata slot and a 46-pixel icon, shared gap and 138-pixel
action slot, even when actions are natively hidden. Inline editors expand as before. History's metadata
slot contains its decorative target cue because History has no Library category.
Owners still decide eligibility, confirmation, command dispatch and recovery.

Deleted stages its range/preview through verification like Saved; a current
failure invalidates selection without discarding the list, while a retired read
cannot replace another page. Ctrl-toggle to a remaining record renders that
record's verified preview. History supports Ctrl/Meta+Shift range extension;
row whitespace preserves modifiers and clicking its preview only restores focus.
The computer-role info glyph uses the primary accent via currentColor, preserving
its accessible name, tooltip, keyboard action and dialog behavior.

History background adoption reconciles bounded row nodes instead of rebuilding
every target cue. Selection, surviving preview, focus and both scroll axes stay
stable. Retained actions, keyboard indexes and hover readers use the current
verified scope. Store/session/connection/renderer/display/day changes invalidate
reuse; close, refresh and failed reads release it. Ctrl-toggle back to one record
shows the remaining record's author/date badge. The isolated development command
`node tools/benchmark_history_rows.mjs` uses the pinned Node runtime, actual
HistoryPanel rendering and fake DOM/data; it denies networking and accepts no
production origin, credential or path.

Saved/Deleted initially admit Boards without downloading or rendering collapsed
rotation rows. Opening Rotations has its own fresh policy/generation pair and
uses the Library loading overlay until commit; it never displays a fabricated
empty result. The pending-original fence, category intent and full current-page
fallback remain. `node tools/benchmark_record_tab_load.mjs` compares real eager
and deferred owners with synthetic data, 25ms injected metadata latency and no
network or production paths. These results are not installed HA latency claims.

Explicit `?vestahome_timing=1` enables page-local Debug timings for fixed request
families, read admission, total Saved/Deleted load and usable-ready after the
closing proof plus two animation frames. Normal browsing reads no timing clocks
or emits these markers. No identities, content, request arguments or exception
payloads appear in them; no Information-level or visible status copy is added.

All confirmed Save actions briefly overlay a white check on green without
changing button dimensions or label measurements. Failed, stale and uncertain
outcomes never show success; dialog dismissal and replacement feedback cancel
the transient state. This adds no notifications or persistence behavior.
Flagship boards use six explicitly equal grid tracks for both colored and
letter cells; three-row decorative appearance/Note samples override that track
count rather than changing the logical board geometry.

## Library double-click shortcuts (BACK-075)

Opening Library starts on Graphics and selects/previews the first board after
its detail and collection generation are verified. Empty or failed reads leave
no selection. This does not load Playground or publish; page/category/tab changes
retain their existing selection behavior.

Double-clicking an admitted Graphics carousel card or the current Graphics/Saved
board preview invokes the existing revalidated `use in playground` action.
Deleted, stale, unresolved, editing and disabled targets remain ineligible.
A double-click during the first card selection read waits only for that exact
row/session/view/generation; failed or obsolete reads never activate another
board. Saved name/metadata double-click retains inline editing. Single-click
selection and dragging are unchanged. No publish or Library mutation is added.
Synthetic frontend tests cover routing, asynchronous selection and stale guards;
installed/browser acceptance remains separate.

## Production UI in local review

Filled adjacent action buttons paint their unfocused border with their own fill;
compact row actions remain 36px and standard/footer actions 44px. Focus and
intentional selection/error signals remain separate. Alignment paths fit WPF's 22px logical
bounds with a fixed 1.4px rounded stroke rather than a padded icon canvas.
Schedule/History uses the Library pill-container, inset selection and underline.
Settings Categories omits the built-in Saved identity from rendered rows only;
Saved remains in authoritative ordering and Library/save pickers.
Boards and Rotations use separate expandable Settings sections and the same
inline row controls. The section owner retains one open section and each
section's footer controls. SETTINGS.md owns add/rename/removal, read authority,
empty deletion, modal geometry and local rotation ordering. Settings and the
Library rail share the identity-only order preference and insertion semantics;
the draft category picker follows that order without changing its value.
Category counts remain in their existing columns, right aligned and number-only;
successful category reads clear the loading status without a loaded message.
Boards uses a name/location header with WPF's original room pictograms, an
identity preview and a separate action/status column. Editing uses a bounded
vertical modal with Board name, Black/White board previews, Location and a primary
`save board` action, pinned with WPF. HA Area and automatic-read semantics remain unchanged. Cancel restores
the original draft values; uncertain Save feedback remains inside the editor.
Top/Middle/Bottom alignment share the open-bottom top-and-side frame, varying
only the internal indicator position; Bottom is not an open-top U.
Restore confirmations use an indented bulleted board list. Single-original and
multi-board restore wording is pinned with WPF, without a "nothing is published"
suffix. Only an active Saved replacement requiring a revised name opens this
review. The original-review generation/revision is revalidated; missing or
already-deleted replacements restore directly from the explicit action. Routine
restore success text is omitted, but failures and uncertain receipts remain.
Saved name/time/category share one focus target outside edit mode; editing hides
that target and its hover outline. Hover previews never cover Saved/Deleted row
actions and are suppressed when the inline board is already visible. The category
picker's separated `add` action is centered and button-styled, using customizable
select presentation when supported and retaining native selection semantics.
Refresh is first/far left in popup footers, including Library and Settings' moved
footer owners. Routine category/schedule refresh and category-save/order success
chatter is omitted without removing loading/error/outcome guidance.
Settings use one existing refresh action in the black footer, visible only for a
failed read, unresolved outcome or recovery state reported by its owner. No
Settings overflow refresh menu or inline Retry is added. The button remains
outside scrolling message text; category refresh follows its active footer.
The main workspace failure notice uses the shared red error/alert treatment and
10px of top margin.

HA board Add and Edit share one Area picker. Non-selectable floor headings and
indented room options preserve HA floor and area registry order. Configured floor
and room icons are read from the current hass context; only admitted Area IDs are
selectable. No Area remains selectable and unassigned rooms appear last. Keyboard
navigation skips headings, Escape closes only the picker, and the native popover
keeps it above dialog clipping with light dismissal. Existing hidden select values,
validation and disabled/uncertain guards remain authoritative. This changes no
WPF control, registry ordering or stored settings schema.
Board-editor body content uses equal 25px side insets, an additional 30px control
inset beneath labels and focus clearance within its scroller. Cards inset the
identity board 25px. Black/White choices use WPF's 3x7 decorative samples with
their label on the bits; this does not add a supported board size or alter the
6x22 message contract.

Delete confirmation uses the shared title "Delete this Vestaboard?", an indented
board identity visual and indented storage-specific explanation. The actions are
secondary "cancel" and destructive "delete board" with theme-aware focus. HA's
copy names its connection, entities and schedules; WPF names protected local
connection settings and schedules. Neither implies Saved/History deletion.
After confirmed deletion, refresh native metadata once and, if the deleted target
was active, select the next available physical board or Playground Assistant.
Uncertain DELETE is never replayed. The main board selector uses the same themed
identity row and keyboard/popover behavior as the Area picker.

The setup entry screen keeps the titlebar dismissal and omits its footer cancel.
Import configuration aligns its icon and text in one button. Credential request,
copy and backup actions align beside their fields. Imported authentication shows
the shared Area picker: a name match selects the room; an unmatched location is
an inline validation error and blocks verification until a room is selected.

Library Saved timestamps and Deleted category/Template metadata use the same
10px inset as WPF, with no Type label. Deleted requests optional bounded category
metadata, not full board payloads; archived user category names are preserved.
Saved row category dropdowns end in a separator and `add`. Its existing modal
keeps the complete row draft through Cancel or successful category creation;
only explicit row Save changes the board. A stale row/collection is refused,
and uncertain category outcomes use the existing receipt recovery owner.
Only the category modal's submit label changes to `add`; launchers retain
`add category`. No imported/generated labels or contract locks are rewritten.

Library trash actions use 46px width in footers and compact rows; row
height is independent. The rail Add category retains 10px bottom space, and
Save Board leaves 20px between its category controls and action row. Other
previously approved action-row heights/insets and carousel/category treatments
are unchanged. Local review uses actual product components and disposable stores,
not live HA/device data or a separate mockup.

`date-display.js` owns friendly full-month display dates for Saved, History,
Current/Live status and schedule summaries. Stored UTC instants display in the
browser's local zone; schedule summaries preserve their declared local wall time
and still show the schedule zone. Locale controls month language/date order.
Wire timestamps, time-element datetime metadata and native date/time inputs
remain exact, machine-readable values, not formatted display strings.

The central stylesheet uses WPF's fixed dark neutral palette inside the product's
shadow root: window #111315, card #1B1E21, input/inset #262A2E, neutral action
#3A3F44, divider #30353A, primary text #F6F1E8 and muted text #A8A29A. Accent,
focus and selection use HA blue #18BCF2 instead of orange. This remains dark
under either host HA theme; it does not change HA outside the component.
Physical board finishes and logical bit colors remain independent. Destructive
actions retain red. The hierarchy applies to workspace controls, Settings,
Library, Guide and Manage collections/dialogs.

The Guide centers bit samples within their column, including paired endpoint
samples. Keyboard-reference rows use 44-pixel tracks and five-pixel vertical cell
padding to reduce overflow while retaining scrolling when the viewport needs it.
These are source contracts; actual fit remains an owner visual check.

Guide keyboard-map rows support pointer/focus previews with WPF-sized 60x66
logical bit samples and the shortcut alongside them, including both range
endpoints. The preview stays inside the viewport and dismisses on blur, scrolling,
viewport resize, page change or close. Escape dismisses a visible preview before
closing the Guide. The same cell renderer paints inline and enlarged samples.
Library category context menus contain edit/delete only; category movement keeps
its existing drag and Settings owners.

Managed Schedule and History use the same rounded collection surface. Admitted
empty lists display their existing empty text centered in the muted treatment;
Schedule's not-enabled guidance is centered but remains distinct from an empty
ready store. Initialization stays explicit. Existing live status/uncertain/error
feedback is moved, not cloned, into reserved footer space with the original
actions. Background explanatory prose remains accessible without occupying the
empty collection. No refresh initializes, resets or overwrites a store.

Shared Schedule follows the WPF row layout. The creator and scheduled time sit
beside recurrence, state, privacy and sync indicators. A missed occurrence shows
its reason under the state. The Edit schedule action follows edit or timing-only
permission, and Cancel publish follows the separate cancellation permission.

### Settings and deferred Templates

The workspace Settings button opens Boards, Categories, the deferred Scheduling
notice, Application, Diagnostics, VestaHome and About in WPF-applicable order.
VestaHome uses HA blue between two dividers; About is last. The VestaHome page
is informational only, reserving future setup instructions and synced clients.
[Settings sections](SETTINGS.md) owns category actions, status/privacy and About
resource provenance. Application offers the persistent WPF flap-animation
toggle and integer speed stepper (1–5, default 4). Speed and its arrows disable
when flaps are off without clearing the chosen speed. Turning flaps off keeps
transition preview available, directly showing each group's target tiles rather
than cycling intermediate flaps. The five visual flap intervals match WPF's
PhysicalFlapTiming curve at the authenticated 1671875 checkpoint; transition group
delays retain the separate 1.25 multiplier and are not scaled by flap speed.
Save applies these local preferences, stops obsolete preview/Current motion,
and records them under the version-two browser-profile key. Invalid input
leaves current preferences unchanged; cancel/Escape discards unsaved fields.
Storage denial is explicitly session-only, never a false persisted success.
Editing the form clears obsolete success/error feedback, and rejected saves
cannot retain an earlier Saved message. Application failures show a fixed safe
message, never raw exception text, and do not persist unapplied preferences.
No board content, credentials, identifiers or endpoint enter that preference.
The legacy version-one percentage is converted on read to the nearest 1–5 flap
interval, bounded to that supported range; conversion itself never writes.
Explicit Save creates the version-two value, leaving the original untouched.
Malformed/future values safely use defaults; a bad version-two value does not
resurrect an older version-one preference. Storage failures remain explicit.
The old global finish value is retained solely as a rendering fallback, not an
editable Application field. Committed per-board appearance/default selection now
belongs to the separate HA-owned board-settings authority, never browser storage.
Speed affects local preview/virtual Current flap timing only, never publication
options, group ordering/delay, scheduled messages or physical-board timing. Automatic Live
board motion respects reduced motion; an explicitly requested Preview remains
available. WPF and HA do not synchronize these preferences.

Boards opens first and precedes Application in applicable Settings navigation.
It lists configured names using text-only DOM content, individual Black/White
selectors and WPF's Startup default wording. One explicit Save atomically commits
the complete board draft in HA; Cancel/Escape closes without committing unsaved
fields. An unavailable default stays explicit and is never silently reassigned.
Save applies appearance to the active workspace/previews without switching its
target or editing/publishing its board. The default applies only at initial load
without an explicit/active target. Other views refresh on Reconnect/reload.
Unknown saves preserve drafts and block another Save until explicit Refresh;
late closed/account-changed replies cannot adopt state. WPF synchronization is
explicitly not connected. [Board Settings](BOARD_SETTINGS.md) owns details.
The page links to HA's existing integration configuration for setup/reconfigure/
reauthentication, without duplicating/displaying credentials. It explains Enable
polling system option, listener-owned 30-minute interval, and independent manual
Refresh/post-publication verification. Playground never polls. A custom interval
is not added as an integration option: HA's current official guidance says the
integration chooses that interval, rather than exposing it in an options flow
([options guidance](https://contributors.home-assistant.io/core/integrations/options-flow/),
checked 2026-10-20). The owner selected this native control and fixed interval;
there is no outstanding custom-interval choice.
Scheduling is an explicit later-review notice, not a second quiet-hours editor.
These limits are visible in the UI; Settings is not full WPF settings parity.
The same shipped component serves installed HA and local synthetic review.
The Settings/wording inventory and platform-versus-product-gap distinctions are
recorded in [the source audit](reviews/2026-10-20-settings-wording-audit.md).

Catalog Templates are owner-deferred: Library does not construct TemplatePanel
or expose its tab/deleted-template UI. The authenticated template operations and compilers remain available.
Library backup includes template state and receipts. Library navigation rejects the deferred tab name.

Desktop review refinements use the product components in both hosts. Graphics
has no Browse categories disclosure: its scrollable category rail and
add-category button remain directly available. Colors can wrap within a
minimum-height area without an internal vertical scrollbar; Density includes
native range margins inside its available width. Color mode groups use WPF's
18px separation and 20px configuration insets, with 8px swatch gaps and a 20px
gap before Density. Narrow panes wrap controls instead of scrolling horizontally.
Category rename replaces the original category button in its existing row with
the name input and Save alongside it, restoring the button on cancel/completion.
Single-selected Saved/Deleted board rows lazily expand a centered read-only board
beneath their metadata/actions. Only that row creates a board; multiple/empty
selection and inline editing remove it. Returning from multiple selection to one
revalidates the remaining board before showing it. Graphics retains its separate
preview; expansion never publishes, saves or restores content.
Saved/Deleted and History inline boards share a centered 640px width cap and
the same proportional renderer; narrower viewports shrink them without stretching.
The captured schedule-board preview uses the same cap in its wider editor.
Common Cancel/Close, Schedule, Save-board and category-dialog labels are imported
from the unchanged authenticated WPF source pin. HA window branding remains
VestaHome Assistant, with WPF's lowercase library/manage suffixes. HA-specific
storage/permission/delivery help remains local.
Shared field/action wording additionally pins Category, Name, Recurrence, all six
alignment names, Edit, Deleted, add category and its create/drop help, duplicate
category feedback, Overwrite and recoverable-overwrite help, the ready Schedule
empty state, and logical clipboard validation. Runtime consumers use UI_LABELS,
including dynamically opened move/category dialogs and inline Save editors.
This extends the literal allowlist at the existing source revision; generated
labels are never hand-maintained. Filtered Saved/Deleted empty states remain local
because WPF's collection-wide messages would imply a different scope. History
also includes observed boards, so its empty state must not imply publishes only.
Copy Live needs a later authorized committed-source checkpoint before pinning;
quiet-hours/recurrence choices in other WPF text files need a reviewed source/hash
expansion. Do not replace HA receipts, pending/uncertain operations, authentication,
browser clipboard availability or scheduler-host guidance with Windows-specific
wording merely to share text.
The manage host explicitly routes
Escape from embedded non-modal panels to the manager, after any
inner editor/confirmation consumes it. Non-interactive managed History hover
previews cancel without consuming that same Escape, so they do not require an
extra press to close the window. No action is submitted by cancellation.
Carousel arrows retain their
32 by 72 geometry with visible neutral button silhouettes and hover/focus states.
Boards and the Rotation source picker share a 24-pixel top inset, a
168-pixel carousel row and 230-pixel tiles. Only actual tiles contribute
to horizontal overflow. Arrows and the empty message occupy that same row.
Saved and Deleted lists mirror the gap from the splitter on all four edges.
Save Board uses the same 30-pixel horizontal inset for the name field and
the category picker, including its rendered dropdown.
Cards and both arrows share the gallery's vertical centerline, for a single card
and a full page, while the reserved gallery/preview geometry remains unchanged.
Dragging a card to the existing add-category button retains the source row,
user-only projection and lifecycle state for the same fenced detail/generation
admission as a context-menu move. Opening or cancelling the name dialog does not
mutate storage; Apply still uses one atomic new-category/move operation.
The content column mirrors the actual category-button-to-sidebar inset, including
native scrollbar space, in addition to each side's grid gap. Only the inner
category rail scrolls; Flat Saved/Deleted layouts omit that inset. Insets are
remeasured after category rendering and divider resizing so visible gaps match.
Saved and Deleted measure the open Boards or Rotations rail. Hidden rows and
rows without usable bounds fall back to the standard 8px content inset.
The category scroller reserves a stable native scrollbar gutter plus 16px of
inner end spacing, keeping overlay thumbs outside category borders and counts.
That extra 16px is added outside the preferred category width rather than
squeezing its labels. The mirrored divider/content inset includes the space.
Switching tabs resets the hidden category filter to All categories; Saved must
not silently inherit a Graphics-only category. During navigation the previous
verified pixels remain visible but disabled while item identities, selection and
generation targets are invalidated. New thumbnails are prepared off-screen and
admitted as a complete batch. Failed/stale reads clear old rows instead of
presenting them as current; no stale-content actions or payload cache is added.
Layout/tab visibility commits after the replacement read, avoiding empty-list
flashes and the global disabled-opacity pulse during ordinary navigation.
The busy presentation snapshots only previously enabled controls, including
within-page carousel arrows; they remain disabled during verified reads without
dimming/rebrightening the whole Library. Already unavailable controls stay dim.
Guide keymap bit cells retain native table-cell layout; an inner flex wrapper
aligns multiple glyphs while shared 45px rows keep horizontal rules continuous.
Guide navigation matches WPF's left-aligned rounded category-rail selection,
36px minimum rows and four-pixel row spacing, not centered underline tabs. Body
headings align left in the accent color; descriptive text has WPF's 20px inset.
Library status/recovery information and exceptional commands use the content
overlay; the fixed action footer contains normal screen actions only.
Templates retain their list nodes when selection changes and use fixed editor
tracks so descriptions and preview/status updates do not move neighboring fields.

Delete actions in Graphics, Saved, Deleted, Templates, History, category actions
and Schedules share the WPF DeleteGeometry outline (Shared.Wpf.Presentation,
Themes/Theme.Buttons.xaml), rendered as an inline SVG on a red button. Row/bulk
icons retain contextual accessible names and tooltips; destructive confirmations
retain both the icon and explicit action wording. Reused Restore/Initialize
confirmations clear destructive styling/names. Non-primary footer/row commands
have visible boundaries; History row transfer is a filled primary button. These
are presentation changes, not changes to confirmation or recovery semantics.

Library category creation and move-to-new-category share the compact 420px
"Add Library category" surface, matching WPF's title, unlabelled name field
(with an accessible Category name), and cancel/add category actions. The move
continues to use its existing atomic operation; opening/cancelling does not
create an empty category. User saves
do not receive the marker.

Saved and Deleted place their empty feedback in the center of the inset
collection surface, not beneath it. The exact shared literals from the parent
`spec/library.md` are `no saved boards` and `no deleted boards`, pinned by each
product's regression tests. These locally owned presentation constants do not
rewrite generated imported labels or change the contract lock. Graphics keeps
its separate empty-category wording. Loading clears previous empty feedback;
read failures retain explicit failure guidance rather than claiming no boards.
The Library category rail and idle category buttons are transparent, retaining
selected/hover feedback and existing keyboard focus without boxed idle shading.
Random color mode retains the swatch group's layout space with CSS visibility,
inert/aria-hidden and disabled buttons, without the `hidden` attribute (the
global important display rule would collapse it). Switching random/solid keeps
the same flex children and wrapping geometry. The density slider has no datalist/tick marks;
its continuous 0–100 value, keyboard handling and accessible value stay intact.

dialog-chrome.js owns a common upper-right X. Read-only Close controls move
there; edit/confirmation dialogs retain an explicit Cancel and the X delegates
to that same owner rather than submitting or bypassing disablement. Native
Escape, async receipt handling and focus restoration remain owned by each
existing panel. Nested dialogs use their own controls, not a descendant panel's
Close. No footer Close button is added by the combined manager.

manage-panel.js hosts the existing HistoryPanel and SchedulePanel as non-modal
native child dialogs inside one modal "Scheduled / History" window. It adds no
storage/business model or alternate review UI. Tab changes close the previous
owner (invalidating its session), and same-tab selection is inert. Existing
collection nodes live inside a rounded content surface, with their original
feedback live region and action footer below/outside that border. All remain
under the same panel owner, preserving scoped queries, handlers and focus.
Both tabs reserve one fixed 44-pixel action row with feedback alongside the
buttons, without the earlier separate message row or 96-pixel gap. Long
feedback/actions scroll inside it rather than resizing content. History's empty message
uses the reviewed current WPF label (`no board publishes yet`). Current
owner-approved board presentation wording/casing is centralized in
`board-labels.js`, separately from the older authenticated imported label snapshot.
It covers schedule empty feedback, saved-board deletion, board permanent deletion,
and Saved/Deleted/History/Graphics/Template empty feedback without changing
contract provenance. The matching exact literals have regression tests. Templates
and mixed template/board recovery retain their applicable generic terminology;
no storage/wire names, protocol messages, user content or deferred features are renamed.
Board-only bulk deletion in History and Deleted uses `Delete selected boards`
for action tooltips/accessible names and `Delete selected boards?` for its
confirmation heading, matching WPF. Mixed
template/board recovery keeps generic item wording.
History's footer delete icon starts hidden and appears only for multiple selected
boards in a deletion-capable store, matching WPF. Empty History and a single
selection do not show it; a single row keeps its existing delete action. Busy
or unresolved deletion disables the applicable control without exposing a new
mutation. The footer's reserved height does not depend on icon visibility.
Library omits the redundant catalog/permanent-storage description above its tabs;
status admission still runs before reads. An accepted change between Graphics,
Saved and Deleted clears the previous operation's transient footer status before
loading the destination. Same-tab, busy or unresolved-operation navigation does
not discard feedback or pending receipts. Failures still show fresh error guidance.

The Guide Keyboard Map uses 40-pixel rows, four-pixel vertical cell padding,
20-by-28-pixel sample tiles and 13-pixel tile text, reducing table height without
clipping or hiding scrollbars. The body still scrolls at smaller sizes or zoom.
Its History page describes Playground edit undo/redo, deriving capacity from
the editor's constant, and distinguishes it from published-board History in
Manage. It no longer appends a global snapshot of disabled controls. Classic
intentionally disables step size/delay and their steppers; contextual tooltip
and accessible-description guidance remains on those controls, not in History.
Explicit Refresh still reads current metadata. The window is 980 by 660px, bounded by the
viewport. History expands the single selected row with its full board preview;
multiple selection clears/hides the preview and per-row actions without another
payload read. Only row actions transfer to Playground; the redundant footer
transfer is hidden. Tab, Escape, nested confirmation and X ownership remain
explicit. The former top-level Schedules button is removed; the Scheduled tab and
explicit command-row scheduling action remain available.

The desktop workspace keeps its complete command-row width while both boards
reserve matching 54px left/right tracks and 16px gaps, centering each rendered
board within its rounded panel. The right action track remains unchanged.
An invisible CSS sizing spacer retains the previous six-row footprint so the
smaller proportional board does not shift the command bar or action rows.
Refresh and
Reconnect occupy the upper rail; the Playground Guide icon occupies the lower
board rail, aligned with the command History/Save/Settings rail. The upper board
header contains only its target dropdown, not a duplicate Current board heading,
status label or target-name span. Read health remains separate and accessible.
There is no workspace Board finish selector; the renderer still honors its
Black/White appearance attribute independently from HA theme tokens.

Copy Live appears between Clear and Library. It clones the complete accepted
Live snapshot (including a retained stale observation) into Playground as one
changed-board undo step, selects the first bit and focuses the editor. It never
uses the clipboard, publishes or schedules. It is disabled before any accepted
observation and during a running preview; stop/reset or Escape re-enables it.
The old Copy Current control and clipboard-export handler are removed.

Save offers the same add category command and Add Library category popup used
by Library. Cancel/Escape discards only the category-name draft and returns to
Save; the board capture, save name and prior category remain intact. Explicit
add commits the category through existing mutation/receipt fences and selects
it without saving a board or publishing. Cancelling Save afterward does not undo
an explicitly created category. Errors keep the popup open; unresolved receipts
still block new mutations. This matches the WPF Save flow.

Local transition playback uses a 9.6-fold presentation multiplier, 25% faster
than the previous 12-fold rate, for both Preview and virtual Current. A future
Settings control is local-only and must not be synced. Escape cancels a running
Preview without editing content, moving selection or adding undo history, even
with the Preview button focused. An inner dialog/picker retains Escape priority.
Logical event
ordering, supplied step settings and physical-board commands/timing are unchanged.
The synthetic provider now validates and retains the selected transition options
after a successful publication, just as the installed virtual provider does;
the shared product Current renderer consumes that hint. It is not a separate
animation implementation or proof of installed HA/browser behavior.

The approved bounded Templates tab is also the product's template-panel.js and
template-client.js, served by production template_wire.py/template_store.py in
the disposable review directory. TEMPLATE_PRESETS.md owns starter provenance,
parameters, first use and lifecycle/receipt fences. MIXED_LIBRARY_RECOVERY.md
owns shared Deleted selection, exact Cancel-first review and original-token
reconciliation inside the Library transaction. Source/data editors and AI are not
enabled. Static hosting cannot
provide these command backends; no parallel Templates interface is permitted.

The owner prohibits parallel demo interfaces. tests/frontend/workspace-review.html mounts
the normal workspace from index.js, including the same LibraryPanel and
LibraryClient used by the installed product. There is no review-mode UI bypass,
ReviewLibrary model or alternate Saved/Deleted renderer. The loopback-only
library-review.js transport talks to tools/frontend_review.py's disposable
production catalog repository/wire. The packaged catalog is real product data;
user-created examples and this database are explicitly temporary synthetic data.
Refresh retains them; stopping the server removes the owned temporary store.

The same production Saved/Deleted row actions, metadata, inline edit, selection,
hover, confirmation and receipt handling now drive local visual review. Fixes
belong in product components. Historical scheduling prototype code is under
tests/frontend/archive for test/design evidence only, not product or preview
imports. Product scheduling, History and publication/storage owners now back this
review as well; only its host/provider/clock wake are synthetic. Actual HA auth
and installed lifecycle are not established by this loopback fixture.
Static HTML hosting cannot supply the fixture's storage endpoint: it reports
that limitation and does not call HA or choose another Library UI.

## Desktop help, recovery presentation and scheduling

The Playground guide entry reuses the authenticated WPF shortcut/selection/copy
text, with Keyboard Map, Selection, Copy/Paste and History tabs. The Keyboard Map
uses WPF's left sidebar tab rail and three columns: letter/digit ranges and color shortcuts, then two canonical
punctuation columns. Alias characters are not duplicate map entries; Heart is
shown only on a supporting target, not merely because it exists in the logical
vocabulary. Tab arrows/Home/End use a roving focus; Escape/X restores guide-button
focus. The guide retains 25-state undo/redo and Enter behavior.
HA-only clipboard limitations and unavailable-action explanations remain explicit.
Shared control titles also have accessible descriptions, refreshed as controls
change; the guide exposes a keyboard-reachable inventory of currently disabled
workspace controls. Browser-native tooltip chrome is not a claimed WPF match.

Templates and History use the shared bounded read-only board-hover owner, including
keyboard focus and Escape dismissal. Close/scroll/resize/session/generation changes
fence late results; no hover changes selection, content, Current or publication.
Deleted Templates now share the same typed row list and action grouping as boards,
not a separate named block. Existing exact mixed selection and recovery semantics
are unchanged. History's metadata badge uses the product logical bit renderer.

The workspace schedule command and Schedules management entry mount SchedulePanel,
not the retired prototype. Date/time and Repeat share one row; target, recurrence,
editing and confirmation use the authenticated scheduling owner. Unknown mutation
replies retain the original frozen request for explicit checking and block new
writes. Closing clears drafts without cancelling a possibly committed operation.
SCHEDULING.md owns actual execution/quiet-hours/restart semantics and limits.
Nested scheduling modals temporarily set their owner's native closed-by state
to None, restoring it after the child closes. This prevents grouped native close
watchers from dismissing both levels on one Escape; an oncancel handler alone
does not establish that behavior. The [HTML dialog close-watcher contract](https://html.spec.whatwg.org/multipage/interactive-elements.html#the-dialog-element)
was reviewed on 2026-10-19. Installed Firefox/Chromium acceptance remains separate.

## Desktop editing contract

The compact Save board dialog places its existing category label/dropdown and an
`add` action side by side, with an eight-pixel gap and standard 44-pixel control
height. The dropdown keeps its label/accessible name and shrinks within the
available width; the action retains category-specific help and the existing
modal, busy/pending, cancellation and focus-return owners. Other Add category
surfaces keep their full labels. `SAVE_CATEGORY_ADD` owns this presentation-only
label locally; no generated/pinned shared-label snapshot is edited or implicitly
imported from uncommitted WPF source.

Owner-approved parity follows VestaHome spec/playground-editing.md: 25 changed-board
undo/redo entries with selection, Ctrl+Z Undo and Ctrl+Y/Ctrl+Shift+Z Redo; current-
cell-first Backspace, advancing Delete, range fills, quiet last-row Enter and quiet
exhausted/unsupported direct typing. On either board size the logical insertion
point after typing the final bit is past the end. Forward Delete stays quiet.
Backspace clears that bit and leaves it selected for replacement, restoring
ordinary editing. Undo restores the exhausted state. External multiline text paste remains atomic
and error-reporting. Shift colors are intercepted only without Ctrl/Alt/Meta;
Flagship Shift+H remains H. No unsupported target capability is inferred.
Clear preserves selection, returns editor focus for immediate keyboard Undo, and
no-op edits preserve redo. Palette right-click
focuses the current color; keyboard-open starts at Red; arrows/Tab wrap choices,
Escape/outside click dismiss and return editor focus. Copy/Cut use logical names
or rectangles; Cut changes content only after clipboard write. Numeric enum
ordinals are not clipboard bit names. JSON formatting/order/property casing are
accepted, duplicate aliases/unknown fields remain rejected. Central EDIT_TEXT
owns editor errors and equivalent copy/cut/paste/undo status wording; browser-only
fallback guidance remains platform-specific.

The editing tests read contracts/spec/test-vectors/playground-editing-v1.json,
authenticated from committed WPF source through the existing importer and pinned
contracts/locks/contracts.lock.json. The temporary candidate mirror is replaced by that owned
contract; runtime imports still do not load .NET code. Offline Draft/event tests
do not prove native clipboard/IME, dialog geometry or installed HA browser acceptance.

The first dependency-free ES-module frontend lives entirely under
`custom_components/vestahome/frontend/`. It is not the historical design fragment.
It consumes the authenticated logical commands; it never receives board keys,
origins or native character codes. It does not use external scripts, npm packages,
browser storage, telemetry, source-text/VBML editors or implicit publishing.

## Publish History

The installed workspace's right action-rail History button opens the permanent
History modal. It shows at most thirty newest-first source/name/local-date rows,
with point-read previews on selection or generation-fenced row hover. Explicit use in playground rechecks
the displayed store/revision/item and current draft/target session, loads through
the existing undo stack, closes and restores editor focus. Browsing/preview never
edits, changes Current or publishes. Shared labels/case use the pinned WPF module.
Close/disconnect fences late replies and clears private list/preview content.

First use is explicit in this dialog, with Cancel initially focused. It can create
an empty History only when no database/registration exists; it never repairs or
replaces a registered store. Startup, refresh and Publish do not initialize data.
Without admitted History, Playground publication fails without a Current-only
fallback. Physical acknowledgement is preserved if History persistence fails;
history_status produces a separate warning, never an automatic resend.

Data uses the administrator-only vestahome/history command, bounded worker parsing,
connection leases and administrator/owner post-await checks. Static assets contain
no messages. Local review mounts this component with disposable production
History storage; it cannot establish installed HA acceptance.

Offline client/routing tests cover wire validation, stale/disconnected suppression,
read-only preview and undoable transfer. Actual HA auth/coordinator/browser cases
are authored but unexecuted here: installed rendering, modal focus, revocation and
physical-coordinator evidence remain pending until the isolated Linux gates can run.

## Packaging and access

When HA's frontend is configured, the integration registers code-only static assets
at `/vestahome-static` and an administrator-only `/vestahome` sidebar workspace.
Headless setup does not start HTTP/frontend. The panel remains registered for the
integration's process lifetime, even with no loaded boards; entry unload detaches
streams and disables sending. Static JavaScript contains no private data and is
not itself an authentication boundary. Every data/action command still requires HA
administrator authentication. Browser/HA debug logging caveats in ARCHITECTURE.md apply.

The stable dashboard resource loads the versioned board-card entry point. The
sidebar loader independently starts the workspace and handles startup recovery.
Both share board rendering and session code. Dashboard configuration is
explicit, not an automatic edit of the user's dashboard/resource storage. In a
separately authorized disposable installation, add this module resource:

```yaml
url: /vestahome-static/index.js
type: module
```

Then edit the desired dashboard, choose **Add card**, and select **VestaHome
board**. The graphical editor lists visible targets by name using the existing
administrator capabilities read. Hide removes the board from the picker and from
entity-based card suggestions. A saved card keeps its selected target and resumes
displaying it when the board is shown again. On HA versions supporting custom entity card
suggestions, selecting the physical board's **Connection** entity in the card
picker also offers a preconfigured VestaHome board card. The board is mapped via
its integration device identifier, so renaming the entity does not change the
configuration. The entity contains connection status and a visibility flag. Board pixels
remain on the authenticated Current stream and out of entity history.
The workspace picker, Settings cards, and dashboard labels show the bounded
custom HA device name for either product and for physical and virtual targets.
Removing it restores the configured or default name. Live registry updates keep
the selected target and open Settings draft. A stale native Save requires
a new review after an external rename. Connection and
Refresh remain independently named diagnostic entities.

The workspace's **Add to HA dashboard** action opens a guided handoff for the
selected configured board. The guide automatically reads HA's registered resources
using `lovelace/resources`, with an eight-second timeout. An exact same-origin
`/vestahome-static/index.js` module registration (including an existing query)
shows the placement steps. Loading the workspace alone cannot verify registration.
Missing setup or an unavailable check shows the resource URL and
**Settings → Dashboards → Resources** link. Reopen the guide after changing a
resource. Replace an older revision-specific URL in the existing resource once.
Home Assistant continues to own resource registration.
Late replies cannot update a closed, replaced or authority-retired guide.

Use an editable custom dashboard, such as Home. HA's current built-in Overview
does not support this custom card. The **Open dashboards** action opens
HA's dashboard settings in a new tab. The Playground and its draft stay in
the original tab. Open the custom dashboard and edit the desired view,
choose **Add card → VestaHome board**, review the selected board, and **Save** in
HA. Home Assistant owns card placement and saving.
The action never publishes, edits Current, or writes dashboard/resource storage.

`dashboard-handoff.js` puts a 15-minute board suggestion in the new tab's
session storage. The suggestion contains the board config-entry ID, visual
finish and HA user ID. The browser severs the new tab's opener before navigation.
The documented asynchronous `getStubConfig` hook consumes the suggestion,
checks the user and binds it to the current administrator connection. It makes
a fresh capabilities read before suggesting that board. The URL contains no
handoff data. If session storage is unavailable, the native picker can still
open and the user can select the board there. Missing or
denied targets, disconnect, connection/user replacement and lost administrator
authority retire the intent; late replies cannot restore it. Opening the card
editor consumes it. Subsequent card creation uses normal HA target selection.
An already-open guide pauses during a same-context load or publication without
claiming the board changed. Actual board, entry, connection or authority loss
permanently rejects that guide; returning to the previous target requires reopening.
The guide requires an available configured board and an idle connected
administrator context. Card reads retain their existing server authorization.
Disabled actions expose their reason through an accessible description and
tooltip. Administrator gating matches the existing administrator-only workspace
and capabilities contract, and the guided route includes HA's administrator
dashboard/resource configuration; it does not infer a broader edit permission
from ordinary dashboard visibility. The unversioned
`/vestahome-static/index.js` resource returns a no-store module that imports the
exact versioned entry point used by the workspace. Both surfaces use the same
module graph, including the one-time card intent.

The handoff was checked against Home Assistant's official documentation and
frontend source on 2026-11-22. The public
[card editor contract](https://contributors.home-assistant.io/frontend/custom-ui/card-editor/)
defines `getStubConfig` without `type`; HA
[awaits the result](https://github.com/home-assistant/frontend/blob/9eb51a8c06ddf223a936630591d93d873e6f94eb/src/panels/lovelace/editor/get-card-stub-config.ts).
The official [resource instructions](https://contributors.home-assistant.io/frontend/custom-ui/resources/)
and [dashboard instructions](https://www.home-assistant.io/dashboards/dashboards/)
own registration and placement. The fixed settings routes are declared in
[HA's dashboard settings panel](https://github.com/home-assistant/frontend/blob/9eb51a8c06ddf223a936630591d93d873e6f94eb/src/panels/config/lovelace/ha-config-lovelace.ts);
navigation uses ordinary History state plus HA's
[location notification](https://github.com/home-assistant/frontend/blob/9eb51a8c06ddf223a936630591d93d873e6f94eb/src/common/navigate.ts).
HA's internal add-to-view/select-dashboard dialogs are not a documented external
placement API; this feature does not import them or mutate private frontend state.

For manual configuration, use the config-entry ID (not device ID, hostname or key):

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
keyboard activation and the same min/max/whole-number rules.
Step delay uses 25-ms spinner/arrow increments, matching WPF's Step setting;
its 0 (Device default) and 10,000-ms bounds are unchanged. Step size remains one.
Classic disables both inputs and their steppers. Alignment width includes its divider and
all three 44-pixel controls. Narrow desktop layouts move Publish below explicitly,
without horizontal overflow or overlapping the right rail.

Clear changes only the draft as one undoable edit. Installed and review
Library/save, Schedule/History and Settings use the same production components.
The local review injects only a transport over disposable production stores;
it has no memory-only alternate dialogs or disabled Settings substitute.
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

Fresh installations create Library schema 24 (optimized) for both products.
Earlier formats fail admission without migration or reset. The Saved view uses
a user-only query against the same registered Library.
The panel follows its fully admitted owner's explicit capability. Status/retry
advertises a content-free `catalog` boolean. The client clears it on connection
replacement and keeps catalog/user page types and continuation scopes distinct.

On a catalog installation, Saved requests the explicit user-only projection for
its item pages and category counts. Originals remain in Graphics and recoverable
originals remain in Deleted. Filtering occurs in SQL before paging, never by
discarding originals from a received combined page. All configured categories and
protected Saved retain their identities/order, with user-only counters on Saved.
The client rejects originals in projected item responses and keeps the new cursor
scopes separate. Tab switches refresh counts when the projection changes even if
generation is unchanged. Context/inline-edit admission retains the captured item
projection; pickers and complete mixed-order requests keep their own read scopes.
An empty
Saved filter must not silently admit empty-only removal of a graphics-filled group.
Legacy installations send no new flag. No content is changed by tab navigation.

Catalog-enabled pages identify immutable originals versus user saves. The same
four-visible-thumbnail limit, independent selection read and generation fence
apply to mixed pages. Repeated overwrite retains the prior replacement in Deleted. Generic create or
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
summaries; First/Next controls (plus Previous in Saved/Deleted) visit larger collections without list-all or append
caches. Graphics displays a four-item window within that page, with explicit
Previous/Next thumbnails controls and a page-relative position label. The picker retains protected Saved and at most the current page plus one selected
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
Graphics retains separate revision-checked Rename and Move alternatives. Saved-row
double-click and its row Edit action open a combined inline name/category
draft. Its Save submits one private atomic `edit`, not a partial two-command Apply.
Category creation has empty-name prevention and duplicate feedback.

Saved rows use a separate selection button and sibling Edit/Delete/use in
playground actions in the same order as WPF. Icon actions have shared-label
tooltips and accessible names including the exact board name. User names enter
text/attribute APIs, never HTML. The action group sits to the right, using a
minmax/auto grid; it wraps below the name at narrow widths. Buttons are not nested
and action gestures do not invoke row selection/double-click. Row actions target
their captured identity/revision/page/projection/session, even when another board
was previously selected. Load and Delete reuse existing pointed read/mutation
owners; no cached preview is trusted and no new backend operation is introduced.
Edit reuses the combined inline draft inside that row. Cancel restores the name
button and its focus; editing hides the row action groups. Multiple selection
hides single-row actions, and busy/unresolved work disables them. Saved no longer
shows the duplicate single-item footer actions or separate Rename/Move editors;
the reviewed multiple-selection Delete remains in the footer. Graphics/Deleted
retain their existing footer paths. Layout, native activation and focus cases are
authored but require the deferred isolated browser runner; offline doubles do not
establish visual parity.

Saved additionally requests strict `include_details: true` on its existing item
page, combined with the catalog user-only projection where applicable. Active
user summaries return bounded canonical `captured_utc` and current `category_name`
in the same generation-fenced read snapshot. No per-row category/board request or
whole-collection prefetch is added. Category pages, Graphics, Deleted and point/
generation probes do not request these fields. Query membership/order/cursors do
not change; details are an optional read shape, not a new collection or schema.
Client admission rejects malformed UTC, oversized/missing category names and
board payloads in detail summaries. Native `<time>` retains the exact UTC value
and shows browser-local culture/timezone with numeric year and short time, matching
WPF's local general-date/time intent rather than guaranteeing identical platform
locale punctuation. The name/time occupy the left column, category a bounded
middle column, actions the right; descriptions connect time/category to the name
button without changing its exact accessible name or selection target. Text is
never interpreted as HTML. Narrow layouts stack; inline editing hides the static
category and action group. Native visual/focus evidence remains pending.

The row editor captures the pointed saved identity/revision and admitted page
context; immutable originals cannot enter it. One double-click intent can survive
the same row's slow initial selection read, but not failed/obsolete selection.
The name is focused/selected; category options use the existing bounded page
owner with First/More controls, retained current/off-page selection and protected
Saved last. Paging rechecks the captured generation; a mismatch fences Save
until the draft is closed/reopened. Competing selected-row actions are disabled
while the draft is open. Save changes neither the
board editor nor Current and never publishes. Name collisions retain both input
fields and ask for a different name, not Overwrite. Cancel/Escape or a selection,
page/tab/context change closes the draft; admitted SQL work cannot be cancelled
by that gesture. Busy/uncertain edits disable Save and preserve original receipt
ownership. A committed edit refresh failure explicitly forbids repeating it;
reconciliation refreshes metadata, without another edit. Successful refresh
returns focus to the edited row or the item surface if it left the current filter.

The explicit Delete action archives one selected item. The unmodified Delete key
is limited to Graphics with keyboard focus inside the carousel, matching WPF;
category/footer focus, Saved/Deleted tabs and modified Delete do not invoke it.
Up to five deletion undo references live only while Library remains open.
Ctrl+Z (or the browser-platform Meta equivalent) invokes deletion undo only on
Graphics, with an available history entry and no Shift/Alt, text editing, modal,
pending outcome or busy operation. Redo shortcuts and IME commits are not consumed.
Inputs retain native text undo. Successful undo requests focus on the restored
visible item, or the carousel container when it is outside the visible window.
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
an oracle for permanent receipts/rollback.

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

The current shared library-layout.js shell uses a stable viewport-bounded main
dialog (960 x 800 maximum), not content-dependent height. Its Graphics preview
always renders a full 132-cell board, including Blank when nothing is selected;
transfer remains disabled. Preview labels use the pinned WPF lowercase wording.
The category divider starts at 170px and accepts pointer dragging, Home/End and
10px arrows (Shift: 20px), bounded to 130–360px and available content width.
Pointer capture is released on cancellation/close. A visible 14px grip remains
available in narrow desktop preview panes; it is not removed below 700px.
Width is remembered under the browser-local key
`vestahome.library.category-width.v1` as one integer scalar. Only completed pointer
drags and width-changing keyboard commands write it. Pointer cancellation, capture
loss and closing mid-drag restore the prior preference without saving the draft.
Missing/malformed/out-of-range values fall back to 170px. Blocked storage never
blocks Library use; the current component retains session sizing. The preference
is per origin/browser profile (not per HA user or synchronized), contains no board
data, and changes no HA configuration/database. Resize observation clamps the
rendered width to available space without overwriting the saved width; growing
the pane restores it. Observation stops on close/non-Graphics navigation and
resumes when Graphics reopens. The Graphics gallery
reserves a viewport-bounded gallery slot (60–190px). Its empty-category message overlays that slot rather
than occupying another flow row, so the preview board does not move when category
contents change. Previous/Next flank that same gallery track with 32 x 72px
buttons, matching WPF's placement and size; thumbnail padding reserves their
space. The position status remains available to assistive technology without a
separate visible navigation row. Metadata First/Next controls are separate from
carousel windows and appear only when the admitted page has a continuation or
was reached through a cursor. First is disabled on the first page, Next on the
last; both are disabled while busy or an outcome is unresolved. Empty/failed
refresh clears their old cursors. Color controls retain their own fixed track; the
preview board fits the remaining content track without scrolling out of view.
Empty status paragraphs do not reserve dialog spacing. Saved/Deleted list flow
is unaffected.

At narrow widths, the same four admitted cards retain a 128px minimum width
instead of squeezing their boards and wrapping names into vertical fragments.
The track scrolls horizontally, with single-line ellipsis and a full-name title
and accessible label. Previous/Next reveal successive measured card starts
before advancing to another four-card window or metadata page; backward window
navigation starts at its right edge. Scrolling does not reread payloads, change
selection, clear the detailed preview or mutate Library content. Keyboard
selection reveals its row, and scroll/resize observations update edge-button
availability. Wide layouts still fit four equal cards. The category splitter,
outside arrows, fixed gallery slot and bounded four-payload read remain intact.

Saved and Deleted use wheel scrolling past the list edge or keyboard navigation
to cross pages. Reverse navigation uses the previous anchor and retains category,
lifecycle and Saved user-only projection. Each read requires the admitted
generation and clears selection and range anchors before changing pages.
Paging is blocked while busy, unresolved, dragging or a nested modal is open.
Wheel navigation keeps focus on the list and positions the adjacent page at the
edge from which scrolling can continue. No new read operation or schema is added.

Carousel Previous/Next now cross metadata-page boundaries automatically: forward
opens the next page's first four-thumbnail window; backward opens the preceding
page's last window. Previous/Next disable only at collection edges or while
unavailable, not solely at page edges. Left/Right on the first/last item of a page
crosses and selects the pointed boundary item after successful admission. Home/End
selects the first/last Graphics item in the current category across the collection.
It uses at most one first/tail metadata query, never walks intervening pages; when
the endpoint is already on the current page, it reuses that page. The selected
endpoint still receives pointed read/generation validation. End opens the tail's
last thumbnail window, Home the first window. Failure/late replies cannot select
an endpoint. Saved/Deleted plain Home/End now uses the same bounded first/tail
query pattern with its own lifecycle/projection and pointed-selection checks.
Modified-key ranges/focus remain page-bounded. Navigation retains no page stack or whole-collection
cache: a bounded reverse keyset query supplies the previous page anchor. Both
directions reject changed generation/scope/session before accepting a window;
late boundary selection also checks the exact admitted page object. No board is
published, and payload reads remain at most four per thumbnail window plus a
pointed keyboard selection read. Native browser focus acceptance remains pending.

Add category is a compact 420px, content-height modal with name focus, Enter,
Cancel and validation/error retention. Cancel/close clears the transient name;
successful permanent creation selects the exact returned category and preserves
existing receipts/reconciliation. Unknown outcomes do not allocate a new action.
Category names align left and separate counts align right with tabular digits;
long names wrap without displacing counts. Supplementary move/order controls
are now item/category context-menu actions, not a More actions disclosure.
Right-click or Shift+F10/ContextMenu opens them; arrows/Home/End navigate,
Escape/outside click dismiss, and dismissal returns focus to the originating row.
The permanent adapter retains its exact identity/revision/generation/session
checks and existing receipted mutation path. Demo commands also fence closed,
disconnected, changed-generation and obsolete-row targets. Protected Saved cannot
be reordered. Dropping an item on add category opens the existing explicit
new-category move confirmation; it does not create anything on hover or drop alone.
No separate Move to new category button/drop zone is created in either adapter.

Saved/Deleted now use the full-width flat shell without a category sidebar or
divider. Permanent category filtering remains available under Browse
categories in the content area; it returns to the Graphics rail on tab change.
That optional navigation is an explicit HA addition, not exact WPF parity.
Local review now uses these product rows directly; there is no simpler memory
adapter. The Saved name/date selection button uses stacked text, and the
Playground transfer has the primary action style. Color controls are owned by
the Graphics content pane, not a root sibling consuming Saved/Deleted list space.

The full non-AI source/screenshot comparison, implementation scope and remaining
differences are recorded in reviews/2026-10-18-library-tab-parity.md. A local
in-app-browser demo check is not the deferred isolated HA/browser acceptance.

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
window. Left/Right and Home/End now select across verified four-thumbnail windows
within the current metadata page. Previous/Next and horizontal/Shift-wheel
navigation use that same bounded window owner and preserve a valid focus target.
Ordinary vertical wheel movement is not intercepted. No key or wheel gesture
implicitly fetches another metadata page; explicit page/category controls remain.
This is not WPF's continuous whole-collection scrolling/drag-edge autoscroll or
persisted window/rail sizing. Those platform differences must not be hidden by a
claim of pixel-identical Library parity.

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

The board picker displays Flagship or Note as the product for both physical and
virtual targets. Workspace, Schedule, Rotation and dashboard pickers list
physical targets first, preserving order within each group. A nonselectable
divider appears only between populated groups. This leaves roster, favorite
and fallback selection unchanged. Virtual names and bit initials use Home
Assistant blue in the selected value and menu. The workspace author badge stays visible
when switching between Playground Assistant and Playground Assistant Note.
The picker resolves one visible roster row and activates its editor once.
Moving between two Notes never mounts an interim Flagship editor. Re-selecting
the same target leaves its active read alone. A still-live subscription can
continue to supply Current. A closed stream must obtain a fresh observation.
The picker immediately applies the new target's draft and action permissions.
While Current loads, disabled buttons stop accepting input immediately. Their
previous appearance and the space for status text remain stable until the
selected read finishes, fails or is retired. The workspace marks itself busy
and blocked actions show a progress cursor. Leaving the target or detaching
the workspace clears that state. The transition picker
reuses unchanged choices and its selected graphic across products.
Switching away from a physical Note retains its draft and undo history only
within the same browser authority, entry and shared board binding. The editor
keeps at most one draft per visible physical Note and drops it on Hide,
removal, rebinding or authority retirement. An unchanged draft retains its
Saved Board source for publication checks. Current still requires a fresh read.
The main composer keeps a bold, accent-colored **Playground** heading for
every target. Its live board shows the connection dot inside the lower-right
corner of the housing. A verified virtual target uses blue, a verified physical
target uses green, and unavailable or stale reads retain their separate states.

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
Stored Current and Copy Live always use the complete accepted snapshot, never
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
Timing remains simulated, not firmware/motor evidence. Product scheduling and
History use their server owners; see SCHEDULING.md and HISTORY_DESIGN.md. The old
static Green preview is not updated by local code work and cannot provide these
stores. None of these changes installs an integration on the owner's Green.

## Historical frontend prototype notes (superseded)

The following initial prototype notes are retained as historical context, not
current behavior, status or deployment permission. The actual product components
and storage described above supersede the parallel demo, its 50-state undo,
earlier Enter/paste rules and unavailable scheduling. Playground editing follows
the imported shared contract and 25-state history. Repository Issues track remaining work.

The early synthetic review had a temporary scheduling
UX: Now/Schedule, captured board/transition preview, explicit target, future local
date/time, Once/Daily/Weekly recurrence, visible demo scheduler zone, and editable/
deletable memory-only drafts. No timers, background tasks, storage, HA commands,
retry or scheduled send exist. A draft acknowledgement says only that the demo
retained it in memory; reload clears it. DST/quiet-hours/durable execution remain
unimplemented and are stated in the dialog. The installed workspace's Schedule
action remains disabled, with an explanation, until an admitted backend exists.
This UI request does not resume schedule sync, failover or live execution.

The early synthetic review used library-review.js for temporary Save/Library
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
  Backspace clears the selected bit and moves left. At the exhausted boundary
  it reopens the last bit in place. Delete clears and advances within the board.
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

The Playground copy shortcut exports the selected rectangle. Copy Live is a
direct accepted-board-to-draft transfer, not a clipboard action. Selection/block
placement and atomic overflow rejection remain unchanged. A native copy event
without a writable data channel opens a selected read-only logical-data fallback
for Ctrl+C/Command+C, not false success. X/Escape clears temporary text and
restores editor focus; detach clears it. No programmatic clipboard read, network
action, source logging or automatic copy occurs. Full-width rows followed by
newlines paste without skipping a row; overflow/unsupported input rejects
atomically. Mobile control remains deferred.

Browser API reference: https://developer.mozilla.org/en-US/docs/Web/API/Clipboard/writeText

With one bit selected, native Ctrl+C/Command+C exports the canonical logical value
name (for example Red, A or Blank), matching WPF. Pasting a trimmed, case-insensitive
logical name fills the entire selected rectangle without collapsing it, in one
undo step; a no-op fill adds no history. Multiple bits export a canonical logical
JSON rectangle, preserving colors and blanks. Ctrl+V also retains external text
paste support, without programmatic clipboard reads or cut.
Playground selection copy uses a fallback if a native copy event lacks a writable
data channel. Closing that
fallback returns focus to the board. Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z retain history
without visible Undo/Redo buttons.

Desktop drag, Shift-click and Shift-arrows extend a rectangular selection. Ctrl+A
selects all 132 bits; Escape collapses to the active bit. Pointer capture owns a
drag until release/cancellation; detach clears the active drag. Color, Delete and
single-character typing fill the selection in one undo step. Undo/redo restore
the previous content, anchor and caret. Multi-character text starts at selection
top-left and retains atomic typing rules; alignment still moves the entire board,
not just the selected rectangle.

Unmodified arrows move one cell from the selection's original anchor and collapse
to that cell, including reversed drags. Shift-arrows instead extend/reduce from the
active end, retaining the anchor. Each row/column is clamped independently: left/
right never wrap rows, and up/down at board edges preserve the column. This follows
the existing WPF TryMoveSelection implementation and its forward/reverse/Shift
regression cases; selection-only navigation does not add content undo history.

Rectangle copy uses the existing Windows `version/rows/columns/bits` JSON shape
with logical names, never native codes. Paste validates geometry, exact vocabulary,
field allowlist and canonical JSON spelling before changing content. Canonical
form rejects duplicate members; pretty-printed/escaped alternative spellings are
not admitted by this clipboard-only parser. Up to 8192 characters and 132 cells
are allowed; overflow rejects atomically. Rectangles paste from the active selected
corner (WPF SelectedRow/SelectedColumn), not necessarily the top-left, and become
the new selection. Existing 1x1 JSON remains a block; new single-bit copies use the
logical-name fill path. This is not a new storage/sync wire protocol.

Desktop right-click selects the bit under the pointer and opens a color palette
with the eight existing colors plus Blank. Shift+F10/the context-menu key opens
it for the current caret; arrows/Home/End navigate choices. Right-click within an
existing rectangle preserves that selection. A choice changes the selected bits,
retains the caret and creates one undo step; choosing their existing value
is a no-op. Escape/Cancel changes no content and returns focus to typing. It does
not change Current or publish. Mobile gestures remain deferred.

The transition selector uses themed choices, descriptions, and static 6 × 11
illustrations matching the Windows ordering visuals. Enter or Space opens it,
Tab and arrows navigate, Enter selects, and Escape closes it and restores focus.
Classic is selected initially, disables tuning, and sends no Local API
transition overrides. The step delay accepts whole milliseconds from 0 through
10,000. A delay of 0 uses the device default. The step size and delay limits
below are application limits.

- **Flagship** offers seven choices. The step size limit is 6 for Row, 27 for
  Diagonal, 132 for Random, and 22 for the column effects.
- **Note**, including the virtual Note, offers Classic, Wave, and Drift. Wave
  and Drift accept 1 through 15 columns per step. Physical Publish Now and
  Schedule capture the selected options, and physical Rotations capture them
  per slot. These actions use the matching Local API options. Physical Note
  playback and tuning still require live device verification.

Empty, fractional, or out-of-range settings block Send and Preview and show a
validation error. The controls accept whole-number input and paste.
The complete message/target/options snapshot binds before the awaited send.

The virtual Note keeps its own tuning when the editor switches products. The
open Playground uses the viewer's selected software transition to render
ordinary confirmed Note updates, including a single-Board Schedule. Virtual
Note Rotations use the options captured for the confirmed slot instead.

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

The default `board` alignment mode moves the occupied bounding rectangle
left, center, right, top, middle, or bottom and resets the caret to the first
bit. The `row` mode moves the full occupied span of each selected row
independently and preserves selection. Vertical alignment is disabled in
`row` mode. The selector shares the text colors used by `now` and `schedule`.
Both modes preserve internal blanks and treat every color tile as occupied.
Odd centering favors top or left. All changes from one alignment action use
one undo step, and no-ops add no history entry.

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
theme through the actual HA card and Compose navigation. TODO.md retains historical
evidence. This covers backend-preferred theme selection, not profile-settings UI,
arbitrary third-party themes, native mobile/IME or additional browser engines.

Profile UI cases additionally use HA's actual theme picker and Light/Dark radio
controls at desktop/390px widths, navigate back to VestaHome and reload to check
theme preference retention. Selection/reset uses visible controls, not synthetic
theme events or CSS writes. HA's own preference storage is confined to this
disposable synthetic user/browser context. Page navigation/reload still discards
component-local drafts by contract; theme persistence is not draft persistence.
Current and explicit-send boundaries remain asserted. TODO.md retains historical evidence.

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

Stream and target ownership fence older observations. A late send reply must
still own the selected target and stream to change Quiet Hours feedback or
publication notices. Deferred
unsubscribe functions are released even after component removal or target change;
unsubscribe failures are consumed. Detach removes connection event handlers and
cached Current. A closed stream requires Reconnect; last observed content remains
visibly unavailable until a valid new snapshot arrives. No new polling loop exists.

## WPF desktop source comparison

The comparison baseline is Windows source revision
303859d (PlaygroundViewModel, UnifiedLibraryWindow, GraphicsLibraryView,
SavedLibraryView, DeletedLibraryView and SaveBoardView). This records observable
source responsibilities, not native screenshot/focus certification. Shared labels
still come only from the authenticated importer, not a manually edited module.

| Surface | WPF reference | Installed HA behavior/boundary |
| --- | --- | --- |
| Open Library | Library command selects Graphics | Opens Graphics and starts a new session; Saved is explicit navigation. |
| Gallery keyboard | Unmodified Delete while gallery owns focus; Ctrl+Z on Graphics outside text entry | Same scope, with composition/modal/pending-operation guards; Meta is a browser-platform alternative, not a Windows shortcut. |
| Saved/Deleted keyboard | Native extended-list navigation and selection | Plain Up/Down/PageUp/PageDown crosses one adjacent metadata page; plain Home/End reaches collection endpoints. Modified-key ranges/focus and timed name type-ahead remain page-bounded. Ctrl+Space toggles the caret. Pointed reads/fences precede selection; full native/screen-reader proof remains pending. |
| Save | Name initially focused; enabled Save is default; overwrite focuses Cancel | Enter in the name field uses the existing validated save path; category pickers/buttons keep native Enter. Overwrite has no new default shortcut. Save action uses shared wording/case. |
| Gallery organization | Right-click selects its target; category Edit is inline; drag reorder/move/new category | Captured identity/revision/generation admission remains required; category scrolling and explicit ordering alternatives remain. |
| Deleted | Name/type rows; permanent-delete icon before lowercase restore; extended selection and reviewed bulk actions | Same row action order/type details from bounded metadata; pointed unselected-row targeting, distinct recovery warnings and exact named Cancel-first reviews. Current-page batch selection only; native layout/focus evidence pending. |
| Saved rows | User saves only, local capture time/category, extended selection, row actions, double-click inline name/category edit | Saved has bounded user-only metadata/counts with local time/category columns, page-bounded Ctrl/Shift selection, reviewed bulk deletion and combined inline edit. Edit/Delete/use in playground follow WPF placement/order. Full native extended-list keyboard behavior and rendered verification remain. |
| Desktop command row | Library left, alignment/transitions/Publish, History/Save/settings rail right | Same grouping and imported labels; installed History/scheduling execution remain unavailable. Pixel bounds and native interactions require rendered verification. |

Save and keyboard routing tests use synthetic controls and do not execute browser
default actions or prove focus rendering/IME behavior. Installed browser cases
must verify native Enter/Cancel, negative shortcut scope and restored-item focus.
No change here implements Templates, AI, scheduling execution, History, mobile or
whole-collection selection. Repository Issues track remaining parity priorities and evidence.

## Verification and remaining gates

### Desktop Library presentation and Saved dates

Only the main Library dialog is user-resizable, within the viewport and a
600px desktop minimum where space permits. Its chosen size remains stable across
Graphics/Saved/Deleted and empty/populated categories; compact secondary dialogs
do not inherit resizing. Thumbnail boards fill their tracks independently of name
length. Graphics retains Delete/use in playground in its footer, plus the browser
Close action; name/category editing belongs to Saved and organization remains
available through the existing menus/drag controls.

Category rails and pickers display the complete verified category metadata in
one scrollable list. Saved and Deleted retain bounded item reads. Wheel scrolling
past a list edge or keyboard navigation reads the adjacent page without adding
paging buttons or a reserved strip. Recovery
chrome is absent when healthy, but errors and unresolved receipts reveal the
existing Retry/original-outcome actions. No recovery admission rule changes.

The Library measures its inset from the visible category scrollport, including
its reserved scrollbar gutter, before the category rows arrive. The layout
mirrors the gap from splitter to content at the outer edge on all category
tabs. Only the Saved and Deleted content pane adds matching vertical space.
The category headings stay aligned across tabs. Library and Settings use
`expander.js` to render the shared chevron and label, with space inside the
focus ring. Native details manage their own disclosure state. Mutually
exclusive sections keep their existing button and selection handlers.
Saved and Deleted Board lists preserve scroll during same-category refreshes and start
at the top when the tab or category changes. Keyboard category navigation in
Rotation lists transfers focus once, before any deferred preview read.

Note and Flagship Saved and Deleted Board lists share row reconciliation for
verified pages and updates. A same-category adoption uses the latest selection,
focus, and scroll position, including changes made while the read was pending.
Incoming connected rows wait for the closing authority check. A retained preview
must match the selected record and its revision.

Saved/Deleted show a compact selected count. Their list's accessible description
retains the full keyboard/range/page-boundary guidance without announcing the
entire paragraph on every selection change. Edit icons use a filled secondary
surface and Delete/permanent-delete icons a filled destructive surface.

Owner-approved Saved `edit` commands now refresh the displayed UTC capture field
on an explicit successful Save, including unchanged names/categories when time
has advanced, matching WPF's Saved editor. Identity, payload and order remain
unchanged. Existing records are not rewritten on startup/read. The timestamp and
metadata commit in one revision/receipt transaction; replay returns the original
outcome without sampling the clock again. Invalid clocks and failed transactions
retain the previous record. Standalone organization `rename`/`move` operations
retain the imported lifecycle contract's original capture time; these are distinct
from the Saved editor's combined `edit` command. No schema or migration is added.

Rendered synthetic checks do not establish installed HA/auth, Firefox/IME,
screen-reader certification or native HTML drag parity. Repository Issues track current
evidence and remaining decisions.

The rotation editor reserves one track height with and without occurrences.
Saved Board and Rotation metadata edits use the same row replacement and retain
the normal row's identity and actions for cancellation. During a Saved move,
the Deleted view can capture an ordinary Board or Rotation recovery action.
Permanent delete opens its confirmation immediately. The queued action waits
for the move's verified settlement and rechecks current authority and the
captured revisions before any write. An unresolved move stops that handoff.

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
The Add Board review seam accepts synthetic address checks without network I/O.
Use `http://note-bare.synthetic.invalid` or `http://note-wrapped.synthetic.invalid`
to feed a valid Note-sized response through the real decoder and show the product
mismatch error. `http://malformed.synthetic.invalid` and
`http://invalid-code.synthetic.invalid` exercise distinct malformed responses.
These paths retain nonsecret details for Back, clear secrets as the product form
does, never register a physical board, and never retain entered credentials.

Pure JS tests cover atomic editing/overflow, geometry, history, snapshot binding,
stale replies, disconnect/reconnect, duplicate admission and cleanup. HA tests
cover metadata/refresh auth and registration calls with fake HTTP/panel adapters.
Additional HA-001 tests exercise the actual HA static router, packaged module
paths, missing/traversal rejection, panel registry and administrator filtering,
including registration before/after frontend readiness and repeated setup.
These construct a non-listening HTTP application and resolve requests in memory;
they do not start HA's HTTP component or load HA UI assets. Missing-file response
preparation uses only aiohttp's in-memory writer/transport doubles, not sockets.
Repository Issues track hosted execution and acceptance.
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

## Permanent Saved selection and bulk deletion

Saved/Deleted name buttons admit ArrowUp/ArrowDown, Home/End and PageUp/PageDown.
Plain Up/Down crosses an available page edge. Plain PageUp/PageDown carries the
viewport-sized distance into one adjacent metadata page when needed; the new
index is clamped to that page, so even a large viewport never walks multiple
metadata pages in one key action. Page jumps use rendered viewport/current row
height with bounded fallback. Plain Home/End selects the first/last item of the
current category and view across the collection via one bounded first/tail query,
or reuses current metadata when the endpoint is already on the page. Saved keeps
its user-only projection; Deleted keeps its deleted lifecycle scope. Modified
keys remain current-page operations. Crossing clears old selection/anchors before reading and selects only
the pointed new-page item after read/generation validation. Page/session/scope
identity must still match after the page operation finishes; stale or failed
handoffs cannot select or advance row focus. No queued held keys or hidden
cross-page bulk targets are introduced. Short typed prefixes use
the shared ordinal name comparator, expire after one second, cap at 80 UTF-16
units and wrap at most once through the current page. Repeated letters cycle
matches; uppercase Shift typing selects one match rather than creating a range.
This is list navigation, not the deferred collection-search feature. Metadata
replacement, connection/session/modal or pointer changes reset transient input;
no typed prefix is persisted. Plain navigation keys select one pointed item and
Shift extends from the retained
anchor (or focused row when no anchor exists). Ctrl+navigation moves focus only,
without a point read, preview change or selection change. Ctrl+Space toggles the
focused row; Ctrl+Shift range keys union their range with the existing selection.
Plain Space selects one row and prevents a second native-button activation.
Enter and Tab retain native button behavior. Meta is the existing browser-platform
control alternative; Alt and simultaneous Ctrl+Meta are not captured. Modified
keys never cross a metadata page or fetch the next page. A focused item surface after
deletion can resume with arrows/Home/End; off-page or detached rows cannot.

Navigation invokes the existing pointed Saved/Deleted selection readers, including
revision/type/lifecycle and page-generation checks. Successful Deleted selection
now restores row focus just as Saved does. Busy or uncertain work queues no held
key actions. Text/select/contenteditable, IME, inline editing, child modals, row
action buttons and categories keep their existing behavior. No keyboard change
adds Delete/undo on Saved/Deleted or bypasses batch confirmation. These custom
buttons are not proof of full native list/screen-reader parity.
Visible instructions and name-button aria-keyshortcuts advertise the supported
keys. Offline ownership/routing cases and authored native key/default/focus cases
are distinct; installed browser execution remains pending with CI.

Saved/Deleted name-row hover opens a separate 330px logical board tooltip after
a cancellable 400ms delay. It performs one typed point read followed by a bounded
generation probe, with identity/revision/type/category/lifecycle and mounted
session/page checks before painting. There is one scheduled tooltip and one
retained read, no hover queue, collection payload cache or automatic retry.
Foreground actions cancel the visual owner and drain an already-admitted hover
read before using the same private client. Leave, pointer-down, scroll, drag,
viewport resize, page/tab/modal changes, close and disconnect hide/release the
preview and fence late responses. Escape closes a visible tooltip first, not the
Library. Keyboard users retain explicit selection previews; focus-only navigation
does not start hover I/O. Tooltips never select, load, restore, delete, publish or
alter Current/Playground, and hover errors cannot replace mutation outcomes.
Rendered tooltip geometry and real pointer/default-key behavior remain authored
native acceptance checks, not claims established by offline doubles.

Saved reuses the page-bounded Ctrl-click toggle/Shift-click range calculation
used by Deleted, without mixing their selections. Successful selection rechecks
the user-only generation and returns focus to the clicked row. One remaining
selected row owns the normal actions; multiple selection hides single-item
Load/Edit/Rename/Move/Delete and disables dragging, exposing a shared-label Delete
action instead. Double-click cannot edit a multiple selection. Page/category/tab,
close and connection changes clear selection; no cross-page selection is retained.

The batch action opens a named, Cancel-focused review of exactly the selected
saved user IDs. Confirmation sends one frozen `delete_selected` descriptor with
its exact generation. Both legacy and catalog owners validate the full active
user selection before writing, then archive all or none in one existing receipted
transaction. Linked overlay
revision changes share that transaction, but original visibility/associations
are not implicitly restored or detached. No schema or content-cap change occurs.

Each archived item retains its payload, capture/order, category-name snapshot and
deletion timestamp, advances revision once, and remains recoverable in Deleted.
Name reuse during recovery gets the existing free-name suffix; newer items are
never overwritten. The batch does not populate the five Graphics single-delete
undo actions. The 64-ID request budget is separate from the 32-row current page
and is not a Library capacity limit. Replies/reconciliation return a count only,
with no payload/reference array; the client verifies the count matches the frozen
selection. Unknown outcomes block new work and never auto-retry. A committed
refresh failure says to refresh rather than repeat deletion. Neither review nor
completion changes Playground/Current or publishes. Native browser cases are
authored only while the isolated runner is deferred; offline routing tests do not
prove rendering, native focus or full WPF extended-list keyboard parity.

## Permanent Deleted selection and bulk recovery

Deleted uses the WPF row structure: exact name, `Type Saved`/`Type Graphics` detail,
then a permanent-delete icon and shared lowercase `restore` action. Type/Restore/
permanent-delete wording and case come from the existing authenticated, pinned
WPF AppText snapshot via the explicit importer allowlist; no source revision/hash
or behavioral contract changed. Details use the already bounded typed item page;
there is no payload read, timestamp invention, category cache or database change
for rendering these rows. In particular, WPF's Deleted list shows asset type, not
Saved's capture-time/category columns. HA does not fabricate those for originals.

Sibling action buttons capture their own row, including an unselected row, and
revalidate revision/type/category/Deleted lifecycle plus the page generation and
session before acting. Purged originals cannot acquire a review. Single-row
actions hide during multiple selection and lock while busy or outcome-uncertain.
There is no Deleted Load action.

User restoration uses the existing collision-safe restore directly and reports
the resulting current name. Original restoration always opens the named,
Cancel-focused review warning that an active replacement can move to Deleted.
Permanent deletion of either type always reviews the exact name/type first;
saved-board content loss and original package/reserved-name/active-replacement
preservation have distinct warnings. Captured original generation is retained for
confirmation; a later page generation cannot replace it. Commands remain existing
typed user/original operations. A committed refresh failure explicitly forbids
repeating the action; retained single-action capture supports original-receipt
reconciliation after review closure, without a new mutation. Purge completion
does not reread a removed payload and removes only that identity's undo reference.
Named review uses text APIs, never user HTML. Current/Playground are unchanged;
nothing is published. Offline routing tests and authored mixed-row/cancel/reload
browser cases remain separate from pending native rendering/focus evidence.

Multiple Deleted selection also exposes a trash action before Restore all selected,
matching WPF's action order. It opens an exact named current-page review, focuses
Cancel and warns that saved contents cannot be recovered. Nothing is removed until
explicit confirmation. Active replacements and unselected items remain unchanged. There is no purge-all
or cross-page implicit selection. Confirmed purges remove only matching entries
from the five-deletion undo stack; stale IDs still cannot resurrect payloads.
Receipt reconciliation reports its original affected count without reading purged
payloads. A later display-refresh failure explicitly says deletion committed and
must not be repeated. No automatic retry, Save/Publish or board request is added.
The authored installed cancel/confirm/reload case remains unexecuted while CI is
deferred; offline DOM checks are not native focus/layout proof.

Deleted rotation confirmation captures the exact identities and revisions. A
Saved move from another client can advance the Library while confirmation is
open. Confirmation revalidates current authority and the captured deleted
targets, and submits against the newly verified generation if those targets
are unchanged. A changed target refreshes the view for a new selection.

During an admitted Saved Board or Rotation category move, the latest Library
tab choice loads at the next verified receipt boundary. Its reads use the
existing connection before the next item prepares. The original move retains
its captured targets and fresh write checks even after the source view retires.
Mutation controls stay gated until settlement. The visible catalog is then
refreshed only if its generation needs to catch up.
Ordinary Deleted Board restore and purge checks tolerate an unrelated peer
generation advance after exact-target and current-policy validation. The
Deleted list can queue one disjoint ordinary row action behind a single
Restore. Purge still opens its own named confirmation. A stale target, changed
authority, retired session or unresolved original prevents dispatch.

Deleted supports native-button Ctrl-click toggles and Shift-click ranges on its
current metadata page. Pressed state and a selection-count/instruction status are
explicit. Changing page, category, tab, connection or closing Library discards the
selection; there is no hidden cross-page selection. More than one selection hides
single-item Restore/Purge/Load and shows WPF's shared `restore all selected` label.
User deletions alone never expose it. Refreshing
invalidates the previous snapshot before reads; failed, stale or detached reads
cannot retain its availability. Legacy user-only stores do not issue this query.
Opening the action obtains a fresh exact snapshot for confirmation; availability
is not mutation authority. It does not traverse or load the user's whole Deleted
collection. An empty snapshot makes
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

Color Field uses the same 0–100% density control on Note and Flagship.
Random mode chooses Red, Orange, Yellow, Green, Blue, Violet or White. Black
remains a solid choice and stays selected when switching back from random mode.
Mode and color changes keep the seed and the positions of all occupied cells.
A density change renews the seed.

The Python and browser tests exercise both products for each of the seventeen
shared cases. The imported vectors still describe eight random colors. They
provide the inputs, placement and solid results while the tests use frozen
seven-color sequences for the random results. Remove
`tests/fixtures/color-pattern-random.json` and compare all cells directly
when the seven-color vectors are imported from approved source.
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

## History management acceptance (HA-003)

The authenticated History dialog puts the target's initial bit at the left of
the row, followed by publisher and name/date. It uses metadata-only rows with
sibling Delete/use in playground actions, extended Ctrl/Shift selection, a count,
Cancel-first single/bulk deletion confirmation and post-deletion adjacent focus.
Only one selected entry may transfer to the draft. Installed History requires
the current typed schema. Uncertain deletion keeps
the frozen original request across modal close/reconnect and offers Check original
deletion, not automatic retry or a new token. HISTORY_DESIGN.md owns the storage
and receipt bounds. This surface is not mounted by the disconnected static demo.

Offline tests cover routing, exact-set freezing, response validation, selection,
confirmation and focus targets. The authored isolated HA/browser scenario covers
Shift selection, hidden row actions, Cancel focus, confirmed exact bulk deletion,
surviving-row focus, reopen and unchanged Current/draft. It remains unexecuted on
this Windows host with CI deferred. Native rendering, spoken output and actual
installed database acceptance are still required; do not call routing doubles
browser proof or deploy an old prepared package as if it included this change.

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
## Confirmation and row-feedback follow-up (2026-10-26)

Library carousel rename is headed `edit board`, with current owner WPF collision
copy pinned in local presentation labels. Add-category and rename errors follow
their name field, before the footer, and use aria-invalid with red border/focus
and a theme fallback color. Typing clears stale validation. Carousel context
edit/delete remain simple text; extra item paging is hidden in Boards while
thumbnail/keyboard navigation remains. Move/order completion omits redundant copy.
Saved/Deleted and Schedule/History selection/focus cover complete rows including
actions; metadata hover does not add an inner outline. Deletion review descriptions
match WPF and permanent board lists show names without saved-board suffixes.
History deletion uses `Delete history?` and `This permanently removes the selected
publishes from history`, with standard right-aligned cancel/delete footer buttons.
Existing admission, protection, confirmation, receipt and recovery behavior stays.

## Collection and Settings row consistency (2026-10-26)

Saved, Deleted, History and Schedule use complete-row focus/selection and the
same divider/padding treatment. Hover tooltips show only the board; their name
remains available as the accessible tooltip label. WPF help-copy newlines are
preserved in HA paragraphs, including the overwrite category/position note.
Clicking outside an idle inline Saved/category editor cancels its draft without
saving or swallowing the destination click. Busy/unresolved work and nested
category dialogs retain their existing ownership.

Settings Vestaboards retain a local selected-row indicator and show whole-card
keyboard focus. Category rows have dividers, whole-row edit focus, counts moved
80px left in total and red invalid-name focus after a save failure. A fixed 160px
action track keeps every count in the same position in idle and edit modes. Confirmed reorder
results reconcile retained keyed rows, update captured metadata/revisions and
animate their movement for 140ms; reduced-motion preferences disable animation.
No optimistic reorder, retry, transport, persistence or publication behavior is added.

History hover also uses the complete row as its above/below preview anchor,
leaving row actions unobscured. Name-button hover cannot paint an inner border;
hover, selection and keyboard focus belong to the complete row. Saved inline
editing allocates one quarter of the flexible field width to category (half its
previous share), with the mobile single-column fallback retained. The category
picker Add entry uses centered block text, avoiding native option flex alignment.

The 2026-10-29 owner parity follow-up uses neutral selected collection surfaces,
selected-row edit/default/Restore borders and white trash glyphs. Board cards
group delete/edit/default with a filled Secondary Test connection action below; Add is accent.
Category inline editing keeps the same 70-pixel row and distinct Cancel/Save
families. Category and Library-item drags retain an opaque in-page preview following the
pointer, with a transparent native drag image. Drop, drag end, Escape and panel
cleanup remove the preview and its document listeners; Add-category drop targets fill with accent. Category-name
errors reserve 44 pixels before validation. Saved/Deleted remove the inherited
button gap between name/date and keep the paging strip inside the list border.
HA Colors/Density/random/solid captions use Primary; swatch focus/selection reads
the same physical-color token as its bit. Color Field swatches are hidden and
inert whenever another board is selected or the Library closes; their reserved
geometry remains stable. These are presentation changes over
existing clients/receipts, not an integration backend or role/private UX redesign.

Carousel navigation uses symmetric 20-pixel vector chevrons centered in its
32 by 72-pixel buttons, avoiding text-baseline offsets.

### Grouped computer overview

The role-bound VestaHome page groups computer summaries by canonical ownership
group. Each card shows one common role and each member's approval state. Details
opens role, access and linking/replacement sections; Back returns to the grouped
overview and moves keyboard focus to its heading. Enrollment and ownership IDs
stay in collapsed Technical details. Technical details and About roles use the
shared circled-chevron expander. The info button beside the role dropdown opens
the shared permission matrix for User, Owner and Admin and returns focus
to the button on dismissal. Opening the guide does not submit a role change. The
legacy Sharing tabs and redundant subtitle are hidden in role mode.

Group cards use the inset surface for contrast and indent computer summaries
beneath the shared badge/name. Optional validated `group_customizations` carries
display Name/Accent only; missing metadata uses the shared unknown badge and
"User name unavailable", never an HA account or enrollment label. The preview
provides fictional group profiles; normal profile publication and linked-client
convergence remain BACK-081. No display metadata changes management authority.
Details place the shared identity and icon Back action in the fixed page header,
restore the overview introduction on Back/close, align role/link control bottoms,
and place access actions at the right. Role guidance uses indented Secondary text.
The empty technical pairing-request status is hidden in role mode; actual pairing
review controls retain their existing guarded flow.

Approval required is deliberately distinct from an online/offline or pending
enrollment claim: the status contract exposes approval only. Existing reviewed
operations, resulting-role/private-access warnings, restore holds and uncertain
original lookup remain authoritative. Opening details never sends a management
change. Refresh discards a selection that no longer exists. Standalone setup
retains its existing flow; this screen does not activate private Library or
connected scheduling views.

For a disposable visual review, run the pinned Python runtime with
`-B -W error tools/frontend_review.py --port 8772 --physical-board --connected-computers`,
then open Settings → VestaHome. The fixture includes a linked User pair, an Owner,
an Admin and a computer requiring approval. Its synthetic actor/data boundary
uses the production role store, request parser, reviews, commits and original
receipts on the retained worker. The rest of the preview retains its standalone
Library fixture; this is management-screen evidence, not connected enrollment,
Library privacy or installed HA acceptance. No production data or credentials
are loaded. The server erases its temporary stores when stopped.

### Owned Library reads and prepared writes

Explicit connected host status selects presentation-filtered version-two Library
reads. The controller can review and manage private Saved and Deleted records.
The client rejects incomplete ownership and private system-owned records. Other
computer groups cannot read private records, even with the Admin role.
The same connection cannot silently return to legacy reads. Save, edit, delete,
restore, category and drag actions use the v2 writer. Playground Save submits
the captured draft and checks for name collisions. The separate Copy command
uses an exact source revision. HA creates public system-owned records, so a
controller cannot use Copy on a private source.

The writer freezes the exact command, payload, collection and generation.
Simple metadata edits can use a direct request. Reviewed operations prepare
on the authenticated connection and recheck live policy before execution.
Overwrite review shows both previews. Permanent deletion requires confirmation
for the reviewed selection. Cancellation or changed authority stops execution.
Closing the dialog or reconnecting retains an uncertain operation. A same-tab
reload can recover its reference, expected receipt and review scope. Lookup
never resends the command or continues an interrupted batch. If the receipt
is missing, acknowledgment requires a bounded review of the affected records
and a fresh check of policy and the original outcome.

While the Library is open, a scoped one-second metadata check defers during
foreground work and clears rows, counts, previews and hover content after changed
generation or failed access. Closing cancels the timer; late replies cannot
populate a closed/replaced view. The timer does not issue board reads or replay
mutations. Both review modes use the production connected Library host,
controller adapter and prepared writer. Standalone review supplies a virtual
target through the native Current and Schedule owners. The `--shared-targets`
option adds synthetic public and private peer records and a fake physical
publication target. Current readback for that target reports unavailable.

## Inline-preview and Library lifecycle follow-through (BACK-068 / BACK-111)

The Saved and Schedule row owners each define their preview width once, sharing
the host's 640px cap and reserving 38px for the external author badge. Their
responsive rules do not redefine that width. History and the Schedule editor
retain the common board-width rule. At 700px and below, Saved metadata/status
and History actions stack rather than collapsing the title column.

Actual product components were checked at 1200×900 and 480×900 through the
loopback synthetic review, without HA or a board. At normal width all three row
previews measure 640px. At 480px Saved/Schedule/History measure about
240.9/247.7/261.7px, retain 132 cells and have no dialog horizontal overflow.
Saved and Schedule external badges fit their row bounds. The narrow History
caption grows from zero to about 164.6px; Saved's grows from about 44.7 to 202.7px.
Parent artifacts/back-068-{saved,schedule,history}-480.png contain proof.
The owned fixture intentionally has no live Current provider; that stale state
is not device/runtime evidence. Installed/browser-platform acceptance is BACK-066.

LibraryPolicyWatch is the first bounded BACK-111 extraction. It owns one timer
or in-flight policy read, exact epoch/session/scope identity and late-reply
retirement. Closing/resetting/disconnecting cancels its context. It never owns
DOM or content records; LibraryPanel retains the single invalidation path that
clears visible private previews, selection and counts. Busy writes defer polling.
A changed policy or current-session failure clears once; stale successes/failures
cannot affect a reopened page. Module packaging uses the existing private-preview
manifest. Dialog, hover and selection ownership remain follow-through, not a
claim that the entire Library module has been decomposed or made faster.

The next BACK-111 increment moves Saved/Deleted hover reads and rendering into
LibraryHoverPreview. It owns the delay, current request, viewport resize callback,
transient surface and retirement. LibraryPanel supplies eligible row context and
the existing client/logical renderer; it retains selection/mutation policy.
Detail identity/revision/type/lifecycle/category and a fresh page generation must
still match before display. Inline previews suppress duplicate hover surfaces.
Close, reset, disconnect, drag, pointer leave and foreground actions retire hover;
foreground work awaits the one retained read before using the client. Cancellation
hides/clears private preview/title content and removes the exact resize callback.
Synchronous reader failures also release ownership. Existing hover placement and
the 400ms delay are unchanged. Private-preview packaging includes the module;
dialog/selection extraction remains follow-through. The complete frontend gate
passes 629 cases; this is not a new native pointer/rendering or performance claim.

The context-menu increment extracts LibraryContextMenu. It owns the transient
origin, choice buttons, keyboard navigation, outside/cancel dismissal, viewport
subscription and conditional focus return. LibraryPanel retains eligibility,
point/revision/generation validation, selection and command dispatch; no durable
intent or original receipt is moved into presentation. Reopening first retires
the previous menu; detached buttons and old resize callbacks cannot act on the
replacement. Failure to present clears the private target and choices. Close
before installation remains a no-op. Existing geometry, wording and category/
item routing are preserved. The packaging manifest includes the real module.
Focused tests use DOM doubles, not native pointer, focus or rendering proof.
Inline-editor, nested-dialog and selection ownership remain BACK-111 follow-up.

LibraryInlineEditors now owns Saved/category draft DOM, input callbacks,
validity, retirement and conditional return focus. The panel still owns fresh
point/category/generation reads, naming, durable writes/originals, refresh and
nested category creation. Closing clears draft fields; detached callbacks cannot
save/cancel/page a replacement. The existing Saved draft survives its nested Add
category workflow, including the admitted epoch/generation rebase. Validation
errors keep the active draft, and committed-but-refresh-failed remains committed.

LibrarySelectionContinuation owns exact item/category tickets and deferred
native double-click actions. Replacement/cancellation cannot retire another
ticket; connected/open/row/epoch/session/view/generation checks still fence the
continuation. Library close retires both tickets. Four new regressions cover
retired Saved/category callbacks, stale/replaced/cancelled tickets and reentrant
admission during completion notification; existing panel interaction cases
remain. Private-preview packaging includes both actual
modules. This is DOM-double lifecycle proof, not native focus/rendering or a
performance claim. Nested modal/confirmation ownership remains BACK-111 work.

LibraryDialogLifecycle now owns the common Library modal markup, opening and
retirement, busy Cancel/Escape guards, input/status clearing and conditional
focus return. The panel retains operation epochs, domain references, parent
relationships and recovery command wiring. Save, overwrite, category, edit and
purge openings all use the same owner; nested category creation preserves the
parent Saved/Save draft. The retained inline draft is rebased once on child close
and receives focus directly, without the previous intermediate focus hop.

Late/duplicate native close events cannot clear a reopened surface or retire it
twice. Reset/disconnect/suppressed closure and detached or disabled origins do not
restore focus. Failed presentation does not retire unshown state. Six regressions
cover these lifetimes and verify that category retirement preserves the client's
pending original. The real module is packaged. Existing point/admission/write/
original semantics and UI geometry remain unchanged. These tests use DOM doubles;
native browser focus/layout and installed HA acceptance remain separate. The
owned-library protocol review and drag workflows remain independent.

LibraryNavigation owns carousel scroll/page commands, keyboard page selection,
paging visibility and carousel button synchronization through explicit live
state accessors and presentation/read callbacks. It retains the existing bounded
four-card window and one-adjacent-page reads. Deferred selection is fenced by
session, scope, epoch and generation; no duplicate cursor/payload store is added.

LibraryCategoryRail owns category row creation, counts and retained DOM identity.
Handlers capture their page/view and recheck current scope, connected/enabled
buttons and rail containment. A callback from an obsolete page/view or detached
button cannot navigate; a retained row receives fresh handlers. Two new cases
cover stale rail callbacks and late page selection, with all 643 frontend checks
passing. Both modules are included in actual private-preview packaging. This is
DOM-double lifecycle evidence, not measured performance or native focus proof.

LibraryDrag now owns the installed gesture surface, current source, preview
cleanup and drop marks. Installing twice adds no duplicate listeners. Closing,
disconnecting or replacing the epoch/session rejects late drop callbacks.
Cleanup clears retained source/image state and marks before invoking an external
preview cleanup, so a failure cannot leave a private source retained. The panel
still validates fresh details and complete order membership before mutation.

LibraryRecovery owns confirmation captures and single/bulk delete, restore,
purge and undo commands, including committed-but-refresh-failed handling. The
existing panel callbacks and focus surfaces stay in use; the client retains
original descriptors independently of closed UI captures. Original lookup still
refreshes committed results and never repeats a mutation. Two added gesture
regressions and all 645 frontend cases pass; actual modules are packaged.
Source guards inspect the extracted owner as well as the panel. This adds no
wire/schema/browser persistence and supplies no installed/native focus proof.

After a verified Saved Board bulk-delete receipt, a fallback display refresh
can retry once on stale-page or busy reads while retaining the original
collection and policy checks. If refresh still fails, the Library recovery
overlay shows the receipt-confirmed count and stops the remaining batches.
When more batches remain after an ordinary Saved delete fallback, refresh
rebuilds the current category with bounded, permission-bearing metadata reads.
It uses the receipt generation and matching collection and policy. Later
batches still check fresh policy and target revisions. Recovery of an uncertain
original uses the ordinary display refresh and leaves unsubmitted batches stopped.
Saved and Deleted Board headers reserve the same first grid track when
collapsed and expanded. The preview occupies a separate track.

The post-extraction review found that a closed/reset confirmation could retain
a deleted-action name after the client had independently retained its original.
LibraryRecovery.retire now clears bulkCapture, purgeMode, purgeTarget,
confirmGeneration and deletedActionCapture on purge retirement and panel reset.
It never clears the client's pending original or starts a mutation. Two new
cases cover capture clearing and 500 actual-panel retirement cycles; all 647
frontend cases pass. This closes the bounded ownership-extraction review;
installed-browser focus/auth/runtime acceptance remains BACK-066.

| Owner | Retained state / retirement contract |
| --- | --- |
| LibraryPolicyWatch | One timer/read and exact context; cancel on close/reset/disconnect, retire late replies. |
| LibraryHoverPreview | Delayed read/surface/resize ownership; cancel hides/releases presentation while the retained read remains observed. |
| LibraryContextMenu | Target/choices, dismissal, viewport callbacks and focus return; close rejects detached/replaced targets. |
| LibraryInlineEditors / LibrarySelectionContinuation | Row drafts and exact selection tickets; close/reset/epoch checks prevent stale callbacks affecting replacements. |
| LibraryDialogLifecycle | Common modal opening, busy dismissal and one retirement; late close cannot clear a reopened surface. |
| LibraryNavigation / LibraryCategoryRail | Bounded pages/window and stable DOM; late scope/session/generation or stale-row callbacks cannot select. |
| LibraryDrag | Installed surface, source and preview; clear before external cleanup, reject late drops after close/reset/disconnect. |
| LibraryRecovery | Immutable confirmation captures and command completion; retire UI state independently of pending client originals. |
| LibraryClient / owned writer | Exact session, pending descriptors and original lookup; commands never infer rollback or replay a write from a closed surface. |
| LibraryPanel | Composition, rendering, fresh point/order validation and focus/client callbacks; shared policy/theme and production preview remain central. |

## Integration and sidebar branding

The integration card uses brand/icon.png, rendered from the Windows V bit icon
generator with only the border changed to Home Assistant Blue (#18bcf2). Windows
keeps its orange border. The sidebar uses mdi:alpha-v-box-outline so the V occupies
more of Home Assistant's standard icon slot than the narrow letter glyph. Sidebar
size, foreground, selection and contrast remain owned by the Home Assistant theme.

Inside the workspace, `--vh-virtual-identity-color` controls the virtual board
initial and `--vh-library-sync-color` controls the synced check. Each defaults
to Home Assistant blue independently of the theme accent and physical flap
colors. Library thumbnails, record previews, category cells and Rotation
occurrences use `paintBoardStatuses` for badge ordering and reuse. A pending
write can change a badge between renders, so a refresh compares the current
badges with verified metadata even when the frame pixels are unchanged.

# Pairing cards

Deleted rotation badges use the existing action-attribution owner, matching the
deleted record's exact collection, ID and revision. Missing historical evidence
stays unknown; creator metadata is never substituted. Native recovery flags
reflect existing Restore/Purge policy while can_edit remains false. Portable desktop metadata is unchanged.

The Library tab wording is pinned to Rotations in both central text owners,
per the parent spec/board-rotations.md. The main board composer and Rotations
reuse publicationControls for Now/Schedule/Publish presentation and the existing
schedule editor. Their operation owners retain their own validation/execution.
The rotation publication controls are rehosted in the real Library footer;
the draft's scroll region must not be covered by a sticky publication panel.
The reduced live-board preview shares its width cap with the target picker and
aligns at the top of the desktop timing and publication groups. Rotation source
tiles use the editor's copy eligibility, independent of Library category writes.
Saved and Deleted board headers reserve the private badge, sync badge and
category label in that order. The category wraps to two lines and retains
its full tooltip. The action column sizes to its buttons in either selection state.
recovery-refresh.js rehosts each screen's actual read button, retaining its command
and busy state. Its inline Retry helper takes an explicit owner failure predicate
and delegates only to that read action. It owns neither polling nor mutation
recovery. Library's existing storage-admission Retry reloads the collection when
ready, but leaves uncertain originals to their separate recovery controls.

Pending computer approval uses the real user badge and name above the computer
name, with the primary approval action aligned right. These names and colors
are self-described display metadata and never establish authority. Approved
user/computer cards end with a divider before About roles. Friendly computer
labels appear in normal headings; enrollment identifiers remain technical data.
Linked-computer bullets also use each computer's friendly label with its
approval status. A missing label uses Computer name unavailable, never its
enrollment identifier.
The Other computers picker uses the existing themed keyboard-accessible popover:
each option and selected value places the profile-accent badge left of the user
name and computer label on separate lines. Its open menu is twice the trigger
width, bounded and repositioned within the desktop viewport; the closed control
keeps its existing width. Missing names use the existing safe
unavailable labels. Enrollment IDs remain internal option values; link/replace
review, authorization and original-result recovery are unchanged. Busy/recovery
locks close the picker, and navigation disposes its listeners.

Computer details use a destructive Revoke access button, an accessible role
selector without a duplicate visible Role label and individual role descriptions
on the options and overview badges. The selected role's description is available
to assistive technology without overriding hovered-option tooltips. Technical
identifiers use a two-column table with row headers and wrapping values.

The focused composer input handles Ctrl+A (Command+A on macOS) as full 132-cell
selection without a content edit. Text fields elsewhere keep browser text
selection. Alt/Shift combinations are not treated as this shortcut.

The workspace header displays the reviewed rendered V bit image as decoration
beside the title. Its PNG bytes are identical to the integration icon, explicitly
source-admitted and included in frontend revisioning. It replaces the duplicate
sidebar-menu button. Library initial admission waits for an existing client
request to drain, then validates the active dialog/session before its read;
mutation refusal, original retention and no-replay rules stay unchanged.

Home Assistant action settings use an indented, vertically spaced subtitle and
divider, and list native Playground entries as eligible targets. Shared Playground
Assistant uses the same native identity and configured action across desktop
clients. The backend admits actions only after a successful virtual commit.

Settings > Quiet Hours uses the WPF title and Monday-first
weekly editor. Start/End headings stay pinned above the independently scrolling
week, with the shared zone and enable control in the card header and review in
the common pinned Settings footer. Desktop resizing retains accessible weekly
controls and footer actions. The HA primary theme owns accents/focus;
there are no color customization controls. Review admits only changed, valid
drafts; Cancel preserves them, and explicit confirmation uses the existing policy
revision and uncertain-original owner without retries. Only errors appear in
footer feedback, with 10px top margin; successful saves use the existing button
feedback. Disconnect retires the Quiet Hours editor and any open review.
Quiet Hours waits for an already admitted board-settings read to drain before
its own request, then rechecks the active page/session. Closing withdraws waiting
work; this boundary adds no retry, settings mutation or permission requirement.

Desktop workspace rails share 36px border-box buttons and 18px centered glyphs,
including Current refresh and Preview information. Focus rings are inset by 2px
for buttons, fields, tabs, summaries and validation errors so fixed footers and
scrolling containers cannot crop them. Main-window transient information is not
displayed; Library Save does not inject a main-window notice. Errors retain their
10px top margin. Category expanders use padded circular chevrons matching WPF,
and an empty manageable category list reads centered secondary-color no categories.
Quiet Hours uses one right-card title, without a duplicate Shared Quiet Hours
heading or nested card. Its help explicitly identifies HA's time zone; the stable
internal scheduling route is retained.

Rotation opening immediately shows its inert structural editor and pinned footer.
Old occurrence pixels remain hidden until existing source/authority validation
completes; failures and retirement retain their existing invalidation owner. Empty
drafts keep the same 140px carousel and arrows, with WPF's centered empty guidance
inside the drop area. Adding/removing the first/last occurrence preserves carousel
and preview-caption positions. Transition controls appear only for a selected
occurrence. Source carousels share the Boards left/right insets. The target preview
fills the selector width with board proportions retained.

The existing transition details/selection owner presents its list in a manual
top-layer popover, above carousels and modal scroll clipping. The menu uses WPF's
78px row cards, 260px maximum list height, 68x42 thumbnails, secondary descriptions
and a selected-only accent frame/dot. Hover changes the surface, not selection.
Escape closes only the picker; selection, focus departure, disabling, scrolling,
resizing and retirement close it and release temporary listeners. No transport,
write, publication or subscription owner changes.

Rotation additions return keyboard focus to the newly selected occurrence through
the existing completed-work focus owner. Delete removes that occurrence from the
editor, including after a native drop; input fields retain text editing and the
upper source is never deleted by this shortcut. The target preview fills its
allocated footer column above a centered compact selector. Rotation navigation
pins All Rotations first and the protected Rotations root last, retaining local
user-category ordering between them. Saved viewers use WPF's symmetric 27px
preview insets and a right-aligned target/publication footer. An admitted empty
Rotation collection remains browseable; deleting its last saved item preserves
the target control, restores it when returning to Boards, and retains the draft.

History timestamp admission accepts canonical UTC timestamps with no fraction,
six Python fractional digits or seven .NET fractional digits. It preserves the
original string without rounding. Library timestamp admission remains unchanged.
Ordinary and mixed Rotation History use this same History-specific validator.
Failed reads hide Initialize and Upgrade; only an admitted first-use response
can expose Initialize. A read failure never initializes or replaces storage.

## Physical board polling

In the HA board editor, **Polling interval (minutes)** sits beside **Home
Assistant Room**. It defaults to 30 minutes, accepts whole minutes from 5
through 180, and the stepper moves 15 minutes at a time within those bounds.
Saving uses the existing board settings transaction and reloads the changed
board's coordinator. The separate automatic reads preference controls whether
HA schedules polling. Playground Assistant uses event-driven state updates.

The main Live board action rail includes the same startup-default star as WPF.
It sets the selected configured board as the startup default; it does not toggle
off, change the active board, touch the draft, or publish. Only an HA administrator
can use it. The owner reads an authoritative board-settings snapshot, submits its
exact revision with unchanged appearances, and verifies the returned preference
and revision. A missing/malformed reply holds uncertainty and opens a review
popup. Check current setting performs a read only; it never resends the save.
Connection changes and detachment retire active reads. Board type and finish
share a reserved, left-aligned 64px column in the selected target and dropdown.

History foreground actions cancel hover presentation and wait for the retained
History-client read to finish, then recheck connection and client generation.
This avoids treating a still-running hover as a failed foreground read. A new
refresh clears obsolete failure text while preserving an unresolved deletion's
warning. Current read failures still invalidate authority and expose recovery;
neither path replays a deletion.

History metadata selection and keyboard focus update immediately while a preview
is loading. One active preview and one latest requested selection bound read
work; intermediate selections do not queue payload requests. Shift ranges,
held arrows, Home/End and Ctrl toggles remain local; Ctrl-only arrows move focus
without changing selection. Multi-selection immediately clears the preview.
Preview paint requires the exact current selection, epoch, scope, client
generation and live connection, with no pending original or confirmation.
Obsolete failures are quiet; genuine current failures retain recovery feedback
and keyboard focus on its recovery control. Foreground actions retire and drain
preview work before their existing authority/mutation admission. Rotation
previews recheck after all pages and closing policy proof, immediately before
paint; clearing a preview disposes its carousel. Cancelling a confirmation cannot
revive an abandoned preview. No deletion journal, confirmation, receipt or
original-recovery contract is changed.

Desktop qualification on November 22, 2026, used deployed frontend
`1df60318940b9888a5ea51df` (all 140 served module hashes verified), with 1,549
passing frontend tests and 15 passing import/package tests. The matched native
click plus ten immediate Shift+Down gestures selected eleven rows and focused
index ten in a 736-ms gesture/DOM-read window; the previous build retained one
selected row at focus index zero. That window includes browser tooling and is
not an isolated handler CPU benchmark.

Rapid seven-step navigation reached the actual rotation at index seven, cleared
the old preview immediately and settled its preview under row seven. Moving to
the board at index eight cleared it immediately and then painted row eight.
Ctrl+Home/End focused indices zero/29 while retaining selection and preview at
eight. Ctrl+A selected 30 and Ctrl+Space reduced that to 29; three Shift+Down
gestures from rotation seven selected four rows (seven through ten). Closing and
reopening with a pending preview returned 30 rows, no selection and no stale
preview. The final eleven-row selection exposed zero individual row actions,
empty notice text and no pending original; History warning/error counts were
zero. Root-owned closed before/after traces and the reviewed screenshot are in
the parent `artifacts/ha-history-navigation-20261122/`. Acceptance performed no
History mutations or WPF control and does not claim whole-product UX coverage.

RotationCarousel retains occurrence records in short eager and deferred modes.
Its preview owns retained 132-cell rendering; changed glyphs still repaint and
changed private/sync flags replace native badges. Unchanged native badges retain
their nodes. Offscreen bounds and disposal still release unused previews. The
regression uses the production carousel and renderer, including in-place content
and badge changes. Compare bounded node identities rather than deep-formatting
cyclic DOM graphs on assertion failure. The 2026-11-24 probe measured zero new
cells on refresh versus 264–528 previously, with synthetic geometry; no native
browser layout/GPU timing claim is implied.

History uses the same keyed, non-animated reconciliation as Schedule. Unchanged
metadata rows keep their DOM, actions and target cue when another publication
enters the bounded list. Handlers are rebound to the current admitted entry,
scope and keyboard index; obsolete handlers are inert. Author/date previews use
the remaining selected entry after a Ctrl-toggle. Presentation reuse does not
skip any History get/list verification or pending-original recovery. The offline
probe `node tools/benchmark_history_rows.mjs` measures actual HistoryPanel adoption
with synthetic DOM/data and denied networking at 10 and 30 rows; its timings are
not native browser paint or installed-server latency.

Settings presentation parity (BACK-150): Scripts, Automation and Activities use
the same 25 px content inset as Quiet Hours. Their introductory help uses the
secondary text color and a divider before the controls. Activities retains its
fixed scope selector, independently scrolling table and existing footer.
Application explains that preview preferences are local to this browser and
groups its controls between dividers at the same inset.

Category move feedback matches WPF: existing categories receive a solid 2 px
accent outline with 4 px corners only while they are the admitted target;
Rotations no longer adds dotted borders to every category. Add category retains
its dotted availability cue and solid active outline. Leaving a target clears
its outline even within Library; moving into a child retains it. Both board and
rotation gestures reject the captured source category without reading protected
drag payloads during hover. Server-side admission and revision/receipt recovery
remain authoritative; this local identity check only controls hover feedback.

Saved, Deleted, Scheduled and History accept plain Delete through their existing
admitted row/selection action, including action-button focus. Modified/repeated
keys and editor input do not dispatch a mutation. History/permanent deletion
keeps the existing review; cancellation and receipt recovery are unchanged.

Dashboard cards omit the redundant Current board label. Their trailing actions
are lowercase compose, divider, refresh, with matching 36 px height. The Add to
HA dashboard guide centers the native board bit/name/room identity, performs
resource detection automatically and stays quiet on success. Configuration errors
replace the numbered handoff instructions with a red Home Assistant Configuration
Error and repair steps. The draft reminder shares the action row. The add action
stays visible regardless of existing card placement, under its capability gates.

Board Settings uses the same native HA area icon token as the board selector;
room names do not select substitute artwork. Missing metadata uses the neutral
MDI location outline.

The dashboard card footer vertically centers read feedback and actions in its
36 px action row. Read text increases from 12 to 12.6 px and compose from 14 to
14.7 px (five percent); action height and the compose/divider/refresh order stay
unchanged. Workspace and Library typography are not affected.

Room selection uses the same grouped area-picker in editing, setup and import.
An imported missing/ambiguous room is resolved in the original setup form's
dropdown, without a nested room dialog or Use room button. No room is admitted
only after an explicit dropdown change when the imported location was unresolved;
snapshot/generation retirement still blocks the old form. The explicit choice
survives a verification error without returning the submitted credentials.

Library scrolling frames and the Activity checkbox table are not extra Tab
stops. Keyboard focus belongs to the roving row choice or an actual action,
editor or resize control. Non-action rotation row clicks (including category,
timing and preview background) focus that choice; preview occurrence selection
also selects its containing Saved/Deleted rotation. Carousel arrows retain their
own behavior. Control+navigation moves only the caret, and Shift extends the
eligible range while deferred preview reads continue through the existing
bounded, generation-checked owner. Saved/Deleted board Shift+Arrow or Page keys
cross a page boundary through the verified page owner, clearing the old page's
selection and anchor rather than retaining cross-page selections. History is
the existing last-30 snapshot and Scheduled is the admitted at-most-200 snapshot;
neither invents a next page. Empty retained rotation definitions are labeled
"no boards included", distinct from unread/deferred previews; no occurrence is
fabricated or recovered by rewriting stored content. Playground and guide cells
use subtle finish-specific gray outlines; rendered board previews remain unlined.
The 24-row rotation payload window reserves four rows behind its top and covers
the visible rows ahead. Deferred preview growth keeps an already-visible focused
row in view, without reclaiming a caret the user manually scrolled away from.

### Saved Rotation move preflight

The Saved Rotation drag checks multi-selection targets with ordered metadata
reads of up to 20 identities at the captured Library generation. It verifies
every target before preparing the first move. The metadata response carries
no definitions or preview data. The existing writer checks authorization
and settles each original separately.

## Library control admission

Use the named rules in `record-read-scope.js` for Library controls. Browsing
uses the retained presentation when the current move permits it. Opening a
record in a draft needs an eligible selection and uses the same rule in the
button and action. Local draft actions use their own draft readiness. Shared
write controls use the write rule, with their existing target checks and
server admission. Each control's owner sets its disabled state.

Saved and Deleted use a 175-pixel category column and reserve the same status
slots for Board and Rotation metadata.
