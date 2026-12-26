import test from 'node:test';
import assert from 'node:assert/strict';
import {watchRefresh} from '../../custom_components/vestahome/frontend/refresh-subscription.js';

const settle=()=>new Promise(resolve=>setImmediate(resolve));
const held=()=>{let resolve;const promise=new Promise(yes=>resolve=yes);return {promise,resolve};};
class Connection{
  constructor(){this.connected=true;this.events=new Map();this.streams=[];this.acks=[];this.disposals=0;}
  addEventListener(name,handler){if(!this.events.has(name))this.events.set(name,new Set());this.events.get(name).add(handler);}
  removeEventListener(name,handler){this.events.get(name)?.delete(handler);}
  emit(name){for(const handler of [...this.events.get(name)||[]])handler();}
  async subscribeMessage(callback,request,options){this.streams.push({callback,request,options});return ()=>{this.disposals++;};}
  async sendMessagePromise(request){this.acks.push(request);}
  data(sequence,scopes=['history'],stream=this.streams.length-1){this.streams[stream].callback({version:1,subscription:17+stream,sequence:String(sequence),scopes});}
}
const workspace=connection=>({isConnected:true,hass:{connection},capabilities:{observation_version:1}});

test('Shared folder commits reach both product subscriptions once and skip unrelated views',async()=>{
  const clients=['library','note_library'].map(scope=>{
    const connection=new Connection(),reads=[];
    const active=watchRefresh(workspace(connection),{scope,read:()=>reads.push(scope)});
    const other=watchRefresh(workspace(connection),{scope:'history',read:()=>reads.push('history')});
    return {connection,reads,scope,active,other};
  });
  try{
    await settle();
    for(const [index,scopes] of [['library','note_library'],['note_library','library']].entries()){
      for(const {connection} of clients)connection.data(index+1,scopes);
      await settle();
      for(const {reads,scope} of clients)assert.deepEqual(reads.splice(0),[scope]);
    }
  }finally{
    for(const {active,other} of clients){active.stop();other.stop();}
  }
});

test('A replacement waits for asynchronous unsubscribe and ignores retired packets',async()=>{
  const connection=new Connection(),release=held();let attempts=0,active=false,reads=0,closed=0;
  connection.subscribeMessage=async callback=>{
    assert.equal(active,false);active=true;attempts++;connection.streams.push({callback});
    return async()=>{if(attempts===1)await release.promise;active=false;};
  };
  const first=watchRefresh(workspace(connection),{scope:'library',read(){}});await settle();first.stop();
  const second=watchRefresh(workspace(connection),{scope:'library',read:()=>reads++,closed:()=>closed++});await settle();
  assert.equal(attempts,1);release.resolve();await settle();assert.equal(attempts,2);
  connection.data(9,['library'],0);await settle();assert.equal(closed,0);assert.equal(reads,0);
  connection.data(1,['library'],1);await settle();assert.equal(reads,1);assert.equal(closed,0);
  second.stop();await settle();assert.equal(active,false);
});

test('A late failed ACK cannot close a newer verified subscription',async()=>{
  const connection=new Connection();let rejectAck,closed=0,reads=0;
  const ack=new Promise((_resolve,reject)=>rejectAck=reject);
  connection.sendMessagePromise=()=>ack;
  const first=watchRefresh(workspace(connection),{scope:'library',read(){}});await settle();
  connection.data(1,['library']);await settle();first.stop();
  const second=watchRefresh(workspace(connection),{scope:'library',read:()=>reads++,closed:()=>closed++});await settle();
  rejectAck(Error('retired ACK'));await settle();assert.equal(closed,0);
  connection.sendMessagePromise=async()=>{};connection.data(1,['library'],1);await settle();
  assert.equal(closed,0);assert.equal(reads,1);second.stop();
});

test('A declined quiet read waits for a new wake and retains the invalidation',async()=>{
  const connection=new Connection();
  let reads=0,admitted=false;
  const watch=watchRefresh(workspace(connection),{
    scope:'history',
    read:()=>++reads>=4||admitted
  });
  await settle();
  connection.data(1);
  await settle();
  assert.equal(reads,1);
  admitted=true;
  await watch.poke();
  assert.equal(reads,2);
  assert.equal(connection.acks.length,1);
  watch.stop();
});

test('A faulty panel cannot block sibling invalidation, ACK or disconnect cleanup',async()=>{
  const connection=new Connection();
  let healthyReads=0,healthyCloses=0,failedCloses=0;
  const failed=watchRefresh(workspace(connection),{
    scope:'history',read:()=>assert.fail('failed invalidation must not read'),
    invalidated:()=>{throw Error('synthetic panel fault');},
    closed:()=>{failedCloses++;throw Error('synthetic cleanup fault');}
  });
  const healthy=watchRefresh(workspace(connection),{
    scope:'history',read:()=>healthyReads++,closed:()=>healthyCloses++
  });
  await settle();
  connection.data(1);
  await settle();
  assert.equal(failedCloses,1);
  assert.equal(healthyReads,1);
  assert.equal(connection.acks.length,1);
  connection.emit('disconnected');
  assert.equal(healthyCloses,1);
  failed.stop();
  healthy.stop();
});

test('Cards/panels on one HA connection share one values-free stream; scope reads stay separate',async()=>{
  const connection=new Connection();let history=0,boards=0,notes=0;
  const first=watchRefresh(workspace(connection),{scope:'history',read:()=>history++});
  const second=watchRefresh(workspace(connection),{scope:'boards',read:()=>boards++});
  const note=watchRefresh(workspace(connection),{scope:'note_library',read:()=>notes++});await settle();
  assert.equal(connection.streams.length,1);assert.deepEqual(connection.streams[0].request,{type:'vestahome/observe',scopes:['library','schedules','history','boards','computers','note_library','note_history','note_schedules','note_current']});assert.deepEqual(connection.streams[0].options,{resubscribe:false});
  connection.data(1,['history']);await settle();assert.equal(history,1);assert.equal(boards,0);
  assert.deepEqual(connection.acks,[{type:'vestahome/observe_ack',subscription:17,sequence:'1'}]);
  connection.data(2,['note_library']);await settle();assert.equal(notes,1);assert.equal(boards,0);assert.equal(history,1);
  connection.data(3,['note_history']);await settle();assert.equal(notes,1);assert.equal(boards,0);assert.equal(history,1);
  note.stop();
  first.stop();assert.equal(connection.disposals,0);second.stop();assert.equal(connection.disposals,1);await settle();assert.equal(connection.events.get('ready').size,0);
});

test('Blocked drafts retain a dirty bit and ACK without reading; settlement starts one coalesced read',async()=>{
  const connection=new Connection(),gate=held();let blocked=true,reads=0;
  const watch=watchRefresh(workspace(connection),{scope:'schedules',blocked:()=>blocked,read:()=>{reads++;return gate.promise;}});await settle();
  connection.data(1,['schedules']);connection.data(2,['schedules']);await settle();assert.equal(reads,0);assert.equal(connection.acks.length,2);
  blocked=false;watch.poke();watch.poke();await settle();assert.equal(reads,1);
  connection.data(3,['schedules']);connection.data(4,['schedules']);await settle();assert.equal(reads,1);
  gate.resolve();await settle();assert.equal(reads,2);watch.stop();
});

test('Authority retirement clears immediately during a retained read and never starts a dirty follow-up',async()=>{
  const connection=new Connection(),gate=held();let reads=0,closed=[];
  const watch=watchRefresh(workspace(connection),{scope:'library',read:()=>{reads++;return gate.promise;},closed:reason=>closed.push(reason)});await settle();
  connection.data(1,['library']);await settle();connection.streams[0].callback({version:1,subscription:17,closed:true,reason:'authority_changed'});
  assert.deepEqual(closed,['authority_changed']);assert.equal(connection.disposals,1);
  connection.data(2,['library']);watch.poke();gate.resolve();await settle();assert.equal(reads,1);watch.stop();
});

test('Reconnect retires old callbacks and relies on a new initial invalidation snapshot',async()=>{
  const connection=new Connection();let reads=0,closed=0;
  const watch=watchRefresh(workspace(connection),{scope:'boards',read:()=>reads++,closed:()=>closed++});await settle();
  connection.data(1,['boards']);await settle();connection.connected=false;connection.emit('disconnected');assert.equal(closed,1);
  connection.connected=true;connection.emit('ready');await settle();assert.equal(connection.streams.length,2);
  connection.data(2,['boards'],0);await settle();assert.equal(reads,1);
  connection.data(1,['boards'],1);await settle();assert.equal(reads,2);assert.equal(connection.acks.at(-1).subscription,18);watch.stop();
});

test('Malformed, skipped, duplicate or foreign sequence packets retire instead of authorizing reads',async()=>{
  for(const bad of [{sequence:'0'},{sequence:'01'},{sequence:'3'},{scopes:['history','history']},{scopes:['secret']},{subscription:99},{extra:'payload'}, {closed:true,reason:'invented'}]){
    const connection=new Connection();let reads=0,closed=0;const watch=watchRefresh(workspace(connection),{scope:'history',read:()=>reads++,closed:()=>closed++});await settle();connection.data(1);await settle();
    connection.streams[0].callback({version:1,subscription:17,sequence:'2',scopes:['history'],...bad});await settle();assert.equal(closed,1,JSON.stringify(bad));assert.equal(reads,1);assert.equal(connection.acks.length,1);watch.stop();
  }
});

test('Pending subscription and retained read drain after final owner closes; no late read or ACK',async()=>{
  const connection=new Connection(),subscription=held();connection.subscribeMessage=async callback=>{connection.callback=callback;return subscription.promise;};
  let reads=0;const watch=watchRefresh(workspace(connection),{scope:'history',read:()=>reads++});await settle();watch.stop();subscription.resolve(()=>connection.disposals++);await settle();
  connection.callback({version:1,subscription:1,sequence:'1',scopes:['history']});await settle();assert.equal(connection.disposals,1);assert.equal(reads,0);assert.equal(connection.acks.length,0);
});

test('Supported but failed subscriptions fail closed without silently enabling polling',async()=>{
  const connection=new Connection();connection.subscribeMessage=async()=>{throw Error('synthetic unavailable');};let closed=0,reads=0;
  const watch=watchRefresh(workspace(connection),{scope:'history',read:()=>reads++,closed:()=>closed++});await settle();assert.equal(closed,1);assert.equal(reads,0);watch.poke();await settle();assert.equal(reads,0);watch.stop();
});

test('An unavailable observation capability never starts a timer or a subscription',async()=>{
  const originalSet=globalThis.setInterval;
  globalThis.setInterval=()=>assert.fail('Unexpected polling timer');
  try{const connection=new Connection(),view=workspace(connection);view.capabilities={};let reads=0;
    const watch=watchRefresh(view,{scope:'history',read:()=>reads++});watch.poke();await settle();assert.equal(reads,0);assert.equal(connection.streams.length,0);watch.stop();
  }finally{globalThis.setInterval=originalSet;}
});

test('Ready during pending subscription does not create a competing stream',async()=>{
  const connection=new Connection(),gate=held();let active=false,attempts=0;
  connection.subscribeMessage=async callback=>{attempts++;if(active)throw Error('one stream');active=true;connection.callback=callback;await gate.promise;return ()=>{active=false;};};
  const watch=watchRefresh(workspace(connection),{scope:'history',read(){}});await settle();connection.emit('ready');connection.emit('ready');await settle();assert.equal(attempts,1);
  gate.resolve();await settle();assert.equal(active,true);assert.equal(attempts,1);watch.stop();await settle();assert.equal(active,false);
});

test('Replacing the last owner drains its pending subscription before the replacement subscribes',async()=>{
  const connection=new Connection(),gate=held();let active=false,attempts=0,closed=0,reads=0;
  connection.subscribeMessage=async callback=>{attempts++;if(active)throw Error('one stream');active=true;connection.callback=callback;if(attempts===1)await gate.promise;return ()=>{active=false;};};
  const first=watchRefresh(workspace(connection),{scope:'history',read(){}});await settle();first.stop();
  const second=watchRefresh(workspace(connection),{scope:'history',read:()=>reads++,closed:()=>closed++});await settle();assert.equal(attempts,1);
  gate.resolve();await settle();assert.equal(attempts,2);assert.equal(active,true);assert.equal(closed,0);
  connection.callback({version:1,subscription:2,sequence:'1',scopes:['history']});await settle();assert.equal(reads,1);second.stop();
});

test('A dirty read discarded during a foreground action is retained until the action settles',async()=>{
  const connection=new Connection(),gate=held();let blocked=false,reads=0;
  const watch=watchRefresh(workspace(connection),{scope:'history',blocked:()=>blocked,read:async()=>{reads++;if(reads===1){await gate.promise;return false;}return true;}});await settle();connection.data(1);await settle();
  blocked=true;gate.resolve();await settle();assert.equal(reads,1);blocked=false;await watch.poke();assert.equal(reads,2);watch.stop();
});

test('A successful foreground snapshot can explicitly renew a failed stream without write replay',async()=>{
  const connection=new Connection();let reads=0;
  const watch=watchRefresh(workspace(connection),{scope:'history',read:()=>reads++});await settle();connection.streams[0].callback({version:1,subscription:17,closed:true,reason:'unavailable'});await settle();assert.equal(reads,0);
  watch.resume();await settle();assert.equal(connection.streams.length,2);connection.data(1,['history'],1);await settle();assert.equal(reads,1);watch.stop();
});

test('A hidden document ACKs invalidation but resumes the retained read only on visibility return',async()=>{
  const connection=new Connection(),view=workspace(connection);let changed,reads=0;
  view.ownerDocument={visibilityState:'hidden',addEventListener(_name,handler){changed=handler;},removeEventListener(){changed=null;}};
  const watch=watchRefresh(view,{scope:'history',read:()=>reads++});await settle();connection.data(1);await settle();assert.equal(reads,0);assert.equal(connection.acks.length,1);
  view.ownerDocument.visibilityState='visible';changed();await settle();assert.equal(reads,1);watch.stop();assert.equal(changed,null);
});

test('An invalidation can retire a prepared review immediately while the foreground action still owns the read lane',async()=>{
  const connection=new Connection();let working=true,reviews=0,reads=0;
  const watch=watchRefresh(workspace(connection),{scope:'library',blocked:()=>working,invalidated:()=>reviews++,read:()=>reads++});await settle();connection.data(1,['library']);await settle();assert.equal(reviews,1);assert.equal(reads,0);
  working=false;await watch.poke();assert.equal(reads,1);watch.stop();
});
