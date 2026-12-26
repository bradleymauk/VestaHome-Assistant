# Home Assistant scheduling

## Explicit connected integration

`LibraryHost` composes `ConnectedScheduleHost` with the retained worker and
registered publication database. The parent repository's
`spec/connected-scheduling-v2.md` owns the cross-platform behavior. Strict v2
requests include collection and derive authority from the trusted actor. Group
ownership, private placeholders, actor-bound originals, Admin/HA confirmation for
blocked Quiet Hours, durable definition approval and blind reauthorization are
stored with the existing ledger. Role/settings/binding changes fence dispatch.
Revoked creators remain held until explicit reauthorization; uncertain claims
never automatically replay. Coherent backup validates schedule authority/settings
participants. A sealed export cannot activate schedules. After a normal restart,
hidden-target pauses still require explicit Resume. The restored-copy approval
hold on an HA host backup belongs to computer access.

HA-003 covers native HA scheduling under VestaHome's `spec/scheduling.md`.
Repository Issues track delivery and acceptance.

## Calendar navigation

The Schedule/History header has a far-right `view calendars` link in both panels.
It opens HA's `/calendar` page in a separate tab with `noopener noreferrer`,
leaving managed drafts, selection, pending confirmations and original-only
receipt recovery intact. It sits outside the two-tab ARIA tablist; it neither
changes the active panel nor grants authorization or executes a schedule.
The caption is imported from WPF's pinned AppText through the contract importer.

## Product behavior

The workspace schedule command captures the complete current Playground board,
transition settings and target. Saving a future Date and time / Repeat draft
creates a durable job, never a publication. Management offers Edit, Publish and
confirmed Delete. Edit changes only target/time/recurrence; it preserves the
captured message/settings and identity. Cancel/Escape/close discard drafts.
Exact active-target/time conflicts fail without modifying either entry.

Each definition records HA's configured IANA time zone and a local wall-clock
minute. Daily/weekly recurrence preserves that clock. Editing deliberately adopts
the currently displayed HA zone; changing HA's zone alone never shifts stored
definitions. Spring gaps become Missed; a fall fold uses its first instant once.
The domain tests use an inert fictional TZif fixture, not guessed real-zone rules.
HA supplies its existing time-zone database; no developer dependency is added.

Startup overdue work and work more than one minute late are missed, not replayed.
A recurring series keeps its stable identity and advances to a future occurrence;
separately identified missed occurrences link to that series. Catch-up computes
only its latest hundred occurrences, without a years-long loop. Limits match the
WPF operational policy: 100 active jobs and 100 most-recent missed/uncertain rows.
These limits do not apply to Library Saved/Deleted content.

Recurrence stops at the end of the representable calendar; it never wraps or
leaves an occurrence permanently claimed because a later date cannot be formed.
If the final occurrence was published, normal successful completion removes the
job. A failed/interrupted/uncertain terminal occurrence remains a one-time
Missed/Uncertain record for explicit review or deletion, with the original
delivery outcome and manual receipt preserved. The last valid daily/weekly
occurrence before that boundary is still scheduled normally.

Quiet hours default off. Seven weekday periods use inclusive start/exclusive end,
including overnight periods owned by their starting weekday. The defaults match
WPF. Playground is exempt. Physical scheduled publications check intended and
actual time, again inside provider-operation admission. Ordinary manual Publish
uses the same policy. A blocked manual action does not consume its future job;
the user may explicitly approve one publication, never a remembered preference.

An automatic execution claims the exact revision durably before calling the
existing coordinator. Claimed jobs cannot be edited/deleted. The coordinator
remains the only transport/Current/History owner. There is no second send path,
implicit resend, cross-board failover or claim of exactly-once physical delivery.
Manual schedule publication additionally rechecks the requesting connection's
lease, current administrator identity, domain owner and scheduler identity at
the final dispatch admission point. Loss of authority before dispatch records a
blocked original receipt without consuming the future schedule or allowing a
replay. Automatic durable execution has no browser-connection dependency.
Interrupted claims become Delivery uncertain on the next admission/restart.
Uncertain physical outcomes require explicit review and Publish; automatic retry
is intentionally absent in standalone mode. Future shared-mode retry budgets
remain governed by the separate shared-scheduling design, not enabled here.

## Storage and request ownership

Schedule rows live in the registered `publication.sqlite3` database. Schedule keeps
a distinct logical UUID in a registration row, bound to its integrity-digested
state. Explicit Enable scheduling creates both Schedule rows in one transaction.
Missing or inconsistent Schedule state in an initialized ledger stops admission.
Reads start read-only. Only a guarded SQLite READONLY_ROLLBACK permits existing-
file native journal recovery; the application never deletes a journal or repairs
content. DELETE journal / synchronous EXTRA commits claims, changes and original
request receipts together. This digest detects corruption, not a malicious local
administrator able to rewrite both data and digest.

The registration and bounded state manifest bind separate
`schedule_definitions`, `schedule_occurrences` and `schedule_originals` rows.
Admission checks the publication registration and Schedule identity. Scoped
reads verify the selected rows without retrieving all definitions or receipts.
Full validation covers the complete ledger for backup. A failed transaction
cannot authorize provider dispatch or enter a verified content backup.

The administrator-only `vestahome/schedules` command decodes the native request
once for routing. The Schedule codec allows at most 256 KiB of UTF-8 JSON,
including the wrapper for an original lookup. A Rotation still has its own
120-entry and 240 KiB definition limits. Each route validates its closed shape.
Direct Schedule admission, creator attribution and the retained Library worker
use the same validated request. The worker owns SQL and checks the definition
again at the write boundary. The connection lease, administrator, owner and
target checks remain in force through commit. There is no executor per job.
Lists contain metadata only; edit fetches one displayed-generation payload.
Schedule creation stores the original actor in SQLite with the definition.
Automatic publication resolves that creator after reopen. Manual publication
uses the admitted publisher for the manual action. An absent creator stays
unknown.

Mutations bind store/generation and a UUID/fingerprint. The newest 256 receipts
support explicit checking of the original operation, not a new retry token.
Manual Publish receipts additionally retain Pending/Published/Blocked/Uncertain
outcomes. Rechecking the original never sends again. Expired/stale receipts fail
closed; inspecting Current/History and creating a separately reviewed action is
not automatic reconciliation of the old operation.

One domain-owned background executor ticks every 15 seconds. It is registered
with HA's background-task API and drained before the Library worker closes.
Late/quiet/target/owner conditions are rechecked immediately before dispatch.
HA's task ownership choice follows its [official job guidance](https://developers.home-assistant.io/blog/2024/03/13/deprecate_add_run_job/)
(reviewed 2026-10-19). Cancelled callers do not cancel SQL. Interrupted dispatch
retains its claim and cannot silently become eligible for a fresh send.

## Evidence boundaries

The isolated local review mounts the actual SchedulePanel, codecs, storage,
executor and publication/History owners. Only its host/provider/clock wake is
synthetic: requests drive the review clock; nothing runs unattended or contacts
hardware. The installed executor uses its real HA-owned timer. Browser reload
retains fixture data; stopping that review server discards only its temporary root.

Offline tests cover CRUD/conflicts, original receipts, corruption/reopen, abrupt
process exits, claims, recurrence/gaps/folds, quiet boundaries, lateness, blocked
manual actions and no uncertain replay. Auth/runtime tests are authored for the
isolated Linux HA lane; execution remains a separate gate. No installed HA,
physical board or live restart/upgrade acceptance is implied.
[Content Backup](CONTENT_BACKUP.md) documents the coherent export. An ordinary
restart opens the same registered Schedule store. It settles interrupted claims
as uncertain and leaves hidden-target pauses in place for explicit Resume.
