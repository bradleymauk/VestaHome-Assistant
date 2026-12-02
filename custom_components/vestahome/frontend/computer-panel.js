import {UI_LABELS} from './board-labels.js';
import {dialogChrome,confirmDialogOnEnter} from './dialog-chrome.js';
import {ConnectedComputers} from './connected-computers.js';
import {CONNECTED_COMPUTER_TEXT as T} from './connected-computer-text.js';

// Current role-based computer management. An unavailable read never falls back
// to the retired permission/migration interface or grants a default role.
export class ComputerPanel{
  constructor(gateway){
    this.gateway=gateway;this.workspace=gateway.workspace;this.epoch=0;this.busy=false;
    this.roles=new ConnectedComputers(this);
    this.host=document.createElement('section');this.host.className='computer-management';this.host.dataset.roleMode='true';
    this.host.innerHTML='<section data-sharing-page="computers"></section><p data-computer-error class="error" role="alert"></p>';
    gateway.host.prepend(this.host);
    for(const element of gateway.host.children)if(element!==this.host&&!element.matches?.('[data-gateway-enrollment]')){element.dataset.sharingLegacy='';element.hidden=true;}
  }
  q(selector){return this.host.querySelector(selector);}
  page(){
    this.pageName='computers';
    for(const element of this.gateway.host.querySelectorAll('[data-sharing-legacy]'))element.hidden=true;
    const pending=this.gateway.state?.pending,cardRequest=pending&&(this.gateway.computerUnpair()||this.gateway.computerPair?.());
    for(const selector of ['[data-gateway-details]','[data-gateway-summary]']){
      const element=this.gateway.q(selector);
      const cardOwnsDisplay=cardRequest&&(selector!=='[data-gateway-summary]'||['requested','reviewed'].includes(pending.state));
      if(element)element.hidden=Boolean(this.loadFailed||!pending||cardOwnsDisplay);
    }
    const error=this.gateway.q('[data-gateway-error]');if(error)error.hidden=!error.textContent;
    const footer=this.gateway.q('[data-gateway-actions]');
    if(footer){footer.hidden=false;footer.dataset.sharingPage='computers';for(const control of footer.querySelectorAll('button')){
      const recovery=control.hasAttribute('data-checkpoint-inspect')||control.hasAttribute('data-checkpoint-recover')||control.hasAttribute('data-checkpoint-activate')||control.hasAttribute('data-checkpoint-confirm')||control.hasAttribute('data-gateway-context');control.style.display=recovery?'none':'';
    }}
  }
  close(){this.epoch++;this.roles.close();this.roles.host?.replaceChildren();this.confirmation?.close();this.confirmation?.remove();this.confirmation=null;}
  async run(action='status'){
    if(action!=='status'||this.busy||this.roles.busy||!this.gateway.active())return;
    const epoch=this.epoch,hass=this.workspace.hass,connection=hass?.connection;
    this.busy=true;this.roles.state=null;this.q('[data-computer-error]').textContent='';this.lock();
    try{
      const reply=await hass.callWS({type:'vestahome/computers',action:'status'});
      if(epoch!==this.epoch||!this.gateway.active()||hass!==this.workspace.hass||connection!==hass.connection||connection?.connected===false)return;
      if(reply?.version!==2||Object.keys(reply).sort().join()!=='result,version')throw Error(T.error);
      this.roles.adopt(reply.result);this.loadFailed=false;this.page();
    }catch{
      if(epoch===this.epoch){this.loadFailed=true;this.roles.state=null;this.roles.host?.replaceChildren();this.q('[data-computer-error]').textContent=T.unavailable;this.page();}
    }finally{this.busy=false;if(epoch===this.epoch){this.lock();if(this.roles.state)this.roles.watch?.();}}
  }
  lock(){this.roles.lock();}
  confirm(title,description,apply,confirmLabel=T.confirm,{destructive=false}={}){
    if(this.busy||this.confirmation?.open)return;const dialog=this.confirmation=document.createElement('dialog');const heading=document.createElement('h2'),text=document.createElement('p'),footer=document.createElement('footer'),cancel=document.createElement('button'),confirm=document.createElement('button');heading.textContent=title;text.textContent=description;cancel.textContent=UI_LABELS.Cancel;confirm.textContent=confirmLabel;confirm.className='primary';cancel.onclick=()=>dialog.close();confirm.onclick=()=>{dialog.close();apply();};footer.append(cancel);
    if(destructive){dialog.className='computer-removal-confirmation';confirm.className='';confirm.dataset.buttonFamily='Destructive';}
    footer.append(confirm);dialog.append(heading,text,footer);this.workspace.shadowRoot.append(dialog);dialogChrome(dialog);confirmDialogOnEnter(dialog,confirm);dialog.onclose=()=>{dialog.remove();if(this.confirmation===dialog)this.confirmation=null;this.roles.refreshWatch?.poke();};dialog.showModal();cancel.focus();
  }
}
