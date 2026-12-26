import {BoardSettingsClient} from './board-settings-client.js';
import {UI_LABELS} from './board-labels.js';
import {dialogChrome} from './dialog-chrome.js';
import {workspaceTargets} from './board-identity.js';
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from './note-board-settings.js';

// Startup preference only: no board selection, draft, native edit or publication.
export class LiveBoardFavorite {
  constructor(workspace){
    this.workspace=workspace;this.client=new BoardSettingsClient(()=>workspace.hass);this.busy=false;
    this.targetRevision=0;this.connectionEpoch=0;
    this.reviewActors=new Set();
    this.button=workspace.shadowRoot.querySelector('[data-favorite-board]');
    this.button.onclick=()=>this.needsReview?this.showFailure():this.save();
    this.sync();
  }
  get targetId(){
    const note=this.workspace.notePlayground;
    return note?.active?(note.physicalTarget?.entry_id??VIRTUAL_NOTE_STARTUP_ENTRY_ID):this.workspace.entryId;
  }
  sync(){
    const workspace=this.workspace,editor=workspace.notePlayground,note=editor?.active&&!editor.physicalTarget?editor:null;
    const target=this.targetId,favorite=Boolean(target)&&workspace.capabilities?.preferred_entry_id===target;
    if(this.observedTarget!==target){this.observedTarget=target;this.targetRevision++;}
    this.button.title=UI_LABELS.StartupBoard;
    this.button.setAttribute('aria-label',this.button.title);
    this.button.setAttribute('aria-pressed',String(favorite));
    const available=(!note||note.canBrowse&&note.snapshot?.visible===true)
      &&workspaceTargets(workspace).some(board=>board.entry_id===(note?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:target));
    this.button.disabled=this.busy||workspace.isConnected===false||workspace.hass?.connection?.connected===false||workspace.hass?.user?.is_admin!==true||!available;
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
    const epoch=this.connectionEpoch;
    this.busy=true;this.sync();let dispatched=false;
    try{
      const before=await this.client.readWorkspace();
      if(!current())return;
      if(before.recovery){this.reviewActors.add(actor);this.showFailure();return;}
      if(before.preferred_entry_id===target){this.adopt(before);return;}
      const request=this.client.setStartup(before,target);
      this.reviewActors.add(actor);dispatched=true;
      const result=await request;
      if(!current())return;
      this.reviewActors.delete(actor);this.adopt(result);
    }catch{
      if(!current())return;
      if(dispatched){this.client.uncertain=true;this.showFailure();}
    }
    finally{if(this.connectionEpoch===epoch){this.busy=false;this.sync();}}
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
    const epoch=this.connectionEpoch,check=this.dialog.querySelector('[data-check]');check.disabled=true;
    try{
      const result=await this.client.readWorkspace();
      if(!current())return;
      if(result.recovery){this.dialog.querySelector('[data-favorite-error]').textContent='Review the pending Board Settings save before changing the startup default.';return;}
      this.reviewActors.delete(actor);this.dialog.close();this.adopt(result);
    }
    catch{if(current())this.dialog.querySelector('[data-favorite-error]').textContent='The current startup default could not be verified. Check the connection and try this read again. Nothing was resent.';}
    finally{if(this.connectionEpoch===epoch){this.busy=false;check.disabled=false;this.sync();}}
  }
  disconnect(){
    this.targetRevision++;this.connectionEpoch++;this.busy=false;
    this.client.invalidate();
    if(this.dialog){this.dialog.querySelector('[data-check]').disabled=false;this.dialog.close();}
    this.sync();
  }
}
