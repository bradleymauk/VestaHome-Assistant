import test from 'node:test';
import assert from 'node:assert/strict';
import {OwnedLibraryWriter} from '../../custom_components/vestahome/frontend/owned-library-writer.js';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
function fixture({active=340,deleted=16,cost=250}={}){
  let clock=0,closingRevision='3';const batches=[],pending={owned:true,phase:'unknown',reserved:{collection_id:id(999),nonce:id(998),sequence:'1'}};
  const rows=Array.from({length:active+deleted},(_,index)=>({id:id(index+1),revision:'1',category_id:id(997),is_original:false,trashed:index>=active,message:{bits:Array.from({length:6},()=>Array(22).fill('Blank'))}}));
  const client={owned:true,generation:1,hass:{connection:{connected:true}},pending,
    async transport(action,request){assert.equal(action,'request');assert.equal(request.op,'reconcile');assert.equal(request.token,pending.reserved);return null;},
    async ownedPolicy(){clock+=cost;return {collection:id(999),generation:'8',policy_revision:closingRevision};},
    async page(op,options){clock+=cost;if(op==='page_categories')return {generation:'8',entries:[],next_cursor:null};
      const source=rows.filter(row=>row.trashed===options.trashed),offset=options.cursor??0;return {generation:'8',entries:structuredClone(source.slice(offset,offset+64)),next_cursor:offset+64<source.length?offset+64:null};},
    async boardDetails(entries,generation){clock+=cost;assert.equal(generation,'8');batches.push(entries.length);return structuredClone(entries);},
    detail(){assert.fail('Review must use the verified batch reader');}};
  return {client,pending,rows,batches,writer:new OwnedLibraryWriter(client,libraryError,()=>false),clock:()=>clock,setRevision:value=>{closingRevision=value;}};
}
async function fakeTime(f,action){const previous=globalThis.performance;globalThis.performance={now:f.clock};try{await action();}finally{globalThis.performance=previous;}}

test('Save requires explicit overwrite review even when prepare does not require a policy confirmation',async()=>{
  const f=fixture({active:1,deleted:0});
  f.client.pending=null;
  f.client.clearPendingOriginal=(_owner,pending)=>{assert.equal(f.client.pending,pending);f.client.pending=null;};
  let reviews=0;
  f.client.transport=async(_channel,request)=>{
    assert.equal(request.op,'prepare','Cancel must never send a mutation');
    return {confirmation_required:false,token:f.pending.reserved};
  };
  await assert.rejects(f.writer.mutate('overwrite',{identity:id(1),revision:'1',message:f.rows[0].message},{
    review:descriptor=>{
      assert.equal(descriptor.arguments.identity,id(1));
      assert.equal(descriptor.arguments.revision,'1');
      reviews++;
      return false;
    },
  }),{code:'owned_cancelled'});
  assert.equal(reviews,1);
  assert.equal(f.client.pending,null);
});

test('A complete large unknown-original review batches every active and deleted payload within the existing deadline',async()=>{
  const f=fixture();await fakeTime(f,async()=>{const review=await f.writer.review();assert.equal(review.boards,356);assert.equal(review.items.length,356);assert.equal(f.batches.length,23);assert.ok(f.batches.every(size=>size>=1&&size<=16));assert.ok(f.clock()<30000);assert.equal(f.client.pending,f.pending);assert.ok(Object.isFrozen(review.items.at(-1).message.bits));});
});
test('Review rejects mismatched revisions, identities, original kinds and categories without releasing the unknown original',async()=>{
  for(const change of [{revision:'2'},{id:id(900)},{is_original:true},{category_id:id(901)}]){
    const f=fixture({active:1,deleted:0}),read=f.client.boardDetails;f.client.boardDetails=async(...args)=>{const items=await read(...args);Object.assign(items[0],change);return items;};
    await assert.rejects(f.writer.review(),{code:change.revision?'stale_revision':'invalid_library_response'});assert.equal(f.client.pending,f.pending);assert.equal(f.pending.phase,'unknown');
  }
});
test('Review keeps its 30-second deadline and reports a review-specific error while retaining the original',async()=>{
  const f=fixture({active:1,deleted:0,cost:16000});await fakeTime(f,async()=>{await assert.rejects(f.writer.review(),{code:'library_review_limit'});assert.equal(f.client.pending,f.pending);assert.equal(f.pending.phase,'unknown');});
});
test('A changed closing policy prevents review publication without acknowledging the unknown original',async()=>{
  const f=fixture({active:1,deleted:0}),read=f.client.boardDetails;f.client.boardDetails=async(...args)=>{const rows=await read(...args);f.setRevision('4');return rows;};
  await assert.rejects(f.writer.review(),{code:'stale_generation'});assert.equal(f.client.pending,f.pending);
});
test('Connection retirement after a batch prevents further review reads or release',async()=>{
  const f=fixture({active:32,deleted:0}),read=f.client.boardDetails;f.client.boardDetails=async(...args)=>{const rows=await read(...args);f.client.generation++;return rows;};
  await assert.rejects(f.writer.review(),{code:'library_session_changed'});assert.equal(f.batches.length,1);assert.equal(f.client.pending,f.pending);
});

test('Retiring the reviewed view during the closing policy read preserves the original',async()=>{
  const f=fixture({active:1,deleted:0}),review=await f.writer.review();
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  const policy=f.client.ownedPolicy;
  f.client.ownedPolicy=async()=>{entered.resolve();await release.promise;return policy();};
  let admitted=true;
  const acknowledgment=f.writer.acknowledge(review,()=>{if(!admitted)throw libraryError('owned_cancelled');});
  await entered.promise;
  admitted=false;
  release.resolve();
  await assert.rejects(acknowledgment,{code:'owned_cancelled'});
  assert.equal(f.client.pending,f.pending);
  assert.deepEqual(f.writer.originals,[]);
});

test('Only a complete review from this writer can acknowledge the original',async()=>{
  const f=fixture({active:1,deleted:1});
  f.rows[1].id=f.rows[0].id;
  await assert.rejects(f.writer.review(),{code:'invalid_library_response'});
  assert.equal(f.client.pending,f.pending);
  f.rows[1].id=id(2);
  const review=await f.writer.review();
  await assert.rejects(f.writer.acknowledge({...review}),{code:'library_action_pending'});
  assert.equal(f.client.pending,f.pending);
  await f.writer.acknowledge(review);
  assert.equal(f.client.pending,null);
});
