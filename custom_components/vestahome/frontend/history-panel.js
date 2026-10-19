import {validateMessage} from './editor.js';
import {capturedTime} from './library-client.js';
import {UI_LABELS} from './shared-labels.js';

const failure=code=>Object.assign(new Error('History is unavailable. Refresh before continuing.'),{code});
const require=value=>{if(!value)throw failure('invalid_history_response');};
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const id=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const revision=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const bytes=value=>new TextEncoder().encode(value).length;
const summaryKeys=['id','target_id','target_name','source','published_utc'];
function summary(value) {
  require(object(value)&&id(value.id)&&typeof value.target_id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(value.target_id));
  require(typeof value.target_name==='string'&&value.target_name.trim()===value.target_name&&value.target_name.length>0&&value.target_name.length<=80&&!/[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(value.target_name));
  require(['physical','playground'].includes(value.source)&&capturedTime(value.published_utc));
}

export class HistoryClient {
  constructor(values) {this.values=values;this.hass=null;this.generation=0;this.busy=false;}
  connect(hass) {if(hass?.connection!==this.hass?.connection)this.generation++;this.hass=hass;}
  disconnect() {this.generation++;this.hass=null;}
  async request(payload) {
    if(this.busy||!this.hass?.callWS||this.hass.connection?.connected===false)throw failure(this.busy?'library_busy':'history_unavailable');
    const hass=this.hass,generation=this.generation;this.busy=true;
    try {
      const reply=await hass.callWS({type:'vestahome/history',payload:JSON.stringify(payload)});
      if(this.hass?.connection!==hass.connection||this.generation!==generation)throw failure('history_session_changed');
      require(object(reply)&&typeof reply.payload==='string'&&bytes(reply.payload)<=16384);
      const result=JSON.parse(reply.payload);require(object(result)&&id(result.store_id)&&revision(result.revision));
      if(payload.op==='get') {
        require(result.store_id===payload.store_id&&result.revision===payload.revision);
        summary(result.record);require(result.record.id===payload.identity);validateMessage(result.record.message,this.values);
      } else {
        require(Array.isArray(result.entries)&&result.entries.length<=30);
        const seen=new Set();for(const entry of result.entries){summary(entry);require(!Object.hasOwn(entry,'message')&&!seen.has(entry.id));seen.add(entry.id);Object.freeze(entry);}
        Object.freeze(result.entries);
      }
      return Object.freeze(result);
    } catch(error) {throw failure(typeof error?.code==='string'?error.code:'invalid_history_response');}
    finally {this.busy=false;}
  }
  list() {return this.request({op:'list'});}
  initialize() {return this.request({op:'initialize',confirm:true});}
  async get(scope,entry) {
    require(object(scope)&&id(scope.store_id)&&revision(scope.revision));summary(entry);
    const result=await this.request({op:'get',store_id:scope.store_id,revision:scope.revision,identity:entry.id});
    require(summaryKeys.every(key=>result.record[key]===entry[key]));return result.record;
  }
}

export class HistoryPanel {
  constructor(workspace,metadata,renderer) {
    this.workspace=workspace;this.metadata=metadata;this.renderer=renderer;this.client=new HistoryClient(workspace.values);this.epoch=0;this.working=false;
    this.button=workspace.shadowRoot.querySelector('[data-history]');this.button.disabled=false;this.button.title=UI_LABELS.History;this.button.setAttribute('aria-label',UI_LABELS.History);this.button.onclick=()=>this.open();
    this.dialog=document.createElement('dialog');this.dialog.className='history-panel';this.dialog.setAttribute('aria-labelledby','history-title');this.dialog.dataset.publishHistory='';
    this.dialog.innerHTML=`<h2 id="history-title">${UI_LABELS.History}</h2><p>Confirmed publishes · newest first · last 30 across all boards. Selecting an entry only previews it.</p><p data-notice role="status" aria-live="polite"></p><div data-entries role="listbox" aria-label="Publish History"></div><section data-detail hidden><div class="board" data-preview role="img"></div><p>${UI_LABELS.LibraryPreviewLabel}</p></section><footer><button data-refresh>Refresh</button><button data-initialize>Initialize History</button><button data-close>Close</button><button data-load class="primary" disabled>${UI_LABELS.UseInPlayground}</button></footer>`;
    workspace.shadowRoot.append(this.dialog);
    this.confirm=document.createElement('dialog');this.confirm.setAttribute('aria-labelledby','history-initialize-title');
    this.confirm.innerHTML='<h2 id="history-initialize-title">Initialize History?</h2><p>Create a new empty History only if no History store or registration exists. Existing or damaged data will never be overwritten. This does not restore missing History.</p><button data-cancel autofocus>Cancel</button><button data-confirm>Initialize History</button>';
    workspace.shadowRoot.append(this.confirm);
    this.q('[data-close]').onclick=()=>this.dialog.close();this.q('[data-refresh]').onclick=()=>this.refresh();
    this.q('[data-load]').onclick=()=>this.load();this.q('[data-initialize]').onclick=()=>{this.confirm.showModal();this.confirm.querySelector('[data-cancel]').focus();};
    this.confirm.querySelector('[data-cancel]').onclick=()=>this.confirm.close();
    this.confirm.querySelector('[data-confirm]').onclick=()=>{this.confirm.close();this.refresh(true);};
    this.confirm.onclose=()=>{if(this.dialog.open)this.q('[data-initialize]').focus();};
    this.dialog.onclose=()=>{this.epoch++;this.operation=null;this.working=false;this.clear();this.scope=null;this.q('[data-entries]').replaceChildren();if(workspace.isConnected)(this.loaded?workspace.input:this.button).focus();};
  }
  q(selector) {return this.dialog.querySelector(selector);}
  connect(hass) {this.client.connect(hass);}
  disconnect() {this.epoch++;this.operation=null;this.working=false;this.client.disconnect();this.confirm.close();this.dialog.close();this.clear();}
  clear() {this.selected=null;this.preview=null;this.q('[data-preview]').replaceChildren();this.q('[data-detail]').hidden=true;this.q('[data-load]').disabled=true;}
  async open() {if(this.dialog.open)return;this.loaded=false;this.dialog.showModal();await this.refresh();}
  valid(epoch) {if(epoch!==this.epoch||!this.dialog.open||!this.workspace.isConnected)throw failure('history_session_changed');}
  controls() {for(const button of this.dialog.querySelectorAll('footer button'))button.disabled=button.matches('[data-close]')?false:this.working;this.q('[data-load]').disabled=this.working||!this.preview;}
  async run(operation) {
    if(this.working)return;this.working=true;const epoch=this.epoch,token=this.operation={};this.controls();
    try {await operation(()=>this.valid(epoch));}
    catch(error) {if(epoch===this.epoch&&this.dialog.open){this.clear();this.q('[data-notice]').textContent=error?.code==='stale_history'?'History changed. Refresh and select the entry again.':'History unavailable. If this is first use, initialize History. Existing stores will not be replaced.';}}
    finally {if(this.operation===token){this.working=false;if(epoch===this.epoch&&this.dialog.open)this.controls();}}
  }
  refresh(initialize=false) {
    if(this.working)return;this.epoch++;this.clear();this.scope=null;this.q('[data-initialize]').hidden=false;this.q('[data-entries]').replaceChildren();
    return this.run(async valid=>{
      const page=await (initialize?this.client.initialize():this.client.list());valid();this.scope=page;
      this.q('[data-notice]').textContent=page.entries.length?'Select a publish to preview.':'No confirmed publishes yet.';
      this.q('[data-initialize]').hidden=true;
      this.q('[data-entries]').replaceChildren(...page.entries.map((entry,index)=>{
        const button=document.createElement('button');button.type='button';button.setAttribute('role','option');button.setAttribute('aria-selected','false');
        button.textContent=`${entry.target_name} · ${entry.source==='playground'?'Playground':'Physical board'} · ${new Date(entry.published_utc).toLocaleString()}`;
        button.onclick=()=>this.select(entry);button.onkeydown=event=>{let next=index;if(event.key==='ArrowDown')next++;else if(event.key==='ArrowUp')next--;else if(event.key==='Home')next=0;else if(event.key==='End')next=page.entries.length-1;else return;event.preventDefault();next=Math.max(0,Math.min(page.entries.length-1,next));this.q('[data-entries]').children[next].focus();this.select(page.entries[next]);};return button;
      }));
    });
  }
  select(entry) {
    if(this.working)return;this.clear();
    return this.run(async valid=>{
      const record=await this.client.get(this.scope,entry);valid();this.selected=entry;
      this.preview={record,draftRevision:this.workspace.draft.revision,session:this.workspace.session.generation};
      for(const [index,button] of Array.from(this.q('[data-entries]').children).entries())button.setAttribute('aria-selected',String(this.scope.entries[index].id===entry.id));
      this.renderer(this.q('[data-preview]'),record.message.bits.flat(),this.metadata.display,-1,[],'History preview');this.q('[data-detail]').hidden=false;
    });
  }
  load() {
    if(this.working||!this.preview)return;const capture=this.preview,entry=this.selected,scope=this.scope;
    return this.run(async valid=>{
      const record=await this.client.get(scope,entry);valid();
      if(this.preview!==capture||this.workspace.draft.revision!==capture.draftRevision||this.workspace.session.generation!==capture.session)throw failure('stale_history');
      this.workspace.stopPreview();this.workspace.edit(()=>this.workspace.draft.load(record.message,this.workspace.values));this.loaded=true;this.dialog.close();this.workspace.input.focus();
    });
  }
}
