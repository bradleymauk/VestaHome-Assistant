# Board rotations

## Native HA occurrence presentation

HA may explicitly request `presentation: true` on `rotation_get` and
`rotation_get_batch`. Portable requests and responses retain their existing
shape. The native supplement `occurrences` follows definition order and binds
each entry's identity and source board, privacy, sync state and optional saver
display tuple. It is not part of the rotation definition. Project source metadata
inside the authorized read snapshot, cache repeated sources only within that
read, and recheck authority before delivery. A source must be viewable and its
current message must match the captured occurrence before exposing its saver or
private marker. Otherwise show an unknown author; never substitute the rotation
owner. Profiles are display data, not authorization inputs. A null supplement is
an explicit carrier-budget fallback: retain the verified captured content and
show unknown attribution. History uses its recorded occurrence savers.

Owner-approved feature (2026-10-31), shared by WPF, independent Home Assistant and
future macOS, in standalone and integrated modes. Repository Issues track
BACK-114 delivery separately from these requirements.

## Library navigation update (2026-11-02)

Pinned owner wording (2026-11-04): the Library tab is **Rotations** in WPF
and Home Assistant. Keep this plural label in both central text owners.

Saved follows Rotations in Windows and Home Assistant. Saved lists visible
user-created boards and rotations in separate category expanders and uses the
scrolling row layout shared with Deleted. A single selection can preview the
record with its author, sync and privacy badges and use the board in Playground
or the rotation in the editor. Multi-selection hides single-row actions and
offers a permission-aware delete review. Deletes move the approved records to
Deleted. Shared selections of up to 64 records use one authorization-checked
transaction and one original receipt. Successful verified deltas remove only
the committed identities from Saved. If the delta cannot safely describe the
change, refresh under the current authority without resending the deletion.
Keep the category and vertical viewport where the resulting list allows it.
The Windows Saved Boards pane defers rotation preview requests. A rotation
preview from a retired Library generation is discarded before presentation.
Boards and Rotations continue to show their existing content.

Boards has a direct category rail with no enclosing Boards expander. Rotations
immediately follows Boards in the Library tab order; Deleted remains at the end.
In Windows Rotation, show both navigation headers from first render, including
while the Library loads or has no saved rotations. Home Assistant shows board
categories directly when no active saved rotations exist. Expand Boards through
the available height. Exactly one section remains open; closing the open section
opens the other. Rotation navigation contains All Rotations,
category branches (including empty categories) and the default Rotations category, with saved names
in the right-hand browse list. Refresh on activation and current metadata changes;
there is no refresh-rotations button. Category browsing never replaces the editor
draft. Ordinary background metadata updates likewise preserve draft entry pixels,
order, timing, name and a still-valid draft category after current collection/authority/source-visibility
validation. Include sources retained in dirty baselines when revalidating cached
content. Lost authority or unavailable/private sources retire affected captures;
refresh never retries a mutation or publication. A changed saved original cannot
silently replace the draft or rebind its overwrite revision; saving still requires
an explicit current name/collision decision. Saved rows reuse History
name/author/date layout, showing only the created
date as subtext, with trash and pencil actions at the upper right. One selected
rotation may publish or schedule its captured definition. The rotation browser
is single-select, including Ctrl/Shift interactions inside a carousel; bulk
selection remains available in Deleted and History. Pencil explicitly enters
editing and opens Boards. Double-clicking a browse row invokes that same guarded
Edit action; nested action buttons retain their own behavior. An
unchanged draft loads directly; a changed draft offers cancel, save or overwrite:
overwrite is the primary/default action; save and cancel use the secondary style.
Cancel preserves the draft,
save opens its modal and loads the selected rotation only after a successful
commit, and overwrite replaces the draft with the selected rotation. Failed,
cancelled, stale, role-review and uncertain writes cannot load the destination.
Each newly opened rotation save dialog starts with the current draft name,
including save-before-navigation. A fresh cleared draft has an empty name.
Closing it discards uncommitted dialog input without changing the draft title.
Returning from a name-collision review retains
the current form input. A successful save uses transient button feedback without
a persistent status message. Fresh board save and add-category dialogs also start
with an empty name.
Active Rotation names are unique within each product and existing ownership
namespace. One owner can use the same name for Note and Flagship. Owner aliases
share the same namespace. Privacy changes visibility, never name scope. Deleted
Rotations do not reserve names. Save, rename, copy, restore and merge check
collisions only in the destination product and owner scope. A hidden conflict
must never disclose the record or authorize replacement. This rule applies to
Rotations only and leaves Saved Board naming unchanged.
Saving a trimmed, case-insensitive existing name in scope stages a cancel-first overwrite
modal, preserves the target identity/category and revalidates its exact captured
revision and authority. Connected names retain their existing ownership namespace
and normal role confirmation. Changed definitions archive the previous payload
in Deleted in the same transaction as replacement; original replay creates no
second archive. Tags, ownership and the private floor survive replacement.

The bottom of the Rotations category rail exposes Add Category and the shared
naming modal, including when there are no saved rotations. The Boards rail
on this tab has no Add Category button or new-category drop target. A user with
category creation permission can open the naming dialog while the Library
updates. Submitting requires current write authority. Creating a category
directly keeps the current filter selected. New rotation categories are top-level in
both the browser and save dialog. Browser creation leaves the editor draft
as it was. A thumbnail of the first board follows a dragged rotation.
Dragging a rotation onto a
category moves that exact current record through its existing revision/permission
checks. A local generation change refreshes the catalog before the move and
revalidates the dragged revision, destination and Library identity. The valid
target receives an Accent outline; hover changes no content.
After a move commits, including a move into a newly created category, WPF
keeps the current category selected and updates the rail counts in place
when the category list is unchanged. The Boards and Rotation tabs keep
routine background saves quiet and show persistence
feedback when a save needs attention. Category reordering in Settings uses
the same quiet save feedback.
Dragging onto add category uses the same dotted eligible-target and contrasting
active-hover treatment as Boards, then prompts for the name. Cancel leaves the
rotation unchanged. After successful creation, the move revalidates the captured
rotation revision; a stale, denied or uncertain result is held without replay.
The drop requires category creation permission and access to move the rotation.
An already-created empty category remains if the subsequent move cannot commit.
Nested category creation from Save retains the parent's uncommitted input until
a new category is confirmed. Cancelling Save does not delete that committed
category. Closing/retiring the editor dismisses every nested review; unknown
creation never authorizes the dependent save or move.
Peer confirmation for a category move does not load or replace the editor draft.
Custom categories drag-sort with an insertion marker; All Rotations and the
default Rotations category remain fixed. The display order persists by category
identity as a computer-local preference, independently of shared category parentage.
HA maps this to a collection-scoped browser-profile preference containing only
category identities. Settings and Library use the same order, with the draft
category picker retaining its selected value. Unavailable browser storage keeps
the order for the session and reports persistence attention without a success
message. Restoring or changing display order never loads or publishes a rotation.
Application Settings separates Boards and Rotations into expandable category
sections under Categories. Exactly one stays open. Clicking the open header
switches sections. Headers sit 15 px
from the Categories heading and cards sit 30 px from it. Rotation and board
counts share a right-aligned numeric column. Each section has its own Add category action and
indented rows with Edit before Delete. Both sections use the same row control
for inline renaming, with Cancel and Save in the action slots. Clicking outside
the row or closing its section cancels the inline edit. Both sections share the drag gesture
and insertion marker, and rotation ordering is reflected in the Library. The
Rotation browser's row context menu offers the same Edit and Delete actions
as the row buttons. Custom rotation categories offer Edit and Delete through
a shared inline editor also used by the Boards category rails. Deletion uses
the same confirmation as Settings. The Rotation editor's Boards rail shares the Boards tab's
category order. WPF keeps the dragged category selected after reordering a
Board or Rotation category. A board dragged from the source carousel can move to an
existing category where supported. Empty board and rotation categories skip
the local confirmation. Before removing a Rotation category, Settings and
Library review every directly assigned Rotation across both products, including
Deleted, and every direct subcategory. A nonempty review requires confirmation.
Removal moves those members to the reviewed parent. Descendant membership
inside a moved subcategory stays intact. Product-filtered rail counts serve
navigation only. If a member cannot be viewed and moved, refuse the review
without revealing names or counts. A change of authority, category, parent or
Library generation invalidates the review. Cancellation leaves all rows intact.

The Deleted view prepares the first rotation page during its initial refresh
so opening the Rotations expander can display cached rows immediately. Rotation
category reads retain the current rows and navigation appearance until the new
rows are ready. Exactly one category expander stays open in Deleted. Clicking
the open header switches to the other section.
WPF retains authorized Deleted rows during automatic refresh and after a
verified restore. Unchanged rotation revisions reuse their existing rows and
definitions. Retired authority clears the prior projection.
WPF Deleted uses Boards/Rotations category expanders and History-style scrollable
rows with shared author badges/tooltips and indented deletion date/time. Boards
reuse the large History inline board preview, with no carousel or paging controls;
rotations show their occurrence carousels. Boards/Rotations expander labels use
the current Accent brush and follow accent changes. Expander focus extends
outside the header button with a visible gap. Boards, Rotation and Deleted share
one adjustable category-rail width. Per-row trash and
restore actions occupy the upper right for single selection. With multiple rows
selected, individual actions disappear and a footer trash icon and primary Restore
button act on the captured selection. Each action requires permission for every
selected row. Restore applies to the selection directly, and the trash icon
opens permanent-delete confirmation. Row action margins match History. The footer has no delete/restore action for zero or one
selected row. Show the recorded deleting user; missing
historical attribution is explicitly Unknown author, never the content creator
or the currently signed-in user. Full deleted rotation payloads load progressively
in bounded batches as the list is scrolled, without record-page buttons or an
outer horizontal scrollbar. Carousel interaction selects its containing rotation;
Ctrl/Shift selection supports restoring or confirmed purging of the captured set.
Saved and Deleted show an empty rotation category only after its current row
projection has loaded.
Windows Browse, Saved and Deleted share the same rotation viewport coordinator.
It requests a bounded continuation within one viewport of the loaded end, so
keyboard navigation need not reach the final pixel before more rows arrive.
Windows retains one scroll-edge read intent while a rotation projection is busy.
After settlement it rechecks the active section, category and current viewport;
scrolling away or leaving the view cancels that intent. Each continuation uses
the existing bounded definition read and current authority/generation checks.
Each item retains its existing authority, revision and original-receipt checks;
changed authority or uncertainty stops the remaining batch without replaying it.
Existing collision recovery and retained-original behavior apply. Local display
attribution for save/edit, overwrite archives and deletion commits with the content
transaction; historical missing actors remain unknown. Board preview headings use
one name line and indented deletion details above the rendered board.

The shared publication composer owns Publish and recurrence-qualified Schedule
captions for the main window and rotation editor. Both action buttons briefly show a white checkmark on green
after a confirmed publish or saved schedule. Cancelled, failed and uncertain
actions do not show confirmation. In WPF and HA, the editor places Clear on the left of the centered Preview
caption row, inside the editor frame. Clear is visible while there is a loaded
rotation or a draft change to reset. A clean empty editor hides Clear and
keeps the caption row in place.

The editor uses the same occurrence ordinal, transition, step and delay captions
as History. Its rounded Accent frame has balanced horizontal clearance between
the complete carousel, including previous/next controls, and surrounding pane edges, and equal vertical clearance
between the add chevron, frame top and destination carousel. Transition controls
have the same bottom clearance as the carousel's top clearance. The publication
footer centers its board preview independently of the external connectivity dot,
aligns the target selector to the preview and reserves dot clearance even at the
minimum category-rail width. The footer allocates 25 pixels from the timing
controls to the preview and target selector. History places its timing summary
centered below the carousel. History destination
actions use the same width for boards and rotations. Multiple History selection
shows a footer trash icon for the captured set, including when opened directly
on History; row focus remains visibly separate from selection. Use in library
opens the carousel editor after loading the acknowledged occurrences into the
Rotation draft, reading every authorized page
at the same revision before replacing a draft; it never loads only the visible
page or treats planned/uncertain occurrences as published content.

## Library composition

- WPF uses a `Rotation` tab immediately after Boards. Its source area reuses
  the Boards categories and carousel, with category counts and a bounded adjustable
  navigation divider. Boards and Rotation share one live persisted rail-width
  preference and the same visible resize handle. Hide empty board categories and
  saved-rotation folder branches, retaining ancestors of populated folders.
  Boards/Rotations headings use bold primary text and the
  shared themed disclosure treatment. Color Field is excluded from WPF rotation
  sources and insertion; its corresponding color controls are absent.
  Check both incoming and canonical remapped identities.
  Names, appearances and rendered pixels do not establish this restriction;
  independent saved boards remain eligible. Recovery codecs and original reads
  preserve existing content, tags, privacy and receipts without dispatching it.
  A forbidden imported rotation is held without a prompt or source mutation;
  known original/origin replay never creates another operation. Retained invalid
  schedules become unavailable rather than publishing, with `rotation_source`
  as the Assistant missed reason. This does not prohibit ordinary Color Field
  publication outside rotations or resume deferred Rotation UX work.
- The immutable lowercase `blank` source appears only on the first page of
  Rotations' All board-source category. It provides the built-in Rotation
  source. Rotations subtract Color
  Field from its actual active category and All counts and add one blank to All;
  the ordinary Boards catalog, counts and actions stay unchanged.
- `blank` has fixed source identity `0fd4e1d3-afa4-5788-9408-0e1ca5c24eb2`
  and exactly 132 logical `Blank` values in a 6 by 22 message. It is a public
  built-in source, not an ordinary catalog row, local hardware target, saved
  board, or Color Field alias. Never edit, overwrite, delete, retire or set its
  privacy; individual occurrences can still be removed or reordered. A captured
  entry using this ID with nonblank content is invalid. Multiple occurrences
  keep their own identity, transition and timing and satisfy the existing
  minimum of two. Save, schedules, playback and exact original recovery retain
  the canonical captured payload. Import bypasses ordinary source association
  only for an incoming canonical blank occurrence; an ordinary source mapped
  to the reserved ID is invalid. Other sources still require their existing
  visibility and privacy checks. Selecting, saving or importing the built-in
  source creates no ordinary Board or History record. Acknowledged playback
  still follows the normal History and receipt rules.
- A new ordinary saved-board write or import must not use the blank identity or
  the trimmed, case-insensitive `blank` name. This includes save, overwrite and
  rename. Existing conflicting names remain readable and retain their recovery
  data; never silently rename/delete them. A deliberate rename to a nonreserved
  name can resolve such a conflict. Rotation titles, History event titles,
  categories and physical device names do not reserve this name.
- HA's authorized owned-v2 `rotation_blank_source` read requires `version`,
  `op`, and `collection`. Optional `product` selects the logical frame shape
  (`Flagship` by default, or `Note`). Its exact result has `id`, `name`, `message`,
  `immutable: true`, canonical decimal Library `generation`, and
  `excluded_source` (`null` or the exact active Color Field `id` and
  `category_id`). It has no ordinary catalog payload lookup or write. Recheck
  current authorization/generation before using the source metadata with a
  catalog page. WPF projects the same immutable logical source in its already
  authorized Rotation workspace. Shared cases: [rotation blank vector](test-vectors/rotation-blank-v1.json).
- Replace the large board preview with a second, initially empty carousel.
  Drag source boards into it and reorder occurrences. No `use in playground`
  action appears on this tab. Provide keyboard-accessible add, move and remove
  equivalents to dragging. WPF centers a primary-text downward chevron add action
  between the carousels with 15 px above and below. Move/reorder and removal remain
  available by drag/drop and Alt+Left/Right or Delete; the three text buttons are
  removed. Upper items offer `add` on right click; lower occurrences offer
  `remove`. Both act on the clicked item and preserve selection bindings.
  Double-clicking a lower preview item removes that occurrence; activating an
  upper source item adds it. Repeated occurrences of the same board are independent.
  A translucent board thumbnail follows a scoped drag between carousels and is
  cleared on completion, cancellation or unload. Shared carousel presentation
  owns item dividers, tile padding, viewport insets, previous/next spacing and
  the same author/date tooltip presentation and timing as Boards;
  Rotation carousel height remains owner-tunable through its current theme
  setting. The upper track keeps the shared top inset. Center the multiline
  empty message and place the shared `preview` caption below the lower carousel.
- Select an occurrence to edit its transition, step size and delay using the
  same transition control as the main composer. A repeated source board can have
  distinct occurrence identities and transitions; reordering preserves them.
- Below the destination carousel, place frequency and duration steppers on the
  left and the shared Now/Schedule publication control on the right. Reuse date,
  recurrence, validation, availability, Quiet Hours and original-outcome behavior.
  WPF moves timing/publication/save into its expanded black window footer,
  outside the scrolling carousel/transition content. Dividers precede timing,
  publication and the save-only icon rail; the primary-text save glyph aligns
  at the bottom. Other Library tabs retain their existing footer layout.
  The existing left footer cell shows the current target's scaled live board,
  shared bit/name/location identity and a main-window connectivity dot at the live
  preview's lower-right edge. Its tooltip shows connectivity and the selected
  board's last checked time in the main window's friendly format, or indicates
  that the board has not yet been checked. It borrows the existing
  session without new polling or changes to footer/window dimensions. Its board
  selector shares the main page's selection owner; the collapsed item shows only
  the centered bit/name/location identity. Center the board between the left edge
  and timing divider, excluding the external status dot, which is 15% smaller.
  Duration bottom-aligns with Publish/Save. Rotation and the main composer share
  their label/input gap, while only Rotation compacts the selected transition.
  In WPF, Escape dismisses an open scheduling calendar and returns focus to
  its date control before Library dismissal can occur.
  Saving opens a modal for name/category and existing save/review
  behavior; no inline save fields remain. Unselected now/schedule choices use
  secondary text; the selected choice uses primary text.
- Frequency defaults to 5 minutes; allowed choices are 2, 5, 10, 15 through 60.
  Duration defaults to 20 minutes; choices are 10 through 240 in steps of 5.
  Both timing sequences were explicitly confirmed by the owner.
- Save rotations for reuse only in the rotation collection, with subcategories.
  Left navigation has collapsible Boards and Rotations roots; only one root is
  expanded at a time. Boards contains the existing board categories. Preserve
  the existing category/carousel interaction and reserved scrollbar footprint.
  BACK-117 reconciles tab selection and the navigation root as one coherent
  selection owner, rather than two independently active editors.
- The carousel, transition editor and publication composer must be reusable
  controls backed by application/domain models. Do not duplicate business logic
  in a second XAML/HTML surface. HA uses its own reusable frontend components.

## Definition and playback

A rotation has stable identity and metadata, ordered occurrences, frequency and
total duration. Each occurrence references the stable Library board identity and
captures complete logical 6 by 22 content and its transition. Names are labels,
never foreign keys. Changing a source selection later cannot mutate an already captured occurrence.
Empty and one-board drafts are allowed; saving new/changed content, explicitly publishing or scheduling
requires at least two included occurrences. Disabled actions explain this minimum
in their tooltips. Repeated boards remain allowed. If source deletion reduces an active run to fewer
than two included occurrences, stop future members and leave the last displayed
board. Retained/pruned definitions and originals remain readable for recovery.
An existing retained rotation may change its name/category even with zero or one remaining
occurrence. This is a metadata-only operation: preserve its exact definition,
identity, ownership, privacy, tags and creation time, and verify the current
revision, destination and source access. It does not restore membership or admit
a new content save, publication or schedule. A submitted definition, privacy or
tag change cannot use this exception; an unchanged no-op is not a new save.
WPF and HA must enforce the same boundary, including fresh pre-write permission,
revision and source checks and original-only recovery for a lost execute reply.
Service admission enforces the minimum independently of UI state. Deletion with
one remaining occurrence interrupts the run; zero remaining occurrences use the
existing empty outcome. An already claimed delivery settles before termination:
an ACK remains published, an unknown delivery retains the uncertain target hold.
Neither source restoration nor original lookup resumes a stopped run. Editing or
reordering a draft never publishes. Saved definitions and admitted run snapshots
are separate; ordinary saved edits do not rewrite an active run or History.

One Publish or scheduled occurrence admits a run, rather than N independent
schedules. The first board starts immediately at the admitted start. Subsequent
starts are at frequency boundaries, cycle through the ordered entries and stop
strictly before the duration boundary. A frequency longer than the duration
therefore sends only the first board. Timing includes transition execution;
transitions cannot create overlapping sends or extend the run by accumulating
per-board sleeps. A slow or resumed owner never bursts/replays elapsed slots.
The pure timeline reports the current intended slot, not permission to send it.
Execution must claim it once and apply existing lateness/Quiet Hours policy.

The owner confirmed: the last successfully displayed board remains after the run
ends. A later explicit publish or a newly admitted rotation to the same physical
target replaces the running rotation; it cannot resume and overwrite the newer
publication. If the new publisher belongs to another linked user group, ask
before replacing the run: `cancel` leaves the current rotation running and sends
nothing; `override` stops that run and admits the new publication. Both button
labels are lowercase in WPF and HA. Apply existing
publishing permissions; a prompt does not grant access. Bind confirmation to
the exact target/run identity and generation and recheck at admission. A stale
confirmation cannot replace a newer run. Unknown original outcomes retain their
existing hold rather than presenting another fresh send as a retry. Same-group
manual replacement keeps the previously confirmed replacement behavior.
Direct reads remain allowed. Integrated physical publication and
rotation execution go through VestaHome Assistant, with no local fallback.
Provider routing stays outside the definition; future Cloud/macOS adapters must
not change timing or ownership semantics.

Cancellation, target replacement, stop, deletion and permission changes must
fence future sends and await already admitted work. Uncertain delivery uses
retained original lookup and never automatic resend. Restart must not replay an
interrupted run or create duplicate recurring occurrences. The application owner
owns a target-scoped run and its clock/cancellation; a view does not own playback.
Passive recovery uses one admitted uncertain run snapshot. A checkpoint or
discovery response that outlives a newer publication or settlement cannot
restore the hold. Windows checks configured physical Note and Flagship targets
even when their editors are closed. Recovery failures identify the failed phase
in timing logs without recording target identities or payloads.

On Windows the same execution checks apply before and after claiming each
slot, including the first scheduled slot. A local Playground must still be
visible when its slot settles. Checking visibility does not require loading
the displayed frame. An acknowledged slot uses the destination's publication
feedback settings on both products, including a virtual Note. A rejected or
uncertain slot cannot show success.

The executor skips an intended slot more than one minute late, matching the
existing schedule lateness policy; it waits for the next boundary and never
bursts old content. A source removed after a durable claim but before provider
admission is recorded as skipped, not as uncertain delivery. This known preflight
classification is forbidden after provider admission. Source membership is
applied to the immutable original occurrence sequence, including repeated sources;
deletion/restoration cannot reenroll a source in an admitted run.

An unknown delivery holds that target across restart. Original lookup performs
no send. Explicit acknowledgement binds the reviewed run, revision and owner,
retains the unknown slot as immutable evidence, and durably releases only the
hold. For an Assistant-owned run, a changed observed board or original outcome
requires a fresh review. It does not resume that run or resend content. A future publication requires
a fresh operation. Display-name, appearance and monitoring preference changes
are not transport-identity changes; replacing the endpoint/credentials/device or
execution routing fences future native sends even if the setting later changes
back. Admission/acknowledgement and already-admitted shutdown drains share the
same target gate and retained lifetime.

## References, deletion, privacy and records

Deleting a source board removes every occurrence from saved, pending and active
rotations, without confirmation or a second user workflow. Propagate by stable
identity through the same authoritative deletion transaction/event; renaming is
not deletion. Before each send recheck current membership, target, access and
generation. No deleted item may be sent by a stale pending callback. If fewer than
two occurrences remain, stop an active run and make a pending/saved definition
unavailable, distinguishing insufficient membership from empty content. Preserve
remaining order and transitions. A board
already physically displayed is not cleared by membership removal alone.

Windows and Assistant each present a single chronological list per tab for the
selected target. Schedule interleaves Boards and Rotations by intended time,
earliest first. History interleaves their publications by instant, newest first.
Do not create content-type sections, headers, selectors or separate empty states.
An item keeps its own preview, author, permissions, revision and recovery scope.
Selecting across Schedule scopes must never send one scope's action to another.

History is immutable evidence of actual publications: removing membership cannot
erase past sends or rewrite the original publisher. History and Schedule use a
carousel instead of one preview, with timing and per-entry transition information.
Deleted and Scheduled rotation previews show one author badge beside the
carousel for the saved rotation author or schedule creator, respectively.
Individual board attribution stays with each thumbnail.
WPF Deleted rotation previews align the author badge with the Deleted board
preview badge. The badge can overlap the carousel so the carousel stays centered.
The History carousel contains all acknowledged occurrences in a single strip,
with timing and the acknowledged-board count below it. History rows offer their
applicable use and delete actions. With multiple rows selected,
the footer offers one reviewed bulk delete for authorized users.
Schedule and History use calendar days for display. Tomorrow, Today, Yesterday,
and 2 days ago include the local time. Other dates include the full date and
time. History uses the viewer's zone, and Schedule uses the schedule's declared
zone and authored wall time. Stored timestamps and schedule inputs keep their
existing formats. This display contract also applies to a future macOS client.
The History identity bit always identifies the destination Vestaboard, using the
run's stable target identity and the existing board identity presentation. Never
derive it from a rotation name or substitute a rotation glyph. An unavailable
destination uses the existing unknown-identity presentation.
Record the run/occurrence/slot identity and actual outcomes so a partial run is
not reported as fully published. Preserve the initiating publisher through HA;
resolve current name/accent through the existing identity presentation boundary.

Existing role/private-content rules apply to every referenced board and the
rotation as a whole. The owner confirmed that any private source makes a saved
rotation private to that linked user group; public rotations contain only public
boards. Under [#82](connected-scheduling-v2.md#rotation-schedule-privacy),
scheduled runs inherit that floor and can be made more private. Removal
of a private source must not silently broaden an existing rotation's visibility.
Only the current linked group's private boards and public boards may be included
when building a rotation. Another group's private board is never an eligible
source, even for Owner/Admin or when transport reads contain its data. Enforce
the same source admission in drag/add, save and publish/schedule validation;
do not rely on filtering the visible carousel alone.
Never expose private content through a public rotation or
History payload without the existing publication authorization. BACK-118/120 must
reconcile owned storage, deletion transactions, backup/restore and automatic merge
for the new content type, including existing collision/category rules. Do not
silently flatten rotations to one board for older carriers. Hashtags follow
library-hashtags.md: complete board/rotation metadata, integration, query and
recovery support before release under BACK-122/118/120/121; only hashtag UX is
deferred to release 2 under BACK-105/BACK-009. Rotation tags are independent of
member-board tags. Do not postpone schema/carrier/recovery work with the UX.

## Saved metadata lifecycle

Native HA metadata may include can_restore/can_purge presentation flags derived
from the existing trusted controller principal and Restore/Purge action policy.
They do not redefine can_edit: archived records cannot be edited or published.
These native flags are absent from portable desktop metadata. Recovery still
uses the existing captured-revision, authority, prepare/execute and original-
outcome owners; UI affordances never authorize execution themselves.

Native Deleted rotation badges may project the existing action-attribution
store's rotation_delete actor only for the same collection, record and deleted
revision. Resolve current linked display metadata through the established actor
resolver. A creator, an unrelated revision, or missing historical evidence must
not be substituted for the person who deleted the record. This presentation
projection adds no attribution schema or portable desktop metadata fields.

Content created in VestaHome Assistant uses the fixed VestaHome Assistant author
and owner identity, including its rotations and schedules. The authenticated HA
user supplies authorization, not another visible content-owner identity. Private
Assistant-created schedules remain Assistant-owned; they do not silently become
public or inherit a linked computer's identity. Publications originating in a
connected VestaHome client retain that original client/group publisher instead.
This is an initial-release ownership contract, not an existing-data migration.

The initial unreleased implementation uses Trash/restore for saved rotations,
with an explicit purge of an already trashed definition. Trash retains ordered
content, per-occurrence transitions, timing, independent tags, ownership and the
privacy floor; it is not available for publishing. Restore preserves identity and
allocates a bounded restored name unique within the product and owner scope.
It never overwrites an active item.
Purge removes content/index associations, retaining identity retirement and
exact-operation outcomes so stale writes/imports cannot resurrect the item.
An unrelated Saved move may advance the Library while permanent deletion is
being confirmed. WPF waits for an admitted local move to settle. Both WPF and
HA verify the latest authority and the exact reviewed deleted rotations before
dispatch. If only unrelated content changed, the existing confirmation applies.
Changed targets or authority require a new selection and confirmation. This
does not replay a dispatched operation or replace receipt recovery.
Publication History is unaffected by these saved-definition operations.

Rotation categories form a separate rooted tree. Reject root edits, cycles and
case-insensitive sibling name collisions. Removing a folder reparents contained
saved/trashed definitions and child folders to its parent atomically; collision
or insufficient content authority refuses the whole change. Deleting a category
does not delete its rotations or grant access to another user's private content.
WPF displays the default root folder as Saved, matching Boards. The section/tab
remains Rotations. A flat category's confirmation says "It contains n rotations.
Rotations will be reassigned to Saved." Root identity, stored/transport root name
and revision rules remain compatible; display aliasing never renames protocol
metadata or rewrites existing records. Existing nested-folder reparenting remains
unchanged, with its actual destination name used in confirmation when applicable.
Definition edits preserve authoritative tags; explicit tag replacement clears or
replaces them under the same content edit roles/confirmation as the definition.

List/tag queries return bounded metadata, with lazy content hydration. Bind
continuations to collection/store, generation, lifecycle and normalized filters,
including category. Connected reads additionally bind the current actor/policy;
private values and counts cannot leak through queries or reused continuations.

## Initial portable boundary and remaining decisions

Core Rotations and the independent Python domain own immutable definitions,
validated timing, stable occurrence/source identities, deletion filtering and
elapsed-slot calculation. `test-vectors/board-rotations-v1.json` pins timing and
slot boundaries. This is not a persisted schema, connected capability or gateway
wire contract. Hosts must not activate execution until the owning slices provide
authority, durable claims, membership fencing and original-outcome recovery.

BACK-118/120 must enforce the confirmed privacy floor and existing source access
before storage/transport activation. No current permission is expanded.
The owner confirmed that an unattended scheduled publish or rotation from another
linked user group becomes Missed when a rotation is already running on its target.
Record a rotation-conflict explanation, leave the current run uninterrupted and
send nothing. Do not queue an automatic retry after the rotation ends. Recurring
schedules retain the missed occurrence and advance their series under the existing
recurrence policy; do not mark all future occurrences Missed. Explicit later
Publish now uses current admission and any required `cancel` / `override` review.
For HA virtual Note, a scheduled conflict settles without changing the displayed
frame or replacing the run. The target gate precedes the Note ledger lock.
An eligible Board write can replace its own group's exact predecessor only in
the same commit as Current, History, and applicable original evidence. An open
slot claim or uncertain run blocks replacement. The ordinary Board permit does
not bind a foreign run review. Use a separately authorized Stop review before
publishing in that case. Native standalone and Note-only settlement also
refuse to advance Current while retained active or uncertain run evidence exists.
BACK-119/121 must implement and verify this disposition in standalone and
integrated execution. BRAD: reconcile remaining interrupted-run presentation with
existing no-replay/Quiet Hours behavior.
The WPF rotation tab uses one source/draft workspace. Its Boards and Rotations
navigation roots are mutually exclusive; the Boards root selects ordinary source
categories, and the Rotations root filters saved definitions by their separate
folder tree. Changing roots does not create another draft. Opening a saved
definition explicitly replaces the current draft. Frequency/duration, ordered
occurrences and per-entry transitions persist with it; the publication date and
recurrence remain a separate publication draft. No Use-in-Playground footer is
installed for this tab. Playback availability depends on the execution owner,
not on a view being able to render the publication composer.

## Saved metadata admission

The saved metadata wrapper is distinct from the playback definition. An empty
definition remains recoverable metadata and retains independent hashtags and its
privacy floor. Trash requires a deletion timestamp; live metadata has none.
Deletion cannot precede creation. Timestamps use explicit ISO calendar date/time
with `T`, seconds, optional one-to-seven fractional digits and `Z` or a numeric
offset no greater than fourteen hours in magnitude. Seven-digit fractions retain
100-nanosecond ordering even on hosts with lower native datetime precision.
A missing timezone, week date or invalid calendar date is rejected.
Identities are nonempty canonical lowercase UUIDs. Unknown, duplicate, missing
or differently cased wrapper members and wrong JSON primitive types are rejected.
`test-vectors/saved-rotation-metadata-v1.json` is the shared codec and bounded
metadata-query corpus. Query pages accept 1 through 256 items and explicitly
bind lifecycle; metadata reads do not hydrate a publication definition.

Native SQLite first use creates the complete metadata extension atomically.
An existing extension must retain its exact owned table/index definitions,
version marker and category root. Missing or weakened objects, additional owned
triggers/indexes and altered JSON expression paths are corruption. Opening must
reject them without rebuilding indexes, replacing markers or resetting data.

### WPF publication attribution

For a local single-board publish with no saved source author, History uses the
publisher and the exact History publication timestamp for its author badge.
Automatic local scheduled publishes use the recorded schedule creator as the
publisher. Publish now uses the person who triggers the action.

### WPF Save privacy control

After overwrite confirmation, WPF hides the Save form while verifying and
saving the captured rotation. It closes the dialog when the save is verified
and restores the form if the save needs correction. Adding a folder from the
Save form selects the verified folder and keeps the draft. A verified
folder-only update can reuse the browse rows from the same authority. After
a verified save, WPF loads the saved revision into the editor first. Hidden
browse rows refresh on expansion and can reuse the editor definition when
the captured Library and authority still match. The saved definition and
its live policy proof take priority over queued background exchanges.
WPF defers new automatic merge writes while the Rotation Save form is open
and while the editor loads the verified saved revision. A write already in
flight can finish and retained originals still go through normal recovery.
Pending automatic merge work does not hide authorized rotation reads or
collapse the workspace. Browse mutations wait for the merge to settle and
recheck current policy and the selected revision when invoked.
Saved rotation cards show privacy and connected sync status in the lower
right of the carousel. Empty category selections show “no rotations in this
category”. Browse retains a bounded set of verified definitions across
category switches under the same authority and matches their revisions
before reuse.
Rotation cards cannot start a drag while their sync is pending. WPF
rechecks drag eligibility before accepting a category drop. WPF dims each
queued or active move or soft delete in the Boards and Rotation Browse
carousels until it settles or is discarded.

In WPF Rotation Browse, authorized users can copy a readable rotation into
the editor as a new draft. Copying verifies the captured revision, prepares
an editable draft in the default rotation category, and preserves any privacy
requirement from the source rotation or boards. It does not write to the
Library until the user saves. The editor's compact Clear action sits at the
left of the add-arrow row and resets the draft without changing the Library.

The paired WPF Rotation Save form offers an explicit private choice using
SavedRotation.IsPrivate. Standalone Rotation Save omits this control entirely
while retaining any existing privacy floor. New public drafts start unchecked.
When editing a saved rotation, Save opens with the current draft name and saves
back to that rotation. Only a different active Rotation in the same product
and owner scope can trigger a name collision. Review any permitted overwrite
against its exact identity and revision. Connected saves verify the receipt
and reconcile the affected Rotation catalog before loading the saved
definition. An unrelated Board catalog download is unnecessary.
Rotation carousel Delete uses the clicked row's identity and revision, and
checks current authority before sending the change.
Rotation Browse accepts up to five waiting category moves and five waiting
soft deletes for distinct rotations. Before dispatch, it rechecks the captured
identity, revision, category and authority. An unresolved original or
confirmation review prevents queued dispatch. Browse preserves its current
category across moves and keeps passive Library status out of the workspace
card while showing operation errors and required review. Permanent deletion
keeps its existing selection and confirmation.
Queued WPF moves and soft deletes use the workspace-owned background-merge
deferral and cleanup contract in `library.md`; per-item authorization and receipt
verification remain independent.
In WPF, an explicit authorized rotation Save, category move, soft Delete,
Restore or category-management action supplies affirmative confirmation for
that exact prepared change without a second other-owner warning or checkbox.
The adapter matches command, identity, current captured authority and prepared
review before committing. This grants no additional role permissions. Name
collision/overwrite review, permanent-delete confirmation and uncertain-original
recovery remain separate; a stale or unrelated review must not be committed.
Invalidation marks the rotation catalog for reloading. Reopening the expander,
or restoring current verified authority while it is open, reloads its contents.
Same-authority deferred refreshes may retain the last verified same-category
preview while actions remain fenced. A concurrent policy change while filtering
metadata cannot be published as a verified empty catalog.
Private sources and an already-private rotation form a retained floor: the
checkbox is checked/disabled and cannot lower it. Public drafts can choose
private only with the existing current connected Create/own-group SetPrivacy
authority; other owners' public rotations cannot be made private by this popup.
Cancel/reopen clears only the extra unsaved choice, never the retained floor.
The checkbox and fixed error region follow spec/library.md; HA UI is unchanged.
