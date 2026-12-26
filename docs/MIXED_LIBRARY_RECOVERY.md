# Mixed board/template recovery (HA-003)

`connected_mixed_recovery` uses the current Library owner on its retained
worker. The installed Templates socket and the synthetic review share the
authenticated browser operation. The Templates tab remains deferred.

## One Library transaction

The current Library creates three tables for starter metadata, lifecycle state
and receipts. Explicit first use assigns a template identity and enables the
four fixed overlays. Browsing and preview never enable them. Template-only
edits advance their own generation and leave Board and Rotation cursors intact.

The browser and synthetic review both use the authenticated connected owner.
Its worker checks the controller and captures live role authority. It rechecks
authority and claims the request lease immediately before commit. A mixed
operation stages both selections and its original receipt on the same SQLite
connection. The catalog owns the transaction, journal recovery and rollback.
Backup fingerprints the exact template state and its retained receipts in the
same read transaction as the Library originals.

## Admission and original outcome

The installed path requires an admitted Library and valid template metadata.
A missing registration row, partial preset set, invalid lifecycle or invalid
receipt blocks template operations and backup. A template operation cannot
create a missing Library or reset invalid rows.

The bounded request contains the reviewed Board product, restore or purge, at least one Board identity and
one starter identity, at most 64 combined identities, the Library generation,
template store identity/generation and exact ordered sets. Duplicate/unknown or
wrong-lifecycle members fail closed. Purge requires exact Boolean confirmation;
restore cannot smuggle destructive confirmation. The catalog mutation owner still
restores originals before linked user copies. The template owner is not a second
copy of its lifecycle rules.

Prepare reserves a connected Library original bound to the authenticated actor,
product, policy revision, operation, selections, generations and confirmation.
Reservation changes no content/lifecycle and uses the existing bounded receipt
window. Execute validates the original token/fingerprint. A committed matching
receipt returns its original total affected count and Library generation, even
after later valid changes. A mismatched descriptor, expired token or replaced
template identity cannot become a new request automatically.

For a new execution, the existing board mutation stages its whole set, the
template owner stages its whole set, each generation advances once, and the
Library receipt receives the combined count. There is no second standalone
template receipt to reconcile inconsistently. All changes remain uncommitted
until the shared COMMIT succeeds. An error rolls the transaction back; a lost
commit reply is unknown until the original Library token is reconciled. Parameter
text, board payloads and private names do not enter the mixed receipt. Current,
Playground, History, Publish, schedules and keys are untouched.

## Execution and evidence limits

All methods reject an active event loop before storage access. The existing
retained single Library worker owns execution, with no independent executor or
waiting queue. Caller cancellation retains SQL ownership, and shutdown closes
admission before draining the original transaction.

`vestahome/templates` admits mixed_prepare, mixed_execute and mixed_reconcile
through connected_mixed_recovery.py. Each has an exact nested argument allowlist;
64-bit counters and token sequence remain canonical decimal strings. Unknown
fields, duplicate JSON members, numeric counters, missing confirmation and
unbound tokens are rejected. The existing admin/request-lease/connection and
post-await owner/revocation checks apply; replies/errors cannot contain private
submitted fields. The existing loopback review route injects the same repository
and dispatcher, under its origin/capability/body limits and one worker slot.

Reconciliation checks the exact descriptor against the Library original.
A committed result requires no further template read, mutation or restaging.
Pending results permit only explicit execution of the original reviewed
operation. A failure to read the original never implies rollback.

## Desktop selection and uncertainty

Board rows on the admitted page and the fixed recoverable template group share
one Ctrl/Shift selection set and count. Template selection checks its store,
generation and revision, and probes the board page generation before adoption.
Changing page/view/category clears selection. Template row keys retain local
page-bounded range/focus semantics; this is not proof of unrestricted native
keyboard/IME/accessibility parity. No off-page user item is implicitly selected.

Restore/Delete selected opens a named review of the exact frozen names and
source types, with Cancel focused. A mixed set executes the single transaction;
a template-only set uses one existing standalone template receipt, never an
empty mixed board operation. Multi-selection hides per-row actions. A committed
count remains authoritative if only display refresh fails; the message explicitly
says not to repeat the action. Current/Playground are not loaded or published.

The typed MixedRecoveryClient snapshots/freeze-checks the descriptor before
preparation, rejects partial/wrong-count/unrelated replies, and retains one
original token across modal close/reconnect. Unknown outcomes block ordinary
Library and template mutations. Check original mixed outcome only reconciles;
Retry original mixed action appears only after a pending original receipt was
verified. There is no automatic execute, retry or browser persistence. A lost
prepare reply cannot execute content changes and never invents a token. A final
Library generation probe brackets the template read before review; execution
checks both generations again. User-saved Deleted rows are never gathered. A
graphics-only batch uses one existing Library receipt, a template-only batch uses
one template receipt, and a genuinely mixed batch uses one Library transaction.
An uninitialized overlay remains disabled after a read. Failure to read a
registry fails the whole review closed; no partial fallback restores just the
other source. The duplicate Restore all templates button has been removed.

Disposable tests cover the current Library schema, linked originals/user copies,
unselected data, count-only replay, changed store identity, both stale generation
boundaries, late rollback, unknown commit replies, receipt expiry, lock contention,
unsafe journal rejection, invalid inputs and off-loop admission. Separate child
processes exit without Python cleanup before and after the shared COMMIT; reopening
uses the existing production native-recovery guards and original receipt.
The child rejects paths outside its named disposable fixture and denies sockets.

The process-exit checks cover both sides of commit. Physical power loss and
installed HA lifecycle behavior require separate verification. [Content Backup](CONTENT_BACKUP.md) describes the sealed
export and offline verification for Library, History, Templates, and Schedule.
Installed HA, authentication, and browser acceptance remain separate.
No live HA, key or physical board is used.
