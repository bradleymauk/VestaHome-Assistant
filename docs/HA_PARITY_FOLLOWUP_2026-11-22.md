# HA native-acceptance follow-up

Documentation privacy note (2026-12-06): <HA_HOST> in backup/share paths is an illustrative placeholder. Recorded backup names and validation outcomes are unchanged.

The November 22 live acceptance of frontend `d6f9929e9befc26f216ff101`
identified two reproducible frontend issues. These fixes preserve authorization,
exact original receipt recovery and refresh fallback.

- `carousel-hold.js`: a held Boards arrow's first navigation invokes the normal
  asynchronous Library run, which immediately disables the arrow during verified
  thumbnail loading. The previous disabled observer retired the hold at that
  first frame. The helper now waits for the exact navigation Promise before
  scheduling another repeat, without overlapping reads. Hidden/unmounted/closed,
  cancelled/released/capture-lost gestures retire immediately; late completions
  cannot restart a released or replacement gesture. A truly disabled settled
  endpoint stops. Ordinary click and keyboard behavior remain unchanged.
- `library-panel.js` and `library-record-rotations.js`: deferred visibility used
  the board metadata enumeration for any uncertain bulk original, including a
  selected rotation write. A live lost-reply trace showed 16 Board-page reads.
  The visibility hold then treated Rotations as inactive and exposed Boards.
  The exact matching rotation batch now hides its cached payload surface while
  retaining its navigation context. It skips unrelated hidden Board reads;
  opening/closing authority proofs and other retained editor validations remain.
  No recovery or future batch is replayed.
- `library-move-benchmark.js`: the existing administrator-only, double-opt-in
  diagnostic now has a separate **Queue reviewed deletes** button. At most three
  checked current-page targets pass fresh Delete permission and identity/context
  checks and enter the ordinary recoverable queue synchronously. Destination is
  irrelevant to Delete; permanent deletion is not exposed. This permits a matched
  three-admission burst on a server faster than serialized browser gestures,
  without artificial delays, raw wire writes or weakened receipt handling.

## Offline evidence

The pinned full frontend syntax/test gate passes all **1,529 tests**, with zero
failures, skipped, cancelled or todo cases. Artifact:
`artifacts/ha-parity-followup-frontend-gate.log`. The focused hold/diagnostic packet
passes 27 cases; recovery/visibility/policy packet passes 76. Contract verification
and the 15 packaging/importer cases pass. The previously qualified full Python
foundation gate remains 2,305 passing tests; this follow-up changes only the four
runtime JavaScript modules named above, tests and documentation.

The deterministic hold test runs the actual `LibraryNavigation` port with a held
thumbnail Promise, exercising temporary arrow disabling and its mutation
observer. The real 200-rotation continuation fixture loses its second committed
reply, then verifies no Board enumeration/payload reads, hidden stale rotation
pixels, retained section/scroll, fresh authority rejection and an unchanged
original hold. These tests do not establish native paint or live server timings.

Deployment identity, rollback and served-code evidence are recorded by the
follow-up deployment manifest under the parent checkout's
`artifacts/ha-parity-followup-20261122/`. Root owns authenticated restart and
live acceptance evidence; no WPF control, .NET build, DPAPI or stored credential
access belongs to this follow-up.

The reviewed working-tree candidate is source snapshot
`81d33774de018fc2c0703d9132832396578d7255`, frontend revision
`58d6d890a65ef7f0969e16c0`, with review ZIP SHA-256
`89c4f0fa44e33b15db9afc0f574031ee3140731162a78461b25969f86e92dd70`.
The per-file manifest diff against the first deployed candidate proves exactly
the four runtime changes described above; all 465 staged integration files were
verified. First-deployment manifests and the original rollback remain retained
in their separate `artifacts/ha-parity-deploy-20261121/` evidence directory.

Directory-switch promotion completed with all 465 installed hashes matching.
The previous `d6f9929e9befc26f216ff101` integration is retained at
`\\<HA_HOST>\config\vestahome-code-backups\20261122-145111\vestahome`.
The root agent was notified only after installed verification completed and
owns the subsequent authenticated restart and native acceptance.

The root agent submitted one follow-up restart through HA's authenticated System
UI with no running automations or scripts reported. Bounded HTTP verification
observed refused and then 404 startup responses before succeeding at
`2026-11-22T14:53:31.0904748Z`: all **140 served JavaScript module hashes** match
frontend `58d6d890a65ef7f0969e16c0`. `served-modules.json` retains the result.
There was no retry restart. Native hold timing, matched delete admissions and
rotation lost-reply request-count comparisons remain root-owned acceptance.

## Qualified native acceptance

The root agent completed desktop browser acceptance against served frontend
`58d6d890a65ef7f0969e16c0`:

- Holding the right carousel arrow for 1.2 seconds advanced from 1–4 to 17–20;
  the position remained 17–20 after release. Holding left for 1.6 seconds returned
  to 1–4 and disabled Previous. This demonstrates continued native hold movement
  and release/endpoint stopping, beyond the offline Promise/clock tests.
- The reviewed three-delete diagnostic admitted all three targets with queue
  depth three. Queue time was **771.5 ms**, with three Prepare requests and three
  verified Execute outcomes, six policy reads, zero item/category reads, one
  thumbnail batch and one render. The reviewed fixture counts returned to 59 in
  Restore Test Boards and two in the separate temporary category after cleanup.
- Repeating the 127-rotation lost-second-reply case retained the Rotations
  expander (`aria-expanded=true`) and hid the unverified list. The entire held
  phase issued **zero item-page reads**, compared with 16 in the first deployed
  trace. Two Prepare and two Execute requests covered the selected batches;
  Check Original issued no writes. Original recovery retained its expected one
  item-page plus rotation-catalog reload rather than bypassing verification.
  Restoring all 127 fixtures used two Execute requests with zero item/catalog
  reads. Final fixture state was 128 active and zero Deleted; the four unrelated
  Deleted rotations were unchanged.
- Returning to the normal URL removed diagnostic controls. No pending original
  remained. The browser warning/error census was zero/zero for this acceptance.

Root-owned evidence is retained under the parent checkout's
`artifacts/ha-parity-deploy-20261121/live/`:
`hold-repeat-followup.json`, `three-delete-queued-followup.json`,
`rotation-receipt-recovery-followup.json` and `final-saved-rotations.jpg`.
These are specific desktop/native and reviewed-fixture observations, not a
whole-product performance guarantee or a claim that expected recovery refreshes
were removed. Authorization, verified receipts, original-only recovery and the
full refresh fallback remain in place. No WPF control was involved.
