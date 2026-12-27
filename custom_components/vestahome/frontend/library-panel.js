import {installLibrarySurfaceActions} from './library-surface-actions.js';
import {LibraryListKeyboard} from './library-list-keyboard.js';
export {libraryKeyboardTarget,libraryViewportStep,libraryTypeAhead} from './library-list-keyboard.js';
import {libraryEmptyText,adoptLibraryBoardRecords,libraryBoardRecordRow,reconcileBoardRecord,reconcileInlineBoardPreview} from './library-board-rows.js';
import {sortLibraryRecordDates} from './library-record-rotation-reader.js';
import {LibraryRecovery} from './library-recovery.js';
import {LibraryBulkDiagnostic,bulkDiagnosticEnabled} from './library-bulk-diagnostic.js';
import {readBulkBoardSelection,bulkFailureText,LIBRARY_SELECTION_LIMIT,selectLibraryBoardCategory} from './library-bulk-actions.js';
import {installRecoveryRefresh} from './recovery-refresh.js';
import {AdvancedPanel} from './advanced-panel.js';
import {LibraryBoardPresentation} from './library-board-presentation.js';
import {checkpointFailure,readLibraryBoardEnvelope} from './library-client.js';
import {isNoteFrame,renderStoredBoardPreview} from './board-renderer.js';
import {installTabNavigation} from './tab-theme.js';
import {beginLibraryTiming,beginLibraryReadyTiming,libraryPaintTiming,measureLibraryWork,reportWorkspaceReadFailure} from './library-timing.js';
import {CarouselMutations} from './carousel-mutations.js';
import {LibraryMoveBenchmark,moveBenchmarkEnabled} from './library-move-benchmark.js';
import {LibraryMoveProjection,onlyLibraryMovesSince,projectBoardPeerWindow,verifiedSavedBoardEdit} from './library-move-projection.js';
import {boardCategoryProjection} from './category-delta.js';
import {RotationEditor} from './rotation-editor.js';
import {LibraryRecordRotations} from './library-record-rotations.js';
import {LibraryDrag} from './library-drag.js';
import {readStableLibraryPage,LibraryNavigation,LIBRARY_THUMBNAILS,libraryCarouselScrollState,canRetryStaleLibraryPage,waitForLibraryRetryDelay} from './library-navigation.js';
import {installCarouselHold} from './carousel-hold.js';
export {LIBRARY_THUMBNAILS,libraryCarouselScrollState,libraryCarouselScrollTarget} from './library-navigation.js';
import {LibraryCategoryRail,readLibraryCategories} from './library-category-rail.js';
export {libraryCategoryRows} from './library-category-rail.js';
import {setFieldError} from './field-validation.js';
import {LibraryPolicyWatch} from './library-policy-watch.js';
import {watchRefresh} from './refresh-subscription.js';
// Permanent typed Library, also used by the isolated synthetic-data review.
// Neither this panel nor its client persists content in the browser or sends a
// board command. The layout owner may retain its scalar width preference.
import {createLibraryBoardFrameReader,LibraryClient,libraryError,matchesLibraryBoardRecord,openLibraryPresentation,readVerifiedLibraryBoard,retainedCapturedTime,submitLibraryBoard} from './library-client.js';
import {LibraryNames,categoryNameConflict} from './library-names.js';
import {addCategoryOnEnter,showCategoryNameConflict} from './category-name-feedback.js';
import {catalogBoardName,catalogCategoryName} from './catalog-display-text.js';
import {installOwnedLibraryWrites} from './owned-library-ui.js';
import {UI_LABELS as SHARED_UI_LABELS} from './board-labels.js';
import {BOARD_LABELS,ROTATION_LABELS,LIBRARY_RECOVERY_LABEL,OVERWRITE_PREVIOUS_CONTENTS,permanentBoardDeletePrompt,savedBoardDeletePrompt} from './board-labels.js';
import {LIBRARY_BUNDLED_ICON,libraryChevron,bundledMark,trashButton,libraryTrashButtons,boardStatusBadge,paintBoardStatuses} from './library-icons.js';
import {blankLibraryMessage,captureLibraryBoardViewport,captureLibraryFocus,captureLibraryListScroll,installLibraryLayout,installLibraryRecoverySurface,installSaveCategoryAction,installCategoryAddOption,SAVE_CATEGORY_ADD,libraryDragPreview,matchesProjectionValue} from './library-layout.js';
import {canReadLibraryBoardSelection,canReadLibraryPresentation,canUseVerifiedLibraryContent,captureBoardView,isPresentationAttached,libraryReadFailure,libraryWriteBlocked,publishLibraryBoardFrame,recordReadCurrent} from './record-read-scope.js';
import {ROTATION_BLANK_ID,ROTATION_COLOR_FIELD_ID,rotationSourceEntries,rotationSourceCategories} from './rotation-blank-source.js';
import {ColorPatternState,createColorPattern,FIELD_COLORS,PATTERN_COLORS} from './color-pattern.js';
import {dialogChrome,syncDialogChrome,savedFeedback,dismissRowEditOnOutsidePointer,confirmDialogOnEnter} from './dialog-chrome.js';
import {friendlyDateTime} from './date-display.js';
import {LibraryDialogLifecycle} from './library-dialog-lifecycle.js';
import {LibraryInlineEditors} from './library-inline-editors.js';
import {LibrarySelectionContinuation} from './library-selection-continuation.js';
import {ContinuousBoardList} from './library-continuous-boards.js';
import {LibraryRecordSelectionReads,planLibraryBoardSelection,readLibraryBoardPresentationPreview,retainLibraryBoardSelection} from './library-record-selection-reads.js';
import {LibraryContextMenu} from './library-context-menu.js';
export {libraryMenuPosition} from './library-context-menu.js';
import {LibraryHoverPreview} from './library-hover-preview.js';
import {authorBadge,appendAuthorPreview} from './author-badge.js';
import {savedDeleteDelta,savedDeleteRevises} from './saved-delete-delta.js';
import {categoryDeleteReview} from './category-delete-review.js';

const UI_LABELS=Object.freeze({...SHARED_UI_LABELS,...BOARD_LABELS});
const libraryDisplayName=catalogBoardName;
const ADD_CATEGORY_TITLE=UI_LABELS.AddLibraryCategoryHeading;
const QUEUED_DELETED_ACTION='The action will be ready after the current move finishes.';
const QUEUED_DRAFT_LOAD='Will load into the editor after the move finishes.';

const ERRORS={rotation_limit:ROTATION_LABELS.RotationLimit,invalid_library_name:'Enter a name containing 1–80 UTF-16 units after trimming.',duplicate_name:UI_LABELS.SaveMessageNameExists,duplicate_category:UI_LABELS.LibraryCategoryNameExists,stale_revision:'This board changed. Refresh and select it again.',stale_generation:'The Library changed. Refresh before continuing.',stale_page:'The Library changed. Return to the first page.',category_missing:'That category is no longer available.',item_missing:'That board is no longer available.',item_gone:'That board was permanently deleted.',library_busy:'Another Library operation is finishing. Try again when it completes.',library_action_pending:'An earlier operation is unresolved. Check its outcome first.',operation_expired:'The original receipt expired. Inspect Saved and Deleted before any new action. This action will not be replayed.',invalid_operation_token:'The original receipt is unavailable in this collection. No action was replayed.',library_session_changed:'The connection changed. Check the original outcome before retrying.',unauthorized:'Administrator access is required.'};
const q=(root,selector)=>root.querySelector(selector);
ERRORS.library_review_limit='The full Library review exceeded its read budget. Check the original outcome, then review again. The action was not resent.';
ERRORS.library_checkpoint_unavailable=checkpointFailure;
ERRORS.bulk_selection_limit='This category exceeds the selection read budget. Choose a smaller category. No changes were sent.';
export function libraryCapturedLabel(value,locale=undefined) {
  if(!retainedCapturedTime(value))throw libraryError('invalid_library_response');
  return friendlyDateTime(value,locale);
}
export function libraryMenuActions(kind,identity,savedId,view) {
  if(view==='deleted'||!identity||(kind==='category'&&identity===savedId))return [];
  if(kind==='item')return [{action:'delete',label:BOARD_LABELS.DeleteTitleCase}];
  return kind==='category'?[{action:'edit',label:UI_LABELS.LibraryCategoryEdit},{action:'delete',label:BOARD_LABELS.DeleteTitleCase}]:[];
}
// Keep one category page plus All, protected Saved and one off-page selection.
// Unknown off-page counts must not be presented as zero.
Object.assign(ERRORS,{protected_name:UI_LABELS.ProtectedLibraryBoardName,protected_category:'Saved must remain last and cannot be renamed or removed.',category_not_empty:'This category now contains items. Close and review its removal again.',invalid_order:'The complete order could not be validated. Refresh before trying again.',operation_too_large:'This ordering action exceeds the 5000-identity request budget. Nothing was reordered; Library content is not limited or removed.'});
Object.assign(ERRORS,{stale_catalog_review:'The bundled board or its saved replacement changed. Close this review and try again.',catalog_confirmation_required:'This name belongs to a bundled board. Review its existing board before replacing it.',catalog_reconciliation_required:'This bundled name needs reconciliation. Nothing was changed.',original_missing:'That bundled board is unavailable.',original_gone:'That bundled board was permanently removed from this Library.',invalid_lifecycle:'This board changed state. Refresh before continuing.'});
ERRORS.invalid_recovery_selection='Select distinct deleted boards from the current category. Refresh if a board is no longer deleted.';
ERRORS.invalid_deleted_selection='Select distinct deleted boards eligible for permanent deletion from the current category.';
ERRORS.invalid_saved_selection='Select distinct active saved boards from the current category. Refresh if a board changed.';
ERRORS.owned_read_only='Refresh the connected Shared Library before editing.';
ERRORS.connected_unauthorized='Your current access does not permit this change.';
ERRORS.stale_policy=ERRORS.stale_collection='Shared Library access changed. Refresh before another change.';

export function libraryTrashed(item) {return item.is_original===true?item.hidden||item.purged:item.trashed;}
export async function libraryDetail(client,entry,check=null,options={}) {
  if(entry.id===ROTATION_BLANK_ID){const source=await client.rotationBlankSource();return {...entry,...source,hidden:false,purged:false,replacement_id:null};}
  return client.get(entry.id,entry.is_original===true?'get_original':'get',check,options);
}
export function libraryItemCommand(command,item,generation) {
  if(item.id===ROTATION_BLANK_ID)throw libraryError('protected_name');
  const args={identity:item.id,revision:item.revision};
  if(item.is_original===true){const commands={delete:'hide_original',restore:'restore_original',purge:'purge_original',move:'move_original','new-category':'move_graphic_to_new_category'};if(!commands[command])throw libraryError('invalid_library_request');return {command:commands[command],args:{...args,generation}};}
  return {command:command==='new-category'?'move_to_new_category':command,args};
}

// Recaptured edits can change ordering. Only a complete Saved window has
// enough information to apply the new timestamp and membership locally.
function projectSavedBoardMetadataWindow(rows,categories,category,savedId,prior,entry,generation){
  if(categories.next_cursor||!retainedCapturedTime(entry.captured_utc))return null;
  const byId=new Map(categories.entries.map(folder=>[folder.id,folder]));
  const count=row=>typeof row?.active_count==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(row.active_count)
    ?BigInt(row.active_count):null;
  const source=count(byId.get(prior.category_id)),destination=count(byId.get(entry.category_id));
  const total=category?count(byId.get(category)):count({active_count:categories.counts?.active});
  if(source===null||source<1n||destination===null||total!==BigInt(rows.length))return null;
  const moved=prior.category_id!==entry.category_id;
  const entries=moved?categories.entries.map(folder=>folder.id===prior.category_id
    ?{...folder,active_count:String(source-1n)}:folder.id===entry.category_id
      ?{...folder,active_count:String(destination+1n)}:folder):categories.entries;
  const counts={...categories.counts},saved=entries.find(folder=>folder.id===savedId);
  if(saved&&Object.hasOwn(counts,'saved_active'))counts.saved_active=saved.active_count;
  const next={...prior,name:entry.name,revision:entry.revision,category_id:entry.category_id,
    category_name:byId.get(entry.category_id).name,captured_utc:entry.captured_utc};
  return {rows:sortLibraryRecordDates(rows.map(row=>row===prior?next:row)
    .filter(row=>!category||row.category_id===category),'captured_utc'),
    categories:{...categories,generation,entries,counts}};
}

// Reordering requires one complete, coherent metadata permutation, never the
// visible page alone. This request budget is not a Library capacity limit.
export async function libraryOrder(client,operation,options,valid) {
  const entries=[],seen=new Set();let cursor=null,generation;
  do {
    const page=await client.page(operation,{...options,limit:64,cursor});valid();
    if(generation!==undefined&&generation!==page.generation)throw libraryError('stale_page');generation=page.generation;
    for(const entry of page.entries){if(seen.has(entry.id))throw libraryError('invalid_order');if(entries.length>=5000)throw libraryError('operation_too_large');seen.add(entry.id);entries.push({id:entry.id,revision:entry.revision});}
    cursor=page.next_cursor;if(cursor&&(entries.length>=5000||page.entries.length===0))throw libraryError('operation_too_large');
  }while(cursor);
  return {entries,generation};
}

export function moveLibraryIdentity(entries,identity,direction,savedId) {
  if(direction!==-1&&direction!==1)throw libraryError('invalid_order');
  const identities=entries.map(entry=>entry.id),index=identities.indexOf(identity),target=index+direction;
  if(index<0)throw libraryError('stale_generation');
  if(identity===savedId||target<0||target>=identities.length||identities[target]===savedId)return null;
  [identities[index],identities[target]]=[identities[target],identities[index]];return identities;
}

export function insertLibraryIdentity(entries,identity,target,after=false,savedId=null) {
  const identities=entries.map(entry=>entry.id);
  if(new Set(identities).size!==identities.length||!identities.includes(identity)||!identities.includes(target))throw libraryError('invalid_order');
  if(identity===savedId||(target===savedId&&after))throw libraryError('protected_category');
  if(identity===target)return null;
  const result=identities.filter(id=>id!==identity),position=result.indexOf(target)+(after?1:0);result.splice(position,0,identity);
  return result.every((id,index)=>id===identities[index])?null:result;
}

// One visible window only: no collection-wide payload cache or background queue.
// The owned batch proves one generation. Legacy local reads retain their
// closing page check; the view still obtains its existing live policy proof.
export async function libraryThumbnails(client,entries,scope,valid) {
  if(entries.length>LIBRARY_THUMBNAILS)throw libraryError('invalid_library_request');
  if(client.owned){
    if(!entries.length)return [];
    // The synthetic blank source is not a stored board and cannot enter get_boards.
    const stored=entries.filter(entry=>entry.id!==ROTATION_BLANK_ID);
    const payloads=stored.length?await client.boardDetails(stored,scope.generation,valid):[];valid();
    const items=[];
    for(const entry of entries){
      const item=entry.id===ROTATION_BLANK_ID?await libraryDetail(client,entry):payloads.shift();valid();
      if(entry.id===ROTATION_BLANK_ID&&item.generation!==scope.generation)throw libraryError('stale_page');
      items.push(item);
    }
    for(const [index,item] of items.entries()){
      const entry=entries[index];
      if(item.id!==entry.id||item.revision!==entry.revision||Boolean(item.is_original)!==Boolean(entry.is_original)
        ||libraryTrashed(item)!==scope.trashed||(scope.category_id&&item.category_id!==scope.category_id))throw libraryError('stale_revision');
    }
    return items;
  }
  const items=[];
  for(const entry of entries){const item=await libraryDetail(client,entry);valid();if(item.id!==entry.id||item.revision!==entry.revision||Boolean(item.is_original)!==Boolean(entry.is_original)||libraryTrashed(item)!==scope.trashed||(scope.category_id&&item.category_id!==scope.category_id))throw libraryError('stale_revision');items.push(item);}
  if(entries.length){const page=await client.page('page_items',{category_id:scope.category_id,trashed:scope.trashed,limit:1});valid();if(page.generation!==scope.generation)throw libraryError('stale_page');}
  return items;
}

export class LibraryPanel {
  constructor(workspace,metadata,renderer) {
    this.workspace=workspace;this.metadata=metadata;this.renderer=renderer;this.names=new LibraryNames(metadata.library_names);this.savedId=metadata.library_names.savedCategoryId;this.client=new LibraryClient(workspace.values);this.epoch=0;this.working=false;this.undo=[];
    this.openButton=q(workspace.shadowRoot,'[data-library]');this.saveButton=q(workspace.shadowRoot,'[data-save-board]');
    const style=document.createElement('style');style.textContent='.durable-library{width:min(960px,calc(100% - 40px));max-width:960px;max-height:90vh;overflow:auto}.durable-library header{padding:0;background:none}.durable-library label{margin:12px 0}.durable-library input{width:100%;min-width:0}.durable-library .library-tabs,.durable-library .paging{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}.durable-library .saved-list{display:grid;gap:6px;max-height:220px;overflow:auto;margin-top:12px}.durable-library .saved-list button{text-align:left;overflow-wrap:anywhere}.durable-library button[aria-pressed="true"]{outline:2px solid var(--vh-text-accent);outline-offset:-2px}.durable-library .library-detail{margin-top:16px}.durable-library .board{width:100%}.durable-library .outcome{border-top:1px solid var(--divider-color);margin-top:12px;padding-top:12px}';workspace.shadowRoot.append(style);
    const category=`<label>${UI_LABELS.Category}<select data-category aria-label="Library category"></select></label>`;
    this.save=this.dialog(UI_LABELS.SaveBoardHeading,`<label>${UI_LABELS.SaveMessageNamePlaceholder}<input data-library-name maxlength="80" aria-label="Saved board name"></label>${category}<footer><button data-close>${UI_LABELS.Cancel}</button><button data-submit class="primary">${UI_LABELS.Save}</button></footer>`,'data-permanent-save');
    this.save.dataset.compactSave='';
    const saveHelp=document.createElement('p');saveHelp.className='text-secondary';saveHelp.textContent='Save to the connected Shared Library. Nothing is published.';
    this.save.querySelector('h2').after(saveHelp);
    const incomingLabel=document.createElement('p'),incomingPreview=document.createElement('div');incomingLabel.textContent='New board content';incomingPreview.className='board';incomingPreview.dataset.savePreview='';q(this.save,'footer').before(incomingLabel,incomingPreview);
    installSaveCategoryAction(this.save,()=>this.openAddCategory(this.save),UI_LABELS.LibraryCategoryAddHelp);
    q(this.save,'footer').before(q(this.save,'[data-error]'));
    this.overwrite=this.dialog(BOARD_LABELS.OverwriteExistingBoardHeading,`<h3 data-existing-name></h3><p data-overwrite-help>${OVERWRITE_PREVIOUS_CONTENTS}</p><div class="board" data-existing></div><footer><button data-close>${UI_LABELS.Cancel}</button><button data-submit class="primary">${BOARD_LABELS.Overwrite}</button></footer>`);
    style.textContent+='.durable-library [data-overwrite-help]{color:var(--vh-text-secondary)}.durable-library .board[data-existing]{width:calc(100% - 60px);margin-inline:30px}';
    this.overwrite.dataset.overwriteReview='';
    this.library=this.dialog('Library',`<div class="library-tabs"><button data-view="deleted">${UI_LABELS.DeletedHeading}</button><button data-refresh-library>${UI_LABELS.DiagnosticsRefresh}</button></div>${category}<div data-items tabindex="-1" class="saved-list" aria-label="Library boards"></div><p data-empty></p><div class="library-detail"><div class="board" data-detail></div><p>${UI_LABELS.LibraryPreviewLabel}</p></div><label>New category<input data-category-name maxlength="80" aria-label="New category name"></label><button data-add-category>Add category</button><footer><button data-rename>Rename</button><button data-move>Move</button><button data-delete>Delete</button><button data-restore>${UI_LABELS.RestoreMessage}</button><button data-purge>${UI_LABELS.OwnedLibraryPurge}</button><button data-close>Close</button><button data-load class="primary">${UI_LABELS.UseInPlayground}</button></footer>`,'data-permanent-library');
    this.libraryProductTitle=document.createElement('span');
    this.libraryProductTitle.dataset.dialogHeaderMeta='';
    this.libraryProductTitle.dataset.libraryProductTitle='';
    q(this.library,'h2').after(this.libraryProductTitle);
    this.purge=this.dialog(UI_LABELS.DeleteManageItemsConfirmationTitle,`<p>The selected item cannot be recovered after this deletion.</p><footer><button data-close>Cancel</button><button data-submit>${UI_LABELS.OwnedLibraryPurge}</button></footer>`);
    this.purge.dataset.confirmation='';
    confirmDialogOnEnter(this.purge,'[data-submit]');
    confirmDialogOnEnter(this.overwrite,'[data-submit]');
    this.edit=this.dialog(UI_LABELS.EditLibraryBoard,`<label data-rename-field><span data-name-label>${UI_LABELS.SaveMessageNamePlaceholder}</span><input data-library-name maxlength="80" aria-label="Rename saved board"></label><div data-move-field>${category}</div><footer><button data-close>${UI_LABELS.Cancel}</button><button data-submit>Apply</button></footer>`);
    this.edit.dataset.compactCategory='';
    this.categoryEdit=this.dialog('Rename category',`<label>${UI_LABELS.SaveMessageNamePlaceholder}<input data-library-name maxlength="80" aria-label="Rename category"></label><footer><button data-close>Cancel</button><button data-submit>Rename category</button></footer>`);
    this.categoryCreate=this.dialog(ADD_CATEGORY_TITLE,`<input data-category-name maxlength="80" aria-label="${UI_LABELS.CategoryName}"><footer><button data-close>${UI_LABELS.Cancel}</button><button data-submit class="primary">${SAVE_CATEGORY_ADD}</button></footer>`);
    q(this.edit,'[data-rename-field]').after(q(this.edit,'[data-error]'));
    q(this.categoryCreate,'[data-category-name]').after(q(this.categoryCreate,'[data-error]'));
    this.categoryCreate.dataset.compactCategory='';
    this.categoryCreate.dataset.categoryCreate='';
    this.categoryCreate.dataset.addLibraryCategory='';
    this.categoryDelete=this.dialog('Remove category',`<p data-category-summary></p><p>Keep items moves active boards to Saved. Delete items archives them in Deleted, where restoring a board can recreate this category. Already-deleted boards are unchanged. This group is not part of the five single-board undos.</p><footer><button data-close>Cancel</button><button data-keep-category>Keep items</button><button data-submit>Delete items</button></footer>`);

    style.textContent+='.durable-library .saved-board-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(100px,150px) auto;gap:8px;align-items:center;padding:6px;border:1px solid var(--divider-color);border-radius:6px}.saved-board-row>[data-item]{min-width:0;width:100%;border-color:transparent;background:transparent} .saved-board-name,.saved-board-row time{display:block}.saved-board-row time{font-size:12px;color:var(--vh-text-secondary);margin-top:3px}.saved-board-category{min-width:0;overflow-wrap:anywhere;color:var(--vh-text-secondary)}.saved-board-row:has([data-saved-editor])>.saved-board-category{display:none}.saved-board-actions{display:flex;gap:6px;align-items:center}.saved-board-actions[hidden]{display:none}.saved-board-actions .saved-icon{display:grid;place-items:center;min-width:36px;min-height:36px;padding:8px}.saved-board-actions svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7}.saved-board-actions [data-saved-action="delete"]{color:var(--vh-text-error)}.saved-board-row:has([data-item][aria-pressed="true"]){border-color:var(--vh-text-accent)}.saved-board-row:has([data-saved-editor]){display:block}.saved-board-row:has([data-saved-editor])>.saved-board-actions{display:none}@media(max-width:700px){.durable-library .saved-board-row{grid-template-columns:minmax(0,1fr)}.saved-board-actions{justify-content:end}}';
    style.textContent+='.durable-library .library-record-board-row{grid-template-columns:minmax(0,1fr) auto}.deleted-board-type{display:block;margin-top:3px;font-size:12px;color:var(--vh-text-secondary)}.library-record-board-row [data-deleted-action="purge"]{color:var(--vh-text-error)}';
    style.textContent+='dialog.library-context{position:fixed;margin:0;padding:4px;width:max-content;min-width:140px;max-width:calc(100vw - 24px);max-height:calc(100vh - 24px);overflow:auto;border-radius:6px}dialog.library-context::backdrop{background:transparent}.library-context [role="menu"]{display:grid;gap:2px}.library-context button{min-height:36px;text-align:left;border-color:transparent;background:transparent}.library-context button:hover{background:var(--secondary-background-color)}.durable-library .category-inline-editor{display:grid;gap:8px;padding:8px 0}.durable-library .category-inline-editor input{margin:0}.durable-library .category-inline-editor button{justify-self:start;min-height:36px}';
    this.installLibraryContext();
    this.installLibraryHover();
    this.pageEntries=[];this.galleryOffset=0;this.galleryReady=false;
    const galleryStyle=document.createElement('style');galleryStyle.textContent='.durable-library .saved-list.thumbnail-list{grid-template-columns:repeat(4,minmax(0,1fr));max-height:none;align-items:stretch}.durable-library .thumbnail-list button{min-width:0;padding:8px;display:grid;gap:8px;align-content:start;text-align:center}.durable-library .thumbnail-list .board{box-sizing:border-box;gap:1px;padding:3px;pointer-events:none}.durable-library .thumbnail-list .cell{font-size:clamp(3px,3cqw,10px)}.durable-library .thumbnail-list .item-label{overflow-wrap:anywhere;min-width:0}.durable-library [data-carousel][hidden]{display:none}';workspace.shadowRoot.append(galleryStyle);
    const tabStrip=q(this.library,'.library-tabs');
    tabStrip.classList.add('library-tab-strip');
    tabStrip.insertAdjacentHTML('afterbegin','<button data-view="boards">Boards</button>');
    q(this.library,'[data-view="boards"]').insertAdjacentHTML('afterend','<button data-view="saved">Saved</button>');
    q(this.library,'[data-items]').insertAdjacentHTML('afterend',`<div class="paging" data-carousel hidden aria-label="Thumbnail navigation"><button data-carousel-prev aria-label="Previous thumbnails" title="Previous thumbnails">${libraryChevron(-1)}</button><span data-carousel-position role="status"></span><button data-carousel-next aria-label="Next thumbnails" title="Next thumbnails">${libraryChevron(1)}</button></div>`);
    for(const [selector,direction] of [['[data-carousel-prev]',-1],['[data-carousel-next]',1]]){const button=q(this.library,selector);installCarouselHold(button,()=>this.runSurfaceAction(direction<0?'previous':'next'));}
    q(this.library,'[data-items]').addEventListener('scroll',()=>this.getLibraryNavigation().observeBoardScroll());
    q(this.library,'[data-items]').addEventListener('wheel',event=>this.getLibraryNavigation().scrollBoards(event),{passive:false});
    this.library.addEventListener('close',()=>{if(!this.library.open){this.stopBoardCountWatch();this.pageEntries=[];this.pageScope=null;this.galleryOffset=0;this.galleryReady=false;this.categoryPage=null;this.railReady=false;this.categoryRail?.clear(this.flagshipRailSource);}});
    q(this.library,'[data-category]').closest('label').insertAdjacentHTML('afterend','<div class="paging" aria-label="Category actions"><button data-category-rename>Rename category</button><button data-category-remove>Remove category</button><button data-category-up>Category up</button><button data-category-down>Category down</button></div>');
    q(this.library,'[data-items]').insertAdjacentHTML('beforebegin','<div class="paging" aria-label="Item ordering"><button data-item-up>Item up</button><button data-item-down>Item down</button><span>Select a category to reorder its saved boards.</span></div>');
    this.installGraphicColors();
    this.installBulkRecovery();
    this.buildCategoryRail();
    this.installLibraryDrag();
    q(this.library,'[data-category-rename]').onclick=()=>{const identity=q(this.library,'[data-category]').value,row=[...this.library.querySelectorAll('[data-category-id]')].find(button=>button.dataset.categoryId===identity);if(row)this.openLibraryContext(row,undefined,'edit');};q(this.library,'[data-category-remove]').onclick=()=>this.openCategory('remove');
    q(this.categoryEdit,'[data-library-name]').oninput=()=>this.buttons();
    q(this.categoryEdit,'[data-submit]').onclick=()=>this.submitCategoryChange('rename_category',this.categoryEdit);
    for(const [selector,disposition] of [['[data-keep-category]','keep'],['[data-submit]','delete']])
      q(this.categoryDelete,selector).onclick=()=>this.submitCategoryChange('delete_category',this.categoryDelete,disposition);
    for(const kind of ['category','item'])for(const [direction,delta] of [['up',-1],['down',1]])q(this.library,`[data-${kind}-${direction}]`).onclick=()=>this.reorder(kind,delta);
    this.openButton.onclick=()=>this.openEditorLibrary(this.openButton);this.saveButton.onclick=()=>this.openSave();
    q(this.save,'[data-library-name]').oninput=()=>{q(this.save,'[data-error]').textContent='';delete this.save.dataset.validationError;this.buttons();};q(this.save,'[data-submit]').onclick=()=>this.saveDraft();
    this.save.onkeydown=event=>this.handleSaveKey(event);
    q(this.overwrite,'[data-submit]').onclick=()=>this.run(this.overwrite,async valid=>{
      const target=this.target;
      const check=()=>{valid();this.checkCapture(target.capture);if(this.target!==target)throw libraryError('owned_cancelled');};
      check();
      const {message}=this.capture;
      await this.mutation(target.review?'replace_original':'overwrite',
        target.review?{review:target.review,message}:{identity:target.id,revision:target.revision,message},valid,{checkCurrent:check});
      this.saved();
    });
    for(const button of this.library.querySelectorAll('[data-view]'))button.onclick=()=>this.switchLibraryView(button.dataset.view);
    q(this.library,'[data-category]').onchange=()=>this.run(this.library,valid=>this.navigateLibraryItems(valid),{readOnly:true});
    q(this.library,'[data-add-category]').onclick=()=>this.openAddCategory();
    // The dialog lifecycle clears the old error before this listener revalidates.
    this.categoryCreate.addEventListener('input',event=>{
      if(event.target===q(this.categoryCreate,'[data-category-name]'))this.buttons();
    });
    const addCategory=q(this.categoryCreate,'[data-submit]');
    addCategory.onclick=()=>this.createCategory();
    q(this.categoryCreate,'[data-category-name]').onkeydown=event=>addCategoryOnEnter(event,addCategory);
    q(this.library,'[data-delete]').onclick=()=>this.client.owned&&this.view==='boards'&&this.selected?this.enqueueBoardMutation(this.selected.id,'delete'):this.changeItem('delete');q(this.library,'[data-restore]').onclick=()=>this.changeItem('restore');
    q(this.library,'[data-purge]').onclick=()=>this.openItemConfirmation('purge');
    q(this.purge,'[data-submit]').onclick=()=>this.purgeMode==='delete-selected'?this.deleteBulkSelection():this.purgeMode==='restore-selected'?this.restoreBulkSelection():this.purgeMode==='purge-selected'?this.purgeBulkSelection():this.confirmItemAction();
    for(const mode of ['rename','move'])q(this.library,`[data-${mode}]`).onclick=()=>{this.edit.setAttribute('aria-label',UI_LABELS.EditLibraryBoard);q(this.edit,'h2').textContent=UI_LABELS.EditLibraryBoard;q(this.edit,'[data-library-name]').setAttribute('aria-label','Rename saved board');this.openEdit(mode);};
    this.edit.addEventListener('input',event=>{if(event.target===q(this.edit,'[data-library-name]'))this.buttons();});
    q(this.edit,'[data-submit]').onclick=()=>this.submitEdit();this.edit.addEventListener('keydown',event=>{
      if(event.target!==q(this.edit,'[data-library-name]'))return;
      const submit=q(this.edit,'[data-submit]');
      if(this.editMode==='new-category')addCategoryOnEnter(event,submit);
      else if(event.key==='Enter'){event.preventDefault();if(!submit.disabled)this.submitEdit();}
    });
    q(this.library,'[data-detail]').ondblclick=()=>this.doubleClickBoardPreview(this.selected);
    q(this.library,'[data-detail]').onclick=event=>{if(event.detail<2&&this.selected&&!this.rotation?.active)return this.focusCarouselIdentity(this.selected.id,{revealOnly:true});};
    this.library.onkeydown=event=>this.handleLibraryKey(event);
    // Starter Templates are owner-deferred. Preserve their stores/compilers,
    // but do not instantiate navigation, recovery UI or background reads.
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryCreate,this.categoryEdit,this.categoryDelete])dialogChrome(dialog);
    this.refreshRecovery=installRecoveryRefresh(q(this.library,'[data-refresh-library]'),this.recoverySurface.host,{label:UI_LABELS.RefreshLibrary,isNeeded:()=>this.noteLibraryOpener?this.boardPresentation?.readFailed:!this.working&&!this.client.unresolved&&!this.library.dataset.validationError&&Boolean(q(this.library,'[data-error]').textContent)});
    const retry=q(this.library,'[data-retry-library]');retry.textContent=UI_LABELS.RetryRead;
    this.ownedUi=installOwnedLibraryWrites(this);
    installLibrarySurfaceActions(this.library,action=>this.runSurfaceAction(action));
    this.rotation=new RotationEditor(this);
    this.recordRotations=new LibraryRecordRotations(this);
    this.advanced=new AdvancedPanel(this);
    this.getBoardPresentation().bindTypedRecords(this.library,new LibraryClient(workspace.values,'Note'),metadata.display,this.savedId,
      this.getCategoryRail(),this.names,
      {schedule:button=>this.scheduleLibraryHover(button),cancel:()=>this.cancelLibraryHover()},
      (button,item,context,previous)=>this.thumbnailVisual(button,item,context,previous),
      {open:row=>this.doubleClickCategory(row),close:()=>this.closeInlineCategory(false)});
    this.ownedUi.bindClient(this.boardPresentation.client,{
      boardName:id=>this.boardPresentation.visibleEntries().find(row=>row.id===id)?.name,
      rotationName:id=>this.recordRotations.visibleEntries().find(row=>row.id===id)?.name,
    });
    this.boardPresentation.savedDrag=this.recordRotations.savedDrag;
    this.boardPresentation.observeVisibleRecords=()=>this.noteRotationRecordsVisible
      ?this.recordRotations.refreshVisibleCatalog():null;
    this.boardPresentation.refreshRecoveredRecords=(result,check)=>this.refreshRecoveredNoteRotations(result,check);
    this.boardPresentation.confirmLibraryReview=review=>this.ownedUi.confirmLibraryReview(review);
    this.boardPresentation.confirmOverwrite=(...args)=>this.ownedUi.confirmOverwrite(...args);
    this.boardPresentation.sourcePreviewChanged=()=>this.rotation.syncSourceActions();
    this.boardPresentation.sourceNavigation=()=>!this.rotation.active?0
      :this.rotation.boardsNav.open?`${this.rotation.epoch}:${this.rotation.sourceNavigationRevision??0}`:null;
    this.boardPresentation.includeOriginals=()=>!this.rotation.active;
    this.boardPresentation.patternChanged=()=>{
      if(!this.noteLibraryOpener)return;
      this.patternState=null;this.patternPreview=null;this.drawGraphicColors();
    };
    this.boardPresentation.captureBoardPattern=row=>{
      const pattern=this.patternPreview;
      return pattern?.owner===this.boardPresentation.previewRecord&&pattern.owner?.id===row.id
        &&pattern.owner.revision===row.revision?pattern.snapshot:null;
    };
    this.boardPresentation.presentationChanged=()=>{
      this.refreshRecovery.sync();this.recoverySurface.sync();
      const rotation=this.rotation,page=this.boardPresentation.reviewPage;
      if(!this.noteLibraryOpener||!rotation)return;
      this.syncBoardCategoryControls();
      this.recordRotations.sync();
      rotation.sync();
      if(!rotation.active)return;
      if(page&&rotation.rotationsNav.open&&rotation.navigation.generation!==page.generation&&!this.boardPresentation.loading)
        void rotation.refreshRotationBrowse();
    };
    style.textContent+=`
      .desktop-library[data-library-board-source="records"] :is(.screen-actions-menu,.library-utilities,
        [data-rename],[data-move],[data-delete],[data-restore],[data-purge]){display:none!important}
    `;
    this.tabNavigation=installTabNavigation(q(this.library,'.library-tabs'),'[data-view],[data-rotation-tab]',tab=>this.rotation.active?tab===this.rotation.tab:tab.dataset.view===this.view,'Library',tab=>tab===this.advanced.tab?this.advanced.host:q(this.library,'[data-library-layout]'));
  }
  handleLibraryKey(event) {
    if(this.advanced?.active)return;
    if(this.noteLibraryOpener){
      if(this.dismissLibraryHover(event))return;
      if(this.recordRotations.active()&&this.recordRotations.section==='rotations')return;
      if(event.defaultPrevented||event.isComposing||event.keyCode===229||!this.workspace.isConnected||!this.library.open)return;
      if(event.target.matches('input,textarea,select')||event.target.closest('[contenteditable]:not([contenteditable="false"])'))return;
      if(this.rotation?.active&&event.target.closest('[data-rotation-browser],[data-rotation-editor]'))return;
      const carouselKey=this.getLibraryNavigation().handleBoardCarouselKey(event);
      if(carouselKey!==undefined||event.defaultPrevented)return carouselKey;
      return this.boardPresentation.handleKey(event);
    }
    if(this.client.owned&&this.view==='boards'&&!this.rotation?.active&&event.key==='Delete'
      &&!event.defaultPrevented&&!event.isComposing&&!event.repeat&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&!event.altKey){
      const row=event.target.closest('[data-item]');
      if(row){if(this.enqueueBoardMutation(row.dataset.item,'delete'))event.preventDefault();return;}
    }
    const busy=this.working||this.client.unresolved;
    if(event.defaultPrevented||event.isComposing||event.keyCode===229||!this.workspace.isConnected||!this.library.open)return;
    if(busy&&!(this.canNavigateRecordsDuringSavedMove&&this.pageScope?.authority&&['ArrowUp','ArrowDown'].includes(event.key)))return;
    if(event.target.matches('input,textarea,select')||event.target.closest('[contenteditable]:not([contenteditable="false"])'))return;
    if([this.save,this.overwrite,this.edit,this.purge,this.categoryEdit,this.categoryDelete,this.contextMenu].some(dialog=>dialog?.open))return;
    if(this.rotation?.active&&!this.rotation.rotationsNav.open&&event.key==='Delete'&&!event.repeat&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!event.shiftKey&&event.target.closest('[data-rotation-editor],.rotation-draft-footer,[data-items]')&&!event.target.closest('.transition-options,.area-options')){event.preventDefault();event.stopPropagation?.();if(this.rotation.selected)this.rotation.remove();return;}
    if(this.rotation?.active&&event.target.closest('[data-rotation-browser],[data-rotation-editor]'))return;
    if(this.dismissLibraryHover(event))return;
    if(this.drag)return;
    if(this.recordRotations?.active()&&this.recordRotations.section==='rotations')return;
    if(['saved','deleted'].includes(this.view))return this.handleListKey(event,{loadedOnly:busy});
    if(this.view!=='boards')return;
    const carouselKey=this.getLibraryNavigation().handleBoardCarouselKey(event);
    if(carouselKey!==undefined||event.defaultPrevented)return carouselKey;
    if(event.key==='Delete'&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&!event.altKey&&this.selected&&q(this.library,'[data-items]').contains(event.target)){event.preventDefault();return this.changeItem('delete');}
    if(Boolean(event.ctrlKey)!==Boolean(event.metaKey)&&!event.shiftKey&&!event.altKey&&event.key.toLowerCase()==='z'&&this.undo.length){event.preventDefault();return this.undoDelete();}
  }
  getLibraryNavigation() {
    if(this.navigation)return this.navigation;const panel=this;
    return this.navigation=new LibraryNavigation({
      get working(){return panel.working;},get unresolved(){return panel.client.unresolved;},get dragging(){return panel.drag;},
      get carouselBlocked(){return panel.boardGalleryNavigationBlocked;},
      get view(){return panel.view;},get galleryReady(){return panel.galleryReady;},get connected(){return panel.workspace.isConnected;},
      get surface(){return panel.library;},get activeElement(){return panel.workspace.shadowRoot.activeElement;},
      boardWindow:()=>panel.boardNavigation?.navigationWindow(),
      jumpCarousel:key=>panel.jumpLibraryCarousel(key),moveCarousel:(direction,options)=>panel.navigateLibraryCarousel(direction,options?.selectEdge?{selectEdge:true}:undefined),
      get pageScope(){return panel.pageScope;},get epoch(){return panel.epoch;},get session(){return panel.librarySession;},
      get selected(){return panel.selected;},
      get entries(){return panel.pageEntries;},get itemPrevious(){return panel.itemPrevious;},get itemNext(){return panel.itemNext;},get itemCursor(){return panel.itemCursor;},
      get galleryOffset(){return panel.galleryOffset;},set galleryOffset(value){panel.galleryOffset=value;},set focusAfterElement(value){panel.focusAfterElement=value;},
      get hasInlineEditor(){return Boolean(panel.inlineSaved||panel.inlineCategory);},
      get modalOpen(){return [panel.save,panel.overwrite,panel.edit,panel.purge,panel.categoryCreate,panel.categoryEdit,panel.categoryDelete,panel.contextMenu].some(dialog=>dialog?.open);},
      get continuous(){return panel.getContinuousBoards().api.enabled;},appendBoards:options=>panel.getContinuousBoards().load(options),observeBoards:()=>panel.getContinuousBoards().observe(),endBoards:()=>panel.getContinuousBoards().end(),
      run:operation=>panel.runLibraryBrowse(operation),items:(...args)=>panel.items(...args),drawItems:(...args)=>panel.drawItems(...args),
      get canPrepareRetryBoardPage(){return panel.recordRotations?.section!=='rotations';},
      prepareRetryBoardPage:(authority,check)=>panel.prepareBoardObservationPage({authority,generation:'0'},check,null,{navigation:true}),
      invalidateRead:code=>panel.invalidateOwnedLibrary(ERRORS[code]),
      waitForPageRetry:(attempt,signal)=>panel.waitForLibraryPageRetry(attempt,signal),
      cancelHover:()=>panel.cancelLibraryHover(),syncCarouselButtons:()=>panel.syncCarouselButtons(),
      focusCarouselIdentity:identity=>panel.focusCarouselIdentity(identity),
      selectLibraryItem:(...args)=>panel.selectLibraryItem(...args),selectDeletedItem:(...args)=>panel.selectDeletedItem(...args)
    });
  }
  getContinuousBoards(){
    if(this.continuousBoards)return this.continuousBoards;const panel=this;
    return this.continuousBoards=new ContinuousBoardList({
      get enabled(){return !panel.noteLibraryOpener&&panel.client.owned&&['saved','deleted'].includes(panel.view)
        &&panel.library.dataset.deletedKind!=='rotations'&&panel.library.open&&panel.workspace.isConnected;},
      get blocked(){return panel.working||panel.client.unresolved||panel.drag||panel.inlineSaved||panel.inlineCategory||panel.getLibraryNavigation().api.modalOpen;},
      get host(){return q(panel.library,'[data-items]');},get focused(){return panel.workspace.shadowRoot.activeElement;},
      get selection(){return panel.view==='saved'?panel.savedSelection:panel.deletedSelection;},
      get scope(){return panel.pageScope;},get entries(){return panel.pageEntries;},get next(){return panel.itemNext;},
      get view(){return panel.view;},get session(){return panel.librarySession;},get epoch(){return panel.epoch;},get client(){return panel.client;},
      commit:(entries,next)=>{panel.pageEntries=entries;panel.itemNext=next;panel.itemCursor=panel.itemPrevious=panel.itemPageAnchor=null;panel.itemBackwards=false;},
      draw:valid=>panel.drawItems(valid),restoreFocus:focused=>{if(focused?.isConnected)focused.focus({preventScroll:true});},
      settled:()=>panel.buttons(),
      restoreWindow:async(scope,check,valid)=>{
        const page=await panel.prepareLibraryRefresh(scope,check,panel.selected);check();
        const list=q(panel.library,'[data-items]');
        const restoreViewport=captureLibraryBoardViewport(list,panel.library,panel.workspace.shadowRoot);
        await panel.items(page.cursor??null,valid,page.offset,{authority:scope.authority,prepared:page,
          backwards:page.backwards,reason:'page'});
        valid();
        panel.focusAfter=panel.focusAfterElement=null;
        restoreViewport(!page.resetPosition);
      },
      reportFailure:error=>panel.reportLibraryReadFailure(error,'board-continuation'),
      select:(entry,modifiers)=>{const row=[...panel.library.querySelectorAll('[data-item]')].find(value=>value.dataset.item===entry.id);if(row)return panel.view==='saved'?panel.selectLibraryItem(entry,row,modifiers):panel.selectDeletedItem(entry,modifiers);}
    });
  }
  getCategoryRail() {
    if(this.categoryRail)return this.categoryRail;const panel=this;
    this.flagshipRailSource={
      get page(){const preview=panel.categoryReorderPreview,page=preview&&preview.baseline===panel.categoryPage?preview.page:panel.categoryPage;return panel.rotation?.active?rotationSourceCategories(page,panel.rotationBlank):page;},get view(){return panel.view;},get savedId(){return panel.savedId;},get working(){return panel.boardCategoryNavigationBusy;},
      get host(){return q(panel.library,'[data-category-rail]');},get selector(){return q(panel.library,'[data-category]');},
      get selectingRow(){return panel.categorySelection?.row;},set ready(value){panel.railReady=value;},
      closeEditor:()=>panel.closeInlineCategory(false),syncInsets:()=>panel.libraryLayout?.syncInsets(),
      select:(...args)=>panel.selectCategoryRow(...args),doubleClick:button=>panel.doubleClickCategory(button)
    };
    return this.categoryRail=new LibraryCategoryRail(this.flagshipRailSource);
  }
  navigateLibraryCarousel(...args) {return this.getLibraryNavigation().navigateLibraryCarousel(...args);}
  jumpLibraryCarousel(...args) {return this.getLibraryNavigation().jumpLibraryCarousel(...args);}
  focusCarouselBoundary(...args) {return this.getLibraryNavigation().focusCarouselBoundary(...args);}
  focusCarouselIdentity(...args) {return this.getLibraryNavigation().focusCarouselIdentity(...args);}
  getListKeyboard() {
    if(this.listKeyboard)return this.listKeyboard;const panel=this;
    return this.listKeyboard=new LibraryListKeyboard({
      get inlineSaved(){return panel.inlineSaved;},
      get inlineCategory(){return panel.inlineCategory;},
      get library(){return panel.library;},
      get view(){return panel.view;},
      get pageEntries(){return panel.canNavigateRecordsDuringSavedMove?panel.visibleBoardMoveEntries():panel.pageEntries;},
      get itemPrevious(){return panel.itemPrevious;},
      get itemNext(){return panel.itemNext;},
      get savedSelection(){return panel.savedSelection;},
      get deletedSelection(){return panel.deletedSelection;},
      get savedAnchor(){return panel.savedAnchor;},
      get deletedAnchor(){return panel.deletedAnchor;},
      get client(){return panel.client;},
      get names(){return panel.names;},
      get listTypeAhead(){return panel.listTypeAhead;},
      set listTypeAhead(value){panel.listTypeAhead=value;},
      jumpLibraryList:(...args)=>panel.jumpLibraryList(...args),
      navigateLibraryPage:(...args)=>panel.navigateLibraryPage(...args),
      selectAllRecordBoards:(...args)=>panel.selectAllRecordBoards(...args),
      selectLibraryItem:(...args)=>panel.selectLibraryItem(...args),
      selectDeletedItem:(...args)=>panel.selectDeletedItem(...args)
    });
  }
  handleListKey(event,options) {return this.getListKeyboard().handle(event,options);}
  handleSaveKey(event) {
    // Native buttons/select pickers keep their own Enter behavior. Never turn an
    // IME commit or the Cancel-focused overwrite review into a save/overwrite.
    if(event.key!=='Enter'||event.defaultPrevented||event.isComposing||event.keyCode===229||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||this.working||this.client.unresolved||!this.workspace.isConnected||!this.save.open||this.overwrite.open)return;
    if(event.target!==q(this.save,'[data-library-name]')||q(this.save,'[data-submit]').disabled)return;
    event.preventDefault();return this.saveDraft();
  }
  selectAllRecordBoards(){
    if(!canReadLibraryBoardSelection(this)||!['saved','deleted'].includes(this.view)||!this.pageScope?.authority)return;
    const scope=this.pageScope,view=this.view,list=q(this.library,'[data-items]');
    const key=view==='saved'?'savedSelection':'deletedSelection',selected=this[key];
    const category=q(this.library,'[data-category]')?.value;
    const scopeCurrent=recordReadCurrent(this,this.library,()=>!this.noteLibraryOpener&&canReadLibraryBoardSelection(this)
      &&this.pageScope===scope&&this.view===view&&q(this.library,'[data-category]')?.value===category
      &&this.recordRotations?.section!=='rotations');
    const proof={collection:scope.authority.collection,policyRevision:scope.authority.policy_revision,generation:scope.generation};
    const filters={category_id:scope.category_id,trashed:view==='deleted',recent:true,...(view==='saved'?{users_only:true}:{})};
    return selectLibraryBoardCategory(this.client,proof,filters,{
      list,surface:this.library,root:this.workspace.shadowRoot,current:()=>scopeCurrent()&&this[key]===selected,
      stillVisible:scopeCurrent,
      publish:async(entries,selection,anchor)=>{
        const valid=()=>{if(!scopeCurrent())throw libraryError('owned_cancelled');};
        this.pageEntries=entries;this.itemCursor=this.itemPrevious=this.itemNext=this.itemPageAnchor=null;
        this.selected=null;this.clearInlineLibraryPreview();
        await this.drawItems(valid);valid();
        this[key]=selection;this[view==='saved'?'savedAnchor':'deletedAnchor']=anchor;
        for(const row of list.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed',String(selection.has(row.dataset.item)));
        this.buttons();
      },
      failed:failure=>{
        if(failure==='authority')this.invalidateOwnedLibrary();
        else q(this.library,'[data-error]').textContent='Could not select the category. Review the current rows and try again.';
      },
    });
  }
  rowWorkflowState() {return {connected:this.workspace.isConnected,open:this.library.open,view:this.view,epoch:this.epoch,session:this.librarySession,generation:this.pageScope?.generation,working:this.working};}
  getInlineEditors() {
    return this.inlineEditors??=new LibraryInlineEditors({state:()=>this.rowWorkflowState(),changed:()=>this.buttons(),
      focus:element=>{this.focusAfterElement=element;},saveSaved:()=>this.saveInlineSaved(),saveCategory:()=>this.saveInlineCategory()});
  }
  get inlineSaved() {return this.inlineEditors?.saved;}
  set inlineSaved(value) {this.getInlineEditors().saved=value;}
  get inlineCategory() {return this.inlineEditors?.category;}
  set inlineCategory(value) {this.getInlineEditors().category=value;}
  closeInlineSaved(restore=true) {this.inlineEditors?.close('saved',restore);}
  assertInlineSaved(editing) {
    this.getInlineEditors().assertSaved(editing);
    if(editing.kind!=='rotation')this.assertBoardEditAuthority(editing.authority);
  }
  assertBoardEditAuthority(expected) {
    const current=this.pageScope?.authority;
    if(!this.client.owned||!expected||!current||current.collection!==expected.collection
      ||current.policy_revision!==expected.policy_revision)throw libraryError('connected_unauthorized');
  }
  async inlineSavedCategories(editing,cursor,valid) {
    this.assertInlineSaved(editing);await this.categories(editing.element,cursor,valid);
    const probe=await this.client.page('page_categories',{limit:1});valid();this.assertInlineSaved(editing);
    if(probe.generation!==editing.generation){editing.stale=true;throw libraryError('stale_generation');}
  }
  openSavedCategoryCreation(editing) {
    if(this.working||this.client.unresolved||this.categoryCreate.open)return;
    this.assertInlineSaved(editing);this.categoryEditing=editing;this.categoryParent=this.library;
    this.cancelLibraryHover();q(this.categoryCreate,'[data-category-name]').value='';q(this.categoryCreate,'[data-error]').textContent=q(this.categoryCreate,'[data-status]').textContent='';
    this.getDialogLifecycle().present(this.categoryCreate);this.buttons();q(this.categoryCreate,'[data-category-name]').focus();
  }
  createSavedEditor(item,row) {return this.getInlineEditors().createSaved(item,row);}
  beginSavedEdit(row) {
    if(this.working||this.client.unresolved||this.view!=='saved'||(this.savedSelection?.size||0)>1||!this.library.contains(row))return;
    const entry=this.pageEntries.find(item=>item.id===row.dataset.item);if(!entry||entry.is_original)return;
    const authority=this.pageScope.authority&&{...this.pageScope.authority};
    const target={...entry,kind:'item',row,authority,generation:this.pageScope.generation,scope:this.pageScope.category_id,users_only:this.pageScope.users_only===true,epoch:this.epoch,session:this.librarySession,view:this.view};
    return this.run(this.library,async valid=>{
      const item=await this.readSavedBoardEditTarget(target,valid),category=await this.client.get(item.category_id,'get_category');valid();this.assertLibraryContext(target);this.assertBoardEditAuthority(authority);
      this.closeInlineCategory(false);this.closeInlineSaved(false);
      const editing=this.createSavedEditor(item,row);editing.authority=authority;this.inlineSaved=editing;editing.select.replaceChildren(new Option(category.name,category.id));
      try{await this.inlineSavedCategories(editing,null,valid);}catch(error){this.closeInlineSaved(false);throw error;}
      this.getInlineEditors().attachSaved(editing);
    });
  }
  async readSavedBoardEditTarget(target,valid) {
    const check=()=>{valid();this.assertLibraryContext(target);this.assertBoardEditAuthority(target.authority);};
    check();
    const [item]=await this.client.boardDetails([target],target.generation,check,{metadataOnly:true});
    check();
    if(!matchesLibraryBoardRecord(target,item,{trashed:false,product:'Flagship'}))throw libraryError('stale_revision');
    return item;
  }
  saveInlineSaved() {
    if(this.working||this.client.unresolved||!this.inlineSaved||this.inlineSaved.duplicate)return;
    if(this.inlineSaved.kind==='rotation')return this.recordRotations.saveMetadata();
    const editing=this.inlineSaved;
    return this.run(this.library,async valid=>{
      this.assertInlineSaved(editing);this.focusAfterElement=editing.input;
      const args={identity:editing.identity,revision:editing.revision,name:this.names.normalize(editing.input.value),category_id:editing.select.value};
      const scope=this.pageScope,prior=this.pageEntries.find(row=>row.id===args.identity);
      if(prior?.revision!==args.revision)throw libraryError('stale_revision');
      const rename=prior.category_id===args.category_id&&prior.name!==args.name;
      const move=prior.category_id!==args.category_id&&prior.name===args.name;
      const {category_id,...renameArgs}=args;
      const moveArgs={identity:args.identity,revision:args.revision,category_id};
      const options={requestDelta:true,expectedGeneration:scope.generation,
        expectedCollection:editing.authority.collection,expectedPolicyRevision:editing.authority.policy_revision,
        checkCurrent:()=>{valid();this.assertInlineSaved(editing);if(this.pageScope!==scope)throw libraryError('owned_cancelled');}};
      let result;
      try{result=await this.mutation(rename?'rename':move?'move':'edit',rename?renameArgs:move?moveArgs:args,valid,options);}
      catch(error){if(this.client.unresolved)this.closeInlineSaved(false);throw error;}
      this.closeInlineSaved(false);this.focusAfterElement=null;
      await this.finishSavedEdit(result,valid,{scope,prior,args,rename,move});
    });
  }
  async finishSavedEdit(result,valid,edit=null) {
    q(this.library,'[data-status]').textContent='';
    try{
      if(!edit||!await this.applySavedBoardEdit(result,edit,valid)){
        await this.categories(this.library,null,valid);await this.items(null,valid);
      }
      const list=q(this.library,'[data-items]');list.tabIndex=-1;
      this.focusAfterElement=[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===result.references[0]?.id)||list;
    }catch(error){
      valid();
      const failure=libraryReadFailure(error?.code);
      if(failure==='authority')this.reportLibraryReadFailure(error,'saved-edit');
      else if(failure!=='retired')q(this.library,'[data-error]').textContent='Changes committed, but the display refresh could not finish. Refresh Library; do not repeat the edit.';
    }
  }
  async applySavedBoardEdit(result,{scope,prior,args,rename,move},valid){
    const categories=this.categoryPage,rows=this.pageEntries;
    const cursorKeys=['itemCursor','itemPrevious','itemNext','itemPageAnchor'];
    const cursors=cursorKeys.map(key=>this[key]);
    if(!result.delta||this.view!=='saved'||this.pageScope!==scope||!rows.includes(prior)||!scope.users_only
      ||!scope.recent||scope.trashed||categories?.generation!==scope.generation||(!rename&&cursors.some(Boolean)))return false;
    if(cursors.some(cursor=>cursor&&(cursor.collection_id!==scope.authority.collection||cursor.generation!==scope.generation
      ||cursor.scope?.length!==3||cursor.scope[0]!=='catalog-user-items-recent'||cursor.scope[1]!==scope.category_id
      ||cursor.scope[2]!==false)))return false;
    const current=recordReadCurrent(this,this.library,()=>this.view==='saved'&&scope===this.pageScope
      &&categories===this.categoryPage&&rows===this.pageEntries&&cursorKeys.every((key,index)=>this[key]===cursors[index]));
    const check=()=>{valid();if(!current())throw libraryError('owned_cancelled');};
    const policy=await openLibraryPresentation(this.client,check,scope.authority);check();
    const entry=verifiedSavedBoardEdit(result,scope.generation,policy,prior,
      {name:args.name,category:args.category_id},'Flagship');
    if(!entry||(rename||move)&&entry.captured_utc!==prior.captured_utc)return false;
    const projection=rename?{rows:rows.map(row=>row===prior?{...row,name:entry.name,revision:entry.revision}:row),
      categories:{...categories,generation:result.generation}}:projectSavedBoardMetadataWindow(rows,categories,scope.category_id,
        this.savedId,prior,entry,result.generation);
    if(!projection)return false;
    if(matchesLibraryBoardRecord(prior,this.selected,scope)){
      const next=projection.rows.find(row=>row.id===prior.id);
      if(next)this.selected={...this.selected,...next};else this.clearSelection();
    }
    this.pageEntries=projection.rows;this.pageScope={...scope,generation:result.generation};this.categoryPage=projection.categories;
    for(const [index,cursor] of cursors.entries())if(cursor)this[cursorKeys[index]]={...cursor,generation:result.generation};
    await this.publishBoardWindow(valid);valid();this.watchOwnedLibrary();
    return true;
  }
  doubleClickSaved(row) {
    if(this.view==='boards')return this.doubleClickCarousel(row);
    if(this.view!=='saved'||!this.pageEntries.some(item=>item.id===row.dataset.item&&!item.is_original))return;
    if(this.inlineSaved||(this.savedSelection?.size||0)>1||this.client.unresolved)return;
    if(this.working){if(this.itemSelection?.row===row)this.itemSelection.pendingLoad=true;return;}
    return this.activateSavedRow(row,'load');
  }
  doubleClickCarousel(row) {
    if(this.view!=='boards'||this.client.unresolved||!this.library.open||!row.isConnected||!this.library.contains(row)||!this.pageEntries.some(item=>item.id===row.dataset.item))return;
    // A real double-click can arrive before the first click's detail read settles.
    // Retain only that exact selection; never load a previous or replacement row.
    if(this.working){if(this.itemSelection?.row===row)this.itemSelection.pendingLoad=true;return;}
    if(this.selected?.id===row.dataset.item)return this.doubleClickBoardPreview(this.selected);
  }
  doubleClickBoardPreview(owner) {
    if(!owner||owner!==this.selected||!this.workspace.isConnected||!this.library.open||!['boards','saved'].includes(this.view)||this.inlineSaved||this.working||this.client.unresolved||q(this.library,'[data-load]').disabled)return;
    return this.loadSelected();
  }
  installLibraryContext() {
    const dialog=document.createElement('dialog'),choices=document.createElement('div');
    dialog.className='library-context';dialog.setAttribute('aria-label','Library actions');dialog.dataset.libraryContext='';
    choices.setAttribute('role','menu');choices.setAttribute('aria-label','Library actions');dialog.append(choices);this.contextMenu=dialog;this.contextChoices=choices;
    this.getLibraryContextMenu();
    this.workspace.shadowRoot.append(dialog);
    this.library.addEventListener('contextmenu',event=>{const row=event.target.closest('[data-item],[data-category-id]');if(!row)return;event.preventDefault();this.openLibraryContext(row,event);});
    this.library.addEventListener('keydown',event=>{if(event.key!=='ContextMenu'&&!(event.shiftKey&&event.key==='F10'))return;const row=event.target.closest('[data-item],[data-category-id]');if(!row)return;event.preventDefault();this.openLibraryContext(row);});
    this.library.addEventListener('scroll',event=>this.contextController?.scroll(event),true);
    dismissRowEditOnOutsidePointer(this.library,{
      row:()=>this.inlineSaved?.kind==='rotation'?this.inlineSaved.element:this.inlineSaved?.row.closest('[data-saved-row]')||this.inlineCategory?.element,
      blocked:()=>this.working||this.client.busy||this.client.unresolved||this.categoryCreate.open,
      cancel:()=>{this.closeInlineSaved(false);this.closeInlineCategory(false);q(this.library,'[data-error]').textContent='';this.buttons();}
    });
  }
  get contextTarget() {return this.contextController?.target;}
  getLibraryContextMenu() {
    return this.contextController??=new LibraryContextMenu({dialog:this.contextMenu,choices:this.contextChoices,surface:this.library,
      viewport:()=>this.workspace.ownerDocument.defaultView,active:()=>this.workspace.shadowRoot.activeElement,
      canRestore:()=>this.workspace.isConnected&&this.library.open,choose:action=>this.chooseLibraryContext(action)});
  }
  closeLibraryContext(restore=true) {this.contextController?.close(restore);}
  assertLibraryContext(target) {
    if(!this.workspace.isConnected||!this.library.open||target.epoch!==this.epoch||target.session!==this.librarySession||target.view!==this.view||!target.row.isConnected||this.client.unresolved)throw libraryError('library_session_changed');
    if(target.generation!==this.pageScope?.generation||target.generation!==this.categoryPage?.generation)throw libraryError('stale_generation');
    if(Boolean(target.users_only)!==Boolean(this.pageScope.users_only))throw libraryError('stale_generation');
  }
  async readLibraryContext(target,valid) {
    this.assertLibraryContext(target);
    const detail=target.kind==='category'?await this.client.get(target.id,'get_category'):await libraryDetail(this.client,target);valid();this.assertLibraryContext(target);
    if(detail.id!==target.id||(target.revision!==null&&detail.revision!==target.revision)||(target.kind==='item'&&(Boolean(libraryTrashed(detail))!==Boolean(target.trashed)||(target.trashed&&detail.is_original&&detail.purged)||Boolean(detail.is_original)!==Boolean(target.is_original)||detail.category_id!==target.category_id)))throw libraryError('stale_revision');
    const options=target.kind==='category'?{limit:1}:{category_id:target.scope,trashed:target.trashed===true,limit:1};if(target.users_only)options.users_only=true;
    const page=await this.client.page(target.kind==='category'?'page_categories':'page_items',options);valid();this.assertLibraryContext(target);if(page.generation!==target.generation)throw libraryError('stale_generation');return detail;
  }
  openLibraryContext(row,event,directAction=null) {
    const records=this.noteLibraryOpener?this.boardPresentation:null;
    if(records&&row.hasAttribute('data-item'))return;
    if(this.working&&row.hasAttribute('data-item')&&this.canQueueBoard(row.dataset.item,'delete')){
      const entry=this.pageEntries.find(item=>item.id===row.dataset.item);
      this.getLibraryContextMenu().show(Object.freeze({...entry,row,queuedDelete:true}),[{action:'delete',label:UI_LABELS.DeleteTitleCase}],event)?.focus();
      return;
    }
    if(libraryWriteBlocked(this)||!records&&!this.railReady||row.disabled||!this.library.contains(row))return;
    const kind=row.hasAttribute('data-item')?'item':'category',identity=kind==='item'?row.dataset.item:row.dataset.categoryId;
    const actions=this.contextActions(kind,identity,this.view);if(!actions.length)return;
    const categoryScope=kind==='category'?this.captureCategoryScope():null;
    if(kind==='category'&&this.requiresCategoryScope&&!categoryScope)return;
    const entry=kind==='item'?this.pageEntries.find(item=>item.id===identity):
      (categoryScope?.counts??this.categoryPage).entries.find(category=>category.id===identity);
    if(!entry)return;
    const target={id:entry.id,revision:entry.revision??null,is_original:entry.is_original,category_id:entry.category_id,
      kind,row,generation:categoryScope?.page.generation??this.pageScope.generation,scope:this.pageScope?.category_id,
      users_only:this.pageScope?.users_only===true,epoch:this.epoch,session:this.librarySession,view:this.view,categoryScope};
    if(directAction==='edit'&&kind==='category')return this.beginInlineCategory(target);
    if(categoryScope){
      this.getLibraryContextMenu().show(Object.freeze(target),actions,event)?.focus();
      return;
    }
    return this.run(this.library,async valid=>{
      if(kind==='item')this.clearSelection();
      const detail=await this.readLibraryContext(target,valid);target.revision=detail.revision;
      if(kind==='item'){this.clearSelection();this.selected=detail;for(const button of this.library.querySelectorAll('[data-item]'))button.setAttribute('aria-pressed',String(button.dataset.item===identity));this.board(q(this.library,'[data-detail]'),detail.message);this.drawGraphicColors();}
      this.focusAfterElement=this.getLibraryContextMenu().show(Object.freeze(target),actions,event);
    });
  }
  chooseLibraryContext(action) {
    if(action==='delete'&&this.contextTarget?.queuedDelete){const target=this.contextTarget;this.closeLibraryContext(false);return this.enqueueBoardMutation(target.id,'delete',null,target);}
    const target=this.contextTarget;this.closeLibraryContext(false);
    if(!target||!this.contextActions(target.kind,target.id,target.view).some(choice=>choice.action===action))return;
    if(action==='delete'&&target.kind==='item'&&target.view==='boards'&&this.client.owned&&!this.rotation?.active)return this.enqueueBoardMutation(target.id,'delete',null,target);
    if(action==='move-new')return this.openNewCategory(target);
    if(target.kind==='item')return action==='edit'?(target.view==='saved'?this.beginSavedEdit(target.row):this.editCarouselSaved(target)):this.changeItem('delete',target);
    return action==='edit'?this.beginInlineCategory(target):this.openCategory('remove',target);
  }
  contextActions(kind,identity,view) {
    const entry=kind==='item'&&this.pageEntries?.find(item=>item.id===identity);
    if(entry?.is_original&&['b34fa6e0-4d76-4fcb-9f82-51dad74b0001',ROTATION_BLANK_ID].includes(identity))return [];
    if(kind==='item')return !entry||view==='deleted'?[]:[...(!entry.is_original?[{action:'edit',label:UI_LABELS.LibraryCategoryEdit}]:[]),...libraryMenuActions(kind,identity,this.savedId,view)];
    return libraryMenuActions(kind,identity,this.savedId,view);
  }
  editCarouselSaved(target) {
    return this.run(this.library,async valid=>{
      const item=await this.readLibraryContext(target,valid);if(item.is_original)throw libraryError('invalid_lifecycle');
      this.editMode='rename';this.editTarget=item;this.editGeneration=target.generation;
      this.edit.setAttribute('aria-label',UI_LABELS.EditLibraryBoard);q(this.edit,'h2').textContent=UI_LABELS.EditLibraryBoard;
      q(this.edit,'[data-name-label]').hidden=false;q(this.edit,'[data-rename-field]').hidden=false;q(this.edit,'[data-move-field]').hidden=true;
      const input=q(this.edit,'[data-library-name]');input.value=item.name;input.setAttribute('aria-label',UI_LABELS.SaveMessageNamePlaceholder);
      input.addEventListener('focus',()=>input.select(),{once:true});this.show(this.edit);this.focusAfterElement=input;
    });
  }
  closeInlineCategory(restore=true) {this.inlineEditors?.close('category',restore);}
  beginInlineCategory(target) {return this.run(this.library,async valid=>{
    const category=await this.readCategoryTarget(target,valid);
    this.closeInlineCategory(false);this.clearDrag();
    this.getInlineEditors().openCategory(category,target);
  });}
  saveInlineCategory() {return this.run(this.library,async valid=>{
    const editing=this.inlineCategory;this.getInlineEditors().assertCategory(editing);
    this.focusAfterElement=editing.input;
    const args={identity:editing.identity,revision:editing.revision,name:this.names.normalize(editing.input.value)};
    const applied=await this.changeBoardCategory('rename_category',args,valid,editing.categoryScope,
      ()=>this.getInlineEditors().assertCategory(editing));
    this.closeInlineCategory(false);
    if(!applied)await this.refreshCategory(valid,editing.categoryScope?.category??q(this.library,'[data-category]').value);
    this.railFocus=editing.identity;this.focusAfter=this.library;
  });}
  getSelectionContinuation() {return this.selectionContinuation??=new LibrarySelectionContinuation({state:()=>this.rowWorkflowState(),changed:()=>this.buttons()});}
  get itemSelection() {return this.selectionContinuation?.item;}
  set itemSelection(value) {this.getSelectionContinuation().item=value;}
  get categorySelection() {return this.selectionContinuation?.category;}
  set categorySelection(value) {this.getSelectionContinuation().category=value;}
  async selectCategoryRow(row,button,event) {
    if(event?.detail>1)return;
    if(this.working){
      if(this.boardCategoryNavigationBusy||!this.railReady)return;
      const view=this.view,scope=this.pageScope;
      const accepted=this.queueSavedMoveTab(button,async valid=>{
        if(this.view!==view||this.recordRotations?.active?.()&&this.recordRotations.section==='rotations')return;
        const select=q(this.library,'[data-category]');
        if(select.value===row.id||![...select.options].some(option=>option.value===row.id))return;
        if(!valid)return this.selectCategoryRow(row,button);
        select.value=row.id;
        this.railFocus=row.id;
        await this.navigateLibraryItems(valid,scope);
      });
      if(accepted)this.previewSavedMoveBoardCategory(row.id);
      return;
    }
    const selection=this.getSelectionContinuation().begin('category',button,{id:row.id});let ready=false;
    await this.run(this.library,async valid=>{
      const select=q(this.library,'[data-category]');
      if(select.value!==row.id){
        select.value=row.id;
        this.railFocus=row.id;
        await this.navigateLibraryItems(valid);
      }
      valid();ready=true;
    },{readOnly:true});
    if(this.getSelectionContinuation().complete('category',selection,ready)&&selection.pendingEdit)return this.openLibraryContext(button,undefined,'edit');
  }
  doubleClickCategory(row) {
    if(!libraryMenuActions('category',row.dataset.categoryId,this.savedId,this.view).length)return;
    if(this.working){if(this.categorySelection?.row===row)this.categorySelection.pendingEdit=true;return;}
    return this.openLibraryContext(row,undefined,'edit');
  }
  previewSavedMoveBoardCategory(category){
    const list=q(this.library,'[data-items]');
    if(!list)return;
    this.clearSelection();
    const scope=this.pageScope;
    const complete=scope.category_id===null&&!this.itemPageAnchor&&!this.itemPrevious&&!this.itemNext;
    const byId=new Map(this.pageEntries.map(entry=>[entry.id,entry]));
    let shown=0;
    for(const choice of list.querySelectorAll('[data-item]')){
      const entry=byId.get(choice.dataset.item);
      const record=choice.closest('[data-saved-row],[data-deleted-row]')??choice;
      const visible=Boolean(entry&&(complete||scope.category_id===(category||null))
        &&(!category||entry.category_id===category)&&!record.hidden);
      if(visible)record.removeAttribute('data-move-filtered');
      else record.setAttribute('data-move-filtered','');
      if(visible)shown++;
    }
    for(const button of this.library.querySelectorAll('[data-category-id]'))
      button.setAttribute('aria-pressed',String(button.dataset.categoryId===category));
    q(this.library,'[data-empty]').textContent=shown?'':'Loading Library…';
    list.inert=true;
    this.savedMoveBrowsing.provisionalBoards=list;
  }
  buildCategoryRail() {
    const root=this.library,layout=document.createElement('div'),rail=document.createElement('aside'),content=document.createElement('div');layout.className='library-browser';rail.className='category-sidebar';rail.setAttribute('aria-label','Library categories');content.className='library-content';
    const filter=q(root,'[data-category]').closest('label');filter.before(layout);layout.append(rail,content);
    const choices=document.createElement('div');choices.dataset.categoryRail='';choices.className='category-rail';choices.setAttribute('aria-label','Category counts');
    const utilities=document.createElement('div');utilities.className='library-utilities';filter.hidden=true;const actions=q(root,'[data-category-rename]').parentElement;actions.classList.add('library-organization-controls');utilities.append(filter,actions);q(root,'[data-category-name]').closest('label').remove();
    const add=q(root,'[data-add-category]');add.textContent=UI_LABELS.AddLibraryCategory;add.title=UI_LABELS.LibraryNewCategoryDropHelp;rail.append(choices,utilities,add);
    q(root,'[data-item-up]').parentElement.classList.add('library-organization-controls');content.append(q(root,'[data-item-up]').parentElement,q(root,'[data-items]'),q(root,'[data-carousel]'),q(root,'[data-empty]'),this.graphicColors,q(root,'.library-detail'));
    this.libraryLayout=installLibraryLayout(root,layout,rail,content,{categoryTabs:true,onResize:()=>this.syncCarouselButtons()});
    const footer=q(root,'footer'),information=document.createElement('div'),commands=document.createElement('div');information.dataset.libraryFooterInfo='';commands.dataset.libraryFooterActions='';commands.append(...footer.children);information.append(q(root,'[data-recovery-selection]'));footer.append(information,commands);footer.prepend(q(root,'[data-refresh-library]'));
    this.recoverySurface=installLibraryRecoverySurface(root,footer,{label:LIBRARY_RECOVERY_LABEL,focusTarget:()=>this.rotation?.active?this.rotation.tab:q(root,`[data-view="${this.view}"]`)});
  }
  captureCategoryCreation(parent) {
    if(libraryWriteBlocked(this)||![this.save,this.library].includes(parent)||!parent.open)return null;
    const categoryScope=this.captureCategoryScope();
    if(this.requiresCategoryScope&&!categoryScope)return null;
    return {categoryScope};
  }
  openAddCategory(parent=this.library) {
    const review=this.captureCategoryCreation(parent);
    if(!review)return;
    this.categoryCreationScope=review.categoryScope;
    this.categoryParent=parent;
    q(this.categoryCreate,'[data-category-name]').value='';this.show(this.categoryCreate);q(this.categoryCreate,'[data-category-name]').focus();
  }
  boardCategoryNames(select=null){
    const page=this.noteLibraryOpener?this.boardPresentation.categoryProjection:this.categoryPage;
    return [ROTATION_LABELS.DefaultCategory,...(page?.entries??[]).map(row=>row.name),...Array.from(select?.options??[]).filter(option=>option.value&&option.value!=='__add_category__').map(option=>option.textContent)];
  }
  refreshCategoryNameFeedback(dialog,input,select){
    const conflict=categoryNameConflict(this.names,input.value,this.boardCategoryNames(select));
    if(conflict){
      showCategoryNameConflict(input,q(dialog,'[data-error]'),true);
      dialog.dataset.validationError='duplicate_category';
      dialog.dataset.liveCategoryConflict='';
    }else if(Object.hasOwn(dialog.dataset,'liveCategoryConflict')){
      delete dialog.dataset.liveCategoryConflict;
      if(dialog.dataset.validationError==='duplicate_category'){
        delete dialog.dataset.validationError;
        showCategoryNameConflict(input,q(dialog,'[data-error]'),false);
      }
    }
    return conflict;
  }
  createCategory() {
    if(this.working||this.client.unresolved||!this.categoryCreate.open||this.refreshCategoryNameFeedback(this.categoryCreate,q(this.categoryCreate,'[data-category-name]'),this.categoryEditing?.select??this.categoryParent?.querySelector('[data-category]')))return;
    return this.run(this.categoryCreate,async valid=>{
      this.focusAfterElement=q(this.categoryCreate,'[data-category-name]');
      const name=this.names.normalize(this.focusAfterElement.value),scope=this.categoryCreationScope;
      const result=await this.mutation('add_category',{name},valid,await this.admitBoardCategory(scope,valid));
      await this.finishCategoryCreation(result,valid);
    });
  }
  async finishCategoryCreation(result,valid) {
    const reference=result.references[0];if(!reference)throw libraryError('invalid_library_response');
    if(this.noteLibraryOpener){
      await this.refreshCategory(valid,reference.id);
      if(this.categoryParent===this.save&&this.save.open&&this.capture?.records){
        const category=q(this.save,'[data-category]');
        this.loadNoteSaveCategories(category,reference.id);
        this.capture.epoch=this.boardPresentation.epoch;
        this.focusAfter=this.save;this.focusAfterElement=category;
      }
      this.categoryCreate.close();
      return;
    }
    const category=await this.client.get(reference.id,'get_category');valid();const parent=this.categoryParent||this.library,select=q(parent,'[data-category]');
    if(this.categoryEditing){
      const editing=this.categoryEditing;this.assertInlineSaved(editing);
      const current=await this.client.get(editing.identity);valid();this.assertInlineSaved(editing);
      if(current.revision!==editing.revision||current.trashed||current.is_original===true)throw libraryError('stale_revision');
      editing.select.replaceChildren(new Option(category.name,category.id));editing.select.value=category.id;
      await this.categories(editing.element,null,valid);const probe=await this.client.page('page_categories',{limit:1});valid();this.assertInlineSaved(editing);
      if(probe.generation!==result.generation){editing.stale=true;throw libraryError('stale_generation');}
      editing.generation=result.generation;this.focusAfterElement=editing.select;this.categoryCreate.close();return;
    }
    if(![...select.options].some(option=>option.value===category.id))select.add(new Option(category.name,category.id));select.value=category.id;
    await this.categories(parent,null,valid);if(parent===this.library)await this.items(null,valid);this.focusAfterElement=null;this.categoryCreate.close();this.railFocus=category.id;this.focusAfter=parent;
  }
  getLibraryDrag() {
    if(this.libraryDrag)return this.libraryDrag;const panel=this;
    this.libraryDrag=new LibraryDrag({
      get library(){return panel.library;},get working(){return panel.working;},get client(){return panel.client;},
      active:()=>!panel.noteLibraryOpener,
      get view(){return panel.view;},get pageEntries(){return panel.pageEntries;},get categoryPage(){return panel.categoryPage;},
      get savedId(){return panel.savedId;},get railReady(){return panel.railReady;},get pageScope(){return panel.pageScope;},
      get epoch(){return panel.epoch;},get librarySession(){return panel.librarySession;},get workspace(){return panel.workspace;},
      set listTypeAhead(value){panel.listTypeAhead=value;},
      cancelLibraryHover:()=>panel.cancelLibraryHover(),cancelPolicy:()=>panel.policyWatch?.cancel(),
      openNewCategory:source=>panel.openNewCategory(source),applyDrop:(...args)=>panel.applyDrop(...args),
      canQueue:(id,action)=>panel.canQueueBoard(id,action),
      queueMove:(source,target)=>panel.enqueueBoardMutation(source.id,'move',target,source),
      trashed:libraryTrashed,preview:libraryDragPreview,
    });return this.libraryDrag;
  }
  get drag(){return this.libraryDrag?.source??null;}
  set drag(value){this.getLibraryDrag().source=value;}
  installLibraryDrag(){return this.getLibraryDrag().install();}
  clearDropMark(){return this.getLibraryDrag().clearDropMark();}
  clearDrag(){return this.getLibraryDrag().clearDrag();}
  captureCategoryDelta(){
    const scope=this.pageScope,rail=this.categoryPage,blank=this.rotationBlank;
    if(!this.client.owned||this.view!=='boards'||!scope?.authority||scope.trashed||scope.users_only||scope.recent
      ||rail?.generation!==scope.generation||rail.next_cursor||blank&&blank.generation!==scope.generation)return null;
    const keys=['itemCursor','itemPrevious','itemNext','itemPageAnchor'],cursors=keys.map(key=>this[key]);
    const {collection,policy_revision:policyRevision}=scope.authority;
    if(cursors.some(row=>row&&(row.collection_id!==collection||row.generation!==scope.generation
      ||row.scope?.[0]!== (this.client.catalog?'catalog-items':'items')||row.scope[1]!==scope.category_id||row.scope[2]!==false)))return null;
    const current=()=>this.view==='boards'&&this.pageScope===scope&&this.categoryPage===rail&&this.rotationBlank===blank
      &&keys.every((key,index)=>this[key]===cursors[index]);
    return {scope,rail,collection,policyRevision,generation:scope.generation,
      options:{requestDelta:true,expectedGeneration:scope.generation,expectedCollection:collection,expectedPolicyRevision:policyRevision},
      advance:async(generation,valid,stillCurrent=()=>true,entries=rail.entries)=>{
        const policy=await this.client.ownedPolicy();valid();
        if(!current()||!stillCurrent()||policy.collection!==collection||policy.policy_revision!==policyRevision||policy.generation!==generation)return false;
        this.pageScope={...scope,generation};this.categoryPage={...rail,entries,generation};
        for(const [index,cursor] of cursors.entries())if(cursor)this[keys[index]]={...cursor,generation};
        if(blank)this.rotationBlank={...blank,generation};
        return true;
      }};
  }
  async changeBoardCategory(command,args,valid,scope=this.captureCategoryScope(),verify=null){
    const options=await this.admitBoardCategory(scope,valid);
    verify?.();
    const baseline=!scope?.records&&!this.rotation?.active?this.captureCategoryDelta():null;
    const result=await this.mutation(command,args,valid,baseline?{...baseline.options,...options}:options);
    if(!baseline)return false;
    const entries=boardCategoryProjection(result,baseline,baseline.rail.entries,command,args);
    if(!entries||!await baseline.advance(result.generation,valid,()=>!this.rotation?.active,entries))return false;
    const select=q(this.library,'[data-category]'),id=select.value;
    select.replaceChildren(new Option('All categories',''),...entries.map(row=>new Option(row.name,row.id)));
    select.value=id;
    if(id!==(baseline.scope.category_id??''))await this.items(null,valid);
    else this.drawCategoryRail(true);
    return true;
  }
  getCarouselMutations(){
    return this.carouselMutations??=new CarouselMutations(()=>this.buttons(),async()=>{await this.finishDeferredBoardMove();await this.finishDeferredBoardDelete();await this.rotation?.browser?.finishDeferredBackfill?.();});
  }
  async finishDeferredBoardMove(){
    const deferred=this.deferredBoardMove;this.deferredBoardMove=null;
    if(!deferred||this.pageScope!==deferred.scope||this.librarySession!==deferred.session||!this.library.open
      ||!this.workspace.isConnected||this.view!=='boards'||this.rotation?.active||this.client.unresolved)return;
    const error=q(this.library,'[data-error]'),message=error.textContent;
    const refreshed=await this.run(this.library,async valid=>{
      if(await this.finishBoardMoveProjection(deferred.projection,valid))return;
      await this.categories(this.library,null,valid);await this.items(null,valid,deferred.projection.offset,{reason:'mutation-fallback'});
    },{readOnly:true});
    if(refreshed&&message&&this.library.open&&this.librarySession===deferred.session){error.textContent=message;this.buttons();}
  }
  async finishDeferredBoardDelete(){
    const deferred=this.deferredBoardDelete;this.deferredBoardDelete=null;
    if(!deferred||this.pageScope!==deferred.scope||this.librarySession!==deferred.session||!this.library.open
      ||!this.workspace.isConnected||this.view!=='boards'||this.rotation?.active||this.client.unresolved)return;
    // A queued gesture can become stale before dispatch. Refill the verified
    // survivors through the normal refresh path without clearing its error.
    const error=q(this.library,'[data-error]'),message=error.textContent;
    const refreshed=await this.run(this.library,async valid=>{
      if(await this.finishBoardLifecycleProjection(deferred.projection,valid))return;
      await this.categories(this.library,null,valid);
      await this.items(null,valid,deferred.projection.offset,{reason:'mutation-fallback'});
    },{readOnly:true});
    if(refreshed&&message&&this.library.open&&this.librarySession===deferred.session){
      error.textContent=message;this.buttons();
    }
  }
  paintPendingBoard(row,pending){
    row.dataset.mutationPending=String(Boolean(pending));
    row.dataset.movePending=String(this.isCarouselMovePending(row.dataset.item||row.dataset.record));
    const badge=row.querySelector?.('.library-record-preview-status [data-board-status="pending"],.library-record-preview-status [data-board-status="synced"],.library-thumbnail-status [data-board-status="pending"],.library-thumbnail-status [data-board-status="synced"]');
    if(badge&&badge.dataset.boardStatus!==(pending?'pending':'synced'))badge.replaceWith(boardStatusBadge(pending?'pending':'synced'));
  }
  isCarouselMutationPending(id,client=this.client){
    return Boolean(this.carouselMutations?.contains(id)||client.pending?.phase==='unknown'&&client.pending.descriptor?.arguments?.identity===id);
  }
  isCarouselMovePending(id){
    const queue=this.carouselMutations;
    return Boolean(id&&(queue?.active?.id===id&&queue.active.action==='move'||queue?.pending?.some(job=>job.id===id&&job.action==='move')));
  }
  admitsCarouselGesture(client=this.client){
    if(!client.owned||!this.library.open||!this.workspace.isConnected)return false;
    if([this.save,this.overwrite,this.edit,this.purge,this.categoryEdit,this.categoryDelete].some(dialog=>dialog?.open))return false;
    const active=this.carouselMutations?.active;
    if(active&&active.client!==client)return false;
    if(this.working&&!active)return false;
    const pending=client.pending;
    return !client.unresolved||Boolean(active&&pending?.descriptor?.arguments?.identity===active.id
      &&['prepared','executing'].includes(pending.phase)&&!client.externalPending?.());
  }
  canQueueBoard(id,action){
    return this.view==='boards'&&!this.rotation?.active&&this.railReady&&this.admitsCarouselGesture()
      &&!!this.pageScope?.authority&&this.pageEntries.some(row=>row.id===id&&row.id!==ROTATION_BLANK_ID&&row.id!=='b34fa6e0-4d76-4fcb-9f82-51dad74b0001'
        &&(action!=='delete'||row.can_delete!==false)&&(action!=='move'||row.can_move!==false))
      &&this.getCarouselMutations().canAccept(id,'board',action);
  }
  async readQueuedBoard(source){
    const scope=this.pageScope,authority=source.authority;
    // The active page already proves lifecycle for ordinary boards. Originals
    // still need detail for their separate lifecycle and command selection.
    if(source.is_original===false&&source.id&&source.category_id&&typeof source.revision==='string'&&/^[0-9]+$/.test(source.revision)
      &&scope?.trashed===false&&scope.generation===source.generation&&authority&&scope.authority
      &&scope.authority.collection===authority.collection&&scope.authority.policy_revision===authority.policy_revision)
      return source;
    return libraryDetail(this.client,source);
  }
  enqueueBoardMutation(id,action,target=null,gesture=null){
    if(!this.canQueueBoard(id,action))return false;
    const baseline=this.pageEntries.find(row=>row.id===id),scope=this.pageScope,authority=scope.authority,epoch=this.epoch,session=this.librarySession;
    if(gesture&&(gesture.revision!==baseline.revision||gesture.category_id!==baseline.category_id))return false;
    const destination=action==='move'?this.categoryPage.entries.find(row=>row.id===target?.id):null;
    if(action==='move'&&(!target?.id||target.id===baseline.category_id||!destination&&target.id!==this.savedId))return false;
    const current=()=>!this.client.unresolved&&this.epoch===epoch&&this.librarySession===session&&this.library.open&&this.workspace.isConnected
      &&this.view==='boards'&&!this.rotation?.active&&this.pageScope?.category_id===scope.category_id
      &&this.pageScope?.authority?.collection===authority.collection&&this.pageScope.authority.policy_revision===authority.policy_revision
      &&this.pageEntries.some(row=>row.id===id&&row.revision===baseline.revision&&row.category_id===baseline.category_id
        &&row.is_original===baseline.is_original&&(action==='delete'?row.can_delete!==false:row.can_move!==false))
      &&(!destination||this.categoryPage.entries.some(row=>row.id===destination.id&&row.revision===destination.revision));
    const accepted=this.getCarouselMutations().enqueue({id,client:this.client,type:'board',action,current,ordinary:baseline.is_original===false,run:()=>{
      const source={...baseline,kind:'item',generation:this.pageScope.generation,authority};
      return action==='move'?this.applyDrop(source,target,true):this.changeItem('delete',null,source);
    }});
    if(accepted&&action==='move')this.advanceMovedBoardSelection(id);
    return accepted;
  }
  advanceMovedBoardSelection(id){
    if(this.selected?.id!==id)return;
    const index=this.pageEntries.findIndex(row=>row.id===id),candidates=[...this.pageEntries.slice(index+1),...this.pageEntries.slice(0,index).reverse()];
    const next=this.thumbnailScope===this.pageScope&&candidates.find(row=>this.thumbnailPayloads?.has(row.id)&&this.carouselMutations?.active?.id!==row.id&&!this.carouselMutations?.pending.some(job=>job.type==='board'&&job.id===row.id));
    if(!next){this.clearSelection();return;}
    this.selected=this.thumbnailPayloads.get(next.id);
    for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed',String(row.dataset.item===next.id));
    this.board(q(this.library,'[data-detail]'),this.selected.message);this.drawGraphicColors();
  }
  applyDrop(source,target,queued=false) {return this.run(this.library,async valid=>{
    if(source.kind==='item'&&target.kind==='move'){
      const item=queued?await this.readQueuedBoard(source):await libraryDetail(this.client,source);valid();if(item.id!==source.id||item.revision!==source.revision||libraryTrashed(item)||item.category_id!==source.category_id)throw libraryError('stale_revision');
      const action=libraryItemCommand('move',item,source.generation);
      const requestDelta=this.client.owned&&['move','move_original'].includes(action.command)&&this.view==='boards'&&!this.rotation?.active
        &&(this.pageScope?.category_id===null||this.pageScope?.category_id===source.category_id)
        &&this.pageScope?.generation===source.generation;
      const options=source.authority?{requestDelta,expectedGeneration:source.generation,
        expectedCollection:source.authority.collection,expectedPolicyRevision:source.authority.policy_revision}:requestDelta?{requestDelta:true}:undefined;
      const result=await this.mutation(action.command,{...action.args,category_id:target.id},valid,options);
      if(requestDelta&&result?.status==='committed'&&await this.applyBoardMoveDelta(source,target,result,valid,queued)){
        this.railFocus=q(this.library,'[data-category]').value;
        q(this.library,'[data-status]').textContent='';
        return;
      }
    }else{
      const category=source.kind==='item'?source.scope:null;if(source.kind==='item'&&!category)throw libraryError('invalid_order');
      const categoryScope=source.kind==='category'?this.captureCategoryScope():null;
      const orderClient=categoryScope?.records?.client??this.client;
      const snapshot=await libraryOrder(orderClient,source.kind==='category'?'page_categories':'page_items',source.kind==='category'?{}:{category_id:category,trashed:false},valid);
      if(snapshot.generation!==source.generation)throw libraryError('stale_generation');
      if(snapshot.entries.find(entry=>entry.id===source.id)?.revision!==source.revision||(target.revision&&snapshot.entries.find(entry=>entry.id===target.id)?.revision!==target.revision))throw libraryError('stale_revision');
      const identities=insertLibraryIdentity(snapshot.entries,source.id,target.id,target.after,source.kind==='category'?this.savedId:null);if(!identities)return;
      if(source.kind==='category'){
        const baseline=this.boardNavigation?null:this.categoryPage,selector=q(this.library,'[data-category]'),selected=selector.value;
        if(baseline?.generation===snapshot.generation&&baseline.entries.some(row=>row.id===source.id)&&[...selector.options].some(option=>option.value===source.id)){
          const ranks=new Map(identities.map((id,index)=>[id,index]));
          this.categoryReorderPreview={baseline,page:{...baseline,entries:[...baseline.entries].sort((a,b)=>ranks.get(a.id)-ranks.get(b.id))}};
          selector.value=source.id;this.drawCategoryRail(true);
        }
        try{if(await this.changeBoardCategory('reorder_categories',{identities,generation:snapshot.generation},valid,categoryScope)){this.railFocus=source.id;this.focusAfter=this.library;return;}}
        catch(error){if(this.categoryReorderPreview&&this.categoryReorderPreview.baseline===this.categoryPage){selector.value=selected;this.categoryReorderPreview=null;this.drawCategoryRail(true);}throw error;}
        finally{this.categoryReorderPreview=null;}
      }else await this.mutation('reorder_items',{category_id:category,identities,generation:snapshot.generation},valid);
    }
    if(source.kind==='category'&&this.boardNavigation)return this.refreshCategory(valid,source.id);
    await this.categories(this.library,null,valid);
    if(source.kind==='category'){q(this.library,'[data-category]').value=source.id;this.railFocus=source.id;}
    await this.items(null,valid,this.galleryOffset||0);
    if(target.kind==='move')this.railFocus=q(this.library,'[data-category]').value;
    if(target.kind==='item'&&this.view==='boards'){
      const entry=this.pageEntries.find(item=>item.id===source.id),row=[...this.library.querySelectorAll('[data-item]')].find(button=>button.dataset.item===source.id);
      if(entry&&row){const detail=await libraryDetail(this.client,entry);valid();if(detail.revision!==entry.revision||libraryTrashed(detail))throw libraryError('stale_revision');this.selected=detail;row.setAttribute('aria-pressed','true');this.board(q(this.library,'[data-detail]'),detail.message);this.drawGraphicColors();this.focusAfterElement=row;}
    }
    q(this.library,'[data-status]').textContent='';
  });}
  openNewCategory(source) {return this.run(this.library,async valid=>{
    const authority=this.pageScope?.authority&&{...this.pageScope.authority},generation=source.generation??this.pageScope?.generation;
    this.assertBoardEditAuthority(authority);
    if(this.pageScope?.generation!==generation)throw libraryError('stale_generation');
    const item=source.kind?await this.readLibraryContext(source,valid):await libraryDetail(this.client,source);valid();if(item.id!==source.id||libraryTrashed(item)||item.revision!==source.revision)throw libraryError('stale_revision');
    this.assertBoardEditAuthority(authority);
    if(this.pageScope?.generation!==generation)throw libraryError('stale_generation');
    this.editAuthority=authority;
    this.editGeneration=generation;this.editMode='new-category';this.editTarget=item;this.edit.setAttribute('aria-label',ADD_CATEGORY_TITLE);q(this.edit,'h2').textContent=ADD_CATEGORY_TITLE;q(this.edit,'[data-rename-field]').hidden=false;q(this.edit,'[data-name-label]').hidden=true;q(this.edit,'[data-submit]').textContent=UI_LABELS.AddLibraryCategory;q(this.edit,'[data-submit]').classList.add('primary');q(this.edit,'[data-move-field]').hidden=true;const input=q(this.edit,'[data-library-name]');input.value='';input.setAttribute('aria-label',UI_LABELS.CategoryName);this.show(this.edit);input.focus();
  });}
  submitEdit() {
    if(this.editMode==='new-category'&&this.refreshCategoryNameFeedback(this.edit,q(this.edit,'[data-library-name]'),q(this.library,'[data-category]')))return;
    return this.run(this.edit,async valid=>{
    const action=libraryItemCommand(this.editMode,this.editTarget,this.editGeneration),args=action.args,create=this.editMode==='new-category';
    if(this.editMode==='rename'||create)args.name=this.names.normalize(q(this.edit,'[data-library-name]').value);else args.category_id=q(this.edit,'[data-category]').value;
    let options;
    if(create){
      const authority=this.editAuthority,generation=this.editGeneration,target=this.editTarget;
      const checkCurrent=()=>{valid();this.assertBoardEditAuthority(authority);
        if(this.editTarget!==target||this.pageScope?.generation!==generation)throw libraryError('stale_generation');};
      checkCurrent();
      options={expectedCollection:authority.collection,expectedPolicyRevision:authority.policy_revision,expectedGeneration:generation,checkCurrent};
    }
    const result=await this.mutation(action.command,args,valid,options);
    if(create){await this.categories(this.library,null,valid);const category=await this.client.get(result.references[0].id,'get_category');valid();const select=q(this.library,'[data-category]');if(![...select.options].some(option=>option.value===category.id))select.insertBefore(new Option(category.name,category.id),[...select.options].find(option=>option.value===this.savedId));select.value=category.id;}
    await this.items(null,valid);this.edit.close();
  });}
  drawCategoryRail(ready=false,pending=false) {
    if(this.noteLibraryOpener)return;
    this.getCategoryRail().draw(ready,this.savedBoardMoveCounts()??this.currentPeerBoardCounts(),pending);
  }
  connect(hass) {if(this.client.hass?.connection!==hass.connection){this.reset();}this.client.connect(hass);this.syncSaveAvailability();this.openButton.title=UI_LABELS.OpenLibraryTooltip;this.saveButton.title='Save the complete Playground to the permanent Library';}
  disconnect() {this.reset();this.client.disconnect();this.openButton.disabled=this.saveButton.disabled=true;}
  reset(){
    this.stopBoardCountWatch();
    this.libraryLayout?.retire();
    this.deferredBoardMove=this.deferredBoardDelete=null;
    this.clearInlineLibraryPreview();
    this.boardListRows=this.boardListContext=null;
    this.thumbnailVisuals=this.thumbnailPayloads=null;
    this.carouselMutations?.clear();
    this.client.cancelReads?.();
    this.advanced?.retire();
    this.policyWatch?.cancel();
    this.boardPresentation?.retirePage();
    this.recordRotations?.clear();
    this.rotation?.invalidate?.();
    this.workOwner=null;
    this.working=false;
    for(const control of this.library.querySelectorAll('[data-library-busy]'))
      control.removeAttribute('data-library-busy');
    this.ownedUi?.cancel();
    this.listTypeAhead=null;
    this.cancelLibraryHover();
    this.patternState=this.patternPreview=null;
    this.categorySelection=this.itemSelection=null;
    this.closeLibraryContext(false);
    this.closeInlineCategory(false);
    this.closeInlineSaved(false);
    this.focusAfterElement=null;
    this.clearDrag();
    this.libraryRecovery?.retire();
    this.epoch++;
    this.resetting=true;
    const dialogs=[this.categoryCreate,this.categoryEdit,this.categoryDelete,this.purge,
      this.overwrite,this.edit,this.save,this.library];
    for(const dialog of dialogs){
      if(!dialog?.open)continue;
      dialog.suppressClose=true;
      dialog.close();
    }
    this.resetting=false;
    this.capture=this.target=this.selected=this.categoryTarget=null;
    this.categoryPage=this.pageScope=null;
    this.pageEntries=[];
    this.galleryReady=this.railReady=false;
    this.railFocus=undefined;
    q(this.library,'[data-items]')?.replaceChildren?.();
    q(this.library,'[data-detail]')?.replaceChildren?.();
    this.categoryRail?.clear(this.flagshipRailSource);
    this.undo=[];
  }
  markNameError(dialog,code) {
    if(!['duplicate_name','duplicate_category','protected_name','invalid_library_name'].includes(code))return;
    const input=dialog===this.library?(this.inlineSaved?.input||this.inlineCategory?.input):dialog.querySelector('[data-library-name],[data-category-name]');
    if(!input)return;setFieldError(input,ERRORS[code]||ERRORS.invalid_library_name);dialog.dataset.validationError=code;this.focusAfterElement=input;
  }
  reportInlineDuplicate(dialog,code) {
    const editing=this.inlineSaved;
    if(code!=='duplicate_name'||dialog!==this.library||!editing||this.client.unresolved)return false;
    editing.duplicate=true;
    editing.input.setAttribute('aria-invalid','true');
    editing.element.dataset.invalid='true';
    this.focusAfterElement=editing.input;
    return true;
  }
  getDialogLifecycle() {
    return this.dialogLifecycle??=new LibraryDialogLifecycle({state:()=>({working:this.working,resetting:this.resetting,connected:this.workspace.isConnected,hasConnection:Boolean(this.client.hass)}),
      retire:dialog=>this.retireLibraryDialog(dialog),changed:()=>{if(this.library?.open)this.buttons();}});
  }
  retireLibraryDialog(dialog) {
    if(dialog===this.library&&this.noteLibraryOpener){
      const trigger=this.noteLibraryOpener;
      this.endNoteLibrary();
      return trigger;
    }
    if(dialog===this.library){
      this.boardPresentation?.retirePage();
      this.retireSavedMoveBrowsing();
      this.deletedBoardFlight=null;
      this.deferredBoardMove=this.deferredBoardDelete=null;
      this.libraryLayout?.retire();
      this.categorySelection=this.itemSelection=this.listTypeAhead=null;
      this.closeLibraryContext(false);this.closeInlineCategory(false);this.closeInlineSaved(false);this.cancelLibraryHover();
    }
    const editing=dialog===this.categoryCreate?this.categoryEditing:null;
    if(dialog===this.categoryCreate){this.categoryEditing=null;this.categoryCreationScope=null;}
    this.epoch++;
    this.client.cancelReads?.();
    if(dialog===this.library){this.boardListRows=this.boardListContext=null;this.clearInlineLibraryPreview();this.thumbnailVisuals=this.thumbnailPayloads=null;this.carouselMutations?.clear();this.policyWatch?.cancel();this.recordRotations?.clear();this.pageScope=null;this.undo=[];this.selected=null;q(dialog,'[data-items]').replaceChildren();q(dialog,'[data-detail]').replaceChildren();}
    if(dialog===this.save)this.capture=null;
    if(dialog===this.overwrite){this.target=null;q(dialog,'[data-existing]').replaceChildren();q(dialog,'[data-existing-name]').textContent='';}
    if(dialog===this.edit)this.editTarget=this.editAuthority=null;if(dialog===this.purge)this.libraryRecovery?.retire();
    if([this.categoryEdit,this.categoryDelete].includes(dialog)){this.categoryTarget=null;if(dialog===this.categoryDelete)q(dialog,'[data-category-summary]').textContent='';}
    if(dialog===this.categoryCreate){
      if(editing&&this.inlineSaved===editing){editing.epoch=this.epoch;return this.library.open?(editing.select.selectionPickerTrigger??editing.select):null;}
      const parent=this.categoryParent||this.library;return parent.open?q(parent,parent===this.save?'[data-category]':'[data-add-category]'):null;
    }
    const parent=dialog===this.overwrite?this.save:[this.edit,this.purge,this.categoryEdit,this.categoryDelete].includes(dialog)?this.library:null;
    return parent?.open?q(parent,'[data-close]'):dialog===this.library&&this.loaded?this.workspace.input:dialog===this.library?this.openButton:this.saveButton;
  }
  dialog(title,body,attribute) {
    const dialog=this.getDialogLifecycle().create(title,body,attribute);
    q(dialog,'[data-retry-library]').onclick=()=>this.run(dialog,async valid=>{const status=await this.client.status(true);valid();if(status.state!=='ready')throw libraryError(status.error);if(dialog===this.library&&!this.client.unresolved){await this.items(null,valid);return;}q(dialog,'[data-status]').textContent='Library storage admitted. Check the original outcome before repeating a change.';});
    if(attribute!=='data-permanent-library')q(dialog,'[data-reconcile]').onclick=()=>this.reconcileDialog(dialog);
    this.workspace.shadowRoot.append(dialog);return dialog;
  }
  reconcileDialog(dialog){
    return this.run(dialog,async valid=>{const result=await this.client.reconcile();valid();if(result.status==='pending'){q(dialog,'[data-status]').textContent='No committed outcome was found. Review the current Library before acknowledging; this action will not be resent.';}else await this.confirmRecovered(dialog,result,valid);});
  }
  runSurfaceAction(action){
    if(action==='refresh')return this.retryVisibleLibrary();
    if(action==='previous'||action==='next')return this.getLibraryNavigation().pageBoardCarousel(action==='previous'?-1:1);
    const records=this.noteLibraryOpener?this.boardPresentation:null;
    // Category commands retain their own original even while the typed list is visible.
    const recovery=records&&!this.client.unresolved?records:null;
    switch(action){
      case 'load':return (records??this).loadSelected();
      case 'reconcile':return recovery?recovery.change('reconcile'):this.reconcileDialog(this.library);
      case 'acknowledge':return recovery?recovery.acknowledgeOriginal():this.ownedUi.reviewCurrent(this.library);
      case 'delete_selected':return records?records.changeSelection(action):this.openSavedDeletion();
      case 'restore_selected':return records?records.changeSelection(action):this.openBulkRecovery();
      case 'purge_selected':return records?records.changeSelection(action):this.openBulkPurge();
    }
  }
  show(dialog) {
    if(dialog===this.library){
      if(!dialog.open)this.libraryLayout?.retire();
      if(this.libraryProductTitle)this.libraryProductTitle.textContent=this.noteLibraryOpener?'Note':'Flagship';
    }
    this.client.cancelReads?.();this.listTypeAhead=null;this.cancelLibraryHover();this.closeLibraryContext(false);this.closeInlineCategory(false);this.closeInlineSaved(false);this.epoch++;q(dialog,'[data-error]').textContent=q(dialog,'[data-status]').textContent='';delete dialog.dataset.validationError;for(const input of dialog.querySelectorAll('input[aria-invalid]'))setFieldError(input);if(dialog===this.overwrite&&this.save?.open){q(this.save,'[data-error]').textContent=BOARD_LABELS.SaveMessageNameExists;this.save.dataset.validationError='duplicate-name';this.markNameError(this.save,'duplicate_name');}this.getDialogLifecycle().present(dialog);this.focusAfter=dialog;if(this.workOwner)this.workOwner.focusEpoch=this.epoch;this.buttons();
  }
  async run(dialog,operation,{readOnly=false}={}) {
    if(this.working)return;
    // Capture before controls notify their observers. Foreground intent retires
    // optional stages, while the already dispatched read and recovery drain.
    const precedingObservation=this.libraryObservation;
    this.libraryObservationRevision=(this.libraryObservationRevision??0)+1;
    this.libraryObservationRetry?.abort();
    this.recordSelectionReads?.retire();
    this.recordRotations?.retireWindow(true);
    this.rotation?.browser?.retirePreview(true);
    // Keep verified pixels steady while admission disables interaction. Controls
    // already unavailable retain their normal dimming; this is not an enablement.
    const steady=dialog===this.library?[...dialog.querySelectorAll('button,select')].filter(control=>!control.disabled):[];
    for(const control of steady)control.setAttribute('data-library-busy','');
    const owner={};
    this.workOwner=owner;
    this.cancelLibraryHover();
    this.closeLibraryContext(false);
    if(!this.carouselMutations?.active||this.drag?.id===this.carouselMutations.active.id)
      this.clearDrag();
    this.working=true;
    delete dialog.dataset?.validationError;
    const epoch=this.epoch;
    const valid=()=>{
      if(!this.workspace.isConnected||!dialog.open||epoch!==this.epoch||this.workOwner!==owner)
        throw libraryError('library_session_changed');
    };
    q(dialog,'[data-error]').textContent='';
    this.buttons();
    const finishQueue=readOnly?beginLibraryTiming('read-queue'):()=>{};
    try{
      await precedingObservation;
      await this.policyWatch?.drain();
      valid();
      if(this.hoverTask){
        await this.hoverTask;
        valid();
      }
      finishQueue();
      await operation(valid);
      return true;
    }catch(error){
      if(dialog.open&&epoch===this.epoch&&error.code!=='owned_cancelled'
        &&!this.reportInlineDuplicate(dialog,error.code)){
        if(dialog===this.library)reportWorkspaceReadFailure('library',error);
        this.markNameError(dialog,error.code);
        const fallback=readOnly?'Library could not be refreshed. Try Refresh.':
          'Library operation not confirmed. Refresh, then check the original outcome before repeating a change.';
        const renameCollision=error.code==='duplicate_name'&&dialog===this.edit&&this.editMode==='rename';
        const message=renameCollision?UI_LABELS.SaveMessageRenameCollision:ERRORS[error.code]||fallback;
        q(dialog,'[data-error]').textContent=message+(error.bulkProgress?' '+bulkFailureText(error.bulkProgress):'');
      }
    }finally{
      finishQueue();
      this.finishWork(owner,epoch,steady);
    }
  }
  finishWork(owner,epoch,steady){
    // A reset can admit work on another connection while this read settles.
    // Its late completion must not unlock controls or consume the new focus.
    if(this.workOwner!==owner)return;
    this.workOwner=null;this.working=false;this.buttons();for(const control of steady)control.removeAttribute('data-library-busy');
    const focus=this.focusAfter,element=this.focusAfterElement?.selectionPickerTrigger??this.focusAfterElement,railFocus=this.railFocus;this.focusAfter=this.focusAfterElement=null;this.railFocus=undefined;
    if(epoch!==this.epoch&&owner.focusEpoch!==this.epoch)return;
    if(element?.isConnected&&!element.disabled&&this.workspace.isConnected&&(!focus?.open||focus.contains(element))){
      // A page append can retain Library focus without requesting a dialog change.
      element.focus({preventScroll:focus===this.library||Boolean(this.library?.contains?.(element))});
      if(element===this.inlineCategory?.input||element===this.inlineSaved?.input)element.select();
    }
    else if(focus?.open&&this.workspace.isConnected){const railButton=focus===this.library&&railFocus!==undefined?[...focus.querySelectorAll('[data-category-id]')].find(button=>button.dataset.categoryId===railFocus&&!button.disabled):null;if(railButton)railButton.focus({preventScroll:true});else((focus===this.library&&this.rotation?.active?this.rotation.tab:null)||q(focus,[this.save,this.categoryEdit].includes(focus)||(focus===this.edit&&this.editMode==='new-category')?'[data-library-name]':focus===this.library?`[data-view="${this.view}"]`:'[data-close]')).focus();}
  }
  validName(value) {try{this.names.normalize(value);return true;}catch{return false;}}
  syncRecoveryControls(dialog) {
    const unresolved=this.client.unresolved&&!this.client.externalPending?.()
      &&!(dialog===this.library&&this.savedMoveExecuting);
    q(dialog,'[data-retry-library]').hidden=!unresolved&&(dialog===this.library&&Boolean(this.refreshRecovery)||!!dialog.dataset?.validationError||!q(dialog,'[data-error]').textContent);
    q(dialog,'.outcome').hidden=dialog===this.library?!unresolved:!unresolved&&q(dialog,'[data-retry-library]').hidden;
  }
  get canOpenEditorLibrary() {
    const note=this.workspace?.notePlayground;
    return Boolean(!this.working&&this.client.hass&&this.client.hass.connection?.connected!==false
      &&(!note?.active||note.canBrowse));
  }
  syncSaveAvailability() {
    const blocked=!this.canOpenEditorLibrary,records=this.capture?.records;
    this.openButton.disabled=this.saveButton.disabled=blocked;
    const locked=blocked||this.client.unresolved||records?.client.unresolved||records?.changing||records?.saveLookup
      ||this.capture&&!this.isCurrentCapture(this.capture);
    q(this.save,'[data-submit]').disabled=Boolean(locked||!this.validName(q(this.save,'[data-library-name]').value));
    q(this.overwrite,'[data-submit]').disabled=Boolean(locked);
  }
  buttons() {
    if(bulkDiagnosticEnabled(this)){this.bulkDiagnostic??=new LibraryBulkDiagnostic(this);this.bulkDiagnostic.sync();}
    else this.bulkDiagnostic?.disable();
    if(this.noteLibraryOpener){
      if(this.advanced?.active)this.advanced.sync();
      this.syncBoardCategoryControls();
      this.rotation?.sync();
      this.recordRotations?.sync();
      this.tabNavigation.sync();
      this.syncSaveAvailability();
      return;
    }
    void this.continuousBoards?.resume();
    this.refreshRecovery?.sync();
    const unresolved=this.client.unresolved;
    const writeBlocked=libraryWriteBlocked(this);
    q(this.save,'[data-close]').textContent=q(this.overwrite,'[data-close]').textContent=unresolved?'Close':'cancel';q(this.save,'[data-close]').hidden=q(this.overwrite,'[data-close]').hidden=unresolved;
    // These surfaces already decide which controls are available for browsing.
    // A generic reset here would toggle their disabled style twice per update.
    const editor=this.rotation;
    const ownedControls=editor?.active?[editor.host,editor.browser?.host,editor.navigation?.host,
      editor.rotationsNav,editor.layout?.footer,editor.target?.parentElement,editor.notice]:[];
    if(this.recordRotations?.active())ownedControls.push(this.recordRotations.nav,this.recordRotations.host);
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryCreate,this.categoryEdit,this.categoryDelete].filter(Boolean)){
      for(const control of dialog.querySelectorAll('button,select')){
        if(dialog===this.library&&control.dataset?.categoryId!==undefined)continue;
        if(dialog===this.library&&control.dataset?.addCategory!==undefined)continue;
        if(dialog===this.library&&control.dataset?.savedAction!==undefined)continue;
        if(dialog===this.library&&control.matches?.('.library-tabs [data-view],.library-tabs [data-rotation-tab]'))continue;
        if(!ownedControls.some(host=>host?.contains?.(control))&&control.disabled!==this.working)control.disabled=this.working;
      }
      for(const input of dialog.querySelectorAll('input'))input.readOnly=this.working;
      q(dialog,'[data-reconcile]').hidden=!unresolved||!this.client.pending;
      if(unresolved)for(const button of dialog.querySelectorAll('[data-submit],[data-delete],[data-restore],[data-purge],[data-rename],[data-move],[data-keep-category]'))button.disabled=true;
    }
    const categoryId=q(this.library,'[data-category]').value,categoryLocked=writeBlocked||!categoryId||categoryId===this.savedId||this.view==='deleted';
    for(const action of ['rename','remove','up','down'])q(this.library,`[data-category-${action}]`).disabled=categoryLocked;
    for(const direction of ['up','down'])q(this.library,`[data-item-${direction}]`).disabled=writeBlocked||!categoryId||!this.selected||this.view==='deleted';
    q(this.categoryEdit,'[data-submit]').disabled=writeBlocked||!this.categoryTarget||!this.validName(q(this.categoryEdit,'[data-library-name]').value);
    this.syncSaveAvailability();
    this.syncBoardCategoryControls();
    const editName=q(this.edit,'[data-library-name]'),editConflict=this.edit.open&&this.editMode==='new-category'&&this.refreshCategoryNameFeedback(this.edit,editName,q(this.library,'[data-category]'));
    q(this.edit,'[data-submit]').disabled=writeBlocked||(['rename','new-category'].includes(this.editMode)&&!this.validName(editName.value))||editConflict;
    q(this.edit,'[data-name-label]').hidden=this.editMode==='new-category';q(this.edit,'[data-submit]').textContent=this.editMode==='new-category'?SAVE_CATEGORY_ADD:this.editMode==='rename'?UI_LABELS.Save:'Apply';q(this.edit,'[data-submit]').classList.toggle('primary',['new-category','rename'].includes(this.editMode));
    this.syncBoardCategoryNavigation();
    if(this.inlineSaved){const editing=this.inlineSaved;editing.input.readOnly=this.working||unresolved;const categoryDisabled=Boolean(this.working||unresolved||editing.stale);if(editing.select.disabled!==categoryDisabled){editing.select.disabled=categoryDisabled;editing.select.syncSelectionPicker?.();}editing.save.disabled=this.working||unresolved||editing.stale||editing.duplicate||!this.validName(editing.input.value)||!editing.select.value||editing.originalName===this.names.normalize(editing.input.value)&&editing.originalCategory===editing.select.value;q(editing.element,'[data-inline-cancel]').disabled=this.working;}
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryCreate,this.categoryEdit,this.categoryDelete].filter(Boolean))this.syncRecoveryControls(dialog);
    this.syncSavedRowActions();
    this.syncDeletedRowActions();
    this.recordSelectionReads?.sync();
    const isBoardsView=this.view==='boards';this.syncCarouselButtons();
    q(this.library,'[data-carousel-prev]').title=BOARD_LABELS.PreviousBoard;q(this.library,'[data-carousel-next]').title=BOARD_LABELS.NextBoard;
    q(this.library,'[data-carousel-prev]').setAttribute('aria-label',BOARD_LABELS.PreviousBoard);q(this.library,'[data-carousel-next]').setAttribute('aria-label',BOARD_LABELS.NextBoard);
    q(this.library,'[data-delete]').title=BOARD_LABELS.DeleteGraphicTooltip;q(this.library,'[data-load]').title=BOARD_LABELS.ApplyGraphicTooltip;
    for(const row of this.library.querySelectorAll('[data-item]')){
      const queued=isBoardsView&&this.isCarouselMutationPending(row.dataset.item);
      if(isBoardsView)this.paintPendingBoard(row,queued);
      if(queued){row.disabled=true;row.draggable=false;continue;}
      if(isBoardsView&&this.rotation?.active){
        row.disabled=(!canReadLibraryPresentation(this)&&this.itemSelection?.row!==row)||!this.galleryReady;
        continue;
      }
      const canMove=isBoardsView&&this.canQueueBoard(row.dataset.item,'move'),canDelete=isBoardsView&&this.canQueueBoard(row.dataset.item,'delete');
      if(canMove||canDelete){row.disabled=!this.galleryReady;row.draggable=canMove&&!row.disabled;continue;}
      row.disabled=(this.working&&this.itemSelection?.row!==row&&!(this.canBrowseBoardGallery||this.canNavigateRecordsDuringSavedMove&&this.pageScope?.authority))||(isBoardsView&&!this.galleryReady);
      row.draggable=(!isBoardsView||!this.client.owned)&&!this.working&&!row.disabled&&!unresolved&&this.railReady&&this.view!=='deleted';
    }
    for(const action of ['load','delete','restore','purge','rename','move']){const button=q(this.library,`[data-${action}]`);button.hidden=this.view!=='boards'||['restore','purge','rename','move'].includes(action)||action==='delete'&&this.selected?.is_original&&['b34fa6e0-4d76-4fcb-9f82-51dad74b0001',ROTATION_BLANK_ID].includes(this.selected.id);
      button.disabled=action==='load'&&!this.rotation?.active
        ? !this.canUseBoardDraft(this.selected) : writeBlocked||!this.selected;}
    if(this.inlineSaved)for(const action of ['load','delete','rename','move'])q(this.library,`[data-${action}]`).disabled=true;
    if(this.recoveryInstalled){const deleted=this.view==='deleted',count=this.deletedSelection?.size||0,multiple=deleted&&count>1;
      const saved=this.view==='saved',savedCount=this.savedSelection?.size||0,savedMultiple=saved&&savedCount>1,deleteSaved=q(this.library,'[data-delete-selected]');
      deleteSaved.hidden=!savedMultiple;deleteSaved.disabled=this.working||unresolved||Boolean(this.inlineSaved);
      if(savedMultiple){for(const action of ['load','delete','rename','move'])q(this.library,`[data-${action}]`).hidden=true;}
      if(saved&&this.recordRotations?.savedDrag)for(const row of this.library.querySelectorAll('[data-saved-row]'))row.draggable=this.recordRotations.savedDrag.ready();
      for(const action of ['restore','purge','load'])if(multiple)q(this.library,`[data-${action}]`).hidden=true;
      const selected=q(this.library,'[data-restore-selected]');
      const purge=q(this.library,'[data-purge-selected]');
      const status=q(this.library,'[data-recovery-selection]');
      selected.hidden=purge.hidden=!multiple;
      selected.disabled=this.working?!this.queuedBulkDeletedTargets(false)?.length:unresolved;
      const restoreOnly=this.client.owned
        &&!this.pageEntries.some(entry=>entry.is_original!==true&&this.deletedSelection?.has(entry.id));
      purge.disabled=(this.working?!this.queuedBulkDeletedTargets(true)?.length:unresolved)||restoreOnly;
      purge.title=restoreOnly?BOARD_LABELS.BundledRestoreOnly:UI_LABELS.PermanentlyDeleteSelectedBoards;
      status.hidden=true;status.textContent='';
      if(['restore-selected','purge-selected','delete-selected'].includes(this.purgeMode))q(this.purge,'[data-submit]').disabled=this.working||unresolved||!this.bulkCapture;
    }
    this.syncGraphicPatternControls();
    libraryTrashButtons(this.library);
    libraryTrashButtons(this.contextChoices);
    const submit=q(this.purge,'[data-submit]');submit.classList.remove('delete-button');submit.classList.toggle('primary',['restore-selected','restore'].includes(this.purgeMode));this.purge.dataset.restoreOriginal=String(['restore-selected','restore'].includes(this.purgeMode));submit.setAttribute('aria-label',submit.textContent);submit.title=submit.textContent;
    if(!['restore-selected','restore'].includes(this.purgeMode)&&!submit.textContent.startsWith('Restore')){submit.classList.add('delete-button');submit.setAttribute('data-icon-only','false');}
    trashButton(q(this.categoryDelete,'[data-submit]'),'Delete items',{iconOnly:false});
    this.ownedUi?.sync();
    this.watchOwnedLibrary();
    this.policyWatch?.poke();
    this.rotation?.sync();
    this.recordRotations?.sync();
    if(!this.working&&!this.client.unresolved)for(const row of this.library.querySelectorAll('[data-saved-move-pending]')){
      row.inert=false;
      delete row.dataset.savedMovePending;
    }
    this.advanced?.sync();
    this.syncLibraryTabAvailability();
    this.recoverySurface?.sync();
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryCreate,this.categoryEdit,this.categoryDelete])syncDialogChrome(dialog);
    if(moveBenchmarkEnabled(this)){this.moveBenchmark??=new LibraryMoveBenchmark(this);this.moveBenchmark.sync();}
    else if(this.moveBenchmark)this.moveBenchmark.root.hidden=true;
  }
  syncBoardCategoryNavigation(){
    for(const button of this.library.querySelectorAll('[data-category-id]')){
      const disabled=(this.boardCategoryNavigationBusy||!this.railReady)&&this.categorySelection?.row!==button;
      if(button.disabled!==disabled)button.disabled=disabled;
      button.draggable=!this.working&&!disabled&&!this.client.unresolved&&this.view!=='deleted'
        &&Boolean(button.dataset.categoryId)&&button.dataset.categoryId!==this.savedId
        &&this.inlineCategory?.identity!==button.dataset.categoryId
        &&this.categoryPage?.entries.some(entry=>entry.id===button.dataset.categoryId)===true;
    }
  }
  watchOwnedLibrary(){
    if(!this.client.owned||!this.library.open||!this.pageScope){
      this.policyWatch?.cancel();this.watchBoardCategoryCounts();return;
    }
    this.policyWatch??=new LibraryPolicyWatch({
      read:()=>this.client.ownedPolicy(),blocked:()=>this.working||this.client.busy||!!this.hoverTask||!!this.carouselMutations?.active,
      contentBlocked:()=>this.working||this.client.busy||!!this.drag||!!this.inlineSaved||!!this.inlineCategory
        ||Boolean(this.client.unresolved&&this.bulkSequence?.inFlight?.pending&&this.bulkSequence.inFlight.pending===this.client.pending)
        ||[this.save,this.overwrite,this.edit,this.purge,this.categoryCreate,this.categoryEdit,this.categoryDelete,this.contextMenu].some(dialog=>dialog?.open),
      subscribe:options=>this.workspace?.capabilities?.observation_version===1?watchRefresh(this.workspace,{scope:'library',invalidated:()=>this.retireLibraryReviews(),...options}):null,
      validateDeferred:(context,policy)=>this.validateDeferredVisibility(context,policy),
      current:({epoch,session,scope})=>this.library.open&&epoch===this.epoch&&session===this.librarySession&&scope===this.pageScope,
      revoked:diagnostic=>this.invalidateOwnedLibrary(
        ['library_not_ready','library_unavailable','library_store_missing'].includes(diagnostic?.reason)
          ? 'Library is unavailable. Retry when Home Assistant is ready.' : undefined,
        diagnostic),changed:(context,policy)=>this.refreshOwnedLibrary(context,null,policy)
    });
    this.policyWatch.start({epoch:this.epoch,session:this.librarySession,scope:this.pageScope,
      observedGeneration:()=>this.rotation?.boardPickerRefreshPending&&this.rotation.rotationsNav.open
        ?this.rotation.browser.verified?.generation:undefined});
    this.watchBoardCategoryCounts();
  }
  stopBoardCountWatch(){
    const owner=this.boardCountWatch;
    this.boardCountWatch=null;
    owner?.watcher?.stop();
  }
  watchBoardCategoryCounts(){
    if(!this.client.owned||!this.library.open
      ||this.workspace?.capabilities?.observation_version!==1){this.stopBoardCountWatch();return;}
    const previous=this.boardCountWatch;
    const authority=this.pageScope?.authority;
    if(previous?.current()&&(!authority||authority.collection===previous.authority.collection
      &&authority.policy_revision===previous.authority.policy_revision)){
      if(this.boardGalleryVisible)this.paintPeerBoardCounts();
      previous.watcher.poke();
      return;
    }
    this.stopBoardCountWatch();
    if(!authority||!this.boardGalleryVisible)return;
    const epoch=this.epoch,session=this.librarySession;
    const owner={authority,snapshot:null,current:()=>this.boardCountWatch===owner&&this.epoch===epoch
      &&this.librarySession===session&&this.library.open&&this.workspace.isConnected};
    const blocked=()=>!owner.current()||this.working||!!this.hoverTask||!!this.carouselMutations?.active;
    const check=()=>{if(blocked())throw libraryError('owned_cancelled');};
    const revoked=reason=>{if(owner.current())this.invalidateOwnedLibrary(undefined,{phase:'subscription',reason});};
    this.boardCountWatch=owner;
    owner.watcher=watchRefresh(this.workspace,{scope:'library',blocked,closed:revoked,
      read:async()=>{
        const finished=beginLibraryTiming('peer-board-counts');
        try{
          const snapshot=await this.client.boardCategoryCounts(authority,check);check();
          const known=[owner.snapshot?.generation,this.pageScope?.authority?this.pageScope.generation:undefined]
            .filter(value=>value!==undefined);
          if(known.some(generation=>BigInt(generation)>=BigInt(snapshot.generation)))return;
          owner.snapshot=snapshot;
          if(this.boardGalleryVisible)this.paintPeerBoardCounts();
          finished();
        }catch(error){
          if(['connected_unauthorized','unauthorized','library_session_changed'].includes(error?.code))revoked(error.code);
          else if(error?.code==='library_busy'||error?.code==='owned_cancelled')return false;
        }finally{if(owner.current())this.policyWatch?.poke();}
      }});
  }
  currentPeerBoardCounts(){
    if(!this.boardGalleryVisible)return null;
    const owner=this.boardCountWatch,snapshot=owner?.snapshot;
    if(snapshot&&owner.current()&&(!this.categoryPage||BigInt(snapshot.generation)>=BigInt(this.categoryPage.generation)))
      return snapshot;
    return null;
  }
  paintPeerBoardCounts(){
    if(this.noteLibraryOpener)return;
    const snapshot=this.savedBoardMoveCounts()??this.currentPeerBoardCounts();
    if(snapshot)this.getCategoryRail().paintActiveCounts(snapshot);
  }
  savedBoardMoveCounts(){
    const page=this.categoryPage;
    const savedBoards=this.view==='saved'&&this.categoryUsersOnly&&this.recordRotations?.section!=='rotations';
    if(!(savedBoards||this.boardGalleryVisible)||!page||this.savedMoveBrowsing?.kind!=='boards')return null;
    const baseline=this.currentPeerBoardCounts()??{generation:page.generation,...page.counts,
      entries:Object.fromEntries(page.entries.map(row=>[row.id,row.active_count]))};
    const counts=this.savedMoveCategoryCounts('boards',baseline.generation,new Map(Object.entries({...baseline.entries,[this.savedId]:baseline.saved_active})));
    return counts?{...baseline,entries:Object.fromEntries(counts),saved_active:counts.get(this.savedId)??baseline.saved_active}:null;
  }
  retireLibraryReviews(){
    this.ownedUi?.cancel();
    const rotation=this.rotation;
    const dialogs=new Set([...(rotation?.reviewDialogs||[]),rotation?.reviewDialog]);
    // A commit can notify observers before its verified receipt reaches the browser.
    // Keep the submitted form until the writer settles and can adopt its delta.
    for(const dialog of dialogs)if(dialog&&dialog!==rotation.committingSaveDialog)dialog.close();
  }
  async validateDeferredVisibility({epoch,session,scope},policy){
    const current=()=>{if(epoch!==this.epoch||session!==this.librarySession||scope!==this.pageScope||!this.library.open||!this.workspace.isConnected)throw libraryError('owned_cancelled');};
    const before=await this.client.ownedPolicy();current();
    const sameAuthority=value=>value.collection===policy.collection&&value.policy_revision===policy.policy_revision;
    if(!sameAuthority(before))throw libraryError('connected_unauthorized');
    const records=new Map((this.pageEntries||[]).map(entry=>[entry.id,entry]));
    for(const entry of [this.selected,this.editTarget,this.target])if(entry?.id)records.set(entry.id,entry);
    const inlineRotation=this.inlineSaved?.kind==='rotation'?this.inlineSaved:null;
    if(this.inlineSaved?.identity&&!inlineRotation&&!records.has(this.inlineSaved.identity))
      records.set(this.inlineSaved.identity,{id:this.inlineSaved.identity});
    let bulkVisibility=null;
    const pending=this.bulkSequence?.inFlight?.pending;
    const rotationOriginal=this.client.unresolved&&pending&&pending===this.client.pending
      &&this.recordRotations?.active()&&this.recordRotations.section==='rotations'
      &&['rotation_delete_selected','rotation_restore_selected','rotation_purge_selected'].includes(pending.descriptor?.command)
      &&this.bulkSequence.command===pending.descriptor.command&&this.bulkSequence.matchesBatch(pending.descriptor);
    if(rotationOriginal){
      // The hidden Boards section is unrelated to this exact uncertain rotation
      // original. Hide retained rotation pixels until recovery instead of
      // scanning every board page; both enclosing authority proofs still run.
      this.recordRotations.deferVisibility();
    }else if(this.client.unresolved&&pending&&pending===this.client.pending){
      // Our uncertain lifecycle write can explain missing active/deleted rows,
      // but never authority loss. Verify current View-filtered metadata under
      // both policy proofs and hide changed pixels until original recovery.
      const rows=await readBulkBoardSelection(this.client,{collection:before.collection,policyRevision:before.policy_revision,generation:before.generation},{category_id:scope.category_id,trashed:scope.trashed,recent:true,...(scope.users_only?{users_only:true}:{})},current);
      bulkVisibility=new Map(rows.map(row=>[row.id,row]));
    }else{
      if(records.size>64)throw libraryError('operation_too_large');
      for(const entry of records.values()){const fresh=await libraryDetail(this.client,entry);current();if(!scope.trashed&&libraryTrashed(fresh))throw libraryError('connected_unauthorized');}
    }
    const editor=this.rotation,refresh=editor?.draftRefresh,capture=refresh?.begin({retainPixels:true});
    if(capture)await refresh.validate(capture,before,current);current();
    const rotations=new Map([...(editor?.browser?.records?.values()||[])].map(record=>[record.id,record]));
    if(inlineRotation)rotations.set(inlineRotation.identity,inlineRotation.entry);
    if(rotations.size>64)throw libraryError('operation_too_large');
    for(const record of rotations.values()){
      const fresh=await this.client.transport('request',{version:2,op:'rotation_metadata',collection:policy.collection,identity:record.id});current();
      if(fresh?.id!==record.id||typeof fresh.private!=='boolean'||fresh.ownership?.private!==fresh.private||fresh.trashed)throw libraryError('connected_unauthorized');
    }
    // Deleted's potentially large metadata catalog is not re-read behind an
    // editor. Hide its cached surface until its normal bounded refresh commits.
    this.recordRotations?.deferVisibility();
    const after=await this.client.ownedPolicy();current();if(!sameAuthority(after))throw libraryError('connected_unauthorized');
    if(after.generation!==before.generation)throw libraryError('stale_page');
    if(capture)refresh.commit(capture,current);
    if(bulkVisibility){
      this.cancelLibraryHover();this.clearInlineLibraryPreview();this.selected=null;
      for(const button of this.library.querySelectorAll('[data-item]')){
        const prior=records.get(button.dataset.item),fresh=bulkVisibility.get(button.dataset.item),row=button.closest('[data-saved-row],[data-deleted-row]')||button;
        row.hidden=!prior||!fresh||fresh.revision!==prior.revision||Boolean(fresh.is_original)!==Boolean(prior.is_original);
      }
    }
  }
  async refreshOwnedLibrary({epoch,session,scope},move=null,observedPolicy=null){
    const rotationBoardPicker=this.view==='boards'&&this.rotation?.active;
    const rotationBrowse=rotationBoardPicker&&this.rotation.rotationsNav?.open;
    if(!this.library.open||epoch!==this.epoch||session!==this.librarySession||scope!==this.pageScope
      ||(move?move!==this.savedMoveBrowsing||!(this.canBrowseBoardGallery
        ||rotationBrowse&&this.canBrowseSavedMove):this.working))return;
    if(this.recordRotations?.section==='rotations'&&this.recordRotations.active()){
      const generation=this.recordRotations.scope?.generation;
      const moveOnly=onlyLibraryMovesSince(observedPolicy,'boards',generation)
        ||onlyLibraryMovesSince(observedPolicy,'rotations',generation);
      await this.recordRotations.refreshVisibleCatalog({moveOnly});
      this.watchOwnedLibrary();
      return;
    }
    if(this.libraryObservation)return this.libraryObservation;
    const view=this.view,selected=this.selected,category=q(this.library,'[data-category]').value;
    const recordsSection=this.recordRotations?.section;
    const quietBoards=(view==='boards'&&(!this.rotation?.active||rotationBoardPicker))||(['saved','deleted'].includes(view)&&this.recordRotations?.section!=='rotations'
      &&typeof this.client.boardObservationPage==='function');
    const anchor=this.itemPageAnchor,backwards=this.itemBackwards,offset=this.galleryOffset;
    let applying=false,readTicket=null;
    const revision=this.libraryObservationRevision??0;
    const valid=()=>{if(revision!==(this.libraryObservationRevision??0)||!this.workspace.isConnected||!this.library.open||epoch!==this.epoch||session!==this.librarySession||view!==this.view||recordsSection!==this.recordRotations?.section||move&&(move!==this.savedMoveBrowsing||move.navigation||move.navigationTask||rotationBoardPicker&&!(rotationBrowse?this.rotation?.rotationsNav?.open:this.rotation?.boardsNav?.open))||!applying&&(category!==q(this.library,'[data-category]').value||scope!==this.pageScope||selected!==this.selected||anchor!==this.itemPageAnchor||backwards!==this.itemBackwards||offset!==this.galleryOffset)||applying&&readTicket!==null&&readTicket!==this.itemReadTicket)throw libraryError('owned_cancelled');};
    const task=(async()=>{
      try{
        if(observedPolicy&&await this.rotation?.retainBrowseAfterBoardMoves?.(observedPolicy,valid)){
          this.watchOwnedLibrary();
          return;
        }
        const rotationGeneration=this.rotation?.browser?.verified?.generation;
        if(rotationBrowse&&(move||onlyLibraryMovesSince(observedPolicy,'rotations',rotationGeneration))){
          await this.rotation.refreshRotationBrowse();
          valid();
          if(this.rotation.browser.authorized()&&this.rotation.navigation.generation!==scope.generation)
            this.rotation.boardPickerRefreshPending=true;
          this.watchOwnedLibrary();
          return;
        }
        const rotationMovesOnly=onlyLibraryMovesSince(observedPolicy,'rotations',scope.generation)?observedPolicy:null;
        if(rotationMovesOnly&&scope.authority&&this.advanceUnchangedBoardPage(
          {collection:scope.authority.collection,policyRevision:scope.authority.policy_revision,generation:scope.generation},
          {collection:rotationMovesOnly.collection,policyRevision:rotationMovesOnly.policy_revision,generation:rotationMovesOnly.generation},
          rotationMovesOnly))return true;
        const projected=observedPolicy&&quietBoards
          ?await this.preparePeerBoardUpdate(scope,observedPolicy,valid,selected):null;
        const prepared=quietBoards
          ?projected&&!rotationBoardPicker?projected:await this.prepareQuietBoardsRefresh(scope,valid,selected,{
            rotationBoardPicker,rotationMovesOnly,deferFrames:view==='boards',projected})
          :await this.prepareLibraryRefresh(scope,valid,selected);valid();
        if(!prepared)return;
        const list=q(this.library,'[data-items]');
        const restoreViewport=captureLibraryBoardViewport(list,this.library,this.workspace.shadowRoot);
        applying=true;q(this.library,'[data-category]').value=prepared.category??'';
        const applyingRead=this.items(prepared.cursor??null,valid,prepared.offset??this.galleryOffset,{authority:scope.authority,prepared,backwards:prepared.backwards===true,reason:'background'});readTicket=this.itemReadTicket??null;await applyingRead;valid();
        if(view==='boards'){
          const point=prepared.deferredFrames?prepared.selection:prepared.selection??selected;
          const next=(prepared.category??null)===scope.category_id&&selected&&point?.id===selected.id
            &&this.pageEntries.find(entry=>matchesLibraryBoardRecord(entry,point,{trashed:false}));
          if(next){this.selected={...point,...next};if(this.selected.message)this.board(q(this.library,'[data-detail]'),this.selected.message);}
          else if(quietBoards&&selected)this.clearSelection();
          for(const row of list.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed',String(row.dataset.item===this.selected?.id));
        }
        this.focusAfter=this.focusAfterElement=null;this.buttons();
        restoreViewport(!prepared.resetPosition);
        if(prepared.deferredFrames)void this.fillBoardFrames(prepared.deferredFrames.selection);
        if(this.rotation?.rotationsNav?.open)this.rotation.refreshRotationBrowse();
      }catch(error){
        // A failed staging read can also arrive after a newer projection won.
        if(!applying){try{valid();}catch(obsolete){if(obsolete.code==='owned_cancelled')return false;throw obsolete;}}
        if(error.code==='owned_cancelled')return false;
        if(move&&['stale_page','stale_generation','library_busy'].includes(error.code))return false;
        if(!quietBoards&&!applying&&canRetryStaleLibraryPage(view,'background',this.rotation?.active,error.code,0)){
          applying=true;
          await this.items(null,valid,0,{authority:scope.authority,reason:'background'});
          valid();this.buttons();return true;
        }
        if(this.library.open&&epoch===this.epoch&&session===this.librarySession&&this.pageScope)
          this.reportLibraryReadFailure(error,'refresh');
        if(error.libraryDraftVisibility||libraryReadFailure(error.code)==='authority')throw error;
        return false;
      }
    })().finally(()=>{if(this.libraryObservation===task)this.libraryObservation=null;});
    this.libraryObservation=task;return task;
  }
  advanceUnchangedBoardPage(base,next,observedPolicy=null){
    const scope=this.pageScope,rail=this.categoryPage;
    const gallery=this.view==='boards'&&Boolean(observedPolicy)&&this.galleryReady
      &&(!this.rotation?.active||this.rotation.boardsNav?.open&&!this.rotation.saved);
    const records=['saved','deleted'].includes(this.view);
    if(!scope?.authority||!gallery&&!records
      ||Boolean(scope.trashed)!==(this.view==='deleted')||Boolean(scope.recent)!==records
      ||Boolean(scope.users_only)!==(this.view==='saved')
      ||scope.generation!==base.generation||rail?.generation!==base.generation
      ||scope.authority.collection!==base.collection||scope.authority.policy_revision!==base.policyRevision
      ||next.collection!==base.collection||next.policyRevision!==base.policyRevision)return false;
    if(observedPolicy?(observedPolicy.generation!==next.generation||!onlyLibraryMovesSince(observedPolicy,'rotations',base.generation))
      :BigInt(next.generation)!==BigInt(base.generation)+1n)return false;
    const keys=['itemCursor','itemPrevious','itemNext','itemPageAnchor'],cursors=keys.map(key=>this[key]);
    const kind=(this.client.catalog?'catalog-':'')+(scope.users_only?'user-items':'items')+(gallery?'':'-recent');
    if(cursors.some(cursor=>cursor&&(cursor.collection_id!==base.collection||cursor.generation!==base.generation
      ||cursor.scope?.length!==3||cursor.scope[0]!==kind||cursor.scope[1]!==scope.category_id||cursor.scope[2]!==scope.trashed)))return false;
    // A verified Rotation-only change leaves Board ordering and overlays intact.
    this.pageScope={...scope,generation:next.generation};
    this.categoryPage={...rail,generation:next.generation};
    for(const [index,cursor] of cursors.entries())if(cursor)this[keys[index]]={...cursor,generation:next.generation};
    if(this.thumbnailScope===scope)this.thumbnailScope=this.pageScope;
    if(gallery){
      if(this.rotationBlank?.generation===scope.generation)
        this.rotationBlank={...this.rotationBlank,generation:next.generation};
      if(this.boardFramesPending===scope)this.boardFramesPending=this.pageScope;
      if(this.boardFrameRead?.scope===scope)this.boardFrameRead.scope=this.pageScope;
    }
    this.watchOwnedLibrary();
    return true;
  }
  async preparePeerBoardUpdate(scope,policy,valid,selected){
    const categories=this.categoryPage;
    const isBoardsView=this.view==='boards', trashed=this.view==='deleted', usersOnly=this.view==='saved';
    const rename=onlyLibraryMovesSince(policy,'board_renames',scope.generation);
    if(isBoardsView&&this.rotation?.active&&!this.rotation.boardsNav?.open||this.inlineSaved||!this.client.readPeerChanges
      ||scope.authority?.collection!==policy.collection||scope.authority.policy_revision!==policy.policy_revision
      ||categories?.generation!==scope.generation||categories.next_cursor)return null;
    if(!rename&&(Boolean(scope.trashed)!==trashed||Boolean(scope.users_only)!==usersOnly
      ||Boolean(this.categoryUsersOnly)!==usersOnly))return null;
    const cursors=[this.itemPageAnchor,this.itemNext,this.itemPrevious];
    if(cursors.some(cursor=>cursor&&(cursor.generation!==scope.generation||cursor.collection_id!==policy.collection)))return null;
    const delta=await this.client.readPeerChanges(policy,'boards',scope.generation,valid,rename?{}:{usersOnly});
    valid();
    const changes=rename?delta?.renames:delta?.edits??delta?.rows;
    if(!changes)return null;
    const generation=policy.generation;
    const previous=this.peerBoardRows(changes,scope);
    if(!previous)return null;
    const next=projectBoardPeerWindow(previous,categories,generation,delta,{
      category:scope.category_id,savedId:this.savedId,trashed,hasContinuation:cursors.some(Boolean),
    });
    if(!next)return null;
    const [cursor,next_cursor,previous_cursor]=cursors.map(prior=>prior?{...prior,generation}:null);
    const page={generation,entries:next.entries,next_cursor,previous_cursor};
    const before=selected&&this.pageEntries.find(row=>row.id===selected.id);
    const after=before&&next.entries.find(row=>row.id===before.id);
    // The verified metadata interval proves that an already admitted frame remains exact.
    const retainsSelection=after&&matchesLibraryBoardRecord(before,selected,scope);
    const selection=retainsSelection&&(rename||delta.edits)?{...selected,...after}:retainsSelection?selected:null;
    const presentation=isBoardsView?this.preparePeerBoardFrames(page,scope,cursor,selection)
      :{selection:selection?{...selection,...after}:null};
    return {...presentation,policy,quietBoards:true,category:scope.category_id,cursor,backwards:this.itemBackwards,
      page,categories:next.categories};
  }
  peerBoardRows(changes,scope){
    if(this.view!=='boards'||!this.rotation?.active)return this.pageEntries;
    if(this.rotationBlank?.generation!==scope.generation
      ||changes.some(row=>row.id===ROTATION_BLANK_ID||row.id===ROTATION_COLOR_FIELD_ID))return null;
    return this.pageEntries.filter(row=>row.id!==ROTATION_BLANK_ID);
  }
  preparePeerBoardFrames(page,scope,cursor,selected){
    // Only a verified Board rename or move reaches here. The immutable
    // source and its excluded catalog identity did not participate.
    const blank=this.rotation?.active?{...this.rotationBlank,generation:page.generation}:null;
    const rows=blank?rotationSourceEntries(page,{category:scope.category_id,cursor}):page.entries;
    const offset=Math.min(this.galleryOffset,Math.max(0,Math.floor((rows.length-1)/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS));
    return {blank,offset,...this.deferFlagshipBoardFrames(scope,rows,offset,selected)};
  }
  async prepareQuietBoardsRefresh(scope,valid,selected,{
    rotationBoardPicker=false,navigation=false,rotationMovesOnly=null,deferFrames=false,projected=null}={}){
    const draftRefresh=this.rotation?.draftRefresh;
    const keepDraft=rotationBoardPicker&&rotationMovesOnly&&!this.rotation.saved;
    const draft=rotationBoardPicker&&!keepDraft?draftRefresh?.begin({retainPixels:true}):null;
    return readStableLibraryPage(async()=>{
      const snapshot=projected??await this.prepareBoardObservationPage(scope,valid,selected,{navigation,rotationBoardPicker});
      projected=null;
      if(snapshot&&!rotationBoardPicker)return snapshot;
      const prepared=snapshot??await this.prepareLibraryRefresh(scope,valid,selected,{navigation,deferFrames});valid();
      if(keepDraft&&prepared.policy.generation===rotationMovesOnly.generation&&!this.rotation.saved)
        return {...prepared,quietBoards:true,rotationBoardPicker};
      const capture=draft??draftRefresh?.begin({retainPixels:true});
      if(capture&&(!snapshot||draftRefresh.hasReferences(capture))){
        try{await draftRefresh.validate(capture,prepared.policy,valid);}
        catch(error){
          if(!['retry','retired'].includes(libraryReadFailure(error.code)))error.libraryDraftVisibility=true;
          throw error;
        }
        valid();
        const after=await this.client.ownedPolicy();valid();
        if(after.collection!==prepared.policy.collection||after.policy_revision!==prepared.policy.policy_revision)
          throw libraryError('connected_unauthorized');
        if(after.generation!==prepared.policy.generation)throw libraryError('stale_page');
      }
      return {...prepared,quietBoards:true,draft:capture,rotationBoardPicker};
    },valid,attempt=>navigation?this.waitForLibraryPageRetry(attempt):this.waitForObservationRetry(attempt));
  }
  async prepareBoardObservationPage(scope,valid,selected,{navigation=false,rotationBoardPicker=false}={}){
    const isBoardsView=this.view==='boards',trashed=this.view==='deleted',usersOnly=this.view==='saved'&&this.client.catalog===true;
    const category=navigation?(q(this.library,'[data-category]').value||null):scope.category_id;
    const editor=this.rotation;
    if(typeof this.client.boardObservationPage!=='function'||!scope?.authority||editor?.active&&!rotationBoardPicker
      ||!navigation&&(this.itemPageAnchor||this.itemBackwards||this.galleryOffset||!isBoardsView&&this.pageEntries.length>32)
      ||!rotationBoardPicker&&(editor?.entries?.length||editor?.saved||editor?.cleanDraft&&JSON.parse(editor.cleanDraft).entries.length))return null;
    const previewCount=isBoardsView&&!navigation&&!rotationBoardPicker?LIBRARY_THUMBNAILS:0;
    const page=await this.getBoardPresentation().readBoardObservation(this.client,category,scope.authority,{
      previewCount,recent:!isBoardsView,usersOnly,trashed,includePermissions:trashed&&Boolean(this.savedMoveBrowsing),
      rotationSources:rotationBoardPicker,
    },scope.generation,valid);
    const categories=page.category_page;
    if(!categories||categories.next_cursor||category&&category!==this.savedId&&!categories.entries.some(row=>row.id===category))return null;
    // The server checks the bound policy before and after reading membership,
    // counts, and thumbnails. Writes still obtain their own current proof.
    const prepared={policy:{...page.observation,generation:page.generation},page,categories,category,
      quietBoards:true};
    if(rotationBoardPicker){
      const blank=page.rotation_blank,rows=rotationSourceEntries(page,{category});
      return {...prepared,blank,...this.deferFlagshipBoardFrames(scope,rows,0,navigation?null:selected)};
    }
    const thumbnails=isBoardsView?page.previews:null;
    return {...prepared,thumbnails,selection:thumbnails?.find(row=>row.id===selected?.id)??selected};
  }
  async prepareLibraryRefresh(scope,valid,selected=null,{navigation=false,deferFrames=false}={}){
    const previous=this.pageEntries,anchor=this.itemPageAnchor,wasBackwards=this.itemBackwards===true,oldOffset=this.galleryOffset;
    const positioned=Boolean(anchor||this.itemPrevious||this.itemCursor||wasBackwards);
    const policy=await openLibraryPresentation(this.client,valid,scope.authority);valid();
    const usersOnly=this.client.catalog===true&&this.view==='saved';
    let category=navigation?(q(this.library,'[data-category]').value||null):scope.category_id;
    if(category){try{await this.client.get(category,'get_category',valid);valid();}catch(error){valid();if(error.code!=='category_missing')throw error;category=null;}}
    const recent=['saved','deleted'].includes(this.view),trashed=this.view==='deleted';
    const kind=(this.client.catalog?(usersOnly?'catalog-user-':'catalog-'):'')+(recent?'items-recent':'items');
    const sameQuery=category===scope.category_id&&trashed===scope.trashed&&usersOnly===Boolean(scope.users_only)&&recent===Boolean(scope.recent);
    const usableAnchor=anchor&&anchor.collection_id===policy.collection&&anchor.generation===scope.generation
      &&typeof anchor.identity==='string'&&typeof anchor.position==='string'&&/^[1-9][0-9]{0,18}$/.test(anchor.position)&&BigInt(anchor.position)<=9223372036854775807n
      &&Array.isArray(anchor.scope)&&anchor.scope.length===3&&anchor.scope[0]===kind&&anchor.scope[1]===category&&anchor.scope[2]===trashed;
    const resetPosition=navigation||!sameQuery||positioned&&!(usableAnchor||!anchor&&wasBackwards);
    // This is a positional read hint, never authority or a write continuation.
    // The fresh page must overlap the old window and pass the closing proof.
    const cursor=!resetPosition&&usableAnchor?{...anchor,generation:policy.generation}:null,backwards=!resetPosition&&wasBackwards;
    const overlaps=positioned&&!resetPosition?page=>page.entries.some(row=>previous.some(old=>old.id===row.id
      &&Boolean(old.is_original)===Boolean(row.is_original))):null;
    const projection=await this.getBoardPresentation().readPageProjection(this.client,policy,valid,{
      position:{cursor,backwards},overlaps,allowEmptyAnchor:true,
      query:window=>({limit:32,cursor:window.cursor,trashed,category_id:category,
        ...(window.backwards?{backwards:true}:{}),...(usersOnly?{users_only:true}:{}),
        ...(recent?{recent:true,include_details:true}:{})}),
      extent:window=>recent&&!window.cursor&&!window.backwards&&previous.length>32?previous.length:0,
      readCategories:()=>this.getCategoryRail().read(this.flagshipRailSource,this.client,
        {include_counts:true,...(usersOnly?{users_only:true}:{})},valid),
      readCatalog:(page,window)=>this.readFlagshipBoardPresentation(page,{scope,valid,policy,category,cursor:window.cursor,
        oldOffset,resetPosition:resetPosition||window.restarted,selected,deferFrames}),
    });valid();
    return {policy,page:projection.page,categories:projection.categories,...projection.catalog,category,
      cursor:projection.cursor,backwards:projection.backwards,resetPosition:resetPosition||projection.restarted};
  }
  async readFlagshipBoardPresentation(page,{scope,valid,policy,category,cursor,oldOffset,resetPosition,selected,deferFrames}){
    const blank=this.view==='boards'&&this.rotation?.active?await this.client.rotationBlankSource(valid,policy):null;valid();
    const projected=blank?rotationSourceEntries(page,{category,cursor}):page.entries;
    const offset=resetPosition?0:Math.min(oldOffset,Math.max(0,Math.floor((projected.length-1)/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS));
    const entries=this.view==='boards'?projected.slice(offset,offset+LIBRARY_THUMBNAILS):[];
    const selectedEntry=selected&&projected.find(row=>row.id===selected.id);
    if(deferFrames)return {blank,offset,...this.deferFlagshipBoardFrames(scope,projected,offset,selected)};
    const thumbnails=this.view==='boards'?await libraryThumbnails(this.client,entries,{...scope,category_id:category,generation:page.generation},valid):null;valid();
    let selection=null;
    if(selectedEntry){
      selection=thumbnails?.find(row=>row.id===selectedEntry.id);
      if(!selection){
        if(selected.message&&matchesLibraryBoardRecord(selectedEntry,selected,scope))selection={...selected,...selectedEntry};
        else [selection]=await libraryThumbnails(this.client,[selectedEntry],{...scope,category_id:category,generation:page.generation},valid);
      }
      valid();
    }
    return {thumbnails,blank,selection,offset};
  }
  deferFlagshipBoardFrames(scope,rows,offset,selected){
    const cache=this.thumbnailScope===scope?this.thumbnailPayloads:null;
    const thumbnails=new Map(rows.slice(offset,offset+LIBRARY_THUMBNAILS).flatMap(row=>{
      const frame=cache?.get(row.id);
      return matchesLibraryBoardRecord(row,frame,scope)?[[row.id,{...frame,...row,message:frame.message}]]:[];
    }));
    const selectedEntry=selected&&rows.find(row=>row.id===selected.id);
    const selection=selectedEntry&&(thumbnails.get(selectedEntry.id)
      ??(selected.message&&matchesLibraryBoardRecord(selectedEntry,selected,scope)?{...selected,...selectedEntry,message:selected.message}:null));
    return {selection,deferredFrames:{cache:thumbnails,selection:selection?null:selectedEntry}};
  }
  reportLibraryReadFailure(error,phase){
    const outcome=libraryReadFailure(error?.code);
    if(outcome==='retired')return;
    if(this.noteLibraryOpener){
      if(outcome==='authority'||error.libraryDraftVisibility){
        this.rotation.invalidate();
        this.recordRotations.clear();
        this.boardPresentation.retireReadProjection();
      }
      this.boardPresentation.status('This Library view could not be refreshed. Try Refresh.',true);
      return;
    }
    if(outcome==='authority'||error.libraryDraftVisibility){
      this.invalidateOwnedLibrary(undefined,{phase,reason:error?.code});
      return;
    }
    q(this.library,'[data-error]').textContent='This Library view could not be refreshed. Try Refresh.';
    this.refreshRecovery?.sync();
  }
  retryVisibleLibrary(){
    q(this.library,'[data-error]').textContent='';
    this.refreshRecovery?.sync();
    const projection=this.boardNavigation;
    if((projection||this.pageScope?.authority)&&this.rotation?.active&&this.rotation.rotationsNav?.open){
      this.rotation.browser.previewRetries=0;
      return this.rotation.refreshRotationBrowse();
    }
    if((projection||this.pageScope?.authority)&&this.recordRotations?.active()&&this.recordRotations.section==='rotations'){
      if(projection&&!this.recordRotations.pageScope?.authority){
        const opening=this.librarySession,view=this.view,section=this.recordRotations.section;
        return projection.refresh(view).then(()=>{
          if(this.library.open&&opening===this.librarySession&&view===this.view&&section===this.recordRotations.section)
            return this.recordRotations.openCatalog({waitForPreview:false});
        });
      }
      return this.recordRotations.openCatalog({waitForPreview:false});
    }
    if(projection)return projection.refreshVisibleBoards(this.view);
    return this.run(this.library,valid=>this.items(null,valid,0,{reason:'manual'}),{readOnly:true});
  }
  invalidateOwnedLibrary(message='Library access changed. Refresh to review current content.',diagnostic=null){
    this.stopBoardCountWatch();
    if(bulkDiagnosticEnabled(this)){
      const phase=['subscription','policy','deferred-refresh','refresh','rotation-browse','rotation-preview'].includes(diagnostic?.phase)?diagnostic.phase:'other';
      const reason=['authority_changed','missing_authority','unavailable','library_busy','library_session_changed','connected_unauthorized','stale_generation','stale_page','owned_cancelled','invalid_library_response'].includes(diagnostic?.reason)?diagnostic.reason:'other';
      try{console.debug('VestaHome Library invalidation','phase',phase,'reason',reason);}catch{/* Diagnostics cannot prevent fail-closed retirement. */}
    }
    this.boardListRows=this.boardListContext=null;
    this.thumbnailVisuals=this.thumbnailPayloads=this.deferredBoardDelete=this.deferredBoardMove=null;
    this.retireSavedMoveBrowsing();
    this.deletedBoardFlight=null;
    this.carouselMutations?.clear();
    this.epoch++;this.client.retire?.();this.client.cancelReads?.();this.ownedUi?.cancel();this.libraryRecovery?.retire();
    for(const dialog of [this.save,this.overwrite,this.edit,this.purge,this.categoryCreate,this.categoryEdit,this.categoryDelete])if(dialog?.open){dialog.suppressClose=true;dialog.close();for(const preview of dialog.querySelectorAll('.board,[data-existing-name]'))preview.replaceChildren();for(const input of dialog.querySelectorAll('input'))input.value='';}
    this.capture=this.target=this.editTarget=this.categoryTarget=null;
    this.recordRotations?.clear();
    this.rotation?.invalidate();
    this.cancelLibraryHover();this.hoverTitle?.replaceChildren();this.clearInlineLibraryPreview();this.clearSelection();this.pageEntries=[];this.pageScope=null;this.categoryPage=null;this.railReady=this.galleryReady=false;
    q(this.library,'[data-items]').replaceChildren();this.categoryRail?.clear(this.flagshipRailSource);
    this.library.dataset.libraryLoading='false';this.library.removeAttribute('aria-busy');
    q(this.library,'[data-error]').textContent=message;this.buttons();
  }
  navigateLibraryPage(...args) {return this.getLibraryNavigation().navigateLibraryPage(...args);}
  jumpLibraryList(...args) {return this.getLibraryNavigation().jumpLibraryList(...args);}
  completeListPageSelection(...args) {return this.getLibraryNavigation().completeListPageSelection(...args);}
  selectListPageIndex(...args) {return this.getLibraryNavigation().selectListPageIndex(...args);}
  async admitted(valid) {const status=await this.client.statusWhenIdle(valid);valid();if(status.state!=='ready')throw libraryError(status.error);}
  beginSavedMoveBrowsing(kind,entries,destination,navigationCheck=null,client=this.client){
    this.retireSavedMoveBrowsing();
    const admission={epoch:this.epoch,session:this.librarySession,navigation:null,navigationCheck,recovery:null,client,kind,projection:new LibraryMoveProjection(kind),
      movingIds:new Set(entries.filter(entry=>entry.category_id!==destination).map(entry=>entry.id))};
    this.savedMoveBrowsing=admission;this.syncLibraryTabAvailability();
    this.syncBoardCategoryNavigation();
    this.recordRotations?.sync();
    return admission;
  }
  get savedMoveExecuting(){
    const move=this.savedMoveBrowsing,pending=move?.client?.pending;
    return Boolean(this.working&&this.library?.open&&move?.activeIdentity&&!move.finished
      &&move.epoch===this.epoch&&move.session===this.librarySession&&pending?.owned&&pending.phase==='executing'
      &&pending.descriptor?.arguments?.identity===move.activeIdentity
      &&['move','rotation_move'].includes(pending.descriptor.command));
  }
  get canBrowseSavedMove(){
    const move=this.savedMoveBrowsing;
    // A verified receipt starts the queued read. An uncertain original blocks it.
    return Boolean(move&&!move.finished&&this.working&&(!move.client.unresolved||this.savedMoveExecuting)&&!move.client.externalPending?.()
      &&this.library.open&&move.epoch===this.epoch&&move.session===this.librarySession);
  }
  syncLibraryTabAvailability(){
    const disabled=!canReadLibraryPresentation(this);
    for(const tab of this.library.querySelectorAll('.library-tabs [data-view],.library-tabs [data-rotation-tab]'))
      if(tab.disabled!==disabled)tab.disabled=disabled;
    this.tabNavigation?.sync();
  }
  queueSavedMoveTab(tab,open,retire){
    if(!tab||!this.canBrowseSavedMove)return false;
    const move=this.savedMoveBrowsing;
    this.clearSavedMoveDraftLoad(move);
    move.navigation?.retire?.();
    move.navigation={open,retire};
    if(move.navigationRead&&move.navigationCheck){
      move.navigationRead.retire?.();
      move.navigationRead=move.navigationTask=null;
    }
    if(move.navigationCheck)this.loadSavedMoveTab(move,move.navigationCheck);
    return true;
  }
  savedMoveCategoryCounts(kind,generation,counts){
    return this.savedMoveBrowsing?.projection?.counts(kind,generation,counts)??null;
  }
  projectMovingRotations(rows,scope){
    const move=this.savedMoveBrowsing,authority=move?.authority;
    if(!authority||authority.collection!==scope.collection||authority.policyRevision!==scope.policyRevision)return rows;
    return move.projection.projectRotations(rows,scope.generation);
  }
  publishSavedMoveCounts(move,entry,destination,generation,authority=null){
    if(this.savedMoveBrowsing!==move)return;
    move.authority??=authority;
    move.projection.record(entry,destination,generation);
    if(move.kind==='boards'&&this.boardGalleryVisible){
      this.paintPeerBoardCounts();
      this.scheduleSavedMovePresentation(move);
      return;
    }
    if(this.view==='boards'&&this.rotation?.active&&this.rotation.rotationsNav?.open){
      this.scheduleSavedMovePresentation(move);
      return;
    }
    if(this.view!=='saved'||this.recordRotations?.section!==move.kind)return;
    if(move.kind==='boards')this.paintPeerBoardCounts();
    else this.recordRotations.renderCategories();
  }
  scheduleSavedMovePresentation(move){
    const scope=this.pageScope;
    const rotationBrowse=this.view==='boards'&&this.rotation?.active&&this.rotation.rotationsNav?.open;
    if(!move||move.galleryRefresh||this.libraryObservation||move.navigation||move.navigationTask
      ||!scope?.authority||!rotationBrowse&&(!this.galleryReady||this.itemPageAnchor||this.itemBackwards||this.galleryOffset
        ||!this.boardGalleryVisible))return;
    // Counts have already painted from the receipt. One independent read
    // fills membership and thumbnails from the latest authorized Board page.
    move.galleryRefresh=this.refreshOwnedLibrary({epoch:move.epoch,session:move.session,scope},move)
      .catch(()=>{}).finally(()=>{move.galleryRefresh=null;});
  }
  get canNavigateRecordsDuringSavedMove(){return ['saved','deleted'].includes(this.view)&&Boolean(this.savedMoveBrowsing?.client.owned)&&this.canBrowseSavedMove;}
  get boardGalleryVisible(){return this.view==='boards'&&(!this.rotation?.active||this.rotation.boardsNav?.open);}
  get canBrowseBoardGallery(){return this.boardGalleryVisible
    &&Boolean(this.pageScope?.authority)&&this.canBrowseSavedMove;}
  get boardGalleryNavigationBlocked(){return (this.working||this.client.unresolved)&&!this.canBrowseBoardGallery;}
  get boardCategoryNavigationBusy(){return this.working&&!(this.canBrowseBoardGallery||this.canNavigateRecordsDuringSavedMove&&this.pageScope?.authority);}
  runLibraryBrowse(operation){
    const run=()=>this.run(this.library,operation,{readOnly:true});
    if(!this.canBrowseBoardGallery)return run();
    // New browse intent supersedes an unstarted read, without delaying the
    // next independently verified write or leaving a focus task waiting.
    return new Promise(resolve=>{
      if(!this.queueSavedMoveTab(this.library,async valid=>{
        try{await (valid?operation(valid):run());}finally{resolve();}
      },resolve))resolve();
    });
  }
  get canQueueSavedMoveRecovery(){return this.view==='deleted'&&this.canNavigateRecordsDuringSavedMove
    &&!this.savedMoveBrowsing.provisionalBoards&&!this.savedMoveBrowsing.recovery;}
  isSavedMoveRow(kind,id){return this.view==='saved'&&this.savedMoveBrowsing?.kind===kind&&this.savedMoveBrowsing.movingIds.has(id);}
  visibleBoardMoveEntries(){return this.pageEntries.filter(entry=>!this.isSavedMoveRow('boards',entry.id));}
  settleSavedMoveSourceBoard(entry,authority,move){
    if(this.savedMoveBrowsing!==move)return;
    move.movingIds.delete(entry.id);
    const scope=this.pageScope;
    if(this.view!=='saved'||this.recordRotations?.section!=='boards'
      ||scope?.authority?.collection!==authority.collection||scope.authority.policy_revision!==authority.policyRevision
      ||scope.category_id&&scope.category_id!==entry.category_id)return;
    const previous=this.pageEntries.find(row=>row.id===entry.id);
    // The receipt proves this exact prior row moved. If a destination delta
    // already supplied its new revision, retain that verified projection.
    if(previous?.revision!==entry.revision||previous.category_id!==entry.category_id)return;
    this.pageEntries=this.pageEntries.filter(row=>row!==previous);
    this.boardListRows?.get(entry.id)?.row.remove();
    this.boardListRows?.delete(entry.id);
    const status=q(this.library,'[data-empty]');
    if(!this.pageEntries.length&&status)status.textContent='Updating Library…';
  }
  async projectSettledSavedBoard(entry,authority,move,check){
    const scope=this.pageScope;
    if(this.view!=='saved'||this.savedMoveBrowsing!==move||this.recordRotations?.section!=='boards'
      ||scope?.authority?.collection!==authority.collection||scope.authority.policy_revision!==authority.policyRevision
      ||scope.category_id&&scope.category_id!==entry.category_id)return;
    const original=this.pageEntries.find(row=>row.id===entry.id);
    if(original&&BigInt(original.revision)>=BigInt(entry.revision))return;
    this.pageEntries=sortLibraryRecordDates([...this.pageEntries.filter(row=>row.id!==entry.id),entry],'captured_utc');
    move.movingIds.delete(entry.id);
    await this.renderItems(check);
    q(this.library,'[data-empty]').textContent='';
    this.syncSavedRowActions();
  }
  queueSavedMoveRecovery(dispatch,{names,help}={}){
    if(!this.canQueueSavedMoveRecovery)return false;
    const move=this.savedMoveBrowsing;
    const review=names?{workspace:this.workspace}:null;
    const decision=review?categoryDeleteReview(review,BOARD_LABELS.DeleteManageItemsConfirmationTitle,help,
      [['confirm',true,'Destructive']],{purgeNames:names}):Promise.resolve(true);
    const intent=move.recovery={review,decision,dispatch};
    const status=q(this.library,'[data-status]');status.textContent=QUEUED_DELETED_ACTION;
    if(review)void decision.then(confirmed=>{
      if(confirmed||this.savedMoveBrowsing!==move||move.recovery!==intent)return;
      move.recovery=null;if(status.textContent===QUEUED_DELETED_ACTION)status.textContent='';this.buttons();
    });
    this.buttons();return true;
  }
  loadSavedMoveTab(move,check){
    if(move?.navigationTask)return move.navigationTask;
    if(!move?.navigation)return;
    const navigation=move.navigation;
    move.navigationCheck=check;
    move.navigation=null;
    if(this.view!=='advanced')move.catalogView=this.view;
    move.navigationRead=navigation;
    move.navigated=true;
    const readCheck=()=>{check();if(move.navigation||move.navigationRead!==navigation)throw libraryError('owned_cancelled');};
    const load=async()=>{
      try{readCheck();await navigation.open(readCheck);readCheck();move.navigationDeferred=false;}
      catch(error){
        if(this.savedMoveBrowsing!==move||move.navigationRead!==navigation)return;
        move.navigationDeferred=true;
        if(!move.navigation&&libraryReadFailure(error?.code)==='authority')
          this.reportLibraryReadFailure(error,'deferred-refresh');
      }finally{
        navigation.retire?.();
        if(move.navigationRead===navigation){
          move.navigationTask=move.navigationRead=null;
          if(this.savedMoveBrowsing===move&&!move.navigation){this.clearSavedMoveBoardCategory(move);this.buttons();}
        }
      }
    };
    return move.navigationTask=Promise.resolve().then(load);
  }
  async settleSavedMoveNavigation(move,check){
    while(move&&(move.navigationTask||move.navigation)&&this.savedMoveBrowsing===move){
      await this.loadSavedMoveTab(move,check);
      check();
    }
  }
  retireSavedMoveBrowsing(){
    this.savedMoveBrowsing?.recovery?.review?.review?.close();
    this.savedMoveBrowsing?.navigation?.retire?.();
    this.savedMoveBrowsing?.navigationRead?.retire?.();
    this.clearSavedMoveDraftLoad(this.savedMoveBrowsing);
    this.clearSavedMoveBoardCategory(this.savedMoveBrowsing);
    this.savedMoveBrowsing=null;
  }
  clearSavedMoveBoardCategory(move){
    const list=move?.provisionalBoards;
    if(!list)return;
    move.provisionalBoards=null;
    list.inert=false;
    for(const row of list.querySelectorAll('[data-move-filtered]'))row.removeAttribute('data-move-filtered');
    if(q(this.library,'[data-empty]').textContent==='Loading Library…')
      q(this.library,'[data-empty]').textContent=this.pageEntries.length?'':libraryEmptyText(this.view,{category:this.pageScope.category_id});
    const category=q(this.library,'[data-category]').value;
    for(const button of this.library.querySelectorAll('[data-category-id]'))
      button.setAttribute('aria-pressed',String(button.dataset.categoryId===category));
  }
  async finishSavedMoveBrowsing(move,completed){
    if(this.savedMoveBrowsing!==move)return;
    move.finished=true;
    const status=q(this.library,'[data-status]');
    if(move.recovery&&status?.textContent===QUEUED_DELETED_ACTION)status.textContent='';
    if(move.draftLoad&&status?.textContent===QUEUED_DRAFT_LOAD)status.textContent='';
    const current=()=>completed&&this.savedMoveBrowsing===move&&!move.client.unresolved&&this.library.open&&move.epoch===this.epoch&&move.session===this.librarySession;
    if(current()&&move.draftLoad&&!move.navigation&&!move.recovery){
      const intent=move.draftLoad;
      this.retireSavedMoveBrowsing();
      if(move.refreshAfterSettlement){
        if(this.recordRotations?.active()&&this.recordRotations.section==='rotations')
          await this.recordRotations.openCatalog({waitForPreview:false});
        else await this.run(this.library,check=>this.navigateLibraryItems(check),{readOnly:true});
      }
      if(!await intent()&&this.library.open&&!move.client.unresolved)
        status.textContent='The selection changed. Choose the record again to load it.';
      return;
    }
    if(current()&&move.refreshAfterSettlement){
      const pending=move.navigation;
      this.retireSavedMoveBrowsing();
      if(pending){
        void pending.open();
      }else if(this.view!=='advanced'){
        if(this.rotation?.active&&this.rotation.rotationsNav?.open)void this.rotation.refreshRotationBrowse();
        else if(this.recordRotations?.active()&&this.recordRotations.section==='rotations')
          void this.recordRotations.openCatalog({waitForPreview:false});
        else void this.run(this.library,check=>this.navigateLibraryItems(check),{readOnly:true});
      }
      return;
    }
    try{
      if(current()&&move.navigation){
        this.clearSavedMoveBoardCategory(move);
        await move.navigation.open();
      }
      if(current()&&move.recovery&&await move.recovery.decision&&current()){
        await move.recovery.dispatch();
        if(this.savedMoveBrowsing===move&&move.client.unresolved&&this.view==='advanced'){
          this.advanced?.leave();this.view='deleted';this.libraryLayout?.view(this.view);this.buttons();
        }
      }
    }finally{if(this.savedMoveBrowsing===move)this.retireSavedMoveBrowsing();}
  }
  queueSavedMoveDraftLoad(load){
    if(!this.canBrowseSavedMove)return false;
    this.savedMoveBrowsing.draftLoad=load;
    q(this.library,'[data-status]').textContent=QUEUED_DRAFT_LOAD;
    return true;
  }
  clearSavedMoveDraftLoad(move){
    if(!move?.draftLoad)return;
    move.draftLoad=null;
    const status=q(this.library,'[data-status]');
    if(status?.textContent===QUEUED_DRAFT_LOAD)status.textContent='';
  }
  canQueueBoardDraftLoad(entry){
    return this.canBrowseSavedMove&&entry?.is_original===false&&Boolean(this.pageScope?.authority)
      &&!this.isSavedMoveRow('boards',entry.id);
  }
  canUseBoardDraft(entry){
    return canUseVerifiedLibraryContent(this,entry,this.canQueueBoardDraftLoad(entry));
  }
  switchLibraryView(view,{keepRotation=false}={}) {
    if(!['boards','saved','deleted'].includes(view))return;
    if(this.boardNavigation)return this.loadLibraryView(view,null,{keepRotation});
    if(this.queueSavedMoveTab(q(this.library,`[data-view="${view}"]`),valid=>valid
      ?this.loadLibraryView(view,valid):this.run(this.library,check=>this.loadLibraryView(view,check),{readOnly:true})))return;
    const restoreBoards=view==='boards'&&this.view==='boards'&&this.galleryRotationActive&&!keepRotation;
    if(this.working||this.client.unresolved||view===this.view&&!restoreBoards&&(view!=='boards'||!this.rotation?.active))return;
    return this.run(this.library,valid=>this.loadLibraryView(view,valid,{retainCategory:restoreBoards,keepRotation}),{readOnly:true});
  }
  async loadLibraryView(view,valid,{retainCategory=false,keepRotation=false}={}){
    const scope=this.pageScope;
    const navigation=this.boardNavigation;
    const opening=this.librarySession;
    const transition={};
    this.viewTransition=transition;
    this.library.dataset.librarySwitching='true';
    try{
      if(!navigation)q(this.library,'[data-status]').textContent='';
      this.advanced?.leave?.();
      const viewChanged=view!==this.view;
      this.view=view;
      if(viewChanged)this.categoryRail?.beginView?.(view);
      // Reset the record rail under its destination view so it can return
      // the Board list before the first layout pass for the Rotation editor.
      if(viewChanged)this.recordRotations?.resetNavigation();
      this.libraryLayout?.view(view,navigation?{showCategories:true}:undefined);
      if(!keepRotation&&(this.rotation?.active||!navigation&&view!=='boards'))this.rotation?.close();
      if(navigation){
        this.tabNavigation?.sync();
        valid?.();
        if(this.recordRotations?.active()&&this.recordRotations.section==='rotations')
          await this.recordRotations.openCatalog({waitForPreview:false});
        else await navigation.refresh(view);
        if(this.viewTransition===transition&&this.librarySession===opening)valid?.();
        return;
      }
      if(!retainCategory)q(this.library,'[data-category]').value='';
      await this.navigateLibraryItems(valid,scope);
    }finally{if(this.viewTransition===transition)delete this.library.dataset.librarySwitching;}
  }
  async navigateLibraryItems(valid,scope=this.pageScope){
    let prepared=null;
    const rotationBoardPicker=this.rotation?.active&&this.boardGalleryVisible;
    const rotationRecords=this.recordRotations?.active?.()&&this.recordRotations.section==='rotations';
    if(this.client.owned&&typeof this.client.boardObservationPage==='function'&&!rotationBoardPicker&&!rotationRecords){
      try{
        // A navigation can replace a background render between projections.
        // Reacquire authority before reading the destination in that case.
        let source=scope;
        if(!source?.authority&&!this.rotation?.active){
          const policy=await this.client.ownedPolicy(false,valid);valid();
          source={authority:{collection:policy.collection,policy_revision:policy.policy_revision},generation:policy.generation};
        }
        prepared=await this.prepareBoardObservationPage(source,valid,null,{navigation:true});
      }
      catch(error){if(!['stale_page','stale_generation','library_busy'].includes(error.code))throw error;}
      valid();
    }
    await this.items(null,valid,0,{reason:'navigation',authority:scope?.authority,...(prepared?{prepared}:{})});
  }
  async categories(dialog,_cursor,valid,prepared=null) {
    const usersOnly=dialog===this.library&&this.client.catalog&&this.view==='saved';
    const page=await (dialog===this.library?this.readCatalogCategories(usersOnly,valid,prepared)
      :readLibraryCategories(this.client,{},valid,prepared));
    valid();
    this.installCategoryPage(dialog,page,usersOnly);
  }
  readCatalogCategories(usersOnly,valid,prepared){
    return this.getCategoryRail().read(this.flagshipRailSource,this.client,{include_counts:true,...(usersOnly?{users_only:true}:{})},valid,prepared);
  }
  installCategoryPage(dialog,page,usersOnly){
    if(dialog===this.library){this.categoryPage=page;this.categoryUsersOnly=Boolean(usersOnly);}
    const select=q(dialog,'[data-category]'),previous=select.value,previousName=select.selectedOptions?.[0]?.textContent;const categories=[...(dialog===this.library?[{id:'',name:'All categories'}]:[]),...page.entries.filter(category=>category.id!==this.savedId)];if(previous&&previous!==this.savedId&&previousName&&!categories.some(category=>category.id===previous))categories.push({id:previous,name:previousName});categories.push({id:this.savedId,name:'Saved'});select.replaceChildren(...categories.map(category=>new Option(catalogCategoryName(category),category.id)));select.value=categories.some(category=>category.id===previous)?previous:dialog===this.library?'':this.savedId;if(dialog===this.save)installCategoryAddOption(select,()=>this.openAddCategory(this.save));if(this.inlineSaved?.element===dialog)installCategoryAddOption(select,()=>this.openSavedCategoryCreation(this.inlineSaved));if(dialog===this.library&&dialog.dataset.libraryLoading!=='true'&&!this.pageScope?.authority)this.drawCategoryRail();
  }
  openEditorLibrary(trigger){
    if(this.canOpenEditorLibrary)return this.openLibrary(trigger);
  }
  openSave(){
    if(!this.canOpenEditorLibrary)return;
    const {draft,loadGeneration:load,notePlayground:note}=this.workspace;
    this.workspace.stopPreview();
    const capture={draft,revision:draft.revision,message:structuredClone(draft.message()),load};
    if(note?.active)return this.openLibrary(this.saveButton,capture);
    if(!this.presentSave(capture))return;
    return this.run(this.save,async valid=>{await this.admitted(valid);await this.categories(this.save,null,valid);});
  }
  presentSave(capture,records=null){
    if(!this.matchesEditor(capture)||!this.canOpenEditorLibrary)return;
    if(records){
      if(!this.noteLibraryOpener||!records.reviewPage||records.client.unresolved)return;
      Object.assign(capture,{records,epoch:records.epoch});
    }
    this.capture=capture;
    const name=q(this.save,'[data-library-name]'),category=q(this.save,'[data-category]');
    name.value='';
    if(records)this.loadNoteSaveCategories(category,records.category||this.savedId);
    else category.replaceChildren(new Option('Saved',this.savedId));
    this.board(q(this.save,'[data-save-preview]'),capture.message);
    this.show(this.save);name.focus();
    return true;
  }
  matchesEditor({draft,revision,load}){
    return draft===this.workspace.draft&&revision===draft.revision&&load===this.workspace.loadGeneration;
  }
  isCurrentCapture(expected){
    return Boolean(expected&&expected===this.capture&&this.matchesEditor(expected)
      &&(!expected.records||this.noteLibraryOpener
        &&expected.records===this.boardPresentation&&expected.epoch===expected.records.epoch));
  }
  checkCapture(expected=this.capture){
    if(!this.isCurrentCapture(expected))throw libraryError('library_session_changed');
  }
  loadNoteSaveCategories(select,selected){
    const entries=[...this.boardPresentation.categoryNames].filter(([id])=>id!==this.savedId);
    select.replaceChildren(new Option('Saved',this.savedId),...entries.map(([id,label])=>new Option(label,id)));
    select.value=entries.some(([id])=>id===selected)?selected:this.savedId;
    installCategoryAddOption(select,()=>this.openAddCategory(this.save));
  }
  saveDraft(){
    const capture=this.capture;
    if(!capture||this.working||this.client.unresolved)return;
    const value=q(this.save,'[data-library-name]').value;
    if(!this.validName(value))return;
    const name=this.names.normalize(value),category=q(this.save,'[data-category]').value;
    if(capture.records)return this.writeReviewedPage(capture,name,category);
    return this.run(this.save,async valid=>{
      const check=()=>{valid();this.checkCapture(capture);};
      check();
      const review=this.client.catalog?await this.client.originalReview(name,true):null;check();
      if(review){this.target={review,capture};q(this.overwrite,'[data-existing-name]').textContent=name+' · bundled board / current replacement';q(this.overwrite,'p').textContent=review.target_id?'The previous saved replacement will remain recoverable in Deleted. Its category and position are retained.':'A saved replacement will take the bundled original’s place. The original remains recoverable in Deleted.';this.board(q(this.overwrite,'[data-existing]'),review.message);this.show(this.overwrite);q(this.overwrite,'[data-close]').focus();return;}
      await submitLibraryBoard({
        client:this.client,name,category,message:capture.message,check,
        write:async(command,args,review=null,existing)=>{
          check();
          if(existing)this.target={...existing,capture};
          await this.mutation(command,args,valid,this.client.owned?{checkCurrent:check,review}:undefined);
          this.saved();
        },
        confirm:(...args)=>this.ownedUi.confirmOverwrite(...args),
        reviewExisting:this.client.owned?null:async(existing,current)=>{
          const category=await this.client.get(existing.category_id,'get_category',current);
          current();this.target={...existing,category_name:category.name,capture};
          q(this.overwrite,'[data-existing-name]').textContent=existing.name+':';this.board(q(this.overwrite,'[data-existing]'),existing.message);this.show(this.overwrite);q(this.overwrite,'[data-close]').focus();
        },
      });
    });
  }
  async writeReviewedPage(capture,name,category){
    const library=capture.records;
    const current=()=>this.save.open&&this.isCurrentCapture(capture)&&this.canOpenEditorLibrary;
    if(!current())return;
    const resultTask=library.save(name,category,capture.message,current);
    this.buttons();
    const result=await resultTask;
    if(!this.save.open||this.capture!==capture||this.boardPresentation!==library)return;
    if(result?.status==='committed'||library.client.unresolved)this.save.close();
    else{
      q(this.save,'[data-error]').textContent=q(this.library,'[data-status]').textContent;
      capture.epoch=library.epoch;this.buttons();
    }
  }
  saved() {this.overwrite.close();this.save.close();}
  board(element,message) {
    return measureLibraryWork('board-preview-paint',()=>{
      element.dataset.retainBoardCells='true';
      renderStoredBoardPreview(element,message,this.metadata.display,'Saved board preview',this.renderer);
      element.setAttribute('role','img');
    });
  }
  getBoardPresentation(){
    return this.boardPresentation??=new LibraryBoardPresentation(()=>captureBoardView(this));
  }
  beginLibrarySession(){
    // A native close event may still be queued. Retire its read lifetime
    // before the same dialog is presented for another product.
    if(!this.library.open)this.getDialogLifecycle().dismiss(this.library);
    this.endNoteLibrary();
    this.librarySession=(this.librarySession||0)+1;
  }
  openLibrary(trigger=this.openButton,capture=null) {
    const note=this.workspace?.notePlayground,records=note?.active;
    if(this.working||this.noteLibraryOpener&&this.library.open
      ||records&&(!note.canBrowse||!this.workspace.isConnected||this.library.open))return;
    this.beginLibrarySession();
    const view=capture?'saved':'boards',opening=this.librarySession;
    this.selected=null;this.undo=[];this.loaded=false;
    if(records){
      const load=note.loadCaptured();
      this.policyWatch?.cancel();
      this.libraryDrag?.clearDrag();
      this.noteLibraryOpener=trigger;
      this.boardNavigation=this.boardPresentation;
      this.library.dataset.libraryBoardSource='records';
      this.boardPresentation.connect(this.workspace._hass,()=>this.workspace.draft.message(),this.workspace,(frame,source)=>{
        if(!load(frame,source))return false;
        this.library.close();
        return true;
      },{observationScope:'note_library'});
      this.rotation.close?.();
    }else{
      this.view=view;
      q(this.library,'[data-empty]').textContent='';
      this.itemCursor=this.itemPrevious=this.itemNext=null;this.galleryReady=false;
      q(this.library,'[data-category]').replaceChildren(new Option('All categories',''),new Option('Saved',this.savedId));
    }
    this.show(this.library);
    if(records)this.rotation.sync?.();
    q(this.library,`[data-view="${view}"]`).focus();
    if(records&&view==='boards'&&this.rotation.directNote)return this.rotation.open();
    const ready=records?this.switchLibraryView(view):this.run(this.library,async valid=>{
      await this.admitted(valid);
      if(!this.client.owned)await this.categories(this.library,null,valid);
      await this.items(null,valid,0,{reason:'initial'});
      await this.selectInitialLibraryItem(valid);
    },{readOnly:true});
    if(!capture)return ready;
    const transition=this.viewTransition;
    return Promise.resolve(ready).then(()=>{
      if(this.library.open&&this.librarySession===opening&&this.view===view
        &&this.noteLibraryOpener===trigger&&this.viewTransition===transition)return this.presentSave(capture,this.boardPresentation);
    });
  }
  get noteRotationRecordsVisible(){
    return Boolean(this.noteLibraryOpener&&this.recordRotations?.active()&&this.recordRotations.section==='rotations');
  }
  async refreshRecoveredNoteRotations(result,check){
    const progress=result?await this.getLibraryRecovery().recoverOriginal(this.boardPresentation.client,result,check):null;
    check();
    if(!this.noteRotationRecordsVisible)return false;
    // A recovered batch already settled or refilled the visible projection.
    if(!progress||!this.recordRotations.scope)await this.recordRotations.openCatalog({waitForPreview:false});
    check();
    if(progress)q(this.library,'[data-error]').textContent=progress.completed===progress.total?'':bulkFailureText(progress);
    return true;
  }
  endNoteLibrary() {
    if(!this.noteLibraryOpener)return;
    this.advanced?.retire?.();
    this.rotation.close?.();
    this.noteLibraryOpener=null;
    this.boardNavigation=null;
    this.categoryCreationScope=null;
    if(this.categoryTarget?.categoryScope)this.categoryTarget=null;
    if(this.bulkSequence?.client===this.boardPresentation?.client)this.bulkSequence=null;
    this.recordRotations?.resetNavigation();
    this.boardPresentation?.close();
    this.rotation.sync?.();
    this.categoryRail?.activate(this.flagshipRailSource);
    delete this.library.dataset.libraryBoardSource;
    q(this.library,'[data-add-category]').hidden=false;
    this.libraryLayout?.view(this.view);
    this.tabNavigation.sync();
  }
  closeNoteLibrary() {
    this.boardPresentation?.disconnect();
    if(this.noteLibraryOpener)this.getDialogLifecycle().dismiss(this.library);
  }
  async selectInitialLibraryItem(valid) {
    const entry=this.pageEntries?.find(item=>!this.rotation?.active||item.id!=='b34fa6e0-4d76-4fcb-9f82-51dad74b0001'),scope=this.pageScope,session=this.librarySession;
    if(!entry||this.view!=='boards'||!this.galleryReady)return;
    if(this.boardFramesPending===scope&&!this.rotation?.active){
      valid();void this.fillBoardFrames(entry);
      return;
    }
    const cached=this.thumbnailScope===scope?this.thumbnailPayloads?.get(entry.id):null;
    const [item]=matchesLibraryBoardRecord(entry,cached,scope)?[cached]:await libraryThumbnails(this.client,[entry],scope,valid);valid();
    if(this.view!=='boards'||this.pageScope!==scope||this.librarySession!==session)throw libraryError('library_session_changed');
    this.selected=item;
    for(const button of this.library.querySelectorAll('[data-item]'))button.setAttribute('aria-pressed',String(button.dataset.item===item.id));
    this.board(q(this.library,'[data-detail]'),item.message);this.drawGraphicColors();
  }
  waitForLibraryPageRetry(attempt,signal){
    return waitForLibraryRetryDelay(attempt,signal);
  }
  async waitForObservationRetry(attempt){
    const controller=new AbortController();
    this.libraryObservationRetry=controller;
    try{await waitForLibraryRetryDelay(attempt,controller.signal);}
    finally{if(this.libraryObservationRetry===controller)this.libraryObservationRetry=null;}
  }
  items(cursor,valid,preferredOffset=0,options={}){
    const viewing=captureBoardView(this);
    return this.getBoardPresentation().loadWindow(active=>recordReadCurrent(this,this.library,()=>active()&&viewing()),
      ticket=>this.beginCatalogWindow(ticket,cursor,valid,preferredOffset,options),options.readTicket);
  }
  beginCatalogWindow(ticket,cursor,valid,preferredOffset,
    {backwards=false,expectedGeneration=null,authority=null,prepared=null,reason='unspecified',
      committedDelete=null,deleteContinuation=null,retrySettlement=true,pageRetry=0}){
    this.bulkDiagnostic?.refresh(reason);
    const finishLoad=beginLibraryTiming(this.view==='saved'?'saved-load':this.view==='deleted'?'deleted-load':'boards-load');
    const finishReady=beginLibraryReadyTiming();
    this.deferredBoardDelete=this.deferredBoardMove=null;
    authority??=this.pageScope?.authority??null;
    const view=this.view;
    this.itemReadTicket=ticket;
    const {current}=ticket;
    const admitted=valid;valid=()=>{admitted();if(!current())throw libraryError('owned_cancelled');};
    // Keep the last verified projection inert while a same-session navigation
    // stages. A failed, partially adopted page must never supply current rows.
    const list=q(this.library,'[data-items]'),previous=this.view==='boards'&&list?.classList?.contains?.('thumbnail-list')?[...list.querySelectorAll('[data-item]')]
      :['saved','deleted'].includes(this.view)?[...(this.boardListRows?.values()||[])].map(record=>record.button).filter(button=>list.contains(button)):[];
    const retain=this.client.owned&&Boolean(this.pageScope?.authority)&&isPresentationAttached(this,this.library);
    const sameCategory=this.pageScope?.category_id===(q(this.library,'[data-category]').value||null);
    const retainedBoards={rows:new Map(previous.map(row=>[row.dataset.item,row])),positions:new Map(previous.map(row=>[row,row.getBoundingClientRect().left])),scrollLeft:retain&&sameCategory?list.scrollLeft:0};
    const rotation=this.client.owned?this.rotation:null;
    const refresh=rotation?.draftRefresh;let capture,deletedStage,retryAuthority=authority;
    this.library.dataset.libraryLoading='true';this.library.setAttribute('aria-busy','true');
    const prepare=async()=>{
      let categoryId;
      if(!prepared&&reason==='navigation'&&!cursor&&view==='boards'&&rotation?.active&&rotation.boardsNav?.open){
        let scope=this.pageScope;
        if(!scope?.authority){
          const policy=await openLibraryPresentation(this.client,valid,authority);valid();
          retryAuthority=authority={collection:policy.collection,policy_revision:policy.policy_revision};
          scope={authority,generation:policy.generation};
        }
        prepared=await this.prepareQuietBoardsRefresh(scope,valid,null,{
          rotationBoardPicker:true,navigation:true,deferFrames:true});valid();
        categoryId=prepared.category??null;
      }
      capture=prepared?.quietBoards?prepared.draft:refresh?.begin({retainPixels:retain});
      this.recordRotations?.begin({retainPixels:retain&&this.recordRotations.active()});
      if(this.client.owned){
        const keepList=retain&&sameCategory&&(prepared||deleteContinuation)&&['saved','deleted'].includes(this.view)&&!this.inlineSaved;
        if(keepList)retainedBoards.recordScope=this.pageScope;
        const keepBoards=retain&&sameCategory&&prepared?.quietBoards;
        this.cancelLibraryHover();this.hoverTitle?.replaceChildren();if(!keepList)this.clearInlineLibraryPreview();this.closeInlineCategory(false);if(!keepList&&!keepBoards)this.clearSelection();this.pageEntries=[];
        // The initiating row owns a deferred native double-click until this
        // navigation finishes. Completion still verifies session and generation.
        if(reason!=='navigation')this.categorySelection=null;
        this.galleryReady=false;
        if(!(prepared?.quietBoards&&this.boardGalleryVisible&&retain))this.railReady=false;
        if(!retain){q(this.library,'[data-items]').replaceChildren();this.drawCategoryRail(false,true);}
      }
      const policy=prepared?.policy??(this.client.owned?await this.client.ownedPolicy():null);valid();
      retainedBoards.renderAuthority=policy;
      if(authority&&(policy?.collection!==authority.collection||policy.policy_revision!==authority.policy_revision))throw libraryError('connected_unauthorized');
      if(policy)retryAuthority={collection:policy.collection,policy_revision:policy.policy_revision};
      const continuation=deleteContinuation?.scope,filters=deleteContinuation?.filters;
      if(!prepared&&!cursor&&!backwards&&view==='saved'&&this.client.catalog&&policy&&continuation
        &&policy.collection===continuation.collection&&policy.policy_revision===continuation.policyRevision&&policy.generation===continuation.generation
        &&filters?.category_id===(q(this.library,'[data-category]').value||null)&&filters.trashed===false&&filters.users_only===true&&filters.recent===true){
        // Rebuild the current Saved view with the same permission-bearing rows
        // the next batch would otherwise have to fetch again.
        let entries;
        try{entries=await readBulkBoardSelection(this.client,continuation,filters,valid);valid();}
        catch(error){if(error.code==='stale_generation')throw libraryError('stale_page');throw error;}
        prepared={policy,page:{generation:policy.generation,entries,next_cursor:null}};
      }
      const initialGallery=view==='boards'&&Boolean(policy)&&!rotation?.active&&reason==='initial';
      const navigatingGallery=view==='boards'&&Boolean(policy)&&(!rotation?.active||rotation.boardsNav?.open)
        &&reason==='navigation'&&!prepared?.thumbnails;
      const coldRotationSources=view==='boards'&&rotation?.active&&rotation.boardsNav?.open
        &&!prepared?.thumbnails&&!this.thumbnailVisuals?.size;
      const deferSourceFrames=Boolean(prepared?.deferredFrames||initialGallery||navigatingGallery||coldRotationSources);
      const deferRecords=Boolean(policy)&&['saved','deleted'].includes(view);
      const window=await this.readCatalogBoardWindow(cursor,valid,preferredOffset,{backwards,expectedGeneration,retainedBoards,prepared,categoryId});valid();
      let thumbnails=prepared?.thumbnails;
      if(policy){
        if(policy.generation!==window.page.generation)throw libraryError('stale_page');
        if(view==='boards'&&!deferSourceFrames&&!thumbnails)
          thumbnails=await this.prepareCatalogBoardFrames(window,valid);
        if(capture&&!prepared?.quietBoards)await refresh.validate(capture,policy,valid);
        if(rotation?.active&&!prepared?.rotationBoardPicker){const generation=await rotation.refreshRotations(valid,policy);valid();if(generation!==policy.generation)throw libraryError('stale_page');}
        if(this.recordRotations?.active())deletedStage=await this.recordRotations.prepare(policy,valid,{visibleOnly:true});
      }
      const admission=policy&&{client:this.client,policy,pages:[window.page,window.categories,...(window.blank?[window.blank]:[])],
        closing:prepared?.quietBoards?policy:null,check:valid};
      return {admission,window,policy,thumbnails,deferRecords,deferSourceFrames,navigatingGallery,initialGallery};
    };
    const adopt=({window,policy})=>this.adoptCatalogBoardWindow(window,policy);
    const paint=async({policy,thumbnails,deferRecords,deferSourceFrames,navigatingGallery,initialGallery})=>{
      if(deferRecords||!deferSourceFrames)await this.publishBoardWindow(valid,retainedBoards,thumbnails);
      valid();
      if(policy){
        if(deletedStage)this.recordRotations.commit(deletedStage,valid);
        if(capture)refresh.commit(capture,valid);
        if(rotation?.active)rotation.boardPickerRefreshPending=false;
      }
      if(deferSourceFrames){
        await this.publishBoardWindow(valid,retainedBoards,prepared?.deferredFrames?.cache,true);valid();
        if(navigatingGallery||!prepared?.deferredFrames&&!initialGallery)void this.fillBoardFrames();
      }
      this.library.dataset.libraryLoading='false';this.libraryLayout?.view(this.view);
      finishReady(current);
    };
    const failed=async error=>{
      // Superseded reads must neither blank nor unlock a newer projection.
      if(this.itemReadTicket!==ticket)throw libraryError('owned_cancelled');
      if(error.code==='owned_cancelled')throw error;
      if(reason==='navigation'&&this.savedMoveBrowsing?.navigationRead){
        admitted();
        throw error;
      }
      if(current()){
        if(committedDelete&&retrySettlement&&this.client.owned&&authority&&['stale_page','library_busy'].includes(error.code)){
          valid();
          return this.items(cursor,admitted,preferredOffset,{backwards,expectedGeneration,authority,reason,committedDelete,deleteContinuation,retrySettlement:false});
        }
        // Even an atomic Board page can be superseded before the view finishes
        // staging its other reads. Rebuild under the same authority, never
        // retry with the prepared page that just failed validation.
        if(!committedDelete&&retryAuthority&&(expectedGeneration===null||reason==='page')
          &&canRetryStaleLibraryPage(view,reason,this.rotation?.active,error.code,pageRetry)){
          return await this.getLibraryNavigation().recoverStalePage({
            view,reason,authority:retryAuthority,attempt:pageRetry,
            check:valid,admitted,current,readTicket:ticket,
          });
        }
        const failure=committedDelete??ERRORS[error.code]??'Library could not be refreshed. Try Refresh.';
        if(this.client.owned){
          if(committedDelete)this.invalidateOwnedLibrary(failure);
          else{
            if(!this.pageScope?.authority&&libraryReadFailure(error.code)!=='authority'){
              this.pageEntries=[];this.pageScope=null;this.galleryReady=this.railReady=false;
              this.clearSelection();this.clearInlineLibraryPreview();
              q(this.library,'[data-items]').replaceChildren();
            }
            this.reportLibraryReadFailure(error,'refresh');
          }
        }
        else{this.pageEntries=[];this.pageScope=null;this.galleryReady=false;this.categorySelection=null;this.railReady=false;this.clearSelection();this.drawCategoryRail(false);q(this.library,'[data-items]').replaceChildren();}
        if(!this.pageEntries.length)q(this.library,'[data-empty]').textContent=committedDelete&&this.client.owned?'':'Library could not be refreshed. Try Refresh.';
      }
      throw error;
    };
    const settled=()=>{
      finishLoad();
      if(current()){
        delete this.library.dataset.stalePageRecovery;
        this.library.dataset.libraryLoading='false';
        this.library.removeAttribute('aria-busy');
      }
    };
    return {prepare,adopt,paint,failed,settled};
  }
  async readCatalogBoardWindow(cursor,valid,preferredOffset,{backwards,expectedGeneration,retainedBoards,prepared,categoryId,verifiedCategories=null}) {
    this.listTypeAhead=null;this.cancelLibraryHover();
    if(!Object.hasOwn(this.library.dataset,'stalePageRecovery'))q(this.library,'[data-empty]').textContent='';
    this.focusAfter=this.library;
    // Invalidate old targets before awaiting a new page, including failed reads.
    const retainedScope=retainedBoards?.recordScope;
    const retainedSelection=retainedScope?{savedSelection:this.savedSelection,deletedSelection:this.deletedSelection,
      savedAnchor:this.savedAnchor,deletedAnchor:this.deletedAnchor,selected:prepared?.selection??this.selected}:null;
    this.pageEntries=[];this.pageScope=null;this.itemCursor=this.itemPrevious=this.itemNext=null;this.galleryOffset=0;this.galleryReady=false;this.selected=null;this.savedSelection=new Set();this.deletedSelection=new Set();this.savedAnchor=this.deletedAnchor=null;
    const select=q(this.library,'[data-category]'),usersOnly=this.client.catalog===true&&this.view==='saved',scope={trashed:this.view==='deleted',category_id:categoryId===undefined?select.value||null:categoryId,...(usersOnly?{users_only:true}:{}),...(['saved','deleted'].includes(this.view)?{recent:true}:{})};
    const includeCategories=this.client.owned&&!verifiedCategories&&(this.categoryPage?.generation!==retainedBoards?.renderAuthority?.generation||Boolean(this.categoryUsersOnly)!==usersOnly||!this.categoryPage);
    const includePermissions=this.client.owned&&scope.trashed&&Boolean(this.savedMoveBrowsing);
    const args={limit:32,cursor,...scope,...(backwards?{backwards:true}:{}),
      ...(['saved','deleted'].includes(this.view)?{include_details:true}:{}),
      ...(includeCategories?{include_categories:true}:{}),...(includePermissions?{include_permissions:true}:{})};
    const {page,categories}=await readLibraryBoardEnvelope(
      async()=>({page:prepared?.page??await this.getBoardPresentation().readBoardPage(this.client,args,valid)}),
      page=>verifiedCategories??(this.categoryPage?.generation===page.generation&&Boolean(this.categoryUsersOnly)===usersOnly
        ?this.categoryPage:this.readCatalogCategories(usersOnly,valid,prepared?.categories??page.category_page)),
      valid,{generation:expectedGeneration});
    if(scope.trashed&&scope.category_id&&!cursor&&!page.entries.length
      &&(scope.category_id===this.savedId?Number(categories.counts.saved_deleted)===0
        :!categories.entries?.some(category=>category.id===scope.category_id))){
      return this.readCatalogBoardWindow(null,valid,0,{expectedGeneration:page.generation,retainedBoards,categoryId:null,verifiedCategories:categories});
    }
    const blank=this.view==='boards'&&this.rotation?.active?(prepared?.blank??await this.client.rotationBlankSource()):null;valid();
    if(blank&&blank.generation!==page.generation)throw libraryError('stale_page');
    const entries=blank?rotationSourceEntries(page,{category:scope.category_id,cursor}):page.entries;
    const offset=Math.min(preferredOffset,Math.max(0,Math.floor((entries.length-1)/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS));
    return {page,categories,scope,blank,usersOnly,categoryId,cursor,backwards,entries,offset,retainedSelection,retainedScope};
  }
  prepareCatalogBoardFrames({entries,offset,scope,page},valid){
    return libraryThumbnails(this.client,this.visibleCatalogBoards(entries,offset),{...scope,generation:page.generation},valid);
  }
  visibleCatalogBoards(entries,offset){
    return entries.slice(offset,offset+LIBRARY_THUMBNAILS)
      .filter(item=>!this.rotation?.active||item.id!=='b34fa6e0-4d76-4fcb-9f82-51dad74b0001');
  }
  adoptCatalogBoardWindow({page,categories,scope,blank,usersOnly,categoryId,cursor,backwards,entries,offset,retainedSelection,retainedScope},policy){
    if(categoryId!==undefined)q(this.library,'[data-category]').value=categoryId??'';
    if(this.categoryPage!==categories||Boolean(this.categoryUsersOnly)!==usersOnly)this.installCategoryPage(this.library,categories,usersOnly);
    this.rotationBlank=blank;
    this.itemPrevious=page.previous_cursor??null;
    this.itemCursor=page.previous_cursor===undefined?(cursor??null):page.previous_cursor;
    this.itemNext=page.next_cursor;
    this.pageEntries=entries;
    this.pageScope={...scope,generation:page.generation,...(policy?{authority:Object.freeze({collection:policy.collection,policy_revision:policy.policy_revision})}:{})};
    if(retainedSelection&&retainedScope.category_id===scope.category_id&&retainedScope.trashed===scope.trashed){
      Object.assign(this,retainedSelection);
      this.retainBoardListSelection(this.pageEntries);
    }
    this.itemPageAnchor=cursor??null;
    this.itemBackwards=backwards;
    this.galleryOffset=offset;
    for(const tab of this.library.querySelectorAll('[data-view]'))tab.setAttribute('aria-pressed',String(!this.rotation?.active&&tab.dataset.view===this.view));
    this.tabNavigation?.sync();
  }
  async publishBoardWindow(valid,retainedBoards,thumbnails,metadataOnly=false){
    const records=['saved','deleted'].includes(this.view);
    if(records){valid();this.drawCategoryRail(true);}
    await this.drawItems(valid,retainedBoards,thumbnails,metadataOnly);valid();
    if(!records)this.drawCategoryRail(true);
    q(this.library,'[data-empty]').textContent=this.pageEntries.length?'':libraryEmptyText(this.view,{category:this.pageScope.category_id});this.focusAfter=this.library;
  }
  clearSelection() {this.closeInlineSaved(false);this.savedSelection=new Set();this.savedAnchor=null;this.deletedSelection=new Set();this.deletedAnchor=null;this.selected=null;this.drawGraphicColors();for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed','false');if(this.view==='boards')this.board(q(this.library,'[data-detail]'),blankLibraryMessage());else q(this.library,'[data-detail]').replaceChildren();}
  itemButton(item,button=document.createElement('button'),preserveContent=false) {
    if(!preserveContent)button.textContent=libraryDisplayName(item);button.setAttribute('aria-label',libraryDisplayName(item));if(!['saved','deleted'].includes(this.view))button.title=libraryDisplayName(item);button.setAttribute('aria-pressed','false');button.dataset.item=item.id;
    if(['saved','deleted'].includes(this.view))button.setAttribute('aria-keyshortcuts','ArrowUp ArrowDown Home End PageUp PageDown Space Control+Space Shift+ArrowUp Shift+ArrowDown Shift+Home Shift+End');
    button.onclick=event=>{this.listTypeAhead=null;return this.view==='deleted'?this.selectDeletedItem(item,event):this.selectLibraryItem(item,button,event);};button.ondblclick=event=>{event?.stopPropagation?.();return this.doubleClickSaved(button);};
    if(['saved','deleted'].includes(this.view)){button.onpointerenter=event=>{if(event.pointerType!=='touch')this.scheduleLibraryHover(button);};button.onfocus=()=>this.scheduleLibraryHover(button);button.onpointerleave=()=>this.cancelLibraryHover();button.onblur=()=>this.cancelLibraryHover();}
    return button;
  }
  installLibraryHover() {
    const host=document.createElement('div');host.dataset.libraryHover='';host.className='library-hover';host.hidden=true;host.setAttribute('role','tooltip');const title=document.createElement('div'),board=document.createElement('div');board.className='board';host.append(title,board);this.library.append(host);this.hoverHost=host;this.hoverTitle=title;this.hoverBoard=board;
    const style=document.createElement('style');style.textContent='.library-hover{position:fixed;z-index:10;pointer-events:none;width:330px;max-width:calc(100vw - 32px);padding:8px;background:var(--card-background-color);border:1px solid var(--vh-text-accent);border-radius:6px;box-shadow:0 4px 12px #0006}.library-hover[hidden]{display:none}.library-hover .board{width:100%;margin-top:6px}.library-hover .cell{font-size:8px}';this.workspace.shadowRoot.append(style);
    this.library.addEventListener('scroll',()=>this.cancelLibraryHover(),true);this.library.addEventListener('pointerdown',()=>{this.listTypeAhead=null;this.cancelLibraryHover();},true);
  }
  get hoverTask() {return this.libraryHover?.task??null;}
  getLibraryHover() {
    return this.libraryHover??=new LibraryHoverPreview({
      surface:()=>({host:this.hoverHost,title:this.hoverTitle,board:this.hoverBoard}),
      viewport:()=>this.workspace.ownerDocument.defaultView,draw:(board,message)=>this.board(board,message),
      settled:()=>this.policyWatch?.poke(),
      read:entry=>libraryDetail(this.client,entry),trashed:libraryTrashed,
      page:scope=>this.client.page('page_items',{category_id:scope.category_id,trashed:scope.trashed,limit:1,...(scope.users_only?{users_only:true}:{})}),
      capture:row=>this.captureLibraryHover(row),
      current:owner=>this.workspace.isConnected&&this.library.open&&owner.row.isConnected&&(owner.page
        ?this.noteLibraryOpener&&this.boardPresentation.canPreviewHover(owner)
        :!this.working&&!this.client.unresolved&&!this.drag&&owner.epoch===this.epoch&&owner.session===this.librarySession&&owner.view===this.view&&owner.scope===this.pageScope)
    });
  }
  scheduleLibraryHover(row) {this.getLibraryHover().schedule(row,target=>this.requestLibraryHover(target));}
  dismissLibraryHover(event) {
    if(event.defaultPrevented||event.isComposing||event.key!=='Escape'||!this.hoverHost||this.hoverHost.hidden)return false;
    event.preventDefault();event.stopPropagation?.();this.cancelLibraryHover();return true;
  }
  cancelLibraryHover() {
    if(this.libraryHover)this.libraryHover.cancel();
    else if(this.hoverHost){this.hoverHost.hidden=true;this.hoverTitle?.replaceChildren();this.hoverBoard.replaceChildren();}
  }
  requestLibraryHover(row) {return this.getLibraryHover().request(row);}
  captureLibraryHover(row) {
    const group=row.closest?.('[data-saved-row],[data-deleted-row]');
    if(group?.querySelector('.library-inline-board-preview')){this.cancelLibraryHover();return null;}
    if(this.noteLibraryOpener)return this.boardPresentation.captureHover(row,group);
    if(this.working||this.client.unresolved||this.client.busy||this.hoverTask||this.drag||this.inlineSaved||this.inlineCategory||!this.library.open||!this.workspace.isConnected||!['saved','deleted'].includes(this.view)||!row.isConnected||row.disabled||!this.library.contains(row))return null;
    if([this.save,this.overwrite,this.edit,this.purge,this.categoryEdit,this.categoryDelete,this.contextMenu].some(dialog=>dialog?.open))return null;
    const entry=this.pageEntries.find(item=>item.id===row.dataset.item);if(!entry)return null;
    const scope=this.pageScope;
    const owner={row,group,entry,epoch:this.epoch,session:this.librarySession,view:this.view,scope};
    if(scope?.authority)owner.readVerified=valid=>{
      const check=()=>{if(!valid())throw libraryError('owned_cancelled');};
      return readLibraryBoardPresentationPreview(this.client,entry,check,{
        authority:scope.authority,generation:scope.generation,scope:{trashed:scope.trashed},
        readPoint:async()=>{
          const item=await readVerifiedLibraryBoard(this.client,entry,check,{trashed:scope.trashed,preview:true},libraryDetail);
          if(item.is_original&&item.purged)throw libraryError('item_gone');
          return item;
        },
      });
    };
    return owner;
  }
  savedRowTarget(row,{load=false}={}) {
    const entry=this.pageEntries.find(item=>item.id===row.dataset.item);
    if((load?!this.canUseBoardDraft(entry):libraryWriteBlocked(this))||!this.pageScope||this.inlineSaved||this.view!=='saved'||(this.savedSelection?.size||0)>1||!this.library.contains(row)||!row.isConnected)return null;
    if(!entry||entry.is_original===true)return null;
    return Object.freeze({...entry,kind:'item',row,generation:this.pageScope.generation,scope:this.pageScope.category_id,users_only:this.pageScope.users_only===true,epoch:this.epoch,session:this.librarySession,view:this.view});
  }
  activateSavedRow(row,action) {
    const target=this.savedRowTarget(row,{load:action==='load'});if(!target)return;
    if(action==='edit')return this.beginSavedEdit(row);
    if(action==='delete')return this.changeItem('delete',target);
    if(action==='load')return this.loadSelected(target);
  }
  boardListRow(item,button,context,prior){
    return reconcileBoardRecord(item,button,{
      context,prior,synced:this.client?.owned===true,
      build:choice=>({row:this.view==='saved'?this.savedBoardRow(item,choice):this.deletedBoardRow(item,choice)}),
    });
  }
  retainBoardListSelection(entries){
    for(const kind of ['saved','deleted']){
      const selection=kind+'Selection',anchor=kind+'Anchor';
      const retained=retainLibraryBoardSelection(entries,this[selection],this[anchor],true);
      this[selection]=retained.selected;
      this[anchor]=retained.anchor;
    }
    const point=this.selected,current=point&&entries.find(row=>row.id===point.id&&row.is_original===point.is_original);
    this.selected=current?.message?current:current&&matchesLibraryBoardRecord(current,point,{trashed:this.view==='deleted'})
      ?{...point,...current}:null;
  }
  savedBoardRow(item,button) {
    const {row}=libraryBoardRecordRow(item,button,{capturedLabel:libraryCapturedLabel,synced:this.client?.owned===true,
      activate:action=>this.activateSavedRow(button,action)});
    row.onclick=event=>{if(this.inlineSaved||event.target.closest('button,input,select,a'))return;button.onclick?.(event);};
    row.ondblclick=event=>{const control=event.target.closest('button,input,select,textarea,a,[contenteditable="true"]');if(control&&control!==button)return;event.stopPropagation();return this.doubleClickSaved(button);};return row;
  }
  syncSavedRowActions() {
    this.syncInlineLibraryPreview();
    const multiple=(this.savedSelection?.size||0)>1;
    for(const group of this.library.querySelectorAll('[data-saved-actions]')){
      const row=group.parentElement,selected=String(this.view==='saved'&&this.savedSelection?.has(row.dataset.savedRow)===true);
      if(row.dataset.selected!==selected)row.dataset.selected=selected;
      group.hidden=this.view!=='saved'||multiple||Boolean(this.inlineSaved);
      for(const control of group.querySelectorAll('button')){
        const blocked=control.dataset.savedAction==='load'
          ? !this.canUseBoardDraft(this.pageEntries.find(entry=>entry.id===row.dataset.savedRow))
          : libraryWriteBlocked(this);
        control.disabled=blocked||multiple||Boolean(this.inlineSaved);
      }
    }
  }
  canQueueDeletedBoard(entry,command){
    const active=this.deletedBoardFlight;
    return this.working&&entry?.is_original===false&&entry['can_'+command]===true
      &&(this.canQueueSavedMoveRecovery||active&&!active.next&&Boolean(this.client.owned)&&!this.client.unresolved&&entry.id!==active.target.id);
  }
  deletedRowTarget(row,command) {
    if(this.view!=='deleted'||(this.deletedSelection?.size||0)>1||!row.isConnected||!this.library.contains(row))return null;
    const entry=this.pageEntries.find(value=>value.id===row.dataset.item);if(!entry)return null;
    if(this.working?!this.canQueueDeletedBoard(entry,command):this.client.unresolved)return null;
    const authority=this.pageScope.authority;
    return Object.freeze({...entry,kind:'item',row,trashed:true,generation:this.pageScope.generation,scope:this.pageScope.category_id,users_only:false,epoch:this.epoch,session:this.librarySession,view:this.view,
      authority:authority&&{collection:authority.collection,policyRevision:authority.policy_revision}});
  }
  async activateDeletedRow(row,command) {
    if(!['restore','purge'].includes(command))return;
    const target=this.deletedRowTarget(row,command);if(!target)return;
    if(command==='purge'&&this.client.owned&&target.is_original===true)return;
    if(this.working){
      const confirmation=command==='purge'?{names:[target.name],help:permanentBoardDeletePrompt(1)}:undefined;
      if(this.queueSavedMoveRecovery(()=>this.dispatchDeletedRow(target,command,{queued:true}),confirmation))return;
      this.deletedBoardFlight.next={target,command};
      this.buttons();
      return;
    }
    return this.dispatchDeletedRow(target,command);
  }
  async dispatchDeletedRow(target,command,{queued=false}={}){
    const flight=command==='restore'&&target.authority&&this.client.owned&&target.is_original===false?{target,next:null}:null;
    if(flight)this.deletedBoardFlight=flight;
    let completed=false;
    try{completed=await this.run(this.library,async valid=>{
      const ordinary=this.client.owned&&target.authority&&!target.is_original;
      const check=()=>{valid();if(target.session!==this.librarySession||target.epoch!==this.epoch||!queued&&target.view!==this.view||this.client.unresolved)throw libraryError('library_session_changed');};
      const recovery=this.getLibraryRecovery();
      check();
      const scope=ordinary?await recovery.currentBoardRecoveryScope(target.authority,check):null;
      const item=scope?await recovery.readOrdinaryDeletedBoard(target,check):await this.readLibraryContext(target,valid);
      const generation=scope?.generation??target.generation;
      if(command==='purge'&&!queued||command==='restore'&&await this.hasRestoreConflict([item],generation,valid)){this.showItemConfirmation(command,item,generation);return;}
      const action=libraryItemCommand(command,item,generation);this.deletedActionCapture=Object.freeze({id:item.id,name:item.name,is_original:item.is_original===true,command:action.command,prior:item});
      const options=this.client.owned&&!item.is_original?{...(command==='restore'?{requestDelta:true}:{}),expectedGeneration:generation,
        ...(scope?{expectedCollection:scope.collection,expectedPolicyRevision:scope.policyRevision}:{})}:undefined;
      const result=await this.mutation(action.command,action.args,valid,options);
      await this.finishDeletedAction(this.deletedActionCapture,result,valid,false,queued);this.deletedActionCapture=null;
    });}finally{if(flight&&this.deletedBoardFlight===flight)this.deletedBoardFlight=null;}
    if(completed&&flight?.next&&!this.client.unresolved&&this.library.open){
      const next=flight.next;
      if(next.target.session===this.librarySession&&next.target.epoch===this.epoch&&next.target.view===this.view)
        await this.dispatchDeletedRow(next.target,next.command);
    }
    return completed;
  }
  deletedBoardRow(item,button) {
    const {row}=libraryBoardRecordRow(item,button,{deleted:true,name:libraryDisplayName(item),capturedLabel:libraryCapturedLabel,
      synced:this.client?.owned===true,activate:action=>this.activateDeletedRow(button,action)});
    row.onclick=event=>{if(event.target.closest('button,input,select,a'))return;button.onclick?.(event);};return row;
  }
  syncDeletedRowActions() {
    this.syncInlineLibraryPreview();
    const multiple=(this.deletedSelection?.size||0)>1;
    for(const group of this.library.querySelectorAll('[data-deleted-actions]')){group.hidden=this.view!=='deleted'||multiple;const entry=this.pageEntries.find(entry=>entry.id===group.parentElement.dataset.deletedRow),original=this.client.owned&&entry?.is_original===true;for(const control of group.querySelectorAll('button')){const restoreOnly=original&&control.dataset.deletedAction==='purge';const blocked=this.working?!this.canQueueDeletedBoard(entry,control.dataset.deletedAction):this.client.unresolved;control.disabled=blocked||multiple||restoreOnly;control.title=restoreOnly?BOARD_LABELS.BundledRestoreOnly:control.getAttribute?.('aria-label')||'';}}
  }
  async selectLibraryItem(item,row,event) {
    if(event?.detail>1)return;
    if(this.working&&!this.canBrowseBoardGallery){if(this.view==='saved')this.selectBoardDuringSavedMove(item,event);return;}
    if(this.view==='saved'&&this.client.owned)return this.selectRecordItem(item,event);
    const saved=this.view==='saved',batch=saved?planLibraryBoardSelection(this.pageEntries,this.savedSelection||[],item.id,this.view,this.savedAnchor,event):null;
    if(saved&&!batch)throw libraryError('stale_revision');
    const selection=this.getSelectionContinuation().begin('item',row);let ready=false;
    const galleryScope=this.canBrowseBoardGallery?this.pageScope:null;
    const currentSaved=()=>this.itemSelection===selection&&this.workspace.isConnected&&this.library.open&&row.isConnected&&this.view===selection.view&&this.epoch===selection.epoch&&this.librarySession===selection.session&&this.pageScope?.generation===selection.generation;
    await this.runLibraryBrowse(async valid=>{
      if(galleryScope&&(this.view!=='boards'||this.pageScope!==galleryScope||this.itemSelection!==selection))return;
      // Keep the verified Saved frame while the next selection is read. Clearing
      // it before either await briefly removes every highlight and row action.
      if(!saved)this.clearSelection();
      try{
        const detail=await libraryDetail(this.client,item,valid);valid();if(detail.id!==item.id||detail.revision!==item.revision||libraryTrashed(detail)||Boolean(detail.is_original)!==Boolean(item.is_original)||(saved&&detail.is_original===true))throw libraryError('stale_revision');
        if(galleryScope&&this.pageScope!==galleryScope)throw libraryError('owned_cancelled');
        if(saved){const page=await this.client.page('page_items',{category_id:this.pageScope.category_id,trashed:false,...(this.client.catalog?{users_only:true}:{}),limit:1});valid();if(page.generation!==selection.generation)throw libraryError('stale_generation');}
        let point=!saved||batch.identities.length===1&&batch.identities.includes(detail.id)?detail:null;
        if(saved&&batch.identities.length===1&&!point){const remaining=this.pageEntries.find(entry=>entry.id===batch.identities[0]);point=await libraryDetail(this.client,remaining);valid();if(point.id!==remaining.id||point.revision!==remaining.revision||point.is_original===true||libraryTrashed(point))throw libraryError('stale_revision');}
        if(saved){if(!currentSaved())throw libraryError('library_session_changed');this.closeInlineSaved(false);this.savedSelection=new Set(batch.identities);this.savedAnchor=batch.anchor;this.deletedSelection=new Set();this.deletedAnchor=null;}
        this.selected=point;
        for(const button of this.library.querySelectorAll('[data-item]')){const pressed=String(saved?this.savedSelection.has(button.dataset.item):button.dataset.item===item.id);if(button.getAttribute?.('aria-pressed')!==pressed)button.setAttribute('aria-pressed',pressed);}
        if(this.selected)this.board(q(this.library,'[data-detail]'),this.selected.message);if(saved)this.focusAfterElement=row;this.drawGraphicColors();ready=true;
      }catch(error){if(saved){valid();if(currentSaved())this.clearSelection();}throw error;}
    });
    if(this.getSelectionContinuation().complete('item',selection,ready)){
      if(selection.pendingLoad&&this.view==='boards')return this.doubleClickCarousel(row);
      if(selection.pendingLoad&&this.view==='saved')return this.doubleClickSaved(row);
      if(selection.pendingEdit)return this.beginSavedEdit(row);
    }
  }
  clearInlineLibraryPreview() {this.inlineBoardPreview?.element.remove();this.inlineBoardPreview=null;}
  syncInlineLibraryPreview() {
    if(this.working)return;
    const selection=this.view==='saved'?this.savedSelection:this.view==='deleted'?this.deletedSelection:null,item=this.selected;
    const button=item&&selection?.size===1&&selection.has(item.id)?[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===item.id):null;
    const host=!this.inlineSaved&&button?.closest?.('[data-saved-row],[data-deleted-row]');
    if(!host||!this.library.open){this.clearInlineLibraryPreview();return;}
    const display=JSON.stringify(this.metadata.display);
    const context=JSON.stringify([this.view,this.epoch,this.librarySession,
      this.pageScope?.authority?.collection,this.pageScope?.authority?.policy_revision]);
    const focused=this.workspace.shadowRoot?.activeElement;
    const focusedPreview=focused&&this.inlineBoardPreview?.element.contains(focused);
    this.inlineBoardPreview=reconcileInlineBoardPreview(this.inlineBoardPreview,host,item,{
      context,display,variant:this.workspace.specialBit,renderer:this.renderer,
      paint:(element,message)=>this.board(element,message),synced:this.view==='saved'&&this.client.owned,
    });
    const {element}=this.inlineBoardPreview;
    element.ondblclick=event=>{event.stopPropagation();return this.doubleClickBoardPreview(item);};
    if(focusedPreview&&!element.contains(focused)){button.focus?.({preventScroll:true});this.focusAfterElement=button;}
  }
  loadSelected(expected=null) {
    if(this.rotation?.active)return this.rotation.add(expected?.id);
    const picked=expected||this.selected;
    if(!this.canUseBoardDraft(picked))return;
    if(this.working&&this.canQueueBoardDraftLoad(picked)){
      const view=this.view,category=this.pageScope.category_id,authority=this.pageScope.authority;
      const epoch=this.epoch,session=this.librarySession;
      if(this.queueSavedMoveDraftLoad(async()=>{
        const current=this.pageScope;
        if(this.epoch!==epoch||this.librarySession!==session||this.view!==view||current?.category_id!==category||current.authority?.collection!==authority.collection
          ||current.authority?.policy_revision!==authority.policy_revision)return;
        const entry=this.pageEntries.find(row=>row.id===picked.id&&row.revision===picked.revision&&row.category_id===picked.category_id);
        if(!entry)return;
        const button=[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===entry.id);
        if(view==='saved'&&button){const target=this.savedRowTarget(button,{load:true});if(target)return this.loadSelected(target);}
        else if(this.selected?.id===entry.id&&this.selected.revision===entry.revision)return this.loadSelected();
      }))return;
    }
    if(this.working)return;
    const selected=expected||this.selected,scope=this.pageScope,pattern=this.patternPreview?.owner===selected?this.patternPreview.snapshot:null,variant=!pattern&&selected.is_original===true&&selected.colors?.includes(selected.color);
    return this.run(this.library,async valid=>{
      // Revalidate the selected frozen variant, not the original default board.
      const item=scope?.authority&&!selected.is_original
        ?await this.readBoardDraftFrame(selected,scope,expected,valid)
        :expected?await this.readLibraryContext(expected,valid):variant?await this.client.variant(selected.id,selected.color):await libraryDetail(this.client,selected);
      valid();
      if((!expected&&this.selected!==selected)||item.id!==selected.id||libraryTrashed(item)||item.revision!==selected.revision||item.category_id!==selected.category_id||Boolean(item.is_original)!==Boolean(selected.is_original)||(selected.is_original&&(item.replacement_id!==selected.replacement_id||(variant&&item.color!==selected.color))))throw libraryError('stale_revision');
      if(pattern&&(item.color_pattern!==true||JSON.stringify(item.colors)!==JSON.stringify(PATTERN_COLORS)))throw libraryError('stale_revision');
      if(selected.is_original){const page=await this.client.page('page_items',{category_id:scope.category_id,trashed:false,limit:1});valid();if(page.generation!==scope.generation)throw libraryError('stale_generation');if(this.selected!==selected)throw libraryError('stale_revision');}
      const message=pattern?createColorPattern(pattern,isNoteFrame(item.message)?'Note':'Flagship'):item.message;
      const source=scope?.authority&&!selected.is_original?item.id:null;
      this.workspace.edit(()=>this.workspace.draft.load(message,this.workspace.values,source));
      this.loaded=true;this.library.close();
    });
  }
  readBoardDraftFrame(selected,scope,expected,valid){
    const check=()=>{
      valid();
      if(this.pageScope!==scope||(!expected&&this.selected!==selected))throw libraryError('stale_revision');
      if(expected)this.assertLibraryContext(expected);
    };
    return readLibraryBoardPresentationPreview(this.client,selected,check,{
      authority:scope.authority,generation:scope.generation,scope:{trashed:false},
      readPoint:()=>libraryDetail(this.client,selected,check,{preview:true}),
    });
  }
  installBulkRecovery() {
    this.recoveryInstalled=true;
    q(this.library,'footer').insertAdjacentHTML('afterbegin','<button data-delete-selected hidden></button><button data-purge-selected hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg></button><button class="primary" data-button-family="Primary" data-restore-selected hidden></button>');
    q(this.library,'[data-delete-selected]').textContent=BOARD_LABELS.DeleteTitleCase;
    q(this.library,'[data-restore-selected]').textContent=UI_LABELS.RestoreMessage;
    const purge=q(this.library,'[data-purge-selected]');purge.title=UI_LABELS.PermanentlyDeleteSelectedBoards;purge.setAttribute('aria-label',purge.title);
    q(this.library,'[data-items]').insertAdjacentHTML('beforebegin','<p data-recovery-selection hidden role="status"></p><p id="library-selection-help" class="sr-only">Ctrl-click toggles; Shift-click selects a range. Arrows/Home/End/Page Up/Down navigate; type a name to jump among loaded rows; Shift extends; Ctrl moves focus only; Ctrl+Space toggles. Changing category or tab clears the selection.</p>');
    q(this.library,'[data-items]').setAttribute('aria-describedby','library-selection-help');
    q(this.library,'#library-selection-help').textContent+=' Ctrl+A selects eligible records across the current category; changing category or tab clears that selection.';
    q(this.purge,'p').insertAdjacentHTML('afterend','<ul data-recovery-items tabindex="0"></ul>');
    this.library.addEventListener('close',()=>{if(!this.library.open){this.savedSelection=new Set();this.savedAnchor=null;this.deletedSelection=new Set();this.deletedAnchor=null;}});
    this.purge.addEventListener('close',()=>{if(!this.purge.open){this.bulkCapture=null;q(this.purge,'[data-recovery-items]').replaceChildren();}});
  }
  getRecordSelectionReads(){
    return this.recordSelectionReads??=new LibraryRecordSelectionReads(this,{detail:libraryDetail,trashed:libraryTrashed,previewOwner:this.getBoardPresentation().previews});
  }
  selectRecordItem(entry,event={}){return this.getRecordSelectionReads().select(entry,event);}
  selectBoardDuringSavedMove(entry,event={}){return this.getRecordSelectionReads().selectDuringMove(entry,event);}
  selectDeletedItem(entry,event={}) {
    if(this.selectBoardDuringSavedMove(entry,event))return;
    if(this.working||this.client.unresolved||this.view!=='deleted')return;
    if(this.client.owned)return this.selectRecordItem(entry,event);
    const entries=this.pageEntries;
    const selection=planLibraryBoardSelection(entries,this.deletedSelection||[],entry.id,this.view,this.deletedAnchor,event);
    if(!selection)throw libraryError('stale_revision');
    const scope=this.pageScope,epoch=this.epoch,session=this.librarySession,current=()=>this.view==='deleted'&&this.pageScope===scope&&this.epoch===epoch&&this.librarySession===session;
    return this.run(this.library,async valid=>{
      try{
      const detail=await libraryDetail(this.client,entry);valid();if(detail.id!==entry.id||detail.revision!==entry.revision||!libraryTrashed(detail)||Boolean(detail.is_original)!==Boolean(entry.is_original))throw libraryError('stale_revision');
      const page=await this.client.page('page_items',{category_id:scope.category_id,trashed:true,limit:1});valid();if(page.generation!==scope.generation)throw libraryError('stale_generation');
      let point=selection.identities.includes(detail.id)?detail:null;
      if(selection.identities.length===1&&!point){const remaining=entries.find(item=>item.id===selection.identities[0]);if(!remaining)throw libraryError('stale_revision');point=await libraryDetail(this.client,remaining);valid();if(point.id!==remaining.id||point.revision!==remaining.revision||!libraryTrashed(point)||Boolean(point.is_original)!==Boolean(remaining.is_original))throw libraryError('stale_revision');}
      if(!current())throw libraryError('library_session_changed');this.deletedSelection=new Set(selection.identities);this.deletedAnchor=selection.anchor;this.selected=point;
      for(const row of this.library.querySelectorAll('[data-item]')){const pressed=String(this.deletedSelection.has(row.dataset.item));if(row.getAttribute?.('aria-pressed')!==pressed)row.setAttribute('aria-pressed',pressed);}
      if(this.selected)this.board(q(this.library,'[data-detail]'),this.selected.message);else q(this.library,'[data-detail]').replaceChildren();
      this.focusAfterElement=[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===entry.id);
      }catch(error){valid();if(current())this.clearSelection();throw error;}
    });
  }
  getLibraryRecovery() {
    if(this.libraryRecovery)return this.libraryRecovery;const panel=this;
    this.libraryRecovery=new LibraryRecovery({
      hasRestoreConflict:(...args)=>panel.hasRestoreConflict(...args),
      finishBulkDeletion:(...args)=>panel.finishBulkDeletion(...args),
      finishBulkRecovery:(...args)=>panel.finishBulkRecovery(...args),
      finishBulkPurge:(...args)=>panel.finishBulkPurge(...args),
      showItemConfirmation:(...args)=>panel.showItemConfirmation(...args),
      finishDeletedAction:(...args)=>panel.finishDeletedAction(...args),

      categories:(...args)=>panel.categories(...args),
      get categoryCreate(){return panel.categoryCreate;},
      get categoryDelete(){return panel.categoryDelete;},
      get categoryEdit(){return panel.categoryEdit;},
      clearSelection:(...args)=>panel.clearSelection(...args),
      get client(){return panel.client;},
      closeInlineSaved:(...args)=>panel.closeInlineSaved(...args),
      get deletedSelection(){return panel.deletedSelection;},
      get edit(){return panel.edit;},
      finishCategoryCreation:(...args)=>panel.finishCategoryCreation(...args),
      finishSavedEdit:(...args)=>panel.finishSavedEdit(...args),
      get view(){return panel.view;},
      get focusAfterElement(){return panel.focusAfterElement;},set focusAfterElement(value){panel.focusAfterElement=value;},
      get inlineSaved(){return panel.inlineSaved;},
      items:(...args)=>panel.items(...args),
      get library(){return panel.library;},
      mutation:(...args)=>panel.mutation(...args),
      applyBoardPurgeDelta:(...args)=>panel.applyBoardPurgeDelta(...args),
      applyBoardLifecycleDelta:(...args)=>panel.applyBoardLifecycleDelta(...args),
      applySavedBoardDeleteDelta:(...args)=>panel.applySavedBoardDeleteDelta(...args),
      get pageEntries(){return panel.pageEntries;},
      get pageScope(){return panel.pageScope;},
      get rotation(){return panel.rotation;},
      get bulkSequence(){return panel.bulkSequence;},set bulkSequence(value){panel.bulkSequence=value;},
      retainBulkSelection:remaining=>{
        const ids=new Set(remaining.map(row=>row.id)),key=panel.view==='saved'?'savedSelection':'deletedSelection';
        panel[key]=new Set(panel.pageEntries.filter(row=>ids.has(row.id)).map(row=>row.id));
        for(const row of panel.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed',String(panel[key].has(row.dataset.item)));panel.buttons();
      },
      get purge(){return panel.purge;},
      revealRestored:async(identity,valid)=>{
        if(panel.view!=='boards')return;
        const index=(panel.pageEntries||[]).findIndex(entry=>entry.id===identity);if(index<0)return;
        const offset=Math.floor(index/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS;if(offset===panel.galleryOffset)return;
        panel.galleryOffset=offset;await panel.drawItems(valid);valid();
      },
      recordResult:(...args)=>panel.recordResult(...args),
      refreshCategory:(...args)=>panel.refreshCategory(...args),
      get categoryFilter(){return panel.noteLibraryOpener?panel.boardPresentation.category:panel.pageScope?.category_id??'';},
      get showingRecords(){return Boolean(panel.noteLibraryOpener);},
      run:(...args)=>panel.run(...args),
      get save(){return panel.save;},
      saved:(...args)=>panel.saved(...args),
      get savedSelection(){return panel.savedSelection;},
      get selected(){return panel.selected;},
      show:(...args)=>panel.show(...args),
      get undo(){return panel.undo;},set undo(value){panel.undo=value;},
      get view(){return panel.view;},
      get working(){return panel.working;},
      libraryDetail,libraryTrashed,libraryItemCommand,
    });return this.libraryRecovery;
  }
  get bulkCapture(){return this.libraryRecovery?.bulkCapture;}
  set bulkCapture(value){this.getLibraryRecovery().bulkCapture=value;}
  get purgeMode(){return this.libraryRecovery?.purgeMode;}
  set purgeMode(value){this.getLibraryRecovery().purgeMode=value;}
  get purgeTarget(){return this.libraryRecovery?.purgeTarget;}
  set purgeTarget(value){this.getLibraryRecovery().purgeTarget=value;}
  get confirmGeneration(){return this.libraryRecovery?.confirmGeneration;}
  set confirmGeneration(value){this.getLibraryRecovery().confirmGeneration=value;}
  get deletedActionCapture(){return this.libraryRecovery?.deletedActionCapture;}
  set deletedActionCapture(value){this.getLibraryRecovery().deletedActionCapture=value;}
  openBulkRecovery() {return this.openBulkDeleted(false);}
  hasRestoreConflict(...args) {return this.getLibraryRecovery().hasRestoreConflict(...args);}
  openSavedDeletion(...args) {return this.getLibraryRecovery().openSavedDeletion(...args);}
  deleteBulkSelection(...args) {return this.getLibraryRecovery().deleteBulkSelection(...args);}
  finishBulkDeletion(...args) {return this.getLibraryRecovery().finishBulkDeletion(...args);}
  openBulkPurge() {return this.openBulkDeleted(true);}
  queuedBulkDeletedTargets(permanent){
    if(!this.canQueueSavedMoveRecovery||!this.pageScope?.authority||!this.deletedSelection?.size||this.deletedSelection.size>LIBRARY_SELECTION_LIMIT)return null;
    const selected=this.pageEntries.filter(entry=>this.deletedSelection.has(entry.id));
    if(selected.length!==this.deletedSelection.size||selected.some(entry=>entry.is_original!==false))return null;
    return selected.filter(entry=>entry[permanent?'can_purge':'can_restore']===true);
  }
  openBulkDeleted(permanent) {
    if(!this.working)return this.getLibraryRecovery().openBulkDeleted(permanent);
    const entries=this.queuedBulkDeletedTargets(permanent);if(!entries?.length)return;
    const page=this.pageScope,command=permanent?'purge_selected':'restore_selected';
    const scope={collection:page.authority.collection,policyRevision:page.authority.policy_revision,generation:page.generation};
    const capture={entries:entries.map(entry=>({...entry})),command,scope,generation:scope.generation,
      filters:{category_id:page.category_id??null,trashed:true,recent:true},queued:true};
    const review=permanent?{names:entries.map(entry=>entry.name),help:permanentBoardDeletePrompt(entries.length)}:undefined;
    this.queueSavedMoveRecovery(()=>this.run(this.library,valid=>this.getLibraryRecovery().executeOwnedBulk(capture,valid,true)),review);
  }
  restoreBulkSelection(...args) {return this.getLibraryRecovery().restoreBulkSelection(...args);}
  finishBulkRecovery(...args) {return this.getLibraryRecovery().finishBulkRecovery(...args);}
  purgeBulkSelection(...args) {return this.getLibraryRecovery().purgeBulkSelection(...args);}
  finishBulkPurge(...args) {return this.getLibraryRecovery().finishBulkPurge(...args);}
  installGraphicColors() {
    const host=document.createElement('div');host.className='graphic-colors';host.style.visibility='hidden';
    q(this.library,'.library-detail').before(host);this.graphicColors=host;
    const style=document.createElement('style');style.textContent='.graphic-color-options{display:flex;gap:18px;align-items:center;padding:8px;border:1px solid var(--divider-color);border-radius:6px}.graphic-color-options label{display:flex;gap:6px;align-items:center;margin:0;min-height:30px}.graphic-color-options input[type="radio"]{width:16px;height:16px;min-height:16px;padding:0;accent-color:var(--vh-text-accent)}.graphic-swatches{display:flex;gap:4px}.graphic-color-options button{position:relative;padding:4px;min-width:30px;min-height:32px}.graphic-color-options .cell{display:block;width:16px;height:24px}.graphic-density-label{display:block;margin-top:12px}.graphic-colors input[type="range"]{box-sizing:border-box;min-height:30px;padding:0;width:100%;accent-color:var(--vh-text-accent)}.graphic-color-tooltip{display:none;position:absolute;bottom:100%;left:50%;transform:translateX(-50%);z-index:2;background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:6px;padding:10px}.graphic-color-tooltip .cell{width:32px;height:48px;margin:0 auto 6px}.graphic-color-options button:hover .graphic-color-tooltip,.graphic-color-options button:focus-visible .graphic-color-tooltip{display:block}';this.workspace.shadowRoot.append(style);
    this.library.addEventListener('close',()=>{if(!this.library.open){this.patternPreview=null;host.style.visibility='hidden';this.syncGraphicPatternControls();}});
  }
  get patternItem() {return this.noteLibraryOpener?this.boardPresentation.previewRecord:this.selected;}
  get patternClient() {return this.noteLibraryOpener?this.boardPresentation.client:this.client;}
  isGraphicPattern() {
    const item=this.patternItem;
    return this.view==='boards'&&item?.is_original===true&&item.color_pattern===true&&!libraryTrashed(item);
  }
  ensureGraphicPatternControls() {
    if(this.patternControls)return;
    const label=document.createElement('div');label.className='field-label';label.textContent=UI_LABELS.GraphicColorMode;const options=document.createElement('div');options.className='graphic-color-options';options.setAttribute('role','group');options.setAttribute('aria-label',UI_LABELS.GraphicColorMode);
    const radio=(mode,text,tooltip)=>{const wrapper=document.createElement('label'),input=document.createElement('input'),caption=document.createElement('span');input.type='radio';input.name='library-color-mode';input.dataset.patternMode=mode;input.setAttribute('aria-label',text);wrapper.title=tooltip;caption.textContent=text;caption.className='text-primary';wrapper.append(input,caption);options.append(wrapper);input.onchange=()=>{if(input.checked)this.configureGraphicPattern({randomColors:mode==='random'});};return input;};
    const random=radio('random',UI_LABELS.Random,UI_LABELS.GraphicRandomColorsTooltip),solid=radio('solid',UI_LABELS.Solid,UI_LABELS.GraphicSolidColorsTooltip),swatches=document.createElement('div');swatches.className='graphic-swatches';const buttons=[];
    for(const color of FIELD_COLORS){const button=document.createElement('button');button.dataset.graphicColor=color;button.setAttribute('aria-label',color);const bit=document.createElement('span');bit.className='cell';bit.dataset.color=color;bit.setAttribute('aria-hidden','true');const tooltip=document.createElement('span');tooltip.className='graphic-color-tooltip';tooltip.setAttribute('aria-hidden','true');const large=document.createElement('span');large.className='cell';large.dataset.color=color;const name=document.createElement('span');name.textContent=color;tooltip.append(large,name);button.append(bit,tooltip);button.onclick=()=>this.selectGraphicColor(color);swatches.append(button);buttons.push(button);}
    options.append(swatches);const densityLabel=document.createElement('div');densityLabel.className='graphic-density-label field-label';densityLabel.textContent=UI_LABELS.GraphicDensity;
    const range=document.createElement('input');range.type='range';range.min='0';range.max='100';range.step='any';range.dataset.patternDensity='';range.setAttribute('aria-label',UI_LABELS.GraphicDensity);range.title=UI_LABELS.GraphicDensityTooltip;range.oninput=()=>this.configureGraphicPattern({percent:range.valueAsNumber});
    this.patternControls={random,solid,swatches,buttons,range};this.graphicColors.append(label,options,densityLabel,range);
  }
  syncGraphicPatternControls() {
    if(!this.patternControls)return;const controls=this.patternControls,state=this.patternState,active=this.library.open&&this.isGraphicPattern(),disabled=this.working||this.patternClient.unresolved||!active;
    controls.random.disabled=controls.solid.disabled=controls.range.disabled=disabled;
    controls.random.checked=state?.randomColors===true;controls.solid.checked=!controls.random.checked;
    const hidden=!active||controls.random.checked;controls.swatches.style.visibility=hidden?'hidden':'visible';controls.swatches.inert=hidden;controls.swatches.setAttribute('aria-hidden',String(hidden));
    if(state){controls.range.value=String(state.percent);controls.range.setAttribute('aria-valuetext',`${state.percent}%`);}
    for(const button of controls.buttons){button.disabled=disabled||controls.random.checked;button.setAttribute('aria-pressed',String(button.dataset.graphicColor===state?.color));}
  }
  refreshGraphicPattern() {
    const item=this.patternItem;
    if(!this.patternState)this.patternState=new ColorPatternState({color:item.color||'Orange'});
    const snapshot=this.patternState.snapshot(),message=createColorPattern(snapshot,isNoteFrame(item.message)?'Note':'Flagship');
    if(!this.noteLibraryOpener)this.selected={...item,color:snapshot.color,message};
    this.patternPreview=Object.freeze({owner:this.patternItem,snapshot});
    this.board(q(this.library,'[data-detail]'),message);this.syncGraphicPatternControls();
  }
  drawGraphicColors() {
    const host=this.graphicColors;if(!host)return;
    const visible=this.isGraphicPattern();host.style.visibility=visible?'visible':'hidden';if(!visible){this.patternPreview=null;this.syncGraphicPatternControls();return;}
    this.ensureGraphicPatternControls();this.refreshGraphicPattern();
  }
  configureGraphicPattern(change) {
    if(this.working||this.patternClient.unresolved||!this.isGraphicPattern())return false;
    try{if(!this.patternState)this.patternState=new ColorPatternState({color:this.patternItem.color||'Orange'});if(!this.patternState.configure(change))return false;this.refreshGraphicPattern();q(this.library,'[data-error]').textContent='';return true;}
    catch{q(this.library,'[data-error]').textContent='Choose an admitted color, mode and density from 0 to 100. The preview was not changed.';this.syncGraphicPatternControls();return false;}
  }
  selectGraphicColor(color) {if(this.patternState?.randomColors||!FIELD_COLORS.includes(color))return false;return this.configureGraphicPattern({color});}
  syncCarouselButtons(...args) {return this.getLibraryNavigation().syncCarouselButtons(...args);}
  async drawItems(valid,retainedBoards=null,prepared=null,metadataOnly=false) {
    const result=await this.renderItems(valid,retainedBoards,prepared,metadataOnly);libraryPaintTiming();return result;
  }
  thumbnailVisual(button,item,context,previous){
    const cells=item.message?.bits.flat()??[],display=JSON.stringify(Object.entries(this.metadata.display).sort(([a],[b])=>a.localeCompare(b)));
    const retained=previous?.button===button&&button.children.length===3&&button.children[0]===previous.visual
      &&button.children[1]===previous.label&&button.children[2]===previous.badges&&previous.thumbnail.parentElement===previous.visual;
    const record=retained?previous:{button,visual:document.createElement('span'),thumbnail:document.createElement('span'),label:document.createElement('span'),badges:document.createElement('span')};
    const {visual,thumbnail,label,badges}=record;
    visual.className='library-thumbnail-visual';thumbnail.className='board';thumbnail.dataset.thumbnail='';label.className='item-label';badges.className='library-thumbnail-status';
    // This retains DOM for one verified frame, never content/read authority. Copy
    // scalar inputs so an in-place message/display update cannot reuse stale bits.
    if(!retained||record.context!==context||record.revision!==item.revision||record.original!==item.is_original
      ||record.display!==display||record.variant!==this.workspace.specialBit||record.renderer!==this.renderer
      ||!matchesProjectionValue(record.cells,cells)){
      if(isNoteFrame(item.message)){
        const frame=record.noteFrame??=document.createElement('span');
        frame.className='board library-thumbnail-note-frame';
        if(frame.parentElement!==thumbnail)thumbnail.replaceChildren(frame);
        this.board(frame,item.message);
      }else if(item.message){
        if(record.noteFrame?.parentElement===thumbnail)record.noteFrame.remove();
        this.board(thumbnail,item.message);
      }else thumbnail.replaceChildren();
      thumbnail.setAttribute('aria-hidden','true');
    }
    const origin=JSON.stringify([item.is_original,item.author,item.author_accent,item.captured_utc]);
    if(!retained||record.origin!==origin){
      visual.replaceChildren(thumbnail);
      if(item.is_original===true)visual.append(bundledMark());
      else appendAuthorPreview(visual,item,{date:item.captured_utc,dateForUnknown:true});
    }
    if(label.textContent!==libraryDisplayName(item))label.textContent=libraryDisplayName(item);
    paintBoardStatuses(badges,{isPrivate:item.ownership?.private===true,synced:this.client.owned,pending:this.client.unresolved});
    if(!retained)button.replaceChildren(visual,label,badges);
    return {...record,cells,display,context,revision:item.revision,original:item.is_original,variant:this.workspace.specialBit,renderer:this.renderer,origin};
  }
  async renderItems(valid,retainedBoards=null,prepared=null,metadataOnly=false) {
    const ticket={};this.renderTicket=ticket;
    const scope=this.pageScope,page=this.pageEntries,view=this.view,offset=this.galleryOffset,epoch=this.epoch,session=this.librarySession,category=q(this.library,'[data-category]').value;
    const admitted=valid;valid=()=>{admitted();if(this.renderTicket!==ticket||this.pageScope!==scope||this.pageEntries!==page||this.view!==view||this.galleryOffset!==offset||this.epoch!==epoch||this.librarySession!==session||this.library.open===false||q(this.library,'[data-category]').value!==category)throw libraryError('owned_cancelled');};
    this.galleryReady=false;const isBoardsView=view==='boards',list=q(this.library,'[data-items]');
    const entries=isBoardsView?this.visibleCatalogBoards(page,offset):page;
    let items;
    try{items=isBoardsView?(metadataOnly?entries.map(({message,...row})=>prepared?.get(row.id)??row):prepared??await libraryThumbnails(this.client,entries,scope,valid)):null;valid();}
    catch(error){valid();throw error;}
    if(isBoardsView&&!metadataOnly&&(!Array.isArray(items)||items.length!==entries.length||items.some((item,index)=>item.id!==entries[index].id||item.revision!==entries[index].revision||Boolean(item.is_original)!==Boolean(entries[index].is_original)||libraryTrashed(item)!==scope.trashed||scope.category_id&&item.category_id!==scope.category_id)))throw libraryError('stale_revision');
    const finish=beginLibraryTiming('render-dom');
    try{
    this.thumbnailPayloads=isBoardsView?new Map(items.filter(row=>!metadataOnly||row.message).map(row=>[row.id,row])):null;
    this.boardFramesPending=isBoardsView&&metadataOnly?scope:null;
    this.thumbnailScope=isBoardsView?scope:null;
    const listView=['saved','deleted'].includes(view),authority=retainedBoards?.renderAuthority??scope.authority;
    const scrollView=listView?JSON.stringify([view,session,scope.category_id]):null;
    const restoreScroll=captureLibraryListScroll(list,listView&&this.boardListScrollView===scrollView);
    const listContext=JSON.stringify([view,epoch,session,authority?.collection,authority?.policy_revision,scope.category_id,scope.trashed]);
    const keepList=listView&&this.boardListContext===listContext&&!this.inlineSaved;
    const retained=isBoardsView||listView?(retainedBoards?.rows??new Map([...list.querySelectorAll('[data-item]')].map(button=>[button.dataset.item,button]))):new Map();
    const focused=this.workspace.shadowRoot?.activeElement,focusedInList=focused&&list.contains(focused),keepInteraction=isBoardsView&&retainedBoards?.preserveSelection;
    const restoreRecordFocus=keepList?captureLibraryFocus(list,this.workspace.shadowRoot):null;
    const buttons=listView?[]:entries.map(item=>this.itemButton(item,retained.get(item.id),isBoardsView));
    const previousVisuals=this.thumbnailVisuals,visuals=new Map();
    if(isBoardsView){
      const context=JSON.stringify([this.epoch,this.librarySession,scope.authority?.collection,scope.authority?.policy_revision,scope.category_id,scope.trashed]);
      items.forEach((item, index) => {
        visuals.set(item.id,this.thumbnailVisual(buttons[index],item,context,previousVisuals?.get(item.id)));
      });
    }
    valid();this.thumbnailVisuals=isBoardsView?visuals:null;
    const selected=keepInteraction&&this.selected,selectedRow=selected&&this.pageEntries.find(row=>row.id===selected.id&&row.is_original===selected.is_original);
    const selection=selectedRow&&((metadataOnly?null:items.find(row=>row.id===selected.id))||(selectedRow.revision===selected.revision?selected:null));
    if(!keepInteraction&&!keepList||selected&&!selection)this.clearSelection();
    else if(selection){this.selected=selection;this.drawGraphicColors();if(selection!==selected&&JSON.stringify(selection.message)!==JSON.stringify(selected.message))this.board(q(this.library,'[data-detail]'),selection.message);}
    if(keepList)this.retainBoardListSelection(entries);
    if(listView){
      this.boardListRows=adoptLibraryBoardRecords(list,entries,{previous:this.boardListRows,selected:this[view+'Selection'],
        render:(item,prior)=>{
          const button=this.itemButton(item,retained.get(item.id),true);
          const record=this.boardListRow(item,button,listContext,prior);
          record.row.inert=this.isSavedMoveRow('boards',item.id);
          if(record.row.inert)record.row.dataset.savedMovePending='';
          else delete record.row.dataset.savedMovePending;
          return record;
        },
      });
      this.boardListContext=listContext;
    }else if(isBoardsView){
      const recordsById=new Map(buttons.map(button=>[button.dataset.item,{row:button,button}]));
      adoptLibraryBoardRecords(list,entries,{horizontal:true,positions:retainedBoards?.positions,
        selected:new Set(this.selected?[this.selected.id]:[]),render:item=>recordsById.get(item.id)});
    }else{
      list.classList.remove('thumbnail-list');
      list.replaceChildren(...buttons);
    }
    if(!listView){this.boardListRows=null;this.boardListContext=null;}
    this.boardListScrollView=scrollView;
    if(listView)restoreScroll();
    else list.scrollLeft=retainedBoards?.scrollLeft??0;
    if(restoreRecordFocus)this.focusAfterElement=restoreRecordFocus(list)??this.focusAfterElement;
    else if(keepInteraction&&focusedInList){const next=list.contains(focused)?focused:list;next.focus?.({preventScroll:true});this.focusAfterElement=next;}
    q(this.library,'[data-carousel-position]').textContent=entries.length?`${this.galleryOffset+1}–${this.galleryOffset+entries.length} of ${this.pageEntries.length}`:'No thumbnails';this.galleryRotationActive=isBoardsView&&Boolean(this.rotation?.active);this.galleryReady=true;
    }finally{finish();}
  }
  fillBoardFrames(selection=null){
    const scope=this.boardFramesPending,visuals=this.thumbnailVisuals,rotation=this.rotation;
    if(!scope?.authority||!visuals)return;
    const navigation=rotation?.active?rotation.sourceNavigationRevision:null,rotationSources=Boolean(rotation?.active);
    const selectionRevision=this.selectionContinuation?.itemRevision??0,previousSelection=this.selected;
    if(this.boardFrameRead?.scope===scope&&this.boardFrameRead.navigation===navigation)return this.boardFrameRead.task;
    const read={scope,navigation};
    this.boardFrameRead=read;
    const current=recordReadCurrent(this,this.library,()=>this.pageScope===read.scope&&this.thumbnailVisuals===visuals
      &&this.boardFrameRead===read&&this.view==='boards'&&this.rotation===rotation
      &&(rotationSources?rotation.active&&rotation.boardsNav?.open&&rotation.sourceNavigationRevision===navigation:!rotation?.active));
    const check=()=>{if(!current())throw libraryError('owned_cancelled');};
    const rows=this.pageEntries.filter(row=>(visuals.has(row.id)&&!this.thumbnailPayloads.has(row.id))||row===selection);
    const window=rows.filter(row=>row.id!==ROTATION_BLANK_ID).slice(0,LIBRARY_THUMBNAILS);
    const readFrame=createLibraryBoardFrameReader(this.client,window,scope.generation,scope.authority,check,{trashed:false});
    read.task=Promise.all(rows.map(row=>publishLibraryBoardFrame(current,async()=>{
        if(row.id!==ROTATION_BLANK_ID)return readFrame(row,async()=>{
          const item=await readVerifiedLibraryBoard(this.client,row,check,{trashed:false,preview:true},libraryDetail);
          if(!rotationSources)await openLibraryPresentation(this.client,check,scope.authority);
          return item;
        });
        const blank=this.rotationBlank;
        return blank&&blank.generation===read.scope.generation
          ?{...row,...blank,hidden:false,purged:false,replacement_id:null}:null;
      },item=>{
        const tile=visuals.get(row.id);
        if(tile){
          this.thumbnailPayloads.set(row.id,item);
          visuals.set(row.id,this.thumbnailVisual(tile.button,item,tile.context,tile));
          if(rotationSources)rotation.syncSourceActions();
        }
        if(row===selection&&(this.selectionContinuation?.itemRevision??0)===selectionRevision&&this.selected===previousSelection){
          this.selected=item;
          tile?.button.setAttribute('aria-pressed','true');
          this.board(q(this.library,'[data-detail]'),item.message);
          this.drawGraphicColors();this.buttons();
        }
      },error=>{
        if(libraryReadFailure(error.code)==='authority')this.reportLibraryReadFailure(error,'board-preview');
      }))).finally(()=>{
      if(this.boardFrameRead===read)this.boardFrameRead=null;
    });
    return read.task;
  }
  async applyBoardMoveDelta(source,target,result,valid,queued=false) {
    const delta=result.delta, scope=this.pageScope, categories=this.categoryPage, originalPage=this.pageEntries;
    const all=scope?.category_id===null;
    const paginated=Boolean(this.itemCursor||this.itemPrevious||this.itemNext);
    if(!delta||this.view!=='boards'||this.rotation?.active||scope?.trashed||scope?.users_only||scope?.recent
      ||(!all&&scope?.category_id!==source.category_id)||!scope?.authority
      ||q(this.library,'[data-category]').value!==(scope.category_id??'')
      ||scope.generation!==source.generation
      ||categories?.generation!==source.generation)return false;
    const [reference]=result.references, [projected]=Array.isArray(delta.entries)?delta.entries:[];
    const board=this.pageEntries.find(row=>row.id===source.id);
    if(!board||typeof board.is_original!=='boolean'||board.revision!==source.revision||board.category_id!==source.category_id
      ||Object.keys(delta).length!==7||delta.format!==1||delta.category_order!==null||delta.entries?.length!==1
      ||result.references.length!==1||reference?.id!==board.id||!projected||projected.id!==board.id
      ||projected.is_original!==board.is_original
      ||(board.is_original?(projected.hidden!==false||projected.purged!==false):projected.trashed!==false)
      ||projected.revision!==reference.revision
      ||projected.category_id!==target.id||delta.base_generation!==scope.generation
      ||delta.generation!==result.generation||BigInt(result.generation)!==BigInt(scope.generation)+1n
      ||delta.collection!==scope.authority.collection||delta.policy_revision!==scope.authority.policy_revision)return false;
    const from=categories.entries.find(row=>row.id===source.category_id);
    const to=categories.entries.find(row=>row.id===target.id);
    if(!from||!to||from===to||BigInt(from.active_count)<1n)return false;
    const total=BigInt(all?categories.counts.active:from.active_count);
    if(paginated?total<BigInt(this.pageEntries.length):total!==BigInt(this.pageEntries.length))return false;
    if(all&&(!Number.isSafeInteger(projected.position)||projected.position<0||BigInt(projected.position)>=total))return false;
    const anchor=this.itemPageAnchor, backwards=this.itemBackwards, offset=this.galleryOffset;
    const current=recordReadCurrent(this,this.library,()=>this.view==='boards'&&!this.rotation?.active&&this.pageScope===scope
      &&this.categoryPage===categories&&this.pageEntries===originalPage&&this.itemPageAnchor===anchor
      &&this.itemBackwards===backwards&&this.galleryOffset===offset
      &&q(this.library,'[data-category]').value===(scope.category_id??''));
    if(paginated&&this.itemPrevious&&!anchor&&!this.itemBackwards)return false;
    if(anchor&&(anchor.collection_id!==delta.collection||anchor.generation!==scope.generation
      ||anchor.identity===board.id||anchor.scope?.[0]!== (this.client.catalog?'catalog-items':'items')
      ||anchor.scope.length!==3||anchor.scope[1]!==scope.category_id||anchor.scope[2]!==false))return false;
    const entries=categories.entries.map(row=>row===from?{...row,active_count:String(BigInt(row.active_count)-1n)}
      :row===to?{...row,active_count:String(BigInt(row.active_count)+1n)}:row);
    const saved=entries.find(row=>row.id===this.savedId);
    const counts=saved?{...categories.counts,saved_active:saved.active_count}:categories.counts;
    const list=q(this.library,'[data-items]'),scrollLeft=list.scrollLeft;
    const pageScope={...scope,generation:result.generation};
    let pageEntries,galleryOffset,thumbnails,page;
    // An isolated move preserves ranks. The requested anchor is outside the
    // displayed page, so only its generation advances.
    const cursor=anchor?{...anchor,generation:delta.generation}:null;
    const prior=this.deferredBoardMove,waiting=this.carouselMutations?.pending[0];
    // Coalesce only ordinary moves out of one filtered page. All-category ranks
    // and bundled overlays retain the existing isolated verified settlement.
    if(queued&&!(moveBenchmarkEnabled(this)&&this.moveBenchmark?.isolated)&&!all&&!board.is_original&&(prior?.scope===scope||waiting?.type==='board'&&waiting.action==='move'&&waiting.ordinary&&waiting.current())){
      const removed=new Set(prior?.scope===scope?prior.projection.removed:[]);removed.add(board.id);
      const rows=originalPage.filter(row=>row!==board),categoryPage={...categories,entries,counts,generation:result.generation};
      const projection={nextScope:pageScope,rows,removed,categoryPage,cursor,backwards,paginated,offset,remaining:total-1n,current};
      if(!(waiting?.type==='board'&&waiting.action==='move'&&waiting.ordinary&&waiting.current()))return this.finishBoardMoveProjection(projection,valid);
      const policy=await this.client.ownedPolicy();valid();
      if(!current()||!this.boardLifecyclePolicyMatches(policy,pageScope))return false;
      this.pageEntries=rows;this.pageScope=pageScope;this.categoryPage=categoryPage;this.itemPageAnchor=cursor;
      if(this.itemNext?.generation===scope.generation)this.itemNext={...this.itemNext,generation:result.generation};
      if(this.selected&&removed.has(this.selected.id))this.clearSelection();
      const focused=this.workspace.shadowRoot?.activeElement;let removedFocus=false;
      for(const button of list.querySelectorAll('[data-item]'))if(removed.has(button.dataset.item)){removedFocus||=Boolean(focused&&button.contains(focused));this.thumbnailVisuals?.delete(button.dataset.item);button.remove();}
      if(removedFocus){list.focus?.({preventScroll:true});this.focusAfterElement=list;}
      list.scrollLeft=scrollLeft;
      const visible=list.querySelectorAll('[data-item]').length;
      q(this.library,'[data-carousel-position]').textContent=visible?`${offset+1}–${offset+visible} of ${rows.length}`:'No thumbnails';
      this.drawCategoryRail(true);this.railFocus=scope.category_id;
      this.deferredBoardMove={scope:pageScope,session:this.librarySession,projection:{...projection,current:()=>this.view==='boards'&&!this.rotation?.active
        &&this.pageScope===pageScope&&this.categoryPage===categoryPage&&this.pageEntries===rows&&this.itemPageAnchor===cursor
        &&this.itemBackwards===backwards&&this.galleryOffset===offset&&q(this.library,'[data-category]').value===scope.category_id}};
      return true;
    }
    const policy=await this.client.ownedPolicy();valid();
    if(!current()||!this.boardLifecyclePolicyMatches(policy,pageScope))return false;
    try{
      if(paginated){
        page=await this.client.page('page_items',{limit:32,cursor,category_id:scope.category_id,trashed:false,
          ...(backwards?{backwards:true}:{})});
        valid();
        const remaining=all?total:total-1n;
        if(!current()||page.generation!==delta.generation||(!page.entries.length&&remaining>0n)
          ||page.entries.length>32||BigInt(page.entries.length)>remaining
          ||new Set(page.entries.map(row=>row.id)).size!==page.entries.length
          ||page.entries.some(row=>row.id===anchor?.identity||(!all&&row.category_id!==scope.category_id)
            ||row.id===board.id&&(row.category_id!==target.id||row.revision!==reference.revision))
          ||[page.previous_cursor,page.next_cursor].some(boundary=>boundary&&boundary.collection_id!==delta.collection))return false;
        pageEntries=page.entries;
      }else{
        pageEntries=this.pageEntries.filter(row=>row!==board);
        if(all)pageEntries.splice(projected.position,0,{...board,category_id:projected.category_id,revision:projected.revision});
      }
      galleryOffset=Math.min(offset,Math.max(0,Math.floor((pageEntries.length-1)/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS));
      thumbnails=await libraryThumbnails(this.client,pageEntries.slice(galleryOffset,galleryOffset+LIBRARY_THUMBNAILS),pageScope,valid);
    }
    catch{valid();return false;}
    if(!current())return false;
    if(page){
      this.itemPageAnchor=cursor;
      this.itemPrevious=page.previous_cursor??null;
      this.itemCursor=page.previous_cursor===undefined?cursor:page.previous_cursor;
      this.itemNext=page.next_cursor;
    }
    this.pageEntries=pageEntries;
    this.galleryOffset=galleryOffset;
    this.pageScope=pageScope;
    this.categoryPage={...categories,entries,counts,generation:result.generation};
    await this.drawItems(valid,{scrollLeft,preserveSelection:true},thumbnails);
    this.drawCategoryRail(true);
    q(this.library,'[data-empty]').textContent=this.pageEntries.length?'':libraryEmptyText('boards');
    this.focusAfter=this.library;
    return true;
  }
  async finishBoardMoveProjection(projection,valid){
    const {nextScope,categoryPage,cursor,backwards,paginated,offset,remaining,removed,current}=projection;
    const list=q(this.library,'[data-items]'),scrollLeft=list.scrollLeft,scrollTop=list.scrollTop;
    let page,rows=projection.rows,thumbnails;
    try{
      if(paginated){
        page=await this.client.page('page_items',{limit:32,cursor,category_id:nextScope.category_id,trashed:false,...(backwards?{backwards:true}:{})});valid();
        if(!current()||page.generation!==nextScope.generation||!page.entries.length&&remaining>0n
          ||page.entries.length>32||BigInt(page.entries.length)>remaining||new Set(page.entries.map(row=>row.id)).size!==page.entries.length
          ||page.entries.some(row=>removed.has(row.id)||row.id===cursor?.identity||row.category_id!==nextScope.category_id)
          ||[page.previous_cursor,page.next_cursor].some(boundary=>boundary&&boundary.collection_id!==nextScope.authority.collection))return false;
        rows=page.entries;
      }
      const nextOffset=Math.min(offset,Math.max(0,Math.floor((rows.length-1)/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS));
      const shown=rows.slice(nextOffset,nextOffset+LIBRARY_THUMBNAILS),cached=this.thumbnailPayloads;
      const reusable=row=>cached?.get(row.id)?.revision===row.revision&&cached.get(row.id).category_id===row.category_id
        &&Boolean(cached.get(row.id).is_original)===Boolean(row.is_original);
      const missing=await libraryThumbnails(this.client,shown.filter(row=>!reusable(row)),nextScope,valid);valid();
      const loaded=new Map(missing.map(row=>[row.id,row]));thumbnails=shown.map(row=>reusable(row)?cached.get(row.id):loaded.get(row.id));
      const policy=await this.client.ownedPolicy();valid();
      if(!current()||!this.boardLifecyclePolicyMatches(policy,nextScope))return false;
      this.pageEntries=rows;this.pageScope=nextScope;this.categoryPage=categoryPage;this.galleryOffset=nextOffset;
      if(page){this.itemPageAnchor=cursor;this.itemPrevious=page.previous_cursor??null;this.itemCursor=page.previous_cursor===undefined?cursor:page.previous_cursor;this.itemNext=page.next_cursor;}
    }catch{valid();return false;}
    this.deferredBoardMove=null;
    await this.drawItems(valid,{scrollLeft,preserveSelection:true},thumbnails);list.scrollTop=scrollTop;this.drawCategoryRail(true);
    q(this.library,'[data-empty]').textContent=rows.length?'':libraryEmptyText('boards');this.railFocus=nextScope.category_id;
    return true;
  }
  async applyBoardPurgeDelta(capture,result,valid) {
    const delta=result.delta, scope=this.pageScope, categories=this.categoryPage, page=this.pageEntries;
    if(!delta||this.view!=='deleted'||this.itemCursor||this.itemPrevious||this.itemNext||scope?.generation!==capture.generation
      ||categories?.generation!==capture.generation||!scope.authority)return false;
    const policy=await this.client.ownedPolicy();valid();
    if(this.view!=='deleted'||this.pageScope!==scope||this.categoryPage!==categories
      ||this.pageEntries!==page
      ||this.itemCursor||this.itemPrevious||this.itemNext)return false;
    const pending=this.client.pending;
    if(!pending?.policy||pending.descriptor?.command!=='purge_selected'||policy.collection!==pending.policy.collection
      ||policy.policy_revision!==pending.policy.policy_revision||scope.authority.collection!==policy.collection
      ||scope.authority.policy_revision!==policy.policy_revision||Object.keys(delta).length!==8||delta.format!==1
      ||delta.collection!==policy.collection||delta.policy_revision!==policy.policy_revision||delta.base_generation!==capture.generation
      ||delta.generation!==result.generation||policy.generation!==result.generation||BigInt(result.generation)!==BigInt(capture.generation)+1n
      ||delta.category_order!==null||!Array.isArray(delta.entries)||delta.entries.length
      ||!Array.isArray(delta.removed)||delta.removed.length!==capture.entries.length)return false;
    const expected=new Map(capture.entries.map(row=>[row.id,row])), removed=new Set(), byCategory=new Map();
    for(const row of delta.removed){
      if(!Array.isArray(row)||row.length!==2||removed.has(row[0])||!expected.has(row[0])||expected.get(row[0]).revision!==row[1])return false;
      const board=this.pageEntries.find(entry=>entry.id===row[0]);
      if(!board||board.is_original!==false||board.revision!==row[1])return false;
      removed.add(board.id);byCategory.set(board.category_id,(byCategory.get(board.category_id)||0)+1);
    }
    const count=(value,amount)=>BigInt(value)>=BigInt(amount)?(BigInt(value)-BigInt(amount)).toString():null;
    const counts={...categories.counts,deleted:count(categories.counts.deleted,removed.size),
      saved_deleted:count(categories.counts.saved_deleted,byCategory.get(this.savedId)||0)};
    const entries=categories.entries.map(row=>({...row,deleted_count:count(row.deleted_count,byCategory.get(row.id)||0)}));
    if(counts.deleted===null||counts.saved_deleted===null||entries.some(row=>row.deleted_count===null))return false;
    if(scope.category_id===this.savedId&&counts.saved_deleted==='0')return false;
    const list=q(this.library,'[data-items]'),scrollTop=list.scrollTop;
    this.pageEntries=this.pageEntries.filter(row=>!removed.has(row.id));
    this.pageScope={...scope,generation:result.generation};
    this.categoryPage={...categories,entries,counts,generation:result.generation};
    await this.drawItems(valid);list.scrollTop=scrollTop;this.drawCategoryRail(true);
    q(this.library,'[data-empty]').textContent=this.pageEntries.length?'':libraryEmptyText('deleted',{category:this.pageScope.category_id});
    return true;
  }
  async applyBoardLifecycleDelta(selected,command,result,valid,queued=false){
    const finish=beginLibraryTiming('projection');
    try{return await this.projectBoardLifecycleDelta(selected,command,result,valid,queued);}
    finally{finish();}
  }
  async projectBoardLifecycleDelta(selected,command,result,valid,queued=false){
    const scope=this.pageScope,categories=this.categoryPage,page=this.pageEntries,delta=result?.delta;
    const deleting=command==='delete',view=deleting?'boards':'deleted',bulk=command==='restore_selected';
    if(!delta||this.view!==view||!scope?.authority||categories?.generation!==scope.generation||scope.users_only
      ||delta.format!==1||delta.collection!==scope.authority.collection||delta.policy_revision!==scope.authority.policy_revision
      ||delta.base_generation!==scope.generation||delta.generation!==result.generation||delta.category_order!==null
      ||!Array.isArray(delta.entries)||delta.entries.length!==selected.length
      ||Object.keys(delta).some(key=>!['format','collection','base_generation','generation','policy_revision','entries','category_order',...(deleting?['rotations']:[])].includes(key)))return false;
    if(!/^[0-9]+$/.test(result.generation)||BigInt(result.generation)!==BigInt(scope.generation)+1n)return false;
    if(bulk?result.references?.length!==0||result.affected!==String(selected.length):result.affected!==null||result.references?.length!==1)return false;
    const expected=new Map(selected.map(row=>[row.id,row])),removed=new Set(),countsByCategory=new Map();
    for(const row of delta.entries){
      const prior=expected.get(row?.id);
      if(!prior||prior.is_original!==false||row.is_original!==false||row.trashed!==deleting||row.category_id!==prior.category_id
        ||removed.has(row.id)||!/^[0-9]+$/.test(row.revision)||BigInt(row.revision)!==BigInt(prior.revision)+1n
        ||!page.some(item=>item.id===row.id&&item.revision===prior.revision&&item.category_id===prior.category_id)
        ||!bulk&&(result.references[0].id!==row.id||result.references[0].revision!==row.revision))return false;
      removed.add(row.id);countsByCategory.set(row.category_id,(countsByCategory.get(row.category_id)||0)+1);
    }
    // A restore may reactivate a retired category under a new name. The Board
    // delta cannot supply its current name, revision or position in the rail.
    if(!deleting){
      for(const id of countsByCategory.keys())
        if(id!==this.savedId&&!categories.entries.some(row=>row.id===id))return false;
    }
    const anchor=this.itemPageAnchor,backwards=this.itemBackwards,leading=this.itemPrevious,next=this.itemNext;
    const current=recordReadCurrent(this,this.library,()=>this.view===view&&this.pageScope===scope&&this.categoryPage===categories&&this.pageEntries===page
      &&anchor===this.itemPageAnchor&&backwards===this.itemBackwards&&leading===this.itemPrevious&&next===this.itemNext);
    const count=(value,amount)=>typeof value==='string'&&/^[0-9]+$/.test(value)&&BigInt(value)+BigInt(amount)>=0n?String(BigInt(value)+BigInt(amount)):null;
    const signs=deleting?-1:1,counts={...categories.counts};
    for(const [name,amount] of [['active',signs*selected.length],['deleted',-signs*selected.length],
      ['saved_active',signs*(countsByCategory.get(this.savedId)||0)],['saved_deleted',-signs*(countsByCategory.get(this.savedId)||0)]]){
      counts[name]=count(counts[name],amount);if(counts[name]===null)return false;
    }
    const entries=categories.entries.map(row=>{const amount=signs*(countsByCategory.get(row.id)||0);return {...row,active_count:count(row.active_count,amount),deleted_count:count(row.deleted_count,-amount)};});
    if(entries.some(row=>row.active_count===null||row.deleted_count===null))return false;
    if(scope.trashed&&scope.category_id===this.savedId&&counts.saved_deleted==='0')return false;
    const cursor=anchor?{...anchor,generation:delta.generation}:null,paginated=Boolean(this.itemCursor||leading||next);
    const kind=(this.client.catalog?'catalog-':'')+'items'+(scope.recent?'-recent':'');
    const prior=this.deferredBoardDelete;
    if(prior?.scope===scope)for(const id of prior.projection.removed)removed.add(id);
    if(paginated&&(leading&&!anchor&&!backwards||anchor&&(anchor.collection_id!==delta.collection||anchor.generation!==scope.generation
      ||anchor.scope?.length!==3||anchor.scope[0]!==kind||anchor.scope[1]!==scope.category_id||anchor.scope[2]!==scope.trashed||removed.has(anchor.identity))))return false;
    const nextScope={...scope,generation:delta.generation},rows=page.filter(row=>!removed.has(row.id));
    const categoryPage={...categories,counts,entries,generation:delta.generation},offset=this.galleryOffset||0;
    const projection={scope,nextScope,categoryPage,rows,removed,cursor,backwards,paginated,deleting,offset,current};
    const waiting=this.carouselMutations?.pending[0];
    if(queued&&deleting&&waiting?.type==='board'&&waiting.action==='delete'&&waiting.ordinary&&waiting.current()){
      const policy=await this.client.ownedPolicy();valid();
      if(!current()||!this.boardLifecyclePolicyMatches(policy,nextScope))return false;
      this.commitBoardLifecycleProjection(projection,offset);
      if(this.selected&&removed.has(this.selected.id))this.clearSelection();
      const list=q(this.library,'[data-items]'),scrollLeft=list.scrollLeft,focused=this.workspace.shadowRoot?.activeElement;
      let removedFocus=false;
      for(const button of list.querySelectorAll('[data-item]'))if(removed.has(button.dataset.item)){removedFocus||=Boolean(focused&&button.contains(focused));this.thumbnailVisuals?.delete(button.dataset.item);button.remove();}
      if(removedFocus){list.focus?.({preventScroll:true});this.focusAfterElement=list;}
      list.scrollLeft=scrollLeft;
      const visible=list.querySelectorAll('[data-item]').length;
      q(this.library,'[data-carousel-position]').textContent=visible?`${offset+1}–${offset+visible} of ${rows.length}`:'No thumbnails';
      this.drawCategoryRail(true);
      this.deferredBoardDelete={scope:nextScope,session:this.librarySession,projection:{
        ...projection,scope:nextScope,current:()=>this.view==='boards'&&this.pageScope===nextScope
          &&this.categoryPage===categoryPage&&this.pageEntries===rows&&this.itemPageAnchor===cursor,
      }};
      this.itemPageAnchor=cursor;
      return true;
    }
    return this.finishBoardLifecycleProjection(projection,valid);
  }
  boardLifecyclePolicyMatches(policy,scope){
    return policy.collection===scope.authority.collection&&policy.policy_revision===scope.authority.policy_revision
      &&policy.generation===scope.generation;
  }
  commitBoardLifecycleProjection({scope,nextScope,categoryPage,rows},offset){
    this.pageEntries=rows;this.pageScope=nextScope;this.galleryOffset=offset;this.categoryPage=categoryPage;
    this.railFocus=scope.category_id??'';
    if(this.itemNext?.generation===scope.generation)this.itemNext={...this.itemNext,generation:nextScope.generation};
  }
  async finishBoardLifecycleProjection(projection,valid){
    const {scope,nextScope,removed,cursor,backwards,paginated,deleting,current}=projection;
    const {generation,authority:{collection}}=nextScope;
    const list=q(this.library,'[data-items]'),scrollLeft=list.scrollLeft,scrollTop=list.scrollTop;
    let replacement=null,rows=projection.rows;
    if(paginated){
      // A consecutive delete delta cannot reorder surviving first-page rows.
      // Keep that shorter page while it still fills the visible carousel and
      // its untouched end cursor can advance to the verified generation.
      const next=this.itemNext,kind=(this.client.catalog?'catalog-':'')+'items';
      const retain=deleting&&!scope.recent&&!cursor&&!backwards&&!this.itemPrevious&&!this.itemCursor
        &&rows.length>=projection.offset+LIBRARY_THUMBNAILS&&next
        &&next.collection_id===collection&&next.generation===scope.generation
        &&next.identity===rows.at(-1)?.id&&!removed.has(next.identity)
        &&next.scope?.length===3&&next.scope[0]===kind&&next.scope[1]===scope.category_id&&next.scope[2]===false;
      try{replacement=retain?{generation,entries:rows,previous_cursor:null,next_cursor:{...next,generation}}
        :await this.client.page('page_items',{limit:32,cursor,category_id:scope.category_id,
        trashed:scope.trashed,...(scope.recent?{recent:true,include_details:true}:{}),...(backwards?{backwards:true}:{})});valid();}
      catch{valid();return false;}
      if(!current()||replacement.generation!==generation||!replacement.entries.length||replacement.entries.length>32
        ||new Set(replacement.entries.map(row=>row.id)).size!==replacement.entries.length
        ||replacement.entries.some(row=>removed.has(row.id)||row.id===cursor?.identity||scope.category_id&&row.category_id!==scope.category_id)
        ||[replacement.previous_cursor,replacement.next_cursor].some(boundary=>boundary&&boundary.collection_id!==collection))return false;
      rows=replacement.entries;
    }
    const offset=Math.min(projection.offset,Math.max(0,Math.floor((rows.length-1)/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS));
    let thumbnails;
    if(deleting){
      const shown=rows.slice(offset,offset+LIBRARY_THUMBNAILS),cached=this.thumbnailPayloads;
      const reusable=row=>cached?.get(row.id)?.revision===row.revision&&cached.get(row.id).category_id===row.category_id;
      try{const missing=await libraryThumbnails(this.client,shown.filter(row=>!reusable(row)),nextScope,valid);
        const loaded=new Map(missing.map(row=>[row.id,row]));thumbnails=shown.map(row=>reusable(row)?cached.get(row.id):loaded.get(row.id));}
      catch{valid();return false;}
    }
    const policy=await this.client.ownedPolicy(false,null,'settlement-policy');valid();
    if(!current()||!this.boardLifecyclePolicyMatches(policy,nextScope))return false;
    if(replacement){this.itemPageAnchor=cursor;this.itemPrevious=replacement.previous_cursor??null;this.itemCursor=replacement.previous_cursor===undefined?cursor:replacement.previous_cursor;this.itemNext=replacement.next_cursor;}
    this.commitBoardLifecycleProjection({...projection,rows},offset);this.deferredBoardDelete=null;
    await this.drawItems(valid,{scrollLeft,preserveSelection:deleting},thumbnails);list.scrollTop=scrollTop;this.drawCategoryRail(true);
    q(this.library,'[data-empty]').textContent=rows.length?'':deleting?libraryEmptyText('boards'):libraryEmptyText('deleted',{category:this.pageScope.category_id});
    return true;
  }
  async applySavedBoardDeleteDelta(capture,result,valid) {
    const scope=this.pageScope,categories=this.categoryPage,page=this.pageEntries;
    const paginated=Boolean(this.itemCursor||this.itemPrevious||this.itemNext),anchor=this.itemPageAnchor,backwards=this.itemBackwards;
    if(!result.delta||this.view!=='saved'||!scope?.authority||!scope.users_only
      ||scope.generation!==capture.generation
      ||categories?.generation!==capture.generation)return false;
    const current=recordReadCurrent(this,this.library,()=>this.view==='saved'&&scope===this.pageScope&&categories===this.categoryPage&&page===this.pageEntries
      &&anchor===this.itemPageAnchor&&backwards===this.itemBackwards);
    const proofScope={collection:scope.authority.collection,policyRevision:scope.authority.policy_revision,generation:scope.generation};
    const policy=await this.client.ownedPolicy(false,null,'settlement-policy');valid();
    if(!current())return false;
    const rows=savedDeleteDelta(result,proofScope,policy,capture.entries.length);
    if(!rows)return false;
    const expected=new Map(capture.entries.map(entry=>[entry.id,entry])),byId=new Map(page.map(entry=>[entry.id,entry]));
    const removed=new Set(),positions=new Set(),byCategory=new Map();
    for(const row of rows){
      const prior=byId.get(row?.id);
      if(!prior||prior.is_original!==false||prior.revision!==expected.get(row.id)?.revision
        ||removed.has(row.id)||Object.keys(row).length!==4||!Number.isSafeInteger(row.position)
        ||row.position<0||positions.has(row.position)||!savedDeleteRevises(row,prior))return false;
      removed.add(row.id);positions.add(row.position);byCategory.set(prior.category_id,(byCategory.get(prior.category_id)||0)+1);
    }
    const subtract=(value,amount)=>typeof value==='string'&&/^\d+$/.test(value)&&BigInt(value)>=BigInt(amount)
      ?(BigInt(value)-BigInt(amount)).toString():null;
    const counts={...categories.counts,active:subtract(categories.counts.active,removed.size),
      saved_active:subtract(categories.counts.saved_active,byCategory.get(this.savedId)||0)};
    const entries=categories.entries.map(row=>({...row,active_count:subtract(row.active_count,byCategory.get(row.id)||0)}));
    if(counts.active===null||counts.saved_active===null||entries.some(row=>row.active_count===null))return false;
    let replacement;
    const cursor=anchor?{...anchor,generation:result.generation}:null;
    if(paginated){
      if(!scope.recent||!this.client.catalog||this.itemPrevious&&!anchor&&!backwards
        ||anchor&&(anchor.collection_id!==proofScope.collection||anchor.generation!==scope.generation
          ||anchor.scope?.length!==3||anchor.scope[0]!=='catalog-user-items-recent'||anchor.scope[1]!==scope.category_id
          ||anchor.scope[2]!==false||removed.has(anchor.identity)))return false;
      try{
        replacement=await this.client.page('page_items',{limit:32,cursor,category_id:scope.category_id,trashed:false,
          users_only:true,recent:true,include_details:true,...(backwards?{backwards:true}:{})});valid();
        if(!current()||replacement.generation!==result.generation||!replacement.entries.length||replacement.entries.length>32
          ||new Set(replacement.entries.map(row=>row.id)).size!==replacement.entries.length
          ||replacement.entries.some(row=>row.is_original!==false||row.trashed===true||row.deleted_utc!=null||removed.has(row.id)
            ||row.id===anchor?.identity||scope.category_id&&row.category_id!==scope.category_id)
          ||[replacement.previous_cursor,replacement.next_cursor].some(boundary=>boundary&&boundary.collection_id!==proofScope.collection))return false;
        const after=await this.client.ownedPolicy();valid();
        if(!current()||!savedDeleteDelta(result,proofScope,after,capture.entries.length))return false;
      }catch{valid();return false;}
    }
    this.pageEntries=replacement?.entries??page.filter(row=>!removed.has(row.id));
    this.pageScope={...scope,generation:result.generation};
    this.categoryPage={...categories,entries,counts,generation:result.generation};
    const list=q(this.library,'[data-items]');
    if(replacement){
      this.itemPageAnchor=cursor;this.itemPrevious=replacement.previous_cursor??null;
      this.itemCursor=replacement.previous_cursor===undefined?cursor:replacement.previous_cursor;this.itemNext=replacement.next_cursor;
      await this.drawItems(valid);
    }else{
      const focused=this.workspace.shadowRoot?.activeElement;let removedFocus=false;
      for(const node of list.querySelectorAll('[data-saved-row]'))if(removed.has(node.dataset.savedRow)){removedFocus||=Boolean(focused&&node.contains(focused));this.boardListRows?.delete(node.dataset.savedRow);node.remove();}
      this.retainBoardListSelection(this.pageEntries);if(!this.selected)this.clearInlineLibraryPreview();
      if(removedFocus){list.focus?.({preventScroll:true});this.focusAfterElement=list;}
    }
    this.drawCategoryRail(true);
    q(this.library,'[data-empty]').textContent=this.pageEntries.length?'':libraryEmptyText('saved',{category:this.pageScope.category_id});
    return true;
  }
  async mutation(command,args,valid,options) {if(['delete','hide_original'].includes(command))this.undoOwner=this.librarySession;const result=await this.client.mutate(command,args,options);valid();this.recordResult(command,result);if(['create','copy','overwrite','replace_original','edit','rename','rename_category'].includes(command)){const dialog=this.overwrite?.open?this.overwrite:this.save?.open?this.save:this.edit?.open?this.edit:this.categoryEdit;await savedFeedback(this.inlineSaved?.save||this.inlineCategory?.save||dialog?.querySelector?.('[data-submit]'));valid();}return result;}
  recordResult(command,result) {const nonce=this.client.pending?.reserved.nonce;if(this.handled===nonce)return;this.handled=nonce;if(['delete','hide_original'].includes(command)&&this.library.open&&this.undoOwner===this.librarySession){this.undo.push(command==='hide_original'?{...result.references[0],is_original:true}:result.references[0]);if(this.undo.length>5)this.undo.shift();}}
  undoDelete(...args) {return this.getLibraryRecovery().undoDelete(...args);}
  openItemConfirmation(...args) {return this.getLibraryRecovery().openItemConfirmation(...args);}
  showItemConfirmation(...args) {return this.getLibraryRecovery().showItemConfirmation(...args);}
  confirmItemAction(...args) {return this.getLibraryRecovery().confirmItemAction(...args);}
  finishDeletedAction(...args) {return this.getLibraryRecovery().finishDeletedAction(...args);}
  async changeItem(command,expected=null,queued=null) {return this.run(this.library,async valid=>{
    const selected=queued?await this.readQueuedBoard(queued):expected?await this.readLibraryContext(expected,valid):this.selected;
    valid();
    if(queued&&(selected?.id!==queued.id||selected.revision!==queued.revision||selected.category_id!==queued.category_id
      ||Boolean(selected.is_original)!==Boolean(queued.is_original)||libraryTrashed(selected)))throw libraryError('stale_revision');
    if(command==='restore'&&await this.hasRestoreConflict([selected],this.pageScope.generation,valid)){
      this.showItemConfirmation('restore',selected,this.pageScope.generation);return;
    }
    const scope=this.pageScope,action=libraryItemCommand(command,selected,scope.generation);
    const rows=[...this.library.querySelectorAll('[data-item]')],index=Math.max(0,rows.findIndex(row=>row.dataset.item===selected.id)),offset=this.galleryOffset;
    const requestDelta=this.client.owned&&!selected.is_original&&((command==='delete'&&this.view==='boards'&&!this.rotation?.active)
      ||(command==='restore'&&this.view==='deleted'));
    const result=await this.mutation(action.command,action.args,valid,requestDelta?{requestDelta:true,expectedGeneration:scope.generation,
      expectedCollection:scope.authority?.collection,expectedPolicyRevision:scope.authority?.policy_revision}:undefined);
    const projected=requestDelta&&await this.applyBoardLifecycleDelta([selected],command,result,valid,Boolean(queued));
    if(!projected){
      if(command==='restore')q(this.library,'[data-status]').textContent='';
      await this.categories(this.library,null,valid);await this.items(null,valid,offset,{reason:'mutation-fallback'});
    }
    if(command==='delete'){
      valid();
      const gallery=q(this.library,'[data-items]');
      // A delta can retain another focused card or defer refill until the last queued delete.
      if(projected&&(this.deferredBoardDelete||this.focusAfterElement&&this.focusAfterElement!==gallery))return;
      const remaining=[...this.library.querySelectorAll('[data-item]')];
      gallery.tabIndex=-1;this.focusAfterElement=remaining[Math.min(index,remaining.length-1)]||gallery;
    }
  });}
  openEdit(mode) {if(this.working||!this.selected||(mode==='rename'&&this.selected.is_original))return;this.editMode=mode;this.editTarget=this.selected;this.editGeneration=this.pageScope.generation;q(this.edit,'[data-library-name]').value=this.selected.name;q(this.edit,'[data-rename-field]').hidden=mode!=='rename';q(this.edit,'[data-move-field]').hidden=mode!=='move';q(this.edit,'[data-category]').replaceChildren(new Option('Saved',this.savedId));this.show(this.edit);q(this.edit,mode==='rename'?'[data-library-name]':'[data-category]').focus();if(mode==='move')this.run(this.edit,async valid=>{await this.categories(this.edit,null,valid);const category=await this.client.get(this.editTarget.category_id,'get_category');valid();const select=q(this.edit,'[data-category]');if(![...select.options].some(option=>option.value===category.id))select.insertBefore(new Option(category.name,category.id),[...select.options].find(option=>option.value===this.savedId));select.value=category.id;});}
  openCategory(mode,expected=null) {return this.run(this.library,async valid=>{
    const categoryScope=expected?.categoryScope??this.captureCategoryScope();
    const identity=expected?.id??q(this.library,'[data-category]').value;if(!identity||identity===this.savedId)throw libraryError('protected_category');
    const options=await this.admitBoardCategory(categoryScope,valid);
    const category=expected?await this.readCategoryTarget(expected,valid,options):await this.client.get(identity,'get_category');valid();
    if(mode==='rename'){this.categoryTarget={...category,categoryScope};q(this.categoryEdit,'[data-library-name]').value=category.name;this.show(this.categoryEdit);q(this.categoryEdit,'[data-library-name]').focus();return;}
    const page=await this.client.page('page_items',{category_id:identity,trashed:false,limit:1});valid();
    if(expected&&page.generation!==expected.generation)throw libraryError('stale_generation');
    const target={identity,revision:category.revision,generation:page.generation};
    const active=categoryScope?.counts.entries.find(row=>row.id===identity)?.active_count;
    if(!page.entries.length&&(!categoryScope||active==='0')){
      options?.checkCurrent();
      await this.mutation('delete_category',{...target,disposition:'empty'},valid,options);
      await this.refreshCategory(valid);return;
    }
    this.categoryTarget={...target,categoryScope};q(this.categoryDelete,'[data-category-summary]').textContent='Remove “'+category.name+'” and choose what happens to its active boards:'+(this.client.catalog?' This category action includes bundled boards and saved boards, not just items shown in this tab.':'');this.show(this.categoryDelete);q(this.categoryDelete,'[data-close]').focus();
  });}
  submitCategoryChange(command,dialog,disposition){
    const target=this.categoryTarget;
    if(!target)return;
    return this.run(dialog,async valid=>{
      const {categoryScope,revision}=target;
      if(command==='rename_category'){
        const args={identity:target.id,revision,name:this.names.normalize(q(dialog,'[data-library-name]').value)};
        if(!await this.changeBoardCategory(command,args,valid,categoryScope))
          await this.refreshCategory(valid,categoryScope?.category);
      }else{
        const options=await this.admitBoardCategory(categoryScope,valid);
        await this.mutation(command,{identity:target.identity,revision,generation:target.generation,disposition},valid,options);
        await this.refreshCategory(valid);
      }
      dialog.close();
    });
  }
  async refreshCategory(valid,selected=''){
    if(this.noteLibraryOpener)await this.boardPresentation.refresh(this.view,selected,null,true,true);
    else{
      q(this.library,'[data-category]').value=selected;
      await this.categories(this.library,null,valid);
      await this.items(null,valid);
    }
    valid();
    this.focusAfterElement=null;
    this.railFocus=selected;this.focusAfter=this.library;
  }
  get requiresCategoryScope(){
    return Boolean(this.noteLibraryOpener||this.library?.open&&this.pageScope?.authority);
  }
  captureCategoryScope(){
    if(!this.library?.open||this.rotation?.active||!['boards','saved'].includes(this.view))return null;
    const records=this.noteLibraryOpener?this.boardPresentation:null;
    const source=records?.reviewPage??this.pageScope,counts=records?records.categoryProjection:this.categoryPage;
    if(!source||counts?.generation!==source.generation)return null;
    if(records&&(records.changing||records.loading||records.rename||records.drag||records.client.unresolved
      ||!records.reviewPage||source.connection!==records.client.generation))return null;
    if(!records&&!source.authority)return null;
    const page=records?source:{generation:source.generation,collection:source.authority.collection,
      revision:source.authority.policy_revision,connection:this.client.generation};
    return {records,page,counts,source,session:this.librarySession,view:this.view,
      category:records?records.category:source.category_id??'',epoch:records?.epoch};
  }
  syncBoardCategoryControls(){
    if(!this.categoryCreate)return;
    const add=q(this.library,'[data-add-category]');
    add.disabled=!this.captureCategoryCreation(this.library);
    const blocked=libraryWriteBlocked(this)||Boolean(this.noteLibraryOpener&&this.boardPresentation.client.unresolved);
    if(this.inlineCategory){
      this.inlineCategory.input.readOnly=blocked;
      this.inlineCategory.save.disabled=blocked||!this.validName(this.inlineCategory.input.value);
    }
    if(this.categoryCreate.open){
      const input=q(this.categoryCreate,'[data-category-name]');
      const conflict=this.refreshCategoryNameFeedback(this.categoryCreate,input,this.categoryEditing?.select??this.categoryParent?.querySelector('[data-category]'));
      q(this.categoryCreate,'[data-submit]').disabled=blocked||!this.validName(input.value)||conflict;
      input.readOnly=blocked;
    }
    if(!this.noteLibraryOpener)return;
    add.hidden=!['boards','saved'].includes(this.view);
    for(const dialog of [this.categoryCreate,this.categoryEdit,this.categoryDelete]){
      if(!dialog.open)continue;
      if(dialog!==this.categoryCreate){
        const input=dialog.querySelector('input');
        q(dialog,'[data-submit]').disabled=blocked||Boolean(input&&!this.validName(input.value));
        if(input)input.readOnly=blocked;
      }
      if(dialog===this.categoryDelete)q(dialog,'[data-keep-category]').disabled=blocked;
      q(dialog,'[data-reconcile]').hidden=!this.client.unresolved;
      this.syncRecoveryControls(dialog);
    }
    if(this.client.unresolved){
      this.noteSharedCategoryRecovery=true;
      q(this.library,'[data-reconcile]').hidden=false;
      this.syncRecoveryControls(this.library);
      this.ownedUi?.sync();
    }else if(this.noteSharedCategoryRecovery){
      this.noteSharedCategoryRecovery=false;
      this.boardPresentation.recoveryControls();
    }
  }
  assertCategoryScope(scope){
    const live=this.captureCategoryScope();
    if(!live||live.records!==scope.records||live.source!==scope.source||live.counts!==scope.counts
      ||live.session!==scope.session||live.view!==scope.view||live.epoch!==scope.epoch
      ||live.page.connection!==scope.page.connection)throw libraryError('stale_generation');
  }
  async admitBoardCategory(scope,valid){
    if(!scope){
      if(this.requiresCategoryScope)throw libraryError('stale_generation');
      return;
    }
    const check=()=>{valid();this.assertCategoryScope(scope);};
    check();
    if(!this.client.owned)await this.client.statusWhenIdle(check);
    const policy=await this.client.ownedPolicy(true,check);check();
    const {collection,generation,revision}=scope.page;
    if(this.client.unresolved)throw libraryError('library_action_pending');
    if(!policy.manage_categories||policy.collection!==collection||policy.policy_revision!==revision)
      throw libraryError('connected_unauthorized');
    if(policy.generation!==generation)throw libraryError('stale_generation');
    return {expectedCollection:collection,expectedGeneration:generation,expectedPolicyRevision:revision,checkCurrent:check};
  }
  async readCategoryTarget(target,valid,options){
    if(!target.categoryScope)return this.readLibraryContext(target,valid);
    options??=await this.admitBoardCategory(target.categoryScope,valid);
    const category=await this.client.get(target.id,'get_category');
    options.checkCurrent();
    if(category.id!==target.id||category.revision!==target.revision)throw libraryError('stale_revision');
    return category;
  }
  reorder(kind,direction,expected=null) {return this.run(this.library,async valid=>{
    const categoryScope=kind==='category'?expected?.categoryScope??this.captureCategoryScope():null;
    const selected=expected&&!categoryScope?await this.readLibraryContext(expected,valid):this.selected,category=expected?(kind==='category'?expected.id:expected.category_id):q(this.library,'[data-category]').value;
    if(expected)this.focusAfterElement=expected.row;
    if(!category||this.view==='deleted'||(kind==='item'&&!selected))throw libraryError('invalid_order');
    const snapshot=await libraryOrder(this.client,kind==='category'?'page_categories':'page_items',kind==='category'?{}:{category_id:category,trashed:false},valid);
    if(expected&&snapshot.generation!==expected.generation)throw libraryError('stale_generation');
    if(categoryScope&&expected&&snapshot.entries.find(entry=>entry.id===expected.id)?.revision!==expected.revision)throw libraryError('stale_revision');
    if(kind==='item'&&snapshot.entries.find(entry=>entry.id===selected.id)?.revision!==selected.revision)throw libraryError('stale_revision');
    const identities=moveLibraryIdentity(snapshot.entries,kind==='category'?category:selected.id,direction,kind==='category'?this.savedId:null);
    if(!identities){q(this.library,'[data-status]').textContent='Already at the edge of the movable order.';return;}
    if(kind==='category'){
      const args={identities,generation:snapshot.generation};
      if(await this.changeBoardCategory('reorder_categories',args,valid,categoryScope)){
        this.railFocus=category;this.focusAfter=this.library;return;
      }
      await this.refreshCategory(valid,categoryScope?.category??category);
      if(expected)this.railFocus=expected.id;
      return;
    }else await this.mutation('reorder_items',{category_id:category,identities,generation:snapshot.generation},valid);
    await this.items(null,valid);
    if(expected){this.focusAfter=this.library;this.focusAfterElement=[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===expected.id);}
    q(this.library,'[data-status]').textContent='';
  });}
  async confirmRecovered(dialog,result,valid) {
    return this.getLibraryRecovery().confirmRecovered(dialog,result,valid);
  }

}
