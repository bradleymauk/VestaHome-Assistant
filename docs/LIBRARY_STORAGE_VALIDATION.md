# Isolated Library storage evidence

Synthetic candidate evidence, not HA Green hardware validation, an installed
Library, a release SLA or power-loss certification. TODO.md owns current status.
The owning design remains [LIBRARY_DESIGN.md](LIBRARY_DESIGN.md).

## Reproduce

Use the pinned CPython/locked tools from README, from the repository root:

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate.py
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate_library_storage.py
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate_frontend.py
```

On Linux use the pinned `python`. Foundation includes abrupt-process tests and
small probe-policy/correctness cases. The separate required scale gate runs all
1k/2.5k/5k sizes in both Windows/Linux foundation CI lanes, using existing pinned
tools. It repeats toolchain/lint checks and forbids socket/DNS activity. No size
is optional. The harness creates/cleans only owned TemporaryDirectory stores;
there is no CLI production-path input. Crash children inherit only Windows runtime
environment fields where needed and owned TEMP/TMP, use isolated/no-site Python,
install the socket ban and accept only the disposable probe directory namespace.
Reports contain counts/timing/allocation/size metrics, never paths, names, tokens
or board payloads. No HA configuration or credentials are selected.

On 2026-10-17 the owner set the recurring test ceiling to 5000 items, approximately
twice the anticipated maximum of 2500. This changes test workload policy only;
it does not impose a Library capacity limit. Prior 10k/50k results below are
historical one-time evidence, not requirements or additional recurring jobs.

## Workload and bounds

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
  These broad regression guards are not UX SLAs or content-count caps. tracemalloc
  excludes native SQLite caches, process RSS and OS file cache; figures are not
  total application memory usage.
- Backup/reopen must pass semantic checks and preserve the exact overwrite receipt.
  Timing includes metadata checks, copy and verification. A cooperative 30-second
  default budget covers native copy progress, not all metadata checks; an explicit
  positive per-call override is bounded to 60 seconds. Expiry still preserves the
  unacknowledged destination, returns incomplete and never implies verification.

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
the current 1k/2.5k/5k policy on each platform.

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

1. **Large-category ordering:** exact reorder inputs still admit at most 512 IDs
   and 64 KiB. A concentrated category can exceed 512 even within the 5k test ceiling. Existing exact
   reorder must reject oversize; do not truncate, silently chunk or call this a
   collection cap. Resolve a bounded scalable contract/adapter before activating
   large-category ordering in HA commands/UI. Other operations above are measured
   at every size. Search decisions remain deferred.
2. Wire integration-owned service/first-use and authenticated command lifetimes,
   revocation, invalidation and UI draft/result ownership. The demo remains memory
   only. Do not expose direct unreceipted mutation primitives to clients.
3. No schema migration, restore/reset, disk-full/damaged-media fault injection,
   native/whole-process memory or power-loss testing is implemented by this probe.
   Those remain distinct evidence, not inferred from process exits.
4. Separately approved HA Green installation/backup-inclusion/restore and hardware
   timing checks remain before live readiness. No real credentials/device are
   required for the current offline pass.
