// The installed Library owns this component. Review varies transport/data only.
import {TemplateClient,MixedRecoveryClient,templateParameters} from './template-client.js';
import {blankLibraryMessage} from './library-layout.js';
import {UI_LABELS} from './board-labels.js';
import {BOARD_LABELS} from './board-labels.js';
import {BoardHover} from './board-hover.js';
import {LIBRARY_TRASH_ICON,trashButton} from './library-icons.js';
import {dialogChrome} from './dialog-chrome.js';

const q=(root,selector)=>root.querySelector(selector);
const ERRORS={text_overflow:'This text does not fit the board. Shorten it and preview again.',invalid_template_parameters:'Use at most 80 characters per field, without line breaks or control characters.',stale_templates:'Templates changed. Refresh before continuing.',template_missing:'This template is no longer available.',template_store_changed:'The template store changed. Refresh before continuing.',unauthorized:'Administrator access is required.'};
export class TemplatePanel {
  constructor(owner){
    this.owner=owner;this.client=new TemplateClient(()=>owner.client.hass,owner.workspace.values);this.mixed=new MixedRecoveryClient(this.client);owner.client.externalPending=()=>Boolean(this.client.pending)||this.mixed.unresolved||this.mixed.busy;this.state=null;this.selected=null;this.preview=null;
    const root=owner.library,content=q(root,'[data-library-content]');
    const tab=document.createElement('button');tab.dataset.view='templates';tab.textContent=UI_LABELS.LibraryTemplatesTab;q(root,'[data-view="saved"]').before(tab);tab.onclick=()=>owner.run(root,async valid=>{owner.view='templates';await owner.items(null,valid);});
    this.host=document.createElement('section');this.host.dataset.templatePanel='';this.host.hidden=true;
    this.host.innerHTML='<div data-template-list aria-label="Templates"></div><div class="template-editor"><h3 data-template-title></h3><p data-template-description></p><label>Heading<input data-template-heading maxlength="80" aria-label="Template heading"></label><label>Message<input data-template-message maxlength="80" aria-label="Template message"></label><button data-template-preview>Preview</button><div class="board" data-template-board></div><p>preview</p></div><div class="template-actions"><button data-template-initialize>Enable template recovery</button><button data-template-refresh>Refresh templates</button><button data-template-delete>Delete</button><button data-template-load class="primary"></button></div><p data-template-status role="status"></p><button data-template-retry hidden>Check original template outcome</button>';
    this.deleted=document.createElement('section');this.deleted.dataset.deletedTemplates='';this.deleted.hidden=true;this.deleted.innerHTML='<div data-template-deleted-list></div><p data-template-deleted-status role="status"></p><button data-template-deleted-refresh>Refresh templates</button>';
    content.append(this.host,this.deleted);this.confirm=document.createElement('dialog');this.confirm.setAttribute('aria-label','Permanently delete template?');this.confirm.innerHTML='<h2>Permanently delete template?</h2><p data-template-confirm-name></p><p>Remove this starter from Deleted. It cannot be restored through this Library. Saved boards and Playground content are unchanged.</p><button data-template-cancel>Cancel</button><button data-template-confirm>Delete permanently</button>';owner.workspace.shadowRoot.append(this.confirm);
    q(this.confirm,'[data-template-cancel]').onclick=()=>this.confirm.close();q(this.confirm,'[data-template-confirm]').onclick=()=>this.purge();
    this.confirm.oncancel=event=>{if(owner.working)event.preventDefault();};this.confirm.onclose=()=>{this.purgeTarget=null;if(root.open)q(root,'[data-view="deleted"]').focus();};root.addEventListener('close',()=>this.reset());
    this.installRecovery();this.hover=new BoardHover(root,(board,message)=>owner.board(board,message));
    for(const field of ['heading','message']){const input=q(this.host,`[data-template-${field}]`);input.oninput=()=>{this.preview=null;this.paintBlank();this.message('Preview the changed fields before using this template.');this.buttons();};input.onkeydown=event=>{if(event.key==='Enter'&&!event.isComposing&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!event.shiftKey){event.preventDefault();if(templateParameters(this.parameters()))this.render();}};}
    q(this.host,'[data-template-preview]').onclick=()=>this.render();q(this.host,'[data-template-load]').textContent=UI_LABELS.UseInPlayground;q(this.host,'[data-template-load]').onclick=()=>this.load();
    q(this.host,'[data-template-delete]').onclick=()=>this.change('hide',[this.selected]);
    q(this.host,'[data-template-initialize]').onclick=()=>owner.run(root,async valid=>{await this.client.status(true);valid();await this.refresh(valid);});
    q(this.host,'[data-template-refresh]').onclick=q(this.deleted,'[data-template-deleted-refresh]').onclick=()=>owner.run(root,valid=>this.refresh(valid));
    q(this.host,'[data-template-retry]').onclick=()=>owner.run(root,async valid=>{await this.client.retryOriginal();valid();if(owner.view==='deleted')owner.clearSelection();await this.refresh(valid);});
    const deletedRetry=document.createElement('button');deletedRetry.dataset.templateDeletedRetry='';deletedRetry.textContent='Check original template outcome';deletedRetry.hidden=true;deletedRetry.onclick=q(this.host,'[data-template-retry]').onclick;this.deleted.append(deletedRetry);
    const preview=document.createElement('div'),board=q(this.host,'[data-template-board]'),caption=board.nextElementSibling;preview.className='template-preview';board.before(preview);preview.append(board,caption);
    this.deleteButton=q(this.host,'[data-template-delete]');this.loadButton=q(this.host,'[data-template-load]');const footer=q(root,'[data-library-footer-actions]');footer.insertBefore(this.deleteButton,q(root,'[data-close]'));footer.append(this.loadButton);this.deleteButton.hidden=this.loadButton.hidden=true;
    this.status=q(this.host,'[data-template-status]');this.retry=q(this.host,'[data-template-retry]');q(root,'[data-library-footer-info]').append(this.status,this.retry);
    trashButton(this.deleteButton,UI_LABELS.DeleteTitleCase);
    trashButton(q(this.confirm,'[data-template-confirm]'),'Delete permanently',{iconOnly:false});
    dialogChrome(this.confirm,'[data-template-cancel]');
    const style=document.createElement('style');style.textContent=`
      .desktop-library[data-library-view="templates"] [data-library-detail]{display:none}
      [data-template-panel]{display:grid;grid-template-columns:minmax(180px,310px) minmax(0,1fr);grid-template-rows:minmax(0,1fr) 44px;gap:8px 16px;min-height:0;flex:1;overflow:hidden}
      [data-template-list]{display:flex;flex-direction:column;gap:8px;overflow:auto;min-height:0}
      [data-template-list] button{display:grid;gap:4px;text-align:left;justify-content:stretch;border:1px solid var(--divider-color)}
      [data-template-list] small{color:var(--vh-text-secondary);font-size:12px}
      .template-editor{min-width:0;min-height:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:28px 60px 72px 44px minmax(0,1fr);gap:8px}.template-editor h3,.template-editor p{margin:0;grid-column:1/-1}.template-editor h3,.template-editor>[data-template-description]{overflow:auto}.template-editor label{margin:0;min-width:0}.template-editor [data-template-preview]{grid-column:1/-1;border:1px solid var(--divider-color)}.template-preview{grid-column:1/-1;min-height:0;container-type:size;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;overflow:hidden}.template-preview .board{width:min(100%,max(0px,calc((100cqh - 30px) * 3.4)))}.template-preview p{font-size:12px;color:var(--vh-text-secondary)}
      .template-actions{grid-column:1/-1;display:flex;justify-content:end;gap:8px;flex-wrap:wrap}[data-template-status],[data-template-retry]{grid-column:1/-1;margin:0}
      [data-deleted-templates]{flex:none;padding-top:12px;border-top:1px solid var(--divider-color)}[data-template-deleted-list]{display:grid;gap:6px}.template-deleted-row{display:flex;align-items:center;gap:8px;padding:6px;border:1px solid var(--divider-color);border-radius:6px}.template-deleted-row>[data-deleted-template]{flex:1;text-align:left;justify-content:start}.template-deleted-row [data-template-purge]{background:var(--vh-text-error);color:var(--vh-text-on-accent)}[data-mixed-outcome]{display:flex;gap:8px;align-items:center;flex-wrap:wrap}[data-mixed-review-list]{max-height:35vh;overflow:auto}
    `;root.append(style);this.buttons();
  }
  reset(){this.hover?.cancel();this.preview=this.selected=this.state=null;if(this.confirm.open)this.confirm.close();if(this.recoveryDialog?.open)this.recoveryDialog.close();}
  parameters(){return {heading:q(this.host,'[data-template-heading]').value,message:q(this.host,'[data-template-message]').value};}
  signature(){return JSON.stringify([this.selected,this.parameters()]);}
  paintBlank(){this.owner.board(q(this.host,'[data-template-board]'),blankLibraryMessage());}
  message(text,error=false){const node=this.status;node.textContent=text;node.classList.toggle('error',error);}
  error(error){const message=ERRORS[error.code]||(this.client.pending?'The original action is unresolved. Check its outcome before another change.':'Templates is unavailable. Refresh before continuing.');this.message(message,true);q(this.deleted,'[data-template-deleted-status]').textContent=message;q(this.deleted,'[data-template-deleted-refresh]').hidden=false;}
  setView(view){
    if(this.owner.library.dataset?.libraryLoading==='true')return;
    if(view==='deleted')q(this.owner.library,'[data-items]').append(this.deleted);
    for(const child of q(this.owner.library,'[data-library-content]').children)if(child!==this.host&&child!==this.deleted)child.hidden=view==='templates';
    this.host.hidden=view!=='templates';this.deleted.hidden=view!=='deleted'||!this.deletedEntries().length;
    this.deleteButton.hidden=this.loadButton.hidden=view!=='templates';q(this.owner.library,'#library-selection-help').hidden=view==='templates';
    this.status.hidden=this.retry.hidden=view!=='templates';if(view==='templates')this.retry.hidden=!this.client.pending;
  }
  active(){return this.state?.catalog.filter(item=>!this.state.entries?.find(row=>row.id===item.id)?.hidden)||[];}
  deletedEntries(){return this.state?.entries?.filter(row=>row.hidden&&!row.purged)||[];}
  deletedSummaries(){return this.deletedEntries().map(row=>({id:row.id,revision:row.revision,name:this.state.catalog.find(item=>item.id===row.id).name,is_template:true}));}
  hasDeletedSelection(){return this.deletedSummaries().some(row=>this.owner.deletedSelection?.has(row.id));}
  syncDeletedSelection(){for(const row of this.deleted.querySelectorAll('[data-deleted-template]'))row.setAttribute('aria-pressed',String(this.owner.deletedSelection?.has(row.dataset.deletedTemplate)===true));}
  async readDeleted(entry,valid){
    const original=this.state,state=await this.client.status();valid();
    if(state.state!=='ready'||original?.state!=='ready'||state.store_id!==original.store_id||state.generation!==original.generation)throw Object.assign(new Error('Template recovery changed.'),{code:'stale_templates'});
    const row=state.entries.find(row=>row.id===entry.id);if(!row?.hidden||row.purged||row.revision!==entry.revision)throw Object.assign(new Error('Template recovery changed.'),{code:'stale_revision'});return entry;
  }
  installRecovery(){
    const owner=this.owner,root=owner.library;
    this.recoveryDialog=document.createElement('dialog');this.recoveryDialog.setAttribute('aria-label','Review deleted items');this.recoveryDialog.innerHTML='<h2 data-mixed-title></h2><p data-mixed-description></p><ul data-mixed-review-list></ul><p data-error role="alert"></p><button data-mixed-cancel>Cancel</button><button data-mixed-submit></button>';
    owner.workspace.shadowRoot.append(this.recoveryDialog);q(this.recoveryDialog,'[data-mixed-cancel]').onclick=()=>this.recoveryDialog.close();q(this.recoveryDialog,'[data-mixed-submit]').onclick=()=>this.submitRecovery();this.recoveryDialog.oncancel=event=>{if(owner.working)event.preventDefault();};this.recoveryDialog.onclose=()=>{this.recoveryCapture=null;if(root.open)q(root,'[data-view="deleted"]').focus();};
    dialogChrome(this.recoveryDialog,'[data-mixed-cancel]');
    this.outcome=document.createElement('section');this.outcome.dataset.mixedOutcome='';this.outcome.hidden=true;this.outcome.innerHTML='<span>Mixed recovery is unresolved. Check the original outcome before another change.</span><button data-mixed-storage>Retry Library</button><button data-mixed-check>Check original mixed outcome</button><button data-mixed-retry>Retry original mixed action</button>';
    q(root,'footer').before(this.outcome);
    q(this.outcome,'[data-mixed-storage]').onclick=()=>owner.run(root,async valid=>{await owner.client.status(true);valid();});
    q(this.outcome,'[data-mixed-check]').onclick=()=>this.recoverMixed(false);q(this.outcome,'[data-mixed-retry]').onclick=()=>this.recoverMixed(true);
  }
  openRecovery(permanent){
    const owner=this.owner;if(owner.working||owner.client.unresolved)return;
    return owner.run(owner.library,async valid=>{
      const entries=[...owner.pageEntries,...this.deletedSummaries()].filter(row=>owner.deletedSelection?.has(row.id));
      if(!entries.length||entries.length!==owner.deletedSelection.size||entries.length>64)throw Object.assign(new Error('Refresh the selected items.'),{code:'invalid_deleted_selection'});
      const templates=entries.filter(row=>row.is_template);if(!templates.length)return;
      await this.readDeleted(templates[0],valid);
      const page=await owner.client.page('page_items',{category_id:owner.pageScope.category_id,trashed:true,limit:1});valid();if(page.generation!==owner.pageScope.generation)throw Object.assign(new Error('Library changed.'),{code:'stale_generation'});
      this.showRecovery(entries,this.state,page.generation,permanent);
    });
  }
  openBundled(){
    const owner=this.owner;if(owner.working||owner.client.unresolved||owner.view!=='deleted')return;
    return owner.run(owner.library,async valid=>{
      const snapshot=owner.client.catalog?await owner.client.deletedOriginals():{generation:owner.pageScope.generation,entries:[]};valid();
      const state=await this.client.status();valid();
      // A final Library probe holds its generation constant across the template
      // read. Execute independently fences both captured generations again.
      const page=await owner.client.page('page_items',{trashed:true,limit:1});valid();if(page.generation!==snapshot.generation)throw Object.assign(new Error('Library changed.'),{code:'stale_generation'});
      const templates=state.state==='ready'?state.entries.filter(row=>row.hidden&&!row.purged).map(row=>({id:row.id,revision:row.revision,name:state.catalog.find(item=>item.id===row.id).name,is_template:true})):[];
      const entries=[...snapshot.entries,...templates];
      if(!entries.length){q(owner.library,'[data-status]').textContent='No deleted bundled items to restore.';return;}
      this.showRecovery(entries,state,snapshot.generation,false,true);
    });
  }
  showRecovery(entries,state,generation,permanent,bundled=false){
    if(entries.length>64||new Set(entries.map(row=>row.id)).size!==entries.length||bundled&&entries.some(row=>!row.is_template&&row.is_original!==true))throw Object.assign(new Error('Refresh the selected items.'),{code:'invalid_recovery_selection'});
    const owner=this.owner,templates=entries.filter(row=>row.is_template),boards=entries.filter(row=>!row.is_template);
    this.recoveryCapture=Object.freeze({entries:Object.freeze(entries.map(row=>Object.freeze({...row}))),state,bundled,arguments:Object.freeze({command:permanent?'purge':'restore',board_ids:Object.freeze(boards.map(row=>row.id)),generation,store_id:state.store_id,template_generation:state.generation,template_ids:Object.freeze(templates.map(row=>row.id)),confirm:permanent})});
    const title=permanent?'Permanently delete selected items?':bundled?'Restore all bundled items?':'Restore deleted items?';this.recoveryDialog.setAttribute('aria-label',title);q(this.recoveryDialog,'[data-mixed-title]').textContent=title;q(this.recoveryDialog,'[data-mixed-submit]').textContent=permanent?UI_LABELS.DeleteTitleCase:bundled?UI_LABELS.RestoreAllBundled:UI_LABELS.RestoreSelectedDeletedItems;
    const submit=q(this.recoveryDialog,'[data-mixed-submit]');submit.classList.remove('delete-button');submit.setAttribute('aria-label',submit.textContent);submit.title=submit.textContent;if(permanent)trashButton(submit,UI_LABELS.DeleteTitleCase,{iconOnly:false});
    q(this.recoveryDialog,'[data-mixed-description]').textContent=`${permanent?'Permanently delete':'Restore'} exactly these ${entries.length} ${bundled?'bundled':'selected'} items in one action. ${bundled?'All recoverable bundled graphics and starter templates across all categories are included; user-saved Deleted items are not. ':''}${permanent?'They cannot be recovered through this Library.':'Originals restore before saved copies; name collisions receive an unused recovery name.'}${!permanent&&entries.some(row=>row.is_original)?' Restoring originals can move their active saved replacements to Deleted.':''} Unselected items and Playground are unchanged. Nothing is published.`;
    q(this.recoveryDialog,'[data-mixed-review-list]').replaceChildren(...entries.map(entry=>{const row=document.createElement('li');row.textContent=entry.name+' · '+(entry.is_template?'template':entry.is_original?'bundled original':'saved board');return row;}));q(this.recoveryDialog,'[data-error]').textContent='';this.recoveryDialog.showModal();owner.focusAfterElement=q(this.recoveryDialog,'[data-mixed-cancel]');
  }
  submitRecovery(){
    const capture=this.recoveryCapture,owner=this.owner;if(!capture||owner.working||owner.client.unresolved)return;
    return owner.run(this.recoveryDialog,async valid=>{
      const args=capture.arguments;
      try{const result=args.board_ids.length&&args.template_ids.length?await this.mixed.mutate(args):args.board_ids.length?await owner.mutation(args.command==='purge'?'purge_selected':'restore_selected',{identities:[...args.board_ids],generation:args.generation},valid):await this.client.change(capture.state,args.command,[...args.template_ids],{confirm:args.confirm});valid();await this.finishRecovery(args.board_ids.length?result:{affected:String(args.template_ids.length)},valid);this.recoveryDialog.close();}
      catch(error){valid();q(this.recoveryDialog,'[data-error]').textContent=ERRORS[error.code]||'Recovery was not confirmed. Close this review and check the original outcome before another change.';}
    });
  }
  async finishRecovery(result,valid){
    const owner=this.owner;owner.clearSelection();q(owner.library,'[data-status]').textContent=`Completed recovery action for ${result.affected} items. Nothing was published.`;
    try{await owner.categories(owner.library,null,valid);await owner.items(null,valid);}catch{valid();q(owner.library,'[data-error]').textContent='The action committed, but display refresh failed. Refresh Library; do not repeat the action.';}
  }
  recoverMixed(retry){
    const owner=this.owner;if(owner.working)return;return owner.run(owner.library,async valid=>{
      const result=retry?await this.mixed.retryOriginal():await this.mixed.reconcile();valid();if(result.status==='committed')await this.finishRecovery(result,valid);else q(owner.library,'[data-status]').textContent='The original action has not committed. Retry only the original mixed action.';
    });
  }
  choose(identity){if(this.owner.working||this.client.pending||this.owner.client?.unresolved||!this.active().some(item=>item.id===identity))return;return this.owner.run(this.owner.library,async valid=>{this.selected=identity;this.showSelection();await this.previewSelected(valid);this.owner.focusAfterElement=q(this.host,`[data-template-id="${identity}"]`);});}
  showSelection(){this.preview=null;const item=this.active().find(entry=>entry.id===this.selected);for(const row of this.host.querySelectorAll('[data-template-id]'))row.setAttribute('aria-pressed',String(row.dataset.templateId===this.selected));q(this.host,'[data-template-title]').textContent=item?.name||BOARD_LABELS.NoTemplatesAvailable;q(this.host,'[data-template-description]').textContent=item?.description||'';for(const field of ['heading','message'])q(this.host,`[data-template-${field}]`).value=item?.defaults[field]||'';this.paintBlank();}
  handleKey(event){
    if(this.owner.working||this.client.pending||this.owner.client?.unresolved||this.owner.view!=='templates'||this.confirm.open||event.defaultPrevented||event.isComposing||event.ctrlKey||event.metaKey||event.altKey||event.shiftKey)return;
    const row=event.target.closest('[data-template-id]'),items=this.active();if(!row||!this.host.contains(row))return;
    const index=items.findIndex(item=>item.id===row.dataset.templateId);if(index<0)return;
    const target=event.key==='Home'||event.key==='PageUp'?0:event.key==='End'||event.key==='PageDown'?items.length-1:event.key==='ArrowUp'?Math.max(0,index-1):event.key==='ArrowDown'?Math.min(items.length-1,index+1):null;
    if(target!==null){event.preventDefault();event.stopPropagation();if(target!==index)return this.choose(items[target].id);}
  }
  async refresh(valid){
    const previous=this.selected,parameters=this.parameters();
    let state;
    try{state=await this.client.status();valid();}
    catch(error){valid();this.state=this.selected=this.preview=null;this.draw();this.error(error);q(this.deleted,'[data-template-deleted-status]').textContent='Template recovery could not be verified. Refresh before continuing.';this.deleted.hidden=this.owner.view!=='deleted';return;}
    this.state=state;this.draw();
    if(this.owner.view==='templates'&&this.selected){
      if(previous===this.selected)for(const field of ['heading','message'])q(this.host,`[data-template-${field}]`).value=parameters[field];
      try{await this.previewSelected(valid);}catch(error){valid();this.preview=null;this.error(error);}
      this.owner.focusAfterElement=q(this.host,`[data-template-id="${this.selected}"]`);
    }
    this.owner.focusAfter=this.owner.library;
  }
  draw(){
    this.hover?.cancel();
    const active=this.active();this.selected=active.some(item=>item.id===this.selected)?this.selected:active[0]?.id??null;this.preview=null;
    const list=q(this.host,'[data-template-list]');list.replaceChildren(...active.map(item=>{const row=document.createElement('button');row.dataset.templateId=item.id;row.setAttribute('aria-pressed',String(item.id===this.selected));row.setAttribute('aria-keyshortcuts','ArrowUp ArrowDown Home End PageUp PageDown');for(const field of ['name','category','description']){const text=document.createElement(field==='name'?'span':'small');text.textContent=item[field];row.append(text);}row.onclick=()=>this.choose(item.id);this.bindHover(row,item);return row;}));
    const item=active.find(entry=>entry.id===this.selected);q(this.host,'[data-template-title]').textContent=item?.name||BOARD_LABELS.NoTemplatesAvailable;q(this.host,'[data-template-description]').textContent=item?.description||'';
    for(const field of ['heading','message'])q(this.host,`[data-template-${field}]`).value=item?.defaults[field]||'';this.paintBlank();
    const deleted=q(this.deleted,'[data-template-deleted-list]');deleted.replaceChildren(...this.deletedSummaries().map(item=>{const row=document.createElement('div'),name=document.createElement('button'),purge=document.createElement('button'),restore=document.createElement('button');row.className='template-deleted-row';name.textContent=item.name+' · Templates';name.dataset.deletedTemplate=item.id;name.setAttribute('aria-describedby','library-selection-help');name.onclick=event=>this.owner.selectDeletedItem(item,event);name.onkeydown=event=>this.handleDeletedKey(event,item);purge.textContent='Delete permanently';purge.dataset.templatePurge='';purge.setAttribute('aria-label','Permanently delete template — '+item.name);restore.textContent='restore';restore.setAttribute('aria-label','restore template — '+item.name);restore.onclick=()=>this.change('restore',[item.id]);purge.onclick=()=>{if(!this.owner.working&&!this.owner.client.unresolved){this.purgeTarget={id:item.id,state:this.state};q(this.confirm,'[data-template-confirm-name]').textContent=item.name;this.confirm.showModal();q(this.confirm,'[data-template-cancel]').focus();}};row.append(name,purge,restore);return row;}));this.syncDeletedSelection();
    for(const row of deleted.children){row.className='template-deleted-row saved-board-row deleted-board-row';const button=row.querySelector('[data-deleted-template]'),item=this.deletedSummaries().find(item=>item.id===button.dataset.deletedTemplate);button.textContent='';const name=document.createElement('span'),type=document.createElement('span');name.className='saved-board-name';name.textContent=item.name;type.className='deleted-board-type';type.textContent='Template';button.append(name,type);const actions=document.createElement('div');actions.className='saved-board-actions';actions.setAttribute('role','group');actions.setAttribute('aria-label',item.name+' actions');actions.append(...[...row.children].filter(child=>child!==button));row.replaceChildren(button,actions);this.bindHover(button,this.state.catalog.find(value=>value.id===item.id));}
    q(this.deleted,'[data-template-deleted-status]').textContent='';q(this.deleted,'[data-template-deleted-refresh]').hidden=true;this.setView(this.owner.view);this.buttons();
    for(const row of deleted.children){const purge=row.querySelector('[data-template-purge]');purge.className='saved-icon';purge.title=UI_LABELS.PermanentlyDeleteItem;purge.innerHTML=LIBRARY_TRASH_ICON;}
    if(this.owner.view==='deleted'&&this.deletedEntries().length)q(this.owner.library,'[data-empty]').textContent='';
  }
  bindHover(row,item){
    if(!this.hover||!item)return;const state=this.state,view=this.owner.view,epoch=this.owner.epoch;
    this.hover.bind(row,async()=>{const reply=await this.client.preview(state,item.id,item.defaults,view==='deleted');return {name:item.name,message:reply.message};},()=>this.state===state&&this.owner.view===view&&this.owner.epoch===epoch&&!this.owner.working&&!this.owner.client.unresolved&&!this.client.pending&&!this.confirm.open&&!this.recoveryDialog.open);
  }
  async previewSelected(valid){
    if(!this.selected)return;const signature=this.signature(),reply=await this.client.preview(this.state,this.selected,this.parameters());valid();if(signature!==this.signature())return;
    this.preview={signature,reply};this.owner.board(q(this.host,'[data-template-board]'),reply.message);this.message(reply.warning_count?'Unsupported characters were replaced, following the normal board formatting rules.':'Preview only. Nothing was published.');
  }
  render(){if(this.owner.working||this.client.pending||this.owner.client?.unresolved)return;return this.owner.run(this.owner.library,async valid=>{this.owner.focusAfterElement=q(this.host,'[data-template-preview]');this.preview=null;try{await this.previewSelected(valid);}catch(error){valid();this.error(error);}});}
  load(){
    if(!this.preview||this.preview.signature!==this.signature()||this.owner.working||this.client.pending||this.owner.client?.unresolved)return;
    const workspace=this.owner.workspace,revision=workspace.draft.revision,generation=workspace.loadGeneration,signature=this.signature();
    return this.owner.run(this.owner.library,async valid=>{try{await this.previewSelected(valid);valid();if(!this.preview||signature!==this.signature()||revision!==workspace.draft.revision||generation!==workspace.loadGeneration)return;workspace.edit(()=>workspace.draft.load(this.preview.reply.message,workspace.values));this.owner.loaded=true;this.owner.library.close();}catch(error){valid();this.preview=null;this.error(error);}});
  }
  change(op,ids){if(this.owner.working||this.client.pending||this.owner.client?.unresolved||!ids.length)return;return this.owner.run(this.owner.library,async valid=>{try{await this.client.change(this.state,op,ids);valid();if(this.owner.view==='deleted')this.owner.clearSelection();await this.refresh(valid);}catch(error){valid();this.error(error);}});}
  purge(){const target=this.purgeTarget;if(!target||this.owner.working||this.client.pending||this.owner.client?.unresolved)return;return this.owner.run(this.owner.library,async valid=>{try{await this.client.change(target.state,'purge',[target.id],{confirm:true});valid();this.confirm.close();if(this.owner.view==='deleted')this.owner.clearSelection();await this.refresh(valid);}catch(error){valid();this.confirm.close();this.error(error);}});}
  buttons(){
    const blocked=this.owner.working||Boolean(this.client.pending)||this.owner.client.unresolved,ready=this.state?.state==='ready';
    for(const control of [...this.host.querySelectorAll('button'),...this.deleted.querySelectorAll('button')])control.disabled=blocked;
    q(this.host,'[data-template-initialize]').hidden=ready;this.deleteButton.disabled=blocked||!ready||!this.selected;this.deleteButton.title=ready?UI_LABELS.DeleteTemplateTooltip:'Enable template recovery before deleting starters.';
    q(this.host,'[data-template-initialize]').disabled=blocked||this.state?.state!=='uninitialized';
    q(this.host,'[data-template-preview]').disabled=blocked||!this.selected||!templateParameters(this.parameters());
    const load=this.loadButton;load.disabled=blocked||!this.preview||this.preview.signature!==this.signature();load.title=load.disabled?'Select a template and preview its current fields first.':UI_LABELS.UseTemplateTooltip;load.setAttribute('aria-description',load.title);
    const retry=this.retry;retry.hidden=this.owner.view!=='templates'||!this.client.pending;retry.disabled=this.owner.working;
    const deletedRetry=q(this.deleted,'[data-template-deleted-retry]');deletedRetry.hidden=!this.client.pending;deletedRetry.disabled=this.owner.working;
    for(const row of this.deleted.querySelectorAll('.template-deleted-row'))for(const button of row.querySelectorAll('button'))if(!button.dataset.deletedTemplate)button.hidden=(this.owner.deletedSelection?.size||0)>1;
    for(const button of this.confirm.querySelectorAll('button'))button.disabled=this.owner.working;
    if(this.outcome){this.outcome.hidden=!this.mixed.unresolved;for(const button of this.outcome.querySelectorAll('button'))button.disabled=this.owner.working;q(this.outcome,'[data-mixed-retry]').hidden=this.mixed.pending?.phase!=='prepared';}
    if(this.recoveryDialog){for(const button of this.recoveryDialog.querySelectorAll('button'))button.disabled=this.owner.working;q(this.recoveryDialog,'[data-mixed-submit]').disabled=blocked||!this.recoveryCapture;}
  }
  handleDeletedKey(event,item){
    if(event.defaultPrevented||event.isComposing||event.altKey||this.owner.working||this.owner.client.unresolved)return;
    const entries=[...this.owner.pageEntries,...this.deletedSummaries()],index=entries.findIndex(row=>row.id===item.id),target=event.key==='Home'||event.key==='PageUp'?0:event.key==='End'||event.key==='PageDown'?entries.length-1:event.key==='ArrowUp'?Math.max(0,index-1):event.key==='ArrowDown'?Math.min(entries.length-1,index+1):event.key===' '?index:null;if(target===null)return;
    const entry=entries[target],row=entry.is_template?q(this.deleted,`[data-deleted-template="${entry.id}"]`):q(this.owner.library,`[data-item="${entry.id}"]`);if(!row||row.disabled)return;
    event.preventDefault();event.stopPropagation();if((event.ctrlKey||event.metaKey)&&!event.shiftKey&&event.key!==' '){row.focus();return;}return this.owner.selectDeletedItem(entry,{ctrlKey:event.ctrlKey||event.metaKey,shiftKey:event.shiftKey,selectionAnchor:this.owner.deletedAnchor||item.id});
  }
}
