import {noteBoardIdentity} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {captureScheduleScope,SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {recordNode} from './record-test-dom.mjs';

const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};
function fixture(){
  const nodes=new Map(),button=close=>({dataset:{},disabled:false,matches:()=>close}),close=button(true),action=button(false),events=[];
  const node=()=>{const value=recordNode(),replace=value.replaceChildren.bind(value);value.replaceChildren=(...children)=>{replace(...children);events.push('clear rows');};return value;};
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{epoch:1,working:false,selectedId:'selected',page:{connected:true,state:'ready',store_id:'store',generation:'1',policy_revision:'1',entries:[],targets:[],time_zone:'UTC'},workspace:{isConnected:true,_hass:{connection:{}}},client:{connected:true,generation:1,busy:false,pending:null,writer:{pending:null},reader:{clear:()=>events.push('clear reader')}}});
  panel.dialog={open:true,querySelectorAll:()=>[close,action]};panel.edit={open:false,querySelectorAll:()=>[],querySelector:()=>panel.q('error')};panel.confirm={open:false};
  panel.q=key=>{if(!nodes.has(key))nodes.set(key,node());return nodes.get(key);};panel.syncConnected=()=>events.push('sync');panel.refreshFocus=()=>({focus:()=>events.push('focus')});
  panel.workspace.capabilities={display:{}};panel.connectedWatch={resume(){},poke(){}};
  panel.adopt(structuredClone(panel.page));panel.selectedId='selected';events.length=0;
  panel.client.list=async()=>structuredClone(panel.page);return {panel,action,events};
}

test('Unchanged Schedule observation never enters foreground working or pulses action controls',async()=>{
  const {panel,action,events}=fixture(),scope=panel.page;const held=deferred();let reads=0;
  panel.client.list=()=>{reads++;return held.promise;};const observation=panel.observe();
  assert.equal(panel.working,false);assert.equal(action.disabled,false);assert.equal(panel.workDrain,panel.observation);
  panel.observe();assert.equal(reads,1);held.resolve(structuredClone(scope));await observation;
  assert.equal(panel.page,scope);assert.equal(panel.selectedId,'selected');assert.equal(action.disabled,false);assert.deepEqual(events,[]);assert.equal(panel.workDrain,null);
});

test('Schedule refresh waiting on another read cannot cross user or connection changes',async()=>{
  for(const change of ['user','connection','close']){
    const {panel}=fixture(),held=deferred();
    panel.workDrain=held.promise;
    panel.workspace._hass.user={id:'first'};
    let reads=0;
    panel.client.list=()=>{reads++;return structuredClone(panel.page);};
    const refresh=panel.refresh();
    if(change==='user')panel.workspace._hass.user={id:'second'};
    else if(change==='connection')panel.workspace._hass.connection={};
    else panel.dialog.open=false;
    held.resolve();await refresh;
    assert.equal(reads,0,change);
  }
});

test('A held explicit Schedule refresh locks active commands without changing their appearance',async()=>{
  const {panel,action}=fixture(),held=deferred(),started=deferred();
  const unavailable={dataset:{scheduleReadOnly:'true'},disabled:true,matches:()=>false};
  const controls=[action,unavailable];
  panel.dialog.querySelectorAll=selector=>selector==='button:not(:disabled)'?controls.filter(button=>!button.disabled):controls;
  panel.client.list=()=>{started.resolve();return held.promise;};
  const refresh=panel.refresh();
  await started.promise;
  assert.equal(action.disabled,true);
  assert.equal(action.dataset.retainedReadControl,'');
  assert.equal(unavailable.dataset.retainedReadControl,undefined);
  held.resolve(structuredClone(panel.page));await refresh;
  assert.equal(action.disabled,false);
  assert.equal(action.dataset.retainedReadControl,undefined);
  assert.equal(unavailable.disabled,true);
});

test('A Schedule action drains an existing observation and suppresses its stale adoption',async()=>{
  const {panel,action}=fixture(),held=deferred(),scope=panel.page;let calls=0;
  panel.client.list=()=>held.promise;const observation=panel.observe();
  const operation=panel.run(async()=>{calls++;assert.equal(panel.page,scope);return null;});
  assert.equal(panel.working,true);assert.equal(action.disabled,true);assert.equal(calls,0);
  held.resolve({...scope,generation:'2'});await Promise.all([observation,operation]);
  assert.equal(calls,1);assert.equal(panel.page,scope);assert.equal(panel.working,false);assert.equal(action.disabled,false);assert.equal(panel.workDrain,null);
});

test('Late Schedule observations cannot replace retired sessions, selections, drafts or confirmations',async()=>{
  for(const mode of ['epoch','connection','actor','generation','selection','page','editor','confirmation','pending','disconnected']){
    const {panel}=fixture(),held=deferred(),scope=panel.page;let adoptions=0;
    panel.client.list=()=>held.promise;panel.adopt=()=>adoptions++;const observation=panel.observe();
    if(mode==='epoch')panel.epoch++;if(mode==='connection')panel.workspace._hass.connection={};if(mode==='generation')panel.client.generation++;
    if(mode==='actor')panel.workspace._hass.user={id:'replacement',is_admin:true};
    if(mode==='selection')panel.selectedId='another';if(mode==='page')panel.page={...scope};if(mode==='editor')panel.edit.open=true;
    if(mode==='confirmation')panel.confirm.open=true;if(mode==='pending')panel.client.pending={};if(mode==='disconnected')panel.workspace.isConnected=false;
    held.resolve({...scope,generation:'2'});await observation;assert.equal(adoptions,0,mode);assert.equal(panel.workDrain,null,mode);
  }
});

test('Blocked Schedule owners never start observation or replay pending writes',async()=>{
  for(const mode of ['working','busy','closed','editor','confirmation','pending','legacy','disconnected']){
    const {panel}=fixture();let calls=0;panel.client.list=async()=>{calls++;return panel.page;};
    if(mode==='working')panel.working=true;if(mode==='busy')panel.client.busy=true;if(mode==='closed')panel.dialog.open=false;if(mode==='editor')panel.edit.open=true;
    if(mode==='confirmation')panel.confirm.open=true;if(mode==='pending')panel.client.pending={operation:'uncertain'};if(mode==='legacy')panel.page.connected=false;if(mode==='disconnected')panel.workspace.isConnected=false;
    const pending=panel.client.pending;await panel.observe();assert.equal(calls,0,mode);assert.equal(panel.client.pending,pending,mode);
  }
});

test('A genuine Schedule read failure invalidates the view while preserving the existing recovery policy',async()=>{
  const {panel,events}=fixture();panel.client.list=async()=>{throw new Error('synthetic unavailable');};
  await panel.observe();assert.equal(panel.page,null);assert.equal(panel.working,false);assert.equal(panel.readFailed,true);
  assert.ok(events.includes('clear reader'));assert.match(panel.q('[data-status]').textContent,/Shared schedules are unavailable/);assert.equal(panel.workDrain,null);
});

test('A superseded Schedule list leaves the admitted rows, selection and recovery state intact',async()=>{
  const {panel,action,events}=fixture(),page=panel.page;
  panel.client.list=async()=>{throw {code:'connected_schedule_read_superseded'};};
  await panel.observe();
  await panel.refresh();
  assert.equal(panel.page,page);
  assert.equal(panel.selectedId,'selected');
  assert.equal(action.disabled,false);
  assert.ok(!events.some(event=>event.startsWith('clear')));
  assert.equal(panel.q('[data-status]').textContent,'');
});

test('A held Schedule display proof cannot settle a failed read after navigation',async()=>{
  const {panel,events}=fixture(),held=deferred(),entered=deferred();
  panel.client.list=async()=>{throw new Error('synthetic read failure');};
  panel.client.verifyScheduleDisplay=async()=>{entered.resolve();return held.promise;};
  const read=panel.observe();
  await entered.promise;
  const replacement={...panel.page,generation:'2'};
  panel.epoch++;
  panel.adopt(replacement);
  events.length=0;
  held.resolve(true);
  assert.equal(await read,false);
  assert.equal(panel.page,replacement);assert.equal(panel.readFailed,false);assert.deepEqual(events,[]);
});

test('A native Schedule action error keeps the editor while a list error retires it',async()=>{
  const {panel}=fixture(),scope=panel.page;
  panel.client.connected=false;panel.edit.open=true;
  panel.edit.close=()=>{panel.edit.open=false;};
  panel.confirm.close=()=>{panel.confirm.open=false;};
  const draft=panel.capture={scope};
  const error=Object.assign(new Error('synthetic unavailable'),{code:'schedules_unavailable'});
  await panel.run(async()=>{throw error;});
  assert.equal(panel.page,scope);assert.equal(panel.capture,draft);assert.equal(panel.edit.open,true);
  panel.client.list=async()=>{throw error;};
  await panel.refresh();
  assert.equal(panel.page,null);assert.equal(panel.capture,null);assert.equal(panel.edit.open,false);
});

test('Queued Schedule actions cannot dispatch after connection retirement',async()=>{
  for(const mode of ['connection','generation','epoch','closed']){
    const {panel}=fixture(),held=deferred();let calls=0;panel.client.list=()=>held.promise;
    const observation=panel.observe(),scope=panel.page,operation=panel.run(async()=>{calls++;return null;});
    if(mode==='connection')panel.workspace._hass.connection={};if(mode==='generation')panel.client.generation++;if(mode==='epoch')panel.epoch++;if(mode==='closed')panel.dialog.open=false;
    held.resolve(scope);await Promise.all([observation,operation]);assert.equal(calls,0,mode);assert.equal(panel.working,false,mode);assert.equal(panel.workDrain,null,mode);
  }
});


test('Note Schedule observation shares one read lifetime across Boards and Rotations',async()=>{
  const {panel,action}=fixture(),held=deferred();
  panel.connectedWatch.stop=()=>{};
  panel.scheduleScope=captureScheduleScope(noteBoardIdentity());
  panel.client.pendingNoteSchedule=null;
  const reads=[];
  panel.workspace.notePlayground={available:true};
  panel.client.list=({includeVirtual})=>{reads.push(includeVirtual);return held.promise;};
  const page={note:true,state:'ready',store_id:'note',generation:3,entries:[],targets:[]};
  panel.adopt(page);
  const observation=panel.observe();
  assert.equal(panel.working,false);
  assert.equal(action.disabled,false);
  held.resolve({...page,generation:4});
  await observation;
  assert.equal(panel.page.generation,4);
  assert.deepEqual(reads,[true]);
  panel.client.pendingNoteSchedule={request_id:'held-original'};
  panel.client.list=()=>assert.fail('An original lookup requires its own action');
  assert.equal(await panel.observe(),undefined);
});


test('Note Schedule cancellation submits the reviewed selection through one Note mutation',async()=>{
  const {panel}=fixture(),calls=[];
  panel.scheduleScope=captureScheduleScope(noteBoardIdentity());
  const entries=[{id:'first',state:'active'},{id:'second',state:'paused'}];
  panel.page={note:true,state:'ready',store_id:'note',generation:1,entries};
  panel.client.pendingNoteSchedule=null;
  panel.client.change=(intent,{page})=>{assert.equal(page.note,true);calls.push([page,intent.op,{ids:intent.entries.map(row=>row.id)}]);};
  panel.run=operation=>operation();
  const target={matches:()=>false,closest:()=>null};
  panel.finishCancellationSelection=()=>{};
  panel.key({key:'a',ctrlKey:true,target,currentTarget:target,preventDefault(){}},entries[0],0);
  assert.deepEqual([...panel.cancelSelection],['first','second']);
  panel.cancelEntries(entries);
  assert.deepEqual(calls,[[panel.page,'delete_selected',{ids:['first','second']}]]);
  panel.cancelEntries([entries[0],{...entries[1]}]);
  assert.equal(calls.length,1);
});
