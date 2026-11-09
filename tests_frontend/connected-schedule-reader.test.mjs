import test from 'node:test';
import assert from 'node:assert/strict';
import {ScheduleClient,connectedScheduleOwnership} from '../custom_components/vestahome/frontend/schedule-panel.js';
import {ConnectedScheduleReader,connectedScheduleRow} from '../custom_components/vestahome/frontend/connected-schedule-reader.js';

const collection='11111111-1111-4111-8111-111111111111',id='22222222-2222-4222-8222-222222222222';
const message=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const row=(redacted=false)=>({id,series_id:id,revision:1,target_id:'synthetic',local:'2027-01-01T12:00',zone:'UTC',repeat:'daily',state:'active',reason:'',private:redacted,redacted,own_group:false,can_edit:false,can_cancel:true,creator_computer:redacted?null:'synthetic',author:redacted?null:'Alex',author_accent:redacted?null:'#F59E0B',quiet_conflict:false,quiet_approved:false});
function fixture(redacted=false){
  const state={revision:'1',frames:[],entry:row(redacted),legacy:false,changeDuringGet:false},connection={connected:true};
  const hass={connection,async callWS(request){
    if(request.action==='status')return {state:'ready',connected:!state.legacy};
    const frame=JSON.parse(request.payload);state.frames.push(frame);let result;
    if(frame.op==='policy')result={collection,generation:'1',policy_revision:state.revision,role:null,group:null};
    else if(frame.op==='schedules')result=state.inactive||{collection,store_id:id,generation:'1',executor:id,time_zone:'UTC',entries:[structuredClone(state.entry)]};
    else if(frame.op==='schedule_get'){
      if(state.changeDuringGet)state.revision='2';
      const entry=structuredClone(state.entry);delete entry.can_retime;
      result={collection,generation:'1',entry:{...entry,message:message(),options:{}}};
    }
    else assert.fail('Only read operations are allowed.');
    return {payload:JSON.stringify({version:2,result})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));return {state,hass,client,reader:client.reader};
}

test('Connected schedules use only v2 list/policy reads and never initialize or fall back to standalone writes',async()=>{
  const {client,state}=fixture();const page=await client.list();assert.equal(page.connected,true);assert.equal(page.entries[0].author,'Alex');assert.ok(Object.isFrozen(page.entries[0]));
  await assert.rejects(client.change({op:'delete'}),{code:'invalid_schedule_response'});assert.equal(client.pending,null);
  state.legacy=true;await assert.rejects(client.list());assert.ok(state.frames.every(frame=>frame.version===2&&['policy','schedules'].includes(frame.op)));
});

test('Private placeholders retain timing and cancellation facts but cannot fetch any preview',async()=>{
  const {client,state}=fixture(true);const page=await client.list();assert.equal(page.entries[0].can_cancel,true);
  await assert.rejects(client.request({op:'get',id,generation:'1'}));assert.equal(state.frames.some(frame=>frame.op==='schedule_get'),false);
  for(const key of ['author','creator_computer','reason'])assert.throws(()=>connectedScheduleRow({...row(true),[key]:'private canary'}));
  assert.throws(()=>connectedScheduleRow({...row(true),message:message()}));
});

test('Point payloads require the captured metadata and unchanged policy',async()=>{
  const {client,state}=fixture();state.entry.can_retime=true;
  const page=await client.list();assert.equal(page.entries[0].can_retime,true);
  assert.deepEqual((await client.request({op:'get',id,generation:'1'})).message,message());
  state.changeDuringGet=true;await assert.rejects(client.request({op:'get',id,generation:'1'}));
});

test('Disconnect and connection replacement retire the read scope without replay',async()=>{
  const {reader,hass,state}=fixture();await reader.list();reader.clear();await assert.rejects(reader.get({id,generation:'1'}));
  const prior=state.frames.length;hass.connection.connected=false;await assert.rejects(reader.list());assert.equal(state.frames.length,prior);
});

test('Malformed dates and payload-bearing metadata fail before display',()=>{
  assert.throws(()=>connectedScheduleRow({...row(),local:'2027-02-30T12:00'}));
  assert.throws(()=>connectedScheduleRow({...row(),message:message()}));
  assert.throws(()=>connectedScheduleRow({...row(),redacted:true}));
  assert.throws(()=>connectedScheduleRow({...row(),private:true}));
  assert.ok(new ConnectedScheduleReader(()=>null,new Set(['Blank'])));
});

test('HA-owned schedules use the fixed Assistant identity and private rows disclose timing only',()=>{
  assert.equal(connectedScheduleOwnership({...row(),own_group:true}),'VestaHome Assistant');
  assert.equal(connectedScheduleOwnership(row()),'Shared schedule');
  assert.equal(connectedScheduleOwnership(row(true)),'Private \u00b7 timing only; content is unavailable');
});
test('Inactive connected ledgers are metadata-only and reading never initializes them',async()=>{
  const {reader,state}=fixture();state.inactive={collection,state:'uninitialized',store_id:null,generation:null,time_zone:'UTC',has_existing_data:false,can_initialize:true};
  const page=await reader.list();assert.equal(page.can_initialize,true);assert.deepEqual(page.entries,[]);assert.ok(state.frames.every(frame=>['policy','schedules'].includes(frame.op)));
  state.inactive={...state.inactive,has_existing_data:true};await assert.rejects(reader.list());
  state.inactive={...state.inactive,can_initialize:false,store_id:id,generation:'1'};assert.equal((await reader.list()).has_existing_data,true);
  state.inactive.entries=[];await assert.rejects(reader.list());
});
