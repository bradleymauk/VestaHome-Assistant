# ENG-005 / ENG-009 backup-fixture rename investigation

Evidence date: 2026-10-21. This report records diagnostic methods and limits;
TODO.md owns current disposition and next work. Production/test implementation
and validation policy were not changed by this investigation.

## Original failure boundary

The first Board-settings foundation run reported one error in
CatalogBackupTests.test_abrupt_copy_exits_leave_incomplete_bundle_or_verified_pair.
The child had exited with the required status 73 and empty stdout/stderr. The
parent's expected incomplete-bundle rejection had passed. The error came only
from the subsequent artifact-preservation rename, backup to preserved1, after
the History-copy crash phase. It was Windows WinError 5 (access denied), not a
failed backup assertion, SQLite error, child timeout or failed integrity check.

At that phase the child has copied both database files but has not written the
History registration/completion records. Parent validate_backup rejects the
directory member set before opening either copied SQLite database. The fixture
renames each phase's artifacts only to free the fixed backup destination for the
next child. That rename is not a product backup requirement.

Source review found explicit connection closure around native backup targets,
Library transactions and History transactions. The pinned CPython 3.14.8
Path.iterdir implementation materializes its entries inside a closed scandir
context; early bounded iteration does not leave that directory handle open.
These observations do not prove that no other resource could hold a file.

## Bounded reproduction and connection instrumentation

Only the failing abrupt-exit test was repeated, not the whole foundation gate:
ten new instances of each user/catalog family, each with a fresh owned temporary
fixture. All 20 test instances passed, exercising 60 child crash phases.

A second diagnostic pass used five fresh instances per family and wrapped the
parent's sqlite3.connect with a Connection subclass recording construction and
explicit close. All ten tests passed (30 child crash phases). The parent opened
115 SQLite connections and explicitly closed all 115; 30 were copied-destination
admission connections. No unclosed parent connection was observed. The child's
interpreter/implementation was not replaced or instrumented by this wrapper.

Both passes used the repository-pinned Python, fatal warnings, the actual test
methods and network-denial audit hook. Results were captured in memory and
printed as aggregate counts, without private payloads or application log files.
Repeated passing diagnostics are not a replacement for the original failed run,
nor proof that the intermittent fault is resolved.

## Controlled Windows lock discrimination

An independent controlled probe used each family's real synthetic completed
backup and its receipt. CreateFileW opened one explicitly owned target with
GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, OPEN_EXISTING and no
FILE_SHARE_DELETE. Every native handle was closed in finally before temporary
fixture cleanup. No other process, production path, permission or security
configuration was changed.

- Holding the directory itself with FILE_FLAG_BACKUP_SEMANTICS blocked rename
  with WinError 32 (sharing violation) in both families, not the original code.
- Holding library.sqlite3 or history.sqlite3 instead reproduced WinError 5 in
  all four family/file combinations, matching the original exception code.
- While each file was held, validate_backup still returned the exact expected
  receipt. After explicitly closing that known handle, one rename succeeded and
  the preserved backup validated against the same receipt.

The post-close operation was a controlled causal test, not a delay/retry policy
or a change to the gate. This demonstrates that a valid backup can encounter
exactly this rename failure when a child file has a non-delete-sharing handle.
It does not establish who held a handle in the original failure, or rule out
other causes of access denied. Antivirus/indexing is not established evidence.

Microsoft's [CreateFileW sharing documentation](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew)
was checked on 2026-10-21: sharing restrictions remain until the handle closes,
and delete sharing covers rename as well as deletion. The experiment's measured
error-code distinction is local Windows evidence, not a universal error mapping.

## Disposition boundary

There is no evidence here warranting a product backup, flush, hash, validation,
permission, timeout or retry change. The original holder was not captured and
the uncontrolled failure was not reproduced. No failure was skipped or hidden.

Two follow-up scopes were distinguished: capture failure-only holder evidence
restricted to the owned fixture files, or revise the crash fixture to give each
phase a distinct destination so preserving one phase does not require renaming
its directory. The latter would remove an incidental filesystem operation, not
prove the original lock source or fix a product backup defect. Such a test change
must preserve all crash points, child assertions, incomplete/complete verification,
source-state invariants and strict no-skip/warning requirements.

## Owner-approved fixture isolation

The subsequent owner approval selects per-phase destinations. The synthetic child
uses a fixed immutable phase-to-basename mapping beneath its already validated
owned temporary root: backup-library-copy, backup-history-copy and backup-complete.
No caller-supplied destination or additional path authority is introduced. The
fixture validates that these are distinct direct children and initially absent.

All three original child interruption points, exit status 73, empty stdout/stderr,
20-second child timeout and incomplete/complete receipt assertions are retained.
No artifact rename, move, deletion, sleep, retry or warning suppression replaces
them. Additional assertions check exact per-phase members, hashes of every earlier
phase after each later run, byte-preserved source-store/registration hashes, and
the original Current/Saved/History logical values. TemporaryDirectory still owns
final cleanup of only that fixture's files.

This removes the incidental rename from the crash test. It does not alter product
backup behavior or establish the original lock holder. A new filesystem failure
would still fail the test; no transient error is swallowed. Exact verification
and remaining acceptance belong to TODO.md.
