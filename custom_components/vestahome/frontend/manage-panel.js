import {dialogChrome} from './dialog-chrome.js';
import {UI_LABELS} from './board-labels.js';
import {installRecoveryRefresh} from './recovery-refresh.js';
import {watchRefresh} from './refresh-subscription.js';
import {installTabNavigation} from './tab-theme.js';
import {externalLink} from './external-link.js';
import {ScheduleClient} from './schedule-panel.js';
import {captureBrowserAuthority,sameBrowserAuthority} from './record-read-scope.js';

// Keep all existing nodes under their panel owner so its scoped handlers and
// live regions continue to work; only the bordered content surface is nested.
export function installManageCollection(dialog,footer){
  const collection=document.createElement('div');collection.className='manage-collection';
  for(const child of [...dialog.children])if(child!==footer)collection.append(child);
  dialog.insertBefore(collection,footer);
  return collection;
}

// Bind transfers to the editor that requested Manage, even while an older
// read drains. A background Flagship reconnect cannot retire a Note draft.
function captureEditor(manager,note){
  const {workspace,button:trigger}=manager,draft=workspace?.draft;
  const owner=note??workspace?.session,generation=owner?.generation;
  const target=note?note.physicalTarget?.entry_id:owner?.entryId;
  return Object.freeze({
    product:note?'Note':'Flagship',trigger,draft,values:note?.values??workspace?.values,
    scheduleScope:ScheduleClient.scopeFor(note),physicalNoteEntry:note?target??null:null,
    current:()=>workspace===manager.workspace&&draft===workspace?.draft&&generation===owner?.generation&&(note
      ?note===workspace.notePlayground&&note.canBrowse&&target===note.physicalTarget?.entry_id
      :!workspace?.notePlayground?.active&&owner===workspace?.session&&target===owner?.entryId),
  });
}

// Manage alone opens a modal and returns focus. Tabs own their reads,
// mutations, confirmations and session fences.
export class ManagePanel {
  constructor(workspace,history,scheduled) {
    this.workspace=workspace;this.history=history;this.scheduled=scheduled;
    const tabsLabel=UI_LABELS.ScheduleHeading+' / '+UI_LABELS.History;
    this.dialog=document.createElement('dialog');this.dialog.className='manage-panel';this.dialog.setAttribute('aria-labelledby','manage-title');
    this.dialog.innerHTML=`<h2 id="manage-title"></h2><div class="manage-header"><div class="manage-tabs"><button role="tab" data-manage-tab="scheduled" aria-selected="false">${UI_LABELS.ScheduleHeading}</button><button role="tab" data-manage-tab="history" aria-selected="false">${UI_LABELS.History}</button></div></div><div data-manage-body></div><button data-close>${UI_LABELS.Close}</button>`;
    this.heading=this.dialog.querySelector('#manage-title');
    const calendars=externalLink(UI_LABELS.ViewCalendars,'/calendar');calendars.className='manage-calendar-link';calendars.dataset.viewCalendars='';this.dialog.querySelector('.manage-header').append(calendars);
    const body=this.dialog.querySelector('[data-manage-body]');
    for(const [name,panel] of [['scheduled',scheduled],['history',history]]){
      const description=panel.dialog.querySelector(':scope > p:not([data-status]):not([data-notice])'),footer=panel.dialog.querySelector(':scope > footer'),feedback=panel.dialog.querySelector(':scope > [data-status], :scope > [data-notice]');
      if(description){description.classList.add('sr-only');description.id='manage-description-'+name;panel.dialog.setAttribute('aria-describedby',description.id);}
      if(footer&&feedback)footer.prepend(feedback);
      const refresh=footer?.querySelector('[data-refresh]');if(refresh)footer.insertBefore(refresh,feedback?.nextSibling||footer.firstChild);
      installManageCollection(panel.dialog,footer);
      const tab=this.dialog.querySelector(`[data-manage-tab="${name}"]`);tab.id='manage-tab-'+name;tab.setAttribute('aria-controls','manage-panel-'+name);
      panel.dialog.id='manage-panel-'+name;panel.dialog.setAttribute('role','tabpanel');panel.dialog.setAttribute('aria-labelledby',tab.id);
      panel.manager=this;panel.dialog.dataset.managedPanel=name;body.append(panel.dialog);
      panel.dialog.addEventListener('close',()=>{if(this.dialog.open&&!history.dialog.open&&!scheduled.dialog.open)this.retire();});
    }
    for(const tab of this.dialog.querySelectorAll('[data-manage-tab]')){
      tab.onclick=()=>this.open(tab.dataset.manageTab);
    }
    this.tabNavigation=installTabNavigation(this.dialog.querySelector('.manage-tabs'),'[data-manage-tab]',tab=>tab.dataset.manageTab===this.active,tabsLabel,tab=>this[tab.dataset.manageTab].dialog);
    this.button=workspace.shadowRoot.querySelector('[data-open-manage]');this.button.disabled=false;this.button.onclick=()=>this.open();
    this.dialog.querySelector(':scope > [data-close]').onclick=()=>this.dismiss();
    this.dialog.oncancel=event=>{event.preventDefault();this.dismiss();};
    this.dialog.addEventListener('keydown',event=>this.cancelKey(event));
    this.dialog.onclose=()=>this.finishClose();
    workspace.shadowRoot.append(this.dialog);dialogChrome(this.dialog);
    this.refreshAction=document.createElement('button');this.refreshAction.type='button';this.refreshAction.onclick=()=>this[this.active]?.q('[data-refresh]').click();
    this.refreshFooter=document.createElement('footer');this.refreshFooter.className='manage-recovery-footer';this.dialog.append(this.refreshFooter);
    this.refreshMenu=installRecoveryRefresh(this.refreshAction,this.refreshFooter,{isNeeded:()=>{
      const panel=this[this.active];
      if(!panel)return false;
      if(this.active==='scheduled')return !panel.schedulePending&&panel.readFailed===true;
      return !panel.client.pending&&!panel.scope&&Boolean(panel.q('[data-notice]').textContent);
    }});
    // The tab owns its retry command. Only the manager presents it and restores focus.
    for(const panel of [history,scheduled])panel.q('[data-refresh]').hidden=true;
  }
  syncRefresh(){const panel=this[this.active];if(this.refreshAction)this.refreshAction.disabled=!panel||panel.working||panel.q('[data-refresh]').disabled;this.refreshMenu?.sync();if(this.refreshFooter)this.refreshFooter.hidden=this.refreshAction.hidden;}
  refreshFocus(){return !this.refreshAction.hidden?this.refreshAction:this.dialog.querySelector(`[data-manage-tab="${this.active}"]`);}
  watchHistory(){
    if(this.active!=='history'||!this.dialog.open||!this.workspace||this.workspace.isConnected===false){this.stopHistoryWatch();return;}
    if(this.historyWatch){this.historyWatch.resume();this.historyWatch.poke();return;}
    this.historyWatch=watchRefresh(this.workspace,{scope:['history','note_history'],
      blocked:()=>!this.dialog.open||this.active!=='history'||this.history.working||this.history.hover?.busy||this.history.client?.busy||this.history.confirm?.open||!!this.history.client?.pending,
      read:()=>this.history.scope?this.history.observe():this.history.refresh(false,{background:true}),closed:()=>{this.history.epoch++;this.history.client.retire();this.history.confirm.close();this.history.readFailed();this.history.controls();}});
  }
  stopHistoryWatch(){this.historyWatch?.stop();this.historyWatch=null;}
  finishClose(){
    if(this.dialog.open)return;
    const target=this.history.closeFocus()??this.button;
    if(this.workspace.isConnected&&target?.isConnected!==false)target?.focus();
  }
  retire(){
    this.openRequest=(this.openRequest||0)+1;
    this.stopHistoryWatch();
    // Native close events are queued. Invalidate readback immediately so a
    // late result cannot repaint the old editor or reopen a review.
    for(const panel of [this.history,this.scheduled])if(panel.dialog.open)panel.dialog.close();
    this.endEditor();
    if(this.dialog.open)this.dialog.close();
  }
  // One editor owns both tabs until dismissal. Only the typed frame adapter
  // and the schedule authority depend on the selected product.
  beginEditor(note,editor=captureEditor(this,note)) {
    this.history.loaded=false;this.history.rotationDestination=null;
    this.history.editor=editor;
    this.scheduled.noteMode=note?this.button:null;
    this.scheduled.physicalNoteScheduleEntry=editor.physicalNoteEntry;
    this.scheduled.noteScheduleScope=editor.scheduleScope;
  }
  endEditor() {
    this.history.editor=null;
    this.scheduled.noteMode=null;
    this.scheduled.physicalNoteScheduleEntry=null;
    this.scheduled.noteScheduleScope=null;
  }
  cancelKey(event){if(event.key!=='Escape'||event.defaultPrevented||event.isComposing)return false;event.preventDefault();event.stopPropagation();if(!event.repeat)this.dismiss();return true;}
  dismiss(){
    const owner=this[this.active];
    const inner=owner?.confirm?.open?owner.confirm:owner?.edit?.open?owner.edit:null;
    if(inner)inner.querySelector('[data-cancel]').click();
    else this.retire();
  }
  async openCapturedSchedule(identity,current){
    const hass=this.workspace?._hass;
    await this.open('scheduled');
    if(current()&&sameBrowserAuthority(hass,this.workspace?._hass)&&this.active==='scheduled'&&this.scheduled.dialog.open)
      await this.scheduled.selectCapturedSchedule(identity);
  }
  async open(view) {
    const note=this.workspace?.notePlayground?.active?this.workspace.notePlayground:null;
    if(view!==undefined&&!['history','scheduled'].includes(view)||this.dialog.open
      &&(this.history.working||this.scheduled.working||this.active===view&&this[view].dialog.open))return;
    const request=this.openRequest=(this.openRequest||0)+1,current=captureBrowserAuthority(this.workspace?._hass);
    const editor=this.dialog.open?this.history.editor:captureEditor(this,note);
    if(!this.dialog.open){
      await Promise.all([this.history.workDrain,this.scheduled.workDrain]);
      if(request!==this.openRequest||this.workspace?.isConnected===false||!current(this.workspace?._hass)||!editor.current())return;
    }
    if(this.history.working||this.scheduled.working)return;
    // A draining write can leave a new original. Resolve the initial tab only
    // after that drain, for the same editor and user that requested Manage.
    if(view===undefined)view=ScheduleClient.pendingFor(this.scheduled.client,editor.scheduleScope)?'scheduled':'history';
    if(this.dialog.open&&this.active===view&&this[view].dialog.open)return;
    const tabTitle=view==='history'?UI_LABELS.History:UI_LABELS.ScheduleHeading;
    this.heading.textContent=`${UI_LABELS.HomeAssistantApplicationName} ${tabTitle}`;
    if(!this.dialog.open){this.beginEditor(note,editor);this.dialog.showModal();}
    if(view!=='history')this.stopHistoryWatch();
    this.active=view;
    const tabs=[...this.dialog.querySelectorAll('[data-manage-tab]')];
    for(const tab of tabs){tab.setAttribute('aria-selected',String(tab.dataset.manageTab===view));tab.tabIndex=tab.dataset.manageTab===view?0:-1;tab.setAttribute('aria-disabled','true');}
    for(const name of ['history','scheduled'])if(name!==view&&this[name].dialog.open)this[name].dialog.close();
    const panel=this[view];
    try{
      panel.epoch++;
      panel.dialog.show();
      await panel.refresh();
      if(request===this.openRequest&&view==='history'&&this.dialog.open&&panel.dialog.open&&current(this.workspace?._hass))
        panel.focusInitial();
    }
    finally{if(request===this.openRequest){for(const tab of tabs)tab.setAttribute('aria-disabled','false');this.tabNavigation?.sync();this.syncRefresh();this.watchHistory();}}
  }
}
