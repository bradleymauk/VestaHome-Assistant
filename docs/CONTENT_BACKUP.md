# Coherent content backup and verification (HA-003)

`content_backup.py` owns sealed exports for offline verification and attribution
maintenance. A fresh installation creates its own registered stores. Startup
rejects a sealed export as an active data directory. There is no content restore,
staging, activation or migration command. Normal restart uses the existing
installation and its retained originals.

For an authorized pre-release reset, treat the entire VestaHome data directory
as one unit. Stop writers, retain the matching code and complete private data
for rollback, then allow setup to create fresh stores at an absent path.
Do not replace only `publication.sqlite3` and its marker. After Rotation
registration, `library.sqlite3` retains the publication store ID and the
publication database retains the Library collection ID. A mismatched pair
closes admission even if both databases are individually valid. Never edit
the registrations to bypass that check.

After restart, verify Library browsing and successful native status reads for
both Playgrounds. Check that the same identities and calendar labels remain
after the first scheduled refresh. A loaded workspace alone does not establish
storage readiness.

Backup and validation require the installed Library
schema and packaged Color Field catalog. They open existing stores and fail
if the source directory disappears during admission.
Fresh Library schema 24 (optimized) pairing creates the gateway identity, ledger,
and checkpoint.
The Library database retains paired owned-merge outcomes alongside their content.
Backup, validation, cancellation and abrupt-exit tests use the installed schema and
catalog. Validation decodes each saved Rotation definition and checks it against
the metadata, product, entry count, encoded size and indexed sources in the same
Library snapshot. When History has never been initialized, backup verifies the
same blank Current shown by a fresh installation.

## Consistency and bundle

| Store | Evidence verified together |
| --- | --- |
| `library.sqlite3` | Saved Boards, saved Rotation metadata and definitions, source retirement generations, Library receipts, owned merge originals, template lifecycle and template receipts |
| `roles.sqlite3` | Connected role policy and computer approval state |
| `publication.sqlite3` | Virtual Current, History, retained publication originals, pending Activity, Schedule definitions, occurrences and originals, Rotation runs, slot claims, outcomes and archived run originals, target profiles, startup selection, native save intent and settings originals |
| `shared-settings/shared-settings.sqlite3` | Shared preferences and their original outcomes |
| `action-attribution.sqlite3` | Actor attribution and native deletion originals in attribution schema 2 (optimized) |

Library and role policy must be present. Backup records optional participants
that have never been initialized as absent. It never creates them to make an
export pass. Treat the export as private, including names and actor identifiers.
It excludes native config-entry keys.

The manifest records every supported database slot. Backup refuses a source
containing retired adoption files, `user-profiles.json`, `native-removals.json`,
or the standalone `publication-originals.sqlite3` file or its registration.
It preserves those source files for explicit operator handling. The current workflow
preserves merge originals in the Library transaction and uses the approved
computer's live authority for original lookup.
`publication.sqlite3.registered` binds the publication database that holds
History, Schedule, Rotation execution and target preferences. Template state
uses the Library registration row. A missing registered file,
partial initialization, foreign/future schema or invalid payload fails the whole
operation. Catalog admission requires the compatible packaged catalog. No reset
or migration occurs.

`LibraryService.async_backup_content` checks that the injected Schedule owner
uses the registered publication database. Backup runs on the existing retained
worker with no waiting queue. Cancelled callers do
not cancel SQL or release the gate; shutdown drains that original worker. No
browser command accepts paths. Backup failure does not disable healthy Library.

Existing guarded native journal recovery runs before locking. All present
databases then retain simultaneous DELETE-mode read snapshots through native
SQLite copies, full production admission and sealing. Publication settlement,
Library/Templates recovery, and target settings and Schedule changes cannot
commit between copies.
The Library snapshot fingerprints pending edit receipts, retained merge
outcomes, template state and receipts, and Rotation source retirements. The publication snapshot fingerprints
Rotation execution and retained publication originals even when those rows
change independently of visible History. Source identities,
modification stamps, registrations and absent/present participation are rechecked.
WAL/other journal modes are refused, not retuned. A retained schedule claim is a
valid snapshot. A Rotation slot claim also remains pending in the snapshot until
its exact outcome is settled. Backup never invents delivery evidence.

The destination must be a new absolute local directory with existing parents.
Existing destinations, symlink/reparse ancestors and nonregular files are refused.
Reparse child files are also refused, including Windows reparse points whose
mode still appears regular. This applies to databases, registrations, and
seals. Each affected child is rejected before
its contents are opened or hashed; unsafe store paths fail participation checks
before SQLite admission or destination creation.
These metadata checks are not an atomic no-follow open or protection against a
privileged concurrent path replacement; the stopped-host/local-path boundary
still applies. Synthetic metadata regressions do not prove native OS behavior.
Files are reserved privately/exclusively. Canonical content-backup.json is written
last with a UUID, participation, sizes and SHA-256 hashes. New bundles use
backup schema 16 (optimized) regardless of optional participants. The registered
publication database includes retained publication claims, Schedule occurrences,
Rotation runs and their originals. Backup admission verifies both sides of
the Rotation registration between Library and History, even when the visible History
revision is unchanged. Earlier backup formats and source directories with a retired
standalone Schedule file or registration fail admission. The publication
registration and its exact database identity must match on every backup.
Validation requires the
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


## Privacy and acceptance

These databases contain private boards, History and captured schedule messages.
Board Settings can include device addresses in its retained native save intent.
Protect bundles like original data. They exclude keys, HA configuration/.storage,
browser preferences and unsaved drafts. Home Assistant owns its separate full-host
backup workflow.

### Playground Assistant Note

Use the coherent content backup for both virtual boards. Publication schema 16 (optimized)
contains their Current frames, operational History, and retained publication originals.
The same transaction owns one preference row per configured target, the shared startup selection,
the native save intent and visibility receipts for all targets.
HA owns each device's Area assignment, including the two Playground devices
on one config entry. Back up the native registry with HA. The application
intent records reviewed endpoints for interrupted saves only.
The same publication file stores both products' Schedule definitions, occurrences,
and store-bound originals in separate typed tables. Definitions retain immutable content.
Occurrences retain timing and the exact Quiet Hours fingerprint when approved.
Occurrence IDs are unique across targets. Backup refuses an earlier standalone Schedule database.
Virtual Note recovery validates the shared ledger manifest and decodes only
the requested actor-bound receipt. Schedule projections use a separate read.
Backup admission verifies that History, Board Settings, and Schedule refer to
the same installation. A normal restart reopens those registered stores, keeps
hidden-target pauses in place, and resolves pending originals by their exact
identity. **Resume** remains explicit and uses the currently reviewed occurrence.

Synthetic tests use production owners in private temporary roots for both board
products, optional first-use combinations, original receipts, Current, claims,
locks, cancellation, and abrupt child-process exits. Installed HA filesystem,
permissions, and host backup coverage require separate qualification.

## Offline operator entry point

The reviewed product includes `custom_components.vestahome.content_admin`, not a
separate maintenance model or browser API. From the compatible package root:

```text
python -B -W error -m custom_components.vestahome.content_admin --help
```

Commands are `backup`, `validate`, `review-attribution`, and
`retain-attribution`. All paths must be supplied explicitly; there is no HA config,
key, home-directory or default data-path discovery. Inspect each command's help
for required arguments. Every operation against an installation
requires both `--host-stopped` and `--clients-closed`. These are the operator's
declarations, NOT process detection, a stop command, or permission to stop HA.
`validate --bundle` is read-only and needs no such flags.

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

It initializes synthetic production stores, captures and saves a board, exports
the stores, advances the live fixture, and verifies both the earlier sealed export
and the later original data. The temporary root is removed on exit; the report retains only hashes,
safe identities/counters and check outcomes, not board text or machine paths.

This is a **working-tree rehearsal, not an installable package or installed HA
acceptance**. The committed-source preview builder remains unchanged: reviewed
source must be committed before producing a current identified installation ZIP.
Do not label the dirty working tree with HEAD's commit ID or bypass that guard.

## Attribution retention (BACK-078)

Attribution review and apply require the installed Library schema and a matching
sealed archive. HA's actor store admits up to 20,000 entries. Each entry describes an action
or record revision, so this bound is independent of the number of Boards.

The exact-key review covers retired scopes and eligible category, ordering and
move stamps. The review reports counts for three additional removal groups.
`expired_history` covers canonical publisher IDs absent from the verified
History entries and retained import associations. `purged_library` covers
allowlisted purge nonces outside the retained receipt windows, and known display
revisions backed by a permanent-deletion marker with no surviving record or
retained Library or merge reference. `expired_operations` covers
allowlisted Library operation UUIDs outside retained reservations and receipts,
with no matching content, History, schedule or merge identity.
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
check the tool version and rerun the review in the next maintenance window.
Use only the fresh review to determine eligible rows. Proceed only after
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
keep the post-cleanup directory and the verified pre-cleanup bundle for inspection.

Apply holds read locks on all content databases included in the archive while
it removes the reviewed attribution rows. A new Library reservation or merge original,
or a change to a publication’s retained outcome, invalidates an older archive
even when Library generation stays unchanged. Maintenance preserves all
original-outcome evidence.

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
bundle preserves the pre-maintenance attribution for offline inspection.
Stale plans, changed content/names/receipts, incomplete or mismatched backups,
and failed SQL commits refuse pruning. No browser accepts file
paths or starts retention. A store full of protected rows still refuses new
attribution; choosing a broader aging policy is separate owner work.

Portable bundles do not recreate HA config entries, credentials, users, Areas or
device-registry state. Verify coverage of HA configuration and private provisioning
journals separately in the host backup. Native deletion receipts are metadata/cleanup
instructions only; replay cannot send a board or enable an API.

### Publication originals

`publication_originals` is a table inside `publication.sqlite3`. The export
checks its entries independently of History revision. Permit-bound and
revision-bound outcomes retain their distinct scope checks. At 100,000 originals,
the table refuses new receipts while existing outcomes remain available for
exact lookup. A lost reply requires inspection of the original, never a resend.
An incomplete database and registration pair fails admission without repair.
