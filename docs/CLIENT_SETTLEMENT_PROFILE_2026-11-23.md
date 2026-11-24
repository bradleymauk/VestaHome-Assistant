# Rotation client settlement and policy exchanges (BACK-150 / BACK-158)

## Scope and authority

This follow-up changes only HA client settlement and its development probes.
Neither AI tab nor WPF is changed or controlled. No permission decision is cached.

Exactly fenced `rotation_move` retains a fresh client write-policy read, Prepare,
current server Execute authorization and receipt verification. Its exact expected
collection/policy/global generation, positive source revision, destination and
requested delta must all be present. A server warning still requires the existing
current prepared-intent acknowledgment and sends `confirmed: true`.

The UI may mark that acknowledgment only synchronously during the current
confirmation callback. The marker is a method-local boolean, not a persisted
permission, token or reusable approval. Delayed callbacks/dialogs, absent fences
or delta, malformed targets and other commands retain the pre-Execute policy read.
Server role/approval/policy/generation/revision/reservation checks remain unchanged.
Original-only recovery still prevents replay after an uncertain reply.

Real offline backend tests change policy or revoke approval after Prepare, then
call Execute directly with no intermediate client policy read. Both deny without
moving the rotation. The controller's immediately acknowledged warning is covered
too. Frontend tests cover the three-request fenced path, delayed review, incomplete
fences, typed rollback, unknown originals and original reconciliation without replay.

## Navigation allocation profile

`tools/rotation_navigation_probe.mjs` measures actual production
`RotationNavigation` under synthetic metadata/DOM boundaries: 80 categories,
three cumulative moves and ten measured repetitions after warmup. Source before
the change is read from the exact committed predecessor for the matched baseline.

| Records | View | Created nodes before / after | Median before / after |
| --- | --- | ---: | ---: |
| 128 | All | 1,116 / 0 | 1.587 / 0.432 ms |
| 512 | All | 2,268 / 0 | 1.843 / 0.590 ms |
| 2,500 | All | 8,232 / 0 | 2.027 / 1.892 ms |
| 128 | Category | 738 / 0 | 1.013 / 0.377 ms |
| 512 | Category | 753 / 0 | 1.081 / 0.355 ms |
| 2,500 | Category | 828 / 0 | 1.188 / 0.554 ms |

All 81 category buttons are retained. All-view options retain their identities;
category view removes moved records without rebuilding surviving options. Fresh
names/counts/accessibility selection still update, and authority clear discards
all attached choices. Tests preserve focus, selection and scroll during updates.
These figures measure synthetic DOM allocation/JavaScript, not browser paint.

## Attribution

Opt-in closed stages now separate `queue-action`, `queue-notify`, `queue-drained`,
`rotation-navigation`, `rotation-browser`, `rotation-preview-wire` and
`rotation-preview-dom`. Queue action includes mutation/settlement; browser includes
preview wire, closing policy and DOM work. Nested durations must not be added.
No identities, contents, permission values or exception payloads are logged.

The offline move profiler now defaults to thirteen policy reads per three fully
fenced moves. `--legacy-execute-policy` preserves the former sixteen-read comparison.
All fresh server fences, original lookups and delta assertions are identical.
Local timing variation does not establish a server speedup; SQL is unchanged.

The first live attribution also exposed repeated occurrence reads: each Library
generation advance invalidated occurrence previews even for an exact metadata-only
move. The controlled regression rejects any such download and fails before the
fix. After the existing strict delta/receipt checks and fresh closing policy,
the browser can advance its occurrence proof by exactly one matching generation.
This reuses unchanged previews, while new backfill rows still download normally.
Collection, policy, base/new generation or unchanged-definition mismatches cannot
promote the proof. Browser closing policy and full-refresh fallback remain.

## Fresh live baseline

The exact reviewed test rotations 127, 069 and 084 entered the production queue
together at admission depth three. Outbound/return restored counts 125/0.

| Direction | Queue | Policy reads | Policy wire | Prepare | Execute wire | Receipt verification |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Outbound | 1,013.3 ms | 16 | 242.4 ms | 87.7 ms | 142.5 ms | 0.9 ms |
| Return | 826.0 ms | 16 | 254.0 ms | 84.9 ms | 140.0 ms | 0.4 ms |

Captured queue windows have no named full-refresh fallback. Generic read timing
does not prove that every possible full read was absent. Normal logging was used.

## Intermediate live attribution

After navigation reuse and the thirteen-policy handoff, before occurrence-proof
retention, the matched outbound/return queues were 907.9/791.3 ms. Each accepted all
three at depth three, used thirteen policy reads, three Prepare/Execute/receipt
verifications and restored 125/0. No invalidation or named fallback was captured.
Navigation took 6.6/4.1 ms; rotation browser settlement took 330.0/248.8 ms.
Its preview-wire spans were 133.5/196.2 ms and DOM spans 144.1/7.5 ms. Nested spans
overlap. These measurements justified investigating the unnecessary occurrence
downloads instead of removing more fresh policy proofs.

The first proof-retention retest reduced return browser settlement to 50.4 ms and
queue time to 546.1 ms, with effectively zero preview downloads. Outbound instead
exposed the one-record point-read route: three preview-wire spans of
178.2/169.1/170.7 ms, queue 1,277.8 ms. Controller point reads also decorate deletion
attribution, whereas bounded batch reads do not. A live attempt to use one-record
batches caught the existing two-record minimum. That attempted route was reverted;
no batch contract or size limit was changed. Its first move had already committed
and verified before the read rejection, so the queue stopped the remaining two.
The committed fixture was reviewed and returned once, restoring 125/0 without
replaying its original or automatically continuing the stopped suffix.

The final correction instead skips eager native deletion decoration when every
returned row is active. That decorator already ignores active rows, so querying
the full attribution snapshot and re-reading roles could not change the response.
Controlled real dispatch tests fail before the correction, and compare identical
active responses afterwards with a forbidden attribution scan. Deleted point,
metadata and list responses remain identical and still require a snapshot.

## Final offline qualification

The pinned frontend gate passes 1,604 tests with zero failures, cancellations,
skips or TODOs. Focused rotation backend qualification passes 43 tests, including
all three fresh-Execute authority cases and active/deleted attribution tests.
The final complete Python foundation gate passes 2,368 tests in 310.339 seconds.
Ruff, formatting, contract imports and final source hygiene pass. No WPF or
DPAPI-backed test, credential access, AI change, CI or branch cleanup is included.

## Final installed comparison

Frontend revision `22f378364a01ef7286737475` and the active-only native attribution
guard were installed over Samba and activated by authenticated HA restart.
The original preview-reader contract and its two-record batch minimum are intact.
The same three reviewed fixture records were moved out and back twice through
the production diagnostic queue. Every burst admitted all three at depth three,
performed three Prepare/Execute/receipt verifications, and used thirteen policy
requests. Each return restored the original 125/0 category counts.

| Direction | Queue | Policy wire (13 reads) | Prepare | Execute wire | Receipt verification | Preview wire | Preview DOM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Outbound 1 | 877.0 ms | 205.8 ms | 104.6 ms | 153.3 ms | 1.2 ms | 60.6 ms | 163.3 ms |
| Return 1 | 577.5 ms | 207.8 ms | 92.0 ms | 141.9 ms | 0.5 ms | 0.3 ms | 5.9 ms |
| Outbound 2 | 883.2 ms | 196.7 ms | 88.7 ms | 144.9 ms | 0.6 ms | 59.3 ms | 152.7 ms |
| Return 2 | 577.7 ms | 195.4 ms | 92.6 ms | 142.3 ms | 0.4 ms | 0.4 ms | 7.3 ms |

No retirement or named refresh/reload fallback was captured in these four queue
windows. Nested stages overlap. Policy requests fell deterministically from
sixteen to thirteen (18.75%); observed timings are small live samples, not a
guaranteed speedup across devices or load. Existing server authorization,
revision/generation fences, receipt verification and original-only recovery stay.
The final whole-runtime Samba audit matches all 469 tracked files. A 204-second
quiet window retained the selected category and 125/0 counts without retirement.
The browser was restored to the normal workspace URL and no logging override was
left enabled.

The remaining measured source-view cost is rendering newly backfilled rows:
roughly 153–163 ms across three outgoing moves. Unchanged return previews no
longer download again. This evidence does not justify removing further authority
proofs or weakening durable commits.
