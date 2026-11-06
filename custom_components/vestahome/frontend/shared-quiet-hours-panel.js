import {SharedQuietHoursClient,quietPolicy,QUIET_TEXT as T} from './shared-quiet-hours-client.js';
import {dialogChrome,savedFeedback} from './dialog-chrome.js';
import {boardFeedback} from './board-feedback.js';
import {UI_LABELS} from './board-labels.js';
const element=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
const button=(text,action)=>{const node=element('button',text);node.type='button';node.onclick=action;return node;};
const time=minute=>`${String(Math.floor(minute/60)).padStart(2,'0')}:${String(minute%60).padStart(2,'0')}`;
const minutes=value=>/^([01]\d|2[0-3]):[0-5]\d$/.test(value)?Number(value.slice(0,2))*60+Number(value.slice(3)):NaN;
const dayName=day=>new Intl.DateTimeFormat(undefined,{weekday:'long',timeZone:'UTC'}).format(new Date(Date.UTC(2023,0,1+day)));
export class SharedQuietHoursPanel{
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.client=new SharedQuietHoursClient(()=>this.workspace.hass);this.epoch=0;this.busy=false;
    this.host=settings.q('[data-shared-quiet]');this.form=element('form');this.form.className='shared-quiet-hours';this.body=element('div');this.body.className='shared-quiet-body';this.feedback=element('p');this.feedback.dataset.quietFeedback='';boardFeedback(this.feedback);
    this.refreshButton=button(T.refresh,()=>this.open());this.originalButton=button(T.original,()=>this.run(()=>this.client.original(),T.saved));this.saveButton=button(T.save,()=>this.review());
    this.refreshButton.dataset.refresh='';this.saveButton.className='primary';const footer=element('footer');footer.append(this.refreshButton,this.originalButton,this.saveButton);this.form.append(this.body,this.feedback,footer);this.host.append(this.form);this.body.oninput=()=>{boardFeedback(this.feedback,this.valid()?'':T.invalid,'error');this.lock();};this.form.onsubmit=event=>{event.preventDefault();this.review();};this.draw();
  }
  active(epoch){return this.epoch===epoch&&this.settings.dialog.open&&this.settings.pageName==='scheduling'&&this.workspace.isConnected;}
  dirty(){const current=this.client.current?.quiet_hours;return Boolean(current&&this.enabled&&(this.enabled.checked!==current.enabled||this.rows.some(row=>{const day=current.days.find(day=>day.day===row.index);return !day||row.check.checked!==day.enabled||minutes(row.start.value)!==day.start_minute||minutes(row.end.value)!==day.end_minute;})));}
  proposal(){return quietPolicy({...this.client.current.quiet_hours,enabled:this.enabled.checked,days:this.rows.map(row=>({day:row.index,enabled:row.check.checked,start_minute:minutes(row.start.value),end_minute:minutes(row.end.value)})).sort((a,b)=>a.day-b.day)});}
  valid(){try{this.proposal();return true;}catch{return false;}}
  open(){if(this.dirty()){boardFeedback(this.feedback,UI_LABELS.RefreshNeedsSavedDraft);this.lock();return;}return this.run(()=>this.client.refresh());}
  close(){this.epoch++;this.busy=false;this.client.close();this.confirmation?.close();this.confirmation?.remove();this.confirmation=null;boardFeedback(this.feedback);this.draw();}
  async run(action,success){
    if(this.busy)return;const epoch=this.epoch;this.busy=true;boardFeedback(this.feedback);this.lock();
    try{await this.settings.boards?.readWork;if(!this.active(epoch))return;await action();if(this.active(epoch)){this.draw();if(success)savedFeedback(this.saveButton);}}
    catch(error){if(this.active(epoch)){this.draw();boardFeedback(this.feedback,this.client.pending?T.pending:[T.missing,T.session].includes(error.message)?error.message:T.unavailable,'error');}}
    finally{if(this.active(epoch)){this.busy=false;this.lock();}}
  }
  lock(){const edit=!this.busy&&this.client.canEdit&&Boolean(this.client.current)&&!this.client.pending;for(const input of this.body.querySelectorAll('input'))input.disabled=!edit;this.form.setAttribute('aria-busy',String(this.busy));this.saveButton.disabled=!edit||!this.dirty()||!this.valid();this.refreshButton.disabled=this.busy||this.dirty();this.refreshButton.title=this.dirty()?UI_LABELS.RefreshNeedsSavedDraft:UI_LABELS.DiagnosticsRefresh;this.originalButton.disabled=this.busy;this.originalButton.hidden=!this.client.pending;this.readRetry?.sync();}
  draw(){
    const intro=element('div');intro.className='shared-quiet-intro';intro.append(element('p',T.help));this.body.replaceChildren(intro);const current=this.client.current;this.rows=[];this.enabled=null;
    if(!current){this.lock();return;}
    const zone=element('p',`${T.zone}: ${current.quiet_hours.time_zone}`);zone.className='shared-quiet-zone';intro.append(zone);if(!this.client.canEdit)intro.append(element('p',T.readOnly));
    this.enabled=element('input');this.enabled.type='checkbox';this.enabled.checked=current.quiet_hours.enabled;const enabled=element('label');enabled.className='shared-quiet-enabled';enabled.append(this.enabled,document.createTextNode(T.enabled));intro.append(enabled);
    const week=element('div'),table=element('table'),head=element('thead'),header=element('tr'),days=element('tbody');week.className='shared-quiet-week';week.setAttribute('role','region');week.setAttribute('aria-label',T.title);week.tabIndex=0;table.setAttribute('aria-label',T.title);
    for(const text of ['',T.start,T.end]){const cell=element('th',text);cell.scope='col';header.append(cell);}head.append(header);table.append(head,days);week.append(table);this.body.append(week);
    for(const index of [1,2,3,4,5,6,0]){
      const value=current.quiet_hours.days[index],row=element('tr');row.className='shared-quiet-row';const label=element('label'),check=element('input'),day=element('th');day.scope='row';check.type='checkbox';check.checked=value.enabled;label.append(check,document.createTextNode(dayName(index)));day.append(label);row.append(day);
      const start=element('input'),end=element('input');start.type=end.type='time';start.required=end.required=true;start.step=end.step='60';start.value=time(value.start_minute);end.value=time(value.end_minute);
      for(const [text,input]of [[T.start,start],[T.end,end]]){const cell=element('td');input.setAttribute('aria-label',`${dayName(index)} ${text}`);cell.append(input);row.append(cell);}days.append(row);this.rows.push({index,check,start,end});
    }this.lock();
  }
  async review(){
    if(this.busy||this.confirmation?.open||this.client.pending||!this.client.canEdit||!this.client.current)return;
    const current=this.client.current,epoch=this.epoch;let proposed;
    try{proposed=this.proposal();}
    catch{boardFeedback(this.feedback,T.invalid,'error');return;}
    if(!this.dirty())return;
    const dialog=this.confirmation=element('dialog'),values=element('dl'),footer=element('footer');dialog.className='quiet-hours-review';values.className='settings-details';dialog.append(element('h2',T.review),element('p',T.reviewHelp));
    values.append(element('dt',T.zone),element('dd',proposed.time_zone),element('dt',T.enabled),element('dd',proposed.enabled?T.on:T.off));
    for(const index of [1,2,3,4,5,6,0]){const day=proposed.days[index];values.append(element('dt',dayName(index)),element('dd',day.enabled?`${time(day.start_minute)} – ${time(day.end_minute)}`:T.off));}
    const cancel=button(T.cancel,()=>dialog.close()),confirm=button(T.confirm,async()=>{dialog.close();if(this.active(epoch)&&this.client.current===current)await this.run(()=>this.client.save(proposed),T.saved);});cancel.dataset.close='';confirm.className='primary';footer.append(cancel,confirm);dialog.append(values,footer);this.workspace.shadowRoot.append(dialog);dialogChrome(dialog);dialog.onclose=()=>{dialog.remove();if(this.confirmation===dialog)this.confirmation=null;};dialog.showModal();cancel.focus();
  }
}
