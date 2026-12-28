import {watchRefresh} from './refresh-subscription.js';

// Owns subscription reads and one bounded contention retry. The catalog
// replaces its scope on navigation. Continuous lists keep a subscription
// and capture the currently visible window at the start of each read.
export class LibraryPolicyWatch {
  constructor({read,current,blocked,revoked,changed,workspace,scope,invalidated,subscribe,contentBlocked=blocked,validateDeferred=async()=>{}}) {
    this.read=read;this.current=current;this.blocked=blocked;this.revoked=revoked;this.changed=changed;
    this.ticket=0;this.timer=null;this.pending=false;this.context=null;this.busyFailures=0;
    this.subscribe=subscribe??(options=>workspace?.capabilities?.observation_version===1
      ?watchRefresh(workspace,{scope,invalidated,retryDelay:250,...options}):null);
    this.contentBlocked=contentBlocked;
    this.validateDeferred=validateDeferred;
  }
  start(context) {
    const old=this.context;
    if(old&&old.epoch===context.epoch&&old.session===context.session&&old.scope===context.scope){this.subscription?.resume();return;}
    this.cancel();this.context=context;const ticket=this.ticket;
    this.subscription=this.subscribe?.({read:()=>this.poll(ticket,context),blocked:()=>!this.valid(ticket,context)||this.blocked(),closed:reason=>{if(this.valid(ticket,context)){this.cancel();this.revoked({phase:'subscription',reason});}}});
  }
  cancel() {
    this.ticket++;if(this.timer!==null)clearTimeout(this.timer);
    this.subscription?.stop();this.subscription=null;this.deferred=null;
    this.timer=null;this.context=null;this.pending=false;this.busyFailures=0;
  }
  async drain(){try{if(this.context?.window)await this.subscription?.drain?.();await this.reading;await this.validation;}catch{/* The policy owner handles revocation; no write is retried. */}}
  valid(ticket,context) {return ticket===this.ticket&&this.context===context&&this.current(context);}
  poke(){
    const deferred=this.deferred;
    if(this.pending)return;
    if(deferred&&this.valid(deferred.ticket,deferred.context)&&!this.contentBlocked()){
      this.cancel();const refreshTicket=this.ticket;
      // A late failure belongs to this refresh, not a replacement verified view.
      Promise.resolve(this.changed(deferred.context,deferred.policy)).catch(error=>{
        if(this.ticket===refreshTicket)this.revoked({phase:'deferred-refresh',reason:error?.code});
      });return;
    }
    if(deferred&&!deferred.validated&&this.valid(deferred.ticket,deferred.context)&&!this.blocked()){this.poll(deferred.ticket,deferred.context);return;}
    this.subscription?.poke();
  }
  retry(ticket,context) {
    if(!this.valid(ticket,context)||this.pending||!this.subscription)return;
    this.timer=setTimeout(()=>{this.timer=null;this.subscription?.retry();},1000);
  }
  async poll(ticket,context) {
    if(!this.valid(ticket,context)||this.pending)return;
    if(this.timer!==null){clearTimeout(this.timer);this.timer=null;}
    if(this.blocked())return false;
    this.pending=true;
    let reading;
    try {
      const scope=context.window?context.window():context.scope;
      if(!scope)return await this.changed(context);
      reading=this.read();this.reading=reading;
      const policy=await reading;
      if(!this.valid(ticket,context))return;
      if(context.window&&scope!==context.window())return false;
      this.busyFailures=0;
      const authority=scope.authority??(scope.collection?{collection:scope.collection,policy_revision:scope.revision}:null);
      if(authority&&(policy.collection!==authority.collection||policy.policy_revision!==authority.policy_revision)){this.cancel();this.revoked({phase:'policy',reason:'authority_changed'});return;}
      const observed=context.observedGeneration?.()??scope.generation;
      if(policy.generation!==observed){
        if(authority&&this.changed){
          // A retained catalog may defer this specific page. A moving window
          // needs a fresh read after the action, using the subscription's dirty bit.
          if(!context.window&&this.contentBlocked()){
            const deferred=this.deferred={ticket,context,policy,validated:false};
            if(!this.blocked()){
              const validation=this.validation=this.validateDeferred(context,policy);
              try{await validation;if(this.valid(ticket,context))deferred.validated=true;}
              finally{if(this.validation===validation)this.validation=null;}
            }
            if(this.valid(ticket,context))this.pending=false;
            return;
          }
          if(this.blocked()){this.pending=false;return false;}
          if(!context.window)this.cancel();
          return await this.changed(context,policy);
        }else{this.cancel();this.revoked({phase:'policy',reason:'missing_authority'});}
        return;
      }
      this.pending=false;
    } catch(error) {
      if(!this.valid(ticket,context))return;
      if(['stale_page','stale_generation'].includes(error?.code)){
        // A moving generation cannot authorize the retained draft. Retry
        // the visibility read or finish the ordinary refresh when it unlocks.
        this.pending=false;this.retry(ticket,context);return false;
      }
      // A single exhausted contention window is not evidence of revocation.
      // Keep the verified view for one scheduled probe; repeated failures still
      // fail closed and fresh server authority remains mandatory for writes.
      if(error?.code==='library_busy'&&++this.busyFailures<2){this.pending=false;this.retry(ticket,context);return;}
      this.cancel();this.revoked({phase:'policy',reason:error?.code});
    }finally{
      if(this.reading===reading)this.reading=null;
      if(context.window&&this.valid(ticket,context))this.pending=false;
    }
  }
}
