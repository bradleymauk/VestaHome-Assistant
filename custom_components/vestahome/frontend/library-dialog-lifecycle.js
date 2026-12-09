import {setFieldError} from './field-validation.js';
import {UI_LABELS as SHARED_UI_LABELS,BOARD_LABELS} from './board-labels.js';
const UI_LABELS=Object.freeze({...SHARED_UI_LABELS,...BOARD_LABELS});
const q=(root,selector)=>root.querySelector(selector);

// One lifecycle owner for Library modal surfaces. Draft/reference retirement and
// original-outcome policy remain in their existing domain/presentation owners.
export class LibraryDialogLifecycle {
  constructor(api) {this.api=api;this.records=new Map();}
  create(title,body,attribute) {
    if(title==='Library')title=UI_LABELS.HomeAssistantApplicationName+' library';
    else if(title==='Save board')title=UI_LABELS.SaveBoardHeading;
    const dialog=document.createElement('dialog');dialog.className='durable-library';dialog.setAttribute('aria-label',title);if(attribute)dialog.setAttribute(attribute,'');dialog.innerHTML='<h2></h2>'+body+'<p data-error class="error" role="alert"></p><p data-status role="status"></p><div class="outcome"><button data-retry-library>Retry Library</button><button data-reconcile>Check original outcome</button><button data-retry-original>Retry original action</button></div>';q(dialog,'h2').textContent=title;
    dialog.addEventListener('input',event=>{if(event.target.matches('input')){setFieldError(event.target);delete dialog.dataset.validationError;q(dialog,'[data-error]').textContent='';}});
    this.register(dialog);return dialog;
  }
  register(dialog) {
    if(this.records.has(dialog))return this.records.get(dialog);
    const record={retired:true};this.records.set(dialog,record);
    q(dialog,'[data-close]').onclick=()=>{if(!this.api.state().working)dialog.close();};
    dialog.oncancel=event=>{if(this.api.state().working)event.preventDefault();};
    dialog.onclose=()=>this.closed(dialog,record);return record;
  }
  present(dialog) {
    const record=this.register(dialog),previous=record.retired,suppressed=dialog.suppressClose;
    record.retired=false;dialog.suppressClose=false;
    try{dialog.showModal();}catch(error){record.retired=previous;dialog.suppressClose=suppressed;throw error;}
  }
  dismiss(dialog) {
    if(dialog.open)dialog.close();
    this.closed(dialog);
  }
  closed(dialog,record=this.records.get(dialog)) {
    // Native close events can arrive after the same surface is reopened. They
    // cannot consume the new opening, clear its input or return focus twice.
    if(dialog.open||!record||record.retired)return;
    record.retired=true;const suppressed=dialog.suppressClose;dialog.suppressClose=false;
    for(const input of dialog.querySelectorAll('input'))input.value='';
    q(dialog,'[data-error]').textContent=q(dialog,'[data-status]').textContent='';
    const target=this.api.retire(dialog);
    this.api.changed?.();
    if(dialog.open||!record.retired)return;
    const state=this.api.state();
    if(!suppressed&&!state.resetting&&state.connected&&state.hasConnection&&target?.isConnected!==false&&!target?.disabled)target?.focus?.();
  }
}
