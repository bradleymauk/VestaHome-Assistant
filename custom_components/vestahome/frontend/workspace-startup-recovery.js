// Read-only native startup discovery. No command, original or publication is retried.
const DELAYS=[1000,2000,4000,8000,15000,30000];
export class WorkspaceStartupRecovery{
  constructor(workspace,clock={set:(fn,ms)=>setTimeout(fn,ms),clear:id=>clearTimeout(id)}){this.workspace=workspace;this.clock=clock;}
  stop(){const scope=this.scope;this.scope=null;if(scope){this.clock.clear(scope.timer);this.clock.clear(scope.deadline);scope.cancelRead?.();}}
  start(){
    this.stop();const w=this.workspace,capabilities=w.capabilities;
    if(!w.isConnected||capabilities?.setup_status!=='setup_retry'||capabilities.boards.length||w.session.ready)return;
    const query=new URLSearchParams(globalThis.location?.search||'').get('entry_id')||'';
    this.scope={capabilities,connection:w._hass?.connection,generation:w.loadGeneration,entry:w.entryId,config:w.config?.entry_id||'',query,attempt:0};
    this.schedule(this.scope);
  }
  valid(scope){
    const w=this.workspace;
    return this.scope===scope&&w.isConnected&&w.capabilities===scope.capabilities&&w._hass?.connection===scope.connection&&scope.connection?.connected!==false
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
    scope.timer=null;if(this.workspace.session.ready){this.stop();return;}if(this.busy()){this.schedule(scope);return;}
    try{
      const retired=new Promise(resolve=>{scope.cancelRead=()=>resolve(null);scope.deadline=this.clock.set(scope.cancelRead,15000);});
      const fresh=await Promise.race([this.workspace._hass.callWS({type:'vestahome/capabilities'}),retired]);
      this.clock.clear(scope.deadline);scope.cancelRead=null;
      if(!this.valid(scope))return;
      if(!fresh){this.stop();return;}
      if(this.workspace.session.ready){this.stop();return;}if(this.busy()){this.schedule(scope);return;}
      const requested=scope.config||scope.entry||scope.query||fresh.preferred_entry_id;
      const matches=requested?fresh.boards.filter(row=>row.entry_id===requested):fresh.boards.slice(0,1);
      if(matches.length===1){
        scope.adopted=matches[0].entry_id;
        await this.workspace.adoptStartupBoard(fresh,matches[0],()=>this.valid(scope));
        if(this.scope===scope)this.stop();return;
      }
      if(fresh.setup_status!=='setup_retry'){
        this.workspace.workspaceFailure=['setup_error','not_configured'].includes(fresh.setup_status)?fresh.setup_status:'setup_error';
        this.workspace.syncWorkspaceError?.();this.stop();return;
      }
      this.schedule(scope);
    }catch{if(this.scope===scope)this.stop();}
  }
}
