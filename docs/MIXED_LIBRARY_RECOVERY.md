# Mixed board/template recovery (HA-003)

`library_template_recovery.MixedRecovery` is an explicit-path synchronous storage
owner, used by the existing retained Library worker. The production command and
UI also serve the disposable synthetic review; no parallel demo is involved.
This document owns the transactional boundary; TODO.md owns delivery/evidence.

## One transaction, not sequential successful actions

The candidate reuses the admitted Library mutation owners, TemplateStore lifecycle
primitives and existing Library receipt schema. It does not call the two public
mutation methods sequentially or try to undo the first commit after a second
failure. It attaches the existing template file to the Library connection and
commits both lifecycle updates and one original receipt in one transaction.

SQLite documents attached-database atomic transactions for file-backed main
databases outside WAL mode. Its rollback journal/super-journal implementation
owns recovery, not application-written journals:

- [ATTACH transaction guarantees](https://www.sqlite.org/lang_attach.html)
- [Multi-file atomic commit](https://www.sqlite.org/atomiccommit.html#multi_file_commit)

These official sources were checked on 2026-10-19. The candidate requires DELETE
journaling for both files and verifies synchronous=EXTRA for both before BEGIN
IMMEDIATE. It rejects other modes instead of changing the persistent journal
policy. Only constant internal schema aliases are accepted. Template SQL is
explicitly qualified, especially its receipts table, which shares a name with
Library's table. Ordinary template operations retain their existing main schema.

## Admission and original outcome

Only the exact existing schema-four user Library or schema-five catalog owner,
and the exact TemplateStore owner, are accepted. Files must already exist as
distinct regular files in the same directory, without a symlink at that directory
or either file. Missing, foreign, corrupt, interrupted-first-use and future files
are not created, migrated, replaced or reset. Existing full semantic admission and
guarded native hot-journal recovery remain prerequisites. Metadata and template
semantics are rechecked inside the locked transaction.

The bounded request contains restore or purge, at least one board identity and
one starter identity, at most 64 combined identities, the Library generation,
template store identity/generation and exact ordered sets. Duplicate/unknown or
wrong-lifecycle members fail closed. Purge requires exact Boolean confirmation;
restore cannot smuggle destructive confirmation. The catalog mutation owner still
restores originals before linked user copies. The template owner is not a second
copy of its lifecycle rules.

Prepare reserves a Library OperationToken bound to a mixed-recovery version tag,
owner kind, operation, both original descriptor fingerprints and confirmation.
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
admission before draining the original transaction. There is no new default path.

`vestahome/templates` admits mixed_prepare, mixed_execute and mixed_reconcile
through mixed_recovery_wire.py. Each has an exact nested argument allowlist;
64-bit counters and token sequence remain canonical decimal strings. Unknown
fields, duplicate JSON members, numeric counters, missing confirmation and
unbound tokens are rejected. The existing admin/request-lease/connection and
post-await owner/revocation checks apply; replies/errors cannot contain private
submitted fields. The existing loopback review route injects the same repository
and dispatcher, under its origin/capability/body limits and one worker slot.

Reconciliation validates the exact original descriptor/fingerprint against the
Library receipt only. It can report a committed result even when the template
file is later unavailable; it does not reopen, repair or mutate that file. An
uncommitted receipt permits only another explicit execution of that original
token/descriptor, not a replacement token. Execution still requires both healthy
matching stores. Storage failure uses existing Library retry/admission before
another reconciliation attempt; it is never assumed to mean rollback.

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
prepare reply cannot execute content changes and never invents a token. The
Restore all bundled now captures all recoverable graphics and starter templates
from their fixed registries, independent of the visible category/page. A final
Library generation probe brackets the template read before review; execution
checks both generations again. User-saved Deleted rows are never gathered. A
graphics-only batch uses one existing Library receipt, a template-only batch uses
one template receipt, and a genuinely mixed batch uses the attached transaction.
An uninitialized template store is read without creating it. Failure to read a
registry fails the whole review closed; no partial fallback restores just the
other source. The duplicate Restore all templates button has been removed.

Disposable tests cover both Library schemas, linked originals/user copies,
unselected data, count-only replay, changed store identity, both stale generation
boundaries, late rollback, unknown commit replies, receipt expiry, lock contention,
unsafe journal rejection, invalid inputs and off-loop admission. Separate child
processes exit without Python cleanup before and after the shared COMMIT; reopening
uses the existing production native-recovery guards and original receipt.
The child rejects paths outside its named disposable fixture and denies sockets.

This is not a filesystem fault injector, a mid-COMMIT super-journal crash test,
physical power-loss proof, installed HA authentication/lifecycle acceptance or a
backup/restore policy. Independent restoration of one participating file does not
establish coherence. [CONTENT_BACKUP.md](CONTENT_BACKUP.md) now owns the separate
four-store implementation and stopped-host procedure, including Templates and
scheduling. Installed/auth/browser and operational restore acceptance remain
required; offline evidence is not permission to install or restore live data.
No live HA, key or physical board is used.
