import {validateMessage} from './editor.js';
import {RotationHistory} from './rotation-history.js';
import {historyCapturedTime as capturedTime} from './library-client.js';
import {UI_LABELS} from './board-labels.js';
import {BOARD_LABELS,ROTATION_LABELS} from './board-labels.js';
import {BoardHover} from './board-hover.js';
import {trashButton} from './library-icons.js';
import {dialogChrome} from './dialog-chrome.js';
import {friendlyDateTime,fullDateTime} from './date-display.js';
import {authorBadge,appendAuthorPreview} from './author-badge.js';
import {recordIdentity} from './record-identity.js';
import {recordNavigationIndex,recordPageSize} from './record-navigation.js';
import {buttonFamily} from './button-families.js';
import {boardFeedback} from './board-feedback.js';
import {observeQuietly} from './quiet-observation.js';
import {themedTooltip} from './themed-tooltip.js';

export function historyCaptureWarning(status){
  return status==='failed'?' History save was not confirmed. Open History to review storage; do not republish solely to repair History.':'';
}

const failure=code=>Object.assign(new Error('History is unavailable. Refresh before continuing.'),{code});
const require=value=>{if(!value)throw failure('invalid_history_response');};
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const id=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const revision=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const bytes=value=>new TextEncoder().encode(value).length;
const summaryKeys=['id','target_id','target_name','source','published_utc'];
function summary(value) {
  require(object(value)&&id(value.id)&&(value.target_id===null&&value.source==='unknown'||typeof value.target_id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(value.target_id)));
  require(typeof value.target_name==='string'&&value.target_name.trim()===value.target_name&&value.target_name.length>0&&value.target_name.length<=80&&!/[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(value.target_name));
  require(['physical','playground','observed','unknown'].includes(value.source)&&capturedTime(value.published_utc));
}

export function historySelection(entries,current,identity,{ctrlKey=false,shiftKey=false,anchor=null}={}) {
  const ids=entries.map(entry=>entry.id),index=ids.indexOf(identity);require(index>=0);
  const selected=new Set([...current].filter(value=>ids.includes(value)));
  if(shiftKey&&ids.includes(anchor)) {if(!ctrlKey)selected.clear();const start=ids.indexOf(anchor);for(const value of ids.slice(Math.min(start,index),Math.max(start,index)+1))selected.add(value);}
  else if(ctrlKey) {if(selected.has(identity))selected.delete(identity);else selected.add(identity);anchor=identity;}
  else {selected.clear();selected.add(identity);anchor=identity;}
  return {identities:ids.filter(value=>selected.has(value)),anchor};
}

export function historyDeletion(scope,identities,operationId) {
  require([2,3,4,5].includes(scope?.schema_version)&&id(scope.store_id)&&revision(scope.revision)&&id(operationId));
  require(Array.isArray(identities)&&identities.length>0&&identities.length<=30&&new Set(identities).size===identities.length&&identities.every(value=>scope.entries.some(entry=>entry.id===value)));
  return Object.freeze({op:'delete',store_id:scope.store_id,revision:scope.revision,operation_id:operationId,identities:Object.freeze([...identities]),confirm:true});
}

function operationId() {
  // getRandomValues is available on the HTTP/LAN review origin as well as HTTPS.
  const bytes=crypto.getRandomValues(new Uint8Array(16));bytes[6]=bytes[6]&15|64;bytes[8]=bytes[8]&63|128;
  const hex=Array.from(bytes,value=>value.toString(16).padStart(2,'0')).join('');return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}

export class HistoryClient {
  constructor(values) {this.values=values;this.hass=null;this.generation=0;this.busy=false;this.pending=null;}
  connect(hass) {if(hass?.connection!==this.hass?.connection)this.generation++;this.hass=hass;}
  retire(){this.generation++;}
  disconnect() {this.generation++;this.hass=null;}
  async request(payload) {
    if(this.busy||!this.hass?.callWS||this.hass.connection?.connected===false)throw failure(this.busy?'library_busy':'history_unavailable');
    const hass=this.hass,generation=this.generation;this.busy=true;
    try {
      const reply=await hass.callWS({type:'vestahome/history',payload:JSON.stringify(payload)});
      if(this.hass?.connection!==hass.connection||hass.connection?.connected===false||this.generation!==generation)throw failure('history_session_changed');
      require(object(reply)&&typeof reply.payload==='string'&&bytes(reply.payload)<=16384);
      const result=JSON.parse(reply.payload);require(object(result)&&id(result.store_id)&&revision(result.revision));
      require([1,2,3,4,5].includes(result.schema_version));
      if(payload.op==='get') {
        require(result.store_id===payload.store_id&&result.revision===payload.revision);
        summary(result.record);require(result.record.id===payload.identity);validateMessage(result.record.message,this.values);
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
    finally {this.busy=false;}
  }
  list() {return this.request({op:'list'});}
  initialize() {return this.request({op:'initialize',confirm:true});}
  upgrade(scope) {if(this.pending)throw failure('history_action_pending');return this.request({op:'upgrade',store_id:scope.store_id,revision:scope.revision,confirm:true});}
  async delete(payload) {
    if(this.pending&&this.pending!==payload)throw failure('history_action_pending');
    this.pending=payload;
    try {const page=await this.request(payload);this.pending=null;return page;}
    catch(error) {
      // Auth can be revoked by the server's post-await check AFTER SQL commits.
      // Keep that original request, like transport loss, until an authorized check.
      if(['stale_history','history_missing','history_store_changed','history_upgrade_required','history_operation_reused','invalid_history_request'].includes(error.code))this.pending=null;
      throw error;
    }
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
    this.button=workspace.shadowRoot.querySelector('[data-history]');this.button.disabled=false;this.button.title=UI_LABELS.History;this.button.setAttribute('aria-label',UI_LABELS.History);this.button.onclick=()=>this.open();
    this.dialog=document.createElement('dialog');this.dialog.className='history-panel';this.dialog.setAttribute('aria-labelledby','history-title');this.dialog.dataset.publishHistory='';
    this.dialog.innerHTML=`<h2 id="history-title">${UI_LABELS.History}</h2><p>Boards and rotations · newest first · last 30 across all boards. Select to preview; Ctrl toggles and Shift extends the selection.</p><p data-notice role="status" aria-live="polite"></p><div data-entries role="listbox" aria-label="Board History" aria-multiselectable="true"></div><section data-detail hidden><div class="board" data-preview role="img"></div></section><footer><span data-count aria-live="polite"></span><button data-refresh>refresh</button><button data-initialize hidden>Initialize History</button><button data-upgrade hidden>Upgrade History</button><button data-check hidden>Check original deletion</button><button data-delete-selected hidden disabled>${UI_LABELS.DeleteTitleCase}</button><button data-close>Close</button><button data-load class="primary" disabled>${UI_LABELS.UseInPlayground}</button></footer>`;
    workspace.shadowRoot.append(this.dialog);
    this.rotationHistory=new RotationHistory(this);
    this.detail=this.q('[data-detail]');this.previewElement=this.q('[data-preview]');this.q('[data-load]').hidden=true;
    trashButton(this.q('[data-delete-selected]'),BOARD_LABELS.DeleteManageItems);
    this.hover=new BoardHover(this.dialog,(board,message)=>renderer(board,message.bits.flat(),metadata.display,-1,[],'History preview'),{escapeThrough:()=>Boolean(this.manager?.dialog.open),settled:()=>this.manager?.historyWatch?.poke()});
    this.confirm=document.createElement('dialog');this.confirm.setAttribute('aria-labelledby','history-initialize-title');
    this.confirm.innerHTML=`<h2 id="history-initialize-title"></h2><p data-confirm-description></p><footer><button data-cancel autofocus>${UI_LABELS.Cancel}</button><button data-confirm></button></footer>`;
    workspace.shadowRoot.append(this.confirm);
    this.q('[data-close]').onclick=()=>this.dialog.close();this.q('[data-refresh]').onclick=()=>this.refresh();
    this.q('[data-load]').onclick=()=>this.load();this.q('[data-initialize]').onclick=()=>this.ask('initialize');
    this.q('[data-upgrade]').onclick=()=>this.ask('upgrade');this.q('[data-delete-selected]').onclick=()=>this.ask('delete');this.q('[data-check]').onclick=()=>this.remove(this.client.pending);
    this.confirm.querySelector('[data-cancel]').onclick=()=>this.confirm.close();
    this.confirm.querySelector('[data-confirm]').onclick=()=>this.confirmChoice();
    this.confirm.onclose=()=>{this.confirmAction=null;this.manager?.historyWatch?.poke();if(this.dialog.open)(this.returnFocus?.isConnected?this.returnFocus:this.refreshFocus()).focus();};
    this.dialog.onclose=()=>{if(this.dialog.open)return;this.epoch++;this.operation=null;this.working=false;this.confirmAction=null;this.confirm.close();this.clear();this.selection=new Set();this.anchor=null;this.scope=null;this.q('[data-entries]').replaceChildren();if(workspace.isConnected)this.closeFocus().focus();};
    dialogChrome(this.dialog);dialogChrome(this.confirm,'[data-cancel]');
  }
  q(selector) {if(selector==='[data-detail]'&&this.detail)return this.detail;if(selector==='[data-preview]'&&this.previewElement)return this.previewElement;return this.dialog.querySelector(selector);}
  connect(hass) {this.client.connect(hass);}
  refreshFocus() {return this.manager?.refreshFocus()||this.q('[data-refresh]');}
  disconnect() {this.epoch++;this.operation=null;this.working=false;this.client.disconnect();this.confirm.close();this.dialog.close();this.clear();}
  clear() {this.hover?.cancel();this.selected=null;this.preview=null;this.q('[data-preview]').replaceChildren();this.q('[data-preview]').classList.remove('rotation-history-preview');this.q('[data-preview]').setAttribute('role','img');this.q('[data-detail]').hidden=true;this.q('[data-load]').disabled=true;}
  async open(managed=false) {if(this.manager&&!managed)return this.manager.open('history');if(this.dialog.open)return this.refresh();this.epoch++;const epoch=this.epoch;this.loaded=false;this.rotationDestination=null;if(managed)this.dialog.show();else this.dialog.showModal();await this.workDrain;if(epoch!==this.epoch||!this.dialog.open||!this.workspace.isConnected)return;await this.refresh();if(this.dialog.open&&!this.working)(this.q('[data-entries]').children[0]?.querySelector('[data-history-select]')||this.refreshFocus()).focus();}
  valid(epoch) {if(epoch!==this.epoch||!this.dialog.open||!this.workspace.isConnected)throw failure('history_session_changed');}
  controls() {
    const count=this.selection?.size??0,pending=Boolean(this.client.pending);
    for(const button of this.dialog.querySelectorAll('footer button'))button.disabled=button.matches('[data-close]')?false:this.working;
    this.q('[data-load]').disabled=this.working||!this.preview||count!==1;
    const bulkDelete=count>1&&[2,3,4,5].includes(this.scope?.schema_version);
    this.q('[data-delete-selected]').hidden=!bulkDelete;
    this.q('[data-delete-selected]').disabled=this.working||pending||!bulkDelete;
    this.q('[data-upgrade]').disabled=this.working||pending;this.q('[data-initialize]').disabled=this.working||pending;
    this.q('[data-check]').hidden=!pending;this.q('[data-count]').textContent='';
    for(const row of this.q('[data-entries]').children) {
      row.querySelector('[data-history-select]').setAttribute('aria-selected',String(this.selection?.has(row.dataset.identity)));
      for(const button of row.querySelectorAll('[data-row-action]')) {button.hidden=count>1;button.disabled=this.working||pending||(button.dataset.rowAction==='delete'&&!([2,3,4,5].includes(this.scope?.schema_version)));}
    }
    this.readRetry?.sync();this.manager?.syncRefresh?.();
  }
  ask(kind,entry=null,focus=null) {
    if(this.working||this.client.pending)return;
    if(kind==='delete'&&entry){this.selection=new Set([entry.id]);this.anchor=entry.id;this.clear();this.controls();}
    const identities=this.scope?.entries.filter(value=>this.selection?.has(value.id)).map(value=>value.id)??[];
    if(kind==='delete'&&(!identities.length||!([2,3,4,5].includes(this.scope?.schema_version))))return;
    let payload=kind==='delete'?historyDeletion(this.scope,identities,operationId()):null;if(payload&&this.scope.schema_version===5)payload=this.rotationHistory.deletion(this.scope,payload);
    this.confirmAction={kind,payload,scope:this.scope,epoch:this.epoch,generation:this.client.generation};this.returnFocus=focus??this.q(kind==='delete'?'[data-delete-selected]':kind==='upgrade'?'[data-upgrade]':'[data-initialize]');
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
    this.clear();this.selection=new Set();this.anchor=null;this.scope=null;this.q('[data-entries]').replaceChildren();this.q('[data-upgrade]').hidden=true;this.q('[data-initialize]').hidden=true;boardFeedback(this.q('[data-notice]'),this.client.pending?'Deletion outcome is not confirmed. Check the original deletion; do not start another.':error?.code==='stale_history'?'History changed or the original deletion receipt expired. Refresh and review History before a new action. Nothing was replayed.':'History unavailable. Refresh before continuing.','error');
  }
  async run(operation) {
    if(this.working)return;this.focusAfter=null;this.working=true;const epoch=this.epoch,token=this.operation={};let failed=false;this.controls();
    const generation=this.client.generation,connection=this.workspace._hass?.connection;
    const valid=()=>{this.valid(epoch);if(generation!==this.client.generation||connection!==this.workspace._hass?.connection)throw failure('history_session_changed');};
    let finish;const drain=this.workDrain=new Promise(resolve=>finish=resolve);
    try {if(this.observation)await this.observation;valid();await operation(valid);}
    catch(error) {if(epoch===this.epoch&&this.dialog.open){failed=true;this.readFailed(error);}}
    finally {finish();if(this.workDrain===drain)this.workDrain=null;if(this.operation===token){this.working=false;const focus=this.focusAfter;this.focusAfter=null;if(epoch===this.epoch&&this.dialog.open){this.controls();if(failed)(this.client.pending?this.q('[data-check]'):this.readRetry?.button||this.q('[data-refresh]')).focus?.();else if(focus&&!focus.disabled)focus.focus?.();}}this.manager?.historyWatch?.poke();}
  }
  observe(){
    if(this.working||this.observation||this.client.busy||!this.dialog.open||this.confirm.open||this.client.pending||!this.scope||!this.workspace.isConnected)return;
    const epoch=this.epoch,scope=this.scope,selection=this.selection,preview=this.preview,generation=this.client.generation,connection=this.workspace._hass?.connection;
    const current=()=>epoch===this.epoch&&scope===this.scope&&selection===this.selection&&preview===this.preview&&generation===this.client.generation&&connection===this.workspace._hass?.connection&&this.dialog.open&&this.workspace.isConnected&&!this.working&&!this.confirm.open&&!this.client.pending;
    return observeQuietly(this,{current,read:async()=>await this.rotationHistory?.page()??await this.client.list(),
      apply:page=>{if(JSON.stringify(page)!==JSON.stringify(scope)){this.adopt(page,{retain:true});this.controls();}},
      failed:error=>{this.readFailed(error);this.controls();}});
  }
  refresh(initialize=false) {
    if(this.working)return;this.epoch++;this.clear();this.selection=new Set();this.anchor=null;this.scope=null;this.q('[data-initialize]').hidden=true;this.q('[data-upgrade]').hidden=true;const entries=this.q('[data-entries]');entries.replaceChildren();entries.dataset.listState='loading';entries.textContent=UI_LABELS.HistoryLoading;
    return this.run(async valid=>{
      if(initialize)await this.client.initialize();valid();
      const page=await this.rotationHistory?.page()??await this.client.list();valid();this.scope=page;
      this.adopt(page);
    });
  }
  adopt(page,{retain=false}={}) {
    const host=this.q('[data-entries]'),focused=this.workspace?.shadowRoot?.activeElement;
    const focusedRow=retain?focused?.closest?.('.history-row'):null,focusId=focusedRow?.dataset.identity,focusAction=focused?.dataset?.rowAction;
    const selection=retain?new Set(page.entries.filter(entry=>this.selection?.has(entry.id)).map(entry=>entry.id)):new Set();
    const selected=retain&&this.selected&&page.entries.find(entry=>entry.id===this.selected.id&&JSON.stringify(entry)===JSON.stringify(this.selected));
    const anchor=retain&&page.entries.some(entry=>entry.id===this.anchor)?this.anchor:null;
    this.scope=page;this.selection=selection;this.anchor=anchor;if(!selected)this.clear();else this.selected=selected;
    boardFeedback(this.q('[data-notice]'),this.client.pending?'An original deletion needs its outcome checked.':'',this.client.pending?'error':'idle');
    this.q('[data-initialize]').hidden=page.initialized!==false;this.q('[data-upgrade]').hidden=page.schema_version>=3;
    this.q('[data-entries]').replaceChildren(...page.entries.map((entry,index)=>{
      const row=document.createElement('div');row.className='history-row';row.dataset.identity=entry.id;row.setAttribute('role','presentation');
      const choice=document.createElement('button');choice.type='button';choice.className='history-select';choice.dataset.historySelect='';choice.tabIndex=index===0?0:-1;choice.setAttribute('role','option');choice.setAttribute('aria-selected','false');choice.setAttribute('aria-keyshortcuts','Delete Control+A Control+Space Shift+ArrowUp Shift+ArrowDown Shift+Home Shift+End');
      const badge = document.createElement('span');
      badge.className = 'history-initial';
      const initial = entry.target_id === null ? 'QuestionMark' : [...entry.target_name][0].toUpperCase();
      this.renderer(badge, [this.workspace.values.has(initial) ? initial : 'Blank'], this.metadata.display);
      badge.setAttribute('aria-hidden', 'true');
      const timestamp = friendlyDateTime(entry.published_utc);
      const {label, date} = recordIdentity((entry.source === 'observed' ? 'Observed on ' : '') + entry.target_name,
        timestamp, {className: 'history-label', dateTime: entry.published_utc});
      const tooltip = document.createElement('span');
      const tooltipDate = document.createElement('span');
      tooltipDate.textContent = fullDateTime(entry.published_utc);
      tooltip.append(authorBadge(entry.author, {accent: entry.author_accent, showTooltip: false}), tooltipDate);
      themedTooltip(date, tooltip);
      choice.setAttribute('aria-description',entry.kind==='rotation'?ROTATION_LABELS.RotationHistoryPublished:entry.source==='playground'?'Playground':entry.source==='observed'?'Observed physical board':'Published physical board');buttonFamily(choice,'Secondary');choice.append(badge,authorBadge(entry.author,{accent:entry.author_accent}),label);
      const actions=document.createElement('div');actions.className='history-actions';actions.setAttribute('role','group');actions.setAttribute('aria-label',`${entry.target_name} actions`);row.append(choice,actions);
      for(const [action,text] of [['delete',UI_LABELS.DeleteTitleCase],['load',entry.kind==='rotation'?ROTATION_LABELS.UseInLibrary:UI_LABELS.UseInPlayground]]) {
        const button=document.createElement('button');button.type='button';button.dataset.rowAction=action;button.textContent=text;button.setAttribute('aria-label',`${text}: ${entry.target_name}`);
        if(action==='delete')trashButton(button,`${text}: ${entry.target_name}`);else{button.className='primary';buttonFamily(button,'Primary');}
        button.onclick=event=>{event.stopPropagation();if(action==='delete')this.ask('delete',entry,button);else if(entry.kind==='rotation')this.loadRotation(entry);else this.select(entry).then(()=>{if(this.selected===entry&&this.preview)this.load();});};actions.append(button);
      }
      choice.onclick=event=>{for(const child of this.q('[data-entries]').children)child.querySelector('[data-history-select]').tabIndex=child===row?0:-1;return this.select(entry,event);};choice.onkeydown=event=>this.key(event,entry,index);
      const scope=this.scope,epoch=this.epoch;if(entry.kind!=='rotation')this.hover?.bind(choice,async()=>{const record=await this.client.get(scope,entry);return {name:entry.target_name,message:record.message};},()=>this.scope===scope&&this.epoch===epoch&&!this.working&&!this.client.pending&&!this.confirm.open);return row;
    }));
    host.dataset.listState=page.entries.length?'populated':'empty';
    if(!page.entries.length)host.textContent=UI_LABELS.NoHistoryMessages;
    if(retain){
      const rows=[...host.children],row=rows.find(row=>row.dataset.identity===selected?.id);
      if(row&&this.preview)row.append(this.q('[data-detail]'));
      if(focusId){const next=rows.find(row=>row.dataset.identity===focusId)?.querySelector(focusAction?`[data-row-action="${focusAction}"]`:'[data-history-select]');if(next){for(const row of rows)row.querySelector('[data-history-select]').tabIndex=row.dataset.identity===focusId?0:-1;next.focus();}}
    }
  }
  key(event,entry,index) {
    if(event.target!==event.currentTarget||event.defaultPrevented||event.isComposing||event.altKey||this.working)return;
    const entries=this.scope.entries;
    if(event.key==='Delete'){if(event.repeat)return;event.preventDefault();if(!this.selection?.has(entry.id))this.selection=new Set([entry.id]);this.ask('delete',null,event.currentTarget);return;}
    const modifier=Boolean(event.ctrlKey||event.metaKey);
    if(modifier&&event.key.toLowerCase()==='a'){event.preventDefault();this.selection=new Set(entries.map(value=>value.id));this.anchor=entry.id;this.clear();this.controls();return;}
    const host=this.q('[data-entries]');let next=recordNavigationIndex(event.key,index,entries.length,recordPageSize(host,host.children[index]));
    if(next===null){if(event.key!==' ')return;next=index;}
    event.preventDefault();const row=host.children[next];
    for(const child of this.q('[data-entries]').children)child.querySelector('[data-history-select]').tabIndex=child===row?0:-1;row.querySelector('[data-history-select]').focus();
    row.querySelector('[data-history-select]').scrollIntoView?.({block:'nearest'});
    if(modifier&&event.key!==' ')return;
    this.select(entries[next],{ctrlKey:modifier&&event.key===' ',shiftKey:event.shiftKey});
  }
  select(entry,event={}) {
    if(this.working)return Promise.resolve();
    const selection=historySelection(this.scope.entries,this.selection??[],entry.id,{...event,ctrlKey:Boolean(event.ctrlKey),shiftKey:Boolean(event.shiftKey),anchor:this.anchor});
    this.selection=new Set(selection.identities);this.anchor=selection.anchor;this.clear();this.controls();
    if(this.selection.size!==1)return Promise.resolve();
    const selected=this.scope.entries.find(item=>this.selection.has(item.id));
    if(selected.kind==='rotation')return this.run(valid=>this.rotationHistory.show(this.scope,selected,valid));
    return this.run(async valid=>{
      const record=await this.client.get(this.scope,selected);valid();this.selected=selected;
      this.preview={record,draftRevision:this.workspace.draft.revision,session:this.workspace.session.generation};
      this.renderer(this.q('[data-preview]'),record.message.bits.flat(),this.metadata.display,-1,[],'History preview');appendAuthorPreview(this.q('[data-preview]'),entry,{date:entry.published_utc});this.q('[data-detail]').hidden=false;
      const row=[...this.q('[data-entries]').children].find(row=>row.dataset?.identity===selected.id);if(row)row.append(this.q('[data-detail]'));
    });
  }
  remove(payload) {
    if(this.working||!payload)return;
    const before=this.scope?.entries??[],index=before.findIndex(entry=>payload.identities.includes(entry.id));
    return this.run(async valid=>{
      let page;if(payload.op==='rotation_history_hide'){if(this.client.pending&&this.client.pending!==payload)throw failure('history_action_pending');this.client.pending=payload;page=await this.rotationHistory.remove(payload);valid();this.client.pending=null;}else page=await this.client.delete(payload);valid();this.adopt(page);
      // Focus after run restores controls: a disabled Refresh cannot own focus.
      const rows=this.q('[data-entries]').children,target=rows[Math.max(0,Math.min(index,rows.length-1))];if(target){for(const row of rows)row.querySelector('[data-history-select]').tabIndex=row===target?0:-1;this.focusAfter=target.querySelector('[data-history-select]');}else this.focusAfter=this.refreshFocus();
    });
  }
  upgrade(scope) {if(this.working)return;return this.run(async valid=>{const page=await this.client.upgrade(scope);valid();this.adopt(page);this.focusAfter=this.refreshFocus();});}
  load() {
    if(this.working||!this.preview||this.selection?.size!==1)return;const capture=this.preview,entry=this.selected,scope=this.scope;
    return this.run(async valid=>{
      const record=await this.client.get(scope,entry);valid();
      if(this.preview!==capture||this.workspace.draft.revision!==capture.draftRevision||this.workspace.session.generation!==capture.session)throw failure('stale_history');
      this.workspace.stopPreview();this.workspace.edit(()=>this.workspace.draft.load(record.message,this.workspace.values));this.loaded=true;this.dialog.close();this.workspace.input.focus();
    });
  }
  loadRotation(entry){
    if(this.working||this.client.pending||this.scope?.schema_version!==5||entry.kind!=='rotation'||!this.scope.entries.includes(entry))return;
    const scope=this.scope,connection=this.workspace._hass.connection,editor=this.workspace.libraryPanel?.rotation;
    if(!editor)return;
    return this.run(async valid=>{
      const current=()=>{valid();if(this.scope!==scope||this.workspace._hass.connection!==connection)throw failure('stale_history');};
      const adopted=await editor.useHistory(check=>this.rotationHistory.readAll(scope,entry,()=>{current();check();}),current);current();
      if(adopted){this.rotationDestination={editor,epoch:editor.epoch,connection};this.dialog.close();}
    });
  }
  closeFocus(){const destination=this.rotationDestination;return destination&&destination.editor.active&&destination.editor.owner.library.open&&destination.epoch===destination.editor.epoch&&destination.connection===this.workspace._hass.connection?destination.editor.tab:this.loaded?this.workspace.input:this.button;}
}
