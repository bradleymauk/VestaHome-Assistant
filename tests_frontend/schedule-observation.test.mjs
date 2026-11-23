import test from 'node:test';
import assert from 'node:assert/strict';
import {SchedulePanel} from '../custom_components/vestahome/frontend/schedule-panel.js';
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

test('A Schedule action drains an existing observation and suppresses its stale adoption',async()=>{
  const {panel,action}=fixture(),held=deferred(),scope=panel.page;let calls=0;
  panel.client.list=()=>held.promise;const observation=panel.observe();
  const operation=panel.run(async()=>{calls++;assert.equal(panel.page,scope);return null;});
  assert.equal(panel.working,true);assert.equal(action.disabled,true);assert.equal(calls,0);
  held.resolve({...scope,generation:'2'});await Promise.all([observation,operation]);
  assert.equal(calls,1);assert.equal(panel.page,scope);assert.equal(panel.working,false);assert.equal(action.disabled,false);assert.equal(panel.workDrain,null);
});

test('Late Schedule observations cannot replace retired sessions, selections, drafts or confirmations',async()=>{
  for(const mode of ['epoch','connection','generation','selection','page','editor','confirmation','pending','disconnected']){
    const {panel}=fixture(),held=deferred(),scope=panel.page;let adoptions=0;
    panel.client.list=()=>held.promise;panel.adopt=()=>adoptions++;const observation=panel.observe();
    if(mode==='epoch')panel.epoch++;if(mode==='connection')panel.workspace._hass.connection={};if(mode==='generation')panel.client.generation++;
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

test('Queued Schedule actions cannot dispatch after connection retirement',async()=>{
  for(const mode of ['connection','generation','epoch','closed']){
    const {panel}=fixture(),held=deferred();let calls=0;panel.client.list=()=>held.promise;
    const observation=panel.observe(),scope=panel.page,operation=panel.run(async()=>{calls++;return null;});
    if(mode==='connection')panel.workspace._hass.connection={};if(mode==='generation')panel.client.generation++;if(mode==='epoch')panel.epoch++;if(mode==='closed')panel.dialog.open=false;
    held.resolve(scope);await Promise.all([observation,operation]);assert.equal(calls,0,mode);assert.equal(panel.working,false,mode);assert.equal(panel.workDrain,null,mode);
  }
});
