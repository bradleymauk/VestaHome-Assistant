import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryClient} from '../custom_components/vestahome/frontend/library-client.js';

const collection='11111111-1111-4111-8111-111111111111',identity='22222222-2222-4222-8222-222222222222',nonce='33333333-3333-4333-8333-333333333333';
function fixture({warning=false,drop=false,committed=true,failure=null}={}){
  const state={generation:'1',revision:'1',frames:[],executes:0,failure},client=new LibraryClient(new Set(['Blank']));let prepared;
  state.prepared=new Promise(resolve=>{prepared=resolve;});
  const outcome=()=>({generation:state.generation,references:[[identity,'1']],affected:null});
  const hass=()=>({connection:{connected:true},async callWS(message){
    if(message.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};
    const request=JSON.parse(message.payload);state.frames.push(request);let result;
    switch(request.op){
      case 'policy':result={collection,generation:state.generation,policy_revision:state.revision,group:null,role:null,aliases:{}};break;
      case 'prepare':assert.equal(request.version,2);result={token:{collection_id:collection,sequence:'1',nonce},confirmation_required:warning};prepared();break;
      case 'execute':state.executes++;if(drop||state.failure)throw Object.assign(Error('synthetic rejection'),{code:state.failure||'library_unavailable'});result=outcome();break;
      case 'reconcile':result=committed?outcome():null;break;
      case 'categories':case 'items':result={generation:state.generation,entries:[],next_cursor:null};break;
      case 'find_name':result={generation:state.generation,ids:[],more:false};break;
      case 'find_original':result=null;break;
      default:assert.fail('Unexpected synthetic owned operation: '+request.op);
    }
    return {payload:JSON.stringify({version:2,result})};
  }});
  client.connect(hass());return {client,state,reconnect(){client.connect(hass());}};
}

test('Owned creation uses a current policy and translates strict v2 committed metadata',async()=>{
  const {client,state}=fixture();await client.status();
  const result=await client.mutate('create',{name:'New board',category_id:identity,message:{version:1,bits:[]}});
  assert.equal(result.status,'committed');assert.deepEqual(result.references,[{id:identity,revision:'1'}]);assert.equal(state.executes,1);
  assert.deepEqual(state.frames.map(frame=>frame.op),['policy','prepare','policy','execute']);
  assert.equal(state.frames.at(-1).confirmed,false);assert.equal(state.frames.at(-1).collection,collection);
  assert.equal(await client.find('New name'),null);assert.equal(await client.originalReview('New name',true),null);
});

test('Authority retirement while execute is admitted preserves the unknown original despite a late success reply',async()=>{
  const {client,state}=fixture();await client.status();let release,entered;
  const gate=new Promise(resolve=>release=resolve),admitted=new Promise(resolve=>entered=resolve),call=client.hass.callWS;
  client.hass.callWS=async message=>{const reply=await call(message);if(JSON.parse(message.payload).op==='execute'){entered();await gate;}return reply;};
  const operation=client.mutate('add_category',{name:'Retained'});await admitted;const pending=client.pending;client.retire();client.cancelReads();release();
  await assert.rejects(operation,{code:'library_session_changed'});assert.equal(client.pending,pending);assert.equal(pending.phase,'unknown');assert.equal(state.executes,1);
  await assert.rejects(client.mutate('add_category',{name:'Never replayed'}),{code:'library_action_pending'});assert.equal(state.executes,1);
});

test('Captured collection and authority revision fence prepare without adding wire fields',async()=>{
  for(const options of [{expectedCollection:'33333333-3333-4333-8333-333333333333'},{expectedPolicyRevision:'2'}]){
    const {client,state}=fixture();await client.status();await assert.rejects(client.mutate('rotation_add_category',{identity,name:'New',parent:identity},options),{code:'library_session_changed'});assert.deepEqual(state.frames.map(frame=>frame.op),['policy']);assert.equal(client.pending,null);
  }
  const {client,state}=fixture();await client.status();await client.mutate('rotation_add_category',{identity,name:'New',parent:identity},{expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1'});assert.equal(state.executes,1);assert.equal(Object.hasOwn(state.frames.find(frame=>frame.op==='prepare'),'expectedCollection'),false);
});

test('A captured category-count generation fences prepare before a newly occupied category can be removed',async()=>{
  const {client,state}=fixture();await client.status();state.generation='2';
  await assert.rejects(client.mutate('rotation_delete_category',{identity,revision:'1'},{expectedGeneration:'1'}),{code:'stale_generation'});assert.deepEqual(state.frames.map(frame=>frame.op),['policy']);assert.equal(state.executes,0);assert.equal(client.unresolved,false);
  await client.mutate('rotation_delete_category',{identity,revision:'1'},{expectedGeneration:'2'});assert.equal(state.executes,1);assert.equal(state.frames.find(frame=>frame.op==='prepare').generation,'2');
});

test('Definitive owned validation rejections release only their matching pending action',async()=>{
  for(const code of ['duplicate_category','duplicate_name','invalid_library_name','stale_revision','stale_generation']){
    const {client,state}=fixture({failure:code});await client.status();
    await assert.rejects(client.mutate('add_category',{name:'Existing'}),{code});
    assert.equal(client.pending,null);assert.equal(client.unresolved,false);assert.equal(state.executes,1);
    state.failure=null;
    assert.equal((await client.mutate('add_category',{name:'New category'})).status,'committed');
    assert.equal(state.executes,2);assert.equal(state.frames.filter(frame=>frame.op==='reconcile').length,0);
  }
});

test('Uncertain transport, authority and result failures never release an owned original',async()=>{
  for(const code of ['library_unavailable','connected_unauthorized','invalid_library_response','operation_expired','operation_mismatch']){
    const {client,state}=fixture({failure:code});await client.status();
    await assert.rejects(client.mutate('add_category',{name:'Unknown'}),{code});
    assert.equal(client.pending.phase,'unknown');assert.equal(client.unresolved,true);
    await assert.rejects(client.mutate('add_category',{name:'Blocked'}),{code:'library_action_pending'});
    assert.equal(state.executes,1);
  }
});

test('Prepared warnings freeze the exact payload and require explicit confirmation',async()=>{
  const {client,state}=fixture({warning:true});await client.status();let confirm;
  client.confirmOwnedChange=descriptor=>{assert.equal(Object.isFrozen(descriptor.arguments.message),true);return new Promise(resolve=>{confirm=resolve;});};
  const args={identity,revision:'1',message:{version:1,bits:[['Blank']]}};
  const operation=client.mutate('overwrite',args);await state.prepared;
  while(!confirm)await Promise.resolve();args.message.bits[0][0]='Red';assert.equal(state.executes,0);confirm(true);await operation;
  assert.equal(state.frames.at(-1).arguments.message.bits[0][0],'Blank');assert.equal(state.frames.at(-1).confirmed,true);
});

test('Cancel and changed policy abandon preparation without dispatching a write',async()=>{
  for(const mode of ['cancel','policy']){
    const {client,state}=fixture({warning:true});await client.status();client.confirmOwnedChange=async()=>{if(mode==='policy')state.revision='2';return mode!=='cancel';};
    await assert.rejects(client.mutate('overwrite',{identity,revision:'1',message:{}}),{code:mode==='cancel'?'owned_cancelled':'stale_generation'});
    assert.equal(state.executes,0);assert.equal(client.pending,null);
  }
});

test('Lost replies retain one original and reconnect can only reconcile, never resend',async()=>{
  const {client,state,reconnect}=fixture({drop:true});await client.status();
  await assert.rejects(client.mutate('create',{name:'One create',category_id:identity,message:{}}),{code:'library_unavailable'});
  assert.equal(client.pending.phase,'unknown');assert.equal(client.unresolved,true);
  assert.throws(()=>client.retryOriginal(),{code:'library_action_pending'});
  await assert.rejects(client.mutate('create',{}),{code:'library_action_pending'});
  reconnect();await client.status();assert.equal((await client.reconcile()).status,'committed');assert.equal(state.executes,1);
  assert.equal(state.frames.filter(frame=>frame.op==='reconcile').length,1);
});

test('Unknown originals require a complete fresh review and an unchanged policy for acknowledgment',async()=>{
  const {client,state}=fixture({drop:true,committed:false});await client.status();await assert.rejects(client.mutate('create',{name:'Unknown',category_id:identity,message:{}}));
  assert.equal((await client.reconcile()).status,'pending');assert.equal(client.pending.phase,'unknown');
  const review=await client.ownedWriter.review();state.generation='2';
  await assert.rejects(client.ownedWriter.acknowledge(review),{code:'stale_generation'});assert.equal(client.unresolved,true);
  const current=await client.ownedWriter.review();await client.ownedWriter.acknowledge(current);
  assert.equal(client.pending,null);assert.equal(state.executes,1);assert.equal(client.ownedWriter.originals[0].state,'acknowledged');
  assert.deepEqual(Object.keys(client.ownedWriter.originals[0]).sort(),['state','token']);
});
