# Validation and development code artifacts

ENG-009 / BACK-040 owns this delivery process. VestaHome's current backlog is the
cross-repository status owner; README/architecture describe behavior, not pending
acceptance snapshots. Shared NuGets are unrelated to this Python implementation.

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
