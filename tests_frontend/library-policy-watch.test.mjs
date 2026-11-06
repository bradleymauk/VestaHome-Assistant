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

test('One exhausted busy probe keeps the verified view; repeated failure closes it',()=>clock(async c=>{
  let revoked=0,busy=true;const scope={generation:'1',authority:{collection:'same',policy_revision:'2'}};
  const watcher=new LibraryPolicyWatch({read:async()=>{if(busy)throw {code:'library_busy'};return {...scope,...scope.authority};},current:()=>true,blocked:()=>false,revoked:()=>revoked++});
  watcher.start({epoch:1,session:1,scope});await c.tick();assert.equal(revoked,0);assert.equal(c.queue.size,1);
  busy=false;await c.tick();assert.equal(revoked,0);assert.equal(c.queue.size,1);
  busy=true;await c.tick();assert.equal(revoked,0);await c.tick();assert.equal(revoked,1);assert.equal(c.queue.size,0);
}));

test('One hundred reconnect/read-retirement cycles retain only the current timer and drain without stale revocation',()=>clock(async c=>{
  let release,revoked=0;const authority={collection:'collection',policy_revision:'7'},watcher=new LibraryPolicyWatch({read:()=>new Promise(resolve=>release=resolve),current:()=>true,blocked:()=>false,revoked:()=>revoked++});
  for(let index=0;index<100;index++){
    watcher.start({epoch:index*2,session:index*2,scope:{generation:'1',authority}});assert.equal(c.queue.size,1);const old=c.tick(),finish=release;watcher.cancel();watcher.start({epoch:index*2+1,session:index*2+1,scope:{generation:'1',authority}});assert.equal(c.queue.size,1);finish({generation:'2',...authority});await old;assert.equal(revoked,0);assert.equal(c.queue.size,1);watcher.cancel();await watcher.drain();assert.equal(c.queue.size,0);assert.equal(watcher.reading,null);
  }
}));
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

test('A proven content change refreshes once; a busy action defers only content refresh, never authority retirement',()=>clock(async c=>{
  for(const authorityChanged of [false,true]){
    let finish,busy=false,refreshes=0,revocations=0;
    const authority={collection:'collection',policy_revision:'7'},watcher=new LibraryPolicyWatch({read:()=>new Promise(resolve=>{finish=resolve;}),current:()=>true,blocked:()=>busy,revoked:()=>revocations++,changed:()=>refreshes++});
    watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});const pending=c.tick();busy=true;finish({generation:'2',collection:'collection',policy_revision:authorityChanged?'8':'7'});await pending;
    assert.equal(refreshes,0);assert.equal(revocations,authorityChanged?1:0);assert.equal(c.queue.size,authorityChanged?0:1);
    if(!authorityChanged){busy=false;watcher.read=async()=>({generation:'2',...authority});await c.tick();assert.equal(refreshes,1);assert.equal(c.queue.size,0);}watcher.cancel();
  }
}));

test('A late retired read cannot erase the current connection read that mutation admission must drain',()=>clock(async c=>{
  let finishOld,finishNew,reads=0;const authority={collection:'collection',policy_revision:'7'};
  const watcher=new LibraryPolicyWatch({read:()=>new Promise(resolve=>{if(++reads===1)finishOld=resolve;else finishNew=resolve;}),current:()=>true,blocked:()=>false,revoked:()=>assert.fail('Unchanged authority revoked')});
  watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});const old=c.tick();watcher.cancel();watcher.start({epoch:2,session:2,scope:{generation:'1',authority}});const current=c.tick(),reading=watcher.reading;
  finishOld({generation:'1',...authority});await old;assert.equal(watcher.reading,reading);
  let drained=false;const drain=watcher.drain().then(()=>{drained=true;});await Promise.resolve();assert.equal(drained,false);finishNew({generation:'1',...authority});await current;await drain;assert.equal(drained,true);assert.equal(c.queue.size,1);watcher.cancel();
}));

test('Push content changes defer behind a dirty editor while terminal authority retirement remains immediate',async()=>{
  for(const terminal of [false,true]){
    let hooks,dirty=true,changes=0,revoked=0,stops=0;
    const authority={collection:'collection',policy_revision:'7'},watcher=new LibraryPolicyWatch({read:async()=>({...authority,generation:'2'}),current:()=>true,blocked:()=>false,contentBlocked:()=>dirty,changed:()=>changes++,revoked:()=>revoked++,subscribe:value=>{hooks=value;return {stop:()=>stops++,poke(){},resume(){}};}});
    watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});await hooks.read();assert.equal(changes,0);assert.equal(revoked,0);
    if(terminal)hooks.closed();else{dirty=false;watcher.poke();await Promise.resolve();}
    assert.equal(changes,terminal?0:1);assert.equal(revoked,terminal?1:0);assert.equal(stops,1);watcher.cancel();
  }
});

test('Deferred visibility validation remains drained through foreground admission and terminal retirement',async()=>{
  let hooks,finish,revoked=0,changed=0;
  const authority={collection:'collection',policy_revision:'7'},validation=new Promise(resolve=>finish=resolve);
  const watcher=new LibraryPolicyWatch({read:async()=>({...authority,generation:'2'}),current:()=>true,blocked:()=>false,contentBlocked:()=>true,validateDeferred:()=>validation,changed:()=>changed++,revoked:()=>revoked++,subscribe:value=>{hooks=value;return {stop(){},poke(){},resume(){}};}});
  watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});const observation=hooks.read();await Promise.resolve();await Promise.resolve();
  let drained=false;const drain=watcher.drain().then(()=>drained=true);await Promise.resolve();assert.equal(drained,false);
  hooks.closed();assert.equal(revoked,1);finish();await Promise.all([observation,drain]);assert.equal(changed,0);assert.equal(watcher.validation,null);
});
