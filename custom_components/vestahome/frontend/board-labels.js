import {UI_LABELS as SHARED_UI_LABELS} from './shared-labels.js';
export const SCHEDULE_CONFLICT_MESSAGE = 'Another schedule used this time.';
export const OVERWRITE_PREVIOUS_CONTENTS = 'The previous contents will be kept in Deleted';
// Reviewed common copy is imported. Platform-specific next steps stay local.
export const ADVANCED_LABELS=Object.freeze({
  Tab:'Advanced',Heading:'Vestaboard references:',Help:'Advanced edits remain local until applied.',
  Source:'Source',Preview:'Preview',PreviewHelp:'Advanced edits remain local until applied.',
  Horizontal:SHARED_UI_LABELS.AdvancedEditorHorizontal,Vertical:SHARED_UI_LABELS.AdvancedEditorVertical,Unsupported:SHARED_UI_LABELS.AdvancedEditorUnsupported,
  UnsupportedInput:'Source contains unsupported characters. Change the source or choose AutoReplace.',
  Text:'Text',Vbml:'VBML',Template:'Template',TemplateData:'Template data',LogicalJson:'Logical JSON',
  Format:SHARED_UI_LABELS.AdvancedEditorFormat,Compact:SHARED_UI_LABELS.AdvancedEditorCompact,Repair:SHARED_UI_LABELS.AdvancedEditorRepair,
  Validate:SHARED_UI_LABELS.AdvancedEditorValidate,Undo:SHARED_UI_LABELS.AdvancedEditorUndo,Redo:SHARED_UI_LABELS.AdvancedEditorRedo,
  Ready:SHARED_UI_LABELS.AdvancedEditorReadyToValidate,Checking:'Checking source…',
  Valid:'valid {product} message · {rows} rows × {columns} columns',
  NoReplacements:'no unsupported values',Replacements:'unsupported characters replaced',
  Invalid:'Source could not be validated. Check the source and try Validate again.',
  InvalidTemplateData:'Use a JSON object with strings or null as values.',
  InvalidTemplate:'Check the template variables and conditional blocks.',
  MissingTemplateVariable:'Add a data value for each variable used by the template.',
  InvalidJson:'JSON syntax is invalid. Repair accepts comments and trailing commas only.',
  InvalidLogical:'Use a complete {rows} × {columns} logical message with supported bit values.',
  InvalidVbmlDimensions:'Use a {rows} × {columns} VBML root style for {product}.',
  InvalidVbmlBounds:'A VBML component exceeds the {rows} × {columns} board bounds.',
  Duplicate:'JSON contains a duplicate property. Remove it before continuing.',
  Overflow:'This source does not fit the board. Shorten it and validate again.',
  TooLarge:SHARED_UI_LABELS.AdvancedEditorSourceTooLarge,
  PlaygroundChanged:'The Playground changed. Reopen the Library before applying this source.',
  VbmlGuide:'VBML guide',Characters:'Characters',ApiReference:'API message format',
  OfficialTemplate:'Official template',ChooseTemplate:'choose a template',NoteUnsupported:'This 3 × 15 example requires a Note draft.',
  EmptyVbml:SHARED_UI_LABELS.AdvancedEditorEmptyVbml,
  FormatHelp:SHARED_UI_LABELS.AdvancedEditorFormatTooltip,CompactHelp:SHARED_UI_LABELS.AdvancedEditorCompactTooltip,RepairHelp:SHARED_UI_LABELS.AdvancedEditorRepairTooltip,
  ValidateHelp:SHARED_UI_LABELS.AdvancedEditorValidateTooltip,
  UndoHelp:SHARED_UI_LABELS.AdvancedEditorUndoTooltip,RedoHelp:SHARED_UI_LABELS.AdvancedEditorRedoTooltip,
  LineColumn:'Ln {line}, Col {column}',
  PresentationFailed:'Preview could not update. Reopen Advanced and try again.',
});
// Shared wording comes from hash-reviewed WPF text; HA-only state stays local.
export const ROTATION_LABELS=Object.freeze({
  DefaultCategory:SHARED_UI_LABELS.SavedMessagesHeading,
  EditRotation:SHARED_UI_LABELS.RotationEdit,
  RotationTab:SHARED_UI_LABELS.RotationTab,
  Rotations:SHARED_UI_LABELS.Rotations,
  CategoryOrderSessionOnly:'Category order is kept for this session only. Browser storage is unavailable.',
  NewCategoryDropHelp:'Click to create a category, or drop a rotation here to create a category and move it there.',
  RotationMinimum:SHARED_UI_LABELS.RotationMinimumBoards,
  RotationRecordEmpty:SHARED_UI_LABELS.RotationRecordEmpty,
  RotationEmpty:[SHARED_UI_LABELS.RotationRecordEmpty,SHARED_UI_LABELS.RotationEmptyCreationHelp].join('\n\n'),
  RotationPreview:'preview',
  AddOccurrence:SHARED_UI_LABELS.LibraryAddToRotation,
  RemoveOccurrence:SHARED_UI_LABELS.RotationRemove,
  LiveTargetUnavailable:'Live preview is unavailable for this target.',
  LiveTargetStale:'Last read failed · stale',
  LiveTargetConnected:'Connected · current board',
  AllRotations:SHARED_UI_LABELS.AllRotations,
  DeleteRotation:SHARED_UI_LABELS.RotationDelete,
  DeleteSavedRotations:'Delete saved rotations?',
  UseInEditor:'use in editor',
  NoSavedRotations:SHARED_UI_LABELS.NoSavedRotations,
  NoRotationsInCategory:SHARED_UI_LABELS.NoRotationsInCategory,
  NoDeletedRotations:'no deleted rotations',
  DeletedRotationsHeading:'Deleted rotations',
  UnknownDeletedAuthor:SHARED_UI_LABELS.UnknownAuthor,
  DeletedPreviewDeferred:'Rotation preview loads when scrolled into view.',
  PurgeRotationsHeading:'Delete rotations permanently?',
  PurgeRotationsHelp:SHARED_UI_LABELS.DeletedRotationsPurgeReview,
  RotationRecoveryProgress:'Processing rotation {0} of {1}…',
  PreviousRotations:SHARED_UI_LABELS.RotationHistoryPrevious,
  NextRotations:SHARED_UI_LABELS.RotationHistoryNext,
  CheckOriginal:'check original',
  AddNoteDraft:'add Note draft',
  AddCurrentNote:'add current Note',
  CurrentNote:'Current Note',
  NoteDraft:'Note draft',
  NoUncertainNoteRotation:'No uncertain Rotation for this Note.',
  NoteRotationOriginalReviewed:'Original reviewed. No publication was sent.',
  AcknowledgeUncertainty:'acknowledge uncertainty',
  DeleteCategoryHeading:"Delete category '{0}'?",
  RotationDraftHeading:SHARED_UI_LABELS.RotationDraftHeading,
  RotationDraftHelp:SHARED_UI_LABELS.RotationDraftHelp,
  RotationDraftRecordChanged:'The saved rotation changed. Your draft is retained. Save with a new name or review an overwrite.',
  RefreshingLibrary:'Refreshing Library…',
  SaveRotationHeading:SHARED_UI_LABELS.RotationSaveHeading,
  OverwriteRotationHeading:SHARED_UI_LABELS.RotationOverwriteHeading,
  RotationName:SHARED_UI_LABELS.RotationName,
  RotationNameRequired:'Enter a name containing 1–80 UTF-16 units after trimming.',
  RotationNameUnavailable:'This Rotation name is unavailable. Choose a different name.',
  RotationScheduleTitle:'Schedule rotation',
  RestoreRotation:'restore rotation',
  PurgeRotation:'delete permanently',
  RemoveRotationCategory:SHARED_UI_LABELS.RotationDeleteCategory,
  RotationSchedulePreview:'Captured rotation',
  RotationHistoryPublished:'Published rotation',
  UseInLibrary:SHARED_UI_LABELS.UseInLibrary,
  RotationLimit:SHARED_UI_LABELS.RotationLimit,
});
// HA-only accessible region name; not part of the reviewed WPF label set.
export const LIBRARY_RECOVERY_LABEL='Library recovery';
export const BOARD_LABELS=Object.freeze({
  RetryRead:SHARED_UI_LABELS.RetryRead,
  RefreshLibrary:'Refresh Library',
  RefreshCurrentBoard:'Refresh current board',
  RefreshNeedsSavedDraft:SHARED_UI_LABELS.RefreshNeedsSavedDraft,
  DeletedDatePrefix:'deleted: ',
  DeletedDateUnavailable:'date unavailable',
  KeepBoardsInSaved:'Keep boards in Saved',
  DeleteAllBoards:'Delete all boards',
  EditLibraryBoard:'edit board',
  SaveMessageRenameCollision:'This name is already used by another saved board',
  ProtectedLibraryBoardName:'This built-in board name is protected, including while deleted',
  LibraryCategoryNameExists:SHARED_UI_LABELS.LibraryCategoryNameExists,
  DeleteHistoryConfirmationTitle:'Delete history?',
  DeleteHistoryConfirmationHelp:'This permanently removes the selected publishes from history',
  SettingsVestaboards:'Vestaboards',
  SettingsDescription:'Manage your Vestaboards and application preferences.',
  OverwriteRecoveryHelp:SHARED_UI_LABELS.OverwriteRecoveryHelp,
  GraphicDensityTooltip:'Adjust how many board positions the board fills.',
  LibraryCategoryEdit:'edit',
  GraphicColorField:SHARED_UI_LABELS.GraphicColorField,
  DeleteTitleCase:'delete',
  LibraryGraphicsTab:'Boards',
  PreviousBoard:'Previous boards',
  NextBoard:'Next boards',
  ApplyGraphicTooltip:'Select a board to load it into the playground.',
  DeleteGraphicTooltip:'Move this board to Deleted.',
  RestoreOriginalHeading:'Restore bundled original?',
  RestoreOriginalAction:'restore original',
  RestoreSelectedBoardsHeading:'Restore deleted boards?',
  RestoreSelectedBoardsHelp:'Restore the selected boards in one action. Bundled originals return with their bundled names. Active replacements stay in Saved as name - revised, with a sequence number if needed; their contents, category and position are unchanged. Selected saved boards are restored after originals, with unused names. Newer boards are never overwritten. Already-deleted replacements stay in Deleted unless selected.',
  RestoreOriginalHelp:'Restore the bundled original with its bundled name. Any active saved replacement stays in Saved as name - revised, with a sequence number if needed. Its contents, category and position are unchanged. Already-deleted replacements stay in Deleted.',
  DeleteSavedMessages:'Delete saved boards',
  DeleteSavedMessagesConfirmationTitle:'Delete saved boards?',
  DeleteManageItemsConfirmationTitle:'Delete permanently?',
  OverwriteExistingBoardHeading:'Overwrite existing board',
  Overwrite:'overwrite',
  SaveMessageNameExists:'A saved board with this name already exists',
  PermanentlyDeleteItem:'Permanently delete board',
  BundledRestoreOnly:'Bundled boards can be restored; permanent deletion is unavailable.',
  NoTemplatesAvailable:'no templates are available',
  NoBoardsInCategory:'no boards are available in this category',
  NoDeletedItems:'no deleted boards',
});

export function savedBoardDeletePrompt(count) { return `Move the ${count} selected saved boards to Deleted?`; }
export function rotationCategoryDeleteHelp(rotations,folders,destination){
  const contents=[];
  if(rotations)contents.push(`${rotations} ${rotations===1?'rotation':'rotations'}`);
  if(folders)contents.push(`${folders} ${folders===1?'subcategory':'subcategories'}`);
  return `Move ${contents.join(' and ')} to ${destination}?`+(rotations?' The count includes both products and any rotations in Deleted.':'');
}
export function boardCategoryDeleteHelp(count){return `It contains ${count} ${Number(count)===1?'board':'boards'}. Delete all of them, or keep them in Saved.`;}

export const UI_LABELS=Object.freeze({...SHARED_UI_LABELS,...BOARD_LABELS,
  HistoryLoading:'loading history…',ScheduleLoading:'loading schedule…',LoadingBoards:'loading boards…',LoadingCategories:'loading categories…'});

export function permanentRotationDeletePrompt(count) {
  return `Delete the ${count} selected rotation${count===1?'':'s'}? This cannot be undone.`;
}

export function permanentBoardDeletePrompt(count) {
  return `Delete the ${count} selected board${count===1?'':'s'}? This cannot be undone.`;
}
