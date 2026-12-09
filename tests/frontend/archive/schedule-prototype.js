// Retired design prototype, retained only as historical test evidence.
// Never imported by product or preview composition roots.
import { validateMessage, TRANSITIONS } from '../../../custom_components/vestahome/frontend/editor.js';
import { UI_LABELS } from '../../../custom_components/vestahome/frontend/shared-labels.js';

const RECURRENCES=['Once','Daily','Weekly'];
const HELP='Demo schedule drafts only. Lost on reload. Nothing will run or be sent.';
function fail(message){throw new Error(message);}
function freeze(value){if(value&&typeof value==='object'){Object.values(value).forEach(freeze);Object.freeze(value);}return value;}
export function scheduleTransitionDetails(options) {
  const choice=TRANSITIONS.find(item=>item.value===(options.strategy||''));
  if(!choice)fail('Unknown transition.');
  if(!choice.value)return [`Transition: ${choice.name}`, 'Device default'];
  return [`Transition: ${choice.name}`, `${UI_LABELS.TransitionStepSizeLabel}: ${options.step_size??1}`, `${UI_LABELS.TransitionIntervalLabel}: ${options.step_interval_ms?options.step_interval_ms+' ms':'Device default'}`];
}
export function schedulerClock(now,zone) {
  const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(now).map(part=>[part.type,part.value]));
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}
export function validateScheduleFields(fields,boards,zone,now=new Date()) {
  const local=fields.local_datetime;
  if(typeof local!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(local)||local.startsWith('0000'))fail('Choose a valid date and time.');
  const parsed=new Date(local+':00Z');
  if(!Number.isFinite(parsed.getTime())||parsed.toISOString().slice(0,16)!==local)fail('Choose a valid date and time.');
  if(local<=schedulerClock(now,zone))fail('Choose a future date and time in the displayed demo zone.');
  if(!RECURRENCES.includes(fields.recurrence))fail('Choose Once, Daily or Weekly.');
  if(!boards.some(board=>board.entry_id===fields.entry_id))fail('That demo target is no longer available.');
  return freeze({local_datetime:local,recurrence:fields.recurrence,entry_id:fields.entry_id,time_zone:zone});
}
export class ScheduleReviewStore {
  constructor(){this.records=new Map();this.sequence=0;}
  list(){return [...this.records.values()].sort((a,b)=>a.local_datetime.localeCompare(b.local_datetime)||a.id.localeCompare(b.id));}
  save(fields,capture,boards,zone,values,now=new Date(),expected=null){
    const validated=validateScheduleFields(fields,boards,zone,now);validateMessage(capture.message,values);
    const prior=expected?this.records.get(expected.id):null;
    if(expected&&(!prior||prior.revision!==expected.revision))fail('The demo draft changed. Close and select it again.');
    if(this.list().some(item=>item.id!==prior?.id&&item.entry_id===validated.entry_id&&item.local_datetime===validated.local_datetime))fail('A demo schedule already uses this target and time.');
    const record=freeze({...validated,id:prior?.id||`demo-schedule-${this.sequence+1}`,revision:(prior?.revision||0)+1,message:structuredClone(prior?.message||capture.message),transition:structuredClone(prior?.transition||capture.transition)});
    this.records.set(record.id,record);if(!prior)this.sequence++;return record;
  }
  remove(id,revision){const item=this.records.get(id);if(!item||item.revision!==revision)fail('The demo draft changed. Select it again.');this.records.delete(id);}
}

export class ReviewSchedulePanel {
  constructor(workspace,renderBoard){
    this.workspace=workspace;this.renderBoard=renderBoard;this.model=new ScheduleReviewStore();
    const root=workspace.shadowRoot;this.trigger=root.querySelector('[data-schedule]');this.now=root.querySelector('[data-now]');
    this.trigger.disabled=false;this.trigger.title='Review a temporary schedule draft; nothing will execute.';this.trigger.setAttribute('aria-pressed','false');root.querySelector('[data-schedule-help]').textContent=HELP;
    this.manage=root.querySelector('[data-open-manage]');this.manage.disabled=false;this.manage.setAttribute('aria-label','Demo schedules (0)');this.manage.title='Temporary schedule drafts only; History and actual execution are not implemented.';this.manage.dataset.manageSchedules='';
    const style=document.createElement('style');style.textContent='.schedule-review{max-height:90vh;overflow:auto}.schedule-review .schedule-fields{display:grid;gap:12px}.schedule-review footer{display:flex;justify-content:end;gap:8px;margin-top:16px}.schedule-review .board{margin:12px 0}.schedule-review .schedule-record{border-top:1px solid var(--divider-color);padding:12px 0}.schedule-review .schedule-record p{margin:4px 0}.schedule-review [data-list]{max-height:55vh;overflow:auto}.schedule-review h3{font-size:14px}';root.append(style);
    this.form=this.dialog('Schedule preview','<div class="schedule-fields"><label>Board<select data-target aria-label="Schedule board"></select></label><label>Date and time<input data-when type="datetime-local" step="60" aria-label="Schedule date and time"></label><label>Repeat<select data-repeat aria-label="Schedule recurrence"><option>Once</option><option>Daily</option><option>Weekly</option></select></label></div><p data-zone class="muted"></p><p class="muted">Time-zone transitions and quiet hours are not evaluated by this UX prototype. HA must validate these before real scheduling.</p><h3>Captured board · preview</h3><div class="board" data-captured></div><p data-transition class="muted"></p><p data-error class="error" role="alert"></p><footer><button data-cancel>Cancel</button><button data-keep class="primary">Keep demo draft</button></footer>');
    this.list=this.dialog('Demo schedules','<div data-list></div><p data-status role="status"></p><footer><button data-close>Close</button></footer>');
    this.confirm=this.dialog('Delete demo schedule?','<p>Remove this temporary draft? Nothing has been scheduled with HA.</p><footer><button data-cancel>Cancel</button><button data-delete>Delete draft</button></footer>');
    this.trigger.onclick=()=>this.open();this.now.onclick=()=>{this.form.close();this.mode(false);};this.manage.onclick=()=>{this.renderList();this.list.showModal();this.list.querySelector('[data-close]').focus();};
    this.form.querySelector('[data-cancel]').onclick=()=>this.form.close();this.form.querySelector('[data-keep]').onclick=()=>this.keep();
    this.form.oninput=()=>this.checkFields();
    this.form.onclose=()=>{if(this.form.open)return;this.capture=null;this.expected=null;this.form.querySelector('[data-captured]').replaceChildren();this.form.querySelector('[data-when]').value='';this.mode(false);if(workspace.isConnected)(this.list.open?this.list.querySelector('[data-close]'):this.trigger).focus();};
    this.list.querySelector('[data-close]').onclick=()=>this.list.close();this.list.onclose=()=>{if(this.list.open)return;this.list.querySelector('[data-list]').replaceChildren();if(workspace.isConnected)this.manage.focus();};
    this.confirm.querySelector('[data-cancel]').onclick=()=>this.confirm.close();this.confirm.querySelector('[data-delete]').onclick=()=>{try{this.model.remove(this.removing.id,this.removing.revision);this.renderList();this.confirm.close();}catch(error){this.list.querySelector('[data-status]').textContent=error.message;this.confirm.close();}};
    this.confirm.onclose=()=>{this.removing=null;if(this.list.open)this.list.querySelector('[data-close]').focus();};
    workspace.addEventListener('vestahome-workspace-detached',()=>{this.confirm.close();this.form.close();this.list.close();this.capture=null;this.expected=null;this.removing=null;this.mode(false);});
  }
  dialog(title,body){const dialog=document.createElement('dialog');dialog.className='schedule-review';dialog.setAttribute('aria-label',title);dialog.innerHTML='<h2></h2><p class="muted"></p>'+body;dialog.querySelector('h2').textContent=title;dialog.querySelector('p').textContent=HELP;this.workspace.shadowRoot.append(dialog);return dialog;}
  mode(scheduled){this.trigger.setAttribute('aria-pressed',String(scheduled));this.now.setAttribute('aria-pressed',String(!scheduled));}
  open(record=null){
    const workspace=this.workspace;workspace.stopPreview();workspace.update();
    try{
      const transition=workspace.readTransition(),zone=record?.time_zone||workspace.hass.config?.time_zone||Intl.DateTimeFormat().resolvedOptions().timeZone;
      this.zone=zone;this.capture=freeze({revision:workspace.draft.revision,entry_id:workspace.entryId,source_transition:JSON.stringify(transition),message:structuredClone(record?.message||workspace.draft.message()),transition:structuredClone(record?.transition||transition)});this.expected=record?{id:record.id,revision:record.revision}:null;
      const target=this.form.querySelector('[data-target]');target.replaceChildren(...workspace.capabilities.boards.map(board=>new Option(board.name,board.entry_id)));target.value=record?.entry_id||workspace.entryId;
      this.form.querySelector('[data-when]').value=record?.local_datetime||schedulerClock(new Date(Date.now()+3600000),zone);this.form.querySelector('[data-repeat]').value=record?.recurrence||'Once';
      this.form.querySelector('[data-zone]').textContent=`Demo scheduler time zone: ${zone} · recurring drafts retain this wall-clock time.`;this.form.querySelector('[data-error]').textContent='';
      const board=this.form.querySelector('[data-captured]');this.renderBoard(board,this.capture.message.bits.flat(),workspace.capabilities.display);board.setAttribute('role','img');board.setAttribute('aria-label','Captured schedule board preview');
      const transitionDetail=this.form.querySelector('[data-transition]');transitionDetail.classList.add('transition-detail');transitionDetail.replaceChildren(...scheduleTransitionDetails(this.capture.transition).map(text=>{const part=document.createElement('span');part.textContent=text;return part;}));
      this.checkFields();this.mode(true);this.form.showModal();this.form.querySelector('[data-when]').focus();
    }catch{this.capture=null;this.workspace.error.textContent='Unable to open the demo schedule. Check transition settings.';this.mode(false);}
  }
  fields(){return {entry_id:this.form.querySelector('[data-target]').value,local_datetime:this.form.querySelector('[data-when]').value,recurrence:this.form.querySelector('[data-repeat]').value};}
  checkFields(){let message='';try{validateScheduleFields(this.fields(),this.workspace.capabilities.boards,this.zone);}catch(error){message=error.message;}this.form.querySelector('[data-error]').textContent=message;this.form.querySelector('[data-keep]').disabled=Boolean(message);}
  keep(){
    try{
      const workspace=this.workspace,capture=this.capture;
      if(!capture||capture.revision!==workspace.draft.revision||capture.entry_id!==workspace.entryId||capture.source_transition!==JSON.stringify(workspace.readTransition()))fail('The source draft or target changed. Cancel and reopen Schedule.');
      this.model.save(this.fields(),capture,workspace.capabilities.boards,this.zone,workspace.values,new Date(),this.expected);
      this.form.close();this.manage.setAttribute('aria-label',`Demo schedules (${this.model.list().length})`);if(this.list.open)this.renderList();
      workspace.copyNotice.textContent='Demo schedule draft retained temporarily. Nothing will execute; reload clears it.';
    }catch(error){this.form.querySelector('[data-error]').textContent=error.message;}
  }
  renderList(){
    this.manage.setAttribute('aria-label',`Demo schedules (${this.model.list().length})`);const list=this.list.querySelector('[data-list]');list.replaceChildren();this.list.querySelector('[data-status]').textContent='';
    for(const record of this.model.list()){
      const row=document.createElement('section');row.className='schedule-record';const title=document.createElement('h3');title.textContent=this.workspace.capabilities.boards.find(board=>board.entry_id===record.entry_id)?.name||'Unavailable demo target';
      const detail=document.createElement('p');detail.textContent=`${record.local_datetime.replace('T',' ')} · ${record.time_zone} · ${record.recurrence}`;
      const status=document.createElement('p');status.className='muted';status.textContent='Draft only · will not run';
      const edit=document.createElement('button');edit.textContent='Edit draft';edit.onclick=()=>this.open(record);
      const remove=document.createElement('button');remove.textContent='Delete draft';remove.onclick=()=>{this.removing={id:record.id,revision:record.revision};this.confirm.showModal();this.confirm.querySelector('[data-cancel]').focus();};row.append(title,detail,status,edit,remove);list.append(row);
    }
    if(!list.children.length)list.textContent='No temporary schedule drafts.';
  }
}
