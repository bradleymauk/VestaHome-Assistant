import {validateMessage} from './editor.js';
import {RotationHistory,rotationHistoryProduct} from './rotation-history.js';
import {historyCapturedTime as capturedTime} from './library-client.js';
import {UI_LABELS,ROTATION_LABELS} from './board-labels.js';
import {BoardHover} from './board-hover.js';
import {renderStoredBoardPreview} from './board-renderer.js';
import {trashButton} from './library-icons.js';
import {dialogChrome,confirmDialogOnEnter} from './dialog-chrome.js';
import {friendlyDateTime,fullDateTime} from './date-display.js';
import {authorBadge,appendAuthorPreview} from './author-badge.js';
import {recordIdentity,recordTargetBit} from './record-identity.js';
import {appendRecordListFrame} from './record-row.js';
import {recordNavigationIndex,recordPageSize,recordSelectAllKey,recordSelection} from './record-navigation.js';
import {buttonFamily} from './button-families.js';
import {boardFeedback} from './board-feedback.js';
import {observeQuietly} from './quiet-observation.js';
import {themedTooltip} from './themed-tooltip.js';
import {matchesProjectionValue,reconcileCategoryRows,retainedProjectionRow,revealLibraryRecord} from './library-layout.js';
import {captureBrowserAuthority,recordReadCurrent,retainRecordPreview,retainRecordSelection,sameBrowserAuthority} from './record-read-scope.js';
import {BrowserOriginals,browserOriginalActor,createUuid} from './original-checkpoint.js';
import {VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from './note-board-settings.js';

export {historyCaptureWarning} from './board-feedback.js';

const failure=code=>Object.assign(new Error('History is unavailable. Refresh before continuing.'),{code});
const require=value=>{if(!value)throw failure('invalid_history_response');};
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const id=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const revision=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const bytes=value=>new TextEncoder().encode(value).length;
const isNote=entry=>entry?.target_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID||entry?.product==='Note';
export const historyFrameCompatible=(entry,noteEditor)=>Boolean(entry)&&
  Boolean(noteEditor)===(entry.kind==='rotation'?rotationHistoryProduct(entry)==='Note':isNote(entry));
function validateHistoryFrame(record,values) {
  try {return validateMessage(record.message,values,isNote(record)?'Note':'Flagship');}
  catch {throw failure('invalid_history_response');}
}
function paintHistoryFrame(renderer,host,message,display) {
  return renderStoredBoardPreview(host,message,display,'History preview',renderer);
}
const summaryKeys=['id','target_id','target_name','source','published_utc'];
function summary(value) {
  require(object(value)&&id(value.id)&&(isNote(value)&&value.source==='playground'||value.target_id===null&&value.source==='unknown'||typeof value.target_id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(value.target_id)));
  require(typeof value.target_name==='string'&&value.target_name.trim()===value.target_name&&value.target_name.length>0&&value.target_name.length<=80&&!/[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(value.target_name));
  require(['physical','playground','observed','unknown'].includes(value.source)&&capturedTime(value.published_utc));
}

export function historySelection(entries,current,identity,{ctrlKey=false,metaKey=false,shiftKey=false,anchor=null}={}) {
  const selection=recordSelection(entries,current,identity,{toggle:ctrlKey||metaKey,range:shiftKey,anchor});
  require(selection);return selection;
}

export function historyDeletion(scope,identities,operationId) {
  require([2,3,4,5].includes(scope?.schema_version)&&id(scope.store_id)&&revision(scope.revision)&&id(operationId));
  require(Array.isArray(identities)&&identities.length>0&&identities.length<=30&&new Set(identities).size===identities.length&&identities.every(value=>scope.entries.some(entry=>entry.id===value)));
  return Object.freeze({op:'delete',store_id:scope.store_id,revision:scope.revision,operation_id:operationId,identities:Object.freeze([...identities]),confirm:true});
}

export class HistoryClient {
  constructor(values) {this.values=values;this.hass=null;this.generation=0;this.busy=false;this.originals=new BrowserOriginals();}
  get pending(){return this.originals.read(this.actor);}
  set pending(value){this.originals.write(this.actor,value);}
  connect(hass) {if(!sameBrowserAuthority(hass,this.hass))this.generation++;this.actor=browserOriginalActor(hass);this.hass=hass;}
  retire(){this.generation++;}
  disconnect() {this.generation++;this.hass=null;}
  async request(payload) {
    if(this.busy||!this.hass?.callWS||this.hass.connection?.connected===false)throw failure(this.busy?'library_busy':'history_unavailable');
    const hass=this.hass,generation=this.generation,currentAuthority=captureBrowserAuthority(hass);this.busy=true;
    // Cancelling a hover retires its paint, not the outstanding transport read.
    let finish;const drain=this.readDrain=new Promise(resolve=>finish=resolve);
    try {
      const reply=await hass.callWS({type:'vestahome/history',payload:JSON.stringify(payload)});
      if(!currentAuthority(this.hass)||hass.connection?.connected===false||this.generation!==generation)throw failure('history_session_changed');
      require(object(reply)&&typeof reply.payload==='string'&&bytes(reply.payload)<=16384);
      const result=JSON.parse(reply.payload);require(object(result)&&id(result.store_id)&&revision(result.revision));
      require([1,2,3,4,5].includes(result.schema_version));
      if(payload.op==='get') {
        require(result.store_id===payload.store_id&&result.revision===payload.revision);
        summary(result.record);require(result.record.id===payload.identity);validateHistoryFrame(result.record,this.values);
        require(result.schema_version>=3||result.record.source!=='observed');
      } else {
        require(Array.isArray(result.entries)&&result.entries.length<=30);
        const seen=new Set();for(const entry of result.entries){summary(entry);require(!Object.hasOwn(entry,'message')&&!seen.has(entry.id));seen.add(entry.id);Object.freeze(entry);}
        require(result.schema_version>=3||result.entries.every(entry=>entry.source!=='observed'));
        Object.freeze(result.entries);
        if(payload.op==='delete') {
          const receipt=result.deletion;require(result.store_id===payload.store_id&&[2,3,4,5].includes(result.schema_version)&&object(receipt)&&receipt.operation_id===payload.operation_id&&revision(receipt.revision)&&BigInt(receipt.revision)===BigInt(payload.revision)+1n&&BigInt(result.revision)>=BigInt(receipt.revision)&&receipt.deleted_count===payload.identities.length);
          require(result.entries.every(entry=>!payload.identities.includes(entry.id)));Object.freeze(receipt);
        }
        if(payload.op==='upgrade')require(result.store_id===payload.store_id&&result.schema_version===3&&BigInt(result.revision)>BigInt(payload.revision));
      }
      return Object.freeze(result);
    } catch(error) {throw failure(typeof error?.code==='string'?error.code:'invalid_history_response');}
    finally {this.busy=false;finish();if(this.readDrain===drain)this.readDrain=null;}
  }
  list() {return this.request({op:'list'});}
  initialize() {return this.request({op:'initialize',confirm:true});}
  upgrade(scope) {if(this.pending)throw failure('history_action_pending');return this.request({op:'upgrade',store_id:scope.store_id,revision:scope.revision,confirm:true});}
  async delete(payload, send=(request,recovering)=>this.request(recovering?{...request,original_only:true}:request)) {
    if(this.busy||this.deleting)throw failure('library_busy');
    if(this.pending&&this.pending!==payload)throw failure('history_action_pending');
    const actor=this.actor,recovering=this.pending===payload;
    this.pending=payload;this.deleting=true;
    try {
      const page=await send(payload,recovering);
      if(this.actor!==actor||this.pending!==payload)throw failure('history_session_changed');
      this.pending=null;return page;
    }
    catch(error) {
      // Auth can be revoked by the server's post-await check AFTER SQL commits.
      // Keep that original request, like transport loss, until an authorized check.
      if(!recovering&&this.actor===actor&&this.pending===payload&&['stale_history','history_missing','history_store_changed','history_upgrade_required','history_operation_reused','invalid_history_request'].includes(error.code))this.pending=null;
      throw error;
    }
    finally {this.deleting=false;}
  }
  async get(scope,entry) {
    require(object(scope)&&id(scope.store_id)&&revision(scope.revision));
    entry=entry.identity?{...entry,id:entry.identity}:entry;summary(entry);
    const result=await this.request({op:'get',store_id:scope.store_id,revision:scope.revision,identity:entry.id});
    require(summaryKeys.every(key=>result.record[key]===entry[key]));return result.record;
  }
}

export class HistoryPanel {
  constructor(workspace,metadata,renderer) {
    this.workspace=workspace;this.metadata=metadata;this.renderer=renderer;this.client=new HistoryClient(workspace.values);this.epoch=0;this.working=false;
    this.button=workspace.shadowRoot.querySelector('[data-open-manage]');
    this.dialog=document.createElement('dialog');this.dialog.className='history-panel';this.dialog.setAttribute('aria-labelledby','history-title');this.dialog.dataset.publishHistory='';
    this.dialog.innerHTML=`<h2 id="history-title">${UI_LABELS.History}</h2><p>Boards and rotations · newest first · last 30 across all boards. Select to preview; Ctrl toggles and Shift extends the selection.</p><p data-notice role="status" aria-live="polite"></p><div data-entries role="listbox" aria-label="Board History" aria-multiselectable="true"></div><section data-detail hidden><div class="board" data-preview role="img"></div></section><footer><span data-count aria-live="polite"></span><button data-refresh>refresh</button><button data-initialize hidden>Initialize History</button><button data-upgrade hidden>Upgrade History</button><button data-check-history-original hidden>Check original deletion</button><button data-delete-selected hidden disabled>${UI_LABELS.DeleteTitleCase}</button><button data-close>Close</button><button data-load class="primary" disabled>${UI_LABELS.UseInPlayground}</button></footer>`;
    workspace.shadowRoot.append(this.dialog);
    this.rotationHistory=new RotationHistory(this);
    this.q('[data-entries]').tabIndex=-1;
    this.detail=this.q('[data-detail]');this.previewElement=this.q('[data-preview]');this.q('[data-load]').hidden=true;
    trashButton(this.q('[data-delete-selected]'),UI_LABELS.DeleteSelectedHistoryEntries);
    this.hover=new BoardHover(this.dialog,(board,message)=>paintHistoryFrame(renderer,board,message,metadata.display),{escapeThrough:()=>Boolean(this.manager?.dialog.open),settled:()=>this.manager?.historyWatch?.poke()});
    this.confirm=document.createElement('dialog');this.confirm.setAttribute('aria-labelledby','history-initialize-title');
    this.confirm.innerHTML=`<h2 id="history-initialize-title"></h2><p data-confirm-description></p><footer><button data-cancel autofocus>${UI_LABELS.Cancel}</button><button data-confirm></button></footer>`;
    this.confirmRecords=document.createElement('ul');this.confirmRecords.className='record-review-list';this.confirmRecords.hidden=true;this.confirm.querySelector('[data-confirm-description]').after(this.confirmRecords);
    workspace.shadowRoot.append(this.confirm);
    confirmDialogOnEnter(this.confirm);
    this.q('[data-close]').onclick=()=>this.dialog.close();this.q('[data-refresh]').onclick=()=>this.refresh();
    this.q('[data-load]').onclick=()=>this.load();this.q('[data-initialize]').onclick=()=>this.ask('initialize');
    this.q('[data-upgrade]').onclick=()=>this.ask('upgrade');this.q('[data-delete-selected]').onclick=()=>this.ask('delete');this.q('[data-check-history-original]').onclick=()=>this.remove(this.client.pending);
    this.confirm.querySelector('[data-cancel]').onclick=()=>this.confirm.close();
    this.confirm.querySelector('[data-confirm]').onclick=()=>this.confirmChoice();
    this.confirm.onclose=()=>{this.confirmAction=null;this.manager?.historyWatch?.poke();if(this.dialog.open)(this.returnFocus?.isConnected?this.returnFocus:this.refreshFocus()).focus();};
    this.dialog.onclose=()=>{if(this.dialog.open)return;this.retirePresentation();if(workspace.isConnected)this.closeFocus().focus();};
    dialogChrome(this.dialog);dialogChrome(this.confirm,'[data-cancel]');
  }
  q(selector) {if(selector==='[data-detail]'&&this.detail)return this.detail;if(selector==='[data-preview]'&&this.previewElement)return this.previewElement;return this.dialog.querySelector(selector);}
  connect(hass) {this.client.connect(hass);}
  refreshFocus() {return this.manager?.refreshFocus()||this.q('[data-refresh]');}
  disconnect() {this.client.disconnect();this.dialog.close();this.retirePresentation();}
  retirePresentation(){
    this.epoch++;this.operation=null;this.working=false;this.confirmAction=null;this.confirm.close();this.clear();
    this.selection=new Set();this.anchor=null;this.scope=null;this.historyRevisionRejected=false;this.historyRows=this.historyContext=this.historyConnection=this.historyRenderer=null;
    this.q('[data-entries]').replaceChildren();
  }
  retirePreview(){this.previewVersion=(this.previewVersion||0)+1;this.previewRequest=null;}
  clear() {this.retirePreview();this.historyCarousel?.dispose();this.historyCarousel=null;this.hover?.cancel();this.selected=null;this.preview=null;this.q('[data-preview]').replaceChildren();this.q('[data-preview]').classList.remove('rotation-history-preview');this.q('[data-preview]').removeAttribute('data-note-preview-frame');this.q('[data-preview]').setAttribute('role','img');this.q('[data-detail]').hidden=true;this.q('[data-load]').disabled=true;}
  async open(managed=false) {if(this.manager&&!managed)return this.manager.open('history');if(this.dialog.open)return this.refresh();this.epoch++;const epoch=this.epoch;this.loaded=false;this.rotationDestination=null;if(managed)this.dialog.show();else this.dialog.showModal();await this.workDrain;if(epoch!==this.epoch||!this.dialog.open||!this.workspace.isConnected)return;await this.refresh();if(this.dialog.open&&!this.working)(this.q('[data-entries]').children[0]?.querySelector('[data-history-select]')||this.refreshFocus()).focus();}
  valid(epoch) {if(epoch!==this.epoch||!this.dialog.open||!this.workspace.isConnected)throw failure('history_session_changed');}
  controls() {
    const count=this.selection?.size??0,pending=Boolean(this.client.pending);
    for(const button of this.dialog.querySelectorAll('footer button'))button.disabled=button.matches('[data-close]')?false:this.working;
    this.q('[data-load]').disabled=this.working||!this.preview||count!==1||!this.canLoad(this.preview.record);
    const bulkDelete=count>1&&[2,3,4,5].includes(this.scope?.schema_version);
    this.q('[data-delete-selected]').hidden=!bulkDelete;
    this.q('[data-delete-selected]').disabled=this.working||pending||this.historyRevisionRejected||!bulkDelete;
    this.q('[data-upgrade]').disabled=this.isNoteHistoryScope||this.working||pending||this.historyRevisionRejected;this.q('[data-initialize]').disabled=this.isNoteHistoryScope||this.working||pending||this.historyRevisionRejected;
    this.q('[data-check-history-original]').hidden=!pending;this.q('[data-count]').textContent='';
    for(const row of this.q('[data-entries]').children) {
      row.querySelector('[data-history-select]').setAttribute('aria-selected',String(this.selection?.has(row.dataset.identity)));
      for(const button of row.querySelectorAll('[data-row-action]')) {const deleting=button.dataset.rowAction==='delete';button.hidden=count>1;button.disabled=this.working||pending||this.historyRevisionRejected||(deleting?!([2,3,4,5].includes(this.scope?.schema_version)):!this.canLoad(this.scope?.entries.find(entry=>entry.id===row.dataset.identity)));}
    }
    this.readRetry?.sync();this.manager?.syncRefresh?.();
  }
  ask(kind,entry=null,focus=null) {
    if(this.isNoteHistoryScope&&kind!=='delete'||this.working||this.client.pending||this.historyRevisionRejected)return;
    this.retirePreview();
    if(kind==='delete'&&entry){this.selection=new Set([entry.id]);this.anchor=entry.id;this.clear();this.controls();}
    const identities=this.scope?.entries.filter(value=>this.selection?.has(value.id)).map(value=>value.id)??[];
    if(kind==='delete'&&(!identities.length||!([2,3,4,5].includes(this.scope?.schema_version))))return;
    let payload=kind==='delete'?historyDeletion(this.scope,identities,createUuid()):null;if(payload&&this.scope.schema_version===5)payload=this.rotationHistory.deletion(this.scope,payload);
    this.confirmAction={kind,payload,scope:this.scope,epoch:this.epoch,generation:this.client.generation};this.returnFocus=focus??this.q(kind==='delete'?'[data-delete-selected]':kind==='upgrade'?'[data-upgrade]':'[data-initialize]');
    if(this.confirmRecords){this.confirmRecords.hidden=kind!=='delete';this.confirmRecords.replaceChildren(...(kind==='delete'?this.scope.entries.filter(row=>identities.includes(row.id)).map(row=>{const item=document.createElement('li');item.textContent=[row.target_name,friendlyDateTime(row.published_utc)].join(' · ');return item;}):[]));}
    const text=kind==='delete'?[UI_LABELS.DeleteHistoryConfirmationTitle,UI_LABELS.DeleteHistoryConfirmationHelp,UI_LABELS.DeleteTitleCase]:kind==='upgrade'?['Upgrade History?','Enable observed-board capture and deletion by explicitly upgrading this store. Existing entries, deletion receipts and its identity are preserved. Current and Saved are unchanged. Older integration versions cannot open the upgraded History.','Upgrade History']:['Initialize History?','Create a new empty History only if no store or registration exists. Existing or damaged data will never be overwritten. This does not restore missing History.','Initialize History'];
    this.confirm.querySelector('h2').textContent=text[0];this.confirm.querySelector('[data-confirm-description]').textContent=text[1];const submit=this.confirm.querySelector('[data-confirm]');submit.textContent=text[2];submit.classList.remove('delete-button');submit.removeAttribute('aria-label');submit.removeAttribute('title');if(kind==='delete')submit.classList.add('delete-button');this.confirm.showModal();this.confirm.querySelector('[data-cancel]').focus();
  }
  confirmChoice() {
    const action=this.confirmAction;this.confirmAction=null;this.confirm.close();
    if(!action||!this.dialog.open||this.scope!==action.scope||this.epoch!==action.epoch||this.client.generation!==action.generation)return;
    if(action.kind==='delete')return this.remove(action.payload);
    if(action.kind==='upgrade')return this.upgrade(action.scope);
    return this.refresh(true);
  }
  readFailed(error) {
    this.historyRows=this.historyContext=this.historyConnection=this.historyRenderer=null;
    this.clear();this.selection=new Set();this.anchor=null;this.scope=null;this.q('[data-entries]').replaceChildren();this.q('[data-upgrade]').hidden=true;this.q('[data-initialize]').hidden=true;boardFeedback(this.q('[data-notice]'),this.client.pending?'Deletion outcome is not confirmed. Check the original deletion; do not start another.':error?.code==='stale_history'?'History changed or the original deletion receipt expired. Refresh and review History before a new action. Nothing was replayed.':'History unavailable. Refresh before continuing.','error');
  }
  async run(operation) {
    if(this.working)return;this.retirePreview();this.focusAfter=null;this.working=true;const epoch=this.epoch,token=this.operation={};let failed=false;this.controls();
    const generation=this.client.generation,authority=captureBrowserAuthority(this.workspace._hass);
    const valid=()=>{this.valid(epoch);if(generation!==this.client.generation||!authority(this.workspace._hass))throw failure('history_session_changed');};
    let finish;const drain=this.workDrain=new Promise(resolve=>finish=resolve);
    try {this.hover?.cancel();if(this.previewRead)await this.previewRead;if(this.observation)await this.observation;if(this.client.readDrain)await this.client.readDrain;valid();await operation(valid);}
    catch(error) {if(epoch===this.epoch&&this.dialog.open){failed=true;this.readFailed(error);}}
    finally {finish();if(this.workDrain===drain)this.workDrain=null;if(this.operation===token){this.working=false;const focus=this.focusAfter;this.focusAfter=null;if(epoch===this.epoch&&this.dialog.open){this.controls();if(failed)(this.client.pending?this.q('[data-check-history-original]'):this.readRetry?.button||this.q('[data-refresh]')).focus?.();else if(focus&&!focus.disabled)focus.focus?.();}}this.manager?.historyWatch?.poke();}
  }
  observe(){
    if(this.working||this.previewRead||this.observation||this.client.busy||!this.dialog.open||this.confirm.open||this.client.pending||!this.scope||!this.workspace.isConnected)return;
    const scope=this.scope,selection=this.selection,preview=this.preview;
    const current=recordReadCurrent(this,this.dialog,()=>scope===this.scope&&selection===this.selection&&preview===this.preview&&!this.working&&!this.confirm.open&&!this.client.pending);
    return observeQuietly(this,{current,read:()=>this.readHistoryPage(),
      apply:page=>{if(this.historyRevisionRejected||JSON.stringify(page)!==JSON.stringify(scope)){this.adopt(page,{retain:true});this.controls();}},
      failed:error=>{this.readFailed(error);this.controls();}});
  }
  async readHistoryPage(){return await this.rotationHistory?.page()??await this.client.list();}

  async readReviewedHistoryFrame(scope,entry,valid,rebase=()=>{}){
    const read=async(page,exact)=>{const record=await this.client.get(page,exact);valid();return record;};
    try{return await read(scope,entry);}
    catch(error){
      if(error.code!=='stale_history')throw error;
      valid();
      const fresh=await this.readHistoryPage();valid();
      if(fresh.store_id!==scope.store_id||fresh.schema_version!==scope.schema_version||fresh.collection!==scope.collection||fresh.policy_revision!==scope.policy_revision)
        throw failure('history_session_changed');
      const exact=fresh.entries.find(candidate=>candidate.id===entry.id);
      if(this.adopt(fresh,{retain:true})===false)return null;
      if(!exact||!matchesProjectionValue(entry,exact))return null;
      rebase(fresh);valid();
      try{return await read(fresh,exact);}
      catch(next){if(next.code!=='stale_history')throw next;return null;}
    }
  }
  refresh(initialize=false) {
    if(this.working)return;
    const retain=Boolean(this.scope);
    if(!retain){
      this.historyRows=this.historyContext=this.historyConnection=this.historyRenderer=null;
      this.epoch++;this.clear();this.selection=new Set();this.anchor=null;
      boardFeedback(this.q('[data-notice]'),this.client.pending?'Deletion outcome is not confirmed. Check the original deletion; do not start another.':'',this.client.pending?'error':undefined);
      this.q('[data-initialize]').hidden=true;this.q('[data-upgrade]').hidden=true;
      const entries=this.q('[data-entries]');entries.replaceChildren();entries.dataset.listState='loading';entries.textContent=UI_LABELS.HistoryLoading;
    }
    return this.run(async valid=>{
      if(initialize)await this.client.initialize();valid();
      const page=await this.readHistoryPage();valid();
      this.adopt(page,{retain});
    });
  }
  createHistoryRow(binding) {
      const {entry,index}=binding;
      const active=()=>this.historyRows?.get(binding.entry.id)===binding&&this.scope===binding.scope&&this.epoch===binding.epoch&&this.client.generation===binding.generation&&this.workspace._hass?.connection===binding.connection&&this.workspace.isConnected&&this.dialog.open;
      const row=document.createElement('div');row.className='history-row';row.dataset.identity=entry.id;row.setAttribute('role','presentation');
      const choice=document.createElement('button');choice.type='button';choice.className='history-select';choice.dataset.historySelect='';choice.tabIndex=index===0?0:-1;choice.setAttribute('role','option');choice.setAttribute('aria-selected','false');choice.setAttribute('aria-keyshortcuts','Delete Control+A Control+Space Shift+ArrowUp Shift+ArrowDown Shift+Home Shift+End');
      const badge=recordTargetBit(entry.target_id===null?null:entry.target_name,this.renderer,this.workspace.values,this.metadata.display);
      const timestamp = friendlyDateTime(entry.published_utc);
      const {label, date} = recordIdentity((entry.source === 'observed' ? 'Observed on ' : '') + entry.target_name,
        timestamp, {className: 'history-label', dateTime: entry.published_utc});
      const tooltip = document.createElement('span');
      const tooltipDate = document.createElement('span');
      tooltipDate.textContent = fullDateTime(entry.published_utc);
      tooltip.append(authorBadge(entry.author, {accent: entry.author_accent, showTooltip: false}), tooltipDate);
      themedTooltip(date, tooltip);
      choice.setAttribute('aria-description',entry.kind==='rotation'?ROTATION_LABELS.RotationHistoryPublished:entry.source==='playground'?'Playground':entry.source==='observed'?'Observed physical board':'Published physical board');buttonFamily(choice,'Secondary');choice.append(badge,authorBadge(entry.author,{accent:entry.author_accent}),label);
      const actions=document.createElement('div');actions.className='history-actions';actions.setAttribute('role','group');actions.setAttribute('aria-label',`${entry.target_name} actions`);appendRecordListFrame(row,choice,null,actions,{selectionClass:'record-row-selection'});
      for(const [action,text] of [['delete',UI_LABELS.DeleteTitleCase],['load',entry.kind==='rotation'?ROTATION_LABELS.UseInLibrary:UI_LABELS.UseInPlayground]]) {
        const button=document.createElement('button');button.type='button';button.dataset.rowAction=action;button.textContent=text;button.setAttribute('aria-label',`${text}: ${entry.target_name}`);
        if(action==='delete')trashButton(button,`${text}: ${entry.target_name}`);else{button.className='primary';buttonFamily(button,'Primary');}
        button.onclick=event=>{event.stopPropagation();if(!active())return;const current=binding.entry;if(action==='delete')this.ask('delete',current,button);else if(this.canLoad(current)){if(current.kind==='rotation')return this.loadRotation(current);return this.select(current).then(()=>{if(active()&&this.selected===current&&this.preview)return this.load();});}};actions.append(button);
      }
      choice.onclick=event=>{if(!active())return;for(const child of this.q('[data-entries]').children)child.querySelector('[data-history-select]').tabIndex=child===row?0:-1;return this.select(binding.entry,event);};choice.onkeydown=event=>{if(active())return this.key(event,binding.entry,binding.index);};
      row.onkeydown=event=>{if(active())return this.key(event,binding.entry,binding.index);};
      row.onclick=event=>{if(!active()||event.target.closest('button,input,select,a'))return;choice.focus({preventScroll:true});if(event.target.closest('[data-detail]'))return;return choice.onclick(event);};
      if(entry.kind!=='rotation')this.hover?.bind(choice,async()=>{const entry=binding.entry,record=await this.client.get(binding.scope,entry);return {name:entry.target_name,message:record.message};},()=>active()&&!this.working&&!this.previewRead&&!this.client.pending&&!this.confirm.open);return row;
  }
  admitHistoryRevision(page){
    const prior=this.admittedHistoryRevision,hass=this.workspace._hass;
    const scope=JSON.stringify([page.store_id,page.collection,page.policy_revision,this.client.generation,Boolean(this.isNoteHistoryScope)]);
    if(prior?.scope===scope&&prior.authority(hass)&&BigInt(page.revision)<prior.revision){
      this.historyRevisionRejected=true;
      if(!this.scope){const entries=this.q('[data-entries]');entries.replaceChildren();entries.dataset.listState='unavailable';}
      boardFeedback(this.q('[data-notice]'),'History returned an older revision. Refresh before continuing.','error');
      this.controls();
      return false;
    }
    this.admittedHistoryRevision={scope,authority:captureBrowserAuthority(hass),revision:BigInt(page.revision)};
    this.historyRevisionRejected=false;
    return true;
  }
  adopt(page,{retain=false}={}) {
    if(!this.admitHistoryRevision(page))return false;
    const host=this.q('[data-entries]'),focused=this.workspace?.shadowRoot?.activeElement,scrollTop=host.scrollTop,scrollLeft=host.scrollLeft;
    const context=JSON.stringify([page.store_id,page.schema_version,page.collection,page.policy_revision,this.epoch,this.client.generation,this.metadata.display,[...this.workspace.values],this.workspace.specialBit,Boolean(this.isNoteHistoryScope),new Date().toDateString()]);
    const sameContext=retain&&this.historyContext===context&&this.historyConnection===this.workspace._hass?.connection&&this.historyRenderer===this.renderer;
    const focusedRow=retain?focused?.closest?.('.history-row'):null,focusId=focusedRow?.dataset.identity,focusAction=focused?.dataset?.rowAction;
    const selection=retainRecordSelection(page.entries,this.selection,sameContext);
    const nextSelected=page.entries.find(entry=>entry.id===this.selected?.id);
    const selected=retainRecordPreview(nextSelected,sameContext,entry=>matchesProjectionValue(this.historyRows?.get(entry.id)?.signature,JSON.stringify(entry)));
    const anchor=sameContext&&page.entries.some(entry=>entry.id===this.anchor)?this.anchor:null;
    // Retire an in-flight hover's paint before its retained row receives a new scope.
    this.hover?.cancel();this.scope=page;this.selection=selection;this.anchor=anchor;
    if(!selected){if(!sameContext||this.selected||this.preview)this.clear();}else this.selected=selected;
    boardFeedback(this.q('[data-notice]'),this.client.pending?'An original deletion needs its outcome checked.':'',this.client.pending?'error':'idle');
    this.q('[data-initialize]').hidden=this.isNoteHistoryScope||page.initialized!==false;this.q('[data-upgrade]').hidden=this.isNoteHistoryScope||page.schema_version>=3;
    const records=new Map();
    for(const [index,entry]of page.entries.entries()){
      const signature=JSON.stringify(entry),prior=retainedProjectionRow(this.historyRows,entry.id,host,sameContext);
      const binding=prior?.signature===signature?prior:{signature,entry,index,scope:page,epoch:this.epoch};
      Object.assign(binding,{entry,index,scope:page,epoch:this.epoch,generation:this.client.generation,connection:this.workspace._hass?.connection});
      binding.row??=HistoryPanel.prototype.createHistoryRow.call(this,binding);records.set(entry.id,binding);
    }
    if(!host.children.length)host.textContent='';
    reconcileCategoryRows(host,[...records.values()].map(binding=>binding.row),{animate:false});
    this.historyRows=records;this.historyContext=context;this.historyConnection=this.workspace._hass?.connection;this.historyRenderer=this.renderer;
    host.dataset.listState=page.entries.length?'populated':'empty';
    if(!page.entries.length)host.textContent=UI_LABELS.NoHistoryMessages;
    if(retain){
      const rows=[...host.children],row=rows.find(row=>row.dataset.identity===selected?.id);
      if(row&&this.preview)row.append(this.q('[data-detail]'));
      if(focusId){const next=rows.find(row=>row.dataset.identity===focusId)?.querySelector(focusAction?`[data-row-action="${focusAction}"]`:'[data-history-select]');if(next){for(const row of rows)row.querySelector('[data-history-select]').tabIndex=row.dataset.identity===focusId?0:-1;next.focus({preventScroll:true});}}
    }
    if(Number.isFinite(scrollTop))host.scrollTop=scrollTop;if(Number.isFinite(scrollLeft))host.scrollLeft=scrollLeft;
  }
  key(event,entry,index) {
    if(event.target!==event.currentTarget&&event.target.closest?.('.history-row')!==event.currentTarget||event.defaultPrevented||event.isComposing||event.altKey||this.working||event.target.matches?.('input,textarea,select')||event.target.closest?.('[contenteditable]:not([contenteditable="false"])'))return;
    const entries=this.scope.entries;
    if(event.key==='Delete'){if(event.repeat||event.ctrlKey||event.metaKey||event.shiftKey)return;event.preventDefault();event.stopPropagation?.();if(!this.selection?.has(entry.id))this.selection=new Set([entry.id]);this.ask('delete',null,event.currentTarget.querySelector?.('[data-history-select]')||event.currentTarget);return;}
    if(event.key===' '&&event.repeat)return;
    const modifier=Boolean(event.ctrlKey||event.metaKey);
    if(recordSelectAllKey(event)){event.preventDefault();event.stopPropagation?.();this.selection=new Set(entries.map(value=>value.id));this.anchor=entry.id;this.clear();this.controls();return;}
    const host=this.q('[data-entries]');let next=recordNavigationIndex(event.key,index,entries.length,recordPageSize(host,host.children[index]));
    if(next===null){if(event.key!==' ')return;next=index;}
    event.preventDefault();const row=host.children[next];
    for(const child of host.children)child.querySelector('[data-history-select]').tabIndex=child===row?0:-1;
    const choice=row.querySelector('[data-history-select]');
    choice.focus({preventScroll:true});revealLibraryRecord(host,choice);
    if(modifier&&!event.shiftKey&&event.key!==' ')return;
    if(event.shiftKey&&!this.anchor)this.anchor=entry.id;
    this.select(entries[next],{ctrlKey:modifier&&(event.key===' '||event.shiftKey),shiftKey:event.shiftKey});
  }
  select(entry,event={}) {
    if(this.working)return Promise.resolve();
    const selection=historySelection(this.scope.entries,this.selection??[],entry.id,{...event,ctrlKey:Boolean(event.ctrlKey),shiftKey:Boolean(event.shiftKey),anchor:this.anchor});
    this.selection=new Set(selection.identities);this.anchor=selection.anchor;this.clear();this.controls();
    if(this.selection.size!==1)return Promise.resolve();
    const selected=this.scope.entries.find(item=>this.selection.has(item.id));
    this.selected=selected;return this.queuePreview(selected);
  }
  queuePreview(selected){
    // Selection owns metadata immediately. One drained transport read and one
    // latest intent keep obsolete previews from blocking keys or queuing work.
    // Foreground run() retires this owner before its normal admission fences.
    if(this.client.pending||this.confirm?.open||!this.dialog.open||!this.workspace.isConnected||this.workspace._hass?.connection?.connected===false)return Promise.resolve();
    this.previewRequest={selected,scope:this.scope,selection:this.selection,version:this.previewVersion,current:recordReadCurrent(this,this.dialog)};
    if(this.previewRead)return this.previewRead;
    const drain=Promise.resolve().then(async()=>{
      while(this.previewRequest){
        const next=this.previewRequest;this.previewRequest=null;
        const current=()=>next.current()&&next.version===this.previewVersion&&next.scope===this.scope&&next.selection===this.selection&&this.selection?.size===1&&this.selection.has(next.selected.id)&&!this.working&&!this.confirm?.open&&!this.client.pending;
        const valid=()=>{if(!current())throw failure('history_session_changed');};
        try{
          this.hover?.cancel();if(this.observation)await this.observation;if(this.client.readDrain)await this.client.readDrain;if(!current())continue;
          if(next.selected.kind==='rotation'){
            require(next.scope.schema_version===5&&this.rotationHistory);await this.rotationHistory.show(next.scope,next.selected,valid);valid();
          }else{
            const record=await this.readReviewedHistoryFrame(next.scope,next.selected,valid,fresh=>{
              next.scope=fresh;next.selection=this.selection;
            });
            if(!record){this.controls();continue;}
            valid();
            this.preview={record,draftRevision:this.workspace.draft.revision,session:this.workspace.session.generation};
            paintHistoryFrame(this.renderer,this.q('[data-preview]'),record.message,this.metadata.display);appendAuthorPreview(this.q('[data-preview]'),next.selected,{date:next.selected.published_utc});this.q('[data-detail]').hidden=false;
            const row=[...this.q('[data-entries]').children].find(row=>row.dataset?.identity===next.selected.id);if(row)row.append(this.q('[data-detail]'));
          }
          this.controls();
        }catch(error){if(current()){this.readFailed(error);this.controls();(this.client.pending?this.q('[data-check-history-original]'):this.readRetry?.button||this.q('[data-refresh]')).focus?.();}}
      }
    }).finally(()=>{if(this.previewRead===drain)this.previewRead=null;this.manager?.historyWatch?.poke();});
    this.previewRead=drain;return drain;
  }
  remove(payload) {
    if(this.working||!payload||this.historyRevisionRejected&&this.client.pending!==payload)return;
    const before=this.scope?.entries??[],index=before.findIndex(entry=>payload.identities.includes(entry.id));
    return this.run(async valid=>{
      const send=payload.op==='rotation_history_hide'?(request,recovering)=>this.rotationHistory.remove(request,recovering):undefined;
      const recovering=this.client.pending===payload;
      const receipt=await this.client.delete(payload,send);valid();
      const page=recovering?await this.readHistoryPage():receipt;
      valid();if(this.adopt(page)===false)return;
      // Focus after run restores controls: a disabled Refresh cannot own focus.
      const rows=this.q('[data-entries]').children,target=rows[Math.max(0,Math.min(index,rows.length-1))];if(target){for(const row of rows)row.querySelector('[data-history-select]').tabIndex=row===target?0:-1;this.focusAfter=target.querySelector('[data-history-select]');}else this.focusAfter=this.refreshFocus();
    });
  }
  upgrade(scope) {if(this.working||this.historyRevisionRejected)return;return this.run(async valid=>{const page=await this.client.upgrade(scope);valid();if(this.adopt(page)!==false)this.focusAfter=this.refreshFocus();});}
  canLoad(entry){
    if(this.historyRevisionRejected||!historyFrameCompatible(entry,this.isNoteHistoryScope))return false;
    if(entry.kind==='rotation')return this.scope?.schema_version===5&&
      (!this.isNoteHistoryScope||typeof this.workspace.openNoteLibrary==='function');
    return !this.isNoteHistoryScope||typeof this.loadNoteFrame==='function';
  }
  load() {
    if(this.working||!this.preview||this.selection?.size!==1||!this.canLoad(this.preview.record))return;const capture=this.preview,entry=this.selected,scope=this.scope;
    return this.run(async valid=>{
      const record=await this.readReviewedHistoryFrame(scope,entry,valid);
      if(!record)return;
      valid();
      if(this.preview!==capture||this.workspace.draft.revision!==capture.draftRevision||this.workspace.session.generation!==capture.session)throw failure('stale_history');
      if(!this.canLoad(record))throw failure('stale_history');
      if(isNote(record)){if(this.loadNoteFrame(record.message))this.dialog.close();return;}
      this.workspace.stopPreview();this.workspace.edit(()=>this.workspace.draft.load(record.message,this.workspace.values));this.loaded=true;this.dialog.close();this.workspace.input.focus();
    });
  }
  loadRotation(entry){
    if(this.working||this.client.pending||entry.kind!=='rotation'||!this.canLoad(entry)||!this.scope.entries.includes(entry))return;
    const scope=this.scope,connection=this.workspace._hass.connection,editor=this.workspace.libraryPanel?.rotation;
    if(!editor)return;
    return this.run(async valid=>{
      const product=rotationHistoryProduct(entry),trigger=this.manager?.noteHistoryOpener??this.button;
      const current=()=>{valid();if(this.scope!==scope||this.workspace._hass.connection!==connection||!this.canLoad(entry))throw failure('stale_history');};
      const openLibrary=product==='Note'?()=>this.workspace.openNoteLibrary(trigger):null;
      const adopted=await editor.useHistory(check=>this.rotationHistory.readAll(scope,entry,check),current,{product,openLibrary});current();
      if(adopted){this.rotationDestination={editor,epoch:editor.epoch,connection};this.dialog.close();}
    });
  }
  closeFocus(){const destination=this.rotationDestination;return destination&&destination.editor.active&&destination.editor.owner.library.open&&destination.epoch===destination.editor.epoch&&destination.connection===this.workspace._hass.connection?destination.editor.tab:this.manager?.noteHistoryOpener??(this.loaded?this.workspace.input:this.button);}
}
