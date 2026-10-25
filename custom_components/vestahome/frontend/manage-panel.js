import {dialogChrome} from './dialog-chrome.js';
import {UI_LABELS} from './shared-labels.js';

// Keep all existing nodes under their panel owner so its scoped handlers and
// live regions continue to work; only the bordered content surface is nested.
export function installManageCollection(dialog,footer){
  const collection=document.createElement('div');collection.className='manage-collection';
  for(const child of [...dialog.children])if(child!==footer&&!child.matches('h2,.dialog-titlebar'))collection.append(child);
  dialog.insertBefore(collection,footer);
  return collection;
}

// Presentation host only. The existing panels retain their clients, mutations,
// confirmations and close/session fences; no second scheduling/history model.
export class ManagePanel {
  constructor(workspace,history,scheduled) {
    this.workspace=workspace;this.history=history;this.scheduled=scheduled;
    const title=UI_LABELS.HomeAssistantApplicationName+' Schedule';
    this.dialog=document.createElement('dialog');this.dialog.className='manage-panel';this.dialog.setAttribute('aria-label',title);
    this.dialog.innerHTML=`<h2>${title}</h2><div class="manage-tabs" role="tablist" aria-label="${UI_LABELS.ScheduleHeading} / ${UI_LABELS.History}"><button role="tab" data-manage-tab="scheduled" aria-selected="false">${UI_LABELS.ScheduleHeading}</button><button role="tab" data-manage-tab="history" aria-selected="false">${UI_LABELS.History}</button></div><div data-manage-body></div><button data-close>${UI_LABELS.Close}</button>`;
    const body=this.dialog.querySelector('[data-manage-body]');
    for(const [name,panel] of [['scheduled',scheduled],['history',history]]){
      const description=panel.dialog.querySelector(':scope > p:not([data-status]):not([data-notice])'),footer=panel.dialog.querySelector('footer'),feedback=panel.dialog.querySelector('[data-status],[data-notice]');
      if(description){description.classList.add('sr-only');panel.dialog.title=description.textContent;}
      if(footer&&feedback)footer.prepend(feedback);
      const refresh=footer?.querySelector('[data-refresh]');if(refresh)footer.insertBefore(refresh,feedback?.nextSibling||footer.firstChild);
      installManageCollection(panel.dialog,footer);
      panel.manager=this;panel.dialog.dataset.managedPanel=name;body.append(panel.dialog);
      panel.dialog.addEventListener('close',()=>{if(this.dialog.open&&!history.dialog.open&&!scheduled.dialog.open)this.dialog.close();});
    }
    for(const tab of this.dialog.querySelectorAll('[data-manage-tab]')){
      tab.onclick=()=>this.open(tab.dataset.manageTab);
      tab.onkeydown=event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();this.open(event.key==='Home'?'scheduled':event.key==='End'?'history':tab.dataset.manageTab==='history'?'scheduled':'history');};
    }
    this.button=workspace.shadowRoot.querySelector('[data-history]');this.button.title=UI_LABELS.OpenManage;this.button.setAttribute('aria-label',UI_LABELS.ScheduleHeading+' / '+UI_LABELS.History);this.button.onclick=()=>this.open('history');
    this.dialog.querySelector(':scope > [data-close]').onclick=()=>this.dismiss();
    this.dialog.oncancel=event=>{event.preventDefault();this.dismiss();};
    this.dialog.addEventListener('keydown',event=>this.cancelKey(event));
    this.dialog.onclose=()=>{for(const panel of [history,scheduled])if(panel.dialog.open)panel.dialog.close();if(workspace.isConnected)(history.loaded?workspace.input:this.button).focus();};
    workspace.shadowRoot.append(this.dialog);dialogChrome(this.dialog);
  }
  cancelKey(event){if(event.key!=='Escape'||event.defaultPrevented||event.isComposing)return false;event.preventDefault();event.stopPropagation();this.dismiss();return true;}
  dismiss(){const owner=this[this.active];const inner=owner?.confirm?.open?owner.confirm:owner?.edit?.open?owner.edit:null;if(inner){inner.querySelector('[data-cancel]').click();return;}if(owner?.dialog.open)owner.q('[data-close]').click();else this.dialog.close();}
  async open(view) {
    if(!['history','scheduled'].includes(view)||this.history.working||this.scheduled.working)return;
    if(this.dialog.open&&this.active===view&&this[view].dialog.open)return;
    if(!this.dialog.open){this.history.loaded=false;this.dialog.showModal();}
    this.active=view;
    const tabs=[...this.dialog.querySelectorAll('[data-manage-tab]')];
    for(const tab of tabs){tab.setAttribute('aria-selected',String(tab.dataset.manageTab===view));tab.tabIndex=tab.dataset.manageTab===view?0:-1;tab.disabled=true;}
    for(const name of ['history','scheduled'])if(name!==view&&this[name].dialog.open)this[name].dialog.close();
    try{if(view==='history')await this.history.open(true);else await this.scheduled.open(false,true);}
    finally{for(const tab of tabs)tab.disabled=false;}
  }
}
