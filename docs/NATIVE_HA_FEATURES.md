# Native Home Assistant features

BACK-139/142/143/121, HA-003. The parent specification
`spec/home-assistant-native-features.md` owns behavior; the parent TODO owns scope
and acceptance state. This guide describes the implemented adapters, not proof
that they are installed on your HA instance.

The parent `docs/requirements/native-home-assistant.md` maps each selected
requirement to implementation and required evidence. BACK-139 owns the current
remaining native/deployment checklist. Historical BACK-142/143 completion applies
to their earlier event/device scope, not to this additional adapter packet.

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
refresh every five minutes, up to 512 labels of each kind. An exact ID can also be
entered; execution always reads and authorizes the current record. Refresh the HA
action form if newly saved content has not appeared yet.

Quiet Hours and conflicting rotation review remain in VestaHome; the action
cannot approve those silently. Stop does not stop another publisher's rotation,
cancel already dispatched hardware animation or acknowledge uncertain delivery.
An already-terminal Assistant rotation reports idle and does not rewrite the
original or emit another interruption. The same fresh permission and ownership
checks still apply. An uncertain run stays uncertain until its original is
reviewed through the existing recovery workflow.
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
      config_entry_id: YOUR_BOARD_CONFIG_ENTRY_ID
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
traces; VestaHome does not maintain a second trace database.

## Visual triggers

Add a device trigger, choose the board/Playground and then choose Board published,
Publication blocked/rejected, External board change detected, Scheduled publication
missed/skipped, rotation start/completion/interruption or connection lost/restored.
Existing publication events retain their exact v1 contract. Other native triggers
use metadata-only events. Activities checkboxes control recording, not automation
event delivery. Unknown publication delivery is never reported as a failed event.

## Native status

Each target has availability, last successful observation/publication, rotation
state and next scheduled publication sensors. No message content or private
Library names are recorded in their attributes. Physical availability means the
latest verified read succeeded; it does not promise continuous reachability.
Playground status refers to the local virtual coordinator. Last publication is
unknown after load until a verified publication notification is received.

Status and calendar current-event metadata share one per-entry coordinator,
refreshing retained schedule/rotation metadata at most once per minute on its
normal timer. They do not add physical-board reads. Board push notifications do
not reset that timer or mark failed schedule reads successful. Rotation status
reads the admitted active-status scalar without loading its member definitions.

## Calendar

Each board/Playground creates its own read-only Publication schedule calendar.
VestaHome Settings → Home Assistant → Calendars explains the projection and
links directly to Home Assistant's Calendar view.
Enable it in HA's Calendar view alongside your other calendars. Existing Google,
Outlook and other calendars receive no writes. Create/edit schedules in VestaHome.

Public and private queued schedules appear as one-minute publication markers.
The minute marks the scheduled time. The description shows the target board and
adds **Scheduled by** when the recorded creator has a known display name.
Daily and weekly events show **Repeats**. Public events show **Publication type**
as Board or Rotation. Private entries keep a generic title and omit the
publication type and scheduled content. Anyone with access
to the native calendar entry can see the displayed scheduler. Open Schedule in
VestaHome to manage a scheduled item. Claimed, missed and uncertain work is
omitted. Recurrence follows the scheduler's timezone rules,
including spring gaps and the first fall fold. Queries are limited to 366 days
and 40,000 occurrences and fail explicitly instead of truncating.

## Verification boundary

`tests/test_native_ha_features.py` uses fake HA boundaries and disposable stores,
including real publication permits, virtual commit, rotation originals and stop
precommit rollback. `tests_ha/test_native_features.py` additionally exercises actual
HA registration and device-trigger attachment in the isolated Linux lane. Those
native tests cannot run in the Windows foundation environment. Neither lane
claims installed deployment, browser acceptance or physical hardware testing.
