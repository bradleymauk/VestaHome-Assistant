# Private preview: install, try and remove

This is an owner-only development preview, not a HACS release or deployment-ready
integration. No public release, upload, live installation or restart is authorized
by preparing this package. The upstream closed-WebSocket heartbeat issue remains
an open deployment gate; browser/device/hardware evidence is incomplete.

For current owned Library review without installation, use the pinned runtime:
`-B -W error tools/frontend_review.py --port 8790 --physical-board --owned-library`.
It serves the production Library/editor over schema-seven storage and the normal
controller adapter. Public/private peer records and all edits are disposable;
private records stay hidden. There is no current-board provider or publication
in this mode. Stopping the server removes its temporary files. This does not
establish installed HA or multi-computer acceptance.

## Version and package identity

For an explicitly requested offline review of uncommitted product work, use the
same pinned builder with `--working-tree`. This separate mode keeps the default
clean-commit guard unchanged. It captures only product code/data, this document
and the disconnected review template; excludes caches/app data; rejects links
outside the checkout; checks exact public icon bytes; and refuses a source change
during capture or an existing destination.

The resulting `VestaHome-Assistant-working-tree-review.zip` is a review candidate,
not a release or proof of install acceptance. Its evidence has `sourceCommit:null`,
the actual `baseCommit`, a content-derived `sourceSnapshot`, `workingTree:true`
and `installAcceptance:false`. Relative demo imports share the snapshot identity;
runtime assets stay byte-identical and the header icon is included. Every file
has a SHA-256 entry. Do not present the snapshot identity as a Git commit, bypass
the normal release process, or install/restart HA merely because a candidate was
built. Native Linux HA/script runtime and owner device acceptance remain separate.

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/build_private_preview.py --working-tree
```

For a deployment candidate with updated WPF wording, pass the VestaHome
checkout and the full approved commit SHA to the same command.

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/build_private_preview.py --working-tree --vestahome-source C:\Dev\Vestaboard --label-revision <approved-commit-sha>
```

Candidate preparation refreshes the AppText snapshots, prints the wording
diff and records the commit in `contracts/locks/contracts.lock.json` before validation.
The importer checks each `Pinned to HA` region against its allowlist. Commit
the updated pin, snapshots and generated labels together. Regular builds use
the recorded pin.

Do not confuse these three review surfaces:

| Surface | What it can establish | What it cannot establish |
| --- | --- | --- |
| Previously hosted static demo | Historical editor/Library/scheduling review for its recorded source | Current production Library/database UI or installed acceptance |
| Previously prepared committed ZIP and its separate addendum | Offline package/source/hash consistency and the features actually included by that commit | Later worktree features, current installed acceptance or deployment permission |
| Current local product-UI review | Product Library client/UI and production wire/storage over disposable synthetic data | HA auth/runtime/restart acceptance, live deployment, keys or physical delivery |

TODO.md owns exact identities and evidence. Its archive preserves older checkpoints
without making them current installation instructions. Do not test an old package
expecting later History deletion/upgrade, and do not describe the static Library
as database-backed. A new package needs explicit commit/review and its own identity.

The ZIP's PRIVATE_PREVIEW.json records the exact source Git commit, integration
manifest version and SHA-256 of each packaged file. The current integration
manifest version is 1.0.0; that version alone does not identify a preview. Keep
the source commit and archive SHA-256 with any review results. The demo banner
shows the first twelve characters of that source commit.
Private demo copies version every relative JavaScript module URL with the full
source commit, including nested imports. This prevents a newly loaded page from
mixing stale HA www-cache scripts with newer files. Installed integration assets
are not rewritten by this demo-only packaging transformation.

From a clean, reviewed checkout, use the repository-pinned Python:

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/build_private_preview.py
```

The builder reads committed product/demo/docs files, generates canonical typing
metadata and writes only a new ZIP beneath ignored artifacts/private-preview.
It refuses tracked pending changes and refuses to overwrite an existing package.
No HA runtime, browser, new dependency, credential or network access is needed.
It does not upload/install anything. Do not copy the repository, dependency locks,
test runtimes, artifacts directory or local configuration into HA.

Offline preparation must separately verify the ZIP directory/CRC, complete runtime
inventory against its committed source, every manifest hash and relative module
dependency, and the versioned static files listed below. Syntax/import-file checks do
not execute HA and are not installed acceptance. Keep any later instruction erratum
beside the unchanged ZIP with its own digest and the original archive identity;
never edit/relabel an already identified package to make updated notes appear
committed. TODO.md owns prepared artifact identities and outstanding gates.

## A. Recommended first: local production-UI review

The owner no longer permits a parallel demo interface. The local page now mounts
the normal product workspace, LibraryPanel and LibraryClient. Its loopback
transport reaches the production catalog wire/repository in a disposable,
explicitly created temporary store. All 30 shipped graphics load from package
data. Saved/Deleted metadata rows, inline edits, confirmations, selection and
Playground transfer are the product components, not copies.

Run with the pinned Python, in this repository:

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/frontend_review.py
```

The default is [the local review](http://127.0.0.1:8765/). A different loopback
port may be selected with --port. No LAN binding or firewall change is supported.
The banner says PRODUCT UI / SYNTHETIC DATA ONLY. The server imports no HA host,
never reads configuration/keys/production databases and contacts no board.
Current/targets/Publish remain synthetic host fixtures; publishing only changes
the simulated-send counter. Real History storage is not connected here.
Scheduling uses the product's unavailable state, not the retired prototype UI.

The server owns one temporary synthetic Library for its lifetime. Browser reload,
tab close/reopen and reconnect retain its test saves. Stopping the server drains
the serialized worker and removes that owned temporary directory. This does not
establish HA restart/persistence, authentication, websocket or device acceptance.
Use fictional sample content only. No prior browser-memory demo items are
silently imported. The retired schedule design prototype is test/archive-only.

The fixture HTTP endpoint requires its random per-server page capability and
exact loopback Host/Origin. It accepts only bounded Library JSON requests and
forwards production prepare/execute/reconcile operations. It does not log request
bodies or capabilities, accept board commands, store browser credentials or
provide an alternate business model. Do not expose this developer fixture publicly.

### Older hosted static files and package copies

The earlier hosted Green demo, prepared ZIP/addendum and backups are unchanged.
Their behavior belongs to their recorded source identity, not this implementation.
Their original package instructions remain inside the unchanged artifact.

The current static graph is fifteen files: index.html plus the fourteen modules
declared by tools/build_private_preview.py. tests/frontend/library-review.js is
the loopback transport and is packaged only for the private preview. Static hosting
on HA cannot provide the local synthetic storage endpoint or page capability.
The page warns about that limitation and refuses HA/remote-origin storage calls;
there is no fallback to a parallel Library. Static editor-only viewing is not
Library/database acceptance.

Do not deploy this changed static bootstrap using an earlier file-count approval.
A future hosted review needs an explicit supported backend/install plan and
target/version/backup approval. Building the ZIP neither installs it nor creates
a server. HA www is not authenticated storage: never put credentials, private
messages, database files or configuration there. Use the separately approved
installed integration route below for actual HA storage testing.

## B. Optional later: installed integration review

An archive can be prepared and inspected offline while deployment gates remain
open. That is a preparation artifact, not admission to install it. Before any
live copy/restart, review the unresolved upstream heartbeat defect in
HA_TEST_ENVIRONMENT.md and the installed-browser evidence recorded in TODO.md.
Deferring CI does not establish a passing installed-interface gate or authorize
an exception. Any proposed owner-only pilot exception needs an explicit decision
covering those risks, its target/version, backup and rollback; it is not a release
waiver. Do not change dependencies, patch HA or disable heartbeats to proceed.

This is separate from the static demo and requires approval to modify/restart
the chosen HA instance. The tested baseline is HA 2026.10.1. Other installed
versions need compatibility review before copying code. A private manual copy
does not require HACS or a GitHub token; public distribution remains deferred.

1. Back up HA using the owner's normal procedure. Copy only the package's
   custom_components/vestahome folder into the HA configuration directory's
   custom_components folder. Back up that integration folder first if it exists;
   never overwrite all custom_components. Restart only with approval.
2. Add VestaHome Assistant through Settings > Devices & services > Add integration.
   To connect hardware, choose the matching Flagship or Note option. Setup verifies
   a complete frame for that product before saving the connection.
   Choose Playground for a unique virtual board without an address or key.
   Its explicit Publish saves local Current in the integration's private SQLite
   store; it never contacts a board. This is independent of the static demo's
   memory-only fake adapter. Accepted virtual Current changes now animate through
   the shared logical timeline; initial/reconnected snapshots render immediately
   and reduced-motion mode settles the complete accepted board. Both Current
   interpolation and transition Preview are visual simulations, not motor timing.
   Physical-board setup still requires an
   explicit Local API address/key and a successful complete board read. Add a
   verified physical board later through the same setup menu. Sidebar registration
   depends on integration setup; copying files alone does not provide a configured,
   functioning workspace. Neither path grants permission to install or restart.
   Before the first Playground Publish, open History and explicitly initialize
   its empty store through the Cancel-first confirmation, only for known fresh
   History. Startup, reads and Publish do not create History. Existing, missing,
   damaged or mismatched registration/data require preservation and recovery
   review, not repeated initialization or deleting files. In this revision,
   unavailable History blocks virtual Publish without changing Current.
3. With an actual board later available and separately authorized, enter the board
   connection through HA's UI. Board keys and an HA administration API token are
   different credentials. The static demo requires neither. Never retrieve a
   locally stored HA key; agent-led live work uses only an owner-supplied key.
4. After setup, use the administrator-only VestaHome sidebar workspace. Dashboard
   cards/resources are an explicit additional action documented in FRONTEND.md;
   installation does not edit existing dashboards automatically.

To remove/roll back the integration: remove its config entry through HA's UI
first if created, remove only its explicitly added dashboard card/resource,
then remove custom_components/vestahome (or restore the prior backed-up folder)
and restart with approval. Do not hand-edit .storage or remove unrelated entities,
integrations, dashboards or configuration. The static demo folder is independent.

### Permanent-Library pilot checklist (after gate review and approval)

Use synthetic, disposable boards only until this preview has been accepted. The
installed sidebar workspace, not `/local/vestahome-preview/index.html`, owns this
test. The static demo cannot prove database persistence. No board or key is needed.

Before installation, record the actual HA version, source commit and archive hash
and verify the archive's per-file hashes locally. Confirm a completed HA backup
and a recoverable copy of any existing custom_components/vestahome folder. Agree
on the restart window. Copy only that integration folder; do not copy the ZIP's
www tree merely to test the permanent Library. Do not inspect secrets.yaml,
.storage, local credentials or the live SQLite files to discover configuration.

For a fresh installation, setup must admit a new private catalog-backed Library.
If an existing store is present, preserve it: a user-only schema-four store stays
user-only, and an unknown/invalid store must fail closed. Missing graphics are not
permission to delete a database or force fresh setup. Stop and review recovery
rather than repairing, resetting or migrating live storage.

Record each result against the package identity:

1. Add Playground without a physical connection. Open the administrator sidebar
   workspace and confirm the bundled category/catalog display, including Candle.
2. Load a graphic into the editor. Change its content and save a uniquely named
   test board; verify name, category and complete preview after closing/reopening
   Library. Loading/editing must not implicitly Publish or change Current.
3. Save with an existing name across categories; inspect the existing preview,
   cancel first, then explicitly overwrite. Check that the previous saved version
   is recoverable in Deleted. Original graphics retain their distinct replacement
   and restore-original confirmation behavior.
4. Rename and move a saved item, reorder the carousel, drag between categories and
   cancel/confirm drag-to-new-category. Verify names, counts and ordering after
   browser reload. Test category context menus and keyboard alternatives.
5. Delete disposable items, recover with Ctrl-Z while Library remains open, and
   restore from Deleted after a name has been reused. Both boards must survive
   under distinct names. Review/cancel permanent deletion before confirming it
   only for disposable selected items; unselected items must remain.
6. Open History before publishing. On known first use, inspect Initialize History,
   cancel first and confirm nothing was created through that cancellation; then
   explicitly initialize. Confirm an empty list. If History existed previously or
   registration/data is missing/damaged, stop for recovery review instead. The
   initializer is not repair, migration, restore or permission to reset data.
7. Explicitly Publish a distinct Playground board. Current and a corresponding
   Playground-labelled History entry must persist atomically, separately from
   the editable draft and saved items; neither operation contacts hardware. Select
   History entries to preview without changing Current/draft. Choose use in
   playground explicitly and verify one undoable transfer with editor focus, no
   implicit Publish and no extra History entry. Repeat with another message to
   check newest-first local date/source labels; do not flood the thirty-entry
   retained History merely to test saving. Saved items have separate retention.
8. Reload the browser, then perform a separately approved HA restart. Reopen the
   installed workspace and verify saved content, categories/order, Deleted state
   and virtual Current/History. History must admit the same existing registration
   without asking to initialize again. Unsaved editor drafts and in-memory board
   undo are not durable Library records; editor Undo retains 25 changed boards,
   independently from five Library-session deletion undos.

On missing/changed content, storage admission errors, uncertain mutation replies
or shutdown failure, stop repeated writes and preserve the backup. Use the UI's
explicit original-request reconciliation where offered; do not silently resend
or allocate a fresh retry token. Record safe error codes and package identity,
not private payloads/keys. Never copy or replace a running SQLite database through
Samba. Restoring code alone does not undo Library changes: any data rollback uses
the approved HA backup/restore procedure with its own downtime authorization.
Do not delete the integration-private data folder as part of ordinary removal.

The content-specific staged restore/activation procedure is owned by
[CONTENT_BACKUP.md](CONTENT_BACKUP.md). It includes all four stores, their
registrations and a separate restored-schedule execution hold. It does not
replace a full HA/configuration backup or authorize live path selection. Before
installation testing, rehearse that procedure on disposable storage with the
selected package; never restore only Library/History or merge individual files.
The `content_admin` operator module is included with runtime files. Its stop/
closed-client flags are declarations, not HA stop detection or authorization.
The repository's copied-product rehearsal produces only a non-installable source
snapshot report; a current installation ZIP still requires reviewed committed
sources through the existing builder. No dirty-tree build exception is implied.

Before any rollback, stop further mutations and retain the package identity,
observed error code and the approved pre-install HA backup. Do not assume older
code can open newer data or that restoring code rolls back data. Any full HA/data
restore needs its own approval and downtime window through the owner's approved
HA backup procedure. This checklist does not authorize copying live databases,
manual journal edits, deleting registration, hand-editing .storage, testing on
private messages or weakening the existing deployment/quality gates.

History-management follow-up code (after the prepared 46698dd archive) adds
confirmed deletion and an explicit schema-one upgrade. That archive and its
digest-bound addendum do not include this implementation. A future separately
approved package/pilot must record its own identity and test Cancel-first
single/bulk deletion, Ctrl/Shift selection, adjacent focus, reopen, unchanged
Current/Saved and exact original-request reconciliation after a simulated lost
reply. An older History store must remain unchanged until Upgrade History is
explicitly confirmed; verify preserved entries/UUID/registration and the approved
coherent backup/rollback before that upgrade. Do not use production/private
publishes merely to test destructive operations. These are future acceptance
steps, not approval to deploy, mutate an existing store or reopen the CI gate.

For the previously prepared committed package and its addendum, History deletion/
upgrade is excluded; the follow-up source above needs its own reviewed package and
explicit acceptance scope. History restore, physical-ACK capture/publication and
scheduling execution remain outside this board-free pilot. HA AI/Advanced Workbench
stay deferred and mobile is optional lowest priority, not a prerequisite. The
limited initialization/capture/browse/transfer checks do not establish full
History-management parity. Passing a pilot does not establish full browser
accessibility, hardware timing or resolution of upstream defects.

Official hosting behavior checked 2026-10-16:
https://www.home-assistant.io/integrations/http/#hosting-files
