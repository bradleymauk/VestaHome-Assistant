import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryClient} from '../custom_components/vestahome/frontend/library-client.js';

const id='00000000-0000-4000-8000-000000000001';
const receipt={collection_id:id,sequence:'9007199254740993',nonce:'00000000-0000-4000-8000-000000000002'};
const committed={status:'committed',generation:'9007199254740994',references:[{id,revision:'1'}],affected:null};
function harness(handler){const calls=[],client=new LibraryClient(new Set(['Blank']));const hass={connection:{},async callWS(message){assert.equal(message.type,'vestahome/library');calls.push(structuredClone(message));const result=await handler(message.payload?JSON.parse(message.payload):message.action);return message.action==='request'?{payload:JSON.stringify(result)}:result;}};client.connect(hass);return {client,hass,calls};}
function deferred(){let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};}

test('Counted category pages require canonical bounded decimal counters without rounding',async()=>{
  const base={generation:'1',entries:[{id,name:'Saved',revision:'1',category_id:null,active_count:'9007199254740993',deleted_count:'0'}],next_cursor:null,counts:{active:'9007199254740993',deleted:'0',saved_active:'9007199254740993',saved_deleted:'0'}};
  let reply=base;const {client}=harness(()=>reply);assert.equal((await client.page('page_categories',{include_counts:true})).counts.active,'9007199254740993');
  for(const value of [undefined,0,-1,'-1','01','9223372036854775808',true]){reply={...base,counts:{...base.counts,active:value}};await assert.rejects(client.page('page_categories',{include_counts:true}),{code:'invalid_library_response'});reply={...base,entries:[{...base.entries[0],active_count:value}]};await assert.rejects(client.page('page_categories',{include_counts:true}),{code:'invalid_library_response'});}
});

test('Library saves capture immutable arguments and exact 64-bit receipt counters',async()=>{
  const gate=deferred();const {client,calls}=harness(async request=>request.op==='prepare'?(await gate.promise,receipt):committed);
  const args={name:'Candle',category_id:id};const saving=client.mutate('create',args);args.name='Changed';gate.resolve();
  assert.deepEqual(await saving,committed);assert.equal(client.unresolved,false);
  const requests=calls.map(call=>JSON.parse(call.payload));assert.deepEqual(requests.map(request=>request.op),['prepare','execute']);
  assert.equal(requests[1].arguments.name,'Candle');assert.equal(requests[1].token.sequence,'9007199254740993');
});

test('Unknown save blocks new actions and explicit reconciliation never replays',async()=>{
  let lost=true;const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;if(request.op==='execute'&&lost)throw new Error('private upstream content');return committed;});
  await assert.rejects(client.mutate('delete',{identity:id,revision:'1'}),{code:'library_unavailable'});assert.equal(client.unresolved,true);
  await assert.rejects(client.mutate('create',{}),{code:'library_action_pending'});
  assert.equal((await client.reconcile()).status,'committed');assert.equal(client.unresolved,false);
  assert.deepEqual(calls.map(call=>JSON.parse(call.payload).op),['prepare','execute','reconcile']);
});

test('Pending reconciliation permits only explicit original-token retry',async()=>{
  let attempts=0;const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;if(request.op==='reconcile')return {status:'pending'};if(attempts++===0)throw {code:'library_busy'};return committed;});
  await assert.rejects(client.mutate('delete',{identity:id,revision:'1'}),{code:'library_busy'});
  await assert.rejects(client.retryOriginal(),{code:'library_action_pending'});
  await client.reconcile();await client.retryOriginal();
  const executions=calls.map(call=>JSON.parse(call.payload)).filter(request=>request.op==='execute');assert.deepEqual(executions[0],executions[1]);
});

test('Known conflict returns to editing while expired receipt never creates new work',async()=>{
  let code='stale_revision';const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;throw {code};});
  await assert.rejects(client.mutate('overwrite',{identity:id,revision:'1'}),{code:'stale_revision'});assert.equal(client.unresolved,false);
  code='operation_expired';await assert.rejects(client.mutate('delete',{identity:id,revision:'1'}),{code:'operation_expired'});assert.equal(client.unresolved,true);
  await assert.rejects(client.reconcile(),{code:'operation_expired'});await assert.rejects(client.mutate('delete',{}),{code:'library_action_pending'});
  assert.equal(calls.filter(call=>JSON.parse(call.payload).op==='prepare').length,2);
});

test('Connection replacement fences replies without forgetting uncertain execution',async()=>{
  const gate=deferred(),entered=deferred();const {client,hass}=harness(async request=>{if(request.op==='prepare')return receipt;entered.resolve();return gate.promise;});
  const saving=client.mutate('delete',{identity:id,revision:'1'});await entered.promise;
  assert.equal(client.pending.phase,'executing');client.disconnect();client.connect({...hass,connection:{}});gate.resolve(committed);
  await assert.rejects(saving,{code:'library_session_changed'});assert.equal(client.unresolved,true);
});

test('Payload-free pages reject malformed or rounded counters and oversized responses',async()=>{
  let reply={generation:'9007199254740993',entries:[{id,name:'Candle',revision:'1',category_id:id}],next_cursor:null};const {client}=harness(()=>reply);
  assert.equal((await client.page('page_items')).generation,'9007199254740993');
  reply={...reply,generation:9007199254740992};await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
  reply={...reply,generation:'0',entries:Array(65).fill(reply.entries[0])};await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
  reply='x'.repeat(262145);await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
});

test('One local admission with no queue; reconnect/status never retries a mutation',async()=>{
  const gate=deferred();const {client,hass,calls}=harness(()=>gate.promise);const pending=client.status();
  await assert.rejects(client.status(),{code:'library_busy'});client.connect(hass);assert.equal(calls.length,1);
  gate.resolve({state:'ready',error:null});assert.equal((await pending).state,'ready');assert.equal(calls.length,1);
});
