# Rotation lifecycle execution profile

Documentation privacy note (2026-12-06): <HA_HOST> in backup/share paths is an illustrative placeholder. Recorded backup names and validation outcomes are unchanged.

The owner requested measured backend Delete/Restore improvement for selections
of 64, 128 and 200 rotations. All offline work uses internally owned temporary
SQLite stores, synthetic content and denied networking. No production paths,
credential inputs, WPF control, .NET build or DPAPI are involved.

## Measured cause and change

The initial 64-target baseline measured 82–86 ms Delete Execute and 83–90 ms
Restore Execute on this Windows machine. Mutation Python dominated; decoding
was repeated three times per target during Execute (admission, mutation and
full-writer reparse), with two explicit metadata encodes. The full writer also
deleted/reinserted every unchanged occurrence and tag index.

Only `rotation_delete` and `rotation_restore`, including their selected variants,
now use `rotation_records.write_lifecycle`. Both existing strict stored-payload
reads remain. The next immutable `SavedRotation` retains its normal invariants,
one JSON encoding and the 240-KiB bound. Source/tag rows must exactly match the
validated old definition/tags before mutation. A bounded metadata UPDATE retains
creator/lineage and all unchanged indexes; name/revision/deleted projections and
payload change atomically. The SQL predicate also verifies the previous revision
and normalized name key. Invalid derived indexes fail closed rather than being
silently rewritten. Save/source/privacy edits, category moves and purges retain
their existing paths.

No transaction is larger than 64. Authority decisions, current revisions,
generation/policy fences, attribution, receipt persistence, synchronous COMMIT,
rollback and original-only recovery are unchanged.

## Matched offline medians

`tools.rotation_bulk_probe` runs separate plain and instrumented passes, three
samples each, on catalogs with 256 and 1,250 rotations (512/2,500 boards). The
fixture mixes own public/private records and two captured source occurrences.
Each Delete sequence is followed by Restore, and every original is reconciled;
startup integrity is checked before cleanup. Table values are total Execute
milliseconds across the complete selection, excluding Prepare and projection
client work. The raw artifacts also retain Prepare and whole-sequence medians.

| Rotation catalog | Selected | Transactions | Delete before → after | Restore before → after |
| --- | --- | --- | --- | --- |
| 256 | 64 | 1 | 82.068 → 60.160 | 83.755 → 62.888 |
| 256 | 128 | 2 | 165.349 → 122.810 | 169.540 → 125.794 |
| 256 | 200 | 4 | 280.516 → 203.416 | 306.712 → 204.956 |
| 1,250 | 64 | 1 | 84.823 → 72.268 | 90.627 → 72.518 |
| 1,250 | 128 | 2 | 171.490 → 125.643 | 174.898 → 136.124 |
| 1,250 | 200 | 4 | 268.412 → 209.616 | 282.667 → 232.275 |

At 64 selected, three instrumented samples reduce Execute strict decoder calls
from 576 to 384 (three to two per target), explicit metadata encodes from 384 to
192, and full writes/source-index deletes/tag-index deletes from 192 each to
zero. The replacement has 192 metadata UPDATEs. The same six successful
Prepare/Execute commits and three Execute receipt writes remain per command's
three samples. Nested spans are exclusive and carry wrapper overhead; plain
medians are measured separately.

Artifacts in the Assistant checkout:

- `artifacts/ha-rotation-bulk-baseline-20261122.json`: original 64-transaction
  stage baseline, retained unchanged.
- `artifacts/ha-rotation-sequences-before-20261122.json`: expanded baseline,
  retained unchanged.
- `artifacts/ha-rotation-sequences-after-20261122.json`: matched optimized run.

These Windows synthetic timings are **not** live HA ARM/server latency or a
whole-UI latency promise. The parent agent owns separately matched live trials,
including queue/network/writer/receipt spans, exact request counts, projections
and fixture cleanup, before and after deployment.

## Safety qualification

The initial focused packet passes 53 tests. It includes a table/payload oracle
against the previous full writer, unchanged definitions/tags/privacy/ownership
and category/creation metadata, restore-name collisions, missing/extra/wrong
source/tag rows and a corrupt name key, duplicate JSON fields at root/nested
depth, unchanged encoded size limit, second-target and precommit rollback,
committed lost-reply reconciliation without another mutation, revoked authority,
the 65-target transaction boundary, original recovery and disposable cleanup.
The complete pinned offline foundation gate passes **2,317 tests** in 263.630
seconds; Ruff and formatting of 714 files pass. The pinned full frontend gate
passes **1,529 tests**, with zero failures, skipped, cancelled or todo cases.
Artifacts are `ha-rotation-lifecycle-foundation-qualified-20261122.log` and
`ha-rotation-lifecycle-frontend-gate-20261122.log`. The first foundation attempt's
Ruff loop-closure finding in the synthetic failure test was corrected by binding
the original function; its failed log is retained separately, without a quality
gate suppression. Deployed identity and root-owned live qualification follow
after the reviewed candidate is promoted and restarted.

## Deployment identity

The reviewed working-tree archive has source snapshot
`a40e54104d5e0dce4e54d50c5cf213327de21212` and ZIP SHA-256
`4873cf20caa5c25bf11590ea08583dc8546a17880575e7301dac376fad9ed147`.
Frontend revision remains `58d6d890a65ef7f0969e16c0`; the per-file diff proves
exactly two Python runtime changes: `rotation_commands.py` and
`rotation_records.py`. Package CRC, manifest hashes, exact inventory and stable
source bytes passed before staging all 465 runtime files over Samba.

Directory-switch promotion completed with all 465 installed hashes matching.
The previous integration is retained at
`\\<HA_HOST>\config\vestahome-code-backups\20261122-152447\vestahome`.
The parent checkout's `artifacts/ha-rotation-execution-20261122/` retains the
candidate, previous inventory, deployment manifest and rollback script alongside
the root's unchanged live-before evidence. No application data, configuration or
credentials were copied. Root owns the authenticated restart and matched live
after trials; those results are distinct from the offline medians above.

Root submitted one authenticated HA System restart with no running automations
or scripts reported. Bounded verification observed refused/404 startup responses,
then all **140 served JavaScript hashes** matched the unchanged frontend revision
at `2026-11-22T15:27:17.1491269Z`. `served-modules.json` records that result; no
extra restart or cache-busting change was introduced. Installed Python hashes:

- `rotation_commands.py`:
  `85B60E20B34BD98297F8A941DF669B0F8F4A6B84446EE817BEC1A5149ABA5E46`.
- `rotation_records.py`:
  `C1B9D1C1BB5D0A645350DE006027CA88DAE1B9138C0FD50A4B74535103C35991`.

Static frontend verification alone does not establish loaded Python behavior.
The root's separately recorded matched server-stage and whole-selection trials
must supply live after evidence, original recovery and final fixture counts.

## Matched live performance qualification

The root agent completed three matched live pairs of 128 selected Codex-owned
rotations before and after this backend deployment. Each action retained two
Prepare requests and two verified Execute outcomes, with zero item-page or
rotation-catalog reads. All selected fixtures were restored after each pair.

| Execute/wire plus receipt spans, two transactions | Before samples (ms) | After samples (ms) | Median change |
| --- | --- | --- | --- |
| Delete 128 | 1846.6 / 1887.7 / 1861.7 | 1354.5 / 1332.1 / 1338.7 | 1861.7 → 1338.7 (**28.1% lower**) |
| Restore 128 | 1904.7 / 1845.9 / 1845.5 | 1406.2 / 1377.2 / 1353.4 | 1845.9 → 1377.2 (**25.4% lower**) |

These totals are measured Execute/wire/receipt spans across two bounded
transactions, not entire dialog interaction or a guarantee for every Library
size. Live and Windows offline values are different measurements.

A separate instrumented live Restore pair measured mutation at 352.6/358.6 ms
per 64-target batch, down from 565.0/574.9 ms (about 38%). Authorization remained
201.7/188.6 ms versus 183.7/184.4 ms: the improvement did not skip admission.
COMMIT measured 20.4/21.1 ms versus 24.6/25.3 ms, and receipt stages remained under
1 ms. Instrumented spans are separate from the three plain trial pairs and must
not be combined as independent whole-operation totals.

Root-owned closed-label evidence is retained in the parent checkout under
`artifacts/ha-rotation-execution-20261122/`, including `live-before.json`,
`live-after.json`, `live-server-stages-before.json` and
`live-server-stages-after.json`. The root temporarily enabled only the scoped
Library timing logger for the instrumented trials. The separate final logger
reset, lost-reply recovery and fixture cleanup evidence is recorded below;
performance observations do not by themselves establish recovery acceptance.

## Final recovery and cleanup acceptance

Root completed the optimized 128-record lost-second-reply test. The two bounded
batches contained 64 and 64 records. The UI showed 64/128 verified outcomes and
held the uncertain original; it hid unverified payloads while retaining Rotations.
The held phase issued zero hidden Board-page or rotation-catalog reads.
**Check Original sent zero Prepare and zero Execute requests** and retained the
expected verified recovery reload. The subsequent explicit Restore of all 128
records used two 64-target transactions with zero item-page/catalog reads.

Final fixture counts were 128 active and zero fixture Deleted rotations; the
four unrelated Deleted rotations were unchanged. No pending original remained.
Returning to the normal URL removed diagnostic controls. Browser warning/error
counts were zero/zero. Root reset the scoped Library timing logger to `NOTSET`
through HA's supported UI; no persistent verbose logger change was retained.

The closed receipt trace is `live-original-recovery.json`, and the final fixture
image is `final-restored.jpg`, under the same parent artifact directory. Together
with the matched performance trials, this completes the scoped live qualification.
It does not claim whole-product acceptance or remove expected verification and
refresh fallback. No WPF control, DPAPI, stored-secret access or .NET build was
used by this HA worker.
