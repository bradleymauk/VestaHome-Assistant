import {UI_LABELS as SHARED_UI_LABELS} from './shared-labels.js';
// Reviewed against the owner's AppText.Playground.cs edits on 2026-10-26.
// Local presentation copy only: the authenticated imported snapshot is unchanged.
export const ROTATION_LABELS=Object.freeze({
  RotationScheduleTitle:'Schedule rotation',
  ShowDeletedRotations:'show deleted rotations',
  RestoreRotation:'restore rotation',
  PurgeRotation:'delete permanently',
  RotationCategoryName:'Category name',
  RotationCategoryParent:'Parent rotation category',
  SaveRotationCategory:'save category',
  RemoveRotationCategory:'remove category',
  RotationSchedulePreview:'Captured rotation',
  RotationHistoryPublished:'Published rotation',
  RotationLimit:'A rotation supports up to 120 boards and 240 KiB of captured content. Remove boards to continue.',
});
export const BOARD_LABELS=Object.freeze({
  EditLibraryBoard:'edit board',
  SaveMessageRenameCollision:'This name is already used by another saved board',
  ProtectedLibraryBoardName:'This built-in board name is protected, including while deleted',
  LibraryCategoryNameExists:'That category already exists',
  DeleteHistoryConfirmationTitle:'Delete history?',
  DeleteHistoryConfirmationHelp:'This permanently removes the selected publishes from history',
  SettingsVestaboards:'Vestaboards',
  SettingsDescription:'Manage your Vestaboards and application preferences.',
  OverwriteRecoveryHelp:'The previous contents will be kept in Deleted\nThe existing category and position will stay unchanged.',
  GraphicDensityTooltip:'Adjust how many board positions the board fills.',
  LibraryCategoryEdit:'edit',
  GraphicColorField:'Color Field',
  DeleteTitleCase:'delete',
  LibraryGraphicsTab:'Boards',
  PreviousGraphics:'Previous boards',
  NextGraphics:'Next boards',
  ApplyGraphicTooltip:'Select a board to load it into the playground.',
  DeleteGraphicTooltip:'Move this board to Deleted.',
  RestoreOriginalHeading:'Restore bundled original?',
  RestoreOriginalAction:'restore original',
  RestoreSelectedBoardsHeading:'Restore deleted boards?',
  RestoreSelectedBoardsHelp:'Restore the selected boards in one action. Bundled originals return with their bundled names. Active replacements stay in Saved as name - revised, with a sequence number if needed; their contents, category and position are unchanged. Selected saved boards are restored after originals, with unused names. Newer boards are never overwritten. Already-deleted replacements stay in Deleted unless selected.',
  RestoreOriginalHelp:'Restore the bundled original with its bundled name. Any active saved replacement stays in Saved as name - revised, with a sequence number if needed. Its contents, category and position are unchanged. Already-deleted replacements stay in Deleted.',
  ScheduleEmpty:'No boards are scheduled.',
  DeleteSavedMessages:'Delete saved boards',
  DeleteSavedMessagesConfirmationTitle:'Delete saved boards?',
  DeleteManageItems:'Delete selected boards',
  DeleteManageItemsConfirmationTitle:'Delete permanently?',
  OverwriteExistingBoardHeading:'Overwrite existing board',
  Overwrite:'overwrite',
  SaveMessageNameExists:'A saved board with this name already exists',
  PermanentlyDeleteItem:'Permanently delete board',
  NoTemplatesAvailable:'no templates are available',
  NoGraphicsAvailable:'no boards are available in this category',
  NoHistoryMessages:'no board publishes yet',
  NoSavedMessages:'no saved boards',
  NoDeletedItems:'no deleted boards',
});

export function savedBoardDeletePrompt(count) { return `Move the ${count} selected saved boards to Deleted?`; }

export const UI_LABELS=Object.freeze({...SHARED_UI_LABELS,...BOARD_LABELS});

export function permanentBoardDeletePrompt(count) {
  return `Delete the ${count} selected board${count===1?'':'s'}?`;
}
