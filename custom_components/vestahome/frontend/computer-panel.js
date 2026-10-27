// Real product computer management; synthetic previews replace only transport.
import {dialogChrome} from './dialog-chrome.js';
const ERROR='The computer settings were not confirmed. Refresh before making another change.';
const clientId=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
export function computerState(value){
  if(!value||typeof value.revision!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(value.revision)||['auto_approve','restore_pending','ready'].some(key=>typeof value[key]!=='boolean')||!Array.isArray(value.computers)||value.computers.length>256)throw Error(ERROR);
  const seen=new Set();for(const row of value.computers){if(!clientId(row.client)||seen.has(row.client)||row.shared_library!==true||['approved','publishing','scheduling'].some(key=>typeof row[key]!=='boolean'))throw Error(ERROR);seen.add(row.client);}return value;
}
export class ComputerPanel{
  constructor(gateway){
    this.gateway=gateway;this.workspace=gateway.workspace;this.epoch=0;this.busy=false;this.state=null;
    this.host=document.createElement('section');this.host.className='computer-management';
    this.host.innerHTML='<p class="settings-subtitle">Connect VestaHome on your computers. Every approved computer uses this Shared Library.</p><div class="sharing-tabs" role="tablist" aria-label="Sharing"><button type="button" role="tab" aria-selected="true" data-sharing-tab="computers">Computers</button><button type="button" role="tab" aria-selected="false" data-sharing-tab="data">Existing data</button><button type="button" role="tab" aria-selected="false" data-sharing-tab="recovery">Recovery</button></div><section data-sharing-page="computers"><label class="settings-gateway-consent"><input type="checkbox" data-computer-auto>Auto-approve new computers</label><p class="muted">Off by default. New computers get publishing and scheduling enabled; you can change each computer afterward. Revoked computers are never automatically approved again.</p><div data-computer-rows></div></section><section data-sharing-page="data" hidden><p>In VestaHome on the original computer, open Library → Existing data. Choose what to copy, review the plan, then confirm. Originals stay on that computer.</p><p>Copying never publishes a board or creates a schedule. Connected computers use the Shared Library.</p></section><section data-sharing-page="recovery" hidden><p data-computer-recovery>No restore needs review.</p><p data-setup-status role="status"></p><button type="button" data-setup-check>check setup</button><button type="button" data-setup-finish hidden>finish original setup</button><button type="button" data-setup-retry>retry connection</button><button type="button" data-computer-restore hidden>review restored access</button><p>For an unconfirmed copy or edit, return to its original computer to check the retained result. Do not repeat the operation to find out whether it succeeded.</p></section><p data-computer-error class="error" role="alert"></p>';
    gateway.host.prepend(this.host);
    this.tabs=this.host.querySelector('.sharing-tabs');
    this.saveButton=document.createElement('button');this.saveButton.type='button';this.saveButton.className='primary';this.saveButton.textContent='save';this.saveButton.dataset.computerSave='';gateway.q('[data-gateway-actions]').append(this.saveButton);this.saveButton.onclick=()=>this.save();this.q('[data-computer-auto]').onchange=()=>this.lock();
    this.q('[data-setup-check]').onclick=()=>this.setup();this.q('[data-setup-retry]').onclick=()=>this.run('retry-setup',{confirmed:true});this.q('[data-setup-finish]').onclick=()=>{const operation=this.setupStatus?.operation;if(operation)this.confirm('Finish original setup?','Finish only the retained original setup. Missing files will not be recreated, and no board will be published.',()=>this.setup('reconcile',operation));};
    this.q('[data-computer-restore]').onclick=()=>this.confirm('Review restored access?','All computers will need fresh approval. Auto-approval stays off. Uncertain operations will not be replayed.',()=>this.run('restore-review',{confirmed:true}));
    for(const tab of this.tabs.querySelectorAll('[data-sharing-tab]'))tab.onclick=()=>this.page(tab.dataset.sharingTab);
    for(const element of gateway.host.children)if(element!==this.host){element.dataset.sharingLegacy='';element.hidden=true;}
  }
  q(selector){return this.host.querySelector(selector);}
  changes(){return (this.state?.computers||[]).filter(item=>item.approved).map(item=>{const row=[...this.q('[data-computer-rows]').children].find(row=>row.dataset.client===item.client);return {client:item.client,publishing:row.querySelector('[data-permission="publishing"]').checked,scheduling:row.querySelector('[data-permission="scheduling"]').checked};}).filter(row=>{const old=this.state.computers.find(item=>item.client===row.client);return row.publishing!==old.publishing||row.scheduling!==old.scheduling;});}
  save(){if(!this.state||this.busy||this.saveButton.disabled)return;return this.run('save',{auto_approve:this.q('[data-computer-auto]').checked,computers:this.changes()});}
  page(name){
    this.pageName=name;
    this.saveButton.hidden=name!=='computers';
    for(const tab of this.tabs.querySelectorAll('[data-sharing-tab]'))tab.setAttribute('aria-selected',String(tab.dataset.sharingTab===name));
    for(const page of this.host.querySelectorAll('[data-sharing-page]'))page.hidden=page.dataset.sharingPage!==name;
    for(const element of this.gateway.host.querySelectorAll('[data-sharing-legacy]'))element.hidden=name!=='recovery';
    // Pairing review is part of Computers; installation/checkpoint internals are recovery-only.
    for(const selector of ['[data-gateway-details]','[data-gateway-consent-label]','[data-gateway-summary]']){const element=this.gateway.q(selector);if(element)element.hidden=name!=='computers';}
    const footer=this.gateway.q('[data-gateway-actions]');if(footer){footer.hidden=false;footer.dataset.sharingPage=name;for(const control of footer.querySelectorAll('button')){const recovery=control.hasAttribute('data-checkpoint-inspect')||control.hasAttribute('data-checkpoint-recover')||control.hasAttribute('data-checkpoint-activate')||control.hasAttribute('data-checkpoint-confirm')||control.hasAttribute('data-gateway-context');control.style.display=(recovery?name!=='recovery':name!=='computers')?'none':'';}}
  }
  close(){this.epoch++;this.state=null;this.confirmation?.close();this.confirmation?.remove();this.confirmation=null;this.q('[data-computer-rows]').replaceChildren();}
  async run(action='status',fields={}){
    if(this.busy||!this.gateway.active())return;const epoch=this.epoch,hass=this.workspace.hass;this.busy=true;this.q('[data-computer-error]').textContent='';this.lock();
    try{const value=computerState(await hass.callWS({type:'vestahome/computers',action,...(['status','retry-setup'].includes(action)?{}:{revision:this.state?.revision}),...fields}));if(epoch!==this.epoch||!this.gateway.active()||hass!==this.workspace.hass)return;this.state=value;this.draw();}
    catch{if(epoch===this.epoch)this.q('[data-computer-error]').textContent=ERROR;}
    finally{this.busy=false;if(epoch===this.epoch)this.lock();}
  }
  async setup(action='status',operation=null){
    if(this.busy||!this.gateway.active())return;const epoch=this.epoch,hass=this.workspace.hass;this.busy=true;this.lock();
    try{const value=await hass.callWS({type:'vestahome/gateway/provision',action,...(operation?{operation,confirmed:true}:{})});if(epoch!==this.epoch||!this.gateway.active()||hass!==this.workspace.hass)return;if(!value||!['fresh','complete','incomplete','unknown'].includes(value.state))throw Error(ERROR);this.setupStatus=value;this.q('[data-setup-status]').textContent=value.state==='complete'?'Setup is complete.':value.state==='incomplete'?'The original setup was interrupted. Check its result before continuing.':value.state==='fresh'?'Normal integration setup has not completed. Retry the connection after checking the HTTPS address.':'The original result is not confirmed.';this.q('[data-setup-finish]').hidden=value.state!=='incomplete'||typeof value.operation!=='string';
    }catch{if(epoch===this.epoch)this.q('[data-computer-error]').textContent=ERROR;}finally{this.busy=false;if(epoch===this.epoch)this.lock();}
  }
  lock(){for(const control of this.host.querySelectorAll('input,button'))if(!control.dataset.sharingTab)control.disabled=this.busy||this.gateway.busy||(!this.state&&!control.matches('[data-setup-check],[data-setup-finish],[data-setup-retry]'))||(this.state?.restore_pending&&!control.matches('[data-setup-check],[data-setup-finish],[data-setup-retry]')&&control!==this.q('[data-computer-restore]'))||(control.closest('[data-computer-approved="false"]')&&control.matches('input'));this.saveButton.disabled=this.busy||this.gateway.busy||!this.state||this.state.restore_pending||!(this.q('[data-computer-auto]').checked!==this.state.auto_approve||this.changes().length);}
  draw(){
    const value=this.state;if(!value)return;this.q('[data-computer-auto]').checked=value.auto_approve;
    this.q('[data-computer-recovery]').textContent=value.restore_pending?'A restored or interrupted backup needs review. Computer access and auto-approval are blocked.':'No restore needs review.';this.q('[data-computer-restore]').hidden=!value.restore_pending;
    const rows=this.q('[data-computer-rows]');rows.replaceChildren();
    if(!value.computers.length){const empty=document.createElement('p');empty.textContent='No approved computers yet. In VestaHome for Windows, connect to this installation and request approval.';rows.append(empty);}
    for(const item of value.computers){
      const row=document.createElement('section');row.className='computer-row';row.dataset.client=item.client;row.dataset.computerApproved=String(item.approved);const name=document.createElement('h4');name.textContent=item.client;const status=document.createElement('p');status.textContent=item.approved?'Approved':'Access revoked · fresh approval required';row.append(name,status);
      for(const [key,label]of [['publishing','Publishing'],['scheduling','Schedule execution']]){const field=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.checked=item[key];input.dataset.permission=key;input.onchange=()=>this.lock();input.disabled=!item.approved;field.append(input,document.createTextNode(label));row.append(field);}
      const revoke=document.createElement('button');revoke.type='button';revoke.textContent=item.approved?'revoke access':'approve computer';revoke.onclick=()=>this.confirm(item.approved?'Revoke computer access?':'Approve this computer?',item.approved?'Blocks future requests. Completed publications and saved content are kept.':'Restore access to the required Shared Library with the permissions shown above.',()=>this.run(item.approved?'revoke':'approve',{client:item.client, ...(!item.approved?{confirmed:true}:{})}));row.append(revoke);rows.append(row);
    }
    this.page(this.pageName||'computers');
  }
  confirm(title,description,apply){
    if(this.busy)return;const dialog=this.confirmation=document.createElement('dialog');const heading=document.createElement('h2'),text=document.createElement('p'),footer=document.createElement('footer'),cancel=document.createElement('button'),confirm=document.createElement('button');heading.textContent=title;text.textContent=description;cancel.textContent='cancel';confirm.textContent='confirm';confirm.className='primary';cancel.onclick=()=>dialog.close();confirm.onclick=()=>{dialog.close();apply();};footer.append(cancel,confirm);dialog.append(heading,text,footer);this.workspace.shadowRoot.append(dialog);dialogChrome(dialog);dialog.onclose=()=>{dialog.remove();this.confirmation=null;};dialog.showModal();cancel.focus();
  }
}
