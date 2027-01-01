import test from 'node:test';
import assert from 'node:assert/strict';
import {ScheduleClient,connectedScheduleOwnership} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {ConnectedScheduleReader,connectedScheduleRow} from '../../custom_components/vestahome/frontend/connected-schedule-reader.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_SCHEDULE_STORE_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

const collection='11111111-1111-4111-8111-111111111111',id='22222222-2222-4222-8222-222222222222';
const message=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const row=(redacted=false)=>({id,series_id:id,revision:1,target_id:'synthetic',local:'2027-01-01T12:00',zone:'UTC',repeat:'daily',state:'active',reason:'',private:redacted,redacted,own_group:false,can_edit:false,can_cancel:true,creator_computer:redacted?null:'synthetic',author:redacted?null:'Alex',author_accent:redacted?null:'#F59E0B',quiet_conflict:false,quiet_approved:false});
const deferred=()=>{let resolve;const promise=new Promise(yes=>resolve=yes);return {promise,resolve};};
function fixture(redacted=false){
  const state={revision:'1',generation:'1',store:id,frames:[],entry:row(redacted),legacy:false,changeDuringGet:false},connection={connected:true};
  const hass={connection,async callWS(request){
    if(request.action==='status')return {state:'ready',connected:!state.legacy};
    const frame=JSON.parse(request.payload);state.frames.push(frame);let result;
    if(frame.op==='policy')result={collection,generation:'1',policy_revision:state.revision,role:null,group:null};
    else if(frame.op==='schedules')result=state.inactive||{collection,store_id:state.store,generation:state.generation,executor:id,time_zone:'UTC',entries:[structuredClone(state.entry)],...(state.targets?{targets:state.targets}:{})};
    else if(['schedule_get','schedule_rotation_get'].includes(frame.op)){
      if(state.changeDuringGet)state.revision='2';
      const entry=structuredClone(state.entry);delete entry.can_retime;
      result={collection,generation:state.generation,entry:{...entry,message:state.message??message(),options:state.options??{}}};
    }
    else assert.fail('Only read operations are allowed.');
    return {payload:JSON.stringify({version:2,result})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));return {state,hass,client,reader:client.reader};
}

test('One authorized installation read admits both journals together and refuses stale target generations',async()=>{
  const {client,hass,state,reader}=fixture(true),call=hass.callWS;
  const target={store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,executor:VIRTUAL_NOTE_SCHEDULE_STORE_ID,collection,
    targets:[],entries:[],generation:'4',time_zone:'UTC',state:'ready',policy_revision:state.revision};
  hass.callWS=async request=>{
    const reply=await call(request);
    if(!request.payload||JSON.parse(request.payload).op!=='schedules')return reply;
    assert.equal(JSON.parse(request.payload).installation,true);
    return {payload:JSON.stringify({version:2,result:{installation:JSON.parse(reply.payload).result,target}})};
  };
  const page=await client.list({includeVirtual:true}),accepted=reader.scope;
  assert.deepEqual(state.frames.map(frame=>frame.op),['policy','schedules','policy']);
  assert.equal(page.entries[0].redacted,true);
  assert.equal(page.rowScopes.get(id).store_id,id);
  state.generation='2';
  target.generation='3';
  await assert.rejects(client.list({includeVirtual:true}),{code:'connected_schedule_read_superseded'});
  assert.equal(reader.scope,accepted);
  target.generation='5';
  target.policy_revision='2';
  await assert.rejects(client.list({includeVirtual:true}));
  assert.equal(reader.scope,accepted);
});

test('Retained Schedule display checks the exact page and fresh policy without reading content',async()=>{
  const {client,state,hass}=fixture(),page=await client.list();
  state.frames.length=0;
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),true);
  assert.deepEqual(state.frames.map(frame=>frame.op),['policy']);
  assert.equal(await client.verifyScheduleDisplay({...page,generation:'2'},()=>true),false);
  state.revision='2';
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),false);
  hass.user={id:'different',is_admin:true};
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),false);
});

test('Native Schedule retains only its admitted administrator and direct store, and cannot regress its generation',async()=>{
  const {client,hass,state}=fixture();
  const call=hass.callWS;
  let generation='2';
  state.legacy=true;
  hass.user={id:'admin',is_admin:true};
  hass.callWS=request=>request.type==='vestahome/schedules'?Promise.resolve({payload:JSON.stringify({
    state:'ready',store_id:id,generation,entries:[],
    quiet:{enabled:false,periods:Array.from({length:7},()=>({enabled:false,start:'00:00',end:'00:00'}))},
  })}):call(request);
  const page=await client.list();
  generation='1';
  await assert.rejects(client.list(),{code:'connected_schedule_read_superseded',olderGeneration:true});
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),true);
  state.legacy=false;
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),false);
  state.legacy=true;
  hass.user={id:'replacement-admin',is_admin:true};
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),false);
});

test('Connected schedules use only v2 list/policy reads and never initialize or fall back to standalone writes',async()=>{
  const {client,state}=fixture();const page=await client.list();assert.equal(page.connected,true);assert.equal(page.entries[0].author,'Alex');assert.ok(Object.isFrozen(page.entries[0]));
  await assert.rejects(client.change({op:'delete'}),{code:'invalid_schedule_response'});assert.equal(client.pending,null);
  state.legacy=true;await assert.rejects(client.list());assert.ok(state.frames.every(frame=>frame.version===2&&['policy','schedules'].includes(frame.op)));
});

for(const stage of ['status','schedules','closing policy','failed schedules'])test(
  'A newer connected Schedule list retires the older reply at '+stage,async()=>{
    const {client,hass,state,reader}=fixture();
    const held=deferred(),entered=deferred(),call=hass.callWS;
    let policies=0,hold=true;
    hass.callWS=async request=>{
      const reply=await call(request);
      const op=request.payload?JSON.parse(request.payload).op:'status';
      if(op==='policy')policies++;
      if(hold&&(op===stage||stage==='closing policy'&&op==='policy'&&policies===2
        ||stage==='failed schedules'&&op==='schedules')){
        hold=false;
        entered.resolve();
        await held.promise;
        if(stage==='failed schedules')throw new Error('Obsolete transport failure');
      }
      return reply;
    };
    const older=client.list();
    const retired=assert.rejects(older,{code:'connected_schedule_read_superseded'});
    await entered.promise;
    try{
      state.generation='2';
      state.entry=row(true);
      const newer=await client.list();
      assert.equal(newer.generation,'2');
      assert.equal(newer.entries[0].redacted,true);
    }finally{held.resolve();}
    await retired;
    assert.equal(reader.scope.page.generation,'2');
    assert.equal(reader.scope.page.entries[0].redacted,true);
    if(stage==='status')assert.equal(state.frames.filter(frame=>frame.op==='schedules').length,1);
  });

test('A current list cannot regress a store generation and a verified new store can start at one',async()=>{
  const {reader,state}=fixture();
  state.generation='9007199254740994';
  await reader.list();
  const accepted=reader.scope;
  state.generation='9007199254740993';
  await assert.rejects(reader.list(),{code:'connected_schedule_read_superseded'});
  assert.equal(reader.scope,accepted);
  state.revision='2';
  await assert.rejects(reader.list(),{code:'connected_policy_changed'});
  state.store=collection;
  state.generation='1';
  assert.equal((await reader.list()).generation,'1');
  assert.equal(reader.scope.page.store_id,collection);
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
  state.changeDuringGet=true;
  await assert.rejects(client.request({op:'get',id,generation:'1'}),{code:'connected_policy_changed'});
});

for(const redact of [false,true])test(redact
  ?'A held Schedule frame stays retired after the same connection verifies a redacted row'
  :'An equivalent Schedule refresh retains a valid held preview',async()=>{
  const {client,hass,state}=fixture();
  await client.list();
  const call=hass.callWS.bind(hass);
  let entered,release;
  const started=new Promise(resolve=>{entered=resolve;});
  const held=new Promise(resolve=>{release=resolve;});
  hass.callWS=async wire=>{
    const reply=await call(wire);
    if(wire.payload&&JSON.parse(wire.payload).op==='schedule_get'){
      entered();
      await held;
    }
    return reply;
  };
  const preview=client.request({op:'get',id,generation:'1'});
  await started;
  try{
    if(redact)state.entry=row(true);
    const page=await client.list();
    assert.equal(page.entries[0].redacted,redact);
    if(redact)await assert.rejects(client.request({op:'get',id,generation:'1'}));
  }finally{release();}
  if(redact)await assert.rejects(preview,{code:'connected_schedules_unavailable'});
  else assert.deepEqual((await preview).message,message());
  assert.equal(state.frames.filter(frame=>frame.op==='schedule_get').length,1);
});

for(const op of ['schedules','schedule_get'])test('Retired Schedule '+op+' cannot verify or replace the current scope',async()=>{
  const {client,hass,state,reader}=fixture();
  await client.list();
  const call=hass.callWS.bind(hass);
  let entered,release,admitted=true,hold=true;
  const pending=new Promise(resolve=>{entered=resolve;});
  const held=new Promise(resolve=>{release=resolve;});
  hass.callWS=async wire=>{
    const result=await call(wire);
    if(hold&&wire.payload&&JSON.parse(wire.payload).op===op){
      hold=false;
      entered();
      await held;
    }
    return result;
  };
  const retired=op==='schedules'
    ?client.list({current:()=>admitted})
    :client.request({op:'get',id,generation:'1'},{current:()=>admitted});
  await pending;
  let current,requests;
  try{
    admitted=false;
    state.entry.author='New scope';
    await client.list();
    current=reader.scope;
    requests=state.frames.length;
  }finally{release();}
  await assert.rejects(retired,{code:'connected_schedules_unavailable'});
  assert.equal(reader.scope,current);
  assert.equal(reader.scope.page.entries[0].author,'New scope');
  assert.equal(state.frames.length,requests,'A retired read must skip the closing policy request');
});

test('Shared Schedule Rotation previews admit Note geometry only for the exact Note target',async()=>{
  const {reader,state}=fixture();
  state.entry={...state.entry,target_id:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,content_kind:'rotation'};
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  state.message={version:1,kind:'rotation',definition:{version:2,product:'Note',frequency_minutes:5,duration_minutes:20,
    entries:[{id,board:collection,message:frame,transition:null}]}};
  await reader.list();
  assert.deepEqual((await reader.get({id,generation:'1'})).message,state.message);
  assert.ok(state.frames.some(frame=>frame.op==='schedule_rotation_get'));
  state.entry.target_id=collection;
  await reader.list();
  await assert.rejects(reader.get({id,generation:'1'}),/Invalid rotation/);
  state.targets=[{id:collection,name:'Physical Note',special_bit:'Heart',product:'Note'}];
  await reader.list();
  assert.deepEqual((await reader.get({id,generation:'1'})).message,state.message);
});

test('Physical Note schedule preview keeps supported captured options and rejects Curtain',async()=>{
  const {reader,state}=fixture();
  state.entry.target_id=collection;
  state.targets=[{id:collection,name:'Physical Note',special_bit:'Heart',product:'Note'}];
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  state.message={version:1,kind:'board',product:'Note',frame};
  state.options={strategy:'reverse-column',step_size:2,step_interval_ms:25};
  await reader.list();
  assert.deepEqual((await reader.get({id,generation:'1'})).options,state.options);
  state.options={strategy:'edges-to-center'};
  await assert.rejects(reader.get({id,generation:'1'}));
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
