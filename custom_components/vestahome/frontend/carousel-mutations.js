import {beginLibraryTiming} from './library-timing.js';
const WAITING_PER_ACTION=5;

// Admission holds only gestures. The existing writer owns prepare, execution
// and original recovery. Neither a queued nor a dispatched write is replayed.
export class CarouselMutations{
  constructor(changed,drained){this.changed=changed;this.drained=drained;this.pending=[];this.active=null;}
  notify(){const finish=beginLibraryTiming('queue-notify');try{this.changed();}finally{finish();}}
  contains(id){return this.active?.id===id||this.pending.some(item=>item.id===id);}
  canAccept(id,type,action){return !this.contains(id)
    &&this.pending.filter(item=>item.type===type&&item.action===action).length<WAITING_PER_ACTION;}
  clear(){this.pending.length=0;}
  enqueue(item){
    if(!this.canAccept(item.id,item.type,item.action))return false;
    this.pending.push(item);
    if(!this.active)this.task=this.drain();else this.notify();
    return true;
  }
  async drain(){
    const finish=beginLibraryTiming('queue');
    try{
      while(this.pending.length){
        this.active=this.pending.shift();this.notify();
        if(!this.active.current())break;
        const finishAction=beginLibraryTiming('queue-action');let completed;
        try{completed=await this.active.run();}finally{finishAction();}
        if(!completed)break;
      }
    }finally{this.clear();this.active=null;this.notify();const finishDrain=beginLibraryTiming('queue-drained');try{await this.drained?.();}finally{finishDrain();finish();}}
  }
}
