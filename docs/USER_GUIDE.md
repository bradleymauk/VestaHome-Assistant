# Everyday use

[Documentation home](README.md) · [Getting started](GETTING_STARTED.md)

Release preparation — these documented workflows still need acceptance on the
approved candidate. See compatibility, privacy, and support for their limits.

After installation and setup, select the virtual Playground if it is available.
Compose a draft and preview it before selecting a physical board. Preview is a
local visual check. Publishing to a selected board is a separate action.

## Compose, save, and find content

1. Select the intended board or Playground and check its connection status.
2. Build the message in Playground and preview the layout and transition.
3. Save it for reuse or open Library → Saved. Boards and Rotations have separate
   category lists. Use the pencil to change an item's name or category. Escape or
   deselecting the row cancels an unsaved edit.
4. Use **use in playground** for a board, or **use in editor** for a rotation.
   This loads the content for editing. Publish remains a separate decision.

In Saved, Shift extends selection as the list loads. Changing a category or
tab clears the previous selection. Review all affected records before a bulk
change. Use Deleted to recover eligible content. Permanent deletion requires
its own review.

To move Saved content, select boards or rotations and drag the selection to
a category in the corresponding expander. The **add category** control below
each category list opens the same naming dialog for an empty new category
or for dropped items. An existing name prevents submission. Check the
destination count after the move settles. If the app offers recovery,
review the original outcome before trying any remaining moves.

## Schedule and review

For a Rotation, load the intended saved content into its editor, inspect the
member order and timing, and review the selected target before starting or
scheduling it. Loading a definition does not itself authorize publication.

Choose the target and time before saving a scheduled publication. Schedule /
History shows upcoming items and recorded results. **view calendars** opens
the native Home Assistant Calendar. Edit VestaHome schedules through
VestaHome. Check the configured time zone and Quiet Hours before scheduling.
History reflects the application's result and cannot guarantee a physical
board displayed the message.

## Advanced editing and settings

Use Advanced when you want to work with the source formats offered by the
released editor. Preview and resolve validation errors before applying the
result to Playground. Overflow is an error; do not expect content to be silently
truncated. If the destination draft changed while you worked, review the current
draft rather than overwriting it without checking.

In Settings, verify the selected board before changing its connection,
appearance or monitoring preferences. Address/key changes use the supported
authenticated reconfiguration flow. Quiet Hours affect publication behavior;
check the configured policy when planning schedules. Activity recording controls
are separate from script/automation execution and permissions.

## Select, edit, and delete deliberately

Click a row to select it. Use the app's range/multi-selection controls for a
group, and check the highlighted rows before a bulk action. Scroll to continue
browsing the current list. Shift can extend the selection while more rows load;
selection does not carry into another category, tab, or separate page.

Use the pencil for a saved item's name/category edit. Enter submits the edit
when its Save action is available; Escape or deselecting that row cancels the
unsaved change. Double-clicking a Saved Board invokes **use in playground**;
double-clicking a Saved Rotation invokes **use in editor**, rather than editing
its metadata. Interactive fields/buttons retain their own actions.

In Saved, Deleted, Scheduled, and History, the Delete key follows the applicable
delete action when the list has focus and you have permission. It must not delete
a list item while you are typing in an input. Review the affected items and the
confirmation before submitting. Deleting History uses one review/confirmation,
not a second shared-deletion step. Removing History and permanently purging
saved content are different actions, with separate retention/recovery rules.

## Use Home Assistant workflows

VestaHome exposes native integration actions, events, status, and read-only
schedule calendars. Use the supported selectors and the current target rather
than copying internal identifiers from logs. An automation action and an Activity
record are different: recording preferences do not themselves authorize or stop
the underlying action. A missing Activity row is not proof that a publication
failed or that it is safe to repeat it.

For automation and calendar details, use the released native-feature guide
linked from the final documentation. Candidate examples should use virtual
targets and original demonstration content before any authorized hardware test.

## Reopen after a Home Assistant restart

While Home Assistant is still loading VestaHome, the workspace may show
**VestaHome Assistant is waiting to start**. Give HA time to finish. If the
workspace still shows the waiting screen, choose **Check again**. If it
continues to report a setup problem, use **Open logs** and look for
`VH-SETUP-FAILED`. Share the reference and approximate time through
the [support guide](../SUPPORT.md). Reopening the workspace does not
retry a publication or an uncertain write.

## Recover from an uncertain result

If the application offers **check original**, use it to inspect the operation
already sent. If the outcome is still uncertain, retain the recovery details.
Repeating the action can produce a second publication or mutation. After an
update failure, return to the documented known-good backup procedure in the
[installation guide](INSTALLATION.md). Share only reviewed and redacted
diagnostics via the channels in the [support guide](../SUPPORT.md).

This is preparation guidance. Final screenshots, tested hardware, and compatibility
versions require the approved beta candidate. Verify the guide on that exact
build before publishing it.

Use [troubleshooting](TROUBLESHOOTING.md) for failures and
[backup and recovery](BACKUP_RECOVERY.md) before installation changes.
