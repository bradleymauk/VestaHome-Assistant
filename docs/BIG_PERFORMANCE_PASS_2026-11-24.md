# HA unchanged paints, startup recovery and dashboard action

BACK-150 / BACK-158 / BACK-157. The matching WPF pass and full comparison are
recorded in VestaHome/docs/validation/BIG_PERFORMANCE_PASS_2026-11-24.md. No WPF
application control or either AI-tab edit was used.

## Rendering and read lifecycle

Unchanged settled Current snapshots no longer paint. The visual owner includes
stream/generation/native entry, physical/virtual identity, finish, special bit
and mutable display glyphs. Active animations still settle when disabled.
Playground retains one host/renderer/signature capture, invalidated by current
cells, caret, selection or visual changes. External clearing forces painting.
Detachment clears the capture after preview-stop callbacks. Main Current and
Playground now explicitly retain cells, like Library; unmarked users retain
their existing replacement lifecycle.

| Unchanged updates | Current before ms | Current after ms | Playground before ms | Playground after ms |
| ---: | ---: | ---: | ---: | ---: |
| 64 | 24.093 | 0.090 | 14.539 | 0.325 |
| 128 | 38.361 | 0.179 | 26.359 | 0.601 |
| 200 | 58.202 | 0.264 | 42.467 | 0.964 |

Medians exercise production CurrentVisual/renderBoard and workspace renderPreview
with synthetic DOM after the initial paint. Paints fall from one per update to
zero. These are local costs excluding browser layout, HA scheduling and network.
Tools are current_board_paint_probe.mjs and playground_paint_probe.mjs.

Initial setup_retry with no loaded boards owns six bounded read-only discovery
attempts, a 15-second read deadline and exact requested target preservation.
Connection, load, selection, authority failure, foreground work, unresolved
originals and replaced/late owners are fenced. Adoption updates the existing
metadata/read stream without rebuilding the draft or Library. No publication,
unresolved original or command is retried.

## Profile and live evidence

The local disposable-store 512-record, three-move burst measures median policy
18.37 ms, preparation 19.30 ms, execution 39.94 ms and reconciliation 6.45 ms.
A live closed-label server tail shows policy queue waits approximately 0.6–1.1 ms
and worker work 12–17 ms, and one Execute worker around 50 ms. Nested substages
are not additive. No wider concurrency, permission cache, removed commit or
verification shortcut is justified. Backend runtime remains unchanged.

The same reviewed rotations 127/069/084 move out and back through the production
diagnostic queue. Both bursts accept all three at depth three, verify all three
receipts, retain thirteen fresh policy reads and restore category counts 125/0
via 122/3. No named reset/full-refresh fallback appears in the test windows.
Before/after queue totals are 1058.9/941.4 ms outward and 906.7/1085.5 ms returning;
these single bursts under background Windows load are variable, so no overall
queue-speed gain is claimed. No deliberate live lost reply or purge was injected.

The performance bundle restarted under revision 78da553dd38116d40cbcd132, serving
exact index.js bytes after all 470 runtime files matched. Native boards were ready
without Reconnect, but the brief setup_retry gap was not observed in this run;
deterministic offline race tests prove that branch. Normal Saved/Deleted ranges
and single-row actions pass. A flags-free 443-second idle check retains both
132-cell boards with no console errors. Temporary timing DEBUG was restored to
inherited NOTSET.

## Dashboard action and qualification boundary

The house-plus action moves directly above Favorite in the live action rail,
sharing its icon dimensions. Its accessible name, tooltip, guide, target identity
and availability/authority gates remain. Automatic hiding and saved-placement
detection are deferred by owner to BACK-157; no dashboard scan or state inference
is introduced.

All 1,638 frontend tests pass with zero failure/skipped/cancelled/todo cases.
The pinned source/toolchain/Ruff/format checks pass; all 2,368 isolated Python
foundation tests passed before the final dashboard-only markup/icon changes.
Python runtime behavior and backend test inputs did not change afterward.
The dashboard follow-through has a separate code-only backup and all 470 runtime
files match; restarted HA serves exact source at revision 66f27d5c8bdfd2c8539e19a9.
The installed buttons share one column and 36x36 dimensions. The exact action name
and tooltip remain, the selected Vestaboard guide opens, and cancel preserves the
workspace and restores focus. No frontend errors were recorded for that revision.
Automatic hiding remains deferred on BACK-157. TODO.md owns remaining status.
Local evidence is under VestaHome/artifacts/big-performance-20261124.
