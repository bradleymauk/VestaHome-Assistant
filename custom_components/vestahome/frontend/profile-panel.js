// Server-owned names: browser storage is never a successful persistence fallback.
import {UI_LABELS} from './board-labels.js';
import {dialogChrome} from './dialog-chrome.js';

export const PROFILE_TEXT=Object.freeze({name:'My Name',missing:'not set',prompt:'What name would you like to use?',help:'This name identifies your board actions. Changing it also updates the name shown on your earlier actions.',error:'Your name could not be loaded or saved.',invalid:'Enter your name, up to 100 characters without control characters.'});
export function validName(value){return typeof value==='string'&&value.trim().length>0&&[...value.trim()].length<=100&&!/[\u0000-\u001f\u007f-\u009f]/u.test(value.trim());}

export class ProfilePanel{
  constructor(panel){
    this.panel=panel;this.name='';this.generation=0;this.busy=false;
    this.row=document.createElement('div');this.row.className='profile-setting';
    this.row.innerHTML=`<label>${PROFILE_TEXT.name}</label><div data-profile-display><span data-profile-name></span> <button type="button" data-profile-edit>edit</button></div><div data-profile-editor hidden><input data-profile-input type="text" maxlength="100" aria-label="${PROFILE_TEXT.name}"><button type="button" data-profile-cancel>${UI_LABELS.Cancel}</button><button type="button" data-profile-save>${UI_LABELS.Save}</button></div><p data-profile-error class="error" role="alert"></p><hr>`;
    panel.q('.settings-application-controls').prepend(this.row);
    this.q('[data-profile-edit]').onclick=()=>this.edit();this.q('[data-profile-cancel]').onclick=()=>this.render();
    this.q('[data-profile-save]').onclick=()=>this.save(this.q('[data-profile-input]').value);
    this.q('[data-profile-input]').onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();this.save(event.target.value);}if(event.key==='Escape'){event.preventDefault();event.stopPropagation();this.render();}};
    this.render();this.load();
  }
  q(selector){return this.row.querySelector(selector);}
  render(){this.q('[data-profile-name]').textContent=this.name||PROFILE_TEXT.missing;this.q('[data-profile-display]').hidden=false;this.q('[data-profile-editor]').hidden=true;this.q('[data-profile-error]').textContent='';}
  edit(){if(this.busy)return;this.q('[data-profile-input]').value=this.name;this.q('[data-profile-display]').hidden=true;this.q('[data-profile-editor]').hidden=false;this.q('[data-profile-input]').focus();}
  async load(){
    const generation=++this.generation,hass=this.panel.workspace._hass;
    try{const result=await this.read(hass,generation);if(generation!==this.generation)return;if(typeof result?.name!=='string')throw Error();this.name=result.name;this.render();if(!this.name)this.prompt();}
    catch{if(generation===this.generation)this.q('[data-profile-error]').textContent=PROFILE_TEXT.error;}
  }
  async read(hass,generation){
    for(let attempt=0;attempt<5;attempt++){
      if(generation!==this.generation)return;
      try{return await hass.callWS({type:'vestahome/profile',action:'read'});}
      catch(error){if(!['profile_busy','library_busy'].includes(error?.code)||attempt===4)throw error;await new Promise(resolve=>setTimeout(resolve,150));}
    }
  }
  prompt(){
    if(this.dialog)return;
    const dialog=document.createElement('dialog');this.dialog=dialog;dialog.className='profile-dialog';dialog.setAttribute('aria-label',PROFILE_TEXT.name);
    dialog.innerHTML=`<h2>${PROFILE_TEXT.prompt}</h2><input type="text" maxlength="100" aria-label="${PROFILE_TEXT.name}"><p>${PROFILE_TEXT.help}</p><p class="error" role="alert"></p><footer><button type="button">${UI_LABELS.Save}</button></footer>`;
    this.panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
    dialog.querySelector('button').onclick=()=>this.save(dialog.querySelector('input').value);
    dialog.querySelector('input').onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();this.save(event.target.value);}};
    dialog.onclose=()=>{dialog.remove();if(this.dialog===dialog)this.dialog=null;};dialog.showModal();dialog.querySelector('input').focus();
  }
  async save(value){
    if(this.busy)return;
    const error=this.dialog?.querySelector('[role="alert"]')||this.q('[data-profile-error]');
    if(!validName(value)){error.textContent=PROFILE_TEXT.invalid;return;}
    const generation=this.generation,hass=this.panel.workspace._hass;this.busy=true;
    try{const result=await hass.callWS({type:'vestahome/profile',action:'save',name:value.trim()});if(generation!==this.generation)return;if(!validName(result?.name))throw Error();this.name=result.name;this.render();this.dialog?.close();}
    catch{if(generation===this.generation)error.textContent=PROFILE_TEXT.error;}
    finally{if(generation===this.generation)this.busy=false;}
  }
  disconnect(){this.generation++;this.busy=false;this.dialog?.close();}
}
