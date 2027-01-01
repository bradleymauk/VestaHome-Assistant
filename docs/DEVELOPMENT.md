# VestaHome Assistant — developer guide

[Documentation home](README.md) · [Repository layout](REPOSITORY_LAYOUT.md)

Run every command in this guide from the repository root, even though this
guide lives in `docs/`. Repository Issues own live status and acceptance;
dated reports and TODO retain historical evidence. Reader-facing installation
and support claims belong to the documentation home and its linked guides.

Native HA actions, visual device triggers, content-free status and per-board
read-only schedule calendars are documented in [Native HA features](NATIVE_HA_FEATURES.md).
Source qualification is separate from installed/native acceptance.

For joined-category admission measurements, use the pinned Python with
`-B -W error -m tools.category_validation_probe`. It alternates previous/current
full startup admission over disposable 400/2,500-board stores and compares exact
metadata. Decoder counting is separate from timing; no live paths/network are
accepted. Large-case improvement does not establish an installed speedup.

Start with [Issues](https://github.com/bradleymauk/VestaHome-Assistant/issues)
for live HA work and beta tracking. [TODO.md](../TODO.md) retains dated source and
deployment evidence; the parent VestaHome TODO is an Issue index/archive.
The private VestaHome Development Project is a cross-product view of the same
Issues. Dated reports do not create competing priorities. HA implements the shared
specification in Python and does not consume the .NET Shared NuGet assemblies.

For paired fresh identity-validation measurements, run the pinned Python with
`-B -W error -m tools.identity_validation_probe`. Complete cold validation uses
disposable 400/2,500-board stores and compares identical admission counts and
metadata against the former double-parse implementation. No live path/key input
is accepted and networking is blocked.

For paired batch-local rotation-decoding measurements, run the pinned Python with
`-B -W error -m tools.rotation_decode_probe`. It compares full cold validation and
codec costs on disposable 400/2,500-board stores with both repeated and unique
definitions. `--profile` prints content-free function counts/times. No live path
or credential input is accepted; networking is blocked.

Using the pinned Node release, `node tools/retained_attribute_probe.mjs` measures
production renderer attribute writes and local timings for 64/128/200 unchanged,
caret-only and one-cell-changing renders. It uses owned synthetic DOM/data only;
it does not contact HA or measure browser/accessibility-service latency.

For alternating point-read versus bounded rotation-admission comparison, run
the pinned Python with `-B -W error -m tools.rotation_validation_probe`.
Six paired full starts use owned disposable 400/2,500-board fixtures with
200/1,250 rotations and compare unchanged startup metadata. SELECT counts omit
SQL/content. This measures local validation, not installed HA startup latency.

For alternating point-read versus streamed base-admission comparison, run the
pinned Python with `-B -W error -m tools.base_validation_probe`. Six paired cold
starts use each owned disposable fixture, reverse execution order on alternate
pairs and count SELECT statements without recording SQL or contents. Inputs
cannot select a live path or credential. Platform timing uses fixed import,
forward, callback and entity-added labels; no board identity is logged.

For measured cold startup and retained-rotation codec comparisons, run the pinned
Python with `-B -W error -m tools.startup_validation_probe`. No production path
or credential is accepted. See docs/STARTUP_CONTENTION_2026-11-24.md.

For the isolated unchanged-attribution startup/contention comparison, run the
pinned Python with `-B -W error -m tools.attribution_startup_probe`. It creates
disposable metadata stores only, checks unchanged bytes, counts writer reservations
and measures replay while another disposable connection reserves the writer.
It accepts no live path or credential. Setup diagnostics now report closed-label
stage/total times at DEBUG; attempts exceeding ten seconds also report a bounded
slow-stage/loop-delay warning. See docs/STARTUP_CONTENTION_2026-11-24.md.

For a matched offline three-rotation move profile, run the pinned Python with
`-B -W error -m tools.rotation_move_probe --samples 3`. It mirrors the current
13 fresh policy exchanges per fully fenced, no-dialog burst, moves three synthetic records out and back,
and checks every committed delta against original recovery in disposable stores.
It reports local processing only, excluding HA scheduling and network delay.
`--legacy-execute-policy` retains the former sixteen-exchange comparison path.
`tools/rotation_navigation_probe.mjs` benchmarks production navigation node reuse
across three cumulative metadata updates, using disposable synthetic DOM/data.
The opt-in `library_read_timing` logger attributes Board and Rotation move and
rename queue, worker and return-to-loop time with fixed labels. Keep these
durations separate from reservation and Execute substages inside the worker.
The Saved drag tests use the same 73-item corpus in each direction. Separate
quiet runs with delta replies from runs with a held preview and no deltas.
The test DOM measures model progress only. See [the browser timing scope](FRONTEND.md)
for installed measurements.

Run the pinned Python with `-B -W error -m tools.saved_move_probe --count 73 --pairs 5`
to isolate the shared server command. The tool uses a fresh disposable
146-Board, 73-Rotation store for each product. It alternates Board and
Rotation order after one warmup round trip. Each direction reports the
median of per-burst mean milliseconds per direct write, including the
delta and wire encoding. Policy setup, independent original lookup and
revision readback run outside that interval. A separate instrumented burst
reports exclusive spans and counts SQLite connection execute calls,
including authority storage. These counts are not distinct queries or disk
writes. The frontend Saved moves fixture additionally reports synchronous
render, control sync and row adoption calls. Nested timings overlap.
Neither measurement includes a production network or physical board.

For connected Saved and Deleted views, `?vestahome_timing=1` also emits
`VestaHome workflow timing` summaries locally. Match product, view, kind,
visible window, cache state and load separately. A `peerRefresh` measures
an admitted observation through adoption of the Board or Rotation metadata.
It excludes the interval before the client noticed a change. Compare a
verified delta with another delta and a scoped refill with another refill.
A `preview` measures one unresolved selected Board through preview publication,
or one visible Rotation window with pending definitions through completion
of that window. Elapsed time includes any intervening client work. A retired
request cannot count as ready. Retain non-ready results outside successful
timing distributions. Neither signal measures physical display paint or
the time between another computer's click and this client's observation.

Delivery automation is documented in [docs/DELIVERY_AUTOMATION.md](DELIVERY_AUTOMATION.md):
complete partitioned CI, weekly validation and exact-commit development code
artifacts. These workflows do not publish a HACS release or deploy to live HA.

Board previews use the same measured Flagship housing and fitted bit geometry as
WPF. `contracts/locks/preview-geometry-contracts.lock.json` independently authenticates the inert
profile; `tools/import_preview_geometry.py --source C:\Dev\Vestaboard` imports only
the reviewed hash, never source code or a moving baseline. The normal
`tools/import_contracts.py --check` verifies this generated module offline too.
See `docs/FRONTEND.md` for keyboard selection, hold arrows and action parity.

For an isolated backend policy profile, use the pinned Python:
`python -B -W error -m tools.policy_read_probe --boards 128 2500 --computers 1 64 256`.
`--uncached` compares the same fresh source/authority path with JSON/schema reuse
disabled only in development tooling. No production path or credential is accepted.
Keep temporary-directory environment and sample sizes matched when comparing;
filesystem parent checks depend on path depth. Enable the existing
`custom_components.vestahome.library_read_timing` DEBUG logger for closed policy
substages; normal operation stays silent. The backend decode cache always reads
fresh policy bytes and does not replace permission checks or receipt verification.
`--copy-authority` compares the previous defensive-copy authority input with the
fresh immutable read path. Mutable store consumers still receive private copies.
The bulk probe now records 13 policy requests for four completely fenced,
no-confirmation batches; confirmed actions retain their extra policy exchange.
For isolated Execute comparison, run `python -B -W error -m tools.bulk_execution_probe
--sizes 128 2500 --samples 5`; `--uncached-mutations` disables only development
per-target read reuse. Both paths verify the same receipts/deltas on disposable
stores. Selected-action Execute substages use the existing opt-in timing logger;
no record identities, content or permission values are logged.
The bulk profiler includes bounded metadata-only delta capture and one global
View-filtered rank query for multi-board Deleted projections. Full board checks
remain at admission/mutation/projection boundaries; no stale permission cache or
larger transaction is introduced. Single-board projection keeps its scalar path.

For sequential rotation Delete/Restore profiling, run the pinned Python with
`-B -W error -m tools.rotation_bulk_probe --sizes 512 2500 --selections 64 128 200
--samples 3`. The development-only probe allocates its own disposable stores,
uses at most 64 targets per transaction and reconciles every original. Strict
role and revision checks use a bounded target query per batch at Prepare and
Execute. The writer reads typed metadata for the exact selection together.
Soft deletion and restoration preserve source and tag rows.
See `docs/ROTATION_LIFECYCLE_PROFILE_2026-11-22.md` for results and limits.

For simple edits, count application SQL calls from BEGIN through COMMIT.
Report Prepare and Execute together for reserved writes. A direct edit has
one write transaction. Trace instrumentation and timings must use separate
iterations with the same product, authority, tags, source count and delta
request. Include the role and reply checks in elapsed service time and keep
any prior policy fetch separate. A successful direct metadata edit verifies
roles at entry, before commit and again before returning the reply. Board
deltas use the last verified image for display names. Count those reads
separately from Library SQL. Exercise the attribution store in timing runs.
Category moves and ordering leave that file unopened. Renames retain both
the action stamp and the record stamp in the content transaction. Purge
still needs the store to retire display stamps. Measure receipt pruning at
the window boundary separately. See the direct-operation tests in
`tests/test_rotation_category_removal.py` and the browser writer tests in
`tests/frontend/owned-library-writer.test.mjs`.

Offline policy/admission profiling uses the production client and bulk writer:
`node --permission --allow-fs-read=./ --import ./tests/frontend/isolation.mjs tools/policy_admission_probe.mjs`.
It covers 64/128/200 records with a synthetic carrier and projection sink.
Admission and busy-retry waits are imposed inputs, not live HA measurements.
Enable `vestahome_timing=1` for closed timing stages; native reload reasons also
require the administrator-only `vestahome_bulk_diagnostic=1` opt-in. A reload
diagnostic distinguishes page/navigation work from mutation fallback and original
receipt recovery; it does not claim every page request is a full Library refresh.

Saved/Deleted board lists support Ctrl+A across the current category using verified
metadata only. Rotations retain their category-wide selection. Large reviewed
selections run as sequential batches of at most 64 records, with per-batch authority,
receipt verification and deltas/refresh fallback. Partial failures stop remaining
batches; checking the original outcome never automatically resumes the selection.
Restore and permanent Delete filter permissions separately. Changing page/category/
tab clears selection. This matched frontend/backend update requires deployment
together; live validation and deployment status belong to the owning Issue (BACK-150).

Run the isolated code/request-count benchmark with the pinned Node executable:
`node tools/benchmark_library_bulk.mjs`. It measures 64, 128 and 200 synthetic records
through production readers, writer and view owners; it accepts no live credentials
or production paths and does not measure network latency.

Offline index candidates can be measured with the pinned Python runtime using
`python -B -W error tools/benchmark_library_indexes.py --sizes 100 1000 2500`.
It owns disposable synthetic stores, checks the real page projections and query
plans, and compares category, expression-timestamp and stored-key candidates.
It accepts no production path or credentials and does not install an index.

Matching desktop builds request up to 64 Library board details per metadata page.
Responses stay within the existing 256-KiB envelope limit and explicitly list any
remaining identity suffix for another generation-checked read. Every requested
identity authorizes before delivery; malformed continuations or changed authority
never become partial Library snapshots. Deploy the matching Assistant before
using the desktop's new batch contract; no older-server retry is provided.

Administrator approval of a guided pairing request has no time limit. Approved
attempts survive a Home Assistant restart and remain visible until the computer
finishes pairing or the request is cancelled. Delivery always rechecks current
administrator and policy authority. Use **cancel pairing** on an approved
unfinished request to revoke any credential issued for that attempt.

To remove a revoked computer from Settings → VestaHome, open its details,
choose **forget computer**, and confirm. Approved computers must first have
their access revoked. Forgetting retires the enrollment from the Computers
list and requires a fresh pairing for that computer to connect again.
Historical content, ownership, author profiles and recovery receipts remain.

Rotations offer the immutable public source `blank`, containing exactly 132
logical Blank cells. It appears only in the Rotation All category, never as a
stored or ordinary Boards Library row. Its stable source identity survives saved
rotations, playback, scheduling and imports without a board association. New
rotations still need two occurrences; repeating blank counts twice. The trimmed,
case-insensitive Library board name blank is reserved for new writes, while
retained conflicting data stays readable and can be explicitly renamed away.
Category, rotation and physical-device names retain their existing rules.

Roles, display names and captured pixels
cannot bypass that source rule; a normal saved board with its own identity remains
eligible. Imports validate incoming and canonical source IDs and retain Held
receipts without mutating the incoming content. Retained definitions/originals
remain readable and never dispatch. Ordinary Color Field publication is unchanged.

New rotation saves, publication prepares and schedule creates/edits require two
included occurrences; repeats count independently. Retained/pruned definitions
remain readable. Source deletion stops runs below two without clearing the last
display: one member is interrupted and zero is empty. Claimed delivery settles
before termination; unknown delivery retains its target hold. Pending schedules
pruned to one become Missed with rotation_minimum, and restoration never resumes
them. The BACK-130 owning Issue tracks the separately resumed Rotation UX parity.

The first client release is LAN-only. Local HTTP/WS and optional HTTPS/WSS use
the same origin/identity model; HTTPS keeps normal certificate validation.
Configured internal URLs take precedence, and an HTTP listener can use HA's own
configured API address when no URL is configured. An SSL listener never causes
an HTTP guess. Public client destinations and silent scheme changes are refused
by the shared client transport. Installed acceptance remains separate.

Board and saved-rotation metadata reads project metadata without constructing
logical board messages. Full content reads, mutations and startup still validate
complete payloads. Repository Issues own validation and
the remaining native-test admission/installed acceptance gates.

Current-format local rotation schedules merge automatically from an admitted
VestaHome computer using the negotiated metadata schedule carrier. Assistant
remaps canonical board sources, enforces live private-source access and accepts
private schedule ownership only after the computer fences/drains local work.
Import and original lookup never publish. Existing due-time execution preserves
the original publisher; source deletion, foreign-run conflict, startup-overdue
and uncertain-delivery rules remain in force. Installed HA and physical-board
acceptance are separate from the offline fixture evidence in the parent TODO.

Home Assistant scripts are configured per physical Vestaboard or Playground under
Settings > Home Assistant. Select one registered script, or clear
the selection to disable it. Manual, scheduled, connected-computer and rotation
member publications use the existing acknowledgement/virtual-commit hook.
The script starts through `script.turn_on` without waiting for its sequence.
Start outcomes appear separately in this Settings page;
they never change a successful board publication or stop its rotation.

Actions receive only the `vestahome` identity namespace: `board_id` (configured
hardware ID, or entry identity for a legacy entry), `entry_id`, `publisher_id`,
`publication_id`, nullable `rotation_id`/`member_id` and nullable zero-based
`occurrence`. No message, saved name, tag or credential is included. A script
entity is resolved through its stable registry identity after renames.
Removed/unavailable selections remain visible for explicit replacement/clearing.

For an action that itself publishes, call `vestahome.publish_from_action` with
`entry_id`, a unique `operation` UUID and a complete logical `message` object
(or its portable JSON string). Retain the UUID for this attempt. To check it
without dispatch, supply the same entry and UUID, omit the message and set
`original_only` to true. Only a confirmed original returns success.
The bridge requires trusted action-origin context, uses the normal publisher,
Quiet Hours/role/rotation admission and records Assistant as the new publisher.
Its follow-up action is suppressed across targets. Independent manual/scheduled
publishes remain eligible. Browser/client requests cannot supply trusted context;
outbound HTTP/WS requests are separate requests, not a supported causal bridge.

Selections and the last metadata-only action outcome live in native config-entry
options, so normal HA configuration backup/restore retains them. Content-only
Library archives do not copy HA-specific entity selections. Restored pending
outcomes become uncertain; startup, History import and original lookup never run
an action. Start calls have a 30-second bound and retain/cancel/drain their own tasks;
timeout or interrupted shutdown is uncertain and never automatically retried.
The 32-call concurrency budget and bounded active-context index fail closed with
separate feedback. HA script modes still govern their own execution. A completed
start means HA accepted the start, not that the sequence finished; later failures
are visible in HA's script trace. Failed or policy/Quiet Hours-blocked publications
never start the script. The owner confirmed no automation assignments exist, so
no migration workflow or automatic options rewrite is included. Retained old
automation IDs are never converted into script IDs or executed.
Offline tests do not replace the authored real-HA registry/service tests in
tests/ha/test_publish_actions.py or installed backup/runtime acceptance.


Promote reviewed WPF labels from an approved Windows commit. The importer
reads Git blobs and rejects text overrides without a full source revision.
For a label-only update, run these commands from the Assistant root.

```sh
python -B -W error tools/import_contracts.py --source <windows-checkout> --label-revision <full-commit-id>
python -B -W error tools/import_contracts.py --check
```

Review the label diff, source snapshots and lock together. The importer
records the source commit in `textResourceRevision` and the individual
hashes in `textResourceOverrides`. The latter remain necessary because the
protocol baseline has its own revision. A label refresh leaves it intact.

Merge and Rotation evidence have independent allowlists and locks. Check
both locally with `python -B -m tools.import_reviewed_contracts --check`.
For a coordinated refresh, run the following from the Assistant root with
an approved Windows commit. The command checks both existing snapshots and
reads all nine Git blobs before writing. Review the resulting snapshots and
locks together. The protocol and label pins stay separate.

```sh
python -B -m tools.import_reviewed_contracts --source <windows-checkout> --revision <full-commit-id>
python -B -m tools.import_reviewed_contracts --check
```

Independent Python/Home Assistant implementation for Vestaboard Flagship and Note,
governed by VestaHome's shared logical contracts. It does not load .NET code.

Templates functionality is deferred and its Library tab is hidden in both
products. The retained [template owners](TEMPLATE_PRESETS.md), compilers,
mixed-recovery transactions and sealed content exports preserve existing data. They
do not expose an active Templates or mixed-template Deleted interface. Source/data
editors and AI remain deferred; no live installation or full desktop parity is implied.

This is a development foundation, **not a HACS release or ready for live use**.

The fresh role-bound Library uses schema 24 (optimized) with atomic ownership,
privacy, archive lineage and guarded v2 browser/client operations on the retained
worker. Active Rotation names are unique per product and effective owner,
including aliases. Deleted Rotations release their names. The same checks
apply to name review, save, restore and automatic merge. Core and Python share strict ownership
metadata vectors. Read-only clients may receive private data, while server writes
enforce current role and ownership. Everyone can view Quiet Hours; only Admin or
the HA controller can edit them. Fresh setup creates the Library
and empty role authority in a new directory. Existing connected stores require their
canonical policy. Reviewed enrollment creates a User group and reconnect preserves
its role. The HA
Users screen supports reviewed role/link/replacement/approval and restore
review with original-outcome lookup. Role-bound Library and schedule UI use the
same owned backend; ordinary UX filters private content. Current-format local
content and schedules merge automatically, without a migration-review screen;
board-name collisions preserve both using the incoming author suffix, categories
reuse the canonical category, and physical boards reuse an existing ID/URL and
its saved name. Schedule imports default private; board/Deleted imports default
public. History imports preserve provenance and never publish again. Shared
Name, Accent and board-preview preferences apply across linked computers. See the parent's
spec/connected-library-v2.md and spec/connected-identity-integration-v2.md.

Portable shared preferences have an explicitly composed backend with complete
versioned profiles, revision-checked updates and retained original outcomes.
The approved client carrier binds settings to the exact resumed principal and
per-board profile permissions. The sealed content export includes shared settings
and originals for offline verification. An explicitly composed private
participant now persists native bindings, receives credentials/removals and returns
metadata-only original receipts on the exact approved carrier. It is not encrypted
at rest; ordinary HA backups may contain board credentials. Content bundles exclude
this facility. Explicit native application now reuses the board metadata journal
and config-entry owner with restart holds and retained drain. Activation UX,
automatic global preference application and schedule handoff remain separate.
See the shared-settings boundary in
[the architecture](ARCHITECTURE.md).

The role-bound Library v2 carrier runs saved-board reads and mutations for
resumed, approved paired sessions on the retained Library worker. After a lost
reply, the same approved computer resumes and reads the exact original receipt.
An edit committed after that receipt remains current. See the authority and
activation boundaries in [the architecture](ARCHITECTURE.md).
A stale page cursor or exact preview revision can be refreshed on the same
resumed connection when its content grant is still current.

The [2026-10-30 architecture/lifetime review](REVIEW-2026-10-30.md)
records traced boundaries, the confirmed BACK-110 shutdown follow-up and focused
frontend consolidation work. Repository Issues own the active backlog; TODO is
an index and historical archive.

The role-bound paired Library uses owned merge on schema 24 (optimized). Backup and
attribution maintenance include its exact original outcomes in the Library
snapshot, even when an operation leaves the content generation unchanged.
The pinned v1 adoption codec remains historical interoperability evidence.
The gateway returns an authenticated refusal to that negotiation.

### Managed Sharing and optional external checkpoint

Normal setup derives the trusted HTTPS HA origin and manages fresh gateway and
checkpoint storage under HA configuration. Shared Library is inherent; Settings /
Sharing manages computers, independently default-on publishing/scheduling and
default-off auto-approval. Restored HA backup snapshots require fresh approval;
uncertain operations never replay. HA uses the fixed author VestaHome Assistant.
See [Settings](SETTINGS.md) for current UX and backup safeguards.

The explicit external-checkpoint mode below remains available.

For already prepared identity/ledger stores and an independently prepared guarded
checkpoint, the local configuration can explicitly enable provider composition:

```yaml
vestahome:
  gateway:
    enabled: true
    origin: "https://ha.example.invalid/"
    checkpoint_directory: "/independent/vestahome-checkpoint"
```

This YAML does not perform first use. Identity/ledger files must already exist under
`<HA configuration>/vestahome/gateway/identity` and `ledger`; the checkpoint must
be outside HA's configuration tree and independently maintained. Missing, foreign,
future or inconsistent stores are unavailable and never created or repaired.
Use only `gateway: {enabled: false}` to disable the connection provider. Omitting
`gateway` selects the managed setup above. Shared Library itself stays inherent.
No token or client-supplied path participates in this configuration. This external mode does
not activate authority or Resume clients. Browser checkpoint confirmation and client
Resume remain explicit. Reload/stop retire the provider and drain actual work before path reuse.
Configuration applies at domain setup/startup; no YAML reload service or UI editor
is added. Board-entry lifecycle does not own this process-wide runtime. This source-tested
configuration does not establish installed HA acceptance.

The backend-only `vestahome/gateway/provision` command now supplies explicit
first-use review/confirmation for wholly absent stores, using that trusted
configuration and a fresh normal-browser administrator. It creates an empty
identity/ledger and an independently seeded checkpoint, with an
original-operation record before creation and completion last. Existing/partial
state is never reset. Original status and explicitly confirmed completion recovery
do not recreate missing stores. Setup, activation, pairing approval and Resume
remain separate.

Installation, the retained Library backup worker, and the offline operator
require Library schema 24 (optimized). Fresh creation installs the metadata,
definition and index tables directly. There is no migration. The paired
interop peer uses the installed catalog. Storage and fault tests use the
same layout. Header refusal tests check that retired headers are preserved.
For both products, deny definition payload reads and writes while testing
rename, move, bulk soft delete and restore, and category removal. Check that
changes to source links invalidate metadata admission and that startup and
backup validation reject inconsistent definitions. Check exact original
lookup after a lost reply and rollback of generation and receipts on failure.
Catalog wire tests use the installed role-bound v2 commands for
variants, replacement, and original-outcome recovery. The current gateway
tests also verify that retired Library read, mutation, and adoption frames
cannot enter its worker. Historical pinned vectors remain authenticated.
Tests exercise Saved edits, Board lifecycle changes, forward and backward
windows, receipt expiry and original lookup after reopening the same store.
Socket tests cover page cancellation, read-only SQLite previews and original recovery
for Note and Flagship. Installed HA uses the role-bound Library gateway
and returns an authenticated refusal to older adoption probes.
Managed gateway startup opens Library schema 24 (optimized) and the private
SQLite provisioning journal. The [content bundle contract](CONTENT_BACKUP.md)
defines offline export, validation and attribution maintenance. The provisioning
journal and HA config entries remain outside that export.

The installed Library crash tests submit browser commands for Note
and Flagship. The child process interrupts real SQLite commits on disposable
paths. Reopen checks cover hot-journal recovery, exact originals and verified
SQLite backup. The virtual Current and History crash coverage uses the current
History owner.

Windows connection setup now tests a constant authenticated connection descriptor
through `vestahome/connection/check` after HA token authentication. A fresh dedicated
administrator principal and completed integration setup are required; incompatible
versions block Windows connection Save. This exposes no Library/board content,
pairing identity or write grant and does not enable synchronization. See the parent
`spec/home-assistant-connection-check.md` and the architecture boundary. Isolated
HA dispatch/TLS and installed interoperability acceptance remain pending.

The installed Library requires approved content permission and a current
coordinator. Collection and generation bind the role-aware v2 pages and exact
preview reads. Cursor scope and authority changes are tested through the real
gateway and SQLite on disposable paths.

Settings Boards uses one recoverable Save for native names, Areas, automatic
reads, appearance, and the startup default. Visible physical Notes and
Flagships use the same startup preference. Settings also offers Add, connection
editing, Delete, and a read-only Test. Cards update without HA notifications.
[Boards management](BOARD_SETTINGS.md) documents the journal, explicit
recovery and credential boundaries. Offline/local UI evidence is not installed
HA or physical-device acceptance.
For a private board-free interface review, see
[private preview installation and removal](PRIVATE_PREVIEW.md). The clearly
labeled local review uses the product workspace/Library components and production
wire/storage over disposable synthetic data. There is no parallel demo interface;
it requires no board or key and does not bypass physical-board verification.
Setup offers a no-key virtual Playground or a physical board. Playground Publish
updates a persistent local Current board; it never sends to hardware. Its editor
and virtual status remain distinct from observed physical state. Permanent
Save/Library UI and cancellable virtual Current interpolation are implemented.
Fresh installations create a catalog-backed Library. Startup refuses retired
Library schemas and preserves their files. The client and panel use the
admitted owner's capabilities. Isolated installed checks remain
required before a live pilot. Publish History now has runtime capture and an admin
browse/preview/undoable Playground transfer UI, with explicit first-use initialization;
confirmed single/bulk History deletion and Ctrl/Shift selection are also implemented.
Installed History creates the current typed schema with deletion support and
refuses older files without migrating or resetting them.
Actual isolated HA/browser acceptance is still pending. Standalone durable
scheduling now includes recurrence, management, quiet hours and restart-safe
claims; see [scheduling boundaries](SCHEDULING.md). History also captures
changed actively viewed physical boards. Physical setup now offers board details/hostname discovery and either
an existing key or explicit emailed-token enablement with new-key backup before
read verification and Save. No HA notifications are sent. Listener-driven periodic/manual refresh and
shutdown coordination are implemented for physical targets.
Read-verified reauthentication and connection editing are implemented. A diagnostic
Connection entity and read-only Refresh button now use the shared coordinator;
the first packaged dashboard/workspace frontend now adds observed-board display,
direct typing and explicit send controls. An explicit
logical-message send backend now validates/encodes and makes one bounded POST;
it is now owned by the coordinator's serialized read/send gate, cancellation and
one-time delayed readback. An admin-only authenticated `vestahome/send` command
now exposes an explicit logical-message send. Admin-only cached Current/status
reads and lifecycle-owned subscriptions provide the frontend data boundary;
they do not expose keys/origins or add message attributes to entity state.
No Send entity/service is installed. Frontend assets are package-owned and use
HA's authenticated command channel; disposable installation validation remains
required. See [frontend setup and validation](FRONTEND.md). Observed
current content remains distinct from acknowledgement and preview.
No live HA, physical device or real credentials are needed for tests.
Board Settings now offers per-board appearance and a startup default with explicit
Save/Cancel and HA-owned atomic metadata persistence. It does not publish or sync
with WPF yet; see [board-settings boundaries](BOARD_SETTINGS.md).
Settings also includes Categories over the existing Library, read-only session
Diagnostics and package-aware About with pinned WPF labels/links. See
[Settings ownership and acceptance boundaries](SETTINGS.md).
Repository Issues own current status, priority, and acceptance; superseded
delivery narratives are preserved under [docs/archive](archive/README.md).
Archived approvals and next steps are evidence only, not standing authorization.
Frontend changes also require the exact Node `.node-version` and
`python -B -W error tools/validate_frontend.py`; see FRONTEND.md. No npm install.
Proposed desktop/mobile dashboard and workspace layouts are documented in
[interface design review](INTERFACE_DESIGN.md); these are disconnected
historical mockups, not an installed HA interface. The owner has since selected
direct board typing only for the first release: no separate text/VBML/template
editor. Dashboard card presentation is approved; revised workspace layouts place
Current board above the editable Preview and are also approved. These are design
approvals; FRONTEND.md separates current implementation from remaining evidence.
Pure logical text formatting now consumes all pinned shared text vectors,
including typed errors, replacement warnings and UTF-16 offsets. Local VBML and
safe-template compilers now consume the remaining composition vectors. Pure
animation planning and cancellable playback have shared-vector and lifecycle
tests, with frontend preview/virtual Current consumers. Both implementations
consume the shared VBML/template rejection cases with typed errors and declared
source paths. The SPEC-006 owning Issue tracks completion and the separate installed
HA/browser, hardware and release gates; shared tests do not establish those gates.

## Offline development

Windows pairing now has explicit inspection/comparison, protected local identity/
intent history, independent HA browser approval, manual result lookup, Resume and
unpair/disconnect controls. The HA management page's inspect installation action
shows only validated identity/base metadata for that comparison. Neither path
enables a default checkpoint provider or initializes/approves/resumes on startup.
The independent inspection checker is `tools/check_gateway_pairing_context.py
--vectors <explicit-file> --sha256 <exact-lowercase-SHA256>`. It changes no imported
contracts or locks; actual HA/WSS and production checkpoint decisions remain gates.

The foundation suite checks the installed Library dispatcher and temporary
SQLite with synthetic authenticated clients. It covers v2 page and preview
lifetimes, authority revocation, owner replacement, and recovery of originals.
The gateway returns a correlated unsupported reply to an authenticated legacy
adoption probe. The adoption operation frames themselves are refused before
worker dispatch. The pinned adoption contracts and the negotiation codec
remain covered by the contract-import check and refusal tests.

BACK-055 confirmed discovery now has a credential-free product-presence HTTP view
and independent strict decoder. It exposes only constant product/version metadata,
not pairing or sync. The parent owns the contract. Shared cases can be checked with
the pinned runtime and `tools/check_gateway_discovery.py --vectors <explicit-file>
--sha256 <exact-lowercase-SHA256>`. No uncommitted contract import is required.
Actual installed HTTPS/discovery acceptance and the isolated HA view tests remain
separate from the socket-free foundation gate.

See the [BACK-055 gateway authorization boundary](ARCHITECTURE.md#gateway-principal-and-private-authorization-foundation-back-055)
for trusted principal resolution, durable approval storage and restart checks.
Foundation tests run in the offline gate below. Real HA identity tests require
the separate isolated Linux lane with synthetic credentials.

An unregistered typed Pair/Resume/Unpair binding consumer also has an explicit
candidate-vector checker. It takes `--vectors` and `--sha256` arguments via
`python -B -W error tools/check_gateway_pairing_candidate.py`, with no default
neighboring checkout. Candidate bytes may be uncommitted; they are not admitted
through the immutable contract importer or installed as a protocol. This check
and the .NET counterpart prove typed binding transitions only, not full permission
or live pairing acceptance. The parent pairing candidate owns the remaining gates.

The separate pure candidate inner-JSON decoder and exact reviewed scope/board
comparison use `tools/check_gateway_pairing_wire.py --vectors <explicit-file>
--sha256 <exact-lowercase-SHA256>` with the same pinned Python runtime. This
hash-bound, socket-free check does not import uncommitted contracts. A decoded
review is not host approval; no endpoint, UI or synchronization is exposed.

Candidate read-only receipt/query decoding has a separate explicit-path/hash
checker: `tools/check_gateway_reconciliation.py --vectors <explicit-file>
--sha256 <exact-lowercase-SHA256>`. It compares original reviewed metadata under
the pinned coordinator/history and fresh lookup. It does not implement an atomic
receipt ledger or establish current grants; see the parent reconciliation candidate.

Candidate mutation/Describe/failure envelopes have a separate explicit-path/hash
checker: `tools/check_gateway_exchange.py --vectors <explicit-file> --sha256
<exact-lowercase-SHA256>` with the same pinned Python runtime. Independent strict
admission and retained-intent/review/correlation comparisons enable no command,
identity trust, replay, durable client intent owner or active grant. See the
architecture's offline exchange boundary and the parent exchange candidate.
Candidate Resume history framing/equality has its own explicit checker:
`tools/check_gateway_resume_frame.py --vectors <explicit-file> --sha256
<exact-lowercase-SHA256>`. It consumes the parent's
home-assistant-resume-frame-v1.json without importing/copying candidate contracts
or changing locks. Compare with the Windows Gateway suite; matching metadata
establishes no transport provenance, callback consumption or runtime grant.
The initial connection-check corpus has its own explicit-path/hash checker:
`tools/check_gateway_connection.py --vectors <explicit-file> --sha256
<exact-lowercase-SHA256>`. It independently classifies bounded responses without
importing contracts or changing locks. Run the pinned offline gate as well; its
synthetic principal tests are not installed HA/TLS or Library-access evidence.
The separate unregistered version-two private ledger now stores approval changes
and receipts atomically, with permanent retired markers and original-principal
lookup. It has no production identity source, v1 migration, endpoints or active
grants; see [its boundary](ARCHITECTURE.md#offline-private-approvalreceipt-ledger-back-055).
An unregistered persistent coordinator/history owner adds explicit first use and
independently expected restore-checkpoint comparison. It has no installed identity
adapter or independent checkpoint persistence provider; mutable ledger/checkpoint
composition remains gated. See [identity ownership](ARCHITECTURE.md#offline-persistent-coordinatorhistory-owner-back-055).

The internal [content backup boundary](CONTENT_BACKUP.md) covers Library
including template state, roles, shared settings, attribution and the
registered `publication.sqlite3` database with Board Settings, Current,
History, Schedule, Rotation execution, original outcomes and pending Activity.
The content bundle is a sealed export for offline verification and attribution
retention review. A sealed export cannot start as an active Library.
The package-owned offline `content_admin` module exposes the maintenance workflow
with explicit stopped-host/client declarations and metadata-only output. A
disposable copied-product rehearsal and its report are documented there; they do
not bypass the committed-source installation-package gate.

The domain/tests use the Python standard library. The required development
runtime is exact CPython 3.14.8, with hash-locked Ruff and YAML validation tools. Home Assistant
2026.10.1 is the selected integration baseline, installed only in the separate
isolated Linux job, not the foundation workflow or Windows environment.
See [dependency review](DEPENDENCIES.md).

Windows x64, PowerShell 7 (explicit network-enabled developer-tool setup):

```powershell
pwsh -NoProfile -File tools/bootstrap_windows.ps1
```

This verifies the official runtime archive hash and installs only hash-locked
binary developer tools beneath ignored `artifacts/tooling`, without changing
system Python, PATH or registry. Then run the offline gate:

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/validate.py
```

On Linux x64, use exact Python from `.python-version`, then install
`python -m pip --isolated --disable-pip-version-check --no-cache-dir install --require-hashes --only-binary=:all: --no-deps -r requirements/requirements-dev.lock`
and run `python -B -W error tools/validate.py`. CI uses the same installation
flags and gate on Windows/Linux. Bootstrap installation is network-enabled;
validation and tests are offline. Other runtime versions fail rather than silently
falling back to an unverified interpreter.

Run from this repository's root. This gate enforces runtime/linter pins, Ruff
lint/format checks, source-text/contract integrity, fatal warnings and all required
tests. It blocks socket operations and rejects skipped/expected-failure/empty
test runs. Inputs are
synthetic logical messages only. Generated contract/value files must not be edited
by hand. `python -B tools/import_contracts.py --check` is the smaller drift check;
direct unittest discovery alone does not establish the full gate.

Run `python -B -W error tools/validate_types.py --bootstrap` once to fetch the
reviewed [Microsoft Pyright 1.1.408 release](https://github.com/microsoft/pyright/releases/tag/1.1.408)
into ignored tooling storage. The runner verifies the npm archive's SHA-512
integrity before using it and invokes no npm install scripts. Use the pinned
Python and Node versions. Subsequent runs of
`python -B -W error tools/validate_types.py` use the cached archive offline.

The strict type check covers the modules listed in `pyrightconfig.json`,
including the shared Board and Note frame codec, identity and History
contracts, frontend metadata, and Rotation definitions, scheduled payloads,
and retained run evidence. This is a scoped check. Repository-wide typing and
native Home Assistant validation have separate coverage.

Library/storage changes additionally require the network-free synthetic scale gate:
`python -B -W error tools/validate_library_storage.py`. It uses owned temporary
1k/2k/2.5k Library schema 24 (optimized) stores for each product and runs in the Windows and Linux
scale lanes. The gate uses the current browser protocol and packaged Color Field.
See [storage validation](LIBRARY_STORAGE_VALIDATION.md) for measurements,
abrupt-process recovery evidence, limits and remaining admission work.
Domain setup owns one private Library service independently of board entries;
first-use/stop behavior is tested in disposable stores. An admin-only Library
command exposes bounded reads and receipted mutations without a board entry.
The permanent workspace now uses it for Save, collision review, paged selection,
rename/move, deletion/undo and recovery. The hosted demo remains memory-only.
Offline checks do not establish owner installation or physical-board acceptance;
The owning Issue records deployment and installed validation separately.

## Contract delivery

For offline carousel creation/paint attribution, use the pinned Node runtime:

```powershell
.\artifacts\tooling\node-v24.19.0-win-x64\node.exe --permission --allow-fs-read=./ --import ./tests/frontend/isolation.mjs tools/rotation_render_probe.mjs eager
.\artifacts\tooling\node-v24.19.0-win-x64\node.exe --permission --allow-fs-read=./ --import ./tests/frontend/isolation.mjs tools/rotation_render_probe.mjs deferred
```

The probe uses actual carousel/bit painting with synthetic messages and geometry.
It samples one component at a time and reports recorded element/paint counts and
Node timings; twenty-row totals are arithmetic projections, not browser layout,
GPU or peak-memory benchmarks. No HA, devices, credentials or WPF are involved.

For board-thumbnail repaint attribution through actual LibraryPanel verified
move/delete projections, run:

```powershell
.\artifacts\tooling\node-v24.19.0-win-x64\node.exe --permission --allow-fs-read=./ --import ./tests/frontend/isolation.mjs tools/thumbnail_render_probe.mjs
```

This probe covers complete 8/16/32-board metadata pages and a four-tile frame,
using the product bit painter with synthetic DOM and transport boundaries.
It reports allocations, paint calls and sequential Node medians, not native
browser layout/paint latency or HA queue/receipt timings.

For Saved/Deleted board-row refresh and verified bulk-settlement attribution:

```powershell
.\artifacts\tooling\node-v24.19.0-win-x64\node.exe --permission --allow-fs-read=./ --import ./tests/frontend/isolation.mjs tools/board_list_render_probe.mjs
```

This uses actual product rows, inline previews, quiet refresh and delta paths
with synthetic transport/DOM boundaries. It covers 8/32-row pages and reports
recorded allocations, reused wrappers, preview paints and sequential Node
medians; it does not establish browser layout or live HA performance.

For Schedule partial-update/cancellation row attribution:

```powershell
.\artifacts\tooling\node-v24.19.0-win-x64\node.exe --permission --allow-fs-read=./ --import ./tests/frontend/isolation.mjs tools/schedule_render_probe.mjs
```

The Schedule probe uses actual adoption, cancellation and preview rendering with
synthetic metadata/transport/DOM boundaries at 8, 32 and 200 schedules. It counts
elements, glyph/preview painter calls and retained rows, with sequential Node
medians. It does not establish browser layout or live HA/receipt latency.

For offline delete reservation/commit attribution and FIFO contention, see
[delete latency profiling](DELETE_LATENCY_PROFILING.md). The development
probes own disposable stores and prohibit network access; they never accept
production paths, HA credentials or a pairing context.

`contracts/locks/contracts.lock.json` pins the authoritative VestaHome Git commit and SHA-256 of
each selected contract. `contracts/` contains byte-for-byte LF snapshots, not a
second specification owner. The pinned WPF AppText source subset additionally
owns matching command-bar wording/case, generated into shared-labels.js; HA-only
messages remain local. Normal tests/checks never download or update these inputs.
The main baseline at 3e1f0c8d9a7f148e2dc6ef8c74d1b1335b13a3fb includes
Library category previews, Rotation target changes, final-cell Backspace,
the shared Quiet Hours labels, seven-color random Color Field vectors,
Flagship and Note configuration file versions, and Schedule attribution rules.
The browser and Python tests read expected cells directly from the vectors.
Every declaration in an imported `Pinned to HA` region must exactly match the
explicit label allowlist; the offline gate rejects missing or extra declarations.
Quiet Hours help and recovery use the generated labels. Platform consent
and availability instructions remain local.
Independent adoption, rotation and hashtag evidence retains its own import owner.
An explicit offline import reads committed Git blobs from a supplied source checkout:

```powershell
python -B tools/import_contracts.py --source C:\Dev\Vestaboard
```

The source path is an argument, not a build dependency. Another clean checkout
needs only the committed snapshots. Updating the baseline requires reviewing the
source commit/hashes and all imported changes together; neither floating branches
nor automatic fixture acceptance is allowed. The tool generates the packaged
logical-value vocabulary from the pinned schema, excluding native API mappings.
The separately generated private Flagship decoder uses the pinned bit-values
contract; only the transport layer interprets native codes. Public consumers
receive complete logical messages.

See [architecture](ARCHITECTURE.md), [historical evidence](../TODO.md) and
[contributor instructions](../AGENTS.md).

## Isolated Home Assistant tests

The separate Linux-only environment installs the reviewed 152-package HA/test
graph, not the Windows environment or a real HA installation. Its setup and
network/file-log isolation are documented in
[HA test environment](HA_TEST_ENVIRONMENT.md). The ordinary foundation gate
still runs without HA. Installing dependencies requires public package-download
access; the actual HA test process forbids external network/DNS/service access.
Use the [native target selection](HA_TEST_ENVIRONMENT.md#native-device-routing-and-calendar-selection)
for isolated sibling trigger, room and calendar name verification.

An additional optional Linux-only HTTP/frontend gate installs one separately
reviewed HA asset wheel after the socket-free suite. It serves disposable HA on
owned ephemeral loopback ports, with synthetic auth/storage/board reads, never
the owner's HA or locally stored keys. See HA_TEST_ENVIRONMENT.md for commands
and the distinction between HTTP installation checks and browser-rendering proof.

The optional browser gate additionally uses hash-reviewed Playwright/Chromium/Firefox in
a fresh Linux network namespace with only loopback enabled. It uses generated
synthetic auth, an ephemeral profile and fake board I/O, never your live HA or
locally stored keys. It installs nothing on the developer's Windows computer.
