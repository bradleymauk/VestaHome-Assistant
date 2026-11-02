// Owns the timer and pending reply, never DOM or private Library records.
export class LibraryPolicyWatch {
  constructor({read,current,blocked,revoked}) {
    this.read=read;this.current=current;this.blocked=blocked;this.revoked=revoked;
    this.ticket=0;this.timer=null;this.pending=false;this.context=null;
  }
  start(context) {
    const old=this.context;
    if(old&&old.epoch===context.epoch&&old.session===context.session&&old.scope===context.scope)return;
    this.cancel();this.context=context;this.schedule(this.ticket,context);
  }
  cancel() {
    this.ticket++;if(this.timer!==null)clearTimeout(this.timer);
    this.timer=null;this.context=null;this.pending=false;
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
    try {
      const reading=this.read();this.reading=reading;
      const policy=await reading;
      if(!this.valid(ticket,context))return;
      if(policy.generation!==context.scope.generation){this.cancel();this.revoked();return;}
      this.pending=false;this.schedule(ticket,context);
    } catch {
      if(!this.valid(ticket,context))return;
      this.cancel();this.revoked();
    }finally{this.reading=null;}
  }
}
