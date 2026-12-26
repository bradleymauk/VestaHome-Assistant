# HA-003 persistent Publish History

Repository Issues track delivery and acceptance. TODO.md retains historical
evidence. This document owns the operational History boundary, not Library data
or a frozen cross-platform schema. Advanced Workbench, AI and optional mobile
remain outside this work.

## WPF reference and intended desktop behavior

In the browser the Schedule and History window captures the active editor once
after outstanding work drains. A changed draft, identity or disconnected
session cancels opening. Both products browse the same mixed timeline. Only a
matching editor can adopt a Board or Rotation through the normal editor adapter.
Leaving the History tab retires the observation subscription. Closing the
window releases the editor binding but keeps any unresolved deletion bound to
its original request and actor. Recovery verifies that receipt and then reads
the active page, without submitting the deletion again.

The reviewed Windows source is VestaHome commit 300dea4: PlaygroundViewModel
constructs PlaygroundLibrarySession with a working History limit of 30. Its
RecordHistory inserts newest first and removes the oldest excess entries.
MessageLibraryFieldLimits separately admits 100 persisted entries; that storage
compatibility bound is not the active session's visible retention policy.
Use the active 30-entry behavior for this HA operational collection, globally
across physical and virtual targets. Never apply this retention to Saved/Deleted.

The implemented History surface follows WPF: source-labelled, dated entries; select
and preview without changing the editor; one explicit `use in playground`
transfer that is undoable, closes the workflow and never publishes. Runtime hooks
and the authenticated UI are implemented but not deployed or actually HA/browser
validated in this continuation. Offline routing tests are not rendered focus or
installed evidence.

The owner expanded HA-003 on 2026-10-19 to include WPF-style observed-board
History, in addition to the confirmed-publication boundary below. Successful
changed reads for actively presented physical targets record the exact observed
logical board with source `observed`. First-view, unchanged and passive reads
stay quiet. Acknowledgement seeds the observation baseline so matching readback
does not duplicate a publication. Failed/cancelled/obsolete network reads before
successful capture admission never become observed entries. Cancellation during
the subsequent local capture propagates and changes only the latest capture's
feedback from pending to failed (not confirmed); it cannot overwrite a newer
capture's status. An already-admitted retained SQL write may still commit after
its caller is cancelled. The worker remains owned/busy until completion; neither
cancellation nor failed feedback proves rollback. The same observation is not
automatically recaptured, and no device send is used to repair local History.
Captures remain separate from Current and the editor; a local
History failure never retries a send or turns a good read into a network failure.

Capture the exact submitted logical message only after the owning publication
reports acknowledged. Physical acknowledgement is not observed-state/readback
proof. Playground acknowledgement represents a committed virtual publication,
not hardware delivery. Failed, uncertain, cancelled, merely observed or previewed
content must not become a successful Publish History record. Observations have
their own typed source, not a synthetic acknowledgement. Refresh/readback must
not duplicate an accepted send. Passive monitoring still does not write History.

Fresh installed History creates the current typed schema. Installed admission and
guarded hot-journal recovery require that schema. An unsupported History file
stays untouched. The History dialog and authenticated command have no upgrade action.

## Explicit-path storage candidate

domain/history.py defines immutable, repr-redacted record/summary types and
content-free failures, independently of HA and persistence. Records contain a
canonical UUID, bounded stable target ID/display label, physical/playground/observed
source, canonical UTC publication instant and a complete immutable logical board.
They contain no endpoint, key or protocol character codes. History remains
private message content. The sealed content export needs the same protection.

history_repository.py is a synchronous worker-only fresh-file SQLite owner with
its own application identity, separate from the Library. It creates and admits
only the current schema, including in offline fixtures. Historical imports use the
same entries and retention rules as live capture and recover through their
original import receipts. Flagship Current, History and publication originals
settle through the current transaction, with the Library attached read-only
for its exact identity and generation check. Retired-header refusal is verified
without constructing or promoting an old schema. Explicit creation reserves a
missing file privately; semantic startup admission never initializes,
resets, extends or migrates an existing file. Unknown headers/versions, extra
schema objects, invalid bounded fields/messages or inconsistent sequence/count
state fail admission unchanged. The only writable startup exception is guarded
SQLite-owned hot-journal rollback, described below; there is no reset or manual
journal repair. SQL work is forbidden on an active event loop. Explicit injection
now shares Library's retained worker, cancellation shield and shutdown drain;
the domain host selects `publication.sqlite3` privately beside Library.

Each admitted owner pins the store identity. Operations reject replacement by
another store instead of silently adopting it. One transaction assigns the next
sequence, prunes excess operational entries, and advances the revision. The
sequence records commit order. Display and retention use the publication instant
and identity so historical imports share the same ordering. Metadata reads return at most thirty
summaries without selecting board payloads; preview retrieves one bounded logical
message under the displayed revision. Startup separately validates all retained
payloads. Field-size guards bound SQL-to-Python reads even when stored checks have
been bypassed. This is bounded History, not a user-content capacity policy.

Only the publication owner can append a physical acknowledgement. It submits
the typed acknowledgement and immutable capture without reading a global
History revision first. After SQLite acquires the writer lock, settlement
uses the admitted revision in that transaction. Independent boards can finish
together. Each new capture needs a distinct identity. History, publisher and
saved Board attribution, enabled Activity, and any associated original or
Schedule outcome commit together. A rollback preserves the pre-send claim.
After a lost reply, check the original outcome without sending again.

Reconciliation of a retained capture requires the exact record and original
expected revision. An exact retry leaves the revision unchanged. Altered reuse
and stale retries after eviction or deletion fail. Reviewed virtual Current
changes keep their own revision checks.

## Confirmed History management (HA-003)

Current History admits bounded sequence gaps created by deletion and uses a canonical SHA-256 digest of
revision, metadata rows and deletion receipts to detect missing/tampered rows or
inconsistent state. This detects corruption, not an attacker able to rewrite the
whole database and its digest. Metadata listing still never reads board payloads;
startup validates all retained payloads separately. Retention counts the thirty
newest remaining records, not sequence distance, after deletion creates gaps.

Deletion removes exactly 1–30 distinct displayed identities under the captured
store UUID/revision, with all-or-nothing membership validation. It advances the
revision once; it never modifies Current, Saved, Deleted, the draft, or a board.
There is no clear-all alias, implicit selection expansion, restore or History undo.
The modal confirmation is Cancel-first and explicitly states permanent removal.
Both single-row and multi-selection actions use the same exact-set boundary.

One canonical operation UUID and content-free request fingerprint accompany a
deletion. The same transaction retains its original result revision/count in the
newest thirty receipts. Exact replay returns that receipt plus current metadata,
without another delete or revision advance; altered reuse is refused. A missing/
expired receipt at a stale revision fails closed. Deleted/evicted publication
captures with their old revisions cannot resurrect entries. Receipts and their
integrity digest are included in the publication database export.

The component retains a frozen unresolved deletion across modal close and
connection changes, but not page reload. It blocks new deletion while
uncertain. The explicit Check original deletion action sends the reviewed
operation with `original_only: true`. A missing receipt leaves History and
the pending review intact. Authorization can be
revoked by the server AFTER a commit, so an unauthorized reply retains the same
unresolved request until an authorized check; it is not proof of rollback.
An authoritative stale or refused result requires refreshing and reviewing
before any new action. A reload loses that client descriptor,
so review the refreshed History before taking a new destructive action. No
indefinite receipt or cross-reload client persistence is claimed.

Rows show a metadata-only initial-bit badge, target, source and date. Ctrl toggles,
Shift extends a bounded range and Ctrl+A selects the retained page; keyboard
arrows/Home/End move focus (Shift extends, Ctrl moves focus only). Delete opens
confirmation, never deletes immediately. Single-row Delete/use in playground
actions hide for multi-selection, which uses the footer count/Delete. The lead
selection may preview, but transfer requires exactly one selected entry and a
fresh point read under the original draft/target/session fences. Successful
deletion clears the old preview/selection and focuses an adjacent surviving row,
or Refresh when empty. Payloads are fetched only for explicit preview/transfer or
the bounded, generation-fenced row hover described below.

Rows now render the initial using the same logical bit renderer, and attach a
330px generation-fenced board hover for pointer or keyboard focus. Hover is
read-only, uncached and dismissed on Escape/close/scroll/resize/context changes.
It neither selects, transfers nor publishes. The local product review attaches
the real History owner to disposable production storage, including synthetic
scheduled/explicit publications; it is not an alternate History interface.

Offline storage/worker/interaction tests are separate from actual HA auth/browser
acceptance, which remains pending. No passive observed-history capture is added.

## Required before installed acceptance

1. Run installed setup/explicit-first-use/stop/reopen tests for the private path.
   Do not change Library schemas or silently migrate/adopt existing data.
2. Execute the authored actual HA coordinator tests for ACK/local-storage failure,
   cancellation/shutdown and no extra POST. Pure capture tests are not HA proof.
3. Execute the authored Playground tests against the atomic Current/History owner,
   including rollback, lost reply and shutdown at its new History commit seams.
4. Execute authenticated HA/browser cases for list/preview/transfer, connection and
   administrator changes, owner/session fencing, keyboard focus and undo. No public
   append, implicit publish or schedule execution is added.
5. Qualify host backup hooks, computer approval review, offline export verification
   and restart recovery on the selected runtime. Synthetic process exits do not
   establish hardware power-loss behavior or installed HA acceptance.

## Atomic virtual publication

`history_publication.py` admits the current Library schema and its bound native
controller authority on the retained worker. History owns both virtual Current
frames. Flagship attaches the verified Library read-only and rechecks the exact
schema, collection and generation inside the transaction. Both products settle
applicable Schedule occurrences and Rotation execution rows in the same
`publication.sqlite3` transaction as Current, History, retained publication
outcomes and queued Activity. The same database stores target preferences and
native save receipts. Hide settles startup and applicable Schedule changes
under that write lock. Board Settings operations leave visible History unchanged.

The participants use DELETE journaling. Writable participants use
EXTRA synchronization. An unsupported journal mode aborts admission. One
SQLite commit updates Current, appends or prunes History, advances its revision,
and settles the original when supplied. Transactions with additional writable
participants such as attribution rely on
SQLite's attached-file rollback/super-journal guarantees and the underlying local
filesystem obeying SQLite's locking, sync and deletion assumptions. Primary
sources reviewed 2026-10-18: [ATTACH](https://www.sqlite.org/lang_attach.html) and
[atomic commit](https://www.sqlite.org/atomiccommit.html). This is not hardware
power-loss proof or a supported network-filesystem arrangement.

Exact retained retry requires the original capture and both original revisions.
It returns the committed Current without advancing either store. A newer Current
rejects that retry rather than reverting the board. Intervening physical History
captures alone do not invalidate an otherwise exact retained virtual retry.
No automatic replay or physical POST is introduced. Failure before commit rolls
back the participating writes. Failure after commit can be reconciled with that same capture.

Fresh Library tests cover reopen, full-retention rollback, stale revisions,
exact and reused captures, newer-Current fencing, lost replies, real locks on
either database, WAL rejection, changed admission identity, missing, foreign or
replaced files, and event-loop rejection. Rejection tests verify that legacy
Library files cannot enter publication. Installed host backup
and HA/browser acceptance have separate gates. Actual process-exit recovery is
covered below.

## Shared worker and shutdown ownership

LibraryService optionally accepts an explicitly supplied HistoryRepository.
LibraryHost injects the registered owner at the private domain
`publication.sqlite3` path and admits the existing store after Library startup.
The companion `publication.sqlite3.registered` marker binds the database UUID
and starts with `VestaHome Publication 1`.
An explicitly admitted first-use operation can initialize the store on the
retained worker. Startup admits existing data, including guarded SQLite journal
recovery where applicable.
history_configured reports injection only, not readiness. history_error on the
host reports the last History startup result, not delivery or per-operation status.

Internal typed operations provide History startup, bounded metadata, a single
revision-fenced preview, acknowledged capture and the atomic virtual publication.
They use the Library worker's bounded queue. Writers run one at a time and
later reads wait for a queued writer. Immutable validated captures
and exact typed status cross the worker boundary, not mutable browser dictionaries.
The installation selector resolves its selected Library only on that worker.
Separate wire/coordinator adapters below own browser and publication admission.

Cancellation of a caller/startup/shutdown waiter does not cancel admitted SQL.
The same host stop closes admission for both stores and drains the retained job;
a timeout retains the owner until completion. Detached tasks return safe outcomes
so message contents cannot escape as unobserved task exceptions. Expected History
errors retain their typed code and do not fail unrelated Library readiness.
Unexpected worker errors remain generic Library storage failures requiring explicit
readmission. Neither outcome changes physical acknowledgement or starts a resend.

Synthetic socket-free tests use real temporary SQLite stores and a real executor
to cover off-loop admission/reopen, missing/future preservation, shared busy gate,
cancelled caller/startup, timeout/cancelled shutdown and host-stop drain, detached
failure consumption, typed/stale rejection, lost atomic reply and the installation
selector. This is not the HA event loop or installed lifecycle validation.

## Registered first use and native crash recovery

history_installation.py supplies the registered worker wrapper used by HA setup.
Its explicit initialize operation requires an existing local
directory, exclusively reserves `<database>.registered`, then exclusively creates
the History database. Only after the committed store passes full admission does
it write and fsync the bounded marker containing the format tag and store UUID.
Normal startup creates nothing and validates that exact marker/store binding.
An absent, oversized, partial, foreign or mismatched marker fails closed. Missing
registered data cannot be recreated; existing unregistered data cannot be silently
adopted. Interrupted creation preserves partial artifacts for explicit recovery.
Neither the marker nor the database is removed or reset by this owner.

This is a private registration record, not a Library schema migration, backup,
public format or permission to adopt unknown files. File fsync does not establish
directory-entry or hardware power-loss durability on every filesystem. Losing
either artifact fails startup rather than authorizing empty reinitialization.
The wrapper shares the existing Library worker, and unwraps its admitted plain
History owner on that worker for atomic Current/History publication.

History startup first attempts read-only admission. Only SQLite's exact
SQLITE_READONLY_ROLLBACK result permits a writable reopen after a bounded
100-byte header check of the existing regular file's SQLite signature, History
application identity and schema version. SQLite owns all recovery locks, journal
interpretation and rollback. After the first read triggers native recovery, the
connection becomes query-only and complete semantic admission follows. Other
read-only errors never fall back to writable access; foreign/future/short headers
are preserved. This follows the existing Library recovery policy. See SQLite's
[locking/recovery reference](https://www.sqlite.org/lockingv3.html), reviewed
2026-10-18; no application code edits or deletes a journal.

The synthetic child is restricted to an owned `vestahome-history-crash-` temporary
directory and denies network access. It exits abruptly without Python cleanup at
marker reservation, committed database before registration, completed registration,
History append, Current update, immediately before commit and immediately after
commit. Atomic cases cover both Library schemas and both startup orders. The tests
require a real nonempty journal and observe the native-recovery guard on every
precommit case; complete commits reopen without that recovery path. Retention,
History revision, Current and unchanged Library generation are checked together.
These are nineteen deterministic process exits, not injected failures inside
SQLite's commit algorithm, filesystem fault injection or power-loss evidence.

## History backup and verification

History participates in the [coherent content bundle](CONTENT_BACKUP.md) with
Library, Current, Schedule, and retained originals. The retained Library worker
holds the participating SQLite read snapshots through copying and verification.
A caller that cancels the read still leaves the worker responsible for draining
the operation. Verification checks the entire sealed bundle offline. The
application cannot install an archive as a running data directory. Restart
uses the original registered store and preserves unresolved claims.

## Publish ownership and authenticated History surface

The host selects `<HA config>/vestahome/publication.sqlite3` with the companion
`publication.sqlite3.registered` marker. Board entries are independent of this
private path. A first-use operation can reserve a new store when both files are
absent. Fresh installations use publication schema 16 (optimized) directly.
Admission checks the current file and its exact registration. Missing or damaged registered data
needs explicit recovery. Refused initialization leaves an already admitted store
usable. Passive refresh and reads leave fresh storage uninitialized.

history_capture.py owns immutable submitted message/target/name snapshots.
PlaygroundCoordinator uses the shared atomic Current/History operation; unavailable
History fails virtual publication without a Current-only fallback. BoardCoordinator
starts retained local capture only after its single POST returns ACK, using the ACK
timestamp. Failed/uncertain sends, passive reads, readback and previews never append.
An actual ACK is preserved if its caller is cancelled during local persistence.
Local capture errors are redacted and separate from delivery; there is no resend.
Outstanding retained captures are bounded to eight and drained on shutdown. Labels
are captured before awaits; invalid/oversized labels use a generic fallback.

Cached Current/subscriptions expose history_status: idle, pending, saved or failed.
It does not change physical ACK or observed/readback state. The workspace separately
warns when History save was not confirmed and advises against republishing to repair it.
The Windows-style right action rail opens History; schedules remain unimplemented.

Admin-only vestahome/history accepts a bounded JSON payload parsed/serialized on the
shared worker. Duplicate/unknown fields, invalid types and unsupported operations
are rejected. The interface supports list, exact reads bound to the displayed
store UUID and revision, confirmed initialization and confirmed deletion with
original lookup. The browser cannot append, publish or restore History. Lists return
at most thirty UTC/source summaries without message payloads. A connection lease
and post-await administrator/domain-owner checks suppress private late replies
after disconnect, rights loss, owner replacement or shutdown.

history-panel.js validates bounded replies, renders names through textContent,
formats local dates and fences connection/dialog replies. Keyboard/pointer selection
only previews. Explicit use in playground re-reads the selected point, checks all
displayed metadata plus current draft revision/target session, then performs one
existing undoable draft load, closes the dialog and restores editor focus. It never
changes Current, selects another physical target or publishes. Close/disconnect
removes list/preview data; stale replies cannot repaint or transfer into a newer
session. History/preview/transfer labels reuse the pinned WPF label module.
The static demo stays disconnected and does not call these data commands; its
module package includes history-panel.js only to keep the import graph complete.
