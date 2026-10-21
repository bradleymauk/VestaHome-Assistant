# ENG-005 / ENG-009 offline hardening

Source/test pass: 2026-10-20. Current status, priority and final run results live
only in the two owning TODO.md files; the parent allocates BACK IDs. This report
records bounded reproductions, changes and their evidence limits.

## BACK-070: cancelled observed-History feedback

Production PublishHistory.observed caught ordinary failures but not
asyncio.CancelledError. A barrier held either metadata retrieval or the local
observation write, then cancelled the caller. Both cases propagated cancellation
while leaving the current History status pending indefinitely. These regressions
failed against the pre-fix production method with pending versus failed.

The method now marks only its latest capture failed/not confirmed and re-raises
the original cancellation. This does not mean an admitted SQL write rolled back.
The existing retained Library worker still owns completion; it is never cancelled
or released early. Same-observation deduplication is unchanged, and neither
History feedback nor cancellation can cause a provider send.
The workspace warning therefore says History save was not confirmed, rather
than asserting the write was not saved. The same warning still advises against
republishing solely to repair History; its presentation helper is regression-tested.

Coverage includes both cancellation boundaries, older-capture cancellation after
a newer capture has saved, and a real disposable History SQL transaction held
before commit. Cancelling that SQL caller leaves the worker retained/busy; after
release the observation commits exactly once. A repeated identical observation
does not append again. Capture failure stays separate from physical ACK and
observed/readback state. The owning semantics are in HISTORY_DESIGN.md.

## BACK-071: backup child-file reparse admission

Production backup path admission already refused reparse ancestors, but
_regular only tested st_mode. Synthetic Windows metadata with S_IFREG and
FILE_ATTRIBUTE_REPARSE_POINT passed that child check. The pre-fix regression
also reached the source-admission callback instead of refusing the child first.
Manifest/restore-marker tests observed an attempted open. No private file was
read and no real reparse point or special filesystem privilege was used.

_regular now applies the existing ancestor attribute refusal to children too.
Tests cover regular POSIX-style metadata without the Windows attribute, ordinary
Windows flags, combined reparse flags, directories and symbolic-link modes.
All four databases, registration files, the scheduling hold, completion seal
and activation/pending markers use the checked boundary. An affected child is
rejected before its payload is opened or hashed. Unsafe store paths are refused
before source admission/output creation; normal metadata elsewhere in a bundle
may already have been inspected before a later unsafe child is found.
Ordinary-file backup/restore remains covered by the existing full roundtrip and
abrupt-exit suites. CONTENT_BACKUP.md owns the operational contract.

This is not a demonstration of a live exploit, a race-free no-follow open,
protection against privileged concurrent replacement, native Windows link proof,
power-loss durability, encryption or restored-host acceptance. The stopped-host,
explicit-path, no-overwrite and separate schedule-resume gates remain intact.

## Shutdown permission isolation

An additional BACK-065 regression captures one admitted task before shutdown.
That task may finish its receipt; a child task it creates and an unrelated
external task are both refused. Permission is tied to the captured task object,
not inherited execution context or a general bypass flag. The existing timeout,
caller cancellation, repeated stop, scheduler failure and late SQL completion
tests remain unchanged. No new shutdown behavior is introduced by this test.

## Scope limits

All new cases use inert callbacks, synthetic metadata or private temporary SQL
stores. No desktop/native/browser, installed/live HA, Green, physical board,
credential discovery, production data/logs, installation, restart, dependency
installation, hosted CI, commit or push is part of this pass. Required installed
and physical evidence is not replaced by these deterministic tests. AI,
Templates, Workbench, scheduling UX, heartbeat and CI deferrals remain in force.
