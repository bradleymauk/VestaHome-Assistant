# HA-003 saved Library design proposal

The Library dialog hosts Note and Flagship in the same gallery, Saved and
Deleted lists, and category rail. Both use the existing thumbnail and row
templates, inline name editor, Save form, and recovery controls. The Note
adapter binds the product-specific read and write contracts. It displays
verified metadata before requesting the visible frame window. Preview
replies must still match the active view, item, and revision. Note uses the
same connected Library request envelope as Flagship. Its discriminator scopes
the name lookup, frame, and cursor. Combined edits verify one reviewed record
revision. A confirmed overwrite verifies the replacement and the separate
revision-one Deleted archive before clearing the original checkpoint.

Note and Flagship Saved drops advance through the same verified receipt
sequence. Each move uses the captured record revision and the last confirmed
generation. Membership and category counts publish as receipts settle.
Navigation and previews have independent read lifetimes. Stale or incomplete
pages reconcile within the visible scope. An uncertain original stops the
remaining writes and recovery only looks up the dispatched operation.

Note peer moves use the same bounded receipt journal and compact
`library_peer_delta` operation as Flagship. The Note response carries the
active counts visible to the requesting actor at the same generation. It
carries no frames, titles, or Flagship memberships. Scope reads cover
mixed or untracked generations, overtaken responses, and incoming records
whose identity alone cannot establish their metadata or page position.


This is the owner-approved design, not a completed Library, an approved live
storage migration or a frozen synchronization protocol. TODO.md owns approval,
priority and delivery status. INTERFACE_DESIGN.md owns the surrounding desktop
workspace; FRONTEND.md owns the existing editor. Implementation proceeds through
the scoped gates below. No live HA, local key or physical board is
needed to design or fake-test them.

Owner sequencing update (2026-10-17): both drag sorting and bundled graphics must
be completed before the first real-data HA Green UX pilot. The historical
user-only implementation slices below remain valid development staging, not
permission to install an incomplete pilot. See LIBRARY_CATALOG_ADMISSION.md for
the offline catalog admission/implementation sequence; TODO.md owns progress.

## 1. Scope and non-goals

1. One integration-owned content collection per HA installation, shared by its
   authorized administrators, not one collection per physical board/config entry
   or browser. Initially admit Flagship 6 by 22 logical boards only. Select/filter
   by device family, not Black/White appearance or friendly physical-board name.
2. First persistence slice: user-saved boards, categories, stable ordering and
   recoverable Deleted items. A later catalog slice supplies bundled graphics,
   immutable originals and user replacements using reviewed shared identities.
   The first slice must not claim to include Windows' bundled catalog.
3. Save belongs to the workspace. Library selects, previews, organizes, deletes,
   restores and transfers existing content; it has no second new-board Save form.
4. Library access/mutations do not require a healthy board or trigger a device
   read. Retain content if a board entry is unloaded, reconfigured or removed.
   The owner additionally approved a genuine virtual Playground setup on
   2026-10-17, without a board/key; it is not a fake verified physical entry.
   Physical-board setup still requires a successful verification read.
5. No search UI/semantics, templates/prompts/AI UI, mobile gestures, schedule
   execution, History capture, content export/import, pairing or cross-app sync
   is added by this slice. Preserve extension points without placeholder records,
   speculative search fields or an unreviewed network protocol.

## 2. Proposed desktop presentation

Keep Current above editable Preview. Follow the owner-approved WPF command layout:
Library at the left of the command row, Save in its right vertical action rail,
using HA theme colors and existing control sizes. Do not recreate the
removed Row/Column/Type/Copy/Undo/Redo row or add controls to Current that implicitly
save its content. Save means the complete draft, never just the selected bits.

| Surface | Proposed contents and explicit action |
| --- | --- |
| Save modal | Name, category picker, inline validation, Cancel and Save |
| Duplicate confirmation | Existing name/category/type and large rendered existing board; recovery explanation; Cancel and Overwrite |
| Library: Graphics | Category rail with counts; thumbnail carousel above a detailed board labeled Preview; initially user saves, later reviewed bundled graphics too |
| Library: Saved | Flat saved-item list with name/category and the same selection/preview/actions; another view of the same IDs, not a second collection |
| Library: Deleted | Recoverable items and their previews; explicit Restore or confirmed permanent deletion |
| Library footer | Close and `use in playground`; applicable delete/restore actions, with save/error status kept distinct |

The Library is a large HA-themed modal, not another application window. Category
and content panes scroll independently within its usable bounds; thumbnails are
lightweight and detailed previews reuse the read-only board renderer. Selection
never changes the workspace draft. The transfer action is disabled with a useful
reason unless exactly one compatible, validated board is selected. It loads into
Preview as one undoable change, resets the caret, and closes Library. No Send,
Refresh or schedule command follows. An intentional transfer can replace a dirty
draft because its previous complete state is retained by editor undo.

Focus enters the name field on Save and the selected item/first meaningful action
on Library. Nested overwrite confirmation initially focuses Cancel. Escape unwinds
confirmation, then its parent modal, without saving; returning from a nested
confirmation retains name/category drafts. Modal content is inert beneath the
active layer. Focus returns to the initiating control. Close clears transient
selection, errors, category/name drafts and Library deletion-undo state, not
durable content. Clear empty states, accessible names, status/error regions and
minimum-size/normal desktop bounds are required; mobile control remains deferred.

## 3. Save and duplicate-name rules

1. Opening Save starts a fresh name and the protected Saved category, matching
   Windows. Capture the draft's immutable 132-cell message, device family and
   revision. The modal prevents underlying edits. Target/capture invalidation
   must not silently save a different draft or device family.
2. Trim leading/trailing name whitespace; require a nonempty bounded name. Match
   names case-insensitively across every category for that device family. Category
   changes cannot evade a collision. Physical-board configuration names belong
   to a different subsystem; this work does not introduce their overwrite flow.
3. Match Windows' 80 UTF-16-unit name limit and ordinal ignore-case behavior through
   independently consumed shared vectors before implementation. Python casefold,
   SQLite NOCASE and JavaScript locale comparison are not equivalent contracts.
   Preserve display spelling and internal spaces. Trim/control-character and
   supplementary-character cases need explicit parity/validation coverage; do not
   silently normalize imported names or transliterate them into collisions.
4. Save is disabled for blank/invalid input with accessible guidance. The server
   validates again; client checks are not authority. A new name creates a new
   stable ID and category reference in one durable operation. Report Saved and
   close only after commit; Save never publishes.
5. One active matching user item opens the overwrite review of that exact item.
   Show its current category even if the user selected a different category.
   Overwrite retains its ID, name, category, references and list/carousel position;
   the save dialog's category does not silently move an overwritten item.
6. In one transaction, archive a full prior version in Deleted with its own new
   ID, then replace the target payload/capture metadata and advance its revision.
   The recovery copy retains the prior payload, category and capture information.
   A category move or rename is a separate explicit Library edit.
7. Confirmation is bound to target ID/revision, relevant category/catalog state
   and captured draft, not just a matching name. Revalidate under the write gate.
   A competing save/rename/delete/replacement returns a visible stale/conflict
   result and a fresh preview is required; never overwrite a newly found target.
   More than one existing match preserves all records and requires explicit
   rename/resolution rather than choosing the first match.
8. Cancel/Escape changes nothing. Storage failure leaves the old durable record
   and the draft intact, keeps the dialog/error/Retry path available and does not
   report success. This write-through acknowledgement differs from Windows'
   optimistic queue, while preserving its no-data-loss requirement.

Inline rename uses the same namespace and rejects a collision; it does not offer
an implicit overwrite. Moving categories and renaming retain item identity.
Retry after a known rollback revalidates current state. An acknowledgement lost
after commit is reconciled by operation ID; it is not an automatic new save.

Saved-row double-click or the explicit Edit action opens an inline name/category
draft, following Windows' combined edit. Its private `edit` operation validates
both fields against the same captured item revision and commits them together;
it is never a Rename request followed by a Move request. One changed edit has
one new item revision and collection generation, retaining content/capture/order.
Duplicate or reserved names reject the edit without overwrite or partial move.
Catalog replacement rename-away reveals/detaches the original atomically; a
case-only spelling change keeps its own reserved-name link. Cancel, selection/
page/tab changes and close discard only the inline draft, not durable content.
Uncertain replies require original-token reconciliation. After a known commit,
a display-refresh failure must say so and must not invite a second edit.

## 4. Categories, ordering and catalog originals

Categories have stable IDs independent of their mutable names. Saved is protected,
always present and last; empty user categories remain visible. Category names are
trimmed, bounded and unique across the collection, including admitted catalog
categories. Empty/duplicate Add remains disabled or gives inline feedback without
closing the naming modal. Creating a category does not create or save a board.
The Save picker contains existing categories; category creation/management belongs
to Library, avoiding another nested save workflow in the first slice.

Rename updates category metadata, not every board's stored name reference. Empty
category deletion needs no confirmation. Nonempty deletion offers Cancel, Keep
items (move to Saved), or Delete items (archive user boards/hide bundled items).
All affected references, counts and ordering commit together. Category and item
reordering use stable ordered identities, not array indexes as identities.
Offer keyboard-accessible movement alongside drag; cancellation changes no order.
Cross-category moves and drag-to-New-category are later presentation increments
on the same atomic commands, not prerequisites for the first save/load slice.

Bundled graphics, when admitted, occupy the same name namespace as user saves,
including catalog names hidden by local overlays. Their canonical catalog payload
never changes. A colliding save previews the original and offers explicit user
replacement, with an association from stable catalog identity to saved ID. Repeated
overwrite previews the active replacement and archives its prior version. Restore
original archives the replacement and reveals the shipped original atomically.
Rename-away detaches the replacement and reveals the original; Deleted recovery
must not create a second visible item with that reserved name. Catalog upgrades
retain overlays and expose incompatible changes for review.

The package now contains an authenticated immutable manifest of logical boards,
IDs, categories and color variants; it is not yet activated in the Library.
The replacement lifecycle vectors have independent Windows and HA memory
consumers; the declared category/order reference subset is also hash-admitted.
Schema/transaction/UI adoption and complete Windows recovery parity remain
separate gates. Do not parse C# at runtime,
regenerate identities from titles, copy thumbnails as authoritative content or
assume the draft overlay schema already represents Windows' replacement links.
On first catalog activation, any pre-existing user-name collision requires
explicit reconciliation, never silent replacement, deletion or renaming.

## 5. Delete, undo and recovery

Delete key or context-menu Delete archives the selected user item with its ID,
logical board, original category identity/name snapshot, ordering and timestamps.
Deleted is durable across browser/HA restarts; there is no item-count cap or
automatic retention expiry. Do not confuse it with a temporary undo stack.

While Library is open, retain up to five deletion undo actions containing stable
identities and expected revisions, not stale full content copies. Ctrl+Z in the
Library item surface restores the most recent eligible deletion; text inputs keep
their own native undo and the underlying editor history is not invoked. Closing
Library clears only this stack. A purged or concurrently changed item cannot be
resurrected from an old undo entry. Bulk mutations are atomic and restore only the
explicit selection; bulk permanent deletion states its scope and requires consent.

Saved batch archival uses private `delete_selected` with 1–64 distinct active
user IDs and the exact reviewed generation, on both admitted storage owners.
Full selection validation precedes writes; a bundled original or non-active user
rejects the whole operation. One existing transaction archives all records and
linked overlay revision changes, advances generation once and stores a count-only
receipt. Replay returns that receipt before rechecking now-stale state. Archived
contents remain in Deleted with collision-safe recovery; this is not permanent
deletion or an enlargement of the five Graphics undo slots. The UI review lists
the exact current-page names and defaults focus to Cancel. Selection is discarded
on page/category/tab/connection/close changes, not silently expanded across pages.

The private HA adapter's implemented recovery batch is limited to 64 explicit
stable IDs with an exact collection generation, not a stored-item limit. The
current-page selection and all-bundled snapshot are reviewed before confirmation;
no cross-page selection is retained. Originals restore before selected user copies
so recovery does not immediately re-archive a selected linked copy. The original
count-only receipt is replay-safe; names are inspected through bounded point reads
after commit. Explicit current-page permanent deletion now shares the same
bounded generation fence and count-only receipt, with its own named review and
irrecoverability warning. All members must still be Deleted. User payload purge
retains stale-ID markers; original purge affects its overlay, not its package or
reserved name. Active replacements and unselected items remain unchanged. This
private transport does not change the shared naming/identity contracts or schema.

Restore preserves a user item's ID/content. If its name is active/reserved again,
choose the first unused ` (restored N)` suffix within the same type's namespace,
shortening only the base name at a valid Unicode boundary to retain the full suffix
within the name bound.
Never replace the newer item. Allocate/recheck the suffix inside the transaction;
show the actual restored name. Undo follows this same collision rule. If the old
category is missing, restore/recreate its stable identity when valid; if its name
was reused for a different category, preserve the distinction with a unique
restored category name rather than silently attaching to the unrelated identity.

Confirmed permanent deletion removes the recovery payload but retains a minimal
local deletion marker/identity revision for safe stale-command handling and future
sync mapping. Marker data contains no board payload or credential. Do not implement
a sync tombstone feed or automatic marker expiry now. Catalog-original hiding,
restoration and purging are distinct from mutating the installed catalog files.

## 6. Recommended storage and ownership

The isolated database boundary in `library_database.py` implements collection/
protected-Saved ownership, exclusive first-use creation, read-only reopen,
explicit transactional initialization and SQLite-backup verification. It has no
default HA path and refuses active-event-loop calls. Each operation creates/uses/
closes a same-thread connection. Current candidate policy: rollback DELETE journal,
synchronous EXTRA, foreign keys on, trusted schema off, 250 ms lock wait, 64-page
backup steps with a cooperative 30-second default copy budget (explicit per-call
positive override up to 60 seconds). New files request owner-only
permissions (actual Windows ACL/HA directory permissions remain deployment gates).
These are provisional measured-test inputs, not admitted production budgets.
Application ID/schema version/quick-check/collection identity/protected Saved must
validate; foreign, missing, empty, corrupt or future stores are never reset.
Failed new initialization or backup preserves its reserved file for explicit
recovery rather than silently retrying it as first use. No restore/reset or schema
migration is implemented. Tests use temporary stores, including committed WAL
pages, bounded busy failure and injected rollback/deadline outcomes. The selected
default remains DELETE; the WAL test proves backup coherence, not a policy switch.

The private schema also contains one bounded Playground logical message, its
independent local revision and optional last-publication UTC timestamp. Initialize
it blank only inside the same explicit new-store transaction. Startup validates
the complete singleton alongside Library data; missing/malformed content blocks
admission unchanged. Virtual publication uses the same serialized worker and
explicit SQLite commit, with its prior virtual revision checked inside the
transaction. It does not advance saved-Library generation or create a saved item,
receipt/archive/History record. Unknown commit replies reconcile through explicit
local Refresh, never automatic republishing. The shared HA process owns one
virtual target; this does not define sync of Playground state or new sync fields.

The synchronous isolated repository now implements user create/overwrite/rename/
move/delete/restore/purge and category create/rename/removal/recreation/ordering.
Each operation admits one immediate transaction and advances generation exactly
once only when changed. Overwrite archives the complete prior version in the same
transaction; recovery preserves IDs/capture/rank, safely allocates reused names
and recreates missing category identities atomically. Category removal returns an
affected count, not an unbounded collection of private boards. Reorder requests
are exact identity permutations fenced by generation; no-ops preserve all state.

Private schema four stores metadata, category/recovery state, one logical payload
per item and minimal purged-ID markers as separate records. Derived name keys are
UTF-8 bytes of the frozen comparison key (BLOB), not SQLite NOCASE. Partial unique
indexes protect active category names/positions and active device-family item
names. Identity, lifecycle/category membership and local rank indexes serve the
currently admitted operations only; no search fields/FTS or sync schema is chosen.
An 8192-byte logical payload guard exceeds the canonical 132-cell vocabulary's
serialized size; it is not a Saved/Deleted item-count limit. Item and category IDs
cannot be reused after purge/removal. Category positions move through a disjoint
temporary range inside the transaction to satisfy immediate unique constraints.

No whole-Library snapshot is loaded for a command. Single-record reads validate
stored names/keys, logical payloads, timestamps and identity references; indexed
name probes allocate recovery suffixes without materializing the namespace.
Explicit integrity inspection/backup performs structural checks; command headers
avoid repeating a full quick-check on every point operation. Startup semantic
admission remains a runtime gate. Restored-name probe count is
bounded by the current namespace cardinality, not a product content cap.

Schemas one through three were undeployed private prototypes. They are rejected
unchanged as unsupported, not auto-migrated, reset or imported. Schema four is also
private test evidence, not a deployed compatibility or synchronization contract.
No schema change to an installed store is authorized; eventual migration still
requires its own verified coherent backup/admission and interruption tests.

A fresh-file schema-five catalog owner is documented in
[LIBRARY_CATALOG_STORAGE.md](LIBRARY_CATALOG_STORAGE.md). The installation selector
now uses it for new stores, preserves schema-four stores unchanged and readmits
schema-five stores only after full validation. It never upgrades schema four. Its transaction rules
cover replacement/recovery and mixed category/order behavior. The separate private
candidate owner now admits receipts, bounded combined pages/counts, narrowly
guarded native journal recovery and semantically verified snapshot backups.
Required local combined probes now run through 5k, with additional committed-WAL
backup coverage and no change to the default journal policy. Hosted/installed
platform evidence and live installation remain separate.

The receipt/page candidate now implements the following local engineering limits,
not a public wire protocol, sync schema or Saved/Deleted capacity limit:

- Explicit prepare reserves a collection UUID + monotonic sequence + random nonce,
  bound to SHA-256 of the bounded canonical command/arguments. Argument spelling
  is preserved; equivalent positional/keyword calls share a fingerprint, but a
  changed name/message/revision is a different request. No raw request is stored.
- Execute commits the mutation and original outcome metadata in one transaction.
  Repeated execute/reconcile returns original generation, up to two ID/revision
  references and an optional affected count, not newer records or board payloads.
  Known rolled-back/validation failures leave the reservation pending, not a
  committed success. An explicit retry may later pass changed external conditions;
  it may not change the request. Preparing a new token is a separate new action.
- Retain the latest 256 reservations, including pending tokens. The persistent
  sequence fences evicted tokens: operation_expired never executes old work again.
  The window is count-based, not time-based. Lost prepare replies can consume slots
  but cannot mutate content. No automatic retry, clock expiry or background trim.
  Receipt results have a 2048-byte database guard. Requests are limited to 256 KiB;
  exact reorder inputs to 5000 canonical UUIDs. This exceeds the current recurring
  test ceiling; it is not a Library capacity limit. Larger
  commands fail explicitly; never truncate or silently chunk. No new partial-order
  or sync protocol is chosen. Admission/commit are measured at 1k/2k/2.5k with broad
  16 MiB traced-Python and 15-second regression guards, not UX SLAs.
- Item pages use rank descending/UUID ascending keysets; category pages use stored
  position/UUID ascending with Saved last. Default 32, maximum 64 summaries, one
  lookahead row, no OFFSET or list-all. SQL bounds returned metadata fields and
  excludes logical payloads. Get-by-ID remains the separate complete-board read.
  Cursors bind collection, content generation and query scope (category/lifecycle).
  Intervening mutation rejects stale continuation; reservations alone do not change
  content generation. Cursors/results are immutable and redact repr.

The async owner/startup validator now complement the receipt/page candidate.
Large-collection/crash measurements and isolated host lifecycle admission precede
HA command/UI wiring. A returned result follows
COMMIT; a generic unavailable error is not proof of rollback. Tests now simulate
a lost reply after actual COMMIT and reconcile through reopen, plus concurrent
same-token calls, precommit rollback, expiry, payload-free pages and backup.
They do not prove physical power-loss behavior or admit a production write queue.
No new database is installed on the HA Green. Transaction/snapshot and keyset
reasoning follows primary SQLite documentation:
[transactions](https://www.sqlite.org/lang_transaction.html),
[scrolling queries](https://www.sqlite.org/rowvalue.html#scrolling_window_queries).

The startup/lifecycle boundary adds the following admission rules without a reset
flow or a client command. No store has been installed on the owner's HA Green:

- Startup first opens only an existing store, read-only, in one coherent transaction.
  Validate the exact private tables/indexes (allow SQLite-owned planner statistics),
  quick-check/foreign keys, normalized name keys, complete logical messages/UTC
  metadata, category order/lifecycle references, identity separation, rank counters
  and the complete retained receipt window/results. Referenced receipt revisions
  may be older than current/purged records, never ahead. No mutation, migration,
  fallback, deletion or application-level repair is performed on failure. Abrupt-
  process tests exposed the need for native hot-journal recovery: only SQLite's
  specific SQLITE_READONLY_ROLLBACK error permits one mode=rw existing-file retry,
  after checking the fixed SQLite header, private application ID and current schema.
  SQLite acquires its own locks and rolls back the journal before semantic checks;
  application content/schema DML is still forbidden. Foreign/old-schema headers,
  arbitrary read-only errors and failed recovery never trigger a broader retry,
  migration, fresh store or manual journal deletion. See measured acceptance and
  remaining gates in [storage validation](LIBRARY_STORAGE_VALIDATION.md).
- Stream identities in batches of 64 and decode one board at a time; reject
  oversized metadata in SQL before Python materialization. No collection-sized
  board snapshot or identity set. A cooperative 30-second worker validation budget
  uses SQLite progress interruption plus checks between Python records. Timeout
  means incomplete admission, not an empty Library. This provisional budget must
  be measured against owner-selected 1k/2k/2.5k workloads; it is not a content-count cap.
- The async service is loop-affine and requires a host-supplied executor adapter
  whose awaitable completes only when the callable has finished. All filesystem,
  SQLite, request hashing/serialization and semantic scan work stays in the worker.
  A bounded immutable argument snapshot is taken at admission so a caller cannot
  mutate a queued reorder list. There is at most one owned executor job and no
  waiting queue; competing reads/writes/start attempts receive library_busy.
- Startup states are new/starting/ready/failed. Mutations/reads are unavailable
  until validation succeeds; failed admission can explicitly Retry. A storage or
  unexpected worker failure disables admission until startup validation is retried;
  normal domain conflicts/invalid names do not disable the Library. No automatic
  replay/new token is performed. Detached failures return safe code-only internal
  outcomes, not unobserved task exceptions or traceback/private callback content.
- Close moves immediately to closing, rejects new work and shields the retained
  worker from caller cancellation. Default wait is 5 seconds, configurable per
  call up to 60; timeout reports library_shutdown_incomplete. It neither cancels
  the SQL job nor closes its connection from another thread, releases admission,
  restores a backup or claims rollback. A later completion closes the owner; a
  cancelled close waiter can retry waiting. The host must drain before disposing
  its executor/event loop; unexpected cancellation of the private worker fails
  closed rather than falsely reporting a drain. Each SQL call still closes its
  own connection on its worker thread. No new dedicated executor is installed.

Foundation tests use actual temporary SQLite worker threads with the established
socket-free loop and a test-only bounded polling adapter. Separate isolated HA
tests use the normal host loop and async_add_executor_job. Neither accesses the
owner's HA, keys or board. Cancellation ownership follows the pinned Python
[shield/task rules](https://docs.python.org/3.14/library/asyncio-task.html#shielding-from-cancellation).

The integration setup now owns a dedicated SQLite file using Python's standard
sqlite3 adapter, behind an async Library service and UI/network-independent domain
validation: hass.config.path("vestahome", "library.sqlite3"). Registration is per
HA process, not per board entry. First use requires this worker to exclusively
create the private vestahome directory (request mode 0700) and reserve the new
database (0600). An already existing directory, even empty, is prior-use evidence:
missing, partial, corrupt or unsupported files fail closed, without automatic
creation, migration or reset. Reject a non-directory/symlink data directory or a
nonregular/symlink database. Failed initialization retains all evidence for explicit
recovery. Deleting the entire private directory outside the app also deletes its
first-use evidence; external filesystem changes are not an admitted recovery flow.
Windows ACLs and actual HA-backup inclusion still require deployment validation.

HA async_setup registers one retained owner and a one-shot integration-stop
listener before awaiting startup on HA's executor. Repeated/concurrent setup
reuses that owner; caller cancellation cannot strand a second service. Startup
failure retains safe status and does not disable unrelated board/frontend setup.
Board unload/removal never closes the Library or deletes content. Normal HA stop
closes admission and waits up to 60 seconds, within the pinned HA 2026.10.1 stop
stage's 100-second budget. Timeout retains ownership and records only a safe error;
it cannot force rollback, cancel SQL or guarantee survival of a later forced host
termination. No lifecycle Information logs, paths, payloads or exception inputs
are emitted. Source: [pinned HA lifecycle](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/core.py).

The separately approved virtual Playground adds board-free config-flow onboarding.
The independent admin command now uses this retained Library owner; the registration
alone does not prove the permanent frontend or deployed backups. The user-only
frontend is now implemented against the authenticated owner; installation remains
separately authorized.
The hosted synthetic demo remains memory-only. Never use Recorder tables, another integration's .storage file, a
Windows database over Samba or browser localStorage/IndexedDB as the durable owner.

SQLite supports record-level transactional changes and future indexed retrieval.
HA Store is appropriate for small independent metadata but would otherwise require
whole-Library JSON rewrites. XML changes syntax, not this tradeoff. The choice is
an engineering recommendation, not an HA requirement or a dependency admission.
Do not share database schema/files between the independent applications.

| Conceptual record | Required responsibility, not frozen SQL/wire fields |
| --- | --- |
| Collection metadata | Local schema version, stable collection identity and coherent generation |
| Saved item | Stable UUID, device family, original display name, category ID, complete logical message, UTC capture metadata, revision and lifecycle |
| Category/order | Stable category ID/name/protection, category order and local item order |
| Recovery state | Complete trashed content, original reference/name snapshots and deletion metadata; distinct identity for overwrite backups |
| Catalog overlay | Stable catalog asset/revision plus visibility, category/order override and explicit replacement association |
| Operation receipt | Bounded request identity/result metadata committed with the mutation for lost-acknowledgement reconciliation |
| Deletion marker | Minimal identity/revision needed to reject stale mutations after payload purge |

Store indexable metadata as records and a validated logical board as one payload,
not 132 independently synchronized cell rows or a single opaque Library snapshot.
Add indexes only for current identity, namespace, lifecycle, category and stable
paging workloads. Normalized comparison keys are derived/versioned and replaceable;
do not choose FTS, ranking, tags, tokenizers or search scope now. No Saved/Deleted
count cap, trimming or silent eviction. Bounded pages, byte budgets, caches and
work queues control resource use; measure numerical budgets before admission.

All filesystem access, SQLite connections, migrations, serialization and query
work run off HA's event loop. Initially recommend serialized executor operations
with a connection created/used/closed in the same worker invocation and one
explicit transaction per mutation. Do not rely on HA executor thread affinity or
disable sqlite3's same-thread check to share a connection. Parameterize SQL, enable
foreign keys, explicitly select/test transaction, lock-timeout, journal and
durability settings, and roll back failed units before closing the connection.
Connection-per-operation versus a dedicated worker is an implementation benchmark
gate; no additional worker/library is installed by this proposal.

The HA-process Library owner is separate from board coordinators. Serialize
initialization and writes, use immutable results and revision-checked changes,
and publish new list generations only after durable commit. Reads use bounded
stable pages; changed generations require refresh/restart of stale pagination.
Do not hold an unbounded waiting queue. A metadata-only invalidation subscription
may tell open clients to refetch; it must not broadcast private boards on HA's
general event bus, create entities or depend on board polling.

An executor await being cancelled does not prove its worker stopped or rolled
back. An admitted transaction remains owned/tracked until its outcome is known;
cancellation cannot release the write gate early. Browser detach discards stale
UI replies but cannot claim a committed save was cancelled. Shutdown closes
admission, drains tracked work and only then disposes resources. Timeout must not
close a connection or restore a backup under a still-running worker. Test the
committed-but-unacknowledged case and reconcile by the original operation ID.
Receipt retention/size and explicit expired-result behavior are admission gates,
not permission for an unbounded receipt table or blind replay after expiry.

Missing store on proven first use may create a fresh Library. Unreadable/corrupt
or future-version content must not become an empty successful Library. Preserve
originals, disable mutations and show Retry/restore guidance. Before schema change,
make and verify a coherent private backup; use SQLite backup facilities or a
verified quiescent copy, not a live main-file-only copy. Validate migrations and
restart interruption. Reset with backup is a separate explicit recovery action,
never an automatic corruption fallback. Review actual HA backup inclusion and
restore consistency on the selected HA baseline before deployment; no at-rest
encryption guarantee is inferred from a private path. Never place user content
or backups under publicly served www.

## 7. Authenticated command and future sync boundaries

Admin-only Library list/get/create/overwrite/rename/move/delete/restore/
purge/category/order operations now use the existing authenticated HA WebSocket
boundary. ARCHITECTURE.md owns the private vestahome/library envelope and its
limits; it is not a frozen cross-application/sync protocol. FRONTEND.md owns the
implemented permanent user-only panel and its remaining presentation increments.
Recheck authorization, collection lifetime, object revision and payload at each
operation. Requests address content/category identities, not keys, endpoints or
HA entity names. Saving/loading must not require a live board entry; sending
still uses the separate existing coordinator and compatibility admission.

Responses distinguish committed, conflict/stale, invalid, unavailable and known
rollback/unknown acknowledgement; no private board/name/database exception enters
logs or diagnostics. The frontend never records optimistic success, retries an
unknown commit as a new operation or replaces an active modal/draft from a late
response. Preserve HA debug/browser-frame privacy caveats from ARCHITECTURE.md.

The parent spec remains authoritative. contracts/locks/contracts.lock.json admits the Library
naming/Unicode recovery cases and protected Saved identity alongside the existing
message/composition/animation contracts, not a complete Library/sync schema.
Before portable Library adapters/catalogs are implemented, review and freeze the
small applicable shared contract/vector subset and import it through the existing
authenticated process. Do not copy the entire unfinished sync protocol or bump
the baseline merely to make a proposed design look interoperable.

Known gaps requiring that contract pass:

1. Unicode naming and the protected Saved identity now have an admitted small
   shared contract, frozen data and independent .NET/Python/JS consumers. Shared
   recovery-name cases now exercise actual Windows, Python domain and JS prototype
   restore paths. Complete lifecycle/category/catalog parity remains separate.
2. User-only category recreation/removal/local order now have an admitted reference
   contract and synthetic Python traces. Remaining catalog identities and actual
   Windows category/order conformance stay separate; do not claim complete parity.
3. Saved-versus-bundled name ownership and catalog-to-replacement association:
   the current candidate catalogOverlay payload lacks that explicit association.
4. User-only recovery-copy identities, lifecycle/revisions, capture/archive times
   and grouped category mutations are covered by the pure reference. Durable
   atomicity, receipts, migration and cancellation remain adapter/service gates.
5. User-only explicit ordering is defined locally, with overwrite retaining rank.
   Reconcile any later sync ordering independently; local ranks are not synced.

Library/storage operations remain independent from future pairing transport,
credential provisioning and schedule execution. Preserve stable IDs/revisions
through later migrations. Do not invent authoritative coordinator revisions or
outbound sync messages now; when sync resumes, content/outbox and incoming-batch/
checkpoint atomicity must be admitted together. Search choices remain deferred.

## 8. Proposed implementation sequence and acceptance

1. Owner approved this scope/presentation/storage recommendation. Complete the
   small shared behavior/identity/vector admission above; no runtime storage or
   schema adoption before that gate. No live access required.
2. Build pure Library domain commands and a substitutable memory repository with
   synthetic tests for names, IDs, duplicates, stale confirmation, recovery and
   category references. Prototype Save/Library presentation with synthetic data;
   clearly label it transient, not a browser-persisted Library. No live access.
3. Implement/measure the private transactional adapter in temporary stores;
   test failure/reopen/crash/cancellation/backup/migration cases. Use synthetic
   1000/2500/5000-item workloads, not product caps (owner reduced the recurring
   test ceiling to 5000 on 2026-10-17). No owner content/live access.
   The admitted user-only lifecycle subset is sufficient for this isolated adapter
   work; do not block it on the separate bundled-catalog manifest or adopt catalog
   records, replacement links or the draft sync protocol as a shortcut. Bound
   receipts/queries/admission and prove failure outcomes before production wiring.
4. Add authenticated HA command ownership and wire desktop UI. Prove duplicate
   creation races, atomic overwrite+recovery, idempotent lost-ack reconciliation,
   stale/expired receipts, revocation, bounded paging/cache and shutdown drain.
   Reuse existing isolated HA/Chromium/Firefox gates; no new browser project.
5. Separately admit the bundled logical catalog and replacement flows after its
   shared manifest/vectors exist. Test Candle across Saved/Birthday, hidden
   originals, repeated overwrite, rename-away, restore original and purge/reopen.
6. Owner reviews the static synthetic demo only after explicit approved file
   update; actual private-store installation/backup/restart testing needs separate
   live HA authorization. A physical board is unnecessary for Library behavior;
   real Send/readback remains separate and still needs a board/permission.

Across the slices require Cancel/Escape/focus/draft retention; 80-unit/Unicode and
blank-name cases; all-category collisions; normal and minimum desktop geometry;
no-op and failed saves; identity/category/order preservation; original recovery
when names/categories were reused; five-deletion undo versus durable Deleted;
purged/stale undo rejection; no partial bulk commit; no content/secret logging;
and zero device reads/sends from every Library operation. Actual screen-reader
and operating-system clipboard evidence stays distinct from synthetic CI results.

## 9. Evidence and source references

Design inspected 2026-10-16 against parent commit e828316 and HA commit 0163606.
Parent references are read-only evidence, not HA runtime filesystem dependencies:

- docs/architecture/STORAGE_AND_SYNC.md (named-save recovery and storage split).
- docs/architecture/SDS-v1.md and requirements/NON_FUNCTIONAL_REQUIREMENTS.md.
- spec/content-sync.md, content-sync-protocol-draft.md, content-sync.schema.json
  and content-sync-identities-v1.json (draft, not an implemented protocol).
- PlaygroundViewModel.SaveDialog.cs / GraphicOverrides.cs and
  PlaygroundLibrarySession.cs / GraphicOverrides.cs (actual Windows behavior).
- BACK-060 records the owner-approved duplicate/overwrite/recovery policy.

Primary technical references checked without executing examples/installing tools:

- [HA blocking-I/O guidance](https://developers.home-assistant.io/docs/asyncio_blocking_operations/):
  off-loop blocking work; this is not endorsement of a particular Library engine.
- [Pinned HA Store implementation](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/storage.py):
  versioned JSON storage and serialization options, not indexed record storage.
- [Python sqlite3](https://docs.python.org/3.14/library/sqlite3.html): connection
  thread ownership, explicit transactions, parameter binding and backup support.
- [SQLite atomic commits](https://www.sqlite.org/atomiccommit.html) and
  [backup API](https://www.sqlite.org/backup.html): transaction/backup mechanisms;
  deployed filesystem, power-loss and HA-backup behavior still require validation.
- [Python cancellation/shielding](https://docs.python.org/3.14/library/asyncio-task.html#asyncio.shield):
  async caller cancellation is not evidence of executor transaction rollback.
