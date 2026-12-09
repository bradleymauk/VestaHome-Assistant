import test from 'node:test';
import assert from 'node:assert/strict';
import {SharedBoardSettingsClient,sharedBoardSettingsPage,sharedBoardProfile,sharedBoardDraft,SHARED_BOARD_TEXT as T} from '../../custom_components/vestahome/frontend/shared-board-settings-client.js';

const collection='11111111-1111-4111-8111-111111111111',board='22222222-2222-4222-8222-222222222222';
const profile=()=>({board,board_id:'SYNTHETIC-BOARD',name:'Shared board',location:'Living room',endpoint:'http://192.0.2.1',device_type:'Flagship',provider:'Local',appearance:'Black',special_bit:'Heart'});
const page=(revision='1',row=profile())=>({collection,state:'ready',available:[board],can_initialize:false,can_apply:true,review:null,snapshot:{version:2,coordinator:'coordinator-a',history:'history-a',collection,revision,boards:[row],preferred:null,quiet_hours:{enabled:false,time_zone:'UTC',days:Array.from({length:7},(_,day)=>({day,enabled:false,start_minute:0,end_minute:0}))}}});
const inactive=()=>({collection,state:'uninitialized',available:[],can_initialize:true,can_apply:false,review:'a'.repeat(64),snapshot:null});
test('Draft review freezes normalized metadata and rejects unsafe or incomplete fields',()=>{
  const values={name:' Reviewed ',location:' Study ',endpoint:'vestaboard.local',appearance:'White',special_bit:'Degree'};
  const reviewed=sharedBoardDraft(profile(),values);values.name='Changed after review';
  assert.equal(reviewed.name,'Reviewed');assert.equal(reviewed.endpoint,'http://vestaboard.local:7000');assert.ok(Object.isFrozen(reviewed));
  for(const endpoint of ['http://user:secret@board.local','board.local/path','https://board.local','http://board.local?q=secret','board.local:'])assert.throws(()=>sharedBoardDraft(profile(),{...values,endpoint}));
  assert.throws(()=>sharedBoardDraft(profile(),{...values,location:''}));
});
function fixture(handler){
  const calls=[],hass={connection:{connected:true},callWS:async command=>{const request=JSON.parse(command.payload);calls.push(request);const result=request.op==='policy'?{collection}:await handler(request);return {payload:JSON.stringify({version:2,result})};}};
  return {hass,calls,client:new SharedBoardSettingsClient(()=>hass)};
}
test('Shared profile reads are strict, metadata-only and never initialize or apply',async()=>{
  const {client,calls}=fixture(async()=>page());await client.refresh();assert.equal(client.current.snapshot.boards[0].name,'Shared board');assert.deepEqual(calls.map(row=>row.op),['policy','board_settings']);
  for(const value of [{...profile(),api_key:'synthetic canary'},{...profile(),native:'not-admitted'},{...profile(),board_id:''},{...profile(),endpoint:'http://[::1]'},{...profile(),name:'x'.repeat(101)}])assert.throws(()=>sharedBoardProfile(value));
  assert.throws(()=>sharedBoardSettingsPage({...page(),collection:board},collection));const bad=page();bad.snapshot.quiet_hours.days[0].end_minute=1440;assert.throws(()=>sharedBoardSettingsPage(bad,collection));
});
test('Mixed shared profiles admit exact Note and Flagship metadata in one snapshot',async()=>{
  const note={...profile(),board:'33333333-3333-4333-8333-333333333333',board_id:'SYNTHETIC-NOTE',name:'Shared Note',device_type:'Note'};
  const mixed=page();mixed.snapshot.boards.push(note);mixed.available.push(note.board);
  const {client,calls}=fixture(async()=>mixed);await client.refresh();
  assert.deepEqual(client.current.snapshot.boards.map(row=>row.device_type),['Flagship','Note']);
  assert.deepEqual(calls.map(row=>row.op),['policy','board_settings']);
  assert.throws(()=>sharedBoardProfile({...note,special_bit:'Degree'}));
  assert.throws(()=>sharedBoardSettingsPage({...mixed,snapshot:{...mixed.snapshot,preferred:note.board}},collection));
});
test('Missing settings need explicit confirmed initialization on the captured scope',async()=>{
  const {client,calls}=fixture(async request=>request.op==='board_settings_initialize'?page():inactive());
  await client.refresh();assert.equal(calls.length,2);await client.initialize();assert.equal(client.current.state,'ready');
  assert.equal(calls[2].confirmed,true);assert.equal(calls[2].review,'a'.repeat(64));assert.equal(calls.filter(row=>row.op==='board_settings_initialize').length,1);
});
test('Lost initialization result is resolved by reading, without repeating initialization',async()=>{
  let initialized=false;const {client,calls}=fixture(async request=>{if(request.op==='board_settings_initialize'){initialized=true;throw Error('lost');}return initialized?page():inactive();});
  await client.refresh();await assert.rejects(client.initialize());assert.ok(client.pending);
  await assert.rejects(client.initialize());await client.original();assert.equal(client.pending,null);assert.equal(calls.filter(row=>row.op==='board_settings_initialize').length,1);
});
test('An uncertain profile save retains the UUID and lookup refreshes newer state without replay',async()=>{
  const proposed={...profile(),name:'Reviewed name'};let committed=false;
  const {client,calls}=fixture(async request=>{if(request.op==='board_settings_update'){committed=true;throw Error('lost');}if(request.op==='board_settings_original')return page('2',proposed);return committed?page('3',{...proposed,location:'Newer accepted location'}):page();});
  await client.refresh();await assert.rejects(client.save(proposed));const operation=client.pending.operation;
  await assert.rejects(client.save(proposed));await client.original();assert.equal(client.pending,null);assert.equal(client.current.snapshot.revision,'3');assert.equal(client.current.snapshot.boards[0].location,'Newer accepted location');
  assert.equal(calls.filter(row=>row.op==='board_settings_update').length,1);assert.equal(calls.find(row=>row.op==='board_settings_original').operation,operation);
});
test('Missing and mismatched originals keep the write blocked and never resend',async()=>{
  let original=null;const {client,calls}=fixture(async request=>{if(request.op==='board_settings_update')throw Error('lost');if(request.op==='board_settings_original')return original;return page();});
  await client.refresh();await assert.rejects(client.save({...profile(),name:'Expected'}));await assert.rejects(client.original(),{message:T.missing});
  original=page('2',{...profile(),name:'Wrong proposal'});await assert.rejects(client.original());assert.ok(client.pending);assert.equal(calls.filter(row=>row.op==='board_settings_update').length,1);
  original=page('2',{...profile(),name:'Expected'});original.snapshot.preferred=board;
  await assert.rejects(client.original());assert.ok(client.pending);
  original=page('2',{...profile(),name:'Expected'});await client.original();assert.equal(client.pending,null);
});
test('Connection replacement and close cannot adopt stale metadata or submit an old draft',async()=>{
  const {client,hass,calls}=fixture(async()=>page());await client.refresh();hass.connection={connected:true};await assert.rejects(client.save({...profile(),name:'Stale'}));assert.equal(calls.length,2);
  let resolve;const pending=fixture(async()=>new Promise(done=>{resolve=done;}));const read=pending.client.refresh();await Promise.resolve();await Promise.resolve();pending.client.close();resolve(page());await assert.rejects(read);assert.equal(pending.client.current,null);
});
test('Original lookup stays bound to the original browser connection',async()=>{
  const {client,hass,calls}=fixture(async request=>{if(request.op==='board_settings_update')throw Error('lost');return page();});await client.refresh();await assert.rejects(client.save({...profile(),name:'Pending'}));const count=calls.length;hass.connection={connected:true};await assert.rejects(client.original(),{message:T.session});assert.equal(calls.length,count);assert.ok(client.pending);
});
test('Board Settings rejects an original after administrator authority changes on the same socket',async()=>{
  const proposed={...profile(),name:'Expected'};let release,started;
  const ready=new Promise(resolve=>{started=resolve;});
  const {client,hass,calls}=fixture(async request=>{
    if(request.op==='board_settings_update')throw Error('lost');
    if(request.op==='board_settings_original')return new Promise(resolve=>{release=resolve;started();});
    return page();
  });
  hass.user={id:'admin',is_admin:true};
  await client.refresh();await assert.rejects(client.save(proposed));
  const lookup=client.original();await ready;
  hass.user.is_admin=false;release(page('2',proposed));
  await assert.rejects(lookup);assert.ok(client.pending);
  assert.equal(calls.filter(row=>row.op==='board_settings_update').length,1);
});
test('Native application requires explicit availability and never transmits a key or publishes',async()=>{
  const {client,calls}=fixture(async request=>request.op==='board_settings_apply'?{collection,revision:'1',application:'applied'}:page());await client.refresh();assert.equal(await client.apply(board),'applied');
  assert.deepEqual(calls.map(row=>row.op),['policy','board_settings','board_settings_apply']);assert.equal(calls[2].confirmed,true);assert.equal(Object.hasOwn(calls[2],'api_key'),false);
  const refused=fixture(async()=>({...page(),can_apply:false}));await refused.client.refresh();await assert.rejects(refused.client.apply(board));assert.equal(refused.calls.length,2);
});
