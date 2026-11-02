import {setFieldError} from './field-validation.js';
// Settings presentation over the existing Library client, receipts and store.
import {BOARD_LABELS} from './board-labels.js';
import {UI_LABELS} from './board-labels.js';
import {libraryError} from './library-client.js';
import {libraryOrder,moveLibraryIdentity,insertLibraryIdentity} from './library-panel.js';
import {dialogChrome,savedFeedback,dismissRowEditOnOutsidePointer} from './dialog-chrome.js';
import {editButton,trashButton} from './library-icons.js';
import {SAVE_CATEGORY_ADD,libraryDragPreview} from './library-layout.js';

const COMMANDS=new Set(['add_category','rename_category','delete_category','reorder_categories']);
const ERRORS={duplicate_category:UI_LABELS.LibraryCategoryNameExists,invalid_library_name:'Enter a category name containing 1–80 UTF-16 units after trimming.',protected_category:'Saved stays last and cannot be renamed or removed.',stale_generation:'The Library changed. Refresh before continuing.',stale_revision:'This category changed. Refresh before continuing.',stale_page:'The Library changed. Refresh before continuing.',category_not_empty:'The category changed. Refresh and review removal again.',operation_too_large:'The complete order exceeds the existing request budget. Nothing was reordered.',unauthorized:'Administrator access is required.'};
export function categoryDropPosition(row,event,source,target,savedId,generation){
  if(!source||source.id===target||source.generation!==generation)return null;
  const bounds=row.getBoundingClientRect(),after=event.clientY>bounds.top+bounds.height/2;
  return target===savedId&&after?null:after?'after':'before';
}
// Keep retained nodes/focus while adopting confirmed order; no optimistic mutation or replay.
export function reconcileCategoryRows(host,rows){
  const positions=new Map([...host.children].map(row=>[row,row.getBoundingClientRect?.().top]));
  const focused=host.getRootNode?.().activeElement;
  for(const child of [...host.children])if(!rows.includes(child))child.remove();
  rows.forEach((row,index)=>{if(host.children[index]!==row)host.insertBefore(row,host.children[index]||null);});
  if(focused?.isConnected&&host.contains(focused)&&host.getRootNode().activeElement!==focused)focused.focus({preventScroll:true});
  if(host.ownerDocument?.defaultView?.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
  for(const row of rows){const before=positions.get(row),after=row.getBoundingClientRect?.().top;
    if(Number.isFinite(before)&&Number.isFinite(after)&&before!==after&&row.animate)row.animate([{transform:`translateY(${before-after}px)`},{transform:'translateY(0)'}],{duration:140,easing:'ease-out'});
  }
}

export class CategorySettingsPanel {
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.library=this.workspace.libraryPanel;this.client=this.library.client;
    this.host=settings.q('[data-category-settings]');this.generation=0;this.busy=false;this.page=null;this.editing=null;this.removing=null;
    this.host.innerHTML=`<header><button data-category-add>${UI_LABELS.AddLibraryCategory}</button><button data-category-refresh>${UI_LABELS.DiagnosticsRefresh}</button></header>
      <p class="settings-accessible-help" id="settings-category-drag-help">Drag a category row to reorder. Alt+Up or Alt+Down also moves the focused row. Each explicit action saves immediately. Nothing is published.</p>
      <div data-category-rows class="settings-category-list" aria-label="${UI_LABELS.LibraryCategoriesHeading}"></div>
      <p id="settings-category-error" data-category-error class="error" role="alert"></p><p data-category-status role="status"></p>
      <button data-category-outcome>Check original outcome</button><button data-category-retry>Retry original action</button>`;
    settings.q('[data-category-toolbar]')?.append(this.q('[data-category-add]'));
    this.create=document.createElement('dialog');this.create.className='durable-library settings-category-create';this.create.dataset.compactCategory='';
    this.create.setAttribute('aria-label',UI_LABELS.AddLibraryCategoryHeading);
    this.create.innerHTML=`<h2>${UI_LABELS.AddLibraryCategoryHeading}</h2><form><input maxlength="80" aria-label="${UI_LABELS.CategoryName}"><p data-create-error class="error" role="alert"></p><footer><button type="button" data-create-cancel>${UI_LABELS.Cancel}</button><button type="submit" class="primary">${SAVE_CATEGORY_ADD}</button></footer></form>`;
    this.workspace.shadowRoot.append(this.create);dialogChrome(this.create,'[data-create-cancel]');
    this.create.querySelector('[data-create-cancel]').onclick=()=>this.create.close();
    this.create.querySelector('form').onsubmit=event=>{event.preventDefault();this.add();};
    this.create.onclose=()=>{this.create.querySelector('input').value='';this.create.querySelector('[data-create-error]').textContent='';if(this.active())this.q('[data-category-add]').focus();};
    this.q('[data-category-add]').onclick=()=>{if(this.locked())return;this.create.querySelector('[data-create-error]').textContent='';this.create.showModal();this.create.querySelector('input').focus();};
    this.q('[data-category-refresh]').onclick=()=>this.open();
    this.q('[data-category-outcome]').onclick=()=>this.outcome(false);this.q('[data-category-retry]').onclick=()=>this.outcome(true);
    this.host.onkeydown=event=>{if(event.key==='Escape'&&this.drag){event.preventDefault();event.stopPropagation();this.clearDrag();}else if(event.key==='Escape'&&(this.editing||this.removing)){event.preventDefault();event.stopPropagation();this.editing=this.removing=null;this.draw();}};
    this.create.querySelector('input').oninput=()=>{setFieldError(this.create.querySelector('input'));this.create.querySelector('[data-create-error]').textContent='';};
    dismissRowEditOnOutsidePointer(this.settings.dialog,{
      row:()=>[...this.host.querySelectorAll('[data-category-id]')].find(row=>row.dataset.categoryId===this.editing),
      blocked:()=>!this.active()||this.locked()||this.create.open,
      cancel:()=>{this.editing=null;this.q('[data-category-error]').textContent='';this.draw();}
    });
    this.lock();
  }
  q(selector){return this.host.querySelector(selector)||this.settings.q(selector);}
  active(){return this.settings.dialog.open&&this.settings.pageName==='categories'&&this.workspace.isConnected;}
  locked(){return this.busy||this.library.working||this.client.busy||this.client.unresolved;}
  close(){this.generation++;this.clearDrag();this.editing=this.removing=null;this.page=null;this.categoryRows?.clear();this.q('[data-category-rows]').replaceChildren();if(this.create.open)this.create.close();this.q('[data-category-error]').textContent=this.q('[data-category-status]').textContent='';}
  clearDropMarkers(){for(const row of this.host.querySelectorAll('[data-category-id]'))delete row.dataset.categoryDrop;}
  clearDrag(){this.dragPreview?.();this.dragPreview=null;this.drag=null;this.clearDropMarkers();for(const row of this.host.querySelectorAll('[data-category-id]'))row.classList?.remove('category-dragging');}
  lock(){
    const locked=this.locked();for(const button of this.host.querySelectorAll('button'))button.disabled=locked;
    this.q('[data-category-add]').disabled=locked;
    for(const input of this.host.querySelectorAll('input'))input.disabled=locked;
    for(const button of this.create.querySelectorAll('button[type="submit"],input'))button.disabled=locked;
    const idle=!this.busy&&!this.library.working&&!this.client.busy;
    this.q('[data-category-refresh]').disabled=!idle;
    this.q('[data-category-rows]').setAttribute('aria-busy',String(this.busy));
    const own=COMMANDS.has(this.client.pending?.descriptor.command);
    this.q('[data-category-outcome]').hidden=!this.client.unresolved||!own;this.q('[data-category-outcome]').disabled=!idle;
    this.q('[data-category-retry]').hidden=!own||this.client.pending?.phase!=='prepared';this.q('[data-category-retry]').disabled=!idle;
    for(const button of this.host.querySelectorAll('[data-protected]'))button.disabled=true;
    for(const row of this.host.querySelectorAll('[data-category-id]'))row.draggable=!locked&&row.dataset.categoryId!==this.library.savedId&&row.dataset.categoryId!==this.editing&&row.dataset.categoryId!==this.removing;
    if(this.client.unresolved&&!own)this.q('[data-category-error]').textContent='Resolve the pending operation in Library before changing categories.';
  }
  async run(operation){
    if(this.busy||this.library.working||this.client.busy)return;
    const generation=this.generation,connection=this.workspace.hass?.connection;
    const valid=()=>{if(generation!==this.generation||!this.active()||connection!==this.workspace.hass?.connection)throw libraryError('library_session_changed');};
    const steady=[...this.host.querySelectorAll('button,input')].filter(control=>!control.disabled);
    for(const control of steady)control.setAttribute('data-category-busy','');
    this.busy=true;this.library.working=true;this.library.buttons();this.lock();this.q('[data-category-error]').textContent='';this.q('[data-category-status]').textContent='';
    try{if(this.library.hoverTask){await this.library.hoverTask;valid();}valid();await operation(valid);}
    catch(error){if(generation===this.generation&&this.active()){const text=ERRORS[error.code]||'Category action was not confirmed. Refresh and check the original outcome before any new action. No action is automatically replayed.';this.q('[data-category-error]').textContent=text;this.markNameError();if(this.create.open)this.create.querySelector('[data-create-error]').textContent=text;}}
    finally{for(const control of steady)control.removeAttribute('data-category-busy');this.busy=false;this.library.working=false;this.library.buttons();this.lock();if(this.active()&&this.q('[data-category-error]').textContent)this.q('[data-category-status]').textContent='';if(this.active()&&this.focusId!==undefined){const row=[...this.host.querySelectorAll('[data-category-id]')].find(row=>row.dataset.categoryId===this.focusId);(row?.querySelector('input')||row||this.q('[data-category-add]')).focus?.();}if(this.active())this.errorInput?.focus?.();this.errorInput=null;this.focusId=undefined;}
  }
  markNameError(){
    const row=[...this.host.querySelectorAll('[data-category-id]')].find(row=>row.dataset.categoryId===this.editing);
    const input=this.create.open?this.create.querySelector('input'):row?.querySelector('input');
    if(input){setFieldError(input,this.q('[data-category-error]').textContent||ERRORS.invalid_library_name);this.errorInput=input;}
  }
  async read(_cursor,valid,{quiet=false}={}){
    // Adopt one coherent metadata list, without replacing focused rows as each
    // batch arrives. The reorder request budget is not a display capacity cap.
    const entries=[],identities=new Set(),cursors=new Set();let cursor=null,generation;
    if(!quiet)this.q('[data-category-status]').textContent='Loading categories…';
    do{
      const page=await this.client.page('page_categories',{limit:32,cursor,include_counts:true});valid();
      if(generation!==undefined&&generation!==page.generation)throw libraryError('stale_page');
      generation=page.generation;
      for(const entry of page.entries){if(identities.has(entry.id))throw libraryError('stale_page');identities.add(entry.id);entries.push(entry);}
      cursor=page.next_cursor;
      if(cursor&&(cursors.has(cursor)||!page.entries.length))throw libraryError('stale_page');
      if(cursor)cursors.add(cursor);
    }while(cursor);
    this.focusId=this.editing||this.removing||this.focusId;
    this.page={entries,generation,cursor:null,next_cursor:null};this.editing=this.removing=null;this.draw();
    this.q('[data-category-status]').textContent='';
  }
  open(cursor=null){if(this.busy)return;this.generation++;return this.run(async valid=>{const status=await this.client.status();valid();if(status.state!=='ready')throw libraryError(status.error);await this.read(cursor,valid);});}
  draw(){
    this.clearDrag();
    const rows=[],previous=this.categoryRows||new Map(),next=new Map();for(const source of this.page?.entries||[]){
      const signature=JSON.stringify([source.name,source.active_count,this.editing===source.id,this.removing===source.id]);
      const retained=previous.get(source.id);
      if(retained?.signature===signature){Object.assign(retained.entry,source);next.set(source.id,retained);rows.push(retained.row);continue;}
      const entry={...source};
      // Saved remains in the complete ordering snapshot, but is not a manageable category.
      if(entry.id===this.library.savedId)continue;
      const row=document.createElement('div');row.className='settings-category-row';row.dataset.categoryId=entry.id;row.dataset.editing=String(this.editing===entry.id);row.setAttribute('role','group');row.setAttribute('aria-label',entry.name);row.setAttribute('aria-describedby','settings-category-drag-help');row.tabIndex=0;
      const grip=document.createElement('span');grip.className='settings-category-grip';grip.textContent='≡';grip.setAttribute('aria-hidden','true');row.append(grip);
      const name=document.createElement('span');name.className='settings-category-name';name.textContent=entry.name;const count=document.createElement('span');count.className='muted';count.textContent=entry.active_count;count.setAttribute('aria-label',`${entry.active_count} active boards`);
      const actions=document.createElement('div');actions.className='settings-category-actions';
      const button=(label,call)=>{const value=document.createElement('button');value.type='button';value.textContent=label;value.onclick=call;actions.append(value);return value;};
      const protectedRow=entry.id===this.library.savedId;
      if(this.editing===entry.id){const input=document.createElement('input');input.value=entry.name;input.maxLength=80;input.setAttribute('aria-label',UI_LABELS.CategoryName);input.oninput=()=>{setFieldError(input);this.q('[data-category-error]').textContent='';};input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();this.rename(entry,input.value);}};row.append(input);const cancel=button(UI_LABELS.Cancel,()=>{this.editing=null;this.draw();});cancel.dataset.buttonFamily='Secondary';cancel.dataset.inlineCancel='';const save=button(UI_LABELS.Save,()=>this.rename(entry,input.value));save.className='primary';save.dataset.buttonFamily='Primary';}
      else{row.append(name);editButton(button(UI_LABELS.LibraryCategoryEdit,()=>{if(this.locked())return;this.editing=entry.id;this.removing=null;this.draw();this.q('input')?.focus();}),UI_LABELS.LibraryCategoryEdit+' — '+entry.name);trashButton(button(BOARD_LABELS.DeleteTitleCase,()=>{if(this.locked())return;this.removing=entry.id;this.editing=null;this.draw();}),BOARD_LABELS.DeleteTitleCase+' — '+entry.name);}
      if(protectedRow)for(const control of actions.children)control.dataset.protected='';
      row.append(count,actions);
      row.draggable=!protectedRow&&!this.locked()&&this.editing!==entry.id&&this.removing!==entry.id;row.title=protectedRow?'Saved stays last.':UI_LABELS.LibraryCategoryDragHelp;
      row.ondragstart=event=>{if(!row.draggable||event.target?.closest?.('button,input,select,textarea,a')){event.preventDefault();return;}this.clearDrag();this.drag={id:entry.id,generation:this.page.generation};row.classList.add('category-dragging');if(event.dataTransfer){event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/plain','category');this.dragPreview=libraryDragPreview(row,event);}};
      row.ondragover=event=>{this.clearDropMarkers();const position=this.locked()?null:categoryDropPosition(row,event,this.drag,entry.id,this.library.savedId,this.page?.generation);if(position){event.preventDefault();row.dataset.categoryDrop=position;if(event.dataTransfer)event.dataTransfer.dropEffect='move';}};
      row.ondragleave=event=>{if(!row.contains(event.relatedTarget))delete row.dataset.categoryDrop;};
      row.ondrop=event=>{event.preventDefault();const source=this.drag,position=this.locked()?null:categoryDropPosition(row,event,source,entry.id,this.library.savedId,this.page?.generation);this.clearDrag();if(position)this.reorder({id:source.id},null,{target:entry.id,after:position==='after',generation:source.generation});};row.ondragend=()=>this.clearDrag();
      row.onkeydown=event=>{if(event.altKey&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&['ArrowUp','ArrowDown'].includes(event.key)&&event.target===row&&!this.locked()&&!protectedRow&&this.editing!==entry.id&&this.removing!==entry.id){event.preventDefault();event.stopPropagation();this.reorder(entry,event.key==='ArrowUp'?-1:1);}};
      if(this.removing===entry.id&&!protectedRow){const review=document.createElement('div');review.className='category-removal';const text=document.createElement('p');text.textContent=`Remove “${entry.name}”? Keep items moves active boards to Saved. Delete items archives them in Deleted. This includes bundled graphics and saved boards. Already-deleted boards are unchanged.`;review.append(text);for(const [label,disposition]of [[UI_LABELS.Cancel,null],['Keep items','keep'],['Delete items','delete']]){const action=document.createElement('button');action.textContent=label;action.onclick=()=>{if(disposition)this.remove(entry,disposition);else{this.removing=null;this.draw();}};review.append(action);}row.append(review);}
      next.set(entry.id,{row,entry,signature});rows.push(row);
    }
    if(!rows.length){const empty=document.createElement('p');empty.textContent='No categories are available.';rows.push(empty);}
    reconcileCategoryRows(this.q('[data-category-rows]'),rows);this.categoryRows=next;this.lock();
  }
  async commit(command,args,valid){if(this.client.unresolved)throw libraryError('library_action_pending');const result=await this.client.mutate(command,args);valid();this.library.recordResult(command,result);return result;}
  add(){if(this.locked()||!this.create.open)return;return this.run(async valid=>{const name=this.library.names.normalize(this.create.querySelector('input').value);await this.commit('add_category',{name},valid);await this.read(null,valid);this.create.close();});}
  rename(entry,value){if(this.locked()||entry.id===this.library.savedId)return;return this.run(async valid=>{const name=this.library.names.normalize(value),button=[...this.q('[data-category-rows]').querySelectorAll('button')].find(button=>button.textContent===UI_LABELS.Save);await this.commit('rename_category',{identity:entry.id,revision:entry.revision,name},valid);await savedFeedback(button);valid();await this.read(this.page.cursor,valid);});}
  remove(entry,disposition){if(this.locked()||this.removing!==entry.id||entry.id===this.library.savedId)return;const generation=this.page.generation;return this.run(async valid=>{await this.commit('delete_category',{identity:entry.id,revision:entry.revision,generation,disposition},valid);await this.read(null,valid);});}
  reorder(entry,direction,drop=null){if(this.locked()||entry.id===this.library.savedId||!this.page)return;const generation=this.page.generation;return this.run(async valid=>{
    const snapshot=await libraryOrder(this.client,'page_categories',{},valid);valid();if(snapshot.generation!==generation||(drop&&drop.generation!==generation))throw libraryError('stale_generation');
    const identities=drop?insertLibraryIdentity(snapshot.entries,entry.id,drop.target,drop.after,this.library.savedId):moveLibraryIdentity(snapshot.entries,entry.id,direction,this.library.savedId);
    if(!identities)return;await this.commit('reorder_categories',{identities,generation},valid);this.focusId=entry.id;await this.read(null,valid,{quiet:true});
  });}
  outcome(retry){if(this.busy||!COMMANDS.has(this.client.pending?.descriptor.command))return;return this.run(async valid=>{const result=await (retry?this.client.retryOriginal():this.client.reconcile());valid();if(result.status==='committed'){this.library.recordResult(this.client.pending.descriptor.command,result);await this.read(null,valid);this.q('[data-category-status]').textContent='Original category action committed. Nothing was published.';}else this.q('[data-category-status]').textContent='The original action is still pending. Only an explicit retry of that exact action is available.';});}
}
