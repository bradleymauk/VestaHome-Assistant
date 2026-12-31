# Connected rotation execution format one

A Note definition can target the reserved Assistant Note identity or a bound
physical Note identity. Physical execution checks both the stored product and
the live coordinator before dispatch and retains the exact target in the run
and History. The first slot must acknowledge before a scheduled occurrence can
report publication. An uncertain slot is checked through the retained original.


This independently negotiated carrier implements BACK-119/120. It does not
change the strict legacy single-board publication DTO. Saved metadata format
two, tag support and owned-merge support do not imply playback.

A fresh exact-Resume policy may advertise `rotation_execution: 1` only when the
actual execution host/authority/provider path is composed. Absence means zero.
The `rotation_execution` request returns exactly collection, format (1),
publication (true), scheduling (true only when the existing connected schedule host is composed), and
maximum_definition_bytes (245760). A caller must separately gate scheduling.
Existing content scope, role, native binding, power/backup and policy fences
remain mandatory. No client body supplies a principal, credentials or native
board character codes. Unsupported peers never trigger a direct-board fallback.

## Typed connected schedules and acknowledged History

New saved definitions, publication prepares and schedule creates/edits require
at least two occurrences, including repeats of one source. Structural codecs and
original/recovery reads still accept pruned zero/one-entry definitions where the
existing carrier permits them. Membership below two stops further run members:
one remaining occurrence is interrupted; zero is empty. Claimed I/O settles first,
preserving published ACKs and uncertain target holds. Pending schedules retired
to one member become Missed with `rotation_minimum`; empty remains `rotation_empty`.
Restoration, restart and original lookup never reactivate these runs/schedules.

Save, publication prepare, schedule create/edit and merge enforce the
stable source rule before new admission, including after canonical remapping.
Retained codecs and exact originals remain readable and never replay publication.
Metadata marks an ineligible retained definition unavailable. An interrupted
retained schedule with that source is Missed as `rotation_source`; a directly
claimed retained run is blocked before provider admission. Normal non-rotation
Color Field publishes keep their existing authorization.

`schedule_rotation_change` and `schedule_rotation_get` use the existing connected
schedule envelope, store/generation checks, retained originals and journal.
The change envelope has exactly version, op, collection, change, private and
confirmed. The
[approved #82 rule](connected-scheduling-v2.md#rotation-schedule-privacy)
requires a Boolean choice for an all-public Rotation and requires true
if the Rotation or any source is private. Validate the floor under the
current authority on the server. Nested create/edit definitions retain the
typed publication-content envelope in message: version 1, kind rotation and
definition; options is empty. Legacy single-board changes refuse rotations.
The new request budget is 256 KiB; the existing single-board budget is unchanged.
Sources are authorized again on the retained worker before schedule commit.
List metadata marks admitted rotation rows with content_kind rotation, without
including their definition. Point reads are bound to the captured generation.
Only authenticated Assistant controllers can view/edit their fixed Assistant
private schedules. Linked computers retain ordinary private-peer redaction.
Backup validation recognizes only the reserved collection-scoped Assistant owner
with its fixed creator and controller authorization. Scheduled execution still
checks current source/access/target, claims once and never replays after restart.

Use the shared History list for both Boards and Rotations. A paired reader
uses `history_list`. A controller or authorized administrator can request the
review snapshot with `rotation_history_mixed`. There is no run-only list.
`rotation_history_get` takes version, op, collection, identity and canonical
positive revision and an optional integer cursor (0, 16, 32 ... 112). Point
replies contain cursor, next_cursor (null on the last page), total and at most
16 acknowledged slots, their actual
timestamps and the corresponding logical entries with per-entry transitions.
Planned, skipped and uncertain content is excluded. The actor's original receipt
retains the reviewed title. For a private Rotation or private source, shared run
History and delivery notifications use a generic title. When a source is no
longer visible, the corresponding History entry uses a stable occurrence-local
Board identifier instead of a link to the Library record. Display name/accent resolves
the original publisher dynamically. The run ledger is the History evidence;
rotation slots do not create duplicate ordinary single-board History records.
Rotation admission can capture a saver for each occurrence when its authorized
source still matches the captured content. History detail projects the optional
`record.last_savers` array in the same order as the acknowledged page entries.
Null entries represent unknown attribution. Captured savers survive later
edits and deletion of the source, independently of the run's publisher.

### Connected publication notifications

The authenticated connection descriptor advertises `rotation-deliveries-v1`.
On a current content-approved Resume, `rotation_deliveries` takes version 2,
collection, and the previous `after` position, `epoch` and `token`. All three
position fields are null to start at the current head. The response echoes
collection and returns epoch, position, token, gap, more and deliveries.
Rows carry position, token, run UUID, display name and a first-delivery flag.
The feed exposes neither logical board content nor publisher identity.

Home Assistant appends one row in the same transaction as a confirmed slot
settlement. It retains the latest 4,096 deliveries and returns up to 64 per
page in ascending position order, independently of History visibility and
retention. Retention gaps return available later rows and set gap. A mismatched
epoch or retained position token, or a position ahead of the store, returns
the new baseline with gap and no replay.

WPF uses the advertised delivery feed for background notifications and retains
its cursor across reconnects for the same collection, client and effective
group during the desktop session. An initial baseline skips earlier sends.
Flagship and Note request that baseline before an immediate Rotation
publication. Feed availability is independent of publication authorization.
The first acknowledgment and its feed row share the same run identity and
produce one toast. Later acknowledged slots each produce their own toast.
The selected target's Current reader remains responsible for readback.
WPF reports feed gaps and continues with recoverable deliveries.

The HA controller's `rotation_history_mixed` refresh projects normal captures
and acknowledged rotations into one newest-first list, globally limited to 30.
Apply product filtering after retention. UTC instants determine order and
the stable selection UUID breaks ties. Refresh performs
idempotent retention maintenance using durable visibility tombstones; deleting
newer entries cannot reveal expired ones. Metadata-only list rows include kind
board/rotation and no definition. Schema five carries the normal store/revision,
collection and an exact snapshot digest. `rotation_history_hide` carries
collection, operation, snapshot, identities (1–30 unique displayed UUIDs) and
confirmed. One transaction commits the publication visibility tombstones and the
deletion original. A lost reply checks the same operation with
`original_only: true`; a missing original never creates a deletion.
Note review and deletion carry `product: "Note"` in their scope and operation
fingerprint. The same Admin admission applies to either product.
Normal captures and run evidence retain their existing database owners. Neither
History hiding nor retention removes execution originals, current pointers,
uncertainty or acknowledged evidence. Native local History uses the same mixed
ordering and visibility separation with its existing 100-entry retention limit.

Controller mixed rows carry an opaque selection `id` and the unchanged original
`identity`. The selection key is UUID version 8 formed from the first 16 bytes
of SHA-256 over UTF-8 `vestahome-history-v1:{kind}:{identity}`, with RFC UUID
version and variant bits set. Kind is board or rotation; identity is a canonical
nonzero lowercase UUID. Visibility and snapshot operations use the selection
key; point reads use the original identity and kind-specific route. A normal
capture and a run may share an original UUID without hiding or selecting each
other. Connected computer rows retain original UUIDs and distinguish kinds;
duplicate (kind, UUID) pairs are refused.

## Requests and review

Connected computers receive that same ordered visibility through history_list.
Projection schema five carries a product on each list row and a shared
capture_schema_version (4).
Each row has kind board/rotation and rotation_revision (null for a board,
canonical positive counter for a rotation), with the existing portable target,
name, source, publication instant and dynamically resolved author metadata.
The Rotation source is the run's admitted delivery kind (`physical` or
`playground`). Both controller and paired History reads use the historical
value. Later changes to the target roster cannot change it. Permission to
read published History is independent of permission to start a Rotation.
Board point replies carry the product on the envelope and verify the selected
summary as defined in [connected publication](connected-publication-v2.md#connected-windows-history-reads).
Rotation points use the bounded
rotation_history_get carrier. Connected History is read-only unless the carrier
advertises administrator History deletion and the current policy authorizes it.
Note and Flagship use the same reviewed deletion and retained outcome lifecycle.
The reviewed store, revision, operation, count, and selection fence outcome
admission. After an uncertain reply, `original_only: true` looks up the exact
retained operation without replaying the deletion or publishing another change.

All requests use the existing authenticated version-two Library envelope.
Unknown/duplicate members, noncanonical UUIDs, malformed counters, unsupported
logical values, empty definitions and oversized bodies are refused. IDs are
nonzero lowercase D-format UUIDs; revision is a canonical positive decimal string.
The existing strict BoardRotation version-one codec owns the nested definition.

- `rotation_publish_prepare`: version, op, collection, operation, target, name,
  definition. Definition is at most 240 KiB; the label uses Library name rules.
  Every source is authorized, including the absolute peer-private prohibition.
  Publishing from a saved selection supplies both `source_id` and `revision`.
  Preparation and execution verify that the saved Rotation is still visible
  to the actor, active and exactly matches the captured revision and definition.
  Preparation sends nothing. A draft omits the saved source reference.
- `rotation_publish_execute`: version, op, collection, operation, permit,
  confirmed. The permit binds the authenticated actor, whole captured definition,
  target, current run, authority/binding epochs and Quiet Hours review for 30
  seconds. It cannot change that capture. Both Quiet Hours approval and another
  owner's active run require explicit confirmation. UI uses lowercase cancel /
  override for a running-rotation review. A successor run invalidates the old
  confirmation, including when the successor has the same owner.
- `rotation_publish_original`: version, op, collection, operation. This reads
  durable evidence only. It never invokes start or recreates a playback clock.
- `rotation_publish_pending`: version, op, collection, target. Returns null or
  the minimal original for the current uncertain run owned by the requesting
  canonical group (Assistant identity for controllers). Foreign holds reveal no
  original metadata. Clients rediscover this hold after restart before preparing
  new publication. Discovery retains no permit or definition and cannot execute.
- `rotation_publish_acknowledge`: version, op, collection, operation, revision,
  confirmed. Only the current owner can acknowledge the exact uncertain current
  run revision. Its worker commit rechecks the live request fence. It sends
  nothing and does not resume execution.

Creating a Schedule from a saved selection includes the exact
`saved_rotation` identity and revision in the Schedule command. The server
verifies the pair against the saved record before commit and binds it to
the original outcome. The committed Schedule retains its captured definition
and checks the authorization and eligibility of its sources at execution.

Preparation/execution receipts have exactly collection, operation, permit,
target, name (physical target label), zone, quiet_blocked, fingerprint (64 lowercase
hex SHA-256 characters), state, rotation_name, active_run and first_acknowledged.
active_run is null unless another owner requires review. first_acknowledged is
false at preparation and becomes true only after actual published-slot evidence.
States are prepared, publishing, running, blocked, uncertain or expired. An expired
permit is a known no-dispatch outcome. A lost/malformed reply requires original
lookup, never another execute or prepare. Legacy single-board permits cannot
consume a rotation permit.

Before sending Execute, Windows retains a protected recovery reference bound
to the approved pairing and collection. It records the operation, target,
product and operation kind. It omits the permit and definition. After restart
the exact operation is available even if there is no longer a current uncertain
run at that target. The server still requires current canonical ownership.
An unavailable read or uncertain outcome retains the reference. An authoritative
settled result, reviewed acknowledgement or definitely unsent request can clear
it.

Original results are null or exactly collection, operation, target, publisher,
revision, state, archived and acknowledged_slots. State is the retained run
disposition; no future captured messages, source identities or hashtags are
returned. Archived payloads retain original metadata; acknowledged_slots is null
after archival. Original reads/acknowledgements require current canonical
ownership, even for administrators. Minimal original retention prevents an old
admitted operation UUID from becoming fresh after payload archival.

An original lookup cannot return null while a retained publisher for that
operation can still dispatch before run admission. It reports an in-progress
refusal instead. A successful fresh null lookup therefore permits an explicitly
confirmed client-local acknowledgement with no resend and no remote run
acknowledgement. Unavailable/in-progress lookups preserve the client hold.
Shutdown cancels and drains retained pre-admission publishers as well as the
execution owner's admitted provider work before releasing storage.

Execution remains target-scoped, monotonic and no-replay under board-rotations.md.
The host uses its existing Library worker and scheduler clock. Claims precede I/O;
provider settlement and all child tasks drain before storage closes. Original
client/group provenance survives Assistant dispatch. Assistant-created content
uses the fixed VestaHome Assistant identity; HA login supplies authority only.
This is initial-release work, not an existing-data migration.

Pending HA rotation schedules capture the Library generation at enrollment.
Source deletion commits a per-source retirement generation in the Library
database. The existing worker idempotently projects later retirements into
unclaimed schedules before reads and clock claims. All matching occurrences are
removed in order. Empty schedules remain Missed with rotation_empty and no send;
restoration cannot reenroll a removed source. A new schedule may explicitly use
a restored source. A crash between the two databases repeats the projection;
the implementation does not claim atomicity across independent SQLite files.
Due/lateness admission is rechecked after a target wait and immediately before
initial run admission. That one-use guard is not retained for later slots.
Admission also applies source retirement committed after the schedule claim,
including a deletion followed by restoration before target acquisition. The
captured definition remains immutable; permanently removed membership is stored
separately. An empty incoming run sends nothing and does not replace another run.
Native admission intersects the captured sources with the authoritative pending
schedule in its Library transaction. HA uses the captured enrollment generation
and committed per-source retirement generations in its Library transaction.
Startup is independently owned per target; a slow initial provider call cannot
serialize other targets. Shutdown drains pre-admission starts and admitted work.
Unattended foreign-run conflicts are refused before waiting behind a slow send
and rechecked under the target gate; normal recurring Missed handling applies.
`test-vectors/connected-rotation-execution-v1.json` pins shared request shapes.

Schedule rows and editors display the captured/shared IANA time-zone identifier.
Friendly date formatting preserves authored wall-clock fields without converting
them through the viewer's local zone. Daily and weekly recurrence follows that
declared zone, including daylight saving time, under the existing clock rules.
Rotation category trees and saved lists consume all metadata cursor pages from
one generation before adoption. A changed generation, repeated cursor, invalid
parent or category cycle refuses the incomplete view; definitions remain point
reads. Nested category selectors show the complete ancestor path.

Normal Assistant setup composes rotation execution on its existing schedule
runtime once reviewed shared settings and board bindings are ready. A legacy
schedule pass drains before composition; shutdown retains that composition task.
There is no second timer and composition never replays a publication. Concurrent
pre-admission starts cannot reuse one operation UUID across different targets.

Standalone Assistant metadata does not require a remote computer gateway. Its
independent random coordinator and History identities become durable only in
the existing reviewed shared-settings initialization transaction. Reads create
nothing. Later explicit remote-gateway first use retains this fully validated
context; collection, HTTPS, credentials, pairing and access checks still apply.
Partial or corrupt context fails closed without replacement identities.

An executable/editor definition has at most 120 occurrences and at most 240 KiB
of compact UTF-8 logical definition JSON. Both implementations reject exceeding
either limit before dispatch. Recovery codecs may retain a larger historical
metadata definition; retaining it does not authorize execution. Authority loss
clears captured private editor drafts, including an in-flight New action.
# Background recovery read admission

A busy carrier has not performed its recovery read. Background startup inspection
defers without treating that as malformed data or confirmed absence of a hold.
Publication preparation must refuse until inspection succeeds; deferral cannot
authorize a prepare, execute or replay. Existing uncertain-original retention and
actor/context checks remain mandatory.
