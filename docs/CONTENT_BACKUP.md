# Coherent content backup and offline restore (HA-003)

`content_backup.py` owns content/attribution/adoption bundles, staged restore and offline
activation. This supersedes the two-store History backup as the operational
content boundary. TODO.md owns status and installation/release evidence.

For an existing schema-five catalog, use the separate explicit
[catalog upgrade and exact-generation rollback](CATALOG_UPGRADE.md) before current
startup or a new coherent content backup. That operation creates its own
verified Library backup and changes no other content store. Ordinary content
backup/restore does not migrate an older catalog.

## Consistency and bundle

Participants are library.sqlite3 (legacy schema four or current catalog schema six),
history.sqlite3 (versions one/two/three), templates.sqlite3 and schedules.sqlite3.
Version-two bundles also include optional action-attribution.sqlite3 and its
registration, user-profiles.json (current names and legacy references), and
native-removals.json (retained native deletion receipts). Actor IDs are preserved;
restoration neither creates HA users nor assigns their actions to the operator.
Version-one four-store bundles remain valid. Backing up absent attribution files
does not initialize them. These private bundles contain names; protect them like
the rest of the installation data. They contain no native config-entry keys.

Version-three bundles add the optional candidate `adoption-receipts.sqlite3` and
`adoption-receipts.registered` participant. The manifest explicitly records all
six database slots, including uninitialized optional stores. Versions one/two
without adoption remain readable and do not create a receipt store. A configured
or previously used adoption participant is required by service-owned backup even
if both files disappear; the offline `backup --require-adoption` option expresses
that independent expectation without configuration discovery. The earlier
unshipped `adoption.sqlite3`/`adoption.registered` prototype names are refused,
not silently omitted or renamed. Candidate adoption now requires the canonical
basename; neither backup nor startup performs a filename/schema migration.

Read-only adoption admission checks the collection and generation against the
catalog in one attached transaction, schema/integrity, at most 256 contiguous
originals, nonces/fingerprints, bounded complete result fields and live or retired
record references. The receipt high-water must equal its greatest committed
result generation and cannot exceed the Library generation. Pending originals
stay pending and later edits do not replace original outcomes. A receipt snapshot
is not authorization, an original proposal or proof that a coherently rolled-back
history is current. Parent behavior belongs to
`spec/home-assistant-library-adoption.md` in VestaHome.
History and scheduling registration files travel with their databases; Library
and Templates have no separate marker. Optional never-initialized stores remain
absent and are explicitly recorded as uninitialized. A missing registered file,
partial initialization, foreign/future schema or invalid payload fails the whole
operation. Catalog admission requires the compatible packaged catalog. No reset
or migration occurs.

`LibraryService.async_backup_content` checks all four injected owner paths and
uses the existing retained worker with no waiting queue. Cancelled callers do
not cancel SQL or release the gate; shutdown drains that original worker. No
browser command accepts paths. Backup failure does not disable healthy Library.

Existing guarded native journal recovery runs before locking. All present
databases then retain simultaneous DELETE-mode read snapshots through native
SQLite copies, full production admission and sealing. Library/History publication
and Library/Templates recovery cannot commit between copies.
Adoption receipt read locks are held too: Prepare changes its original ledger
without advancing Library generation, so guarding only content databases is
insufficient. Pending and committed originals, fingerprint/token metadata and
original result bytes are copied unchanged. Source identities,
modification stamps, registrations and absent/present participation are rechecked.
WAL/other journal modes are refused, not retuned. A retained schedule claim is a
valid snapshot: provider acknowledgement and schedule finalization are separate
operations. Backup never invents delivery evidence.

The destination must be a new absolute local directory with existing parents.
Existing destinations, symlink/reparse ancestors and nonregular files are refused.
Reparse child files are also refused, including Windows reparse points whose
mode still appears regular. This applies to databases, registrations, seals,
restore markers and the schedule hold. Each affected child is rejected before
its contents are opened or hashed; unsafe store paths fail participation checks
before SQLite admission or destination creation.
These metadata checks are not an atomic no-follow open or protection against a
privileged concurrent path replacement; the stopped-host/local-path boundary
still applies. Synthetic metadata regressions do not prove native OS behavior.
Files are reserved privately/exclusively. Canonical content-backup.json is written
last with a UUID, participation, sizes and SHA-256 hashes. Validation requires the
exact file set, rejects extra sidecars and checks the seal before/after semantic
admission. Duplicate/noncanonical manifest JSON fails exact canonical comparison.
Incomplete output is preserved, never accepted as complete.

The integer 1–60 second budget (default 30) is cooperative across native-copy
progress, streaming hashes and boundaries; filesystem calls and existing owner
validators are not forcibly interrupted. Files are flushed; POSIX directories
are fsynced. Windows has no directory-flush equivalent in this implementation.
This is not power-loss proof, a network-filesystem contract, encryption, or
protection against an administrator rewriting data and its seal. Official SQLite
references rechecked 2026-10-19: [backup](https://www.sqlite.org/backup.html) and
[locking/recovery](https://www.sqlite.org/lockingv3.html).

## Offline restore and rollback procedure

These functions and their offline operator entry point are not live HA restore
commands. No automatic directory
swap, in-place overwrite, journal repair, Samba copy or restart is performed.

1. `validate_backup(bundle)` admits the complete source before producing output.
2. Stop HA and close old clients. `restore_backup(bundle, new_directory)` reserves
   `.content-restore-pending` before copying. It verifies the restored files
   against the original seal, fully admits the stores and rechecks the source.
   Failure preserves the original directory and an unusable pending target.
3. Review target/package compatibility and returned bundle UUID. Separate
   `activate_restore(directory, bundle_uuid, confirm=True)` revalidates the whole
   target, then atomically renames pending to `.content-restore-activated`.
   Product startup refuses pending targets, including after interruption.
   Exact activation retry is idempotent until ordinary content edits begin.
4. Only a separately authorized stopped-host installation may select this entire
   directory. Never merge individual files. Preserve the former directory and
   compatible package as the rollback generation; switching back also requires
   shutdown and closed clients. Do not reuse old pending requests, cursors,
   observations or sessions. Restored identities/receipts remain unchanged and
   must be admitted by the new host. Data rollback does not undo physical sends.
   Windows protected adoption history is separate from this server bundle; its
   restored/uncertain originals require a fresh Resume and explicit original
   outcome lookup/verification. Neither restore nor activation sends adoption,
   resets an original, infers rollback from missing/pending evidence or grants
   permission to retry it.
5. Restored scheduling acquires a durable `.schedules-restore-hold`. Automatic
   and manual schedule claims refuse execution, including future jobs. Other
   content use and schedule review/edit/delete remain available. Startup can
   reconcile orphan claims as interrupted/uncertain without publishing.
6. Review delivery uncertainty, jobs, overdue work, target identities, zone and
   quiet policy. Stop HA again. Explicit
   `resume_restored_schedules(directory, store_id, generation, confirm=True)`
   requires the exact current schedule fence and no retained claim. Generation
   commits before hold removal; a failure retains the hold and requires fresh
   review. Entries/receipts are preserved and no send occurs. The next runtime
   starts normally: overdue work is missed, not replayed. Manual publication
   remains an independent explicit action. Never delete hold/registration files
   manually. Backing up a held installation preserves that hold.

## Privacy and acceptance

These databases contain private boards, History and captured schedule messages.
Protect bundles like original data. They exclude keys, HA configuration/.storage,
endpoints, browser preferences and unsaved drafts. They do not replace an approved
full HA backup for code/configuration rollback. Review package and config-entry
identity separately; never silently rebind restored schedules to another board.

Synthetic tests use production owners in private temporary roots, both Library
formats, optional first-use combinations, original receipts, Current, claims,
real locks, cancellation/drain and abrupt child-process exits. Installed Linux/HA
filesystem/permissions, operator acceptance, stopped-directory selection, backup
inclusion and rollback acceptance remain required separately. No live installation
or restore is authorized by these code-only tests.

## Offline operator entry point

The reviewed product includes `custom_components.vestahome.content_admin`, not a
separate maintenance model or browser API. From the compatible package root:

```text
python -B -W error -m custom_components.vestahome.content_admin --help
```

Commands are `backup`, `validate`, `restore`, `activate`, `review-schedules` and
`resume-schedules`, plus the separate `inspect-catalog`, `upgrade-catalog` and
`rollback-catalog` workflow linked above. All paths must be supplied explicitly; there is no HA config,
key, home-directory or default data-path discovery. Inspect each command's help
for required arguments. Every operation against an installation/staged directory
requires both `--host-stopped` and `--clients-closed`. These are the operator's
declarations, NOT process detection, a stop command, or permission to stop HA.
`validate --bundle` and `inspect-catalog --database` are read-only and need no
such flags. Catalog changes additionally require exact collection/generation
pins, a named backup and `--confirm`; they never start through ordinary setup.

For a known adoption-enabled installation, include `--require-adoption` on
`backup`. The default discovers only canonical content participation, never HA
configuration. Without an independent expectation, wholly missing optional files
cannot reveal whether that participant existed before. A sealed version-three
bundle always rejects missing or mixed receipt/Library files, including before a
restore target is created.

Activation additionally needs `--bundle-id` from the staging result and
`--confirm`. Schedule review returns only store identity, canonical generation,
execution-hold status and state counts, never targets, dates or message content.
Use the product UI to review the actual jobs/targets/uncertainties before stopping
again. Resumption requires `--store-id`, the exact `--generation` from the current
review and `--confirm`. It does not publish. A stale generation or retained claim
is refused. An operation error is not proof of rollback: preserve the exact
descriptor and inspect the resulting markers/state before taking another action.

Each command emits one small JSON result and exits 0 on success or 2 on refusal.
Invalid arguments and unexpected OS/owner failures use constant error codes,
without printing input values, paths, payloads or tracebacks. Help remains normal
CLI usage text. No new dependencies, installation, restart or directory-selection
mechanism is introduced.

## Disposable product-file rehearsal

Run the repository-pinned Python on `tools/rehearse_content_backup.py --output`
with a new absolute JSON-report path in an existing ignored artifacts directory.
The script copies only runtime Python/JavaScript/JSON into a unique temporary
root, hashes its exact inputs, and launches isolated, site-disabled, socket-denied
children against that copy. Business/storage imports resolve to those copied
product files, not a substitute UI or test persistence model.

It initializes synthetic production stores, captures/publishes/saves one board,
backs up all four stores, advances all four originals, restores the earlier
point, refuses unconfirmed activation, activates with schedule execution held,
rejects stale schedule review, explicitly releases the reviewed hold and reopens
both restored and later original data. The immutable input bundle is verified
again. The temporary root is removed on exit; the report retains only hashes,
safe identities/counters and check outcomes, not board text or machine paths.

This is a **working-tree rehearsal, not an installable package or installed HA
acceptance**. The committed-source preview builder remains unchanged: reviewed
source must be committed before producing a current identified installation ZIP.
Do not label the dirty working tree with HEAD's commit ID or bypass that guard.

## Attribution retention (BACK-078)

There is no automatic aging or budget eviction. Stop HA and close clients before
using the package-owned `content_admin` commands. `review-attribution --directory
<data> --host-stopped --clients-closed` returns only counts and an exact plan
token. Create and verify a fresh matching `backup` bundle, then apply with
`retain-attribution --directory <data> --bundle <verified-bundle> --plan-token
<reviewed-token> --host-stopped --clients-closed --confirm`.

Adoption participation is included in this archive fingerprint and its read lock
is retained during the metadata-only write. A new pending adoption original
invalidates an older plan/archive even when Library generation stays unchanged.
Attribution retention never prunes adoption receipts.

The plan protects current Library/History/schedule store identities, all native
board receipts and every schedule creator reference. It can remove only actor
rows for retired scopes. Names, legacy profile references, native removal
receipts and current content remain unchanged. The matching complete sealed
bundle is the archive; ordinary new-directory restore can recover its metadata.
Stale plans, changed content/names/receipts, incomplete or mismatched backups,
pending restore and failed SQL commits refuse pruning. No browser accepts file
paths or starts retention. A store full of protected rows still refuses new
attribution; choosing a broader aging policy is separate owner work.

Portable bundles do not recreate HA config entries, credentials, users, Areas or
device-registry state. The separate full-editor settings and recovery journal
still belong in a whole-HA backup. Native deletion receipts are metadata/cleanup
instructions only; replay cannot send a board or enable an API.
