// Read-only native startup discovery. No command, original or publication is retried.
// Keep a startup check close to readiness, even on slower Core boots.
const DELAYS=[1000,2000,4000,8000,...Array(8).fill(10000)];
export const startupDenied=error=>['unauthorized','not_admin','auth_invalid'].includes(error?.code);
export class WorkspaceStartupRecovery{
  constructor(workspace,clock={set:(fn,ms)=>setTimeout(fn,ms),clear:id=>clearTimeout(id)}){this.workspace=workspace;this.clock=clock;}
  stop(){this.initialRead?.cancelRead?.();const scope=this.scope;this.scope=null;if(scope){this.clock.clear(scope.timer);scope.cancelRead?.();}}
  async readInitial(hass){
    const owner={};this.initialRead=owner;
    try{return await this.read(owner,hass);}
    finally{if(this.initialRead===owner)this.initialRead=null;}
  }
  async read(owner,hass){
    let timer;
    try{
      const timeout=new Promise((_,reject)=>{
        owner.cancelRead=()=>{this.clock.clear(timer);reject(new Error('Workspace discovery interrupted.'));};
        timer=this.clock.set(owner.cancelRead,15000);
      });
      return await Promise.race([hass.callWS({type:'vestahome/capabilities'}),timeout]);
    }finally{this.clock.clear(timer);owner.cancelRead=null;}
  }
  start(){
    this.stop();const w=this.workspace,capabilities=w.capabilities;
    const initial=w.workspaceFailure==='reconnecting';
    if(!w.isConnected||!initial&&(capabilities?.setup_status!=='setup_retry'||capabilities.boards.length)||w.session.ready)return;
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
  busy(){const w=this.workspace;return w.libraryPanel?.working||w.libraryPanel?.client?.unresolved||w.libraryPanel?.carouselMutations?.active||w.libraryPanel?.rotation?.pending||w.player?.active;}
  schedule(scope){
    if(!this.valid(scope)||scope.attempt>=DELAYS.length){if(this.scope===scope)this.stop();return;}
    scope.timer=this.clock.set(()=>this.tick(scope),DELAYS[scope.attempt++]);
  }
  async tick(scope){
    if(!this.valid(scope)){if(this.scope===scope)this.stop();return;}
    scope.timer=null;if(this.workspace.session.ready){this.stop();return;}
    if(scope.connection?.connected===false||this.busy()){this.schedule(scope);return;}
    try{
      const fresh=await this.read(scope,this.workspace._hass);
      if(!this.valid(scope)){if(this.scope===scope)this.stop();return;}
      if(!fresh){this.stop();return;}
      if(scope.connection?.connected===false){this.schedule(scope);return;}
      if(this.workspace.session.ready){this.stop();return;}if(this.busy()){this.schedule(scope);return;}
      if(scope.initial){await this.workspace.load(fresh);return;}
      const requested=scope.config||scope.entry||scope.query||fresh.preferred_entry_id;
      const matches=requested?fresh.boards.filter(row=>row.entry_id===requested):fresh.boards.slice(0,1);
      if(matches.length===1){
        scope.adopted=matches[0].entry_id;
        await this.workspace.adoptStartupBoard(fresh,matches[0],()=>this.valid(scope)&&scope.connection?.connected!==false);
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
