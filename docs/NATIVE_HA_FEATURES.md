# Native Home Assistant features

BACK-139/142/143/121, HA-003. The parent specification
`spec/home-assistant-native-features.md` owns behavior. Repository Issues track scope
and acceptance state. This guide describes the implemented adapters, not proof
that they are installed on your HA instance.

The parent `docs/requirements/native-home-assistant.md` maps each selected
requirement to implementation and required evidence. BACK-139 owns the current
remaining native/deployment checklist. Historical BACK-142/143 completion applies
to their earlier event/device scope, not to this additional adapter packet.

## Set up a board

In Settings → Devices & services, add VestaHome Assistant and select Flagship
or Note. A physical board needs an enabled Vestaboard Local API, its address
and its Local API key. Setup verifies a read before saving. Playground targets
use local virtual boards and require no hardware. Setup does not use the
Vestaboard Cloud API. Use the desktop VestaHome panel to author and edit Boards,
Rotations and schedules.

To change a physical board's address or key, use Reconfigure on its integration
entry. If a board disappears, check its Local API and address before editing or
removing the entry. A missed poll keeps the device entry and marks availability
unverified. Remove an entry from Devices & services when retiring a board, and
make a [Content Backup](CONTENT_BACKUP.md) first if you need to retain its
schedules. For boards that change addresses, see Vestaboard's [networking
guide](https://docs.vestaboard.com/docs/local-api/networking/).

The documented mDNS names can reflect connection order. An automatic address
change would require a stable manufacturer identifier from discovery that can
be matched to the configured board. Native setup uses a verified Local API
connection and explicit Reconfigure when the endpoint changes.

## Diagnostics and storage recovery

Download diagnostics from the VestaHome integration entry in Home Assistant.
The report shows whether the board runtime loaded, whether its last update
succeeded, and whether the shared Library and History passed admission. It omits
board content, names, identifiers, credentials and storage paths.

If Settings → System → Repairs reports that VestaHome could not open the
Library, inspect the VestaHome log for the admission reason. Preserve
the current files and follow [Content Backup](CONTENT_BACKUP.md). Restart Home Assistant after correcting
the storage problem. Successful admission clears the Repair. A temporary busy
response leaves a pending Repair in place.

If Repairs instead reports unreadable connected Library permissions, preserve
the Library and permission files. Use a verified backup from the same
installation. Follow the coordinated restore and restart in
[Content Backup](CONTENT_BACKUP.md) so the Library and its permissions are
verified together.

## Actions

In HA's automation editor, add an action and search for VestaHome:

| Action | Choose | Behavior |
| --- | --- | --- |
| Publish saved board | Board and public saved content | Uses current saved content and the existing publication permit/publisher. |
| Start saved rotation | Board and public saved rotation | Requires the existing occurrence/source minimum. A start result is not completion. |
| Stop rotation | Board | Stops future members of Assistant-owned execution; leaves the display and retained originals intact. |
| Refresh board | Board | Reads through the current coordinator; does not publish. |

Native HA actions require an active HA administrator or an internal HA automation/
script. They run as Assistant/controller, not as a linked computer. They reject
extra actor/role/approval data. Saved choices contain public records only and
refresh every five minutes, up to 512 labels per product and item type. An exact ID can also be
entered; execution always reads and authorizes the current record. Refresh the HA
action form if newly saved content has not appeared yet. Saved Board and Rotation choices
include public Flagship and Note records when the Library supports both products.
Select a device to address Playground Assistant or Playground Assistant Note
independently. They share one configuration entry. An existing automation that
supplies only `config_entry_id` addresses its primary board. Use one selector
per call. Refresh reads the selected device and Stop checks its own active run.
The saved content must match the selected board’s product. When shared execution
is required, both products must have a verified shared target and available owner.

Quiet Hours and conflicting rotation review remain in VestaHome; the action
cannot approve those silently. Stop does not stop another publisher's rotation,
cancel already dispatched hardware animation or acknowledge uncertain delivery.
An already-terminal Assistant rotation reports idle and does not rewrite the
original or emit another interruption. The same fresh permission and ownership
checks still apply. An uncertain run stays uncertain until its original is
reviewed through the existing recovery workflow. When a Start reply is lost, an
original with a recorded slot acknowledgement confirms that the run started.
The action does not resend.
If a Stop reply is lost or authority changes after its commit claim, its result
stays uncertain; a late refusal cannot prove rollback. Inspect the retained
original in VestaHome instead of automatically retrying. Cancellation drains the
admitted worker before releasing target ownership and can still leave a committed
Stop; it does not undo or acknowledge the original.
The existing selected-script publish bridge and action-origin suppression remain.
An attached publish script can publish another saved board without starting more
attached scripts. It cannot start a rotation through this causal chain, since its
later members could otherwise restart that script. Independent HA automations
can still start rotations normally.

For a response, use HA's response variable:

```yaml
actions:
  - action: vestahome.publish_saved_board
    data:
      device_id: YOUR_BOARD_DEVICE_ID
      saved_board_id: YOUR_PUBLIC_SAVED_BOARD_ID
    response_variable: publication
  - condition: template
    value_template: "{{ publication.outcome == 'published' }}"
```

The result contains `outcome`, `operation_id` and `retry_safe`. Publication also
states that physical animation completion has not been established. Outcomes are
published/started, blocked, failed or uncertain; refresh and stop additionally use
refreshed/stopped/idle. A definitive failure needs a verified rejection. A timeout,
missing original or unreadable result stays uncertain. A lost execute reply causes
one original lookup, never another execute. Never build an automatic publication
retry around an uncertain result. If response capture is omitted, unsuccessful
or uncertain calls raise a concise HA error instead of pretending success.

Open the calling automation/script's native HA trace to inspect the action and
response variable. Native context links continue into Activity and attached-script
traces when available. [Activity recovery](ACTIVITY.md) retains the event identity
across restarts. Original automation links are best effort and stay in memory.

## Visual triggers

Add a device trigger, choose the board/Playground and then choose Board published,
Publication blocked/rejected, External board change detected, Scheduled publication
missed/skipped or rotation start/completion/interruption.
Physical boards also offer connection lost and connection restored. Playgrounds
use local storage and have no network connection to monitor.
Each Playground device has independent triggers. An authorized Current refresh
can detect a changed frame on either Playground. The initial observation, a
repeat of the same frame and readback of its own publication stay quiet. Virtual Note uses
`vestahome_board_event` with the owning configuration entry, logical device
and event kind. Existing entry-based publication events still identify the
primary board. Startup, original lookup and delivery of queued Activity do
not replay triggers. Activity preferences control recording only. Unknown
publication delivery is never reported as a failed event.

## Native status

Each target has availability, last successful observation/publication, rotation
state and next scheduled publication sensors. No message content or private
Library names are recorded in their attributes. Physical availability means the
latest verified read succeeded; it does not promise continuous reachability.
Playground status refers to the local virtual coordinator. Both virtual
products use the timestamp of their latest confirmed frame transaction.
Periodic metadata refreshes and restarts retain that timestamp. Earlier Note
state without a recorded timestamp reports an unknown observation time until
the first new publication.

Physical boards poll every 30 minutes by default. The supported interval is
5–180 minutes. Use the Refresh button to request a read immediately. Virtual
Playgrounds update when local Current is committed and do not poll a board.

Status and calendar current-event metadata share one per-entry coordinator,
refreshing retained schedule/rotation metadata at most once per minute on its
normal timer. They do not add physical-board reads. Board push notifications do
not reset that timer or mark failed schedule reads successful. Rotation status
reads the admitted active-status scalar without loading its member definitions.

After a successful check, **None active** means the board has no active
Rotation. **None scheduled** means there is no upcoming public publication
for that board. Otherwise, Next scheduled publication shows the due time in
Home Assistant's local time zone. A failed check can still show Unavailable.

Playground setup can register the publication database before an administrator
enables shared scheduling. During this interval, native calendars and status
may report an empty schedule only when the validated ledger has no occurrences
or receipts for either product. An empty page for one target is insufficient.
A different collection or an unbound ledger with existing records still fails
closed. A native read never enables scheduling or transfers ownership.

For time-based automations, use the **Next scheduled publication time**
diagnostic. It retains the original timestamp entity and is hidden by default
on new devices. If visible, its value is Unknown when there is no timestamp.

Playground Assistant Flagship and Note have independent script selections in
VestaHome Settings. A committed Note publication uses the same action runner.
Reading Current or checking a retained receipt never starts a script.

## Calendar

Each physical and virtual board has its own read-only calendar. Its name is
the board name alone. The two virtual devices start as **Playground Assistant**
and **Playground Assistant Note**. Each combines its Board and Rotation
schedules and uses the same private-event redaction.

Renaming a device in Home Assistant updates its calendar, event descriptions
and VestaHome board selectors. A user-assigned device name takes precedence
over the primary service or board title. The virtual Note has its own device
name even though it shares the Playground configuration entry. Clearing a
device name override restores that device's default. Renaming leaves device,
calendar and schedule identities and room assignments intact. An explicit
calendar entity name set in Home Assistant remains a user override.

Both virtual Playground targets use the native service device type and keep
their existing device and entity identities. Both expose readiness, last
observation, last confirmed publication, Rotation status, and next publication.
The Note reads its own state and never queries the Flagship coordinator for its
observations or publication timestamps.
VestaHome Settings → Home Assistant → Calendars explains the projection and
links directly to Home Assistant's Calendar view.
Enable it in HA's Calendar view alongside your other calendars. Existing Google,
Outlook and other calendars receive no writes. Create/edit schedules in VestaHome.
Hiding a board in VestaHome also hides its calendar in HA and suppresses its
events. Showing the board restores the calendar unless it was manually hidden
in HA. Paused publications still require an explicit Resume in VestaHome.

### Calendar status

| Label | Meaning |
| --- | --- |
| None scheduled | No upcoming public publication or active public marker |
| Scheduled | At least one public publication is due later |
| In progress | A public one-minute marker is active or a Rotation is running |
| Paused | All remaining public schedules are paused |
| Hidden | VestaHome has hidden this board and suppressed its calendar events |
| Unavailable | The schedule or its current authority could not be verified |

These labels apply to Note and Flagship, physical and virtual. The next
publication sensor can still show a future time during an active Rotation.
Home Assistant uses the native calendar values `on` and `off` for the event
window. For example, a 9 AM marker can be Scheduled at 8:30 with value `off`.
A running Rotation does not create an event or keep that value `on`.
Automations can inspect the calendar's `schedule_status` attribute for
`none_scheduled`, `scheduled`, `in_progress`, `paused` or `hidden`.
Check availability first. Use publication History to verify delivery.

Public and private queued schedules appear as one-minute publication markers.
The minute marks the scheduled time. The description shows the target board and
adds **Scheduled by** when the recorded creator has a known display name.
Daily and weekly events show **Repeats**. Public events show **Publication type**
as Board or Rotation. Private entries keep a generic title and omit the
publication type, scheduler identity and scheduled content. Open Schedule in
VestaHome to manage a scheduled item. Claimed, missed and uncertain work is
omitted. Recurrence follows the scheduler's timezone rules,
including spring gaps and the first fall fold. Queries are limited to 366 days
and 40,000 occurrences and fail explicitly instead of truncating.

## Verification boundary

`tests/test_native_ha_features.py` uses fake HA boundaries and disposable stores,
including real publication permits, virtual commit, rotation originals and stop
precommit rollback. `tests/ha/test_native_features.py` additionally exercises actual
HA registration and device-trigger attachment in the isolated Linux lane. Those
native tests cannot run in the Windows foundation environment. Neither lane
claims installed deployment, browser acceptance or physical hardware testing.
