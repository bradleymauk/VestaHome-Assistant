// Permanent typed Library. The disconnected demo owns a separate adapter;
// neither this panel nor its client uses a board command or browser persistence.
import {LibraryClient,libraryError} from './library-client.js';
import {LibraryNames} from './library-names.js';
import {UI_LABELS} from './shared-labels.js';
import {ColorPatternState,createColorPattern,PATTERN_COLORS} from './color-pattern.js';

const ERRORS={invalid_library_name:'Enter a name containing 1–80 UTF-16 units after trimming.',duplicate_name:'That name already exists for this board type. Refresh the collision preview before choosing Overwrite.',duplicate_category:'That category already exists.',stale_revision:'This item changed. Refresh and select it again.',stale_generation:'The Library changed. Refresh before continuing.',stale_page:'The Library changed. Return to the first page.',category_missing:'That category is no longer available.',item_missing:'That item is no longer available.',item_gone:'That item was permanently deleted.',library_busy:'Another Library operation is finishing. Try again when it completes.',library_action_pending:'An earlier operation is unresolved. Check its outcome first.',operation_expired:'The original receipt expired. Inspect Saved and Deleted before any new action. This action will not be replayed.',invalid_operation_token:'The original receipt is unavailable in this collection. No action was replayed.',library_session_changed:'The connection changed. Check the original outcome before retrying.',unauthorized:'Administrator access is required.'};
const q=(root,selector)=>root.querySelector(selector);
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
export function libraryMenuActions(kind,identity,savedId,view) {
  if(view==='deleted'||!identity||(kind==='category'&&identity===savedId))return [];
  if(kind==='item')return [{action:'delete',label:UI_LABELS.DeleteTitleCase}];
  return kind==='category'?[{action:'edit',label:UI_LABELS.LibraryCategoryEdit},{action:'delete',label:UI_LABELS.DeleteTitleCase}]:[];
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
Object.assign(ERRORS,{protected_category:'Saved must remain last and cannot be renamed or removed.',category_not_empty:'This category now contains items. Close and review its removal again.',invalid_order:'The complete order could not be validated. Refresh before trying again.',operation_too_large:'This ordering action exceeds the 5000-identity request budget. Nothing was reordered; Library content is not limited or removed.'});
Object.assign(ERRORS,{stale_catalog_review:'The bundled graphic or its saved replacement changed. Close this review and try again.',catalog_confirmation_required:'This name belongs to a bundled graphic. Review its existing board before replacing it.',catalog_reconciliation_required:'This bundled name needs reconciliation. Nothing was changed.',original_missing:'That bundled graphic is unavailable.',original_gone:'That bundled graphic was permanently removed from this Library.',invalid_lifecycle:'This graphic changed state. Refresh before continuing.'});
ERRORS.invalid_recovery_selection='Select 1–64 distinct deleted items from this page. Refresh if an item is no longer deleted. Nothing was restored.';
ERRORS.invalid_deleted_selection='Select 1–64 distinct deleted items from this page. Refresh if an item is no longer deleted. Nothing was permanently deleted.';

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
    const style=document.createElement('style');style.textContent='.durable-library{width:min(960px,calc(100% - 40px));max-width:960px;max-height:90vh;overflow:auto}.durable-library header{padding:0;background:none}.durable-library label{margin:12px 0}.durable-library input{width:100%;min-width:0}.durable-library footer,.durable-library .library-tabs,.durable-library .paging{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}.durable-library footer{justify-content:end}.durable-library .saved-list{display:grid;gap:6px;max-height:220px;overflow:auto;margin-top:12px}.durable-library .saved-list button{text-align:left;overflow-wrap:anywhere}.durable-library button[aria-pressed="true"]{outline:2px solid var(--primary-color);outline-offset:-2px}.durable-library .library-detail{margin-top:16px}.durable-library .board{width:100%}.durable-library .outcome{border-top:1px solid var(--divider-color);margin-top:12px;padding-top:12px}';workspace.shadowRoot.append(style);
    const category='<label>Category<select data-category aria-label="Library category"></select></label><div class="paging"><button data-category-first>First categories</button><button data-category-next>More categories</button></div>';
    this.save=this.dialog('Save board',`<label>Name<input data-library-name maxlength="80" aria-label="Saved board name"></label>${category}<footer><button data-close>Cancel</button><button data-submit class="primary">Save</button></footer>`,'data-permanent-save');
    this.save.dataset.compactSave='';
    this.overwrite=this.dialog('Overwrite existing board',`<h3 data-existing-name></h3><div class="board" data-existing></div><p>The previous version will remain recoverable in Deleted. The existing name, category and position are retained.</p><footer><button data-close>Cancel</button><button data-submit class="primary">Overwrite</button></footer>`);
    this.library=this.dialog('Library',`<p data-library-kind>User-saved boards. Checking bundled catalog availability…</p><div class="library-tabs"><button data-view="saved">Saved</button><button data-view="deleted">Deleted</button><button data-refresh-library>Refresh</button></div>${category}<div data-items class="saved-list" aria-label="Library items"></div><p data-empty></p><div class="paging"><button data-first>First items</button><button data-next>Next items</button></div><div class="library-detail"><div class="board" data-detail></div><p>Preview</p></div><label>New category<input data-category-name maxlength="80" aria-label="New category name"></label><button data-add-category>Add category</button><footer><button data-rename>Rename</button><button data-move>Move</button><button data-delete>Delete</button><button data-restore>Restore</button><button data-purge>Delete permanently</button><button data-close>Close</button><button data-load class="primary">use in playground</button></footer>`,'data-permanent-library');
    this.purge=this.dialog('Delete permanently?',`<p>The selected item cannot be recovered after this deletion.</p><footer><button data-close>Cancel</button><button data-submit>Delete permanently</button></footer>`);
    this.edit=this.dialog('Edit saved board',`<label data-rename-field>Name<input data-library-name maxlength="80" aria-label="Rename saved board"></label><div data-move-field>${category}</div><footer><button data-close>Cancel</button><button data-submit>Apply</button></footer>`);
    this.categoryEdit=this.dialog('Rename category',`<label>Name<input data-library-name maxlength="80" aria-label="Rename category"></label><footer><button data-close>Cancel</button><button data-submit>Rename category</button></footer>`);
    this.categoryDelete=this.dialog('Remove category',`<p data-category-summary></p><p>Keep items moves active boards to Saved. Delete items archives them in Deleted, where restoring a board can recreate this category. Already-deleted boards are unchanged. This group is not part of the five single-board undos.</p><footer><button data-close>Cancel</button><button data-keep-category>Keep items</button><button data-submit>Delete items</button></footer>`);
    q(this.library,'.library-detail p').textContent=UI_LABELS.LibraryPreviewLabel;
    q(this.library,'[data-load]').textContent=UI_LABELS.UseInPlayground;
    style.textContent+='dialog.library-context{position:fixed;margin:0;padding:4px;width:max-content;min-width:140px;max-width:calc(100vw - 24px);max-height:calc(100vh - 24px);overflow:auto;border-radius:6px}dialog.library-context::backdrop{background:transparent}.library-context [role="menu"]{display:grid;gap:2px}.library-context button{min-height:36px;text-align:left;border-color:transparent;background:transparent}.library-context button:hover{background:var(--secondary-background-color)}.durable-library .category-inline-editor{display:grid;gap:8px;padding:8px 0}.durable-library .category-inline-editor input{margin:0}.durable-library .category-inline-editor button{justify-self:start;min-height:36px}';
    this.installLibraryContext();
    this.pageEntries=[];this.galleryOffset=0;this.galleryReady=false;
    const galleryStyle=document.createElement('style');galleryStyle.textContent='.durable-library .saved-list.thumbnail-list{grid-template-columns:repeat(4,minmax(0,1fr));max-height:none;align-items:stretch}.durable-library .thumbnail-list button{min-width:0;padding:8px;display:grid;gap:8px;align-content:start;text-align:center}.durable-library .thumbnail-list .board{box-sizing:border-box;gap:1px;padding:3px;pointer-events:none}.durable-library .thumbnail-list .cell{font-size:clamp(3px,3cqw,10px)}.durable-library .thumbnail-list .item-label{overflow-wrap:anywhere;min-width:0}.durable-library [data-carousel][hidden]{display:none}';workspace.shadowRoot.append(galleryStyle);
    q(this.library,'[data-view="saved"]').insertAdjacentHTML('beforebegin','<button data-view="graphics">Graphics</button>');
    q(this.library,'[data-items]').insertAdjacentHTML('afterend','<div class="paging" data-carousel hidden aria-label="Thumbnail navigation"><button data-carousel-prev>Previous thumbnails</button><span data-carousel-position role="status"></span><button data-carousel-next>Next thumbnails</button></div>');
    for(const [selector,direction] of [['[data-carousel-prev]',-1],['[data-carousel-next]',1]])q(this.library,selector).onclick=()=>this.run(this.library,async valid=>{const offset=this.galleryOffset+direction*LIBRARY_THUMBNAILS;if(offset<0||offset>=this.pageEntries.length)return;this.galleryOffset=offset;await this.drawItems(valid);this.focusAfter=this.library;});
    this.library.addEventListener('close',()=>{if(!this.library.open){this.pageEntries=[];this.pageScope=null;this.galleryOffset=0;this.galleryReady=false;this.categoryPage=null;this.railReady=false;q(this.library,'[data-category-rail]').replaceChildren();}});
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
    q(this.save,'[data-library-name]').oninput=()=>this.buttons();q(this.save,'[data-submit]').onclick=()=>this.saveDraft();
    q(this.overwrite,'[data-submit]').onclick=()=>this.run(this.overwrite,async valid=>{this.checkCapture();await this.mutation(this.target.review?'replace_original':'overwrite',this.target.review?{review:this.target.review,message:this.capture.message}:{identity:this.target.id,revision:this.target.revision,message:this.capture.message},valid);this.saved();});
    for(const button of this.library.querySelectorAll('[data-view]'))button.onclick=()=>this.run(this.library,async valid=>{this.view=button.dataset.view;await this.items(null,valid);});
    q(this.library,'[data-category]').onchange=()=>this.run(this.library,valid=>this.items(null,valid));
    q(this.library,'[data-refresh-library]').onclick=()=>this.run(this.library,valid=>this.items(null,valid));q(this.library,'[data-first]').onclick=()=>this.run(this.library,valid=>this.items(null,valid));q(this.library,'[data-next]').onclick=()=>this.run(this.library,valid=>this.items(this.itemNext,valid));
    q(this.library,'[data-category-name]').oninput=()=>this.buttons();q(this.library,'[data-add-category]').onclick=()=>this.run(this.library,async valid=>{const name=this.names.normalize(q(this.library,'[data-category-name]').value);await this.mutation('add_category',{name},valid);q(this.library,'[data-category-name]').value='';await this.categories(this.library,null,valid);await this.items(null,valid);});
    q(this.library,'[data-delete]').onclick=()=>this.changeItem('delete');q(this.library,'[data-restore]').onclick=()=>this.changeItem('restore');
    q(this.library,'[data-purge]').onclick=()=>this.openItemConfirmation('purge');
    q(this.purge,'[data-submit]').onclick=()=>this.purgeMode==='restore-selected'?this.restoreBulkSelection():this.purgeMode==='purge-selected'?this.purgeBulkSelection():this.run(this.purge,async valid=>{const action=libraryItemCommand(this.purgeMode,this.purgeTarget,this.confirmGeneration);await this.mutation(action.command,action.args,valid);await this.categories(this.library,null,valid);await this.items(null,valid);this.purge.close();});
    for(const mode of ['rename','move'])q(this.library,`[data-${mode}]`).onclick=()=>{this.edit.setAttribute('aria-label','Edit saved board');q(this.edit,'h2').textContent='Edit saved board';q(this.edit,'[data-library-name]').setAttribute('aria-label','Rename saved board');this.openEdit(mode);};
    q(this.edit,'[data-library-name]').oninput=()=>this.buttons();q(this.edit,'[data-submit]').onclick=()=>this.submitEdit();
    q(this.library,'[data-load]').onclick=()=>this.loadSelected();
    this.library.onkeydown=event=>{if(event.target.matches('input,textarea,select')||this.working)return;if(event.key==='Delete'&&this.selected&&this.view!=='deleted'){event.preventDefault();this.changeItem('delete');}else if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='z'){event.preventDefault();if(this.undo.length)this.undoDelete();}};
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
    this.library.addEventListener('close',()=>{this.closeLibraryContext(false);this.closeInlineCategory(false);});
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
  }
  async readLibraryContext(target,valid) {
    this.assertLibraryContext(target);
    const detail=target.kind==='category'?await this.client.get(target.id,'get_category'):await libraryDetail(this.client,target);valid();this.assertLibraryContext(target);
    if(detail.id!==target.id||(target.revision!==null&&detail.revision!==target.revision)||(target.kind==='item'&&(libraryTrashed(detail)||Boolean(detail.is_original)!==Boolean(target.is_original)||detail.category_id!==target.category_id)))throw libraryError('stale_revision');
    const page=await this.client.page(target.kind==='category'?'page_categories':'page_items',target.kind==='category'?{limit:1}:{category_id:target.scope,trashed:false,limit:1});valid();this.assertLibraryContext(target);if(page.generation!==target.generation)throw libraryError('stale_generation');return detail;
  }
  openLibraryContext(row,event,directAction=null) {
    if(this.working||this.client.unresolved||!this.railReady||row.disabled||!this.library.contains(row))return;
    const kind=row.hasAttribute('data-item')?'item':'category',identity=kind==='item'?row.dataset.item:row.dataset.categoryId;
    const actions=libraryMenuActions(kind,identity,this.savedId,this.view);if(!actions.length)return;
    const entry=kind==='item'?this.pageEntries.find(item=>item.id===identity):this.categoryPage.entries.find(category=>category.id===identity)||{id:identity,revision:null};if(!entry)return;
    const target={id:entry.id,revision:entry.revision,is_original:entry.is_original,category_id:entry.category_id,kind,row,generation:this.pageScope.generation,scope:this.pageScope.category_id,epoch:this.epoch,session:this.librarySession,view:this.view};
    if(directAction==='edit'&&kind==='category')return this.beginInlineCategory(target);
    return this.run(this.library,async valid=>{
      if(kind==='item')this.clearSelection();
      const detail=await this.readLibraryContext(target,valid);target.revision=detail.revision;
      if(kind==='item'){this.clearSelection();this.selected=detail;for(const button of this.library.querySelectorAll('[data-item]'))button.setAttribute('aria-pressed',String(button.dataset.item===identity));this.board(q(this.library,'[data-detail]'),detail.message);this.drawGraphicColors();}
      this.contextTarget=Object.freeze(target);this.contextChoices.replaceChildren(...actions.map((choice,index)=>{const button=document.createElement('button');button.type='button';button.setAttribute('role','menuitem');button.tabIndex=index===0?0:-1;button.textContent=choice.label;button.dataset.contextAction=choice.action;button.onclick=()=>this.chooseLibraryContext(choice.action);return button;}));
      this.contextMenu.showModal();const anchor=row.getBoundingClientRect(),viewport=this.workspace.ownerDocument.defaultView;
      const point=event&&(event.clientX||event.clientY)?{x:event.clientX,y:event.clientY}:{x:anchor.left,y:anchor.bottom};const position=libraryMenuPosition(point,this.contextMenu.getBoundingClientRect(),{width:viewport.innerWidth,height:viewport.innerHeight});this.contextMenu.style.left=position.left+'px';this.contextMenu.style.top=position.top+'px';
      this.contextViewport=viewport;this.contextResize=()=>this.closeLibraryContext();viewport.addEventListener('resize',this.contextResize);this.focusAfterElement=this.contextChoices.querySelector('button');
    });
  }
  chooseLibraryContext(action) {
    const target=this.contextTarget;this.closeLibraryContext(false);if(!target||!libraryMenuActions(target.kind,target.id,this.savedId,target.view).some(choice=>choice.action===action))return;
    if(target.kind==='item')return this.changeItem('delete',target);
    return action==='edit'?this.beginInlineCategory(target):this.openCategory('remove',target);
  }
  closeInlineCategory(restore=true) {
    const editing=this.inlineCategory;this.inlineCategory=null;editing?.element.remove();
    if(restore&&editing?.row.isConnected&&!editing.row.disabled&&this.workspace.isConnected&&this.library.open)editing.row.focus();
  }
  beginInlineCategory(target) {return this.run(this.library,async valid=>{
    const category=await this.readLibraryContext(target,valid);this.closeInlineCategory(false);this.clearDrag();
    const element=document.createElement('div'),input=document.createElement('input'),save=document.createElement('button');element.className='category-inline-editor';element.dataset.categoryEditor='';element.setAttribute('role','group');element.setAttribute('aria-label','Edit category');input.maxLength=80;input.value=category.name;input.setAttribute('aria-label',UI_LABELS.CategoryName);save.type='button';save.textContent=UI_LABELS.Save;save.dataset.categoryInlineSave='';save.style.width='auto';
    this.inlineCategory={row:target.row,element,input,save,identity:category.id,revision:category.revision,epoch:this.epoch,session:this.librarySession};
    input.oninput=()=>this.buttons();input.onkeydown=event=>{if(!['Escape','Enter'].includes(event.key))return;event.preventDefault();event.stopPropagation();if(this.working)return;if(event.key==='Escape'){this.closeInlineCategory();this.buttons();}else if(!save.disabled)this.saveInlineCategory();};save.onclick=()=>this.saveInlineCategory();element.append(input,save);target.row.parentElement.append(element);target.row.draggable=false;this.focusAfterElement=input;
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
    const choices=document.createElement('div');choices.dataset.categoryRail='';choices.className='category-rail';choices.setAttribute('aria-label','Category counts');rail.append(filter,choices,paging,q(root,'[data-category-rename]').parentElement,q(root,'[data-category-name]').closest('label'),q(root,'[data-add-category]'));
    content.append(q(root,'[data-item-up]').parentElement,q(root,'[data-items]'),q(root,'[data-carousel]'),q(root,'[data-empty]'),q(root,'[data-first]').parentElement,q(root,'.library-detail'));
  }
  installLibraryDrag() {
    const button=document.createElement('button');button.type='button';button.dataset.itemNewCategory='';button.textContent='Move to new category…';button.title='Select a saved board or drag it here to create a category and move it together.';q(this.library,'.category-sidebar').append(button);button.onclick=()=>{if(this.selected)this.openNewCategory(this.selected);else q(this.library,'[data-status]').textContent='Select a saved board, or drag one onto Move to new category.';};
    this.library.addEventListener('dragstart',event=>{
      const row=event.target.closest('[data-item],[data-category-id]');if(!row||this.working||this.client.unresolved||this.view==='deleted'||!event.dataTransfer){event.preventDefault();return;}
      const kind=row.hasAttribute('data-item')?'item':'category',id=kind==='item'?row.dataset.item:row.dataset.categoryId;
      const entry=(kind==='item'?this.pageEntries:this.categoryPage?.entries||[]).find(item=>item.id===id);
      if(!entry||id===this.savedId||!this.railReady){event.preventDefault();return;}
      this.drag={kind,id,revision:entry.revision,is_original:entry.is_original,category_id:entry.category_id,scope:this.pageScope?.category_id,generation:kind==='item'?this.pageScope.generation:this.categoryPage.generation,epoch:this.epoch,session:this.librarySession,view:this.view};
      event.dataTransfer.clearData();event.dataTransfer.setData(DRAG_TYPE,'internal');event.dataTransfer.effectAllowed='move';
    });
    const plan=event=>{
      const source=this.drag,target=event.target.closest('[data-item],[data-category-id],[data-item-new-category]');
      if(!source||!target||!event.dataTransfer?.types.includes(DRAG_TYPE)||this.working||this.client.unresolved||source.epoch!==this.epoch||source.session!==this.librarySession||source.view!==this.view||!this.library.open||!this.workspace.isConnected)return null;
      const box=target.getBoundingClientRect(),after=source.kind==='category'?event.clientY>box.y+box.height/2:this.view==='graphics'?event.clientX>box.x+box.width/2:event.clientY>box.y+box.height/2;
      if(target.hasAttribute('data-item-new-category'))return source.kind==='item'?{kind:'new',element:target}:null;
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
    await this.categories(this.library,null,valid);await this.items(null,valid);q(this.library,'[data-status]').textContent='Move/order saved. Nothing was published.';
  });}
  openNewCategory(source) {return this.run(this.library,async valid=>{
    const item=await libraryDetail(this.client,source);valid();if(item.id!==source.id||libraryTrashed(item)||item.revision!==source.revision)throw libraryError('stale_revision');
    this.editGeneration=source.generation??this.pageScope.generation;this.editMode='new-category';this.editTarget=item;this.edit.setAttribute('aria-label','Move to new category');q(this.edit,'h2').textContent='Move to new category';q(this.edit,'[data-rename-field]').hidden=false;q(this.edit,'[data-move-field]').hidden=true;const input=q(this.edit,'[data-library-name]');input.value='';input.setAttribute('aria-label','New category name for move');this.show(this.edit);input.focus();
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
    containers.forEach((container,index)=>{if(host.children[index]!==container)host.insertBefore(container,host.children[index]||null);});for(const container of [...host.children])if(!containers.includes(container))container.remove();
  }
  connect(hass) {if(this.client.hass?.connection!==hass.connection){this.reset();}this.client.connect(hass);this.openButton.disabled=this.saveButton.disabled=false;this.openButton.title='Open permanent Library';this.saveButton.title='Save the complete Preview to the permanent Library';}
  disconnect() {this.reset();this.client.disconnect();this.openButton.disabled=this.saveButton.disabled=true;}
  reset() {this.patternState=this.patternPreview=null;this.categorySelection=null;this.closeLibraryContext(false);this.closeInlineCategory(false);this.focusAfterElement=null;this.clearDrag();this.epoch++;this.resetting=true;for(const dialog of [this.categoryEdit,this.categoryDelete,this.purge,this.overwrite,this.edit,this.save,this.library]){if(dialog.open){dialog.suppressClose=true;dialog.close();}}this.resetting=false;this.capture=this.target=this.selected=this.categoryTarget=null;this.categoryPage=null;this.railReady=false;this.railFocus=undefined;q(this.library,'[data-category-rail]').replaceChildren();this.undo=[];}
  dialog(title,body,attribute) {
    const dialog=document.createElement('dialog');dialog.className='durable-library';dialog.setAttribute('aria-label',title);if(attribute)dialog.setAttribute(attribute,'');dialog.innerHTML='<h2></h2>'+body+'<p data-error class="error" role="alert"></p><p data-status role="status"></p><div class="outcome"><button data-retry-library>Retry Library</button><button data-reconcile>Check original outcome</button><button data-retry-original>Retry original action</button></div>';q(dialog,'h2').textContent=title;
    q(dialog,'[data-close]').onclick=()=>dialog.close();dialog.oncancel=event=>{if(this.working)event.preventDefault();};
    dialog.onclose=()=>{const suppress=dialog.suppressClose;dialog.suppressClose=false;if(dialog.open)return;this.epoch++;for(const input of dialog.querySelectorAll('input'))input.value='';q(dialog,'[data-error]').textContent=q(dialog,'[data-status]').textContent='';if(dialog===this.library){this.undo=[];this.selected=null;q(dialog,'[data-items]').replaceChildren();q(dialog,'[data-detail]').replaceChildren();}if(dialog===this.save)this.capture=null;if(dialog===this.overwrite){this.target=null;q(dialog,'[data-existing]').replaceChildren();q(dialog,'[data-existing-name]').textContent='';}if(dialog===this.edit)this.editTarget=null;if(dialog===this.purge)this.purgeTarget=null;if([this.categoryEdit,this.categoryDelete].includes(dialog)){this.categoryTarget=null;if(dialog===this.categoryDelete)q(dialog,'[data-category-summary]').textContent='';}if(suppress||this.resetting||!this.workspace.isConnected||!this.client.hass)return;const parent=dialog===this.overwrite?this.save:[this.edit,this.purge,this.categoryEdit,this.categoryDelete].includes(dialog)?this.library:null;(parent?.open?q(parent,'[data-close]'):dialog===this.library&&this.loaded?this.workspace.input:dialog===this.library?this.openButton:this.saveButton).focus();};
    q(dialog,'[data-retry-library]').onclick=()=>this.run(dialog,async valid=>{const status=await this.client.status(true);valid();if(status.state!=='ready')throw libraryError(status.error);q(dialog,'[data-status]').textContent='Library storage admitted. Refresh or check the original outcome.';});
    q(dialog,'[data-reconcile]').onclick=()=>this.run(dialog,async valid=>{const result=await this.client.reconcile();valid();if(result.status==='pending'){q(dialog,'[data-status]').textContent='The original operation has not committed. Retry only the original action.';}else await this.confirmRecovered(dialog,result,valid);});
    q(dialog,'[data-retry-original]').onclick=()=>this.run(dialog,async valid=>{const result=await this.client.retryOriginal();valid();await this.confirmRecovered(dialog,result,valid);});
    this.workspace.shadowRoot.append(dialog);return dialog;
  }
  show(dialog) {this.closeLibraryContext(false);this.closeInlineCategory(false);this.epoch++;q(dialog,'[data-error]').textContent=q(dialog,'[data-status]').textContent='';dialog.showModal();this.focusAfter=dialog;this.buttons();}
  async run(dialog,operation) {
    if(this.working)return;this.closeLibraryContext(false);this.clearDrag();this.working=true;const epoch=this.epoch;const valid=()=>{if(!this.workspace.isConnected||!dialog.open||epoch!==this.epoch)throw libraryError('library_session_changed');};this.buttons();q(dialog,'[data-error]').textContent='';
    try{await operation(valid);}catch(error){if(dialog.open&&epoch===this.epoch)q(dialog,'[data-error]').textContent=ERRORS[error.code]||'Library operation not confirmed. Retry Library if storage is unavailable, then check the original outcome before saving again.';}
    finally{this.working=false;this.buttons();const focus=this.focusAfter;this.focusAfter=null;const element=this.focusAfterElement;this.focusAfterElement=null;const railFocus=this.railFocus;this.railFocus=undefined;if(element?.isConnected&&!element.disabled&&this.workspace.isConnected){element.focus();if(element===this.inlineCategory?.input)element.select();}else if(focus?.open&&this.workspace.isConnected){const railButton=focus===this.library&&railFocus!==undefined?[...focus.querySelectorAll('[data-category-id]')].find(button=>button.dataset.categoryId===railFocus&&!button.disabled):null;(railButton||q(focus,[this.save,this.categoryEdit].includes(focus)||(focus===this.edit&&this.editMode==='new-category')?'[data-library-name]':focus===this.library?`[data-view="${this.view}"]`:'[data-close]')).focus();}}
  }
  validName(value) {try{this.names.normalize(value);return true;}catch{return false;}}
  buttons() {
    const unresolved=this.client.unresolved;
    this.openButton.disabled=this.saveButton.disabled=this.working||!this.client.hass;
    q(this.save,'[data-close]').textContent=q(this.overwrite,'[data-close]').textContent=unresolved?'Close':'Cancel';
    for(const dialog of [this.save,this.overwrite,this.library,this.purge,this.edit,this.categoryEdit,this.categoryDelete]){for(const control of dialog.querySelectorAll('button,select'))control.disabled=this.working;for(const input of dialog.querySelectorAll('input'))input.readOnly=this.working;q(dialog,'[data-reconcile]').hidden=!unresolved;q(dialog,'[data-retry-original]').hidden=!unresolved||this.client.pending?.phase!=='prepared';if(unresolved){for(const button of dialog.querySelectorAll('[data-submit],[data-add-category],[data-delete],[data-restore],[data-purge],[data-rename],[data-move],[data-keep-category]'))button.disabled=true;}}
    const categoryId=q(this.library,'[data-category]').value,categoryLocked=this.working||unresolved||!categoryId||categoryId===this.savedId||this.view==='deleted';
    for(const action of ['rename','remove','up','down'])q(this.library,`[data-category-${action}]`).disabled=categoryLocked;
    for(const direction of ['up','down'])q(this.library,`[data-item-${direction}]`).disabled=this.working||unresolved||!categoryId||!this.selected||this.view==='deleted';
    q(this.categoryEdit,'[data-submit]').disabled=this.working||unresolved||!this.categoryTarget||!this.validName(q(this.categoryEdit,'[data-library-name]').value);
    q(this.save,'[data-submit]').disabled=this.working||unresolved||!this.validName(q(this.save,'[data-library-name]').value);
    q(this.library,'[data-add-category]').disabled=this.working||unresolved||!this.validName(q(this.library,'[data-category-name]').value);
    q(this.edit,'[data-submit]').disabled=this.working||unresolved||(['rename','new-category'].includes(this.editMode)&&!this.validName(q(this.edit,'[data-library-name]').value));
    for(const dialog of [this.save,this.library,this.edit])q(dialog,'[data-category-next]').disabled=this.working||!dialog.categoryNext;
    q(this.library,'[data-next]').disabled=this.working||!this.itemNext;
    for(const button of this.library.querySelectorAll('[data-category-id]')){button.disabled=(this.working||!this.railReady)&&this.categorySelection?.row!==button;button.draggable=!this.working&&!button.disabled&&!unresolved&&this.view!=='deleted'&&Boolean(button.dataset.categoryId)&&button.dataset.categoryId!==this.savedId&&this.inlineCategory?.identity!==button.dataset.categoryId&&this.categoryPage.entries.some(entry=>entry.id===button.dataset.categoryId);}
    if(this.inlineCategory)this.inlineCategory.save.disabled=this.working||unresolved||!this.validName(this.inlineCategory.input.value);
    q(this.library,'[data-item-new-category]').disabled=this.working||unresolved||!this.railReady||!this.pageEntries.length||this.view==='deleted';
    const graphics=this.view==='graphics';q(this.library,'[data-carousel]').hidden=!graphics;
    q(this.library,'[data-carousel-prev]').disabled=this.working||!graphics||this.galleryOffset===0;
    q(this.library,'[data-carousel-next]').disabled=this.working||!graphics||this.galleryOffset+LIBRARY_THUMBNAILS>=this.pageEntries.length;
    for(const row of this.library.querySelectorAll('[data-item]')){row.disabled=this.working||(graphics&&!this.galleryReady);row.draggable=!row.disabled&&!unresolved&&this.railReady&&this.view!=='deleted';}
    for(const action of ['load','delete','restore','purge','rename','move']){const button=q(this.library,`[data-${action}]`),deleted=this.view==='deleted';button.hidden=(['restore','purge'].includes(action)?!deleted:deleted)||(action==='rename'&&this.selected?.is_original===true);button.disabled=this.working||!this.selected||(action!=='load'&&unresolved);}
    if(this.recoveryInstalled){const deleted=this.view==='deleted',count=this.deletedSelection?.size||0,multiple=deleted&&count>1;
      for(const action of ['restore','purge','load'])if(multiple)q(this.library,`[data-${action}]`).hidden=true;
      const selected=q(this.library,'[data-restore-selected]'),purge=q(this.library,'[data-purge-selected]'),bundled=q(this.library,'[data-restore-bundled]'),status=q(this.library,'[data-recovery-selection]');selected.hidden=purge.hidden=!multiple;bundled.hidden=!deleted||!this.client.catalog;selected.disabled=purge.disabled=bundled.disabled=this.working||unresolved;
      status.hidden=!deleted;status.textContent=`${count} selected on this page. Ctrl-click toggles; Shift-click selects a range. Changing page, category or tab clears the selection.`;
      if(['restore-selected','purge-selected'].includes(this.purgeMode))q(this.purge,'[data-submit]').disabled=this.working||unresolved||!this.bulkCapture;
    }
    this.syncGraphicPatternControls();
  }
  async admitted(valid) {const status=await this.client.status();valid();if(status.state!=='ready')throw libraryError(status.error);q(this.library,'[data-library-kind]').textContent=this.client.catalog?'Bundled graphics and saved boards. Changes are stored in the permanent Library; nothing is published.':'User-saved boards only. This existing Library has no bundled catalog.';}
  async categories(dialog,cursor,valid) {
    const page=await this.client.page('page_categories',{limit:32,cursor,...(dialog===this.library?{include_counts:true}:{})});valid();dialog.categoryNext=page.next_cursor;dialog.categoryCursor=cursor;if(dialog===this.library)this.categoryPage=page;
    const select=q(dialog,'[data-category]'),previous=select.value,previousName=select.selectedOptions[0]?.textContent;const categories=[...(dialog===this.library?[{id:'',name:'All categories'}]:[]),...page.entries.filter(category=>category.id!==this.savedId)];if(previous&&previous!==this.savedId&&previousName&&!categories.some(category=>category.id===previous))categories.push({id:previous,name:previousName});categories.push({id:this.savedId,name:'Saved'});select.replaceChildren(...categories.map(category=>new Option(category.name,category.id)));select.value=categories.some(category=>category.id===previous)?previous:dialog===this.library?'':this.savedId;if(dialog===this.library)this.drawCategoryRail();
  }
  openSave() {if(this.working)return;this.workspace.stopPreview();this.capture={revision:this.workspace.draft.revision,message:structuredClone(this.workspace.draft.message()),load:this.workspace.loadGeneration};q(this.save,'[data-library-name]').value='';q(this.save,'[data-category]').replaceChildren(new Option('Saved',this.savedId));this.show(this.save);q(this.save,'[data-library-name]').focus();this.run(this.save,async valid=>{await this.admitted(valid);await this.categories(this.save,null,valid);});}
  checkCapture() {if(!this.capture||this.capture.revision!==this.workspace.draft.revision||this.capture.load!==this.workspace.loadGeneration)throw libraryError('library_session_changed');}
  saveDraft() {this.run(this.save,async valid=>{this.checkCapture();const name=this.names.normalize(q(this.save,'[data-library-name]').value);const review=this.client.catalog?await this.client.originalReview(name,true):null;valid();this.checkCapture();if(review){this.target={review};q(this.overwrite,'[data-existing-name]').textContent=name+' · bundled graphic / current replacement';q(this.overwrite,'p').textContent=review.target_id?'The previous saved replacement will remain recoverable in Deleted. Its category and position are retained.':'A saved replacement will take the bundled original’s place. The original remains recoverable in Deleted.';this.board(q(this.overwrite,'[data-existing]'),review.message);this.show(this.overwrite);q(this.overwrite,'[data-close]').focus();return;}const existing=await this.client.find(name);valid();this.checkCapture();if(existing){const category=await this.client.get(existing.category_id,'get_category');valid();this.target=existing;q(this.overwrite,'[data-existing-name]').textContent=existing.name+' · '+category.name;q(this.overwrite,'p').textContent='The previous version will remain recoverable in Deleted. The existing name, category and position are retained.';this.board(q(this.overwrite,'[data-existing]'),existing.message);this.show(this.overwrite);q(this.overwrite,'[data-close]').focus();}else{await this.mutation('create',{name,category_id:q(this.save,'[data-category]').value,message:this.capture.message},valid);this.saved();}});}
  saved() {q(this.workspace.shadowRoot,'[data-notice]').textContent='Saved to the permanent Library. Nothing was published.';this.overwrite.close();this.save.close();}
  board(element,message) {this.renderer(element,message.bits.flat(),this.metadata.display,-1,[],'Saved board preview');element.setAttribute('role','img');}
  openLibrary() {if(this.working)return;this.librarySession=(this.librarySession||0)+1;this.view='saved';this.selected=null;this.undo=[];q(this.library,'[data-empty]').textContent='';this.itemNext=null;this.loaded=false;q(this.library,'[data-category-name]').value='';q(this.library,'[data-category]').replaceChildren(new Option('All categories',''),new Option('Saved',this.savedId));this.show(this.library);q(this.library,'[data-view="saved"]').focus();this.run(this.library,async valid=>{await this.admitted(valid);await this.categories(this.library,null,valid);await this.items(null,valid);});}
  async items(cursor,valid,preferredOffset=0) {
    this.focusAfter=this.library;
    // Invalidate old targets before awaiting a new page, including failed reads.
    this.pageEntries=[];this.pageScope=null;this.itemNext=null;this.galleryOffset=0;this.galleryReady=false;this.drawCategoryRail();this.clearSelection();q(this.library,'[data-items]').replaceChildren();q(this.library,'[data-empty]').textContent=q(this.library,'[data-carousel-position]').textContent='';
    const select=q(this.library,'[data-category]'),scope={trashed:this.view==='deleted',category_id:select.value||null};const page=await this.client.page('page_items',{limit:32,cursor,...scope});valid();if(this.categoryPage?.generation!==page.generation)await this.categories(this.library,null,valid);if(this.categoryPage.generation!==page.generation)throw libraryError('stale_page');this.itemNext=page.next_cursor;this.pageEntries=page.entries;this.pageScope={...scope,generation:page.generation};
    this.galleryOffset=Math.min(preferredOffset,Math.max(0,Math.floor((page.entries.length-1)/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS));
    for(const tab of this.library.querySelectorAll('[data-view]'))tab.setAttribute('aria-pressed',String(tab.dataset.view===this.view));
    await this.drawItems(valid);this.drawCategoryRail(true);q(this.library,'[data-empty]').textContent=page.entries.length?'':this.view==='deleted'?'No deleted items in this view.':'No saved boards in this view.';this.focusAfter=this.library;
  }
  clearSelection() {this.deletedSelection=new Set();this.deletedAnchor=null;this.selected=null;this.drawGraphicColors();for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed','false');q(this.library,'[data-detail]').replaceChildren();}
  itemButton(item) {
    const button=document.createElement('button');button.textContent=item.name;button.setAttribute('aria-label',item.name);button.setAttribute('aria-pressed','false');button.dataset.item=item.id;
    button.onclick=event=>this.view==='deleted'?this.selectDeletedItem(item,event):this.run(this.library,async valid=>{this.clearSelection();const detail=await libraryDetail(this.client,item);valid();if(detail.id!==item.id||detail.revision!==item.revision||libraryTrashed(detail)!==(this.view==='deleted')||Boolean(detail.is_original)!==Boolean(item.is_original))throw libraryError('stale_revision');this.selected=detail;for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed',String(row.dataset.item===item.id));this.board(q(this.library,'[data-detail]'),detail.message);this.drawGraphicColors();});return button;
  }
  loadSelected() {
    if(this.working||!this.selected)return;
    const selected=this.selected,scope=this.pageScope,pattern=this.patternPreview?.owner===selected?this.patternPreview.snapshot:null,variant=!pattern&&selected.is_original===true&&selected.colors?.includes(selected.color);
    return this.run(this.library,async valid=>{
      // Revalidate the selected frozen variant, not the original default board.
      const item=variant?await this.client.variant(selected.id,selected.color):await libraryDetail(this.client,selected);valid();
      if(this.selected!==selected||item.id!==selected.id||libraryTrashed(item)||item.revision!==selected.revision||item.category_id!==selected.category_id||Boolean(item.is_original)!==Boolean(selected.is_original)||(selected.is_original&&(item.replacement_id!==selected.replacement_id||(variant&&item.color!==selected.color))))throw libraryError('stale_revision');
      if(pattern&&(item.color_pattern!==true||JSON.stringify(item.colors)!==JSON.stringify(PATTERN_COLORS)))throw libraryError('stale_revision');
      if(selected.is_original){const page=await this.client.page('page_items',{category_id:scope.category_id,trashed:false,limit:1});valid();if(page.generation!==scope.generation)throw libraryError('stale_generation');if(this.selected!==selected)throw libraryError('stale_revision');}
      const message=pattern?createColorPattern(pattern):item.message;
      this.workspace.edit(()=>this.workspace.draft.load(message,this.workspace.values));this.loaded=true;this.library.close();
    });
  }
  installBulkRecovery() {
    this.recoveryInstalled=true;
    q(this.library,'footer').insertAdjacentHTML('afterbegin','<button data-restore-bundled hidden></button><button data-purge-selected hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg></button><button data-restore-selected hidden></button>');
    q(this.library,'[data-restore-bundled]').textContent=UI_LABELS.RestoreAllBundled;q(this.library,'[data-restore-selected]').textContent=UI_LABELS.RestoreSelectedDeletedItems;
    q(this.library,'[data-restore-bundled]').onclick=()=>this.openBulkRecovery(true);q(this.library,'[data-restore-selected]').onclick=()=>this.openBulkRecovery(false);
    const purge=q(this.library,'[data-purge-selected]');purge.title=UI_LABELS.DeleteTitleCase+' selected items permanently';purge.setAttribute('aria-label',purge.title);purge.onclick=()=>this.openBulkPurge();
    q(this.library,'[data-items]').insertAdjacentHTML('beforebegin','<p data-recovery-selection hidden role="status"></p>');
    q(this.purge,'p').insertAdjacentHTML('afterend','<ul data-recovery-items></ul>');
    this.library.addEventListener('close',()=>{if(!this.library.open){this.deletedSelection=new Set();this.deletedAnchor=null;}});
    this.purge.addEventListener('close',()=>{if(!this.purge.open){this.bulkCapture=null;q(this.purge,'[data-recovery-items]').replaceChildren();}});
  }
  selectDeletedItem(entry,event={}) {
    if(this.working||this.client.unresolved||this.view!=='deleted')return;
    const selection=libraryDeletedSelection(this.pageEntries,this.deletedSelection||[],entry.id,{toggle:event.ctrlKey||event.metaKey,range:event.shiftKey,anchor:this.deletedAnchor});
    return this.run(this.library,async valid=>{
      const detail=await libraryDetail(this.client,entry);valid();if(detail.id!==entry.id||detail.revision!==entry.revision||!libraryTrashed(detail)||Boolean(detail.is_original)!==Boolean(entry.is_original))throw libraryError('stale_revision');
      const page=await this.client.page('page_items',{category_id:this.pageScope.category_id,trashed:true,limit:1});valid();if(page.generation!==this.pageScope.generation)throw libraryError('stale_generation');
      this.deletedSelection=new Set(selection.identities);this.deletedAnchor=selection.anchor;this.selected=this.deletedSelection.has(detail.id)?detail:null;
      for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed',String(this.deletedSelection.has(row.dataset.item)));
      if(this.selected)this.board(q(this.library,'[data-detail]'),detail.message);else q(this.library,'[data-detail]').replaceChildren();
    });
  }
  openBulkRecovery(bundled=false) {return this.openBulkDeleted(bundled,false);}
  openBulkPurge() {return this.openBulkDeleted(false,true);}
  openBulkDeleted(bundled,permanent) {
    if(this.working||this.client.unresolved||this.view!=='deleted')return;
    return this.run(this.library,async valid=>{
      let entries,generation;const invalid=permanent?'invalid_deleted_selection':'invalid_recovery_selection';
      if(bundled){const snapshot=await this.client.deletedOriginals();valid();entries=snapshot.entries;generation=snapshot.generation;}
      else{entries=this.pageEntries.filter(entry=>this.deletedSelection?.has(entry.id));if(entries.length!==(this.deletedSelection?.size||0))throw libraryError(invalid);generation=this.pageScope.generation;const page=await this.client.page('page_items',{category_id:this.pageScope.category_id,trashed:true,limit:1});valid();if(page.generation!==generation)throw libraryError('stale_generation');}
      if(!entries.length){if(!bundled)throw libraryError(invalid);q(this.library,'[data-status]').textContent='No deleted bundled graphics to restore.';return;}
      if(entries.length>LIBRARY_RECOVERY_LIMIT||new Set(entries.map(entry=>entry.id)).size!==entries.length)throw libraryError(invalid);
      this.bulkCapture=Object.freeze({command:permanent?'purge_selected':'restore_selected',generation,entries:Object.freeze(entries.map(entry=>Object.freeze({id:entry.id,name:entry.name,is_original:entry.is_original===true})))});
      this.purgeMode='restore-selected';this.purge.setAttribute('aria-label','Restore deleted items?');q(this.purge,'h2').textContent='Restore deleted items?';q(this.purge,'[data-submit]').textContent=UI_LABELS.RestoreSelectedDeletedItems;
      q(this.purge,'p').textContent=`Restore exactly these ${entries.length} items in one action. ${bundled?'All recoverable bundled originals across all categories are included. ':''}${entries.some(entry=>entry.is_original)?'Restoring originals can move their active saved replacements to Deleted. Selected user copies are restored after originals, with unused names. ':''}Name collisions receive a recovery suffix; newer items are never overwritten. Nothing is published.`;
      if(permanent){this.purgeMode='purge-selected';this.purge.setAttribute('aria-label','Permanently delete selected items?');q(this.purge,'h2').textContent='Permanently delete selected items?';q(this.purge,'[data-submit]').textContent=UI_LABELS.DeleteTitleCase;
        q(this.purge,'p').textContent=`Permanently delete exactly these ${entries.length} selected items on this page. Saved board contents cannot be recovered. Bundled originals are removed from Deleted, not their installed package or reserved names. Active replacements and all unselected items are unchanged. Nothing is published.`;}
      q(this.purge,'[data-recovery-items]').replaceChildren(...entries.map(entry=>{const row=document.createElement('li');row.textContent=entry.name+(entry.is_original?' · bundled original':' · saved board');return row;}));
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
    // The receipt count is authoritative even if a later inspection fails.
    q(this.library,'[data-status]').textContent=`Restored ${result.affected} items. Refresh to inspect their current names.`;
    try{await this.categories(this.library,null,valid);await this.items(null,valid);
      if(capture){const names=[];for(const entry of capture.entries){const item=await libraryDetail(this.client,entry);valid();names.push(item.name);}q(this.library,'[data-status]').textContent=`Restored ${result.affected} items. Current names: ${names.join('; ')}`;}
    }catch{valid();q(this.library,'[data-error]').textContent='Restore committed, but the display refresh could not finish. Refresh Library; do not repeat the restore.';}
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
    q(this.library,'[data-status]').textContent=`Permanently deleted ${result.affected} items. Nothing was published.`;
    try{await this.categories(this.library,null,valid);await this.items(null,valid);}
    catch{valid();q(this.library,'[data-error]').textContent='Deletion committed, but the display refresh could not finish. Refresh Library; do not repeat the deletion.';}
  }
  installGraphicColors() {
    const host=document.createElement('div');host.className='graphic-colors';host.style.visibility='hidden';host.style.minHeight='128px';host.style.marginTop='12px';
    q(this.library,'.library-detail').before(host);this.graphicColors=host;
    const style=document.createElement('style');style.textContent='.graphic-color-options{display:flex;gap:18px;align-items:center;padding:8px;border:1px solid var(--divider-color);border-radius:6px}.graphic-color-options label{display:flex;gap:6px;align-items:center;margin:0;min-height:30px}.graphic-color-options input[type="radio"]{width:16px;height:16px;min-height:16px;padding:0;accent-color:var(--primary-color)}.graphic-swatches{display:flex;gap:4px}.graphic-swatches[hidden]{display:none}.graphic-color-options button{position:relative;padding:4px;min-width:30px;min-height:32px}.graphic-color-options .cell{display:block;width:16px;height:24px}.graphic-density-label{display:block;margin-top:12px}.graphic-colors input[type="range"]{box-sizing:border-box;min-height:30px;padding:0;width:100%;accent-color:var(--primary-color)}.graphic-color-tooltip{display:none;position:absolute;bottom:100%;left:50%;transform:translateX(-50%);z-index:2;background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:6px;padding:10px}.graphic-color-tooltip .cell{width:32px;height:48px;margin:0 auto 6px}.graphic-color-options button:hover .graphic-color-tooltip,.graphic-color-options button:focus-visible .graphic-color-tooltip{display:block}';this.workspace.shadowRoot.append(style);
    this.library.addEventListener('close',()=>{if(!this.library.open){this.patternPreview=null;host.style.visibility='hidden';this.syncGraphicPatternControls();}});
  }
  isGraphicPattern() {return this.view==='graphics'&&this.selected?.is_original===true&&this.selected.color_pattern===true&&!libraryTrashed(this.selected);}
  ensureGraphicPatternControls() {
    if(this.patternControls)return;
    const label=document.createElement('div');label.className='field-label';label.textContent=UI_LABELS.GraphicColorMode;const options=document.createElement('div');options.className='graphic-color-options';options.setAttribute('role','group');options.setAttribute('aria-label',UI_LABELS.GraphicColorMode);
    const radio=(mode,text,tooltip)=>{const wrapper=document.createElement('label'),input=document.createElement('input'),caption=document.createElement('span');input.type='radio';input.name='library-color-mode';input.dataset.patternMode=mode;input.setAttribute('aria-label',text);wrapper.title=tooltip;caption.textContent=text;wrapper.append(input,caption);options.append(wrapper);input.onchange=()=>{if(input.checked)this.configureGraphicPattern({randomColors:mode==='random'});};return input;};
    const random=radio('random',UI_LABELS.Random,UI_LABELS.GraphicRandomColorsTooltip),solid=radio('solid',UI_LABELS.Solid,UI_LABELS.GraphicSolidColorsTooltip),swatches=document.createElement('div');swatches.className='graphic-swatches';const buttons=[];
    for(const color of PATTERN_COLORS){const button=document.createElement('button');button.dataset.graphicColor=color;button.setAttribute('aria-label',color);const bit=document.createElement('span');bit.className='cell';bit.dataset.color=color;bit.setAttribute('aria-hidden','true');const tooltip=document.createElement('span');tooltip.className='graphic-color-tooltip';tooltip.setAttribute('aria-hidden','true');const large=document.createElement('span');large.className='cell';large.dataset.color=color;const name=document.createElement('span');name.textContent=color;tooltip.append(large,name);button.append(bit,tooltip);button.onclick=()=>this.selectGraphicColor(color);swatches.append(button);buttons.push(button);}
    options.append(swatches);const densityLabel=document.createElement('div');densityLabel.className='graphic-density-label field-label';densityLabel.textContent=UI_LABELS.GraphicDensity;
    const range=document.createElement('input');range.type='range';range.min='0';range.max='100';range.step='any';range.dataset.patternDensity='';range.setAttribute('aria-label',UI_LABELS.GraphicDensity);range.title=UI_LABELS.GraphicDensityTooltip;range.oninput=()=>this.configureGraphicPattern({percent:range.valueAsNumber});
    const ticks=document.createElement('datalist');ticks.id='library-density-ticks';range.setAttribute('list',ticks.id);for(let value=0;value<=100;value+=10){const option=document.createElement('option');option.value=String(value);ticks.append(option);}
    this.patternControls={random,solid,swatches,buttons,range};this.graphicColors.append(label,options,densityLabel,range,ticks);
  }
  syncGraphicPatternControls() {
    if(!this.patternControls)return;const controls=this.patternControls,state=this.patternState,disabled=this.working||this.client.unresolved||!this.library.open||!this.isGraphicPattern();
    controls.random.disabled=controls.solid.disabled=controls.range.disabled=disabled;
    controls.random.checked=state?.randomColors===true;controls.solid.checked=!controls.random.checked;controls.swatches.hidden=controls.random.checked;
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
  async drawItems(valid) {
    this.clearSelection();this.galleryReady=false;const graphics=this.view==='graphics',list=q(this.library,'[data-items]');list.classList.toggle('thumbnail-list',graphics);
    const entries=graphics?this.pageEntries.slice(this.galleryOffset,this.galleryOffset+LIBRARY_THUMBNAILS):this.pageEntries;
    const buttons=entries.map(item=>this.itemButton(item));list.replaceChildren(...buttons);q(this.library,'[data-carousel-position]').textContent=entries.length?`Page thumbnails ${this.galleryOffset+1}–${this.galleryOffset+entries.length} of ${this.pageEntries.length}`:'No thumbnails';
    if(graphics){for(const button of buttons){button.disabled=true;button.textContent+=' — thumbnail unavailable until verified';}const items=await libraryThumbnails(this.client,entries,this.pageScope,valid);valid();
      items.forEach((item,index)=>{const thumbnail=document.createElement('span');thumbnail.className='board';thumbnail.dataset.thumbnail='';this.board(thumbnail,item.message);thumbnail.setAttribute('aria-hidden','true');const label=document.createElement('span');label.className='item-label';label.textContent=item.name;buttons[index].replaceChildren(thumbnail,label);});}
    this.galleryReady=true;
  }
  async mutation(command,args,valid) {if(['delete','hide_original'].includes(command))this.undoOwner=this.librarySession;const result=await this.client.mutate(command,args);valid();this.recordResult(command,result);return result;}
  recordResult(command,result) {const nonce=this.client.pending?.reserved.nonce;if(this.handled===nonce)return;this.handled=nonce;if(['delete','hide_original'].includes(command)&&this.library.open&&this.undoOwner===this.librarySession){this.undo.push(command==='hide_original'?{...result.references[0],is_original:true}:result.references[0]);if(this.undo.length>5)this.undo.shift();}}
  undoDelete() {return this.run(this.library,async valid=>{
    const deleted=this.undo.at(-1);if(!deleted)return;
    // Re-read before undo. A hidden original linked to a saved replacement needs
    // explicit recovery review, never an undo that silently archives that save.
    const item=await libraryDetail(this.client,deleted);valid();if(item.revision!==deleted.revision||!libraryTrashed(item))throw libraryError('stale_revision');
    if(item.is_original&&item.replacement_id)throw libraryError('stale_catalog_review');
    const page=item.is_original?await this.client.page('page_items',{trashed:true,limit:1}):null;valid();
    const action=libraryItemCommand('restore',item,page?.generation);await this.mutation(action.command,action.args,valid);this.undo.pop();
    const restored=await libraryDetail(this.client,item);valid();q(this.library,'[data-status]').textContent='Restored: '+restored.name;await this.categories(this.library,null,valid);await this.items(null,valid);
  });}
  openItemConfirmation(command) {
    if(this.working||!this.selected)return;this.bulkCapture=null;q(this.purge,'[data-recovery-items]')?.replaceChildren();this.purgeMode=command;this.purgeTarget=this.selected;this.confirmGeneration=this.pageScope.generation;
    const restore=command==='restore',title=restore?'Restore bundled original?':'Delete permanently?';this.purge.setAttribute('aria-label',title);q(this.purge,'h2').textContent=title;q(this.purge,'[data-submit]').textContent=restore?'Restore original':'Delete permanently';q(this.purge,'p').textContent=restore?'Restore the installed original. Any active saved replacement will be moved to Deleted, where it remains recoverable. Nothing is published.':this.selected.is_original?'Remove this original from Deleted. Its bundled name remains reserved; installed package content is not erased.':'The selected item cannot be recovered after this deletion.';
    this.show(this.purge);q(this.purge,'[data-close]').focus();
  }
  async changeItem(command,expected=null) {if(command==='restore'&&this.selected?.is_original){this.openItemConfirmation('restore');return;}return this.run(this.library,async valid=>{const selected=expected?await this.readLibraryContext(expected,valid):this.selected,action=libraryItemCommand(command,selected,this.pageScope.generation),rows=[...this.library.querySelectorAll('[data-item]')],index=Math.max(0,rows.findIndex(row=>row.dataset.item===selected.id)),offset=this.galleryOffset;await this.mutation(action.command,action.args,valid);if(command==='restore'){const restored=await libraryDetail(this.client,selected);valid();q(this.library,'[data-status]').textContent='Restored: '+restored.name;}await this.categories(this.library,null,valid);await this.items(null,valid,offset);if(command==='delete'){const remaining=[...this.library.querySelectorAll('[data-item]')],gallery=q(this.library,'[data-items]');gallery.tabIndex=-1;this.focusAfterElement=remaining[Math.min(index,remaining.length-1)]||gallery;}});}
  openEdit(mode) {if(this.working||!this.selected||(mode==='rename'&&this.selected.is_original))return;this.editMode=mode;this.editTarget=this.selected;this.editGeneration=this.pageScope.generation;q(this.edit,'[data-library-name]').value=this.selected.name;q(this.edit,'[data-rename-field]').hidden=mode!=='rename';q(this.edit,'[data-move-field]').hidden=mode!=='move';q(this.edit,'[data-category]').replaceChildren(new Option('Saved',this.savedId));this.show(this.edit);q(this.edit,mode==='rename'?'[data-library-name]':'[data-category]').focus();if(mode==='move')this.run(this.edit,async valid=>{await this.categories(this.edit,null,valid);const category=await this.client.get(this.editTarget.category_id,'get_category');valid();const select=q(this.edit,'[data-category]');if(![...select.options].some(option=>option.value===category.id))select.insertBefore(new Option(category.name,category.id),[...select.options].find(option=>option.value===this.savedId));select.value=category.id;});}
  openCategory(mode,expected=null) {return this.run(this.library,async valid=>{
    const identity=expected?.id??q(this.library,'[data-category]').value;if(!identity||identity===this.savedId)throw libraryError('protected_category');
    const category=expected?await this.readLibraryContext(expected,valid):await this.client.get(identity,'get_category');valid();
    if(mode==='rename'){this.categoryTarget=category;q(this.categoryEdit,'[data-library-name]').value=category.name;this.show(this.categoryEdit);q(this.categoryEdit,'[data-library-name]').focus();return;}
    const page=await this.client.page('page_items',{category_id:identity,trashed:false,limit:1});valid();
    if(expected&&page.generation!==expected.generation)throw libraryError('stale_generation');
    const target={identity,revision:category.revision,generation:page.generation};
    if(page.entries.length===0){await this.mutation('delete_category',{...target,disposition:'empty'},valid);await this.refreshCategory(valid);return;}
    this.categoryTarget=target;q(this.categoryDelete,'[data-category-summary]').textContent='Remove “'+category.name+'” and choose what happens to its active boards:';this.show(this.categoryDelete);q(this.categoryDelete,'[data-close]').focus();
  });}
  async refreshCategory(valid) {q(this.library,'[data-category]').value='';await this.categories(this.library,null,valid);await this.items(null,valid);}
  reorder(kind,direction) {this.run(this.library,async valid=>{
    const category=q(this.library,'[data-category]').value,selected=this.selected;
    if(!category||this.view==='deleted'||(kind==='item'&&!selected))throw libraryError('invalid_order');
    const snapshot=await libraryOrder(this.client,kind==='category'?'page_categories':'page_items',kind==='category'?{}:{category_id:category,trashed:false},valid);
    if(kind==='item'&&snapshot.entries.find(entry=>entry.id===selected.id)?.revision!==selected.revision)throw libraryError('stale_revision');
    const identities=moveLibraryIdentity(snapshot.entries,kind==='category'?category:selected.id,direction,kind==='category'?this.savedId:null);
    if(!identities){q(this.library,'[data-status]').textContent='Already at the edge of the movable order.';return;}
    await this.mutation(kind==='category'?'reorder_categories':'reorder_items',{...(kind==='item'?{category_id:category}:{}),identities,generation:snapshot.generation},valid);
    if(kind==='category')await this.categories(this.library,null,valid);await this.items(null,valid);q(this.library,'[data-status]').textContent='Order saved. Nothing was published.';
  });}
  async confirmRecovered(dialog,result,valid) {const command=this.client.pending.descriptor.command;this.recordResult(command,result);q(dialog,'[data-status]').textContent='Original operation committed.';if(['create','overwrite','replace_original'].includes(command)&&this.save.open){this.saved();return;}if(this.library.open){if(command==='purge_selected'){const capture=this.bulkCapture?.command==='purge_selected'?this.bulkCapture:{entries:this.client.pending.descriptor.arguments.identities.map(id=>({id}))};this.bulkCapture=null;await this.finishBulkPurge(result,valid,capture);if(this.purge.open)this.purge.close();return;}if(command==='restore_selected'){const capture=this.bulkCapture;this.bulkCapture=null;await this.finishBulkRecovery(result,valid,capture);if(this.purge.open)this.purge.close();return;}if(command==='restore'&&result.references[0]){const restored=await this.client.get(result.references[0].id);valid();q(dialog,'[data-status]').textContent='Restored: '+restored.name;}if(['rename_category','delete_category'].includes(command))await this.refreshCategory(valid);else{if(['add_category','reorder_categories','move_to_new_category','move_graphic_to_new_category','restore_original'].includes(command))await this.categories(this.library,null,valid);await this.items(null,valid);}if([this.edit,this.purge,this.categoryEdit,this.categoryDelete].includes(dialog))dialog.close();}}
}
