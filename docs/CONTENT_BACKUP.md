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

### Playground Assistant Note

For the registered Note installation, use the coherent content backup.
History contains Current, preferences and publication originals. Schedule
schema 4 stores both products' occurrences and receipts together and
preserves the store-bound Note Schedule originals. Restore the matching History and
Schedule stores together. Startup upgrades a bound Schedule schema 2 or 3
with its matching History in one transaction. A schema 3 upgrade preserves
the logical generation and receipt records. A legacy
Note file is migrated when both storage participants are registered and
available. The retained file is recovery evidence once those stores own the
Note state.
History schema 6 keeps Note attribution on the History entry. Upgrading
schema 5 preserves the History revision and publisher association, and a
stopped backup of either schema retains that attribution.

For an installation still using the legacy Note file, use the separate Note
backup for `.storage/vestahome.note_playground`. With Core stopped and paired clients closed, run these commands from
the HA configuration directory. Use new, private destination paths in an
existing directory. Keep the original pairing for any pending WPF checkpoint.
Use a local destination filesystem that supports hard links. The tool
verifies the output before publishing it. If the process stops during the
write, a sibling `.note-incomplete-*` directory can remain. Treat it as
incomplete and retry using an unused destination.

The Note backup retains the saved color and Home Assistant room assignment
with the frame and original publication receipts.

```sh
cd -P /config
config_root="$(pwd -P)"
python3 -B -W error -m custom_components.vestahome.content_admin backup-note \
  --source "$config_root/.storage/vestahome.note_playground" --destination /backup/note.json \
  --host-stopped --clients-closed
python3 -B -W error -m custom_components.vestahome.content_admin restore-note \
  --source /backup/note.json --destination /backup/note-staged.json \
  --host-stopped --clients-closed
```

After a successful stage, keep the current Note Store as a private rollback
copy and put the staged file at `.storage/vestahome.note_playground` while
Core is still stopped. Retain the Store's ownership and private permissions.
Resolve any outstanding paired Note publication before replacing the Store.
Restart, review the frame and schedules, and explicitly Resume each schedule
that should run. Staging preserves existing paused and missed occurrences and
pauses active ones. Installed backup and restore remain to be qualified.
The paired offline rehearsal uses both recovery tools on disposable stores
and verifies original-outcome recovery through the existing gateway before
resuming a staged schedule.

The startup owner backs up and validates the connected Library and its roles
before each registered upgrade. Schema seven advances through nine to ten.
Schema ten stores the product with each operation and preserves its original
receipt. Fresh setup starts at schema ten. Note schedule rows and originals
live in the Schedule store. Startup removes the old empty schedule field from
the bound History state without changing the Schedule ledger.
Keep the automatic recovery directory and its sealed content bundle. See the
[startup upgrade and offline rollback workflow](CATALOG_UPGRADE.md#connected-note-library-startup-upgrades-back-121).
Restoring a bundle holds computer authorization until controller review and
fresh per-computer approval.

For the typed Note candidate, use the sealed content bundle. History SQLite
owns the Note frame and publication receipts. ScheduleStore owns its
occurrences. Startup on the Note branch admits the existing registered stores
as a pair and refuses mismatched bindings. Sealing and activation validate that
binding. Offline schedule review shows separate Note active, paused, and missed
counts when the ledger contains a Note partition. The restored schedule hold survives
restart and blocks Note dispatch. Releasing that hold leaves hidden-target
pauses in place until the operator explicitly resumes the Note schedule.
Existing installations with the legacy Note snapshot still use the HA-managed
Store described above.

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

HA's actor store admits up to 20,000 entries. Each entry describes an action
or record revision, so this bound is independent of the number of Boards.

The exact-key review covers retired scopes and eligible category, ordering and
move stamps. The review reports counts for three additional removal groups.
`expired_history` covers canonical publisher IDs absent from the verified
History entries and retained import associations. `purged_library` covers
allowlisted purge nonces outside the retained receipt windows, and known display
revisions backed by a permanent-deletion marker with no surviving record or
retained Library, merge or adoption reference. `expired_operations` covers
allowlisted Library operation UUIDs outside retained reservations and receipts,
with no matching content, History, schedule, import or adoption identity.
Record-revision stamps are outside this operation rule. Retained History entries,
recoverable authorship, scheduler and native configuration evidence stay
protected. Unknown action and revision evidence in the current scopes needs
separate qualification. The review prints counts and an exact plan token.

### Prepare the maintenance window

Use the already configured direct SSH session from Windows PowerShell to the
Terminal & SSH app on HA Green. That shell stays available while Core is
stopped. Confirm that the next installed package contains the expanded offline
tool, and that `python3 --version` and the following help command work in that
SSH session before stopping Core.

```sh
cd -P /config
python3 -B -W error -m custom_components.vestahome.content_admin review-attribution --help
```

Close WPF and all VestaHome browser clients. From the **SSH session** run
`ha core stop` and wait for successful completion. Keep Core stopped until
the final review succeeds. Keep the Terminal & SSH app running.

### Review and back up

Run the following in that same remote shell. `cd -P` uses the canonical
configuration directory and the timestamp gives the new backup its own path.
For installations with adoption enabled, append `--require-adoption` to
the `backup` command.

```sh
cd -P /config
data="$(pwd -P)/vestahome"
bundle="$(pwd -P)/vestahome-attribution-backup-$(date +%Y%m%d-%H%M%S)"
python3 -B -W error -m custom_components.vestahome.content_admin review-attribution \
  --directory "$data" --host-stopped --clients-closed
python3 -B -W error -m custom_components.vestahome.content_admin backup \
  --directory "$data" --destination "$bundle" --host-stopped --clients-closed
python3 -B -W error -m custom_components.vestahome.content_admin validate --bundle "$bundle"
```

Record `removable`, `retained`, `expired_history`, `purged_library` and
`expired_operations` from the fresh review. If a breakdown field is missing,
install the expanded tool and rerun the review in the next maintenance window.
The 1,580 expired operations are a snapshot estimate. The fresh review
controls the operation. Proceed only after
reviewing the current counts and receiving both `backup_verified` and
`bundle_verified`.

### Apply and verify

```sh
read -r -p 'Paste the reviewed plan token: ' plan_token
python3 -B -W error -m custom_components.vestahome.content_admin retain-attribution \
  --directory "$data" --bundle "$bundle" --plan-token "$plan_token" \
  --host-stopped --clients-closed --confirm
python3 -B -W error -m custom_components.vestahome.content_admin review-attribution \
  --directory "$data" --host-stopped --clients-closed
```

Require `attribution_retained` with the reviewed removal count, then
`removable: 0` and the reviewed retained count on the final review. Keep
the verified bundle and the counts. If a command reports a stale plan or any
other error, stop the apply sequence and re-review before retrying. A lost
acknowledgement calls for a fresh read-only review first.

After successful verification, run `ha core start`. Check Saved and Deleted
Boards and Rotations, History and Scheduled, then confirm VestaHome Assistant
debug logging is enabled. Reopen paired clients after HA Library readiness.
Any pending change still uses original-outcome lookup. If recovery is needed,
keep the post-cleanup directory and the verified pre-cleanup bundle. Follow
the [staged restore procedure](#offline-restore-and-rollback-procedure)
using the whole bundle and review the separate scheduling hold.

Adoption participation is included in this archive fingerprint and its read lock
is retained during the metadata-only write. A new pending adoption original
invalidates an older plan/archive even when Library generation stays unchanged.
Attribution retention never prunes adoption receipts.

The plan protects current Library, History and schedule attribution, including
creator, saver and deletion stamps, native board receipts and schedule creator
references. Within the current Library it can retire redundant stamps from
Board and Rotation placement, category creation, Board category ordering and
Board item ordering. A canonical operation nonce must be absent from all
retained receipts and reservations. A record stamp must have a revision that
does not exceed a known Library revision or permanent-deletion marker and has
no retained receipt reference. Ordering commands admit operation stamps only.
Unknown identities, future revisions and unfamiliar subjects stay protected.
Retired scopes retain their existing eligibility rules.

The plan token binds the exact eligible keys as well as the complete input
bundle fingerprint. Changing the inputs or eligibility policy requires a fresh
review. Applying removes only those keys in one transaction. Names, content,
receipts and legacy profile references remain available. The matching sealed
bundle preserves the complete pre-maintenance attribution for offline restore.
Stale plans, changed content/names/receipts, incomplete or mismatched backups,
pending restore and failed SQL commits refuse pruning. No browser accepts file
paths or starts retention. A store full of protected rows still refuses new
attribution; choosing a broader aging policy is separate owner work.

Portable bundles do not recreate HA config entries, credentials, users, Areas or
device-registry state. The separate full-editor settings and recovery journal
still belong in a whole-HA backup. Native deletion receipts are metadata/cleanup
instructions only; replay cannot send a board or enable an API.

### Physical publication originals

After the first connected single-board physical publication is reserved, the connected content
directory holds both the publication originals database and its registration
marker. Backups include and verify both files together. A missing database with
a surviving registration blocks physical publication and original lookup.
Unrelated Library reads remain available. At startup an intact, unregistered database is validated
before the marker is created. A sealed version 6 backup can still be restored
and is sealed as version 7 once its publication database is registered.

The ledger keeps original outcomes so an old operation cannot be sent again.
At 100,000 originals it refuses new reservations while existing outcomes
remain available for lookup.
