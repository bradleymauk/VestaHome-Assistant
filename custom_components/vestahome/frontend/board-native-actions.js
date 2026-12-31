import {BOARD_TEXT as T} from './board-management-text.js';
import {dialogChrome,savedFeedback} from './dialog-chrome.js';
import {boardSetupFields,boardTypeChoices,closeRoomReconciliation} from './board-setup-fields.js';
import {showConfigurationError} from './board-configuration-file.js';
import {boardFeedback} from './board-feedback.js';

const id=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
const failed=()=>new Error(T.setupFailed);
function setupErrorText(result){
  const messages=Object.values(result.errors||{}).map(code=>{
    if(code==='board_type_mismatch'&&result.description_placeholders?.configuration_product==='Note')return T.noteTypeMismatch;
    return Object.hasOwn(T.setupErrors,code)?T.setupErrors[code]:T.setupFailed;
  });
  return [...new Set(messages)].join(' ');
}
export class BoardNativeActions {
  constructor(panel){this.panel=panel;this.generation=0;this.busy=false;this.flowId=null;}
  active(generation,connection){return generation===this.generation&&this.panel.settings.dialog.open&&this.panel.workspace.isConnected&&connection===this.panel.workspace.hass?.connection;}
  close(){closeRoomReconciliation(this);this.importError?.close();this.generation++;this.pendingImport=null;this.configurationMetadata=null;this.dialog?.close();this.dialog?.remove();this.dialog=null;this.setupFocus=null;this.clearKey();const flow=this.flowId;this.flowId=null;if(flow&&this.hass?.connection===this.panel.workspace.hass?.connection)this.hass.callApi?.('DELETE',`config/config_entries/flow/${flow}`).catch(()=>{});}
  clearKey(){this.syncSetup=null;if(this.key)this.key.value='';for(const field of this.secretFields||[])field.value='';this.secretFields=[];this.key=null;}
  async begin(entry=null){
    if(this.busy||!this.panel.canNativeAction())return;
    if(entry&&(!id(entry.entry_id)||entry.virtual||!this.panel.snapshot?.boards.includes(entry)))return;
    this.close();this.previousEntries=(this.panel.snapshot?.boards||[]).map(row=>row.entry_id);this.setupStage=null;this.hass=this.panel.workspace.hass;const generation=++this.generation,connection=this.hass?.connection;this.busy=true;this.panel.lock();
    try{const result=await this.hass.callApi('POST','config/config_entries/flow',{handler:'vestahome',...(entry?{entry_id:entry.entry_id}:{})});if(!this.active(generation,connection)){if(id(result?.flow_id))this.hass.callApi('DELETE',`config/config_entries/flow/${result.flow_id}`).catch(()=>{});return;}this.show(result,entry);}
    catch{if(this.active(generation,connection)){this.close();this.panel.report(T.setupFailed);}}
    finally{this.busy=false;this.syncSetup?.();this.panel.lock();}
  }
  show(result,entry){
    closeRoomReconciliation(this);
    if(!result||!['menu','form','create_entry','abort'].includes(result.type))throw failed();
    this.clearKey();this.setupFocus=null;this.flowId=id(result.flow_id)?result.flow_id:null;
    if(result.type==='create_entry'||result.type==='abort'){
      if(result.type==='abort'&&result.reason==='activation_uncertain'){this.close();this.panel.client.uncertain=true;this.panel.report(T.activationUnknown);return;}
      const previousEntries=this.previousEntries;this.close();if(result.type==='create_entry'||['reconfigure_successful','reauth_successful'].includes(result.reason)){this.panel.open({synchronize:true,entryId:entry?.entry_id,previousEntries});return;}throw failed();
    }
    if(!this.flowId||(result.handler!==undefined&&result.handler!=='vestahome'))throw failed();
    if(!this.dialog){this.dialog=document.createElement('dialog');this.dialog.className='board-connection-dialog';this.panel.workspace.shadowRoot.append(this.dialog);this.dialog.addEventListener('cancel',event=>{if(event.target!==this.dialog)return;event.preventDefault();if(!this.busy)this.close();});}
    const dialog=this.dialog;dialog.dataset.setupTypes=String(result.type==='menu');dialog.replaceChildren();const title=document.createElement('h2');title.textContent=T.setup;dialog.append(title);
    const content=document.createElement('div'),error=document.createElement('p'),footer=document.createElement('footer'),cancel=document.createElement('button');boardFeedback(error,'','error');error.textContent=setupErrorText(result);if(result.step_id==='import_configuration'&&error.textContent){const feedback=error.textContent;error.textContent='';queueMicrotask(()=>{if(this.dialog===dialog&&dialog.open)showConfigurationError(this,feedback);});}cancel.type='button';cancel.textContent=T.cancel;cancel.dataset.cancel='';cancel.onclick=()=>this.close();footer.append(error,cancel);dialog.append(content,footer);
    const setupStep=result.step_id,product=result.description_placeholders?.configuration_product??'Flagship';
    const submit=async (input,current)=>{
      if(this.busy)return;
      this.busy=true;
      for(const button of dialog.querySelectorAll('button'))button.disabled=true;
      const generation=this.generation,connection=this.hass.connection,flow=this.flowId;
      const preflight=!entry&&setupStep==='board'&&['test_address','check_address'].includes(input.action);
      if(!preflight)this.clearKey();
      try{
        const reply=await this.hass.callApi('POST',`config/config_entries/flow/${flow}`,input);
        if(!this.active(generation,connection))return;
        if(reply.step_id==='activated'&&(entry||reply.flow_id!==flow||!['board','activated'].includes(setupStep)
          ||(reply.description_placeholders?.configuration_product??'Flagship')!==product))throw failed();
        if(preflight){
          if(!current())return;
          if(reply.type!=='form'||reply.flow_id!==flow||reply.step_id!=='board'||(reply.handler!==undefined&&reply.handler!=='vestahome')
            ||(reply.description_placeholders?.configuration_product??'Flagship')!==product)
            throw failed();
          // HA returns the previous defaults on validation failure. Keep the
          // edited controls and present only errors from this exact flow.
          if(Object.keys(reply.errors??{}).length){
            const other=Object.entries(reply.errors).filter(([key])=>!['origin','board_id','name','area_id'].includes(key));
            boardFeedback(error,setupErrorText({...reply,errors:Object.fromEntries(other)}),'error');
            return reply.errors;
          }
          if(reply.description_placeholders?.tested_origin!==input.origin)throw failed();
          if(input.action==='test_address'){
            boardFeedback(error,T.addressResponding,'success');
            return;
          }
          const checked=reply.description_placeholders.address_checked_origin;
          if(!checked||reply.data_schema?.find(row=>row.name==='origin')?.default!==checked)throw failed();
        }
        if(reply.type==='create_entry'||reply.type==='abort'&&['reconfigure_successful','reauth_successful'].includes(reply.reason))
          await savedFeedback(dialog.querySelector('.primary'));
        if(this.active(generation,connection))this.show(reply,entry);
      }catch{
        if(!this.active(generation,connection))return;
        // An address check cannot persist a board or enable its API. Keep the
        // draft editable. Only a possible write needs Settings reconciliation.
        if(preflight&&this.dialog===dialog&&dialog.open){
          if(current())boardFeedback(error,T.addressCheckFailed,'error');
          return;
        }
        this.panel.client.uncertain=true;this.close();this.panel.report(T.unknown);
      }finally{
        this.busy=false;
        for(const button of this.dialog?.querySelectorAll('button')||[])button.disabled=button.dataset.setupUnavailable==='true';
        this.panel.lock();
      }
    };
    if(result.type==='menu'){
      if(result.step_id!=='user'||!Array.isArray(result.menu_options)||result.menu_options.length>4||result.menu_options.some(value=>!['board','note','playground','import_configuration'].includes(value)))throw failed();
      boardTypeChoices(this,content,submit,result.menu_options,footer);
      cancel.hidden=true;
    }else{
      if(!['board','activated','playground','reconfigure','reauth_confirm','import_configuration'].includes(result.step_id))throw failed();
      if(!entry&&boardSetupFields(this,result,{title,content,footer,cancel,submit,feedback:error})){
        dialogChrome(dialog,'[data-cancel]');if(!dialog.open)dialog.showModal();(this.setupFocus||cancel).focus();return;
      }
      const form=document.createElement('form'),values={};
      if(result.step_id!=='playground'){
        if(result.step_id!=='reauth_confirm'){const label=document.createElement('label'),origin=document.createElement('input');label.textContent=T.origin;origin.type='text';origin.required=true;origin.maxLength=2048;origin.value=Array.isArray(result.data_schema)?result.data_schema.find(row=>row.name==='origin')?.default||'':'';label.append(origin);form.append(label);values.origin=origin;}
        const label=document.createElement('label'),key=document.createElement('input'),help=document.createElement('p');label.textContent=T.key;key.type='password';key.autocomplete='new-password';key.maxLength=4096;key.required=result.step_id!=='reconfigure';label.append(key);help.textContent=(result.step_id==='reconfigure'?T.optionalKey+' ':'')+T.keyHelp;form.append(label,help);values.api_key=key;this.key=key;
      }
      const save=document.createElement('button');save.type='submit';save.textContent=result.step_id==='playground'?T.confirm:T.verify;save.className='primary';form.onsubmit=event=>{event.preventDefault();if(form.reportValidity())submit(Object.fromEntries(Object.entries(values).map(([key,input])=>[key,input.value])));};footer.append(save);save.onclick=event=>{event.preventDefault();form.requestSubmit();};content.append(form);
    }
    dialogChrome(dialog,'[data-cancel]');if(!dialog.open)dialog.showModal();cancel.focus();
  }
  async remove(entry){
    if(this.busy||entry.virtual||!id(entry.entry_id)||!this.panel.canNativeAction())return;
    const generation=this.panel.generation,connection=this.panel.workspace.hass?.connection,snapshot=this.panel.snapshot,hass=this.panel.workspace.hass;
    if(!await this.panel.confirm(T.removeTitle,T.removeHelp,{board:entry,destructive:true}))return;
    if(!this.panel.active(generation,connection)||snapshot!==this.panel.snapshot||!snapshot.boards.includes(entry)||!this.panel.canNativeAction())return;
    this.busy=true;this.panel.lock();
    try{
      await hass.callApi('DELETE',`config/config_entries/entry/${entry.entry_id}`);
      if(this.panel.active(generation,connection))await this.panel.open();
    }
    catch{if(this.panel.active(generation,connection)){this.panel.client.uncertain=true;this.panel.report(T.unknown);}}
    finally{this.busy=false;this.panel.lock();}
  }
}
