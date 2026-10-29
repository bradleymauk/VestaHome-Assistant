import {setFieldError} from './field-validation.js';
// Permanent typed Library, also used by the isolated synthetic-data review.
// Neither this panel nor its client persists content in the browser or sends a
// board command. The layout owner may retain its scalar width preference.
import {LibraryClient,libraryError,capturedTime} from './library-client.js';
import {LibraryNames} from './library-names.js';
import {UI_LABELS as SHARED_UI_LABELS} from './board-labels.js';
import {BOARD_LABELS,permanentBoardDeletePrompt,savedBoardDeletePrompt} from './board-labels.js';
import {LIBRARY_TRASH_ICON,LIBRARY_BUNDLED_ICON,bundledMark,trashButton,libraryTrashButtons} from './library-icons.js';
import {blankLibraryMessage,installLibraryLayout,installSaveCategoryAction,installCategoryAddOption,SAVE_CATEGORY_ADD,categoryDragPreview} from './library-layout.js';
import {ColorPatternState,createColorPattern,PATTERN_COLORS} from './color-pattern.js';
import {dialogChrome,syncDialogChrome,savedFeedback,dismissRowEditOnOutsidePointer} from './dialog-chrome.js';
import {friendlyDateTime} from './date-display.js';
import {rowHoverPosition} from './board-hover.js';
import {authorBadge,appendAuthorPreview} from './author-badge.js';

const UI_LABELS=Object.freeze({...SHARED_UI_LABELS,...BOARD_LABELS});
const libraryDisplayName=item=>item.is_original===true&&item.id==='b34fa6e0-4d76-4fcb-9f82-51dad74b0001'?BOARD_LABELS.GraphicColorField:item.name;
const ADD_CATEGORY_TITLE=UI_LABELS.AddLibraryCategoryHeading;
// Shared spec/library.md presentation literals; independent of imported labels.
export const LIBRARY_EMPTY_TEXT=Object.freeze({saved:BOARD_LABELS.NoSavedMessages,deleted:BOARD_LABELS.NoDeletedItems});

const ERRORS={invalid_library_name:'Enter a name containing 1–80 UTF-16 units after trimming.',duplicate_name:UI_LABELS.SaveMessageNameExists,duplicate_category:UI_LABELS.LibraryCategoryNameExists,stale_revision:'This board changed. Refresh and select it again.',stale_generation:'The Library changed. Refresh before continuing.',stale_page:'The Library changed. Return to the first page.',category_missing:'That category is no longer available.',item_missing:'That board is no longer available.',item_gone:'That board was permanently deleted.',library_busy:'Another Library operation is finishing. Try again when it completes.',library_action_pending:'An earlier operation is unresolved. Check its outcome first.',operation_expired:'The original receipt expired. Inspect Saved and Deleted before any new action. This action will not be replayed.',invalid_operation_token:'The original receipt is unavailable in this collection. No action was replayed.',library_session_changed:'The connection changed. Check the original outcome before retrying.',unauthorized:'Administrator access is required.'};
const q=(root,selector)=>root.querySelector(selector);
export function libraryCapturedLabel(value,locale=undefined) {
  if(!capturedTime(value))throw libraryError('invalid_library_response');
  return friendlyDateTime(value,locale);
}
const DRAG_TYPE='application/x-vestahome-library';
export const LIBRARY_RECOVERY_LIMIT=64;
export function libraryDeletedSelection(entries,current,identity,{toggle=false,range=false,anchor=null}={}) {
  const ids=entries.map(entry=>entry.id),index=ids.indexOf(identity);if(index<0)throw libraryError('stale_revision');
  const selected=new Set([...current].filter(id=>ids.includes(id)));
  if(range&&ids.includes(anchor)){if(!toggle)selected.clear();const start=ids.indexOf(anchor);for(const id of ids.slice(Math.min(start,index),Math.max(start,index)+1))selected.add(id);}
  else if(toggle){if(selected.has(identity))selected.delete(identity);else selected.add(identity);anchor=identity;}
  else{selected.clear();selected.add(identity);anchor=identity;}
  return {identities:ids.filter(id=>selected.has(id)),anchor};
}
export const LIBRARY_THUMBNAILS=4;
// Scroll the admitted four-card window before fetching another one. Fractional
// layout rounding must not strand an enabled arrow at a subpixel edge.
export function libraryCarouselScrollState(list) {
  const width=list?.clientWidth,left=list?.scrollLeft,extent=list?.scrollWidth;
  if(![width,left,extent].every(Number.isFinite)||width<=0)return {previous:false,next:false};
  return {previous:left>1,next:extent-width-left>1};
}
export function libraryCarouselScrollTarget(list,direction) {
  const cards=[...list.querySelectorAll('[data-item]')],origin=cards[0]?.offsetLeft??0,positions=cards.map(card=>card.offsetLeft-origin),maximum=Math.max(0,list.scrollWidth-list.clientWidth);
  const target=direction<0?positions.findLast(left=>left<list.scrollLeft-1)??0:positions.find(left=>left>list.scrollLeft+1)??maximum;
  return Math.max(0,Math.min(maximum,target));
}
export function libraryKeyboardTarget(entries,identity,key,step=1) {
  if(!entries.length)return null;
  if(identity===null)return ['Home','ArrowDown','PageDown'].includes(key)?entries[0].id:['End','ArrowUp','PageUp'].includes(key)?entries.at(-1).id:null;
  const index=entries.findIndex(entry=>entry.id===identity);if(index<0)return null;
  const distance=Number.isInteger(step)&&step>0?Math.min(step,64):1;
  const target=key==='Home'?0:key==='End'?entries.length-1:['ArrowUp','PageUp'].includes(key)?Math.max(0,index-(key==='PageUp'?distance:1)):['ArrowDown','PageDown'].includes(key)?Math.min(entries.length-1,index+(key==='PageDown'?distance:1)):[' ','Spacebar'].includes(key)?index:-1;
  return target<0?null:entries[target].id;
}
export function libraryViewportStep(height,rowHeight) {return Number.isFinite(height)&&Number.isFinite(rowHeight)&&height>0&&rowHeight>0?Math.max(1,Math.min(64,Math.floor(height/rowHeight))):1;}
export function libraryTypeAhead(entries,current,key,previous,now,fold) {
  if([...key].length!==1||key===' '||key.codePointAt(0)<0x21||key.codePointAt(0)>=0x7f&&key.codePointAt(0)<=0x9f||key.codePointAt(0)>=0xd800&&key.codePointAt(0)<=0xdfff||!Number.isFinite(now))return null;
  let foldedKey;try{foldedKey=fold(key);}catch{return null;}
  const fresh=!previous||now<previous.time||now-previous.time>1000,repeated=!fresh&&fold(previous.prefix)===foldedKey;
  let prefix=fresh||repeated?key:previous.prefix+key;if(prefix.length>80)prefix=key;
  const index=entries.findIndex(entry=>entry.id===current),find=(text,advance)=>{const start=index<0?0:index+(advance?1:0);for(let offset=0;offset<entries.length;offset++){const entry=entries[(start+offset)%entries.length];if(fold(entry.name).startsWith(fold(text)))return entry.id;}return null;};
  let identity=find(prefix,fresh||repeated);if(!identity&&prefix!==key){prefix=key;identity=find(prefix,true);}
  return identity?{identity,state:{prefix,time:now}}:null;
}
export function libraryMenuActions(kind,identity,savedId,view) {
  if(view==='deleted'||!identity||(kind==='category'&&identity===savedId))return [];
  if(kind==='item')return [{action:'delete',label:BOARD_LABELS.DeleteTitleCase}];
  return kind==='category'?[{action:'edit',label:UI_LABELS.LibraryCategoryEdit},{action:'delete',label:BOARD_LABELS.DeleteTitleCase}]:[];
}
export function libraryMenuPosition(point,size,viewport) {
  return {left:Math.max(12,Math.min(point.x,viewport.width-size.width-12)),top:Math.max(12,Math.min(point.y,viewport.height-size.height-12))};
}
// Keep one category page plus All, protected Saved and one off-page selection.
// Unknown off-page counts must not be presented as zero.
export function libraryCategoryRows(page,selected,savedId,deleted=false) {
  const field=deleted?'deleted_count':'active_count',total=deleted?'deleted':'active';
  const rows=[{id:'',name:'All categories',count:page.counts[total]},...page.entries.filter(entry=>entry.id!==savedId).map(entry=>({id:entry.id,name:entry.name,count:entry[field]}))];
  if(selected?.id&&selected.id!==savedId&&!rows.some(row=>row.id===selected.id))rows.push({id:selected.id,name:selected.name,count:null});
  rows.push({id:savedId,name:'Saved',count:page.counts[deleted?'saved_deleted':'saved_active']});return rows;
}
Object.assign(ERRORS,{protected_name:UI_LABELS.ProtectedLibraryBoardName,protected_category:'Saved must remain last and cannot be renamed or removed.',category_not_empty:'This category now contains items. Close and review its removal again.',invalid_order:'The complete order could not be validated. Refresh before trying again.',operation_too_large:'This ordering action exceeds the 5000-identity request budget. Nothing was reordered; Library content is not limited or removed.'});
Object.assign(ERRORS,{stale_catalog_review:'The bundled board or its saved replacement changed. Close this review and try again.',catalog_confirmation_required:'This name belongs to a bundled board. Review its existing board before replacing it.',catalog_reconciliation_required:'This bundled name needs reconciliation. Nothing was changed.',original_missing:'That bundled board is unavailable.',original_gone:'That bundled board was permanently removed from this Library.',invalid_lifecycle:'This board changed state. Refresh before continuing.'});
ERRORS.invalid_recovery_selection='Select 1–64 distinct deleted boards from this page. Refresh if a board is no longer deleted. Nothing was restored.';
ERRORS.invalid_deleted_selection='Select 1–64 distinct deleted boards from this page. Refresh if a board is no longer deleted. Nothing was permanently deleted.';
ERRORS.invalid_saved_selection='Select 1–64 distinct active saved boards from this page. Refresh if a board changed. Nothing was deleted.';

export function libraryTrashed(item) {return item.is_original===true?item.hidden||item.purged:item.trashed;}
export async function libraryDetail(client,entry) {return client.get(entry.id,entry.is_original===true?'get_original':'get');}
export function libraryItemCommand(command,item,generation) {
  const args={identity:item.id,revision:item.revision};
  if(item.is_original===true){const commands={delete:'hide_original',restore:'restore_original',purge:'purge_original',move:'move_original','new-category':'move_graphic_to_new_category'};if(!commands[command])throw libraryError('invalid_library_request');return {command:commands[command],args:{...args,generation}};}
  return {command:command==='new-category'?'move_to_new_category':command,args};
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
// Recheck the page generation after the sequential reads before rendering any.
export async function libraryThumbnails(client,entries,scope,valid) {
  if(entries.length>LIBRARY_THUMBNAILS)throw libraryError('invalid_library_request');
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
    const category=`<label>${UI_LABELS.Category}<select data-category aria-label="Library category"></select></label><div class="paging"><button data-category-first>First categories</button><button data-category-next>More categories</button></div>`;
    this.save=this.dialog('Save board',`<label>${UI_LABELS.SaveMessageNamePlaceholder}<input data-library-name maxlength="80" aria-label="Saved board name"></label>${category}<footer><button data-close>${UI_LABELS.Cancel}</button><button data-submit class="primary">${UI_LABELS.Save}</button></footer>`,'data-permanent-save');
    this.save.dataset.compactSave='';
    installSaveCategoryAction(this.save,()=>this.openAddCategory(this.save),UI_LABELS.LibraryCategoryAddHelp);
    q(this.save,'footer').before(q(this.save,'[data-error]'));
    this.overwrite=this.dialog(BOARD_LABELS.OverwriteExistingBoardHeading,`<h3 data-existing-name></h3><div class="board" data-existing></div><p>${UI_LABELS.OverwriteRecoveryHelp}</p><footer><button data-close>${UI_LABELS.Cancel}</button><button data-submit class="primary">${BOARD_LABELS.Overwrite}</button></footer>`);
    this.overwrite.dataset.overwriteReview='';
    this.library=this.dialog('Library',`<div class="library-tabs"><button data-view="saved">Saved</button><button data-view="deleted">Deleted</button><button data-refresh-library>refresh</button></div>${category}<div data-items class="saved-list" aria-label="Library boards"></div><p data-empty></p><div class="paging"><button data-first>First boards</button><button data-next>Next boards</button></div><div class="library-detail"><div class="board" data-detail></div><p>Preview</p></div><label>New category<input data-category-name maxlength="80" aria-label="New category name"></label><button data-add-category>Add category</button><footer><button data-rename>Rename</button><button data-move>Move</button><button data-delete>Delete</button><button data-restore>Restore</button><button data-purge>Delete permanently</button><button data-close>Close</button><button data-load class="primary">use in playground</button></footer>`,'data-permanent-library');
    this.purge=this.dialog('Delete permanently?',`<p>The selected item cannot be recovered after this deletion.</p><footer><button data-close>Cancel</button><button data-submit>Delete permanently</button></footer>`);
    this.purge.dataset.confirmation='';
    this.edit=this.dialog(UI_LABELS.EditLibraryBoard,`<label data-rename-field><span data-name-label>${UI_LABELS.SaveMessageNamePlaceholder}</span><input data-library-name maxlength="80" aria-label="Rename saved board"></label><div data-move-field>${category}</div><footer><button data-close>cancel</button><button data-submit>Apply</button></footer>`);
    this.edit.dataset.compactCategory='';
    this.categoryEdit=this.dialog('Rename category',`<label>${UI_LABELS.SaveMessageNamePlaceholder}<input data-library-name maxlength="80" aria-label="Rename category"></label><footer><button data-close>Cancel</button><button data-submit>Rename category</button></footer>`);
    this.categoryCreate=this.dialog(ADD_CATEGORY_TITLE,`<input data-category-name maxlength="80" aria-label="${UI_LABELS.CategoryName}"><footer><button data-close>${UI_LABELS.Cancel}</button><button data-submit class="primary">${SAVE_CATEGORY_ADD}</button></footer>`);
    q(this.edit,'[data-rename-field]').after(q(this.edit,'[data-error]'));
    q(this.categoryCreate,'[data-category-name]').after(q(this.categoryCreate,'[data-error]'));
    this.categoryCreate.dataset.compactCategory='';
    this.categoryCreate.dataset.categoryCreate='';
    this.categoryCreate.dataset.addLibraryCategory='';
    const closeCategory=this.categoryCreate.onclose;this.categoryCreate.onclose=()=>{const editing=this.categoryEditing;this.categoryEditing=null;closeCategory();if(editing&&this.inlineSaved===editing){editing.epoch=this.epoch;if(!this.resetting&&this.library.open&&this.workspace.isConnected)editing.select.focus();return;}const parent=this.categoryParent||this.library;if(!this.resetting&&parent.open&&this.workspace.isConnected)q(parent,parent===this.save?'[data-category]':'[data-add-category]').focus();};
    this.categoryDelete=this.dialog('Remove category',`<p data-category-summary></p><p>Keep items moves active boards to Saved. Delete items archives them in Deleted, where restoring a board can recreate this category. Already-deleted boards are unchanged. This group is not part of the five single-board undos.</p><footer><button data-close>Cancel</button><button data-keep-category>Keep items</button><button data-submit>Delete items</button></footer>`);
    q(this.library,'.library-detail p').textContent=UI_LABELS.LibraryPreviewLabel;
    q(this.library,'[data-load]').textContent=UI_LABELS.UseInPlayground;
    q(this.library,'[data-view="deleted"]').textContent=UI_LABELS.DeletedHeading;
    q(this.save,'[data-submit]').textContent=UI_LABELS.Save;
    style.textContent+='.durable-library .saved-inline-editor{display:grid;grid-template-columns:minmax(0,3fr) minmax(100px,1fr) auto;gap:8px;padding:10px;border:1px solid var(--divider-color);border-radius:6px}.saved-inline-editor label{min-width:0;margin:0}.saved-inline-editor .saved-edit-actions{display:flex;gap:6px;align-items:end}.saved-inline-editor .paging{grid-column:2}.saved-inline-editor select{max-width:100%}@media(max-width:700px){.durable-library .saved-inline-editor{grid-template-columns:1fr}.saved-inline-editor .paging{grid-column:1}}';
    style.textContent+='.durable-library .saved-board-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(100px,150px) auto;gap:8px;align-items:center;padding:6px;border:1px solid var(--divider-color);border-radius:6px}.saved-board-row>[data-item]{min-width:0;width:100%;border-color:transparent;background:transparent} .saved-board-name,.saved-board-row time{display:block}.saved-board-row time{font-size:12px;color:var(--vh-text-secondary);margin-top:3px}.saved-board-category{min-width:0;overflow-wrap:anywhere;color:var(--vh-text-secondary)}.saved-board-row:has([data-saved-editor])>.saved-board-category{display:none}.saved-board-actions{display:flex;gap:6px;align-items:center}.saved-board-actions[hidden]{display:none}.saved-board-actions .saved-icon{display:grid;place-items:center;min-width:36px;min-height:36px;padding:8px}.saved-board-actions svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7}.saved-board-actions [data-saved-action="delete"]{color:var(--vh-text-error)}.saved-board-row:has([data-item][aria-pressed="true"]){border-color:var(--vh-text-accent)}.saved-board-row:has([data-saved-editor]){display:block}.saved-board-row:has([data-saved-editor])>.saved-board-actions{display:none}@media(max-width:700px){.durable-library .saved-board-row{grid-template-columns:minmax(0,1fr)}.saved-board-actions{justify-content:end}}';
    style.textContent+='.durable-library .deleted-board-row{grid-template-columns:minmax(0,1fr) auto}.deleted-board-type{display:block;margin-top:3px;font-size:12px;color:var(--vh-text-secondary)}.deleted-board-row [data-deleted-action="purge"]{color:var(--vh-text-error)}';
    style.textContent+='dialog.library-context{position:fixed;margin:0;padding:4px;width:max-content;min-width:140px;max-width:calc(100vw - 24px);max-height:calc(100vh - 24px);overflow:auto;border-radius:6px}dialog.library-context::backdrop{background:transparent}.library-context [role="menu"]{display:grid;gap:2px}.library-context button{min-height:36px;text-align:left;border-color:transparent;background:transparent}.library-context button:hover{background:var(--secondary-background-color)}.durable-library .category-inline-editor{display:grid;gap:8px;padding:8px 0}.durable-library .category-inline-editor input{margin:0}.durable-library .category-inline-editor button{justify-self:start;min-height:36px}';
    this.installLibraryContext();
    this.installLibraryHover();
    this.pageEntries=[];this.galleryOffset=0;this.galleryReady=false;
    const galleryStyle=document.createElement('style');galleryStyle.textContent='.durable-library .saved-list.thumbnail-list{grid-template-columns:repeat(4,minmax(0,1fr));max-height:none;align-items:stretch}.durable-library .thumbnail-list button{min-width:0;padding:8px;display:grid;gap:8px;align-content:start;text-align:center}.durable-library .thumbnail-list .board{box-sizing:border-box;gap:1px;padding:3px;pointer-events:none}.durable-library .thumbnail-list .cell{font-size:clamp(3px,3cqw,10px)}.durable-library .thumbnail-list .item-label{overflow-wrap:anywhere;min-width:0}.durable-library [data-carousel][hidden]{display:none}';workspace.shadowRoot.append(galleryStyle);
    q(this.library,'[data-view="saved"]').insertAdjacentHTML('beforebegin','<button data-view="graphics">Boards</button>');
    q(this.library,'[data-items]').insertAdjacentHTML('afterend','<div class="paging" data-carousel hidden aria-label="Thumbnail navigation"><button data-carousel-prev aria-label="Previous thumbnails" title="Previous thumbnails">‹</button><span data-carousel-position role="status"></span><button data-carousel-next aria-label="Next thumbnails" title="Next thumbnails">›</button></div>');
    for(const [selector,direction] of [['[data-carousel-prev]',-1],['[data-carousel-next]',1]])q(this.library,selector).onclick=()=>this.navigateLibraryCarousel(direction);
    q(this.library,'[data-items]').addEventListener('wheel',event=>{if(this.view!=='graphics'||this.working||this.drag||this.client.unresolved||!this.galleryReady)return;const delta=Math.abs(event.deltaX)>Math.abs(event.deltaY)?event.deltaX:event.shiftKey?event.deltaY:0,direction=Math.sign(delta),offset=this.galleryOffset+direction*LIBRARY_THUMBNAILS,scroll=libraryCarouselScrollState(q(this.library,'[data-items]'));if(!direction||!(direction<0?scroll.previous:scroll.next)&&(offset<0||offset>=this.pageEntries.length))return;event.preventDefault();this.navigateLibraryCarousel(direction);},{passive:false});
    q(this.library,'[data-items]').addEventListener('scroll',()=>this.syncCarouselButtons());
    this.library.addEventListener('close',()=>{if(!this.library.open){this.pageEntries=[];this.pageScope=null;this.galleryOffset=0;this.galleryReady=false;this.categoryPage=null;this.railReady=false;q(this.library,'[data-category-rail]').replaceChildren();}});
    this.library.addEventListener('close',()=>this.clearInlineLibraryPreview());
    q(this.library,'[data-category]').closest('label').insertAdjacentHTML('afterend','<div class="paging" aria-label="Category actions"><button data-category-rename>Rename category</button><button data-category-remove>Remove category</button><button data-category-up>Category up</button><button data-category-down>Category down</button></div>');
    q(this.library,'[data-items]').insertAdjacentHTML('beforebegin','<div class="paging" aria-label="Item ordering"><button data-item-up>Item up</button><button data-item-down>Item down</button><span>Select a category to reorder its saved boards.</span></div>');
    this.installGraphicColors();
    this.installBulkRecovery();
    this.buildCategoryRail();
    this.installLibraryDrag();
    q(this.library,'[data-category-rename]').onclick=()=>{const identity=q(this.library,'[data-category]').value,row=[...this.library.querySelectorAll('[data-category-id]')].find(button=>button.dataset.categoryId===identity);if(row)this.openLibraryContext(row,undefined,'edit');};q(this.library,'[data-category-remove]').onclick=()=>this.openCategory('remove');
    q(this.categoryEdit,'[data-library-name]').oninput=()=>this.buttons();q(this.categoryEdit,'[data-submit]').onclick=()=>this.run(this.categoryEdit,async valid=>{await this.mutation('rename_category',{identity:this.categoryTarget.id,revision:this.categoryTarget.revision,name:this.names.normalize(q(this.categoryEdit,'[data-library-name]').value)},valid);await this.refreshCategory(valid);this.categoryEdit.close();});
    for(const [selector,disposition] of [['[data-keep-category]','keep'],['[data-submit]','delete']])q(this.categoryDelete,selector).onclick=()=>this.run(this.categoryDelete,async valid=>{await this.mutation('delete_category',{...this.categoryTarget,disposition},valid);await this.refreshCategory(valid);this.categoryDelete.close();});
    for(const kind of ['category','item'])for(const [direction,delta] of [['up',-1],['down',1]])q(this.library,`[data-${kind}-${direction}]`).onclick=()=>this.reorder(kind,delta);
    this.openButton.onclick=()=>this.openLibrary();this.saveButton.onclick=()=>this.openSave();
    for(const dialog of [this.save,this.library,this.edit]){for(const [selector,next] of [['[data-category-first]',false],['[data-category-next]',true]])q(dialog,selector).onclick=()=>this.run(dialog,async valid=>{await this.categories(dialog,next?dialog.categoryNext:null,valid);if(dialog===this.library)await this.items(null,valid);});}
    q(this.save,'[data-library-name]').oninput=()=>{q(this.save,'[data-error]').textContent='';delete this.save.dataset.validationError;this.buttons();};q(this.save,'[data-submit]').onclick=()=>this.saveDraft();
    this.save.onkeydown=event=>this.handleSaveKey(event);
    q(this.overwrite,'[data-submit]').onclick=()=>this.run(this.overwrite,async valid=>{this.checkCapture();await this.mutation(this.target.review?'replace_original':'overwrite',this.target.review?{review:this.target.review,message:this.capture.message}:{identity:this.target.id,revision:this.target.revision,message:this.capture.message},valid);this.saved();});
    for(const button of this.library.querySelectorAll('[data-view]'))button.onclick=()=>this.switchLibraryView(button.dataset.view);
    q(this.library,'[data-category]').onchange=()=>this.run(this.library,valid=>this.items(null,valid));
    q(this.library,'[data-refresh-library]').onclick=()=>this.run(this.library,valid=>this.items(null,valid));q(this.library,'[data-first]').onclick=()=>this.run(this.library,valid=>this.items(null,valid));
    q(this.library,'[data-previous]').onclick=()=>this.navigateLibraryPage(-1);q(this.library,'[data-next]').onclick=()=>this.navigateLibraryPage(1);
    q(this.library,'[data-add-category]').onclick=()=>this.openAddCategory();
    q(this.categoryCreate,'[data-category-name]').oninput=()=>this.buttons();q(this.categoryCreate,'[data-submit]').onclick=()=>this.createCategory();
    this.categoryCreate.addEventListener('keydown',event=>{if(event.key==='Enter'&&event.target===q(this.categoryCreate,'[data-category-name]')){event.preventDefault();if(!q(this.categoryCreate,'[data-submit]').disabled)this.createCategory();}});
    q(this.library,'[data-delete]').onclick=()=>this.changeItem('delete');q(this.library,'[data-restore]').onclick=()=>this.changeItem('restore');
    q(this.library,'[data-purge]').onclick=()=>this.openItemConfirmation('purge');
    q(this.purge,'[data-submit]').onclick=()=>this.purgeMode==='delete-selected'?this.deleteBulkSelection():this.purgeMode==='restore-selected'?this.restoreBulkSelection():this.purgeMode==='purge-selected'?this.purgeBulkSelection():this.confirmItemAction();
    for(const mode of ['rename','move'])q(this.library,`[data-${mode}]`).onclick=()=>{this.edit.setAttribute('aria-label',UI_LABELS.EditLibraryBoard);q(this.edit,'h2').textContent=UI_LABELS.EditLibraryBoard;q(this.edit,'[data-library-name]').setAttribute('aria-label','Rename saved board');this.openEdit(mode);};
    q(this.edit,'[data-library-name]').oninput=()=>this.buttons();q(this.edit,'[data-submit]').onclick=()=>this.submitEdit();this.edit.addEventListener('keydown',event=>{if(event.key==='Enter'&&event.target===q(this.edit,'[data-library-name]')){event.preventDefault();if(!q(this.edit,'[data-submit]').disabled)this.submitEdit();}});
    q(this.library,'[data-load]').onclick=()=>this.loadSelected();
    q(this.library,'[data-detail]').ondblclick=()=>this.doubleClickBoardPreview(this.selected);
    this.library.onkeydown=event=>this.handleLibraryKey(event);
    // Starter Templates are owner-deferred. Preserve their stores/compilers,
    // but do not instantiate navigation, recovery UI or background reads.
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryCreate,this.categoryEdit,this.categoryDelete])dialogChrome(dialog);
  }
  handleLibraryKey(event) {
    if(event.defaultPrevented||event.isComposing||event.keyCode===229||this.working||this.client.unresolved||!this.workspace.isConnected||!this.library.open)return;
    if(event.target.matches('input,textarea,select')||event.target.closest('[contenteditable]:not([contenteditable="false"])'))return;
    if([this.save,this.overwrite,this.edit,this.purge,this.categoryEdit,this.categoryDelete,this.contextMenu].some(dialog=>dialog?.open))return;
    if(event.key==='Escape'&&this.hoverHost&&!this.hoverHost.hidden){event.preventDefault();event.stopPropagation?.();this.cancelLibraryHover();return;}
    if(this.drag)return;
    if(['saved','deleted'].includes(this.view))return this.handleListKey(event);
    if(this.view!=='graphics')return;
    if(['ArrowLeft','ArrowRight','Home','End'].includes(event.key)&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!event.shiftKey){const row=event.target.closest('[data-item]');if(row&&q(this.library,'[data-items]').contains(row)){const index=this.pageEntries.findIndex(entry=>entry.id===row.dataset.item);if(index<0)return;event.preventDefault();event.stopPropagation?.();if(event.key==='Home'||event.key==='End')return this.jumpLibraryCarousel(event.key);if(event.key==='ArrowLeft'&&index===0||event.key==='ArrowRight'&&index===this.pageEntries.length-1)return this.navigateLibraryCarousel(event.key==='ArrowLeft'?-1:1,{selectEdge:true});const target=Math.max(0,Math.min(this.pageEntries.length-1,index+(event.key==='ArrowLeft'?-1:1)));if(target!==index)return this.focusCarouselIdentity(this.pageEntries[target].id);return;}}
    if(event.key==='Delete'&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&!event.altKey&&this.selected&&q(this.library,'[data-items]').contains(event.target)){event.preventDefault();return this.changeItem('delete');}
    if(Boolean(event.ctrlKey)!==Boolean(event.metaKey)&&!event.shiftKey&&!event.altKey&&event.key.toLowerCase()==='z'&&this.undo.length){event.preventDefault();return this.undoDelete();}
  }
  navigateLibraryCarousel(direction,{selectEdge=false}={}) {
    if(this.working||this.client.unresolved||this.drag||this.view!=='graphics'||!this.galleryReady||![-1,1].includes(direction))return;
    const list=q(this.library,'[data-items]'),scroll=libraryCarouselScrollState(list);
    if(!selectEdge&&(direction<0?scroll.previous:scroll.next)){this.cancelLibraryHover();list.scrollLeft=libraryCarouselScrollTarget(list,direction);this.syncCarouselButtons();const arrow=q(this.library,direction<0?'[data-carousel-prev]':'[data-carousel-next]');if(arrow.disabled&&this.workspace.shadowRoot.activeElement===arrow)[...list.querySelectorAll('[data-item]')].at(direction<0?0:-1)?.focus();return;}
    const offset=this.galleryOffset+direction*LIBRARY_THUMBNAILS,crossing=offset<0||offset>=this.pageEntries.length,cursor=direction<0?this.itemPrevious:this.itemNext;
    if(crossing&&!cursor)return;
    const focused=this.workspace.shadowRoot.activeElement,scope=this.pageScope,epoch=this.epoch,session=this.librarySession;
    let admittedScope=null;
    const task=this.run(this.library,async valid=>{
      const current=()=>{valid();if(this.view!=='graphics'||(q(this.library,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      if(crossing)await this.items(cursor,current,direction<0?Number.MAX_SAFE_INTEGER:0,{backwards:direction<0,expectedGeneration:scope.generation});
      else{this.galleryOffset=offset;await this.drawItems(valid);}
      valid();admittedScope=this.pageScope;list.scrollLeft=direction<0?list.scrollWidth:0;const visible=libraryCarouselScrollState(list),edge=focused===q(this.library,'[data-carousel-prev]')&&this.galleryOffset===0&&!this.itemPrevious&&!visible.previous||focused===q(this.library,'[data-carousel-next]')&&this.galleryOffset+LIBRARY_THUMBNAILS>=this.pageEntries.length&&!this.itemNext&&!visible.next;
      this.focusAfterElement=focused?.isConnected&&!edge?focused:this.library.querySelector('[data-item]');
    });
    if(!selectEdge)return task;
    return Promise.resolve(task).then(()=>this.focusCarouselBoundary(direction,{scope,admittedScope,epoch,session}));
  }
  async jumpLibraryCarousel(key) {
    if(this.working||this.client.unresolved||this.drag||this.view!=='graphics'||!this.galleryReady||!this.pageScope||!['Home','End'].includes(key))return;
    const end=key==='End',scope=this.pageScope,epoch=this.epoch,session=this.librarySession;
    if(!(end?this.itemNext:this.itemPrevious)){const entry=end?this.pageEntries.at(-1):this.pageEntries[0];if(entry)return this.focusCarouselIdentity(entry.id);return;}
    let admittedScope=null;
    await this.run(this.library,async valid=>{
      const current=()=>{valid();if(this.view!=='graphics'||(q(this.library,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.items(null,current,end?Number.MAX_SAFE_INTEGER:0,{backwards:end,expectedGeneration:scope.generation});current();admittedScope=this.pageScope;
    });
    return this.focusCarouselBoundary(end?-1:1,{scope,admittedScope,epoch,session});
  }
  focusCarouselBoundary(direction,{scope,admittedScope,epoch,session}) {
    if(this.working||this.client.unresolved||this.drag||!this.galleryReady||!this.library.open||!this.workspace.isConnected||this.view!=='graphics'||this.epoch!==epoch||this.librarySession!==session||this.pageScope!==admittedScope||this.pageScope===scope||this.pageScope?.generation!==scope.generation||this.pageScope?.category_id!==scope.category_id)return;
    const entry=direction<0?this.pageEntries.at(-1):this.pageEntries[0];if(entry)return this.focusCarouselIdentity(entry.id);
  }
  async focusCarouselIdentity(identity) {
    if(this.working||this.client.unresolved||this.drag||this.view!=='graphics'||!this.galleryReady)return;
    const index=this.pageEntries.findIndex(entry=>entry.id===identity);if(index<0)return;
    const scope=this.pageScope,epoch=this.epoch,session=this.librarySession,offset=Math.floor(index/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS;
    if(offset!==this.galleryOffset)await this.run(this.library,async valid=>{this.galleryOffset=offset;await this.drawItems(valid);});
    if(this.working||this.client.unresolved||!this.galleryReady||this.view!=='graphics'||this.pageScope!==scope||this.epoch!==epoch||this.librarySession!==session||!this.library.open||!this.workspace.isConnected)return;
    const row=[...this.library.querySelectorAll('[data-item]')].find(value=>value.dataset.item===identity);if(!row?.isConnected||row.disabled)return;
    row.scrollIntoView?.({block:'nearest',inline:'nearest'});
    this.focusAfterElement=row;return this.selectLibraryItem(this.pageEntries[index],row,{});
  }
  handleListKey(event) {
    if(this.inlineSaved||this.inlineCategory||event.altKey||(event.ctrlKey&&event.metaKey))return;
    const source=event.target.closest('[data-item]'),list=q(this.library,'[data-items]');
    if(source?(source.disabled||source.hidden||!source.isConnected||!list.contains(source)):event.target!==list)return;
    const current=source?.dataset.item??null,container=source?.closest('[data-saved-row],[data-deleted-row]')||source,step=libraryViewportStep(list.clientHeight,container?.getBoundingClientRect?.().height);
    if(!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&['Home','End'].includes(event.key)){
      if(source&&!this.pageEntries.some(entry=>entry.id===current))return;
      event.preventDefault();event.stopPropagation?.();this.listTypeAhead=null;return this.jumpLibraryList(event.key);
    }
    if(source&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey){
      const index=this.pageEntries.findIndex(entry=>entry.id===current),direction=['ArrowUp','PageUp'].includes(event.key)?-1:['ArrowDown','PageDown'].includes(event.key)?1:0,distance=event.key.startsWith('Page')?step:1,target=index+direction*distance;
      if(index>=0&&direction&&(target<0||target>=this.pageEntries.length)&&(direction<0?this.itemPrevious:this.itemNext)){
        event.preventDefault();event.stopPropagation?.();this.listTypeAhead=null;
        return this.navigateLibraryPage(direction,{selectionOffset:direction<0?target:target-this.pageEntries.length});
      }
    }
    let identity=libraryKeyboardTarget(this.pageEntries,current,event.key,step),typed=false;
    if(!identity&&!event.ctrlKey&&!event.metaKey&&[...event.key].length===1&&event.key!==' '){const match=libraryTypeAhead(this.pageEntries,current,event.key,this.listTypeAhead,event.timeStamp??performance.now(),text=>this.names.key(text));if(match){identity=match.identity;this.listTypeAhead=match.state;typed=true;}else this.listTypeAhead=null;}
    if(!identity)return;if(!typed)this.listTypeAhead=null;
    const row=[...this.library.querySelectorAll('[data-item]')].find(value=>value.dataset.item===identity);if(!row||row.disabled||row.hidden||!row.isConnected)return;
    event.preventDefault();event.stopPropagation?.();
    const control=event.ctrlKey||event.metaKey,space=[' ','Spacebar'].includes(event.key);
    // Control+navigation moves the keyboard caret only; it neither selects nor
    // requests a board. Space explicitly toggles that caret's item instead.
    if(control&&!event.shiftKey&&!space){row.focus();row.scrollIntoView?.({block:'nearest'});return;}
    const anchor=this.view==='saved'?this.savedAnchor:this.deletedAnchor,modifiers={ctrlKey:control,shiftKey:typed?false:event.shiftKey,selectionAnchor:anchor||source?.dataset.item||identity};
    const entry=this.pageEntries.find(value=>value.id===identity);
    return this.view==='saved'?this.selectLibraryItem(entry,row,modifiers):this.selectDeletedItem(entry,modifiers);
  }
  handleSaveKey(event) {
    // Native buttons/select pickers keep their own Enter behavior. Never turn an
    // IME commit or the Cancel-focused overwrite review into a save/overwrite.
    if(event.key!=='Enter'||event.defaultPrevented||event.isComposing||event.keyCode===229||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||this.working||this.client.unresolved||!this.workspace.isConnected||!this.save.open||this.overwrite.open)return;
    if(event.target!==q(this.save,'[data-library-name]')||q(this.save,'[data-submit]').disabled)return;
    event.preventDefault();return this.saveDraft();
  }
  closeInlineSaved(restore=true) {
    const editing=this.inlineSaved;this.inlineSaved=null;if(!editing)return;
    editing.row.hidden=false;editing.element.remove();
    if(restore&&editing.row.isConnected&&!editing.row.disabled&&this.workspace.isConnected&&this.library.open)editing.row.focus();
  }
  assertInlineSaved(editing) {
    if(!editing||this.inlineSaved!==editing||!this.workspace.isConnected||!this.library.open||this.view!=='saved'||editing.epoch!==this.epoch||editing.session!==this.librarySession||!editing.row.isConnected)throw libraryError('library_session_changed');
    if(editing.stale)throw libraryError('stale_generation');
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
    this.categoryCreate.showModal();this.buttons();q(this.categoryCreate,'[data-category-name]').focus();
  }
  createSavedEditor(item,row) {
    const element=document.createElement('div');element.className='saved-inline-editor';element.setAttribute('role','group');element.setAttribute('aria-label','Edit saved board');element.dataset.savedEditor='';
    element.innerHTML=`<label><input data-library-name maxlength="80" aria-label="Saved board name"></label><label><select data-category aria-label="${UI_LABELS.CategoryName}"></select></label><div class="saved-edit-actions"><button data-inline-cancel>${UI_LABELS.Cancel}</button><button data-inline-save class="primary">${UI_LABELS.Save}</button></div><div class="paging"><button data-category-first>First categories</button><button data-category-next>More categories</button></div>`;
    const input=q(element,'[data-library-name]'),select=q(element,'[data-category]'),save=q(element,'[data-inline-save]');input.value=item.name;
    return {element,input,select,save,row,identity:item.id,revision:item.revision,generation:this.pageScope.generation,epoch:this.epoch,session:this.librarySession};
  }
  beginSavedEdit(row) {
    if(this.working||this.client.unresolved||this.view!=='saved'||(this.savedSelection?.size||0)>1||!this.library.contains(row))return;
    const entry=this.pageEntries.find(item=>item.id===row.dataset.item);if(!entry||entry.is_original)return;
    const target={...entry,kind:'item',row,generation:this.pageScope.generation,scope:this.pageScope.category_id,users_only:this.pageScope.users_only===true,epoch:this.epoch,session:this.librarySession,view:this.view};
    return this.run(this.library,async valid=>{
      const item=await this.readLibraryContext(target,valid),category=await this.client.get(item.category_id,'get_category');valid();this.assertLibraryContext(target);
      this.closeInlineCategory(false);this.closeInlineSaved(false);
      const editing=this.createSavedEditor(item,row);this.inlineSaved=editing;editing.select.replaceChildren(new Option(category.name,category.id));
      try{await this.inlineSavedCategories(editing,null,valid);}catch(error){this.closeInlineSaved(false);throw error;}
      editing.input.oninput=()=>this.buttons();q(editing.element,'[data-inline-cancel]').onclick=()=>{if(!this.working){this.closeInlineSaved();this.buttons();}};
      editing.element.onkeydown=event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation();if(!this.working){this.closeInlineSaved();this.buttons();}}};
      for(const [selector,next] of [['[data-category-first]',false],['[data-category-next]',true]])q(editing.element,selector).onclick=()=>this.run(this.library,async current=>{this.focusAfterElement=editing.select;await this.inlineSavedCategories(editing,next?editing.element.categoryNext:null,current);});
      editing.save.onclick=()=>this.saveInlineSaved();row.parentElement.insertBefore(editing.element,row.nextSibling);row.hidden=true;this.focusAfterElement=editing.input;
    });
  }
  saveInlineSaved() {
    if(this.working||this.client.unresolved||!this.inlineSaved)return;
    const editing=this.inlineSaved;
    return this.run(this.library,async valid=>{
      this.assertInlineSaved(editing);this.focusAfterElement=editing.input;
      const args={identity:editing.identity,revision:editing.revision,name:this.names.normalize(editing.input.value),category_id:editing.select.value};
      const result=await this.mutation('edit',args,valid);this.closeInlineSaved(false);this.focusAfterElement=null;await this.finishSavedEdit(result,valid);
    });
  }
  async finishSavedEdit(result,valid) {
    q(this.library,'[data-status]').textContent='Changes saved. Nothing was published.';
    try{await this.categories(this.library,null,valid);await this.items(null,valid);const list=q(this.library,'[data-items]');list.tabIndex=-1;this.focusAfterElement=[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===result.references[0]?.id)||list;}
    catch{valid();q(this.library,'[data-error]').textContent='Changes committed, but the display refresh could not finish. Refresh Library; do not repeat the edit.';}
  }
  doubleClickSaved(row) {
    if(this.view==='graphics')return this.doubleClickCarousel(row);
    if(this.view!=='saved'||!this.pageEntries.some(item=>item.id===row.dataset.item&&!item.is_original))return;
    if(this.working){if(this.itemSelection?.row===row)this.itemSelection.pendingEdit=true;return;}
    return this.beginSavedEdit(row);
  }
  doubleClickCarousel(row) {
    if(this.view!=='graphics'||this.client.unresolved||!this.library.open||!row.isConnected||!this.library.contains(row)||!this.pageEntries.some(item=>item.id===row.dataset.item))return;
    // A real double-click can arrive before the first click's detail read settles.
    // Retain only that exact selection; never load a previous or replacement row.
    if(this.working){if(this.itemSelection?.row===row)this.itemSelection.pendingLoad=true;return;}
    if(this.selected?.id===row.dataset.item)return this.doubleClickBoardPreview(this.selected);
  }
  doubleClickBoardPreview(owner) {
    if(!owner||owner!==this.selected||!this.workspace.isConnected||!this.library.open||!['graphics','saved'].includes(this.view)||this.inlineSaved||this.working||this.client.unresolved||q(this.library,'[data-load]').disabled)return;
    return this.loadSelected();
  }
  installLibraryContext() {
    const dialog=document.createElement('dialog'),choices=document.createElement('div');
    dialog.className='library-context';dialog.setAttribute('aria-label','Library actions');dialog.dataset.libraryContext='';
    choices.setAttribute('role','menu');choices.setAttribute('aria-label','Library actions');dialog.append(choices);this.contextMenu=dialog;this.contextChoices=choices;
    dialog.onclose=()=>{if(!dialog.open)this.closeLibraryContext(false);};
    dialog.oncancel=event=>{event.preventDefault();this.closeLibraryContext();};
    dialog.onclick=event=>{const box=dialog.getBoundingClientRect();if(event.target===dialog&&(event.clientX<box.left||event.clientX>box.right||event.clientY<box.top||event.clientY>box.bottom))this.closeLibraryContext();};
    dialog.onkeydown=event=>{
      if(event.key==='Escape'||event.key==='Tab'){if(event.key==='Escape')event.preventDefault();this.closeLibraryContext();return;}
      const buttons=[...choices.querySelectorAll('button')],index=buttons.indexOf(this.workspace.shadowRoot.activeElement);let next;
      if(event.key==='ArrowDown')next=(index+1)%buttons.length;else if(event.key==='ArrowUp')next=(index-1+buttons.length)%buttons.length;else if(event.key==='Home')next=0;else if(event.key==='End')next=buttons.length-1;else return;
      if(!buttons.length)return;event.preventDefault();buttons.forEach((button,position)=>button.tabIndex=position===next?0:-1);buttons[next].focus();
    };
    this.workspace.shadowRoot.append(dialog);
    this.library.addEventListener('contextmenu',event=>{const row=event.target.closest('[data-item],[data-category-id]');if(!row)return;event.preventDefault();this.openLibraryContext(row,event);});
    this.library.addEventListener('keydown',event=>{if(event.key!=='ContextMenu'&&!(event.shiftKey&&event.key==='F10'))return;const row=event.target.closest('[data-item],[data-category-id]');if(!row)return;event.preventDefault();this.openLibraryContext(row);});
    this.library.addEventListener('scroll',()=>this.closeLibraryContext(false),true);
    dismissRowEditOnOutsidePointer(this.library,{
      row:()=>this.inlineSaved?.row.closest('[data-saved-row]')||this.inlineCategory?.element,
      blocked:()=>this.working||this.client.busy||this.client.unresolved||this.categoryCreate.open,
      cancel:()=>{this.closeInlineSaved(false);this.closeInlineCategory(false);q(this.library,'[data-error]').textContent='';this.buttons();}
    });
    this.library.addEventListener('close',()=>{this.itemSelection=null;this.closeLibraryContext(false);this.closeInlineCategory(false);this.closeInlineSaved(false);});
  }
  closeLibraryContext(restore=true) {
    const target=this.contextTarget;this.contextTarget=null;
    this.contextViewport?.removeEventListener('resize',this.contextResize);this.contextViewport=null;
    if(this.contextMenu?.open)this.contextMenu.close();this.contextChoices?.replaceChildren();
    if(restore&&target?.row.isConnected&&!target.row.disabled&&this.workspace.isConnected&&this.library.open)target.row.focus();
  }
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
    if(this.working||this.client.unresolved||!this.railReady||row.disabled||!this.library.contains(row))return;
    const kind=row.hasAttribute('data-item')?'item':'category',identity=kind==='item'?row.dataset.item:row.dataset.categoryId;
    const actions=this.contextActions(kind,identity,this.view);if(!actions.length)return;
    const entry=kind==='item'?this.pageEntries.find(item=>item.id===identity):this.categoryPage.entries.find(category=>category.id===identity)||{id:identity,revision:null};if(!entry)return;
    const target={id:entry.id,revision:entry.revision,is_original:entry.is_original,category_id:entry.category_id,kind,row,generation:this.pageScope.generation,scope:this.pageScope.category_id,users_only:this.pageScope.users_only===true,epoch:this.epoch,session:this.librarySession,view:this.view};
    if(directAction==='edit'&&kind==='category')return this.beginInlineCategory(target);
    return this.run(this.library,async valid=>{
      if(kind==='item')this.clearSelection();
      const detail=await this.readLibraryContext(target,valid);target.revision=detail.revision;
      if(kind==='item'){this.clearSelection();this.selected=detail;for(const button of this.library.querySelectorAll('[data-item]'))button.setAttribute('aria-pressed',String(button.dataset.item===identity));this.board(q(this.library,'[data-detail]'),detail.message);this.drawGraphicColors();}
      this.contextTarget=Object.freeze(target);this.contextChoices.replaceChildren(...actions.map((choice,index)=>{const button=document.createElement('button');button.type='button';button.setAttribute('role','menuitem');button.tabIndex=index===0?0:-1;button.textContent=choice.label;button.dataset.contextAction=choice.action;button.onclick=()=>this.chooseLibraryContext(choice.action);return button;}));
      libraryTrashButtons(this.contextChoices);
      this.contextMenu.showModal();const anchor=row.getBoundingClientRect(),viewport=this.workspace.ownerDocument.defaultView;
      const point=event&&(event.clientX||event.clientY)?{x:event.clientX,y:event.clientY}:{x:anchor.left,y:anchor.bottom};const position=libraryMenuPosition(point,this.contextMenu.getBoundingClientRect(),{width:viewport.innerWidth,height:viewport.innerHeight});this.contextMenu.style.left=position.left+'px';this.contextMenu.style.top=position.top+'px';
      this.contextViewport=viewport;this.contextResize=()=>this.closeLibraryContext();viewport.addEventListener('resize',this.contextResize);this.focusAfterElement=this.contextChoices.querySelector('button');
    });
  }
  chooseLibraryContext(action) {
    const target=this.contextTarget;this.closeLibraryContext(false);if(!target||!this.contextActions(target.kind,target.id,target.view).some(choice=>choice.action===action))return;
    if(action==='move-new')return this.openNewCategory(target);
    if(target.kind==='item')return action==='edit'?(target.view==='saved'?this.beginSavedEdit(target.row):this.editCarouselSaved(target)):this.changeItem('delete',target);
    return action==='edit'?this.beginInlineCategory(target):this.openCategory('remove',target);
  }
  contextActions(kind,identity,view) {
    const entry=kind==='item'&&this.pageEntries?.find(item=>item.id===identity);
    if(entry?.is_original&&identity==='b34fa6e0-4d76-4fcb-9f82-51dad74b0001')return [];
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
  closeInlineCategory(restore=true) {
    const editing=this.inlineCategory;this.inlineCategory=null;editing?.element.remove();if(editing)editing.row.hidden=false;
    if(restore&&editing?.row.isConnected&&!editing.row.disabled&&this.workspace.isConnected&&this.library.open)editing.row.focus();
  }
  beginInlineCategory(target) {return this.run(this.library,async valid=>{
    const category=await this.readLibraryContext(target,valid);this.closeInlineCategory(false);this.clearDrag();
    const element=document.createElement('div'),input=document.createElement('input'),save=document.createElement('button');element.className='category-inline-editor';element.dataset.categoryEditor='';element.setAttribute('role','group');element.setAttribute('aria-label','Edit category');input.maxLength=80;input.value=category.name;input.setAttribute('aria-label',UI_LABELS.CategoryName);save.type='button';save.textContent=UI_LABELS.Save;save.dataset.categoryInlineSave='';save.style.width='auto';
    this.inlineCategory={row:target.row,element,input,save,identity:category.id,revision:category.revision,epoch:this.epoch,session:this.librarySession};
    input.oninput=()=>this.buttons();input.onkeydown=event=>{if(!['Escape','Enter'].includes(event.key))return;event.preventDefault();event.stopPropagation();if(this.working)return;if(event.key==='Escape'){this.closeInlineCategory();this.buttons();}else if(!save.disabled)this.saveInlineCategory();};save.onclick=()=>this.saveInlineCategory();element.append(input,save);target.row.parentElement.append(element);target.row.hidden=true;target.row.draggable=false;this.focusAfterElement=input;
  });}
  saveInlineCategory() {return this.run(this.library,async valid=>{
    const editing=this.inlineCategory;if(!editing||editing.epoch!==this.epoch||editing.session!==this.librarySession||!editing.row.isConnected)throw libraryError('library_session_changed');
    this.focusAfterElement=editing.input;
    await this.mutation('rename_category',{identity:editing.identity,revision:editing.revision,name:this.names.normalize(editing.input.value)},valid);
    this.closeInlineCategory(false);await this.categories(this.library,null,valid);await this.items(null,valid);this.railFocus=editing.identity;this.focusAfter=this.library;
  });}
  async selectCategoryRow(row,button,event) {
    if(this.working||event?.detail>1)return;
    const selection={id:row.id,row:button,epoch:this.epoch,session:this.librarySession,view:this.view,generation:this.pageScope?.generation,pendingEdit:false};this.categorySelection=selection;let ready=false;
    await this.run(this.library,async valid=>{q(this.library,'[data-category]').value=row.id;this.railFocus=row.id;await this.items(null,valid);valid();ready=true;});
    if(this.categorySelection!==selection)return;this.categorySelection=null;this.buttons();
    if(ready&&selection.pendingEdit&&this.workspace.isConnected&&this.library.open&&selection.row.isConnected&&selection.epoch===this.epoch&&selection.session===this.librarySession&&selection.view===this.view&&selection.generation===this.pageScope?.generation)return this.openLibraryContext(button,undefined,'edit');
  }
  doubleClickCategory(row) {
    if(!libraryMenuActions('category',row.dataset.categoryId,this.savedId,this.view).length)return;
    if(this.working){if(this.categorySelection?.row===row)this.categorySelection.pendingEdit=true;return;}
    return this.openLibraryContext(row,undefined,'edit');
  }
  buildCategoryRail() {
    const root=this.library,layout=document.createElement('div'),rail=document.createElement('aside'),content=document.createElement('div');layout.className='library-browser';rail.className='category-sidebar';rail.setAttribute('aria-label','Library categories');content.className='library-content';
    const filter=q(root,'[data-category]').closest('label'),paging=q(root,'[data-category-first]').parentElement;filter.before(layout);layout.append(rail,content);
    const choices=document.createElement('div');choices.dataset.categoryRail='';choices.className='category-rail';choices.setAttribute('aria-label','Category counts');
    const utilities=document.createElement('div');utilities.className='library-utilities';filter.hidden=true;const actions=q(root,'[data-category-rename]').parentElement;actions.classList.add('library-organization-controls');utilities.append(filter,paging,actions);q(root,'[data-category-name]').closest('label').remove();
    const add=q(root,'[data-add-category]');add.textContent=UI_LABELS.AddLibraryCategory;add.title=UI_LABELS.LibraryNewCategoryDropHelp;rail.append(choices,utilities,add);
    const itemPaging=q(root,'[data-first]').parentElement,previous=document.createElement('button');previous.type='button';previous.dataset.previous='';itemPaging.insertBefore(previous,q(root,'[data-next]'));itemPaging.dataset.libraryPaging='';itemPaging.setAttribute('role','group');itemPaging.setAttribute('aria-label','Library metadata pages');for(const [selector,label,text] of [['[data-first]','First items','«'],['[data-previous]','Previous items','‹'],['[data-next]','Next items','»']]){const button=q(root,selector);button.textContent=text;button.title=label;button.setAttribute('aria-label',label);}
    q(root,'[data-item-up]').parentElement.classList.add('library-organization-controls');content.append(q(root,'[data-item-up]').parentElement,q(root,'[data-items]'),q(root,'[data-carousel]'),q(root,'[data-empty]'),itemPaging,this.graphicColors,q(root,'.library-detail'));
    this.libraryLayout=installLibraryLayout(root,layout,rail,content,{categoryTabs:true,onResize:()=>this.syncCarouselButtons()});
    const footer=q(root,'footer'),bundled=q(root,'[data-restore-bundled]'),information=document.createElement('div'),commands=document.createElement('div');information.dataset.libraryFooterInfo='';commands.dataset.libraryFooterActions='';commands.append(...footer.children);const bundledText=document.createElement('span');bundledText.textContent=bundled.textContent;bundled.innerHTML=LIBRARY_BUNDLED_ICON;bundled.append(bundledText);information.append(bundled,q(root,'[data-recovery-selection]'),q(root,'[data-error]'),q(root,'[data-status]'));footer.append(information,commands);footer.prepend(q(root,'[data-refresh-library]'));
  }
  openAddCategory(parent=this.library) {
    if(this.working||this.client.unresolved||![this.save,this.library].includes(parent)||!parent.open)return;
    this.categoryParent=parent;
    q(this.categoryCreate,'[data-category-name]').value='';this.show(this.categoryCreate);q(this.categoryCreate,'[data-category-name]').focus();
  }
  createCategory() {
    if(this.working||this.client.unresolved||!this.categoryCreate.open)return;
    return this.run(this.categoryCreate,async valid=>{this.focusAfterElement=q(this.categoryCreate,'[data-category-name]');const name=this.names.normalize(this.focusAfterElement.value);const result=await this.mutation('add_category',{name},valid);await this.finishCategoryCreation(result,valid);});
  }
  async finishCategoryCreation(result,valid) {
    const reference=result.references[0];if(!reference)throw libraryError('invalid_library_response');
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
  installLibraryDrag() {
    this.library.addEventListener('dragstart',event=>{
      this.cancelLibraryHover();this.listTypeAhead=null;
      const row=event.target.closest('[data-item],[data-category-id]');if(!row||this.working||this.client.unresolved||this.view==='deleted'||!event.dataTransfer){event.preventDefault();return;}
      const kind=row.hasAttribute('data-item')?'item':'category',id=kind==='item'?row.dataset.item:row.dataset.categoryId;
      const entry=(kind==='item'?this.pageEntries:this.categoryPage?.entries||[]).find(item=>item.id===id);
      if(!entry||id===this.savedId||!this.railReady){event.preventDefault();return;}
      this.drag={kind,id,row,revision:entry.revision,is_original:entry.is_original,trashed:Boolean(libraryTrashed(entry)),category_id:entry.category_id,scope:this.pageScope?.category_id,users_only:this.pageScope?.users_only===true,generation:kind==='item'?this.pageScope.generation:this.categoryPage.generation,epoch:this.epoch,session:this.librarySession,view:this.view};
      event.dataTransfer.clearData();event.dataTransfer.setData(DRAG_TYPE,'internal');event.dataTransfer.effectAllowed='move';
      if(kind==='category')categoryDragPreview(row,event);
    });
    const plan=event=>{
      const source=this.drag,target=event.target.closest('[data-item],[data-category-id],[data-add-category]');
      if(!source||!target||!event.dataTransfer?.types.includes(DRAG_TYPE)||this.working||this.client.unresolved||source.epoch!==this.epoch||source.session!==this.librarySession||source.view!==this.view||!this.library.open||!this.workspace.isConnected)return null;
      const box=target.getBoundingClientRect(),after=source.kind==='category'?event.clientY>box.y+box.height/2:this.view==='graphics'?event.clientX>box.x+box.width/2:event.clientY>box.y+box.height/2;
      if(target.hasAttribute('data-add-category'))return source.kind==='item'?{kind:'new',element:target}:null;
      if(target.hasAttribute('data-category-id')){const id=target.dataset.categoryId;if(!id)return null;if(source.kind==='item')return id!==source.category_id?{kind:'move',id,element:target}:null;if(id===source.id||(id===this.savedId&&after))return null;return {kind:'category',id,after,element:target};}
      const entry=this.pageEntries.find(item=>item.id===target.dataset.item);return source.kind==='item'&&source.scope&&entry?.category_id===source.scope&&entry.id!==source.id?{kind:'item',id:entry.id,revision:entry.revision,after,element:target}:null;
    };
    this.library.addEventListener('dragover',event=>{this.clearDropMark();const target=plan(event);if(!target)return;event.preventDefault();event.dataTransfer.dropEffect='move';target.element.dataset.dropPosition=['item','category'].includes(target.kind)?target.after?'after':'before':'move';});
    this.library.addEventListener('dragleave',event=>{if(!this.library.contains(event.relatedTarget))this.clearDropMark();});
    this.library.addEventListener('drop',event=>{const target=plan(event),source=this.drag;this.clearDrag();if(!target)return;event.preventDefault();event.stopPropagation();if(target.kind==='new')this.openNewCategory(source);else this.applyDrop(source,target);});
    this.library.addEventListener('dragend',()=>this.clearDrag());
    this.library.addEventListener('close',()=>this.clearDrag());
  }
  clearDropMark() {for(const row of this.library.querySelectorAll?.('[data-drop-position]')||[])delete row.dataset.dropPosition;}
  clearDrag() {this.drag=null;this.clearDropMark();}
  applyDrop(source,target) {return this.run(this.library,async valid=>{
    if(source.kind==='item'&&target.kind==='move'){
      const item=await libraryDetail(this.client,source);valid();if(item.id!==source.id||item.revision!==source.revision||libraryTrashed(item)||item.category_id!==source.category_id)throw libraryError('stale_revision');
      const action=libraryItemCommand('move',item,source.generation);await this.mutation(action.command,{...action.args,category_id:target.id},valid);
    }else{
      const category=source.kind==='item'?source.scope:null;if(source.kind==='item'&&!category)throw libraryError('invalid_order');
      const snapshot=await libraryOrder(this.client,source.kind==='category'?'page_categories':'page_items',source.kind==='category'?{}:{category_id:category,trashed:false},valid);
      if(snapshot.generation!==source.generation)throw libraryError('stale_generation');
      if(snapshot.entries.find(entry=>entry.id===source.id)?.revision!==source.revision||(target.revision&&snapshot.entries.find(entry=>entry.id===target.id)?.revision!==target.revision))throw libraryError('stale_revision');
      const identities=insertLibraryIdentity(snapshot.entries,source.id,target.id,target.after,source.kind==='category'?this.savedId:null);if(!identities)return;
      await this.mutation(source.kind==='category'?'reorder_categories':'reorder_items',{...(category?{category_id:category}:{}),identities,generation:snapshot.generation},valid);
    }
    await this.categories(this.library,null,valid);await this.items(null,valid);q(this.library,'[data-status]').textContent='';
  });}
  openNewCategory(source) {return this.run(this.library,async valid=>{
    const item=source.kind?await this.readLibraryContext(source,valid):await libraryDetail(this.client,source);valid();if(item.id!==source.id||libraryTrashed(item)||item.revision!==source.revision)throw libraryError('stale_revision');
    this.editGeneration=source.generation??this.pageScope.generation;this.editMode='new-category';this.editTarget=item;this.edit.setAttribute('aria-label',ADD_CATEGORY_TITLE);q(this.edit,'h2').textContent=ADD_CATEGORY_TITLE;q(this.edit,'[data-rename-field]').hidden=false;q(this.edit,'[data-name-label]').hidden=true;q(this.edit,'[data-submit]').textContent=UI_LABELS.AddLibraryCategory;q(this.edit,'[data-submit]').classList.add('primary');q(this.edit,'[data-move-field]').hidden=true;const input=q(this.edit,'[data-library-name]');input.value='';input.setAttribute('aria-label',UI_LABELS.CategoryName);this.show(this.edit);input.focus();
  });}
  submitEdit() {return this.run(this.edit,async valid=>{
    const action=libraryItemCommand(this.editMode,this.editTarget,this.editGeneration),args=action.args,create=this.editMode==='new-category';
    if(this.editMode==='rename'||create)args.name=this.names.normalize(q(this.edit,'[data-library-name]').value);else args.category_id=q(this.edit,'[data-category]').value;
    const result=await this.mutation(action.command,args,valid);
    if(create){await this.categories(this.library,null,valid);const category=await this.client.get(result.references[0].id,'get_category');valid();const select=q(this.library,'[data-category]');if(![...select.options].some(option=>option.value===category.id))select.insertBefore(new Option(category.name,category.id),[...select.options].find(option=>option.value===this.savedId));select.value=category.id;}
    await this.items(null,valid);this.edit.close();
  });}
  drawCategoryRail(ready=false) {
    this.closeInlineCategory(false);this.railReady=ready;const host=q(this.library,'[data-category-rail]');if(!this.categoryPage){host.replaceChildren();return;}
    // Retain row identity through selection/count refresh so the browser can
    // deliver a native double-click and restore focus to the same category.
    const retained=new Map([...host.querySelectorAll('[data-category-id]')].map(button=>[button.dataset.categoryId,button])),containers=[];
    const select=q(this.library,'[data-category]'),selected={id:select.value,name:select.selectedOptions[0]?.textContent};
    for(const row of libraryCategoryRows(this.categoryPage,selected,this.savedId,this.view==='deleted')){
      const button=retained.get(row.id)||document.createElement('button'),name=button.children[0]||document.createElement('span'),count=button.children[1]||document.createElement('span');button.type='button';button.dataset.categoryId=row.id;button.setAttribute('aria-pressed',String(row.id===selected.id));name.textContent=row.name;count.textContent=ready&&row.count!==null?row.count:'—';count.className='category-count';button.setAttribute('aria-label',row.name+(ready&&row.count!==null?' ('+row.count+')':' (count unavailable)'));if(!retained.has(row.id))button.append(name,count);button.disabled=(this.working||!ready)&&this.categorySelection?.row!==button;
      button.onclick=event=>this.selectCategoryRow(row,button,event);button.ondblclick=()=>this.doubleClickCategory(button);const container=retained.has(row.id)?button.parentElement:document.createElement('div');container.className='category-row';if(!retained.has(row.id))container.append(button);containers.push(container);
    }
    containers.forEach((container,index)=>{if(host.children[index]!==container)host.insertBefore(container,host.children[index]||null);});for(const container of [...host.children])if(!containers.includes(container))container.remove();this.libraryLayout?.syncInsets();
  }
  connect(hass) {if(this.client.hass?.connection!==hass.connection){this.reset();}this.client.connect(hass);this.openButton.disabled=this.saveButton.disabled=false;this.openButton.title=UI_LABELS.OpenLibraryTooltip;this.saveButton.title='Save the complete Playground to the permanent Library';}
  disconnect() {this.reset();this.client.disconnect();this.openButton.disabled=this.saveButton.disabled=true;}
  reset() {this.listTypeAhead=null;this.cancelLibraryHover();this.patternState=this.patternPreview=null;this.categorySelection=this.itemSelection=null;this.closeLibraryContext(false);this.closeInlineCategory(false);this.closeInlineSaved(false);this.focusAfterElement=null;this.clearDrag();this.epoch++;this.resetting=true;for(const dialog of [this.categoryCreate,this.categoryEdit,this.categoryDelete,this.purge,this.overwrite,this.edit,this.save,this.library].filter(Boolean)){if(dialog.open){dialog.suppressClose=true;dialog.close();}}this.resetting=false;this.capture=this.target=this.selected=this.categoryTarget=null;this.categoryPage=null;this.railReady=false;this.railFocus=undefined;q(this.library,'[data-category-rail]').replaceChildren();this.undo=[];}
  markNameError(dialog,code) {
    if(!['duplicate_name','duplicate_category','protected_name','invalid_library_name'].includes(code))return;
    const input=dialog===this.library?(this.inlineSaved?.input||this.inlineCategory?.input):dialog.querySelector('[data-library-name],[data-category-name]');
    if(!input)return;setFieldError(input,ERRORS[code]||ERRORS.invalid_library_name);dialog.dataset.validationError=code;this.focusAfterElement=input;
  }
  dialog(title,body,attribute) {
    if(title==='Library')title=UI_LABELS.HomeAssistantApplicationName+' library';
    else if(title==='Save board')title=UI_LABELS.SaveBoardHeading;
    const dialog=document.createElement('dialog');dialog.className='durable-library';dialog.setAttribute('aria-label',title);if(attribute)dialog.setAttribute(attribute,'');dialog.innerHTML='<h2></h2>'+body+'<p data-error class="error" role="alert"></p><p data-status role="status"></p><div class="outcome"><button data-retry-library>Retry Library</button><button data-reconcile>Check original outcome</button><button data-retry-original>Retry original action</button></div>';q(dialog,'h2').textContent=title;
    dialog.addEventListener('input',event=>{if(event.target.matches('input')){setFieldError(event.target);delete dialog.dataset.validationError;q(dialog,'[data-error]').textContent='';}});
    q(dialog,'[data-close]').onclick=()=>dialog.close();dialog.oncancel=event=>{if(this.working)event.preventDefault();};
    dialog.onclose=()=>{const suppress=dialog.suppressClose;dialog.suppressClose=false;if(dialog.open)return;this.epoch++;for(const input of dialog.querySelectorAll('input'))input.value='';q(dialog,'[data-error]').textContent=q(dialog,'[data-status]').textContent='';if(dialog===this.library){this.undo=[];this.selected=null;q(dialog,'[data-items]').replaceChildren();q(dialog,'[data-detail]').replaceChildren();}if(dialog===this.save)this.capture=null;if(dialog===this.overwrite){this.target=null;q(dialog,'[data-existing]').replaceChildren();q(dialog,'[data-existing-name]').textContent='';}if(dialog===this.edit)this.editTarget=null;if(dialog===this.purge)this.purgeTarget=null;if([this.categoryEdit,this.categoryDelete].includes(dialog)){this.categoryTarget=null;if(dialog===this.categoryDelete)q(dialog,'[data-category-summary]').textContent='';}if(suppress||this.resetting||!this.workspace.isConnected||!this.client.hass)return;const parent=dialog===this.overwrite?this.save:[this.edit,this.purge,this.categoryCreate,this.categoryEdit,this.categoryDelete].includes(dialog)?this.library:null;(parent?.open?q(parent,'[data-close]'):dialog===this.library&&this.loaded?this.workspace.input:dialog===this.library?this.openButton:this.saveButton).focus();};
    q(dialog,'[data-retry-library]').onclick=()=>this.run(dialog,async valid=>{const status=await this.client.status(true);valid();if(status.state!=='ready')throw libraryError(status.error);q(dialog,'[data-status]').textContent='Library storage admitted. Refresh or check the original outcome.';});
    q(dialog,'[data-reconcile]').onclick=()=>this.run(dialog,async valid=>{const result=await this.client.reconcile();valid();if(result.status==='pending'){q(dialog,'[data-status]').textContent='The original operation has not committed. Retry only the original action.';}else await this.confirmRecovered(dialog,result,valid);});
    q(dialog,'[data-retry-original]').onclick=()=>this.run(dialog,async valid=>{const result=await this.client.retryOriginal();valid();await this.confirmRecovered(dialog,result,valid);});
    this.workspace.shadowRoot.append(dialog);return dialog;
  }
  show(dialog) {this.listTypeAhead=null;this.cancelLibraryHover();this.closeLibraryContext(false);this.closeInlineCategory(false);this.closeInlineSaved(false);this.epoch++;q(dialog,'[data-error]').textContent=q(dialog,'[data-status]').textContent='';delete dialog.dataset.validationError;for(const input of dialog.querySelectorAll('input[aria-invalid]'))setFieldError(input);if(dialog===this.overwrite&&this.save?.open){q(this.save,'[data-error]').textContent=BOARD_LABELS.SaveMessageNameExists;this.save.dataset.validationError='duplicate-name';this.markNameError(this.save,'duplicate_name');}dialog.showModal();this.focusAfter=dialog;this.buttons();}
  async run(dialog,operation) {
    if(this.working)return;
    // Keep verified pixels steady while admission disables interaction. Controls
    // already unavailable retain their normal dimming; this is not an enablement.
    const steady=dialog===this.library?[...dialog.querySelectorAll('button,select')].filter(control=>!control.disabled):[];
    for(const control of steady)control.setAttribute('data-library-busy','');
    this.cancelLibraryHover();this.closeLibraryContext(false);this.clearDrag();this.working=true;delete dialog.dataset?.validationError;const epoch=this.epoch;const valid=()=>{if(!this.workspace.isConnected||!dialog.open||epoch!==this.epoch)throw libraryError('library_session_changed');};this.buttons();q(dialog,'[data-error]').textContent='';
    try{if(this.hoverTask){await this.hoverTask;valid();}await operation(valid);}catch(error){if(dialog.open&&epoch===this.epoch){this.markNameError(dialog,error.code);q(dialog,'[data-error]').textContent=error.code==='duplicate_name'&&(this.inlineSaved||dialog===this.edit&&this.editMode==='rename')?UI_LABELS.SaveMessageRenameCollision:ERRORS[error.code]||'Library operation not confirmed. Retry Library if storage is unavailable, then check the original outcome before saving again.';}}
    finally{this.working=false;this.buttons();for(const control of steady)control.removeAttribute('data-library-busy');const focus=this.focusAfter;this.focusAfter=null;const element=this.focusAfterElement;this.focusAfterElement=null;const railFocus=this.railFocus;this.railFocus=undefined;if(element?.isConnected&&!element.disabled&&this.workspace.isConnected){element.focus();if(element===this.inlineCategory?.input||element===this.inlineSaved?.input)element.select();}else if(focus?.open&&this.workspace.isConnected){const railButton=focus===this.library&&railFocus!==undefined?[...focus.querySelectorAll('[data-category-id]')].find(button=>button.dataset.categoryId===railFocus&&!button.disabled):null;(railButton||q(focus,[this.save,this.categoryEdit].includes(focus)||(focus===this.edit&&this.editMode==='new-category')?'[data-library-name]':focus===this.library?`[data-view="${this.view}"]`:'[data-close]')).focus();}}
  }
  validName(value) {try{this.names.normalize(value);return true;}catch{return false;}}
  syncRecoveryControls(dialog) {
    const unresolved=this.client.unresolved&&!this.client.externalPending?.();
    q(dialog,'[data-retry-library]').hidden=!unresolved&&(!!dialog.dataset?.validationError||!q(dialog,'[data-error]').textContent);
    q(dialog,'.outcome').hidden=!unresolved&&q(dialog,'[data-retry-library]').hidden;
  }
  syncCategoryPaging(dialog) {
    const first=q(dialog,'[data-category-first]'),next=q(dialog,'[data-category-next]');
    first.parentElement.hidden=!dialog.categoryCursor&&!dialog.categoryNext;
    first.disabled=this.working||this.client.unresolved||!dialog.categoryCursor;
    next.disabled=this.working||this.client.unresolved||!dialog.categoryNext;
  }
  buttons() {
    const unresolved=this.client.unresolved;
    this.openButton.disabled=this.saveButton.disabled=this.working||!this.client.hass;
    q(this.save,'[data-close]').textContent=q(this.overwrite,'[data-close]').textContent=unresolved?'Close':'cancel';q(this.save,'[data-close]').hidden=q(this.overwrite,'[data-close]').hidden=unresolved;
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryCreate,this.categoryEdit,this.categoryDelete].filter(Boolean)){for(const control of dialog.querySelectorAll('button,select'))control.disabled=this.working;for(const input of dialog.querySelectorAll('input'))input.readOnly=this.working;q(dialog,'[data-reconcile]').hidden=!unresolved||!this.client.pending;q(dialog,'[data-retry-original]').hidden=!unresolved||this.client.pending?.phase!=='prepared';if(unresolved){for(const button of dialog.querySelectorAll('[data-submit],[data-add-category],[data-delete],[data-restore],[data-purge],[data-rename],[data-move],[data-keep-category]'))button.disabled=true;}}
    const categoryId=q(this.library,'[data-category]').value,categoryLocked=this.working||unresolved||!categoryId||categoryId===this.savedId||this.view==='deleted';
    for(const action of ['rename','remove','up','down'])q(this.library,`[data-category-${action}]`).disabled=categoryLocked;
    for(const direction of ['up','down'])q(this.library,`[data-item-${direction}]`).disabled=this.working||unresolved||!categoryId||!this.selected||this.view==='deleted';
    q(this.categoryEdit,'[data-submit]').disabled=this.working||unresolved||!this.categoryTarget||!this.validName(q(this.categoryEdit,'[data-library-name]').value);
    q(this.save,'[data-submit]').disabled=this.working||unresolved||!this.validName(q(this.save,'[data-library-name]').value);
    q(this.library,'[data-add-category]').disabled=this.working||unresolved;if(this.categoryCreate)q(this.categoryCreate,'[data-submit]').disabled=this.working||unresolved||!this.validName(q(this.categoryCreate,'[data-category-name]').value);
    q(this.edit,'[data-submit]').disabled=this.working||unresolved||(['rename','new-category'].includes(this.editMode)&&!this.validName(q(this.edit,'[data-library-name]').value));
    q(this.edit,'[data-name-label]').hidden=this.editMode==='new-category';q(this.edit,'[data-submit]').textContent=this.editMode==='new-category'?SAVE_CATEGORY_ADD:this.editMode==='rename'?UI_LABELS.Save:'Apply';q(this.edit,'[data-submit]').classList.toggle('primary',['new-category','rename'].includes(this.editMode));
    for(const dialog of [this.save,this.library,this.edit])this.syncCategoryPaging(dialog);
    this.syncLibraryPaging();
    for(const button of this.library.querySelectorAll('[data-category-id]')){button.disabled=(this.working||!this.railReady)&&this.categorySelection?.row!==button;button.draggable=!this.working&&!button.disabled&&!unresolved&&this.view!=='deleted'&&Boolean(button.dataset.categoryId)&&button.dataset.categoryId!==this.savedId&&this.inlineCategory?.identity!==button.dataset.categoryId&&this.categoryPage.entries.some(entry=>entry.id===button.dataset.categoryId);}
    if(this.inlineCategory)this.inlineCategory.save.disabled=this.working||unresolved||!this.validName(this.inlineCategory.input.value);
    if(this.inlineSaved){const editing=this.inlineSaved;editing.input.readOnly=this.working||unresolved;editing.select.disabled=this.working||unresolved||editing.stale;editing.save.disabled=this.working||unresolved||editing.stale||!this.validName(editing.input.value)||!editing.select.value;q(editing.element,'[data-inline-cancel]').disabled=this.working;q(editing.element,'[data-category-first]').disabled=this.working||unresolved||editing.stale||!editing.element.categoryCursor;q(editing.element,'[data-category-next]').disabled=this.working||unresolved||editing.stale||!editing.element.categoryNext;}
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryCreate,this.categoryEdit,this.categoryDelete].filter(Boolean))this.syncRecoveryControls(dialog);
    if(this.inlineSaved)this.syncCategoryPaging(this.inlineSaved.element);
    this.syncSavedRowActions();
    this.syncDeletedRowActions();
    const graphics=this.view==='graphics';this.syncCarouselButtons();
    q(this.library,'[data-carousel-prev]').title=BOARD_LABELS.PreviousGraphics;q(this.library,'[data-carousel-next]').title=BOARD_LABELS.NextGraphics;
    q(this.library,'[data-carousel-prev]').setAttribute('aria-label',BOARD_LABELS.PreviousGraphics);q(this.library,'[data-carousel-next]').setAttribute('aria-label',BOARD_LABELS.NextGraphics);
    q(this.library,'[data-delete]').title=BOARD_LABELS.DeleteGraphicTooltip;q(this.library,'[data-load]').title=BOARD_LABELS.ApplyGraphicTooltip;
    for(const row of this.library.querySelectorAll('[data-item]')){row.disabled=(this.working&&this.itemSelection?.row!==row)||(graphics&&!this.galleryReady);row.draggable=!this.working&&!row.disabled&&!unresolved&&this.railReady&&this.view!=='deleted';}
    for(const action of ['load','delete','restore','purge','rename','move']){const button=q(this.library,`[data-${action}]`);button.hidden=this.view!=='graphics'||['restore','purge','rename','move'].includes(action)||action==='delete'&&this.selected?.is_original&&this.selected.id==='b34fa6e0-4d76-4fcb-9f82-51dad74b0001';button.disabled=this.working||!this.selected||(action!=='load'&&unresolved);}
    if(this.inlineSaved)for(const action of ['load','delete','rename','move'])q(this.library,`[data-${action}]`).disabled=true;
    if(this.recoveryInstalled){const deleted=this.view==='deleted',count=this.deletedSelection?.size||0,multiple=deleted&&count>1;
      const saved=this.view==='saved',savedCount=this.savedSelection?.size||0,savedMultiple=saved&&savedCount>1,deleteSaved=q(this.library,'[data-delete-selected]');
      deleteSaved.hidden=!savedMultiple;deleteSaved.disabled=this.working||unresolved||Boolean(this.inlineSaved);
      if(savedMultiple){for(const action of ['load','delete','rename','move'])q(this.library,`[data-${action}]`).hidden=true;for(const row of this.library.querySelectorAll('[data-item]'))row.draggable=false;}
      for(const action of ['restore','purge','load'])if(multiple)q(this.library,`[data-${action}]`).hidden=true;
      const selected=q(this.library,'[data-restore-selected]'),purge=q(this.library,'[data-purge-selected]'),status=q(this.library,'[data-recovery-selection]');selected.hidden=purge.hidden=!(multiple);selected.disabled=purge.disabled=this.working||unresolved;this.syncBundledRecoveryAction();
      status.hidden=true;status.textContent='';
      if(['restore-selected','purge-selected','delete-selected'].includes(this.purgeMode))q(this.purge,'[data-submit]').disabled=this.working||unresolved||!this.bulkCapture;
    }
    this.syncGraphicPatternControls();
    libraryTrashButtons(this.library);
    libraryTrashButtons(this.contextChoices);
    const submit=q(this.purge,'[data-submit]');submit.classList.remove('delete-button');submit.classList.toggle('primary',['restore-selected','restore'].includes(this.purgeMode));this.purge.dataset.restoreOriginal=String(['restore-selected','restore'].includes(this.purgeMode));submit.setAttribute('aria-label',submit.textContent);submit.title=submit.textContent;
    if(!['restore-selected','restore'].includes(this.purgeMode)&&!submit.textContent.startsWith('Restore')){submit.classList.add('delete-button');submit.setAttribute('data-icon-only','false');}
    trashButton(q(this.categoryDelete,'[data-submit]'),'Delete items',{iconOnly:false});
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryCreate,this.categoryEdit,this.categoryDelete])syncDialogChrome(dialog);
  }
  syncBundledRecoveryAction() {
    const snapshot=this.deletedOriginalSnapshot,button=q(this.library,'[data-restore-bundled]');
    const originals=this.client.catalog&&snapshot&&snapshot.generation===this.pageScope?.generation&&snapshot.entries.length>0;
    button.hidden=this.view!=='deleted'||!originals;
    button.disabled=this.working||this.client.unresolved||button.hidden;
  }
  syncLibraryPaging() {
    const first=q(this.library,'[data-first]'),previous=q(this.library,'[data-previous]'),next=q(this.library,'[data-next]'),host=q(this.library,'[data-library-paging]');
    // Reserve the same strip throughout a dialog session, including invalidation
    // before a page read. Cursor loss must never move the list or preview.
    host.hidden=this.view==='graphics';
    host.style.visibility=this.itemCursor||this.itemNext?'visible':'hidden';
    first.disabled=this.working||this.client.unresolved||!this.itemCursor;
    previous.hidden=this.view==='graphics';previous.disabled=this.working||this.client.unresolved||!this.itemPrevious;
    previous.title=this.client.unresolved?'Check the original outcome before changing pages.':this.working?'Wait for the current Library operation.':!this.itemPrevious?'Already on the first page.':'Previous items';
    next.disabled=this.working||this.client.unresolved||!this.itemNext;
  }
  navigateLibraryPage(direction,{selectionOffset=null}={}) {
    if(this.working||this.client.unresolved||this.drag||!this.library.open||!this.workspace.isConnected||!this.pageScope||!['graphics','saved','deleted'].includes(this.view)||![-1,1].includes(direction))return;
    if([this.save,this.overwrite,this.edit,this.purge,this.categoryCreate,this.categoryEdit,this.categoryDelete,this.contextMenu].some(dialog=>dialog?.open))return;
    if(selectionOffset!==null&&(!Number.isInteger(selectionOffset)||Math.abs(selectionOffset)>64||!['saved','deleted'].includes(this.view)))return;
    const cursor=direction<0?this.itemPrevious:this.itemNext;if(!cursor)return;
    const view=this.view,scope=this.pageScope,epoch=this.epoch,session=this.librarySession;let admittedScope=null;
    const task=this.run(this.library,async valid=>{
      const current=()=>{valid();if(this.view!==view||(q(this.library,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.items(cursor,current,0,{backwards:direction<0,expectedGeneration:scope.generation});current();
      admittedScope=this.pageScope;
      const button=q(this.library,direction<0?'[data-previous]':'[data-next]'),usable=direction<0?this.view!=='graphics'&&this.itemPrevious:this.itemNext;
      const row=q(this.library,'[data-item]'),fallback=row||q(this.library,'[data-items]');if(!row)fallback.tabIndex=-1;
      this.focusAfterElement=selectionOffset===null?(button.isConnected&&usable?button:fallback):null;
    });
    if(selectionOffset===null)return task;
    return Promise.resolve(task).then(()=>this.completeListPageSelection(selectionOffset,{view,scope,admittedScope,epoch,session}));
  }
  async jumpLibraryList(key) {
    if(this.working||this.client.unresolved||this.drag||this.inlineSaved||this.inlineCategory||!this.library.open||!this.workspace.isConnected||!this.pageScope||!['saved','deleted'].includes(this.view)||!['Home','End'].includes(key))return;
    if([this.save,this.overwrite,this.edit,this.purge,this.categoryCreate,this.categoryEdit,this.categoryDelete,this.contextMenu].some(dialog=>dialog?.open))return;
    const end=key==='End',view=this.view,scope=this.pageScope,epoch=this.epoch,session=this.librarySession;
    if(!(end?this.itemNext:this.itemPrevious))return this.selectListPageIndex(end?this.pageEntries.length-1:0);
    let admittedScope=null;
    await this.run(this.library,async valid=>{
      const current=()=>{valid();if(this.view!==view||(q(this.library,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.items(null,current,0,{backwards:end,expectedGeneration:scope.generation});current();admittedScope=this.pageScope;this.focusAfterElement=null;
    });
    return this.completeListPageSelection(end?-1:0,{view,scope,admittedScope,epoch,session});
  }
  completeListPageSelection(offset,{view,scope,admittedScope,epoch,session}) {
    if(this.working||this.client.unresolved||this.drag||!this.library.open||!this.workspace.isConnected||this.view!==view||this.epoch!==epoch||this.librarySession!==session||this.pageScope!==admittedScope||this.pageScope===scope||this.pageScope?.generation!==scope.generation||this.pageScope?.category_id!==scope.category_id)return;
    return this.selectListPageIndex(Math.max(0,Math.min(this.pageEntries.length-1,offset<0?this.pageEntries.length+offset:offset)));
  }
  selectListPageIndex(index) {
    const entry=this.pageEntries[index];if(!entry||!['saved','deleted'].includes(this.view))return;
    const row=[...this.library.querySelectorAll('[data-item]')].find(item=>item.dataset.item===entry.id);if(!row?.isConnected||row.disabled||row.hidden)return;
    return this.view==='saved'?this.selectLibraryItem(entry,row,{}):this.selectDeletedItem(entry,{});
  }
  async admitted(valid) {const status=await this.client.status();valid();if(status.state!=='ready')throw libraryError(status.error);}
  switchLibraryView(view) {
    if(!['graphics','saved','deleted'].includes(view)||this.working||this.client.unresolved||view===this.view)return;
    return this.run(this.library,async valid=>{q(this.library,'[data-status]').textContent='';this.view=view;q(this.library,'[data-category]').value='';await this.items(null,valid);});
  }
  async categories(dialog,cursor,valid) {
    const usersOnly=dialog===this.library&&this.client.catalog&&this.view==='saved';
    const page=await this.client.page('page_categories',{limit:32,cursor,...(dialog===this.library?{include_counts:true}:{}),...(usersOnly?{users_only:true}:{})});valid();dialog.categoryNext=page.next_cursor;dialog.categoryCursor=cursor;if(dialog===this.library){this.categoryPage=page;this.categoryUsersOnly=Boolean(usersOnly);}
    const select=q(dialog,'[data-category]'),previous=select.value,previousName=select.selectedOptions[0]?.textContent;const categories=[...(dialog===this.library?[{id:'',name:'All categories'}]:[]),...page.entries.filter(category=>category.id!==this.savedId)];if(previous&&previous!==this.savedId&&previousName&&!categories.some(category=>category.id===previous))categories.push({id:previous,name:previousName});categories.push({id:this.savedId,name:'Saved'});select.replaceChildren(...categories.map(category=>new Option(category.name,category.id)));select.value=categories.some(category=>category.id===previous)?previous:dialog===this.library?'':this.savedId;if(dialog===this.save)installCategoryAddOption(select,()=>this.openAddCategory(this.save));if(this.inlineSaved?.element===dialog)installCategoryAddOption(select,()=>this.openSavedCategoryCreation(this.inlineSaved));if(dialog===this.library&&dialog.dataset.libraryLoading!=='true')this.drawCategoryRail();
  }
  openSave() {if(this.working)return;this.workspace.stopPreview();this.capture={revision:this.workspace.draft.revision,message:structuredClone(this.workspace.draft.message()),load:this.workspace.loadGeneration};q(this.save,'[data-library-name]').value='';q(this.save,'[data-category]').replaceChildren(new Option('Saved',this.savedId));this.show(this.save);q(this.save,'[data-library-name]').focus();this.run(this.save,async valid=>{await this.admitted(valid);await this.categories(this.save,null,valid);});}
  checkCapture() {if(!this.capture||this.capture.revision!==this.workspace.draft.revision||this.capture.load!==this.workspace.loadGeneration)throw libraryError('library_session_changed');}
  saveDraft() {this.run(this.save,async valid=>{this.checkCapture();const name=this.names.normalize(q(this.save,'[data-library-name]').value);const review=this.client.catalog?await this.client.originalReview(name,true):null;valid();this.checkCapture();if(review){this.target={review};q(this.overwrite,'[data-existing-name]').textContent=name+' · bundled board / current replacement';q(this.overwrite,'p').textContent=review.target_id?'The previous saved replacement will remain recoverable in Deleted. Its category and position are retained.':'A saved replacement will take the bundled original’s place. The original remains recoverable in Deleted.';this.board(q(this.overwrite,'[data-existing]'),review.message);this.show(this.overwrite);q(this.overwrite,'[data-close]').focus();return;}const existing=await this.client.find(name);valid();this.checkCapture();if(existing){const category=await this.client.get(existing.category_id,'get_category');valid();this.target=existing;q(this.overwrite,'[data-existing-name]').textContent=existing.name+' · '+category.name;q(this.overwrite,'p').textContent=UI_LABELS.OverwriteRecoveryHelp;this.board(q(this.overwrite,'[data-existing]'),existing.message);this.show(this.overwrite);q(this.overwrite,'[data-close]').focus();}else{await this.mutation('create',{name,category_id:q(this.save,'[data-category]').value,message:this.capture.message},valid);this.saved();}});}
  saved() {q(this.workspace.shadowRoot,'[data-notice]').textContent='Saved to the permanent Library. Nothing was published.';this.overwrite.close();this.save.close();}
  board(element,message) {this.renderer(element,message.bits.flat(),this.metadata.display,-1,[],'Saved board preview');element.setAttribute('role','img');}
  openLibrary() {if(this.working)return;this.librarySession=(this.librarySession||0)+1;this.view='graphics';this.selected=null;this.undo=[];q(this.library,'[data-empty]').textContent='';this.itemCursor=this.itemPrevious=this.itemNext=null;this.galleryReady=false;this.loaded=false;q(this.library,'[data-category]').replaceChildren(new Option('All categories',''),new Option('Saved',this.savedId));this.show(this.library);q(this.library,'[data-view="graphics"]').focus();return this.run(this.library,async valid=>{await this.admitted(valid);await this.categories(this.library,null,valid);await this.items(null,valid);await this.selectInitialLibraryItem(valid);});}
  async selectInitialLibraryItem(valid) {
    const entry=this.pageEntries[0],scope=this.pageScope,session=this.librarySession;
    if(!entry||this.view!=='graphics'||!this.galleryReady)return;
    const [item]=await libraryThumbnails(this.client,[entry],scope,valid);valid();
    if(this.view!=='graphics'||this.pageScope!==scope||this.librarySession!==session)throw libraryError('library_session_changed');
    this.selected=item;
    for(const button of this.library.querySelectorAll('[data-item]'))button.setAttribute('aria-pressed',String(button.dataset.item===item.id));
    this.board(q(this.library,'[data-detail]'),item.message);this.drawGraphicColors();
  }
  async items(cursor,valid,preferredOffset=0,{backwards=false,expectedGeneration=null}={}) {
    this.library.dataset.libraryLoading='true';this.library.setAttribute('aria-busy','true');
    try {
      await this.readItems(cursor,valid,preferredOffset,{backwards,expectedGeneration});valid();
      this.library.dataset.libraryLoading='false';this.libraryLayout?.view(this.view);
    } catch(error) {
      this.pageEntries=[];this.pageScope=null;this.galleryReady=false;this.clearSelection();q(this.library,'[data-items]').replaceChildren();q(this.library,'[data-empty]').textContent='Library could not be refreshed. Try Refresh.';
      throw error;
    } finally {this.library.dataset.libraryLoading='false';this.library.removeAttribute('aria-busy');}
  }
  async readItems(cursor,valid,preferredOffset=0,{backwards=false,expectedGeneration=null}={}) {
    this.deletedOriginalSnapshot=null;
    this.syncBundledRecoveryAction();
    this.listTypeAhead=null;this.cancelLibraryHover();q(this.library,'[data-empty]').textContent='';
    this.focusAfter=this.library;
    // Invalidate old targets before awaiting a new page, including failed reads.
    this.pageEntries=[];this.pageScope=null;this.itemCursor=this.itemPrevious=this.itemNext=null;this.galleryOffset=0;this.galleryReady=false;this.selected=null;this.savedSelection=new Set();this.deletedSelection=new Set();this.savedAnchor=this.deletedAnchor=null;this.syncLibraryPaging();
    const select=q(this.library,'[data-category]'),usersOnly=this.client.catalog===true&&this.view==='saved',scope={trashed:this.view==='deleted',category_id:select.value||null,...(usersOnly?{users_only:true}:{}),...(['saved','deleted'].includes(this.view)?{recent:true}:{})};
    const page=await this.client.page('page_items',{limit:32,cursor,...scope,...(backwards?{backwards:true}:{}),...(['saved','deleted'].includes(this.view)?{include_details:true}:{})});valid();if(expectedGeneration!==null&&page.generation!==expectedGeneration)throw libraryError('stale_page');if(this.categoryPage?.generation!==page.generation||Boolean(this.categoryUsersOnly)!==usersOnly)await this.categories(this.library,null,valid);if(this.categoryPage.generation!==page.generation||Boolean(this.categoryUsersOnly)!==usersOnly)throw libraryError('stale_page');
    // A page/category can contain only user saves while other categories contain
    // hidden originals. Use the bounded global metadata query, never scan payloads.
    const originals=this.view==='deleted'&&this.client.catalog?await this.client.deletedOriginals():null;valid();
    if(originals&&originals.generation!==page.generation)throw libraryError('stale_page');
    this.deletedOriginalSnapshot=originals;this.itemPrevious=page.previous_cursor??null;this.itemCursor=page.previous_cursor===undefined?(cursor??null):page.previous_cursor;this.itemNext=page.next_cursor;this.pageEntries=page.entries;this.pageScope={...scope,generation:page.generation};
    this.galleryOffset=Math.min(preferredOffset,Math.max(0,Math.floor((page.entries.length-1)/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS));
    for(const tab of this.library.querySelectorAll('[data-view]'))tab.setAttribute('aria-pressed',String(tab.dataset.view===this.view));
    await this.drawItems(valid);this.drawCategoryRail(true);q(this.library,'[data-empty]').textContent=page.entries.length?'':this.view==='graphics'?BOARD_LABELS.NoGraphicsAvailable:LIBRARY_EMPTY_TEXT[this.view];this.focusAfter=this.library;
  }
  clearSelection() {this.closeInlineSaved(false);this.savedSelection=new Set();this.savedAnchor=null;this.deletedSelection=new Set();this.deletedAnchor=null;this.selected=null;this.drawGraphicColors();for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed','false');if(this.view==='graphics')this.board(q(this.library,'[data-detail]'),blankLibraryMessage());else q(this.library,'[data-detail]').replaceChildren();}
  itemButton(item) {
    const button=document.createElement('button');button.textContent=libraryDisplayName(item);button.setAttribute('aria-label',libraryDisplayName(item));if(!['saved','deleted'].includes(this.view))button.title=libraryDisplayName(item);button.setAttribute('aria-pressed','false');button.dataset.item=item.id;
    if(['saved','deleted'].includes(this.view))button.setAttribute('aria-keyshortcuts','ArrowUp ArrowDown Home End PageUp PageDown Space Control+Space Shift+ArrowUp Shift+ArrowDown Shift+Home Shift+End');
    button.onclick=event=>{this.listTypeAhead=null;return this.view==='deleted'?this.selectDeletedItem(item,event):this.selectLibraryItem(item,button,event);};button.ondblclick=()=>this.doubleClickSaved(button);
    if(['saved','deleted'].includes(this.view)){button.onpointerenter=event=>{if(event.pointerType!=='touch')this.scheduleLibraryHover(button);};button.onfocus=()=>this.scheduleLibraryHover(button);button.onpointerleave=()=>this.cancelLibraryHover();button.onblur=()=>this.cancelLibraryHover();}
    return button;
  }
  installLibraryHover() {
    const host=document.createElement('div');host.dataset.libraryHover='';host.className='library-hover';host.hidden=true;host.setAttribute('role','tooltip');const title=document.createElement('div'),board=document.createElement('div');board.className='board';host.append(title,board);this.library.append(host);this.hoverHost=host;this.hoverTitle=title;this.hoverBoard=board;
    const style=document.createElement('style');style.textContent='.library-hover{position:fixed;z-index:10;pointer-events:none;width:330px;max-width:calc(100vw - 32px);padding:8px;background:var(--card-background-color);border:1px solid var(--vh-text-accent);border-radius:6px;box-shadow:0 4px 12px #0006}.library-hover[hidden]{display:none}.library-hover .board{width:100%;margin-top:6px}.library-hover .cell{font-size:8px}';this.workspace.shadowRoot.append(style);
    this.library.addEventListener('scroll',()=>this.cancelLibraryHover(),true);this.library.addEventListener('close',()=>{this.listTypeAhead=null;this.cancelLibraryHover();});this.library.addEventListener('pointerdown',()=>{this.listTypeAhead=null;this.cancelLibraryHover();},true);
  }
  scheduleLibraryHover(row) {this.cancelLibraryHover();const schedule={};this.hoverSchedule=schedule;schedule.timer=setTimeout(()=>{if(this.hoverSchedule!==schedule)return;this.hoverSchedule=null;this.requestLibraryHover(row);},400);}
  cancelLibraryHover() {if(this.hoverSchedule){clearTimeout(this.hoverSchedule.timer);this.hoverSchedule=null;}this.hoverViewport?.removeEventListener?.('resize',this.hoverResize);this.hoverViewport=null;this.hoverResize=null;this.hoverOwner=null;if(this.hoverHost){this.hoverHost.hidden=true;this.hoverBoard.replaceChildren();}}
  requestLibraryHover(row) {
    const group=row.closest?.('[data-saved-row],[data-deleted-row]');
    if(group?.querySelector('.library-inline-board-preview')){this.cancelLibraryHover();return;}
    if(this.working||this.client.unresolved||this.client.busy||this.hoverTask||this.drag||this.inlineSaved||this.inlineCategory||!this.library.open||!this.workspace.isConnected||!['saved','deleted'].includes(this.view)||!row.isConnected||row.disabled||!this.library.contains(row))return;
    if([this.save,this.overwrite,this.edit,this.purge,this.categoryEdit,this.categoryDelete,this.contextMenu].some(dialog=>dialog?.open))return;
    const entry=this.pageEntries.find(item=>item.id===row.dataset.item);if(!entry)return;
    this.cancelLibraryHover();const owner={row,epoch:this.epoch,session:this.librarySession,view:this.view,scope:this.pageScope,entry};this.hoverOwner=owner;
    const valid=()=>this.hoverOwner===owner&&this.workspace.isConnected&&this.library.open&&row.isConnected&&!this.working&&!this.client.unresolved&&!this.drag&&owner.epoch===this.epoch&&owner.session===this.librarySession&&owner.view===this.view&&owner.scope===this.pageScope;
    const task=(async()=>{try{const item=await libraryDetail(this.client,entry);if(!valid())return;
      if(item.id!==entry.id||item.revision!==entry.revision||Boolean(item.is_original)!==Boolean(entry.is_original)||Boolean(libraryTrashed(item))!==Boolean(owner.scope.trashed)||item.category_id!==entry.category_id||(item.is_original&&item.purged))return;
      const page=await this.client.page('page_items',{category_id:owner.scope.category_id,trashed:owner.scope.trashed,limit:1,...(owner.scope.users_only?{users_only:true}:{})});if(!valid()||page.generation!==owner.scope.generation)return;
      if(group?.querySelector('.library-inline-board-preview'))return;
      this.hoverTitle.replaceChildren(authorBadge(item.author));const created=document.createElement('span');created.textContent=item.is_original===true?'installed':item.captured_utc?new Intl.DateTimeFormat(undefined,{month:'long',day:'numeric',year:'numeric'}).format(new Date(item.captured_utc)):'';this.hoverTitle.append(created);this.hoverTitle.hidden=false;this.hoverHost.setAttribute('aria-label',item.name);this.board(this.hoverBoard,item.message);this.hoverHost.hidden=false;const box=row.getBoundingClientRect(),viewport=this.workspace.ownerDocument.defaultView,anchor=group?.getBoundingClientRect()||box,position=rowHoverPosition({left:box.left,top:anchor.top,bottom:anchor.bottom},this.hoverHost.getBoundingClientRect(),{width:viewport.innerWidth,height:viewport.innerHeight});if(!position){this.cancelLibraryHover();return;}this.hoverHost.style.left=position.left+'px';this.hoverHost.style.top=position.top+'px';this.hoverViewport=viewport;this.hoverResize=()=>this.cancelLibraryHover();viewport.addEventListener?.('resize',this.hoverResize);
    }catch{/* A preview read never changes selection or operation outcome. */}finally{if(this.hoverTask===task)this.hoverTask=null;}})();this.hoverTask=task;return task;
  }
  savedRowTarget(row) {
    if(this.working||this.client.unresolved||this.inlineSaved||this.view!=='saved'||(this.savedSelection?.size||0)>1||!this.library.contains(row)||!row.isConnected)return null;
    const entry=this.pageEntries.find(item=>item.id===row.dataset.item);if(!entry||entry.is_original===true)return null;
    return Object.freeze({...entry,kind:'item',row,generation:this.pageScope.generation,scope:this.pageScope.category_id,users_only:this.pageScope.users_only===true,epoch:this.epoch,session:this.librarySession,view:this.view});
  }
  activateSavedRow(row,action) {
    const target=this.savedRowTarget(row);if(!target)return;
    if(action==='edit')return this.beginSavedEdit(row);
    if(action==='delete')return this.changeItem('delete',target);
    if(action==='load')return this.loadSelected(target);
  }
  savedBoardRow(item,button) {
    const row=document.createElement('div');row.className='saved-board-row';row.dataset.savedRow=item.id;
    const name=document.createElement('span'),time=document.createElement('time'),category=document.createElement('span');name.className='saved-board-name';name.textContent=item.name;time.dataset.savedCaptured='';time.id='library-saved-time-'+item.id;time.dateTime=item.captured_utc;time.textContent=libraryCapturedLabel(item.captured_utc);time.title=item.captured_utc;category.className='saved-board-category';category.dataset.savedCategory='';category.id='library-saved-category-'+item.id;category.textContent=item.category_name;
    button.className=(button.className||'')+' saved-author-metadata';button.replaceChildren(authorBadge(item.author),name,time);button.setAttribute('aria-describedby',time.id+' '+category.id);
    const actions=document.createElement('div');actions.className='saved-board-actions';actions.dataset.savedActions='';actions.setAttribute('role','group');actions.setAttribute('aria-label',item.name+' actions');
    for(const [action,label,path] of [['edit',UI_LABELS.LibraryCategoryEdit,'M4 16l-1 5 5-1L21 7l-5-5zM14 4l6 6'],['delete',BOARD_LABELS.DeleteTitleCase,'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7'],['load',UI_LABELS.UseInPlayground,null]]){
      const control=document.createElement('button');control.type='button';control.dataset.savedAction=action;control.title=action==='load'?UI_LABELS.LoadSavedMessageTooltip:action==='delete'?BOARD_LABELS.DeleteSavedMessages:label;control.setAttribute('aria-description',control.title);control.setAttribute('aria-label',label+' — '+item.name);
      if(path){control.className='saved-icon';control.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+path+'"/></svg>';}else{control.className='primary';control.textContent=label;}
      control.onclick=event=>{event.stopPropagation();return this.activateSavedRow(button,action);};control.ondblclick=event=>event.stopPropagation();actions.append(control);
    }
    const selection=document.createElement('div');selection.className='saved-row-selection';selection.append(button,category);row.append(selection,actions);row.onclick=event=>{if(this.inlineSaved||event.target.closest('button,input,select,a'))return;button.onclick?.(event);};return row;
  }
  syncSavedRowActions() {
    this.syncInlineLibraryPreview();
    const multiple=(this.savedSelection?.size||0)>1;
    for(const group of this.library.querySelectorAll('[data-saved-actions]')){group.hidden=this.view!=='saved'||multiple||Boolean(this.inlineSaved);for(const control of group.querySelectorAll('button'))control.disabled=this.working||this.client.unresolved||multiple||Boolean(this.inlineSaved);}
  }
  deletedRowTarget(row) {
    if(this.working||this.client.unresolved||this.view!=='deleted'||(this.deletedSelection?.size||0)>1||!row.isConnected||!this.library.contains(row))return null;
    const entry=this.pageEntries.find(value=>value.id===row.dataset.item);if(!entry)return null;
    return Object.freeze({...entry,kind:'item',row,trashed:true,generation:this.pageScope.generation,scope:this.pageScope.category_id,users_only:false,epoch:this.epoch,session:this.librarySession,view:this.view});
  }
  activateDeletedRow(row,command) {
    const target=this.deletedRowTarget(row);if(!target||!['restore','purge'].includes(command))return;
    return this.run(this.library,async valid=>{
      const item=await this.readLibraryContext(target,valid);
      if(command==='purge'||await this.hasRestoreConflict([item],target.generation,valid)){this.showItemConfirmation(command,item,target.generation);return;}
      const action=libraryItemCommand('restore',item,target.generation);this.deletedActionCapture=Object.freeze({id:item.id,name:item.name,is_original:item.is_original===true,command:action.command});
      const result=await this.mutation(action.command,action.args,valid);
      await this.finishDeletedAction(this.deletedActionCapture,result,valid);this.deletedActionCapture=null;
    });
  }
  deletedBoardRow(item,button) {
    const row=document.createElement('div');row.className='saved-board-row deleted-board-row';row.dataset.deletedRow=item.id;
    const name=document.createElement('span'),type=document.createElement('span'),category=document.createElement('span');name.className='saved-board-name';name.textContent=libraryDisplayName(item);type.className='saved-board-time deleted-board-type';type.dataset.deletedType='';type.id='library-deleted-type-'+item.id;type.textContent=item.deleted_utc?'deleted: '+libraryCapturedLabel(item.deleted_utc):'';category.className='saved-board-category';category.textContent=item.category_name;button.className=(button.className||'')+' saved-author-metadata';button.replaceChildren(authorBadge(item.author),name,type);button.setAttribute('aria-describedby',type.id);
    const actions=document.createElement('div');actions.className='saved-board-actions';actions.dataset.deletedActions='';actions.setAttribute('role','group');actions.setAttribute('aria-label',item.name+' recovery actions');
    for(const [command,label] of [['purge',BOARD_LABELS.PermanentlyDeleteItem],['restore',UI_LABELS.RestoreMessage]]){const control=document.createElement('button');control.type='button';control.dataset.deletedAction=command;control.title=label;control.setAttribute('aria-label',label+' — '+item.name);if(command==='purge'){control.className='saved-icon';control.innerHTML=LIBRARY_TRASH_ICON;}else control.textContent=label;control.onclick=event=>{event.stopPropagation();return this.activateDeletedRow(button,command);};control.ondblclick=event=>event.stopPropagation();actions.append(control);}
    const origin=document.createElement('span');origin.className='deleted-board-origin';if(item.is_original===true){origin.append(bundledMark({label:true}));actions.prepend(origin);}const selection=document.createElement('div');selection.className='saved-row-selection deleted-row-selection';selection.append(button,category);row.append(selection,actions);row.onclick=event=>{if(event.target.closest('button,input,select,a'))return;button.onclick?.(event);};return row;
  }
  syncDeletedRowActions() {
    this.syncInlineLibraryPreview();
    const multiple=(this.deletedSelection?.size||0)>1;
    for(const group of this.library.querySelectorAll('[data-deleted-actions]')){group.hidden=this.view!=='deleted'||multiple;for(const control of group.querySelectorAll('button'))control.disabled=this.working||this.client.unresolved||multiple;}
  }
  async selectLibraryItem(item,row,event) {
    if(this.working||event?.detail>1)return;
    const saved=this.view==='saved',batch=saved?libraryDeletedSelection(this.pageEntries,this.savedSelection||[],item.id,{toggle:event?.ctrlKey||event?.metaKey,range:event?.shiftKey,anchor:event?.selectionAnchor??this.savedAnchor}):null;
    const selection={row,epoch:this.epoch,session:this.librarySession,view:this.view,generation:this.pageScope?.generation,pendingEdit:false};this.itemSelection=selection;let ready=false;
    await this.run(this.library,async valid=>{this.clearSelection();const detail=await libraryDetail(this.client,item);valid();if(detail.id!==item.id||detail.revision!==item.revision||libraryTrashed(detail)||Boolean(detail.is_original)!==Boolean(item.is_original)||(saved&&detail.is_original===true))throw libraryError('stale_revision');
      if(saved){const page=await this.client.page('page_items',{category_id:this.pageScope.category_id,trashed:false,...(this.client.catalog?{users_only:true}:{}),limit:1});valid();if(page.generation!==selection.generation)throw libraryError('stale_generation');this.savedSelection=new Set(batch.identities);this.savedAnchor=batch.anchor;}
      this.selected=!saved||batch.identities.length===1&&batch.identities.includes(detail.id)?detail:null;
      if(saved&&batch.identities.length===1&&!this.selected){const remaining=this.pageEntries.find(entry=>entry.id===batch.identities[0]),point=await libraryDetail(this.client,remaining);valid();if(point.revision!==remaining.revision||point.is_original===true||libraryTrashed(point))throw libraryError('stale_revision');this.selected=point;}
      for(const button of this.library.querySelectorAll('[data-item]'))button.setAttribute('aria-pressed',String(saved?this.savedSelection.has(button.dataset.item):button.dataset.item===item.id));if(this.selected)this.board(q(this.library,'[data-detail]'),this.selected.message);if(saved)this.focusAfterElement=row;this.drawGraphicColors();ready=true;});
    if(this.itemSelection!==selection)return;this.itemSelection=null;this.buttons();
    if(ready&&this.workspace.isConnected&&this.library.open&&row.isConnected&&selection.epoch===this.epoch&&selection.session===this.librarySession&&selection.view===this.view&&selection.generation===this.pageScope?.generation){
      if(selection.pendingLoad&&this.view==='graphics')return this.doubleClickCarousel(row);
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
    if(this.inlineBoardPreview?.owner===item&&this.inlineBoardPreview.host===host)return;
    this.clearInlineLibraryPreview();const element=document.createElement('div');element.className='board library-inline-board-preview';element.dataset.inlineBoardPreview='';
    this.board(element,item.message);if(item.is_original===true)element.append(bundledMark());appendAuthorPreview(element,item,{date:item.captured_utc});element.ondblclick=event=>{event.stopPropagation();return this.doubleClickBoardPreview(item);};host.append(element);this.inlineBoardPreview={element,host,owner:item};
  }
  loadSelected(expected=null) {
    if(this.working||(!expected&&!this.selected))return;
    const selected=expected||this.selected,scope=this.pageScope,pattern=this.patternPreview?.owner===selected?this.patternPreview.snapshot:null,variant=!pattern&&selected.is_original===true&&selected.colors?.includes(selected.color);
    return this.run(this.library,async valid=>{
      // Revalidate the selected frozen variant, not the original default board.
      const item=expected?await this.readLibraryContext(expected,valid):variant?await this.client.variant(selected.id,selected.color):await libraryDetail(this.client,selected);valid();
      if((!expected&&this.selected!==selected)||item.id!==selected.id||libraryTrashed(item)||item.revision!==selected.revision||item.category_id!==selected.category_id||Boolean(item.is_original)!==Boolean(selected.is_original)||(selected.is_original&&(item.replacement_id!==selected.replacement_id||(variant&&item.color!==selected.color))))throw libraryError('stale_revision');
      if(pattern&&(item.color_pattern!==true||JSON.stringify(item.colors)!==JSON.stringify(PATTERN_COLORS)))throw libraryError('stale_revision');
      if(selected.is_original){const page=await this.client.page('page_items',{category_id:scope.category_id,trashed:false,limit:1});valid();if(page.generation!==scope.generation)throw libraryError('stale_generation');if(this.selected!==selected)throw libraryError('stale_revision');}
      const message=pattern?createColorPattern(pattern):item.message;
      this.workspace.edit(()=>this.workspace.draft.load(message,this.workspace.values));this.loaded=true;this.library.close();
    });
  }
  installBulkRecovery() {
    this.recoveryInstalled=true;
    q(this.library,'footer').insertAdjacentHTML('afterbegin','<button data-delete-selected hidden></button><button data-restore-bundled hidden></button><button data-purge-selected hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg></button><button data-restore-selected hidden></button>');
    q(this.library,'[data-delete-selected]').textContent=BOARD_LABELS.DeleteTitleCase;q(this.library,'[data-delete-selected]').onclick=()=>this.openSavedDeletion();
    q(this.library,'[data-restore-bundled]').textContent=UI_LABELS.RestoreAllBundled;q(this.library,'[data-restore-selected]').textContent=UI_LABELS.RestoreSelectedDeletedItems;
    q(this.library,'[data-restore-bundled]').onclick=()=>this.openBulkRecovery(true);q(this.library,'[data-restore-selected]').onclick=()=>this.openBulkRecovery(false);
    const purge=q(this.library,'[data-purge-selected]');purge.title=BOARD_LABELS.DeleteManageItems;purge.setAttribute('aria-label',purge.title);purge.onclick=()=>this.openBulkPurge();
    q(this.library,'[data-items]').insertAdjacentHTML('beforebegin','<p data-recovery-selection hidden role="status"></p><p id="library-selection-help" class="sr-only">Ctrl-click toggles; Shift-click selects a range. Arrows/Home/End/Page Up/Down navigate; type a name to jump on this page; Shift extends; Ctrl moves focus only; Ctrl+Space toggles. Changing page, category or tab clears the selection.</p>');
    q(this.library,'[data-items]').setAttribute('aria-describedby','library-selection-help');
    q(this.purge,'p').insertAdjacentHTML('afterend','<ul data-recovery-items></ul>');
    this.library.addEventListener('close',()=>{if(!this.library.open){this.savedSelection=new Set();this.savedAnchor=null;this.deletedSelection=new Set();this.deletedAnchor=null;}});
    this.purge.addEventListener('close',()=>{if(!this.purge.open){this.bulkCapture=null;q(this.purge,'[data-recovery-items]').replaceChildren();}});
  }
  selectDeletedItem(entry,event={}) {
    if(this.working||this.client.unresolved||this.view!=='deleted')return;
    const entries=this.pageEntries;
    const selection=libraryDeletedSelection(entries,this.deletedSelection||[],entry.id,{toggle:event.ctrlKey||event.metaKey,range:event.shiftKey,anchor:event.selectionAnchor??this.deletedAnchor});
    return this.run(this.library,async valid=>{
      const detail=await libraryDetail(this.client,entry);valid();if(detail.id!==entry.id||detail.revision!==entry.revision||!libraryTrashed(detail)||Boolean(detail.is_original)!==Boolean(entry.is_original))throw libraryError('stale_revision');
      const page=await this.client.page('page_items',{category_id:this.pageScope.category_id,trashed:true,limit:1});valid();if(page.generation!==this.pageScope.generation)throw libraryError('stale_generation');
      this.deletedSelection=new Set(selection.identities);this.deletedAnchor=selection.anchor;this.selected=this.deletedSelection.has(detail.id)?detail:null;
      if(selection.identities.length===1&&!this.selected){const remaining=this.pageEntries.find(item=>item.id===selection.identities[0]);if(remaining){const point=await libraryDetail(this.client,remaining);valid();if(point.id!==remaining.id||point.revision!==remaining.revision||!libraryTrashed(point)||Boolean(point.is_original)!==Boolean(remaining.is_original))throw libraryError('stale_revision');this.selected=point;}}
      for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed',String(this.deletedSelection.has(row.dataset.item)));
      if(this.selected)this.board(q(this.library,'[data-detail]'),detail.message);else q(this.library,'[data-detail]').replaceChildren();
      this.focusAfterElement=[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===entry.id);
    });
  }
  openBulkRecovery(bundled=false) {return this.openBulkDeleted(bundled,false);}
  async hasRestoreConflict(entries,generation,valid) {
    for(const entry of entries){if(entry.is_original!==true)continue;const review=await this.client.originalReview(entry.id);valid();if(review.generation!==generation||(entry.revision!==undefined&&review.overlay_revision!==entry.revision))throw libraryError('stale_generation');if(review.target_id!==null)return true;}return false;
  }
  openSavedDeletion() {
    if(this.working||this.client.unresolved||this.view!=='saved'||this.inlineSaved)return;
    return this.run(this.library,async valid=>{
      const entries=this.pageEntries.filter(entry=>this.savedSelection?.has(entry.id)),generation=this.pageScope?.generation;
      if(!entries.length||entries.length!==this.savedSelection.size||entries.length>LIBRARY_RECOVERY_LIMIT||entries.some(entry=>entry.is_original===true)||new Set(entries.map(entry=>entry.id)).size!==entries.length)throw libraryError('invalid_saved_selection');
      const page=await this.client.page('page_items',{category_id:this.pageScope.category_id,trashed:false,...(this.client.catalog?{users_only:true}:{}),limit:1});valid();if(page.generation!==generation)throw libraryError('stale_generation');
      this.bulkCapture=Object.freeze({command:'delete_selected',generation,entries:Object.freeze(entries.map(entry=>Object.freeze({id:entry.id,name:entry.name,is_original:false})))});
      this.purgeMode='delete-selected';this.purge.setAttribute('aria-label',BOARD_LABELS.DeleteSavedMessagesConfirmationTitle);q(this.purge,'h2').textContent=BOARD_LABELS.DeleteSavedMessagesConfirmationTitle;q(this.purge,'[data-submit]').textContent=BOARD_LABELS.DeleteTitleCase;
      q(this.purge,'p').textContent=savedBoardDeletePrompt(entries.length);
      q(this.purge,'[data-recovery-items]').replaceChildren(...entries.map(entry=>{const row=document.createElement('li');row.textContent=entry.name;return row;}));this.show(this.purge);q(this.purge,'[data-close]').focus();
    });
  }
  deleteBulkSelection() {
    if(this.bulkCapture?.command!=='delete_selected'||this.client.unresolved)return;
    const capture=this.bulkCapture;
    return this.run(this.purge,async valid=>{const result=await this.mutation('delete_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid);this.bulkCapture=null;await this.finishBulkDeletion(result,valid);this.purge.close();});
  }
  async finishBulkDeletion(result,valid) {
    q(this.library,'[data-status]').textContent=`Moved ${result.affected} saved boards to Deleted. Recover them there; nothing was published.`;
    this.clearSelection();
    try{await this.categories(this.library,null,valid);await this.items(null,valid);const list=q(this.library,'[data-items]');list.tabIndex=-1;this.focusAfterElement=list;}
    catch{valid();q(this.library,'[data-error]').textContent='Deletion committed, but the display refresh could not finish. Refresh Library; do not repeat the deletion.';}
  }
  openBulkPurge() {return this.openBulkDeleted(false,true);}
  openBulkDeleted(bundled,permanent) {
    if(this.working||this.client.unresolved||this.view!=='deleted')return;
    return this.run(this.library,async valid=>{
      let entries,generation;const invalid=permanent?'invalid_deleted_selection':'invalid_recovery_selection';
      if(bundled){const snapshot=await this.client.deletedOriginals();valid();entries=snapshot.entries;generation=snapshot.generation;}
      else{entries=this.pageEntries.filter(entry=>this.deletedSelection?.has(entry.id));if(entries.length!==(this.deletedSelection?.size||0))throw libraryError(invalid);generation=this.pageScope.generation;const page=await this.client.page('page_items',{category_id:this.pageScope.category_id,trashed:true,limit:1});valid();if(page.generation!==generation)throw libraryError('stale_generation');}
      if(!entries.length){if(!bundled)throw libraryError(invalid);q(this.library,'[data-status]').textContent='No deleted bundled boards to restore.';return;}
      if(entries.length>LIBRARY_RECOVERY_LIMIT||new Set(entries.map(entry=>entry.id)).size!==entries.length)throw libraryError(invalid);
      this.bulkCapture=Object.freeze({command:permanent?'purge_selected':'restore_selected',generation,entries:Object.freeze(entries.map(entry=>Object.freeze({id:entry.id,name:entry.name,is_original:entry.is_original===true})))});
      if(!permanent&&!await this.hasRestoreConflict(entries,generation,valid)){const capture=this.bulkCapture,result=await this.mutation('restore_selected',{identities:capture.entries.map(entry=>entry.id),generation},valid);this.bulkCapture=null;await this.finishBulkRecovery(result,valid,capture);return;}
      this.purgeMode='restore-selected';this.purge.setAttribute('aria-label',BOARD_LABELS.RestoreSelectedBoardsHeading);q(this.purge,'h2').textContent=BOARD_LABELS.RestoreSelectedBoardsHeading;q(this.purge,'[data-submit]').textContent=UI_LABELS.RestoreSelectedDeletedItems;
      q(this.purge,'p').textContent=BOARD_LABELS.RestoreSelectedBoardsHelp;
      if(permanent){this.purgeMode='purge-selected';this.purge.setAttribute('aria-label',BOARD_LABELS.DeleteManageItemsConfirmationTitle);q(this.purge,'h2').textContent=BOARD_LABELS.DeleteManageItemsConfirmationTitle;q(this.purge,'[data-submit]').textContent=BOARD_LABELS.DeleteTitleCase;
        q(this.purge,'p').textContent=permanentBoardDeletePrompt(entries.length);}
      q(this.purge,'[data-recovery-items]').replaceChildren(...entries.map(entry=>{const row=document.createElement('li');row.textContent=entry.name+(permanent?'':entry.is_original?' · bundled original':' · saved board');return row;}));
      this.show(this.purge);q(this.purge,'[data-close]').focus();
    });
  }
  restoreBulkSelection() {
    if(!this.bulkCapture||this.bulkCapture.command==='purge_selected'||this.client.unresolved)return;
    const capture=this.bulkCapture;
    return this.run(this.purge,async valid=>{
      const result=await this.mutation('restore_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid);
      this.bulkCapture=null;
      await this.finishBulkRecovery(result,valid,capture);this.purge.close();
    });
  }
  async finishBulkRecovery(result,valid,capture=null) {
    q(this.library,'[data-status]').textContent='';
    try{await this.categories(this.library,null,valid);await this.items(null,valid);}
    catch{valid();q(this.library,'[data-error]').textContent='Restore committed, but the display refresh could not finish. Refresh Library; do not repeat the restore.';}
  }
  purgeBulkSelection() {
    if(this.bulkCapture?.command!=='purge_selected'||this.client.unresolved)return;
    const capture=this.bulkCapture;
    return this.run(this.purge,async valid=>{
      const result=await this.mutation('purge_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid);
      this.bulkCapture=null;await this.finishBulkPurge(result,valid,capture);this.purge.close();
    });
  }
  async finishBulkPurge(result,valid,capture=null) {
    if(capture){const purged=new Set(capture.entries.map(entry=>entry.id));this.undo=(this.undo||[]).filter(entry=>!purged.has(entry.id));}
    q(this.library,'[data-status]').textContent=`Permanently deleted ${result.affected} boards. Nothing was published.`;
    try{await this.categories(this.library,null,valid);await this.items(null,valid);}
    catch{valid();q(this.library,'[data-error]').textContent='Deletion committed, but the display refresh could not finish. Refresh Library; do not repeat the deletion.';}
  }
  installGraphicColors() {
    const host=document.createElement('div');host.className='graphic-colors';host.style.visibility='hidden';
    q(this.library,'.library-detail').before(host);this.graphicColors=host;
    const style=document.createElement('style');style.textContent='.graphic-color-options{display:flex;gap:18px;align-items:center;padding:8px;border:1px solid var(--divider-color);border-radius:6px}.graphic-color-options label{display:flex;gap:6px;align-items:center;margin:0;min-height:30px}.graphic-color-options input[type="radio"]{width:16px;height:16px;min-height:16px;padding:0;accent-color:var(--vh-text-accent)}.graphic-swatches{display:flex;gap:4px}.graphic-color-options button{position:relative;padding:4px;min-width:30px;min-height:32px}.graphic-color-options .cell{display:block;width:16px;height:24px}.graphic-density-label{display:block;margin-top:12px}.graphic-colors input[type="range"]{box-sizing:border-box;min-height:30px;padding:0;width:100%;accent-color:var(--vh-text-accent)}.graphic-color-tooltip{display:none;position:absolute;bottom:100%;left:50%;transform:translateX(-50%);z-index:2;background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:6px;padding:10px}.graphic-color-tooltip .cell{width:32px;height:48px;margin:0 auto 6px}.graphic-color-options button:hover .graphic-color-tooltip,.graphic-color-options button:focus-visible .graphic-color-tooltip{display:block}';this.workspace.shadowRoot.append(style);
    this.library.addEventListener('close',()=>{if(!this.library.open){this.patternPreview=null;host.style.visibility='hidden';this.syncGraphicPatternControls();}});
  }
  isGraphicPattern() {return this.view==='graphics'&&this.selected?.is_original===true&&this.selected.color_pattern===true&&!libraryTrashed(this.selected);}
  ensureGraphicPatternControls() {
    if(this.patternControls)return;
    const label=document.createElement('div');label.className='field-label';label.textContent=UI_LABELS.GraphicColorMode;const options=document.createElement('div');options.className='graphic-color-options';options.setAttribute('role','group');options.setAttribute('aria-label',UI_LABELS.GraphicColorMode);
    const radio=(mode,text,tooltip)=>{const wrapper=document.createElement('label'),input=document.createElement('input'),caption=document.createElement('span');input.type='radio';input.name='library-color-mode';input.dataset.patternMode=mode;input.setAttribute('aria-label',text);wrapper.title=tooltip;caption.textContent=text;caption.className='text-primary';wrapper.append(input,caption);options.append(wrapper);input.onchange=()=>{if(input.checked)this.configureGraphicPattern({randomColors:mode==='random'});};return input;};
    const random=radio('random',UI_LABELS.Random,UI_LABELS.GraphicRandomColorsTooltip),solid=radio('solid',UI_LABELS.Solid,UI_LABELS.GraphicSolidColorsTooltip),swatches=document.createElement('div');swatches.className='graphic-swatches';const buttons=[];
    for(const color of PATTERN_COLORS){const button=document.createElement('button');button.dataset.graphicColor=color;button.setAttribute('aria-label',color);const bit=document.createElement('span');bit.className='cell';bit.dataset.color=color;bit.setAttribute('aria-hidden','true');const tooltip=document.createElement('span');tooltip.className='graphic-color-tooltip';tooltip.setAttribute('aria-hidden','true');const large=document.createElement('span');large.className='cell';large.dataset.color=color;const name=document.createElement('span');name.textContent=color;tooltip.append(large,name);button.append(bit,tooltip);button.onclick=()=>this.selectGraphicColor(color);swatches.append(button);buttons.push(button);}
    options.append(swatches);const densityLabel=document.createElement('div');densityLabel.className='graphic-density-label field-label';densityLabel.textContent=UI_LABELS.GraphicDensity;
    const range=document.createElement('input');range.type='range';range.min='0';range.max='100';range.step='any';range.dataset.patternDensity='';range.setAttribute('aria-label',UI_LABELS.GraphicDensity);range.title=UI_LABELS.GraphicDensityTooltip;range.oninput=()=>this.configureGraphicPattern({percent:range.valueAsNumber});
    this.patternControls={random,solid,swatches,buttons,range};this.graphicColors.append(label,options,densityLabel,range);
  }
  syncGraphicPatternControls() {
    if(!this.patternControls)return;const controls=this.patternControls,state=this.patternState,disabled=this.working||this.client.unresolved||!this.library.open||!this.isGraphicPattern();
    controls.random.disabled=controls.solid.disabled=controls.range.disabled=disabled;
    controls.random.checked=state?.randomColors===true;controls.solid.checked=!controls.random.checked;
    controls.swatches.style.visibility=controls.random.checked?'hidden':'visible';controls.swatches.inert=controls.random.checked;controls.swatches.setAttribute('aria-hidden',String(controls.random.checked));
    if(state){controls.range.value=String(state.percent);controls.range.setAttribute('aria-valuetext',`${state.percent}%`);}
    for(const button of controls.buttons){button.disabled=disabled||controls.random.checked;button.setAttribute('aria-pressed',String(button.dataset.graphicColor===state?.color));}
  }
  refreshGraphicPattern() {
    if(!this.patternState)this.patternState=new ColorPatternState({color:this.selected.color||'Orange'});
    const snapshot=this.patternState.snapshot(),message=createColorPattern(snapshot);this.selected={...this.selected,color:snapshot.color,message};this.patternPreview=Object.freeze({owner:this.selected,snapshot});this.board(q(this.library,'[data-detail]'),message);this.syncGraphicPatternControls();
  }
  drawGraphicColors() {
    const host=this.graphicColors;if(!host)return;
    const visible=this.isGraphicPattern();host.style.visibility=visible?'visible':'hidden';if(!visible){this.patternPreview=null;this.syncGraphicPatternControls();return;}
    this.ensureGraphicPatternControls();this.refreshGraphicPattern();
  }
  configureGraphicPattern(change) {
    if(this.working||this.client.unresolved||!this.isGraphicPattern())return false;
    try{if(!this.patternState)this.patternState=new ColorPatternState({color:this.selected.color||'Orange'});if(!this.patternState.configure(change))return false;this.refreshGraphicPattern();q(this.library,'[data-error]').textContent='';return true;}
    catch{q(this.library,'[data-error]').textContent='Choose an admitted color, mode and density from 0 to 100. The preview was not changed.';this.syncGraphicPatternControls();return false;}
  }
  selectGraphicColor(color) {if(this.patternState?.randomColors)return false;return this.configureGraphicPattern({color});}
  syncCarouselButtons() {
    const graphics=this.view==='graphics',scroll=libraryCarouselScrollState(q(this.library,'[data-items]')),blocked=this.working||this.client.unresolved||!graphics||!this.galleryReady;
    q(this.library,'[data-carousel]').hidden=!graphics;
    q(this.library,'[data-carousel-prev]').disabled=blocked||!scroll.previous&&this.galleryOffset===0&&!this.itemPrevious;
    q(this.library,'[data-carousel-next]').disabled=blocked||!scroll.next&&this.galleryOffset+LIBRARY_THUMBNAILS>=this.pageEntries.length&&!this.itemNext;
  }
  async drawItems(valid) {
    this.galleryReady=false;const graphics=this.view==='graphics',list=q(this.library,'[data-items]');
    const entries=graphics?this.pageEntries.slice(this.galleryOffset,this.galleryOffset+LIBRARY_THUMBNAILS):this.pageEntries;
    const buttons=entries.map(item=>this.itemButton(item));
    if(graphics){for(const button of buttons){button.disabled=true;button.textContent+=' — thumbnail unavailable until verified';}const items=await libraryThumbnails(this.client,entries,this.pageScope,valid);valid();
      items.forEach((item,index)=>{const thumbnail=document.createElement('span');thumbnail.className='board';thumbnail.dataset.thumbnail='';this.board(thumbnail,item.message);thumbnail.setAttribute('aria-hidden','true');const visual=document.createElement('span');visual.className='library-thumbnail-visual';visual.append(thumbnail);if(item.is_original===true)visual.append(bundledMark());const label=document.createElement('span');label.className='item-label';label.textContent=libraryDisplayName(item);buttons[index].replaceChildren(visual,label);});}
    valid();this.clearSelection();list.classList.toggle('thumbnail-list',graphics);list.replaceChildren(...buttons.map((button,index)=>this.view==='saved'?this.savedBoardRow(entries[index],button):this.view==='deleted'?this.deletedBoardRow(entries[index],button):button));list.scrollLeft=0;q(this.library,'[data-carousel-position]').textContent=entries.length?`${this.galleryOffset+1}–${this.galleryOffset+entries.length} of ${this.pageEntries.length}`:'No thumbnails';this.galleryReady=true;
  }
  async mutation(command,args,valid) {if(['delete','hide_original'].includes(command))this.undoOwner=this.librarySession;const result=await this.client.mutate(command,args);valid();this.recordResult(command,result);if(['create','overwrite','replace_original','edit','rename','rename_category'].includes(command)){const dialog=this.overwrite?.open?this.overwrite:this.save?.open?this.save:this.edit?.open?this.edit:this.categoryEdit;await savedFeedback(this.inlineSaved?.save||this.inlineCategory?.save||dialog?.querySelector?.('[data-submit]'));valid();}return result;}
  recordResult(command,result) {const nonce=this.client.pending?.reserved.nonce;if(this.handled===nonce)return;this.handled=nonce;if(['delete','hide_original'].includes(command)&&this.library.open&&this.undoOwner===this.librarySession){this.undo.push(command==='hide_original'?{...result.references[0],is_original:true}:result.references[0]);if(this.undo.length>5)this.undo.shift();}}
  undoDelete() {return this.run(this.library,async valid=>{
    const deleted=this.undo.at(-1);if(!deleted)return;
    // Re-read before undo. A hidden original linked to a saved replacement needs
    // explicit recovery review, never an undo that silently archives that save.
    const item=await libraryDetail(this.client,deleted);valid();if(item.revision!==deleted.revision||!libraryTrashed(item))throw libraryError('stale_revision');
    if(item.is_original&&item.replacement_id)throw libraryError('stale_catalog_review');
    const page=item.is_original?await this.client.page('page_items',{trashed:true,limit:1}):null;valid();
    const action=libraryItemCommand('restore',item,page?.generation);await this.mutation(action.command,action.args,valid);this.undo.pop();
    const restored=await libraryDetail(this.client,item);valid();q(this.library,'[data-status]').textContent='';await this.categories(this.library,null,valid);await this.items(null,valid);
    const gallery=q(this.library,'[data-items]');gallery.tabIndex=-1;this.focusAfterElement=[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===restored.id)||gallery;
  });}
  openItemConfirmation(command) {
    if(this.working||!this.selected)return;this.showItemConfirmation(command,this.selected,this.pageScope.generation);
  }
  showItemConfirmation(command,item,generation) {
    this.bulkCapture=null;this.purgeMode=command;this.purgeTarget=item;this.confirmGeneration=generation;
    const restore=command==='restore',title=restore?BOARD_LABELS.RestoreOriginalHeading:BOARD_LABELS.DeleteManageItemsConfirmationTitle;this.purge.setAttribute('aria-label',title);q(this.purge,'h2').textContent=title;const submit=q(this.purge,'[data-submit]');submit.textContent=restore?BOARD_LABELS.RestoreOriginalAction:BOARD_LABELS.DeleteTitleCase;submit.classList.toggle('primary',restore);q(this.purge,'p').textContent=restore?BOARD_LABELS.RestoreOriginalHelp:permanentBoardDeletePrompt(1);
    const row=document.createElement('li');row.textContent=item.name;q(this.purge,'[data-recovery-items]').replaceChildren(row);
    this.show(this.purge);q(this.purge,'[data-close]').focus();
  }
  confirmItemAction() {
    if(this.working||this.client.unresolved||!this.purgeTarget||!['restore','purge'].includes(this.purgeMode))return;
    const item=this.purgeTarget,action=libraryItemCommand(this.purgeMode,item,this.confirmGeneration),capture=Object.freeze({id:item.id,name:item.name,is_original:item.is_original===true,command:action.command});
    return this.run(this.purge,async valid=>{this.deletedActionCapture=capture;const result=await this.mutation(action.command,action.args,valid);await this.finishDeletedAction(capture,result,valid);this.deletedActionCapture=null;this.purge.close();});
  }
  async finishDeletedAction(capture,result,valid) {
    const restore=['restore','restore_original'].includes(capture.command);
    if(!restore)this.undo=(this.undo||[]).filter(entry=>entry.id!==capture.id);
    q(this.library,'[data-status]').textContent=restore?'':'Permanently deleted: '+capture.name+'. Nothing was published.';this.clearSelection();
    try{
      await this.categories(this.library,null,valid);await this.items(null,valid);const list=q(this.library,'[data-items]');list.tabIndex=-1;this.focusAfterElement=list;
    }catch{valid();q(this.library,'[data-error]').textContent=(restore?'Restore':'Deletion')+' committed, but the display refresh could not finish. Refresh Library; do not repeat the action.';}
  }
  async changeItem(command,expected=null) {return this.run(this.library,async valid=>{const selected=expected?await this.readLibraryContext(expected,valid):this.selected;if(command==='restore'&&await this.hasRestoreConflict([selected],this.pageScope.generation,valid)){this.showItemConfirmation('restore',selected,this.pageScope.generation);return;}const action=libraryItemCommand(command,selected,this.pageScope.generation),rows=[...this.library.querySelectorAll('[data-item]')],index=Math.max(0,rows.findIndex(row=>row.dataset.item===selected.id)),offset=this.galleryOffset;await this.mutation(action.command,action.args,valid);if(command==='restore')q(this.library,'[data-status]').textContent='';await this.categories(this.library,null,valid);await this.items(null,valid,offset);if(command==='delete'){const remaining=[...this.library.querySelectorAll('[data-item]')],gallery=q(this.library,'[data-items]');gallery.tabIndex=-1;this.focusAfterElement=remaining[Math.min(index,remaining.length-1)]||gallery;}});}
  openEdit(mode) {if(this.working||!this.selected||(mode==='rename'&&this.selected.is_original))return;this.editMode=mode;this.editTarget=this.selected;this.editGeneration=this.pageScope.generation;q(this.edit,'[data-library-name]').value=this.selected.name;q(this.edit,'[data-rename-field]').hidden=mode!=='rename';q(this.edit,'[data-move-field]').hidden=mode!=='move';q(this.edit,'[data-category]').replaceChildren(new Option('Saved',this.savedId));this.show(this.edit);q(this.edit,mode==='rename'?'[data-library-name]':'[data-category]').focus();if(mode==='move')this.run(this.edit,async valid=>{await this.categories(this.edit,null,valid);const category=await this.client.get(this.editTarget.category_id,'get_category');valid();const select=q(this.edit,'[data-category]');if(![...select.options].some(option=>option.value===category.id))select.insertBefore(new Option(category.name,category.id),[...select.options].find(option=>option.value===this.savedId));select.value=category.id;});}
  openCategory(mode,expected=null) {return this.run(this.library,async valid=>{
    const identity=expected?.id??q(this.library,'[data-category]').value;if(!identity||identity===this.savedId)throw libraryError('protected_category');
    const category=expected?await this.readLibraryContext(expected,valid):await this.client.get(identity,'get_category');valid();
    if(mode==='rename'){this.categoryTarget=category;q(this.categoryEdit,'[data-library-name]').value=category.name;this.show(this.categoryEdit);q(this.categoryEdit,'[data-library-name]').focus();return;}
    const page=await this.client.page('page_items',{category_id:identity,trashed:false,limit:1});valid();
    if(expected&&page.generation!==expected.generation)throw libraryError('stale_generation');
    const target={identity,revision:category.revision,generation:page.generation};
    if(page.entries.length===0){await this.mutation('delete_category',{...target,disposition:'empty'},valid);await this.refreshCategory(valid);return;}
    this.categoryTarget=target;q(this.categoryDelete,'[data-category-summary]').textContent='Remove “'+category.name+'” and choose what happens to its active boards:'+(this.client.catalog?' This category action includes bundled boards and saved boards, not just items shown in this tab.':'');this.show(this.categoryDelete);q(this.categoryDelete,'[data-close]').focus();
  });}
  async refreshCategory(valid) {q(this.library,'[data-category]').value='';await this.categories(this.library,null,valid);await this.items(null,valid);}
  reorder(kind,direction,expected=null) {return this.run(this.library,async valid=>{
    const selected=expected?await this.readLibraryContext(expected,valid):this.selected,category=expected?(kind==='category'?expected.id:expected.category_id):q(this.library,'[data-category]').value;
    if(expected)this.focusAfterElement=expected.row;
    if(!category||this.view==='deleted'||(kind==='item'&&!selected))throw libraryError('invalid_order');
    const snapshot=await libraryOrder(this.client,kind==='category'?'page_categories':'page_items',kind==='category'?{}:{category_id:category,trashed:false},valid);
    if(expected&&snapshot.generation!==expected.generation)throw libraryError('stale_generation');
    if(kind==='item'&&snapshot.entries.find(entry=>entry.id===selected.id)?.revision!==selected.revision)throw libraryError('stale_revision');
    const identities=moveLibraryIdentity(snapshot.entries,kind==='category'?category:selected.id,direction,kind==='category'?this.savedId:null);
    if(!identities){q(this.library,'[data-status]').textContent='Already at the edge of the movable order.';return;}
    await this.mutation(kind==='category'?'reorder_categories':'reorder_items',{...(kind==='item'?{category_id:category}:{}),identities,generation:snapshot.generation},valid);
    if(kind==='category')await this.categories(this.library,null,valid);await this.items(null,valid);if(expected){this.focusAfter=this.library;if(kind==='category')this.railFocus=expected.id;else this.focusAfterElement=[...this.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===expected.id);}q(this.library,'[data-status]').textContent='Order saved. Nothing was published.';
  });}
  async confirmRecovered(dialog,result,valid) {
    const deleted=this.deletedActionCapture,descriptor=this.client.pending.descriptor;
    if(deleted&&deleted.command===descriptor.command&&deleted.id===descriptor.arguments?.identity&&this.library.open){this.recordResult(descriptor.command,result);await this.finishDeletedAction(deleted,result,valid);this.deletedActionCapture=null;if(this.purge.open)this.purge.close();return;}
    if(this.client.pending.descriptor.command==='delete_selected'&&this.library.open){this.recordResult('delete_selected',result);this.bulkCapture=null;await this.finishBulkDeletion(result,valid);if(this.purge.open)this.purge.close();return;}
    if(this.client.pending.descriptor.command==='edit'&&this.library.open){this.recordResult('edit',result);this.closeInlineSaved(false);await this.finishSavedEdit(result,valid);return;}
    const command=this.client.pending.descriptor.command;this.recordResult(command,result);if(command==='add_category'&&this.categoryCreate?.open){await this.finishCategoryCreation(result,valid);return;}q(dialog,'[data-status]').textContent=['restore','restore_original','restore_selected'].includes(command)?'':'Original operation committed.';if(['create','overwrite','replace_original'].includes(command)&&this.save.open){this.saved();return;}if(this.library.open){if(command==='purge_selected'){const capture=this.bulkCapture?.command==='purge_selected'?this.bulkCapture:{entries:this.client.pending.descriptor.arguments.identities.map(id=>({id}))};this.bulkCapture=null;await this.finishBulkPurge(result,valid,capture);if(this.purge.open)this.purge.close();return;}if(command==='restore_selected'){const capture=this.bulkCapture;this.bulkCapture=null;await this.finishBulkRecovery(result,valid,capture);if(this.purge.open)this.purge.close();return;}if(['rename_category','delete_category'].includes(command))await this.refreshCategory(valid);else{if(['add_category','reorder_categories','move_to_new_category','move_graphic_to_new_category','restore_original'].includes(command))await this.categories(this.library,null,valid);await this.items(null,valid);}if([this.edit,this.purge,this.categoryCreate,this.categoryEdit,this.categoryDelete].includes(dialog))dialog.close();}}
}
