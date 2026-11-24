# Rotation controls and replacement preview layout — BACK-150 / BACK-158

## Attribution before optimization

A timing-only build (`d75c11623bc2db12cd2d2b18`) passed all 1,608 frontend tests,
was copied over Samba with baseline verification and code-only backup, and HA
restarted. Closed opt-in labels separately measured production control work and
the opt-in move diagnostic. No data, identities or arbitrary failure text enter
these timing labels. The ordinary page leaves timing disabled.

One matched three-rotation outbound/return pair accepted three at queue depth
three and restored the original 125/0 category counts. Measured diagnostic work
was only 3.3/2.1 ms across 34 calls, so changing its review UI was not justified.
The larger overlapping costs were footer synchronization (43.3/30.2 ms across
33 calls), browser controls (53.0/33.1 ms across 21 calls), and target preview
(15.8/14.3 ms across 12 calls). Editor-wide controls were 117.4/95.9 ms across
12 calls; queue notifications were 91.5/69.3 ms across six calls.

## Changes

- Editor-wide control synchronization delegates footer ownership once; standalone
  browser synchronization still updates it and still evaluates fresh authority.
- Live target pixels are retained only when an exact presentation snapshot is
  unchanged. Native mapping and session are resolved on every pass; picker
  availability is always synchronized. The snapshot includes content rather than
  only object identity, display, special-bit behavior, name/target, session and
  connection, readiness and stale state. Close/disconnection clears the capture.
  No command availability, authority or permission decision is cached.
- Row reconciliation returns before measuring unchanged ordered nodes. It skips
  unused geometry for nonanimated/reduced-motion work and new rows without old
  animation origins. Explicit caller-supplied origins retain their prior behavior.
  Existing moving rows still animate; focus, selection and scroll are preserved.

The shared board renderer and both AI tabs were left unchanged. Transactional
authorization, revision/generation checks, receipts, original-only recovery,
foreground priority and full-refresh fallback are unchanged.

## Offline qualification

Thirty unchanged target passes through production RotationTargetPreview,
LibraryPanel.board and renderBoard formerly made 60 board/initial paints and
3,990 new cells. They now make zero paints/new cells and retain the original
cell. Ten-sample warmed median local time fell from 6.677 ms to 0.120 ms.
This is synthetic DOM/session evidence, not browser layout or network latency.

The redundant-paint and unnecessary-geometry regressions failed against the
prior code. Full final frontend gate: 1,614 passed, no failures, cancellation,
skips or todo. Source/toolchain, Ruff/format and contract checks pass. Cases
cover in-place content/display changes, stale state, disconnect/reconnect,
session replacement, mapping ambiguity, rename, close/reopen, single footer
ownership, unknown receipts, explicit animation origins and unchanged-node
geometry. Existing foreground, selection, viewport/observer and receipt tests
remain in the full gate. Runtime Python is unchanged; no fresh full Python,
WPF, DPAPI or physical publication test is claimed.

## Optimized deployment and live retest

Frontend identity:
`b889d620e750f6d6fe2eadbb`. Eight frontend files were copied with profiling-build
hash verification, a second code-only Samba backup and byte-for-byte post-copy
verification, then HA was restarted.

The public versioned module route returned 200 after registration. All 469
tracked runtime code files match the installed Samba integration. The profiling
and optimized runs used the same reviewed 127/069/084 rotations and category
pair; no publish, physical send, delete or purge was performed.

| Stage (ms) | Profile outbound | Optimized outbound 1 / 2 | Profile return | Optimized return 1 / 2 |
| --- | ---: | --- | ---: | --- |
| Queue | 787.2 | 793.7 / 725.5 | 629.3 | 623.7 / 542.9 |
| Queue notifications, six | 91.5 | 62.9 / 57.9 | 69.3 | 41.6 / 33.7 |
| Editor controls, twelve | 117.4 | 72.5 / 64.8 | 95.9 | 47.3 / 42.3 |
| Footer | 43.3 (33 calls) | 39.6 / 33.1 (21 calls) | 30.2 (33 calls) | 19.9 / 20.6 (21 calls) |
| Browser controls, twenty-one | 53.0 | 24.6 / 20.6 | 33.1 | 11.8 / 12.6 |
| Target preview, twelve | 15.8 | 5.3 / 5.5 | 14.3 | 5.1 / 5.1 |
| Diagnostic, thirty-four | 3.3 | 2.5 / 2.9 | 2.1 | 1.4 / 1.4 |
| Replacement preview DOM | 107.4 | 116.6 / 109.6 | 11.1 | 10.8 / 12.5 |
| Preview wire | 22.6 | 23.4 / 25.5 | 0.2 | 0.3 / 0.2 |
| Policy wire, thirteen | 219.9 | 236.6 / 210.1 | 227.8 | 261.0 / 201.0 |
| Prepare, three | 99.1 | 89.9 / 93.7 | 88.5 | 87.6 / 92.4 |
| Execute, three | 146.0 | 155.4 / 145.8 | 146.8 | 162.5 / 146.1 |
| Receipt verification, three | 1.7 | 1.3 / 0.7 | 0.6 | 0.8 / 0.5 |

The deterministic wins are twelve fewer footer passes per burst and zero
unchanged target board repaints (formerly twelve). Live notification and editor
control costs fell in both outgoing samples. New replacement-row DOM time did
not improve in these samples, despite eliminating provably unused geometry
reads; it remains a separate follow-up profiling target. Total queue differences
are affected by policy/network and durable write variation; the small sample
does not establish a general end-to-end speedup.

Stages overlap and must not be summed. Windows include the final post-queue
policy check and end before user category navigation; the thirteen policy reads,
three Prepare/Execute calls and three receipt verifications remain. The one
outgoing preview payload remains a verified batch; cache-only returns download
no definitions. Existing recovery is covered by the isolated frontend gate;
these live latency runs did not inject a lost reply.

Both optimized outbound/return pairs accepted all three reviewed moves at depth
three, and each restored the starting 125/0 category counts. No console error,
named retirement, reload or refresh-fallback signal appeared in the measured
windows. That does not prove that every generic read was absent. The diagnostic
URL is removed after acceptance, and no server logging override was enabled.
