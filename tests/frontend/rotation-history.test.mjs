import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationHistory} from '../../custom_components/vestahome/frontend/rotation-history.js';
import {loseCommittedHistoryReply} from './history-reply-loss.mjs';
import {HistoryClient,historySelection,historyDeletion,historyFrameCompatible} from '../../custom_components/vestahome/frontend/history-panel.js';
const collection='11111111-1111-4111-8111-111111111111',single='22222222-2222-4222-8222-222222222222',run='33333333-3333-4333-8333-333333333333';
const page=()=>({collection,schema_version:5,store_id:collection,revision:'1',policy_revision:'1',snapshot:'a'.repeat(64),initialized:true,entries:[{id:single,identity:single,kind:'board',target_name:'Single',published_utc:'2026-11-01T12:00:00Z'},{id:run,identity:run,kind:'rotation',revision:'3',target_name:'Rotation',published_utc:'2026-11-01T11:00:00Z'}]});

test('Mixed History admits retained .NET tick precision without rewriting timestamps',()=>{
  const reader=new RotationHistory({}),value=page();value.entries[0].published_utc='2026-11-05T12:00:00.1234567Z';assert.equal(reader.validate(value,collection).entries[0].published_utc,'2026-11-05T12:00:00.1234567Z');
});

test('Mixed History negotiates store capability before v2 policy and never downgrades a failed connected read',async()=>{
  for(const connected of [false,true]){
    const requests=[],hass={connection:{},callWS:async request=>{requests.push(request);return {state:'ready',...(connected?{connected:true}:{})};}},panel={epoch:1,dialog:{open:true},workspace:{_hass:hass}},reader=new RotationHistory(panel);
    reader.request=async request=>{assert.equal(connected,true);requests.push(request);return request.op==='policy'?{rotation_execution:1,collection,policy_revision:'1'}:page();};
    assert.equal((await reader.page())?.schema_version??null,connected?5:null);
    assert.deepEqual(requests[0],{type:'vestahome/library',action:'status'});assert.equal(requests.length,connected?3:1);
    if(connected){reader.request=async()=>{throw new Error('revoked');};await assert.rejects(reader.page(),/revoked/);}
  }
});
test('Native Rotation history remains visible before shared execution is provisioned',async()=>{
  const hass={connection:{},callWS:async()=>({state:'ready',connected:true})};
  const reader=new RotationHistory({epoch:1,dialog:{open:true},workspace:{_hass:hass}});
  reader.request=async request=>{
    if(request.op==='policy')return {collection,policy_revision:'1'};
    assert.deepEqual(request,{op:'rotation_history_mixed',collection});
    return page();
  };
  assert.deepEqual((await reader.page()).entries.map(row=>row.kind),['board','rotation']);
});
test('Mixed History rejects metadata read under a different policy than its opening check',async()=>{
  const hass={connection:{},callWS:async()=>({state:'ready',connected:true})};
  const reader=new RotationHistory({epoch:1,dialog:{open:true},workspace:{_hass:hass}});
  reader.request=async ({op})=>op==='policy'?{rotation_execution:1,collection,policy_revision:'2'}:page();
  await assert.rejects(reader.page(),/History changed/);
});

test('Mixed History retires capability replies after closing or replacing the connection',async()=>{
  for(const mode of ['closed','epoch','connection','user','disconnected']){
    let release;const hass={connection:{},callWS:()=>new Promise(resolve=>{release=resolve;})},panel={epoch:1,dialog:{open:true},workspace:{_hass:hass}},reader=new RotationHistory(panel);
    reader.request=()=>assert.fail('Retired status must not read policy');const pending=reader.page();
    if(mode==='closed')panel.dialog.open=false;else if(mode==='epoch')panel.epoch++;else panel.workspace._hass={connection:{}};
    if(mode==='user')panel.workspace._hass={...hass,user:{id:'other'}};
    if(mode==='disconnected'){panel.workspace._hass=hass;hass.connection.connected=false;}
    release({state:'ready',connected:true});await assert.rejects(pending,/History changed/);
  }
});
test('Mixed History rejects zero identities and incomplete occurrence pages before rendering',async()=>{
  const scope=page(),panel={scope,workspace:{values:new Set(['Blank'])},q(){assert.fail('Invalid page reached rendering');}},reader=new RotationHistory(panel);
  assert.throws(()=>reader.validate({...scope,store_id:'00000000-0000-0000-0000-000000000000'},collection));
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
  reader.request=async({op})=>op==='policy'?{collection,policy_revision:'1'}:({record:{id:run,revision:'3'},cursor:0,next_cursor:16,total:17,definition:{version:1,frequency_minutes:5,duration_minutes:120,entries:[{id:single,board:collection,message,transition:null}]}});
  await assert.rejects(reader.show(scope,scope.entries[1],()=>{}),/History changed/);
});
test('Mixed History validates bounded metadata without accepting planned messages or duplicate identities',()=>{
  const reader=new RotationHistory({});assert.equal(reader.validate(page(),collection).entries.length,2);
  for(const change of [{entries:[page().entries[0],page().entries[0]]},{entries:Array(31).fill(page().entries[0])},{snapshot:'bad'},{entries:[{...page().entries[1],definition:{}}]},{entries:[{...page().entries[1],revision:'0'}]}])assert.throws(()=>reader.validate({...page(),...change},collection));
});
test('Mixed board and rotation selection uses the same range and exact-snapshot deletion payload',()=>{
  const scope=page(),reader=new RotationHistory({});
  const selection=historySelection(scope.entries,[single],run,{shiftKey:true,anchor:single});assert.deepEqual(selection.identities,[single,run]);
  const command=reader.deletion(scope,historyDeletion(scope,selection.identities,collection));assert.equal(command.op,'rotation_history_hide');assert.equal(command.snapshot,scope.snapshot);assert.deepEqual(command.identities,[single,run]);assert.equal(command.confirmed,true);
});
test('Both browser editors review one Board and Rotation timeline and reuse only compatible frames',async()=>{
  for(const note of [false,true]){
    const hass={connection:{},callWS:async()=>({state:'ready',connected:true})};
    const reader=new RotationHistory({epoch:1,dialog:{open:true},workspace:{_hass:hass}});
    const scope=page();
    scope.entries[1].product='Note';
    reader.request=async request=>{
      if(request.op==='policy')return {rotation_execution:1,collection,policy_revision:'1'};
      assert.deepEqual(request,{op:'rotation_history_mixed',collection});
      return scope;
    };
    const reviewed=await reader.page();
    assert.deepEqual(reviewed.entries.map(row=>historyFrameCompatible(row,note)),[!note,note]);
    const payload=reader.deletion(reviewed,historyDeletion(reviewed,[single,run],collection));
    assert.equal(Object.hasOwn(payload,'product'),false);
    assert.equal(payload.snapshot,reviewed.snapshot);
  }
});
test('A lost mixed deletion checks only the exact original, including previously scoped Note requests',async()=>{
  for(const note of [false,true]){
    const scope=page(),requests=[];
    const sendMessagePromise=async message=>{
      const request=JSON.parse(message.payload);requests.push(request);
      const result={...scope,revision:'2',entries:[],deletion:{operation_id:collection,deleted_count:2}};
      if(requests.length===2)result.store_id=run;
      return {payload:JSON.stringify({version:2,result})};
    };
    const hass={connection:{connected:true,sendMessagePromise},user:{id:'synthetic-admin',is_admin:true},
      callWS(message){return this.connection.sendMessagePromise(message);}};
    const panel={epoch:1,dialog:{open:true},workspace:{_hass:hass}};
    loseCommittedHistoryReply(panel.workspace);
    const reader=new RotationHistory(panel),client=new HistoryClient(new Set(['Blank']));
    const command=reader.deletion(scope,historyDeletion(scope,[single,run],collection));
    const payload=note?Object.freeze({...command,product:'Note'}):command;
    const remove=()=>client.delete(payload,(request,recovering)=>reader.remove(request,recovering));
    client.connect(hass);
    await assert.rejects(remove(),/reply lost/);
    assert.equal(client.pending,payload);
    assert.equal(panel.workspace.reviewCommittedDelete,collection);
    panel.workspace._hass={...hass,connection:{connected:true,sendMessagePromise}};
    client.disconnect();client.connect(panel.workspace._hass);
    await assert.rejects(remove(),/not confirmed/);
    assert.equal(client.pending,payload);
    assert.equal((await remove()).deletion.deleted_count,2);
    assert.equal(client.pending,null);
    const original={...requests[0],original_only:true};
    assert.equal(requests[0].op,'rotation_history_hide');
    assert.equal(requests[0].product,note?'Note':undefined);
    assert.deepEqual(requests[0].identities,[single,run]);
    assert.deepEqual(requests.slice(1),[original,original]);
  }
});
