# Queued rotation backfill and control updates — BACK-150 / BACK-158

## Changes and safeguards

The first receipts of a queued rotation category-move burst trim moved rows but
defer missing previews while further moves wait. The last successful move uses
the normal verified reader to fill the gaps in one batch. A stopped suffix uses
the existing foreground-aware scheduler at drain instead. Every receipt keeps
its fresh closing policy; normal completion adds no policy exchange. Unknown
originals block the deferred read until recovery. No mutation is replayed.

Active browser controls bypass the generic outer busy toggle because the browser
immediately recomputes their final state. Repeated disabled, visibility, drag and
selection writes are skipped when equal. Authority checks still execute on every
sync; geometry and carousel-edge checks are not cached. No server, receipt,
revision, authorization or permission-cache behavior changes.

## Offline evidence

Four new regressions failed against the prior implementation. The updated full
frontend gate passes 1,608 tests with no failures, cancellation, skip or todo.
Source/toolchain, Ruff/format and contract checks pass. Python runtime source is
unchanged; this pass does not claim a new full Python or WPF validation run.

`tools/rotation_backfill_probe.mjs` uses production RotationBrowser/carousels and
synthetic DOM/data only, ten measured repetitions after warmup:

| Measure | Before | After |
| --- | ---: | ---: |
| Replacement preview reads per three outgoing moves | 3 | 1 |
| New DOM nodes | 96 | 96 |
| Property writes across six unchanged browser syncs | 1,800 | 0 |
| Median local duration | 42.969 ms | 36.333 ms |

This measures local component work, not browser layout, HA or network latency.
The same three replacement rows still have to be rendered. Regressions exercise
actual exact metadata-delta adoption, batch identities/generation, retained row
identity, selection, focus, both scroll axes, unresolved-original blocking and
resumption, close/category retirement, stale-generation refresh fallback and
immediate authority loss.

## Deployment and live comparison

Four runtime modules were installed with pre-copy
HEAD-byte verification, a code-only Samba backup and matching installed hashes.
Frontend content revision: `e7ca5ae6f2cf0f213966c0af`.

HA restarted and served that revision (public module route returned 200). The
whole-runtime Samba audit matches all 469 tracked code files. The startup panel
briefly reported integration setup retry; its normal Check again action opened
the workspace after HA finished starting. No setup setting or credential changed.

The same three reviewed test rotations (127, 069, 084) used the production queue
twice out and back. Every burst accepted three of three at admission depth three.
Counts changed 125/0 → 122/3 → 125/0 on each pair; no physical publish occurred.

| Stage, ms per three moves | Prior outbound pair | New outbound pair | Prior return pair | New return pair |
| --- | --- | --- | --- | --- |
| Queue | 877.0 / 883.2 | 825.0 / 771.1 | 577.5 / 577.7 | 634.7 / 636.5 |
| Preview wire | 60.6 / 59.3 | 31.8 / 22.6 | 0.3 / 0.4 | 0.3 / 0.4 |
| Preview DOM | 163.3 / 152.7 | 102.8 / 100.3 | 5.9 / 7.3 | 8.7 / 5.5 |
| Browser | 272.7 / 260.8 | 178.9 / 168.0 | 50.1 / 51.2 | 65.7 / 61.1 |
| Queue notification, six calls | 71.7 / 101.0 | 79.8 / 74.7 | 57.7 / 50.4 | 66.3 / 67.6 |
| Policy wire, thirteen calls | 205.8 / 196.7 | 244.5 / 244.8 | 207.8 / 195.4 | 257.5 / 251.5 |
| Prepare, three calls | 104.6 / 88.7 | 89.9 / 88.3 | 92.0 / 92.6 | 85.5 / 87.7 |
| Execute, three calls | 153.3 / 144.9 | 147.3 / 147.9 | 141.9 / 142.3 | 147.1 / 149.6 |
| Receipt verification, three calls | 1.2 / 0.6 | 1.0 / 0.8 | 0.5 / 0.4 | 0.5 / 0.8 |

Outbound queue averages improved about 9%; preview DOM work about 36%. Return
trips had no replacement previews and did not improve: policy/network work was
roughly 44–56 ms higher, with notification cost also varying. There is no claim
of a consistent live notification or return-queue speedup. The deterministic
result is one replacement preview request and no redundant property writes.

Timing windows start at the first queue notification and include the final
post-queue policy check, ending before category-navigation work. Every burst has
thirteen policy reads, three Prepare/Execute/receipt verifications. Empty preview
stages still emit timing spans; three preview-wire spans do not mean three
payload requests. The offline request assertions and response-decode totals
(twenty outgoing versus nineteen on cache-only returns) establish one extra
payload exchange in the outgoing burst. Nested stages overlap and must not be
summed. No named retirement, reload or refresh-fallback signal was observed in
the four burst windows; this is not proof that every generic read was absent.
Lost-reply/original recovery is covered by the isolated frontend suite; no live
lost reply was injected in this matched latency comparison.
