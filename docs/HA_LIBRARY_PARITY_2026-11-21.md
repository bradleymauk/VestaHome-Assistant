# Library keyboard and presentation parity — 2026-11-21

Owning work: BACK-150 / HA-003. Parent `TODO.md` owns delivery and deployment
status. This evidence is offline source/synthetic qualification only.

## Changes

- Saved/Deleted rotation selection accepts repeated Shift+Arrow navigation and
  seeds an absent range anchor from the focused row. Range contraction, endpoint
  focus and permission-filtered bulk selection retain the production list and
  preview owners. IME, text/action controls, retired authority and repeated Delete
  remain excluded.
- Flagship board previews use the measured 888:329 housing plus WPF's fitted
  face/pitch geometry: measured gaps × 0.9, half the original vertical housing
  margins and centered fitted faces. Empty thumbnails reserve this same aspect.
  Author/privacy badges remain overlays outside the board's measured geometry.
  CSS uses one shared set of column/row coordinates rather than per-cell JS
  measurement or retained view-model geometry.
- `contracts/locks/preview-geometry-contracts.lock.json` pins
  `spec/flagship-preview-geometry-v1.json` by normalized SHA-256:
  `588a39327ce6c6cc9b8a579007b2f4095cffe7b0c81051822233fca39ae01638`.
  The dedicated importer follows the existing reviewed-working-tree transition
  import pattern. The ordinary contract gate now checks its authenticated snapshot
  and generated inert JS module too. No runtime cross-checkout reference exists.
- Visible single, bulk, original and bundled lifecycle action captions use the
  already pinned `RestoreMessage`, `restore`. Scope remains descriptive in
  headings/tooltips. Historical imported aliases and unrelated AppText pins stay
  unchanged; they no longer drive these action captions. The AI template-master
  reset remains product-specific.
- The redundant ordinary shared-change dialog is removed. Ordinary intent consent
  requires the exact reference-equal, frozen descriptor of the current owned
  `prepared` writer operation. The writer still binds its token and payload,
  checks authority/revision before execution, verifies receipts and preserves
  original-only recovery. Permanent purge and reviewed bulk destructive actions
  retain their explicit confirmation; unknown outcomes cannot borrow consent.
- Boards and rotation carousel arrows repeat the existing production navigation
  action after 250 ms and every 50 ms while held. Release/cancel/capture loss,
  blur, disabled/hidden/unmounted controls and teardown stop the single timer.
  A repeated hold consumes its release click; ordinary click/keyboard navigation
  is retained. The helper owns no permissions, requests or lifecycle policy.
- Valid category targets use a 2px solid primary-accent outline, -2px offset and
  4px radius for Boards/Rotations. Selected backgrounds/text remain independent.
  Invalid hover/drop paths clear the previous outline without admitting a drop.

## Validation

- Pinned CPython 3.14.8 and Node 24.19.0 frontend gate: **1,512 passed**, zero
  failed, skipped, cancelled or todo tests, no warnings. Includes syntax checks
  and the existing no-network/capability-denied test environment.
- Three geometry importer tests pass, including malformed numeric/shape rejection
  and hash mismatch rejection before any output write.
- Ruff check and format verification pass for the two changed import tools and
  new importer test file.
- Normal `tools/import_contracts.py --check` passes, including geometry, while
  leaving the historical text-resource revision and unrelated hashes untouched.
- New regressions cover repeated/initial keyboard ranges in both lifecycle modes,
  permission filtering, 250/50-ms pointer timing and cleanup, exact prepared-intent
  consent, stale policy/lost originals, purge exclusion, caption parity and invalid
  target cleanup. Geometry vectors cover 1×, 1.25×, 1.5× and 2× scaling.

Artifacts: `artifacts/ha-parity-worker-frontend-qualified.log` records the final
full frontend gate; earlier focused/failed qualification logs are retained with
their original results. A new caption regression caught and corrected the last
selected-original use of the historical `restore all selected` alias.

No .NET build, WPF control, DPAPI, stored-secret access, live HA request,
production-data mutation, deployment, restart, commit or push was performed by
this worker. Actual browser layout/input and installed HA acceptance remain
separate from these synthetic DOM, CSS-contract and arithmetic checks.
