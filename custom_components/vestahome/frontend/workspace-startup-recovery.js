// Read-only native startup discovery. No command, original or publication is retried.
import {resolveRosterTarget,readBoardCapabilities,visibleConfiguredTargets,workspaceTargets} from './board-identity.js';
import {captureBrowserAuthority} from './record-read-scope.js';
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,noteBoardIdentity,readVerifiedSnapshot} from './note-board-settings.js';

// Keep a startup check close to readiness, even on slower Core boots.
const DELAYS=[1000,...Array(47).fill(2000)]; // Keep the 95-second retry window.
export const startupDenied=error=>['unauthorized','not_admin','auth_invalid'].includes(error?.code);
const entryQuery=()=>new URLSearchParams(globalThis.location?.search||'').get('entry_id')||'';

export async function selectEditorFallback(workspace,targets=workspaceTargets(workspace)){
  const recovery=workspace.startupRecovery??=new WorkspaceStartupRecovery(workspace);
  const choice=recovery.resolve(workspace.capabilities,targets);
  const {target,snapshot}=choice?.then?await choice??{}:choice;
  if(target&&!workspace.entryId)await workspace.selectEditorTarget(target.entry_id,{fallback:true,verifiedFallback:snapshot});
}
export class WorkspaceStartupRecovery{
  constructor(workspace,clock={set:(fn,ms)=>setTimeout(fn,ms),clear:id=>clearTimeout(id)}){this.workspace=workspace;this.clock=clock;}
  stop(){this.initialRead?.cancelRead?.();const scope=this.scope;this.scope=null;if(scope){this.clock.clear(scope.timer);scope.cancelRead?.();}}
  resolve(capabilities,fallback){
    const w=this.workspace,query=entryQuery(),link=w.hasAttribute?.('workspace')&&query!==this.consumedLink&&query;
    const preferred=capabilities.preferred_entry_id;
    const entry=!fallback&&(w.config?.entry_id||link||w.entryId||(preferred!==VIRTUAL_NOTE_STARTUP_ENTRY_ID&&preferred));
    if(w.dashboardTarget)return {target:w.dashboardTarget(capabilities,entry)};
    // A pinned snapshot opens exactly that observer. Only the observer's verified
    // Current can expose a frame or enable actions. Never redirect a pinned link.
    if(entry===VIRTUAL_NOTE_WORKSPACE_TARGET_ID&&w.hasAttribute?.('workspace')&&w.notePlayground?.available){
      if(link===entry)this.consumedLink=link;
      return {target:noteBoardIdentity()};
    }
    const target=resolveRosterTarget(fallback??visibleConfiguredTargets(capabilities),entry,preferred);
    return !entry&&(target?.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID||preferred===VIRTUAL_NOTE_STARTUP_ENTRY_ID)
      ?this.verifiedChoice(capabilities,query):{target};
  }
  async verifiedChoice(capabilities,query){
    const w=this.workspace,hass=w._hass??w.hass,note=w.notePlayground,authority=captureBrowserAuthority(hass);
    const generation=w.loadGeneration,previous=w.capabilities,retained=w.entryId;
    const snapshot=note?.available?await this.readVirtualNote(hass,note.values):null;
    if(!w.isConnected||w.capabilities!==previous||w.loadGeneration!==generation||!authority(w._hass??w.hass)
      ||w.notePlayground!==note||w.entryId!==retained||entryQuery()!==query)return;
    const rows=snapshot?.visible?workspaceTargets(w,snapshot,capabilities):visibleConfiguredTargets(capabilities);
    return {target:resolveRosterTarget(rows,null,capabilities.preferred_entry_id),snapshot};
  }
  async readInitial(hass,read){
    const owner={};this.initialRead=owner;
    try{return await this.read(owner,hass,read);}
    finally{if(this.initialRead===owner)this.initialRead=null;}
  }
  async readVirtualNote(hass, values){
    try{return await this.readInitial(hass,value=>readVerifiedSnapshot(value,values));}
    catch{return null;}
  }
  async read(owner,hass,read=readBoardCapabilities){
    let timer;
    try{
      const timeout=new Promise((_,reject)=>{
        owner.cancelRead=()=>{this.clock.clear(timer);reject(new Error('Workspace discovery interrupted.'));};
        timer=this.clock.set(owner.cancelRead,15000);
      });
      return await Promise.race([read(hass),timeout]);
    }finally{this.clock.clear(timer);owner.cancelRead=null;}
  }
  start(){
    this.stop();const w=this.workspace,capabilities=w.capabilities;
    const initial=w.workspaceFailure==='reconnecting';
    if(!w.isConnected||!initial&&(capabilities?.setup_status!=='setup_retry'||capabilities.boards.length)||w.currentSession.ready)return;
    const query=entryQuery();
    this.scope={initial,capabilities,connection:w._hass?.connection,generation:w.loadGeneration,entry:w.entryId,config:w.config?.entry_id||'',query,attempt:0};
    this.schedule(this.scope);
  }
  valid(scope){
    const w=this.workspace;
    return this.scope===scope&&w.isConnected&&w.capabilities===scope.capabilities&&w._hass?.connection===scope.connection
      &&w.loadGeneration===scope.generation&&(w.entryId===scope.entry||Boolean(scope.adopted)&&w.entryId===scope.adopted)
      &&(w.config?.entry_id||'')===scope.config&&entryQuery()===scope.query;
  }
  blocksTargetAdoption(){
    const w=this.workspace,library=w.libraryPanel;
    return w.editorSelectionPaused||library?.working||library?.client?.unresolved
      ||[...library?.clients?.values()??[]].some(client=>client.unresolved)||library?.carouselMutations?.active
      ||library?.rotation?.pending||w.player?.active;
  }
  schedule(scope){
    if(!this.valid(scope)||scope.attempt>=DELAYS.length){if(this.scope===scope)this.stop();return;}
    scope.timer=this.clock.set(()=>this.tick(scope),DELAYS[scope.attempt++]);
  }
  async tick(scope){
    if(!this.valid(scope)){if(this.scope===scope)this.stop();return;}
    scope.timer=null;if(this.workspace.currentSession.ready){this.stop();return;}
    if(scope.connection?.connected===false||this.blocksTargetAdoption()){this.schedule(scope);return;}
    try{
      const fresh=await this.read(scope,this.workspace._hass);
      if(!this.valid(scope)){if(this.scope===scope)this.stop();return;}
      if(!fresh){this.stop();return;}
      if(scope.connection?.connected===false){this.schedule(scope);return;}
      if(this.workspace.currentSession.ready){this.stop();return;}if(this.blocksTargetAdoption()){this.schedule(scope);return;}
      if(scope.initial){await this.workspace.load(fresh);return;}
      const choice=await this.resolve(fresh);
      if(!this.valid(scope)||!choice||scope.connection?.connected===false||this.blocksTargetAdoption()){
        this.schedule(scope);return;
      }
      const {target}=choice;
      if(target){
        scope.adopted=target.entry_id;
        await this.workspace.adoptStartupBoard(fresh,target,()=>this.valid(scope)&&scope.connection?.connected!==false);
        if(this.scope===scope)this.stop();return;
      }
      if(fresh.setup_status!=='setup_retry'){
        this.workspace.workspaceFailure=['setup_error','not_configured'].includes(fresh.setup_status)?fresh.setup_status:'setup_error';
        this.workspace.syncWorkspaceError?.();this.stop();return;
      }
      this.schedule(scope);
    }catch(error){
      if(this.valid(scope)&&!startupDenied(error))this.schedule(scope);
      else if(this.scope===scope){
        if(startupDenied(error)){this.workspace.workspaceFailure='setup_error';this.workspace.syncWorkspaceError?.();}
        this.stop();
      }
    }
  }
}
