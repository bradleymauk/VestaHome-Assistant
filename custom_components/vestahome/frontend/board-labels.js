// Reviewed against the owner's AppText.Playground.cs edits on 2026-10-22.
// Local presentation copy only: the authenticated imported snapshot is unchanged.
export const BOARD_LABELS=Object.freeze({
  ScheduleEmpty:'No boards are scheduled.',
  DeleteSavedMessages:'Delete saved boards',
  DeleteSavedMessagesConfirmationTitle:'Delete saved boards?',
  DeleteManageItems:'Delete selected boards',
  DeleteManageItemsConfirmationTitle:'Delete permanently?',
  OverwriteExistingBoardHeading:'Overwrite existing board',
  Overwrite:'overwrite',
  SaveMessageNameExists:'A saved board with this name already exists for this board type. Review it before overwriting.',
  PermanentlyDeleteItem:'Permanently delete board',
  NoTemplatesAvailable:'no templates are available',
  NoGraphicsAvailable:'no graphics are available in this category.',
  NoHistoryMessages:'no board publishes yet',
  NoSavedMessages:'no saved boards',
  NoDeletedItems:'no deleted boards',
});

export function permanentBoardDeletePrompt(count) {
  return count===1?'Delete the 1 selected board? It cannot be recovered.':`Delete the ${count} selected boards? They cannot be recovered.`;
}
