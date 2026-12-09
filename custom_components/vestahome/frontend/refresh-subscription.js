const SCOPES=Object.freeze(['library','schedules','history','boards','computers','note_library','note_history','note_schedules','note_current']);
const connections=new WeakMap();
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join()===keys.slice().sort().join();
const counter=value=>typeof value==='string'&&/^[1-9][0-9]{0,18}$/.test(value)&&BigInt(value)<2n**63n;
const dispose=unsubscribe=>{try{return Promise.resolve(unsubscribe?.()).catch(()=>{});}catch{return Promise.resolve();}};

// One values-free subscription per HA connection, shared by cards and panels.
// ACK means each listener retained a dirty bit, never that a write is permitted.
class RefreshConnection{
  constructor(connection){
    this.connection=connection;this.listeners=new Set();this.epoch=0;
    this.lost=()=>{this.retire();for(const listener of [...this.listeners])listener.closed('unavailable');};
    this.ready=()=>this.subscribe();
    connection.addEventListener?.('disconnected',this.lost);connection.addEventListener?.('ready',this.ready);
  }
  retire(){this.epoch++;this.drain=Promise.all([this.drain,dispose(this.unsubscribe)]);this.unsubscribe=null;this.subscription=null;this.sequence=0n;}
  close(reason){this.failed=true;this.retire();for(const listener of [...this.listeners])listener.closed(reason);}
  async subscribe(){
    if(this.subscribing){this.restart=true;return this.subscribing;}
    if(this.unsubscribe)return;
    this.retire();this.failed=false;const epoch=this.epoch;
    let finish;this.subscribing=new Promise(resolve=>finish=resolve);
    try{
      await this.drain;if(epoch!==this.epoch)return;
      const unsubscribe=await this.connection.subscribeMessage(event=>this.accept(event,epoch),{type:'vestahome/observe',scopes:SCOPES.slice()},{resubscribe:false});
      if(epoch!==this.epoch)await dispose(unsubscribe);else this.unsubscribe=unsubscribe;
    }catch{if(epoch===this.epoch)this.close('unavailable');}
    finally{this.subscribing=null;finish();if(this.restart){this.restart=false;if(this.listeners.size&&this.connection.connected!==false)this.subscribe();}this.cleanup();}
  }
  accept(event,epoch){
    if(epoch!==this.epoch||this.connection.connected===false)return;
    const terminal=event?.closed===true;
    if(!exact(event,terminal?['version','subscription','closed','reason']:['version','subscription','sequence','scopes'])||event.version!==1||!Number.isSafeInteger(event.subscription)||event.subscription<1||this.subscription!==null&&this.subscription!==event.subscription){this.close('unavailable');return;}
    this.subscription=event.subscription;
    if(terminal){this.close(['authority_changed','unavailable'].includes(event.reason)?event.reason:'unavailable');return;}
    if(!counter(event.sequence)||BigInt(event.sequence)!==this.sequence+1n||!Array.isArray(event.scopes)||!event.scopes.length||new Set(event.scopes).size!==event.scopes.length||event.scopes.some(scope=>!SCOPES.includes(scope))){this.close('unavailable');return;}
    this.sequence=BigInt(event.sequence);
    for(const listener of [...this.listeners]){
      if(this.listeners.has(listener)&&event.scopes.some(scope=>listener.scopes.includes(scope)))listener.invalidate();
    }
    Promise.resolve().then(()=>{if(epoch===this.epoch)return this.connection.sendMessagePromise({type:'vestahome/observe_ack',subscription:event.subscription,sequence:event.sequence});}).catch(()=>{if(epoch===this.epoch)this.close('unavailable');});
  }
  remove(listener){
    this.listeners.delete(listener);if(this.listeners.size)return;
    this.retire();this.restart=false;this.cleanup();
  }
  cleanup(){
    if(this.listeners.size||this.subscribing)return;
    const epoch=this.epoch;
    Promise.resolve(this.drain).then(()=>{if(this.listeners.size||this.subscribing||epoch!==this.epoch)return;this.connection.removeEventListener?.('disconnected',this.lost);this.connection.removeEventListener?.('ready',this.ready);if(connections.get(this.connection)===this)connections.delete(this.connection);});
  }
}

// The view owns authorized reads, drafts, failures and foreground drainage.
// A blocked/invisible view retains its dirty bit; poke after its action settles.
export function watchRefresh(workspace,{scope,read,blocked=()=>false,closed=()=>{},invalidated=()=>{},retryDelay=0}){
  const scopes=Array.isArray(scope)?[...scope]:[scope];
  if(!scopes.length||scopes.some(value=>!SCOPES.includes(value)))throw new Error('Invalid refresh scope.');
  const connection=(workspace.hass||workspace._hass)?.connection;
  const hidden=()=>workspace.ownerDocument?.visibilityState==='hidden';
  let stopped=false,suspended=false,dirty=false,task=null,hub;
  let retries=0,retryTimer;
  const resetRetry=()=>{if(retryTimer!==undefined)clearTimeout(retryTimer);retryTimer=undefined;retries=0;};
  const watcher={scopes,closed:reason=>{
    if(stopped)return;
    resetRetry();suspended=true;dirty=true;
    try{closed(reason);}catch{/* A panel failure cannot interrupt shared cleanup. */}
  },invalidate(){
    if(stopped)return;
    try{invalidated();resetRetry();suspended=false;dirty=true;return watcher.poke();}
    catch{watcher.closed('unavailable');}
  },
    poke(){
      if(stopped||suspended||!dirty||task||retryTimer!==undefined||blocked()||hidden()||workspace.isConnected===false||connection?.connected===false)return task;
      dirty=false;
      let deferred=false;
      task=Promise.resolve().then(async()=>{
        if(stopped||suspended||blocked()||hidden()){deferred=true;return;}
        deferred=await read()===false||blocked()||hidden();
      }).catch(()=>{watcher.closed('unavailable');}).finally(()=>{
        task=null;
        const signaled=dirty;
        dirty=!stopped&&(signaled||deferred);
        // A declined read retains its work until a new signal or an explicit wake.
        if(signaled)watcher.poke();
        else if(dirty&&!suspended&&retryDelay>0&&retries<2&&!blocked()&&!hidden()){
          retries++;
          retryTimer=setTimeout(()=>{retryTimer=undefined;watcher.poke();},retryDelay);
        }
        else if(!dirty)resetRetry();
      });
      return task;
    },
    drain:()=>task,
    retry(){if(!stopped){resetRetry();dirty=true;return watcher.poke();}},
    resume(){if(!stopped&&hub?.failed)hub.subscribe();},
    stop(){resetRetry();stopped=true;dirty=false;workspace.ownerDocument?.removeEventListener?.('visibilitychange',visible);hub?.remove(watcher);}
  };
  const visible=()=>watcher.poke();workspace.ownerDocument?.addEventListener?.('visibilitychange',visible);
  if(connection&&workspace.capabilities?.observation_version===1){
    hub=connections.get(connection);if(!hub){hub=new RefreshConnection(connection);connections.set(connection,hub);}hub.listeners.add(watcher);if(hub.failed||!hub.unsubscribe)hub.subscribe();else if(hub.sequence>0n)watcher.invalidate();
  }
  return watcher;
}
