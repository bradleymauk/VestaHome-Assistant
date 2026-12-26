import {SharedQuietHoursClient,quietPolicy,QUIET_TEXT as T} from './shared-quiet-hours-client.js';
import {savedFeedback} from './dialog-chrome.js';
import {boardFeedback} from './board-feedback.js';
import {UI_LABELS} from './board-labels.js';
import {quietTimePicker} from './quiet-time-picker.js';
import {waitForLibraryStartup} from './library-startup-read.js';
import {captureBrowserAuthority} from './record-read-scope.js';
const element=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
const button=(text,action)=>{const node=element('button',text);node.type='button';node.onclick=action;return node;};
const time=minute=>`${String(Math.floor(minute/60)).padStart(2,'0')}:${String(minute%60).padStart(2,'0')}`;
const minutes=value=>/^([01]\d|2[0-3]):[0-5]\d$/.test(value)?Number(value.slice(0,2))*60+Number(value.slice(3)):NaN;
const dayName=day=>new Intl.DateTimeFormat(undefined,{weekday:'long',timeZone:'UTC'}).format(new Date(Date.UTC(2023,0,1+day)));
// The native Schedule owns Monday-first periods until pairing activates shared
// settings. Keep the editor Sunday-indexed like the shared policy on both paths.
class NativeQuietHoursClient{
  constructor(workspace,active){
    this.schedule=workspace.schedulePanel.client;
    this.zone=workspace.hass.config?.time_zone;
    const authority=captureBrowserAuthority(workspace.hass);
    this.active=()=>active()&&authority(workspace.hass)&&workspace.hass.user?.is_admin===true
      &&workspace.hass.config?.time_zone===this.zone&&workspace.hass.connection?.connected!==false;
  }
  close(){this.current=null;this.active=()=>false;}
  get pending(){const original=this.schedule.pending;return original?.op==='quiet'?original:null;}
  get canEdit(){return Boolean(this.current&&this.active()&&!this.schedule.connected&&(!this.schedule.pending||this.pending));}
  adopt(page){
    if(!this.active()||this.schedule.connected||page.connected||page.collection||page.note)throw Error(T.session);
    if(page.state==='uninitialized')throw Error(T.initialize);
    if(page.originalMissing)throw Error(T.missing);
    const {store_id,generation,quiet}=page;
    const days=Array.from({length:7},(_,day)=>{
      const period=quiet.periods[(day+6)%7];
      return {day,enabled:period.enabled,start_minute:minutes(period.start),end_minute:minutes(period.end)};
    });
    this.current={state:'ready',store_id,generation,quiet,quiet_hours:quietPolicy({enabled:quiet.enabled,time_zone:this.zone,days})};
  }
  async refresh(){
    if(!this.active())throw Error(T.admin);
    if(this.schedule.pending&&!this.pending)throw Error(T.schedulePending);
    this.adopt(await this.schedule.list({current:this.active}));
  }
  async save(proposed){
    const page=this.current;
    if(!this.canEdit||this.pending||!await this.schedule.verifyScheduleDisplay(page,this.active)
      ||!this.canEdit||this.pending||this.current!==page)throw Error(T.session);
    const periods=Array.from({length:7},(_,index)=>{
      const day=proposed.days[(index+1)%7];
      return {enabled:day.enabled,start:time(day.start_minute),end:time(day.end_minute)};
    });
    this.adopt(await this.schedule.saveNativePolicy(page,{enabled:proposed.enabled,periods},this.active));
  }
  async original(){
    if(!this.active()||!this.pending||this.schedule.connected)throw Error(T.session);
    this.adopt(await this.schedule.reconcile({current:this.active}));
  }
}

export class SharedQuietHoursPanel{
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.shared=new SharedQuietHoursClient(()=>this.workspace.hass);this.client=this.shared;this.epoch=0;this.busy=false;
    this.host=settings.q('[data-shared-quiet]');this.form=element('form');this.form.className='shared-quiet-hours';this.body=element('div');this.body.className='shared-quiet-body';this.feedback=element('p');this.feedback.dataset.quietFeedback='';boardFeedback(this.feedback);
    this.refreshButton=button(T.refresh,()=>this.open());this.originalButton=button(T.original,()=>this.run(()=>this.client.original(),T.saved));this.saveButton=button(T.save,()=>this.save());
    this.refreshButton.dataset.refresh='';this.saveButton.className='primary';const footer=element('footer');footer.append(this.refreshButton,this.originalButton,this.saveButton);this.form.append(this.body,this.feedback,footer);this.host.append(this.form);this.body.oninput=()=>{boardFeedback(this.feedback,this.valid()?'':T.invalid,'error');this.lock();};this.form.onsubmit=event=>{event.preventDefault();this.save();};this.draw();
  }
  active(epoch){return this.epoch===epoch&&this.settings.dialog.open&&this.settings.pageName==='scheduling'&&this.workspace.isConnected;}
  dirty(){const current=this.client.current?.quiet_hours;return Boolean(current&&this.enabled&&(this.enabled.checked!==current.enabled||this.rows.some(row=>{const day=current.days.find(day=>day.day===row.index);return !day||row.check.checked!==day.enabled||minutes(row.start.value)!==day.start_minute||minutes(row.end.value)!==day.end_minute;})));}
  proposal(){return quietPolicy({...this.client.current.quiet_hours,enabled:this.enabled.checked,days:this.rows.map(row=>({day:row.index,enabled:row.check.checked,start_minute:minutes(row.start.value),end_minute:minutes(row.end.value)})).sort((a,b)=>a.day-b.day)});}
  valid(){try{this.proposal();return true;}catch{return false;}}
  open(){
    if(this.busy)return;
    if(this.dirty()){boardFeedback(this.feedback,UI_LABELS.RefreshNeedsSavedDraft);this.lock();return;}
    const epoch=this.epoch,hass=this.workspace.hass,authority=captureBrowserAuthority(hass);
    this.startupRead?.abort();this.startupRead=new AbortController();const signal=this.startupRead.signal;
    const active=()=>!signal.aborted&&this.active(epoch)&&authority(this.workspace.hass);
    return this.run(async()=>{
      this.client.close();
      const status=await waitForLibraryStartup(hass,active,signal);
      if(!active())return;
      // Only explicit native ownership admits a Schedule read. A shared read
      // failure must never grant native editing or replace a pending receipt.
      this.client=!this.shared.pending&&(status.shared_execution??status.connected)===false
        ?new NativeQuietHoursClient(this.workspace,active):this.shared;
      await this.client.refresh();
    });
  }
  close(){this.startupRead?.abort();this.startupRead=null;this.epoch++;this.busy=false;this.client.close();boardFeedback(this.feedback);this.draw();}
  async run(action,success){
    if(this.busy)return;const epoch=this.epoch;this.busy=true;boardFeedback(this.feedback);this.lock();
    try{await this.settings.boards?.readWork;if(!this.active(epoch))return;await action();if(this.active(epoch)){this.draw();if(success)savedFeedback(this.saveButton);}}
    catch(error){if(this.active(epoch)){this.draw();boardFeedback(this.feedback,[T.missing,T.session,T.admin,T.initialize,T.schedulePending].includes(error.message)?error.message:this.client.pending?T.pending:T.unavailable,'error');}}
    finally{if(this.active(epoch)){this.busy=false;this.lock();}}
  }
  lock(){const edit=!this.busy&&this.client.canEdit&&Boolean(this.client.current)&&!this.client.pending;for(const input of this.body.querySelectorAll('input')){input.disabled=!edit;input.syncQuietTimePicker?.();}this.form.setAttribute('aria-busy',String(this.busy));this.saveButton.disabled=!edit||!this.dirty()||!this.valid();this.refreshButton.disabled=this.busy||this.dirty();this.refreshButton.title=this.dirty()?UI_LABELS.RefreshNeedsSavedDraft:UI_LABELS.DiagnosticsRefresh;this.originalButton.disabled=this.busy;this.originalButton.hidden=!this.client.pending;this.readRetry?.sync();}
  draw(){
    for(const row of this.rows||[]){row.start.disposeQuietTimePicker?.();row.end.disposeQuietTimePicker?.();}
    const intro=element('div');intro.className='shared-quiet-intro';intro.append(element('p',T.help));this.body.replaceChildren(intro);const current=this.client.current;this.rows=[];this.enabled=null;
    if(!current){this.lock();return;}
    if(!this.client.canEdit)intro.append(element('p',T.readOnly));
    this.enabled=element('input');this.enabled.type='checkbox';this.enabled.checked=current.quiet_hours.enabled;const enabled=element('label');enabled.className='shared-quiet-enabled';enabled.append(this.enabled,document.createTextNode(T.enabled));intro.append(enabled);
    const week=element('div'),table=element('table'),head=element('thead'),header=element('tr'),days=element('tbody');week.className='shared-quiet-week';week.setAttribute('role','region');week.setAttribute('aria-label',T.title);week.tabIndex=-1;table.setAttribute('aria-label',T.title);
    for(const text of ['',T.start,T.end]){const cell=element('th',text);cell.scope='col';header.append(cell);}head.append(header);table.append(head,days);week.append(table);this.body.append(week);
    for(const index of [1,2,3,4,5,6,0]){
      const value=current.quiet_hours.days[index],row=element('tr');row.className='shared-quiet-row';const label=element('label'),check=element('input'),day=element('th');day.scope='row';check.type='checkbox';check.checked=value.enabled;label.append(check,document.createTextNode(dayName(index)));day.append(label);row.append(day);
      const start=element('input'),end=element('input');start.type=end.type='time';start.required=end.required=true;start.step=end.step='60';start.value=time(value.start_minute);end.value=time(value.end_minute);
      for(const [text,input]of [[T.start,start],[T.end,end]]){const cell=element('td');input.setAttribute('aria-label',`${dayName(index)} ${text}`);cell.append(quietTimePicker(input,()=>this.workspace.hass?.locale||{}));row.append(cell);}days.append(row);this.rows.push({index,check,start,end});
    }this.lock();
  }
  async save(){
    if(this.busy||this.client.pending||!this.client.canEdit||!this.client.current)return;
    const current=this.client.current,epoch=this.epoch;let proposed;
    try{proposed=this.proposal();}
    catch{boardFeedback(this.feedback,T.invalid,'error');return;}
    if(!this.dirty())return;
    return this.run(async()=>{if(!this.active(epoch)||this.client.current!==current)throw Error(T.session);await this.client.save(proposed);},T.saved);
  }
}
