import test from 'node:test';
import assert from 'node:assert/strict';
import {WorkspaceStartupRecovery} from '../../custom_components/vestahome/frontend/workspace-startup-recovery.js';
import {VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

function fixture(){
  const timers=new Map(),adopted=[];let sequence=0,reads=0;
  const clock={set:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clear:id=>timers.delete(id)};
  const w={isConnected:true,entryId:undefined,loadGeneration:1,session:{ready:false},capabilities:{boards:[],setup_status:'setup_retry'},_hass:{connection:{connected:true},callWS:async request=>{assert.equal(request.type,'vestahome/capabilities');reads++;return {boards:[{entry_id:'native',product:'Flagship'}],setup_status:'ready',preferred_entry_id:'native'};}},async adoptStartupBoard(fresh,entry,valid){assert.ok(valid());adopted.push(entry.entry_id);this.entryId=entry.entry_id;assert.ok(valid());}};
  w.currentSession=w.session;
  const recovery=new WorkspaceStartupRecovery(w,clock);
  return {w,recovery,timers,adopted,get reads(){return reads;},step(){const [id,timer]=timers.entries().next().value;timers.delete(id);return timer.fn();}};
}
test('Startup discovery repairs only exact fresh target without rebuilding the editor',async()=>{
  const f=fixture(),cap=f.w.capabilities;f.recovery.start();assert.equal(f.timers.size,1);await f.step();assert.deepEqual(f.adopted,['native']);assert.equal(f.w.capabilities,cap);assert.equal(f.timers.size,0);assert.equal(f.reads,1);
  for(const status of ['ready','setup_error','not_configured']){const g=fixture();g.w.capabilities.setup_status=status;g.recovery.start();assert.equal(g.timers.size,0);}
  const g=fixture();g.w.config={entry_id:'missing',product:'Flagship'};g.recovery.start();await g.step();assert.deepEqual(g.adopted,[]);assert.equal(g.timers.size,0);
});
test('A ready snapshot selection stops startup discovery even when its unused stream is idle',async()=>{
  const f=fixture();
  f.recovery.start();
  f.w.currentSession={ready:true};
  await f.step();
  f.recovery.start();
  assert.equal(f.timers.size,0);
  assert.equal(f.reads,0);
});
test('Virtual Note startup verifies visibility and retires a held read',async()=>{
  const f=fixture(),hass=f.w._hass,values=new Set(['Blank']);
  hass.user={id:'synthetic-admin',is_admin:true};
  const bits=Array.from({length:3},()=>Array(15).fill('Blank'));
  const response={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,frame:{version:1,rows:3,columns:15,bits}};
  hass.callWS=async request=>{
    assert.deepEqual(request,{type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID});
    return response;
  };
  assert.equal((await f.recovery.readVirtualNote(hass,values)).visible,true);
  response.visible=false;
  assert.equal((await f.recovery.readVirtualNote(hass,values)).visible,false);
  let release;
  hass.callWS=()=>new Promise(resolve=>release=resolve);
  const held=f.recovery.readVirtualNote(hass,values);
  f.recovery.stop();
  release({...response,visible:true});
  assert.equal(await held,null);
  assert.equal(f.timers.size,0);
});
test('Recovery follows the explicit workspace link before the cached target',async()=>{
  const original=Object.getOwnPropertyDescriptor(globalThis,'location');
  try{
    for(const query of ['linked',VIRTUAL_NOTE_WORKSPACE_TARGET_ID]){
      globalThis.location={search:new URLSearchParams({entry_id:query}).toString()};
      const f=fixture();f.w.entryId='cached';f.w.hasAttribute=()=>true;
      f.w._hass.user={is_admin:true};
      const fresh={boards:[{entry_id:'cached',product:'Flagship'},{entry_id:'linked',product:'Flagship'}],setup_status:'ready'};
      f.w.notePlayground={available:true,values:new Set(['Blank'])};
      f.w._hass.callWS=async request=>request.type==='vestahome/capabilities'?fresh:{
        target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,
        frame:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))},
      };
      f.w.load=async()=>assert.fail('retry must reuse the editor');
      f.recovery.start();await f.step();
      assert.deepEqual(f.adopted,[query]);
      assert.equal(f.timers.size,0);
    }
  }finally{
    if(original)Object.defineProperty(globalThis,'location',original);
    else delete globalThis.location;
  }
});
test('Startup discovery retires late connection, generation, target and original changes',async()=>{
  for(const mode of ['connection','generation','target','closed','original','working','note-original','publishing']){
    const f=fixture();let release;f.w._hass.callWS=()=>new Promise(resolve=>release=resolve);f.recovery.start();const task=f.step();
    if(mode==='connection')f.w._hass.connection={connected:true};if(mode==='generation')f.w.loadGeneration++;if(mode==='target')f.w.entryId='new';if(mode==='closed'){f.w.isConnected=false;f.recovery.stop();}if(mode==='original')f.w.libraryPanel={client:{unresolved:true}};if(mode==='working')f.w.libraryPanel={working:true};
    if(mode==='note-original')f.w.libraryPanel={clients:new Map([['Note',{unresolved:true}]])};
    if(mode==='publishing')f.w.editorSelectionPaused=true;
    release({boards:[{entry_id:'native',product:'Flagship'}],setup_status:'ready'});await task;assert.deepEqual(f.adopted,[]);f.recovery.stop();assert.equal(f.timers.size,0);
  }
});
test('Startup recovery discovers readiness on a slow boot without a manual reload',async()=>{
  const f=fixture();let elapsed=0;
  f.w._hass.callWS=async()=>elapsed>=71000
    ?{boards:[{entry_id:'native',product:'Flagship'}],setup_status:'ready',preferred_entry_id:'native'}
    :{boards:[],setup_status:'setup_retry'};
  f.recovery.start();
  while(f.timers.size){elapsed+=[...f.timers.values()][0].ms;await f.step();}
  assert.equal(elapsed,71000);
  assert.deepEqual(f.adopted,['native']);
});

test('Startup discovery waits for the same Home Assistant connection to reconnect',async()=>{
  const f=fixture(),connection=f.w._hass.connection;
  f.recovery.start();
  connection.connected=false;
  await f.step();
  assert.equal(f.reads,0);
  assert.equal(f.timers.size,1);
  connection.connected=true;
  await f.step();
  assert.deepEqual(f.adopted,['native']);
  assert.equal(f.reads,1);
  assert.equal(f.timers.size,0);
});

test('Startup retry budget, denied reads and held-read deadline are bounded',async()=>{
  const f=fixture();let reads=0,elapsed=0;
  f.w._hass.callWS=async()=>{reads++;return {boards:[],setup_status:'setup_retry'};};
  f.recovery.start();
  while(f.timers.size){const delay=[...f.timers.values()][0].ms;assert.ok(delay<=2000);elapsed+=delay;await f.step();}
  assert.equal(reads,48);assert.equal(elapsed,95000);
  const denied=fixture();denied.w._hass.callWS=async()=>{throw {code:'unauthorized'};};denied.recovery.start();await denied.step();assert.equal(denied.timers.size,0);assert.deepEqual(denied.adopted,[]);
  const held=fixture();let release;held.w._hass.callWS=()=>new Promise(resolve=>release=resolve);held.recovery.start();const task=held.step();assert.equal([...held.timers.values()][0].ms,15000);await held.step();await task;release({boards:[{entry_id:'native',product:'Flagship'}],setup_status:'ready'});await Promise.resolve();assert.deepEqual(held.adopted,[]);assert.equal(held.timers.size,1);held.recovery.stop();
});

test('Initial capabilities failure and timeout recover without an existing workspace snapshot',async()=>{
  const f=fixture(),draft={};f.w.draft=draft;f.w.capabilities=null;
  f.w._hass.callWS=()=>new Promise(()=>{});
  const read=f.recovery.readInitial(f.w._hass),rejected=assert.rejects(read,/interrupted/);
  await f.step();await rejected;
  f.w.workspaceFailure='reconnecting';
  const fresh={boards:[{entry_id:'native',product:'Flagship'},{entry_id:'desk',product:'Note'}],setup_status:'ready'};
  let requests=0,adopted;
  f.w._hass.callWS=async()=>{if(++requests===1)throw Error('Home Assistant reconnecting');return fresh;};
  f.w.load=async value=>{adopted=value;f.recovery.stop();};
  f.recovery.start();await f.step();assert.equal(f.timers.size,1);await f.step();
  assert.deepEqual(adopted,fresh);
  assert.equal(f.w.draft,draft);assert.equal(requests,2);assert.equal(f.timers.size,0);
});

test('A retired held startup reply cannot clear or populate its replacement owner',async()=>{
  const f=fixture();let oldRelease,newRelease;f.w._hass.callWS=()=>new Promise(resolve=>oldRelease=resolve);f.recovery.start();const oldTask=f.step();
  f.w.loadGeneration++;f.w._hass.callWS=()=>new Promise(resolve=>newRelease=resolve);f.recovery.start();const current=f.recovery.scope,newTask=f.step();await oldTask;
  assert.equal(f.recovery.scope,current);oldRelease({boards:[{entry_id:'old',product:'Flagship'}],setup_status:'ready'});await Promise.resolve();assert.deepEqual(f.adopted,[]);
  newRelease({boards:[{entry_id:'native',product:'Flagship'}],setup_status:'ready'});await newTask;assert.deepEqual(f.adopted,['native']);assert.equal(f.timers.size,0);
});
