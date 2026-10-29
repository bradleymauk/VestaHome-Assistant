// Actual product scheduling UI. Synthetic review may replace transport, never rows.
import {validateMessage} from './editor.js';
import {UI_LABELS} from './board-labels.js';
import {BOARD_LABELS} from './board-labels.js';
import {trashButton} from './library-icons.js';
import {dialogChrome,savedFeedback} from './dialog-chrome.js';
import {friendlyScheduleTime} from './date-display.js';
import {authorBadge,appendAuthorPreview} from './author-badge.js';

const fail=code=>Object.assign(new Error('Schedules are unavailable. Refresh before continuing.'),{code});
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const require=value=>{if(!value)throw fail('invalid_schedule_response');};
const object=value=>value&&typeof value==='object'&&!Array.isArray(value);
function immutable(value){if(value&&typeof value==='object'){for(const child of Object.values(value))immutable(child);Object.freeze(value);}return value;}
export function scheduleId(){const bytes=crypto.getRandomValues(new Uint8Array(16));bytes[6]=bytes[6]&15|64;bytes[8]=bytes[8]&63|128;const hex=Array.from(bytes,n=>n.toString(16).padStart(2,'0')).join('');return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;}
export function schedulePage(value){
  require(object(value)&&['ready','uninitialized'].includes(value.state));if(value.state==='uninitialized')return value;
  require(uuid(value.store_id)&&counter(value.generation)&&Array.isArray(value.entries)&&value.entries.length<=200&&object(value.quiet)&&typeof value.quiet.enabled==='boolean'&&Array.isArray(value.quiet.periods)&&value.quiet.periods.length===7);
  const ids=new Set();for(const entry of value.entries){require(object(entry)&&uuid(entry.id)&&uuid(entry.series_id)&&!ids.has(entry.id)&&Number.isSafeInteger(entry.revision)&&entry.revision>0&&typeof entry.target_id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(entry.target_id)&&/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(entry.local)&&['once','daily','weekly'].includes(entry.repeat)&&['active','claimed','missed','uncertain'].includes(entry.state)&&typeof entry.zone==='string'&&entry.zone.length<=80&&typeof entry.reason==='string'&&entry.reason.length<=40&&!Object.hasOwn(entry,'message'));ids.add(entry.id);}
  for(const period of value.quiet.periods)require(object(period)&&typeof period.enabled==='boolean'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(period.start)&&/^([01]\d|2[0-3]):[0-5]\d$/.test(period.end));return value;
}
export class ScheduleClient {
  constructor(getHass,values){this.getHass=getHass;this.values=values;this.pending=null;this.busy=false;this.generation=0;}
  disconnect(){this.generation++;}
  async request(payload){
    const hass=this.getHass();if(this.busy||!hass?.callWS||hass.connection?.connected===false)throw fail('schedules_unavailable');this.busy=true;const generation=this.generation,onLost=()=>this.generation++;hass.connection.addEventListener?.('disconnected',onLost);
    try{const reply=await hass.callWS({type:'vestahome/schedules',payload:JSON.stringify(payload)});require(generation===this.generation&&hass.connection===this.getHass()?.connection&&object(reply)&&typeof reply.payload==='string'&&new TextEncoder().encode(reply.payload).length<=131072);const value=JSON.parse(reply.payload);
      if(payload.op==='get'){require(value.store_id===payload.store_id&&value.generation===payload.generation&&value.entry?.id===payload.id);validateMessage(value.entry.message,this.values);return value.entry;}
      return schedulePage(value);
    }finally{hass.connection.removeEventListener?.('disconnected',onLost);this.busy=false;}
  }
  list(){return this.request({op:'list'});}
  async change(payload){
    if(this.pending&&this.pending!==payload)throw fail('schedule_action_pending');this.pending??=immutable(structuredClone(payload));const original=this.pending;
    try{const result=await this.request(original);require(result.operation_id===original.request_id);if(original.op==='publish_now'){require(['published','blocked','startup_overdue','late','quiet_hours','invalid_local_time','target_unavailable','failed','interrupted','delivery_uncertain','pending'].includes(result.publication_outcome));if(result.publication_outcome==='pending')throw fail('schedule_action_pending');}this.pending=null;return result;}
    catch(error){if(['stale_schedules','schedule_missing','schedule_store_changed','schedule_conflict','schedule_future_required','invalid_schedule_request','invalid_schedule','schedule_running','target_unavailable','schedule_limit','invalid_quiet_hours'].includes(error.code))this.pending=null;throw error;}
  }
}
const ERRORS={schedule_conflict:'That board already has a schedule at that time.',schedule_future_required:'Choose a valid future date and time in the displayed time zone.',schedule_running:'This occurrence is being processed. Refresh before editing it.',target_unavailable:'The target board is unavailable. Nothing was scheduled.',stale_schedules:'Schedules changed. Refresh and review before saving again.',schedule_limit:'At most 100 active schedules are supported.',quiet_hours:'Quiet hours blocked publication.'};

export function ownScheduleCancel(event,dialog,edit=null,confirm=null){event.preventDefault();event.stopPropagation();if(confirm?.open)confirm.close();else if(edit?.open)edit.close();else dialog.close();}
export class SchedulePanel {
  constructor(workspace,renderer){
    this.workspace=workspace;this.renderer=renderer;this.client=new ScheduleClient(()=>workspace._hass,workspace.values);this.epoch=0;
    this.dialog=document.createElement('dialog');this.dialog.className='schedule-panel';this.dialog.setAttribute('aria-label','Schedules');this.dialog.innerHTML='<h2>Schedules</h2><p>Runs on Home Assistant while it is running. Overdue work is marked missed, not silently replayed. Uncertain delivery requires explicit review.</p><p data-status role="status"></p><div data-rows></div><details data-policy><summary>Quiet hours</summary><label><input data-quiet-enabled type="checkbox">Enable for physical boards</label><div data-periods></div><button data-policy-save>save quiet hours</button></details><footer><button data-initialize>Enable scheduling</button><button data-refresh>refresh</button><button data-retry hidden>Check original schedule action</button><button data-close>Close</button></footer>';
    this.dialog.setAttribute('aria-label',UI_LABELS.ScheduleHeading);this.dialog.querySelector('h2').textContent=UI_LABELS.ScheduleHeading;
    this.edit=document.createElement('dialog');this.edit.className='schedule-editor';this.edit.setAttribute('aria-label','Schedule board');this.edit.innerHTML=`<h2 data-title>Schedule board</h2><form><label>Board<select data-target></select></label><div class="schedule-fields"><label>Date and time<input data-local type="datetime-local" required></label><label>${UI_LABELS.Recurrence}<select data-repeat title="Frequency"><option value="once">Once</option><option value="daily">Daily</option><option value="weekly">Weekly</option></select></label></div><p data-zone></p><p data-error class="error" role="alert"></p><footer><button type="button" data-cancel>Cancel</button><button class="primary" data-submit>${UI_LABELS.ScheduleHeading}</button></footer></form>`;
    this.confirm=document.createElement('dialog');this.confirm.className='schedule-confirm';this.confirm.setAttribute('aria-label','Review schedule action');this.confirm.innerHTML='<h2 data-title></h2><p data-description></p><label data-override-label><input data-override type="checkbox">Approve this one publication during quiet hours</label><footer><button data-cancel>Cancel</button><button data-confirm>Confirm</button></footer>';
    workspace.shadowRoot.append(this.dialog,this.edit,this.confirm);
    this.capturedPreview=document.createElement('div');this.capturedPreview.className='board';this.capturedPreview.setAttribute('role','img');this.capturedPreview.setAttribute('aria-label','Captured schedule board');this.edit.querySelector('footer').before(this.capturedPreview);
    const button=workspace.shadowRoot.querySelector('[data-history]');this.button=button;
    workspace.shadowRoot.querySelector('[data-schedule]').disabled=false;workspace.shadowRoot.querySelector('[data-schedule]').title='Schedule a captured board for later publication.';workspace.shadowRoot.querySelector('[data-schedule]').onclick=()=>this.create();workspace.shadowRoot.querySelector('[data-schedule-help]').textContent='Schedules run on Home Assistant.';
    this.q('[data-close]').onclick=()=>this.dialog.close();this.q('[data-refresh]').onclick=()=>this.open(true);this.q('[data-initialize]').onclick=()=>this.ask('initialize');this.q('[data-retry]').onclick=()=>this.run(()=>this.client.change(this.client.pending));this.q('[data-policy-save]').onclick=()=>this.savePolicy();
    this.edit.querySelector('[data-cancel]').onclick=()=>this.edit.close();this.edit.querySelector('form').onsubmit=event=>{event.preventDefault();this.save();};this.confirm.querySelector('[data-cancel]').onclick=()=>this.confirm.close();this.confirm.querySelector('[data-confirm]').onclick=()=>this.confirmChoice();
    this.dialog.onclose=()=>{this.epoch++;this.page=null;this.edit.close();this.confirm.close();this.capture=null;this.q('[data-rows]').replaceChildren();if(workspace.isConnected)button.focus();};this.edit.onclose=()=>{this.dialog.setAttribute('closedby',this.confirm.open?'none':'closerequest');this.capture=null;this.capturedPreview.replaceChildren();this.edit.querySelector('[data-local]').value='';if(workspace.isConnected)(this.dialog.open?this.q('[data-refresh]'):workspace.input).focus();};this.confirm.onclose=()=>{this.dialog.setAttribute('closedby',this.edit.open?'none':'closerequest');this.action=null;if(this.dialog.open)this.q('[data-refresh]').focus();};
    this.connect(workspace._hass);
    this.dialog.oncancel=event=>ownScheduleCancel(event,this.dialog,this.edit,this.confirm);this.edit.oncancel=event=>ownScheduleCancel(event,this.edit);this.confirm.oncancel=event=>ownScheduleCancel(event,this.confirm);
    dialogChrome(this.dialog);dialogChrome(this.edit,'[data-cancel]');dialogChrome(this.confirm,'[data-cancel]');
  }
  q(selector){return this.dialog.querySelector(selector);}
  connect(hass){if(this.connection===hass?.connection)return;if(this.connection)this.disconnect();this.connection=hass?.connection;this.onLost=()=>{this.epoch++;this.client.disconnect();this.dialog.close();this.edit.close();this.confirm.close();};this.connection?.addEventListener?.('disconnected',this.onLost);}
  disconnect(){this.connection?.removeEventListener?.('disconnected',this.onLost);this.connection=null;this.epoch++;this.client.disconnect();this.dialog.close();this.edit.close();this.confirm.close();}
  async run(operation){
    if(this.working)return;this.working=true;const epoch=this.epoch;
    for(const control of [...this.dialog.querySelectorAll('button'),...this.edit.querySelectorAll('button')])control.disabled=!control.matches('[data-close],[data-cancel]');
    try{const page=await operation();if(epoch!==this.epoch||!this.workspace.isConnected)return;if(page)this.adopt(page);this.q('[data-status]').textContent=page?.publication_outcome==='published'?'Publication acknowledged.':page?.publication_outcome==='blocked'?'No publication: admission was blocked. The schedule is unchanged.':page?.publication_outcome?'Publication outcome: '+page.publication_outcome.replaceAll('_',' ')+'. Review before deciding on another publication.':'';}
    catch(error){if(epoch===this.epoch){const text=this.client.pending?'The original action is unresolved. Check it before another change. Never repeat a physical publication blindly.':ERRORS[error.code]||'Schedules unavailable. Refresh before continuing.';this.q('[data-status]').textContent=text;this.edit.querySelector('[data-error]').textContent=text;}}
    finally{this.working=false;for(const control of [...this.dialog.querySelectorAll('button'),...this.edit.querySelectorAll('button')])control.disabled=control.dataset.scheduleClaimed==='true'||Boolean(this.client.pending)&&control.dataset.scheduleMutation==='true';this.q('[data-retry]').hidden=!this.client.pending;if(epoch===this.epoch&&this.dialog.open&&!this.edit.open&&!this.confirm.open)this.q('[data-refresh]').focus();}
  }
  async open(refresh=false,managed=false){if(this.manager&&!managed&&!(refresh&&this.dialog.open))return this.manager.open('scheduled');if(!this.dialog.open){if(managed)this.dialog.show();else this.dialog.showModal();}if(this.working)return;return this.run(()=>this.client.list());}
  adopt(page){
    this.page=page;this.q('[data-initialize]').hidden=page.state==='ready';this.q('[data-policy]').hidden=page.state!=='ready';const host=this.q('[data-rows]');host.replaceChildren();
    host.dataset.listState=page.state!=='ready'?'not-enabled':page.entries.length?'populated':'empty';
    if(page.state!=='ready'){host.textContent='Scheduling has not been enabled. Existing or damaged stores will not be overwritten.';return;}
    if(!page.entries.length)host.textContent=BOARD_LABELS.ScheduleEmpty;
    for(const entry of page.entries){const row=document.createElement('section');row.className='schedule-row';const label=document.createElement('button');label.type='button';label.className='schedule-select';label.setAttribute('aria-expanded','false');label.setAttribute('aria-controls','schedule-preview-'+entry.id);const target=this.workspace.capabilities.boards.find(board=>board.entry_id===entry.target_id);
      const device=document.createElement('span');device.className='history-initial schedule-device-bit';const initial=[...(target?.name||'V')][0].toUpperCase();this.renderer(device,[this.workspace.values.has(initial)?initial:'Blank'],this.workspace.capabilities.display);device.setAttribute('aria-hidden','true');
      const name=document.createElement('strong'),time=document.createElement('time'),repeat=document.createElement('span'),state=document.createElement('span');name.className='schedule-board-name';name.textContent=target?.name||'Unavailable board';time.className='schedule-time';time.dateTime=entry.local;time.textContent=friendlyScheduleTime(entry.local);time.title=entry.zone;repeat.className='schedule-repeat';repeat.textContent=entry.repeat[0].toUpperCase()+entry.repeat.slice(1);state.className='schedule-state';state.textContent=entry.state[0].toUpperCase()+entry.state.slice(1);label.append(device,authorBadge(entry.author),name,time,repeat,state);
      if(entry.reason){const reason=document.createElement('span');reason.className='schedule-reason';reason.textContent=entry.reason.replaceAll('_',' ');label.append(reason);}label.onclick=()=>this.selectEntry(entry,row,label);row.append(label);
      for(const [action,text] of [['edit',UI_LABELS.LibraryCategoryEdit],['publish_now',UI_LABELS.PublishNow],['delete',UI_LABELS.DeleteTitleCase]]){const button=document.createElement('button');button.textContent=text;if(action==='delete')trashButton(button,`${text}: ${entry.local}`);button.dataset.scheduleMutation='true';button.dataset.scheduleClaimed=String(entry.state==='claimed');button.title=entry.state==='claimed'?'This occurrence is processing; wait and refresh before changing it.':text;button.disabled=entry.state==='claimed'||Boolean(this.client.pending);button.onclick=()=>action==='edit'?this.editEntry(entry):this.ask(action,entry);row.append(button);}host.append(row);}
    this.q('[data-quiet-enabled]').checked=page.quiet.enabled;const periods=this.q('[data-periods]');periods.replaceChildren();for(const [index,period] of page.quiet.periods.entries()){const label=document.createElement('label'),day=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][index];label.textContent=day;label.innerHTML+='<input type="checkbox" data-enabled><input type="time" data-start required><input type="time" data-end required>';label.querySelector('[data-enabled]').checked=period.enabled;label.querySelector('[data-start]').value=period.start;label.querySelector('[data-end]').value=period.end;for(const [key,text] of [['enabled','enabled'],['start','start'],['end','end']])label.querySelector(`[data-${key}]`).setAttribute('aria-label',day+' quiet hours '+text);periods.append(label);}
  }
  scope(op,extra={}){if(this.client.pending)throw fail('schedule_action_pending');require(this.page?.state==='ready');return Object.freeze({op,store_id:this.page.store_id,generation:this.page.generation,request_id:scheduleId(),...extra});}
  selectEntry(entry,row,choice){
    if(this.working)return;const scope=this.page,epoch=this.epoch;
    for(const preview of this.dialog.querySelectorAll('.schedule-inline-preview'))preview.remove();
    for(const button of this.dialog.querySelectorAll('.schedule-select'))button.setAttribute('aria-expanded','false');
    return this.run(async()=>{
      const record=await this.client.request({op:'get',store_id:scope.store_id,generation:scope.generation,id:entry.id});
      if(epoch!==this.epoch||this.page!==scope||!this.dialog.open||!row.isConnected)return;
      const preview=document.createElement('div');preview.className='board schedule-inline-preview';preview.id='schedule-preview-'+entry.id;preview.setAttribute('role','img');
      this.renderer(preview,record.message.bits.flat(),this.workspace.capabilities.display,-1,[],'Scheduled board preview');appendAuthorPreview(preview,entry,{date:entry.local+'Z'});row.append(preview);choice.setAttribute('aria-expanded','true');
    }).then(()=>{if(epoch===this.epoch&&this.dialog.open&&choice.isConnected)choice.focus();});
  }
  async create(){
    if(this.working)return;await this.open();if(this.page?.state!=='ready'||this.client.pending)return;
    const message={version:1,rows:6,columns:22,bits:Array.from({length:6},(_,row)=>this.workspace.draft.cells.slice(row*22,(row+1)*22))};
    try{this.beginEdit({id:scheduleId(),definition:{target_id:this.workspace.entryId,message,options:this.workspace.readTransition(),local:'',repeat:'once'}},true);}catch{this.q('[data-status]').textContent='Choose valid transition controls first.';}
  }
  editEntry(entry){const scope=this.page,epoch=this.epoch;return this.run(async()=>{const record=await this.client.request({op:'get',store_id:scope.store_id,generation:scope.generation,id:entry.id});if(entry.state==='claimed'||epoch!==this.epoch||this.page!==scope||!this.dialog.open)return;this.beginEdit({id:entry.id,definition:{target_id:record.target_id,message:record.message,options:record.options,local:record.local,repeat:record.repeat}},false);});}
  beginEdit(capture,create){
    // Native close watchers can group dialogs from one activation. Keep the
    // owner out of that group until its child has fully closed.
    this.dialog.setAttribute('closedby','none');
    const renderCapture=target=>{this.capturedPreview.dataset.specialBit=this.workspace.capabilities.boards.find(board=>board.entry_id===target)?.special_bit||'Heart';this.renderer(this.capturedPreview,capture.definition.message.bits.flat(),this.workspace.capabilities.display,-1,[],'Captured schedule board');};renderCapture(capture.definition.target_id);this.edit.querySelector('[data-target]').onchange=event=>renderCapture(event.target.value);
    this.capture={...capture,create,scope:this.page,connection:this.workspace._hass.connection,epoch:this.epoch};const root=this.edit;root.querySelector('[data-target]').replaceChildren(...this.workspace.capabilities.boards.map(board=>new Option(board.name,board.entry_id)));root.querySelector('[data-target]').value=capture.definition.target_id;root.querySelector('[data-local]').value=capture.definition.local;root.querySelector('[data-repeat]').value=capture.definition.repeat;root.querySelector('[data-zone]').textContent='Time zone: '+(this.workspace._hass.config?.time_zone||this.page.entries[0]?.zone||'Home Assistant configured zone');root.querySelector('[data-error]').textContent='';root.querySelector('[data-submit]').textContent=create?UI_LABELS.ScheduleHeading:UI_LABELS.Save;root.showModal();root.querySelector('[data-local]').focus();
  }
  save(){const captured=this.capture;if(!captured||captured.connection!==this.workspace._hass.connection||captured.epoch!==this.epoch||captured.scope!==this.page)return;const definition={...captured.definition,target_id:this.edit.querySelector('[data-target]').value,local:this.edit.querySelector('[data-local]').value,repeat:this.edit.querySelector('[data-repeat]').value};let payload;try{payload=this.scope(captured.create?'create':'edit',{id:captured.id,definition});}catch{return;}return this.run(async()=>{const page=await this.client.change(payload);if(captured.epoch===this.epoch&&this.capture===captured){await savedFeedback(this.edit.querySelector('[data-submit]'));if(captured.epoch===this.epoch&&this.capture===captured)this.edit.close();}return page;});}
  ask(op,entry=null){
    if(this.working||this.client.pending)return;const root=this.confirm;
    this.action={op,entry,scope:this.page,connection:this.workspace._hass.connection,epoch:this.epoch};
    root.querySelector('[data-title]').textContent=op==='initialize'?'Enable scheduling?':op==='delete'?'Delete schedule?':'Publish this captured board now?';
    root.querySelector('[data-description]').textContent=op==='initialize'?'Create a new private schedule store only if missing. Existing data is not reset.':op==='delete'?'Only this schedule is removed. Existing History and Playground are unchanged.':'This is a new explicit publication. If an earlier delivery was uncertain, the board may receive a duplicate.';
    const submit=root.querySelector('[data-confirm]');submit.classList.remove('delete-button');submit.removeAttribute('aria-label');submit.removeAttribute('title');submit.textContent=op==='delete'?UI_LABELS.DeleteTitleCase:'Confirm';if(op==='delete')trashButton(submit,UI_LABELS.DeleteTitleCase,{iconOnly:false});
    root.querySelector('[data-override-label]').hidden=op!=='publish_now';root.querySelector('[data-override]').checked=false;this.dialog.setAttribute('closedby','none');root.showModal();root.querySelector('[data-cancel]').focus();
  }
  confirmChoice(){const action=this.action,override=this.confirm.querySelector('[data-override]').checked;this.action=null;this.confirm.close();if(!action||action.epoch!==this.epoch||action.scope!==this.page||action.connection!==this.workspace._hass.connection)return;return this.run(()=>action.op==='initialize'?this.client.request({op:'initialize',confirm:true}):this.client.change(this.scope(action.op,{id:action.entry.id,confirm:true,...(action.op==='publish_now'?{revision:action.entry.revision,override_quiet:override}:{})})));}
  savePolicy(){if(this.working||this.client.pending||this.page?.state!=='ready')return;const periods=[...this.q('[data-periods]').children].map(row=>({enabled:row.querySelector('[data-enabled]').checked,start:row.querySelector('[data-start]').value,end:row.querySelector('[data-end]').value}));return this.run(async()=>{const page=await this.client.change(this.scope('quiet',{quiet:{enabled:this.q('[data-quiet-enabled]').checked,periods}}));await savedFeedback(this.q('[data-policy-save]'));return page;});}
}
