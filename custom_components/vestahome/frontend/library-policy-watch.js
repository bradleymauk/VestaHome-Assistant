// Owns the timer and pending reply, never DOM or private Library records.
export class LibraryPolicyWatch {
  constructor({read,current,blocked,revoked,changed}) {
    this.read=read;this.current=current;this.blocked=blocked;this.revoked=revoked;this.changed=changed;
    this.ticket=0;this.timer=null;this.pending=false;this.context=null;this.busyFailures=0;
  }
  start(context) {
    const old=this.context;
    if(old&&old.epoch===context.epoch&&old.session===context.session&&old.scope===context.scope)return;
    this.cancel();this.context=context;this.schedule(this.ticket,context);
  }
  cancel() {
    this.ticket++;if(this.timer!==null)clearTimeout(this.timer);
    this.timer=null;this.context=null;this.pending=false;this.busyFailures=0;
  }
  async drain(){try{await this.reading;}catch{/* The policy owner handles revocation; no write is retried. */}}
  valid(ticket,context) {return ticket===this.ticket&&this.context===context&&this.current(context);}
  schedule(ticket,context) {
    if(!this.valid(ticket,context))return;
    this.timer=setTimeout(()=>this.poll(ticket,context),1000);
  }
  async poll(ticket,context) {
    if(!this.valid(ticket,context))return;
    this.timer=null;
    if(this.blocked()){this.schedule(ticket,context);return;}
    this.pending=true;
    let reading;
    try {
      reading=this.read();this.reading=reading;
      const policy=await reading;
      if(!this.valid(ticket,context))return;
      this.busyFailures=0;
      const authority=context.scope.authority;
      if(authority&&(policy.collection!==authority.collection||policy.policy_revision!==authority.policy_revision)){this.cancel();this.revoked();return;}
      if(policy.generation!==context.scope.generation){
        if(authority&&this.changed){
          if(this.blocked()){this.pending=false;this.schedule(ticket,context);return;}
          this.cancel();await this.changed(context,policy);
        }else{this.cancel();this.revoked();}
        return;
      }
      this.pending=false;this.schedule(ticket,context);
    } catch(error) {
      if(!this.valid(ticket,context))return;
      // A single exhausted contention window is not evidence of revocation.
      // Keep the verified view for one scheduled probe; repeated failures still
      // fail closed and fresh server authority remains mandatory for writes.
      if(error?.code==='library_busy'&&++this.busyFailures<2){this.pending=false;this.schedule(ticket,context);return;}
      this.cancel();this.revoked();
    }finally{if(this.reading===reading)this.reading=null;}
  }
}
