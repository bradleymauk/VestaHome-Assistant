# Explicit catalog upgrade and rollback (HA-003)

Use the compatible reviewed product's offline maintenance command to upgrade an
existing catalog schema five to schema six. Ordinary startup still rejects five;
it never upgrades, repairs, resets or falls back automatically. Schema-four
user-only stores and other formats are outside this operation.

This is an operator workflow, not a browser endpoint or permission to access a
live installation. Stop the host and close all clients before upgrade or rollback.
Keep them stopped while deciding whether to roll back. The flags below are explicit
operator declarations; the tool does not discover processes or stop Home Assistant.
Use only explicitly selected files. There is no config/key/default-path discovery.
The implementation uses the standard library and performs no network or board I/O.

## Inspect, back up and upgrade

Run from the reviewed package root using its supported Python. These example
absolute paths are placeholders for an offline store and an existing backup folder:

```text
python -B -W error -m custom_components.vestahome.content_admin inspect-catalog --database /offline/library.sqlite3
```

Inspection is read-only and fully validates schema, integrity, logical records,
catalog identity/hash, references, receipts and Current. Output contains only
result, schema version, collection identity and canonical generation. It does not
print paths, hashes, board names, messages or credentials. Retain the returned
collection identity and generation as the exact upgrade pins.

```text
python -B -W error -m custom_components.vestahome.content_admin upgrade-catalog --database /offline/library.sqlite3 --backup /offline-backups/catalog-before-5-to-6.sqlite3 --collection-id <reviewed-collection-id> --generation <reviewed-generation> --host-stopped --clients-closed --confirm
```

The source must already exist. The backup's parent must already exist; choose a
new private backup filename. Symlink/reparse paths, nonregular files, source/backup
aliases, invalid stores, stale identity/generation and incompatible catalog data
are refused. The backup contains private Library content: protect it like the
original store and keep it. No cleanup or overwrite of user backups is performed.

The command takes a native SQLite backup of one validated read snapshot, including
committed WAL pages. It fully validates the copy and compares every old logical
row, including blobs, receipts, tombstones, category/order/overlay metadata and
Current. The backup is locked through the source commit, with path identity/stamp
checks against replacement/removal. A competing source write after backup causes
refusal rather than upgrading data that differs from its backup.

One SQLite write transaction adds the empty catalog_deletions table, advances the
collection generation exactly once and changes user_version to six. It verifies
the complete target before COMMIT. Existing identities, user content, capture and
user deletion dates, links, ordering, purged markers, receipts and Current remain
unchanged. Unknown legacy bundled-deletion dates remain unknown; no dates are
invented and no originals are implicitly restored. Other content databases and
registration files are untouched. Pending receipts are retained, never executed.

## Inspect failures and retry

Every result is one metadata-only JSON object; exit status is zero for success or
two for refusal. Failures never echo private arguments or tracebacks. An error or
lost reply alone does not prove the transaction failed. Retain the same source,
backup, collection identity and original generation; retry that exact descriptor.
An exact completed upgrade returns catalog_already_upgraded without another write.
An intact matching pre-upgrade backup is reused after full verification. A partial,
foreign or mismatched backup is refused and retained; choose a new filename only
after separately inspecting the failed attempt and confirming source state.

Inspection never performs hot-journal recovery. If it reports
catalog_recovery_required, only the confirmed stopped-host maintenance path may
admit SQLite's native rollback under the existing private header/version guard.
Journals are never manually edited or removed. Process interruption leaves an
original or completely committed format; retry verifies it again. Operation and
semantic scans have bounded deadlines; timeout cannot commit an unchecked store.

## Roll back the exact untouched upgrade

While the host/clients remain stopped, use the same backup and collection identity
and the **upgraded generation** returned by the successful upgrade (original + 1):

```text
python -B -W error -m custom_components.vestahome.content_admin rollback-catalog --database /offline/library.sqlite3 --backup /offline-backups/catalog-before-5-to-6.sqlite3 --collection-id <reviewed-collection-id> --generation <upgraded-generation> --host-stopped --clients-closed --confirm
```

Rollback verifies both complete stores, requires the new date table to remain
empty and proves every original row unchanged relative to the verified backup.
It transactionally removes only that table, restores schema five and its original
generation, and validates before COMMIT. It never copies an older payload over a
newer one. Any later edit, receipt allocation, publication, deletion metadata or
generation change refuses rollback, even if a payload was subsequently changed
back. A repeated completed rollback returns catalog_original_retained. The backup
remains unchanged. For later-data recovery, use the separately reviewed coherent
content restore workflow, never force this inverse.

Restart only with a compatible product: current startup accepts six and still
rejects a rolled-back five until explicit upgrade or the earlier compatible
product is selected. Stopped-host declarations, private file permissions, disk
durability and real Linux/HA install/restart acceptance remain operator/platform
responsibilities. Disposable crash probes do not certify physical power loss.

## Connected Note Library startup upgrades (BACK-121)

Installing the Note runtime and restarting HA upgrades an existing connected
schema-seven Library through schemas nine and ten before admitting clients.
Schema nine adds product-scoped Library records. Schema ten moves the Note
marker into `connected_operations.product` and drops `note_library_operations`.
It preserves reservation sequences, actor and policy bindings, and receipt
payloads. Fresh installations start at schema ten. The startup worker keeps a
verified full content bundle for each step and the
exact original database and roles in `.vestahome-library-upgrades` beside the
live `vestahome` directory. A retry with the same source files reuses a sealed
plan. Failed preparation keeps the source Library intact. Check the HA log for
the schema transition and content-free failure reason. History and Schedule
retain their own schemas.

Future automatic Library upgrades register one explicit source and target in
`library_upgrades.py`. Each step declares the affected files, seals and
validates its prepared candidate, and provides exact cutover and rollback.
The shared runner hashes the source, verifies a full backup, publishes the
prepared directory durably, and checks the resulting schema before advancing.
Keep the standard read-only selection path free of automatic migration so
backup validation and offline comparison can still open both sides of a step.
Validate fresh creation, interrupted preparation, interrupted cutover, and
admission on the real startup path for each new step.

The commands below are for offline preparation, diagnosis and exact rollback.
Stop HA Core and close connected clients before using them. The flags are
operator declarations. Run from the reviewed source root using its pinned Python.

Use the absolute path to the existing VestaHome data directory and a new,
private workspace elsewhere. Obtain a full sealed content backup separately
if you also need to recover History, Schedule, or other stores.

```text
python -B -W error -m custom_components.vestahome.content_admin stage-note-library --directory /offline/vestahome --workspace /offline-backups/note-upgrade --host-stopped --clients-closed
```

Staging writes original and candidate copies of `library.sqlite3`,
`roles.json`, and `roles.registered`. It validates both database and role
bindings, compares the existing logical rows and receipts, and checks that the
only changes are the one-step generation advance and the schema-specific
operation storage. Seven to nine adds the empty Note operation table. Nine
to ten moves each existing Note marker onto its original operation row. Keep the returned `plan_id` and both private copies. A
workspace without the completed manifest cannot be used for cutover.

```text
python -B -W error -m custom_components.vestahome.content_admin upgrade-note-library --directory /offline/vestahome --workspace /offline-backups/note-upgrade --plan-id <plan-id> --host-stopped --clients-closed --confirm
```

Cutover checks that the current database and both role files still match the
staged original. It validates a temporary copy on the target volume and
atomically replaces the database file. The two role files stay in place.
A failed replacement leaves the original readable. If the process stops or the
result is lost, use the same plan to retry. An exact completed cutover reports
`note_library_cutover_already_applied`.

```text
python -B -W error -m custom_components.vestahome.content_admin rollback-note-library --directory /offline/vestahome --workspace /offline-backups/note-upgrade --plan-id <plan-id> --host-stopped --clients-closed --confirm
```

Rollback restores the exact original SQLite bytes only while the installed
database and roles still match the staged candidate pair. A later write,
pending reservation, or role change blocks rollback. Keep the newer data for
a separately reviewed recovery. For an automatically prepared step, pass its
`plan` subdirectory as `--workspace`. The SHA-256 of `note-library-upgrade.json`
in that directory is the plan ID. Pair an exact rollback with the previous
runtime before restarting HA, since the Note runtime will upgrade earlier schemas
on startup. An interrupted attempt may leave a private
`.note-cutover-*` scratch directory. Retry with the same sealed plan and keep
the scratch directory separate from the selected database and roles.
