# Isolated Library storage evidence

These results cover isolated SQLite and wire requests. Installed HA, hardware,
and power-loss qualification have their own gates. Repository Issues own current status.
The owning design remains [LIBRARY_DESIGN.md](LIBRARY_DESIGN.md).

## Reproduce

Use the pinned CPython/locked tools from README, from the repository root:

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate.py
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate_library_storage.py
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate_frontend.py
```

On Linux use the pinned `python`. The separate required scale gate runs twelve
cases on Windows and Linux. At 1,000, 2,000 and 2,500 user Boards it exercises
Saved and Deleted browsing and concentrated category ordering for both Flagship
and Note. Each case creates an owned Library schema 18 (optimized) store with the packaged Color Field.
The gate forbids socket and DNS activity and emits counts, timings, allocations
and database sizes. It accepts only internally generated temporary paths.

The browsing workload checks all 32 user categories, a full receipt window,
bounded forward and reverse pages in recent order, and the exact typed frame and operation
receipt from a verified backup. The ordering workload submits real authorized
browser prepare and execute commands. It rejects partial, duplicate, foreign
and stale permutations, then proves exact ordering, same-token replay, and
an unchanged generation for a no-op. Startup, point reads and full walks retain
their existing time and allocation limits.

Foundation tests cover abrupt process exit, backup recovery and SQLite full
conditions on the same schema. The remaining results on this page describe
historical prerelease layouts and their previous workload shapes.

On 2026-10-20 the owner clarified a recurring testing maximum of about 2500 rows,
superseding the earlier 5000-row workload policy. Current sizes are 1k/2k/2.5k;
this does not impose an application limit or change protocol batch bounds.
Prior larger results below are historical evidence, not current requirements.

## Workload and bounds

Regular legacy and catalog probes now also measure `tail_page` and `reverse_page`
at every required size, under the unchanged two-MiB point-allocation and five-second
point-operation guards. Tail identities are compared with the independent forward
traversal's final page. These reads use existing indexes and bounded summaries,
not OFFSET, whole-collection retention or board payload decoding. All twelve
required workload shapes remain; current sizes follow the owner policy above.

Active legacy first/continuation/deep pages and streaming traversal now request
Saved capture-time/category details; catalog user-first-page and user traversal
do likewise. Existing point/traversal memory/time guards and all twelve 1k/2k/2.5k
workloads remain unchanged. Focused tests additionally deny SQL payload/overlay
reads, check optional wire shape and category rename/move/overwrite freshness,
and reject wrong flags/scopes or corrupt/oversized detail fields without repair.

Focused Saved batch-deletion fixtures additionally cover both legacy/catalog
wire admission, one generation/count receipt, duplicate/stale/trashed/original
rejection, exact 64-ID admission and 65-ID pre-reservation rejection, second-item
rollback, linked-overlay rollback, lost replies and collision-safe recovery.
Catalog abrupt-process fixtures stop after the first item archive, overlay update,
before COMMIT and after COMMIT; reopen sees the complete old batch or committed
batch/count receipt. These are logical crash/recovery checks in disposable files,
not physical power-loss, installed-browser or HA Green evidence.

The same required command now additionally runs the private catalog candidate's
regular and concentrated mixed original/user probes at every current size.
See [catalog candidate workload/ownership](LIBRARY_CATALOG_STORAGE.md) for fixture
and evidence boundaries. Existing user-only probes below remain required and all
original guards are unchanged. Combined sizes include thirty immutable originals,
not an extra thirty beyond the current test ceiling. Actual replacement/archive commands
may add their retained recovery records; this is a test scale, not a content cap.

Regular catalog probes additionally measure saved-user-only first pages and
category counts, and stream every active user identity independently from the
combined traversal. The same 2-MiB/5-second point guards and 60-second traversal
guard apply. Reports add content-free user_first_page/user_counts/user_walk
metrics; the twelve-workload command and selected maximum remain unchanged.

- 32 categories; 80% active / 20% Deleted; stable UUIDs, strict UTC metadata, long
  well-formed Unicode names. Each 132-cell board uses the longest canonical logical
  value (2564 JSON bytes). Bulk fixture SQL is **not** a public save-throughput
  benchmark; measured create/overwrite/replay use real reserved-token commands.
- Fill all 256 receipt slots with pending/committed no-op outcomes before startup.
  Traverse every active/Deleted identity using 64-entry keyset pages, retaining
  only the current page/cursor and one prior ordering key. Check exact counts and
  strict ordering, plus first, continuation and final-page timings.
- Measure startup normally, then separately with tracemalloc. Traced timings are
  instrumented results, not UI latency claims. The unchanged 30-second semantic
  budget applies to both runs; there is no benchmark-only timeout bypass.
- Guard peak traced Python allocations at 16 MiB for startup and 2 MiB for pages/
  mutations. Point-operation guards are 5 seconds, complete traversals 60 seconds.
  Counted category pages also run at every scale size under the same page memory/
  point-operation guards. Their active/Deleted totals and per-category sums must
  match the independently traversed fixture; no board payload is read for counts.
  These broad regression guards are not UX SLAs or content-count caps. tracemalloc
  excludes native SQLite caches, process RSS and OS file cache; figures are not
  total application memory usage.
- Backup/reopen must pass semantic checks and preserve the exact overwrite receipt.
  Timing includes metadata checks, copy and verification. A cooperative 30-second
  default budget covers native copy progress, not all metadata checks; an explicit
  positive per-call override is bounded to 60 seconds. Expiry still preserves the
  unacknowledged destination, returns incomplete and never implies verification.
- A separate all-active, single-category fixture at each size exercises complete
  identity reordering through prepare/execute, every revised member via bounded
  pages, same-token replay, a fresh no-op and startup readmission. Missing,
  duplicate, foreign and stale-generation permutations must fail without changing
  content or committing their receipts. The bounded envelope is 5000 UUIDs and
  256 KiB, not a content cap or partial/chunked ordering protocol. Admission/commit
  each have broad 16 MiB traced-Python and 15-second guards, not UX SLAs.

Local concentrated-category sample, 2026-10-17: 5k prepare/commit took 0.089/0.778s,
with peak traced Python allocations of 470/723 KiB respectively. These are one
desktop observation, not whole-process memory or HA Green performance evidence.
Source 8382eff passed all five jobs in
[run 39064932628](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39064932628):
209 foundation/39 frontend cases per Windows/Linux lane, all three regular and
concentrated-order workloads, 197 isolated HA, 7 HTTP and 54 Chromium/Firefox cases,
no required failures/skips.

## Current Windows sample, 2026-10-17

Source 3524317 passed every job in
[run 39063393647](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39063393647):
all three current sizes and 205 foundation/39 frontend cases on each Windows/Linux
lane, plus 197 isolated HA, 7 HTTP and 54 Chromium/Firefox cases, none failed/skipped.

CPython 3.14.8, SQLite 3.50.4; one desktop run, not a hardware-independent SLA.
Peak allocations below are traced Python only, not native/whole-process memory.

| Items | Main file MiB | Normal startup seconds | Startup peak KiB, traced |
| ---: | ---: | ---: | ---: |
| 1,000 | 4.35 | 0.151 | 101.9 |
| 2,500 | 10.80 | 0.628 | 93.0 |
| 5,000 | 21.56 | 1.220 | 93.0 |

At 5k, first/deep page reads were 21.7/8.1ms with tracing, and coherent backup
plus checks took 0.51s. All original invariants and allocation guards passed.

## Historical larger Windows sample, 2026-10-17

CPython 3.14.8, SQLite 3.50.4. One run, not percentile/cold-cache evidence; normal
desktop/background load was not frozen. CI emits fresh JSON per platform.

| Items | Main file MiB | Startup seconds | First/deep page ms, traced | Startup peak KiB, traced |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 4.34 | 0.189 | 9.9 / 4.7 | 95.7 |
| 10,000 | 43.18 | 1.684 | 17.5 / 29.5 | 97.6 |
| 50,000 | 217.50 | 11.877 | 13.1 / 10.9 | 106.9 |

At 50k, traced startup took 20.02s, active traversal 2.70s and Deleted traversal
0.67s. Create/overwrite were 6.1/7.7ms with tracing; same-token reconciliation was
0.8ms. Coherent backup plus checks took 2.56s. These are observations on this host,
not promises about HA Green. The maximum payload/long-name mixture intentionally
costs more disk than many short real boards. Nothing is trimmed or evicted.

The initial source 38a9c8e passed local/Linux probes, but Windows CI's 50k backup
exceeded the prototype two-second copy budget in
[run 39062210832](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39062210832).
This is measured runtime-policy evidence, not a skipped workload: the default is
now 30 seconds, capped at 60 for explicit overrides. A test retains the original
two-second expiry scenario, another verifies default-budget expiry, and invalid
budgets are rejected before destination creation. At that correction all three
original sizes stayed required. The owner subsequently reduced the recurring
ceiling to 5k; memory, integrity, deadline and no-skip gates are unchanged. The
table preserves the earlier successful local sample; fresh CI output measures
the then-current 1k/2.5k/5k policy on each platform; the 2026-10-20 policy above
supersedes those recurring sizes, not the historical measurements.

The corrected larger historical source 0332163 also passed all five jobs in
[run 39062814030](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39062814030)
before the owner reduced the recurring workload ceiling. Larger workloads are
not required by the current CI policy.

## Abrupt-exit recovery evidence

Children call os._exit(73), with no Python rollback/finally. A one-page fixture
cache forces journal spill; the precommit case verifies a nonzero hot journal
before reopening. This is process-crash evidence, not power-loss proof.

1. Before COMMIT: native recovery restores original generation/pending token;
   retry commits once.
2. After create COMMIT, before reply: reopen returns the original receipt;
   replay never creates another item.
3. Between overwrite archive/replacement: no orphan archive or partial target;
   retry stages exactly one recovery copy.
4. After overwrite COMMIT: target/one recovery copy survive; replay returns
   original receipt metadata rather than creating another archive.
5. During grouped category archival: members/category roll back together;
   same-token retry returns the exact affected count.
6. During initialization: preserve the partial file; startup/create cannot
   silently reset it or report a successful empty Library.
7. During backup: source remains unchanged; preserve the unacknowledged destination,
   refuse overwrite on retry and permit a separately named verified backup.
8. After recreating a missing category but before restoring its item: native
   recovery removes the uncommitted category and retains the Deleted item/pending
   receipt. Retry restores once with a collision-safe name, preserving newer data.
9. After restore COMMIT but before reply: replay returns the original receipt,
   with exactly one active item and no duplicate recovery.
10. Before/after virtual Playground COMMIT: reopen retains the prior/committed
    complete virtual Current respectively, without changing Library generation
    or committing an unrelated pending receipt. No physical provider is involved.

Native quota-failure tests restrict only a disposable connection's SQLite
max_page_count; they never fill the OS volume. Actual SQLITE_FULL during overwrite
must roll back archive/ranks/revisions/generation and leave a pending receipt.
Lifting the quota permits the same token to commit once. Actual SQLITE_FULL during
backup leaves the source byte-identical, preserves the unacknowledged destination,
refuses its overwrite and permits a separately named verified copy. This exercises
SQLite's native error paths, not physical disk exhaustion, damaged media or
power loss. See [SQLite page quota](https://www.sqlite.org/pragma.html#pragma_max_page_count).

The tests exposed read-only startup's inability to roll back a hot journal.
Recovery now permits one existing-file mode=rw attempt only for the specific
SQLITE_READONLY_ROLLBACK error, after checking the fixed 100-byte file header,
private application ID and current schema. Foreign/unsupported headers and
ordinary read-only errors cannot use that path. SQLite owns locking/rollback;
query_only is enabled after native recovery so even an injected admission write
is rejected. No application DML or manual journal parsing/editing/deletion occurs. Sources:
[hot-journal recovery](https://www.sqlite.org/lockingv3.html#dealing_with_hot_journals),
[file header](https://www.sqlite.org/fileformat.html#the_database_header),
[Python allocation tracing](https://docs.python.org/3.14/library/tracemalloc.html).

## Remaining admission and deployment gates

1. Verify the integration-owned first-use/stop adapter in isolated HA, then wire
   authenticated command lifetimes, revocation, invalidation and UI draft/result ownership. The demo remains memory
   only. Do not expose direct unreceipted mutation primitives to clients.
2. No schema migration, whole-store restore/reset, physical disk-full/damaged-media,
   native/whole-process memory or power-loss testing is implemented by this probe.
   Native SQLITE_FULL quota coverage above is narrower evidence, not certification.
3. Separately approved HA Green installation/backup-inclusion/restore and hardware
   timing checks remain before live readiness. No real credentials/device are
   required for the current offline pass.
