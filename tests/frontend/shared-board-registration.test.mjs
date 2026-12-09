import test from 'node:test';
import assert from 'node:assert/strict';
import {SharedBoardSettingsClient,sharedBoardSettingsPage,sharedBoardRegistrationPage} from '../../custom_components/vestahome/frontend/shared-board-settings-client.js';

const collection='11111111-1111-4111-8111-111111111111',first='22222222-2222-4222-8222-222222222222',second='33333333-3333-4333-8333-333333333333';
const profile=(board,name)=>({board,board_id:`hardware-${board[0]}`,name,location:'Living room',endpoint:`http://192.0.2.${board[0]}`,device_type:'Flagship',provider:'Local',appearance:'Black',special_bit:'Heart'});
const old=profile(first,'First board'),added=profile(second,'Second board');
const page=(registered=false)=>({collection,state:'ready',available:registered?[first,second]:[first],can_initialize:false,can_apply:true,review:null,
  snapshot:{version:2,coordinator:'coordinator-a',history:'history-a',collection,revision:registered?'2':'1',boards:registered?[old,added]:[old],preferred:first,
    quiet_hours:{enabled:false,time_zone:'UTC',days:Array.from({length:7},(_,day)=>({day,enabled:false,start_minute:0,end_minute:0}))}}});
const proposals=()=>({collection,revision:'1',candidates:[{profile:added,review:'a'.repeat(64)}]});
function fixture(handler,role='Admin'){
  const calls=[],hass={connection:{connected:true},async callWS(request){const value=JSON.parse(request.payload);calls.push(value);
    const result=value.op==='policy'?{collection,group:role==='Controller'?null:'group',role}:await handler(value);
    return {payload:JSON.stringify({version:2,result})};}};
  return {calls,hass,client:new SharedBoardSettingsClient(()=>hass)};
}

test('Registration reads preserve existing preferences and never execute',async()=>{
  const {client,calls}=fixture(async request=>request.op==='board_settings_candidates'?proposals():page());
  await client.refresh();const found=await client.findBoards();assert.equal(found.candidates[0].profile.board,second);assert.equal(found.settings.snapshot.preferred,first);
  assert.deepEqual(calls.map(row=>row.op),['policy','board_settings','policy','board_settings_candidates']);assert.ok(Object.isFrozen(found.candidates[0].profile));
});
test('Registration sends only a frozen server proposal reference without native IDs or keys',async()=>{
  const {client,calls}=fixture(async request=>request.op==='board_settings_candidates'?proposals():request.op==='board_settings_register'?page(true):page());
  await client.refresh();const found=await client.findBoards();await client.register(found.candidates[0]);
  const request=calls.at(-1);assert.deepEqual(Object.keys(request).sort(),['version','op','collection','operation','revision','board','review','confirmed'].sort());
  assert.equal(request.board,second);assert.equal(request.confirmed,true);assert.equal(client.current.snapshot.preferred,first);assert.equal(client.pending,null);
});
test('Strict proposals reject foreign revisions, existing identities, duplicates and private fields',()=>{
  const current=sharedBoardSettingsPage(page(),collection);sharedBoardRegistrationPage(proposals(),current);
  for(const value of [{...proposals(),revision:'2'},{...proposals(),native:'secret'},
    {...proposals(),candidates:[{profile:old,review:'a'.repeat(64)}]},
    {...proposals(),candidates:[{profile:{...added,api_key:'secret'},review:'a'.repeat(64)}]},
    {...proposals(),candidates:[...proposals().candidates,...proposals().candidates]},
    {...proposals(),candidates:[{profile:{...added,name:old.name},review:'a'.repeat(64)}]}])assert.throws(()=>sharedBoardRegistrationPage(value,current));
});
test('Lost registration reply permits original lookup only and validates every preserved field',async()=>{
  let committed=false,wrong=true;const {client,calls}=fixture(async request=>{
    if(request.op==='board_settings_candidates')return proposals();
    if(request.op==='board_settings_register'){committed=true;throw Error('Synthetic lost response');}
    if(request.op==='board_settings_original'){const result=page(true);if(wrong)result.snapshot.preferred=second;return result;}
    return page(committed);
  });
  await client.refresh();const found=await client.findBoards();await assert.rejects(client.register(found.candidates[0]));
  await assert.rejects(client.register(found.candidates[0]));await assert.rejects(client.original());assert.ok(client.pending);
  wrong=false;await client.original();assert.equal(client.pending,null);assert.equal(calls.filter(row=>row.op==='board_settings_register').length,1);
});
test('Users and Owners cannot request registration candidates',async()=>{
  for(const role of ['User','Owner']){const {client,calls}=fixture(async()=>page(),role);await client.refresh();await assert.rejects(client.findBoards());assert.equal(calls.filter(row=>row.op==='board_settings_candidates').length,0);}
});
test('Replaced or closed browser connection cannot adopt registration proposals',async()=>{
  let resolve;const {client,hass}=fixture(async request=>request.op==='board_settings_candidates'?new Promise(done=>{resolve=done;}):page());
  await client.refresh();const read=client.findBoards();while(!resolve)await new Promise(done=>setImmediate(done));client.close();hass.connection={connected:true};resolve(proposals());
  await assert.rejects(read);assert.equal(client.registrations,null);
});
