import test from 'node:test';
import assert from 'node:assert/strict';
import {NativeBoardMetadataSync,changedNativeBoards} from '../../custom_components/vestahome/frontend/native-board-metadata-sync.js';

const collection='11111111-1111-4111-8111-111111111111',board='22222222-2222-4222-8222-222222222222';
const profile={board,board_id:'SYNTHETIC',name:'Before',location:'Before',endpoint:'http://board.invalid:7000',device_type:'Flagship',provider:'Local',appearance:'Black',special_bit:'Heart'};

test('Virtual Note settings do not initiate physical registration or metadata writes',async()=>{
  const note={entry_id:'note',product:'Note',virtual:true,name:'Desk',appearance:'Black'};
  const snapshot={version:2,boards:[note]};
  const draft={native_after:[{...note,name:'Hall'}],appearances:[{entry_id:'note',appearance:'White'}]};
  assert.deepEqual(changedNativeBoards(snapshot,draft),[]);
  const sync=new NativeBoardMetadataSync(()=>{throw Error('Note setup accessed the Flagship transfer');});
  await sync.synchronize(snapshot,()=>{});
});

test('Local default/polling/subscription edits do not overwrite shared metadata or another board',()=>{
  const snapshot={version:2,boards:[{entry_id:'one',name:'One',area_id:null,origin:'http://one.invalid',appearance:'Black'},{entry_id:'two',name:'Two',area_id:null,origin:'http://two.invalid',appearance:'White'}]};
  const draft={native_after:snapshot.boards.map(row=>({...row,polling:false,subscribe_to_updates:false})),appearances:snapshot.boards.map(row=>({entry_id:row.entry_id,appearance:row.appearance})),preferred_entry_id:'two'};
  assert.deepEqual(changedNativeBoards(snapshot,draft),[]);draft.native_after[0].name='Edited';assert.deepEqual(changedNativeBoards(snapshot,draft),['one']);
});
function fixture(product='Flagship'){
  const calls=[],state={row:{...profile,device_type:product},revision:1,connected:true,fail:false};
  const page=()=>({collection,state:'ready',available:[board,...(state.extra?[state.extra.board]:[])],can_initialize:false,can_apply:true,review:null,snapshot:{version:2,coordinator:'coordinator',history:'history',collection,revision:String(state.revision),boards:[state.row,...(state.extra?[state.extra]:[])],preferred:null,quiet_hours:{enabled:false,time_zone:'UTC',days:Array.from({length:7},(_,day)=>({day,enabled:false,start_minute:0,end_minute:0}))}}});
  const hass={connection:{connected:true},async callWS(command){
    if(command.action==='status')return {state:'ready',connected:state.connected};
    const request=JSON.parse(command.payload);calls.push(request);assert.ok(!command.payload.includes('synthetic-do-not-copy'));
    let result;
    switch(request.op){
      case 'policy':result={collection,group:null,role:null};break;
      case 'board_settings':result=state.uninitialized?{collection,state:'uninitialized',snapshot:null,available:[],can_initialize:true,can_apply:false,review:'a'.repeat(64)}:page();break;
      case 'targets_activate':result={format:1,collection,targets:[]};break;
      case 'board_settings_candidates':result={collection,revision:String(state.revision),candidates:[...state.unrelated?[state.unrelated]:[],...state.candidate&&!state.extra?[state.candidate]:[]]};break;
      case 'board_settings_register':state.extra=state.candidate.profile;state.revision++;result=page();break;
      case 'board_settings_native':
        assert.equal(request.native_revision,'3');assert.equal(request.entry_id,'physical');
        result=state.extra??{...state.row,name:'From wizard',location:'Study',appearance:'White',special_bit:product==='Note'?'Heart':'Degree'};break;
      case 'board_settings_update':assert.equal(request.native_revision,'3');assert.equal(request.entry_id,'physical');state.row=request.profile;state.revision++;if(state.fail)throw Error('lost result');result=page();break;
      case 'board_settings_original':result=page();break;
      default:assert.fail('Unexpected command '+request.op);
    }
    return {payload:JSON.stringify({version:2,result})};
  }};
  const snapshot={version:2,revision:'3',areas:[{area_id:'study',name:'Study'}],boards:[{entry_id:'physical',product,board_id:'SYNTHETIC',name:'From wizard',area_id:'study',origin:'http://board.invalid:7000',appearance:'White',special_bit:product==='Note'?'Heart':'Degree',api_key:'synthetic-do-not-copy'}]};
  return {sync:new NativeBoardMetadataSync(()=>hass),snapshot,state,calls};
}

test('Normal board setup/edit synchronizes metadata through existing receipts without credentials, apply or publication',async()=>{
  const {sync,snapshot,state,calls}=fixture();await sync.synchronize(snapshot,()=>{});
  assert.equal(state.row.name,'From wizard');assert.equal(state.row.location,'Study');assert.equal(state.row.appearance,'White');assert.equal(state.row.special_bit,'Degree');assert.equal(state.row.board,board);
  const count=calls.filter(row=>row.op==='board_settings_update').length;assert.equal(count,1);await sync.synchronize(snapshot,()=>{});assert.equal(calls.filter(row=>row.op==='board_settings_update').length,count);
});

for(const product of ['Flagship','Note'])test(`Lost shared ${product} metadata results are looked up before another edit and never replayed`,async()=>{
  const {sync,snapshot,state,calls}=fixture(product);state.fail=true;await assert.rejects(sync.synchronize(snapshot,()=>{}));assert.ok(sync.client.pending);
  await sync.synchronize(snapshot,()=>{});assert.equal(sync.client.pending,null);assert.equal(calls.filter(row=>row.op==='board_settings_original').length,1);assert.equal(calls.filter(row=>row.op==='board_settings_update').length,1);
});

test('Confirmed native edits do not initialize absent shared settings or emit metadata writes',async()=>{
  const {sync,snapshot,state,calls}=fixture();state.uninitialized=true;
  await sync.synchronize(snapshot,()=>{});
  assert.deepEqual(calls.map(row=>row.op),['policy','board_settings']);
  assert.equal(state.revision,1);assert.equal(sync.client.pending,null);
  state.uninitialized=false;await sync.synchronize(snapshot,()=>{});
  assert.equal(state.row.appearance,'White');assert.equal(state.revision,2);
});

test('Retired settings and legacy Library cannot initiate shared metadata writes',async()=>{
  const {sync,snapshot,state,calls}=fixture();await assert.rejects(sync.synchronize(snapshot,()=>{throw Error('retired');}));assert.equal(calls.length,0);
  state.connected=false;await sync.synchronize(snapshot,()=>{});assert.equal(calls.length,0);
});

for(const product of ['Flagship','Note'])test(`A physical ${product} added in setup registers only its matching candidate`,async()=>{
  const {sync,snapshot,state,calls}=fixture();const native={...snapshot.boards[0],product,board_id:'NEW',special_bit:product==='Note'?'Heart':'Degree'};
  snapshot.boards=[native];
  state.unrelated={profile:{...profile,board:'11111111-1111-4111-8111-111111111111',board_id:'UNRELATED',name:'Unrelated'},review:'b'.repeat(64)};
  state.candidate={profile:{...profile,device_type:product,board:'33333333-3333-4333-8333-333333333333',board_id:'NEW',name:'From wizard',location:'Study',appearance:'White',special_bit:native.special_bit},review:'a'.repeat(64)};
  await sync.synchronize(snapshot,()=>{});assert.equal(state.row.board,board);assert.equal(state.extra.board,state.candidate.profile.board);assert.equal(calls.filter(row=>row.op==='board_settings_register').length,1);
  assert.equal(calls.find(row=>row.op==='board_settings_register').board,state.candidate.profile.board);
  await sync.synchronize(snapshot,()=>{});assert.equal(calls.filter(row=>row.op==='board_settings_register').length,1);
});
