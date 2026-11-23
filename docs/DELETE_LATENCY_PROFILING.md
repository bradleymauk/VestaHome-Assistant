# Offline delete profiling

## Bulk execute and receipt stages

Run `python -B -W error -m tools.bulk_execution_probe --sizes 128 1000 2500 --samples 3`.
This additional development probe measures 64-board/rotation delete and restore
transactions, separately profiling request parsing, fresh authority capture and
checks, command admission/mutation, receipt persistence, delta projection,
durable COMMIT and response encoding. It reconciles every original and checks
startup integrity. Plain medians and exclusive instrumented spans are separate;
the root span counts only instrumented samples. `--batch` accepts 1–64,
`--samples` 1–5 and `--sizes` 128–2,500. There are no live-path inputs.

The opt-in production DEBUG timing logger now recognizes these bulk commands
and purge commands with fixed labels. Queue, worker and return-to-loop spans
remain distinct. Browser `vestahome_timing=1` adds `execute-wire`,
`response-decode` and `receipt-verify`. Wire time includes transport/server work
and decode; verification measures the owned-writer receipt/authority checks and
original-state transition, not subsequent delta adoption. Nested timings must
not be added together. Diagnostic sink failures cannot replace transaction
results or failures. Ordinary browsing emits no new timing messages.

The November 21 isolated sweep found growth in restore SQL work. Rotation
restores now count the active owner namespace only when the original name is
occupied. Indexed occupancy, collision naming, payload verification, authority,
revision fences, original receipts and synchronous durability remain intact.
Parent report `HA_EXECUTION_PROFILE_2026-11-21.md` records measurements and limits.

The board follow-through labels owner-namespace counts and name occupancy SQL
separately. Position/category count statements are not namespace counts. Board
restore now also defers the namespace count until a collision, preserving catalog
reservations and per-target owner scope. Parent report
`HA_BOARD_RESTORE_SQL_2026-11-21.md` records the matched before/after sweep.

`bulk_execution_probe` additionally separates predecessor-count SQL and actual
base item/category reads. Parent report `HA_RESTORE_PROJECTION_2026-11-21.md`
records batched restore positions and post-mutation detail reuse. Run the separate
collision qualification with
`python -B -W error -m tools.board_restore_stress_probe --sizes 128 1000 2500 --samples 3`.
It covers duplicate names, own-private/peer-public namespaces and linked catalog
originals. It accepts no paths or credentials and owns disposable stores. Fixture
staging uses record primitives outside timings, then startup integrity is checked.
Measured Prepare/Execute, confirmation, deltas, reconciled originals and original
replay use the normal connected wire dispatcher. Linked selections must omit the
delta and retain refresh fallback; the probe does not run a frontend refresh.

The November 20 follow-through also includes an owned real-page index comparison:
`python -B -W error tools/benchmark_library_indexes.py --sizes 100 1000 2500`.
It compares rotation category/lifecycle keys and expression versus stored UTC
sort keys, with early/later cursors, timestamp ties and actual bundled tombstones
in the combined Deleted query. Every candidate preserves exact metadata/order.
Only internally allocated synthetic databases are changed; no production schema,
journal or durability setting is modified. Parent validation document
PERFORMANCE_FOLLOWTHROUGH_2026-11-20.md records the decision and evidence.

BACK-150 owns follow-through. These development-only probes accept no database,
HA URL, pairing context or credential path. They allocate and remove their own
temporary stores, block sockets and require the pinned Python/linter toolchain.
They do not change production code or connect to Home Assistant.

Run from this repository using its pinned Python runtime:

```powershell
python -B -W error tools/delete_latency_probe.py > artifacts/delete-profile.json
python -B -W error tools/delete_latency_probe.py --sizes 2500 1000 100 > artifacts/delete-profile-reverse.json
python -B -W error tools/delete_queue_probe.py > artifacts/delete-queue.json
```

Toolchain diagnostics go to stderr; stdout is JSON. `--samples` permits 1–10;
sizes permit 32–2,500 synthetic boards. Defaults are five samples at 100, 1,000
and 2,500 boards, with half as many rotations. Boards and rotations are each
half public/private within one synthetic User group. Rotation definitions use
two public sources; measured targets are unreferenced by rotations. Each store
starts with a full 256-reservation receipt window. Bulk fixture creation is not
a public save/import throughput measurement.

The profiler uses the actual strict connected wire dispatcher, role store,
SQLite repository and attached attribution participant. Measured deletes must
produce the exact expected revision/generation and a delta. Each original
receipt is reconciled and compared; startup integrity is checked after the run.
No COMMIT, synchronous=EXTRA, rollback journaling, authority or receipt handling
is bypassed. Logical content and identities never appear in the report.
The trusted HA admission callback is a synthetic no-op; HA principal callbacks,
transport, executor saturation and cross-loop handoff latency are not measured.

Uninstrumented mean/median timings are separate from instrumented stage totals.
Nested stage durations are exclusive: role-file reads, receipt fingerprint,
reservation/lookup, attribution attachment/writes, delta projection, SQLite
open/BEGIN/statements/fetch/COMMIT and other Python work. Python-level fsync calls
are also wrapped if any occur; SQLite's internal synchronization does not call
Python's os.fsync. COMMIT is a measured boundary including native synchronization
and other commit work, **not a pure fsync duration**. Instrumentation and mocks
add overhead; do not subtract profiled totals from uninstrumented samples or
equate local Windows disk results with the HA host's filesystem.

The queue probe uses the actual bounded LibraryWork scheduler and four owned
executor threads, with the existing socket-free test loop. Four earlier readers
perform real disposable SQLite reads, then hold completion behind a barrier.
The imposed 0/25/100-ms hold is a model input, not an HA measurement. A queued
delete Prepare must wait for admitted readers, then start before five later
policy reads. An ordinary delete subsequently executes and recovers its exact
original receipt. Additional cases revoke authority while queued (no reservation
may be written) and cancel a queued read (it must never execute). A 15-second
watchdog and finally cleanup retain/drain tasks and remove owned temporary files.

Tests in `tests/test_delete_probes.py` cover fixture privacy/cleanup, rejected
sizes before allocation, finite real profiling results, FIFO writer admission,
queued revocation and cancellation. The full ordinary foundation gate discovers
these tests; timing thresholds are intentionally absent. Gates prove ordering
and safety, not a throughput target. Run size sweeps in both orders to expose
machine-load variation. Background work already admitted cannot safely be
preempted merely to make a delete faster; later readers must not pass the writer.

The measured November 18 result and remaining candidates are recorded in the
parent `docs/validation/HA_OFFLINE_DELETE_PROFILE_2026-11-18.md` and `TODO.md`.
Live-host filesystem attribution, rotation-source fan-out, power interruption,
and browser/input/network timing are outside these probes' evidence.
