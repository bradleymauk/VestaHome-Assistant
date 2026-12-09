// Read-only native startup discovery. No command, original or publication is retried.
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,readCurrentNote,readNoteSnapshot} from './note-board-settings.js';

// Keep a startup check close to readiness, even on slower Core boots.
const DELAYS=[1000,2000,4000,8000,...Array(8).fill(10000)];
export const startupDenied=error=>['unauthorized','not_admin','auth_invalid'].includes(error?.code);
export function requestedStartupBoard(config,query,active,preferred){
  return config||(query===VIRTUAL_NOTE_WORKSPACE_TARGET_ID?null:query)||active||preferred;
}
export class WorkspaceStartupRecovery{
  constructor(workspace,clock={set:(fn,ms)=>setTimeout(fn,ms),clear:id=>clearTimeout(id)}){this.workspace=workspace;this.clock=clock;}
  stop(){this.initialRead?.cancelRead?.();const scope=this.scope;this.scope=null;if(scope){this.clock.clear(scope.timer);scope.cancelRead?.();}}
  async readInitial(hass){
    const owner={};this.initialRead=owner;
    try{return await this.read(owner,hass);}
    finally{if(this.initialRead===owner)this.initialRead=null;}
  }
  async preferredVirtualNote(hass, values, requireLegacyFavorite=true){
    const owner={};this.initialRead=owner;
    try{
      const note=readNoteSnapshot(await this.read(owner,hass,readCurrentNote),values);
      return note?.visible===true&&(!requireLegacyFavorite||note.favorite===true);
    }catch{return false;}
    finally{if(this.initialRead===owner)this.initialRead=null;}
  }
  async read(owner,hass,read=hass=>hass.callWS({type:'vestahome/capabilities'})){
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
    if(!w.isConnected||!initial&&(capabilities?.setup_status!=='setup_retry'||capabilities.boards.length||capabilities.note_boards?.length)||w.session.ready)return;
    const query=new URLSearchParams(globalThis.location?.search||'').get('entry_id')||'';
    this.scope={initial,capabilities,connection:w._hass?.connection,generation:w.loadGeneration,entry:w.entryId,config:w.config?.entry_id||'',query,attempt:0};
    this.schedule(this.scope);
  }
  valid(scope){
    const w=this.workspace;
    return this.scope===scope&&w.isConnected&&w.capabilities===scope.capabilities&&w._hass?.connection===scope.connection
      &&w.loadGeneration===scope.generation&&(w.entryId===scope.entry||Boolean(scope.adopted)&&w.entryId===scope.adopted)
      &&(w.config?.entry_id||'')===scope.config&&(new URLSearchParams(globalThis.location?.search||'').get('entry_id')||'')===scope.query;
  }
  blocksTargetAdoption(){
    const w=this.workspace,library=w.libraryPanel,typed=library?.boardPresentation;
    return w.editorSelectionPaused||library?.working||library?.client?.unresolved
      ||typed?.changing||typed?.client?.unresolved||library?.carouselMutations?.active
      ||library?.rotation?.pending||w.player?.active;
  }
  schedule(scope){
    if(!this.valid(scope)||scope.attempt>=DELAYS.length){if(this.scope===scope)this.stop();return;}
    scope.timer=this.clock.set(()=>this.tick(scope),DELAYS[scope.attempt++]);
  }
  async tick(scope){
    if(!this.valid(scope)){if(this.scope===scope)this.stop();return;}
    scope.timer=null;if(this.workspace.session.ready){this.stop();return;}
    if(scope.connection?.connected===false||this.blocksTargetAdoption()){this.schedule(scope);return;}
    try{
      const fresh=await this.read(scope,this.workspace._hass);
      if(!this.valid(scope)){if(this.scope===scope)this.stop();return;}
      if(!fresh){this.stop();return;}
      if(scope.connection?.connected===false){this.schedule(scope);return;}
      if(this.workspace.session.ready){this.stop();return;}if(this.blocksTargetAdoption()){this.schedule(scope);return;}
      if(scope.initial){await this.workspace.load(fresh);return;}
      const query=this.workspace.hasAttribute?.('workspace')?scope.query:null;
      if(!scope.config&&query===VIRTUAL_NOTE_WORKSPACE_TARGET_ID&&this.workspace._hass?.user?.is_admin===true
        &&(fresh.setup_status==='ready'||fresh.boards?.length||fresh.note_boards?.length)){
        await this.workspace.load(fresh);
        return;
      }
      const requested=requestedStartupBoard(scope.config,query,scope.entry,fresh.preferred_entry_id);
      if(requested===VIRTUAL_NOTE_STARTUP_ENTRY_ID&&this.workspace.hasAttribute?.('workspace')){
        await this.workspace.load(fresh);
        return;
      }
      const target=this.workspace.resolveStartupTarget(fresh,requested===VIRTUAL_NOTE_STARTUP_ENTRY_ID?null:requested);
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
