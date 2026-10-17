// Permanent user-only Library. The disconnected demo owns a separate adapter;
// neither this panel nor its client uses a board command or browser persistence.
import {LibraryClient,libraryError} from './library-client.js';
import {LibraryNames} from './library-names.js';

const ERRORS={invalid_library_name:'Enter a name containing 1–80 UTF-16 units after trimming.',duplicate_name:'That name already exists for this board type. Refresh the collision preview before choosing Overwrite.',duplicate_category:'That category already exists.',stale_revision:'This item changed. Refresh and select it again.',stale_generation:'The Library changed. Refresh before continuing.',stale_page:'The Library changed. Return to the first page.',category_missing:'That category is no longer available.',item_missing:'That item is no longer available.',item_gone:'That item was permanently deleted.',library_busy:'Another Library operation is finishing. Try again when it completes.',library_action_pending:'An earlier operation is unresolved. Check its outcome first.',operation_expired:'The original receipt expired. Inspect Saved and Deleted before any new action. This action will not be replayed.',invalid_operation_token:'The original receipt is unavailable in this collection. No action was replayed.',library_session_changed:'The connection changed. Check the original outcome before retrying.',unauthorized:'Administrator access is required.'};
const q=(root,selector)=>root.querySelector(selector);
export const LIBRARY_THUMBNAILS=4;
Object.assign(ERRORS,{protected_category:'Saved must remain last and cannot be renamed or removed.',category_not_empty:'This category now contains items. Close and review its removal again.',invalid_order:'The complete order could not be validated. Refresh before trying again.',operation_too_large:'This ordering action exceeds the 5000-identity request budget. Nothing was reordered; Library content is not limited or removed.'});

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

// One visible window only: no collection-wide payload cache or background queue.
// Recheck the page generation after the sequential reads before rendering any.
export async function libraryThumbnails(client,entries,scope,valid) {
  if(entries.length>LIBRARY_THUMBNAILS)throw libraryError('invalid_library_request');
  const items=[];
  for(const entry of entries){const item=await client.get(entry.id);valid();if(item.id!==entry.id||item.revision!==entry.revision||item.trashed!==scope.trashed||(scope.category_id&&item.category_id!==scope.category_id))throw libraryError('stale_revision');items.push(item);}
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
    this.overwrite=this.dialog('Overwrite existing board',`<h3 data-existing-name></h3><div class="board" data-existing></div><p>The previous version will remain recoverable in Deleted. The existing name, category and position are retained.</p><footer><button data-close>Cancel</button><button data-submit class="primary">Overwrite</button></footer>`);
    this.library=this.dialog('Library',`<p>User-saved boards only. Bundled graphics are not installed yet.</p><div class="library-tabs"><button data-view="saved">Saved</button><button data-view="deleted">Deleted</button><button data-refresh-library>Refresh</button></div>${category}<div data-items class="saved-list" aria-label="Library items"></div><p data-empty></p><div class="paging"><button data-first>First items</button><button data-next>Next items</button></div><div class="library-detail"><div class="board" data-detail></div><p>Preview</p></div><label>New category<input data-category-name maxlength="80" aria-label="New category name"></label><button data-add-category>Add category</button><footer><button data-rename>Rename</button><button data-move>Move</button><button data-delete>Delete</button><button data-restore>Restore</button><button data-purge>Delete permanently</button><button data-close>Close</button><button data-load class="primary">use in playground</button></footer>`,'data-permanent-library');
    this.purge=this.dialog('Delete permanently?',`<p>The selected item cannot be recovered after this deletion.</p><footer><button data-close>Cancel</button><button data-submit>Delete permanently</button></footer>`);
    this.edit=this.dialog('Edit saved board',`<label data-rename-field>Name<input data-library-name maxlength="80" aria-label="Rename saved board"></label><div data-move-field>${category}</div><footer><button data-close>Cancel</button><button data-submit>Apply</button></footer>`);
    this.categoryEdit=this.dialog('Rename category',`<label>Name<input data-library-name maxlength="80" aria-label="Rename category"></label><footer><button data-close>Cancel</button><button data-submit>Rename category</button></footer>`);
    this.categoryDelete=this.dialog('Remove category',`<p data-category-summary></p><p>Keep items moves active boards to Saved. Delete items archives them in Deleted, where restoring a board can recreate this category. Already-deleted boards are unchanged. This group is not part of the five single-board undos.</p><footer><button data-close>Cancel</button><button data-keep-category>Keep items</button><button data-submit>Delete items</button></footer>`);
    this.pageEntries=[];this.galleryOffset=0;this.galleryReady=false;
    const galleryStyle=document.createElement('style');galleryStyle.textContent='.durable-library .saved-list.thumbnail-list{grid-template-columns:repeat(4,minmax(0,1fr));max-height:none;align-items:stretch}.durable-library .thumbnail-list button{min-width:0;padding:8px;display:grid;gap:8px;align-content:start;text-align:center}.durable-library .thumbnail-list .board{box-sizing:border-box;gap:1px;padding:3px;pointer-events:none}.durable-library .thumbnail-list .cell{font-size:clamp(3px,3cqw,10px)}.durable-library .thumbnail-list .item-label{overflow-wrap:anywhere;min-width:0}.durable-library [data-carousel][hidden]{display:none}';workspace.shadowRoot.append(galleryStyle);
    q(this.library,'[data-view="saved"]').insertAdjacentHTML('beforebegin','<button data-view="graphics">Graphics</button>');
    q(this.library,'[data-items]').insertAdjacentHTML('afterend','<div class="paging" data-carousel hidden aria-label="Thumbnail navigation"><button data-carousel-prev>Previous thumbnails</button><span data-carousel-position role="status"></span><button data-carousel-next>Next thumbnails</button></div>');
    for(const [selector,direction] of [['[data-carousel-prev]',-1],['[data-carousel-next]',1]])q(this.library,selector).onclick=()=>this.run(this.library,async valid=>{const offset=this.galleryOffset+direction*LIBRARY_THUMBNAILS;if(offset<0||offset>=this.pageEntries.length)return;this.galleryOffset=offset;await this.drawItems(valid);this.focusAfter=this.library;});
    this.library.addEventListener('close',()=>{if(!this.library.open){this.pageEntries=[];this.pageScope=null;this.galleryOffset=0;this.galleryReady=false;}});
    q(this.library,'[data-category]').closest('label').insertAdjacentHTML('afterend','<div class="paging" aria-label="Category actions"><button data-category-rename>Rename category</button><button data-category-remove>Remove category</button><button data-category-up>Category up</button><button data-category-down>Category down</button></div>');
    q(this.library,'[data-items]').insertAdjacentHTML('beforebegin','<div class="paging" aria-label="Item ordering"><button data-item-up>Item up</button><button data-item-down>Item down</button><span>Select a category to reorder its saved boards.</span></div>');
    q(this.library,'[data-category-rename]').onclick=()=>this.openCategory('rename');q(this.library,'[data-category-remove]').onclick=()=>this.openCategory('remove');
    q(this.categoryEdit,'[data-library-name]').oninput=()=>this.buttons();q(this.categoryEdit,'[data-submit]').onclick=()=>this.run(this.categoryEdit,async valid=>{await this.mutation('rename_category',{identity:this.categoryTarget.id,revision:this.categoryTarget.revision,name:this.names.normalize(q(this.categoryEdit,'[data-library-name]').value)},valid);await this.refreshCategory(valid);this.categoryEdit.close();});
    for(const [selector,disposition] of [['[data-keep-category]','keep'],['[data-submit]','delete']])q(this.categoryDelete,selector).onclick=()=>this.run(this.categoryDelete,async valid=>{await this.mutation('delete_category',{...this.categoryTarget,disposition},valid);await this.refreshCategory(valid);this.categoryDelete.close();});
    for(const kind of ['category','item'])for(const [direction,delta] of [['up',-1],['down',1]])q(this.library,`[data-${kind}-${direction}]`).onclick=()=>this.reorder(kind,delta);
    this.openButton.onclick=()=>this.openLibrary();this.saveButton.onclick=()=>this.openSave();
    for(const dialog of [this.save,this.library,this.edit]){for(const [selector,next] of [['[data-category-first]',false],['[data-category-next]',true]])q(dialog,selector).onclick=()=>this.run(dialog,async valid=>{await this.categories(dialog,next?dialog.categoryNext:null,valid);if(dialog===this.library)await this.items(null,valid);});}
    q(this.save,'[data-library-name]').oninput=()=>this.buttons();q(this.save,'[data-submit]').onclick=()=>this.saveDraft();
    q(this.overwrite,'[data-submit]').onclick=()=>this.run(this.overwrite,async valid=>{this.checkCapture();await this.mutation('overwrite',{identity:this.target.id,revision:this.target.revision,message:this.capture.message},valid);this.saved();});
    for(const button of this.library.querySelectorAll('[data-view]'))button.onclick=()=>this.run(this.library,async valid=>{this.view=button.dataset.view;await this.items(null,valid);});
    q(this.library,'[data-category]').onchange=()=>this.run(this.library,valid=>this.items(null,valid));
    q(this.library,'[data-refresh-library]').onclick=()=>this.run(this.library,valid=>this.items(null,valid));q(this.library,'[data-first]').onclick=()=>this.run(this.library,valid=>this.items(null,valid));q(this.library,'[data-next]').onclick=()=>this.run(this.library,valid=>this.items(this.itemNext,valid));
    q(this.library,'[data-category-name]').oninput=()=>this.buttons();q(this.library,'[data-add-category]').onclick=()=>this.run(this.library,async valid=>{const name=this.names.normalize(q(this.library,'[data-category-name]').value);await this.mutation('add_category',{name},valid);q(this.library,'[data-category-name]').value='';await this.categories(this.library,null,valid);await this.items(null,valid);});
    q(this.library,'[data-delete]').onclick=()=>this.changeItem('delete');q(this.library,'[data-restore]').onclick=()=>this.changeItem('restore');
    q(this.library,'[data-purge]').onclick=()=>{this.purgeTarget=this.selected;this.show(this.purge);q(this.purge,'[data-close]').focus();};
    q(this.purge,'[data-submit]').onclick=()=>this.run(this.purge,async valid=>{await this.mutation('purge',{identity:this.purgeTarget.id,revision:this.purgeTarget.revision},valid);await this.items(null,valid);this.purge.close();});
    for(const mode of ['rename','move'])q(this.library,`[data-${mode}]`).onclick=()=>this.openEdit(mode);
    q(this.edit,'[data-library-name]').oninput=()=>this.buttons();q(this.edit,'[data-submit]').onclick=()=>this.run(this.edit,async valid=>{const args={identity:this.editTarget.id,revision:this.editTarget.revision};if(this.editMode==='rename')args.name=this.names.normalize(q(this.edit,'[data-library-name]').value);else args.category_id=q(this.edit,'[data-category]').value;await this.mutation(this.editMode,args,valid);await this.items(null,valid);this.edit.close();});
    q(this.library,'[data-load]').onclick=()=>this.run(this.library,async valid=>{const item=await this.client.get(this.selected.id);valid();if(item.trashed||item.revision!==this.selected.revision)throw libraryError('stale_revision');this.workspace.edit(()=>this.workspace.draft.load(item.message,this.workspace.values));this.loaded=true;this.library.close();});
    this.library.onkeydown=event=>{if(event.target.matches('input,textarea,select')||this.working)return;if(event.key==='Delete'&&this.selected&&this.view!=='deleted'){event.preventDefault();this.changeItem('delete');}else if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='z'){event.preventDefault();const deleted=this.undo.at(-1);if(deleted)this.run(this.library,async valid=>{try{await this.mutation('restore',{identity:deleted.id,revision:deleted.revision},valid);}catch(error){if(['stale_revision','item_gone','item_missing'].includes(error.code))this.undo.pop();throw error;}this.undo.pop();const restored=await this.client.get(deleted.id);valid();q(this.library,'[data-status]').textContent='Restored: '+restored.name;await this.items(null,valid);});}};
  }
  connect(hass) {if(this.client.hass?.connection!==hass.connection){this.reset();}this.client.connect(hass);this.openButton.disabled=this.saveButton.disabled=false;this.openButton.title='Open permanent Library';this.saveButton.title='Save the complete Preview to the permanent Library';}
  disconnect() {this.reset();this.client.disconnect();this.openButton.disabled=this.saveButton.disabled=true;}
  reset() {this.epoch++;this.resetting=true;for(const dialog of [this.categoryEdit,this.categoryDelete,this.purge,this.overwrite,this.edit,this.save,this.library]){if(dialog.open){dialog.suppressClose=true;dialog.close();}}this.resetting=false;this.capture=this.target=this.selected=this.categoryTarget=null;this.undo=[];}
  dialog(title,body,attribute) {
    const dialog=document.createElement('dialog');dialog.className='durable-library';dialog.setAttribute('aria-label',title);if(attribute)dialog.setAttribute(attribute,'');dialog.innerHTML='<h2></h2>'+body+'<p data-error class="error" role="alert"></p><p data-status role="status"></p><div class="outcome"><button data-retry-library>Retry Library</button><button data-reconcile>Check original outcome</button><button data-retry-original>Retry original action</button></div>';q(dialog,'h2').textContent=title;
    q(dialog,'[data-close]').onclick=()=>dialog.close();dialog.oncancel=event=>{if(this.working)event.preventDefault();};
    dialog.onclose=()=>{const suppress=dialog.suppressClose;dialog.suppressClose=false;if(dialog.open)return;this.epoch++;for(const input of dialog.querySelectorAll('input'))input.value='';q(dialog,'[data-error]').textContent=q(dialog,'[data-status]').textContent='';if(dialog===this.library){this.undo=[];this.selected=null;q(dialog,'[data-items]').replaceChildren();q(dialog,'[data-detail]').replaceChildren();}if(dialog===this.save)this.capture=null;if(dialog===this.overwrite){this.target=null;q(dialog,'[data-existing]').replaceChildren();q(dialog,'[data-existing-name]').textContent='';}if(dialog===this.edit)this.editTarget=null;if(dialog===this.purge)this.purgeTarget=null;if([this.categoryEdit,this.categoryDelete].includes(dialog)){this.categoryTarget=null;if(dialog===this.categoryDelete)q(dialog,'[data-category-summary]').textContent='';}if(suppress||this.resetting||!this.workspace.isConnected||!this.client.hass)return;const parent=dialog===this.overwrite?this.save:[this.edit,this.purge,this.categoryEdit,this.categoryDelete].includes(dialog)?this.library:null;(parent?.open?q(parent,'[data-close]'):dialog===this.library&&this.loaded?this.workspace.input:dialog===this.library?this.openButton:this.saveButton).focus();};
    q(dialog,'[data-retry-library]').onclick=()=>this.run(dialog,async valid=>{const status=await this.client.status(true);valid();if(status.state!=='ready')throw libraryError(status.error);q(dialog,'[data-status]').textContent='Library storage admitted. Refresh or check the original outcome.';});
    q(dialog,'[data-reconcile]').onclick=()=>this.run(dialog,async valid=>{const result=await this.client.reconcile();valid();if(result.status==='pending'){q(dialog,'[data-status]').textContent='The original operation has not committed. Retry only the original action.';}else await this.confirmRecovered(dialog,result,valid);});
    q(dialog,'[data-retry-original]').onclick=()=>this.run(dialog,async valid=>{const result=await this.client.retryOriginal();valid();await this.confirmRecovered(dialog,result,valid);});
    this.workspace.shadowRoot.append(dialog);return dialog;
  }
  show(dialog) {this.epoch++;q(dialog,'[data-error]').textContent=q(dialog,'[data-status]').textContent='';dialog.showModal();this.focusAfter=dialog;this.buttons();}
  async run(dialog,operation) {
    if(this.working)return;this.working=true;const epoch=this.epoch;const valid=()=>{if(!this.workspace.isConnected||!dialog.open||epoch!==this.epoch)throw libraryError('library_session_changed');};this.buttons();q(dialog,'[data-error]').textContent='';
    try{await operation(valid);}catch(error){if(dialog.open&&epoch===this.epoch)q(dialog,'[data-error]').textContent=ERRORS[error.code]||'Library operation not confirmed. Retry Library if storage is unavailable, then check the original outcome before saving again.';}
    finally{this.working=false;this.buttons();const focus=this.focusAfter;this.focusAfter=null;if(focus?.open&&this.workspace.isConnected){q(focus,[this.save,this.categoryEdit].includes(focus)?'[data-library-name]':focus===this.library?`[data-view="${this.view}"]`:'[data-close]').focus();}}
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
    q(this.edit,'[data-submit]').disabled=this.working||unresolved||(this.editMode==='rename'&&!this.validName(q(this.edit,'[data-library-name]').value));
    for(const dialog of [this.save,this.library,this.edit])q(dialog,'[data-category-next]').disabled=this.working||!dialog.categoryNext;
    q(this.library,'[data-next]').disabled=this.working||!this.itemNext;
    const graphics=this.view==='graphics';q(this.library,'[data-carousel]').hidden=!graphics;
    q(this.library,'[data-carousel-prev]').disabled=this.working||!graphics||this.galleryOffset===0;
    q(this.library,'[data-carousel-next]').disabled=this.working||!graphics||this.galleryOffset+LIBRARY_THUMBNAILS>=this.pageEntries.length;
    for(const row of this.library.querySelectorAll('[data-item]'))row.disabled=this.working||(graphics&&!this.galleryReady);
    for(const action of ['load','delete','restore','purge','rename','move']){const button=q(this.library,`[data-${action}]`),deleted=this.view==='deleted';button.hidden=['restore','purge'].includes(action)?!deleted:deleted;button.disabled=this.working||!this.selected||(action!=='load'&&unresolved);}
  }
  async admitted(valid) {const status=await this.client.status();valid();if(status.state!=='ready')throw libraryError(status.error);}
  async categories(dialog,cursor,valid) {
    const page=await this.client.page('page_categories',{limit:32,cursor});valid();dialog.categoryNext=page.next_cursor;
    const select=q(dialog,'[data-category]'),previous=select.value,previousName=select.selectedOptions[0]?.textContent;const categories=[...(dialog===this.library?[{id:'',name:'All categories'}]:[]),...page.entries.filter(category=>category.id!==this.savedId)];if(previous&&previous!==this.savedId&&previousName&&!categories.some(category=>category.id===previous))categories.push({id:previous,name:previousName});categories.push({id:this.savedId,name:'Saved'});select.replaceChildren(...categories.map(category=>new Option(category.name,category.id)));select.value=categories.some(category=>category.id===previous)?previous:dialog===this.library?'':this.savedId;
  }
  openSave() {if(this.working)return;this.workspace.stopPreview();this.capture={revision:this.workspace.draft.revision,message:structuredClone(this.workspace.draft.message()),load:this.workspace.loadGeneration};q(this.save,'[data-library-name]').value='';q(this.save,'[data-category]').replaceChildren(new Option('Saved',this.savedId));this.show(this.save);q(this.save,'[data-library-name]').focus();this.run(this.save,async valid=>{await this.admitted(valid);await this.categories(this.save,null,valid);});}
  checkCapture() {if(!this.capture||this.capture.revision!==this.workspace.draft.revision||this.capture.load!==this.workspace.loadGeneration)throw libraryError('library_session_changed');}
  saveDraft() {this.run(this.save,async valid=>{this.checkCapture();const name=this.names.normalize(q(this.save,'[data-library-name]').value);const existing=await this.client.find(name);valid();this.checkCapture();if(existing){const category=await this.client.get(existing.category_id,'get_category');valid();this.target=existing;q(this.overwrite,'[data-existing-name]').textContent=existing.name+' · '+category.name;this.board(q(this.overwrite,'[data-existing]'),existing.message);this.show(this.overwrite);q(this.overwrite,'[data-close]').focus();}else{await this.mutation('create',{name,category_id:q(this.save,'[data-category]').value,message:this.capture.message},valid);this.saved();}});}
  saved() {q(this.workspace.shadowRoot,'[data-notice]').textContent='Saved to the permanent Library. Nothing was published.';this.overwrite.close();this.save.close();}
  board(element,message) {this.renderer(element,message.bits.flat(),this.metadata.display,-1,[],'Saved board preview');element.setAttribute('role','img');}
  openLibrary() {if(this.working)return;this.librarySession=(this.librarySession||0)+1;this.view='saved';this.selected=null;this.undo=[];q(this.library,'[data-empty]').textContent='';this.itemNext=null;this.loaded=false;q(this.library,'[data-category-name]').value='';q(this.library,'[data-category]').replaceChildren(new Option('All categories',''),new Option('Saved',this.savedId));this.show(this.library);q(this.library,'[data-view="saved"]').focus();this.run(this.library,async valid=>{await this.admitted(valid);await this.categories(this.library,null,valid);await this.items(null,valid);});}
  async items(cursor,valid) {
    // Invalidate old targets before awaiting a new page, including failed reads.
    this.pageEntries=[];this.pageScope=null;this.itemNext=null;this.galleryOffset=0;this.galleryReady=false;this.clearSelection();q(this.library,'[data-items]').replaceChildren();q(this.library,'[data-empty]').textContent=q(this.library,'[data-carousel-position]').textContent='';
    const select=q(this.library,'[data-category]'),scope={trashed:this.view==='deleted',category_id:select.value||null};const page=await this.client.page('page_items',{limit:32,cursor,...scope});valid();this.itemNext=page.next_cursor;this.pageEntries=page.entries;this.pageScope={...scope,generation:page.generation};
    for(const tab of this.library.querySelectorAll('[data-view]'))tab.setAttribute('aria-pressed',String(tab.dataset.view===this.view));
    await this.drawItems(valid);q(this.library,'[data-empty]').textContent=page.entries.length?'':this.view==='deleted'?'No deleted items in this view.':'No saved boards in this view.';this.focusAfter=this.library;
  }
  clearSelection() {this.selected=null;for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed','false');q(this.library,'[data-detail]').replaceChildren();}
  itemButton(item) {
    const button=document.createElement('button');button.textContent=item.name;button.setAttribute('aria-label',item.name);button.setAttribute('aria-pressed','false');button.dataset.item=item.id;
    button.onclick=()=>this.run(this.library,async valid=>{this.clearSelection();const detail=await this.client.get(item.id);valid();if(detail.id!==item.id||detail.revision!==item.revision||detail.trashed!==(this.view==='deleted'))throw libraryError('stale_revision');this.selected=detail;for(const row of this.library.querySelectorAll('[data-item]'))row.setAttribute('aria-pressed',String(row.dataset.item===item.id));this.board(q(this.library,'[data-detail]'),detail.message);});return button;
  }
  async drawItems(valid) {
    this.clearSelection();this.galleryReady=false;const graphics=this.view==='graphics',list=q(this.library,'[data-items]');list.classList.toggle('thumbnail-list',graphics);
    const entries=graphics?this.pageEntries.slice(this.galleryOffset,this.galleryOffset+LIBRARY_THUMBNAILS):this.pageEntries;
    const buttons=entries.map(item=>this.itemButton(item));list.replaceChildren(...buttons);q(this.library,'[data-carousel-position]').textContent=entries.length?`Page thumbnails ${this.galleryOffset+1}–${this.galleryOffset+entries.length} of ${this.pageEntries.length}`:'No thumbnails';
    if(graphics){for(const button of buttons){button.disabled=true;button.textContent+=' — thumbnail unavailable until verified';}const items=await libraryThumbnails(this.client,entries,this.pageScope,valid);valid();
      items.forEach((item,index)=>{const thumbnail=document.createElement('span');thumbnail.className='board';thumbnail.dataset.thumbnail='';this.board(thumbnail,item.message);thumbnail.setAttribute('aria-hidden','true');const label=document.createElement('span');label.className='item-label';label.textContent=item.name;buttons[index].replaceChildren(thumbnail,label);});}
    this.galleryReady=true;
  }
  async mutation(command,args,valid) {if(command==='delete')this.undoOwner=this.librarySession;const result=await this.client.mutate(command,args);valid();this.recordResult(command,result);return result;}
  recordResult(command,result) {const nonce=this.client.pending?.reserved.nonce;if(this.handled===nonce)return;this.handled=nonce;if(command==='delete'&&this.library.open&&this.undoOwner===this.librarySession){this.undo.push(result.references[0]);if(this.undo.length>5)this.undo.shift();}}
  async changeItem(command) {this.run(this.library,async valid=>{const selected=this.selected;await this.mutation(command,{identity:selected.id,revision:selected.revision},valid);if(command==='restore'){const restored=await this.client.get(selected.id);valid();q(this.library,'[data-status]').textContent='Restored: '+restored.name;}await this.items(null,valid);});}
  openEdit(mode) {if(this.working||!this.selected)return;this.editMode=mode;this.editTarget=this.selected;q(this.edit,'[data-library-name]').value=this.selected.name;q(this.edit,'[data-rename-field]').hidden=mode!=='rename';q(this.edit,'[data-move-field]').hidden=mode!=='move';q(this.edit,'[data-category]').replaceChildren(new Option('Saved',this.savedId));this.show(this.edit);q(this.edit,mode==='rename'?'[data-library-name]':'[data-category]').focus();if(mode==='move')this.run(this.edit,async valid=>{await this.categories(this.edit,null,valid);const category=await this.client.get(this.editTarget.category_id,'get_category');valid();const select=q(this.edit,'[data-category]');if(![...select.options].some(option=>option.value===category.id))select.insertBefore(new Option(category.name,category.id),[...select.options].find(option=>option.value===this.savedId));select.value=category.id;});}
  openCategory(mode) {this.run(this.library,async valid=>{
    const identity=q(this.library,'[data-category]').value;if(!identity||identity===this.savedId)throw libraryError('protected_category');
    const category=await this.client.get(identity,'get_category');valid();
    if(mode==='rename'){this.categoryTarget=category;q(this.categoryEdit,'[data-library-name]').value=category.name;this.show(this.categoryEdit);q(this.categoryEdit,'[data-library-name]').focus();return;}
    const page=await this.client.page('page_items',{category_id:identity,trashed:false,limit:1});valid();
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
  async confirmRecovered(dialog,result,valid) {const command=this.client.pending.descriptor.command;this.recordResult(command,result);q(dialog,'[data-status]').textContent='Original operation committed.';if(['create','overwrite'].includes(command)&&this.save.open){this.saved();return;}if(this.library.open){if(command==='restore'&&result.references[0]){const restored=await this.client.get(result.references[0].id);valid();q(dialog,'[data-status]').textContent='Restored: '+restored.name;}if(['rename_category','delete_category'].includes(command))await this.refreshCategory(valid);else{if(['add_category','reorder_categories'].includes(command))await this.categories(this.library,null,valid);await this.items(null,valid);}if([this.edit,this.purge,this.categoryEdit,this.categoryDelete].includes(dialog))dialog.close();}}
}
