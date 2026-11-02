import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPolicyWatch} from '../custom_components/vestahome/frontend/library-policy-watch.js';

async function clock(run) {
  const set=globalThis.setTimeout,clear=globalThis.clearTimeout,queue=new Map();let next=0;
  globalThis.setTimeout=fn=>{queue.set(++next,fn);return next;};
  globalThis.clearTimeout=id=>queue.delete(id);
  try {await run({queue,tick(){const [id,fn]=queue.entries().next().value;queue.delete(id);return fn();}});}
  finally {globalThis.setTimeout=set;globalThis.clearTimeout=clear;}
}
test('Policy watch owns one timer/pending read and reschedules after a busy operation',()=>clock(async c=>{
  let busy=true,reads=0;const scope={generation:'1'};
  const watcher=new LibraryPolicyWatch({read:async()=>{reads++;return scope;},current:()=>true,blocked:()=>busy,revoked:()=>assert.fail('unchanged')});
  const context={epoch:1,session:1,scope};watcher.start(context);watcher.start({...context});assert.equal(c.queue.size,1);
  await c.tick();assert.equal(reads,0);busy=false;await c.tick();assert.equal(reads,1);assert.equal(c.queue.size,1);
  watcher.cancel();assert.equal(c.queue.size,0);
}));
test('Closed/reopened contexts ignore both late success and failure without cancelling the new timer',()=>clock(async c=>{
  for(const reject of [false,true]){
    let finish,fail;const response=new Promise((resolve,no)=>{finish=resolve;fail=no;});let invalidations=0;
    const watcher=new LibraryPolicyWatch({read:()=>response,current:()=>true,blocked:()=>false,revoked:()=>invalidations++});
    const scope={generation:'1'};watcher.start({epoch:1,session:1,scope});const old=c.tick();
    watcher.cancel();watcher.start({epoch:2,session:2,scope});
    if(reject)fail(Error('late'));else finish({generation:'2'});
    await old;assert.equal(invalidations,0);assert.equal(c.queue.size,1);watcher.cancel();
  }
}));
test('Changed policy revokes once and stops polling',()=>clock(async c=>{
  let calls=0;const watcher=new LibraryPolicyWatch({read:async()=>({generation:'2'}),current:()=>true,blocked:()=>false,revoked:()=>calls++});
  watcher.start({epoch:1,session:1,scope:{generation:'1'}});await c.tick();assert.equal(calls,1);assert.equal(c.queue.size,0);
}));
