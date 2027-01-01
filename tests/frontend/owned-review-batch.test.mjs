import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryClient,libraryError} from '../../custom_components/vestahome/frontend/library-client.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
function fixture({product='Flagship',active=340,deleted=16,cost=250,receipt=null,change=()=>{}}={}){
  const note=product==='Note',collection=id(999),calls=[],batches=[];
  let clock=0,closingRevision='3';
  const pending={owned:true,phase:'unknown',reviewScope:'boards',reserved:{collection_id:collection,nonce:id(998),sequence:'1'},
    receiptExpectation:{generation:'7',identity:id(1),revision:'1'}};
  const message={version:1,rows:note?3:6,columns:note?15:22};
  message.bits=Array.from({length:message.rows},()=>Array(message.columns).fill('Blank'));
  const rows=Array.from({length:active+deleted},(_,index)=>({
    id:id(index+1),name:'Board '+index,revision:'1',category_id:id(997),is_original:false,
    device_type:product,trashed:index>=active,captured_utc:'2026-01-01T00:00:00Z',deleted_utc:null,message,
    ownership:{owner_group:null,creator_computer:null,private:false,lineage:id(index+1)},
  }));
  const client=new LibraryClient(new Set(['Blank']),note?'Note':null);
  client.connect({connection:{connected:true},async callWS({payload}){
    const request=JSON.parse(payload);
    calls.push(request);clock+=cost;
    const reply=result=>{
      change(request,result);
      return {payload:JSON.stringify({version:2,result})};
    };
    if(request.op==='policy')return reply({collection,generation:'8',policy_revision:closingRevision,group:null,role:null,aliases:{}});
    assert.equal(request.product,note?'Note':undefined);
    if(request.op==='reconcile'){assert.deepEqual(request.token,pending.reserved);return reply(receipt);}
    if(request.op==='get_boards'){
      assert.equal(request.generation,'8');
      batches.push(request.identities.length);
      return reply({generation:'8',entries:request.identities.map(key=>structuredClone(rows.find(row=>row.id===key))),remaining_ids:[]});
    }
    assert.equal(request.presentation,true);
    assert.equal(request.users_only,note);
    const page={generation:'8',entries:[],next_cursor:null,...(note?{product,policy_revision:'3'}:{})};
    if(request.op==='categories')return reply({...page,
      entries:[{id:id(997),category_id:null,name:'First',revision:'1',active_count:String(active),deleted_count:String(deleted)}],
      next_cursor:{collection_id:collection,generation:'8',position:'0',identity:id(997),
        scope:[note?'catalog-user-categories':'catalog-categories',null,false,product??'Flagship']},
      counts:{active:String(active),deleted:String(deleted),saved_active:'0',saved_deleted:'0'}});
    assert.equal(request.op,'items','The aggregate reader is unavailable');
    const source=rows.filter(row=>row.trashed===request.trashed);
    const offset=request.cursor?source.findIndex(row=>row.id===request.cursor.identity)+1:0;
    const entries=source.slice(offset,offset+request.limit).map(({id,name,revision,category_id,is_original,ownership})=>
      ({id,name,revision,category_id,...(note?{}:{is_original,ownership})}));
    const cursor=index=>({collection_id:collection,generation:'8',identity:source[index].id,position:String(source.length-index),
      scope:[note?'catalog-user-items':'catalog-items',null,request.trashed,product??'Flagship']});
    const end=offset+entries.length;
    return reply({...page,entries,next_cursor:end<source.length?cursor(end-1):null,previous_cursor:offset?cursor(offset):null});
  }});
  Object.assign(client,{owned:true,catalog:true,originalCollection:collection,pending});
  return {client,pending,rows,calls,batches,writer:client.ownedWriter,clock:()=>clock,setRevision:value=>{closingRevision=value;}};
}
async function fakeTime(f,action){const previous=globalThis.performance;globalThis.performance={now:f.clock};try{await action();}finally{globalThis.performance=previous;}}

test('Move to new category verifies both ordered references after checkpoint recovery',()=>{
  const {writer,pending}=fixture();
  pending.receiptExpectation={...pending.receiptExpectation,newCategory:true};
  const result={generation:'8',references:[{id:id(2),revision:'1'},{id:id(1),revision:'2'}],affected:null};
  assert.equal(writer.verifyOutcome(result,pending),result);
  for(const references of [result.references.slice(1),result.references.slice().reverse(),
    [result.references[0],{id:id(3),revision:'2'}],[result.references[0],{id:id(1),revision:'1'}],
    [{id:id(2),revision:'2'},result.references[1]]]){
    assert.throws(()=>writer.verifyOutcome({...result,references},pending),{code:'invalid_library_response'});
  }
});

test('Save requires explicit overwrite review even when prepare does not require a policy confirmation',async()=>{
  const f=fixture({active:1,deleted:0});
  f.client.pending=null;
  let reviews=0;
  const transport=f.client.transport.bind(f.client);
  f.client.transport=async(channel,request,...options)=>{
    if(request.op==='policy')return transport(channel,request,...options);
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
for(const product of ['Note','Flagship']){
  test(product+' recovery after peer changes needs only the verified original',async()=>{
    const receipt={generation:'8',references:[[id(1),'2']],affected:null};
    const f=fixture({product,receipt,change:(request,value)=>{
      if(request.op==='policy')value.generation='12';
    }});
    const outcome=await f.writer.reviewAndRecoverOriginal({
      expected:{collection:id(999),revision:'3',generation:'7'},
      confirm:()=>assert.fail('A verified receipt needs no missing-outcome acknowledgment'),
    });
    assert.equal(outcome.status,'committed');
    assert.equal(outcome.generation,'8');
    assert.deepEqual(f.calls.map(row=>row.op),['policy','reconcile']);
    assert.equal(f.client.unresolved,false);
  });

  test(product+' missing original needs exact active and Deleted counts before acknowledgment',async()=>{
    const f=fixture({product,active:73,deleted:17});
    const outcome=await f.writer.reviewAndRecoverOriginal({confirm:review=>{
      assert.deepEqual(review.items.map(item=>item.id),f.rows.map(item=>item.id));
      return true;
    }});
    assert.equal(outcome.status,'acknowledged');
    assert.deepEqual(f.calls.filter(row=>row.op==='categories').map(row=>row.limit),[1]);
    assert.deepEqual(f.calls.filter(row=>row.op==='items').map(row=>row.trashed),[false,false,true]);
    assert.deepEqual(f.batches,[16,16,16,16,9,16,1]);
    assert.equal(f.calls.filter(row=>row.op==='reconcile').length,2);
    assert.ok(f.calls.length<=18);
    assert.equal(f.calls.some(row=>['prepare','execute'].includes(row.op)),false);
    assert.equal(f.client.pending,null);
  });

  test(product+' recovery stays unresolved after a peer change during the closing receipt check',async()=>{
    let lookups=0;
    const f=fixture({product,active:1,deleted:1,change:(request,value)=>{
      if(request.op==='reconcile')lookups++;
      if(request.op==='policy'&&lookups===2)value.generation='9';
    }});
    await assert.rejects(f.writer.reviewAndRecoverOriginal({confirm:()=>true}),{code:'stale_generation'});
    assert.equal(lookups,2);
    assert.equal(f.client.pending,f.pending);
    assert.equal(f.client.unresolved,true);
    assert.equal(f.calls.some(row=>['prepare','execute'].includes(row.op)),false);
  });

  test(product+' incomplete review never opens confirmation or releases the original',async()=>{
    for(const [mode,change] of Object.entries({
      truncated:(op,value)=>{if(op==='items'&&value.next_cursor)value.next_cursor=null;},
      deletedGap:(op,value)=>{if(op==='categories')value.counts.deleted='2';},
      missingCounts:(op,value)=>{if(op==='categories')delete value.counts;},
      foreignCursor:(op,value)=>{if(op==='items'&&value.next_cursor)value.next_cursor.collection_id=id(1999);},
      wrongBoundary:(op,value)=>{if(op==='items'&&value.next_cursor)value.next_cursor.identity=id(1);},
      wrongScope:(op,value)=>{if(op==='items'&&value.next_cursor)value.next_cursor.scope[2]=true;},
      missingBoundary:(op,value)=>{if(op==='items'&&value.previous_cursor)value.previous_cursor=null;},
      stalePage:(op,value)=>{if(op==='items'&&value.previous_cursor)value.previous_cursor.generation=value.generation='9';},
      ...(product==='Flagship'?{
        changedOwnership:(op,value)=>{if(op==='get_boards')value.entries[0].ownership.lineage=id(98);},
      }:{
        staleAuthority:(op,value)=>{if(op==='items')value.policy_revision='4';},
        wrongKind:(op,value)=>{if(op==='items')value.entries[0].is_original=true;},
      }),
      wrongLifecycle:(op,value)=>{if(op==='get_boards')value.entries[0].trashed=true;},
      wrongName:(op,value)=>{if(op==='get_boards')value.entries[0].name='Another board';},
      incompleteBatch:(op,value)=>{if(op==='get_boards')value.remaining_ids=[id(10)];},
      staleBatch:(op,value)=>{if(op==='get_boards')value.generation='9';},
      denied:(op)=>{if(op==='get_boards')throw libraryError('connected_unauthorized');},
    })){
      const f=fixture({product,active:65,deleted:1,change:(request,result)=>change(request.op,result)});
      let opened=false;
      const code=['denied','foreignCursor','staleAuthority'].includes(mode)?'connected_unauthorized'
        :['staleBatch','stalePage'].includes(mode)?'stale_page':'invalid_library_response';
      await assert.rejects(f.writer.reviewAndRecoverOriginal({confirm:()=>{opened=true;return true;}}),{code},mode);
      assert.equal(opened,false,mode);
      assert.equal(f.client.pending,f.pending,mode);
      assert.equal(f.pending.phase,'unknown',mode);
      assert.equal(f.calls.filter(row=>row.op==='reconcile').length,1,mode);
      assert.equal(f.calls.some(row=>['prepare','execute'].includes(row.op)),false,mode);
    }
  });
}
test('Review rejects mismatched revisions, identities, original kinds and categories without releasing the unknown original',async()=>{
  for(const change of [{revision:'2'},{id:id(900)},{is_original:true},{category_id:id(901)}]){
    const f=fixture({active:1,deleted:0}),read=f.client.boardDetails.bind(f.client);f.client.boardDetails=async(...args)=>{const items=await read(...args);Object.assign(items[0],change);return items;};
    await assert.rejects(f.writer.review(),{code:change.revision?'stale_revision':'invalid_library_response'});assert.equal(f.client.pending,f.pending);assert.equal(f.pending.phase,'unknown');
  }
});
test('Review keeps its 30-second deadline and reports a review-specific error while retaining the original',async()=>{
  const f=fixture({active:1,deleted:0,cost:16000});await fakeTime(f,async()=>{await assert.rejects(f.writer.review(),{code:'library_review_limit'});assert.equal(f.client.pending,f.pending);assert.equal(f.pending.phase,'unknown');});
});
test('A changed closing policy prevents review publication without acknowledging the unknown original',async()=>{
  const f=fixture({active:1,deleted:0}),read=f.client.boardDetails.bind(f.client);f.client.boardDetails=async(...args)=>{const rows=await read(...args);f.setRevision('4');return rows;};
  await assert.rejects(f.writer.review(),{code:'stale_generation'});assert.equal(f.client.pending,f.pending);
});
test('Connection retirement after a batch prevents further review reads or release',async()=>{
  const f=fixture({active:32,deleted:0}),read=f.client.boardDetails.bind(f.client);f.client.boardDetails=async(...args)=>{const rows=await read(...args);f.client.generation++;return rows;};
  await assert.rejects(f.writer.review(),{code:'library_session_changed'});assert.equal(f.batches.length,1);assert.equal(f.client.pending,f.pending);
});

test('Retiring the reviewed view during the closing policy read preserves the original',async()=>{
  const f=fixture({active:1,deleted:0}),review=await f.writer.review();
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  const policy=f.client.ownedPolicy.bind(f.client);
  f.client.ownedPolicy=async()=>{entered.resolve();await release.promise;return policy();};
  let admitted=true;
  const acknowledgment=f.writer.acknowledge(review,()=>{if(!admitted)throw libraryError('owned_cancelled');});
  await entered.promise;
  admitted=false;
  release.resolve();
  await assert.rejects(acknowledgment,{code:'owned_cancelled'});
  assert.equal(f.client.pending,f.pending);
  assert.equal(f.pending.phase,'unknown');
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
