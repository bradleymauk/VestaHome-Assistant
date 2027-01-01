# Python foundation and boundaries

[Repository layout](REPOSITORY_LAYOUT.md) owns development paths and isolated
validation-lane boundaries; deployable integration paths are unchanged.

Live task status belongs to repository GitHub Issues. TODO.md retains historical
evidence and the parent Issue index; the private Development Project is a view.
Architecture/specifications remain the durable behavioral owners.

## Installed storage and recovery

The installed Library loads only the packaged Color Field manifest. Development
catalogs live in the disposable test and profiling fixtures. Resolve the admitted
Library on its worker with `resolve_connected_repository` before attaching roles,
authorizing a Playground or settling a Rotation. Resolution must neither open nor
repair a store. Each caller still checks its own role file and action authority.

The catalog repository pins its collection at successful startup. Reopening a
different valid file under the same path cannot transfer that authority. Check
the pin before normal catalog work and before attached Rotation registration.
Flagship Playground publication and exact replay validate the Library contents
without putting other readers back into startup. The read-only attachment still
checks schema, collection and generation under the publication transaction.
Neither an unchanged generation nor SQLite's structural check detects a damaged
category key. Startup alone may recover a hot Library journal.

The current candidate starts from a new data directory and fresh pairing.
Library schema 24 (optimized) holds saved content, source retirements, template
state and receipts, and owned merge outcomes. Publication schema 17
in `publication.sqlite3` holds
virtual Current, History, Schedule, Rotation execution, publication originals,
pending Activity, target preferences, startup selection and Board Settings originals.
A physical claim must commit before a provider call.
Settlement records the outcome and applicable execution progress together.
An interrupted claim needs exact original review and cannot trigger a resend.

For either linked virtual product, a single publication carries its reviewed
target and exact predecessor through the target gate into the publication
transaction. Recheck that predecessor under the SQLite writer lock and retire
it together with Current, History, the applicable original, attribution,
Schedule progress and pending Activity. Release its runtime clock only after
commit. A veto leaves the previous run active. A lost reply permits only
original lookup. Physical devices retain the pre-dispatch claim boundary.

Both virtual products compare typed Current frames under the write lock.
The initial blank frame still needs a durable row. On an identical later
publication Flagship updates only its Current revision and timestamp. Note
keeps its revision and publication time in target preferences, where Hide
and Show can also advance its revision. An unchanged Note frame without
History captures requires no History digest update. New publications still
settle their captures, originals and applicable Schedule changes.

Native and paired single-board publication use the same command fingerprint
in `publication_originals.py`. It binds the target, logical frame, normalized
transition options and any Saved source, reviewed Note revision or direct
Quiet Hours override. An omitted optional step and the device default agree.
An explicit zero delay remains distinct. The permit or revision owner checks
the actor and operation separately. A changed command cannot adopt the
previous success. Direct virtual Note also retains a frame checksum to verify
Current at the settled revision. The browser saves both digests before sending
and can recover the command even after a newer frame replaces Current.

Browser and native Rotation Stop use the same execution-mode decision.
An installation with a Library and no shared provisioning still uses native
physical execution. Recheck that mode under the target gate and at commit.
If shared authority becomes required, refuse the old native operation.
Due work, Publish Now, direct Rotation execution and native status use the
same Schedule owner. When shared execution is required but no executor is
available, neither board product may fall back to a local provider. Check
again at dispatch without blocking settlement of a prior claim.

Schedule shares one short scan across due rows and Rotation clocks. Delivery
reserves the exact target through settlement. A later timer pass can serve a
different board while a provider or a virtual frame review is pending. The
worker cap applies across concurrent passes. Manual Schedule publication
uses the same target reservations and returns the snapshot and exact receipt
from one readback. Only the native wire adapter serializes a native response.

Before HA pauses writers for backup, it closes new publication admission
and drains admitted providers and acknowledged settlement children. Shutdown
also retains a Rotation settlement child created after its parent was admitted.
An external request cannot inherit that child's authority to finish a write.

See [Library admission](CATALOG_UPGRADE.md), [publication settlement](HISTORY_DESIGN.md)
and the [export manifest](CONTENT_BACKUP.md) for current boundaries. A sealed
export supports verification and maintenance only. Normal restart reopens the
same installation. The HA host backup hooks separately retain a computer approval
hold for a restored host. Earlier prototype descriptions below are design history.

## Role authority and storage

### Hashtag lookups during setup

Loading a module on Home Assistant's event loop must not open the packaged
character or case-folding files. Integration setup loads both tables on a
worker before registering commands. Board and Rotation lookups for both
products reuse the same immutable tables. If the files cannot be loaded,
setup must fail before accepting requests that depend on tag matching.

### Library metadata changes

For Note and Flagship the browser and paired Windows can send one `direct`
Board rename, move, combined edit, Rotation rename or Rotation move. The client
keeps a nonce, original generation, collection, product, affected scope and
expected receipt before dispatch. The owner checks the current role, reviewed
policy and exact record under the write lock. Warnings require a separate
review and confirmed operation. Other writes keep their existing reservation.
Only the matching rollback response permits switching to that review.

An ordinary edit updates metadata and persists its receipt, authority binding
and Library generation in the same transaction. Each target in a sequential
move retains its own identity. Reconnect looks up only the exact original.
Missing evidence after a generation change requires review. At unchanged
generation, recovery reserves the missing nonce against late arrival within
the normal retention window. Never submit the unstarted suffix on recovery.

The connected owner reads collection and Saved category evidence together.
Board edit reads are scoped to one transaction and retired on a write.
Board metadata changes keep the product views and the item update guard.
Rotation metadata edits use explicit product predicates for source access.
They never touch Board rows, so they omit the temporary Board views and
write triggers. Receipt deltas use fresh post-write metadata. The client
can only adopt a reply under the current actor, collection and operation.

### Role database

The paired Library stores roles and computer-group authority in a registered
SQLite database. Role changes compare the exact policy revision under a writer
transaction and commit membership, aliases, and retained management originals
together. Publication and Library operations still check fresh authority inside
their own transaction. Keeping role storage beside the content database gives
those operations a separate reader while sealing both resources in one content
backup. The retained native HA backup hook fences computer authority independently
of this export.
The optional client platform is a typed row bound to the current computer
enrollment. A version report changes the platform, label and policy revision
in one transaction. A lost reply can be retried with the same values without
advancing the revision twice. Version-only reports preserve the platform.
Rebinding a computer drops the old platform. The matching approved client can
then report its platform again.

Each ordinary Library operation validates the database identity, schema,
collection and Saved root once inside its SQLite transaction. Catalog setup
creates the record owner on that connection at the validated generation and
checks the catalog digest. Nothing carries over to the next transaction.
Attached Rotation execution rechecks existing records after History registration
and retirement work. Source availability also rechecks the current transaction
and generation. Startup and backup retain their independent integrity checks.

Paired Current and observed reads share collection, role, service and backup
admission. The same handoff verifies the typed frame, retained target and
virtual Current revision through the closing policy read. Coordinator reads
refresh only on explicit request. Virtual Note reads its revision and
presentation with the frame. Only a matching paired publication recovery
binding can return a hidden Note revision. Both that reply and native hidden
Note reads substitute a blank frame and omit the profile. Exact original
review can settle a receipt without restoring content or dispatching a send.

History reads metadata, actor evidence and the typed envelope marker in
one bounded query. The digest preserves sequence order for metadata and
ID order for actor and product evidence. Only a detail request loads the
frame. The virtual snapshot target still selects its own decoder.

TargetRoster describes each coordinator or revisioned snapshot once. The
catalog, Schedule, History, native actions and Rotation execution use that
identity with the visibility and permission required for their own operation.
The reserved calendar identity remains readable while its store is unloaded.
Execution requires the current store and epoch, even if the ID still matches.
Native Saved Board and Rotation actions resolve the selected entry through
the same target review as publication preparation. This review binds the
actor, collection, settings, product, visibility and coordinator or store.
It neither projects sibling rooms nor reserves a publication permit. Stop
keeps the reviewed identity under its own Rotation gate. Catalog reads
still require the full presentation for the requested format.

The browser decodes both wire collections at the roster boundary. Startup,
reconnect, Settings, favorites and dashboard discovery consume that view.
Rotation keeps its explicit destination. It can borrow the selected Current
stream only for the same target. An alternate virtual snapshot requires its
own playback identity. Inline Schedule follows the reviewed selection until
submission. A later selection cannot redirect an admitted operation.

In the browser the selected stream supplies physical Current for either
board size. The workspace and dashboard use the same health, stale read
and History capture feedback. Renderers may choose the typed board layout.
The revisioned virtual snapshot remains a separate transport.

For virtual Rotation schedules the shared page must explicitly permit an
existing target before edit, retime or Resume. Picker and command validation
consume the same decision. First creation uses the reviewed target and
typed definition because an empty page has no existing edit grant.

Only the request that claims a prepared permit can start delivery. Concurrent
and repeated Execute requests read retained evidence under the same live
collection check as an explicit original lookup. Board publication can
resolve an uncertain cached result from its durable receipt. Rotation keeps
the actor-bound receipt separate from the group-visible run summary. Both
paths verify the current Library on the worker before handing back retained
results. A changed collection does not erase the original or retry delivery.

Paired History captures portable target mappings on the HA event loop and
rejects a changed binding before returning a list or exact frame. The worker
uses the same product decision as mixed History for both reads. Board and
Rotation retention precedes product filtering. Both products use the same
[paired History envelope](#connected-windows-history-reads-back-085).
Original lookup stays with the settlement owner and never dispatches a publish.

The connected list operation is `rotation_history_mixed`. The reader batches
hidden Board keys and reads run summaries without decoding run definitions.
Retain the newest 30 visible publications across Boards and Rotations before
applying the product filter. Only exact detail loads the reviewed run. Keep
projection values structured until the transport serializes its response.

Virtual Flagship and Note use one History transaction owner for Current,
captured History, attribution and original-outcome settlement. The typed
Current writers keep the frame and exact revision checks with their adapters.
Note can also settle its target-scoped Schedule rows and actor-bound original
inside that transaction. Activity uses the same publication outcome mapping
after commit.
Note publication and visibility original lookups return Current and
the exact actor-bound original from one read transaction. The reader still
admits the Schedule identity and checks for collisions between the settings
and publication original namespaces. Manual virtual Note publication and
Rotation slots use this same bounded read. The write verifies the reviewed
Current, visibility and Schedule lineage again inside the transaction without
loading unrelated schedules. Schedule edits, dispatch and Hide retain their
own occurrence checks.
Physical Note and Flagship use the same History transaction for a confirmed
capture, the publisher and Saved Board attribution, and any paired original.
Acknowledged appends take their sequence inside the SQLite write transaction.
Independent targets may finish together. A reviewed Current replacement and
an exact retained retry still require their own revision evidence.
The provider adapter owns dispatch and readback. The paired permit journals
its uncertain outcome before dispatch. After acknowledgement SQLite settles
the existing reservation with History. Activity and follow-up actions run
after the confirmed commit. If completion cannot be confirmed, original lookup
reads the exact outcome without sending again.

The capabilities command returns one ordered `boards` array. Each native entry
declares its product. Deploy the frontend and command together. The snapshot
Playground joins the displayed roster only from separately reviewed metadata
or Current. Initial and retry discovery and Settings fallback use the same
resolver. Explicit entries require an exact match. Schedule keeps its own
execution IDs and eligibility checks when joining the visible roster.

The editor, dashboard card and Rotation preview each bind a `BoardObservation`.
Each binding owns its refresh, cancellation and retirement. The surfaces may
observe different targets concurrently. The editor's `SelectedBoardSession`
adds draft ownership to this lifecycle. Startup, picker changes,
roster reconciliation, Settings reconnect and recovery use that selection.
It binds the draft and retires the previous observation before switching.
Both physical products and virtual Flagship share the workspace's one
`BoardSession` stream. Virtual Note uses revision invalidation and a typed
snapshot read for that same selection. Only one transport observes Current
at a time. The Note adapter projects typed frames and delivery-specific
readback without owning a second stream or draft cache. Copy Live, manual
refresh and pre-dispatch admission read the selected session.
The editor captures the selected draft and delegates to `publishBoardDraft`
for approval, pending state, dispatch and completion across both transports.
The connected adapter prepares a permit and retains the original. The
direct adapter uses the native publication command. Neither adapter forces
a fresh provider read on acknowledgement. Opening observes cached status without
interrupting provider readback. A send or pending readback blocks a new
attempt even in a tab without an original. Uncertain delivery requires
explicit review. Changing the target, authority, stream, observed state
or reviewed draft invalidates consent. Reconnection only restores observation.
The original checkpoint continues to own exact recovery.

The main editor and Rotation preview consume the same observation status,
including updates with unchanged bits. A send or pending readback holds
future scheduling on that destination. The browser also checks its original
for the selected target. Native and connected creation, edits, retiming and
Resume check the reviewed destination on the event loop before dispatch to
the worker and at commit. Other targets, cancellation, Hide, original lookup
and settlement of existing work remain independent.

Fresh Schedule stores are created directly with keyed definition, occurrence, and original rows,
plus indexes for due candidates and Rotation source retirement.
Publication schema 17 records the journal scope explicitly on each occurrence.
One index on journal scope, state and local time serves both journals.
The ordered row manifest covers that scope as well as the target and
definition. The executor journal fences each occurrence and durable claim.
The target journal fences its Current revision and actor-bound originals.
Neither query membership nor receipt retention is inferred from frame size.
Use a fresh installation for this schema.
The scheduler clock governs mutation admission for both products. Missed
occurrences retain their actual reason through durable readback and Activity.
Redacted projections omit the reason. Independent missed entries can be
rescheduled while preserving identity and content. Recurring missed snapshots
cannot be edited, retimed or resumed. Automatic handoff carries only a
`missed_snapshot` flag for this distinction and assigns a separate local
series reference. Manual publication retains its own admission.
The HA Schedule panel requests the authorized installation in one read.
The response preserves the executor and target journals with their own
generations. Ambiguous row identities invalidate the read. A row action
keeps its reviewed journal even when the selected board changes.
The HA browser and paired clients use one connected Schedule request owner for
collection checks, reviewed edits, authority and conditional list responses.
Both journals enter `ConnectedScheduleHost`, including target requests made
before executor handoff. Original lookup remains independent of Quiet Hours.
The native and connected writers call the same occurrence editor to admit
and apply edits, Resume, cancellation and retiming. The target transaction
adapter retains the Current revision fence and the executor adapter retains
the physical claim and per-occurrence revision.
Native browser requests verify the administrator, scheduler lifetime,
capability and execution mode at entry, before mutation and before returning
content. After provisioning, only an exact native Note receipt bound to the
requesting actor can use the old Note route. Reload the list under current
authority. Manage and inline scheduling consult the same pending-operation
policy, including unresolved native Quiet Hours changes. Each affected
writer retains its own receipt key.
Manual Publish Now binds the live actor, target, request, occurrence revision
and reviewed policy through admission. Approval recorded for automatic
delivery applies only to that definition. A manual override requires its
own confirmation and current authority. A Rotation checks the first slot
against that decision and evaluates later slots under current policy.
Native manual publications reserve the same target as the due scanner and
apply the same occurrence rules to both ledgers. The virtual Note Board
adapter commits Current, History, the next occurrence and the actor's receipt
in one publication transaction. Physical delivery still claims before I/O.
Hide blocks delivery before pausing affected schedules. The pause verifies
the same binding, product, visibility epoch, actor and occurrence revision
without requiring delivery to remain enabled. The Schedule writer receives
only an authorization check. Showing the board still requires explicit
Resume for each paused schedule.
Batch cancellation stays within a single ledger and generation. A native
batch requires the administrator commit fence. Provisioned batches require
the connected policy for every reviewed occurrence.
The runtime requires this schema for registered databases. A
bounded manifest binds those rows to the store identity and generation.
Mutations update only changed rows within their existing transaction.
Reviewed Schedule writes look up the headers of submitted occurrences or
originals by key. New rows obtain their position from SQLite. Partition
replacements compare headers only from the groups they own. The durable
manifest still checks the complete store, including untouched groups.
Virtual Note plans the row changes from the verified Schedule state and uses
the same reviewed row writer as native Schedule settlement. Rows with the
same contents and position skip payload serialization. When recurrence
settlement changes presentation order, unchanged payloads receive only a
position update. Hiding a virtual Note commits visibility, affected Schedule
pauses, and a reviewed clear of its shared startup preference in one
transaction. The paired visibility original commits with the change.
Browser Settings and the paired visibility command enter the same retained
Board Management write while keeping their own authority and review checks.
That writer adopts the committed startup preference and emits the Note
visibility signal once. Show leaves paused occurrences for explicit Resume.
Schedule, Current and History still commit together for virtual Note.
Native Schedule creation, edits, retiming, cancellation, Resume and target
cleanup also use the reviewed row writer. Both native and connected writes
review the destination on the event loop. Create, edit, retime and Resume
require a visible target of the right product. Recheck the binding and
visibility revision at the commit boundary. Hide followed by Show retires
the old review. Cancellation and exact original lookup remain possible
without admitting the destination for a new publication.

The direct browser write reads the ledger inside its write transaction and
returns the committed projection. Only native Resume needs a preliminary
read of the exact occurrence because the request omits its destination.
Admission checks the committed store identity, authority, revision and
original operation under the write lock.

Connected Library lifecycle writes for ordinary saved Boards use the exact
metadata row for either product. Delete and restore update lifecycle fields
together with any recovery category. Purge removes the row and retains the
revision marker. The transaction keeps ownership, receipts, Rotation source
retirement, and linked catalog checks under the existing authority. Compact
bulk receipts can settle the browsing views without opening Board frames.
The browser submits bulk delete, restore and purge through the retained Library
writer. Each batch binds the reviewed generation and exact row revisions.
Admission rejects stale selections before reserving a receipt. A lost reply
uses original lookup without resubmitting the batch.

The browser's Library panel owns one open session, category rail, policy
subscription and selection for both frame sizes. Opening Library or Save
binds the draft's client. Each client retains its own pending Board and
Rotation receipts. A shared category change keeps the catalog receipt.
Changing views retires the previous read before it can paint. Page cursors
and batch continuations retain the collection, product and policy evidence
required by the originating query.

Transition previews belong to the selected board session. Only verified
Current for that selection can seed the animation. An eligible draft with
no verified Current uses a local blank frame of its own size. Losing the
selection retires the preview. Stop remains available during playback.

The Saved Board editor binds its metadata read and confirmation to the visible
row revision, collection generation, and current authority. A name and
category edit updates metadata and its original receipt in one transaction,
without decoding or rewriting the Board frame.
When only the protected Color Field is bundled, Deleted uses the same
user-row pager for both products. Its cursor still binds to the requested
catalog scope, and rows and category counts use the same read transaction.
Both browser products enforce the requested window size for Board and category
pages. One connected Board query scope checks the cursor's product, category,
lifecycle, sort, and catalog-original scope. The category supplement inherits
the admitted product, visibility, and catalog-original scope from the Board
query. The two wire formats and existing indexed SQL plans remain available.
The browser maps Note's typed stale reply to the same retry error as
Flagship before adopting rows, cursors, or category counts.
Library schema 24 (optimized) stores each Board or Rotation tag once, in indexed rows shared by
Note and Flagship. Unique bounded slots enforce five tags per record. Save,
exact edits, lifecycle changes, and original receipts retain their transaction
boundaries. Metadata and exact reads construct the existing response from the
same tag rows used by filters. Edits only write changed rows.
Connected Board category and item reads enter one query planner and catalog
pager for both products. The catalog pager selects the indexed user-row query
when the request omits catalog assets. The connected cursor scope always
contains query kind, category, deletion state and explicit product. The kind
distinguishes user-only, originals-inclusive and recent ordering independently
of product. Reject a mismatched scope before reading more rows. Category
counts ride the same verified generation as their item window, and frame
previews remain bounded and permission-checked separately.
Rotation execution uses indexed status and UTC start-time columns generated
from the retained run on its existing SQLite write. Recent-run browsing,
capacity, startup interruption, and terminal retention use those columns.
Slot evidence and exact original receipts keep their existing transaction.
Saved Rotation rows in Library schema 24 (optimized) carry a required product column
and a stored integer sort key derived in SQLite from the applicable save or
deletion timestamp. The key retains UTC offset normalization and seven fractional
digits. Overall and category-scoped recent indexes seek by product and lifecycle,
then by descending sort key and stable identity. The existing identity windows
retain their own indexes. Point previews also check the product
column before decoding content. Fresh creation and startup admission verify the
column against the saved definition. Active Rotation names use one partial
unique index by product, stored owner and normalized name. `ActiveRotationNames`
includes effective owner aliases in review, preparation, transactional recheck,
restore and automatic merge. Privacy controls disclosure and replacement rights.
Deleted entries release their names. An active name on the other product cannot
prompt an overwrite or allocate a suffix. Browser and paired clients retain the
same wire formats and original receipts.

Browser and paired Library requests use one Rotation argument parser for
both products. Each transaction selects its command handler once. Prepare
and Execute independently authorize the actor, product, revision and sources.
Within Execute, `RotationCommands` consumes the reviewed definition and privacy
decision once, before any intervening write. A content replacement commits
the active row, recovery copy and original receipt together. A metadata-only
save uses the rename and move writer. Single and selected lifecycle changes
check every target before writing and retain their distinct receipt formats.
After a lost reply the client can recover the original without another save.

HA Save Rotation reads verified category metadata and uses the shared indexed
name lookup. It reads an edited Rotation by identity and an overwrite preview
by exact revision and policy. Confirmation repeats the name lookup at the same
Library generation. A blocked or ambiguous name exposes no record. Save adopts
the verified receipt delta into an already loaded matching projection, or the
view refreshes after settlement. Adding a category refreshes its category
scope without loading the Rotation list for the Save dialog.
The Saved and Deleted views use one reviewed Rotation lifecycle path for Note
and Flagship.
The Rotation editor and Browse use that same scoped write and committed
deletion settlement. They keep the single-record wire receipt used by Browse,
while Saved and Deleted use selection receipts. The editor resets only after
commit, and Browse detaches a deleted source without discarding its draft.
Delete and permanent deletion confirm the captured selection. Delete, restore,
and permanent deletion submit exact revisions in bounded batches. The browser
adopts a verified receipt delta or refreshes the scoped projection. Interrupted
operations look up the in-flight original. Saved and Deleted lifecycle review
can recheck only the selected Rotation identities through bounded metadata
batches at the current generation. The batch returns the applicable restore and purge permissions
without decoding the definition. The SQLite recent-page query also exposes a
chronological cursor bound to the actor, product, lifecycle and category.
The continuation seeks to the stored integer key and preserves the timestamp precision and identity
tie-break. Browser browse windows still use their existing projection until
the presentation cutover.
The bounded Board projection reports Copy for catalog originals when the actor
can view the source and create a Board. Color Field remains protected from
deletion and replacement. Copy uses the exact original revision and creates a
separate owned Board through the existing receipt-backed transaction.

Board pages, category counts, peer counts, tag metadata and Rotation browse,
count and tag queries share the SQL View predicate for owned content. The
predicate matches the connected policy's ownership, aliases, privacy and
lifecycle rules. Board rows and write admission share restrictions for tags and
privacy on linked replacements. Catalog original admission and execution
approval retain their separate checks. Rotation source admission uses the exact Board's stored
product, lifecycle and alias-resolved ownership for both products before
admitting its definition. A shared category or the worker's current product
scope cannot admit an incompatible or retired source. Count-only and tag reads can
explicitly select Note or Flagship. Existing requests without a selector retain Flagship scope and
their cursor format. Board metadata items, exact reads, and tag counts can
explicitly select `product: "All"` to read both products in one transaction.
Those item rows identify their product and preserve the same visibility and
lifecycle checks. Explicit Board metadata and Rotation cursors bind product
scope as well as authority, generation, and filters. Board and Rotation
metadata queries admit the same collection head. Board name lookups and
mutation collision checks share the active, owned name query.
The Board reader binds item pages and attached category rails to one product
scope and transaction. It checks both category page generations before
returning a combined rail. User-only and combined Board SQL reuse the same
continuation admission and seek order. The combined query includes eligible
Color Field overlays while the user-only query uses the indexed user rows.

Physical Rotation delivery retains the exact SQLite claim through the Local API
send. The Rotation owner commits the acknowledged slot and delivery-feed row
together before publishing the Activity event or invoking a follow-up action.
A lost worker response retries only the exact settlement. Recovery checks
retained delivery evidence and leaves an unconfirmed send on hold.
Native and connected Rotation starts hand each claimed slot to the same publication
controller. Each entry point supplies its own binding and policy checks. The
controller verifies source eligibility when applicable, uses the reviewed admission
for the first slot only, and checks it again immediately before dispatch. Later
slots enforce Quiet Hours without reusing the first slot's approval. Physical and
virtual adapters supply the send and the Current settlement appropriate to the target.
The scheduler groups due work by execution target. Up to eight workers run
independent groups. The virtual Note review and its conflicting Rotations
share one target worker. Other boards can proceed while that review waits.
Each worker advances the existing Rotation before subsequent provider work.
A failed target reports its error after peers drain. SQLite
writes remain serialized. A Note slot that participates in this transaction
uses the keyed slot as its original and consumes no ordinary Board receipt.
Duplicate settlement rolls back Current.

Virtual Rotation commits the exact slot and delivery-feed row with Current for
both products. For scheduled Rotations the retained outcome of slot zero
determines the parent result. A run can remain active after a skipped first
source. Later playback cannot turn that skip into an acknowledgement.
The publication transaction settles the claimed occurrence and original
with the first slot. Physical acknowledgement joins the same settlement
without writing virtual Current. An interrupted waiter drains the admitted
claim before releasing its operation gate.
The History transaction enqueues enabled Activity with the exact slot. A
recovered lost reply reads that slot and refreshes virtual Current so the next
slot can proceed with the committed revision.
The connected Schedule list and exact detail resolve creators from the current
authorized group profile and expose the captured Board saver separately.
Redacted rows carry neither identity. Profile changes invalidate both products
without rewriting the scheduled occurrence.

Native and connected Schedule reads verify the store binding and manifest
in one read transaction. A point preview decodes only its occurrence.
Connected original lookup decodes only the requested receipt and still
checks its actor. The native browser loads the current list separately when
needed for the recovery display. List reads skip receipt bodies and publication
definitions. Full ledger validation still applies to writes and backups.
Backup creation and sealed archive verification check connected Schedule
ownership against the same collection, settings and role records. This
includes owned virtual Note Boards created before the ordinary Schedule
handoff. Each non-null group, creator and separate authorizer must resolve.
The fixed Assistant identity is checked as a unit. Native-only schedules
continue to work without connected settings.
A virtual Note Rotation claim verifies the selected occurrence, its exact
original, and the Note Board reservation witnesses in one ledger read. The
claim uses the same verified scope if SQLite first needs to recover a journal.
The virtual Note list, point preview, and original lookup use the same scoped
row reader and canonical occurrence and original fields as other targets.
The Note selection remains bound to its exact target and actor inside the
publication transaction. The existing persisted definition, manifest,
and Quiet Hours approval identities continue to verify. Its Schedule revision,
visibility, and receipt binding come from that same read. Runtime polling
and publication policy preflight skip receipt bodies. An empty standalone virtual
Note due scan also skips Current and occurrence payloads. Connected execution can
still review future active Note rows and pause them when their owner's access
changes. The publication transaction checks the scheduler epoch, selected row
identities, metadata digests, definition IDs, and Rotation reservations. It
commits changed Schedule rows, Current, History, and Activity together. The
Schedule dialog
checks the committed revision, original receipt and returned row changes
before adopting the response.

In a disposable ledger with 100 occurrences and 100 receipts, 30 warm samples
gave median reads of 19.80 ms for the full ledger, 20.62 ms for the list,
6.29 ms for one occurrence, and 5.63 ms for one original. The point reads
still scan manifest metadata.

The scheduler selects claimed and potentially due occurrences through the same
indexed query for ordinary boards, Rotations, and virtual Note boards. The query
uses civil time and a conservative cutoff. One domain planner resolves DST and
assigns each due occurrence its clock or collision outcome. It orders collision
losers before a winner and retains a clock refusal if wall time moves backward.
All delivery adapters share a UTC cutoff captured at scheduler start or the
first paired ownership handoff. Earlier occurrences become startup overdue.
An occurrence at the cutoff can still deliver within normal dispatch grace.
The scheduler captures one observation and one startup cutoff. It settles
interrupted claims before planning. The Note adapter supplies reviewed frames
and reservations to `schedule_due.coordinate_due`. Board and Rotation
candidates share one call to `plan_due_slots`. One-time entries take
precedence over recurring entries, then the lowest occurrence ID wins.
A Rotation that loses to a virtual Note Board settles in the same transaction
as that Board. Changed reservation evidence prevents settlement. If local
frame review fails, only independent targets may proceed.

The coordinator rechecks time and Quiet Hours after review and at virtual
settlement. It releases the Note frame lock before provider I/O and advances
running Rotations after the frame transaction. Ownership changes drain a
submitted physical claim before releasing its executor. An interrupted claim
can be settled without sending it again.
General execution and virtual Note settlement capture the scheduled computer
through the same worker admission rule. It verifies current enrollment,
canonical owner group and Schedule edit permission. Both execution adapters
check Quiet Hours against due and delivery time with the exact retained approval.
Connected Rotation source retirement reads only active and missed Rotations.
Automatic and manual claims validate the exact occurrence revision and check
virtual Note reservations when applicable. Physical publications and Rotation
starts retain a durable pre-delivery claim and any pending manual receipt.
Virtual Flagship Board scheduling reviews the occurrence without recording a
claim. Its publication revalidates that exact occurrence and commits Current,
History, Activity, recurrence, and the final original together, as virtual
Note does with its frame settlement. SQLite applies the existing retention
order and global caps.
Stable row positions preserve the order of unrelated schedules and receipts
when one completes or an old receipt expires. Backup validation and operations
that require the complete Schedule collection still validate the full ledger.

With one due occurrence and 99 scheduled at least three days ahead, 30 warm
samples on a disposable store gave median reads of 21.55 ms for the full
Schedule list, 7.69 ms for due candidates, and 7.31 ms for Rotation source
retirement when there were no scheduled Rotations.

HA implements presentation behavior independently. Share specifications,
geometry vectors, state fixtures and reviewed AppText with the desktop
clients. HA owns its DOM and CSS, browser lifecycle and local guidance.
The existing text import consumes only its reviewed WPF subset. VestaMac
consumes portable .NET contracts and does not add a dependency to HA.
Note and Flagship Board overwrites recognize the same transfer intent and use
the same request-scoped confirmation in the writer. The review checks the
captured identity and revision before showing the frames and rechecks the Save
submission before returning to the writer. Only frame parsing varies by product. Ownership
transfer retains the archive's previous owner and uses the existing
revision-bound, product-scoped receipt and recovery path.
The installed Library always uses the connected repository. Both status and
retry require a ready, error-free v2 service before the browser can issue a
Library request. A fresh installation can still use native board execution
before enrollment. The separate shared_execution flag controls execution
only. Lost replies remain attached to their original writer during denial
or disconnect.

Both products use the same Board page validation, selection and hover reads.
Saved and Deleted append bounded metadata on scroll or keyboard navigation.
Boards retains its carousel windows. The server projects previews and the
typed Rotation blank from the observed page transaction for either product.
The browser checks that evidence before displaying frames.

Browser Library recovery holds one confirmation against the captured original.
Library and Category Settings use the same retained v2 writer for mutation
and outcome lookup. The browser sends the frozen reviewed request once and
checks its original token after a lost reply. Pending results keep the
original available for explicit review.
Acknowledgment performs its own authoritative receipt lookup and requires the
same collection, generation, and policy before releasing a missing original.
An overtaken policy reply cannot rebind the active recovery collection.
The Library policy watch owns observation for both products. Each observation
belongs to one browser authority, client, product and active query. Editing or
dragging may delay row replacement. It cannot postpone checking visibility.
Discard protected presentation on revocation and ignore late results from a
retired view. Advanced and the recovery actions follow the submitting client.
Only a shared Board category operation can use the catalog client from Note,
and only under the same actor and collection.
The fast Board observation read and ordinary paging share category and
lifecycle admission. Observation also verifies the returned collection and
policy before adopting recovery state. A scoped retry under the same authority
cannot replace a newer displayed generation.
See FRONTEND.md for the frontend ownership boundaries.

Paired Board visibility resolves the target product from the verified shared
profile before checking its native binding and coordinator. Physical Note and
Flagship use the same permission, visibility journal, schedule pause, and
actor-bound original lookup. Completed paired Hide and Show results are
independent of the replaceable native save intent. Lookup verifies the
actor, collection, target and operation, and reports the original decision
without reapplying it. A later Show does not resume paused occurrences.

Connected physical publication looks up an original by its issuing actor and
checks that actor's authority again before returning the outcome. Replacement
retires an in-flight reply while preserving the durable original.

Board and Rotation navigation use the same latest-read lifecycle. A tab,
section, or owner change retires retry delays immediately. An already sent
request drains and must pass its captured view and authority checks before
it can publish. Product-specific adapters still validate page data and frames.
The browser admits one metadata exchange and one preview exchange across both
products on each HA connection. Retiring a view retires its permission to paint
and lets an admitted exchange drain. The connection shares admission only.
Each read continues to verify its own product, authority and content revision.
Initial workspace selection and startup recovery use the same precedence for
an explicit link, the current target, and the saved preference.
Native Current, Refresh, and subscriptions require a visible board for both
products. The visibility stamp and browser identity fence any held refresh or
subscription. Hiding a board retires its existing presentation subscription.

History rejects older revisions within the same store and browser authority.
Explicit refresh, observation, and point-read recovery use the same admission
check. A replacement store or connected policy starts a new scope.

Schedule rejects older lists for the same store. A failed list read retains
rows, previews, and draft inputs only while the admitted browser authority
still covers the displayed schedule. Connected recovery verifies the current
collection and policy revision. Native recovery checks the admitted browser
administrator and current execution mode. A verified refresh reopens write
admission. A changed or inaccessible row cannot reuse its previous editor
preview. Original lookup keeps its own receipt checks and never replays a
schedule change.

The connected and virtual Note Schedule writers share `ScheduleOriginalCheckpoint`.
Each administrator has a separate session storage slot per writer. The writer
checks the operation identity and verifies exclusive storage and readback
before dispatch. The checkpoint carries receipt lookup metadata only. A
pending action cannot replace a previous reference, even if that reference
is unreadable. A definite storage failure leaves the change unsent.

Schedule list and point reads retire the same presentation on a verified
collection or policy change. A point overtaken by an ordinary generation
advance can refresh the Schedule view and retry only the selected point.
The virtual Note editor uses the row's content fingerprint and reviewed
metadata to carry a draft across unrelated ledger updates. Submission still
uses the current ledger generation and the existing exact receipt checks.

Board point and batch reads use the same transaction-local detail cache and
product-scoped record lookup. Presentation reads authorize the target through
the shared Board resolver. Batch replies authorize all members before
projecting any detail. The cache expires at the transaction boundary.
The connected peer delta route also carries bounded Board rename metadata
from verified receipts. A rename-only interval preserves category membership,
sort order, and continuation anchors. The viewer still authorizes each row and
admits incoming frames by exact revision. An already admitted frame may carry
forward when the interval proves its contents were unchanged. Note and Flagship
can also request frame-free metadata for an interval of Board renames,
combined name/category edits, and tag changes. The repository reads authorized
active metadata in the same transaction as the final receipt revisions and
requested scope counts. A scope that includes the Color Field receives its
visible original count. A proof that would cross a window boundary or lacks an
admitted row uses a scoped Library read.

For a direct physical Note, the native Schedule worker stores detached draft
and Current snapshots in its existing ledger. Its Rotation adapter uses the
existing Library run and slot tables and the existing Rotation clock. Native
entry identities are mapped to a separate target namespace. The dispatcher
rechecks target identity, visibility, execution mode and Quiet Hours before
dispatch. An uncertain slot can be acknowledged only against the exact run
revision and a fresh verified Current frame. Acknowledgment sends no frame.

Rotation History uses its acknowledged-slot reader for both products. The
portable Note target determines the frame contract, and the renderer fits
typed frames in the shared carousel. Use in Library verifies every page,
checks the current source authority, and adopts a detached draft only while
both History and the destination editor still own the transfer.

The browser uses the same pending-original guard and acknowledgment review
for Note and Flagship. It looks up the exact retained receipt before reading
review pages. If a user confirms an unknown outcome, it checks the original
again and revalidates the reviewed authority before closing it.
Bulk recovery can settle only the original batch whose client verified and
retained that receipt. Unsubmitted batches stay stopped.
The desktop preview slot also admits up to four exact-generation Board
details. It dispatches the same product-aware read parser and resolver as
the primary channel, so a held preview cannot block primary mutations.
The slot also admits exact Schedule point reads for Board and Rotation
previews. Schedule mutations and original-outcome lookups use primary
admission with their existing checks.

Saved and Deleted Board lists in both products retain one scroll-to-end
request while their owner is busy. Settlement resumes the same page cursor
only in the original view and session while the viewport is still near the end.

The administrator Schedule endpoint and the connected Schedule operations
use one Note parser and write path. The paired carrier requires an Admin in
the current connected collection and claims its live commit fence. The Note
owner records the authenticated actor, operation ID, and committed revision
in the same transaction as the change. The original-outcome read is
actor-scoped and cannot dispatch a mutation. Browser and paired actors use
separate receipt identities. Browser Schedule acknowledgment checks the
retained operation again. The standalone original lookup reads the one receipt
and its store generation. The browser reads the current list separately when
it has an outcome to display. A missing receipt requires the same store and
generation in the receipt check, the list, and the user's review. Physical and virtual
Note publication also recheck the original after confirmation and settle a late
verified receipt before allowing dismissal based on Current. The Schedule tables
in History own occurrences and actor-bound originals in a shared receipt sequence.
Publication schema 17 creates separate Schedule definition, occurrence, and original
tables. Occurrences can share immutable frame or Rotation content and options
across repeat rules and time zones. Claims update the occurrence and
delete leaves the definition available until its last occurrence is removed.
Occurrence identity is unique across targets. Due, reservation, retention, and
Rotation-source queries use typed indexed fields. The manifest binds those
fields to the stored occurrence, including for a read that skips the payload.
Standalone and paired lists read occurrence metadata and verified definition
lengths without selecting frames.
Quiet Hours approval projects the exact definition fingerprint recorded with the
occurrence. Exact reads and execution rederive it from the immutable content.
Controller and computer schedules both require the reviewed execution zone.
Changing the shared zone pauses stale virtual Note occurrences before dispatch.
Edit or retime under the current zone, then explicitly resume a paused series.
Resume cannot silently convert the old timing or preserve a stale approval.
Virtual Note uses the definition identity to produce its row-bound preview proof.
One ordered manifest covers every occurrence and original. Reads and writes
use the same SQL predicates for the two settlement scopes. Virtual Note Board
edits settle against Current and keep a monotonically increasing committed
revision under the actor and request ID. All other entries, including Rotations
on that same target, retain request fingerprints and execution outcomes.
An identical request ID in those scopes cannot satisfy both lookups. The
immutable definitions and row writer are shared. Startup refuses earlier layouts.
Both Schedule editors use the same civil-time and reservation decisions.
An active or claimed Board or Rotation occupies its target at the resolved
instant. The writer checks again under the publication transaction. Capacity
remains scoped to the owning partition. Editor reads verify the full manifest
and ordered occurrence metadata while decoding only the reviewed definition
and operation. At the retention limit, the owning receipt sequence is read to
evict its oldest member in order. Virtual Note rechecks the same scoped
selection against Current and the observed Schedule revision before committing.
Backup and integrity review still validate every definition and original.

Fresh setup creates publication schema 17 directly. Virtual Flagship and Note frames use
one product-keyed Current table. Board Settings in the same database stores
appearance and visibility in one target relation for physical Flagship, physical Note,
virtual Flagship, and virtual Note. The virtual Note target row binds the History and
Schedule identities. The shared startup selection is the only favorite.
The native registry owns both virtual device Areas independently. The shared
native Save journal binds each reviewed device ID and Area. A virtual Note
profile change settles color and completion in one SQLite transaction.
One settings originals table owns the native save intent and visibility receipts for all
four target kinds. History's publication
originals table owns both permit-bound and revision-bound publication proof.
The physical delivery claim commits before board I/O. Physical acknowledgement
settles the exact claim with History and Activity in the same SQLite transaction.
Virtual Current, History, and the original publication receipt settle together.
Receipt-only writes leave the visible History revision unchanged.
Each publisher lives on the shared History entry.
Installed startup refuses earlier History formats and verifies the current
ledger without rewriting existing outcomes. First setup creates the shared
store when absent and binds blank Note Current, target settings, and the Schedule
partition in one transaction. Hide checks the registered publication identity and
settles visibility, startup selection, affected Schedule pauses and any paired
visibility receipt in that file. Native HA metadata changes retain a reviewed
intent for explicit recovery. Shared board registration still binds the shared
profile and private credential store under a single same-volume rollback-journal
transaction. The private store checks its registration and journal policy
on the connection that performs the commit. Registration opens no second
private connection. Content exports must exclude that private store.
Note and Flagship use the same first-instant rule to admit a future local
minute for create, edit, or Resume, including daylight-saving transitions.
The frame, occurrence, History and committed Note revision stay atomic.
The Schedule store owns the compare-and-write against its tables in History,
including the virtual target's reservations and retained originals. History owns
the outer transaction so failed admission or commit rolls back all participants.
Both connected Schedule paths report a retired policy as an authority
change, including during the closing check for a virtual Note preview.
Timing-only virtual Note edits pass through the same typed Schedule command
validation as the other edits. The gateway passes the authenticated policy
revision separately from the request and still admits retiming only on
the connected path.
The browser binds one reviewer and one connected Library owner across the
virtual Schedule policy read and command. Replacing either retires the
operation before the next exchange.
The browser discovers Schedule mode through the shared Library status
request. Connected lists, previews, changes and original lookups use the
connected Schedule carrier. Standalone lists and retained standalone
originals use the native Schedule endpoint.
Connected Note and Flagship share the Schedule permission projection.
Private placeholders expose permitted timing and actions without captured
content or the reason an occurrence was missed.
Backups validate the History and Schedule bindings in the shared file and retain
the committed revision.

The administrator Board current and send routes and paired publication
operations use one durable Note outcome ledger. A browser administrator and
paired actor have distinct receipt identities. Writes check their existing
authority and the reviewed target revision at the atomic frame, receipt, and
History commit. A browser reconnect checks the actor-bound original by
operation identity. It cannot replay the original write.

One runtime owns the Note and Flagship scheduler clock and shutdown
drainage. Both use the same active-slot discovery, dispatch grace,
collision ordering and recurrence settlement. Completion retains later
elapsed clocks as missed and advances to the next eligible clock.
Virtual Note and Flagship commit Current, History, and the exact single-Board
Schedule occurrence and original in one SQLite transaction. Physical Note and
Flagship commit the occurrence and original with confirmed History and attribution
after the provider acknowledges. Physical Current remains an independent board
observation. Virtual Flagship and both physical products use the same bounded
occurrence writer against the Schedule tables in the primary History database.
A lost worker reply preserves the settled occurrence and recovery checks its
original without resending the frame.
The physical executor retains its commit checks, claimed runs, and
uncertain-delivery handling for external sends.
History's publication transaction settles the Schedule parent for both direct
delivery and the first acknowledged Rotation slot. It uses the same exact
occurrence and original writer and emits a Schedule refresh after commit.
A repeated Rotation settlement leaves the Schedule occurrence and refresh
state intact.

BACK-078 retires known attribution keys with their owning SQLite transaction.
The shared attribution participant admits the same registered rollback
journal for content operations, native receipt projection, exact actor
lookup and backup. Missing data is never initialized by a reader. Only
SQLite hot-journal recovery permits a writable reopen, and application
queries remain read-only in that snapshot. Existing receipts require no
writer reservation. New actions recheck the original actor under the lock.
Board and Rotation purge use one indexed delete per purged identity, scoped to
the collection, display actions, and canonical record revisions through the
final purged revision. Operation attribution keyed by the original nonce stays
available for recovery.
Board History deletion and rollover use exact removed identities. The attached
attribution participant rolls back with the content and leaves original
receipts, deletion markers and scheduling references intact. Existing orphan
review continues through the separate exact-key offline tool.
The review reads one History revision and one binding per merge participant
inside the same snapshot. Capacity refusal must leave that evidence and the
exact original readable after reopen on either product.

At 20,000 valid attribution actions, a request needing another stamp fails
with `attribution_capacity`. The content transaction rolls back and existing
records, diagnostics and exact originals remain readable. A physical claim
already committed before delivery remains uncertain and must never be resent.
Invalid or over-limit stores still close admission.

Diagnostics Data (BACK-162) uses the existing administrator Library WebSocket
and checks the current HA user, connection and Library owner before returning
the snapshot. The Library worker reads fixed aggregate counts from the owned
SQLite stores with bounded lock and query times. Disk usage totals cover the
listed database files. Missing or unreadable counts remain unavailable, and
the response contains no file paths, content, or actor identities.

Gateway failure diagnostics use fixed labels for Library read operations,
purge commands and exception families. These labels can be compared with
desktop timing entries without logging request bodies, record names or
exception text. The two logs do not share a request identifier.

Fresh Library creation seeds the Rotation delivery epoch. The first cursor poll
uses a read-only transaction even before any delivery. Each confirmed slot
appends a notification in its existing settlement transaction.
An idle rotation delivery feed read verifies the current store epoch, head
sequence and cursor token inside the existing authorized read. An exact head
cursor returns an empty page without separate anchor and range queries.
Older cursors still check retained anchors and page the available deliveries.

The native action selector refresh reads current Library policy every five
minutes. An unchanged policy and the same active Library owner and connection
can reuse the previously verified public labels. A changed policy requires a
bounded rescan and a second policy check before publication. The labels carry
no execution authority. Native actions still take their own current decision.

Native status uses PresentationSource's bounded passive metadata registry. It
does not acquire the active content-view registry, websocket capacity, History
observation baseline or physical polling listener. Both registries receive
settled notifications and owned teardown; the native coordinator still owns its
existing metadata-only interval. Native owner retirement is a synchronous HA
callback returning None; HA removes runtime_data after unloading, so retained
status/calendar instances treat a missing runtime as retired/unavailable.

The platform timing split retains HA's native async_pause_setup /
WAIT_IMPORT_PLATFORMS context around the awaited uncached public loader call.
Native forwarding otherwise sees cached modules and cannot account for that
earlier import wait. This is accounting, not executor/scheduler control; cache,
shared futures, setup locks, cancellation and awaited forwarding stay HA-owned.

Setup diagnostics retain one bounded numeric/string summary of the slowest
completed owned worker. Its individual work record also includes worker-thread
CPU time, so it remains available when the worker is slow enough to emit a
warning and the overall setup summary is debug-only. The summary covers the
queue, executor, callable, loop return and eight fixed inclusive validation
sections. Final setup logging repeats it so HA's grouped
five-message display cannot hide worker attribution behind later imports. No
content/results/authority or job list is retained. Reporting is once after
settlement; retired observers ignore it, and diagnostic failure cannot replace
worker outcomes. Timers, sixteen-job observer bound and admission stay unchanged.

Native Stop preserves the existing target gate, current authority and precommit
fence. After ownership validation, a terminal Assistant original reports idle
without a write or interruption notification; uncertainty is never acknowledged
or replayed by Stop. Native fixtures use real connected authority, transactional
SQL and rotation owners; only discovery is synthesized. Linux/installed execution
is separate from the source and offline foundation gates.
Stop's operation-local thread-safe marker records successful commit claim, not
COMMIT. Late worker-result/scope failure after that boundary returns uncertain.
The parent operation owns one shielded worker-call task and retains its target
lease through actual settlement, even on repeated cancellation. Cancellation
retires the fence before drain; known preclaim errors retain their classification.
No result/authority cache, mutation retry, stale original read or new timeout is
introduced. Existing shutdown owners retain incomplete work under their budgets.

Before starting its configured entries, VestaHome prepares the needed native
platforms in one regular HA executor job using HA's thread-safe platform cache.
This avoids a second trip through Core's shared boot import queue. Playground-only
installs prepare the sensor and calendar. HA still awaits entity forwarding after
each coordinator is admitted. If early import fails, the entry runs HA's normal
loader and failure handling. Platform preparation logs the worker's measured
queue and execution intervals. The fixed-label module spans separately report
first-body offset, body window and tail without summing nested spans.

Library startup reports header and schema selection, packaged
manifest load, SQL open, and coherent snapshot validation separately. Catalog
registry admission reads the fixed asset and overlay rows together. Every
asset, category and replacement is still checked. Rotation run admission may
reuse an exact immutable payload decode within one validation call. It still
reads and checks each row identity, target, status, request fingerprint,
execution link and archived original against the current snapshot.
Connected ownership checks each lineage in one grouped scan. Every member must
agree on owner and creator, including whether those values are absent.
The startup ownership and attribution scans transfer bounded metadata pages from
SQLite to the existing worker. This reduces interpreter-lock handoffs during HA
boot. Each decoded row passes the same field checks. Receipt reference batches
retain their original table precedence, deadline and revision floor.

Catalog validation parity remains independent of presentation text: Python and
.NET admit the frozen version-one inventory and logical variants, while display
captions use the reviewed AppText import through a stable-identity presentation
map. Renamed categories and user rows retain their names. Current wire names, assigned
identities, hidden-original links and replacement recovery do not become resource
keys. Color Field remains protected against replacement; other originals retain
their own identity/payload while separate replacement records are restored or
retained. See parent BACK-132 and CATALOG_PARITY_HARDENING_2026-11-25.md.

Native schedule/status projection refusal is separate from storage admission.
Known unavailable metadata and ValueError/OverflowError from pure projection
computation raise LibraryError without poisoning the shared Library worker.
Snapshot, authority and integrity checks stay outside that conversion; actual
LibraryStorageError still closes admission. A transition to failed state logs
only a controlled phase and allowlisted storage reason (otherwise other), never
exception text, SQL, paths or payloads. Diagnostic sink failure cannot replace
the retained operation result. This fixes an isolated failure mode; it does not
establish the cause or resolution of an installed Unconfirmed incident.

Startup receipt references are validated in blocks of at most 64 within the same
read transaction, preserving old UNION ALL/fetchone table precedence. Every
reference/revision, nonce, fingerprint, canonical result and integrity/deadline
check remains required. Block maps are discarded immediately; no receipt or
authority cache survives an admission. Library names use str.translate with the
exact frozen ordinal table, never locale/Unicode uppercasing.

NativeRead shares overlapping next-publication projections across physical
and virtual boards with the same captured scope. HA owns the background task.
Failed or completed waves retire, and
every waiter checks current scope after completion. A cancelled waiter cannot
cancel shared work. A wave seals its requested targets after one loop turn,
before worker submission. A late new target starts fresh work; a single-board
read does not parse unrelated schedule dates. This groups the schedule read only: rotation scalar reads
remain independently admitted. Selector refresh is single-flight, drops late
schema publication on stop and discloses its existing up-to-512-item limit.

Native status captures one coherent schedule/rotation pair. If its captured
ownership changes during that read, both values are discarded and a fresh pair
is attempted once after retained work drains. Only NativeScopeChanged admits
that bounded retry; authority/storage failures and cancellation are never retried.
A second turnover remains unavailable. No result or authority survives a read.
The optional initial status projection starts through HA's async_at_started
callback, with its unsubscribe owned by entry unload. Entity registration no
longer awaits that metadata read; physical board first-read verification remains
awaited before platforms. Schedule/rotation entities stay unavailable until the
first successful projection, while current board observations keep their own
verified coordinator state. This adds no independent timer or polling loop.
Native status publication and presentation listeners explicitly use HA's callback
declaration: their synchronous entity-listener notifications must execute on the
event loop, never be dispatched by HA as executor jobs. Publication timestamps
remain verified event metadata; the callback does not perform storage or replay.

Platform timing separates HA-owned group import/forward awaits from six fixed
local module-import spans (binary_sensor, button, sensor, calendar, native_status
and entity). Module probes wrap the same imports in the same order, never install
global import hooks or replace HA's cache/in-flight loader. Wall, process CPU and
current-thread CPU are distinct; nested/concurrent spans must not be summed.
Slow spans use the existing one-second warning threshold; fast spans remain debug.
Labels are closed constants and contain no identities, configuration or payloads.
Logging failure cannot replace import exceptions or alter lifecycle admission.

Rotation target links deliberately retain the latest terminal run until replacement
or archival. The native scalar status reader validates against every RunStatus:
active/uncertain retain their distinct states; a known terminal original projects
to idle without hydrating its definition or rewriting its receipt. Unknown status
values remain storage-integrity failures and close Library admission. Never classify
valid stopped/completed/replaced/empty/blocked/acknowledged evidence as corruption.

A fresh Library stays on native Schedule and Rotation execution across
completed backups and restarts. Arming and releasing a backup advances the
role revision twice. A positive revision proves initialization only. Routing
also requires a verified policy with no enrolled computers or groups,
no restore hold, no Library error and no shared execution stores or hosts.
While backup is armed or after enrollment, native fallback stays blocked.

Native Rotation status reads the exact target through the admitted read-only
worker even before the first execution. A verified empty or terminal target
reports `idle`, displayed as “None active”. A retained active or uncertain
run stays unknown until execution
has reconciled startup evidence. Observation never initializes execution,
creates a publication database, interrupts a run or retries a delivery.
Missing authority or an unbound target cannot establish `idle`. Failed metadata
reads still mark the coordinator unavailable.

The per-board calendar retains Home Assistant's event-derived on/off values
for automations and its device-derived name. The native status owner supplies
the current public marker, next due time, all-paused evidence and Rotation
state. The calendar observes the same visibility stamp and changes its registry
translation key only when the label changes. The schedule_status attribute
records the classification separately from the event state. Hidden calendars
suppress events and retain user hiding. A storage or authority failure cannot
supply empty-schedule evidence. See [calendar labels](NATIVE_HA_FEATURES.md#calendar-status).

Next scheduled publication uses the same metadata read for both sensors on
physical and virtual boards. Its primary text shows the next public due time
in Home Assistant local time or “None scheduled” after a verified empty read.
The original `next_publication` timestamp sensor keeps its unique ID and
automation semantics. It is a diagnostic hidden by default on new registrations.
Existing registry names and visibility choices are left to Home Assistant.
If exposed, this diagnostic can show Unknown when there is no real timestamp.
Neither display starts a second query or timer.

The parent VestaHome docs/validation/PRODUCTION_REVIEW_2026-11-25.md records the
fresh non-AI production review and measured native calendar expansion cost.
Repository Issues own corrective work and native
qualification order. Selected implementations and local evidence are recorded in
the parent docs/validation/PRODUCTION_OWNER_FIXES_2026-11-25.md. Quiet Hours
redesign remains reverted. No schema or mutation-authority change is introduced.

NativeRead owns native Schedule and status reads. It captures the Library,
Schedule store, connected owners, bindings, and virtual provider on the loop.
Calendar and next-publication observations select SQL occurrences for the
exact targets before expanding times. A shared read projects Board and
Rotation occurrences from both journals. Native entries use Board Settings
visibility and the embedded Playground uses its Current visibility epoch.
The retained Library worker checks connected authority around the projection.
The loop then rechecks ownership, bindings and the captured visibility stamp.
Cancellation retains admission until the worker completes.

Direct Note and Flagship metadata edits use `rotation_rename` for a new name
with an optional destination and `rotation_move` for a destination alone.
Admission checks the exact row, product, effective owner, revision and distinct
indexed sources. Execute repeats the checks inside the write transaction.
The metadata writer requires a valid definition and source index established
by the content writer. It commits the metadata, generation and original receipt
without reading or rewriting the definition. A metadata edit preserves the
author, privacy, ordered entries and tags. It never creates a Deleted copy.
After a lost reply the client checks the original token.

The existing rotation_save contract also admits a changed name/category on a
retained undersized rotation only when its definition, privacy and tags are
identical to the currently admitted record. Identity, owner, lineage and creation
time remain with the existing writer. New/changed content and publication still
enforce the minimum independently.

The parent docs/requirements/native-home-assistant.md maps the native HA packet
to existing owners and acceptance evidence. Its spec/home-assistant-native-features.md
owns behavior, while parent BACK-139 alone owns current remaining delivery gates.
Earlier event/device qualification is not native action/calendar acceptance.

Native HA actions use administrator/internal HA call authority and fresh
connected Library policy as Assistant, preserving one-use permits, target gates,
source eligibility, Quiet Hours, originals and uncertain-result recovery. They
do not replace the linked-computer carrier or selected-origin publish bridge.
Device triggers borrow native event/context attachment independently of Activity
recording. Content-free status and read-only per-board calendars share a metadata
coordinator; no extra board poll or source payload cache is introduced. Active
rotation state has a scalar-only retained-worker read. NativeRead projects
Board and Rotation occurrences inside the retained worker using the scheduler's
timezone rules. A single read_native_targets query covers both virtual siblings
and physical targets. Private slots have generic calendar timing only and are
excluded from public next-publication results. The worker rechecks authority,
installation and target visibility before delivering a result to the loop.

Gateway commands share check_admission at the current authority boundary.
Board Settings checks the exact original by kind, actor, target and operation
in the owning transaction. No broad Settings read can stand in for an original.
See
docs/NATIVE_HA_FEATURES.md and the parent spec/home-assistant-native-features.md.

History metadata lists return the exact summaries already admitted by _run in
that same read transaction, avoiding a second receipt/digest/metadata pass.
Every subsequent call still opens and validates a fresh transaction; no rows or
authority are cached between requests. Non-list reads and write commit/recovery
fences retain their existing owners.

History reads retain fresh admission and integrity validation. Empty response
projections skip author attribution when there are no subjects; nonempty replies
keep the existing author owner. Mixed rotation History streams metadata directly
when no hidden-run markers exist, otherwise tests membership in bounded 128-ID
batches and extracts JSON metadata only for visible runs. All reads share the
caller's coherent transaction; no tombstone, authority, policy or receipt cache
survives a projection. Existing ordering, redaction and last-30 retention remain.

Continuous frontend board loading is a metadata projection owner, separate from
mutation authority and original-only receipt recovery. See docs/FRONTEND.md and
the parent spec/connected-access-policy-v1.md for continuation retirement rules.
The browser retains the command's expected generation and result shape before
dispatch for both Note and Flagship. The same verifier checks the execute reply
and any later original lookup. A mismatched receipt keeps the original
unresolved. Recovery cannot resend the command.

Connected startup admission validates each row identity and raw SQL privacy flag,
then uses the existing Ownership constructor to freshly validate lineage, owner
and creator together. It does not repeat those same canonical UUID parses before
that constructor. No ownership, role, policy, receipt or cross-row result is
cached; coherent transaction, deadline, lineage-consistency and integrity checks
remain unchanged.

Startup item validation reuses only identical complete joined-category values
inside each existing 64-row scan batch. Changed values, subsequent batches and
subsequent admissions decode freshly. The coherent SQL transaction, every item's
payload/metadata/tags, rank and per-row deadline remain. This is bounded structural
validation reuse, not retained authority, policy, generation or receipt evidence.

Native room presentation has one grouped area-picker in editing/setup/import.
Missing imported location reconciliation stays in the originating form and
requires an explicit choice, including No room. A replaced snapshot or
generation invalidates the old handler. Playground Assistant and Playground
Assistant Note start without an assigned room. The registered HA device owns
the room, and Settings uses the same reviewed `save_target` command and native
Save journal for both products. A lost reply blocks another assignment until
fresh workspace readback. Opening Settings never submits a room choice.

Rotation startup admission streams 64 Rotation rows at a time in the same
coherent read transaction. Each batch joins the definition on identity and
product and uses separate bounded source and tag queries. It verifies the
definition, entry count, encoded size, name key, ownership, lineage and indexes
without a Cartesian product or per-record point queries. Complete integrity,
foreign-key and deadline checks remain owned by startup admission.

Each rotation-admission batch may reuse an identical immutable definition decoded
from that batch's freshly and strictly parsed JSON. The owner is discarded at
the next batch; at most 64 definitions and 256 KiB of serialized keys are kept.
Eight misses without reuse release the keys and fall back to the original strict
decoder. Nested size limits precede lookup, and every record still validates its
metadata, ownership, name/source/tag indexes and revision. Reuse contains no
authority, receipt, SQL row or cross-operation admission result. Ordinary point
reads retain their existing independent decoder.

Item-tag startup admission also streams 64 records per batch. Exact-key indexes
and protected catalog replacement eligibility are checked with bounded queries
in that same read transaction, including later batches and empty tag sets.
Only schema presence is reused within this transaction; permission, receipt and
content decisions remain fresh. Deadline checks continue inside index scans.

Native room observation recaptures trusted metadata for each coalesced signal.
Unchanged board assignments skip combined-save receipt inspection, while room,
floor and entity-override changes still invalidate presentation metadata. Actual
board changes retain the existing combined-save proof and recovery owner.

Platform timings separate integration lookup, platform imports and forwarding,
with closed scope/cache labels and elapsed/process-CPU durations. Process CPU is
whole-process activity during the span, not isolated import CPU. The existing
native loader/cache and awaited registration/cleanup are unchanged.

Quiet Hours opening waits on bounded read-only Library status checks while the
store is new/starting. Ready is followed by the existing fresh protected read.
Failed/closed/unauthorized states stop; closing aborts the wait and retires late
results. No failed write, original or permission decision is replayed or cached.

Startup base admission streams at most 64 joined item/category rows per
batch in the existing coherent read transaction. It shares full item payload and
metadata decoding with normal point reads and validates the joined category.
The tag pass decodes every tag payload and checks the index in that same
transaction. Rotation validation has a separate clock from item tags.
Missing category references remain visible through LEFT JOIN and each item
retains its deadline check. Schema, quick_check, foreign_key_check, rank,
tag-index, ownership and receipt validation remain.
No collection-sized cache or cross-operation authorization result is retained.
Startup worker diagnostics compare elapsed work with worker-thread CPU time.

Canonical Library UUID validation parses each supplied string once, then checks
its exact canonical spelling and nonzero value using that same parsed object.
Every call remains fresh; no identity, role, permission or receipt decision is
memoized. This preserves the existing error and strict-type contract.

Physical platform forwarding remains awaited within the existing entry cleanup
guard. The same native HA loader/cache is measured separately from forwarding;
cached platform imports are reused. Callback and entity-added timing retains
superclass lifecycle execution, and failures/cancellation propagate to the same
shutdown/unload owner. No early-ready state or widened concurrency is introduced.

Strict nested rotation JSON is parsed once at the outer envelope. Parsed message
objects retain exact fields, integer dimensions and all logical-bit checks;
construction still returns immutable messages, and exported data has detached
rows. Saved definitions retain the former default-JSON nested length bound before
direct decoding. Duplicate members and non-finite constants are rejected by the
outer recursive JSON parser. Canonical output and existing wire/store limits are
unchanged. No authority, content revision, receipt or validation result is cached.

Native attribution replay verifies the complete requested receipt set in one
fresh SQLite read transaction after the existing file/schema/integrity checks.
An already-projected set returns without a writer reservation, preserving the
first recorded actor. Missing keys retain the original BEGIN IMMEDIATE transaction
and per-key rechecks, atomic commit and failure behavior. This is metadata
idempotence, not cached authority or publication-original recovery.

Setup timing is a separate bounded observer of the existing closed setup stages.
One watchdog and a final total distinguish the active/slowest stage from event-loop
delay. Fast setup remains DEBUG-only; observers retire on return, failure and
cancellation. Logging cannot replace setup failures, retry policy or retained work.
The submitting setup attempt may label at most sixteen Library jobs. Each wrapper
keeps its original callable and records FIFO queue, default-executor wait, worker
execution and return-to-loop times separately. Labels are captured before queue
submission, not inherited from the job that later pumps the scheduler. Completed
jobs taking at least one second warn; faster jobs remain DEBUG-only. An unfinished
callable is never reported as completed. Observer retirement prevents background
tasks inheriting an old setup context from generating further startup job records.
Eight closed validation sections (merge, base, tags, rotations, catalog, connected,
item_rows, integrity)
are measured only inside such a worker. Times are inclusive; tags contains
rotations; base contains item_rows/integrity. Do not add overlapping spans.
Thread-local context retires in finally,
including failures. Sections do not replace deadline, schema, integrity, source,
authorization or receipt checks, and retain no content or row identities.

[ACTIVITY.md](ACTIVITY.md) owns metadata-only HA device Activity, per-entry
preferences, unchanged publication automation events, and read-only automation
discovery. Activity is a best-effort observer of verified outcomes and never
participates in authorization, publication, receipt settlement or recovery.
Native Activity descriptions now carry per-category icons and optional invocation-
time script identity/name snapshots. Real HA publication/run contexts support
native entity links, causal details and trace navigation; no trace or actor is
invented. Contexts are metadata only and never replace existing admission fences.
Each board and Playground also exposes a nonpolling, content-free Activity sensor
as the full native Activity panel's device/integration filter source. New custom
events capture its enabled native registry entity ID, while their descriptions
retain script subjects and actual cause/trace contexts. No per-event sensor state
writes, history backfill, or publication/recovery dependency is introduced.
The three automation event payload contracts remain unchanged. ACTIVITY.md owns
the optional fields, capture lifetime, historical rendering and privacy boundary.

Policy replacement qualification includes real concurrent Windows readers,
permanent contention and cancellation before/after OS replacement. The existing
bounded retry never repeats its authority claim. Failure-only diagnostics expose
numeric sharing-violation/read-only discriminators, never paths or document data;
plain access-denied does not identify the interfering process.

## Retained rotation category moves

The authenticated peer-delta read can opt into compact category moves. A
contiguous, retained interval of one category-move kind can return identity,
revision and destination for up to the existing 128-generation window. Each
included change still requires its retained receipt and current View access.
The receiver binds the result to the same collection, policy and baseline;
unchanged Rotation definitions may be reused only with this move proof. The
ordinary peer projection retains its 32-identity limit.

`rotation_move` changes only the category of an authorized retained record; zero
or one remaining occurrence is allowed. Exact revision, destination, source
visibility/privacy, transaction authorization and receipt recovery still apply.
`rotation_save` and publication retain the two-occurrence minimum. The imported
board-rotations contract owns this distinction. An isolated Windows policy-I/O
test reproduces real replacement denial with an open reader and verifies the
existing bounded retry without an extra authority claim; it does not attribute
the historical interfering process or broaden production retries.

## Publication outcome automation events (BACK-142)

Physical provider acknowledgement and durable Playground commit now emit
`vestahome_published` through HA's loop-side `hass.bus.async_fire`. This means
accepted, not physically settled. A definitive provider rejection after dispatch
emits `vestahome_publish_failed`; a currently authorized, valid execution refused
before dispatch by scheduling/admission policy emits `vestahome_publish_blocked`.
Malformed requests and denied actors emit neither. Timeout, lost/unknown reply,
cancelled physical delivery and arbitrary internal errors do not invent a failed
publication. A retained virtual write may still emit its actual durable commit
after its waiting caller was cancelled. Post-ACK actions/history/readback failures
cannot turn that acknowledgement into another failed publication event.

All three events have the same exact v1 metadata schema:

```json
{"version":1,"entry_id":"<native HA config-entry ID>","publication_id":"<fresh UUIDv4>","virtual":false}
```

`entry_id` identifies the native physical or Playground board, remains stable
across ordinary reloads, and changes if the entry is removed and recreated.
`virtual` is true for Playground. `publication_id` is an opaque identity minted
for this actual attempt, shared across its nested adapter/coordinator calls. It
is deliberately independent of private Library, history, receipt, rotation and
ownership identifiers. Event payloads contain no message, board name, hardware
identifier, user identity, credential or exception details. The normal HA event
context is notification metadata and never grants publication authority.

The automation event owner is an ephemeral task-local attempt. Its terminal
marker is consumed before dispatching to the bus for at most one best-effort
terminal emission per actual attempt. Separately, the confirmed publication
transaction stores pending device Activity in History SQLite. The Activity
worker resumes pending handoffs with the same opaque ID after process restart.
The automation event and attached scripts stay outside this retry path.
A later explicit publication
gets a fresh identity. Original/receipt lookup, repeated execution of an already
consumed permit, preparation/preview, readback, startup/recovery, exposure changes
and restored scheduler claims do not reconstruct events or resend work. Paired
physical acknowledgement writes confirmed History, attribution, and the
original outcome in one transaction before emitting success. Rotation member
Activity and follow-up actions wait for the durable slot acknowledgement for
both product types and delivery kinds. The Rotation owns member History.
An outcome bus failure logs only
a fixed failure message and cannot change acknowledgement, retained receipts,
original-only recovery or later publication actions.

The existing trusted post-publication action service keeps its separate
origin/recursion guard; these notifications do not widen it or add a general
automation publishing command. Authority, revision checks, retained work and
receipt verification stay with their existing owners. Disposable tests exercise
actual coordinator and scheduler bodies with inert HA adapters; installed HA
bus delivery remains part of live qualification.

HA public API references reviewed 2026-11-22:

- https://contributors.home-assistant.io/core/internals/events/
- https://contributors.home-assistant.io/core/integrations/events/

## Physical-import readiness handoff

The retained configuration task records its receipt and returns to the requesting
task before closing verification. The requester then reads the actor-bound
original and verifies native readiness before registering its synchronous final
delivery guard. This prevents an ordinary native metadata read admitted during
the retained-task handoff from invalidating a previously captured ready proof.
Native health waits within its 30-second budget and accepts only a snapshot whose
management task is still the latest operation; an overtaking operation requires
another fresh snapshot, even if it already completed. This task identity is
request-local evidence, not cached permission or recovery state. Authority/owner,
configuration and recovery guards remain, and closing verification performs no
write or receipt replay.

Rotation rename, move, category removal, tag edits and Delete/Restore share
one metadata writer inside the Library transaction. Admission and mutation
independently decode the stored record. Save compares product, timing and every
ordered occurrence, including its identity, source, frame and transition. An
equal definition retains the validated instance. A changed definition still
archives the previous version and writes the replacement in the same transaction.
Privacy changes also retain the full writer.

The metadata writer verifies the source index and authoritative tags before
updating the exact prior revision, name key, category and product. It preserves
ownership, privacy, creation time, creator and lineage. Only explicit tag edits
change tag rows. The saved envelope still includes the full definition, so one
bounded serialization remains. Direct edits retain the 240 KiB limit. Removing
a category uses the existing storage limit for each retained member, including
deleted members of either product. Any failed guard rolls back the whole change.
Authority, attribution, generation, receipt and original recovery checks stay
with the existing transaction owners.

Connected role stores retain at most one immutable parsed/validated document and
its exact source bytes (bounded to 256 KiB). Startup's normal read warms it.
Every subsequent read still checks path/parent types, registration marker, size
and newly read bounded bytes. Only byte-for-byte equality can skip JSON/schema
work. Mutable readers get independent copies; worker authority captures read the
deeply immutable document directly, avoiding copies of unrelated computer/profile
records. This is freshly verified input, not a retained authority decision; every
capture still reads source bytes and resolves the actor again. Role changes and successful
replacement clear the decode cache; changed bytes revalidate without relying on
mtime, revision alone, notifications or a TTL. Failed reads clear it as well.
This is not a cached authority decision: actor resolution, role/category grants,
entry captures, commit fences and final verification still run. Client permission
projections and current request/receipt recovery remain unchanged.
Final verification compares aliases and explicit category grants as well as role
and policy revision, rejecting same-revision out-of-band authority changes.

No-confirmation selected board/rotation lifecycle writes with complete expected
collection, generation and policy fences can dispatch directly after Prepare.
The selected target set must be unique and bounded to 64 and the write must request
a verified delta. Execute retains its current reservation/policy/generation and
per-target permission checks and commit fences. Confirmation-required or partially
fenced actions retain the separate client policy read; closing projection proof
and uncertain-original recovery are unchanged. Four batches now use 13 rather
than 17 policy exchanges in the profiled warm board Restore path.

The existing opt-in Library timing logger now splits policy capture, role-store
read, SQL open, transaction setup, metadata, catalog setup, query, commit and final
verification. Spans are request-local, bounded, closed-label and inclusive; parent
and child time must not be summed. Disabled tracing reads no clock and emits no
information messages. Timer/sink failures do not replace policy outcomes.

Connected board bulk admission reuses immutable decoded item, ownership and
category records only while checking its bounded (at most 64) target set. Every
target still runs the current action decision. This read scope ends before
receipt reservation, delta capture or content mutation, including on failure.
Prepare and Execute use separate scopes and fresh authority captures/fences;
mutation never reuses an admission snapshot. Existing post-mutation projection
reuse remains a separate scope. This does not cache authorization decisions.

Selected board lifecycle mutation has a separate per-target input scope. It starts
after admission/selection validation and reuses validated item/category/ownership
reads only before that target's first SQL change. SQLite `total_changes` retires
reuse for the remainder of the target, including direct SQL or trigger writes.
It never rewarms after a write: a later savepoint rollback must not expose a
cached post-write value. Ending the transaction also retires reuse. Scopes cannot
nest with projection/admission caches and clear in finally on success/failure.
Each subsequent target, reservation and transaction starts fresh. Naming probes,
authority decisions, receipt handling and commit fences remain uncached.

Ordinary selected board delta capture projects the bounded target metadata and
category rows in one query after full admission. It uses the same metadata
validators, preserves target order and validates linked overlays before declining
the optional delta. Full payload/tag checks remain in admission, the fresh
per-target mutation read and post-write projection; capture does not become an
authorization endpoint or expose board payloads. Missing/inactive categories and
linked/original selections retain their lifecycle/recovery and fallback owners.

Multi-board Delete ranks the View-filtered Deleted collection once, just as
Restore ranks the active collection. Hidden originals participate only when the
actor can view them, private/foreign Trash follows the existing SQL visibility
predicate, ties use ordinary rank-descending/id ordering, and target filtering
happens after global ranking. Single-board actions retain scalar counting. These
are ordinary projection positions; recent timestamp ordering is unchanged.
Post-delete row validation uses a separate bounded read-only projection scope.
Missing/invisible ranks decline only the delta, preserving the committed receipt
and full-read fallback. No index/schema, cache lifetime or transaction limit changes.

The existing DEBUG timing logger adds closed-label request-local Execute stages
for selected lifecycle commands only: authority, authorization, delta capture,
mutation, receipt serialization/persistence, peer-change retention, projection,
SQL setup and commit. Disabled tracing reads no clock and logs nothing. Spans are
inclusive, so nested costs must not be added together as independent durations.

Rotation restore first proves original-name occupancy within its authorized
transaction. The namespace count used to bound recovery-name allocation is
needed only on collision; the available-name path does not scan that namespace.
This does not cache authorization or names across transactions. Receipt commit,
generation/revision checks and rollback/recovery keep their existing owners.

Catalog-backed saved-board restore uses the same collision-first counting rule.
Its occupancy proof still includes immutable catalog reservations (except the
explicitly allowed linked original) and the current target ownership namespace.
Each subsequent row observes names restored earlier in the transaction; there
is no batch-wide snapshot that could allocate duplicate recovery suffixes.
Collision candidates are probed in blocks of eight (the SQL boundary admits at
most 64 keys), preserving the shared scalar-safe suffix order. Within a single
monotonic restore batch, a hint may skip only an already-proven occupied prefix.
The successful candidate is always probed again; no
free-name or permission result is cached. The scope clears on failure and success,
and each colliding row retains a fresh namespace-count bound.

Multi-item ordinary board-restore deltas rank the active View-filtered combined
Library once in their existing transaction. Target filtering happens after ranking, retaining global positions.
Each row still passes the existing View and revision checks. A missing target or
failed projection retains the committed receipt and full-read fallback. Linked
original selections keep their existing fallback instead of using this path.
Single-item selections retain the scalar predecessor lookup, avoiding a whole
collection ranking for one restored item.

Only after mutation completes does restore projection enter the existing
board-detail read scope. It reuses validated immutable items, raw ownership and
category states for at most 64 targets; authority decisions are never cached.
The scope clears on success or failure before commit fences run. Admission and
mutation continue using fresh reads; no value crosses a write or transaction.

An exact locally retained uncertain bulk original can advance content generation
without changing authority. Deferred visibility verifies current View-filtered
metadata with closing policy/generation proofs, hides absent or changed record
pixels and keeps original recovery available instead of applying a 64-row preview
ceiling. Authority drift still retires the view. Fresh admitted rendering resets
temporary hidden rows; receipt recovery never resumes later batches.

The optional native bulk diagnostic requires administrator status and both
`vestahome_timing=1` and `vestahome_bulk_diagnostic=1`. It can discard one second
committed reply only for an exact reviewed selection of labeled Codex test
records. It cannot initiate writes, discard purge replies or recover originals.
Only the normal writer/recovery owns tokens and verification. The hook and its
count-only console output are page-local; normal navigation has no diagnostic UI.
Reload diagnostics use closed reasons: page, initial, navigation, manual,
background, mutation-fallback, receipt-recovery and unspecified. They report a
reload request, not proof of a whole-Library download; ordinary paging must not
be counted as a full-refresh fallback. Untagged callers remain unspecified.
Opt-in timing separates validation/write/execute/settlement policy spans from
wire time, read admission, execute admission and idempotent-read retry backoff.
Nested spans overlap and must not be summed. Diagnostics do not remove authority
fences, change retry policy, expose identifiers or add normal-operation logs.

Native HA Saved/Deleted board Ctrl+A collects a bounded category metadata snapshot,
not board messages, under initial/closing collection, policy and generation proofs.
The opt-in strict `include_permissions` projection supplies action-specific Delete,
Restore and Purge decisions inside the same authorized transaction. Preview remains
available separately. The UI read budget is 5,000 records, 16 MiB and 30 seconds;
it is not a Library capacity or transaction limit.

A reviewed large selection executes sequential transactions of at most 64 targets.
Each batch revalidates the remaining metadata and permissions, pins the original
collection/policy, prepares against the last verified generation and verifies its
own receipt. Verified deltas retain rows/category/scroll; a missing or unsafe delta
uses the existing verified refresh. Failed settlement also stops continuation.
For ordinary boards, current admitted rows with explicit permission flags can
supply unchanged metadata under a fresh matching collection/policy/generation
proof. Only verified target-only deltas advance this projection. Replacement of the projection during the proof cancels the work.
Large rotation selections likewise reuse only the current admitted catalog under
a fresh matching collection/policy/global-generation proof. Every remaining target
keeps its captured revision/category and action permission check. Verified target-only
deltas advance this catalog; missing rows/permissions or scope mismatch use full
rotation metadata reads with their closing proof. Catalog replacement during the
fresh proof cancels work. Each batch still prepares, executes and verifies its own
original receipt; unknown outcomes stop continuation and retain recovery.
After a verified rotation-only delta, matching retained board metadata may advance
to the same generation without rereading unchanged rows. Its collection/policy,
category counts, original overlay snapshot and every retained keyset cursor must
match the delta base. Unknown proof keeps the observation refresh fallback. A
successful advance rebinds observation so an old deferred context cannot refresh
the already verified projection after the batch queue settles.
While the exact retained bulk original is unresolved, content observation uses
its existing deferred visibility checks rather than racing a full refresh against
Check original. Authority polling and revocation remain active. Original recovery
still owns its normal verified refresh; an unrelated pending original does not
borrow this hold.
Only the matching reviewed subset can reuse destructive confirmation. An unreviewed
Restore cannot implicitly approve a newly required overwrite warning. Failure,
retirement or an uncertain original stops remaining batches. Partial-outcome copy
reports verified counts; no routine success message is added. Reconciliation settles
only the uncertain batch, never resumes the plan. Reload retains the writer's
actor-scoped receipt token, never selection intent or new credentials.

Native rotation point/batch reads opt into `presentation: true`. Their ordered
occurrence supplement uses the same authorized SQLite snapshot, a per-batch
source cache and batched saver lookup. Only currently viewable, matching board
content supplies private/saver metadata. Missing, changed or inaccessible sources
remain unknown. Portable responses remain unchanged. Display profiles resolve
through the existing decorator and closing authority fence. An oversized native
supplement becomes explicit null without dropping captured rotation content.
Browse, Saved, Deleted, draft editing and History use one occurrence renderer.
Presentation metadata never enters the durable definition or its dirty signature.

Saved/Deleted board selection is read-only intent outside the foreground work
owner. Keyboard ranges paint immediately and change only their highlight
difference. Reads coalesce to the latest request; ranges need no point payloads.
A single preview requires an exact identity/revision/lifecycle and a closing
collection/policy/generation proof. Foreground work retires this reader without
waiting; late completions cannot replace selection, focus or preview. Generation
and revision drift retain the verified refresh fallback. Mutations keep their
separate authorization, preparation, receipt verification and recovery owners.
Busy background transport does not reject read-only row selection intent. The
existing guarded client read queue serializes its detail/proof requests, while
highlights update immediately. A row must still belong to the admitted page;
navigation, foreground work and unresolved originals retain their existing fences.

Shared Quiet Hours uses one Save action, capturing the changed weekly policy
before admission. The client still checks current context, authority/revision,
receipt and uncertain-original recovery. No intermediate review dialog is
created; per-publication/schedule Quiet Hours override review is unchanged.

Owned board overwrite uses the writer's existing single confirmation with
captured name/category/privacy and labeled current/incoming previews. This is
presentation only: prepared tokens, revision correlation, current authority,
receipt proof and no-replay recovery remain in OwnedLibraryWriter. Assistant
does not create computer-private boards or impersonate a paired owner.

Presentation item pages can include a bounded category/count page via the
strict `include_categories` flag. The repository resolves both inside the same
authorized SQLite snapshot and rechecks live authority before delivery. The
supplement holds at most 64 categories with the identical user-only visibility
scope; cursor continuation and an explicit null carrier-budget fallback retain
the existing category reader. The browser requests it only when its category
generation/scope needs refreshing, preserves the selected category, and keeps
the closing policy/generation proof and verified refresh fallback. See the
[v2 protocol](../../Vestaboard/spec/connected-library-v2.md).

Peer catch-up retains ordinary non-linked board renames, Saved edits and tag changes through
the existing receipt-backed 32-generation ledger. Projection still verifies
current collection, policy, generation, revisions and visibility; unsupported
or untracked changes require the verified full refresh. Fixed Debug decline
reasons contain no record identity or payload. They do not change the wire shape.
Such edits retain the full-read fallback
so a single-board delta cannot omit those additional projection changes.

Rotation draft publication shares the main composer's inline schedule calendar,
recurrence selector, quiet-hours review and receipt-owning schedule writer. Now
fills the date/recurrence action area without changing footer height. Browse-row
Schedule still opens the captured record editor. Draft, timing, target, connection
and generation must remain current through admission; uncertain originals cannot
be resent.

Saved and Deleted share LibraryRecordRotations, its UI-independent record
rotation reader, and recordRow/board-list row builders. Lifecycle, permissions
and recovery remain owned by the existing Library operation owner. Privacy is
an accessible shield before the category, without a visible Private label.
Public and private categories reserve the same 24-pixel icon slot. Saved and
Deleted share recordIdentity, metadata padding, category widths and action-slot
geometry; lifecycle semantics and date wording remain separate. The preferred
desktop Library width is 1175 CSS pixels with the existing viewport clamp.
Saved, Deleted (boards and rotations) and History use appendRecordListFrame and
recordListStyles for their identity/metadata/action structure. The hidden action
track stays reserved; inline editors retain their full width. History supplies a
publication-target cue, not a fabricated Library category. Lifecycle-specific
selection, authorization, verification and recovery stay in their existing owners.
Schedule and History each use one list without Board or Rotation section headers.
Schedule shows intended local times earliest first. History shows publication
instants newest first. Both panels use the same ordered page for display,
keyboard navigation, selection and preview recovery. The combined virtual Note
Schedule keeps each row's reviewed scope for actions and original lookup.
History retains at most its admitted 30 metadata rows, keyed by identity and an
immutable metadata signature. A retained row receives the new verified scope and
keyboard index; no read authorization, payload or deletion receipt is cached.
Connection/client/dialog/store/policy/display/day changes invalidate presentation
reuse. Hover paint retires before rebinding, and stale detached handlers cannot
read, transfer, focus or request deletion. Selected preview retention compares the
captured signature rather than a mutable entry reference. Reconciliation preserves
both scroll axes and native focus without selecting a different row. Failure,
refresh and close release retained row/connection references.
Tab transitions conceal obsolete rows until the new view is admitted; quiet
refreshes continue retaining the verified frame. Initial board selection can
reuse thumbnails admitted for the exact same page scope, never across scopes.

Saved/Deleted Boards do not prepare the collapsed rotation catalog. Their page
still closes with its original policy/generation proof; the collapsed owner
retains no catalog or payload authority. Expanding Rotations obtains fresh
policy, metadata and preview evidence and a closing proof before displaying it.
Its collection/policy must match the current board-page authority. A generation
change falls back to the current page; revoked or retired authority never reveals
staged rows. Remembered category intent survives only if fresh metadata admits it.
The same recovery and lifecycle owners remain responsible for all writes.

The bounded detail read scope also reuses each immutable validated category
tuple once per category identity. Scalar reads and later transactions still
reread it; category validation errors are never memoized. CatalogRecords.guard
continues to read the collection generation and enforce the active transaction
on every call. Collection guards are not cached or coalesced.

For get_boards, all members pass View admission before any attribution read.
Saver evidence is read once for the authorized saved IDs; deleter evidence is
read once only for their Deleted subset, with one presence check per needed
table. Results are keyed by identity and formatted in original request order.
The shared scalar/batch formatter preserves alias-resolved owner, author,
saver/deleter and missing-evidence semantics. These maps never survive the read
transaction. No authorization decision, write or receipt handling is batched.

Board detail reads memoize validated immutable item and raw ownership values
only inside their one bounded SQLite read transaction. Each member still passes
ConnectedCommands View admission and the existing principal/policy boundaries;
the already resolved resource supplies its catalog link without rereading it.
The scope drops every memoized value on both success and failure. No decisions
or records are cached across requests, generations, writes or authority changes.
The byte-budget encoder retains the exact selected encoded response instead of
serializing it a second time; Debug encoding timing covers prefix selection too.

Matched HA/WPF get_boards reads accept up to 64 identities at one captured
generation. All requested identities authorize in the existing transaction
before presentation decoration or byte-bounded prefix selection. The response
contains entries and the exact remaining_ids suffix; normal rows fit one reply,
while worst-case Unicode/profile/message rows continue at the same generation.
The existing 256-KiB envelope budget is unchanged. No partial result is returned
when any requested identity is denied, and no legacy-server retry is introduced.

Library thumbnail wrappers size to the board itself and center within the card.

Policy-only wire reads capture current role authority immediately before their
read-only SQL transaction, then reverify authority before delivery. Like Prepare,
this path does not reread an immediately preceding fresh capture before opening
SQL. Retained AccessContext callers still recheck before transaction entry.
No access decision or role file is cached across calls, and write precommit,
postcommit, receipt and original-recovery checks are unchanged. FIFO scheduling
and writer fences remain; reducing policy work also reduces time an admitted
reader can hold a waiting writer.

The Library owns its scheduler task and executor-future lifetime through its
retained stop task. HA's background-task helper cancels tasks before the STOP
event; its executor helper puts untracked callers' futures in that same bucket.
Neither cancellation proves an executor callable stopped. Library setup uses
the loop's existing default executor directly, without that cancellation bucket,
and starts the scheduler under the Library owner. STOP still fences admission,
retires commit permits, drains exact admitted tasks/final receipts and waits for
real worker completion within the unchanged deadline. Unknown or failed drainage
still retains ownership and reports failure; cancellation is not relabeled as
successful cleanup.

Reference: [HA Core task and stop implementation](https://github.com/home-assistant/core/blob/dev/homeassistant/core.py)
(reviewed 2026-11-17). Synthetic tests use an owned thread pool and socket-free
polling, never HA or application data.

Carousel edge admission prefers measured first/last card rectangles relative
to the visible frame. Rounded scrollWidth/clientWidth can disagree with actual
scrollLeft clamping at fractional zoom; empty trailing padding does not require
another arrow click. Metric-only fallback remains for unrendered geometry.
If those rectangles still overhang but assigning the next card position cannot
move scrollLeft, navigation advances through the same admitted bounded-window
path instead of repeatedly assigning the browser's clamp. This changes no page
authorization, generation check, selection ownership or receipt recovery.
One ephemeral WeakMap remembers a physically measured scroll clamp only while
scroll position, extent, viewport width and boundary row nodes still match.
Replacement rows or changed geometry invalidate it. Boundary-key focus settles
the native scroll limit before updating arrow availability. This is a DOM
geometry fact, never a cached authority or permission decision.

Native board picker refresh compares its actual rendered identity projection,
selected entry, administrator flag and connection identity. Equivalent registry
snapshots retain the open popup and option nodes. Display, selection, connection
or administrator changes rebuild the picker through the existing path; transport
authorization and native actions remain current at the backend.

Explicit frontend timing additionally separates policy/delete wire wait, response
validation and next-event-loop-turn delay. Backend delete timing separates worker
completion from return-to-loop delay. All labels are fixed and values-free;
ordinary operation does not schedule these diagnostic callbacks.

Library records retain at most eight immutable decoded logical payloads within
one owned SQL transaction, keyed by the exact stored payload. Each item access
still rereads and validates SQL metadata, category and tags; a changed or corrupt
payload is parsed again. No record, authority, policy or cross-transaction cache
is introduced.

After consecutive verified ordinary board deletes, the HA carousel may retain
its shorter first metadata page while that page still fills the visible frame
and its untouched last-row continuation matches collection, prior generation,
category and order scope. Only that cursor's generation advances. Missing visible
thumbnails are still read through the authorized batch reader and a fresh closing
policy/generation proof remains mandatory. Deleted boundaries, later/reverse
pages, short frames or uncertain scopes retain affected-page reload and full
refresh fallback. Restores keep their existing settlement path.

On Windows, a denied atomic computer-policy replacement may retry only the
same prepared file, after the existing one-use commit claim. Five bounded
backoffs total at most 300 ms. Every retry rereads and compares the original
policy and rechecks the prepared file; a changed policy, readonly destination,
unavailable attributes or another error fails closed. Mutation, authorization
claim and post-commit notification are never replayed. POSIX replacement keeps
its existing behavior. Final failures retain numeric-only diagnostics.

Delete profiling is opt-in: the backend DEBUG logger measures reservation,
commit/delta, scheduling and encoding. The frontend requires the page-local
`vestahome_timing=1` query parameter and emits only fixed stage names and elapsed
milliseconds at console DEBUG level. It measures preparation, Execute/receipt,
projection, DOM rendering, next-paint readiness and total queue drainage without
changing authorization, receipt ownership, recovery or refresh fallback.

Each role-store read still checks the policy file, registration marker and all
ancestor directories, then rereads and validates current content. The parent
chain is enumerated once with explicit file/directory flags instead of repeatedly
rebuilding and searching it for every path. This changes traversal cost only;
no filesystem, parsed-policy or authorization-decision cache is introduced.

Queued HA board deletes retain a fresh policy read before Prepare and a fresh
policy proof before applying each committed delta. Only no-dialog ordinary
board deletes with exact expected collection, generation and policy revision
omit the additional client policy round trip between Prepare and Execute.
Execute still transactionally verifies the reservation's actor, policy revision,
generation and current item permission. Any dialog, incomplete fence or other
command retains the extra client check. Unknown Execute outcomes retain their
original receipt without redispatch. Background Library observation drains after
the active carousel queue rather than competing between its foreground writes.

The HA board carousel resolves up to four visible stored thumbnails through
the existing `get_boards` reader at the captured page generation. The server
authorizes every identity in the same snapshot; the client validates ordered
cardinality, original/user kind, revision, lifecycle and category. The enclosing
view retains its closing live policy/generation proof. The synthetic Rotation
blank uses its dedicated read with the same generation check. Detached owners,
denied reads and mismatched replies expose no partial batch and retain the
existing refresh fallback. No mutation, receipt or recovery semantics change.

Guided pairing approvals have no age limit. Private enrollment storage retains
approval references and an issued-token identifier, never the bearer credential.
After restart, delivery and pairing still recheck the live approving principal,
policy revision, restore hold and exact token binding. Each claim call retains
its bounded wait and can return a correlated pending response. A retry uses
the original operation and delivery keys to recover the existing encrypted
receipt. An approved unfinished request remains visible for confirmed
cancellation, which revokes an issued credential. A completed pairing retires
its attempt and frees queue capacity after the existing replay-retention window.
Unproved requests retain the five-minute admission limit.

The administrator Computers page can forget a revoked enrollment after a
destructive confirmation. The existing reviewed computer operation captures
the policy revision, exact enrollment and actor-bound receipt. Commit rechecks
revocation and current policy. A durable forgotten marker removes that
enrollment from administrator status and prevents reapproval or reuse of that
enrollment. Fresh enrollment uses a new identity and ownership group.
Historical computer, group, profile, content and operation records remain for
attribution, ownership and receipt recovery. Forgetting one linked member
preserves the other members and their profile. Forgotten-only groups are
omitted from the administrator list, while their historical author profiles
remain available for authorized content reads.

Guided pairing publishes a values-free Computers invalidation after the
reviewable enrollment list changes. An open administrator Computers page
reloads that list through the existing scoped observation channel. When the
client later completes its pairing, the durable computer policy change
refreshes the approved computer list on that same channel. The Home Assistant
notification links directly to the VestaHome settings page. Following the link
only navigates and never approves a request.

Connected Library read timing uses the existing scheduler and authorized query
path. Enable DEBUG for `custom_components.vestahome.library_read_timing` to measure
queue wait, total worker execution, authorized query and response encoding in
milliseconds. Query and encoding are components of worker time, not additional
latency. Only fixed operation labels and durations are logged; request/response
content, identifiers, names, principals and exception text are excluded. Timing
does not add requests, polling, queues or retries, and the disabled path avoids
clock reads. Metadata continuation queries use the scheduler's existing read
admission, while mutations retain their original write admission.

Enable DEBUG for `custom_components.vestahome.connected_library_delta` to
diagnose omitted Saved board batch-delete deltas. The log records one fixed
reason for a committed write that requires the verified full-read fallback.
Successful deltas are quiet. IDs, names, credentials and
payloads are excluded.

Saved board batch deletes capture the expected revisions of up to 32 affected
rotations in one query and verify their final summaries in the write transaction.
Repeated occurrences advance a rotation once per distinct deleted source.

Browse, Saved and Deleted use one ordered, byte-bounded reader for rotation
definitions. A request covers up to 20 identities. The browser verifies each
returned revision against its captured catalog and obtains a fresh policy proof
after the last batch before committing the page. Saved and Deleted use the
Library refresh's closing policy proof for rotation catalogs staged during
that refresh. A standalone category or preview-window read has its own proof.

Deleted restores up to 64 rotations through one receipt and applies the
verified result to the existing list. Restore and permanent delete filter
their selections separately. Scheduled cancellation uses one immediate action
for one job or an explicitly reviewed batch for multiple jobs. Each selected
job must have current cancel permission and the captured revision, and an
uncertain batch retains its original operation for lookup.

Saved board deletion with a verified delta updates category counts and rereads
only the affected page when a later page or continuation is selected. The
browser checks the retained boundary, current policy and page membership before
using the refreshed rows. An unprovable page uses the standard refresh.

Boards and Rotations carousel gestures queue independently by record type
and action, with five waiting moves and five waiting deletes per type. The
browser marks only the active and waiting records pending. It admits one
dispatch at a time through the existing writer, rechecks the captured
collection, policy, revision and destination, and discards waiting gestures
on a stale capture or unresolved original. Queued ordinary board moves and
deletes use metadata from the verified active page when it identifies the
board, category and revision. The writer still checks live policy and
generation. Consecutive queued ordinary board deletes remove each card and update its
counts after verifying that delete’s receipt and policy. The carousel refills
the affected page and hydrates missing visible thumbnails at the end of the
burst. An unresolved original stops the queue and leaves recovery in charge
of the next refresh. A page that cannot be verified uses the standard refresh.
Verified rotation-only deltas
advance the board scope and reuse unchanged previews. Board delete and
restore can update the current page and counts from verified deltas.

The Assistant browser consumes verified Boards category rename and reorder
and Rotations category edit and removal receipts. Category-only changes
advance unchanged board page boundaries under the closing policy proof.
The category removal review covers direct subcategories and all direct
Rotations across Note and Flagship, including Deleted. The rail retains its
product and lifecycle filters. Review refuses inaccessible members before
returning counts. Prepare and commit recheck authority and the reviewed
Library generation. A changed parent, category or membership requires a
fresh review. Removing an empty category alone bypasses confirmation.
A removed rotation category is projected only when every affected folder
and rotation is accounted for by the receipt and the captured catalog.
Missing or mismatched evidence uses the verified refresh. Scheduled
Shift ranges and Select All include only cancellable items. Explicit
confirmation still applies where required, and routine success and recovery
progress text is omitted.

Reordering the selected Rotation category keeps the verified Browse rows and
scroll position. Changing to a different category reads its Browse page.
Rotation editor and Browse share one Library notice overlay for errors and
publication recovery. The Browse footer keeps its publication controls.

Moving a rotation sends only its identity, revision and destination through
the normal owned Library writer. The transaction checks overwrite access and
each distinct source, updates the category and revision of the saved record,
and leaves the definition and derived indexes intact. The resulting receipt
can rebind the verified preview. Failed delta verification still refreshes
the Library, and lost responses use original lookup.

The native Rotation Save category picker validates the committed folder receipt
and checks the category delta against the captured collection, policy revision,
generation, and requested folder. A matching live policy advances the picker
categories to the committed generation. A missing or unverifiable delta
requires a fresh category read. An uncertain execute still requires an
original receipt lookup.

Board Library refreshes defer Rotation category and item listings until the
Rotation tab opens. Retained draft sources and saved-record ownership still
receive their existing checks during a Board Library refresh.

A board drag between existing categories can update a complete gallery from
the committed move delta. The browser checks the original and destination,
receipt revisions, generation and live policy before updating category counts.
The All gallery also checks the server's new position for the moved board.
Paginated galleries reread the current page using its original boundary and
direction. They reject mismatched category membership, repeated rows, foreign
cursor collections and a page that changes while verification runs.
An unverifiable move or page uses the full refresh. Deleted board purge deltas
also verify that the captured Deleted projection still owns the view.

Opening the Rotation Save form can reuse navigation's categories after a live
policy check matches the collection, policy revision and generation. A newer
generation requires fresh category pages. Rotation Save uses a matching receipt
and retained navigation metadata to advance a verified Library view to the
committed generation. A rotation-only commit
preserves Boards page boundaries, so cursors for the same collection, filter
and base generation advance with the view. The projection requires the same
retained page, cursor and navigation state after its live policy read. An
overwrite archive row must match the distinct archive receipt reference.
The editor updates immediately and
a hidden Browse panel loads definitions when opened. An absent or unverifiable
projection or cursor uses the existing full refresh.
The browser checks that the receipt identifies the submitted rotation before
clearing the pending original. After it confirms the receipt, a projection or
refresh failure can report stale Library content while preserving save success.
Board and Rotation confirmations share the Library client's authority check.
Before dispatch the client checks the captured connection, actor and administrator
status even if the host updated the same object in place. Only the preparation
that owns the pending review can proceed. A submitted original stays bound to
its actor for recovery. The server checks permission again at the write.
A Library change notification still queues a policy check. A submitted rotation
save stays open until its writer has settled and applied or declined the delta.
Browse reads a page of definitions through the bounded, generation-bound batch
operation. If the byte budget limits the result to a prefix, only the remaining
definitions use individual reads. Each result must match the captured row,
active or Deleted view, and live policy. A retained row cannot start a drag
while that view refreshes. A stale generation uses the authorized Library refresh. A Browse
failure reports read feedback independently of any preceding save.

The browser stores an in-flight Library receipt token in tab session storage,
scoped to the signed-in user and verified collection. Reload restores an
unknown operation for lookup or review. The server authorizes the lookup
against the original actor. The browser retains no mutation command or
payload in storage and clears the token after a confirmed outcome or reviewed
acknowledgment. Lookup, review and acknowledgment each recheck that their
captured original and phase still own recovery after their awaited reads.

The same logger measures successful connected Add Category preparation.
Queue time runs to worker start. Worker time includes request validation,
authority capture, the original reservation, and response encoding. The
reservation marker measures the repository call within worker time, including
the fresh policy capture, SQLite write and authorization fences. Preparation
uses that capture as the entry authorization check and reads policy again
before commit and before delivery. Compare queue plus worker
with the desktop exchange duration. The difference also includes carrier
processing outside the Library scheduler. The wire reply carries no timing data.

A new connected category commit captures its optional delta inside the same
transaction as the write and durable receipt. The dispatcher returns the delta
after the commit and authority checks succeed. Replays retain the exact-generation
read for an optional delta, and receipt lookup remains independent of projection.
With the same logger at DEBUG, a category commit failure in the repository logs
an allowlisted reason such as `duplicate_category` or `stale_generation`.
Other errors use fixed fallback codes. The exception continues through the
existing gateway response and recovery path.

The `library-rejections-v1` capability lets a client request a structured
duplicate-name or duplicate-category result from connected prepare or execute.
The repository rechecks authority after rollback. The execute rejection
identifies the original token so a client can settle its matching journal entry.
The `library-rejections-v2` capability extends the verified response to stale
generation and revision conflicts. Clients can refresh the Library and offer a
new submission while preserving original-outcome recovery for ambiguous failures.

Automatic merge can check up to eight catalog origins in one read transaction.
The transaction verifies live access and the collection and source binding for
the entire batch. Results echo each requested coordinate in order. History,
schedules and retained originals continue through their separate read paths.
The owned-merge DEBUG logger records batch size and elapsed worker time including
its wait, without identifiers or content.

The connection descriptor advertises the optional Library write delta.
Category creation can return the active category and its position from the
verified commit generation. The ordinary receipt still carries its reference.
Supported execute requests can receive a transaction-local View projection at
the committed generation. It is built after the write commits on the same
worker and does not alter the retained receipt or reconciliation shape. An
unavailable projection leaves the committed receipt intact.
Peer catch-up keeps a bounded in-memory history of supported generations and
checks each retained token against its durable receipt before projecting rows.
The read uses the requesting actor's current View permissions. An unsupported
generation, a changed policy or lost history selects a full read.

Refresh observation marks its stream inactive synchronously on socket teardown.
Principal cleanup runs after HA's subscription traversal, which retires the
principal's authority in that same traversal. Explicit terminal and failed
subscription setup paths release immediately. Setup diagnostics distinguish
Playground and physical first reads and classify known wrapped failure causes.
Schedule tick diagnostics report allowlisted Library failure codes and record
recovery after a subsequent complete tick without exposing row or target data.

Rotation's `blank` source has the dedicated immutable identity
`0fd4e1d3-afa4-5788-9408-0e1ca5c24eb2` and exactly 132 logical Blank cells.
The existing version-one occurrence shape is unchanged. Captures claiming this
identity with any other pixels are rejected. It is public/read-only under the
normal current Library authority, not a catalog asset, SQL item or HA target.
Ordinary Boards reads/mutations never resolve it. Rotation source retirement,
saver attribution and merge association owners handle it explicitly, without
changing private-source admission for any other identity. An ordinary source
cannot be canonically remapped to blank. Repeats count independently toward the
existing two-occurrence minimum; retained originals never publish again.

The closed `rotation_blank_source` read accepts version two and the current
collection only. Its exact response contains id, name, message, immutable,
generation and excluded_source. The last field is null or active Color Field's
id/category_id, projected from metadata without loading that source's content.
The generation binds this count adjustment to ordinary source/category pages.
Frontend projection adds blank only to Rotation All; no persistent row, hidden
ordinary source or schema migration is created. Color Field remains an ordinary
Boards source with its existing protection and remains ineligible for Rotation.

Library saved-board writes use separate reserved-name/identity admission. Frozen
outer-whitespace trimming and ordinal-ignore-case comparison reserve blank;
normal name parsers and retained-record validators stay unchanged. New create,
rename, overwrite, restore and import/adoption writes cannot claim that name or
the synthetic identity, including automatic name suffix allocation. Existing
conflicting rows are never silently deleted or renamed, remain readable and may
be explicitly renamed away. This reservation does not apply to category,
rotation or physical-device names. Invalid writes report protected_name through
the existing rollback-safe wire vocabulary.

The pinned LAN gateway relays scoped observation on the existing authenticated
inner HA socket after compatibility and client-command admission. Its allowlist
adds only the four dedicated-client observation scopes and their exact ACKs;
native Resume/content-grant checks remain authoritative. Browser/controller and
HA administrator admission are unchanged. No generic HA proxy, second token
connection or mutation replay is introduced.

Profile commits invalidate Computers, Library, Schedules and History. Boards
does not consume profile display metadata. Receipt-only retirement emits no
view invalidation. Role and access writes still invalidate all five scopes.

One retained reader per direction routes one pending command result and one
unacknowledged ordinary invalidation; a terminal authority event bypasses ACK.
Ordinary client reads remain admitted while an invalidation awaits ACK. Slow
output bounds further command admission rather than building an output queue.
Authentication/compatibility and command replies retain a 15-second deadline;
legitimately silent observation does not use that deadline. The outer carrier's
900-second idle bound remains in force. Both relay tasks cancel and actually
drain before the TLS owner closes.

TLS/BIO operations and ordered output flushes are serialized. Waiting for input
releases that ownership so an idle client reader cannot block server push. One
retained receive/feed task owns raw input; cancellation and close drain actual
input/output work, including a transport that ignores cancellation. Complete
inner WebSocket frames, including close echoes, share one writer gate. Foundation
fake-peer/SSL/BIO tests verify these ownership rules, not a real TLS handshake or
installed HA acceptance. The parent refresh-observation and client-transport
specifications own the cross-platform contract.

Native edit review accepts the read-only `room: "current"` prefill intent only
with an unchanged fresh portable profile. The server resolves the actual native
device Area ID, returning the usual canonical room/catalog proof independently
of room display names, duplicate names or entity overrides. A native label above
the portable profile's 100 UTF-16-unit bound remains readable without truncation;
prefill keeps the existing bounded profile and cannot be committed until a valid
room or explicit No room is reviewed. Commit rejects the `current` sentinel and
retains existing Admin authority, registry/currentness and native journal fences.

NativeBoards owns HA device name and Area writes. Board entities link through
the same device identifiers. HA supplies the inherited room and calendar name
and keeps any explicit entity-level overrides. Name and room edits preserve
credentials and the identities of the device, calendar and publication target.
Fresh native reads observe edits made through HA itself, and existing CAS/native
fences prevent stale VestaHome drafts from restoring an unrelated old assignment.
Device/entity/area/floor registry events now signal one retained, coalesced
observer. It recaptures trusted registry state before advancing the existing
Library generation, including bounded HA device display-name overrides,
room/floor names, icons and floor mapping. Native Save binds each effective
name to the reviewed registry device. A paired rename uses the Settings journal
and an actor-scoped original without changing a portable connection profile.
Completed baselines can retire after a verified external name or room edit.
Incomplete saves retain their recovery hold. Startup
captures a baseline without a write. Shutdown and backup pause/drain this owner.
Only a completed native Save receipt proved healthy in this process may be
retired after a same-identity external name or room edit; unfinished or startup
recovery evidence remains intact. Entity overrides are observed, never copied.

Connected target discovery keeps its legacy format-one response for unchanged
requests. An explicit format:2 request returns trusted physical/playground kind
and native device room display name alongside the existing portable identity,
name and special bit. A valid HA device alias takes precedence in that format
for either product and for physical or virtual targets. The native presentation callback is captured/rechecked
before delivery; absent participants, changed room assignments or kind mismatches
fail closed. This read initializes nothing and neither assigns rooms nor imports
physical hardware/credentials. The parent spec/assistant-playground.md owns the
negotiation, exact fields, 256-target and format-two 256-KiB limits.

Approved Admin/ManageDevices clients can read board_settings_rooms through the
existing version-two carrier. The complete bounded floor/room/icon projection
comes from HA's live registries, with a collection-bound revision hash and fresh
authority/context/registry checks before delivery. Reading does not initialize
shared settings/provisioning, register hardware or alter native room assignments.
Opaque registry IDs remain local metadata, independent of portable board profiles.
The owning schema and verified HA 2026.11.0 registry sources are in the parent's
spec/shared-board-profiles.md. Standalone suggestions are not a fallback for a
failed connected room read.

An interrupted client merge retains its exact operation receipt and canonical
origin in the same SQLite transaction as the imported content. Losing delivery
after commit cannot erase that proof. On a fresh admitted session, original lookup
is read-only and actor-bound; a precommit disconnect instead retires the fence and
rolls back. Absence of a receipt is not permission to replay an uncertain write.
The isolated host restart regressions cover both sides of the actual commit,
retained worker drainage, fresh host/policy reconstruction and no duplicate row.

Gateway provisioning reads the Library collection identity through the admitted
storage family's read-only transaction. Existing user-only stores do not expose
catalog admission fields and must not be dispatched through a catalog-only base
method. The metadata read preserves the original store/schema and does not grant
content access, migrate storage or initialize replacement data.
Managed gateway adoption still requires a catalog participant. Existing user-only
Libraries remain readable when managed adoption is unavailable; reject that
feature before worker dispatch or partial gateway-file creation.

History first-use setup belongs to explicit publication capture on the exclusive
Library writer, after native system admission. When neither History file exists,
the capture owner exclusively creates its database and registration marker before
the atomic virtual Current/History transaction. Reads and startup remain read-only.
Partial, corrupt or replaced storage is refused; an already admitted owner never
recreates its missing files. A failed capture retains the original failure and
does not retry publication. VH-HISTORY-FAILED records only closed stage/reason
codes and safe error families, with at most 32 keys and one warning/key/minute;
cancellation is quiet and logging failure cannot change publication outcomes.

HA always presents its virtual target as Playground Assistant, including before
computer approval. This display name grants no authority and changes neither
native entry identity nor connected target admission. Windows' local Playground
is independent.

A completed combined-settings receipt retains recovery protection for changed
values on surviving entries, including lost debounced HA writes. Later native
config-entry additions/removals do not by themselves mean an interrupted Save.
The next settings save still binds its fresh review token and exact current
before-image. Incomplete receipts always require recovery. Confirmed HA deletion
retains profile/default references and Saved/History content while its existing
removal owner removes entry schedules; frontend refresh never repeats DELETE.

Native integration/entry setup records VH-SETUP-FAILED with closed phase/stage,
reason, built-in error family and a local reference. A process-local 32-key cache
deduplicates/rate-limits identical warnings while retaining occurrence counts.
No entry ID, user label, address, credential, exception representation or traceback
is added to these VestaHome-authored logs. Task-local stage context cannot bleed
between concurrent entries; cancellation is quiet and logging failure cannot
replace the original failure. Degraded policy/shared-settings participants stay
unavailable and report their stage without installing permissive defaults.
Native attribution's local pre-dispatch library_busy becomes ConfigEntryNotReady:
HA owns setup backoff/retry. Other stages/storage failures retain their existing
outcome; no dispatched command, publication or script is retried by this boundary.

LibraryService owns one bounded FIFO reader/writer scheduler for native HA,
dedicated clients and internal participants. Up to four explicitly audited reads
run concurrently on separate read-only SQLite connections; one writer excludes
all reads and other writers. A queued writer fences later reads against starvation.
There are at most 32 ordinary accepted jobs, including active work, plus one reserved
backup-marker writer slot. A queued job expires after 30 seconds without dispatch.
Unknown/dynamic operations default to the writer
lane. Connected role/content reads retain independent actor/permission checks and
fresh SQL snapshots; nothing caches authority or shares private results across clients.

Queued cancellation removes only that job. Once executor work is admitted, caller
cancellation cannot cancel it or imply rollback. The service retains an aggregate
drain covering every active/queued job; backup/shutdown close admission, retire
commit fences, reject queued work and drain all admitted connections. Failed or
closed storage never becomes empty data. The former connected-only gate and startup
busy-wait loop are replaced by this owner, rather than layered over it. No write
is automatically replayed, and rollback journaling/durability settings are unchanged.

Native HA sockets retain up to four independent Library request leases. One
background request cannot block unrelated tab reads at a redundant socket busy
gate. Disconnect retires every lease; no result is delivered after retirement.
The global scheduler still bounds work across sockets and dedicated clients.

Backup preparation reserves a writer turn rather than waiting for an idle queue.
The pre-hook retains its actual preparation through caller cancellation. Failure
drains that preparation and invokes live-only post-hook cleanup; a second backup
cannot consume the first backup's holds. A failed cleanup stays unconfirmed and
never clears an existing restored-copy hold or invents approval. Native hook tests
cover saturated admission, partial failure, cancellation and restored-copy safety.

The native capabilities response exposes only aggregate setup_status. One loaded
board keeps the workspace ready even when another entry fails. With no loaded
boards, setup failure/retry/unconfigured guidance is shown in the product's modal
workspace error surface. It retains the Playground draft and uses the existing
read-only load owner for Check again; it creates no publication or polling path.

The workspace board picker lists the authorized Note alongside Flagship
targets. Its selected editor identity is independent of the retained Flagship
connection target. Product switches preserve drafts and Flagship scheduling
controls. A pending Note read retires with its viewer. Publication holds the
selection while its original receipt is pending.

The Playground uses the same inline Schedule controls for Note and Flagship,
with independent drafts for the publish mode, date, and recurrence. An inline
Note submission enters the existing product-aware Schedule writer. The write
binds the captured frame and visible Note target to the current revision and
retains its operation before sending. Manage opens Schedule for a pending Note
original and checks the receipt without resubmitting the draft.

The paired Windows live Edit action uses the workspace link to open the
existing Note card in Boards Settings. The browser admits the link for an
administrator and selects the card after its connection-bound read. The link
carries no credentials and grants no preference permissions.

The same dashboard card and editor admit a verified, visible Playground
Assistant Note. The card reads Current under browser administrator authority,
uses the existing Note renderer, and opens the same product in the workspace.
Current frame, visibility and profile commits signal the dedicated values-free
Note Current scope. Open views can re-read the exact target without refreshing
the Library or reviewing an original publication. A retired read cannot
repaint the card or workspace.
The workspace reuses the Playground transition controls and simulation for the
virtual Note. Connected virtual Note and Flagship use the same one-use
publication admission and retain an admitted writer through settlement.
Virtual Flagship additionally captures the coordinator Current revision when
preparing a single-board publish and rechecks it at the existing commit fence.
This retires a review superseded by another publication before dispatch.
The History-backed virtual Flagship writer advances its reserved original
together with Current and History in the rollback-journal transaction. A
lost reply after that commit can recover the published proof without a second
dispatch. The virtual Note writer keeps its actor-bound proof in the same
transaction as its typed Current and History.
Connected virtual Note schedules capture the last saver of an unchanged
saved Board through the same authorized Library read as Publish Now. The
schedule keeps that evidence through edits and restart and applies it to
History alongside the independently captured schedule creator. Note Rotation
follow-up actions use the shared Rotation run, member, and slot identities.

Publish Now captures the transition as part of the reviewed request and
animates after a receipt matches the confirmed Current revision and frame.
A watched Note Current read uses the publisher's captured Publish Now or
Rotation slot transition when present. Other visible, newer frames can use the
viewer's selection. The Note owner exposes the hint only on a verified Current read
for the exact committed revision. The hint stays in memory and is separate from
History, schedule persistence, and original-outcome recovery.
The workspace and cards can join one in-flight Current read for the same
browser authority. This read has separate admission from publication and
original lookup.

Connected Note schedules use the shared collection, store, generation, and
entry fields. Point replies include the exact reviewed metadata and the typed
Note frame. The original outcome carries the committed generation so clients
can verify a lost reply after unrelated Schedule changes.

Both Schedule stores accept a confirmed `schedule_reauthorize` for one
occurrence at a reviewed generation. The virtual Note scope adds
`product: "Note"`. The authenticated linked computer or HA controller can
renew authority without reading the definition, transferring ownership or
resuming a paused entry. A peer administrator cannot substitute for the
creating group. Execution requires a currently authorized linked computer
or the explicit `controller_authorized` marker. A missing computer alone
grants no rights. Each store commits its scoped row and actor-bound receipt
together. Original lookup never retries the change.

Both ledgers use the same ownership review for creation, editing, retiming
and Resume. Only confirmed reauthorization can replace an existing execution
grant. Revoking, replacing or rebinding an approved computer records the
latest loss of its grant in the role transaction. Reapproval and restart
cannot erase that fence. Schedule review and dispatch turn affected active
occurrences into durable paused rows. Claims and original receipts survive.
Restoring approval, editing a date or blindly renewing the grant never
resumes delivery. An authorized editor must explicitly Resume against the
current grant and revision. An overdue one-off needs a future time and a
series resumes at its next future occurrence. Quiet Hours approval is checked
separately against the reviewed definition, including timing. Privacy-only
changes preserve it.

The Schedule client uses one admission rule for native Flagship and virtual
Note projections. A projection retains its browser authority, store identity,
and reviewed generation. A connect or policy change during a display check
retires the affected projection before it can authorize an action.

Board Settings reconciles both products in one keyed row list, retaining an
unchanged card and the active editor across refreshes. The live Favorite
button and Settings choose or clear one startup target through the reviewed
Board Settings operation. The browser reads the workspace without a frame
and submits one target edit with the reviewed baseline and revision. Note
also requires the exact revision of its bound target. Favorite changes do
not create History entries or change the Current frame.

Advanced source preview has no publication/storage owner. source_preview reuses
the existing pure Text/VBML/logical parsers, bounds input/output, rejects duplicate
members and repairs only comments/trailing commas. The native administrator
command accepts optional, strictly validated Text-only alignment/character options,
defaulting to Center/Center/AutoReplace. The browser captures them per session;
options never confer write authority or change explicit VBML/JSON placement. The
responder runs compilation on HA's executor and admits one worker per connection;
disconnect, principal replacement and demotion suppress late results.
The same command accepts an explicit Note product for Text, VBML and Logical JSON.
Note VBML requires a 3 × 15 root style. It uses the existing compiler, decodes
Heart under the Note frame contract, and offers the Note example in the existing
preset picker. Preview and apply use the same draft authority and undo handling.
The status describes the admitted product and its dimensions, including when
unsupported text was replaced. Invalid sources clear the current preview and
leave Apply unavailable.
Text composes at 3 × 15, and Logical JSON must pass the existing typed Note
parser. The existing workbench previews the typed frame using the shared board
geometry and applies it as one undoable draft edit after checking its scope.
Handler cancellation does not cancel the executor future or release its slot
early. A terminal observer retains admission until the worker actually drains,
observes late faults without logging their payload and removes only its own lease.
The cancelled handler sends no response. This uses cancellation-independent wait
rather than the pinned runtime's shield late-fault logger.
Private source and parser exceptions never enter logs or persistent data. The browser
uses a serialized latest-source session, discards it on tab exit and applies a
current valid preview through the existing Playground editor only. FRONTEND owns
the request shape and decoration bounds; parent spec/library.md owns behavior.

The parent DYNAMIC_WEATHER_SCENES_REVIEW maps future weather, reusable commands
and Shortcuts/HomeKit adapters to the current publisher/scheduler/
policy/authority owners. Its illustrative interfaces are not current persisted
models or approved endpoints. Reuse HA's existing HomeKit Bridge when activated;
do not add a bridge or HA dependency to standalone WPF. Native physical/Playground
device registration and physical latest-read connectivity already exist in
board_native.py, entity.py and binary_sensor.py. The Playground setup branch and
operational connectivity semantics need parity review before any new entity is
introduced. Repository Issues track BACK-138–143 decisions and delivery.
BACK-142's implemented outcome notifications are defined above.

Per-board post-publication assignments now discover and start scripts only.
The existing scalar native config-entry option, guarded selection/baseline and
detached post-ACK dispatcher remain the owners. `script.turn_on` starts the
registry-resolved current entity with identity variables; its sequence is owned
by HA and is never awaited by publication or the start dispatcher. Completed
means start accepted, not script finished. Quiet Hours, policy and failed sends
never reach the existing ACK/virtual-commit hook. No new publishing, event,
device-entity or external-command pipeline is introduced. The owner reports no
automation assignments; there is no migration/rewrite. Retained automation IDs
remain readable for explicit clearing but cannot be selected or executed.

Native Playground entries participate in the existing publish-action settings
owner. Their coordinator captures the action identity before publication and
admits the existing bounded dispatcher only after the virtual SQL update succeeds.
Action failure remains separate from publication; reads, restore and original
lookup never dispatch. The same registry/service resolver, causal-loop guard,
publisher and rotation metadata apply to physical and virtual targets. Shared
desktops reach this backend through normal target publishing, without a new
client-specific action API or physical provider fallback.

Guided enrollment may retain a strict optional display profile in its bounded
pending request. The existing reviewed approval commits its computer label and
initializes only the newly created User group's customization. Display names,
accents and computer labels grant no authority and never replace an existing
group profile. A bound client can subsequently report its own label through the
presentation-only version report, without changing roles or another computer.
Optional app_version intake metadata uses the same strict version syntax and is
retained in the guarded approval commit. It does not grant compatibility or any
authority and does not require Resume to complete before status can display it.

A repeat pair with a saved guided credential requires an administrator's
approval. The initial submission checks the same computer, user, token, and
historical unpair receipt used to restore a repeat-pair review. It can then
leave the request pending without using the original enrollment consent.

A signed first-time credential claim can wait up to five minutes for the
decision on that exact enrollment. The wait releases the credential delivery
lock and wakes on approval or denial. The claim still rechecks the current
request and administrator authority before issuing or recovering a credential.

On a fresh installation, guided enrollment creates a private SQLite schema 1
(optimized) store. Proved requests and their approval references use keyed rows.
Unproved intake stays in memory with its original expiry. A delivery reserves the
exact operation and signed claim before asking Home Assistant to mint a credential.
SQLite then commits the encrypted envelope and its HA token ID together. The token
ID is an identity reference. Bearer tokens and the installation signing key stay
with their existing owners. If minting is interrupted before settlement can be
verified, the durable reservation stays uncertain and cannot mint again. A lost
reply after settlement can retrieve the exact encrypted original once current
approval and token identity pass review. Restart uses the same database.

## Shared target activation and Current

The parent spec/assistant-playground.md owns the paired catalog, activation,
and Current contracts. [Board Settings](BOARD_SETTINGS.md#paired-virtual-boards)
describes shared metadata and visibility. Both products load their display frame
through a separate authorized read on the same paired connection.

On the native browser routes, `websocket._board_request` owns the connection
lease, user and computer grant for Current, original lookup and explicit send.
`native_publication.native_request` captures and rechecks the selected owner
for all three and for trusted script sends and original lookups. Scripts retain
their origin and physical-only restrictions. Virtual Note uses its revisioned
snapshot and original journal. Hidden snapshot responses retain the receipt
with a blank frame and no profile. Configured entries use their coordinator
and native journal. Original reads never enter publication dispatch.

For Flagship and physical Note, HA resolves the admitted target's coordinator.
Explicit `target_current` refreshes it. Passive `target_observed` returns its
retained successful display without a provider refresh. Display invalidation
wakes the subscribers to that scope. The target selects the exact 6 × 22
Flagship or 3 × 15 Note decoder.

Virtual Note uses the same `target_current` and `target_observed` requests with
its reserved catalog UUID. HA reads its persisted frame and revision from the
virtual Note owner without refreshing hardware. The common handler rechecks the
admitted authority and target before returning either product's frame. Ordinary
Current reads require visibility. Original-outcome recovery uses its own checked
operation. Paired reads never fall back to direct device access.
Both frame variants use the same Current envelope. The optional Note metadata
object carries the virtual Note revision, preference and transition data.
Read-only catalog/Current requests never initialize participants. Explicit
workspace activation uses the real admitted computer or native administrator
authority, trusted native registry and existing shared-settings owner. Native
Quiet Hours survive first use.
HA Rotation tab navigation reads native capabilities and Library metadata only.
Its selector may temporarily hold a native entry identity before first execution;
that identity is never sent as a portable publication/schedule target. Explicit
Publish/Schedule activates targets, refreshes metadata and requires the same native
entry to resolve uniquely to an admitted portable target before proceeding.
The format-1 activation catalog cannot prove membership for every product.
Rotation review therefore checks the selected descriptor and reads
`target_observed` for either product, including the reserved virtual Note
target. Acknowledgment compares that same evidence again, including the
snapshot revision when present, without refreshing hardware.
Uncertain original operations do not trigger fresh activation or dispatch.
The scheduler fences new passes and drains its current pass before an atomic ledger
ownership conversion; no definitions are copied and no second timer is created.
The timer consumes its prior wake before each tick. A signal during a tick stays
pending for another pass. A tick fenced by activation/running/composition must
suspend on an unset wake rather than monopolize HA's event loop. Regression
processes have external watchdogs because an in-loop timeout cannot detect its
own starvation; a real background timer also runs through repeated activation.
Jobs retain timing, identities, claims and outcomes. Native receipts gain HA's
scheduler actor while retaining fingerprints and outcomes. Native jobs remain
Assistant-owned. Existing connected ledgers are reused without resetting startup.
The enclosing commit fence checks live session admission before registered native
participant checks; the worker checks role authority before and after claiming it.
Activation never publishes or catches up overdue work. Current reads refresh the
existing target coordinator and fence the response against participant retirement.
These portable operations expose no virtual-specific desktop execution branch.

## Connected read-only stdio proof

The test-only gateway_interop_connected helper composes actual connected SQL,
roles and LibraryHost on the existing peer's retained worker after draining the
legacy owner. Explicit private-path creation and startup validation precede any
seed query. Synthetic principals/content are fixture setup; actual gateway
Resume and connected authority fence every client read. The .NET application
reader consumes production metadata/rotation frames without a translation fake.
The child denies socket audit events and retains bounded frame/child cleanup.
The separately selected connected metadata entry does not reopen legacy interop,
execute a publication, alter connected content or substitute for installed HA
transport/authentication proof. Repository Issues track the remaining gates.

## Library navigation and rotation overwrite recovery

Deleted Board browsing admits the bounded row window and category counts from
the same generation. Restore and purge use selected-row permissions and exact
receipts. Fresh catalogs omit the retired-original branch from the Deleted SQL
query. The protected Color Field still contributes to the active Boards counts.

The fresh catalog ships only Color Field, under Color for both products. HA
and WPF verify the same manifest and use the shared pattern rules with each
product's frame geometry.
Color Field retains its protected identity, preview controls and ordinary
publication policy. A saved copy follows the standard user Board lifecycle.

Fresh connected Libraries create schema 24 (optimized), including Board saver and deleter
tables. Per-occurrence Rotation History saver evidence lives in `publication.sqlite3`.
Saved and Deleted metadata reads use keyed or bounded-batch lookups after authorization.
Rotation occurrence presentation checks View using exact source metadata before
reading a saved Board frame to compare it with the captured occurrence.
Saved-source attribution checks the same Board metadata before opening a frame.
Exact Rotation previews and publication checks admit the row's visibility and
reviewed revision before loading its definition. Lifecycle mutations check the
specific action against current row metadata again inside the write transaction.
Exact Rotation reads use the same authorized metadata projection as browse.
Mutation review and commit check the selected Rotation's product, action and
revision before loading its captured definition.
Overwriting a Board copies only recorded saver evidence to the archive.
An owned import records the authenticated computer that saved the Board into
the shared Library in the same transaction as the import receipt. It does not
infer historical publication or deletion attribution from that save.
Rotation start reads current saver evidence for distinct authorized sources in
one bounded query and checks each slot's captured frame before recording it.
Schedule-provided saver evidence stays tied to the admitted occurrence.
Rank indexes cover product,
lifecycle and category. Recent indexes use the same UTC ordering expression
as Saved and Deleted pages. Cursors still bind to one collection, generation,
and query scope. Frame reads and original lookups keep their separate identity
and authority checks.
Connected Board pages batch ownership reads for user rows after the visibility
filter, inside the same read transaction. Both products validate ownership
before projecting lifecycle permissions.
The connected item-order command uses the same category-management permission
and exact generation for Note and Flagship. The transaction verifies the
complete permutation in the requested product scope. Original lookup returns
the committed outcome without repeating an order write.
Connected Board detail batches authorize every requested identity from metadata
before decoding any frame. The shared reader sizes the ASCII reply as each
frame is projected, stops at the first row that does not fit, and returns the
exact remaining identity suffix under the same collection generation.

Category creation and dependent rotation saving/moving are separate commits over
the existing writer. The shared creator rereads authority/root metadata and confirms
the created identity before returning it. The dependent write revalidates source
and destination; unknown originals never authorize it. Expected collection/policy
revision options fence prepare locally without new wire fields or replacing
execute-time fencing. All review dialogs retire together, without browser content
persistence.

The browser owns one write from its first policy read through receipt handling.
An admitted browser read may finish before execute takes the carrier. Connection
retirement before dispatch clears the matching prepared record, while an
uncertain dispatched write remains available for receipt lookup. Shared board
category sorting uses the complete verified Settings order and fences prepare
and execute by its generation. The post-write category read verifies the result.

HA-only capabilities may expose shared_board on loaded native entries, using
the current trusted provisioning registry's available bindings. This contains
identities only and does not alter portable schedule targets. The rotation footer
borrows the main picker/BoardSession and checks exact session entry identity;
there is no second current-state subscription or direct publication fallback.
Shared identity/date presentation never infers actors or moves receipt, permission,
payload or selection ownership into view components.

Rotation category order is a browser-profile presentation preference scoped by
Library collection identity. One owner is shared by the workspace's Settings and
Library controls. It retains UUIDs only, with bounded/validated restoration and
explicit session-only fallback when storage is unavailable. Reordering rereads
metadata under stable collection/authority/generation proof and fences local
preference revisions and UI lifetimes; it never alters shared category parentage,
content, receipts or execution. The insertion helper is shared with Board Settings.
The independent record writer remains the sole owner of category mutations.

Library exposes Saved immediately after Rotations. Saved shares Deleted's
expanders, category rail and record layouts while querying active user-created
boards and rotations. Verified previews retain author, privacy and sync badges.
Saved and Deleted admit their Boards panes before reading rotation definitions.
Expanding Rotations loads bounded, generation-verified preview batches, with
verified point reads for any suffix omitted by the batch response budget.
Use in Playground or Use in Editor reads the captured revision again. Soft delete
uses the existing Library mutation owner and original-receipt recovery. The dedicated
library_navigation browser module is required for both engines by the same matrix
inventory gate. The BACK-130 Issue tracks current HA Rotation UX parity delivery
and acceptance against WPF and the shared contract.

Rotation metadata selection now stays separate from draft loading. Explicit
Edit captures the selected identity/revision before draft review, then validates
the point-read result before replacing any editor state. A transient review owner
borrows the existing editor epoch and guarded Library writer for modal saving;
it adds no persistence, publication path or mutation replay. A cancelled or
unconfirmed save cannot authorize the deferred load. Collision candidates stay
within the edited record's ownership namespace (HA's controller namespace for
new drafts), and backend admission remains authoritative.

RotationBrowser incrementally extends a scrolling list through verified batches
of at most twenty definitions, reusing unchanged rows and carousels. It exposes
no Previous/Next record-page controls. Foreground work defers scroll reads and
resumes the latest eligible request. Folder changes, close and authority retirement fence late reads
and detached actions. The shared record-row header owns badge/name/date/action
geometry; RotationCarousel owns the same occurrence captions in browse, draft,
collision, Schedule and History, including History's page-relative ordinal offset.
Selection never replaces the draft. Selected-row Publish/Schedule pass a copied
definition/name through the existing execution/review owners. The publication
footer and target selector stay in their original position for both expanders.
Browse displays read-only selected timing while snapshots retain draft timing;
Edit/Copy adoption explicitly restores that draft presentation before replacing
it. Row actions use Delete/Copy/Edit icons and timing sits below the carousel.

Rotation categories reuse LibraryInlineEditors and LibraryContextMenu. Their
rename/add/delete/move actions use the existing guarded writer. Count-based
removal and drag moves can pass an expected collection generation to the local
writer; it compares the existing policy before prepare, then retains the normal
prepare/execute generation fence. This adds no wire field or schema change.
Drag transfer contains an editor-scoped identity only; current metadata and exact
record revision precede a move. No drag callback replaces an editor draft.

Library scopes retain a read-only authority proof (collection identity and policy
revision) after matching policy/generation checks before and after metadata reads.
LibraryPolicyWatch distinguishes a new content generation under that proof from
changed authority. A content update schedules one serialized read-only refresh;
changed authority or an unconfirmed read still retires visible/private captures.
No refresh prepares, retries or executes a mutation or changes an original receipt.

RotationDraftRefresh hides draft/source/browser previews before revalidation and
borrows the editor's existing state. Distinct source identities from the current
draft, dirty baseline and any retained original are checked through the existing
presentation:true reader; current source pixels are never adopted. Saved-record
metadata is revalidated separately. Only coherent source/catalog/policy results
reveal the draft again. Inaccessible or unavailable sources retire it, including
an inactive cached draft. Changed public originals retain the draft but lose their
stale overwrite binding; later saving still needs a fresh name/collision review.
The loaded editor retains only original identity/revision/category metadata rather
than a second definition payload. Lifecycle epochs and operation-owner tokens
prevent late reads/cleanup from touching a reset or reopened connection.

Board saver/deleter enrichment applies the request's canonical owner before its
View evaluation. Group linking therefore retains attribution for admitted private
records and archive copies without rewriting stored ownership or original receipts.

Changed rotation definitions preserve the previous payload as a deleted rotation
inside the existing SQL/receipt transaction, retaining tags, privacy and creator
lineage. Rollback cannot leave only the recovery copy; original replay cannot add
another copy. No new wire command or storage owner is introduced.

## Disposable browser ownership (BACK-066 / HA-003)

Rejected Library refreshes retire category gestures, disable retained rail rows
and show unavailable counts. Stale generations cannot leave enabled targets.
Browser assertions address the save button distinctly from its dialog and the
purge warning distinctly from the selection summary. History selection is
verified through selected options; its intentionally blank count is retained.
The Templates browser module verifies non-exposure while existing admin-carrier
metadata/preview and ordinary board/deletion data survive navigation and reload.
It does not enable the deferred editor. Theme browser cases use actual HA service
and profile pickers while asserting fixed product semantic/brand colors, focus,
draft, observed Current and independent board finish. BACK-125 inheritance stays
deferred. The shared error token meets normal-text contrast on the product panel
and as a filled action; the offline token check and computed browser check both
enforce the 4.5:1 minimum. Browser repository spies follow the class boundary
because admission replaces instances; initial-selection verification is counted
separately from the four visible thumbnails. Nested overwrite review owns post-admission focus over the parent's invalid name
field. History deletion and recovery restore controls before returning
focus to the adjacent row or Refresh. Offline lifecycle checks model disabled
focus targets; installed browser checks retain their native focus assertions.
Responsive Library previews and the shared History/Schedule inline width include
their padding and borders. Browser checks bound Boards to its container and
Schedule to the shared 640px limit, without depending on retired Saved geometry.
Mixed History negotiates the server's ready Library status before requesting v2
policy. Legacy stores retain ordinary History; connected failures never trigger
a fallback, and closed/replaced sessions retire late status replies. An absent/deleted replacement requires no overwrite
review; a live replacement retains existing review and mutation confirmation.
Server permissions, store generations, captured revisions and receipt rules stay
authoritative. Browser undo tests verify restored rows/focus rather than removed
success text; Playground transition selectors exclude the separate rotation editor.
Undo reveals a restored board within the admitted metadata page's bounded
four-card window before returning focus, without another mutation. Context menus
capture scroll positions on opening: a queued pre-opening event cannot dismiss
them, while later position changes still retire the menu and private target.
Virtual animation browser clocks follow the player's scheduled cadence rather
than assuming the retired fixed 18ms interval; no production timing is changed.
Inline category editing retains the 44px rail-row height: its padding is included
in that box, so entering an edit cannot move subsequent categories. Native
geometry checks compare the row and editor rather than permitting layout drift.

The HTTP/browser installation fixture owns its whole domain Library as well as
its synthetic config entry. It closes browser clients, unloads the board, then
explicitly drains Library before upstream HA fixture teardown can cancel idle
background tasks. Closed state, retained stop completion and absence of a domain
error are asserted. Production shutdown deadlines and failure reporting remain
unchanged. A native cancellation barrier proves that a disconnected read caller
cannot cancel its SQL worker or release the retained domain owner early.

Fresh browser content is seeded through the normal authenticated v2 host using
a temporary normal token bound to the same synthetic admin user as the browser.
Legacy UI tests explicitly compose legacy storage and retain their legacy seed
path. Test helpers select categories through the visible Graphics rail, never
by mutating a hidden selector or inventing replacement controls. Boards omits the
extra metadata paging strip; Saved/Deleted retain its reserved layout space.

The native v2 writer receives the same explicit definitive-rollback classifier
as the legacy writer. A typed validation rejection releases only its own pending
action; it does not reconcile or execute again. Failed transport/authority,
malformed replies and unavailable/expired originals retain the unknown action.
The repository's duplicate-category execute regression verifies an unchanged
generation/category snapshot and no committed receipt. These response semantics
do not alter database/wire versions or grant new authority.

CI partitions the existing browser collection across both reviewed engines and
every test module. Each partition uses the same namespace, pins, 90-second case
limit, fifteen-minute job budget and fatal-warning/no-skip/fail-fast runner.
One failed partition does not cancel the others. Offline workflow tests require
the exact engine/module product and compare modules with the actual test-file
inventory. The default runner still executes the entire collection and resets
ambient engine narrowing; only explicit reviewed partitions can select a subset.
No arbitrary pytest selector, skip flag or alternate network policy is accepted.

## Native virtual Current on connected storage (BACK-066 / HA-003)

Fresh native HA uses role-bound Library schema 24 (optimized). History owns Current for
both virtual products. The connected Library has no Playground Current table.
Direct physical Rotation uses the same Library schema for Note and Flagship.
New runs and slot claims require direct execution authority. Exact original
lookup at the command boundary still verifies the caller and target, and the
worker can settle an in-flight claim or interrupt its own runs after revocation.
Coherent backup verification checks retained owned merge originals in the
Library snapshot.
The retained worker captures the fixed Assistant service actor through
`native_playground_authority`. Missing, corrupt or restore-pending policy denies
native access. Browser and paired publication retain their authenticated
adapters and check the caller's current role at settlement. Before first use,
Current reads return a blank frame without initializing History.

Atomic virtual Current/History publication accepts this exact native authority,
validates the registered stores and rechecks policy before the rollback-journal
commit. A failed commit or changed policy rolls back participating writes. Exact retained
original replay does not advance Current. No alternate database, provider call,
schema migration or permissive restore fallback is introduced.

The existing config-flow entry wrapper remains the sole native creator-receipt
owner; the physical setup body does not capture a parallel receipt. Duplicate endpoint
admission is repeated immediately after verification, before generic import-name
checks. Explicit setup/save/recovery revalidates a failed retained Library worker
before projecting the original receipt; closing/closed owners never reopen here.
The operation's original actor remains separate from the current recovery admin.
Native removal retains its original receipt and attempts attribution plus
unconditional future-schedule cleanup inside one admitted worker call. A failed
metadata write cannot close service admission between attribution and cleanup.
The failed state and retained receipt still require explicit recovery/reopen;
cleanup never publishes, retries or reassigns the original actor.

Native command fixtures use real temporary HA users and normal refresh tokens.
The pinned upstream request contract still uses hass_user; the fixture handles
only aiohttp's known first-use assignment warning at that synchronous boundary.
All product warnings remain fatal. Windows foundation CI has a bounded twenty-
minute job budget after the 1,737-case run demonstrably exhausted ten minutes;
individual test deadlines, required cases and no-skip rules are unchanged.

Native shutdown treats an observed typed provider error as an operation outcome,
not proof that cleanup failed. Unexpected child/History/base-stop failures still
retain the incomplete-shutdown error. An actual ACK remains acknowledged even
when its caller cancelled; failed/unknown sends retain uncertainty and never retry.

## Rotation source eligibility (BACK-120)

Rotation source_privacy
adds that restriction to the existing lifecycle/role/private checks, covering
save, direct execution and canonical imports. Prepare/schedule admission rejects
new ineligible definitions; run-store admission and claims also fence trusted
direct callers or retained active records before provider I/O.
Schedule merge parsing validates shape/minimum while deferring source eligibility
to its original/receipt transaction after canonical remapping. Direct authoring
cannot select that parser mode. Both incoming and remapped IDs are checked; Held
receipts preserve source content without adding a review interaction. Structural
recovery codecs remain permissive for retained evidence, while original lookup
never sends. A retained invalid schedule becomes Missed with rotation_source.
Metadata availability uses indexed NOT EXISTS on rotation_sources; it adds no
logical-message hydration or separate per-item SQL statement. Full reads verify
the same domain rule. No schema, permission grant, provider or UI owner is added.

## Rotation minimum and durable settlement (BACK-131)

Domain definitions distinguish readable content from new-operation eligibility.
RotationCommands, publication prepares, schedule admission and RotationRuns reject
new operations below two occurrences, including through non-browser callers.
Source deletion records run retirements in its existing Library transaction and
ends settled runs below the minimum. Claimed work stays claimed until ACK/unknown
settlement; settlement reads durable retirements, never a retired live authority.
The immutable original sequence, publisher and claim identity are unchanged.
Runtime clocks retire terminal runs; restart and original lookup never replay.
Deletion-induced stops use the existing terminal payload archive in that same
transaction, preserving original receipts when payload retention is exceeded.
Schedule retirement retains readable content with a Missed rotation_minimum or
rotation_empty reason, preventing manual/automatic reactivation after restore.
The shared hash-pinned vectors include repeated-source two-occurrence admission.
Repository Issues track remaining source eligibility and installed acceptance.

## Metadata and LAN follow-through (BACK-129 / BACK-055, 2026-11-02)

The bounded immutable catalog baseline cache uses exact source text and retains
at most two deeply immutable graphs/digests. Database catalog revision/digest,
generation, overlays and authorization are checked on each owned transaction.
library_item_metadata and rotation_metadata project bounded summaries without
message construction; LibraryRecords shares item/category metadata validation
with full reads. Full content, startup and mutation admission retain complete
payload validation. Actual metadata pages of 1/5/10 items now require zero message
decodes and eight SELECTs each. Parent PREINSTALL_BACKEND_READINESS.md records
source, measurements, validation, package identity and remaining holds.

protected_root now admits local HTTP/HTTPS syntax without granting permissions.
Configured identity/checkpoint origins remain exact. Managed setup prefers HA's
internal URL and uses trusted configured API address/port for an HTTP listener
only when no URL is configured. Request headers never establish authority.
The portable .NET client, not an HA reply field, enforces actual LAN DNS/socket
destination admission, WS/WSS mapping and normal TLS checks. IPv6 remains its
separately deferred scope. This does not install the integration or prove real
HA service/backup behavior, Mac runtime parity or physical delivery.

## Production storage review (BACK-126/127/128, 2026-11-02)

Board and rotation metadata queries share library_tag_filter for bounded,
parameterized exact-tag predicates. Any-match uses indexed EXISTS; all-match
retains COUNT over unique per-item keys. Visibility/ownership, generation,
cursor and role rules remain in their existing query owners. No schema/version,
retention, wire contract, connection owner or dependency changes are introduced.
Materializing all matching IDs was rejected after common-tag early-page costs
outweighed sparse-filter gains. Parent STORAGE_BACKEND_REVIEW.md records the
inventory, measurements and cross-platform acceptance boundary.

The actual synthetic metadata_items profile found repeated immutable catalog
construction and per-row payload decoding/SQL reads despite a metadata-only
response. The BACK-129 Issue tracks that measured pre-install follow-through.
Preserve semantic corruption and privacy checks when separating projection.
This review does not implement the new LAN HTTP/WS transport requirement or
establish installed HA/native-provider/device behavior.

## Automatic rotation-schedule imports

The metadata-format schedule kind carries the existing typed publication content;
the strict single-board merge carrier rejects rotations. owned_merge_host routes
both kinds to the same schedule importer/ledger. The metadata operation is
normalized inside that owner before existing actor-bound original/origin lookup;
no new receipt store, execution owner or timer is introduced.

owned_merge_schedule_wire shares exact schedule fields across the two carriers
while requiring the appropriate content kind. owned_merge_schedule_rotation
borrows a read transaction on the retained Library worker: verify the source
store's owner, remap local source origins through the same helper used for saved
rotations, enforce current source visibility/private inclusion and return the
Library generation. The existing schedule transaction persists the canonical
typed definition, generation, private group and original creator. A source
refusal commits a held receipt; no job or publication is created. Already known
origins/originals do not revalidate into a new job or resend anything.

Existing retirement projection and runtime admission govern subsequent source
deletion, due claims, foreign-run conflicts, uncertain publication and restart.
Tests use disposable stores, real retained Library/schedule/rotation owners and
fake physical delivery. Repository Issues track
remaining Windows durability composition and installed/runtime acceptance.

## Atomic policy diagnostics and target resource leases

ComputerPolicyStore reports only fixed I/O stages (read, directory, temporary,
write, authority, marker, replace, directory_sync and cleanup) plus integer errno
and native Windows error codes. It never logs paths, identities, exception text
or traceback. Failures still propagate to the retained Library worker and close
admission. Replacement is attempted once; no permission change, repair or retry
is introduced. An fdopen construction failure closes its owned raw descriptor;
descriptor cleanup reports separately. Temporary cleanup cannot mask the primary
failure. First-use registration and interrupted-write refusal remain unchanged.
The earlier intermittent errno-13 replacement cause is not established by these
fault-injected fixes. Repository Issues track recurrence and validation.

RotationRuntime borrows TargetGate leases from a loop-owned registry. A holder
and all waiters retain the same entry; cancelled waiters release only their own
reference. The last release removes an idle key, so target churn does not retain
every historical lock. Separate targets remain concurrent; no durable run,
publication, receipt or retirement identity is evicted. Terminal startup drops
its monotonic clock immediately, and shutdown clears clocks/gates even if the
store's interruption fails after operation drainage. Python and .NET implement
the same ownership rule independently; no runtime assembly is shared.

## HA publish action boundary

PublishActionsHost owns HA registry discovery and per-native-entry selection/
last-outcome options. The same existing Assistant-settings authorization protects
its strict WebSocket read/save command; there is no client-supplied service or
variable payload. Registry IDs prevent name-based rebinding. Discovery and new
selection admit only scripts. Invocation resolves the current registry entity
and uses script.turn_on with the identity-only variables namespace, waiting for
the start handler but never the script sequence. Automation IDs cannot execute.

BoardCoordinator captures selection/author identity before its send and admits
ActionDispatcher only on physical ACK, after releasing its send lock. Connected
and scheduled sends use that coordinator, and ConnectedRotationHost scopes run/
member/occurrence identity around the same call. Actions do not own physical
execution, History or schedule claims. A changed selection cannot execute the old
action. Outcomes and persistence failures stay separate from delivery; copied or
restored settings never create work. HA config-entry backup owns these options;
the content archive owns Library data, not HA registry references.

ActionDispatcher retains bounded tasks, observes faults and cancels/drains on
HA stop. These tasks own start calls, not running script sequences; accepted
starts are labelled separately from execution results. A ContextVar follows
native HA child tasks for their lifetime; a bounded
context-ancestry index belongs only to active calls and is released afterward.
The bus observer is an HA callback, so loop-owned state never runs in an executor.
The browser and the narrow publish_from_action bridge share native publication
admission for the exact loaded board and product. Admission rechecks visibility,
shared execution, and Quiet Hours before dispatch. A browser request supplies its
own administrator and computer checks. The script bridge requires trusted action
ancestry and suppresses follow-up actions. Physical publication first commits
an uncertain receipt scoped to actor, target and operation. The later History
transaction confirms it. Direct virtual Flagship inserts its original with
Current and History in one transaction. A direct lookup never sends or infers
delivery from Current. Browser dispatch requires a verified, tab-scoped opaque
reference. Native Schedule lookup uses a request fingerprint without retaining
the message or command in browser storage.

Native saved Rotation starts bind the
permit to the public record and its exact revision. The retained worker checks
that record again when admitting the run. A deleted, private, or superseded
record cannot start from a captured copy. Original lookup remains read-only.
Native saved-content automations share
the exact loaded-target check and use the connected prepare, execute, and
original-read operations. All three adapt the same delivery outcome to their
existing response formats. A Rotation start recovered from an original requires
slot acknowledgement evidence. Recovery never redispatches.

The copied-source rehearsal admits the exact services.yaml descriptor and public
brand/icon.png and frontend/icon.png paths, with the normal source gate verifying
the reviewed icon bytes. The preview packager retains its scoped source policy;
unrelated YAML remains rejected. The private UI review uses the actual settings host and
panel over fake native entry/registry transport, never another settings model.


## Rotation presentation follow-through

Rotation-to-schedule handoff borrows the existing Library operation owner for
busy admission, fault observation and view fencing. After the Schedule page
loads, it rechecks the rotation capture, target, Schedule owner/epoch and open
dialog before installing the captured draft. Closing, reconnecting or replacing
either owner cannot revive a private draft. Scheduling still uses the existing
Schedule client and server executor, never a new mutation or publish owner.

integer-stepper.js owns shared integer input, keyboard and +/- presentation for
transition tuning, rotation timing and Settings animation speed. Callers retain
their native disabled state, draft validation and input/change event boundary.
Discrete frequency choices are captured and step through 2, 5, 10 through 60;
typed discrete commits choose the nearest allowed value, with ties upward.
Existing Settings button labels and central CSS remain authoritative. The exact
module graph is also included by private-preview packaging.

## Saved metadata and unexpected worker boundaries

The independent saved-rotation codec consumes the hash-pinned shared saved
metadata corpus. Explicit calendar timestamps retain seven-digit ordering even
though Python datetime stores six fractional digits; offsets cannot exceed the
native cross-platform range. Lifecycle consistency, canonical UUIDs, exact
members/types and independent tags are admission rules, never publication grants.
Bounded metadata query tests consume the same page-limit cases as native clients.

Unexpected Library worker failures retain only a fixed category and numeric
OS/SQLite code before returning the unchanged sanitized failure. No exception
text, traceback, SQL, path, callback contents or arbitrary exception class name is
logged. Fixed built-in categories distinguish value, type, lookup, runtime,
assertion and memory failures without inspecting arbitrary class names. An
unexpected retained-worker fault is consumed and retires admission. Expected
typed failures keep their existing behavior. This discriminator
supports diagnosis of a future recurrence; it is not proof of an earlier cause.

## Rotation lifecycle and metadata navigation review

RotationManagement owns folder/lifecycle controls over the existing editor and
prepared Library writer. Category changes capture revision/identity; Trash
selection reads metadata only and never hydrates an executable draft. Purge
requires a captured confirmation, and authority invalidation clears retained
folder names/metadata as well as the rotation draft. Role/access and exact
original checks stay with the existing server owners.

RotationNavigation builds one per-refresh category index for counts and lists,
instead of rescanning all items per category. Its synthetic 2,500-item/80-folder
measurement observes 2,580 category reads across refresh and all selections.
This is CPU/allocation work, not installed DOM/GPU or long-session leak proof.
The full pinned gate and frontend regression evidence are recorded in the parent
TODO.md, including an unresolved first-run restore/approval storage failure.

## Normal execution composition and standalone identity

Reviewed board-settings initialization composes the rotation/schedule host on the
existing Library worker and scheduler. An admitted legacy pass drains first;
shutdown also retains asynchronous metadata composition. No second clock or
automatic replay is introduced. Pre-admission operation UUID reservations span
targets, while independent targets otherwise start independently.

An automatic Schedule pass retains its execution epoch, startup cutoff, and
authority owner through the virtual Note window, Rotation work, and ordinary
occurrence claims. Handoff, backup, and shutdown retire the pass. A worker
rechecks admission before committing a physical claim, and delivery checks it
again before sending. Virtual Note still commits a reviewed window with Current
and History in one transaction. When shared execution is composed, the virtual
Note Board window takes the Rotation target gate before reading the Note ledger.
A due Board from another group loses to an active run. It records a conflict
without changing the displayed frame or interrupting the run. A compatible Board can
replace the exact reviewed run in the same SQLite settlement as Current and
History. A claimed or uncertain slot holds the target.

Standalone Assistant needs no remote gateway to initialize shared metadata.
Independent random coordinator/History identities are persisted by reviewed
shared-settings first use, not reads. Later explicit remote-gateway provisioning
retains the fully validated native context, with unchanged HTTPS, credential,
pairing and approval checks. Partial/corrupt stores are held, never reset.
Executable drafts are limited to 120 occurrences and 240 KiB compact UTF-8 JSON;
larger retained metadata is recovery evidence, not executable authority.

The frontend borrows shared publication/transition controls, complete metadata
folder reads and the existing captured Schedule editor. Native source copy drag
owns its DataTransfer; occurrence reorder owns a distinct move token. Policy
reads drain before foreground operations; invalidation clears private drafts.

## Rotation History and pending-source retirement

The HA controller uses one mixed History projection over existing normal
captures and acknowledged run evidence. Visibility tombstones and deletion
originals commit together in the History database. Deletion and 30-entry
mixed retention preserve execution originals and unknown claims.
Refresh performs idempotent visibility retention, with exact snapshot digests
for confirmed deletion. Run points return at most 16 acknowledged occurrences,
bound to the run revision and offset; repeated sources retain distinct slot IDs.
Publication schema 17 stores Rotation claims and outcomes in rows keyed
by run and slot. History reads the first published slot through a partial index.
The admitted run records its delivery source, physical or Playground, in both
the SQLite header and the original fingerprint. History never infers it from
today's roster. A caller with published content access can review the mixed
timeline and acknowledged slots before shared execution is provisioned.
The browser and paired clients use the same History authority and worker.
The controller and administrators retain separate removal permissions.
Each captured Rotation definition is immutable and keyed by its run ID. Claims
and settlement update the execution revision and status without rewriting the
definition. History lists read the typed execution columns and slot index.
Library schema 24 (optimized) owns saved Rotation metadata, definitions and source
retirement generations. Retirement commits the Library change and permanent
run membership fence together, without attaching publication storage. Every
run retains its admission generation. Execution reads exclude any source
retired after that generation, even if the Board was restored. Execution
reads project terminal status immediately and the next execution write
persists it alongside retention maintenance. An already claimed delivery
keeps its original acknowledgement path. Publication settlement reads the
exact Library binding and commits the claim, outcome, and delivery event in History.
Archived runs retain their original receipts.
Projection schema five is a carrier format, not a History-file schema migration.
List SQL projects metadata without decoding whole run definitions, and resolves
only the publishers represented in that bounded projection. Visibility lookups
use indexed IDs rather than loading the permanent tombstone set into memory.
Connected computers consume that same ordering and visibility through
`history_list`. Targets remain portable IDs. Client History stays read-only;
typed rows grant no controller deletion privileges. WPF's connected view uses the
same actual carousel and bounded acknowledged pages, with no single-board use
action on a rotation.

Pending schedules capture their source-authorized Library generation. Deletion
commits a per-source retirement generation before the existing worker projects
it into unclaimed schedules, preserving order and immutable original receipts.
Empty rotations remain Missed with rotation_empty and cannot claim or send.
The existing Missed/uncertain retention policy also runs when source retirement
creates empty schedules, so a full ledger cannot block all scheduling on an
otherwise valid retirement commit.
Restoring a source cannot reenroll it. A crash between the two SQLite databases
repeats this projection; it does not require a distributed transaction or replay.

Initial schedule admission rechecks due/lateness after target waiting and is
not retained for later monotonic slots. Unattended foreign conflicts fail before
waiting behind a long send. Owner-scoped target uncertainty discovery returns
minimal original metadata only, allowing a restarted client to recover a hold
without any definition, executable permit, clock recreation or provider send.

## Rotation execution ownership

Direct physical Note and Flagship use the same native Rotation runtime and
exact target arbitration for Publish Now, Schedule, Stop, and original review.
The direct editor captures Draft or Current as detached frame sources. The
runtime accepts those captures and the immutable blank source, and checks
the target product. Shared Library sources still require connected execution
and its existing source authorization. Original review never sends a frame.

Confirmed rotation settlement also appends BACK-133 delivery metadata in the
same SQLite transaction. The bounded feed has its own cursor and retention,
independent of visible History. The current content grant and policy fence
every page. A reconnect can resume from the previous position, and a store or
retention gap is explicit. Steady-state reads use read-only transactions.


ConnectedRotationHost borrows the existing serialized Library worker and SQLite
transaction. RotationRuntime owns per-target admission, monotonic clocks and
durable claims; it reuses the existing schedule clock, not a second timer.
Captured server authority, native bindings, policy epochs and Quiet Hours fence
every slot. Private peer sources remain ineligible even for administrators.
Single-board provider admission uses the same target arbiter. Only the private
captured-slot provider method avoids recursive arbitration. Server-only
PublicationScope carries authorization outside physical transport options.
Native, connected, Schedule and captured-slot publication bind publisher
and scope with the same lifecycle. Schedule passes the manual publisher
from authenticated admission and uses the saved creator for clock dispatch.
Native Stop uses the runtime's target gate and the same clock and Activity
settlement as replacement publication. Its carrier still owns the exact run
review and worker commit fence. Direct and paired physical slots attach the
same publisher, run, member, and occurrence metadata through one captured-slot
dispatch boundary. The physical adapter reports acknowledgement before the
settlement transaction. Virtual Current, the exact slot, its retained run
outcome, and publication Activity share the settlement transaction. Recovery
reads the durable slot after a lost transaction reply. A failed post-claim
authorization settles the slot as blocked
before the provider is called. An interrupted dispatch can remain uncertain and
is resolved by checking the original outcome.
The browser checks the same exact original for recovery and acknowledgment.
A verified outcome observed during review settles by lookup. An uncertain run
requires the same Current and a verified acknowledgment for its next revision.

Independent targets advance concurrently. The tick parent joins every child,
including failures/cancellation; a slow transition cannot delay another target.
Shutdown captures publisher/rotation tasks before worker admission closes,
settles claims, then closes storage. Idle scheduler tasks are filtered rather
than passed as null to gather. Deliberate cancellation is distinct from failure.
Pre-provider skipped sources remain retired for the run, including after restore.
Restart interrupts old runs and never creates another playback clock.

Content created in Assistant has the fixed VestaHome Assistant author/owner
identity. HA users/tokens authorize actions but do not create additional content
identities. Assistant run arbitration uses a stable collection-scoped identity;
connected client/group authors remain unchanged. This is the initial-release
contract, not an obsolete-data migration. Private Assistant scheduling still
needs its explicit typed carrier/ownership projection; it must not become public.

The host now advertises rotation_execution format one independently of saved
metadata. Its strict prepare/execute/original/acknowledge operations borrow the
existing authenticated carrier and target/Quiet Hours review owner. Permits
cannot be consumed by legacy single-board requests. A successor invalidates
the reviewed run, and archived originals never become new starts. Whole-body
fingerprints include all ordered occurrences/transitions. Acknowledgement's
worker commit claims the live request fence and sends nothing.
An original lookup refuses an in-progress operation while its retained
pre-admission publisher can still dispatch; it cannot falsely return null.
Shutdown also cancels/drains those publisher tasks before releasing the worker.
A fresh successful null permits an explicit client-local acknowledgement only,
with no send or remote run acknowledgement. A reviewed active run becoming
terminal after a replacement single invalidates its old override permit.

The capability reports scheduling true only with the connected schedule host.
Typed schedule_rotation_change/get reuse the same ledger, retained originals and
private-owner rules. The retained worker validates the reviewed saved revision
and every included Board before admission. A private source forces Private.
Linked creators can also elect Private for all-public Rotations. The schedule
keeps the saved Rotation identity internally so retime, Resume and execution
can enforce the floor without replacing any captured frame. The authenticated
controller acts as the fixed Assistant owner for its private Rotation schedules.
Linked users retain private-peer redaction. Native calendars omit the author,
content type and payload of private schedules.
Native application/UI
activation borrows the shared pending-publication owner, captures routing and
shows the whole definition during review. The HA editor borrows the Library
writer and Schedule editor, with a reusable carousel for drafts and records.
Acknowledged-run History reads the run ledger and excludes planned/uncertain
slots; physical rotation slots suppress duplicate ordinary History captures.
Repository Issues track native, browser and installed acceptance. Metadata
format two still proves saved definitions only. The separately imported
connected-rotation-execution-v1 contract and vectors own these strict requests.

The independently pinned owned-merge-metadata-v2 descriptor introduces separate
merge_metadata_* operations alongside the unchanged strict format-one carrier.
Catalog origin lookups check the collection and source binding in their single
authorized read transaction. History and schedule lookups verify the collection
before entering their separate repositories.
Imported saved-board tags and saved rotations use the existing transaction,
actor-bound origins and exact receipts. Rotation sources/categories resolve to
server-owned canonical identities; replay retains newer shared tags and cannot
resurrect retired identities. Missing/unauthorized sources or unavailable folders
produce retained held outcomes rather than partial definitions or prompts.
The wire boundary converts malformed metadata into redacted Library refusals.
Saved metadata capability is independent of rotation playback availability.

## Saved rotation metadata and lifecycle (BACK-118/122)

SavedRotation wraps the playback definition with independent tags, stable owner/
category identity, revision, creation time and Trash timestamps. Its strict
camel-case metadata codec mirrors the native metadata wrapper; the nested
playback codec remains independent. Ordinary definition updates retain current
tags; rotation_set_tags explicitly replaces or clears them through the existing
Overwrite role/confirmation policy. This does not enable a hashtag editor.

`rotation_records.py` uses one Library transaction for both products.
`rotations` holds the editable name, category, deletion state and timestamp,
ownership, privacy and revision, plus `entry_count` and `definition_bytes`.
`rotation_definitions` stores only the strict playback definition, keyed by
Rotation identity and bound to the same product by a foreign key. The
definition preserves playback order. Tags and source references are indexed
separately. There is no duplicate `rotations.payload` document.

Rename, move, bulk soft delete, restore and category removal check the
applicable permissions and revisions without selecting or rewriting the
definition payload. A change to a definition or its source links invalidates
the recorded byte count. Until the content writer verifies the definition and
its links and restores that count, metadata commands refuse the row. Detail
reads, content overwrite, startup and backup validation still decode the
definition. Privacy tightening retains a same-group private floor and prunes
foreign references.

rotation_delete moves a definition to Trash. Restore preserves identity, tags,
occurrence order/transitions and privacy, allocating a unique bounded restored
name when necessary. Purge removes the payload/indexes and retains an existing
Library identity marker; old operation receipts remain recoverable rather than
reapplying a save or resurrecting a purged identity. Backup uses the same actual
SQLite owner. This is the current unreleased Trash/restore implementation choice.

RotationCategories owns guarded shared-folder add/rename/reparent/removal.
CreateCategory admission permits all enrolled roles to add Boards or Rotation
categories. Changes to existing categories use ManageCategories. The collection root is immutable,
cycles and sibling name collisions are refused, and removal reparents contained
definitions (including Trash) and child folders atomically. Content rights are
checked before removal; an administrator cannot recategorize another group's
private definition by deleting its folder.

Metadata-only pages and distinct counts bind collection, generation, actor/policy,
lifecycle, normalized tag filter and optional category. List and count responses
remain byte-bounded. Exact single and batch detail reads hydrate definitions
after authorization. Repository Issues track delivery and verification status.

## Rotation definition foundation (BACK-114/115)

domain.rotations owns immutable ordered occurrences, source IDs, captured logical
content/transitions, minute timing, source-deletion filtering and pure elapsed-slot
calculation. Core and Python consume the same separately hash-pinned evidence in
contracts/locks/rotation-contracts.lock.json through tools/import_reviewed_contracts.py. The normal
offline gate checks these snapshots without refreshing existing protocol pins.
This defines no SQL schema, gateway capability, timer, authority or runtime UI.
BACK-116–121 in the parent backlog own reusable frontend/editor/storage, durable
execution claims, connected transport and History/Schedule activation. Existing
single-message routes cannot silently flatten a rotation or publish directly in
place of Assistant. Parent spec/board-rotations.md owns the full requirement.

The implemented connected rotation host borrows the existing Library worker,
scheduler clock and provider authority. Initial starts are retained for shutdown
but independent targets do not share a provider-spanning startup lock. Scheduled
admission rechecks source retirement generations after target waits, preserving
immutable definitions and recording excluded membership separately. Mixed History
keeps normal captures and run evidence with their existing owners; content-kind
separated opaque visibility keys prevent cross-kind UUID collisions. Original
identities remain the keys for typed point reads. The shared execution contract
defines the key derivation and retention rules. Category selectors gather complete
generation-consistent metadata pages before adoption; content remains point-read.

## Library shutdown and acknowledged capture ownership (BACK-110)

LibraryHost reserves one retained LibraryShutdown task before closing callbacks.
Admission closure and independent child drains isolate sanitized failures. The
owner captures configuration, scheduler, publication and settings/private
participant work before callbacks; callback failure cannot skip those tasks or
unrelated children. Storage closes only after admitted owners and final History
writers settle. Public timeout/caller cancellation shield the retained drain;
neither is proof of rollback. A settlement failure retains storage admission closed.

A physical coordinator explicitly registers its exact publishing task before
dispatch and releases that registration in finally. A late ACK capture can be
registered during stop only from that admitted publisher; unrelated child/external
tasks cannot acquire its permission. History captures retain original attribution,
do not publish, and drain before SQL close. Normal publication remains possible
when History storage is unavailable; capture failure cannot reinterpret an ACK.
Virtual publication keeps its existing atomic Current/History transaction.
The service worker/commit fence and receipt retention remain unchanged.

The native coordinator now uses its own CoordinatorShutdown owner (BACK-112).
One completion is retained before closing listeners/generations. Base polling
shutdown and independent I/O cleanup run together, so a failing/hanging base
cannot skip cancellation or acknowledged History drain. Captured tasks receive
at most one cancellation request. The enclosing read/publication lock is also
drained: a completed network task alone does not prove observation/History work
finished. History closes last; cleanup never reinterprets a physical ACK or retries
a send. Caller cancellation/deadline shield the retained completion. Detached
faults are observed and HA receives only a redacted incomplete-cleanup error.
Eight socket-free injected-owner cases cover failure, synchronous invocation,
base cancellation/hang, cancellation-ignoring I/O, repeated callers and lock drain.
Installed HA superclass/lifecycle acceptance remains separate.
The complete pinned offline gate passes 1,540 cases; the frontend gate passes
647. Library frontend lifecycle owners now include navigation/category rail,
drag/preview cleanup and confirmation/recovery commands. Retained originals stay
with the client and worker authority remains independent; FRONTEND.md records
the explicit owner/callback boundaries. The parent validates the actual portable publication behavior/signature with
114 distinct focused desktop checks. These are source/fake/platform-boundary
checks, not installed HA, physical-device or Mac/runtime acceptance.

## Current-format automatic content imports (BACK-103)

The approved-computer v2 carrier exposes the separately versioned owned-merge
capability and five operations pinned by contracts/spec/owned-merge-v1.json.
The independent contracts/locks/owned-merge-contracts.lock.json also pins the shared naming
corpus. The offline gate checks both; generated snapshots use the importer.

The retained worker admits current computer/role/collection authority and fences
commit. Library imports transact content, source binding, stable origin and the
actor-bound outcome together. Collision names use server-admitted customization
and never overwrite another origin. Current History import has its own repository
transaction, explicit unknown provenance and actual capture ordering. It calls
no publication provider; origin evidence survives capture deletion/pruning.
Normal History reads remain read-only. Windows owns a separate connection worker.

Note and Flagship use the same automatic merge for Saved, Deleted and History.
Saved and Deleted names resolve conflicts within the Board product. Tagged Boards
use the metadata operation. A Note message uses the typed `board` envelope with
`product` set to `Note` and a 3 × 15 frame. A Flagship message carries the
6 × 22 logical frame directly. Validate the complete message before admitting
an origin. For imported History, a self-attributed row uses the paired computer
actor and an unknown author stays unknown. Both products retain an unknown
target with no device ID. Import creates no Current change or Activity delivery.
Reconnect first resolves any exact outstanding operation, then checks known
source identities so a deleted or pruned entry cannot be reimported.

This unreleased product targets current source formats, not obsolete development
store converters. Unsupported stores remain untouched. Repository Issues track
remaining coverage/acceptance; no installed or physical-device proof is claimed.

Automatic schedule preparation may admit an empty ledger for the current
collection. It preserves existing jobs, receipts and pauses. Physical
imports use the same executor and atomically retain origin/actor-bound outcomes
in its ledger. New jobs are private, use the frozen shared zone/clock and receive
no invented Quiet Hours consent. Gaps/folds/unknown targets stay held; elapsed
jobs become missed without publication. Origin evidence survives job deletion,
backup and reopen. Persisted metadata validates every receipt and source link.

Windows saves/drains its fence before dispatch and acknowledges the exact server
store/executor before resolving its original. Refusal replans retain a parent
operation and suppress unchanged retries. Data-view reads do not initiate this
workflow. The parent owns adapter registration/routing and first-release status;
no Cloud API or installed/macOS evidence is introduced here.

## Connected Windows History reads (BACK-085)

The existing approved-computer v2 Library carrier now admits `history_list` and
`history_get`, governed by the parent's `spec/connected-publication-v2.md`.
Both use `schema_version` 5 and `capture_schema_version` 4. Each list reads
one authorized timeline of at most 30 summaries in one retention pass.
The product is required on each summary and moves to the envelope on
Board point reads. Deletion reviews retain their product scope.
A Board point repeats the remaining fields of the exact list row,
including `kind`, nullable `rotation_revision`, `target` and publisher fields,
and adds the frame. An expired point returns only the reviewed scope and status.
The browser's HA-only mixed projection retains native target keys.

Assistant controller actions use a fixed content identity. The login digest
still binds the exact original. Paired publishers retain their originating
computer reference. Virtual Note stores its publisher in the hashed History
row, so attribution writes only the independent saver stamp when present.
Other Board captures retain the transactionally attached publisher stamp.
Imported provenance stays with its merge original.

The retained worker reuses admitted History/attribution owners and checks current
connection/role admission before and after the read. All approved roles may read
common publication captures; these operations never initialize, upgrade, append,
delete or publish. Lists omit messages; point previews require the displayed
store/revision and identity. Native IDs are stripped, with only an optional
current portable association exposed as a presentation hint. Original publishers
resolve current linked Name/Accent; missing provenance remains unknown. Windows
keeps this projection separate from local History and copies captures into its
draft only through explicit use. Installed/device acceptance remains separate.

## Connected settings and publication composition

The connected Library repository checks a caller's expected collection
through the authorized binding query. That read uses the collection ID
already verified in the transaction. It does not construct role, alias or
move-floor projections. A caller needing those fields must read policy.
Current keeps its read worker and checks again after observation. History,
Schedule, Settings, publication and merge retain their respective actor,
revision, destination and original checks across waits.

Native Board edit and physical import share configuration admission, room
capture, receipt lookup and option persistence. Each namespace admits at
most 256 operation records across entries. Lookup checks every row, binds
the original to the actor and collection, and checks the entry and receipt
again after asynchronous work. Native edits, visibility, rename and import
use the same reviewed Library check at the write boundary and before
returning a result. If the Library changes after commit, the original stays
in its owning store for lookup without repeating the change. Each operation
validates its own evidence.
Import still requires a controller. A settings receipt alone cannot certify
that native application finished.

Additional shared-board registration uses the existing v2 metadata carrier.
Current Admin/controller reads expose only unregistered HA-native proposals and
opaque review fingerprints. Registration binds the reviewed native target inside
one SQLite super-journal transaction with the additive settings revision and
original receipt. Both retained participant hosts share the operation/fence,
blocking overlapping writes and retiring on backup/shutdown. Context, role,
revision and native metadata are rechecked before commit. Existing credentials,
profiles, preferences, customizations and schedules are preserved. The private
registry refresh keeps equal snapshots stable for outstanding publication guards.
Both product settings screens use frozen reviews and original-only recovery;
Windows local association remains separate. The parent
`spec/shared-board-profiles.md` owns the contract. No read or registration creates
a native board, copies keys, applies settings or publishes.

Connected target settings use a dedicated Settings dispatcher for registered
boards and virtual Note. Startup selection is independent of publication and
uses the Board Settings review and journal for every target. Passive Current
and Schedule use the same virtual Note owner check. Current also checks the
presentation revision so a profile update can retire an in-flight response.
Connected Schedule binds the delivery coordinator before claiming an occurrence.
A replacement coordinator can only receive a newly admitted operation.

Connected immediate publication uses the normal role-bound Library carrier with
`publish_prepare`, `publish_execute` and `publish_original`. The retained host
captures a logical draft/transition and explicit portable binding, then issues a
30-second one-use permit. Consuming it retains one task before any await; duplicate
execute and original reads cannot send again. Live authority, settings epoch,
binding/native coordinator, Quiet Hours, backup and shutdown gate final provider
admission. Cancellation/lost replies retain outcomes; unknown delivery never gets
an automatic replacement send. The bounded cache evicts only known terminal
outcomes and rejects capacity when evidence is uncertain.
The browser's selected session binds one `BoardPublication` to the target.
Physical targets use the roster's publication mode. Virtual targets use the
installation's shared execution flag. Connected execution requires a verified
target, even with a working native stream. A missing binding cannot downgrade
the operation to direct delivery. Both sizes share permit preparation and
original receipt validation. Virtual Note additionally supplies its snapshot
revision. The browser verifies Current separately from the publication receipt,
so a newer frame cannot change the original outcome.
Standalone HA publication uses the native target lifecycle fence. Virtual Note
keeps HA-admin authentication and an actor-bound revision receipt. When shared
execution takes ownership, the native endpoint can still recover that original.
Connected virtual Note Board publication uses the same target gate as Rotation
slots. A successful replacement writes the exact predecessor status with
Current, History and the permit original. A Board permit does not confirm
replacement of another group's run. Native or Note-only execution without a
Rotation host checks for a retained active or uncertain run in the settlement
transaction before advancing Current.

Immediate and scheduled publications converge on the same native coordinator's
publisher and History capture. Authority selection (standalone versus HA) is
separate from board transport selection (Local API, future Cloud adapter). Cloud
must plug in below the actual execution owner; connected clients cannot select a
direct provider fallback. Scheduling keeps its distinct durable ledger/claim port.

Routed History stores a private tagged originating-computer actor reference,
captured from the admitted session rather than request fields. Display reads
resolve the reference through current linked-group names/accents on the existing
worker; renames never rewrite History. Missing originating-client provenance
remains unknown, including when role/profile state is unavailable. Native HA
actions retain the fixed Assistant author. The parent's
`spec/connected-publication-v2.md` owns the wire/admission contract.

Shared Quiet Hours settings use the existing role-bound read/update/original
commands. Simultaneously due targets can share one in-flight read of the
immutable settings. Each caller still passes its own admission and completion
checks. Cancelling one waiter does not cancel another target's read. The next
read after completion goes back to storage. Private provisioning reads, writes,
original lookups and backup work stay exclusive. Read-only reopening of existing
settings/private participants is serialized with their registry owner and
blocked by backup admission. It never
initializes or repairs missing/partial stores. The settings UI retains frozen
review and original-only recovery in memory. Schedule preflight uses this policy
before any mutation; a separate captured-board popup grants Admin/controller
approval only after exact policy/authority rechecks. Quiet conflict/approval
metadata repaint independently of schedule generation, including generic private
placeholders. The parent's `spec/connected-scheduling-v2.md` owns the shared UX
and execution boundaries; backend authority/claim behavior stays unchanged.
Native manual Publish reads this same fresh shared policy independently of an
enabled connected executor, retaining the settings execution epoch through
provider admission. After restart, an existing participant reopens against the
normal startup collection identity and current gateway context. Missing shared
stores preserve standalone policy; partial/foreign stores never fall back or get
repaired. Backup holds and replacement retire old publication guards, including
previously approved overrides. Startup identity is metadata, never a new grant.

HA exposes shared board participants through the normal wizard/edit interface.
The former separate
Shared board settings frontend panel and enable/refresh actions are retired.
NativeBoardMetadataSync derives credential-free values from confirmed native
results and reuses existing activation, registration candidates and receipted
profile changes. Exact physical Board IDs join identities; names never do. Native
saves are not repeated after an unknown metadata result. Legacy unshared content
stays on its existing native flow. The retained shared API, policy, records and
receipts remain independent of the removed presentation.

Shared board settings use the existing connected v2 Library carrier and private
board/settings participants. The narrow metadata API permits approved reads and
current Admin/controller edits; credential provisioning retains its existing
separate grants. Explicit controller initialization fingerprints current native
metadata and rejects partial stores. Existing-profile updates use revision CAS,
actor-bound originals and loop/worker admission fences. Native application is
separately reviewed and uses the retained normal config-entry/journal owner in
metadata-only mode, preserving local credentials and preferences. Neither reads
nor saves automatically apply configuration or publish. The parent
`spec/shared-board-profiles.md` owns exact behavior and payload boundaries.

The initial integration release is 1.0.0, paired with VestaHome 1.0.0 in the
parent spec/release-compatibility-v1.json registry. Native schema identifiers stay
independent. The explicit joint metadata gate must run before publication; its
pending-acceptance status does not replace installed/runtime evidence or existing
capability, permission and restore checks. Parent BACK-084 owns future guided
Library recovery; no native data format or recovery behavior changes here.

Fresh installed connected content uses schema 24 (optimized) and the role-bound v2 Library
boundary in the parent's `spec/connected-library-v2.md`. It reuses existing
catalog records/mutations, SQLite transactions/receipts and the normal retained
Library worker. Ownership/privacy/creator/lineage are atomic with content and
attribution; names are group-scoped. Native browser controller and exact resumed
client adapters supply trusted authority, with precommit/delivery fencing and
actor-bound original lookup. Older unguarded writes are rejected on this schema.
Browser and paired requests pin the selected Library owner before asynchronous
admission. One strict JSON decode supplies routing, scheduling, and timing.
Command validation and role checks still run on the retained worker. The
retired paired v1 data routes are refused before worker dispatch.
The installed Library worker admits only the current connected schema. It leaves
earlier files untouched. See [Library schema and recovery](CATALOG_UPGRADE.md).
The connected Schedule list now uses strict metadata and point reads on that
same carrier. Its worker-side projection resolves current linked display names
and removes private peer creator/author/reason/content. Browser-principal checks
stay on their owning event loop; role/storage checks stay on the retained worker.
The latest connected Schedule list request owns the projection from capability
discovery through its closing policy check. The reader rejects a lower
generation from the same store. An obsolete response leaves verified rows
visible while their display authority is current. An authority failure retires
the view.
Read activation never initializes or hands off a ledger. The connected Schedule
editor now sends explicit create/edit/confirmed cancellation through this host,
using available portable target identities and the shared executor zone. A frozen
definition and fresh policy precede one dispatch; actor-bound original lookup
verifies commit. Uncertain results retain receipt metadata in memory, block new
changes and offer lookup or explicit unchanged same-store snapshot acknowledgment,
never replay. Private peer cancellations do not fetch content. Quiet-Hours
approval remains explicit and server-authorized. Worker commit callbacks never
call HA browser reviewers: the one-use commit fence runs that check on the loop,
then the worker rechecks role/settings epochs before commit. New jobs use the
existing HA executor. A missing or unconnected ledger now returns metadata-only
activation status, never an empty ready list. The controller reviews nullable
store/generation identities and explicitly initializes only the same missing or
provably empty ledger. Existing jobs/receipts, changed generations and partial
files are held rather than reset; fresh context/quiet policy and the one-use
commit check are written together. Windows cannot initialize and receives guidance
until an executor exists. Its reviewed local-job transfer retains an exact-ledger
local execution fence before drain/submission; lookup can acknowledge ownership
without replay, and disconnect/unpair never restores local execution.
The native Library UI now activates those prepared v2 writes through a separate
in-memory retained writer. Frozen proposals, explicit warning reviews and live
policy checks precede dispatch; uncertain outcomes permit original lookup or a
fresh reviewed acknowledgment, never resend. No browser persistence or legacy
mutation fallback is introduced. The optional owned local review uses this real
host/controller composition with disposable synthetic transport and data only.
Fresh normal HA startup creates Library schema 24 (optimized) and empty role
authority in a new private directory. Existing connected stores require their
canonical role policy; absent/corrupt policy never selects legacy access or
initializes replacement authority. Existing/default stores are never silently
migrated or reset. Reviewed
pairing creates a new User group, preserving an exact existing enrollment's group
and role. Immutable validated role snapshots make synchronous dispatch unavailable
during writes and current immediately afterward, without on-loop file I/O. The normal
HA administrator Computers screen selects role mode from the admitted host and
uses the same retained review/commit/original operations for roles, linking,
replacement, approval and restore review. Private/settings/schedule view activation
remains separate. Role-bound standing auto-approval now has a reviewed Users
control and separate actor-bound original lookup. Its optional private role
participant records the granting normal-browser administrator and bounded
metadata-only consent receipts. Fresh gateway pairings use that live authority
and enroll only a new approved User group. Revoked/existing computer IDs and
reused token bindings never qualify. Consent replacement or administrator/token
loss blocks commit; uncertain ledger/enrollment outcomes never replay. Role CAS
and a live administrator check also guard the final enrollment write. Disabling
clears the grant without changing existing access. Receipt capacity reserves a
slot for disabling and never evicts original evidence. Restore copies retain
receipts but hold access and leave consent disabled. The parent identity
integration specification owns the exact fields and recovery behavior.
All approved roles can read Quiet Hours. Only Admin/controller may edit them;
complete settings updates and the narrow v2 API enforce this at commit. The
decision kernel separately requires Admin/controller confirmation for a blocked
Quiet Hours override. Schedule approval persistence/execution and alert badges
remain in the schedule/UX slices; there is no approval elsewhere after creation.
Standard HA backup holds restored role copies for a fresh approval review. The
content export seals canonical role authority alongside Library schema 24
(optimized) and preserves direct ownership aliases and management originals.
The HA-only management adapter reviews and atomically commits linking,
replacement, role changes and approval/revocation on the retained Library owner.
Replacement can recover a lost source that was already revoked without restoring
its access. Names/creator/attribution/record IDs are never rewritten. The parent
spec/connected-identity-integration-v2.md owns these contracts and live invalidation.

The connected role/privacy backend has an independent pure decision model in
`domain/connected_access.py` and an explicitly composed `ConnectedRoleStore`.
The role store uses `roles.sqlite3` with the `roles.registered` marker.
The trusted host supplies serialized work and a live management precommit
fence. Exact current enrollment denies pending, revoked and restored access.
Parent
`spec/connected-access-policy-v1.md` owns the decision/storage boundary.
Optional bounded group customizations, client-reported versions and actor-bound
customization receipts share the retained role CAS and coherent backup participant.
Names, canonical RGB accents and preview preferences never grant access. Linking
copies the selected primary profile atomically with aliases; later field updates
preserve the other accepted values. Reconnect initialization never replaces an
existing profile. The Users UI watches revisions and owned Library presentation
resolves current group names/colors without rewriting stored attribution.
Presentation-only commits reject authority changes and preserve the execution
epoch. Active schedule execution refreshes its role context only when that epoch,
principal and aliases remain unchanged; authority mutations still invalidate it.
The connected repository filters Library content for the current linked group
before paging, counting or returning complete reads. The presentation flag
selects response fields and never grants access. Exact and batch reads check
View before loading frames. Author decoration uses verified role data and
rejects a response if its authority changed. Peer updates either project
visible rows or decline the delta so the client can repeat the scoped read.
Mutation receipts are actor-bound and contain references rather than frames.

The HA controller may manage private Saved and Deleted content while retaining
its owner and privacy. Creating a public system-owned copy of a private Board
is forbidden. Private content never passes to another computer group, including
an Admin computer, through these Library reads. A confirmed transfer on a public
peer overwrite changes only the replacement's owner. Its archive keeps the
original owner and visibility.
Live client metadata refresh/invalidation and reviewed linking/recovery now have
explicit adapters. Constructing a client grants no authority. Current enrollment
and authorization checks still apply at dispatch.

Flagship special-bit selection is native config-entry metadata, journaled with
other board edits. Missing legacy metadata defaults Heart. The private decoder
keeps canonical Degree for the shared physical slot; outbound logical Heart is an
alias. Frontend rendering applies each board's Heart/Degree setting, including
detached previews, without mutating logical Library or schedule data. See the
pinned spec/special-bit.md and board-configuration-file.md for fresh version-one
backups with required Board ID and Bit; earlier development formats are refused.
Choice previews follow the unsaved Color immediately. Explicit Black/White
thumbnails override the surrounding workspace finish; both groups share preview
height. Groups use labelled group containers rather than HTML labels around
multiple buttons, avoiding implicit hover/activation of the first control.
Settings identity and internal VestaHome tabs sit outside scrolling content.

## Managed computer connections and fixed product author

The current BACK-054/055/078 composition uses `computer_host.py` over a private
versioned compare-and-save policy, `computer_commands.py` shared by the normal
HA browser adapter and disposable review driver, and the existing retained
Library worker/commit fence. Shared Library is mandatory. Publishing/scheduling
default on independently; standing auto-approval defaults off, checks the live
granting administrator and never reapproves known revoked computers. Changes
retire sessions; Windows reads choices afresh on its exact content-approved Resume.
Native execution checks policy and durable token membership at dispatch.
Automatic schedules retain their originating computer token ID, never its value.

Normal setup manages fresh identity/ledger/checkpoint stores under HA configuration
using the trusted configured HTTPS root and activates matching authority.
Partial or foreign state fails closed. Standard HA backup hooks
arm a restore marker, retire/drain gateway work and pause/drain Library work.
Only the live copy is disarmed; restored copies require explicit review, disable
auto-approval and require fresh computer approvals. Uncertain operations never
replay. Whole-host snapshots outside those hooks cannot prove freshness.
Existing explicit external-checkpoint configuration keeps its stricter boundary.
The imported `spec/home-assistant-computers.md` owns this current composition;
earlier sections below describe the underlying explicit backend seams.

HA attribution always presents VestaHome Assistant; there is no editable personal
profile. Stable actor/action references remain in durable storage and coherent
content exports. Product UI reads project known authors from retained creation,
publish and schedule references; missing references remain unknown. Projection
does not infer authors from the current viewer, board content or later renames.


BACK-054 / HA-003 shared preferences use independent `domain/shared_settings.py`
complete snapshots and a read-only disconnected cache. Version two stores
physical Flagship and Note Local profiles with exact opaque gateway
coordinator/history IDs. Flagship profiles admit Heart or Degree and Note uses
Heart. Version one's UUID context remains unchanged. Portable board UUIDs are
separate from native config-entry IDs, and local settings retain their owner.
The Local API setup verifier reads the declared Flagship or Note geometry using
the same private HA session. Read-only verification has no registration or
publication side effects. Physical Note registration and shared profile
admission remain separate from this verification step.
In direct HA mode, a visible physical board can publish now or use the native
Schedule ledger with its config-entry ID. The same browser administrator,
target, visibility, Quiet Hours, and delivery checks used by the native
publication path apply. Captured Note schedules keep their typed frame and
validated transition options. A Schedule recovery request reads the retained
operation outcome without replaying the action. In shared execution mode, each
physical board needs a verified portable binding and uses the shared command and receipt
paths. The workspace explains a missing binding next to its publication controls.
`shared_settings_store.py` explicitly creates only a fresh private participant,
atomically commits complete revision-CAS settings and actor-bound original receipts,
and claims the existing host commit fence before COMMIT. Receipts are bounded and
never aged/evicted. The retained `shared_settings_host.py` serializes off-loop work,
fences cancellation/stop and suppresses revoked late results. SQLite backup
exports the complete original chain for inspection.
The existing approved client carrier can route complete read/update/original
lookup to an explicitly composed participant. Both content and board-profile
scope are mandatory, including empty sets; every referenced board additionally
uses its explicit trusted portable/native binding and current per-board grant.
Exact participant/binding/coordinator/connection checks fence delivery and commit.
Library shutdown and standard HA backup drain the separate retained worker.
The content bundle holds its SQLite read snapshot alongside content and validates
the collection identity and every original. Partial or misplaced participants
remain whole-backup errors.
Normal setup assigns/initializes none of these portable profiles. The separate
private provisioning aggregate now persists immutable explicit native bindings,
current key/removal and actor-bound originals in one guarded SQLite transaction.
Its dedicated carrier requires content/profile/credential scopes and current
per-native-board grants; original lookup returns metadata only. Explicit Library
composition loads an existing private store and shares its stable registry with
settings. Standard HA backup and shutdown pause/drain this retained participant.
Storage is not encrypted at rest; platform backups may contain credentials.
Content bundles and metadata recovery exclude the keys, native assignments and
fingerprints. Pure native projection honors finish/Heart/Degree and never falls
back to an old local key. Explicit Library-owned native application now freezes
both participants, retains cancellation/shutdown drain, unloads the exact entry,
and uses the existing metadata journal plus native config-entry update/reload.
An incomplete-application option blocks provider setup on restart. Credential
removal leaves the board unloaded; no prior key or automatic repair is used.
Area/polling remain local. Standard backup refuses overlapping application.
Transport does not automatically apply profiles. Activation UX, global preferences
and schedule handoff remain separate. Parent spec/shared-settings.md
and shared-board-profiles.md plus original-byte vectors own this boundary;
ordinary imported contract/resource pins remain unchanged.

The Local API decoder accepts the documented bare matrix and an observed physical
Flagship response containing exactly one `message` member whose value is the
matrix. Both pass identical strict geometry/code checks. Duplicate members,
escaped aliases, extra fields, nested/string layouts, outgoing `characters` and
Cloud API envelopes remain invalid. JSON bodies are decoded independently of
media type; the observed firmware returns `text/plain`. The parent
`spec/local-api-current-message.md` records official-documentation review and
the separately authorized 2026-10-26 read-only physical observation, preserving
structure only. Both consumers exercise every pinned synthetic layout recipe in
bare and enveloped form; no real key/message enters fixtures or logs. Publication,
enablement, logical values and authenticated imported pins are unchanged.

BACK-054/055 retains authenticated adoption contract evidence and negotiation
refusal tests. Legacy operation frames cannot reach the worker. Current clients
use owned merge with actor-bound receipts in the Library transaction.

BACK-078 separates author display from permission and identity. The authenticated
profile response returns the fixed Assistant display name without a worker call
or file access. `attribution_store.py` owns the registered private SQLite
participant for the retained Library, Schedule, and History worker. Disk
databases in one directory, DELETE journals and EXTRA synchronization
are required. Actor references share content/receipt commits; virtual Current,
History and actor metadata commit together. Exact original/revision references
preserve authorship on replay, and schedules retain their creator across restart.
An explicit Publish now uses the requesting user; observation contexts stay unknown.
The original private Library/History/schedule schemas and wire fields are unchanged.
Native flow receipts capture HA's trusted HTTP admin and travel with entry options;
the combined editor captures its WebSocket principal in the current Board Settings journal.
Recovery retains original actors. Native removal receipts survive entry lifetime
and retry metadata/target cleanup without publication. Current version-nine bundles
include SQLite actor references and typed native removal receipts in the same
attribution database. Removal recovery retains the first authenticated actor
and operation before projecting attribution or clearing schedules. Admission refuses
retired bundle versions and sources with a legacy profile sidecar.
Offline retention requires a fresh exact plan and matching verified backup.
It can retire eligible metadata from retired scopes and redundant Board and
Rotation placement, category creation and Board ordering stamps in the current
Library. Retained receipt nonces, their referenced revisions, unknown record
revisions, native receipts and creators are protected. The maintenance owner
applies the exact reviewed keys with the same content and receipt fences as the
verified archive.
These commands use the
existing attribution participant validation, authorization, revision checks and
receipted commit. Record authorship and Restore evidence are unaffected.
Combined Board and Rotation record edits and actions with attribution consumers
keep their existing stamps.
The parent `spec/user-attribution.md` owns version/budget/recovery behavior and
native persistence boundaries. Physical
ACK and local persistence remain separate; attribution never authorizes a resend.
Virtual Note settlement applies each retained publication's saved-board
attribution in the same transaction as Current, Schedule and History, including
when a batch contains more than one capture.
No new UX, synchronization authority or installed/device acceptance is introduced.
The focused native lifecycle fixture uses real pinned HA managers/users/registries
and temporary product stores, with only transport/provider seams synthesized.
Its selection and runtime/evidence boundaries are documented in HA_TEST_ENVIRONMENT.md;
Windows foundation checks do not substitute for executing that Linux fixture.

The owner approved BACK-054 explicit acknowledgment of unconfirmed Library edits
on 2026-10-26. The parent spec/home-assistant-library-mutations.md owns the policy:
retain original recovery evidence, require a fresh trusted Library read and user
review, then durably record explicit acknowledgment before releasing that
original's local new-edit block. This is not success, rollback, remote cancellation
or permission to retry. The Windows explicit backend now implements the complete
live review, one-use owner-bound review, unchanged-stamp confirmation and atomic
protected acknowledgment. Its private v2 envelope retains the original v1 evidence;
it is not an HA wire or SQL schema change. Existing receipt/SQL behavior is
unchanged. User-facing recovery review and other acceptance/activation gates
remain. The seventh isolated Windows/Python case proves acknowledgment after a
typed conflict, a separate committed edit and retained no-replay history.

BACK-054 has an opt-in test-only stdio peer in `tests/gateway_interop_peer.py`.
The explicit Windows `scripts/Invoke-GatewayInterop.ps1` command launches it with
the HA-pinned Python and synthetic authenticated principals, independent reviewer,
real guarded temporary approval/Library stores and the actual candidate client
dispatcher. Windows exercises its own codecs, retained Resume and protected
read/cache/mutation owners against the Python implementation. Cases cover
normal edits, lost replies and original lookup, conflict, revocation, compatibility,
current owned merge and exact profile/settings receipt recovery after reconnect.
The parent owns the child process and temporary root;
the child inherits no user secrets and uses the existing socket-free fixture
loop. No production assembly imports Python or depends on another checkout.
The peer's two focused tests cover malformed controls and denied unresumed reads.
This establishes neither actual HA WebSocket/TLS nor installed/restart/restore
acceptance and does not configure the default provider, enable a write UI,
change imported contracts or resolve terminal-operation retention policy.

The BACK-054 candidate mutation wire module independently validates exact bounded
original request bytes and correlated metadata-only results. It encodes actual
SQL reservations/original receipts without payload or exception text and checks
token, identity and revision/generation deltas. The existing candidate client host
routes it only after exact same-socket Resume/read admission. Fixed failure
projection rechecks authority and the current Library provider before delivery;
the precommit loop check includes that provider and Library shutdown retires
registered write permits before reuse. The explicit hash-bound checker reads the
parent 49-case source corpus; imported contracts/locks remain unchanged. Windows
now binds protected bounded history to its exact retained Resume; production
activation and installed interoperability remain gated.
Parent spec/home-assistant-library-mutations.md owns exact fields and semantics.

BACK-054 adds an explicit host-only saved-board mutation session alongside the
read session. It borrows fresh content/coordinator authority after Resume and
requires the connection's successful read stamp for prepare/execute. Rename,
category move and atomic edit reuse catalog rules and existing receipt rows;
fingerprints include the trusted actor/approval epoch and original snapshot.
Reconciliation checks that same binding even for already committed receipts.
The existing retained worker owns all SQL and cancellation drain. A one-use
CommitFence asks the event loop to recheck live owners immediately before COMMIT;
watchers close the check/claim revocation gap. Authorization denial is a domain
failure, not a storage failure. Post-claim cancellation may leave a committed
original result and never triggers replay. The client dispatcher now routes only
the strict shared metadata candidate, without new command names, grants or
capabilities; the default production provider remains absent.
Parent spec/home-assistant-library-mutations.md
owns this boundary. No new schema, endpoints, grants, UI or device actions.

Current Library startup and export validation require schema 24 (optimized).
Earlier catalog and user-only schemas have no upgrade or rollback command.
Optional exact-Boolean `recent` item reads use date-descending, identity-ascending
keyset pages and separate `*-items-recent` cursor scopes, preserving ordinary
carousel rank ordering. Saved uses capture time; Deleted uses deletion time.
Details add bounded deleted_utc, and category remains a separate Saved/Deleted
column. Old undated entries remain undated and sort last. No board payload is
loaded to sort metadata. Color field cannot be hidden or replaced; deleting its
category moves it to Saved. Carousel name editing applies only to user saves and
replacements. Settings and Saved editors put cancel before save; labels pin
lowercase delete/overwrite independently of the unchanged imported snapshot.

BACK-055 pairing controls now use a read-only proposed-context candidate over the
existing client carrier. Exact original UTF-8 requests/results are bounded to
4096 bytes; the result carries client/challenge, coordinator/history, positive
identity revision and nonnegative approval registry revision. It omits origin:
Windows must use its actual selected protected root and independently confirm
the proposed installation in the intended HA management browser. Normal-browser
management action `context` projects the same validated identity/base plus the
configured origin for explicit comparison. Both paths use a current coordinator
lease and retained guarded-ledger snapshot with fresh principal/reviewer checks;
no ledger, private receipt or token values are returned. Inspection never seeds,
migrates, suspends, approves, resumes or retries anything. Existing Pair/Unpair
staging and independent review/commit/reconciliation are unchanged. Parent
spec/home-assistant-client-command-candidate.md owns the framing; the explicit
checker is tools/check_gateway_pairing_context.py with source path and SHA-256.
Normal setup now uses the managed provider described above.

BACK-055's existing dedicated client carrier now accepts strict read-only Library
request metadata after explicit Resume on that same socket. It borrows the exact
resumed principal/content/coordinator grant and uses LibraryReadSession with the
existing retained LibraryService SQL worker. A first null-stamp category request
pins one transaction stamp; all following pages must match. Library owner/service
replacement, changed generation, revocation, disconnect and cancellation suppress
late delivery. The 15-second read waiter never abandons SQL ownership. This adds
no writes, new command/capability, default provider, installed path or automatic
Resume. Parent spec/home-assistant-library-read.md owns the candidate request and
portable response. Windows service composition can explicitly download and cache
validated pages; Windows pairing controls are described above. Production HA
provider activation and Library presentation remain separate work.

The installed desktop gateway and pinned relay allow one marked Rotation
definition preview to remain in flight alongside the primary exchange.
The same resumed principal and content grant apply to the preview, including
the check before delivery. The relay correlates the two response IDs on one
socket. Policy checks, mutations, and original-outcome reads still use the
serialized primary exchange.

In the HA frontend, guarded Board policy and metadata reads use the same
admission for Note and Flagship. An exact Board frame uses the independent
preview slot so a held frame reply cannot block category or row reads.
Both gallery products use the bounded Board frame request and exact
point backfill. A retired window cannot request or publish backfill.
Gallery category navigation paints verified metadata and counts before issuing
frame requests. The Rotation picker admits the immutable blank source with
the counts and rows. Flagship reads catalog exclusions with its observation.
Note excludes Color Field in the query and creates the blank locally with
the product, generation and policy revision used to validate the page.
A scoped fallback keeps Board frames out of navigation.
An applicable Board move or rename delta advances the Rotation source window
and its unchanged blank record together. Referenced draft sources still pass
their own visibility checks before the projection is published.
Both Board products advance stable page anchors across verified category moves
when the window keeps its membership and creation order.
Note and Flagship share the peer Board projection decision and the gallery
reader that joins a bounded frame request and admits exact point fallback.
Each gallery still owns its selection, navigation lifetime and rendering.
An authenticated Rotation-only interval advances the admitted Board gallery
without repainting rows or restarting a held exact Board preview. An editor
bound to a saved Rotation continues to revalidate that separate binding.
Category-wide Board selection in either product holds only the originating
list's read intent. Navigation and newer focus or selection supersede it.
A page append can still admit rows when a newer selection retires its
keyboard range continuation.
Continuous Board paging uses the same scoped read lifetime in both products,
including a scoped category rebuild when its continuation is stale.
The desktop preview slot also admits a single presentation-authorized
Flagship or Note Board read, with the same actor and content grant as
the batch. The browser can retain a selected frame during a verified
Rotation-only interval. If Board moves overtake the selection, a fresh
authorized point read must still match the admitted row and revision.
Note and Flagship both recheck display authority after reading a selected
frame, a hover frame, or a saved Board for the Playground draft. A selected
read can retire an obsolete projection. A speculative tooltip drops its own
frame and leaves foreground state alone.
The shared Board items operation can return category counts with the first
Note page in the same authorized transaction. The browser and paired WPF
consume that snapshot together. The existing category pager handles a
continuation or a supplement omitted by the response budget.
First-page Note navigation in the browser uses the administrator Board
observation used by Flagship. Once the collection and policy revision are
verified, switching categories sends that binding with the row request and
renders the returned counts and rows from the same transaction. The paired
computer path retains its own admission and uses the regular typed pages.
Note category management uses the same shared Board category commands and
original receipt as Flagship. Only category retirement expands the product
scope, and only for members of the reviewed category. Preparation and
execution check each member's permission before any category change.
Ordinary Board reads, writes, counts, and deltas remain product scoped.
The compact Board peer delta supplies the authorized membership changes
and can include category counts for the requesting Board view. Both
products share the projection in the gallery, Saved and Deleted where the
retained window proves the update. A verified Board-only or Rotation-only
move interval can advance the other open view without discarding its rows,
selection or previews.

Original lookup and both memory/SQL
mutation owners reject replacement and rename-to-name with `protected_name`;
ordinary delete/recover visibility remains available. The parent shared lifecycle spec
owns this behavior; no catalog payload, imported contract or lock is rewritten.

## Initial shared Library scope (owner choice 2026-10-23)

Target one LAN-only HA installation containing one VestaHome Assistant integration
and 2–3 WPF clients. HA is the shared Library authority; desktop clients use a
read-only cache during disconnect and require refreshed, authorized online state
for shared writes. Playground drafts and standalone/local-only operation remain
independent. No offline shared-edit queue or automatic local-content upload is
part of first delivery. Authentication/protected transport, revision conflicts,
compatibility checks and uncertain online-write outcome recovery remain required.
Full offline shared editing is parent BACK-076, deferred until owner resumption;
BACK-055/054/056 retain initial gateway, shared Library and UI ownership.
This is design scope, not an enabled WPF sync API or permission for live access.
Existing shared schedule/credential decisions and Templates/AI deferrals remain.

The parent spec/content-sync.md now separates initial Library acceptance from
BACK-076 offline-edit acceptance. Preserve imported contracts, candidate snapshots,
vectors and reusable components without importing new semantics or changing lock
hashes. Initial composition may reuse common online authorization/receipt/history
safety; these are not disconnected-edit queues. Keep their existing tests active.
The full writable-replica design is reference material for later explicit reuse,
not an initial runtime or feature-acceptance prerequisite. Interrupted online-save
outcome lookup remains required. Contract-subset wire schemas and compatibility
vectors still require review before an installed command is advertised.

Independent Python/browser generators accept
explicit seed, finite density, logical color and mode; they do not load .NET or
copy third-party implementation code. Browser controls generate local previews;
an explicit fenced Library load transfers a complete board into the editor.
There is no new SQL schema, persistence format or backend pattern command.

The product is VestaHome Assistant. The HA domain is `vestahome`, not
`vestaboard`, to avoid colliding with the existing community integration. There is
no prior manifest/config-entry identity to migrate. The first manual config flow
uses this domain. Sources checked 2026-10-15:

- https://developers.home-assistant.io/docs/creating_integration_file_structure/
- https://developers.home-assistant.io/docs/creating_integration_manifest/
- https://www.hacs.xyz/docs/publish/integration/
- https://github.com/natekspencer/ha-vestaboard

HACS requires one integration under custom_components with all runtime files
inside its directory. The package follows that boundary without claiming release
readiness. Manifest/config flow, connection editing/reauthentication, coordinated
read/publish, Connection/Refresh entities and the desktop workspace are implemented.
FRONTEND.md owns presentation behavior. Repository Issues track remaining acceptance/release
gates. The sections below describe their named boundaries, not competing delivery
checkpoints or permission to execute an older recorded next step.
The community integration was inspected as a structural reference only. No code
was copied, imported or executed; executable reuse still requires pinned source,
license/dependency review and recorded hashes under BACK-001.

## Ownership

### Public confirmed-product discovery (BACK-055)

The parent `spec/home-assistant-discovery.md` owns this product-specific contract,
not HA's generic DNS-SD protocol. `discovery_http.py` schedules one public GET view
at `/api/vestahome/discovery` only after existing HTTP setup, never starts a server,
and exposes presence only after completed domain setup and while HA is not stopping.
Its constant product/version response has no content, identities, credentials,
coordinator, grants or pairing capability. It is intentionally unauthenticated and
uncacheable; this is product presence, not attestation, trusted origin or pairing.
Physical-board health is not a prerequisite. Existing private APIs remain authenticated.

The pure independent `discovery.py` decoder and explicit path/SHA-256 checker
`tools/check_gateway_discovery.py` consume parent discovery vectors without changing
the imported contract lock or adding runtime checkout access. WPF keeps generic HA
advertisements internal and only exposes HTTPS roots that confirm this endpoint.
An advertised, normally validated HTTPS root is required; HTTP-only roots are not
upgraded. App versions do not imply protocol/capability compatibility. Unsupported
discovery versions fail closed; authenticated pairing/sync negotiation and distinct
incompatibility presentation remain separate gates. Source checked 2026-10-22:
https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/http.py
and the matching zeroconf implementation. Offline decoder/fake tests are not
installed HA routing, TLS, lifecycle or Windows interoperability acceptance.

### Read-only connection compatibility (BACK-055)

The parent spec/home-assistant-connection-check.md owns the initial version-one
`vestahome/connection/check` exchange. Domain setup registers its HA command and
enables a constant product/version/capability descriptor only after successful
current setup; no physical board is required. Replacement setup or shutdown fences
an in-flight reply. The adapter reuses async_bind_principal with a trusted runtime
setup owner and rechecks the dedicated active administrator/token lease immediately
before sending. That owner is not a persistent coordinator/history identity.
Admin admission wraps HA async-response scheduling, not an unawaited coroutine.
Every temporary principal callback is released in finally, including on cancel.

Only `connection-check-v1` is advertised. No Library read/write, pairing or sync
readiness is implied; no content, identity, registration or protected-secret store
is opened. Existing private pairing/ledger/identity owners remain unregistered.
The pure independent response classifier shares explicit original-byte vectors
with .NET without changing imported locks. Offline principal/codec/source-order
tests pass; tests/ha/test_gateway_connection.py supplies the separate actual-HA
decorator/dispatch lane with memory-backed clients, not a live-server test. That
lane and installed TLS interoperability have not been executed in this slice.

### Unregistered Library-read boundary (BACK-055)

The parent spec/home-assistant-library-read.md owns approved content-read admission
and coherent snapshot metadata, not a complete page wire schema. LibraryReadSession
borrows the fresh principal, resolves its token-bound content registration and
captures a current CoordinatorOwner read lease. Lifecycle generation is pinned as
well as durable IDs; suspend/reactivate cannot revive an earlier session. Recheck
before work and immediately before synchronous private staging delivery. The first
page pins collection/generation; mixed pages, failures or cancellation retire the
download and preserve the previous cache. Readers must own transactional coherence,
logical validation and bounded worker cancellation/drain. This seam owns no SQL,
cache, request router or worker lifetime. SnapshotReadPage holds bounded immutable
opaque bytes only; the stamp is correlation metadata, never identity authority.
No capability, command, pairing activation, physical board access or shared write
is installed. Trusted management composition and portable page wire/correlation
remain gates before Windows cache/adoption delivery.

The host-only read_library bridge now calls LibraryService.async_gateway_read
through the existing busy gate, shielded worker and shutdown drain. Its typed
immutable requests admit category/board-summary pages and saved/original boards,
never writes or a caller-supplied method. gateway_library_reader uses ONE actual
CatalogRepository read-only transaction for logical content, collection/generation
and installed catalog ID/revision/digest. Existing validators/serializers are
reused; continuations and point fetches reject stale stamps. Legacy stores are not
migrated or silently treated as empty. Caller deadlines cancel the wait, not the
retained SQL worker; session authority is rechecked before delivery. The internal
Python handoff is not a portable response contract or a direct public response.

### Gateway principal and private authorization foundation (BACK-055)

`GatewayManagement` resolves the live installation and checks owner identity
for the management surfaces and retained reviews. A replacement, shutdown
or closed manager invalidates the old callback. Early connection descriptors
are checked before a manager exists.

Execution may refresh an access context across a display-only edit when the
authority, principal and aliases still match. Schedule and Rotation keep
their execution epoch checks so revocation followed by a new grant cannot
revive old work. Ordinary reads still require the reviewed policy revision.
The access context checks the Schedule or Publish right separately from
source visibility, target admission and commit-time checks.

`gateway_ha.py` adapts the reviewed HA 2026.10.1 callback API to
`gateway_principal.py`. Bind accepts only a server-owned ActiveConnection and a
current server-owned runtime predicate. The read-only check is its first registered
consumer; private pairing authority still needs the persistent installation gates.
Identity, transport trust and liveness
flags never come from an operation request. Current HA refresh-token lookup,
current-user lookup/object ownership, token membership, active administrator role
and dedicated long-lived token type must agree. Tokenless/preauthenticated,
normal browser and system-token connections cannot establish this binding.
No token secret is read, decoded, minted, persisted, returned or logged.

Disconnect/revocation observations attach before the asynchronous current-user
lookup, followed by another complete check. User update/removal listeners use HA's
callback decorator to retain event-loop affinity, not executor dispatch.
Notifications only invalidate; they never mutate HA's subscription/revocation
collections during traversal. The caller closes each principal in finally,
removing all owned callbacks idempotently. Missing/incompatible trusted hooks
and unexpected upstream failures deny access with constant errors.

Expiry checks use server token expiry and, conservatively, creation time plus
configured access-token lifetime. ActiveConnection does not retain independently
inspectable JWT expiry. This seam admits dedicated long-lived tokens only; it is
not an ordinary renewable OAuth session. Role/user/token/connection/installation
changes invalidate captured work; restoring a role does not revive a principal
invalidated by the user-change event.

`gateway_authorization.py` owns immutable, private, session-only registrations:
one token and client per registration, explicit scopes/board grants and monotonic
in-owner epochs. Authentication never calls approval. Approval is a trusted-host
operation, not a remotely callable method. Request client IDs only assert the
registration selected by trusted token; another token for the same administrator
inherits nothing. Receipt checks use original client/scope/board metadata from
the receipt owner, never substitute request values. Publication/scheduling are
not admitted scopes. Local defensive budgets are 256 registrations and 1024
board-grant references per registration, unrelated to Saved capacity or the
owner's 2500-row testing scale; these are not frozen sync wire limits.

Approval/unpair invalidates captured leases. Replacement/restart starts without
active grants; saved approval intent requires explicit fresh-identity resume.
Check immediately before a loop-owned
read/commit and again before private delivery, with no intervening await.
Executor/SQL precommit fencing still needs a reviewed cross-thread protocol.
Revocation after commit cannot undo it; the original receipt survives while
private late delivery is suppressed.

None of these modules is composed by setup or existing UI commands. There is no
new endpoint, pairing UI, origin/coordinator wire proof,
credential provisioning, timer, import or send. Parent preflight/specifications
remain authoritative; design-only vectors are not promoted. Explicit pairing
protocol/UI, verified origin/coordinator wire binding
and real host/worker integration must precede deployment. Foundation tests use
synthetic identity seams; `tests/ha/test_gateway_authorization.py` requires the
separate Linux HA gate for actual API/callback compatibility evidence.

Sources rechecked 2026-10-21 (documentation/source reads only):

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/websocket_api/connection.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/auth/__init__.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/auth/models.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/core.py

### Private approval intent storage and restart (BACK-055)

`gateway_approvals.py` owns the private version-one snapshot, independent from
content-sync envelopes and imported contracts. An immutable snapshot binds one
exact caller-selected HTTPS root and coordinator ID to a signed-64-bit revision
and sorted registrations (client/user/token ID, approval epoch, scopes, board
references). It never contains a token value, key, board payload or content outbox.
The conservative ASCII HTTPS-root parser is local admission, not endpoint proof,
discovery verification or a frozen cross-platform URL contract. Changing root or
coordinator cannot reinterpret the same file as another installation's approvals.
Duplicate clients/tokens/epochs, unknown/duplicate JSON fields, invalid grants,
boolean/non-integer revisions, overflow and unsupported versions fail closed.
Each approval/unpair advances the durable revision; re-pair cannot reuse its old
approval epoch. Unpair requires the exact reviewed client and epoch.

`gateway_approval_store.py` uses only an explicitly supplied absolute directory,
with no default production path and no setup composition. Construction/first read
creates nothing. A successful complete read is required before replacement.
The first explicit save exclusively creates the directory and private
`approvals.sqlite3`; a partial/foreign/corrupt/missing previously observed store
never becomes an empty successful registry. No automatic reset/migration/repair
is provided. SQLite application ID 0x56484750, schema version one and the exact
table shape are validated. One row stores the bounded JSON snapshot plus its
SHA-256 corruption digest. This is private metadata, not encrypted credentials;
the digest is not an authenticity MAC or protection against a malicious host.
POSIX first-use permissions request 0700/0600; Windows inherits directory ACLs.
HA/host backups can expose IDs/grants if they include this directory. Existing
content export does not include or activate these private approvals.
The bounded SQLite header is checked before read-write open/journal recovery;
foreign/partial headers are rejected without a SQLite connection. Header offsets
and format were checked against https://www.sqlite.org/fileformat.html on
2026-10-22. Path checks are not a sandbox against a hostile same-user filesystem
replacement between checks and the native open.

Each save uses BEGIN IMMEDIATE, validates the entire expected snapshot inside
that writer transaction, and commits the complete new generation once. Concurrent
store instances cannot both replace the same expected revision. There is no
automatic write retry or mutation replay. Failure before commit preserves an
existing complete generation; a crash during first initialization can leave a
partial file that remains explicitly unavailable. SQLite owns bounded native
DELETE-journal recovery; hot-journal process-exit tests exercise ordinary reopen.
WAL/SHM, extra objects, unsafe/reparse paths, oversized files and invalid metadata
are rejected. Local guards are a 2-MiB serialized snapshot, 16-MiB database/journal
and 250-ms SQLite lock wait, separate from all content/transport limits. These are
bounded operations, not board/item capacity caps. All disk work refuses an active
event loop. Process-crash evidence is not power-loss/filesystem durability proof.

A failed/uncertain write blocks later saves until complete read revalidation;
an exception after commit is not rollback evidence. In-process high-water checks
reject observed revision rollback, including after a read failure. This is not
cross-restart anti-rollback or protection against an administrator restoring an
older whole private store. Future full-host backup/restore and origin/coordinator
handshake admission must review stale approval reconciliation; no backup copy
automatically grants access in this slice.

`gateway_approval_host.py` owns one loop, one retained worker and synchronous
admission closure. Read revalidation and writes retire runtime grants before I/O.
Cancellation of a waiter never cancels/abandons actual worker completion or
reactivates a late approval. Explicit successful Save may finish after cancellation;
the resulting intent remains inactive. Exceptions block admission until reload.
Repeated stop calls share one 60-second deadline while the actual worker remains
owned. A completed durable state may still be recorded during shutdown without
opening admission. Caller-side identity is checked before dispatch and before a
private result; no HA object/check is accessed on the worker thread.

Only explicit resume activates a saved row after current principal/installation,
client and durable epoch checks; ordinary grant/read/delivery checks remain live.
This does not solve SQL content-operation precommit authorization: approval intent
may finish storing after revocation, but the revoked principal cannot activate it.
One approval host per installation is required; external database edits or another
process are not live revocation notifications to an already active host. Durable
approval backend availability does not authorize exposing pairing, enabling sync,
credential provisioning or scheduling. Installed HA/executor, Linux filesystem,
backup/restore and independent .NET/Python wire acceptance remain separate gates.

### Candidate pairing binding

The unregistered `gateway_pairing_binding.py` now independently implements the
parent `spec/home-assistant-pairing-candidate.md` typed binding transitions. A
confirmed root/coordinator, operation, client, challenge, canonical epoch and
local callback generation distinguish Pair/Resume/Unpair. Current invalid replies
consume that exchange; obsolete callbacks do not consume newer work. Cancellation
invalidates only local result acceptance, never a completed remote commit.
The output means matching approval metadata, not active grants or synchronization.
No request field supplies trustworthy TLS/authentication/administrator facts.

`tools/check_gateway_pairing_candidate.py` consumes an explicitly supplied
candidate file with an exact SHA-256 and bounded strict corpus. It does not copy
uncommitted files into `contracts/`, update contracts/locks/contracts.lock.json, access another
checkout at runtime or weaken committed-source import rules. Ordinary foundation
tests exercise the Python owner and checker's rejection behavior using synthetic
fixtures. The opt-in cross-repository check uses the same parent candidate vectors
as the independent .NET binding owner, not an implementation-generated oracle.
This proves only the listed typed transition agreement, not JSON wire admission,
permission-snapshot equality, coordinator identity source, live HA authorization,
durable mutation receipts, restore reconciliation or installed interoperability.

The separate `gateway_pairing_json.py` admits candidate request/review/result
inner JSON as original UTF-8 bytes, not an already parsed HA dictionary. It rejects
duplicate/unknown fields, noncanonical counters, malformed text/types and unknown
or unordered/duplicate scopes and board identities under a 160-KiB budget. Its
immutable decoded metadata and exact review comparison do not make a client
assertion into a host-approved review. Trusted review capture, current principal,
protected transport/coordinator source and retained binding/callback consumption
remain separate requirements. Empty board grants never mean all boards; both
widened and narrowed result permissions fail comparison. The parent candidate
owns exact shape/bounds and proposed semantics, not this private storage format.

`tools/check_gateway_pairing_wire.py` consumes the separate parent candidate wire
fixture by explicit path and SHA-256, with bounded edits before allocation. It
does not import/copy uncommitted fixtures or provide a runtime cross-checkout
dependency. Its common cases prove candidate decoder/review agreement, not live
grant activation, receipt reconciliation or installed interoperability.

The pairing candidate deliberately has no command/endpoint registration, setup
composition, UI, credential provisioning, content import, publication or timer.
Review/freeze with real adapters, trusted host review capture, failure/Describe/
Reconcile schemas and receipts and authenticated coordinator adapter remain
gates before exposure. Existing
principal, approval store/host and content worker boundaries are not bypassed.

### Candidate read-only reconciliation receipts (BACK-055)

`gateway_reconciliation.py` independently decodes the parent candidate lookup and
historical receipt shape under strict original UTF-8/duplicate/unknown-field and
384-KiB outer admission. Nested review/result snapshots retain the pairing
candidate's structural bounds and must match exactly. The committed registry
revision is original base plus one; Pair's epoch is that revision, whereas Unpair
echoes the removed approval epoch. Resume is not a durable mutation receipt.
Coordinator history, durable operation ID and fresh lookup challenge are distinct
from the original review/challenge and HA command ID. Unknown/expired contain no
private original snapshots and never authorize replay or grant activation.

The optional `tools/check_gateway_reconciliation.py` uses explicit source path/
SHA-256 and no sockets or imported-contract changes. Its checks prove metadata
agreement, not an atomic transaction, installed pairing or coordinator provenance.
Current ApprovalStore version one has no receipts and is not silently migrated.
The separate offline ledger described below stores approvals and original receipt
metadata atomically. Current principal checks still precede lookup and private
delivery; another token inherits nothing.

The parent reconciliation candidate owns the pinned HA storage/discovery source
investigation, fail-closed identity/history lifecycle and restore constraints.
Generic generate-on-empty storage, a public discovery UUID, a board entry or a
runtime coordinator object does not supply that authority. No production identity
adapter, ledger, mutation/Describe/failure command or setup wiring is added here.

### Offline private approval/receipt ledger (BACK-055)

`gateway_ledger.py` owns a strict version-two private snapshot: pinned protected
root/coordinator/history, monotonic storage generation, the approval registry and
one receipt or retired marker for every registry mutation revision. Pair/Unpair
must match the exact reviewed base; Unpair also requires the original principal,
epoch, scopes and board grants. Resume is not a mutation. The original review and
successful result are validated by the existing candidate pairing/receipt rules.
IDs, permissions and metadata are stored, never token values, keys or content.

`gateway_ledger_store.py` reuses the approval store's guarded paths, strict schema,
off-loop I/O, complete expected-generation CAS, bounded DELETE journal, digest and
uncertain-write reload behavior. Its distinct application ID is 0x5648474C,
SQLite schema version three, document version two and filename `ledger.sqlite3`. Explicit first use
requires a separate directory. It never opens/migrates an approval-v1 directory
or fabricates receipts from existing approvals. A single transaction stores both
the changed registry and complete receipt, and clears the exact retained review
when that receipt approves Unpair. Pending review and denied originals use
typed rows in this ledger. Rejection writes the original denial and clears
the matching pending review in one transaction. On restart, the review is
rebuilt from typed request fields and the exact saved approval revision.
No JSON review or denial files are read or written. Denials have a 4,096-row
fail-closed budget.

Registry revision advances only for Pair/Unpair; storage generation also advances
for explicit offline receipt retirement. No timer expires or deletes records.
Retirement removes both snapshots but permanently retains original operation ID,
user/token IDs, client and committed revision. All used IDs are rejected for new
mutations, including identical retries and foreign-principal reuse. The local
budget is 1,024 total receipts/markers and 2 MiB serialized JSON; reaching either
denies without pruning or reuse. These are offline safety limits, not a deployed
product capacity/retention policy. The parent candidate owns the pending BRAD
production retention/capacity review. Digests do not authenticate a malicious host.

`gateway_ledger_host.py` retains one worker through waiter cancellation and checks
fresh principal ownership plus a trusted installation/coordinator/history predicate
before dispatch and before private delivery. It never activates grants or exposes
Resume. Read-only lookup reloads the complete store and filters by the exact
original user/token/client, including after Unpair removes its registration.
Unknown/expired omit original snapshots; a foreign principal cannot discover
receipt existence. Invalid current authority, changed history or unavailable/
corrupt state is failure, never unknown. A commit after cancellation/revocation
can remain durable without a private reply or permission activation. Read is
required after uncertain failures; no write retry is automatic. Shutdown closes
admission before awaiting retained work and shares one bounded drain deadline.

This host is not installed and must not run beside an active ApprovalHost. No
setup/command/UI/sync wiring is added. Installed coordinator/history ownership and
independent checkpoint advancement, runtime grant retirement, worker-side
current-authority/precommit fencing, enclosing mutation/Describe/failure schemas,
production retention and installed Linux/HA acceptance remain gates. Process-exit
tests do not prove power-loss durability or whole-host rollback detection.

### Offline persistent coordinator/history owner (BACK-055)

`gateway_identity.py` defines integration-owned metadata separately from discovery,
board/config-entry IDs or client assertions. `gateway_identity_store.py` persists
it only on explicit first use in a new absolute directory: schema/document version
one, application ID 0x56484749, `identity.sqlite3`. It reuses guarded off-loop SQLite
transactions, strict schema/digest checks and bounded recovery from the existing
approval store; identity JSON is additionally limited to 4 KiB. Reads create
nothing. Missing first use returns no identity; partial/corrupt/foreign/missing
observed stores fail closed without regeneration, repair, rebinding or migration.
Explicit initialization generates independent server coordinator/history IDs;
exclusive first-use directory reservation prevents concurrent overwrite.

The coordinator is stable. Explicit reviewed history rotation preserves it and
advances identity revision in a complete expected-generation transaction. Rotation
does not touch or rebind the old ledger, grants, receipts or content. An old-history
ledger remains unavailable under the new identity. Store high-water checks reject
observed revision rollback; restart alone is not anti-rollback evidence.

`ExpectedCheckpoint` is a strict immutable trusted input from an independent owner,
not a document automatically loaded with the same backup or accepted from request
JSON. It pins the complete identity (including protected root/revision), exact
ledger generation and SHA-256 of the canonical ledger snapshot. Exact comparison
detects both older snapshots and same-generation replacement relative to that
expectation. Capturing a checkpoint is a trusted review seam, not proof that a
restored store is current. The digest is neither a signature nor a trusted source.

`gateway_identity_owner.py` owns one event loop and retains dispatched I/O through
cancellation. In-process installation-token and metadata/ledger path ownership
is exclusively reserved until actual work drains, including after stop/cancel.
Construction, discovery,
management reads, initialization and ordinary restart never admit a coordinator.
Explicit activation must load/validate both stores and match the independently
supplied checkpoint. Initial creation requires absence of both stored identity
and independent expectation; a known installation with deleted local files cannot
be silently initialized again. Missing/invalid/failing expected-checkpoint input
is unavailable, not successful empty state. The trusted management read reports
metadata/absence without activation and suspends admission.

The loop-owned `validated_identity` getter and `is_current` predicate expose only
currently validated metadata to a future trusted adapter, not an authenticated
Describe response. A changed/lost checkpoint retires admission; restoring the old
callback value does not reactivate it. Suspension closes admission synchronously
before restore/reset/maintenance I/O. Rotation requires the exact reviewed current
identity and stays inactive until new independent reconciliation. Cancelled or
obsolete activation never activates on late worker completion. Shutdown closes
admission before its shared bounded drain and keeps path ownership until actual
completion.

This owner remains unregistered and has no production paths, HA setup/Describe
command, runtime grants, endpoint or sync wiring. The separate host-only
checkpoint persistence and trusted-review components below supply explicit
management seams, not installed adapters. The
read-only ledger predicate seam is tested; **do not compose mutable LedgerHost
operations with it** until independent checkpoint advancement, lost-commit
reconciliation and current-authority/precommit fences are implemented together.
External database edits are not live notifications; maintenance must stop/suspend
the one host. In-process path ownership is not a multi-process/host lock or a
sandbox against hostile same-user filesystem replacement. A copied whole host
including its supposed independent expectation cannot detect its own rollback.
Installed lifecycle, independent checkpoint ownership, restore orchestration and
production retention/transport/auth acceptance remain separate gates.

### Explicit checkpoint persistence and trusted management review (BACK-055)

`CheckpointStore` reuses the private off-loop SQLite/CAS container with a distinct
application ID and `checkpoint.sqlite3` file; it does not migrate identity,
approval or ledger files. Its absolute directory is explicitly supplied and
cannot equal, contain or be contained by the identity/ledger directories.
The required trusted `first_use` decision is not derived from missing files.
Known installations reject missing, partial, foreign or corrupt state, including
after restart. A separate directory alone is not independent backup history.

Private checkpoint record v1 contains version, protected root, coordinator,
management revision and an optional exact ExpectedCheckpoint. The latter embeds
the complete CoordinatorIdentity, ledger generation and canonical digest. The
strict 8-KiB JSON document rejects duplicate/unknown fields, boolean counters,
noncanonical identity metadata and invalid digests. A missing first-use read
creates nothing. First confirmation permits only identity revision one and an
empty-generation ledger; subsequent confirmations require the identical identity
and exactly the next ledger generation. Same-generation replacements, rollback,
skipped generations and changed histories require separate management, not this
advance operation. SQLite compares the complete expected record before saving.

`CheckpointHost` loads the provider through the retained executor and exposes a
synchronous expectation only after a successful complete read. Unknown or failed
reads are unavailable, never fresh absence. Every read/write retires coordinator
admission before I/O; loading, confirmation and restart never activate it. Only
the exact one-shot host review object can confirm a checkpoint. Cancellation
keeps actual writes owned, suppresses late publication and requires a reread;
a lost commit is not replayed or described as rolled back. Stop fences first,
drains work and retains exclusive in-process path ownership until completion.

`PairingReviewOwner` captures an explicit trusted host decision under a current
coordinator-generation lease and live dedicated principal. Its independently
approved scopes/boards must exactly match the request. The complete immutable
ledger must match the independently retained checkpoint; pure proposed-ledger
validation rejects stale bases and duplicate operation IDs without writing.
The one-shot snapshot binds root/identity/history, outer operation/client/
challenge, exact inner permissions/base/epoch, principal user/token IDs and both
expected/proposed ledgers. A copied review or matching review ID is not approval.
Changed checkpoint, principal revocation, suspension/reactivation or retargeted
metadata prevents consumption. Consumption returns a private host snapshot only:
it does not persist the proposed ledger, activate a grant or emit a response.

No network decoder, setup hook or frontend can self-approve through these
host-only components. The version-one CheckpointHost and legacy LedgerHost must
not be composed as a mutable transaction using the read-only CoordinatorOwner
predicate. The guarded composition below owns that separate protocol. Production
placement/independence, restore management, HA command dispatch and approval UI
remain BACK-055 gates. A whole-host copy including the checkpoint still cannot
prove its own freshness. No imported contract/lock or wire schema is changed.

### Guarded pairing commits and uncertain-result recovery (BACK-055)

`gateway_commit_checkpoint.py` defines a distinct private format, not a silent
extension/migration of CheckpointRecord. `CommitCheckpointStore` uses application
ID 0x56484747, SQLite schema one, `guarded-checkpoint.sqlite3`, and exact bounded
JSON version one containing root/coordinator/revision, confirmed checkpoint and
optional pending successor. The checkpoint representation contains the complete
identity, ledger generation and canonical SHA-256 digest. Both digests include
the ledger's complete original user/token-ID/review/result receipt metadata;
there are no token values, board content or executable mutation payloads here.
The inherited private-file, schema, corruption, CAS and high-water guards apply.
First use remains a mandatory independently trusted decision, not file absence.
An existing version-one checkpoint directory is rejected without conversion or
overwrite. Production migration/placement is not provided by this seam.

`GuardedLedgerHost` replaces, rather than runs beside, the legacy checkpoint and
ledger hosts for its paths. The coordinator's trusted expectation callback must
use this host's `expected`. It exposes an expectation only after complete I/O
and only with no pending intent. An exact one-shot initial review can seed only
identity revision one/ledger generation zero. Commit consumes the original
PairingReviewOwner decision while its read lease is current, retires coordinator
reads and all runtime grants synchronously, then captures the stopped generation.
The injected retirement callback must retire the actual runtime registry; a
new registry/resume requires separate explicit trusted composition.

One retained worker performs this protocol without automatic retry:

1. CAS the independent checkpoint to a prepared record containing its exact
   confirmed hash and exactly-next-generation proposed hash.
2. Hold the checkpoint's BEGIN IMMEDIATE writer transaction while reading the
   real identity/ledger and requiring the confirmed hash. Under that lock, save
   the one reviewed ledger change with its original receipt in one ledger CAS.
3. Observe the exact resulting identity/ledger and settle the checkpoint to the
   pending hash. Only a current principal/stopped-generation check permits the
   private original result to return. No grant or coordinator is activated.

The files are NOT one atomic transaction. A lost preparation reply prevents
ledger dispatch. A lost ledger/final-checkpoint reply leaves state unavailable
until explicit recovery. Recovery holds the same checkpoint writer lock before
observing the identity/ledger, and settles only the exact prepared successor
hash. Observing the old confirmed hash cannot prove absence of commit rather
than a stale restore: that case remains pending/unavailable for explicit trusted
management, including new-history/approval review, not automatic rollback or
retry. This also applies to a lost preparation reply even if no ledger work was
dispatched. Recovery never calls ledger save, reconstructs approval, retries a mutation,
returns a private receipt or activates authority. The writer lock plus full CAS
prevents a cooperating second store/process from settling an intent as aborted
while the first can still commit it. Missing/corrupt/foreign state or any other
hash stays unavailable and is preserved for explicit management. A failed first
native ledger initialization may leave a partial file; it is deliberately not
deleted or interpreted as an empty ledger during recovery.

Immediately after the ledger's SQL CAS/update and before SQLite COMMIT,
`CommitFence` schedules a bounded fresh principal/installation/stopped-generation
check on the owning event loop. No HA APIs run on workers. The worker waits at
most 30 seconds, further bounded by conservatively sampled principal expiry;
loop rechecks can only shorten that monotonic deadline. Principal revocation,
disconnect/user invalidation, coordinator suspend/stop and host cancellation/stop
retire attached memory permits. The one-use memory claim is the authorization
linearization boundary: retirement before claim denies COMMIT; after claim a
commit may already be inevitable and cannot be undone by later revocation.
The lock protects only memory and is never held across callbacks, waits or disk
I/O. The event loop never blocks on SQLite. Late revocation/cancellation suppresses
private delivery even when durable commit has completed.

Cancellation retains the actual worker and exclusive in-process checkpoint-path
owner until completion. Stop fences first and shares one 60-second drain deadline;
timeout does not abandon work or release its path. Read, recovery, restart and
successful commit leave runtime grants inactive. This protocol serializes
cooperating writers, not malicious file replacement, external live revocation or
whole-host rollback. Production checkpoint restore independence, first-use/
migration management, trusted approval UI, actual HA dispatch/Resume and installed
TLS/lifecycle acceptance remain separate gates. Content-operation SQL authorization
is not implemented by the pairing-ledger fence.

Closed-store restore regressions copy the complete temporary identity, ledger
and checkpoint directories only after their retained owners stop. Fresh owners
must load the checkpoint and explicitly activate the coordinator; retained Unpair
receipts and exact store bytes survive, while runtime grants remain inactive.
A settled checkpoint restored independently of the latest ledger, or a stale
ledger restored against the latest settled checkpoint, fails exact activation
without rewriting either store. Missing known checkpoint state fails rather than
being inferred as first use. These are isolated fresh-owner/closed-folder tests,
not physical power loss, an installed restore service, a live SQLite backup API
or evidence that production backups preserve an independent checkpoint history.

### Connection-bound session dispatch (BACK-055)

`GatewaySessions` composes the guarded ledger, live dedicated principals and
current coordinator-generation leases for Describe, original-receipt lookup and
explicit Resume. Trusted composition must wire its synchronous `retire` into
GuardedLedgerHost's actual runtime-grant retirement callback before I/O. It owns
the replaceable PairingAuthority and maps a resumed token to the exact principal
object/connection and captured coordinator lease. A newly bound connection using
the same token inherits nothing: explicit Resume replaces only its matching
session. Closing an older connection cannot remove the replacement's grant.
Other clients' existing grant leases conservatively expire when the registry
generation changes; fresh admission of their unchanged current sessions remains
possible. Suspend/reactivate never revives an old session lease.

The dedicated client WebSocket logs one warning when it rejects a validated
saved Resume request. Fixed reason codes distinguish computer access,
installation context, approval ownership, epoch, grants, revision and session
activation failures. It sends the existing wire status and logs no request
values or exception text. Successful Resume and unrelated commands stay quiet
in this diagnostic.

`GuardedLedgerHost.snapshot` is an internal retained, read-only ledger handoff,
not a public full-ledger response. It validates the complete actual identity and
ledger against the pinned independent checkpoint and checks the principal and
coordinator generation before delivery. The read does not retire a valid current
coordinator. Failure/cancellation retires admission and actual dispatched I/O
remains owned; no late snapshot activates a grant. It uses the same busy/path/
shutdown owner as guarded writes, not a second ledger executor.
Its already validated checkpoint remains visible during read-only I/O so other
clients' lease checks do not retire valid authority by observation. A competing
write is rejected before consuming its review; mutation/management I/O still
clears the expectation before dispatch.

Describe serializes only the current validated server coordinator/history and
exact client/challenge correlation. It cannot initialize identity or activate
permissions. Receipt lookup requires exact current coordinator/history and
filters the observed ledger by original user/token/client/operation. A foreign
lookup is indistinguishable from an unknown operation; unavailable/corrupt/stale
authority is failure, not unknown. Original receipts remain queryable after
Unpair without resuming the removed grant. Outputs are encoded back through the
existing strict candidate readers before returning bounded bytes.

Resume receives the separately confirmed complete CoordinatorIdentity as a
trusted host argument and requires exact equality, including root/history/
identity revision, with the current lease. The inner request alone has no
history field and cannot supply that proof; an automatic Describe echo must not
populate it. The candidate client adapter below now carries explicit history and
identity revision; Windows confirmation/framing and installed acceptance remain
gates. The actual current ledger row
must exactly match principal user/token, asserted client, epoch, scopes and board
grants. The request's canonical base is at least its epoch (existing inner
admission) and cannot exceed the current approval revision; unrelated later
approval revisions need not change that row's epoch. Resume neither mutates the
ledger nor repairs/widens a registration. Only this explicit successful path
activates a connection-bound runtime grant.

`GatewayClientConnection` retains one server-bound HaPrincipal for an actual
authenticated socket, serializes dispatch, and rejects Pair/Unpair submissions
instead of interpreting them as approval. Its factory takes the existing trusted
bind/current-owner seams, not JSON identity facts. Do not bind/close a temporary
principal for each command or let another socket borrow one. The future HA host
must retain/close this owner through socket shutdown, perform cleanup outside HA
notification traversal, and recheck before synchronous private send. All cleanup
is loop-owned. No command name, endpoint, capability, management UI, production
path, setup registration or automatic Resume is installed by these controller
components. The separate management adapter/panel below now supplies the browser
surface, still unavailable by default. The candidate client adapter below adds
registration without a default provider; production checkpoint/restore and
cross-platform framing acceptance remain required before activation.

### Independent browser review and management adapter (BACK-055)

`HaReviewer` is distinct from the dedicated-client HaPrincipal. It accepts only
HA's normal browser refresh-token type and reuses the server connection/auth/user/
membership/admin/revocation checks. Long-lived, system and tokenless clients
cannot review; GatewaySessions also rejects reviewer principals as client grants.
Normal refresh tokens can predate renewed access tokens. Review checks therefore
use the established HA socket/token lifetime and refresh-token expire_at, not
refresh creation time plus one access-token lifetime. ActiveConnection exposes
no independently inspectable current JWT expiry; no JWT/credential is obtained
or decoded and no JWT-freshness/TLS proof is claimed. Normal token type is not
proof of a browser user agent or human presence; HA administrators remain trusted
platform authority, not sandboxed by this integration. The browser's protected,
trusted hosting and actual HA acceptance remain installation requirements.
Sources checked 2026-10-24 (official 2026.10.1 baseline):
https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/websocket_api/connection.py
and https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/auth/models.py.

`GatewayManagement` stages one strict original Pair/Unpair candidate envelope
under the exact live client/coordinator lease, for at most 120 monotonic seconds.
Staging is a trusted adapter seam, not approval; the client command below can
submit assertions into this seam but cannot consume a review or commit them.
The independent normal administrator browser supplies its explicitly approved
permissions, then captures the existing PairingReviewOwner snapshot after a
retained exact ledger read. A second Approve checks that original request,
captured review, exact reviewer object and one-shot confirmation. IDs are only
correlation; another browser/request cannot transfer them as authority. Successful
commit writes the original client's user/token/review/result, never the browser's
identity as grant owner, and activates no client/coordinator. The original client
must use separately authorized receipt lookup/Resume through its retained adapter.

GuardedLedgerHost's optional trusted reviewer boundary checks both client and
reviewer before consumption, at the worker-to-loop precommit check and before
private delivery. Both attach retirement signals to the same one-use permit;
the deadline can only shorten to the earlier principal bound. Reviewer revocation
before claim denies COMMIT. After claim a durable original receipt can survive,
but no late private success is sent. Unknown/failed/cancelled approval is marked
uncertain and cannot be approved/rejected/replayed through the management API.
Existing checkpoint recovery, explicit activation and original receipt lookup
remain necessary; this panel does not implement destructive repair/history reset.

Domain setup registers the administrator-only `vestahome/gateway/manage` command
with require_admin outside async_response. This private browser command is not
the .NET candidate client command family and does not freeze its wire framing.
It accepts exact fields for status, review, approve and reject; permissions are
bounded sorted unique arrays, with no raw exception/schema interpolation. The
provider key has no default owner: without explicitly configured GatewayManagement
the only status is constant unavailable and mutations fail. Setup opens no
gateway store, chooses no paths and advertises no new pairing capability.

One browser lease per actual HA connection retains its normal principal across
review and approval. At most eight management browsers are owned concurrently.
Disconnect marks it inactive immediately and schedules cleanup after HA's
subscription traversal; private late replies are suppressed. Token/user callbacks
retain loop affinity through gateway_ha. Setup replacement and HA stop retire the
provider/browsers/runtime sessions/coordinator synchronously; old actual guarded
I/O is still retained by its original host and must drain before path reuse.
The optional trusted application composition below owns that host's async stop/drain.
The product Settings panel is the sole frontend implementation, including local
synthetic review/tests. UI details live in SETTINGS.md. Retained Windows Resume
composition, normal-browser isolated HA acceptance, rendered UI checks,
first-use preparation/review and installed acceptance remain gates before release.

### Trusted application configuration and runtime (BACK-054/055)

`gateway_runtime.py` composes only already prepared existing stores when trusted
local `vestahome.gateway` configuration explicitly supplies `enabled:true`, a
protected HTTPS `origin` and an absolute `checkpoint_directory`. The checkpoint
must lie outside HA's configuration tree and must not contain that tree. Fixed
identity/ledger paths are `<configuration>/vestahome/gateway/identity` and `ledger`.
Missing/disabled configuration opens no gateway files. Validation is exact and
payload-free, independent of ordinary board setup; no request/header/discovery
response supplies origin, path, checkpoint, actor or token authority.

The retained executor admits existing identity, ledger and guarded checkpoint with
first use forbidden. Identity/ledger hashes must match the confirmed checkpoint
or its pending successor. Pending state is never recovered automatically. Stores
are never initialized, migrated, reseeded or repaired. Worker-level plain-file,
schema, reparse and distinct-path checks remain mandatory. External placement
does not prove physical backup independence or freshness against administrator
rollback of all independent evidence.
Gateway identity/ledger directories are not Library content-backup participants;
restoring content alone never provisions gateway authority. Local configuration
applies at domain setup/startup, without a new YAML reload service or UI editor.

One owned runtime composes CoordinatorOwner, GuardedLedgerHost, GatewaySessions
and GatewayManagement, installing real grant retirement before I/O. It publishes
only a suspended manager: browser checkpoint activation and client Resume remain
explicit. The gateway answers retired v1 adoption probes with a bounded refusal.
Reload/invalid change
retires old browsers/clients/grants/coordinator immediately, then drains workers
before opening replacement paths. Failed partial construction releases its path
owners; cancelled setup or replacement cannot revive a late provider. One stop
observer retains actual cleanup across public cancellation/deadline expiry. Board
entries do not own this runtime. Existing UI first-use/recovery and installed
runtime acceptance remain gates; the owner-deferred Linux harness is not resumed.

HA 2026.10.1 component config/setup handling was reviewed on 2026-10-27:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/setup.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/config.py

### First-use provisioning backend (BACK-054/055)

`gateway_provisioning_control.py` exposes only exact status/review/confirm/reconcile
actions to a freshly bound normal-browser administrator. Local runtime configuration
supplies canonical paths and protected origin; requests supply no path, actor,
credential, identity or checkpoint authority. Review requires explicit new-installation
and independent-checkpoint assertions, reads only and creates a 30-second one-use
confirmation bound to the same connection/user/token and unchanged target context.

The retained Library worker admits a wholly absent gateway/checkpoint namespace,
claims its fenced permit and commits a typed row in private `provisioning.sqlite3`
before creating the identity, empty ledger, and independent checkpoint. Managed
and reviewed setup share this schema-1 SQLite journal and require Library
schema 24 (optimized). The retired JSON journals are refused without rewriting.
The same row is marked complete in SQLite only after all participants validate.
Once claimed, creation may
finish despite a lost/cancelled request; private success is suppressed and the
original can be explicitly queried. No authority, client grant, Resume or adoption
capability is activated.

Partial/foreign/restored state blocks new first use. Completion recovery can only
seal a complete unchanged empty original set, never create missing participants.
Journaled roots require a valid matching completion before runtime admission.
Independently prepared roots still require a complete matching identity, ledger
and checkpoint. Reconfiguration and stop
retire reviews/permits and await actual provisioning before path reuse. The
binding fingerprint detects mismatched paths, origin or collection, and assumes
the host and its private files remain trusted.
The owner has deferred UX; this backend adds no frontend or installed acceptance.

### Explicit checkpoint inspection, recovery and activation (BACK-055)

CheckpointManagement belongs to the configured GatewayManagement owner and
exposes no constructor for production paths/provider, first use, seed, migration,
history reset or trust-on-restore. The existing browser-only command admits exact
additional actions: checkpoint-inspect (no fields), checkpoint-review (operation)
and checkpoint-confirm (operation, confirmation). Only recover/activate operations
are admitted. The client command has no access to these actions. No request can
supply an expected digest, identity, path or authoritative checkpoint.

Inspection is an explicit maintenance action, not opening Settings or Refresh:
GuardedLedgerHost.read retires coordinator admission/runtime grants before reading
the independent checkpoint. It creates no state. The response contains only the
cached record's root/coordinator/history/identity revision, checkpoint revision,
confirmed ledger generation/hash and optional prepared successor generation/hash.
These are review metadata, not observed approval/content data or grants. An
unseeded record cannot be recovered or activated by this interface.

After explicit consent, Review pins that exact host record/generation, stopped
coordinator generation, uncertain pairing marker, operation, reviewer object and
one-use confirmation for 120 monotonic seconds. Another browser or a later
read/suspend/activation cannot borrow the confirmation. Pairing review/commit and
maintenance cannot interleave; busy work is rejected rather than queued.
Confirm consumes the review before awaiting work. Lost/failed/cancelled outcomes
require fresh inspection/review, not replay or automatic repair.

Recovery reuses the guarded host's exact-successor observation under the checkpoint
writer lock. The old hash under prepared uncertainty remains blocked, including
after restore. No approval write or receipt replay occurs. Browser recovery adds
a reviewer deadline/revocation/precommit fence immediately before checkpoint SQL
COMMIT, including coordinator/host retirement. Revocation before claim denies
settlement; a later revocation may leave durable settlement but suppresses private
success and marker resolution. Actual dispatched work remains retained/drained.
An in-memory uncertain pairing marker closes only if the recovered checkpoint
exactly equals its known original proposed ledger hash. This neither reissues a
private client result nor changes the durable original receipt. Other/old outcomes
remain uncertain and preserved, never discarded as an absent commit.

Recovery never activates the coordinator. A new explicit inspection/review is
required before Activate. Activate revalidates identity/ledger against the exact
independent checkpoint, with current reviewer checks before work and private
delivery. Cancellation/late invalidation synchronously retires any newly activated
admission before another loop turn. Activation creates no runtime client grants:
each freshly authenticated client still needs explicit exact Resume. Replacement/
stop invalidates reviews and fences late results; production composition must
drain original host/coordinator I/O before path reuse. Actual HA/WSS, rendered
minimum/maximized/theme acceptance and production checkpoint independence remain
separate installation gates.

### Retained candidate client command (BACK-055)

The parent's spec/home-assistant-client-command-candidate.md owns the exact
candidate carrier and Resume history envelope. Setup registers the admin-only
`vestahome/gateway/client` alongside management, without constructing a provider,
path, checkpoint or capability. Its payload/result are original inner JSON
strings, compatible with the existing opaque Windows carrier. Independent typed
Windows Resume construction/decoding now compares the same candidate metadata;
it is not installed application composition or a frozen deployed API.
Dedicated HaPrincipal binding is retained per
actual socket; normal reviewer tokens cannot bind as clients. Eight client owners
per provider and one admitted request per owner bound resource use; overlapping
binding/dispatch fails busy rather than queuing. Subscription cleanup runs after
HA disconnect traversal. Cancellation, stop/replacement and invalid authority
close admission/owners and suppress private late replies, without abandoning the
guarded host's actual retained worker. Production shutdown must still drain it.

Describe and original-principal receipt queries dispatch through GatewaySessions.
Pair/Unpair only stage the exact original mutation bytes for independent browser
review. Admission returns the correlated existing `uncertain` failure, not a
success, grant, durable pending receipt or permission to retry. The future client
application must preserve its immutable intent and explicitly reconcile after
review and checkpoint activation. Repeated submissions cannot queue or commit.
The panel does not automatically poll, approve, activate or repair a request.

Bare Resume is rejected. The explicit resume-request/result wrapper binds the
saved coordinator/history and canonical positive identityRevision plus the exact
nested Resume request/result. This revision is installation identity metadata,
not registry revision. Server origin comes only from trusted configured state;
asserted identity must exactly match the validated current lease and durable
principal/client/epoch/permissions. Body assertions do not prove client human
confirmation: saved-root confirmation, independent first-pair review and typed
client acceptance remain Windows application responsibilities. No Describe reply
automatically populates saved context. Resume mutates no durable row.

The adapter rejects duplicate inner members (including escaped/nested duplicates),
unknown fields, malformed scalars, invalid Unicode and over-budget UTF-8 before
dispatch. Results are serialized through strict readers; outer errors contain
only fixed text, never schema/private input or exception details. No production
provider, implicit migration, Library endpoint, credential provisioning or installed
HA/WSS acceptance is supplied by registration.

The independent pure matches_resume helper compares the exact decoded request
and result, including history/identity revision, correlation, epoch/base/review
and complete scopes/boards. It deliberately consumes no callback or grant.
The explicit tools/check_gateway_resume_frame.py checker uses the parent's shared
home-assistant-resume-frame-v1.json by caller-supplied path and exact SHA-256.
It bounds fixture bytes/case counts/merge depth and rejects invalid expected
results/identities; it changes no imported contract/lock or runtime dependency.
The Windows Gateway suite consumes the same candidate, with separate malformed
bytes/duplicates and original-budget regressions. Retained Windows Resume
adoption and actual HA/protected transport remain application/installation gates.

The Windows parent now also supplies a retained explicit Resume owner and
credential-store-backed application adapter without changing this server framing.
The WPF connection service retires/drains its borrowed lease before replacement
Save/shutdown; it supplies no startup/Save auto-Resume or first-pair metadata.
The lease proves only known local context/currentness. It cannot observe HA token/
role changes without a command and does not replace GatewaySessions' fresh server
principal/registration checks. It exposes no generic mutation or Library endpoint.
Explicit WPF controls, coherent read-session/stamp composition and actual HA/WSS
acceptance remain separate gates. No Python runtime or imported lock changes.

### Offline candidate exchange envelopes (BACK-055)

`gateway_exchange.py` independently admits the parent's candidate Describe,
Pair/Unpair submission/result and bounded failure shapes. Original UTF-8,
duplicate/unknown-field rejection, exact kind-dependent fields, ID/counter bounds
and the 384-KiB enclosing budget retain the existing pairing/receipt semantics.
Resume cannot become a durable mutation. A failure contains constant code and
correlation only, never private review/grant metadata or automatic-retry advice.
Describe equality establishes correlation, not installation trust or readiness.

Mutation comparison requires the retained outer history/operation ID and exact
inner request, independent review and original result. Actual host review must
capture that entire outer intent; an inner review ID cannot authorize a new
operation wrapper. No decoder creates host approval, writes an intent/ledger,
consumes callbacks, checks current authority or activates a grant. This module
has no HA setup, command registration, emitter, production path or transport.
Mutable checkpoint/commit orchestration and installed adapters remain gated.

`tools/check_gateway_exchange.py` consumes an explicit path and SHA-256 candidate
corpus without importing contracts or accessing sockets. Ordinary isolated tests
exercise byte admission, malformed inputs, exact negative comparisons and checker
boundaries. These are offline contract checks, not installed pairing/sync proof.

### Existing product owners

Settings Categories uses the existing LibraryPanel's client, naming metadata,
busy admission and retained receipt owner. Its rows/dialog are presentation, not
another category model or store. SettingsInformation reads only allowlisted
session fields and Library status, never private board payloads or files. About
uses authenticated WPF literals/links and generated HA manifest metadata.
SETTINGS.md owns these boundaries; no new HA command or sync schema is introduced.

`board_settings_host.py` owns one loop-bound, retained executor operation for
`board_settings_store.py`'s strict private atomic metadata document, separate
from Library/content stores and credentials. The pure domain validates complete
drafts/revisions; the admin WebSocket adapter rechecks connection/user/owner/
membership at dispatch and before replies. The same product owners back the
synthetic review. `BOARD_SETTINGS.md` owns file, cancellation, uncertain-save,
identity and backup boundaries; this is not a content-sync schema or native
configuration-flow credential editor.

Application presentation preferences are browser-profile-local scalars owned by
frontend/presentation-settings.js and SettingsPanel's explicit draft/Save/Cancel
surface. Version-two admission adds the boolean flap toggle and WPF's 1–5 speed;
bounded version-one conversion is read-only until Save. No board identities,
content, keys, endpoint or sync record enters this store. The retained legacy
finish is only a compatibility fallback, not a shared board preference. The
frontend's pure application preview wrapper applies the WPF visual cadence and
flap toggle for both explicit preview and virtual Current; portable planner
defaults/test-vector semantics and physical send options remain unchanged.
Settings application cancels old visual owners and restores committed preferences
if rendering fails, never reporting/persisting an unapplied value. FRONTEND.md
owns presentation and evidence limits. Repository Issues track remaining Settings gaps.

The desktop manage-panel.js is a presentation-only modal host for the existing
HistoryPanel and SchedulePanel. Their native child dialogs retain command,
receipt, generation/session and confirmation owners, and are closed on tab
switch/host dismissal. dialog-chrome.js shares only the title/X presentation and
delegates cancellation to the original panel control. Neither module replaces
store/wire/runtime owners, introduces synchronization, or grants publication.
Installed and synthetic review hosts use the identical components; FRONTEND.md
owns the observable interaction details.

At shutdown, LibraryHost synchronously fences external service admission and
schedule dispatch before its first wait. Only the captured scheduler tasks may
settle their already-admitted claims/receipts. A single retained drain waits for
those owners before the SQL service closes. The public stop call has one shared
60-second deadline; timeout or caller cancellation never cancels SQL or discards
the owner. Late completion still closes the service. Separate requests cannot
reuse the internal task-scoped drain permission.

[Content Backup](CONTENT_BACKUP.md) owns coherent exports and offline
verification. LibraryService retains all DELETE-mode snapshots through native
copies, admission, and sealing. Fresh startup initializes the registered stores
in the configured installation directory. The older pair-backup description
below records its original scope.

The deferred bounded starter Templates implementation uses domain/template_presets.py and
the existing formatter, with no source editor or external retrieval. Library SQLite
owns the opt-in metadata, state and original receipts. The retained Library worker
checks the browser lease again before commit. template_websocket.py uses
the same administrator/lease/lifecycle boundary; template-client.js and
template-panel.js are retained but not constructed by the active Library UI.
The Templates tab and mixed-template Deleted selection are hidden. See TEMPLATE_PRESETS.md
for first use, receipts, recovery and parameter transfer fences. No store is
created merely by browsing.

The Library owner in `connected_mixed_recovery.py` stages exact mixed
Board and Template recovery in one Library SQLite transaction, using
the role-bound Library mutation and receipt owners. The admin Templates
command routes strict mixed prepare/execute/reconcile descriptors through the
retained worker and authenticated browser lease. The synthetic review uses the
same dispatcher. Production Deleted
retains exact board/template recovery owners and a Cancel-first review for the
deferred template feature. The active Deleted UI also has a separate rotation
category section: metadata selection and bounded carousel previews use the
existing rotation restore/purge writer and original receipts, independently of
the editable draft. These are sequential captured-item operations, not the mixed
board/template transaction. Uncertain outcomes stop remaining operations and
block new mutations until original-token reconciliation. See
MIXED_LIBRARY_RECOVERY.md for admission, backup limits and remaining gates.

The local review uses the product workspace, LibraryPanel and LibraryClient
unchanged, not a separate Library interface/model. frontend/library-layout.js
owns viewport-bounded stable geometry,
130–360px category width with keyboard/pointer-capture cleanup, and
Graphics preview placement, not content storage or HA commands. A versioned
browser-local scalar width preference survives component/page recreation on the
same origin/profile, not across browsers or HA users/devices. No content or keys
enter browser storage. Reads/writes fail safely to session-only sizing; automatic
viewport clamps do not replace the preference. ResizeObserver ownership ends on
dialog close or navigation outside Graphics/Deleted and resumes on admission.
Add category uses the
product's validated operation through its compact modal and retains worker
receipts and original-request reconciliation. No database schema
or HA configuration preference is added. FRONTEND.md owns interaction detail.
Repository Issues track remaining parity and installed acceptance.

Library item metadata paging now supports a read-only `backwards` boolean with
an existing scoped keyset cursor, and adds `previous_cursor` alongside
`next_cursor`. Reverse queries read at most limit+1 bounded metadata rows in the
inverse rank/identity order, then return display order. Both anchors retain the
collection/query/generation fence, including catalog user-only projection. No
cursor with `backwards=true` means one bounded tail page, not a cursor scan.
Graphics Home/End uses a first/tail query only when its endpoint is outside the
current page, and rejects a generation change before admitting the result.
No
schema, migration, write, OFFSET scan, browser page history or payload cache is
introduced. Graphics crosses one 32-summary page per boundary action and still
loads at most four thumbnail payloads with its final generation probe. The same
production wire/repositories serve installed HA and isolated local review; no
preview-only navigation path exists.

tools/frontend_review.py creates one disposable current-schema Library on a
serialized worker via tools/review_library.py. The production installation
selector admits the release Color Field catalog, and the authenticated connected
browser adapter dispatches Library and role commands for both review modes.
Standalone review uses native virtual Current, History and Schedule. The
`--shared-targets` option adds fake shared physical I/O and peer fixtures.
A strict loopback
Host/Origin check, random per-server page capability, JSON/body bounds and no
request logging isolate the fixture HTTP transport. It admits explicit product
Library/Templates/History/scheduling commands and one synthetic virtual target,
has no waiting SQL queue, imports no HA host and never discovers keys,
configuration or production paths. A browser refresh retains this test store;
server shutdown drains it and removes its owned temporary directory.

frontend/library-review.js is now only the loopback transport bridge. It refuses
remote/HA origins and missing fixture capabilities before fetch; the normal
product LibraryClient still owns codec/receipt/session validation. Current,
targets and Publish remain explicit synthetic host fixtures; installed HA auth,
WebSocket lifecycle, physical I/O and restart durability are not proved. The
History backend and standalone scheduler use their production service and wire
owners over a disposable database. Requests drive the fixture clock;
only its provider/host/wake are synthetic. The installed scheduler owns its
normal HA timer. Static hosting has no synthetic storage endpoint and must not
silently fall back to a fake UI. SCHEDULING.md owns ledger, clock and execution
boundaries; no schedule sync or second provider path is introduced.

The explicit-path operational Publish History candidate is documented in
[HISTORY_DESIGN.md](HISTORY_DESIGN.md). Its pure immutable domain types and
independent bounded SQLite owner preserve existing Library schemas. Domain setup
admits the publication store at the private `publication.sqlite3` path, bound by
`publication.sqlite3.registered`. Startup admits existing data. Explicit first-use
operations can reserve the store on the retained worker. Playground commits
Current and History together. Physical ACK starts a retained local capture without
reinterpreting ACK or replaying POST on History failure. All SQL/wire work shares
Library's retained worker/shutdown drain, with separate History outcome/status.
Physical acknowledgements seed readback deduplication for direct publishes and
rotation slots. The History transaction also skips an observed capture when its
message matches the latest entry for that target and that entry is a physical
publish. A different observation can still start a new History entry.
An optional registered History wrapper now owns explicit first-use marker/store
binding, guarded native rollback and synthetic multi-file crash recovery. Normal
startup creates no missing History data. The sealed content export holds
participating DELETE-mode read snapshots through copying and verification.
The retained worker writes the completion record last. Admin-only History metadata/point commands
and the workspace History preview/undoable transfer are implemented with connection,
owner, store/revision, draft and target-session fences. Actual HA/auth/browser tests
are authored but remain unexecuted in this Windows continuation; offline evidence
is not installed or user-ready acceptance.

History management now has exact-set confirmed deletion and extended selection.
Native History mutations use the same commit fence as connected History.
Deletion rechecks the administrator before SQLite commit, and
initialization rechecks before reserving a new store. Read-only original
lookup leaves the commit permit unused.
Fresh publication schema 17 includes bounded deletion receipts
and integrity checks. Unsupported History stores remain untouched. There is
no History upgrade command. HISTORY_DESIGN.md owns the format,
uncertain-reply rules and installed acceptance limits.

For matching command-bar labels, WPF AppText owns the shared English wording and
case. The existing authenticated offline importer admits two pinned source-text
snapshots solely to extract an explicit plain-string allowlist into frontend
shared-labels.js. It neither compiles/executes C# nor changes behavioral contracts.
HA-specific statuses and warnings are not imported. See FRONTEND.md for updates.

Domain parsing performs no I/O and never runs the C# generator.
The package copy is byte-checked against its pinned snapshot. Package admission
does not itself activate a combined Library: the candidate below separates
storage/read evidence from HA host, command and UI adoption.

`domain/catalog_mutations.py`
reuses user-record rules for reserved-name-aware replacement/recovery, mixed
ordering, category removal/recreation and atomic drag-to-new-category. The SQL
adapter owns point/metadata writes, not domain or HA lifetime. Original payloads
remain package-owned. Explicit candidate
validation extends, rather than bypasses, the existing full read-only validator.
The installation selector and disposable storage fixtures use the same
current Library schema.
The separate `library_catalog_repository.py` owns explicit catalog
startup and receipted transactions. Its fingerprint allowlist does not enlarge
the default user command API; original references are verified only in candidate
validation. `library_catalog_pages.py` provides bounded combined metadata/count
queries with distinct cursor scopes and no SQL board-payload reads. Its strict
catalog-only `users_only` read projection delegates to the existing user metadata
query/count owner before LIMIT. `catalog-user-items`/`catalog-user-categories`
cursors cannot cross into combined or legacy queries. Saved requests that
projection; Graphics/Deleted retain combined reads. Category-count adoption is
fenced by both generation and projection, including same-generation tab switches.
No schema, migration, duplicate payload store or write operation is introduced.
The optional exact-Boolean `include_details` read shape adds bounded canonical UTC
capture time and current category name for active user pages. Both storage owners use bounded SQL
projections and point subqueries, with no board payload or per-row frontend reads.
Active combined/original and category reads still cannot request details.
Existing collection/generation/category/lifecycle cursor membership is unchanged.
The private wire emits the fields only when requested; browser admission validates
the metadata before rendering local time/category text. This is not a new schema,
storage owner, public sync format or cached whole-collection projection.
Saved extended selection now uses a separate bounded `delete_selected` mutation:
the existing user mutation owner validates the entire active-user selection and
generation, then dispatches each archive through the admitted owner in one receipt
transaction. Catalog-linked overlay revisions participate; originals are never
admitted as user records. The count-only result and frozen descriptor retain the
existing original-token replay/reconciliation rules. No new persistence layer or
cross-page UI selection is introduced.
The installation host selects one admitted owner, never both. The catalog owner
also reuses guarded native rollback
and snapshot-held, semantically verified native backups. Actual abrupt-exit
fixtures cover transaction/overlay/archive/category/backup boundaries; no physical
power-loss claim is implied. Required local probes now cover regular/concentrated
combined workloads through 5k, and a committed-WAL backup test covers journal
pages without changing the default DELETE policy. Migration and installed
command/UI admission remain separate gates; hosted Linux/HA proof is not implied.

`library_installation.py` creates and admits schema 24 (optimized) for standalone HA and
paired clients. Fresh installs reserve the private directory and database,
seed the packaged Color Field catalog and validate the initialization
transaction before commit. The host attaches the registered role policy even
before the first computer pairs. The retained worker owns first use, guarded
journal recovery, cancellation and shutdown. Unsupported headers are rejected
before loading the catalog. Disposable tests use the same schema, transaction
engine, and startup validation for corruption and rollback checks. Gateway
tests verify catalog preview, permissions, and original recovery through v2.

The retained worker records the admitted collection when startup finishes,
even if the requesting browser disconnects. A retry revalidates the repository
already bound to the gateway and rejects a different collection at the same
path. Successful readmission discards pre-retry Library deltas. Installed
Library reads, mutations and original lookups use the same role-bound gateway.

Browser and paired Library commands use the role-bound v2 worker. Bounded
pages carry the product and collection context. Exact original and frame reads
use their own lookup. Color Field remains protected and its copies become
owned Boards through the receipt-backed mutation path.

Paired shared Settings capture the registered computer's role on the Library
worker. Mutations recheck that role at commit, and the gateway rechecks it before
delivering Settings or a retained original. Revocation during an original lookup
withholds the reply while preserving the committed Settings and receipt.
This wiring is offline-tested, not an installed catalog interface.

The same worker adapter has an explicit read-only original-variant point command.
It selects one admitted frozen board, not a recoloring algorithm or SQL mutation,
and returns at most eight ordered color names plus a Color field pattern flag.
The frontend's session/selection/overlay/page fences precede preview adoption.
The Color Field original exposes eight solid controls, including Black.
For both products, the browser and Python generator use the other seven colors
in catalog order for random fills. One draw per occupied cell keeps the seeded
placement identical to solid mode, independent of board finish. The catalog,
saved frames and explicit Black selections retain their original values.
See FRONTEND.md for the bounded interaction and remaining
installed verification.

Explicit bulk recovery reuses the existing schema/serialized transaction and
receipt owners. `restore_selected` binds an ordered selection of at most 64 stable
IDs and one collection generation, returns only an affected count, and advances
generation once. Any failure rolls the entire batch back. Retry returns its original count without
another mutation. No schema or whole-collection payload cache is introduced.
`purge_selected` uses the same 1–64-ID/generation admission and count-only receipt.
`rotation_purge_selected` verifies all selected deleted rotation identities and
revisions with the existing connected permissions before one atomic purge.
Both operations retain one original receipt. When the server can prove the
purge has no additional effects, the optional removal delta contains the exact
deleted identities and revisions. The browser verifies the current policy and
generation with the retained view before applying the delta. Missing proof or a
board page that needs refilling uses the regular verified refresh.
It prevalidates all members as Deleted before changing any record. Active saved replacements and unselected items are never added
to the request implicitly. Selection review/confirmation is mandatory in the UI.
The catalog-only `deleted_originals` read projects at most thirty fixed registry
identities and overlay metadata; it never loads user boards or enumerates their
Deleted collection. The UI reviews that exact global original snapshot, or its
explicit current-page user/original selection, before requesting recovery.

`domain/catalog_library.py` extends only the synchronous memory reference with
the admitted original/replacement lifecycle. A review captures catalog/overlay/user
revisions, generation and the complete existing preview. Its new message argument
is an explicit immutable captured draft, never a later editor read. Failed/no-op
commands retain the reference's atomic/generation rules. Additional reference
placement/order methods now combine immutable original views with active user
items, apply exact generation-fenced permutations, preserve custom original slots
through replacement/restore, move original metadata independently from a moved
user replacement, and validate atomic drag-to-new-category. Category rename/order
reuse user-reference identity rules; Saved stays protected/last. These extra
methods have independent Python checks and a declared shared category subset.
SQL/UI adoption still needs its separate persistence gates. Category removal stages
original placement/visibility, active-user moves/archives and retained category
metadata together. Keep/empty removal moves every assigned original to Saved,
including hidden originals, matching Windows' current path; already-Deleted users
retain their old references. Delete hides visible originals and archives active
users once with a shared timestamp. Recovery, first replacement and rename-away
can stage missing-category recreation with a collision-safe name, retaining its
ID and position. Failed name/clock/identity checks leave neither partial group
changes nor an empty recreated category. Missing recovery metadata fails closed.
The shared category subset is authenticated through the committed-source importer;
it must not be mistaken for an installed/persistent catalog implementation. Its limited
Windows cases do not establish complete identity-safe category recovery parity.
The user-only memory owner adds only a recovery-name policy hook. No SQL/HA owner
instantiates this reference; it must not be serialized or used as a runtime
whole-collection cache. Shared traces drive actual Windows commands and this
independent Python reference.

The approved independent Library domain/transactional storage and desktop flow
are in [LIBRARY_DESIGN.md](LIBRARY_DESIGN.md). The memory reference and explicitly
synthetic UI are complemented by a record-level SQLite backend and domain-owned
startup/stop adapter. An admin-only Library command and typed permanent
Save/Library panel are implemented. Repository Issues track delivery and qualification.

The owner approved board-free setup as a genuine virtual Playground. Config flow
offers Playground or physical Flagship verification. One stable virtual entry has
no address/key or entity platforms; physical connection setup is unchanged.
The 2026-11-04 owner requirement in the parent spec/assistant-playground.md extends
this target into pairing: standalone HA calls it Playground; paired HA/WPF/macOS
call the same target Playground Assistant. Windows retains an independent local
Playground. Stable portable virtual identity, retained Current/schedule references
and HA-owned execution require BACK-054/055 implementation; native virtual support
alone does not establish connected support. Pairing must not overwrite Windows
content, duplicate targets, replay publications or retarget Windows Playground jobs.
domain/assistant_playground.py derives the reserved UUIDv5 identity from the
durable coordinator, excluding History/collection/client/native-entry changes.
playground_presentation.py supplies paired names from persisted approved
membership and a trusted local descriptor from one loaded virtual entry plus a
current installation proof. It refuses ambiguity, closure and restore holds;
the descriptor grants no authority by itself.
Native capabilities/Settings and new History captures reuse the presentation
name without rewriting native entries, Current or historical records. The existing
physical-only shared profile schema remains unchanged. The native resolver admits
loaded coordinators. `target_roster.py` captures the provisioning registry and
Playground descriptor on the HA loop. Publication, Schedule, Rotation, native
actions and metadata, discovery and History use its forward and reverse maps.
A physical binding cannot claim either Playground identity or share a native
target. The virtual Note uses its device identity even when both Playgrounds
share an entry. Visibility and execution checks remain operation-specific.
History can translate retired physical bindings and retained portable Flagship
captures without making those targets executable. Schedule carries the reviewed
snapshot into worker operations and checks live providers back on the HA loop.
connected_targets.py supplies the read-only owned `targets` operation through
the existing authority/worker/carrier. Physical bindings and the trusted native
Assistant descriptor produce the same ID/name/special-bit shape. No endpoint,
credentials or virtual-specific execution model crosses that boundary. Final
authority, settings/binding epoch, provider and native-coordinator checks retire
changed reads. Discovery creates no shared settings, schedules, Current or
History; identity/native collisions fail closed. The parent Application decoder
consumes format one without a virtual-target branch. Its typed request factory
and read application borrow the exact Resume/policy generation and retire a
capture after cancellation, authority loss or reconnect without redispatch.
Client UI activation and
installed acceptance remain separately tracked in repository Issues.
The same HA-owned target, portable identity, Current/History and schedule executor
serve WPF and macOS clients. Each uses its ordinary connected workflows under
its own authority; HA selects the execution adapter. There is no virtual clone
per client/platform. macOS delivery and native acceptance require their own
implementation/evidence; existing .NET tests do not establish them.
`playground.py` adapts the existing authenticated target commands to local durable
publication/refresh, never a provider call. `presentation_source.py` centralizes
the bounded loop-owned subscription registry for physical and virtual targets;
only physical registration acquires polling listeners. `transition_options.py`
centralizes preflight without native encoding in the virtual path.

ConnectedPublication uses the same prepare/execute/original receipts for physical
and Assistant targets. guarded_playground.py retains the initiating AccessContext
through the real virtual coordinator. Actual caller permissions and loop-side
target/connection preflight are rechecked at the SQL commit boundary using the
existing CommitFence. Current, configured History and publisher attribution share
the rollback transaction. The native service identity is not a substitute for
computer authorization. Missing/retired proof, revocation, backup or cancellation
cannot trigger a physical fallback or automatic retry.

ConnectedScheduleHost captures virtual descriptors on-loop; worker authorization
uses the immutable capture and existing role/settings/binding epochs. Its normal
target projection includes the Assistant identity. A commit-fence callback and
execution preflight recheck live native proof on-loop, never through HA APIs on
the SQL worker. Connected virtual schedules and linked native manual publication
apply shared Quiet Hours. The existing single executor and ConnectedRotationHost
own board/rotation dispatch and arbitration. Virtual occurrences use guarded
Current writes, retained rotation originals/History and the existing confirmed
delivery feed; they do not duplicate ordinary single-board History entries.
Paired Note and Flagship use the same History list and point operations.
Note selects its product explicitly and still requires paired Library view
access, the current collection, and the exact reviewed History revision.
The paired Note list includes acknowledged Rotation runs from the mixed
History projection. The existing Rotation point operation verifies the
requested product and revision before returning the acknowledged occurrences.
Opening the draft from History performs no publication or Schedule write.
A committed Note capture signals Note History on the shared observation
stream. The browser's mixed History handles both product signals through one
reader. Paired Flagship History and Library views do not refresh for a Note
History signal.
When a point read's shared History revision expires, HA returns only the
reviewed scope and the expired status. The paired client can refresh History
metadata and retry the same visible record once. This recovery issues no
write. The browser applies the same check after a stale History response.
New virtual History captures use portable target identity. Connected History maps
that identity even when its native target is unavailable and aliases retained
native captures without rewriting them. Native frontend target previews use the
same trusted portable identity. No additional polling loop, executor or client
virtual execution path is introduced.
The offline owned review binds its physical profile to an explicit fake physical
I/O adapter, retaining the production connected/execution owners. It does not
misidentify the standalone synthetic Playground as physical hardware or waive
the product's physical/virtual target checks.

`virtual_board_current.py` stores typed Current frames in the registered
operational History database. Flagship Current carries its own timestamp and
revision. The Library worker checks collection authority before reading Current
and at the write boundary. A Current-only Rotation slot leaves the Saved catalog
and its generation untouched. Captured virtual publications settle Current and
History in the same transaction.
Native unconfirmed replies use explicit Refresh and connected publications use
original lookup; neither automatically repeats a publication. Entry unload drains
its retained safe-result publication task
without closing the domain Library, and normal HA stop drains both owners. The
frontend labels virtual Current/local publication separately from physical
observation/acknowledgement/readback. There is no device simulation masquerading
as a verified physical connection and no browser-backed persistence.

The virtual coordinator retains a defensive in-memory copy of validated
transition options only when accepting a completed publication. Virtual snapshots
expose this bounded optional hint; physical snapshots do not. Startup/Refresh
clears it, with no schema or durable transition metadata. The frontend's separate
CurrentVisual owner consumes accepted logical targets through the existing
timeline/player, never from a send attempt. Visual frames cannot alter durable
Current, copy/export, editor history, provider admission or acknowledgement.
One timer is cancelled/fenced on supersession, stream/context changes, detach
and reduced-motion preference. Initial/reconnected snapshots render immediately;
out-of-budget simulation hints fall back to the complete accepted board. See
FRONTEND.md for UI ownership and test evidence boundaries.

`domain/library_mutations.py` owns user-record business rules over transaction-
local record primitives. `library_records.py` maps those primitives to SQL without
loading/saving the whole memory Library. `library_repository.py` owns same-thread
connections, explicit BEGIN IMMEDIATE admission, rollback and post-COMMIT results.
`library_database.py` owns explicit first-use creation, integrity inspection and
backup; `library_schema.py` owns the private candidate tables/indexes. Domain code
imports no SQL, filesystem or HA API. The memory implementation remains an
independent behavior reference. Shared recovery-name allocation now accepts either
an in-memory namespace or indexed probes, with identical Unicode/casing rules.

The repository has no list-all API or implicit path/registration. The separate
library_host module supplies the HA-private path and process lifetime.
`library_receipts.py` owns explicitly reserved, request-bound retry
tokens and bounded original-result metadata committed with mutations;
`library_pages.py` owns payload-free generation-fenced keyset pages. Future runtime
mutation admission must use prepare/execute/reconcile, not the direct mutation
primitives retained for domain/adapter tests. `library_validation.py` streams
read-only semantic startup checks under a cooperative deadline, including schema,
names/payloads/recovery references and receipt consistency. `library_service.py`
owns single-loop startup/admission and one retained executor operation with no
waiting queue. Caller cancellation never releases its gate; close stops admission
and drains without cancelling SQL. Timeouts remain incomplete until the worker
finishes. Safe immutable outcome envelopes prevent detached exceptions from being
logged by shield callbacks. Domain/storage modules do not self-register. Measured resource/
crash evidence is exercised by the synthetic scale gate and abrupt-exit tests;
see [storage validation](LIBRARY_STORAGE_VALIDATION.md). Startup first uses read-only
admission. Only SQLITE_READONLY_ROLLBACK, after a private file-header/application-
ID/schema guard, permits one existing-file mode=rw native SQLite recovery attempt.
SQLite owns journal locks/rollback; no application DML, reset, migration or manual
journal deletion is used. Other read-only/corruption failures remain closed.
Exact ordering admits a bounded 5000-ID/256-KiB request, measured with concentrated
categories at every current scale size; this is not a collection capacity cap.
library_initialization.py shares the exclusive private-directory first-use guard;
library_installation.py uses it for fresh catalog creation and conservative
existing-store selection, preserving missing/invalid stores for recovery.
library_host.py registers one executor-backed owner and stop listener in domain
setup, independent of board entry unload/removal; timeout retains the pending
owner. Authenticated commands and the permanent panel use that same service.
Generic storage failure is not proof of rollback;
reconcile the original token and never silently replace an expired token.

The private `edit` mutation captures one active saved-item identity/revision,
name and destination category. Both fields are validated before one item write;
one changed edit advances the item revision and owning collection generation
once, with payload, capture time and order unchanged. Catalog edits also stage
reserved-name/link and rename-away original-reveal effects in that transaction.
Existing Rename/Move entry points reuse that catalog rule owner. No schema,
public sync operation or whole-collection memory model is added. The usual
prepare/execute/reconcile receipt fences and original-token retry apply.

`domain/library_names.py` consumes generated frozen ordinal/trim/UTF-16 rules
from the authenticated shared subset; `domain/library.py` owns immutable records
and atomic synchronous in-memory command semantics for tests/prototypes. Neither
imports HA, persistence or provider APIs. The old browser-only Library reference
and alternate review dialogs were removed; preview composition now uses the
production UI and disposable production storage path described above.

The user-only category/lifecycle reference in the pinned library-lifecycle.md now
owns protected Saved, revision-checked rename, generation-fenced category removal
and exact identity ordering. Category removal stages all active-item reference or
Deleted changes together; recovery stages category recreation and item restoration
together. Removed-category identity/name/position metadata is distinct from minimal
purged-item markers. The memory model is synchronous with no concurrent admission,
HA event-loop I/O, durable transaction or receipt guarantee. Its complete tuple
views and collection scans are reference-test conveniences, not production paging
or performance evidence. The product panel exposes category rename/removal and complete-ID keyboard
ordering through the existing authenticated receipt boundary. It gathers bounded
metadata pages, not board payloads, for exact permutations. This is not a live
installation or hosted synthetic-demo update; FRONTEND.md owns the UI details.

The permanent Graphics carousel retains one 32-summary page and loads at most
four visible board payloads sequentially through the same client/service gate.
A post-read metadata generation check admits the batch before any thumbnail is
rendered; selection independently revalidates the item. No payload cache,
background work queue, new command/schema or provider access is introduced.
Saved/Deleted remain metadata-only lists until explicit selection.

The permanent category rail combines bounded reads of 32 category summaries
into one scrollable list, with All and pinned Saved. It rejects a generation
change or a repeated cursor before publishing the combined metadata. Its optional include_counts
read adds active/Deleted decimal-string counters per visible category and global/
Saved totals. Covering lifecycle/category indexes supply counts in the same SQL
snapshot/generation as that category page; no payload read, stored counter, new
schema, queue or mutation is involved. Item-page and count-page generations must
match before enabling the rail. Refresh invalidates old counts and targets first;
unknown off-page counts are displayed as unavailable, never zero. The same worker/
authenticated admission remains the only storage boundary. See FRONTEND.md.

Desktop drag uses only a live panel-owned source identity/revision and captured
generation. DataTransfer carries an opaque internal marker, never a board payload
or private name. Reordering gathers the existing complete bounded permutation;
cross-category move remains a distinct command. Drag-to-new-category requires an
explicit naming dialog and one private move_to_new_category transaction/receipt,
which creates the category and moves the expected active item together. A failed
write rolls both back; a lost reply reconciles both original references. This
composition reuses the admitted user naming/move rules, not a new sync envelope.

The permanent panel now mirrors WPF's Delete-only item and Edit/Delete category
context menus and inline category editing. Menu state holds bounded metadata and
a mounted-origin reference, not a board copy. Invocation and action each recheck
point identity/revision/lifecycle and metadata generation; all mutations still
use the same receipted service. Protected Saved/All, stale/unresolved work and
obsolete origins cannot enter a menu command. Category row reuse preserves the
native double-click target through selection/count refresh; inline save remains
one revision-checked rename. Popup/inline ownership is cleared on context changes
and disconnect, with no global listener retained after dismissal. FRONTEND.md owns
interaction details and the distinction between offline doubles and installed proof.

HA-003's proposed dashboard/workspace layouts and review-before-frontend gate
are owned by INTERFACE_DESIGN.md. Its mockup source is design evidence only,
not a runtime frontend, dependency or installation instruction. Repository Issues
track approval and delivery. Existing runtime boundaries below remain authoritative.

- `custom_components/vestahome/domain/` owns UI/network-independent logical
  messages and portable serialization. It imports no Home Assistant APIs.
- HA config flow, coordinator, entities/actions and future storage adapters own
  platform lifecycle and I/O. They must not ask users for native character codes.
- `contracts/` is an immutable subset of a reviewed VestaHome spec revision.
  Original source remains authoritative; a mismatch fails the offline check.
- `tools/import_contracts.py` explicitly imports committed blobs, authenticates
  all inputs before writing, and derives the runtime vocabulary from the logical
  message schema. Runtime does not open a neighboring repository or contract file.
- The domain message is immutable, defensively copied and always complete.
  Heart/Filled names remain valid in the portable vocabulary. The private Flagship
  encoder rejects them for Local API sending; portable admission is not hardware
  compatibility.

Portable parsing rejects duplicate/extra/missing/wrong-case properties, numeric
or padded logical values, non-integer metadata and wrong geometry. Failures have
a stable local validation code and safe text, never input payloads. The local
parser has a 128-Ki-character input guard as defense in depth, not a new shared
wire limit. This must be reconciled with consuming sync/transport budgets later.

Python foundation checks run without Home Assistant. The selected released HA
baseline is 2026.10.1 (Python >=3.14.2), verified through version-specific package
metadata on 2026-10-15. Exact CPython 3.14.8 and Ruff now own local/CI foundation
validation; older Python evidence is historical, not the current gate. See
DEPENDENCIES.md for artifact hashes, license/provenance and the future HA test-
harness pin. The full HA dependency graph is separately reviewed and locked for
Linux. Neither Windows nor standard-library tests alone prove HA compatibility.

## Evidence boundary

HA test-environment ownership is documented in HA_TEST_ENVIRONMENT.md. The
socket-free lifecycle suite, loopback HTTP/frontend suite and optional browser
suite run in separate processes with explicit network policies, shared strict result
admission and temporary configuration. Neither may access the owner's HA, board
or locally stored HA keys. Asset/HTTP/config round-trip evidence is not browser
execution or hardware evidence. Browser children require a new loopback-only Linux
network namespace as Python audit hooks do not constrain them. No production
frontend dependency on the test driver/browser exists. FRONTEND.md owns the
remaining presentation gates.

Shared invalid-message vectors prove rejection parity for their listed cases.
All 19 pinned composition vectors now compile independently through Python text,
VBML or safe-template implementations, including text failures and warnings.
Only two shared VBML successes and one template success exist at this baseline;
41 shared rejection vectors now supplement them. Shared animation preview recipes
also have independent consumers. Publish/push and
unlisted malformed-input behavior remain separate.
Private native decoding and
HA lifecycle behavior have their own synthetic tests, not hardware proof.
Read transport, an explicit send backend and an admin-only authenticated send
command exist; frontend, pairing, enablement and sync remain separate work.

## SPEC-006 preview animation

`domain/animation.py` owns pure logical group sequencing and forward flap planning.
`animation_player.py` owns in-memory async waits, current rendered state, newer-
target generation fencing and task cancellation/drain. Neither imports HA or does
I/O. They are not wired into an entity, service or device send. The presentation
owner must review event-loop execution/budgets when integrating this planner.

The desktop frontend now independently consumes the shared logical activation and
forward-flap recipes for local visual playback. `domain/presentation.py` supplies
the canonical 64-name flap order derived through `forward_sequence`; it exposes
no API numeric mapping. The browser planner admits one bounded 132-cell target,
at most 132 activation groups/8448 bit changes, and uses a single cancellable
timer with generation fencing. It does not execute the Python async player in a
browser, run a server preview task, send commands or change observed Current.
FRONTEND.md owns editor lifecycle, UI timing defaults and selection behavior.

Authenticated animation-v1.json recipes are authored in VestaHome and consumed
independently by both languages. They cover all six strategies, random activation
invariants rather than exact random ordering, full reviewed flap order, finish
aliases, repeated-cell serialization, parallel cells and minimum group offsets.
Ticks are exact 100-nanosecond integers during planning; only waits convert to
seconds. The default 18 ms is simulated preview timing, never measured motor speed.
Physical direction/timing remain unverified without hardware. Existing logical
Heart/Degree preview aliasing does not permit Heart in Flagship provider payloads.

The local planner rejects more than 132 target groups, more than 33,792 flap changes
or signed-64-bit tick overflow without returning a partial plan. These are local
defensive budgets, not firmware limits. Immutable frames prevent external mutation.
Replacement input is validated before cancelling the active preview. No await
separates source capture and generation replacement. After each wait, stale/closed/
cancelling work cannot publish a frame, even if an old wait swallowed cancellation.
Close prevents new admission, invalidates pending work and drains owned tasks;
the production wait is cooperative asyncio.sleep. Tests use synthetic event gates,
not wall-clock timing assertions. There are no callbacks, UI windows or HA state
notifications in this slice; runtime ownership/integration remains HA-003.
The foundation lifecycle tests use a test-only socket-free coroutine loop with
I/O registration and cross-thread wake-ups forbidden. This preserves the existing
deny-all-sockets audit (Windows normally creates a socket pair for its loop).
Separate isolated HA tests exercise completion and cancellation/drain on the
normal host loop; no production loop policy or network gate is changed.

## SPEC-006 plain-text compiler

`domain/formatting.py` is pure, synchronous bounded composition with no HA import,
native codes, I/O or dependency beyond the logical domain/standard library. Exact
shared option names select horizontal/vertical alignment and AutoReplace/Reject.
All 132 logical cells are returned immutably, with a tuple of immutable replacement
warnings; any failure returns no partial board. Source text is available only in
explicit warning fields as required by the contract, never in repr/error text.

The existing pinned playground-v1.json is consumed directly for all 16 text cases:
12 complete-message successes (including default/no warnings and ordered warnings)
and four typed failures with nullable UTF-16 source offsets. No expected messages
or error records are regenerated from the implementation. VBML/templates in the
same file now have separate compiler consumers as described below.
Pinned formatting.md/errors.md are additional byte-identical imports at the same
source revision; no upstream vector or contract is edited or reinterpreted.

CR/CRLF normalize to LF, tabs to spaces and supported lowercase to uppercase.
Explicit blank/trailing rows and interior spaces survive; per-line edge spaces
are trimmed. Word wrapping prefers the last space fitting the row, otherwise
splits an unbroken word at 22 cells. Alignment centers toward upper/left for odd
padding. Normalization validates the whole input before checking row overflow,
preserving unsupported-character failure precedence. More than six rows always
fails; no truncation or hyphen insertion occurs.

Warnings count Unicode scalars but retain original zero-based UTF-16 positions.
Supplementary scalars consume two UTF-16 units; explicit surrogate pairs are
combined, while isolated surrogates are rejected/replaced individually. Python's
multi-character uppercase expansions never generate multiple board cells, and
dotless-i remains unsupported rather than becoming I. A read-only .NET 10.0.12
invariant-casing probe confirmed the dotless-i/sharp-S/long-s distinctions and
that long-s is the only non-ASCII BMP character mapping to an ASCII letter. This
is targeted reference evidence, not a .NET solution build or exhaustive Unicode
cross-platform verification. Edge-case tests protect these admitted rules.

The local input ceiling is 128 Ki Python string characters as defensive policy,
not a new shared wire/firmware limit. Input/options failures have local validation
codes; shared text_overflow/unsupported_character codes and source positions remain
unchanged. Public options are validated strictly rather than silently defaulting.

## SPEC-006 VBML and safe templates

`vestahome/vbml.py` is the syntax/protocol adapter for the reviewed Flagship VBML
subset; its public result is a logical message. Official code literals/raw grids
are decoded through a separately generated private VBML mapping, not interpreted
by HA consumers or passed into domain messages. VBML admits Filled for preview;
the independent Local API decoder still rejects it. Heart is not a Flagship glyph.
Mappings derive from the same authenticated bit-values contract; generated files
are not edited manually. No official package code/dependency was copied/installed.

The adapter supports string props before code decoding, rawCharacters precedence,
relative left-to-right flow with tallest-row advancement, absolute overlays after
relative content and source-order absolute precedence. Every region, raw grid and
wrapped template is bounds checked; no cropping. Justified horizontal layout uses
the longest-line common inset; vertical justified layout has lower-half odd bias.
Component blank regions erase prior content, matching reviewed Windows behavior.
The shared logical glyph parser centralizes ordinary-character conversion without
allocating 132-cell boards per glyph. VBML whitespace/word wrapping intentionally
differs from plain-text formatting, as in the existing Windows implementation.

`domain/templates.py` renders only caller-provided string/null values and simple
non-nested conditionals. Dot-containing names are literal dictionary keys, not
object access. Missing variables in selected branches fail; discarded branches
need no values. Inserted values are never reparsed. Conditions treat missing/null,
whitespace, empty, case-insensitive false and exact 0 as false, without trimming
otherwise truthy values. There is no eval, expression engine, HA state lookup,
external retrieval or automatic publish. Rendered text/VBML must still go through
the appropriate normal compiler; this renderer does not JSON-escape substitutions.

Both compilers return payload-free typed errors. VBML carries structured JSON
paths; path fields can include caller property names and must not be logged as
redacted diagnostic text. Private source is not embedded in exception strings.
Input/expanded output are capped at 128 Ki characters; VBML allows at most 128
components and templates at most 4096 values with a bounded total value budget.
These are local defensive limits, not shared wire/firmware constraints. A linear
template delimiter scanner avoids regex blowups on unclosed braces.

Parity evidence is bounded: two shared VBML vectors and one template vector now
compile every cell, rather than loading expected messages. Additional authored
tests cover props/code ordering, mapping, justified behavior, raw precedence,
mixed-height flow, overlays, strict errors/paths, scalar types, malformed JSON,
overflow, truthy/false branches, injection and limits. These authored tests are not
new cross-platform vectors or proof of exhaustive Windows/reference parity.
Python and Windows reject duplicate VBML members and malformed/executable-looking
template constructs per standing safety policy. The pinned source revision now
includes the Windows reconciliation and shared composition-invalid-v1.json:
41 cases require typed codes and declared VBML paths in both implementations.
The suite includes discarded nested/invalid syntax, escaped duplicate member
names, whitespace/control distinctions and style-type/overflow precedence.
Python condition whitespace now matches Unicode White_Space rather than accepting
the extra ASCII separators classified by Python str.isspace; VBML style type
validation precedes wrapping overflow in both implementations. Neither language
is the oracle for the other's expected results. Unlisted failure ordering and
parser lexical paths remain unfrozen; this is bounded vector parity. No broader
official VBML features or native-code fixture/service-oracle parity is asserted.
Animation sequencing is not implemented by this slice.

Sources rechecked 2026-10-15 without compose/API calls:

- https://docs.vestaboard.com/docs/vbml/introduction/
- https://docs.vestaboard.com/docs/charactercodes/
- Pinned spec/vbml.md and spec/templates.md and the existing Windows compiler.

## HA-002 setup-input preparation

The pinned local-api-layout-v1.json recipes now have an independent adapter
consumer in test_protocol.py. The same committed VestaHome baseline is retained;
the authenticated importer admits the added fixture without editing generated
mappings or previously imported bytes. All six synthetic recipes exercise the
real private decode_message path: complete Flagship admission, recognized valid
Note mismatch and malformed shape/cell rejection. HA deliberately maps both
local_api_invalid_message and local_api_invalid_character_code to its existing
payload-free invalid_response UI error; local_api_board_type_mismatch maps to
board_type_mismatch. This is explicit admission conformance, not identical public
error text, hardware identity/finish evidence or Note execution support.

`domain/configuration.py` validates only an in-memory existing-key draft. It
accepts an explicit HTTP hostname/IPv4 origin, normalizes case/root slash and
outer spaces, and preserves the explicitly chosen port (it never silently adds
7000). Credentials in URLs, paths, queries/fragments, control characters, malformed
ports/hosts and IPv6 are rejected for the current Flagship/IPv4 slice. These are
application admission rules, not a claim that firmware supports no other network
configuration. No DNS, network scan, request, enablement, persistence or live
verification occurs. A lexical origin is not proof of a LAN address, safe network
destination, physical identity, finish or connectivity.

Keys are opaque printable ASCII without whitespace/control characters. No
speculative fixed-length/hex/UUID format is imposed. Origin/key character budgets
are local defensive guards, not official protocol limits. Draft repr/str and
validation exceptions redact values; callers must still never log fields, convert
drafts to diagnostic dictionaries or treat immutable objects as encrypted storage.
The helper does not decide platform persistence or token enablement.

Official auth/network documentation was rechecked 2026-10-15:
https://docs.vestaboard.com/docs/local-api/authentication/
https://docs.vestaboard.com/docs/local-api/networking/
Operational requests use the Local API key; enablement is a distinct explicit
operation. The authoritative shared spec remains VestaHome/spec/local-api.md.

## HA-002 manual setup and read-only boundary

The `vestahome` config flow accepts an explicit HTTP origin and either an existing
Local API key or an emailed enablement token. Its native form uses password fields.
The product authentication form follows WPF: an existing-key checkbox keeps the
masked token field visible and requires both the token and the explicitly entered
key, with a plain key textbox and explicit copy/backup icons. A supplied token/key
pair validates the token's input shape and verifies only the key; it never repeats
enablement or persists the token. Key-only native-flow callers remain compatible.
`board_setup_flow.py` owns the transient details/activation draft. Add, Edit,
Import and changed-address verification use `async_check_origin` in
`provisioning.py`. It normalizes bare hostnames and IPv4 addresses, resolves
the first IPv4 address and opens one TCP connection under a single eight-second
deadline. The socket closes without sending data. The resolved IP stays local
to that check. Configuration keeps the normalized hostname and port. A changed
address requires a fresh authenticated read after rechecking authority and the
original entry. TCP reachability alone grants no permission to save.
`provisioning.py` uses the
same private session policy for one explicit POST to `/local-api/enablement` with
the published enablement-token header. It bounds streamed JSON, rejects duplicate
members and unsafe returned keys, and never retries a POST. Unconfirmed outcomes
abort with a constant uncertainty error, not another activation form. Only a
newly issued, not yet stored key is deliberately returned to the authenticated
flow UI for backup; it stays transient until explicit confirmation. Failed reads
reuse that key without re-enablement. Cancellation cannot roll back enablement.
No token is persisted and no message is sent by setup. Before creating a config
entry, setup requires a successful
bounded GET returning a complete supported Flagship logical message. Invalid input,
authentication, connection, response and Note-layout failures are distinct safe
errors. Cancellation propagates and leaves no entry. Origin is canonicalized;
duplicates are checked before and after awaited verification. Host aliases for
the same physical board cannot be deduplicated without a reliable hardware ID.
No hostname/IP/key is misrepresented as HA's stable unique device ID.

Config-entry data stores only the normalized origin and API key after validation.
The user title and nonsecret initial appearance/Area/polling options are committed
with that entry. BOARD_SETTINGS.md owns their idempotent native projection and
appearance fallback; subsequent metadata edits retain the combined journal.
This is standard HA-managed persistence, **not application-level encryption**.
HA configuration/backups and HTTP LAN traffic may expose the key; protect host,
backups and network. The initial form discloses these boundaries. Errors, logs,
stored-key form suggestions and entry titles never include keys or upstream bodies. The
saved origin is visible only in the connection-edit form; integration error text,
logs and entry titles do not expose it.
User-submitted input necessarily passes through HA's flow machinery; this is not
a promise that arbitrary HA debug logging/export tools cannot expose inputs.
Reauthentication/reconfiguration now verify changes before saving. Credential
diagnostics/export redaction still needs review before deployment; no diagnostic
export is provided here.

The setup backup UI is an explicit exception to stored-key non-disclosure: it
offers only the freshly returned enablement key (masked) or the key explicitly
entered in the current product setup form, with user-triggered copy/plaintext-file
backup. Existing-key backup actions require both current fields to validate and
never retrieve a stored key. HA flow machinery/debug exports and
browser/OS clipboard/download storage can expose it; it is never put in local
storage, metadata journals, error text or ordinary logs. Protect backups and clear
exported plaintext yourself. The popup clears credential fields on navigation,
submission and dismissal. Real HA flow/registry lifecycle remains a separate
isolated Linux validation lane, not established by production-body fakes.

Protocol/setup sources rechecked 2026-10-23 (documentation only):

- https://docs.vestaboard.com/docs/local-api/endpoints/
- https://docs.vestaboard.com/docs/local-api/authentication/
- https://docs.vestaboard.com/docs/local-api/networking/
- https://www.vestaboard.com/local-api
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/config_entries.py

The transport uses a private HA-helper session over HA's shared IPv4 connector,
with environment proxies disabled, no cookies/default credential headers, no
redirects and no decompression. A request-scoped key is sent only to the entered
origin. Eight-second total timeout and a 16-KiB streamed-body budget are local
defensive policy, not documented firmware limits. 401/403 are authentication
failures; other non-200 statuses/encodings are protocol errors. No upstream text
is retained in errors. The private session is detached in finally, never closing
HA's shared connector. Read consumers receive only immutable logical messages.

`_protocol.py` uses a generated private mapping from an additional byte-identical
`spec/bit-values.json` import at the existing pinned source revision. Degree is
Flagship code 62; Heart/Filled are never admitted as Flagship Local API values.
Malformed/unknown layouts fail; a complete supported 3 by 15 read reports a Note
mismatch. Connection/layout verification does not prove serial identity or finish.

Entry load owns a BoardCoordinator and requires HA's first-refresh admission
before assigning `runtime_data`. Failed/cancelled setup shuts it down before
propagating the failure. Transient failures map to HA retry, authentication to HA
auth failure, other invalid configuration/response to terminal first-setup error.
Connection/Refresh platforms load only after the successful first read. No publish
service exists yet; sending remains an HA-002/003 slice.

## HA-002 refresh lifecycle

BoardCoordinator uses HA 2026.10.1 DataUpdateCoordinator for subscription-driven
polling, manual-refresh batching, first refresh, availability transitions and
unchanged-value suppression. The provisional interval is 30 minutes, matching
the conservative Windows monitoring default; this is application policy, not a
firmware rate guarantee. No polling timer runs without subscribers, while HA's
disable-polling preference suppresses automatic reads but not explicit requests.
Connection/Refresh entities now subscribe to this coordinator, enabling periodic
reads while those entities are enabled. The Refresh button uses the same batched
manual request path. Interval options remain a later options slice.

All reads return immutable logical messages and are serialized. Connection or
protocol failure retains last-good content with last_update_success false;
unchanged failures do not repeatedly notify, and recovery notifies availability
even if content is unchanged. Authentication failure uses HA's native auth-failure
path and stops automatic retries; the reauth form requires an explicit new key.
No private content, origin or key appears in coordinator names/error summaries.
Fixed-cadence polling has no extra application retry/backoff loop in this slice.

Shutdown closes read admission and cancels HA timer/debouncer work before
cancelling/draining the tracked read task. A post-await closure/cancellation check
rejects a late result even when a reader suppresses cancellation; closed
coordinators cannot notify listeners or reschedule timers. The session's existing
finally block detaches its private state; HA retains shared connector ownership.
Unload drops runtime ownership only after drain succeeds. Shutdown is idempotent.
The coordinator hook overrides are reviewed against the exact pinned HA release;
upstream lifecycle changes require rechecking these integration tests.

Additional references checked 2026-10-15:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/update_coordinator.py

## Owned merge originals

Schema 14 keeps a paired import's source association, original outcome and
content under the existing owned-merge transaction. A closed merge operation
retains its outcome even when no content row or generation changes. Backup
manifest 8 fingerprints these rows in the Library read snapshot and the
offline attribution review checks the same evidence. Restoring a bundle keeps
pairing and execution on hold until the current review steps are complete.
An authorized computer can then look up the exact original.

The retired v1 negotiation still returns an authenticated refusal on a
resumed connection. The authenticated historical vector lock is retained for
that interoperability evidence. Installed HA has no v1 adoption writer,
receipt database, or operator backup option. See [CONTENT_BACKUP.md](CONTENT_BACKUP.md).

## HA-002 bounded send backend

`async_send_message` accepts an immutable logical message and optional transition
parameters; `_protocol.encode_message` owns private native translation using the
authenticated Local API vocabulary. All 132 cells are validated before any HTTP
request. Heart/Filled and non-message/native-matrix public inputs fail, rather
than being substituted. Six published strategy names are admitted. Optional step
size is a positive exact integer; interval is non-negative and zero is omitted as
in Windows. Booleans/fractions and options without a strategy fail. The signed-
32-bit option ceiling is local defensive policy, not a published firmware limit.
Fixed Flagship geometry/vocabulary and bounded options bound request size.

One POST uses request-scoped authentication and JSON content type, with redirects,
ambient proxies, decompression and automatic status exceptions disabled. The
eight-second total deadline covers response admission/consumption; successful
response bodies are streamed with a 16-KiB budget. No acknowledgement schema is
published, so empty/opaque bodies are admitted on HTTP 2xx without inventing JSON
fields. Success means transport acknowledgement, not physical display completion.
401/403 retain authentication errors; other non-2xx statuses retain safe protocol
errors without consuming their bodies. No status implies permission to resend.

Timeout/transport failure after attempting POST, compressed/oversized success
responses or truncated response streams report `delivery_uncertain`. This is
conservative even for connection failures: there is no reviewed device idempotency
contract. No automatic retry or readback occurs. Caller cancellation propagates,
releasing the response/session, and likewise does not prove non-delivery. A future
operation owner must surface uncertainty before offering an explicit resend.
All application exceptions omit body/key/origin/content and suppress upstream
transport exception text from ordinary tracebacks.

`async_publish_message` validates/encodes before allocating a private HA session.
Read/send reuse the same session-policy owner: IPv4 shared connector, no ambient
proxies/cookies/default credentials, finally detach without closing HA's connector.
No new dependency or contract snapshot is introduced. The coordinator operation
owner now admits sends and readback as described below. These functions are not
exposed through entities/services, schedules or preview. There is no optimistic
current-board update or physical publication claim.

Official endpoints/authentication rechecked 2026-10-15 (documentation reads only):

- https://docs.vestaboard.com/docs/local-api/endpoints/
- https://docs.vestaboard.com/docs/local-api/authentication/
- https://developers.home-assistant.io/docs/integration_fetching_data/

## HA-002/003 coordinated read, send and verification

BoardCoordinator owns a shared per-entry operation lock for all reads and sends.
Send preflight runs before disturbing existing work. One send is admitted at a
time; concurrent sends receive `operation_busy`, not an unbounded queue or another
POST. Admitted send increments the operation generation, cancels an obsolete read
and waits for that read's resource release before dispatch. Reads queued before
that generation cannot return data. Reads admitted during a POST wait for it;
all actual GET/POST operations remain serialized. Failed/uncertain sends are not
retried or converted to optimistic current-board data.

Payload-free in-memory PublishStatus and ReadbackStatus separately describe the
send attempt and verification. Successful POST means acknowledged; `data` remains
the last observed complete board. One verification GET is scheduled after the
central 15-second settle delay, independently of periodic polling preferences.
This is conservative application policy matching Windows, not measured hardware
timing. Readback may match, differ or fail; differing observed content becomes
current without resending or claiming the board was overwritten. A failed read
retains last-good content with unavailable read health. No new HA state attributes
or Recorder content are exposed by these internal outcomes.

New explicit refresh or send supersedes pending verification. Polls remain ordinary
observations, not preview state. Late results are fenced by generation, closure
and cancellation checks even if injected network work suppresses cancellation.
HA's pinned refresh implementation marks cancellation as a failed read. The
narrow `_async_refresh` wrapper restores prior read health/error for cancelled or
obsolete work, while the notification hook fences that generation before HA can
publish the transient failure. Genuine failures keep HA's ordinary error/reauth
mapping. A superseded operation is not treated as a fresh connectivity observation.
Cancellation while awaiting admission has a distinct before-dispatch outcome;
cancellation after attempting POST retains delivery uncertainty and propagates.
Shutdown closes admission and invalidates generations before cancelling/draining
all owned network and verification tasks. An old config entry cannot update its
replacement after reload. Invalid replacement input does not cancel good work.

Verification runs once, with no resend or readback retry loop. Internal background
errors produce payload-free diagnostics and failed verification, not unobserved
task exceptions. Background task ownership is explicit; no application log file,
real system test or new dependency is introduced. The coordinator's HA private
timer/listener hooks remain pinned to the reviewed 2026.10.1 source; interval
rescheduling is suppressed during sends and restored only for actual listeners.
An authenticated send command now uses this operation owner as described below.
Authenticated cached Current/status commands now use the same observation owner.
The first dependency-free frontend now consumes this boundary; FRONTEND.md owns
its package layout, transient drafts, input rules, validation and remaining gates.

## HA-003 authenticated command boundaries

### Independent saved-Library command

`library_websocket.py` registers admin-only `vestahome/library` once, independent
of config entries and physical-board health. It accepts exactly action status,
retry or request. Status is content-free; Retry only revalidates retained storage,
never resets/repairs/migrates data or replays a mutation. Request accepts one
bounded JSON string. The permissive outer type schema deliberately delegates
unknown-field rejection to constant safe errors, avoiding HA schema-humanizer
interpolation of private values. HA frame/debug/host capture remains outside this
integration's redaction guarantee.

`library_wire.py` parses duplicate-free strict JSON, validates the explicit
operation/argument allowlist, hashes through the existing receipt owner, accesses
SQL and serializes responses on the same retained executor worker. No arbitrary
method dispatch, path, origin, key, native code, board lookup, provider I/O, queue,
public HTTP endpoint, entity or service event is introduced. The existing 256-KiB
request bound and 5000-ID exact-order bound apply; responses are bounded too.
Pages contain at most 64 payload-free summaries; one separate get/name-collision
lookup returns at most one complete logical board. Find uses the indexed active
Flagship namespace across all categories, not a Library scan.

Prepare reserves a request-bound token without content mutation. Execute and
Reconcile expose original committed metadata or pending; unknown/expired replies
never allocate a replacement token. Revisions, generations, token sequences and
cursor positions use canonical decimal strings to preserve full signed-64-bit
precision in JavaScript. These are private UI envelopes, not shared sync contracts
or a database schema. Read/write commands share one service gate with Playground.

One transient connection lease observes native disconnect and is always removed.
After await, recheck lease, administrator identity/role, domain owner identity and
shutdown before returning private data. Closed connections receive no attempted
reply: HA's fallback can debug-log that payload. Revocation/closure cannot undo
an already admitted COMMIT; the durable original token remains reconcilable by an
authorized client. Cancellation never releases the SQL gate or cancels the worker.
Error codes have an explicit public allowlist and constant text; private exception
content never reaches HA's generic responder traceback handler. No raw operation
or response logging is added. Pinned HA connection/decorator sources below were
rechecked on 2026-10-17; actual Linux dispatch tests remain a required gate.

### Explicit physical/virtual publication

Integration setup registers `vestahome/send` once through HA's WebSocket registry.
HA authentication and `require_admin` precede the async handler. This initial
single-user boundary deliberately permits administrators only; non-admin access
requires a future explicit permission design, not fallback to public endpoints.
No HTTP endpoint, entity attribute, service event or new dependency is added.

The request requires one exact loaded VestaHome `entry_id` and `message`, a bounded
portable logical-message JSON string. Optional strategy/interval/size use the
existing send preflight. Missing/bad input, unloaded/foreign entries and Flagship-
incompatible values fail without network work or disturbing pending verification.
No implicit target, native code matrix, text/VBML source, key or address is admitted.
The logical message is copied into an immutable snapshot before the first await.
The coordinator retains serialization, duplicate-send rejection and one readback.

Successful response contains only `publish_status: acknowledged`; it never means
physical completion or updates Current optimistically. Errors are payload-free
and no request/body/key/upstream exception is echoed. Unexpected exceptions are
contained rather than handed to HA's generic traceback logger. Entry identity and
runtime ownership are rechecked after await; a changed connection cannot return
a fresh acknowledgement. Unload drains the underlying operation; caller-task
cancellation propagates, while child cancellation produces the coordinator's
conservative status. Client disconnection does not guarantee cancellation of an
already admitted POST; no automatic resend or reconnect replay is provided.

Content passes through HA's authenticated WebSocket machinery. It is not written
to ordinary entity state/Recorder or service events by this integration. This is
not a guarantee against HA debug/frame logging, browser tools, automation clients
or host-level capture. Avoid recording raw commands and protect administrator
access. Current-board reads/subscriptions use the additional lifecycle below.

### Cached Current/status and subscriptions

Admin-only `vestahome/current` returns a cached complete portable logical message,
read-success/stale flags, last successful observed-read UTC time, publish status
and readback status. `vestahome/subscribe` acknowledges before its initial cached
snapshot, then emits changes with increasing per-subscription sequence numbers.
Both require an explicit loaded VestaHome entry; neither admission requests a
device read or exposes keys, origins, exception text, draft or native codes.
The timestamp describes an accepted complete read, not a heartbeat, POST or
mechanical-display receipt. Read failure preserves the timestamp and last-good
Current while marking it stale. Acknowledgement never substitutes draft content.

Presentation listeners share normal coordinator polling ownership (including HA's
disable-polling preference). They receive reads only after cancellation/health
fences settle, plus send/readback status changes even when Current is unchanged.
Duplicate identical snapshots are suppressed. Callbacks are synchronous; no
per-listener task, unbounded local queue or new polling loop is created. Fixed
132-cell geometry/vocabulary bound each snapshot; application limits are 16 board
subscriptions per connection and 64 per entry across connections, not firmware
limits. HA still owns transport buffering/backpressure.

Native HA `unsubscribe_events` or connection close removes both callback and
polling ownership idempotently. Entry shutdown closes/detaches streams before
draining network tasks and sends a terminal content-free unavailable event.
Old callbacks are inert after removal; replacement coordinators cannot reuse an
old stream. Clients must explicitly subscribe again after reload/reconnect.
Each update rechecks entry/runtime identity and administrator status; revocation
terminates the stream without further content. No automatic resend or reconnect
replay of Send is introduced. These custom responses/events are not HA entity
state or service-bus events; the existing debug/browser/host-capture caveat applies.

Sources checked 2026-10-16 (documentation only):

- https://developers.home-assistant.io/docs/frontend/extending/websocket-api/
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/websocket_api/decorators.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/websocket_api/connection.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/websocket_api/__init__.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/websocket_api/commands.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/update_coordinator.py

## HA-002 validated connection editing and reauthentication

Reconfigure edits the explicit origin and optionally replaces the key. Omitted or
empty key means keep the saved key; whitespace/control values fail validation.
Reauthentication uses the existing origin and requires an explicitly entered new
key. It never treats HA's initial saved-data callback as newly submitted input.
Users must use Reconfigure to change an address; no physical-identity guarantee
is inferred from successful authentication or a Flagship-shaped read.

Both paths use the same validation/read admission as initial setup, never
enablement, publish or automatic retry. Password fields have no stored-key default
or suggestion. Failure/cancellation does not update entry data or schedule reload.
The form's entry snapshot rejects stale edits if saved connection data changes
while it is open or during verification. Active flow and entry ownership are
rechecked after verification; a dismissed flow cannot save a late success.
Duplicate normalized addresses exclude only the entry being edited and are checked
before/after awaited verification. Host aliases remain an identity limitation.

After success, HA's native update/reload helper updates origin/key together while
preserving entry identity, user title, options and unrelated data. It schedules a
reload even for the same values, allowing an explicit reauth attempt to recover.
Old coordinator shutdown drains reads before the replacement coordinator loads.
A later reload failure leaves the newly verified configuration saved and HA marks
the entry unavailable/retry/auth failed; this is not a rollback transaction against
a remote board changing after verification. No write or irreversible remote action
occurs. Storage, backup and HTTP security limits above remain unchanged.

Release-specific edit APIs and aborted-flow behavior were checked against:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/config_entries.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/data_entry_flow.py

Release-specific API references rechecked 2026-10-15:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/generic/config_flow.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/aiohttp_client.py
- https://developers.home-assistant.io/docs/core/integration/config_flow/
- https://docs.vestaboard.com/docs/local-api/endpoints/
- https://docs.vestaboard.com/docs/charactercodes/

## HA-003 connection entity and refresh control

Combined-save journal streams own their raw descriptor only after successful
stream construction. If construction fails during read, prepare or completion,
the journal closes the descriptor before reporting the existing typed failure.
Prepared bytes, original actor and explicit recovery rules remain unchanged;
there is no implicit retry or rollback after a possibly committed replacement.

Offline enrollment and attribution investigations retain bounded, in-memory
failure evidence before worker redaction. Test exception notes contain only fixed
operation sites, error categories and numeric OS codes; they exclude exception
messages, paths, identities and payloads. The observers rethrow unchanged errors,
restore patched boundaries on exit and create no application log files. Actual
store, worker and precommit authority owners remain in use. Diagnostic evidence
does not establish the cause of an unreproduced historical failure.

The full Settings Boards editor uses the admin-only board-management command,
native config-entry/device/Area adapter and existing strict preferences owner
under one retained admission gate. A separate durable journal coordinates the
combined Save and explicit recovery; completed receipts detect lost delayed
native persistence. Native setup/removal remains separate and explicitly
confirmed. No notification channel is introduced: cards silently consume Current
and can boundedly reattach cached streams after native reload, never replaying a
publication. [BOARD_SETTINGS.md](BOARD_SETTINGS.md) owns the detailed boundary.

The binary-sensor Connection diagnostic reports whether the latest admitted read
succeeded. It is not a continuous ping, physical identity check or delivery receipt.
It stays available with state off during read/auth/protocol failures; last-good
logical board content remains in coordinator memory, never in state attributes.
No message, origin, key or native codes are exposed to HA Recorder by these entities.
The workspace visualization and preview are separate presentation consumers,
documented in FRONTEND.md; they do not put message content into entity attributes.

The diagnostic Refresh button remains available during connection failures, uses
the shared debounced read path and reports a translated, payload-free error if
the read failed. Its timestamp means a press attempt, not verified publication.
It does not publish, enable the API, replace keys or add retries. HA's disable-
polling preference still permits explicit refresh. Coordinator limits and last-
good-state/availability rules remain unchanged.

Both entities have translated names and stable config-entry-scoped unique IDs.
Their common device identifier is scoped to the configured connection, not a
hardware serial or hostname/IP fingerprint. Address/key edits retain that entry's
registry identity; host aliases for one physical board remain undetectable. Device
model is the admitted/configured Flagship shape, not independently discovered
finish/serial identity. User device/entity names remain managed by HA.

Setup forwards platforms after first-refresh admission; failed/cancelled forwarding
shuts down reads/timers, unloads partial platforms and clears runtime ownership.
Normal unload first asks HA to unload platforms. Refused unload retains the live
coordinator; successful unload removes subscribers and drains it before release.
Existing coordinator-only tests explicitly omit platform forwarding, while the
new entity tests exercise real platform/service/registry and reload ownership.

HA 2026.10.1 coordinator/button source and entity contracts reviewed 2026-10-15:

- https://developers.home-assistant.io/docs/core/entity/
- https://developers.home-assistant.io/docs/core/entity/binary-sensor/
- https://developers.home-assistant.io/docs/core/entity/button/
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/button/__init__.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/update_coordinator.py


## Frontend module revisions

Rotation occurrence reconciliation uses stable entry identity in both short eager
and deferred carousels. Preview surfaces explicitly retain their board cells;
native occurrence decorations retain identity only while private/sync flags are
unchanged. Current admitted content is still painted on each render. This is
presentation reuse, not a permission, definition-revision or recovery cache.

Frontend registration computes a content digest over the packaged JavaScript
modules and serves the entrypoint beneath a directory containing that digest.
Relative imports inherit the same directory, so a changed dependency produces
new browser module URLs after the integration restarts. The legacy static path
is also served for existing integrations and diagnostics. The digest covers
public code only.
