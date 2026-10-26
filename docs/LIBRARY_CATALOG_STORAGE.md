# Bundled catalog SQL storage

This is the internal schema-six catalog owner, not a
live installation, migration or portable database contract. The installation host
now selects this owner for fresh schema-six stores and readmits existing ones;
existing schema-four stores keep their user-only owner. The catalog initializer
still refuses existing stores. No live HA deployment is implied.
TODO.md owns delivery status and validation evidence.

Schema six adds catalog_deletions(id, deleted_utc), written atomically with a
bundled visibility change and cleared on restoration. Dates are canonical UTC;
existing user deletion timestamps remain in items. Schema five has an explicit
[offline upgrade with verified backup and guarded inverse](CATALOG_UPGRADE.md);
startup still rejects it and never silently upgrades, resets or falls back.
Other earlier catalog formats are unsupported. Existing schema-four stores remain on
their separate user-only owner. Older schema-five references below are historical.

## Record ownership

`library_catalog_schema.py` extends the existing schema only inside a caller-owned
fresh-file transaction. It creates the seven admitted catalog categories alongside
Saved, thirty immutable registry rows and thirty local overlays. All original
132-cell messages and color variants remain in the authenticated packaged
`graphic-catalog-v1.json`; no original payload is copied into SQL.

- `catalog_state` binds the candidate to one catalog identity, revision and exact
  manifest SHA-256. A changed manifest requires separate admission, not fallback.
- `catalog_assets` records stable asset/preset identity, frozen original name/key,
  original category and default rank. It is checked against package data.
- `catalog_overlays` records local revision, category, rank, hidden/purged state
  and an optional unique saved-item replacement association.
- Existing category/item tables retain their independent user/recovery records.
  Original IDs must not collide with user/category/purged-item identities.

The initializer does not reserve paths, commit, upgrade, repair or reset files.
Its caller owns rollback after failure and full validation before commit. Original
ranks reserve the initial thirty slots; later user allocation uses the existing
monotonic rank counter. Saved remains last and protected.

## Validation and transaction boundary

The existing read-only validator accepts an internal explicit `catalog_text`
argument for this candidate. Without that argument its schema-four behavior is
unchanged. Both modes retain exact SQL-object checks, integrity/foreign-key checks,
complete user/Playground/receipt validation, bounded scans and the unchanged
cooperative deadline. Candidate validation additionally verifies the registry,
manifest hash, overlay references/visibility/ranks and reserved-name ownership.
It rejects an active user with an original's name unless explicitly linked to
that original. Hidden and purged originals keep their reserved names.

`library_catalog_records.py` supplies transaction-local point reads, overlay
writes, metadata-only mixed ordering and coordinated category retirement. Calls
must be off the active event loop and
inside one same-thread transaction. Revision and generation fences reject stale
or Boolean inputs. A current no-op changes neither revision nor generation.
These primitives never commit or increment generation themselves: the
repository owner must serialize admission, roll back failures, advance generation
once for a changed command and acknowledge only after COMMIT.

The private saved-item `edit` command combines name and destination under one
expected revision. It retains payload/capture/order and advances one revision
for a changed edit. Name reservation, replacement-link updates and rename-away
original reveal share that transaction; no-op edits retain the generation.
Disposable abrupt-exit probes cover post-overlay, post-item-write, pre-COMMIT and
post-COMMIT boundaries, reopening the old complete state or the original complete
receipt. This is process-exit evidence, not physical power-loss certification.

`domain/catalog_mutations.py` reuses the user-record mutation owner for original
review/confirmation, first/repeated replacement, rename-away, linked deletion/
recovery/purge and explicit restore-original. It is independent of SQL and HA.
Reviews bind the complete existing board, catalog/overlay/user revisions and
collection generation. Repeated replacement retains the complete prior user
record in Deleted; renaming away reveals the original atomically. Recovery
probes indexed user names plus the fixed reserved original namespace, allowing
only the still-linked hidden original's own reserved name. Allocation cannot
reuse an original identity. Purging detaches a link before deleting its user row
inside the same transaction, preserving foreign-key integrity.

The private `restore_selected` batch reuses this owner and the legacy owner with
an exact generation and 1–64 distinct stable IDs. It validates all requested
lifecycle states before writes, restores originals before user copies, and commits
once or rolls everything back. Jointly selected linked copies receive free names
after original detachment, rather than being immediately archived again. Existing
receipts retain only the affected count, so replay cannot repeat recovery or grow
the two-reference result budget. The catalog-only `deleted_originals` read returns
fixed registry/overlay metadata for at most thirty recoverable originals, without
reading user payloads; it is not a general unpaged Library API. See FRONTEND.md for
captured review, page-selection scope and unresolved-result behavior.

`purge_selected` shares the 1–64-ID/exact-generation private batch boundary and
count-only receipt. Prevalidation rejects active, purged, missing or duplicate
members before writes. Original overlays are purged before selected user copies;
purging a linked user detaches its association in the same transaction. An active
replacement is never implicitly included. A lost reply replays the original
receipt, not the deletion. Owned child-process probes exercise mid-overlay,
pre-COMMIT and post-COMMIT exit/reopen/retry. This is not physical power-loss proof.

The same owner handles exact mixed original/user permutations and drag-to-new-
category. Hidden/Deleted/missing/foreign/duplicate IDs are rejected; exact no-ops
preserve revisions and generation. Rank updates write only metadata and do not
scan user board payloads; a linked replacement receives bounded point validation.
Linked replacement ordering/moves also fence its overlay review. Category keep/
empty moves every original assignment to Saved, including hidden/purged ones;
prior Deleted users retain their old category identity. Delete hides visible
originals and archives active users under one UTC timestamp. Removed category
identity/position/name metadata is retained. Original/replacement/rename-away and
user recovery recreate the required category atomically with collision-safe
names, never merging a newer same-named category. Failure rolls back category,
link, payload, rank, revision and generation changes together.

Synthetic tests consume all admitted lifecycle steps and the four declared
Python category cases through actual SQL operations and reopened files. This
does not expand the separately declared Windows subset or prove browser
interaction, power-loss or combined-scale behavior.

## Candidate repository, receipts and reads

Saved detail pages combine `users_only=True` with optional `include_details=True`.
The latter is an exact Boolean admitted only for active user pages (also on the
legacy owner). The user-page query adds SQL-bounded UTC/category-name/key columns;
category names use indexed point subqueries in the same read snapshot. Python
reuses canonical timestamp and normalized-name/key checks, failing closed on
corrupt/oversized/missing metadata. Results remain at most 64 entries plus one
lookahead, contain no payloads and preserve existing cursor scopes/order. Neither
combined/original pages nor category/Deleted queries admit the detail shape.
No schema, migration, write or separate category-name cache is introduced.

Saved `delete_selected` reuses the existing user-only archive operation for an
explicit bounded active-user selection. All IDs/lifecycle/generation are admitted
before the first write; original registry IDs fail user-record admission. Every
selected saved record and linked overlay revision update belongs to one existing
receipted transaction. Original hidden state and replacement links remain intact;
no bundled original is restored or purged. The receipt returns only the affected
count. Rollback, lost-reply replay and actual abrupt exits after the first archive,
linked overlay update, before COMMIT and after COMMIT are covered in disposable
stores. No new schema, migration, SQL owner or runtime dependency is introduced.

`library_catalog_repository.py` now owns explicit read-only startup admission,
per-operation same-thread connections and immediate write transactions for the
candidate only. A failed startup revokes admission. It never initializes, upgrades
or resets a file, and is not selected by the current HA host. Every changed
command advances generation once; replies are returned only after COMMIT. SQL/OS
failures return a safe payload-free error. There is no implicit command retry.

`library_catalog_receipts.py` uses the existing bounded operation-token window
and result format. Its separate explicit allowlist and fingerprint namespace do
not enlarge the default schema-four command API. Original confirmation binds both
the complete existing review and captured new draft into a bounded fingerprint;
only the hash, token and small committed result are stored in receipts. No names
or board payloads are retained there. The result contains generation and at most
two identity/revision references, or a category affected count. Schema-five
startup additionally verifies original-overlay references; user/category/marker
reference checks remain unchanged. An expired token or mismatched request never
executes. A retained committed token returns its original result before checking
now-stale command revisions, without repeating user creation/archive work.

`library_catalog_pages.py` provides generation-fenced, keyset-paged combined
metadata reads. It fetches at most 65 rows to return at most 64 entries and an
opaque continuation. Its cursor scope is separate from user-only pages and from
active/Deleted/category queries. SQL guards bound metadata before materializing
it; original-versus-user identity is explicit. Visible originals and active users
form the active list; hidden, unpurged originals and Deleted users form Deleted.
An active replacement hides its original from the active list, not from explicit
original recovery. Purged originals are excluded from ordinary Deleted.

The optional exact-Boolean `users_only` projection selects user records before
keyset ordering/LIMIT through `library_pages.page`, then tags bounded summaries
as non-original. Category pages keep all active category identities/order, with
only indexed user active/Deleted counts; they do not read original overlays.
Their distinct catalog-user-items/catalog-user-categories cursor tags preserve
collection, generation, category/lifecycle, canonical counter and position fences.
Default combined queries remain unchanged; schema-four wire requests do not
accept this catalog-only flag. These are read-only projections, not stored views
or a schema/migration/capacity change. Metadata authorizer tests reject payload
and overlay reads while traversing user pages/counts. Regular scale probes also
measure user-projection pages/counts and independently traverse all active users
under the existing time/allocation guards.

Category pages reuse existing ordered/protected-Saved metadata admission and add
indexed overlay counts inside the same transaction. Global counts retain archives
assigned to removed categories, even though those categories are absent from the
active sidebar. Board payload columns are never read by item/category pages or
counts; full user/original contents are obtained separately by point lookup.

Temporary-store tests cover lost post-COMMIT replies, pending pre-COMMIT failures,
same-token competing execution, expiry, no-op generations, review/draft mismatch,
original-reference validation, schema isolation, cursor scope/staleness, removed-
category counts and payload-column-denied listing. These establish the private
candidate behavior only, not HA wire/browser installation.

## Guarded native recovery and verified backup

Startup remains read-only unless SQLite specifically reports
`SQLITE_READONLY_ROLLBACK`. Only then does the owner check the existing file's
SQLite header, application identity and candidate schema before one existing-file
writable reopen. SQLite alone interprets/rolls back its journal. Once native
recovery completes, `query_only` prohibits application writes during full semantic
admission. Other read-only errors, foreign/old schemas or failed validation do not
trigger reset, migration, a second recovery attempt or admission. The default
schema-four owner still uses its original version-specific guard.

Candidate backup reuses the native SQLite copy boundary with an exclusive target
reservation, 64-page copy steps and unchanged bounded copy deadline. A read
transaction holds the validated source snapshot through copying. The destination
is then checked read-only for complete catalog/user/Playground/receipt semantics
and matching collection identity/generation before success is returned. Existing
targets, including the source, are never overwritten. Interrupted/failed targets
remain preserved but unacknowledged; no automatic cleanup/retry conceals failure.

Owned child processes are terminated without Python rollback/finally at actual
before/after-COMMIT, archive, overlay-detach, category-update and native-backup
points. Reopen checks preserve coherent payloads/links, pending or committed
receipts and once-only retry behavior. Other tests check header guards, rejection
of validator DML, verified-copy reopen, backup deadline failure and target/source
preservation. This is abrupt-process evidence on synthetic rollback-journal
fixtures, not physical power-loss, filesystem fault or installed HA proof.
A separate WAL fixture retains an older read snapshot while repository writes
commit, proves native backup includes the newer journal pages, and checks corrupt
source rejection preserves main/journal bytes without creating a destination.
This is backup coverage, not WAL crash certification or a change from DELETE.

## Combined workload gate

`tools/validate_library_storage.py` now requires both user-only and combined
catalog/user regular/concentrated workloads at the current 1k/2k/2.5k sizes.
There is no optional catalog branch or larger recurring workload. Combined sizes
include the fixed thirty originals; the remainder are synthetic user records.
Bulk fixture SQL is not a public ingestion or save-throughput benchmark.

Regular combined probes retain the eight installed categories, long Unicode
user names, longest canonical logical payloads, active/Deleted users and a full
window of pending/committed receipts. They stream every identity through bounded
pages, compare exact counts/order, exercise first/repeated replacement and replay,
and reopen a semantically verified native backup. Concentrated probes put every
original and user in Saved, reject incomplete/duplicate/foreign/stale permutations,
then verify exact mixed identity/revision ordering, replay and no-op admission.

The existing startup/page/mutation/traversal/order memory and time guards remain
unchanged. Source-specific measurements/status live in TODO.md; local Windows
results do not establish HA Green or hosted Linux performance. Reports contain
only synthetic counts/timing/allocation/size metrics, never names, paths or boards.

## Catalog worker command adapter

`library_catalog_wire.py` now supplies a separate explicit request/response
allowlist for an injected catalog repository. Shared parsing still rejects
duplicate/unknown members, malformed messages and noncanonical decimal counters
before SQL. Catalog item pages explicitly identify original versus user saves;
their distinct cursor scopes cannot enter the old user-only adapter.
`get_original` returns immutable installed content plus local visibility/link
metadata. `review_original` and normalized `find_original` return the complete
captured review, including all relevant decimal-string counters and optional
linked target identity/revision. `replace_original` requires that exact reviewed
shape plus a captured complete draft. Generic user create/overwrite/delete do
not bypass original ownership or confirmation.

The existing single-worker Library service selects this adapter only for an
explicit `CatalogRepository` instance. It does not infer capabilities from wire
input, call arbitrary requested methods, install another worker, or broaden the
default schema-four adapter's commands/cursor scopes. Parse/hash/SQL/serialization
remain on the retained worker. Caller cancellation keeps the gate owned through
COMMIT; reconciliation and exact-token replay remain explicit. The WebSocket
boundary's safe error allowlist now includes catalog confirmation/review/lifecycle
errors; its existing admin, request-lease and privacy checks are unchanged.

Candidate repository methods also adapt existing category/name point lookups and
virtual Playground reads/publication to the same transaction owner. Virtual
publication changes neither Library generation nor catalog/user content and
performs no provider call. Injected-host/service tests exercise serialized catalog
requests, off-loop parsing, cancellation/reconciliation and normal shutdown;
they are not installed HA WebSocket/browser proof.

The memory reference is not instantiated, serialized or used as a collection-size
runtime cache. Only the fixed packaged catalog is retained by the point adapter.
The installation host now constructs the conservative installation selector. Its admin-only
status/retry responses now advertise a content-free boolean catalog capability,
derived from the actual repository type, not client input or record names. The
frontend clears it on connection replacement and accepts only the corresponding
typed item responses and cursor scopes. Original point reads never enter user
get/edit/delete paths. The bounded visible carousel admits mixed original/user
content without a collection payload cache. Save checks reserved original names
before user collisions, displays the captured existing original/replacement board,
and binds that complete review plus the immutable draft to one receipted command.

Original hide/move/purge/restore and drag-to-new-category carry the captured
generation. Mixed ordering uses the existing exact metadata permutation. Rename
is unavailable for immutable originals. Restoring an original is Cancel-first
and explains that an active saved replacement is archived. Five session undos
retain typed references only; original undo re-reads revision/visibility/link and
refuses to archive a replacement implicitly. Lost replacement replies still use
explicit reconciliation/exact-token retry, never a new operation.

These client/panel tests use synthetic command replies; actual SQL/worker tests
remain separate evidence. No live host, integration, database or demo is activated
by this frontend wiring. Installed rendering/authenticated round-trip verification
remains required before the pilot.

## Fresh installation and existing-store selection

`library_installation.py` shares the established exclusive-directory/type guard
with the legacy first-use owner. Only the invocation that creates the private
directory can reserve a new store. Its fixed package manifest read is bounded
before strict parsing, with no client-supplied path. Creation reuses the same
exclusive file reservation, private permissions, DELETE journal and synchronous
policy. Catalog schema/registry/overlays and full semantic validation complete
inside one explicit transaction before COMMIT. Failures preserve the directory
and partial file; Retry is never permission to reinitialize.

Existing files get only a bounded header read to select their version-specific
owner. Schema four stays user-only, including any existing bundled-name collisions;
it does not even load the package manifest. Schema five must match the installed
catalog and full semantic validator. Neither selection bypasses native recovery,
identity/integrity/schema/content/receipt checks or upgrades an existing file.
Foreign, unsupported, missing, redirected or partial stores fail closed. The
selector exposes an explicit service method surface, not arbitrary dispatch, and
does not publish its selected owner until successful validation. Selection and
all forwarding stay on the single retained worker; only a content-free capability
is read on-loop. Cancellation cannot release an in-flight first-use worker.

Synthetic first-use/reopen tests cover originals, replacement receipts, Current,
legacy byte preservation, package/access/type/race failures and cancellation.
Actual child exits before first COMMIT preserve an unadmitted partial store;
after COMMIT, reopen admits the complete thirty-original catalog exactly once.
These are local process/filesystem observations, not power-loss or installed HA
proof. Explicit legacy HA/browser fixtures retain prior user-only regression
coverage; separate fresh-catalog installed cases remain unexecuted locally.

## Remaining admission

Before the live pilot, verify admission, rendering, failure/retry and shutdown behavior in
isolated HA. Direct primitives and the test transaction helper are not a runtime
API and must never bypass the receipted owner. The combined local gate does not
replace isolated runtime/installation or hosted-platform validation.

Only after those gates should the private real-data pilot be installed on the
owner's HA. Bundled Library drag interactions remain required before that pilot.
Existing-store
collision reconciliation and any schema transition need their own reviewed
backup/admission plan. No silent activation, renaming, reset or migration is
authorized. The eventual private real-data pilot requires separate live
backup/install/restart approval; offline implementation requires no board/key.
