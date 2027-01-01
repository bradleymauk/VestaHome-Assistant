# Validation and development code artifacts

ENG-009 / BACK-040 owns this delivery process. Repository GitHub Issues own
live task and acceptance status; TODO is an index and historical archive.
[The developer guide](DEVELOPMENT.md) owns pinned local commands, and
[repository layout](REPOSITORY_LAYOUT.md) describes isolated test lanes.
Shared NuGets are unrelated to this Python implementation.

Validation runs frontend and complete foundation checks on Linux and Windows,
installed-HA integration and all seven browser suites on Chromium and Firefox.
Foundation uses two stable module partitions per platform. Every shard reports
its entire discovered inventory, selected IDs, executed count and pass state.
The required foundation-complete job rejects missing/duplicate inventory, failed
or skipped tests and missing shard artifacts. Local tools/validate.py defaults to
the full suite; --shard 1/2 and --shard 2/2 are explicit CI partitions, never a
replacement for the exhaustive aggregate. Library scale tests run separately on
both platforms, preserving all sizes, isolation and original-receipt assertions.

Weekly Maintenance reuses the exact complete Validation workflow. Grouped weekly
Dependabot PRs propose pinned Actions updates; reviewed hashes and the existing
toolchain/dependency review gates still apply. The maintenance gate uses fresh
runtime/browser state and unchanged hash-locked installers. No application data,
credentials or test environments are cached.

After a successful full main-push Validation, Verified development bundle reads
the exact successful run from GitHub and checks repository, source SHA, branch,
event, path, status and conclusion. Focused manual runs and PRs cannot authorize a
bundle. A manual rebuild also requires full successful main-push proof at HEAD.
The builder reads regular Git blobs only from custom_components/vestahome and
creates a sorted fixed-timestamp ZIP with per-file and archive SHA-256 provenance.
Existing artifact files are never overwritten. The workflow artifact is retained
30 days and named by exact commit. It is code-only development distribution, not
public HACS certification or installed interoperability proof.

The workflow has contents:read/actions:read only. It does not publish GitHub
releases, access live HA data, connect to Samba or restart HA. Deployment remains
an authorized local operation with backup/hash verification and
[installed checks](HA_TEST_ENVIRONMENT.md#installed-owner-ha-access).
No integration runtime changed in this delivery-automation pass.

## Updating an owner installation over Samba

Use the ZIP and matching manifest from the verified development bundle. Keep the
bundle and the rollback directory on the deployment workstation. Keep the
separate coherent HA/content backup required by [Backup and recovery](BACKUP_RECOVERY.md).
The deployment workstation must have enough room for the bundle and previous
versions of changed files.

From the repository root, use the pinned Python to plan the update. Substitute
the authorized configuration share and a fresh directory on a local disk.

```powershell
python -m tools.install_release_bundle C:/HA-deploy/bundle/manifest.json '//ha/config/custom_components/vestahome' C:/HA-deploy/run-01
```

The plan verifies the archive and every candidate file, compares installed
hashes, and reports bytes to transfer, the largest temporary file, and available
space reported for the share. A full staging copy and backup on Samba can fail
even when HA reports ample total storage. The share's available space, user quota,
and storage backing are distinct from the server's volume-wide reading. Retain
the exact operation error if a write still fails. The server's capacity report
alone cannot diagnose that failure.

Save the plan's JSON output locally as UTF-8 outside the fresh evidence
directory. Review it and pause clients and automations that might use the
integration during the update. In the approved deployment window repeat
the command with `--apply --reviewed-plan C:/HA-deploy/reviewed.json`.
This checks the same commit, validation run, archive digest and exact changes
including prior hashes. Free space is measured again. The reviewed path also
checks the directory inventory before and after transfer. Unexpected files,
redirects and misplaced storage block it. Generated Python caches are ignored.
The installer verifies the old bytes into a local backup before any
replacement. It uploads one changed file at a time, verifies it, and replaces
the installed file by rename. Total space needed on the share includes final
file growth and filesystem allocation overhead. A handled copy failure attempts
to restore earlier replacements and reports any recovery failures. After an
interruption or failed rollback, keep the evidence and reconcile against
`plan.json` and the local backup before restarting HA.

If a rename succeeds but its reply is lost, recovery checks the destination
before restoring it. It leaves conflicting edits for operator review. Plain
`--apply` remains available without a reviewed inventory. Neither mode
automatically removes files outside the bundle. Review known obsolete
tracked source files separately when the candidate removes or renames a file.
The installer verifies the full bundle inventory at the destination. After
successful verification, restart HA and perform the [installed readiness and
debug logging checks](HA_TEST_ENVIRONMENT.md#installed-owner-ha-access).
A physical board publication is unnecessary for this check. The installer
does not check database compatibility, restart Core or perform automatic
rollback after a failed health check. Check schema compatibility separately
before activation. After restart verify the expected board roster and Library
access as well as discovery. If these fail, pause rollout and review the
matching code and data backups before restoring.
