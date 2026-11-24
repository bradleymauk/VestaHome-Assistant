# Deferred Library refresh and rotation settlement (BACK-150 / BACK-158)

## Proven reset race

A content refresh deferred behind an editor/action cancelled its policy watch,
then installed an unguarded failure callback. A newer verified page or session
could take over before that old refresh rejected. The callback still retired
the current Library, although the failure belonged to the old view.

The controlled regression fails on the original code and passes with a watch
ticket captured after cancellation. Only that ticket may report the refresh's
failure. A newer page, new session or explicit close suppresses the old callback;
an unsuperseded failure still retires the Library. Terminal authority retirement
remains immediate. The separate production observation owner already correctly
drains asynchronous unsubscribe and ignores a retired ACK failure; new controlled
tests cover those paths without changing them.

This proves and fixes one reset race. It does not establish that the unexplained
earlier live delayed reset had this cause. Failure-phase diagnostics remain.

## Matched disposable server profile

`tools.rotation_move_probe` uses actual production dispatch, Prepare, Execute,
delta generation and original reconciliation. It mirrors the current sixteen
fresh policy requests per three-move burst, using 512 and 2,500 synthetic boards
and 256/1,250 two-occurrence rotations. Each measured outbound burst has a return
burst; every original equals its committed receipt, and startup validation passes.
No live path, credential or network access is accepted.

Two samples in each direction give four uninstrumented bursts per catalog:

| Synthetic boards | 16 policy reads | 3 Prepare | 3 Execute | 3 original lookups |
| --- | ---: | ---: | ---: | ---: |
| 512 | 22.508 ms | 17.565 ms | 36.564 ms | 6.274 ms |
| 2,500 | 23.660 ms | 20.010 ms | 41.110 ms | 6.479 ms |

Separate instrumented runs attribute Execute's largest exclusive stage to SQL
commit (68.708/75.153 ms across twelve executions respectively). These are local
Windows disposable-store measurements, not HA Green, network or browser timings.
Instrumentation overhead and verification reads are excluded from plain medians.
No timing justifies removing fresh authority checks, merging receipt transactions,
weakening durability or adding concurrent writers. No such optimization was made.

Rotation-move logging now adds the existing opt-in closed-label queue/worker,
reservation, Execute substage, commit-and-delta and return-to-loop diagnostics.
Logger failures cannot replace the result; requests, names and payloads stay out.

## Live baseline before deployment

The existing administrator diagnostic reviewed exactly the same three Codex test
rotations (127, 069, 084) through the production queue. Both bursts accepted all
three at admission depth three. Counts changed 125/0 to 122/3 and returned 125/0.

| Direction | Queue | 3 Prepare | 3 Execute wire | 16 policy wire | Receipt verification |
| --- | ---: | ---: | ---: | ---: | ---: |
| Outbound | 1,292.1 ms | 131.5 ms | 159.9 ms | 305.8 ms | 1.8 ms |
| Return | 908.9 ms | 94.0 ms | 146.6 ms | 338.2 ms | 0.5 ms |

Captured queue windows contain no named refresh/reload fallback. Nested policy
and wire spans overlap; do not sum them. Generic read spans cannot establish
that every kind of full read was absent. No matched server speedup is claimed.

## Validation

The full pinned frontend gate passes 1,596 tests with no failures or skips.
The full pinned Python foundation gate passes 2,363 tests in 296.476 seconds;
Ruff, formatting, contract and source hygiene checks pass too. Offline evidence
does not by itself establish installed HA behavior.

## Installed retest

Both runtime files were installed over Samba after baseline hash checks, with
code-only originals retained under `vestahome-code-backups/20261123-deferred-refresh-race`.
HA was restarted through its authenticated Codex browser. The registered public
frontend revision `abf75a21d727d06e47158bfa` serves the new failure-ticket guard.

The same three fixture records again entered at admission depth three. Outbound
and return restored the original counts (125/0), with sixteen policy requests,
three Prepare, three Execute and three receipt verifications per burst:

| Direction | Queue | 3 Prepare | 3 Execute wire | 16 policy wire | Receipt verification |
| --- | ---: | ---: | ---: | ---: | ---: |
| Outbound | 1,040.2 ms | 89.9 ms | 170.8 ms | 293.3 ms | 0.8 ms |
| Return | 880.1 ms | 86.3 ms | 173.9 ms | 258.2 ms | 1.1 ms |

No invalidation or named refresh/reload fallback appears in these captured queue
windows. Variation overlaps earlier live trials; these numbers do not establish
a server speedup. Current authorization, revision and recovery checks were
retained. No WPF input or either AI tab was touched. A 162-second quiet window
after the first return retained the same category and original counts.

## Live server attribution

The standard Samba log path is not exposed. The authenticated HA raw-log UI does
expose filtered entries. A temporary runtime-only DEBUG override for precisely
`custom_components.vestahome.library_read_timing` captured another outbound/return
of the same three fixtures. Its action was restored to `notset` afterwards and
the reset appears in HA Action history. No configuration or credentials were read.

All three traced return preparations waited 0.7 ms for a worker, then spent
19.3/23.6/23.6 ms in the worker. All three executions waited 0.6/0.7/0.7 ms, spent
45.3/44.9/44.0 ms in the worker and took 15.0/16.9/14.7 ms to return to HA's loop.
The sixteen policy queries totalled 154.0 ms of server work (8.6–12.8 ms each),
against 463.5 ms of browser policy-wire spans. Those are different layers;
logging overhead and transport/scheduling separate them.

Two visible outbound Execute samples show commit-and-delta at 85.8/41.0 ms.
The slower sample had a 21.0 ms commit-authority check, a 20.0 ms durable commit,
9.2 ms transaction setup and a 6.2 ms catalog setup. The other sample's
corresponding values were 1.7/10.4/9.1/0.4 ms. These are nested inclusive stage
measurements, so do not add them. Mutation and receipt encoding/persistence were
small; weakening those checks would not explain this variation.

The traced queue totals were 1,323.9 ms outbound and 1,103.5 ms return. Each burst
still has sixteen policy reads, excluding a separate category-navigation read
between bursts. No reset or named fallback was captured, and counts again
returned to 125/0. This sample does not reproduce long server admission waits;
freshness/durability fences remain intact rather than speculatively cached away.
