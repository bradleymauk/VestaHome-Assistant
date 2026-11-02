import {UI_LABELS} from './board-labels.js';
import {COMPUTER_TEXT as C} from './settings-text.js';
// Real product computer management; synthetic previews replace only transport.
import {dialogChrome} from './dialog-chrome.js';
import {ConnectedComputers} from './connected-computers.js';
const ERROR=C.theComputerSettingsWereNotConfirmedRefresh;
const clientId=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
export function computerState(value){
  if(!value||typeof value.revision!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(value.revision)||['auto_approve','restore_pending','ready'].some(key=>typeof value[key]!=='boolean')||!Array.isArray(value.computers)||value.computers.length>256)throw Error(ERROR);
  const seen=new Set();for(const row of value.computers){if(!clientId(row.client)||seen.has(row.client)||row.shared_library!==true||['approved','publishing','scheduling'].some(key=>typeof row[key]!=='boolean'))throw Error(ERROR);seen.add(row.client);}return value;
}
export class ComputerPanel{
  constructor(gateway){
    this.gateway=gateway;this.workspace=gateway.workspace;this.epoch=0;this.busy=false;this.state=null;
    this.roles=new ConnectedComputers(this);this.roleMode=false;
    this.host=document.createElement('section');this.host.className='computer-management';
    this.host.innerHTML=`<p class="settings-subtitle">${C.connectVestaHomeOnYourComputersEveryApproved}</p><div class="sharing-tabs" role="tablist" aria-label="Sharing"><button type="button" role="tab" aria-selected="true" data-sharing-tab="computers">${C.computers}</button><button type="button" role="tab" aria-selected="false" data-sharing-tab="data">${C.existingData}</button><button type="button" role="tab" aria-selected="false" data-sharing-tab="recovery">${C.recovery}</button></div><section data-sharing-page="computers"><label class="settings-gateway-consent"><input type="checkbox" data-computer-auto>${C.autoApproveNewComputers}</label><p class="muted">${C.offByDefaultNewComputersGetPublishing}</p><div data-computer-rows></div></section><section data-sharing-page="data" hidden><p>${C.inVestaHomeOnTheOriginalComputerOpen}</p><p>${C.copyingNeverPublishesABoardOrCreates}</p></section><section data-sharing-page="recovery" hidden><p data-computer-recovery>${C.noRestoreNeedsReview}</p><p data-setup-status role="status"></p><button type="button" data-setup-check>${C.checkSetup}</button><button type="button" data-setup-finish hidden>${C.finishOriginalSetup}</button><button type="button" data-setup-retry>${C.retryConnection}</button><button type="button" data-computer-restore hidden>${C.reviewRestoredAccess}</button><p>${C.forAnUnconfirmedCopyOrEditReturn}</p></section><p data-computer-error class="error" role="alert"></p>`;
    gateway.host.prepend(this.host);
    this.tabs=this.host.querySelector('.sharing-tabs');
    this.saveButton=document.createElement('button');this.saveButton.type='button';this.saveButton.className='primary';this.saveButton.textContent=UI_LABELS.Save;this.saveButton.dataset.computerSave='';gateway.q('[data-gateway-actions]').append(this.saveButton);this.saveButton.onclick=()=>this.save();this.q('[data-computer-auto]').onchange=()=>this.lock();
    this.q('[data-setup-check]').onclick=()=>this.setup();this.q('[data-setup-retry]').onclick=()=>this.run('retry-setup',{confirmed:true});this.q('[data-setup-finish]').onclick=()=>{const operation=this.setupStatus?.operation;if(operation)this.confirm(C.finishOriginalSetupTitle,C.finishOnlyTheRetainedOriginalSetupMissing,()=>this.setup('reconcile',operation));};
    this.q('[data-computer-restore]').onclick=()=>this.confirm(C.reviewRestoredAccessTitle,C.allComputersWillNeedFreshApprovalAuto,()=>this.run('restore-review',{confirmed:true}));
    for(const tab of this.tabs.querySelectorAll('[data-sharing-tab]'))tab.onclick=()=>this.page(tab.dataset.sharingTab);
    for(const element of gateway.host.children)if(element!==this.host){element.dataset.sharingLegacy='';element.hidden=true;}
  }
  q(selector){return this.host.querySelector(selector);}
  changes(){return (this.state?.computers||[]).filter(item=>item.approved).map(item=>{const row=[...this.q('[data-computer-rows]').children].find(row=>row.dataset.client===item.client);return {client:item.client,publishing:row.querySelector('[data-permission="publishing"]').checked,scheduling:row.querySelector('[data-permission="scheduling"]').checked};}).filter(row=>{const old=this.state.computers.find(item=>item.client===row.client);return row.publishing!==old.publishing||row.scheduling!==old.scheduling;});}
  save(){if(this.roleMode||!this.state||this.busy||this.saveButton.disabled)return;return this.run('save',{auto_approve:this.q('[data-computer-auto]').checked,computers:this.changes()});}
  page(name){
    if(this.roleMode&&name!=='computers')name='computers';
    this.pageName=name;
    this.host.dataset.roleMode=String(this.roleMode);
    this.tabs.hidden=this.roleMode;
    const introduction=this.q('.settings-subtitle');if(introduction)introduction.hidden=this.roleMode;
    this.saveButton.hidden=name!=='computers'||this.roleMode;
    for(const tab of this.tabs.querySelectorAll('[data-sharing-tab]')){tab.hidden=this.roleMode&&tab.dataset.sharingTab!=='computers';tab.setAttribute('aria-selected',String(tab.dataset.sharingTab===name));}
    for(const page of this.host.querySelectorAll('[data-sharing-page]'))page.hidden=page.dataset.sharingPage!==name;
    for(const element of this.gateway.host.querySelectorAll('[data-sharing-legacy]'))element.hidden=name!=='recovery';
    // Pairing review is part of Computers; installation/checkpoint internals are recovery-only.
    for(const selector of ['[data-gateway-details]','[data-gateway-consent-label]','[data-gateway-summary]']){const element=this.gateway.q(selector);if(element)element.hidden=name!=='computers';}
    if(this.roleMode&&!this.gateway.state?.pending&&this.gateway.state?.state==='ready'){const summary=this.gateway.q('[data-gateway-summary]');if(summary)summary.hidden=true;}
    const footer=this.gateway.q('[data-gateway-actions]');if(footer){footer.hidden=false;footer.dataset.sharingPage=name;for(const control of footer.querySelectorAll('button')){const recovery=control.hasAttribute('data-checkpoint-inspect')||control.hasAttribute('data-checkpoint-recover')||control.hasAttribute('data-checkpoint-activate')||control.hasAttribute('data-checkpoint-confirm')||control.hasAttribute('data-gateway-context');control.style.display=(recovery?name!=='recovery':name!=='computers')?'none':'';}}
  }
  close(){this.epoch++;this.state=null;this.roles.close();this.confirmation?.close();this.confirmation?.remove();this.confirmation=null;this.q('[data-computer-rows]').replaceChildren();}
  async run(action='status',fields={}){
    if(this.busy||this.roles.busy||!this.gateway.active()||this.roleMode&&action!=='status')return;const epoch=this.epoch,hass=this.workspace.hass,connection=hass?.connection;this.busy=true;if(this.roleMode)this.roles.state=null;this.q('[data-computer-error]').textContent='';this.lock();
    try{const reply=await hass.callWS({type:'vestahome/computers',action,...(['status','retry-setup'].includes(action)?{}:{revision:this.state?.revision}),...fields});if(epoch!==this.epoch||!this.gateway.active()||hass!==this.workspace.hass||connection!==hass.connection||connection?.connected===false)return;if(reply?.version===2){this.roleMode=true;this.state=null;if(Object.keys(reply).sort().join()!=='result,version')throw Error(ERROR);this.roles.adopt(reply.result);this.page(this.pageName||'computers');return;}if(this.roleMode)throw Error(ERROR);this.state=computerState(reply);this.draw();}
    catch{if(epoch===this.epoch){if(this.roleMode){this.roles.state=null;this.roles.draw();}this.q('[data-computer-error]').textContent=ERROR;}}
    finally{this.busy=false;if(epoch===this.epoch){this.lock();if(this.roleMode&&this.roles.state)this.roles.watch?.();}}
  }
  async setup(action='status',operation=null){
    if(this.busy||!this.gateway.active())return;const epoch=this.epoch,hass=this.workspace.hass;this.busy=true;this.lock();
    try{const value=await hass.callWS({type:'vestahome/gateway/provision',action,...(operation?{operation,confirmed:true}:{})});if(epoch!==this.epoch||!this.gateway.active()||hass!==this.workspace.hass)return;if(!value||!['fresh','complete','incomplete','unknown'].includes(value.state))throw Error(ERROR);this.setupStatus=value;this.q('[data-setup-status]').textContent=value.state==='complete'?C.setupIsComplete:value.state==='incomplete'?C.theOriginalSetupWasInterruptedCheckIts:value.state==='fresh'?C.normalIntegrationSetupHasNotCompletedRetry:C.theOriginalResultIsNotConfirmed;this.q('[data-setup-finish]').hidden=value.state!=='incomplete'||typeof value.operation!=='string';
    }catch{if(epoch===this.epoch)this.q('[data-computer-error]').textContent=ERROR;}finally{this.busy=false;if(epoch===this.epoch)this.lock();}
  }
  lock(){if(this.roleMode){this.saveButton.hidden=true;this.saveButton.disabled=true;this.q('[data-computer-restore]').hidden=true;this.roles.lock();return;}for(const control of this.host.querySelectorAll('input,button'))if(!control.dataset.sharingTab)control.disabled=this.busy||this.gateway.busy||(!this.state&&!control.matches('[data-setup-check],[data-setup-finish],[data-setup-retry]'))||(this.state?.restore_pending&&!control.matches('[data-setup-check],[data-setup-finish],[data-setup-retry]')&&control!==this.q('[data-computer-restore]'))||(control.closest('[data-computer-approved="false"]')&&control.matches('input'));this.saveButton.disabled=this.busy||this.gateway.busy||!this.state||this.state.restore_pending||!(this.q('[data-computer-auto]').checked!==this.state.auto_approve||this.changes().length);}
  draw(){
    const value=this.state;if(!value)return;this.q('[data-computer-auto]').checked=value.auto_approve;
    this.q('[data-computer-recovery]').textContent=value.restore_pending?C.aRestoredOrInterruptedBackupNeedsReview:C.noRestoreNeedsReview;this.q('[data-computer-restore]').hidden=!value.restore_pending;
    const rows=this.q('[data-computer-rows]');rows.replaceChildren();
    if(!value.computers.length){const empty=document.createElement('p');empty.textContent=C.noApprovedComputersYetInVestaHomeFor;rows.append(empty);}
    for(const item of value.computers){
      const row=document.createElement('section');row.className='computer-row';row.dataset.client=item.client;row.dataset.computerApproved=String(item.approved);const name=document.createElement('h4');name.textContent=item.client;const status=document.createElement('p');status.textContent=item.approved?C.approved:C.accessRevokedFreshApprovalRequired;row.append(name,status);
      for(const [key,label]of [['publishing',C.publishing],['scheduling',C.scheduleExecution]]){const field=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.checked=item[key];input.dataset.permission=key;input.onchange=()=>this.lock();input.disabled=!item.approved;field.append(input,document.createTextNode(label));row.append(field);}
      const revoke=document.createElement('button');revoke.type='button';revoke.textContent=item.approved?C.revokeAccess:C.approveComputer;revoke.onclick=()=>this.confirm(item.approved?C.revokeComputerAccessTitle:C.approveThisComputerTitle,item.approved?C.blocksFutureRequestsCompletedPublicationsAndSaved:C.restoreAccessToTheRequiredSharedLibrary,()=>this.run(item.approved?'revoke':'approve',{client:item.client, ...(!item.approved?{confirmed:true}:{})}));row.append(revoke);rows.append(row);
    }
    this.page(this.pageName||'computers');
  }
  confirm(title,description,apply){
    if(this.busy)return;const dialog=this.confirmation=document.createElement('dialog');const heading=document.createElement('h2'),text=document.createElement('p'),footer=document.createElement('footer'),cancel=document.createElement('button'),confirm=document.createElement('button');heading.textContent=title;text.textContent=description;cancel.textContent=UI_LABELS.Cancel;confirm.textContent=C.confirm;confirm.className='primary';cancel.onclick=()=>dialog.close();confirm.onclick=()=>{dialog.close();apply();};footer.append(cancel,confirm);dialog.append(heading,text,footer);this.workspace.shadowRoot.append(dialog);dialogChrome(dialog);dialog.onclose=()=>{dialog.remove();this.confirmation=null;};dialog.showModal();cancel.focus();
  }
}
