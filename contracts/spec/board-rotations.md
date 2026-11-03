# Board rotations

Owner-approved feature (2026-10-31), shared by WPF, independent Home Assistant and
future macOS, in standalone and integrated modes. TODO BACK-114 owns delivery;
this document records requirements, not a claim of complete implementation.

## Library navigation update (2026-11-02)

Remove the Saved tab from Windows and Home Assistant. Saved boards remain in
Boards with their categories, names, content, ownership and recovery behavior;
saved rotations remain in the Rotation editor. The Saved category and durable
Saved collection are retained. This supersedes the older separate Saved-row
presentation requirements in library.md, not their storage/lifecycle rules.
Retained Saved navigation links route to Boards. HA Rotation UX parity remains
separately deferred; removing Saved does not introduce a premature HA editor.

In WPF Rotation, show Boards/Rotations navigation expanders only when active
saved rotations exist; otherwise show board categories directly. Expand Boards
through the available height. Rotation navigation contains All Rotations,
populated category branches and the default Rotations category, with saved names
under the selected filter. Refresh on activation and current metadata changes;
there is no refresh-rotations button. An unchanged draft loads a selected rotation
directly. A changed draft offers cancel, save or overwrite: cancel preserves it,
save opens its modal and loads the selected rotation only after a successful
commit, and overwrite replaces the draft with the selected rotation. Failed,
cancelled, stale, role-review and uncertain writes cannot load the destination.
Saving a trimmed, case-insensitive existing name stages a cancel-first overwrite
modal, preserves the target identity/category and revalidates its exact captured
revision and authority. Connected names retain their existing ownership namespace
and normal role confirmation. Changed definitions archive the previous payload
in Deleted in the same transaction as replacement; original replay creates no
second archive. Tags, ownership and the private floor survive replacement.

WPF Deleted uses Boards/Rotations category expanders. Boards has a category
carousel above its selected preview; rotations has a scrollable list of named
rotation carousels. Show the recorded deletion date and deleting user; missing
historical attribution is explicitly Unknown author, never the content creator
or the currently signed-in user. Full deleted rotation payloads load progressively
in bounded batches as the list is scrolled, without record-page buttons or an
outer horizontal scrollbar. Carousel interaction selects its containing rotation;
Ctrl/Shift selection supports restoring or confirmed purging of the captured set.
Each item retains its existing authority, revision and original-receipt checks;
changed authority or uncertainty stops the remaining batch without replaying it.
Existing collision recovery and retained-original behavior apply. Local display
attribution for save/edit, overwrite archives and deletion commits with the content
transaction; historical missing actors remain unknown. Board preview headings use
one name line and indented deletion details above the rendered board.

The shared publication composer owns Publish and recurrence-qualified Schedule
captions. Carousels share their tile, dividers, badges, tooltips, spacing and
overflow-aware paging; a bundled tooltip is only the V mark plus installed.
History places its timing summary centered below the carousel. Use in library
loads the acknowledged occurrences into Rotation, reading every authorized page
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
  Backend admission also excludes its stable bundled identity
  `b34fa6e0-4d76-4fcb-9f82-51dad74b0001` in saves, publications, schedules and
  rotation imports. Check both incoming and canonical remapped identities.
  Names, appearances and rendered pixels do not establish this restriction;
  independent saved boards remain eligible. Recovery codecs and original reads
  preserve existing content, tags, privacy and receipts without dispatching it.
  A forbidden imported rotation is held without a prompt or source mutation;
  known original/origin replay never creates another operation. Retained invalid
  schedules become unavailable rather than publishing, with `rotation_source`
  as the Assistant missed reason. This does not prohibit ordinary Color Field
  publication outside rotations or resume deferred Rotation UX work.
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
  preview's lower-right edge, with its normal tooltip. It borrows the existing
  session without new polling or changes to footer/window dimensions. Its board
  selector shares the main page's selection owner; the collapsed item shows only
  the centered bit/name/location identity. Center the board between the left edge
  and timing divider, excluding the external status dot, which is 15% smaller.
  Duration bottom-aligns with Publish/Save. Rotation and the main composer share
  their label/input gap, while only Rotation compacts the selected transition.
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
Empty and one-board drafts are allowed; saving, explicitly publishing or scheduling
requires at least two included occurrences. Disabled actions explain this minimum
in their tooltips. Repeated boards remain allowed. If source deletion reduces an active run to fewer
than two included occurrences, stop future members and leave the last displayed
board. Retained/pruned definitions and originals remain readable for recovery.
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
hold. It does not resume that run or resend content. A future publication requires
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

History is immutable evidence of actual publications: removing membership cannot
erase past sends or rewrite the original publisher. History and Schedule use a
carousel instead of one preview, with timing and per-entry transition information.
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
boards. Scheduled runs remain private under the existing schedule rule. Removal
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
allocates a unique bounded restored name rather than overwriting another item.
Purge removes content/index associations, retaining identity retirement and
exact-operation outcomes so stale writes/imports cannot resurrect the item.
Publication History is unaffected by these saved-definition operations.

Rotation categories form a separate rooted tree. Reject root edits, cycles and
case-insensitive sibling name collisions. Removing a folder reparents contained
saved/trashed definitions and child folders to its parent atomically; collision
or insufficient content authority refuses the whole change. Deleting a category
does not delete its rotations or grant access to another user's private content.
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
