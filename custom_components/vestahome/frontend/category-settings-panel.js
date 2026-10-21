// Settings presentation over the existing Library client, receipts and store.
import {UI_LABELS} from './shared-labels.js';
import {libraryError} from './library-client.js';
import {libraryOrder,moveLibraryIdentity,insertLibraryIdentity} from './library-panel.js';
import {dialogChrome} from './dialog-chrome.js';

const COMMANDS=new Set(['add_category','rename_category','delete_category','reorder_categories']);
const ERRORS={duplicate_category:UI_LABELS.LibraryCategoryExists,invalid_library_name:'Enter a category name containing 1–80 UTF-16 units after trimming.',protected_category:'Saved stays last and cannot be renamed or removed.',stale_generation:'The Library changed. Refresh before continuing.',stale_revision:'This category changed. Refresh before continuing.',stale_page:'The Library changed. Refresh before continuing.',category_not_empty:'The category changed. Refresh and review removal again.',operation_too_large:'The complete order exceeds the existing request budget. Nothing was reordered.',unauthorized:'Administrator access is required.'};
export class CategorySettingsPanel {
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.library=this.workspace.libraryPanel;this.client=this.library.client;
    this.host=settings.q('[data-category-settings]');this.generation=0;this.busy=false;this.page=null;this.editing=null;this.removing=null;
    this.host.innerHTML=`<header><button data-category-add>${UI_LABELS.AddLibraryCategory}</button><button data-category-refresh>${UI_LABELS.DiagnosticsRefresh}</button></header>
      <p>Changes use the same Library as Graphics and Saved. Each explicit action saves immediately; closing Settings does not undo completed actions. Nothing is published.</p>
      <div data-category-rows class="settings-category-list" aria-label="${UI_LABELS.LibraryCategoriesHeading}"></div>
      <div class="paging"><button data-category-first>First categories</button><button data-category-next>More categories</button></div>
      <p data-category-error class="error" role="alert"></p><p data-category-status role="status"></p>
      <button data-category-outcome>Check original outcome</button><button data-category-retry>Retry original action</button>`;
    this.create=document.createElement('dialog');this.create.className='durable-library';this.create.dataset.compactCategory='';
    this.create.setAttribute('aria-label',UI_LABELS.AddLibraryCategoryHeading);
    this.create.innerHTML=`<h2>${UI_LABELS.AddLibraryCategoryHeading}</h2><form><input maxlength="80" aria-label="${UI_LABELS.CategoryName}"><p data-create-error class="error" role="alert"></p><footer><button type="button" data-create-cancel>${UI_LABELS.Cancel}</button><button type="submit" class="primary">${UI_LABELS.AddLibraryCategory}</button></footer></form>`;
    this.workspace.shadowRoot.append(this.create);dialogChrome(this.create,'[data-create-cancel]');
    this.create.querySelector('[data-create-cancel]').onclick=()=>this.create.close();
    this.create.querySelector('form').onsubmit=event=>{event.preventDefault();this.add();};
    this.create.onclose=()=>{this.create.querySelector('input').value='';this.create.querySelector('[data-create-error]').textContent='';if(this.active())this.q('[data-category-add]').focus();};
    this.q('[data-category-add]').onclick=()=>{if(this.locked())return;this.create.querySelector('[data-create-error]').textContent='';this.create.showModal();this.create.querySelector('input').focus();};
    this.q('[data-category-refresh]').onclick=()=>this.open();this.q('[data-category-first]').onclick=()=>this.open();this.q('[data-category-next]').onclick=()=>this.open(this.page?.next_cursor);
    this.q('[data-category-outcome]').onclick=()=>this.outcome(false);this.q('[data-category-retry]').onclick=()=>this.outcome(true);
    this.host.onkeydown=event=>{if(event.key==='Escape'&&(this.editing||this.removing)){event.preventDefault();event.stopPropagation();this.editing=this.removing=null;this.draw();}};
    this.lock();
  }
  q(selector){return this.host.querySelector(selector);}
  active(){return this.settings.dialog.open&&this.settings.pageName==='categories'&&this.workspace.isConnected;}
  locked(){return this.busy||this.library.working||this.client.busy||this.client.unresolved;}
  close(){this.generation++;this.editing=this.removing=this.drag=null;this.page=null;this.q('[data-category-rows]').replaceChildren();if(this.create.open)this.create.close();this.q('[data-category-error]').textContent=this.q('[data-category-status]').textContent='';}
  lock(){
    const locked=this.locked();for(const button of this.host.querySelectorAll('button'))button.disabled=locked;
    for(const input of this.host.querySelectorAll('input'))input.disabled=locked;
    for(const button of this.create.querySelectorAll('button[type="submit"],input'))button.disabled=locked;
    const idle=!this.busy&&!this.library.working&&!this.client.busy;
    this.q('[data-category-refresh]').disabled=!idle;this.q('[data-category-first]').disabled=!idle||!this.page?.cursor;
    this.q('[data-category-next]').disabled=!idle||!this.page?.next_cursor;
    const own=COMMANDS.has(this.client.pending?.descriptor.command);
    this.q('[data-category-outcome]').hidden=!this.client.unresolved||!own;this.q('[data-category-outcome]').disabled=!idle;
    this.q('[data-category-retry]').hidden=!own||this.client.pending?.phase!=='prepared';this.q('[data-category-retry]').disabled=!idle;
    for(const button of this.host.querySelectorAll('[data-protected]'))button.disabled=true;
    for(const row of this.host.querySelectorAll('[data-category-id]'))row.draggable=!locked&&row.dataset.categoryId!==this.library.savedId;
    if(this.client.unresolved&&!own)this.q('[data-category-error]').textContent='Resolve the pending operation in Library before changing categories.';
  }
  async run(operation){
    if(this.busy||this.library.working||this.client.busy)return;
    const generation=this.generation,connection=this.workspace.hass?.connection;
    const valid=()=>{if(generation!==this.generation||!this.active()||connection!==this.workspace.hass?.connection)throw libraryError('library_session_changed');};
    this.busy=true;this.library.working=true;this.library.buttons();this.lock();this.q('[data-category-error]').textContent='';this.q('[data-category-status]').textContent='';
    try{if(this.library.hoverTask){await this.library.hoverTask;valid();}valid();await operation(valid);}
    catch(error){if(generation===this.generation&&this.active()){const text=ERRORS[error.code]||'Category action was not confirmed. Refresh and check the original outcome before any new action. No action is automatically replayed.';this.q('[data-category-error]').textContent=text;if(this.create.open)this.create.querySelector('[data-create-error]').textContent=text;}}
    finally{this.busy=false;this.library.working=false;this.library.buttons();this.lock();if(this.active()&&this.focusId!==undefined){const row=[...this.host.querySelectorAll('[data-category-id]')].find(row=>row.dataset.categoryId===this.focusId);(row?.querySelector('input,button')||this.q('[data-category-add]')).focus?.();}this.focusId=undefined;}
  }
  async read(cursor,valid){
    const page=await this.client.page('page_categories',{limit:32,cursor,include_counts:true});valid();
    this.focusId=this.editing||this.removing||this.focusId;
    this.page={...page,cursor};this.editing=this.removing=null;this.draw();
  }
  open(cursor=null){if(this.busy)return;this.generation++;return this.run(async valid=>{const status=await this.client.status();valid();if(status.state!=='ready')throw libraryError(status.error);await this.read(cursor,valid);});}
  draw(){
    const rows=[];for(const entry of this.page?.entries||[]){
      const row=document.createElement('div');row.className='settings-category-row';row.dataset.categoryId=entry.id;row.setAttribute('role','group');row.setAttribute('aria-label',entry.name);
      const name=document.createElement('span');name.textContent=entry.name;const count=document.createElement('span');count.className='muted';count.textContent=`${entry.active_count} active · ${entry.deleted_count} deleted`;
      const actions=document.createElement('div');actions.className='settings-category-actions';
      const button=(label,call)=>{const value=document.createElement('button');value.type='button';value.textContent=label;value.onclick=call;actions.append(value);return value;};
      const protectedRow=entry.id===this.library.savedId;
      if(this.editing===entry.id){const input=document.createElement('input');input.value=entry.name;input.maxLength=80;input.setAttribute('aria-label',UI_LABELS.CategoryName);input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();this.rename(entry,input.value);}};row.append(input);button(UI_LABELS.Save,()=>this.rename(entry,input.value));button(UI_LABELS.Cancel,()=>{this.editing=null;this.draw();});}
      else{row.append(name);button(UI_LABELS.LibraryCategoryEdit,()=>{if(this.locked())return;this.editing=entry.id;this.removing=null;this.draw();this.q('input')?.focus();});button(UI_LABELS.DeleteTitleCase,()=>{if(this.locked())return;this.removing=entry.id;this.editing=null;this.draw();});}
      for(const [text,direction] of [['↑',-1],['↓',1]]){const move=button(text,()=>this.reorder(entry,direction));move.setAttribute('aria-label',`${UI_LABELS.LibraryCategoryReorder}: ${entry.name} ${direction<0?'up':'down'}`);}
      if(protectedRow)for(const control of actions.children)control.dataset.protected='';
      row.append(count,actions);
      row.draggable=!protectedRow&&!this.locked();row.title=protectedRow?'Saved stays last.':UI_LABELS.LibraryCategoryDragHelp;
      row.ondragstart=event=>{if(this.locked()||protectedRow){event.preventDefault();return;}this.drag={id:entry.id,generation:this.page.generation};event.dataTransfer?.setData('text/plain','category');};
      row.ondragover=event=>{if(this.drag&&!this.locked())event.preventDefault();};
      row.ondrop=event=>{event.preventDefault();const source=this.drag;this.drag=null;if(!source||this.locked())return;const after=event.clientY>row.getBoundingClientRect().top+row.getBoundingClientRect().height/2;this.reorder({id:source.id},null,{target:entry.id,after,generation:source.generation});};row.ondragend=()=>{this.drag=null;};
      if(this.removing===entry.id&&!protectedRow){const review=document.createElement('div');review.className='category-removal';const text=document.createElement('p');text.textContent=`Remove “${entry.name}”? Keep items moves active boards to Saved. Delete items archives them in Deleted. This includes bundled graphics and saved boards. Already-deleted boards are unchanged.`;review.append(text);for(const [label,disposition]of [[UI_LABELS.Cancel,null],['Keep items','keep'],['Delete items','delete']]){const action=document.createElement('button');action.textContent=label;action.onclick=()=>{if(disposition)this.remove(entry,disposition);else{this.removing=null;this.draw();}};review.append(action);}row.append(review);}
      rows.push(row);
    }
    if(!rows.length){const empty=document.createElement('p');empty.textContent='No categories are available on this page.';rows.push(empty);}
    this.q('[data-category-rows]').replaceChildren(...rows);this.lock();
  }
  async commit(command,args,valid){if(this.client.unresolved)throw libraryError('library_action_pending');const result=await this.client.mutate(command,args);valid();this.library.recordResult(command,result);return result;}
  add(){if(this.locked()||!this.create.open)return;return this.run(async valid=>{const name=this.library.names.normalize(this.create.querySelector('input').value);await this.commit('add_category',{name},valid);await this.read(null,valid);this.create.close();this.q('[data-category-status]').textContent='Category saved. Nothing was published.';});}
  rename(entry,value){if(this.locked()||entry.id===this.library.savedId)return;return this.run(async valid=>{const name=this.library.names.normalize(value);await this.commit('rename_category',{identity:entry.id,revision:entry.revision,name},valid);await this.read(this.page.cursor,valid);this.q('[data-category-status]').textContent='Category saved. Nothing was published.';});}
  remove(entry,disposition){if(this.locked()||this.removing!==entry.id||entry.id===this.library.savedId)return;const generation=this.page.generation;return this.run(async valid=>{await this.commit('delete_category',{identity:entry.id,revision:entry.revision,generation,disposition},valid);await this.read(null,valid);this.q('[data-category-status]').textContent='Category removed. Nothing was published.';});}
  reorder(entry,direction,drop=null){if(this.locked()||entry.id===this.library.savedId||!this.page)return;const generation=this.page.generation;return this.run(async valid=>{
    const snapshot=await libraryOrder(this.client,'page_categories',{},valid);valid();if(snapshot.generation!==generation||(drop&&drop.generation!==generation))throw libraryError('stale_generation');
    const identities=drop?insertLibraryIdentity(snapshot.entries,entry.id,drop.target,drop.after,this.library.savedId):moveLibraryIdentity(snapshot.entries,entry.id,direction,this.library.savedId);
    if(!identities)return;await this.commit('reorder_categories',{identities,generation},valid);await this.read(null,valid);this.q('[data-category-status]').textContent='Order saved. Nothing was published.';
  });}
  outcome(retry){if(this.busy||!COMMANDS.has(this.client.pending?.descriptor.command))return;return this.run(async valid=>{const result=await (retry?this.client.retryOriginal():this.client.reconcile());valid();if(result.status==='committed'){this.library.recordResult(this.client.pending.descriptor.command,result);await this.read(null,valid);this.q('[data-category-status]').textContent='Original category action committed. Nothing was published.';}else this.q('[data-category-status]').textContent='The original action is still pending. Only an explicit retry of that exact action is available.';});}
}
