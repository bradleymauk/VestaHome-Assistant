import {BoardSettingsClient} from './board-settings-client.js';
import {UI_LABELS} from './board-labels.js';
import {dialogChrome} from './dialog-chrome.js';

// Startup preference only: no board selection, draft, native edit or publication.
export class LiveBoardFavorite {
  constructor(workspace){
    this.workspace=workspace;this.client=new BoardSettingsClient(()=>workspace.hass);this.busy=false;
    this.button=workspace.shadowRoot.querySelector('[data-favorite-board]');
    this.button.title=UI_LABELS.StartupBoard;this.button.setAttribute('aria-label',UI_LABELS.StartupBoard);
    this.button.onclick=()=>this.client.uncertain?this.showFailure():this.save();this.sync();
  }
  sync(){
    const workspace=this.workspace;
    this.button.disabled=this.busy||workspace.isConnected===false||workspace.hass?.connection?.connected===false||workspace.hass?.user?.is_admin!==true||!workspace.capabilities?.boards?.some(board=>board.entry_id===workspace.entryId);
    this.button.setAttribute('aria-pressed',String(Boolean(workspace.entryId)&&workspace.capabilities?.preferred_entry_id===workspace.entryId));
  }
  current(connection){return this.workspace.isConnected!==false&&connection===this.workspace.hass?.connection&&connection?.connected!==false;}
  adopt(result){this.workspace.capabilities={...this.workspace.capabilities,preferred_entry_id:result.preferred_entry_id};this.sync();}
  async save(){
    this.sync();if(this.button.disabled||this.client.uncertain)return;
    const target=this.workspace.entryId,connection=this.workspace.hass.connection;this.busy=true;this.sync();
    try{
      const before=await this.client.read();
      if(!this.current(connection)||this.workspace.entryId!==target)return;
      if(!before.boards.some(board=>board.entry_id===target&&board.available))throw new Error('board_settings_changed');
      if(before.preferred_entry_id===target){this.adopt(before);return;}
      const appearances=before.boards.map(board=>({entry_id:board.entry_id,appearance:board.appearance}));
      const result=await this.client.save({revision:before.revision,preferred_entry_id:target,appearances});
      if(!this.current(connection))return;
      if(result.preferred_entry_id!==target||BigInt(result.revision)!==BigInt(before.revision)+1n||JSON.stringify(result.boards.map(board=>({entry_id:board.entry_id,appearance:board.appearance})))!==JSON.stringify(appearances))throw new Error('board_settings_changed');
      this.adopt(result);
    }catch{if(this.current(connection)){this.client.uncertain=true;this.showFailure();}}
    finally{this.busy=false;this.sync();}
  }
  showFailure(){
    if(!this.dialog){
      const dialog=document.createElement('dialog');dialog.className='favorite-review';
      dialog.setAttribute('aria-label',UI_LABELS.StartupBoard);
      dialog.innerHTML=`<h2>${UI_LABELS.StartupBoard}</h2><p data-favorite-error role="alert">The startup default was not confirmed. Check the current setting before trying again. Nothing will be resent.</p><footer><button type="button" data-cancel>${UI_LABELS.Close}</button><button type="button" data-check class="primary">Check current setting</button></footer>`;
      dialog.querySelector('[data-cancel]').onclick=()=>dialog.close();dialog.querySelector('[data-check]').onclick=()=>this.check();
      dialog.addEventListener('close',()=>{if(this.workspace.isConnected)this.button.focus();});
      this.workspace.shadowRoot.append(dialog);dialogChrome(dialog,'[data-cancel]');this.dialog=dialog;
    }
    if(this.workspace.isConnected&&!this.dialog.open){this.dialog.showModal();this.dialog.querySelector('[data-check]').focus();}
  }
  async check(){
    if(this.busy)return;const connection=this.workspace.hass?.connection;this.busy=true;this.sync();
    const check=this.dialog.querySelector('[data-check]');check.disabled=true;
    try{const result=await this.client.read();if(this.current(connection)){this.adopt(result);this.dialog.close();}}
    catch{if(this.current(connection))this.dialog.querySelector('[data-favorite-error]').textContent='The current startup default could not be verified. Check the connection and try this read again. Nothing was resent.';}
    finally{this.busy=false;check.disabled=false;this.sync();}
  }
  disconnect(){this.client.invalidate();this.dialog?.close();this.sync();}
}
