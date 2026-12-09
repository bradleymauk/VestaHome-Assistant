import test from 'node:test';
import assert from 'node:assert/strict';
import {CarouselMutations} from '../../custom_components/vestahome/frontend/carousel-mutations.js';

test('Carousel waits for one active write and holds five moves and five deletes in FIFO order',async()=>{
  const queue=new CarouselMutations(()=>{}),calls=[];
  let release;
  const hold=new Promise(resolve=>release=resolve);
  const item=(id,action,run=async()=>true)=>({id,type:'board',action,current:()=>true,run:async()=>{calls.push(id);return run();}});
  assert.equal(queue.enqueue(item('active','move',()=>hold)),true);
  for(let index=0;index<5;index++){
    assert.equal(queue.enqueue(item('move'+index,'move')),true);
    assert.equal(queue.enqueue(item('delete'+index,'delete')),true);
  }
  assert.equal(queue.enqueue(item('overflow move','move')),false);
  assert.equal(queue.enqueue(item('overflow delete','delete')),false);
  assert.equal(queue.enqueue(item('active','delete')),false);
  assert.equal(queue.enqueue(item('move0','delete')),false);
  assert.deepEqual(calls,['active']);release(true);await queue.task;
  assert.deepEqual(calls,['active',...Array.from({length:5},(_,i)=>['move'+i,'delete'+i]).flat()]);
  assert.equal(queue.active,null);assert.equal(queue.pending.length,0);
});

test('Carousel drops the waiting intents after an uncertain dispatch or a retired capture',async()=>{
  for(const scenario of ['unknown','stale']){
    const queue=new CarouselMutations(()=>{});let release;
    const hold=new Promise(resolve=>release=resolve),calls=[];
    queue.enqueue({id:'active',type:'rotation',action:'delete',current:()=>true,run:()=>hold});
    queue.enqueue({id:'next',type:'rotation',action:'move',current:()=>scenario!=='stale',run:async()=>{calls.push('next');return true;}});
    release(scenario!=='unknown');await queue.task;
    assert.deepEqual(calls,[]);assert.equal(queue.pending.length,0);assert.equal(queue.active,null);
  }
});
