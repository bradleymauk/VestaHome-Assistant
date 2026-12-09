import {BoardSettingsClient} from './board-settings-client.js';
import {UI_LABELS} from './board-labels.js';
import {dialogChrome} from './dialog-chrome.js';
import {visibleConfiguredTargets} from './board-identity.js';

// Startup preference only: no board selection, draft, native edit or publication.
export class LiveBoardFavorite {
  constructor(workspace){
    this.workspace=workspace;this.client=new BoardSettingsClient(()=>workspace.hass);this.busy=false;
    this.targetRevision=0;
    this.reviewActors=new Set();
    this.button=workspace.shadowRoot.querySelector('[data-favorite-board]');
    this.button.onclick=()=>{
      const note=this.workspace.notePlayground;
      if(note?.active&&!note.physicalTarget)return note.toggleFavorite();
      return this.needsReview?this.showFailure():this.save();
    };
    this.sync();
  }
  get targetId(){
    const note=this.workspace.notePlayground;
    return note?.active?(note.physicalTarget?.entry_id??null):this.workspace.entryId;
  }
  sync(){
    const workspace=this.workspace,editor=workspace.notePlayground,note=editor?.active&&!editor.physicalTarget?editor:null;
    const target=this.targetId,favorite=note?note.canBrowse&&note.snapshot?.favorite===true:Boolean(target)&&workspace.capabilities?.preferred_entry_id===target;
    if(this.observedTarget!==target){this.observedTarget=target;this.targetRevision++;}
    this.button.title=note?(favorite?UI_LABELS.NoteRemoveFavorite:UI_LABELS.NoteFavorite):UI_LABELS.StartupBoard;
    this.button.setAttribute('aria-label',this.button.title);
    this.button.setAttribute('aria-pressed',String(favorite));
    this.button.disabled=note?!note.canChangeFavorite:this.busy||workspace.isConnected===false||workspace.hass?.connection?.connected===false||workspace.hass?.user?.is_admin!==true||!visibleConfiguredTargets(workspace.capabilities).some(board=>board.entry_id===target);
    if(this.dialog?.open&&!this.needsReview)this.dialog.close();
  }
  get needsReview(){
    const user=this.workspace.hass?.user;
    return user?.is_admin===true&&this.reviewActors.has(user.id);
  }
  capture(){
    const {connection,user}=this.workspace.hass??{},target=this.targetId;
    const actor=user?.id,administrator=user?.is_admin,revision=this.targetRevision,load=this.workspace.loadGeneration;
    return {actor, target, current:()=>{
      const latest=this.workspace.hass;
      return this.workspace.isConnected!==false&&connection===latest?.connection&&connection?.connected!==false
        &&actor===latest?.user?.id&&administrator===latest?.user?.is_admin&&target===this.targetId
        &&revision===this.targetRevision&&load===this.workspace.loadGeneration;
    }};
  }
  adopt(result){this.workspace.capabilities={...this.workspace.capabilities,preferred_entry_id:result.preferred_entry_id};this.sync();}
  async save(){
    this.sync();const {actor,target,current}=this.capture();if(!actor||!target||this.button.disabled||this.needsReview)return;
    this.busy=true;this.sync();let dispatched=false;
    try{
      const before=await this.client.read();
      if(!current())return;
      if(!before.boards.some(board=>board.entry_id===target&&board.available))throw new Error('board_settings_changed');
      if(before.preferred_entry_id===target){this.adopt(before);return;}
      const appearances=before.boards.map(board=>({entry_id:board.entry_id,appearance:board.appearance}));
      this.reviewActors.add(actor);dispatched=true;
      const result=await this.client.save({revision:before.revision,preferred_entry_id:target,appearances});
      if(!current())return;
      if(result.preferred_entry_id!==target||BigInt(result.revision)!==BigInt(before.revision)+1n||JSON.stringify(result.boards.map(board=>({entry_id:board.entry_id,appearance:board.appearance})))!==JSON.stringify(appearances))throw new Error('board_settings_changed');
      this.reviewActors.delete(actor);this.adopt(result);
    }catch{
      if(!current())return;
      if(dispatched){this.client.uncertain=true;this.showFailure();}
    }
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
    if(this.busy||!this.needsReview)return;const {actor,current}=this.capture();this.busy=true;this.sync();
    const check=this.dialog.querySelector('[data-check]');check.disabled=true;
    try{const result=await this.client.read();if(current()){this.reviewActors.delete(actor);this.dialog.close();this.adopt(result);}}
    catch{if(current())this.dialog.querySelector('[data-favorite-error]').textContent='The current startup default could not be verified. Check the connection and try this read again. Nothing was resent.';}
    finally{this.busy=false;check.disabled=false;this.sync();}
  }
  disconnect(){this.targetRevision++;this.client.invalidate();this.dialog?.close();this.sync();}
}
