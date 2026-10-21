# Dated History-management comparison — 2026-10-18

Source-only review: WPF 1671875, HA 46698dd. TODO.md owns current priority and
acceptance status. This does not execute either app, install HA or change data.

The deletion/row/selection implementation gaps below were subsequently addressed.
Use [the 2026-10-19 audit](2026-10-19-desktop-parity-audit.md) for current remaining
presentation and intentional History-capture differences, and TODO.md for evidence.

## Existing common behavior

Both use a working History retention of thirty entries, newest first, distinct
from board-edit Undo and user Saved/Deleted records. HA has source/local-date
labels, bounded metadata lists, point-read preview and explicit undoable use in
playground. Transfer closes the workflow and returns editor focus without Publish.
Actual installed HA/auth/browser acceptance of this code is still required.

## Remaining differences, in implementation order

| Priority | WPF reference | HA difference / proposed next boundary |
| --- | --- | --- |
| 1 | A row Delete action and confirmed bulk deletion for extended selection. | History wire supports only list/get/confirmed initialize; no delete command or selection set. Add exact selected-ID deletion with store/revision/session fences, cancel-first confirmation and explicit reconciliation of uncertain replies. Do not silently delete a newer list, clear all records or mutate Current/Saved. |
| 2 | Library-style rows show a rendered initial bit, name/date and compact inline Delete/use in playground actions. | Plain text option buttons and a separate transfer footer. Reuse existing list/action styling and metadata-derived initial badge without prefetching board payloads. Single selection exposes row actions; multiple selection hides individual actions and exposes the confirmed bulk action. |
| 3 | Extended ListBox selection and selected-count/bulk-action state. | Single selected entry only; arrows point-read one preview. Add Ctrl/Shift selection, explicit lead preview and coherent selection/focus after mutation, using the same bounded thirty-record scope. Do not add collection-wide paging or background queries merely for this size. |

WPF source/test evidence:

- PlaygroundViewModel.cs: DeleteHistoryItem, DeleteSelectedManageItems,
  ConfirmManageItemsDeletion, DeleteHistoryItems and ShowHistoryItemActions.
- ManageView.xaml: HistoryItemTemplate, compact row actions, HistoryList
  SelectionMode=Extended and selected-count footer.
- PlaygroundViewModelTests.HistoryAndDeletedSupportInlineAndConfirmedBulkDeletion.

HA source evidence:

- history_wire.py: list/get/initialize-only admission; no append/delete from browser.
- history_repository.py: bounded newest-first operational collection.
- frontend/history-panel.js: single-selection metadata buttons, point preview,
  footer transfer, epoch/store/revision/draft/target-session fences.

## Intentional differences, not permission to expand scope

WPF can record externally observed physical-board changes as separately labelled
History (BoardSessionViewModel.CompletePollingSuccess and
PlaygroundViewModel.RecordObservedMessage). HA's approved collection is confirmed
Publish History only. HISTORY_DESIGN.md explicitly excludes passive observations,
failed/uncertain sends and preview from successful Publish records. Preserve that
boundary; adding observed-history capture requires a separate product decision.

WPF filters displayed History by active device family. Current HA supports the
6 x 22 Flagship shape only and shows its thirty entries across configured physical
and virtual targets. Do not add Note/Array support or change retention/filtering
policy as incidental History UX work.

WPF schedules share a Manage surface with History. HA real scheduling remains
separate unimplemented work; do not make a fake schedule tab imply execution or
fold schedule ownership into History merely to reproduce window structure.

No History deletion implementation or destructive test against live data was
performed. The next offline code slice should cover deletion admission/replay,
cancel/confirm selection and presentation tests before any installed test.
