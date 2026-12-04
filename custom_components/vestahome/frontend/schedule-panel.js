// Actual product scheduling UI. Synthetic review may replace transport, never rows.
import {validateMessage} from './editor.js';
import {RotationCarousel,rotationTimingCaption} from './rotation-components.js';
import {recordIdentity,recordTargetBit} from './record-identity.js';
import {buttonFamily} from './button-families.js';
import {boardFeedback} from './board-feedback.js';
import {SCHEDULE_CONFLICT_MESSAGE,UI_LABELS} from './board-labels.js';
import {BOARD_LABELS,ROTATION_LABELS} from './board-labels.js';
import {boardStatusBadge,cancelPublishButton,editButton} from './library-icons.js';
import {recordNavigationIndex,recordPageSize,recordSelectAllKey,recordSelection} from './record-navigation.js';
import {appendRecordListFrame} from './record-row.js';
import {dialogChrome,savedFeedback,confirmDialogOnEnter} from './dialog-chrome.js';
import {friendlyScheduleTime} from './date-display.js';
import {authorBadge,appendAuthorPreview,ASSISTANT_AUTHOR} from './author-badge.js';
import {ConnectedScheduleReader} from './connected-schedule-reader.js';
import {ConnectedScheduleWriter} from './connected-schedule-writer.js';
import {SharedQuietHoursClient,QUIET_TEXT as Q} from './shared-quiet-hours-client.js';
import {reviewScheduleQuietHours} from './quiet-schedule-review.js';
import {observeQuietly} from './quiet-observation.js';
import {watchRefresh} from './refresh-subscription.js';
import {installBoardTargetPicker} from './board-identity.js';
import {recordReadCurrent,retainRecordPreview,retainRecordSelection} from './record-read-scope.js';
import {scheduleCalendar} from './schedule-calendar.js';
import {matchesProjectionValue,reconcileCategoryRows,retainedProjectionRow,revealLibraryRecord} from './library-layout.js';

const recurrenceSelect = `<select data-repeat aria-label="${UI_LABELS.Recurrence}" title="${UI_LABELS.RecurrenceTooltip}"><option value="once">Once</option><option value="daily">Daily</option><option value="weekly">Weekly</option></select>`;
const scheduleReason = code => code==='schedule_conflict' ? SCHEDULE_CONFLICT_MESSAGE : code.replaceAll('_',' ');
const timingFields = () => `<div class="schedule-date-field"><label for="schedule-edit-date">${UI_LABELS.ScheduleDateAndTime}</label><input id="schedule-edit-date" data-local type="datetime-local" required></div><label>${UI_LABELS.Recurrence}${recurrenceSelect}</label>`;

// Main-board and rotation composers share presentation and the same schedule writer.
export function inlineScheduleControls(mode,action,locale,suggestedDate){
  const dateTime=document.createElement('div');dateTime.className='inline-schedule-date';
  dateTime.innerHTML=`<input data-local type="datetime-local" aria-label="${UI_LABELS.ScheduleDateAndTime}" required>`;
  const local=dateTime.querySelector('[data-local]'),calendar=scheduleCalendar(local,locale,suggestedDate);
  mode.closest('.publish-mode').parentElement.after(dateTime);
  const recurrence=document.createElement('div');recurrence.className='inline-schedule-recurrence';
  recurrence.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m17 2 4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4m14-1v2a3 3 0 0 1-3 3H3"/></svg>${recurrenceSelect}`;
  const repeat=recurrence.querySelector('select');repeat.dataset.dismissTooltipOnOpen='';action.before(recurrence);
  return {local,repeat,calendar};
}

export function defaultScheduleLocal(now, timeZone) {
  const formatter = new Intl.DateTimeFormat('en-US', {
    timeZone, year:'numeric', month:'2-digit', day:'2-digit',
    hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23',
  });
  const parts = Object.fromEntries(formatter.formatToParts(now).map(({type,value})=>[type,Number(value)]));
  // Round the scheduler's wall time, as WPF does, without converting the input back to UTC.
  const wallTime = Date.UTC(parts.year,parts.month-1,parts.day,parts.hour,parts.minute,parts.second,now.getUTCMilliseconds());
  const step = 5 * 60 * 1000;
  return new Date(Math.ceil((wallTime + step) / step) * step).toISOString().slice(0,16);
}

const fail=code=>Object.assign(new Error('Schedules are unavailable. Refresh before continuing.'),{code});
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const require=value=>{if(!value)throw fail('invalid_schedule_response');};
const object=value=>value&&typeof value==='object'&&!Array.isArray(value);
function immutable(value){if(value&&typeof value==='object'){for(const child of Object.values(value))immutable(child);Object.freeze(value);}return value;}
export function connectedScheduleOwnership(entry){return entry.redacted?UI_LABELS.ConnectedScheduleRedacted:entry.own_group?ASSISTANT_AUTHOR:'Shared schedule';}
const EDIT_SCHEDULE=UI_LABELS.ScheduleEdit;
const canEditSchedule=(page,entry)=>entry.state!=='claimed'&&(!page.connected||entry.can_edit||entry.can_retime===true);
const canCancelSchedule=(page,entry)=>entry.state!=='claimed'&&(!page.connected||entry.can_cancel===true);
export function scheduleId(){const bytes=crypto.getRandomValues(new Uint8Array(16));bytes[6]=bytes[6]&15|64;bytes[8]=bytes[8]&63|128;const hex=Array.from(bytes,n=>n.toString(16).padStart(2,'0')).join('');return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;}
export function schedulePage(value){
  require(object(value)&&['ready','uninitialized'].includes(value.state));if(value.state==='uninitialized')return value;
  require(uuid(value.store_id)&&counter(value.generation)&&Array.isArray(value.entries)&&value.entries.length<=200&&object(value.quiet)&&typeof value.quiet.enabled==='boolean'&&Array.isArray(value.quiet.periods)&&value.quiet.periods.length===7);
  const ids=new Set();for(const entry of value.entries){require(object(entry)&&uuid(entry.id)&&uuid(entry.series_id)&&!ids.has(entry.id)&&Number.isSafeInteger(entry.revision)&&entry.revision>0&&typeof entry.target_id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(entry.target_id)&&/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(entry.local)&&['once','daily','weekly'].includes(entry.repeat)&&['active','paused','claimed','missed','uncertain'].includes(entry.state)&&typeof entry.zone==='string'&&entry.zone.length<=80&&typeof entry.reason==='string'&&entry.reason.length<=40&&!Object.hasOwn(entry,'message'));ids.add(entry.id);}
  for(const period of value.quiet.periods)require(object(period)&&typeof period.enabled==='boolean'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(period.start)&&/^([01]\d|2[0-3]):[0-5]\d$/.test(period.end));return value;
}
export class ScheduleClient {
  constructor(getHass,values){this.getHass=getHass;this.values=values;this.localPending=null;this.busy=false;this.generation=0;this.connected=false;this.reader=new ConnectedScheduleReader(getHass,values);this.writer=new ConnectedScheduleWriter(this.reader);}
  get pending(){return this.writer.pending||this.localPending;}
  set pending(value){this.localPending=value;}
  reconcile(){return this.writer.pending?this.writer.reconcile():this.change(this.pending);}
  disconnect(){this.generation++;this.reader.clear();}
  async request(payload){
    if(this.connected){if(payload.op==='initialize'&&payload.confirm===true)return this.writer.initialize();if(payload.op!=='get')throw fail('connected_schedules_unavailable');return this.reader.get(payload);}
    const hass=this.getHass();if(this.busy||!hass?.callWS||hass.connection?.connected===false)throw fail('schedules_unavailable');this.busy=true;const generation=this.generation,onLost=()=>this.generation++;hass.connection.addEventListener?.('disconnected',onLost);
    try{const reply=await hass.callWS({type:'vestahome/schedules',payload:JSON.stringify(payload)});require(generation===this.generation&&hass.connection===this.getHass()?.connection&&object(reply)&&typeof reply.payload==='string'&&new TextEncoder().encode(reply.payload).length<=131072);const value=JSON.parse(reply.payload);
      if(payload.op==='get'){require(value.store_id===payload.store_id&&value.generation===payload.generation&&value.entry?.id===payload.id);validateMessage(value.entry.message,this.values);return value.entry;}
      return schedulePage(value);
    }finally{hass.connection.removeEventListener?.('disconnected',onLost);this.busy=false;}
  }
  async list(){const hass=this.getHass(),connection=hass?.connection,generation=this.generation;require(connection&&connection.connected!==false);if(this.modeConnection!==connection){this.connected=false;this.reader.clear();this.modeConnection=connection;}const status=await hass.callWS({type:'vestahome/library',action:'status'});require(generation===this.generation&&connection===this.getHass()?.connection&&connection.connected!==false);if(status.connected===true)this.connected=true;else require(!this.connected);return this.connected?this.reader.list():this.request({op:'list'});}
  async change(payload){
    if(this.connected)return this.writer.change(payload);
    if(this.pending&&this.pending!==payload)throw fail('schedule_action_pending');this.pending??=immutable(structuredClone(payload));const original=this.pending;
    try{const result=await this.request(original);require(result.operation_id===original.request_id);if(original.op==='publish_now'){require(['published','blocked','startup_overdue','late','quiet_hours','invalid_local_time','target_unavailable','failed','interrupted','delivery_uncertain','pending'].includes(result.publication_outcome));if(result.publication_outcome==='pending')throw fail('schedule_action_pending');}this.pending=null;return result;}
    catch(error){if(['stale_schedules','schedule_missing','schedule_store_changed','schedule_conflict','schedule_future_required','invalid_schedule_request','invalid_schedule','schedule_running','target_unavailable','schedule_limit','invalid_quiet_hours'].includes(error.code))this.pending=null;throw error;}
  }
}
const ERRORS={schedule_conflict:'That board already has a schedule at that time.',schedule_future_required:'Choose a valid future date and time.',schedule_running:'This occurrence is being processed. Refresh before editing it.',target_unavailable:'The target board is unavailable. Nothing was scheduled.',stale_schedules:'Schedules changed. Refresh and review before saving again.',schedule_limit:'At most 100 active schedules are supported.',quiet_hours:'Quiet hours blocked publication.'};

export function ownScheduleCancel(event,dialog,edit=null,confirm=null){event.preventDefault();event.stopPropagation();if(confirm?.open)confirm.close();else if(edit?.open)edit.close();else dialog.close();}
export class SchedulePanel {
  constructor(workspace,renderer){
    this.workspace=workspace;this.renderer=renderer;this.client=new ScheduleClient(()=>workspace._hass,workspace.values);this.epoch=0;
    this.dialog=document.createElement('dialog');this.dialog.className='schedule-panel';this.dialog.setAttribute('aria-label','Schedules');this.dialog.innerHTML='<h2>Schedules</h2><p>Runs on Home Assistant while it is running. Overdue work is marked missed, not silently replayed. Uncertain delivery requires explicit review.</p><p data-status role="status"></p><div data-rows></div><details data-policy><summary>Quiet hours</summary><label><input data-quiet-enabled type="checkbox">Enable for physical boards</label><div data-periods></div><button data-policy-save>save quiet hours</button></details><footer><button data-initialize>Enable scheduling</button><button data-refresh>refresh</button><button data-retry hidden>Check original schedule action</button><button data-review-original hidden>Review current schedules</button><button data-close>Close</button></footer>';
    this.dialog.setAttribute('aria-label',UI_LABELS.ScheduleHeading);this.dialog.querySelector('h2').textContent=UI_LABELS.ScheduleHeading;
    this.q('[data-rows]').tabIndex=-1;this.q('[data-rows]').setAttribute('role','listbox');this.q('[data-rows]').setAttribute('aria-label',UI_LABELS.ScheduleHeading);this.q('[data-rows]').setAttribute('aria-multiselectable','true');
    this.cancelSelection=new Set();this.bulkCancel=document.createElement('button');this.bulkCancel.type='button';this.bulkCancel.hidden=true;cancelPublishButton(this.bulkCancel,UI_LABELS.CancelPublish);this.bulkCancel.onclick=()=>this.ask('delete_selected');this.q('[data-close]').before(this.bulkCancel);
    this.edit=document.createElement('dialog');this.edit.className='schedule-editor';this.edit.setAttribute('aria-label','Schedule board');
    this.edit.classList.add('schedule-editor-inline');
    this.edit.innerHTML=`<form>
      <div class="schedule-target-field"><label for="schedule-edit-target">${UI_LABELS.SharedScheduleTarget}</label><select id="schedule-edit-target" data-target aria-label="${UI_LABELS.SharedScheduleTarget}"></select></div>
      <div class="schedule-fields">${timingFields()}</div>
      <label data-quiet-approval-label hidden><input data-quiet-approval type="checkbox">Approve this exact schedule during quiet hours</label>
      <p data-error class="error" role="alert"></p>
      <footer><button type="button" data-cancel>${UI_LABELS.Cancel}</button><button class="primary" data-button-family="Primary" data-submit data-schedule-mutation="true">${UI_LABELS.Save}</button></footer></form>`;
    this.confirm=document.createElement('dialog');this.confirm.className='schedule-confirm';this.confirm.setAttribute('aria-label','Review schedule action');this.confirm.innerHTML='<h2 data-title></h2><p data-description></p><label data-override-label><input data-override type="checkbox">Approve this one publication during quiet hours</label><footer><button data-cancel>Cancel</button><button data-confirm>Confirm</button></footer>';
    this.cancelReviewList=document.createElement('ul');this.cancelReviewList.className='record-review-list';this.cancelReviewList.hidden=true;this.confirm.querySelector('[data-description]').after(this.cancelReviewList);
    this.q('[data-rows]').after(this.edit);
    workspace.shadowRoot.append(this.dialog,this.confirm);
    confirmDialogOnEnter(this.confirm);
    this.capturedPreview=document.createElement('div');this.capturedPreview.className='board';this.capturedPreview.setAttribute('role','img');this.capturedPreview.setAttribute('aria-label','Captured schedule board');this.edit.querySelector('footer').before(this.capturedPreview);
    const button=workspace.shadowRoot.querySelector('[data-open-manage]');
    const schedule=workspace.shadowRoot.querySelector('[data-schedule]');
    const now=workspace.shadowRoot.querySelector('[data-now]');
    this.inlineTiming=schedule.closest('.publish-group');
    this.inlineTiming.dataset.scheduleMode='false';
    const suggestedDate=()=>defaultScheduleLocal(new Date(),workspace._hass?.config?.time_zone);
    const locale=()=>workspace._hass?.locale;
    const {local,calendar:inlineCalendar}=inlineScheduleControls(schedule,workspace.send,locale,suggestedDate);
    this.editCalendar=scheduleCalendar(this.edit.querySelector('[data-local]'),locale,suggestedDate);
    const setMode=scheduled=>{
      if(this.working)return;
      if(scheduled&&!local.value)local.value=suggestedDate();
      inlineCalendar.sync();
      this.scheduledMode=scheduled;
      this.inlineTiming.dataset.scheduleMode=String(scheduled);
      schedule.setAttribute('aria-pressed',String(scheduled));
      now.setAttribute('aria-pressed',String(!scheduled));
      workspace.send.textContent=scheduled?UI_LABELS.ScheduleHeading:UI_LABELS.PublishNow;
      workspace.update();
    };
    schedule.onclick=()=>setMode(true);
    now.onclick=()=>setMode(false);
    this.q('[data-close]').onclick=()=>this.dialog.close();this.q('[data-refresh]').onclick=()=>this.open(true);this.q('[data-initialize]').onclick=()=>this.ask('initialize');this.q('[data-retry]').onclick=()=>this.run(()=>this.client.reconcile());this.q('[data-policy-save]').onclick=()=>this.savePolicy();this.q('[data-review-original]').onclick=async()=>{await this.open(true);if(this.page?.connected&&this.client.writer.pending)this.ask('acknowledge_original');};
    this.edit.querySelector('[data-cancel]').onclick=()=>this.edit.close();this.edit.querySelector('form').onsubmit=event=>{event.preventDefault();this.save();};this.confirm.querySelector('[data-cancel]').onclick=()=>this.confirm.close();this.confirm.querySelector('[data-confirm]').onclick=()=>this.confirmChoice();
    this.dialog.onclose=()=>{if(this.dialog.open)return;this.connectedWatch?.stop();this.connectedWatch=null;this.client.reader.clear();this.epoch++;this.page=null;this.edit.close();this.confirm.close();this.capture=null;this.clearScheduleRows();if(workspace.isConnected)button.focus();};
    this.edit.onclose=()=>{
      if(this.edit.open)return;
      const entryId=this.capture?.id;
      this.q('[data-rows]').inert=false;
      this.dialog.setAttribute('closedby',this.confirm.open?'none':'closerequest');
      this.quietApproval?.close();this.capture=null;this.capturedPreview.replaceChildren();
      this.edit.querySelector('[data-local]').value='';this.connectedWatch?.poke();
      if(workspace.isConnected&&this.dialog.open){
        const action=this.editAction(entryId);
        (action&&!action.disabled?action:this.refreshFocus()).focus({preventScroll:true});
      }
    };
    this.confirm.onclose=()=>{if(this.confirm.open)return;this.dialog.setAttribute('closedby','closerequest');this.action=null;this.connectedWatch?.poke();if(this.dialog.open)this.refreshFocus().focus();};
    this.connect(workspace._hass);
    this.dialog.oncancel=event=>ownScheduleCancel(event,this.dialog,this.edit,this.confirm);this.edit.oncancel=event=>ownScheduleCancel(event,this.edit);this.confirm.oncancel=event=>ownScheduleCancel(event,this.confirm);
    dialogChrome(this.dialog);dialogChrome(this.edit,'[data-cancel]');dialogChrome(this.confirm,'[data-cancel]');
  }
  q(selector){return this.dialog.querySelector(selector);}
  editAction(id){return [...this.q('[data-rows]').children].find(row=>row.dataset.identity===id)?.querySelector('[data-schedule-action="edit"]');}
  refreshFocus(){return [...this.dialog.querySelectorAll('.schedule-select')].find(button=>button.getAttribute('aria-selected')==='true')||this.manager?.refreshFocus()||this.q('[data-refresh]');}
  paintContent(host,message,label){
    host.setAttribute('role',message.kind==='rotation'?'group':'img');host.setAttribute('aria-label',label);
    host.classList.toggle('board',message.kind!=='rotation');
    host.classList.remove('rotation-carousel');host.replaceChildren();
    if(message.kind==='rotation'){
      const parameters=document.createElement('p'),cards=document.createElement('div');parameters.className='record-preview-caption';parameters.textContent=rotationTimingCaption(message.definition);host.append(cards,parameters);
      new RotationCarousel(cards,(element,value)=>this.renderer(element,value.bits.flat(),this.workspace.capabilities.display,-1,[],label)).render(message.definition.entries);
    }else this.renderer(host,message.bits.flat(),this.workspace.capabilities.display,-1,[],label);
  }
  connect(hass){if(this.connection===hass?.connection)return;if(this.connection)this.disconnect();this.connection=hass?.connection;this.onLost=()=>this.closeDisconnected();this.connection?.addEventListener?.('disconnected',this.onLost);}
  disconnect(){this.connection?.removeEventListener?.('disconnected',this.onLost);this.connection=null;this.closeDisconnected();}
  closeDisconnected(){
    this.epoch++;
    this.clearScheduleRows();
    this.client.disconnect();
    this.quietApproval?.close();
    this.dialog.close();
    this.edit.close();
    this.confirm.close();
  }
  failRead(error){
    this.readFailed=!this.client.pending;if(this.client.connected){this.page=null;this.clearScheduleRows();this.client.reader.clear();}
    const text=this.client.connected?'Shared schedules are unavailable on this connection. Retry after reconnecting.':this.client.pending?'The original action is unresolved. Check it before another change. Never repeat a physical publication blindly.':ERRORS[error.code]||'Schedules unavailable. Retry to reload.';
    boardFeedback(this.q('[data-status]'),text,'error');this.edit.querySelector('[data-error]').textContent=text;
  }
  controls(){
    for(const control of this.dialog.querySelectorAll('button'))control.disabled=control.dataset.scheduleReadOnly==='true'||control.dataset.scheduleClaimed==='true'||Boolean(this.client.pending)&&control.dataset.scheduleMutation==='true';
    this.q('[data-retry]').hidden=!this.client.pending;this.q('[data-review-original]').hidden=!this.client.writer.pending;this.syncConnected();this.syncCancelSelection();this.readRetry?.sync();this.manager?.syncRefresh?.();
    if(this.scheduledMode)this.workspace.update();
  }
  observe(){
    if(this.working||this.observation||this.client.busy||!this.dialog.open||this.edit.open||this.confirm.open||this.client.pending||!this.page?.connected||!this.workspace.isConnected)return;
    const page=this.page,selected=this.selectedId;
    const current=recordReadCurrent(this,this.dialog,()=>page===this.page&&selected===this.selectedId&&!this.working&&!this.edit.open&&!this.confirm.open&&!this.client.pending);
    return observeQuietly(this,{current,read:()=>this.client.list(),apply:next=>this.adopt(next),failed:error=>{this.failRead(error);this.controls();}});
  }
  async run(operation,background=false,afterAdopt){
    if(this.working)return;const focused=this.workspace.shadowRoot?.activeElement;this.working=true;
    const current=recordReadCurrent(this,this.dialog);
    let finish;const drain=this.workDrain=new Promise(resolve=>finish=resolve);
    if(!background)for(const control of this.dialog.querySelectorAll('button'))control.disabled=!control.matches('[data-close],[data-cancel]');
    this.q('[data-refresh]').disabled=true;this.readRetry?.sync();this.manager?.syncRefresh?.();
    try{if(this.observation)await this.observation;if(!current())return;const page=await operation();if(!current())return;if(page){this.adopt(page);afterAdopt?.();}const error=page?.publication_outcome&&page.publication_outcome!=='published'?page.publication_outcome==='blocked'?'No publication: admission was blocked. The schedule is unchanged.':'Publication outcome: '+page.publication_outcome.replaceAll('_',' ')+'. Review before deciding on another publication.':'';boardFeedback(this.q('[data-status]'),error,error?'error':'idle');}
    catch(error){if(current())this.failRead(error);}
    finally{finish();if(this.workDrain===drain)this.workDrain=null;this.working=false;if(current()){this.controls();if(!background&&!this.edit.open&&!this.confirm.open){const target=focused?.isConnected&&this.dialog.contains(focused)&&!focused.disabled?focused:this.refreshFocus();target.focus({preventScroll:true});}}this.connectedWatch?.poke();}
  }
  async open(refresh=false,managed=false){if(this.manager&&!managed&&!(refresh&&this.dialog.open))return this.manager.open('scheduled');if(!this.dialog.open){this.epoch++;if(managed)this.dialog.show();else this.dialog.showModal();}const epoch=this.epoch;await this.workDrain;if(epoch!==this.epoch||!this.dialog.open||!this.workspace.isConnected||this.working)return;if(!this.page){const rows=this.q('[data-rows]');rows.dataset.listState='loading';rows.textContent=UI_LABELS.ScheduleLoading;this.q('[data-initialize]').hidden=true;this.q('[data-policy]').hidden=true;}return this.run(()=>this.client.list());}
  createScheduleRow(page,entry,index,selected){const row=document.createElement('section');row.className='schedule-row';row.dataset.identity=entry.id;row.setAttribute('role','presentation');const label=document.createElement('button');label.type='button';label.className='schedule-select';label.tabIndex=selected?entry.id===selected?0:-1:index===0?0:-1;label.setAttribute('role','option');label.setAttribute('aria-selected',String(entry.id===selected));label.setAttribute('aria-keyshortcuts','ArrowUp ArrowDown Home End PageUp PageDown Delete Control+Space Shift+ArrowUp Shift+ArrowDown Shift+Home Shift+End Control+A');label.setAttribute('aria-expanded','false');label.setAttribute('aria-controls','schedule-preview-'+entry.id);const target=page.connected?page.targets?.find(board=>board.id===entry.target_id):this.workspace.capabilities.boards.find(board=>board.entry_id===entry.target_id);
      buttonFamily(label,'Secondary');
      if(page.connected){
        row.classList.add('connected-schedule-row');
        label.setAttribute('aria-description',connectedScheduleOwnership(entry));
      }
      const hasIssue=entry.state==='missed'||entry.state==='uncertain'||(entry.quiet_conflict&&!entry.quiet_approved);
      if(hasIssue)row.classList.add('schedule-row-error');
      const device=recordTargetBit(entry.redacted?null:target?.name,this.renderer,this.workspace.values,this.workspace.capabilities.display);
      device.classList.add('schedule-device-bit');label.append(device);
      const {label:identity}=recordIdentity(entry.redacted?UI_LABELS.PrivateSchedulePlaceholder:target?.name||(page.connected?UI_LABELS.ConnectedScheduleBoard:'Unavailable board'),friendlyScheduleTime(entry.local,undefined,entry.zone),{nameClass:'schedule-board-name',dateClass:'schedule-time',dateTime:entry.local});
      const metadata=document.createElement('span'),repeat=document.createElement('span'),state=document.createElement('span');
      metadata.className='record-row-metadata text-secondary';
      repeat.className='schedule-repeat';repeat.textContent=entry.repeat[0].toUpperCase()+entry.repeat.slice(1);
      state.className='schedule-state';state.textContent=entry.state[0].toUpperCase()+entry.state.slice(1);
      if(!entry.redacted)label.append(authorBadge(entry.author,{accent:entry.author_accent}));
      if(page.connected&&entry.private)metadata.append(boardStatusBadge('private'));
      metadata.append(repeat,state);
      if(page.connected)metadata.append(boardStatusBadge('synced'));
      if(page.connected&&hasIssue&&entry.reason){const reason=document.createElement('span');reason.className='schedule-reason';reason.textContent=scheduleReason(entry.reason);metadata.append(reason);}
      label.append(identity,metadata);
      if(entry.quiet_conflict||entry.quiet_approved){const alert=document.createElement('span');alert.className='quiet-hours-badge';alert.textContent=entry.quiet_conflict?(entry.quiet_approved?Q.conflictApproved:Q.conflict):Q.approved;alert.setAttribute('role','status');(page.connected?identity:metadata).append(alert);}
      const actions=document.createElement('div');actions.className='schedule-actions';actions.setAttribute('role','group');actions.setAttribute('aria-label','Scheduled publish actions');appendRecordListFrame(row,label,null,actions,{selectionClass:null});
      const editText=page.connected?EDIT_SCHEDULE:entry.state==='missed'?UI_LABELS.ScheduleReschedule:UI_LABELS.LibraryCategoryEdit;
      const delivery=entry.state==='paused'?['resume','Resume']:['publish_now',UI_LABELS.PublishNow];
      for(const [action,text] of [['edit',editText],...(!page.connected||entry.state==='paused'?[delivery]:[]),['delete',UI_LABELS.CancelPublish]]){
        const button=document.createElement('button');button.type='button';button.textContent=text;button.dataset.scheduleAction=action;
        if(action==='delete')cancelPublishButton(button,`${text}: ${entry.local}`);
        else if(action==='edit'){
          if(page.connected)buttonFamily(button,'Secondary');
          else if(entry.state!=='missed')editButton(button,`${text}: ${entry.local}`);
        }else{buttonFamily(button,'Primary');button.classList.add('primary');}
        const claimed=entry.state==='claimed';
        const denied=action==='resume'
          ? !target||Boolean(page.connected)&&(!entry.can_edit||entry.redacted)
          : Boolean(page.connected)&&(action==='edit'?!entry.can_edit&&entry.can_retime!==true:!entry.can_cancel);
        const help=claimed?'This occurrence is processing; wait and refresh before changing it.'
          :action==='resume'?'Resume at the next future occurrence. For an overdue one-time schedule, edit the date and time first.'
          :denied?(action==='edit'?'Only the creating group can edit this schedule.':'You do not have permission to cancel this schedule.')
          :action==='edit'&&entry.can_retime===true?'Edit timing and target':text;
        button.dataset.scheduleMutation='true';button.dataset.scheduleClaimed=String(claimed);button.dataset.scheduleReadOnly=String(denied);
        button.title=help;button.setAttribute('aria-description',help);
        button.disabled=denied||claimed||Boolean(this.client.pending);
        actions.append(button);
      }
      if(entry.reason&&!page.connected){const reason=document.createElement('p');reason.className='schedule-reason';reason.textContent=scheduleReason(entry.reason);row.append(reason);}return row;
  }
  clearScheduleRows(){this.scheduleRows=this.scheduleContext=this.scheduleSnapshot=this.scheduleConnection=this.scheduleRenderer=null;this.cancelSelection?.clear();this.cancelAnchor=null;this.q('[data-rows]').replaceChildren();this.syncCancelSelection();}
  patchScheduleRow(row,fresh){
    const choice=row.querySelector('.schedule-select'),next=fresh.querySelector('.schedule-select'),actions=row.querySelector('.schedule-actions'),updated=fresh.querySelector('.schedule-actions');
    row.className=fresh.className;choice.replaceChildren(...next.children);
    const description=next.getAttribute('aria-description');if(description===null)choice.removeAttribute('aria-description');else choice.setAttribute('aria-description',description);
    const controls=[...actions.querySelectorAll('button')],nextControls=[...updated.querySelectorAll('button')];
    if(controls.length!==nextControls.length){actions.replaceChildren(...nextControls);}
    else
    nextControls.forEach((source,index)=>{const target=controls[index];target.disabled=source.disabled;target.title=source.title;
      if(target.dataset.scheduleAction!==source.dataset.scheduleAction){target.dataset.scheduleAction=source.dataset.scheduleAction;target.textContent=source.textContent;}
      target.dataset.scheduleClaimed=source.dataset.scheduleClaimed;target.dataset.scheduleReadOnly=source.dataset.scheduleReadOnly;target.setAttribute('aria-description',source.getAttribute('aria-description'));});
    for(const reason of row.querySelectorAll('.schedule-reason'))if(reason.parentElement===row)reason.remove();
    for(const reason of fresh.querySelectorAll('.schedule-reason'))if(reason.parentElement===fresh)row.append(reason);
    return row;
  }
  bindScheduleRow(row,page,entry,index,selected){
    const choice=row.querySelector('.schedule-select');choice.tabIndex=selected?entry.id===selected?0:-1:index===0?0:-1;
    choice.setAttribute('aria-selected',String(entry.id===selected));choice.setAttribute('aria-expanded',String(Boolean(row.querySelector('.schedule-inline-preview'))));
    // Retained nodes must own the fresh entry, index, permissions and generation.
    choice.onkeydown=event=>this.key(event,entry,index);
    row.onkeydown=event=>this.key(event,entry,index);
    choice.onclick=event=>{if(page.connected&&(event?.ctrlKey||event?.metaKey||event?.shiftKey))return this.toggleCancellation(entry,event);if(this.working)return;choice.previewRead=this.selectEntry(entry,row,choice);return choice.previewRead;};
    row.onclick=event=>{if(this.working||event.target.closest('button,input,select,textarea,a'))return;choice.focus({preventScroll:true});if(!event.target.closest('.schedule-inline-preview'))return choice.onclick(event);};
    choice.ondblclick=async()=>{const epoch=this.epoch;await choice.previewRead;if(epoch===this.epoch&&this.page===page&&this.dialog.open&&row.isConnected&&!this.working&&!this.client.pending&&canEditSchedule(page,entry))this.editEntry(entry);};
    for(const button of row.querySelector('.schedule-actions').querySelectorAll('button'))button.onclick=()=>{
      this.selectedId=entry.id;
      const action=button.dataset.scheduleAction;
      if(action==='edit')return this.editEntry(entry);
      if(action==='resume')return this.run(()=>this.client.change(this.scope('resume',{id:entry.id,revision:entry.revision})));
      return this.ask(action,entry);
    };
  }
  adopt(page){
    this.readFailed=false;
    this.connectedWatch?.resume();
    const context=JSON.stringify([page.connected,page.collection,page.store_id,page.executor,page.policy_revision,this.epoch,this.client.generation]);
    const sameContext=Boolean(page.connected)&&this.scheduleContext===context&&this.scheduleConnection===this.workspace._hass?.connection&&this.scheduleRenderer===this.renderer;
    const previewKey=JSON.stringify([this.workspace.capabilities?.display,this.workspace.specialBit]);
    const snapshot=JSON.stringify([context,page.state,page.generation,page.entries,page.targets,page.time_zone,page.can_initialize,page.has_existing_data,previewKey]);
    if(page.connected&&sameContext&&this.scheduleSnapshot===snapshot)return;
    const previousIndex=this.page?.entries?.findIndex(entry=>entry.id===this.selectedId)??-1;
    const previousEntry=this.page?.entries?.find(entry=>entry.id===this.selectedId),focused=this.workspace?.shadowRoot?.activeElement;
    const focusedRow=focused?.closest?.('.schedule-row'),focusId=focusedRow?.dataset.identity,focusAction=focused?.dataset?.scheduleAction;
    const prior=this.scheduleRows?.get(this.selectedId),selectedEntry=page.entries?.find(entry=>entry.id===this.selectedId);
    const retainPreview=page.connected?retainRecordPreview(prior,sameContext&&Boolean(selectedEntry),
      row=>row.entrySignature===JSON.stringify(selectedEntry)&&row.previewKey===previewKey)
      :previousEntry&&selectedEntry&&matchesProjectionValue(previousEntry,selectedEntry);
    const host=this.q('[data-rows]'),scrollTop=host.scrollTop,scrollLeft=host.scrollLeft;
    const retainedPreview=retainPreview?[...host.children].find(row=>row.dataset.identity===this.selectedId)?.querySelector('.schedule-inline-preview'):null;
    this.page=page;this.cancelSelection=retainRecordSelection((page.entries??[]).filter(entry=>canCancelSchedule(page,entry)),this.cancelSelection,sameContext);
    if(!sameContext||!page.entries?.some(entry=>entry.id===this.cancelAnchor&&canCancelSchedule(page,entry)))this.cancelAnchor=null;
    this.q('[data-initialize]').hidden=page.state==='ready';this.q('[data-policy]').hidden=page.connected||page.state!=='ready';
    host.dataset.listState=page.state!=='ready'?'not-enabled':page.entries.length?'populated':'empty';
    if(page.state!=='ready'){this.clearScheduleRows();this.cancelSelection.clear();this.cancelAnchor=null;this.syncCancelSelection();host.textContent=page.connected?(page.has_existing_data?'Existing schedules or receipts need review. Shared scheduling cannot reset them.':'Shared scheduling has not been enabled. Enable it in Home Assistant before transferring local jobs.'):'Scheduling has not been enabled. Existing or damaged stores will not be overwritten.';if(page.connected)this.syncConnected();return;}
    if(!host.children.length)host.textContent='';
    if(!page.entries.length)host.textContent=UI_LABELS.NoScheduledMessages;
    const selected=page.entries.some(entry=>entry.id===this.selectedId)?this.selectedId:previousIndex>=0?page.entries[Math.min(previousIndex,page.entries.length-1)]?.id:null;this.selectedId=selected;
    const records=new Map();
    for(const [index,entry] of page.entries.entries()){
      const target=page.targets?.find(board=>board.id===entry.target_id),signature=JSON.stringify([entry,target,this.workspace.capabilities.display,this.workspace.specialBit,page.time_zone]);
      const prior=retainedProjectionRow(this.scheduleRows,entry.id,host,sameContext);
      const owned=Boolean(prior);
      let row=owned&&prior.signature===signature?prior.row:null;
      if(!row){const fresh=this.createScheduleRow(page,entry,index,selected);row=owned?this.patchScheduleRow(prior.row,fresh):fresh;}
      for(const preview of row.querySelectorAll('.schedule-inline-preview'))if(preview!==retainedPreview)preview.remove();
      this.bindScheduleRow(row,page,entry,index,selected);
      records.set(entry.id,{row,signature,entrySignature:JSON.stringify(entry),previewKey});
    }
    reconcileCategoryRows(host,[...records.values()].map(record=>record.row),{animate:false});
    this.scheduleRows=page.connected?records:null;this.scheduleContext=page.connected?context:null;
    this.scheduleConnection=this.workspace._hass?.connection;this.scheduleRenderer=this.renderer;this.scheduleSnapshot=snapshot;
    if(retainedPreview){const row=[...host.children].find(row=>row.dataset.identity===this.selectedId);if(row&&retainedPreview.parentElement!==row)row.append(retainedPreview);row?.querySelector('.schedule-select')?.setAttribute('aria-expanded','true');}
    this.syncCancelSelection();
    if(focusId){const row=[...host.children].find(row=>row.dataset.identity===focusId)||[...host.children].find(row=>row.dataset.identity===selected)||host.children[0];
      const target=row?.querySelector(focusAction?`[data-schedule-action="${focusAction}"]`:'.schedule-select');
      const next=host.contains(focused)&&!focused.disabled?focused:target&&!target.disabled?target:row?.querySelector('.schedule-select');next?.focus({preventScroll:true});}
    if(Number.isFinite(scrollTop))host.scrollTop=scrollTop;if(Number.isFinite(scrollLeft))host.scrollLeft=scrollLeft;
    if(page.connected){this.syncConnected();this.connectedWatch??=watchRefresh(this.workspace,{scope:'schedules',
      blocked:()=>this.working||this.client.busy||!this.dialog.open||this.edit.open||this.confirm.open||!!this.client.pending,
      read:()=>this.page?this.observe():this.open(true),closed:()=>{this.epoch++;this.client.disconnect();this.edit.close();this.confirm.close();this.quietApproval?.close();this.capture=null;this.capturedPreview.replaceChildren();this.failRead(fail('schedules_unavailable'));this.controls();}});return;}
    this.q('[data-quiet-enabled]').checked=page.quiet.enabled;const periods=this.q('[data-periods]');periods.replaceChildren();for(const [index,period] of page.quiet.periods.entries()){const label=document.createElement('label'),day=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][index];label.textContent=day;label.innerHTML+='<input type="checkbox" data-enabled><input type="time" data-start required><input type="time" data-end required>';label.querySelector('[data-enabled]').checked=period.enabled;label.querySelector('[data-start]').value=period.start;label.querySelector('[data-end]').value=period.end;for(const [key,text] of [['enabled','enabled'],['start','start'],['end','end']])label.querySelector(`[data-${key}]`).setAttribute('aria-label',day+' quiet hours '+text);periods.append(label);}
  }
  syncConnected(){if(!this.client.connected)return;this.q('[data-initialize]').hidden=this.page?.state!=='uninitialized'||!this.page?.can_initialize;this.q('[data-policy]').hidden=true;}
  toggleCancellation(entry,{shiftKey=false,ctrlKey=false,metaKey=false}={}){
    const page=this.page;
    if((this.working&&!this.previewWork)||this.client.pending||!page?.connected||!page.entries.includes(entry))return;
    if(!shiftKey&&!canCancelSchedule(page,entry))return;
    const eligible=row=>canCancelSchedule(page,row),anchor=this.cancelAnchor??this.selectedId;
    const current=this.cancelSelection.size?this.cancelSelection:[this.selectedId];
    const next=recordSelection(page.entries,current,entry.id,{eligible,range:shiftKey,toggle:!shiftKey||ctrlKey||metaKey,
      anchor:shiftKey?(page.entries.some(row=>row.id===anchor)?anchor:entry.id):anchor});
    this.cancelSelection=new Set(next.identities);this.cancelAnchor=next.anchor;
    return this.finishCancellationSelection();
  }
  finishCancellationSelection(){
    if(this.cancelSelection.size<=1)this.selectedId=this.cancelSelection.values().next().value??null;
    this.syncCancelSelection();
    if(this.cancelSelection.size!==1)return;
    const row=[...this.q('[data-rows]').children].find(row=>row.dataset.identity===this.selectedId);
    if(row&&!row.querySelector('.schedule-inline-preview')){
      const entry=this.page.entries.find(entry=>entry.id===this.selectedId);
      if(entry)return this.readEntryPreview(entry,row,row.querySelector('.schedule-select'));
    }
  }
  syncCancelSelection(){
    if(!this.bulkCancel)return;
    const multiple=this.cancelSelection.size>1;
    this.bulkCancel.hidden=!multiple;this.bulkCancel.disabled=this.working||Boolean(this.client.pending);
    for(const row of this.q('[data-rows]').querySelectorAll('.schedule-row')){
      const choice=row.querySelector('.schedule-select');
      const selected=this.cancelSelection.size?this.cancelSelection.has(row.dataset.identity):row.dataset.identity===this.selectedId;
      choice.setAttribute('aria-selected',String(selected));
      row.querySelector('.schedule-actions').hidden=multiple;
      const preview=row.querySelector('.schedule-inline-preview');
      if(preview){preview.hidden=multiple||!selected;choice.setAttribute('aria-expanded',String(!preview.hidden));}
    }
  }
  cancelEntries(entries){
    const page=this.page;
    if(this.working||this.client.pending||!page||!entries.length||entries.some(entry=>!page.entries.includes(entry)||!canCancelSchedule(page,entry)))return;
    const change=entries.length===1?this.scope('delete',{id:entries[0].id,confirm:true,...(page.connected?{confirmed:true}:{})})
      :this.scope('delete_selected',{entries:entries.map(({id,revision})=>({id,revision})),confirm:true,confirmed:true});
    return this.run(()=>this.client.change(change));
  }
  scope(op,extra={}){if(this.client.pending)throw fail('schedule_action_pending');require(this.page?.state==='ready');return Object.freeze({op,store_id:this.page.store_id,generation:this.page.generation,request_id:scheduleId(),...extra});}
  selectCapturedSchedule(identity){
    if(this.working||this.readFailed||this.client.pending)return;
    const entry=this.page?.entries.find(row=>row.id===identity);
    const row=entry&&[...this.q('[data-rows]').children].find(candidate=>candidate.dataset.identity===identity);
    const choice=row?.querySelector('.schedule-select');
    if(!choice)return;
    choice.focus();
    return this.selectEntry(entry,row,choice);
  }
  selectEntry(entry,row,choice){
    if(this.working)return;this.selectedId=entry.id;this.cancelAnchor=entry.id;this.cancelSelection?.clear();this.syncCancelSelection();
    for(const button of this.dialog.querySelectorAll('.schedule-select')){const selected=button===choice;button.setAttribute('aria-selected',String(selected));button.tabIndex=selected?0:-1;}
    choice.focus({preventScroll:true});
    if(entry.redacted){this.clearEntryPreviews();return;}
    return this.readEntryPreview(entry,row,choice);
  }
  clearEntryPreviews(){
    for(const preview of this.dialog.querySelectorAll('.schedule-inline-preview'))preview.remove();
    for(const button of this.dialog.querySelectorAll('.schedule-select'))button.setAttribute('aria-expanded','false');
  }
  async readEntryPreview(entry,row,choice){
    const scope=this.page;
    const current=recordReadCurrent(this,this.dialog,()=>this.page===scope&&this.selectedId===entry.id&&this.cancelSelection.size<=1&&row.isConnected);
    // Selection remains responsive during the read. Only the current sole
    // owner may paint, and a replacement waits for the existing read to drain.
    if(this.previewWork)await this.previewWork;
    if(this.working||!current())return;
    this.clearEntryPreviews();
    if(entry.redacted)return;
    const work=this.run(async()=>{
      const record=await this.client.request({op:'get',store_id:scope.store_id,generation:scope.generation,id:entry.id});
      if(!current())return;
      const preview=document.createElement('div');preview.className='board schedule-inline-preview';preview.id='schedule-preview-'+entry.id;preview.setAttribute('role','img');
      this.paintContent(preview,record.message,'Scheduled board preview');
      if(record.message.kind==='rotation'){
        preview.classList.add('rotation-preview-attribution');
        appendAuthorPreview(preview,entry);
      }else appendAuthorPreview(preview,entry,{date:entry.local+'Z',dateTimeZone:'UTC'});
      row.append(preview);choice.setAttribute('aria-expanded','true');
    },true);
    this.previewWork=work;
    try{await work;}
    finally{if(this.previewWork===work)this.previewWork=null;}
  }
  key(event,entry,index){
    const modifier=event.ctrlKey||event.metaKey||event.shiftKey;
    if(event.target!==event.currentTarget&&event.target.closest?.('.schedule-row')!==event.currentTarget||event.defaultPrevented||event.isComposing||event.altKey||(this.working&&!(this.previewWork&&modifier))||event.target.matches?.('input,textarea,select')||event.target.closest?.('[contenteditable]:not([contenteditable="false"])'))return;
    if(this.page.connected&&recordSelectAllKey(event)){
      event.preventDefault();event.stopPropagation?.();if(this.client.pending)return;
      this.cancelSelection=new Set(this.page.entries.filter(row=>canCancelSchedule(this.page,row)).map(row=>row.id));this.cancelAnchor=entry.id;return this.finishCancellationSelection();
    }
    if((event.ctrlKey||event.metaKey)&&event.key===' '){event.preventDefault();return this.toggleCancellation(entry);}
    if(event.key==='Delete'){
      if(event.repeat||event.ctrlKey||event.metaKey||event.shiftKey||this.client.pending||!canCancelSchedule(this.page,entry))return;
      event.preventDefault();this.selectedId=entry.id;
      if(this.cancelSelection?.size>1&&this.cancelSelection.has(entry.id))return this.ask('delete_selected');
      return this.ask('delete',entry);
    }
    const host=this.q('[data-rows]'),next=recordNavigationIndex(event.key,index,this.page.entries.length,recordPageSize(host,host.children[index]));
    if(next===null)return;event.preventDefault();const row=host.children[next],choice=row.querySelector('.schedule-select');
    for(const button of this.dialog.querySelectorAll('.schedule-select'))button.tabIndex=button===choice?0:-1;
    choice.focus({preventScroll:true});revealLibraryRecord(host,choice);
    if(this.page.connected&&event.shiftKey)this.toggleCancellation(this.page.entries[next],event);else if(!event.ctrlKey&&!event.metaKey)this.selectEntry(this.page.entries[next],row,choice);
  }
  async createInline(){
    const workspace=this.workspace;
    if(!this.scheduledMode||this.working||this.client.pending||!workspace.session.canSend)return;
    const local=this.inlineTiming.querySelector('[data-local]'),repeat=this.inlineTiming.querySelector('[data-repeat]');
    if(!local.reportValidity())return;
    const epoch=this.epoch,connection=workspace._hass?.connection,generation=this.client.generation;
    const target=workspace.entryId;
    const portable=()=>workspace.capabilities?.boards.find(board=>board.entry_id===target)?.shared_board??null;
    const connectedTarget=portable();
    const current=()=>epoch===this.epoch&&connection===workspace._hass?.connection
      &&generation===this.client.generation&&workspace.isConnected;
    this.working=true;
    workspace.error.textContent='';
    workspace.update();
    try{
      const message={version:1,rows:6,columns:22,bits:Array.from({length:6},(_,row)=>workspace.draft.cells.slice(row*22,(row+1)*22))};
      const definition={target_id:target,message,options:workspace.readTransition(),local:local.value,repeat:repeat.value};
      const valid=()=>require(current()&&this.scheduledMode&&workspace.entryId===target
        &&portable()===connectedTarget&&local.value===definition.local&&repeat.value===definition.repeat&&!this.client.pending);
      const updated=await this.createCapturedInline(definition,valid,connectedTarget);
      if(updated&&current()){
        if(this.dialog.open)this.adopt(updated);
        await savedFeedback(workspace.send);
      }
    }catch(error){
      if(current())workspace.error.textContent=this.client.pending
        ?'The schedule outcome is unresolved. Open Schedule / History to check the original action.'
        :ERRORS[error.code]||error.message;
    }finally{
      this.working=false;
      workspace.update();
    }
  }
  async createCapturedInline(definition,valid,connectedTarget=definition.target_id){
    valid();const page=await this.client.list();valid();
    if(page.state!=='ready')throw fail('schedules_unavailable');
    let confirmed=false;
    if(page.connected){
      if(!page.targets.some(board=>board.id===connectedTarget))throw fail('target_unavailable');
      if(definition.target_id!==connectedTarget)definition={...definition,target_id:connectedTarget};
      const quiet=new SharedQuietHoursClient(()=>this.workspace._hass);
      confirmed=await reviewScheduleQuietHours(quiet,definition,{valid,review:frozen=>this.reviewQuietSchedule(frozen,page)});
      if(confirmed===null)return null;
      valid();
    }
    return this.client.change({op:'create',store_id:page.store_id,generation:page.generation,request_id:scheduleId(),
      id:scheduleId(),definition,...(page.connected?{confirmed}:{})});
  }
  async createRotationInline(definition,check,feedback){
    const workspace=this.workspace;
    if(this.working||this.client.pending)throw fail('schedules_unavailable');
    const epoch=this.epoch,connection=workspace._hass?.connection,generation=this.client.generation;
    const valid=()=>{check();require(epoch===this.epoch&&connection===workspace._hass?.connection
      &&generation===this.client.generation&&workspace.isConnected&&!this.client.pending);};
    valid();this.working=true;workspace.update();
    try{
      const updated=await this.createCapturedInline(definition,valid);
      if(updated){valid();if(this.dialog.open)this.adopt(updated);await savedFeedback(feedback);}
    }finally{this.working=false;workspace.update();}
  }
  editEntry(entry){const scope=this.page,epoch=this.epoch;if(this.edit.open||!scope||!canEditSchedule(scope,entry)||this.client.pending)return;return this.run(async()=>{
    if(entry.can_retime===true){
      if(this.dialog.open)this.beginEdit({id:entry.id,timingOnly:true,definition:{target_id:entry.target_id,local:entry.local,repeat:entry.repeat}});
      return;
    }
    const record=await this.client.request({op:'get',store_id:scope.store_id,generation:scope.generation,id:entry.id});if(entry.state==='claimed'||epoch!==this.epoch||this.page!==scope||!this.dialog.open)return;this.beginEdit({id:entry.id,definition:{target_id:record.target_id,message:record.message,options:record.options,local:record.local,repeat:record.repeat}});
  });}
  beginEdit(capture){
    if(this.edit.open)return;
    const title=capture.timingOnly?'Edit schedule timing and target':EDIT_SCHEDULE;
    this.edit.setAttribute('aria-label',title);
    this.capturedPreview.hidden=Boolean(capture.timingOnly);
    if(capture.timingOnly)this.capturedPreview.replaceChildren();
    const renderCapture=target=>{if(capture.timingOnly)return;this.capturedPreview.dataset.specialBit=this.workspace.capabilities.boards.find(board=>board.entry_id===target)?.special_bit||'Heart';this.paintContent(this.capturedPreview,capture.definition.message,capture.definition.message.kind==='rotation'?ROTATION_LABELS.RotationSchedulePreview:'Captured schedule board');};renderCapture(capture.definition.target_id);this.edit.querySelector('[data-target]').onchange=event=>renderCapture(event.target.value);
    this.capture={...capture,scope:this.page,connection:this.workspace._hass.connection,epoch:this.epoch};
    const root=this.edit,target=root.querySelector('[data-target]'),boards=this.workspace.capabilities.boards;
    const choices=this.page.connected?(this.page.targets||[]).map(row=>({
      ...boards.find(board=>board.entry_id===row.id),...row,entry_id:row.id
    })):boards.map(board=>({...board,id:board.entry_id}));
    target.replaceChildren(...choices.map(board=>new Option(board.name,board.id)));
    target.value=capture.definition.target_id;
    this.editBoardPicker?.remove();
    this.editBoardPicker=installBoardTargetPicker(target,this.workspace._hass,{rows:choices,label:UI_LABELS.SharedScheduleTarget});
    root.querySelector('[data-quiet-approval-label]').hidden=true;
    root.querySelector('[data-quiet-approval]').checked=false;
    root.querySelector('[data-local]').value=capture.definition.local;
    this.editCalendar.sync();
    root.querySelector('[data-repeat]').value=capture.definition.repeat;
    root.querySelector('[data-error]').textContent='';
    this.presentEditor();
    this.editCalendar.button.focus();
  }
  presentEditor(){
    const rows=this.q('[data-rows]');
    for(const preview of rows.querySelectorAll('.schedule-inline-preview'))preview.remove();
    for(const choice of rows.querySelectorAll('.schedule-select'))choice.setAttribute('aria-expanded','false');
    rows.inert=true;
    this.edit.show();
  }
  save(){
    const captured=this.capture;if(this.working||!captured||captured.connection!==this.workspace._hass.connection||captured.epoch!==this.epoch||captured.scope!==this.page)return;
    const definition={...captured.definition,target_id:this.edit.querySelector('[data-target]').value,local:this.edit.querySelector('[data-local]').value,repeat:this.edit.querySelector('[data-repeat]').value};
    return this.run(async()=>{
      const valid=()=>{require(captured.connection===this.workspace._hass.connection&&captured.epoch===this.epoch&&captured.scope===this.page&&this.capture===captured&&this.edit.open);};
      let confirmed=false;
      if(this.page.connected){
        const quiet=new SharedQuietHoursClient(()=>this.workspace._hass),row=this.page.entries.find(row=>row.id===captured.id);
        confirmed=await reviewScheduleQuietHours(quiet,definition,{approvedDefinition:row?.quiet_approved?captured.definition:null,valid,review:frozen=>this.reviewQuietSchedule(frozen)});
        if(confirmed===null)return;valid();
        require(definition.target_id===this.edit.querySelector('[data-target]').value&&definition.local===this.edit.querySelector('[data-local]').value&&definition.repeat===this.edit.querySelector('[data-repeat]').value);
      }
      const payload=this.scope(captured.timingOnly?'retime':'edit',{id:captured.id,definition,...(this.page.connected?{confirmed}:{})});
      return this.client.change(payload);
    },false,()=>{
      if(this.capture!==captured||!this.edit.open)return;
      this.edit.close();
      void savedFeedback(this.editAction(captured.id));
    });
  }
  reviewQuietSchedule(definition,page=this.page){
    const dialog=document.createElement('dialog');this.quietApproval=dialog;const title=document.createElement('h2'),help=document.createElement('p'),details=document.createElement('p'),preview=document.createElement('div'),footer=document.createElement('footer'),cancel=document.createElement('button'),approve=document.createElement('button');
    title.textContent=Q.approvalTitle;help.textContent=Q.approvalHelp;details.textContent=[page.targets.find(row=>row.id===definition.target_id)?.name,definition.local,definition.repeat].join(' · ');preview.className='board';preview.hidden=definition.message===undefined;if(!preview.hidden){preview.setAttribute('role','img');this.paintContent(preview,definition.message,'Captured schedule board');}
    cancel.type=approve.type='button';cancel.textContent=Q.cancel;cancel.dataset.close='';approve.textContent=Q.approve;approve.className='primary';footer.append(cancel,approve);dialog.append(title,help,details,preview,footer);this.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
    confirmDialogOnEnter(dialog,approve);
    return new Promise(resolve=>{cancel.onclick=()=>dialog.close();approve.onclick=()=>{dialog.returnValue='approved';dialog.close();};dialog.onclose=()=>{const accepted=dialog.returnValue==='approved';dialog.remove();if(this.quietApproval===dialog)this.quietApproval=null;resolve(accepted);};dialog.showModal();cancel.focus();});
  }

  ask(op,entry=null){
    if(this.working||this.client.pending&&op!=='acknowledge_original')return;const root=this.confirm;
    if(root.open||op==='delete'&&(!this.page?.entries?.includes(entry)||!canCancelSchedule(this.page,entry)))return;
    const entries=op==='delete_selected'?this.page.entries.filter(row=>this.cancelSelection.has(row.id)&&canCancelSchedule(this.page,row)):[];
    if(op==='delete_selected'&&entries.length<2)return;
    this.action={op,entry,revision:entry?.revision,entries,scope:this.page,connection:this.workspace._hass.connection,epoch:this.epoch};
    if(this.cancelReviewList){this.cancelReviewList.hidden=op!=='delete_selected';this.cancelReviewList.replaceChildren(...entries.map(row=>{const item=document.createElement('li'),target=this.page.targets?.find(board=>board.id===row.target_id);item.textContent=[target?.name,friendlyScheduleTime(row.local,undefined,row.zone)].filter(Boolean).join(' · ');return item;}));}
    root.querySelector('[data-title]').textContent=op==='acknowledge_original'?'Acknowledge current schedules?':op==='initialize'?'Enable scheduling?':op==='delete'?UI_LABELS.CancelPublishConfirmationTitle:'Publish this captured board now?';
    root.querySelector('[data-description]').textContent=op==='acknowledge_original'?'Review the current schedule list. Acknowledging clears this browser’s unresolved action. It does not establish whether the earlier action committed, resend it, or restart a local schedule.':op==='initialize'?(this.page?.connected?'Enable shared scheduling only for the reviewed missing or empty ledger. Existing jobs and original receipts will never be reset.':'Create a new private schedule store only if missing. Existing data is not reset.'):op==='delete'?UI_LABELS.CancelSinglePublishConfirmation:'This is a new explicit publication. If an earlier delivery was uncertain, the board may receive a duplicate.';
    root.querySelector('[data-cancel]').textContent=op==='delete'?UI_LABELS.KeepPublish:UI_LABELS.Cancel;
    const submit=root.querySelector('[data-confirm]');submit.classList.remove('delete-button');submit.removeAttribute('aria-label');submit.removeAttribute('title');submit.textContent=op==='delete'?UI_LABELS.CancelPublish:'Confirm';if(op==='delete')cancelPublishButton(submit,UI_LABELS.CancelPublish,{iconOnly:false});
    if(op==='delete_selected'){root.querySelector('[data-title]').textContent=UI_LABELS.CancelPublishConfirmationTitle;root.querySelector('[data-description]').textContent=`Cancel the ${entries.length} selected publishes?`;root.querySelector('[data-cancel]').textContent=UI_LABELS.KeepPublish;submit.textContent=UI_LABELS.CancelPublish;cancelPublishButton(submit,UI_LABELS.CancelPublish,{iconOnly:false});}
    root.querySelector('[data-override-label]').hidden=op!=='publish_now';root.querySelector('[data-override]').checked=false;this.dialog.setAttribute('closedby','none');root.showModal();root.querySelector('[data-cancel]').focus();
  }
  confirmChoice(){
    const action=this.action,override=this.confirm.querySelector('[data-override]').checked;
    this.action=null;this.confirm.close();
    if(!action||action.epoch!==this.epoch||action.scope!==this.page||action.connection!==this.workspace._hass.connection)return;
    if(action.op==='delete')return action.entry.revision===action.revision?this.cancelEntries([action.entry]):undefined;
    if(action.op==='delete_selected')return this.cancelEntries(action.entries);
    return this.run(()=>action.op==='acknowledge_original'?this.client.writer.acknowledge(action.scope)
      :action.op==='initialize'?this.client.request({op:'initialize',confirm:true})
      :this.client.change(this.scope(action.op,{id:action.entry.id,confirm:true,...(this.page.connected?{confirmed:true}:{}),...(action.op==='publish_now'?{revision:action.entry.revision,override_quiet:override}:{})})));
  }
  savePolicy(){if(this.working||this.client.pending||this.page?.state!=='ready')return;const periods=[...this.q('[data-periods]').children].map(row=>({enabled:row.querySelector('[data-enabled]').checked,start:row.querySelector('[data-start]').value,end:row.querySelector('[data-end]').value}));return this.run(async()=>{const page=await this.client.change(this.scope('quiet',{quiet:{enabled:this.q('[data-quiet-enabled]').checked,periods}}));await savedFeedback(this.q('[data-policy-save]'));return page;});}
}
