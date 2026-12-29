# User display names and action attribution (BACK-078)

The owner selected current-name resolution on 2026-10-26 and author badges on
2026-10-27. WPF Application settings center the badge and name between equally spaced
dividers, without a My Name label. The name is 30px (25% larger than the first
24px presentation); badge and name align vertically at their centers. Half-size
edit action sits 50px from the right. Editing hides the badge and presents a
centered textbox occupying half the profile row, with centered text, an input
background and accent outline. Cancel/save show their lowercase text labels at
36px height, matching the main-window right action rail. Width fits the label
with horizontal padding and a 64px minimum; save retains its accent
treatment. Enter saves. Editing supports save/cancel and
Escape cancels editing before window dismissal. Successful save re-renders the
badge with the committed current name. Startup asks for a name in a modal if none is saved. Closing
the prompt without a saved name exits startup; it cannot continue to the workspace.
Automatic startup with no saved name also exits quietly. The prompt textbox uses
the Settings editor's 30px name font, 52px height and centered text.
Its editor area is vertically centered, the identifying hint uses muted text,
and Save is anchored at the bottom right of the modal. Enter activates Save when
the name is valid, using the same validation and persistence command.
Name validation trims leading/trailing whitespace, allows only letters, numbers
and ordinary internal spaces, and rejects blank or longer-than-100-character input.
The same rule applies to stored profiles; the owner confirms no existing names
need a compatibility exception. Failed persistence must not publish a successful rename.

## Reusable author presentation

### Cross-client customization (BACK-081)

A successfully saved user-name change must propagate to VestaHome Assistant
and all connected VestaHome clients that resolve that user's identity. Update
displayed names, badge initials, tooltips/accessibility labels and historical
attribution resolved through that identity, without rewriting original actions
or changing their stable actor references.

The user's selected accent color must propagate with their identity and supply
the fill color for that user's badges across VestaHome clients, including
VestaHome Assistant. A viewer's own accent must not recolor another user's badge.
Badge text must retain accessible contrast. This does not make HA's application
accent customizable or change the fixed product-brand and error/success colors.
The chosen accent also supplies the Playground selected-bit highlight. Updating
that highlight never edits a logical bit value or its physical color face.

My Name remains editable in both Application and Customization; both locations
use the same profile, validation and save workflow.
Windows first-run setup shows `Enter your name`, `Select your accent color`
and `Choose your rendering preference` above their respective controls. Use
16-DIP primary text, leave 30 device-independent pixels between groups and
center both pickers. A fresh profile defaults orange. Choosing a color does not satisfy or dismiss the
required name entry. In setup and Settings, the accent and board preview
pickers keep their normal brightness and the last accepted selection while
saving. A failed save preserves that selection and any unsaved name.

Linked computers share Name, Accent color and Simple/Realistic board-preview
style at ownership-group
scope. A successful change from any linked computer must update both the saved
customization and its presentation on every linked computer, plus VestaHome
Assistant, without restarting clients. Update names, badge initials/fills,
tooltips and current-name attribution consistently; do not rewrite stable actors
or use these values for permissions. No member has special editing authority
merely because it supplied the initial presentation identity.

The most recent successfully accepted change wins for the changed setting,
ordered by authoritative HA commit revision, not client wall clocks. A Name-only
edit must not overwrite a newer Accent color, and vice versa. Clients receive
the accepted group state and converge on it. Reconnecting clients read that state;
stale local settings must not silently replace it. The same independent-field
rule applies to preview style. Future customization settings default to shared
across linked computers; explicitly document any computer-local exception when
introducing it. Rendering preferences never change logical messages, physical
board appearance or provider behavior.

When linking groups with different customizations, the linking review selects
one primary user whose customization values initialize the shared presentation.
After linking, changes from any member apply equally across the linked group.
HA management headings and fixed details identity use that shared badge/name;
missing profile data is shown as unavailable, never inferred from an HA account,
enrollment ID, role or computer label.

Shared Name, Accent and preview edits use strict v2 `customization_get`,
`customization_initialize`, `customization_update` and `customization_original`
requests on the exact accepted Resume. Initialization seeds only an absent
group; later reads never upload stale local settings. Updates carry one field
and a unique operation UUID, with actor-bound original receipts. A busy refusal
occurs before sending and may yield to foreground work. A sent write is never
automatically resent after a lost reply; the retired connection cannot publish
late data, and a later Resume reads accepted state.

The retained one-second client monitor reads current presentation independently
of UI navigation. WPF applies it through guarded profile persistence and its
captured dispatcher, preserving local actor/action references. Both My Name
editors share this workflow. HA watches policy revisions while Users is open;
owned Library reads resolve names/accents from stored group references, including
aliases. A viewer's accent cannot recolor a resolved author's badge. Missing
legacy attribution stays unknown; presentation never invents actor provenance.

The first-run window is titled `VestaHome Setup`; it omits the former name-help
label. Startup and Customization both offer selectable examples labelled `simple`
and `realistic`, with Realistic selected by default. Each example shows a single
bit with the letter `V`. Simple uses flat faces without flap shading, seams
or hinges. Realistic retains the established rendering. Both preserve bit selection,
dead-bit indicators, special bits, logical messages and Black/White appearance.
The accepted preference updates existing and newly created WPF boards and bit
previews, including detached previews. Comparison examples keep their explicit
style. Choosing a preview preference does not satisfy the required name entry.
Preview changes use the same independent-field synchronization and guarded
persistence as Name/Accent; neither can discard the other's latest accepted value.
Shared validation cases are in `test-vectors/shared-customization-v1.json`.

### Current presentation

HA uses the fixed, uneditable display identity `VestaHome Assistant`, requires no
personal name and never prompts for one. Its profile read returns that identity;
personal-name saves are rejected. Stable authenticated actor references remain
private attribution evidence; a missing reference remains unknown and never
inherits the identity of the viewing administrator. Existing legacy profile data
is preserved for backup/compatibility, without exposing its names as editable UI.

Known authors use a filled primary-accent circle with a contrasting first letter;
unknown/unresolvable authors use a tinted accent circle containing `V`. WPF uses
orange; HA uses HA blue. The first text element, uppercased for display, represents
known names. Badges expose the complete resolved name as a tooltip/accessibility
label. Unknown observations never inherit the signed-in/current user's identity.
Unknown-author badges remain visible but have no author tooltip.

Saved, Deleted, History and Schedule share a two-line name/date metadata layout.
The circle spans both lines with 3px top/bottom margins and 15px to the text.
Existing History/Schedule device bits remain in their original columns. Category
and action columns retain their positions. Schedule recurrence/state gains 15px
spacing, followed by another 20px in the visual refinement; dates have a shared
10px left indentation. The common
selected-preview template retains board placement and places the author circle
10px to its right, bottom aligned. Only a single selection expands the preview.

Boards carousel and preview tooltips show the author circle and created date on
one line. Selected-preview badge tooltips use the same composition. Dates use
`MMMM d, yyyy` without a time; absent evidence is explicitly unavailable, never
fabricated. Restoring a saved item preserves its existing creation attribution rather than
stamping the restorer as its creator.

Paired WPF Rotation Browse, Saved and Deleted use the display name and accent
from the authorized Rotation record. An explicit deletion actor is shown with
the deletion date when the server supplies it. When only the creator annotation
is available, Deleted may display it with the creation date. Display annotations
carry no ownership or mutation authority and follow the scope of the verified
record across paging, preview completion and cache readback. The current verified
profile can update the creator display for the same ownership group without
changing the recorded deletion actor.

The main-window profile badge shares the board-selector row, inset 5px vertically
and from the right. Its tooltip is the full name; its context-menu `edit` opens
Application settings directly in name edit mode. This does not change selected
boards, credentials, current messages or action authority. Further badge placements
are not implicit in this shared component.

The profile edit context menu is half the ordinary menu width, with centered
text. Application controls below the profile use the Diagnostics active-log-label
indentation; all three numeric steppers share one label-column width. Quiet Hours,
AI Model Setup and Diagnostics have a divider immediately after their subtitles.

The owner requests WPF implementation/build first, before the HA counterpart,
and authorized desktop regression testing on 2026-10-27. Automated layout/input
checks support, but do not replace, the owner's visual acceptance.
The owner visually confirmed WPF author/name/badge and recent Application settings
work on 2026-10-27. Carousel captions cover the full card, including its board
preview and padding, with a 300ms initial delay and 10-second display duration.

An action stores a stable actor reference, not a captured display name. Renaming
the profile changes resolution of earlier references without rewriting content,
dates or credentials. Existing content with no actor remains unknown. Display
names never establish authentication, permission, pairing or synchronization
authority, and are not included in a board's `.vestahome` credential backup.

Windows allocates a random local actor ID on first successful name save and
retains it in settings schema 14 (optimized). Ordinary stale settings drafts
preserve the committed profile and references. Standalone target profile
changes and their board action stamps share the SQLite transaction.
Local Library action references belong to the Library snapshot and SQLite
transaction, alongside saves, edits, deletions/purges, publish History and active
schedule creation/edit metadata. A failed attribution write rolls back content
and generation too. The scoped Schedule writer records the initiating actor
and source author with the occurrence. A later Library save must not infer
Schedule authorship from a snapshot comparison. The Library decorator advances
its baseline only after persistence succeeds. Operational attribution does not enter the Windows settings file.

The private SQLite extension has `action_attribution` and a version-one
`attribution_state` marker. The fresh schema initializes both in one transaction.
Partial or unsupported stores fail closed. Stale editing generations cannot
discard committed keys. SQLite writes only new or changed references. Private
action metadata stays local. Shared content carries only its authorized fields.

HA retains stable authenticated administrator actor IDs, displayed as the fixed
product author. Browser profile reads return `VestaHome Assistant` from the
authenticated gateway without storage access. The gateway rejects saves and
submitted actor IDs. Fresh installations persist actor references through the
registered SQLite attribution participant. Earlier profile sidecar files are
preserved and refused by current content backup.
Library, Schedule and publication attribution use the registered private
`action-attribution.sqlite3` database with schema 2 (optimized). The content
owner attaches it before BEGIN and writes actor references before its existing
commit/fault/revocation seam. All participating databases must be regular disk
files in the same private directory, use DELETE journals and synchronous EXTRA.
WAL, memory databases, missing registered files, unsupported/corrupt schema and
exhausted budgets block the content commit; they never trigger reset or fallback.
HA names are uneditable; WPF names retain current-profile resolution. Actor IDs come
only from the admitted HA principal, never submitted payload fields.

Library operations retain original nonces plus record/revision references in
the same commit as content and receipt. Schedule events retain schedule ID plus
original request ID, with a separate immutable creator reference. Publications
use the actual History capture ID. Virtual Current, History and actor references
share one SQLite commit; physical acknowledged History and actor references
share their local commit. Replaying an existing receipt preserves its original
actor; a legacy receipt without attribution stays unknown. Prepare/read/lookup
do not create an author. Recycled schedule identities cannot inherit a removed
schedule's actor. Read recovery permits only guarded native hot-journal rollback.

Both schedulers carry the persisted creator into automatic publication, across
restart and name changes. An explicit Publish now is attributed to its current
requesting actor. Unknown automatic creators remain unknown; external board
observations never inherit a surrounding publication context. Actor context is
restored after each request, and captured immutable History records retain it
through detached persistence. Creator names resolve against the current profile.
Disconnected/replaced sessions receive no late private profile reply.

When connected VestaHome publishes through VestaHome Assistant, History retains
the original requesting VestaHome actor. Routing through Assistant does not make
Assistant the publisher. The authenticated connected session supplies the stable
actor; submitted display names or actor IDs cannot establish attribution. The
publisher may differ from the board's creator or saved-item author. Resolve the
publisher's current name and accent using linked-group customization, preserving
the stable reference through asynchronous capture and original-outcome lookup.
Missing provenance stays unknown. `connected-publication-v2.md` owns the routing
and admission contract. Repository Issues track implementation and validation.

This is not a complete audit trail: Windows retains the latest stamp per
action/subject; HA retains first ownership per original/revision. Windows bounds
its actor map to 10,000 records and HA allows 20,000. Both refuse further
attributed writes at capacity without evicting
evidence. HA's explicit offline retention protects native board receipts,
schedule creators and current content, history and recovery attribution. It may
remove metadata for retired scopes and redundant Board and Rotation placement,
category creation and Board ordering stamps in the current Library. An
operation stamp is eligible only after its nonce leaves the ordinary receipt
window, including pending reservations. An eligible record stamp must have a
canonical revision at or below a verified current revision or permanent-deletion
marker and must have no retained receipt reference. Unknown identities, future
revisions and unfamiliar subjects stay protected.

Removal requires an exact-key plan review, explicit confirmation and a complete
matching verified backup. A changed plan or archive or a failed SQL commit
removes nothing. Names and current historical references remain available.
Historical cleanup remains an offline operator action. It may retire canonical
publisher keys absent from the admitted History entries and retained import
originals. It may also retire known record display keys proven permanently gone
by a purge marker, within the marker's revision and outside retained Library,
merge and adoption references. Purge-operation stamps require a canonical
nonce outside the ordinary and adoption receipt windows. The review reports
separate counts for expired History and these additional Library purge keys.
An allowlisted canonical operation nonce in the current Library scope may
also be retired once neither ordinary nor adoption receipts or reservations
retain it and no content, History, scheduling, merge or adoption identity
matches it. The operation rule excludes record-revision subjects. Report
this group separately from permanent-purge keys.

HA also retires known
record-revision display stamps in the same transaction as permanent Board or
Rotation purge. The deletion marker, operation receipts and nonce stamps remain
available. Recoverable Deleted items retain authorship and Restore evidence.
Permanent Board History deletion and rollover retire publisher and saver stamps
for the exact removed entries in the History transaction. A fresh History entry
cannot inherit a stale display stamp for an evicted identity. Unknown stamps,
schedule attribution and native configuration attribution are outside these
lifecycle rules.

These commands retain caller admission,
revision and participant integrity checks, the mutation receipt and
original-outcome lookup. Category metadata updates leave record authorship
and Restore evidence intact. Combined Board and Rotation record edits retain
their existing attribution rules.

Windows reclaims display attribution in the SQLite transaction that permanently
removes a local Board, Rotation or Board History row, including publication
rollover. Both products and all local writers use the same rule. Only an actual
row removal nominates its canonical GUID. An absent ID, a category move, and a
move to recoverable Deleted never qualify. After the final content writes,
retain the subject if Saved, Deleted, History, Rotation sources or runs,
a Schedule occurrence or series, or a pending physical claim still uses it.
Only exact `save`, `save_content`, `edit`, `delete`, `purge`, `publish` and
`source_author` keys for a verified last removal qualify. Unknown keys, Schedule
creator and edit stamps, and board settings remain protected.

The transaction checks the 10,000-stamp Library budget after these removals.
An exhausted protected budget, cancellation or SQL failure rolls back the
whole change. A successful receipt retires those same keys from the editor.
Protected paired journals, captured merge/adoption evidence, retired identity
markers and original receipts remain independently readable. Recovery must
check the original even after History removal. The paired server alone owns
its stamps.

For existing orphans Windows exposes explicit maintenance-only
plan/archive/apply/restore methods on
the local SQLite record owner. Stop the application and open a fresh owner;
an owner with an editing baseline refuses maintenance. Ordinary startup, saves,
settings edits and timers never start a historical sweep. The current display profile
binds the plan. Native Board settings attribution stays in SQLite and outside
the Library maintenance scope.

Plans protect every Saved, recoverable Deleted and retained History identity,
current schedule identity, every schedule creator, and
unfamiliar action/subject. Only orphan GUID subjects of known Library actions
(save/edit/delete/purge/publish/edit_schedule) are eligible. The archive hash binds
store ID, generation, current profile, all Library actor stamps and eligible
keys. Changed generation/profile/references/stamps invalidate the plan. No age
cutoff or content deletion is implied, and a budget full of protected rows stays
full. Existing stale editing owners must reload after maintenance.

Archive creation exclusively reserves a new absolute local regular file, flushes
it to disk and verifies its exact canonical JSON bytes under schema 2 (optimized)
before apply. The archive contains the complete pre-removal Library actor map plus minimal display
profile evidence; never board layouts, settings credentials or endpoints. Reads
are bounded to 16 MiB; duplicate/unknown members, future versions, noncanonical
documents and changed fingerprints fail closed. Existing and partial archive
files are preserved, never overwritten or implicitly repaired. Path/reparse
guards and fixed failures keep private archive paths out of ordinary errors;
they do not protect against a privileged concurrent filesystem replacement.

Explicit apply holds the verified archive against writes and rechecks the plan
inside the Library transaction. Only eligible actor rows are removed; generation
advances atomically. A fault/cancellation before commit rolls back every removal.
After commit, a repeated old plan is stale, not an invitation to replay. Explicit
same-store restore requires a pinned archive hash and current generation, merges
only missing identical actor references and refuses conflicting stamps or budget
overflow. It never overwrites content, credentials or the current display profile;
renamed profiles still resolve historical references to their current names.
Repeating a completed restore is a no-op. These archives restore attribution only;
normal Library/settings backups remain necessary to restore content or settings.

HA native creation/reconfiguration captures the authenticated HTTP administrator
from HA's request context, never a submitted flow-context or form user ID. The
entry's server-owned options retain the original actor/action/operation receipt;
setup/reload projects it idempotently before board I/O. Reconfiguration first
projects the prior receipt and rechecks entry/flow/endpoint admission after the
await. Missing legacy/request actors stay unknown. The full editor captures its
admitted WebSocket principal into a version-two secret-free board-save journal;
old version-one journals remain readable without an invented author. Changed
native fields, appearance and preferred-board metadata project atomically into
the actor store before the journal completes. A failed projection leaves explicit
recovery with the original actor, even if another administrator finishes it.

HA has already removed a native entry when it invokes our removal hook. The hook
retains a bounded secret-free removal receipt before projecting deletion and
always attempts all-state schedule cleanup, including on attribution failure.
Startup retries retained removal metadata/cleanup only; it cannot publish, enable
or recreate a board. A later profile edit cannot reassign the original actor.
The native registry, our journal and SQLite cannot share a transaction. A crash
before the removal receipt is written, or failure of that first durable write,
can still leave an unattributed native deletion; neither is reported as a local
rollback. HA's own delayed entry persistence is not an fsync fence. Full-editor
completed receipts detect lost native writes and require explicit recovery.
Neither metadata nor physical History storage failure reclassifies a confirmed
native/device outcome as uncertain.
Physical hardware and local storage cannot share a transaction: ACK may precede
failed local History persistence. Preserve that distinction and never resend to
repair attribution. SQLite/crash guarantees assume the storage system honors
its sync operations; matching whole-installation rollback is a separate hold.

Normal application/configuration backups must retain the private profile,
settings and actor database/registration alongside content. Windows local
Library database/snapshot backups retain its actor dictionary. HA version-two
portable content bundles retain the actor database/registration, names/legacy
references and native removal receipts with the four content stores. All existing
databases hold simultaneous read snapshots through copy/sealing; file identities,
names and receipts are rechecked. Version-one bundles remain readable and absent
metadata stays absent. Restore stages a new directory, preserves actor IDs and
current-name resolution, creates no HA accounts and keeps restored schedules on
hold. It does not restore native entries, credentials, Areas or the separate
full-editor settings/journal; those require the normal whole-HA backup. Shared adoption
contracts do not transfer local actors or merge profiles. HA user IDs and
Windows actor IDs are not interchangeable. Preserve corrupt/future documents;
never reset automatically or log names/private data. Recovery tests use only
synthetic files, including abrupt child-process exits before/after SQL commit.

The attachment conditions follow SQLite's [ATTACH transaction guarantees](https://sqlite.org/lang_attach.html)
and [multi-file atomic commit](https://sqlite.org/atomiccommit.html#the_super_journal_file),
reviewed 2026-10-26. No new Vestaboard protocol behavior is introduced.

Native HA APIs were checked against the supported 2026.10.1
[request context](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/http.py)
and [entry lifecycle](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/config_entries.py)
on 2026-10-26. Offline tests cover the actual host bodies over synthetic adapters;
installed HA lifecycle acceptance remains separate.

The companion's focused native-lifecycle harness uses the actual pinned HA flow,
entry, user and registry owners with temporary product persistence and synthetic
provider/transport boundaries. Its fixed `run_ha_tests.py --native-attribution`
selection retains the normal Linux/dependency/warning/socket/no-skip admission.
Source/foundation validation does not establish that these HA cases ran. Serialized
entry receipts, reload and private-worker reopening are separate from a whole HA
process/configuration restart or real HTTP authentication/browser acceptance.
## Confirmed profile receipts

BACK-156 allows a paired client to retire its own exact profile receipt after
verified readback. A reserved, read-only `customization_original` probe using
`00000000-0000-4000-8000-000000000156` returns `retirement_version: 1`
on supporting Assistants. Older Assistants retain the original write flow.
Retirable writes use a version-seven operation ID and a required
`base_revision` that must match the current revision on first execution.
An exact retry while the receipt exists returns that receipt. After retirement,
the old base revision prevents that request from executing again.

`customization_retire` matches the current actor, operation, receipt revision
and fingerprint before removing the receipt. It leaves the accepted profile
intact. Repeated retirement after removal is a no-op. Unverified, uncertain and
legacy receipts stay retained. The 256-entry limit still applies to outstanding
receipts.

An original can be looked up by its exact operation identity after HA restarts
or a backup containing it is restored. Restore admission still requires review
and fresh approval. Retrying a retirement after a lost acknowledgement is
idempotent. A backup taken after retirement keeps the original absent and the
old write ineligible for replay.
