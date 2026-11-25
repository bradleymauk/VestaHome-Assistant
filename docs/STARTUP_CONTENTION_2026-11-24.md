# Startup and foreground/background contention

BACK-150 / BACK-158 / ENG-005. Existing native HA startup logs show a setup-over-
ten-seconds warning and temporary setup retry, followed by recovery. That warning
does not identify the expensive stage or establish a database cause. Existing
setup failure provenance is retained and now gains numeric stage/total timing.

## Measured attribution replay

Startup/reload projects an existing native attribution receipt idempotently.
Previously even a complete unchanged receipt set entered BEGIN IMMEDIATE.
The new path verifies requested keys and stored actors in a single fresh read
transaction after the same file/schema/quick-check/limit checks. Complete proof
returns without writer reservation. A missing key rolls back the read and uses
the original write transaction, rechecking each key inside that transaction.
Supplied and stored actors remain validated; replay cannot replace the original
actor. No authorization cache, write retry or original-outcome bypass is added.

The pinned network-blocked tools.attribution_startup_probe owns disposable stores
and accepts no production path or credentials. Each set is replayed five times:

| Receipts | Warm median before / after | Writer reservations before / after | Reserved-writer replay before / after |
| --- | --- | --- | --- |
| 1 | 0.993 / 0.995 ms | 5 / 0 | 357.870 ms failure / 0.956 ms success |
| 64 | 1.221 / 1.378 ms | 5 / 0 | 353.503 ms failure / 1.251 ms success |
| 200 | 1.990 / 1.906 ms | 5 / 0 | 358.317 ms failure / 1.730 ms success |

The justified improvement is avoiding unnecessary writer contention, not an
uncontended CPU/latency speedup or proof that this caused the installed startup
warning. Four regressions check real reserved-writer replay, first-actor retention,
mixed missing-key atomicity/write fencing, corrupt actors and supplied validation.
The shared FIFO scheduler, four-reader bound and writer fairness are unchanged.

## Startup attribution

Setup stages remain source-owned fixed labels. DEBUG logs record per-stage and
total milliseconds. One ten-second watchdog reports current and slowest stage,
elapsed time and watchdog scheduling lag; the final total captures completion,
failure or cancellation without formatting any error or configuration data.
Fast setup adds no warning. The observer never retries setup or participates in
admission, mutation, receipt retention or recovery. Four virtual-clock/lifecycle
tests cover lag attribution, fast silence, logging failure and cancellation.

Evidence is under the parent repository's artifacts/ha-startup-contention-20261124/.
Full foundation qualification passes all 2,397 tests. The required synthetic
Library/storage scale gate also passes at 1,000/2,000/2,500 records, including its
disposable crash/recovery cases. No frontend or .NET code changed in this slice.

## Installed acceptance

The three backend files were copied over Samba after a code backup to
vestahome-code-backups/startup-contention-20261124-151400. All 477 installed runtime
files match current source hashes; frontend revision remains
9c340e38dab8b3d2e7fdce52. One authorized restart was completed through the main
chat's Codex in-app browser. No alternate browser was used.

The 15:18 Eastern startup reproduced the delay. The ten-second observer reported
integration/library at 10,060.2 ms overall, 9,530.2 ms in that stage and only
60.2 ms watchdog scheduling lag. The final returned setup took 12,113.7 ms;
Library initialization accounted for 11,346.5 ms. This localizes the remaining
delay to async_setup_library's inclusive initialization, attachment and recovery
work, without establishing which sub-operation or executor wait dominates it.
It does not establish a long event-loop freeze or a matched startup speedup.

The workspace briefly showed its retained waiting-to-start recovery state, then
recovered without another restart. Current state and normal controls returned;
opening Library completed with 436 board category records and enabled browsing.
Fresh filtered HA logs showed only the bounded timing messages and HA's generic
setup-over-ten-seconds warning, with no new VestaHome failure entry. No publication,
category move or destructive action was performed in this acceptance.

Next profiling under BACK-150 / BACK-158 should separate Library service startup,
History validation, connected attachment and native-removal recovery, including
executor admission versus work time, before changing their ordering or caching.
The follow-up implements these four closed stage labels and startup-only job
timing for FIFO queue, executor wait, callable work and loop return. At most
sixteen jobs are observed per setup attempt; normal/non-setup operations retain
their original callable. A queued job retains its submitting label even when a
different task later pumps the scheduler. Incomplete executor work is not logged
as completed, and a retired observer admits no further inherited-context jobs.
Five isolated regressions verify timing separation, original result/exception,
bounded lifetime, unchanged entry retry classification and the actual Library
worker adapter. Final qualification passes all 2,402 backend tests in three
exhaustive, disjoint Windows partitions (757/771/874), with zero failures/skips.
The five backend files and the side-chat's two validated Activities settings
modules are installed over Samba; all 478 runtime files match source. The latter
has separate full frontend evidence of 1,670 passing tests. The public frontend
revision is ee71d027141c6e06a46b3ed5. Backup:
vestahome-code-backups/library-startup-20261124-153158. A diagnostic restart was
completed in the Codex in-app browser. Evidence:
parent artifacts/library-startup-breakdown-20261124/.

The 15:34 Eastern restart measured library_start work at 20,530.1 ms, FIFO queue
at 0.9 ms, default-executor wait at 0.7 ms and loop return at 12.4 ms. Gateway
work took 1,622.2 ms (0.2 ms queue, 0.4 ms executor wait, 0.9 ms return).
Integration setup returned in 24,533.7 ms; the watchdog was only 18.7 ms late.
The workspace recovered normally. Filtered HA logs contained the expected
timing records and generic setup warning, without a new VestaHome failure.
This run is slower than the previous run, not evidence of a speedup. It
attributes the dominant cost to actual initialization work, not executor
starvation, and does not justify more worker concurrency.

A socket-blocked disposable 400-board/200-rotation profile spent 145 ms in
repository admission, including 89 ms rotation validation. A cold actual
InstallationRepository profile with 2,500 boards/1,250 rotations and a cleared
immutable baseline cache took 886 ms locally: semantic admission 876 ms,
rotation validation 542 ms, SavedRotation decoding 444 ms and base item
validation 238 ms. These are nested inclusive cProfile times, not additive
latency measurements or a reproduction of installed data/hardware. Cold
manifest/owner selection was small in this synthetic fixture. Next profiling
should separate installed semantic-validation sections and compare streamed
row decoding/JSON round trips on disposable representative fixtures before
changing validation. No additional caching or validation bypass was introduced.

The Activities modules required a full frontend reload to activate the new
content-addressed module graph. Live scope switching preserved Playground's
pending Board change detected choice and showed a themed mixed-state tooltip.
Saving in Playground scope changed only that virtual preference; a fresh read
confirmed the physical board remained enabled. The virtual preference was
restored and freshly read back, with all original choices retained (rotation
member recording off, other listed choices on). No publication or script ran.
Authorization, original outcomes, receipt verification and recovery are unchanged.
Neither WPF nor either AI tab was controlled or changed. No stored key or
production SQL was used. Screenshots are in the evidence directory's live/ folder.

## Retained codec optimization

BACK-150 / BACK-158. The startup profile justified removing repeated nested JSON
serialization/parsing while retaining full logical and metadata admission. Saved
rotation text now passes through the strict recursive JSON parser once. Its
definition retains the same default-JSON length check; nested logical messages
use exact shape/dimension/value checks directly. Exported rows remain detached,
and wire/canonical output, outer size bounds, duplicate-member and non-finite
rejection remain unchanged. No authorization or validation cache is added.

The pinned socket-blocked tools.startup_validation_probe compares five cold actual
InstallationRepository starts and full SavedRotation decoding passes in owned
disposable fixtures. Source baseline cache is cleared before each startup:

| Boards / rotations | Startup median before / final | Codec median before / final |
| --- | --- | --- |
| 400 / 200 | 80.692 / 63.948 ms | 39.840 / 22.939 ms |
| 2,500 / 1,250 | 455.031 / 353.662 ms | 248.033 / 142.902 ms |

The larger fixture improves startup by 22.3 percent and decoding by 42.4 percent.
These are local synthetic comparisons, not installed HA startup proof. The earlier
cProfile timings include profiler overhead and are not directly comparable.
Six codec regressions cover all logical values, malformed shapes/types, nested
duplicate/non-finite rejection, the former nested length boundary, unchanged
output, detached rows and one strict parse. A startup-observer regression checks
closed inclusive sections and context retirement after a failure. Live warnings
can now attribute merge/base/tags/rotations/catalog/connected validation sections;
times overlap (tags includes rotations), and all validation/deadline fences stay.
Final qualification passes all 2,409 backend tests in exhaustive disjoint Windows
partitions (757/777/875) and the required disposable 1k/2k/2.5k storage/scale gate.
The six backend files are installed over Samba with all 478 runtime hashes matched;
frontend revision remains ee71d027141c6e06a46b3ed5. Backup:
vestahome-code-backups/startup-codec-20261124-154916. The authorized in-app restart
completed, followed by read-only workspace and Saved rotation acceptance.
The 15:51 Eastern run measured 13,190.0 ms Library worker execution, with 0.8 ms
queue, 1.2 ms executor wait and 0.9 ms return-to-loop. Sections were base
6,944.2 ms, rotations 2,399.4 ms, inclusive tags 2,617.0 ms and catalog 1,495.4 ms.
Integration setup returned in 15,162.2 ms (2.1 ms watchdog lag), compared with
24,533.7 ms before this codec change. This is an observed improvement across
different live restarts, not controlled causal proof or a constant startup budget.

The same restart exposed a separate entry platform-registration delay:
17,209.2 ms in platforms of 17,454.5 ms entry setup, with only 3.3 ms watchdog
lag. A virtual first-read job took 1,053.9 ms inclusive (965.0 ms worker execution,
6.8 ms queue, 1.4 ms executor, 80.7 ms return). Entry and integration totals
overlap in HA and must not be added. No write retry or early ready publication
was introduced to avoid these waits.

The workspace recovered without another restart. Saved All Rotations showed 259
records, with normal visible occurrence previews and retained metadata; the
Library was closed afterward and normal workspace controls remained available.
Filtered HA logs showed timing diagnostics and the generic slow-setup warning,
without a new VestaHome failure. No publication, script, category move or record
mutation was performed. WPF, Firefox and both AI tabs were untouched. No stored
key, DPAPI-backed test or production SQL was used. No commit or push.

Next BACK-150 / BACK-158 targets are base semantic admission (separate integrity,
item decoding and receipt checks) and entry platform-registration attribution.
Preserve complete integrity/authority/original recovery and verified readiness
ordering; measure before changing row batching or platform scheduling.

## Bounded base scan and native platform attribution

The next paired probe (tools.base_validation_probe) alternates point and streamed
admission six times on the same disposable fixture. At 2,500 boards/1,250 rotations,
startup medians are 537.263 / 509.578 ms, with 16,408 / 8,908 SELECTs. The retained
64-row joined scan shares complete payload/metadata admission with point reads;
category/tag construction, deadlines, schema/integrity/foreign-key, ownership and
receipt checks remain. Different busy-host samples varied; the deterministic
reduction is 7,500 SELECTs and the paired median improvement is about 5.2%.

Platform import and native forwarding are measured separately through the same
HA loader/cache and awaited config-entry call. Callback and entity-added timing
does not bypass superclass lifetime, readiness or cleanup. Native HA already
forwards platforms concurrently; no extra concurrency or early-ready change is
justified without integration-owned timing evidence. Source verified against HA
2026.11.3 config_entries.py on November 24. Parent validation report
BASE_PLATFORM_HISTORY_2026-11-24.md owns cross-client qualification/evidence.

All 2,416 backend tests and required disposable storage/scale checks pass. Ten
backend files installed, all 480 runtime hashes matched, frontend unchanged.
The authorized in-app restart and read-only native/workspace/Library/Saved-preview
acceptance completed. Base admission measured 2,026.7 ms; integration total was
22,899.2 ms with rotations 13,132.6 ms (inclusive tags 13,833.7 ms) and catalog
1,265.6 ms. This is not a whole-startup speedup compared with the preceding run.
Both native entries and two physical entities were ready. No platform import,
forward, callback or entity-added stage crossed the one-second warning threshold;
the prior long platform delay did not recur, so no further scheduling change was
justified. Original readiness/cleanup remains. Parent BASE_PLATFORM_HISTORY report
owns detailed evidence, WPF-only History changes and next profiling boundaries.
Evidence: parent artifacts/startup-codec-20261124/ and the Assistant counterpart.
