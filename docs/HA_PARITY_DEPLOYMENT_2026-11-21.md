# HA parity deployment qualification

Documentation privacy note (2026-12-06): <HA_HOST> in backup/share paths is an illustrative placeholder. Recorded backup names and validation outcomes are unchanged.

The owner authorized deployment and desktop-only live acceptance of the Library
keyboard, carousel, preview geometry, restore-caption, intent and drop-outline
changes. No WPF control or .NET builds belong to this HA worker.

## Candidate and staging

- Product working-tree source snapshot:
  `977bff9425a7bf977afc9b818552de8cbdf762af`.
- Frontend revision: `d6f9929e9befc26f216ff101`.
- Review ZIP SHA-256:
  `be2f3fe0a556a8b18a21b40a0119259708bffe1c8e32a4805b2b9fec8fcb3dc2`.
- Package CRC, manifest hashes, exact runtime inventory and source stability
  verified before extracting 465 integration files.
- All 465 staged Samba file hashes verified at
  `\\<HA_HOST>\config\vestahome-code-backups\vestahome-stage-20261122-042937`.
- Installed frontend revision before deployment:
  `847771b82a732a3d289c1860`.

The reviewed directory-switch/rollback script and exact per-file candidate and
installed inventories are retained under the parent checkout's
`artifacts/ha-parity-deploy-20261121/`.

After the main-chat Browser runtime discovered the authenticated HA session and
the restart control was ready, the worker reverified every staged file and all
462 recorded original code hashes. Directory-switch promotion completed with
all 465 installed candidate hashes verified. The previous integration is retained
at `\\<HA_HOST>\config\vestahome-code-backups\20261122-142519\vestahome`.
`ha-deployment.json` records the switch. The root agent owns the authenticated
restart and native desktop acceptance. Promotion and restart occurred on
November 22, 2026; the document filename retains the source qualification date.

The root agent submitted one restart through HA's authenticated System UI after
checking the confirmation reported no running automations or scripts. Bounded
public HTTP probes initially observed a refused connection and then a 404 while
the integration registered its routes. The third probe completed successfully
at `2026-11-22T14:27:42.1495195Z`: all **140 served frontend JavaScript modules**
matched the deployed candidate SHA-256 values, under frontend revision
`d6f9929e9befc26f216ff101`. `served-modules.json` records this verification.
No second restart, credential read or authenticated request was needed for the
worker's static-code verification. The root browser also reconnected to HA.

## Validation and outstanding acceptance

The disconnected review package now explicitly admits the three new geometry and
hold-arrow modules. The package import-graph and geometry importer packet passes
all 15 tests. Earlier full frontend evidence remains 1,512 passing tests; see
`HA_LIBRARY_PARITY_2026-11-21.md`. The complete pinned Python offline foundation
gate passed all 2,305 tests in 271.118 seconds, including Ruff and formatting of
708 files. Complete output is recorded in
`artifacts/ha-parity-deployment-offline-gate.log`.

The independent `tools/policy_admission_probe.mjs` run completed at 64, 128 and
200 records. Warm runs admitted 4/7/13 policy reads and 1/2/4 writes respectively,
matching the existing 64-record continuation boundary. Its synthetic transport
and projection sink, imposed waits and concurrent foundation validation prevent
using its elapsed times as a live latency comparison. The complete closed-label
report is `artifacts/ha-parity-policy-admission-probe.json`.

HA HTTP port 8123 and the Samba integration path respond. Worker-context trusted
Browser discovery returned an empty list even when the main-chat panel was open.
The root agent subsequently discovered Browser IAB2 with the authenticated HA tab
and confirmed the restart UI was ready before authorizing the directory switch.
Browser acceptance stays in that main-chat context; a responsive TCP listener
does not prove authenticated application functionality.

No live move/delete/restore/purge burst has run in this worker's qualification.
Authenticated desktop keyboard, carousel, layout and receipt-recovery acceptance
remains with the root agent, which owns the separate live evidence. The next
live run must review Codex-owned fixtures, preserve each action's authorization,
receipt verification and original-only recovery, and record request counts,
settlement timings and full refreshes. Brad-owned data is outside that fixture
authorization. Synthetic tests do not establish native paint or server latency.

## Follow-up deployment

Native acceptance of this first bundle identified the held-arrow busy transition
and unrelated Board reads during an uncertain rotation original. Their four-module
follow-up is separately qualified and deployed as frontend
`58d6d890a65ef7f0969e16c0`, source snapshot
`81d33774de018fc2c0703d9132832396578d7255`, review ZIP SHA-256
`89c4f0fa44e33b15db9afc0f574031ee3140731162a78461b25969f86e92dd70`.
It passes the 1,529-case full frontend gate and retains this first bundle at
`\\<HA_HOST>\config\vestahome-code-backups\20261122-145111\vestahome`.
After the authenticated follow-up restart, all 140 served JavaScript hashes
matched at `2026-11-22T14:53:31.0904748Z`. The original manifests in this document's
artifact directory remain unchanged; follow-up evidence is separate under
`artifacts/ha-parity-followup-20261122/`. See
`HA_PARITY_FOLLOWUP_2026-11-22.md` for code/test boundaries. Root owns the final
desktop and matched-burst acceptance results.
