# Replacement-row reconciliation — BACK-150 / BACK-158

## Measured cause

A timing-only build (`dde8f3e283e810c2c3215901`) passed 1,614 frontend tests,
was installed with checked baseline hashes and a code-only Samba backup, and HA
restarted. It subdivides the existing preview DOM span into closed, opt-in state,
construction, reconciliation and focus labels. No identity/content is logged.

In the matched three-move outgoing burst, state capture cost 0.5 ms, construction
1.4 ms, reconciliation 81.3 ms and focus restoration 0.0 ms. Reconciliation's
three calls were 45.7, 15.2 and 20.4 ms. The full preview DOM span was 93.1 ms,
with queue 751.9 ms. The return burst had reconciliation 2.9 ms, DOM 10.2 ms and
queue 548.4 ms. Both accepted all three reviewed moves at admission depth three,
and returned the original 125/0 category counts. No physical publish occurred.

The retained-row animation loop measured one final position, started that row's
animation, then measured the next row. These alternating reads and transform
writes repeatedly synchronized style/layout. The fix gathers all retained final
positions first and starts animations only after the layout-read phase ends.

## Offline qualification

The regression fails against the old loop: its first animation occurs after one
measurement, instead of after all nineteen retained rows. With the fix, every
measurement precedes the first animation and all nineteen motion distances,
membership and both scroll axes match the expected result. Existing cancellation,
explicit-origin, reduced-motion, keyboard, focus, selection, observer, generation,
authority, foreground and original-recovery cases remain in the full gate.

`tools/row_reconcile_probe.mjs` exercises production reconciliation with synthetic
DOM at 20, 64 and 128 rows, modeling three cumulative removal/backfill steps:

| Rows | Geometry reads (unchanged) | Animations (unchanged) | Read-after-dirty-write barriers, before → after |
| --- | ---: | ---: | --- |
| 20 | 108 | 54 | 56 → 5 |
| 64 | 372 | 186 | 188 → 5 |
| 128 | 756 | 378 | 380 → 5 |

Barrier counts are causal DOM-boundary proxies, not measured browser reflow
counts or latency. The live comparison below determines the timing effect.

Final full frontend gate: 1,615 passed, zero failed/cancelled/skipped/todo. The
focused packet passed 89 tests. Source/toolchain, Ruff/format and contract checks
pass. Runtime Python is unchanged; no fresh full Python, WPF, DPAPI or physical
publication test is claimed. Neither AI tab nor the shared board renderer changed.
Authorization, revision/generation fences, receipt verification, original-only
recovery, foreground priority and full-refresh fallback are unchanged.

## Optimized deployment and live retest

Installed frontend revision:
`60c1d456c7441969a02749ea`. The profiling deployment was checked before copying,
another code-only backup retained, installed bytes verified, and HA restarted.

The complete installed runtime matches all 469 tracked code files. The matched
127/069/084 test rotations ran twice out and back using the production queue.
Every burst accepted three at depth three; both pairs restored counts 125/0.

| Stage (ms per three moves) | Profile outgoing | Optimized outgoing 1 / 2 | Profile return | Optimized return 1 / 2 |
| --- | ---: | --- | ---: | --- |
| Row state | 0.5 | 0.7 / 2.5 | 0.2 | 0.4 / 0.2 |
| Row construction | 1.4 | 2.4 / 0.9 | 0.1 | 0.0 / 0.0 |
| Row reconciliation | 81.3 | 18.3 / 16.3 | 2.9 | 3.9 / 3.1 |
| Focus/scroll restoration | 0.0 | 0.1 / 0.0 | 0.2 | 0.3 / 0.1 |
| Full preview DOM | 93.1 | 33.4 / 28.6 | 10.2 | 10.7 / 9.0 |
| Full browser | 163.7 | 106.9 / 96.7 | 54.0 | 56.3 / 52.5 |
| Queue | 751.9 | 659.4 / 619.8 | 548.4 | 542.8 / 677.5 |
| Preview wire | 23.6 | 23.7 / 22.8 | 0.2 | 0.2 / 0.4 |
| Policy wire, thirteen calls | 218.8 | 213.1 / 195.8 | 205.6 | 205.4 / 293.3 |
| Prepare, three calls | 100.5 | 92.7 / 96.4 | 88.2 | 86.7 / 109.4 |
| Execute, three calls | 150.3 | 146.5 / 145.3 | 145.8 | 141.7 / 156.9 |
| Receipt verification, three calls | 0.8 | 1.0 / 0.9 | 0.5 | 0.7 / 1.0 |

Outgoing reconciliation averaged about 79% lower, the full preview DOM span 67%
lower, and queue time 15% lower in this small matched sample. Cache-only returns
have little animation work and no consistent queue improvement: the second
return had about 88 ms more policy wire time and slower Prepare/Execute. These
measurements do not promise a general end-to-end speedup under other loads.

All bursts retain thirteen policy reads and three Prepare/Execute/receipt checks.
Windows include the final post-queue policy check and stop before user category
navigation. Empty preview-wire timing spans still occur; outgoing moves have
one verified batch payload and cache-only returns download no definitions.
Stages overlap and must not be summed. No console error or named retirement,
reload or full-refresh-fallback signal appeared in the measured windows; this
does not prove that every generic read was absent. Original/lost-reply recovery
remains covered by the isolated full frontend gate; no live reply was discarded
for this latency comparison. No server logging override was enabled.

An 87-second quiet check retained the selected source category and 125/0 counts,
without a named Library signal. Separately, the live-target preview became
unavailable (zero cells). The normal main workspace loaded without console
errors; reopening Library/Rotations restored all 132 target-preview cells without
a write. This transient availability observation is not attributed to the layout
change and remains a BACK-158 session/target-refresh follow-up. HA was left at
the normal workspace URL with diagnostic flags removed and Library closed.
