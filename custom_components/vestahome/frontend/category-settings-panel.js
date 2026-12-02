import {setFieldError} from './field-validation.js';
// Settings presentation over the existing Library client, receipts and store.
import {BOARD_LABELS,UI_LABELS,ROTATION_LABELS,boardCategoryDeleteHelp} from './board-labels.js';
import {libraryError} from './library-client.js';
import {libraryOrder,moveLibraryIdentity,insertLibraryIdentity} from './library-panel.js';
import {dialogChrome,savedFeedback,dismissRowEditOnOutsidePointer} from './dialog-chrome.js';
import {categoryNameConflict} from './library-names.js';
import {addCategoryOnEnter,showCategoryNameConflict} from './category-name-feedback.js';
import {editButton,trashButton} from './library-icons.js';
import {SAVE_CATEGORY_ADD,libraryDragPreview,reconcileCategoryRows} from './library-layout.js';
export {reconcileCategoryRows} from './library-layout.js';
import {categoryDeleteReview} from './category-delete-review.js';
import {categoryDropPosition} from './category-order-gesture.js';
export {categoryDropPosition} from './category-order-gesture.js';

const COMMANDS=new Set(['add_category','rename_category','delete_category','reorder_categories']);
const ERRORS={duplicate_category:UI_LABELS.LibraryCategoryNameExists,invalid_library_name:'Enter a category name containing 1–80 UTF-16 units after trimming.',protected_category:'Saved stays last and cannot be renamed or removed.',stale_generation:'The Library changed. Refresh before continuing.',stale_revision:'This category changed. Refresh before continuing.',stale_page:'The Library changed. Refresh before continuing.',category_not_empty:'The category changed. Refresh and review removal again.',operation_too_large:'The complete order exceeds the existing request budget. Nothing was reordered.',unauthorized:'Administrator access is required.'};
export class CategorySettingsPanel {
  constructor(settings,{noun='boards',commands=COMMANDS,reorder=true}={}){
    this.noun=noun;this.commands=commands;this.canReorder=reorder;
    this.settings=settings;this.workspace=settings.workspace;this.library=this.workspace.libraryPanel;this.client=this.library.client;
    this.host=settings.q('[data-category-settings]');this.generation=0;this.busy=false;this.page=null;this.editing=null;this.removing=null;
    this.host.innerHTML=`<header><button data-category-add>${UI_LABELS.AddLibraryCategory}</button><button data-category-refresh>${UI_LABELS.DiagnosticsRefresh}</button></header>
      <p class="settings-accessible-help" id="settings-category-drag-help">Drag a category row to reorder. Alt+Up or Alt+Down also moves the focused row. Each explicit action saves immediately. Nothing is published.</p>
      <div data-category-rows class="settings-category-list" aria-label="${UI_LABELS.LibraryCategoriesHeading}"></div>
      <p id="settings-category-error" data-category-error class="error" role="alert"></p><p data-category-status role="status"></p>
      <button data-category-outcome>Check original outcome</button><button data-category-retry>Retry original action</button>`;
    // Footer rehosting must keep each section's controls bound to its owner.
    this.controls=new Map(['add','refresh','rows','error','status','outcome','retry'].map(name=>{const selector='[data-category-'+name+']';return [selector,this.host.querySelector(selector)];}));
    settings.q('[data-category-toolbar]')?.append(this.q('[data-category-add]'));
    this.q('[data-category-add]').dataset.buttonFamily='Primary';
    this.q('[data-category-refresh]').dataset.buttonFamily='Secondary';
    this.q('[data-category-status]').className='muted';
    this.helpId='settings-'+noun+'-category-drag-help';this.q('.settings-accessible-help').id=this.helpId;
    this.q('[data-category-error]').id='settings-'+noun+'-category-error';
    this.create=document.createElement('dialog');this.create.className='durable-library settings-category-create';this.create.dataset.compactCategory='';this.create.dataset.addLibraryCategory='';
    this.create.setAttribute('aria-label',UI_LABELS.AddLibraryCategoryHeading);
    this.create.innerHTML=`<h2>${UI_LABELS.AddLibraryCategoryHeading}</h2><form><input data-category-name maxlength="80" aria-label="${UI_LABELS.CategoryName}"><p data-create-error data-error class="error" role="alert"></p><footer><button type="button" data-create-cancel>${UI_LABELS.Cancel}</button><button type="submit" class="primary">${SAVE_CATEGORY_ADD}</button></footer></form>`;
    this.workspace.shadowRoot.append(this.create);dialogChrome(this.create,'[data-create-cancel]');
    this.create.querySelector('[data-create-cancel]').onclick=()=>this.create.close();
    this.create.querySelector('form').onsubmit=event=>{event.preventDefault();this.add();};
    this.create.querySelector('input').onkeydown=event=>addCategoryOnEnter(event,this.create.querySelector('[type="submit"]'));
    this.create.onclose=()=>{this.create.querySelector('input').value='';this.create.querySelector('[data-create-error]').textContent='';if(this.active())this.q('[data-category-add]').focus();};
    this.q('[data-category-add]').onclick=()=>{if(this.locked())return;this.create.querySelector('[data-create-error]').textContent='';this.create.showModal();this.syncCreateName();this.create.querySelector('input').focus();};
    this.q('[data-category-refresh]').onclick=()=>this.open();
    this.q('[data-category-outcome]').onclick=()=>this.outcome(false);this.q('[data-category-retry]').onclick=()=>this.outcome(true);
    this.host.onkeydown=event=>{if(event.isComposing||event.repeat)return;if(event.key==='Escape'&&this.drag){event.preventDefault();event.stopPropagation();this.clearDrag();}else if(event.key==='Escape'&&(this.editing||this.removing)){event.preventDefault();event.stopPropagation();this.editing=this.removing=null;this.draw();}};
    this.create.querySelector('input').oninput=()=>this.syncCreateName();
    dismissRowEditOnOutsidePointer(this.settings.dialog,{
      row:()=>[...this.host.querySelectorAll('[data-category-id]')].find(row=>row.dataset.categoryId===this.editing),
      blocked:()=>!this.active()||this.locked()||this.create.open,
      cancel:()=>{this.editing=null;this.q('[data-category-error]').textContent='';this.draw();}
    });
    this.lock();
  }
  q(selector){return this.controls?.get(selector)||this.host.querySelector(selector)||this.settings.q(selector);}
  get protectedId(){return this.library.savedId;}
  active(){return this.settings.dialog.open&&this.settings.pageName==='categories'&&this.workspace.isConnected;}
  locked(){return this.busy||this.library.working||this.client.busy||this.client.unresolved;}
  managementLocked(){return this.locked()||this.page?.canManage===false;}
  close(){this.generation++;if(this.review?.open)this.review.close();this.clearDrag();this.editing=this.removing=null;this.page=null;this.categoryRows?.clear();this.q('[data-category-rows]').replaceChildren();if(this.create.open)this.create.close();this.q('[data-category-error]').textContent=this.q('[data-category-status]').textContent='';}
  clearDropMarkers(){for(const row of this.host.querySelectorAll('[data-category-id]'))delete row.dataset.categoryDrop;}
  clearDrag(){this.dragPreview?.();this.dragPreview=null;this.drag=null;this.clearDropMarkers();for(const row of this.host.querySelectorAll('[data-category-id]'))row.classList?.remove('category-dragging');}
  lock(){
    const locked=this.locked();for(const button of this.host.querySelectorAll('button'))button.disabled=locked;
    this.q('[data-category-add]').disabled=locked;
    for(const button of this.host.querySelectorAll('.settings-category-actions button'))button.disabled=this.managementLocked();
    for(const input of this.host.querySelectorAll('input'))input.disabled=locked;
    this.create.querySelector('input').disabled=locked;
    this.create.querySelector('[type="submit"]').disabled=locked||!this.validCreateName();
    const idle=!this.busy&&!this.library.working&&!this.client.busy;
    this.q('[data-category-refresh]').disabled=!idle||Boolean(this.editing);this.q('[data-category-refresh]').title=this.editing?UI_LABELS.RefreshNeedsSavedDraft:UI_LABELS.DiagnosticsRefresh;
    this.readRetry?.sync();
    this.q('[data-category-rows]').setAttribute('aria-busy',String(this.busy));
    const own=(this.commands||COMMANDS).has(this.client.pending?.descriptor.command);
    this.q('[data-category-outcome]').hidden=!this.client.unresolved||!own;this.q('[data-category-outcome]').disabled=!idle;
    this.q('[data-category-retry]').hidden=!own||this.client.pending?.phase!=='prepared';this.q('[data-category-retry]').disabled=!idle;
    for(const button of this.host.querySelectorAll('[data-protected]'))button.disabled=true;
    for(const row of this.host.querySelectorAll('[data-category-id]'))row.draggable=this.canReorder!==false&&!this.managementLocked()&&row.dataset.categoryId!==this.protectedId&&row.dataset.categoryId!==this.editing&&row.dataset.categoryId!==this.removing;
    if(this.client.unresolved&&!own)this.q('[data-category-error]').textContent='Resolve the pending operation in Library before changing categories.';
  }
  async run(operation){
    if(this.busy||this.library.working||this.client.busy)return;
    const generation=this.generation,connection=this.workspace.hass?.connection,owner={};
    const valid=()=>{if(this.library.workOwner!==owner||generation!==this.generation||!this.active()||connection!==this.workspace.hass?.connection)throw libraryError('library_session_changed');};
    const steady=[...this.host.querySelectorAll('button,input')].filter(control=>!control.disabled);
    for(const control of steady)control.setAttribute('data-category-busy','');
    this.library.workOwner=owner;this.busy=true;this.library.working=true;this.library.buttons();this.lock();this.q('[data-category-error]').textContent='';this.q('[data-category-status]').textContent='';
    try{if(this.library.hoverTask){await this.library.hoverTask;valid();}valid();await operation(valid);}
    catch(error){if(generation===this.generation&&this.active()){const text=ERRORS[error.code]||'Category action was not confirmed. Refresh and check the original outcome before any new action. No action is automatically replayed.';this.q('[data-category-error]').textContent=text;this.markNameError();if(this.create.open)this.create.querySelector('[data-create-error]').textContent=text;}}
    finally{for(const control of steady)control.removeAttribute('data-category-busy');this.busy=false;if(this.library.workOwner===owner){this.library.workOwner=null;this.library.working=false;this.library.buttons();}this.lock();if(this.active()&&this.q('[data-category-error]').textContent)this.q('[data-category-status]').textContent='';if(this.active()&&this.focusId!==undefined){const row=[...this.host.querySelectorAll('[data-category-id]')].find(row=>row.dataset.categoryId===this.focusId);(row?.querySelector('input')||row||this.q('[data-category-add]')).focus?.();}if(this.active())this.errorInput?.focus?.();this.errorInput=null;this.focusId=undefined;}
  }
  markNameError(){
    const row=[...this.host.querySelectorAll('[data-category-id]')].find(row=>row.dataset.categoryId===this.editing);
    const input=this.create.open?this.create.querySelector('input'):row?.querySelector('input');
    if(input){setFieldError(input,this.q('[data-category-error]').textContent||ERRORS.invalid_library_name);this.errorInput=input;}
  }
  async metadata(valid){
    const policy=this.client.owned?await this.client.ownedPolicy(true):null;valid();
    // Adopt one coherent metadata list, without replacing focused rows as each
    // batch arrives. The reorder request budget is not a display capacity cap.
    const entries=[],identities=new Set(),cursors=new Set();let cursor=null,generation;
    do{
      const page=await this.client.page('page_categories',{limit:32,cursor,include_counts:true});valid();
      if(generation!==undefined&&generation!==page.generation)throw libraryError('stale_page');
      generation=page.generation;
      for(const entry of page.entries){if(identities.has(entry.id))throw libraryError('stale_page');identities.add(entry.id);entries.push(entry);}
      cursor=page.next_cursor;
      if(cursor&&(cursors.has(cursor)||!page.entries.length))throw libraryError('stale_page');
      if(cursor)cursors.add(cursor);
    }while(cursor);
    if(policy){
      const live=await this.client.ownedPolicy(true);valid();
      if(live.collection!==policy.collection||live.policy_revision!==policy.policy_revision||live.generation!==generation)throw libraryError('stale_generation');
    }
    return {entries,generation,cursor:null,next_cursor:null,canManage:policy?.manage_categories,collection:policy?.collection,policyRevision:policy?.policy_revision};
  }
  async read(_cursor,valid){
    const page=await this.metadata(valid);valid();this.focusId=this.editing||this.removing||this.focusId;
    this.page=page;this.editing=this.removing=null;this.draw();
    this.q('[data-category-status]').textContent='';
  }
  open(cursor=null){if(this.busy||this.editing)return;this.generation++;return this.run(async valid=>{const status=await this.client.status();valid();if(status.state!=='ready')throw libraryError(status.error);await this.read(cursor,valid);});}
  draw(){
    this.clearDrag();
    const rows=[],previous=this.categoryRows||new Map(),next=new Map();for(const source of this.page?.entries||[]){
      const signature=JSON.stringify([source.name,source.display_name,source.active_count,this.editing===source.id,this.removing===source.id]);
      const retained=previous.get(source.id);
      if(retained?.signature===signature){Object.assign(retained.entry,source);next.set(source.id,retained);rows.push(retained.row);continue;}
      const entry={...source};
      // Saved remains in the complete ordering snapshot, but is not a manageable category.
      if(entry.id===this.protectedId)continue;
      const row=document.createElement('div');row.className='settings-category-row';row.dataset.categoryId=entry.id;row.dataset.editing=String(this.editing===entry.id);row.setAttribute('role','group');row.setAttribute('aria-label',entry.name);if(this.canReorder!==false)row.setAttribute('aria-describedby',this.helpId||'settings-category-drag-help');row.tabIndex=0;
      const grip=document.createElement('span');grip.className='settings-category-grip';grip.textContent='≡';grip.setAttribute('aria-hidden','true');if(this.canReorder===false)grip.style.visibility='hidden';row.append(grip);
      const name=document.createElement('span');name.className='settings-category-name';name.textContent=entry.display_name||entry.name;const count=document.createElement('span');count.className='muted';count.textContent=entry.active_count;count.setAttribute('aria-label',`${entry.active_count} ${this.noun||'boards'}`);
      const actions=document.createElement('div');actions.className='settings-category-actions';
      const current=()=>this.active()&&!this.managementLocked()&&this.categoryRows?.get(entry.id)?.row===row;
      const button=(label,call)=>{const value=document.createElement('button');value.type='button';value.textContent=label;value.onclick=()=>{if(current())return call();};actions.append(value);return value;};
      const protectedRow=entry.id===this.protectedId;
      if(this.editing===entry.id){const input=document.createElement('input');input.value=entry.name;input.maxLength=80;input.setAttribute('aria-label',UI_LABELS.CategoryName);input.oninput=()=>{if(!current())return;setFieldError(input);this.q('[data-category-error]').textContent='';};input.onkeydown=event=>{if(current()&&event.key==='Enter'&&!event.isComposing&&!event.repeat){event.preventDefault();this.rename(entry,input.value);}};row.append(input);const cancel=button(UI_LABELS.Cancel,()=>{this.editing=null;this.draw();});cancel.dataset.buttonFamily='Secondary';cancel.dataset.inlineCancel='';const save=button(UI_LABELS.Save,()=>this.rename(entry,input.value));save.className='primary';save.dataset.buttonFamily='Primary';}
      else{row.append(name);editButton(button(UI_LABELS.LibraryCategoryEdit,()=>{if(this.locked())return;this.editing=entry.id;this.removing=null;this.draw();this.q('input')?.focus();}),UI_LABELS.LibraryCategoryEdit+' — '+entry.name);trashButton(button(BOARD_LABELS.DeleteTitleCase,()=>this.beginRemove(entry)),BOARD_LABELS.DeleteTitleCase+' — '+entry.name);}
      if(protectedRow)for(const control of actions.children)control.dataset.protected='';
      row.append(count,actions);
      row.draggable=this.canReorder!==false&&!protectedRow&&!this.locked()&&this.editing!==entry.id&&this.removing!==entry.id;row.title=this.canReorder===false?'':protectedRow?'Saved stays last.':UI_LABELS.LibraryCategoryDragHelp;
      row.ondblclick=event=>{if(!current()||event.target?.closest?.('button,input'))return;this.editing=entry.id;this.removing=null;this.draw();this.q('input')?.focus();};
      row.ondragstart=event=>{if(!current()||!row.draggable||event.target?.closest?.('button,input,select,textarea,a')){event.preventDefault();return;}this.clearDrag();this.drag={id:entry.id,generation:this.page.generation,page:this.page};row.classList.add('category-dragging');if(event.dataTransfer){event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/plain','category');this.dragPreview=libraryDragPreview(row,event);}};
      row.ondragover=event=>{this.clearDropMarkers();const position=this.locked()||this.drag?.page!==this.page?null:categoryDropPosition(row,event,this.drag,entry.id,this.protectedId,this.page?.generation);if(position){event.preventDefault();row.dataset.categoryDrop=position;if(event.dataTransfer)event.dataTransfer.dropEffect='move';}};
      row.ondragleave=event=>{if(!row.contains(event.relatedTarget))delete row.dataset.categoryDrop;};
      row.ondrop=event=>{event.preventDefault();const source=this.drag,position=this.locked()||source?.page!==this.page?null:categoryDropPosition(row,event,source,entry.id,this.protectedId,this.page?.generation);this.clearDrag();if(position)return this.reorder({id:source.id},null,{target:entry.id,after:position==='after',generation:source.generation});};row.ondragend=()=>this.clearDrag();
      row.onkeydown=event=>{if(current()&&this.canReorder!==false&&!event.isComposing&&!event.repeat&&event.altKey&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&['ArrowUp','ArrowDown'].includes(event.key)&&event.target===row&&!protectedRow&&this.editing!==entry.id&&this.removing!==entry.id){event.preventDefault();event.stopPropagation();return this.reorder(entry,event.key==='ArrowUp'?-1:1);}};
      next.set(entry.id,{row,entry,signature});rows.push(row);
    }
    if(!rows.length){const empty=document.createElement('p');empty.className='settings-category-empty';empty.textContent='no categories';rows.push(empty);}
    reconcileCategoryRows(this.q('[data-category-rows]'),rows);this.categoryRows=next;this.lock();
  }
  async commit(command,args,valid,options={}){if(this.client.unresolved)throw libraryError('library_action_pending');if(command!=='add_category'&&this.page?.canManage===false)throw libraryError('connected_unauthorized');const result=await this.client.mutate(command,args,{expectedCollection:this.page?.collection,expectedPolicyRevision:this.page?.policyRevision,...options});valid();if(result.status!=='committed')throw libraryError('library_action_pending');this.library.recordResult(command,result);return result;}
  beginRemove(entry){if(this.locked()||entry.id===this.protectedId)return;this.editing=null;this.draw();return this.run(async valid=>{
    const page=await this.metadata(valid),fresh=page.entries.find(row=>row.id===entry.id);
    if(!fresh||fresh.revision!==entry.revision)throw libraryError('stale_revision');
    const disposition=Number(fresh.active_count)>0?await this.confirmRemoval(fresh):'keep';valid();if(!disposition)return;
    await this.commit('delete_category',{identity:fresh.id,revision:fresh.revision,generation:page.generation,disposition},valid);await this.read(null,valid);
  });}
  confirmRemoval(entry){return categoryDeleteReview(this,ROTATION_LABELS.DeleteCategoryHeading.replace('{0}',entry.name),boardCategoryDeleteHelp(entry.active_count),[[BOARD_LABELS.KeepBoardsInSaved,'keep','Primary'],[BOARD_LABELS.DeleteAllBoards,'delete','Destructive']]);}
  createNameConflict(){return categoryNameConflict(this.library.names,this.create.querySelector('input').value,(this.page?.entries??[]).flatMap(row=>row.display_name?[row.name,row.display_name]:[row.name]));}
  validCreateName(){try{this.library.names.normalize(this.create.querySelector('input').value);return !this.createNameConflict();}catch{return false;}}
  syncCreateName(){const input=this.create.querySelector('input');showCategoryNameConflict(input,this.create.querySelector('[data-create-error]'),this.createNameConflict());this.create.querySelector('[type="submit"]').disabled=this.locked()||!this.validCreateName();}
  add(){if(this.locked()||!this.create.open||!this.validCreateName())return;return this.run(async valid=>{const name=this.library.names.normalize(this.create.querySelector('input').value);await this.commit('add_category',{name},valid);await this.read(null,valid);this.create.close();});}
  rename(entry,value){if(this.locked()||entry.id===this.library.savedId)return;return this.run(async valid=>{const name=this.library.names.normalize(value),button=[...this.q('[data-category-rows]').querySelectorAll('button')].find(button=>button.textContent===UI_LABELS.Save);await this.commit('rename_category',{identity:entry.id,revision:entry.revision,name},valid);await savedFeedback(button);valid();await this.read(this.page.cursor,valid);});}
  reorder(entry,direction,drop=null){if(this.locked()||entry.id===this.library.savedId||!this.page)return;const snapshot=this.page;return this.run(async valid=>{
    const order=this.client.owned?snapshot:await libraryOrder(this.client,'page_categories',{},valid);
    valid();const {generation}=snapshot;
    if(this.page!==snapshot||order.generation!==generation||(drop&&drop.generation!==generation))throw libraryError('stale_generation');
    if(order.entries.length>5000)throw libraryError('operation_too_large');
    const identities=drop?insertLibraryIdentity(order.entries,entry.id,drop.target,drop.after,this.library.savedId):moveLibraryIdentity(order.entries,entry.id,direction,this.library.savedId);
    if(!identities)return;
    await this.commit('reorder_categories',{identities,generation},valid,this.client.owned?{expectedGeneration:generation}:{});
    this.focusId=entry.id;await this.read(null,valid,{quiet:true});
  });}
  outcome(retry){if(this.busy||!(this.commands||COMMANDS).has(this.client.pending?.descriptor.command))return;return this.run(async valid=>{const result=await (retry?this.client.retryOriginal():this.client.reconcile());valid();if(result.status==='committed'){this.library.recordResult(this.client.pending.descriptor.command,result);await this.read(null,valid);}else this.q('[data-category-status]').textContent='The original action is still pending. Only an explicit retry of that exact action is available.';});}
}
