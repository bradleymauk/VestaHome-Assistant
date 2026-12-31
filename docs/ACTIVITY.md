# Home Assistant Activity and automation settings

Settings is 975 × 810 logical pixels, bounded by the desktop viewport. Its Home
Assistant page uses the Library's horizontal tab presentation: Scripts retains
the existing per-board attachment owner; Automation provides read-only event
instructions and direct-reference discovery; Activities selects future entries.
Enabled and Disabled automation states use distinct check-circle/minus-circle
glyphs, green/muted colors, accessible names and themed tooltips. Unavailable is
a separate help-circle state. Discovery never runs or edits an automation.

## Device Activity

The optional HA Logbook platform describes `vestahome_activity` events. They are
linked by native `device_id`, so physical boards and entity-free Playgrounds can
appear in device Activity. Recorder/Activity must be enabled and its normal
retention/exclusion settings still apply. Confirmed publication Activity is
queued with the outcome in `publication.sqlite3`. On startup the integration resumes
pending metadata handoffs with their existing IDs. It does not recreate
Activity from History rows or original lookups.
Device lookup uses the native config-entry-scoped identifier API, avoiding the
deprecated ambiguous cross-entry lookup. The full Activity panel expands device
and integration targets to entities. Each physical board and Playground now has
a read-only, nonpolling Activity sensor, with a stable config-entry-scoped unique
ID and a content-free Ready state. It is a native filter source, not a second
event store, activity counter, or board-content sensor. New Activity events carry
its actual enabled registry entity ID, including owner renames. Disabled or
missing sources do not prevent device-linked recording. Existing recorded events
are not rewritten: older device-only events remain visible on the device page
but cannot acquire an entity association retroactively. Source exclusions and
disabled entities still follow HA's native recording/filter rules.

When the native Playground entry is configured, Playground Assistant Note
has its own Activity device, filter sensor and recording preferences under that
entry. A confirmed new Note publication, scheduled occurrence or Rotation
outcome can record the same bounded metadata. Original lookups and duplicate
requests never add Activity. VestaHome History remains the durable frame record.

The event carries version 1, native device/config-entry identity and a closed
`kind`. Optional `source` is a closed manual/schedule/rotation/script label;
optional `reason` is a closed scheduling discriminator. Durable publication
Activity also carries an opaque `activity_id` and the captured `occurred_utc`.
It carries no board
content, private Library identifiers, author/computer identities, credentials,
exception text or local paths. Device names are resolved from HA's registry
when Activity is described. Unknown provenance stays unspecified.

Script-request Activity additionally permits a validated native script entity ID
and a bounded display-name snapshot captured immediately before the real service
invocation. This identifies the script actually requested, not a later replacement
attachment. Only script-request kinds carry these optional fields; board content,
service variables, registry/private Library IDs and exception text remain absent.
The native Logbook description exposes that entity as an entity reference, letting
HA show its ordinary clickable more-info subject without embedded HTML or URLs.
Each activity category supplies a distinct MDI icon; HA owns timeline colors.
The raw event uses the board Activity sensor for filtering; script descriptions
still expose the invoked script as their clickable subject. Native event contexts
remain unchanged, preserving cause details and retained traces. Successful rows
read `Board published` and `Script started after Publish: "<script name>".`;
the latter describes the accepted start request, not completion of the sequence.
Failure and uncertain outcomes retain distinct wording. Short descriptions reduce
clipping in native cause rows; HA owns that dialog's line wrapping and layout, so
the integration does not inject global styles or abbreviate owner script names.

Manual workspace publication borrows HA's authenticated websocket context. Script
publication bridges retain their actual service-call context. These are native
event contexts, not browser-supplied actor/context fields, and do not authorize a
publication. The existing publication automation payloads remain exactly unchanged.
Attached requests use a dedicated native child context linked to the publication,
so sibling automations do not gain the selected-script bridge's trusted context.
They briefly observe the real
script_started event for the exact invoked script and its matching context. Its
actual run context is used when observed, allowing native cause/trace navigation
where HA retained the run. Unrelated scripts/contexts never supply a trace. The
temporary listener is removed on success, failure, timeout or cancellation; these
best-effort metadata hooks cannot trigger execution, retry delivery or change an
outcome.

Both products share a limit of 256 pending context links. Each link belongs
to the exact captured event, including its target and original timestamp.
If the limit is exceeded, the oldest link expires. Closing the integration
releases all links. The durable queue still delivers the same event ID and
timestamp after eviction or restart, without borrowing another action's cause.
The service rechecks the original registry owner and recording preference
before each handoff. Removal, replacement or opt-out retires the pending row.

Logbook descriptors expose the actual event context ID for HA's native detail
chain and trace lookup. Script wording says request accepted/failed/uncertain,
never sequence completed. Older Activity records render with their existing
generic descriptions when the new optional metadata is absent.

Publication accepted means actual provider acknowledgement or durable Playground
commit, not physical animation completion. Confirmed rejection and uncertain
delivery retain different descriptions. Script accepted means HA's start action
returned, not that its sequence succeeded; execution details remain in HA traces.
Script failure, uncertainty and resource-limit skipping do not change the board
publication outcome. A failed publication Activity handoff can retry only its
metadata. The HA bus does not acknowledge Recorder commits. If the process
stops after the bus accepts an event and before SQLite records the handoff,
Recorder can receive the same `activity_id` again. Automations and attached
scripts do not replay. Offline export verification leaves pending deliveries
unchanged and emits no Activity.

Successful physical reads establish an in-memory observation baseline. First and
unchanged reads are quiet; acknowledgements seed readback suppression. Physical
verification reads do not become external-change entries. A later verified
difference is described as a detected change, without inventing its publisher or
original change time. Both Playgrounds use the same baseline and own-write
suppression on refresh. A successful local publication seeds the baseline
after commit. Inspecting Settings, reading an original outcome or requesting
cached state does not advance it. Each board starts with a fresh baseline
when its owner is created.
Observation recording never increases polling frequency or creates a permanent
subscription. Two consecutive failed physical reads after a successful baseline
emit one connection-lost entry; the next success emits one restored entry.
Single transient failures, startup baseline and shutdown do not emit transitions.
Only physical boards offer connection triggers. A Playground has no provider
connection to lose or restore.

Rotation lifecycle notifications follow admitted/settled run evidence. Reopening
a retained original does not emit another start or replay a publication. Member
publications are a separate preference, off by default. Schedule missed/skipped
notifications follow newly committed missed occurrences, including a Rotation
displaced in a winning Note Board transaction. Each miss targets its own device.
The Schedule preference controls Activity recording independently of the device
trigger. A busy or blocked attempt can emit a publication-blocked event while
the occurrence remains active. A retry, rollback or original lookup never
creates a skip. No target/device association is invented
for a removed board. Activity callbacks cannot change runtime settlement.

## Preferences and recovery

`vestahome/activity_settings` is administrator-only. Read returns version 1,
defaults and each configured board's exact preference baseline. Save supplies
the displayed entries, their baselines and complete boolean preferences. Unknown
keys/types, duplicate boards, stale baselines, foreign entries and lost authority
are rejected before any native update. Preferences live under the native config
entry's `activity_preferences` option; unrelated options are preserved.

All categories default on except `rotation_member`: publication, observation,
blocked, delivery_problem, script_requested, script_problem, rotation, schedule,
connection. Selecting all boards shows mixed checkboxes and changes only the
explicitly edited categories, preserving other per-board differences. Restore
defaults prepares a draft and Save commits it. Changes affect future VestaHome
Activity only; they never disable the three existing publication automation
events or remove existing Recorder history. There is no new receipt format.

HA native option updates are synchronous after a complete baseline preflight.
An exceptional partial save or lost response is unconfirmed: the frontend stops
saving and requires an explicit fresh read of actual options, never replays the
save. Reply deadlines, page/connection/user/generation checks retire late data.

## Automation discovery

The three existing metadata-only automation event contracts are unchanged:
`vestahome_published`, `vestahome_publish_failed`, `vestahome_publish_blocked`.
The Automation tab documents the accepted-versus-settled distinction and an
entry_id-filtered trigger example. It reads HA's `automation/config` for up to
512 visible automation entities, at most four requests concurrently, with
eight-second reply deadlines and a fifteen-second admission budget. These reads
occur only on opening/refreshing Automation, never during board rendering.

Only enabled, literal direct event-trigger declarations count as matches. Nested
trigger groups and legacy trigger/platform keys are recognized. Disabled
automation entities remain visible with Disabled glyphs. Blueprint/dynamic
references and unreadable configurations mark the results incomplete; empty
results are not proof that nothing indirectly uses VestaHome. Actions that merely
fire an event do not count as subscriptions. Configuration documents are neither
persisted nor logged; only name, native entity identity, matched event names and
current enabled state reach the table. Leaving the page retires pending results.

Official API evidence reviewed 2026-11-24:
[Activity](https://www.home-assistant.io/integrations/logbook/),
[Logbook platform registration](https://github.com/home-assistant/core/blob/dev/homeassistant/components/logbook/__init__.py),
[device filtering](https://github.com/home-assistant/core/blob/dev/homeassistant/components/logbook/helpers.py),
[automation config reads](https://github.com/home-assistant/frontend/blob/dev/src/data/automation.ts).
