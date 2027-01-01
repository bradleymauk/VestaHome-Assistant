import test from 'node:test';
import {browserUser} from './library-session.mjs';
import assert from 'node:assert/strict';
import {LibraryClient,submitLibraryBoard} from '../../custom_components/vestahome/frontend/library-client.js';
import {acceptsPreparedOwnedIntent,createOwnedLibraryConsent} from '../../custom_components/vestahome/frontend/owned-library-ui.js';

const collection='11111111-1111-4111-8111-111111111111',identity='22222222-2222-4222-8222-222222222222',nonce='33333333-3333-4333-8333-333333333333';

test('Reviewed purge consent stays with its client and uses the shared Board or Rotation prompt',async()=>{
  const note={product:'Note'},flagship={product:'Flagship'},prompts=[];
  const descriptor={command:'rotation_purge_selected',arguments:{targets:[{identity,revision:'3'}]}};
  const active={client:flagship,confirms:candidate=>candidate===descriptor};
  const options={
    sequence:()=>active,rotationName:()=> 'Reviewed rotation',boardName:()=> 'Reviewed board',
    confirmPurge:(names,kind)=>{prompts.push([kind,names]);return false;},
  };
  assert.equal(await createOwnedLibraryConsent(flagship,options)(descriptor),true);
  const consent=createOwnedLibraryConsent(note,options);
  assert.equal(await consent(descriptor),false);
  active.client=note;
  assert.equal(await consent(descriptor),true);
  assert.equal(await consent({...descriptor,arguments:{targets:[{identity,revision:'4'}]}}),false);
  assert.equal(await consent({command:'purge_selected',arguments:{identities:[identity]}}),false);
  assert.deepEqual(prompts,[
    ['rotation',['Reviewed rotation']],['rotation',['Reviewed rotation']],['board',['Reviewed board']],
  ]);
});

test('Board overwrites accept only their own preparation through held consent',async()=>{
  for(const product of ['Flagship','Note']){
    for(const competing of [false,true]){
      const {client,state}=fixture({warning:true});
      client.product=product;
      await client.status();
      client.find=async()=>({id:identity,name:'Existing',revision:'1',message:{}});
      let confirms=0;
      const save=submitLibraryBoard({
        client,page:{generation:'1',collection,revision:'1'},name:'Existing',message:{},check(){},
        confirm:async()=>{
          confirms++;
          assert.equal(client.pending.phase,'prepared');
          client.externalPending=()=>competing;
          return true;
        },
        write:(command,args,options)=>client.mutate(command,args,options),
      });
      if(competing)await assert.rejects(save,{code:'owned_cancelled'});
      else await save;
      assert.equal(confirms,1);
      assert.equal(state.executes,competing?0:1);
    }
  }
});

test('Exactly fenced no-dialog rotation moves use fresh transactional execution authority',async()=>{
  const {client,state}=fixture({advance:true});await client.status();
  await client.mutate('rotation_move',{identity,revision:'1',category_id:nonce},
    {requestDelta:true,expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1'});
  assert.deepEqual(state.frames.map(frame=>frame.op),['policy','direct']);
  assert.equal(state.frames[1].policy_revision,'1');
  assert.equal(state.executes,1);assert.equal(client.pending.outcome.generation,'2');
});

test('The production immediate-intent owner shares the bounded move fence; delayed review does not',async()=>{
  for(const delayed of [false,true]){
    const {client,state}=fixture({warning:true,advance:true});await client.status();
    client.confirmOwnedChange=async(descriptor,accept)=>{
      if(delayed)await Promise.resolve();
      return acceptsPreparedOwnedIntent(client,descriptor,accept);
    };
    await client.mutate('rotation_move',{identity,revision:'1',category_id:nonce},
      {requestDelta:true,expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1'});
    assert.equal(state.frames.filter(row=>row.op==='policy').length,delayed?3:2);
    assert.equal(state.frames.at(-1).confirmed,true);
  }
});

test('Direct moves bind fresh policy and only a verified warning leads to a separate review',async()=>{
  for(const mode of ['warning','generation','collection','revision','delta','destination']){
    const {client,state}=fixture({warning:mode==='warning',advance:true});await client.status();client.confirmOwnedChange=async()=>true;
    const options={requestDelta:true,expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1'};
    if(mode==='generation')delete options.expectedGeneration;
    if(mode==='collection')delete options.expectedCollection;
    if(mode==='revision')delete options.expectedPolicyRevision;
    if(mode==='delta')options.requestDelta=false;
    await client.mutate('rotation_move',{identity,revision:'1',category_id:mode==='destination'?'not-an-id':nonce},options);
    assert.deepEqual(state.frames.map(frame=>frame.op),mode==='warning'?
      ['policy','direct','policy','prepare','policy','execute']:['policy','direct'],mode);
  }
});

test('An unrelated refusal cannot clear an original or trigger a second request',async()=>{
  const {client,state}=fixture();await client.status();
  const call=client.hass.callWS;
  client.hass.callWS=async message=>{
    const response=await call(message);
    if(JSON.parse(message.payload).op!=='direct')return response;
    return {payload:JSON.stringify({version:2,result:{nonce,rejection:'connected_confirmation_required'}})};
  };
  await assert.rejects(client.mutate('rename',{identity,revision:'1',name:'New'}),{code:'invalid_library_response'});
  assert.equal(client.pending.phase,'unknown');
  assert.deepEqual(state.frames.map(frame=>frame.op),['policy','direct']);
  assert.equal((await client.reconcile()).status,'committed');
  assert.equal(state.executes,1);
});

test('Fenced rotation moves retain uncertain originals on lost replies or changed authority without replay',async()=>{
  for(const failure of ['library_unavailable','connected_policy_changed','connected_unauthorized','stale_revision']){
    const {client,state}=fixture({advance:true,failure});await client.status();
    await assert.rejects(client.mutate('rotation_move',{identity,revision:'1',category_id:nonce},
      {requestDelta:true,expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1'}));
    assert.equal(state.executes,1);assert.equal(state.frames.filter(row=>row.op==='policy').length,1);
    if(['library_unavailable','connected_policy_changed','connected_unauthorized'].includes(failure)){
      assert.equal(client.pending.phase,'unknown');state.failure=null;state.generation='2';
      assert.equal((await client.reconcile()).status,'committed');assert.equal(state.executes,1);
      assert.equal(state.frames.filter(row=>row.op==='prepare').length,0);
    }
  }
});

test('An explicit ordinary action accepts only its exact current prepared intent without an extra dialog',async()=>{
  for(const command of ['overwrite','rotation_move','rotation_rename','rotation_save','set_privacy']){
    const {client,state}=fixture({warning:true,advance:command==='rotation_move'||command==='rotation_rename'});await client.status();let confirmations=0;
    client.confirmOwnedChange=descriptor=>{confirmations++;assert.equal(acceptsPreparedOwnedIntent(client,{...descriptor}),false);return acceptsPreparedOwnedIntent(client,descriptor);};
    await client.mutate(command,{identity,revision:'1',name:'Reviewed action'},{expectedArchive:false});
    assert.equal(confirmations,1);assert.equal(state.executes,1);assert.equal(state.frames.at(-1).confirmed,true);
    assert.equal(state.frames.at(-1).token.nonce,nonce);
  }
});

test('Prepared-intent consent cannot approve a purge, stale authority or a lost original',async()=>{
  for(const command of ['purge','purge_selected','rotation_purge','rotation_purge_selected']){
    const descriptor=Object.freeze({command,arguments:{}}),client={pending:{owned:true,phase:'prepared'}};client.pending.descriptor=descriptor;
    assert.equal(acceptsPreparedOwnedIntent(client,descriptor),false);
  }
  const stale=fixture({warning:true});await stale.client.status();
  stale.client.confirmOwnedChange=descriptor=>{stale.state.revision='2';return acceptsPreparedOwnedIntent(stale.client,descriptor);};
  await assert.rejects(stale.client.mutate('overwrite',{identity,revision:'1'}),{code:'stale_generation'});assert.equal(stale.state.executes,0);
  const lost=fixture({warning:true,drop:true});await lost.client.status();let intent;
  lost.client.confirmOwnedChange=descriptor=>{intent=descriptor;return acceptsPreparedOwnedIntent(lost.client,descriptor);};
  await assert.rejects(lost.client.mutate('overwrite',{identity,revision:'1'}),{code:'library_unavailable'});
  assert.equal(acceptsPreparedOwnedIntent(lost.client,intent),false);
  await assert.rejects(lost.client.mutate('overwrite',{identity,revision:'1'}),{code:'library_action_pending'});assert.equal(lost.state.executes,1);
});
function signal(){let release;const promise=new Promise(resolve=>{release=resolve;});return {promise,release};}
function fixture({warning=false,drop=false,committed=true,failure=null,advance=false,archivesRotation=false}={}){
  const state={generation:'1',revision:'1',frames:[],executes:0,failure,committed},client=new LibraryClient(new Set(['Blank']));let prepared;
  state.prepared=new Promise(resolve=>{prepared=resolve;});
  let original;
  function outcome(request){
    const {command,arguments:args,generation}=request;
    const value={generation:String(BigInt(generation)+1n),references:[],affected:null};
    if(command.startsWith('rotation_')&&command.endsWith('_category'))value.affected=1;
    else if(command==='create'||command==='add_category')value.references.push([identity,'1']);
    else if(command!=='reorder_categories'){
      if(command==='move_to_new_category'||command==='move_graphic_to_new_category')value.references.push([collection,'1']);
      value.references.push([args.identity,String(BigInt(args.revision)+1n)]);
      if(command==='overwrite'||command==='rotation_save'&&archivesRotation)value.references.push([nonce,'1']);
    }
    return value;
  }
  const user=browserUser(),hass=()=>({user,connection:{connected:true},async callWS(message){
    if(message.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};
    const request=JSON.parse(message.payload);state.frames.push(request);let result;
    switch(request.op){
      case 'policy':result={collection:state.collection??collection,generation:state.generation,policy_revision:state.revision,group:null,role:null,aliases:{}};break;
      case 'prepare':assert.equal(request.version,2);result={token:{collection_id:collection,sequence:'1',nonce},confirmation_required:warning};prepared();break;
      case 'direct':
        if(warning){result={nonce:request.nonce,rejection:'connected_confirmation_required'};break;}
        assert.equal(request.policy_revision,state.revision);
        // Unwarned direct commands exercise the same receipt shape.
      case 'execute':
        state.executes++;original=outcome(request);
        if(drop||state.failure)throw Object.assign(Error('synthetic rejection'),{code:state.failure||'library_unavailable'});
        if(advance)state.generation=original.generation;result=original;break;
      case 'reconcile_direct':
        assert.equal(request.nonce,state.frames.find(frame=>frame.op==='direct').nonce);
      case 'reconcile':result=state.committed?original:null;break;
      case 'rotation_category_counts':result={format:1,generation:state.generation,next:null,
        entries:[{id:identity,name:'Root',revision:'1',parent:null,active_count:0,deleted_count:0}]};break;
      case 'rotation_items':result={format:1,generation:state.generation,entries:[],next:null};break;
      case 'categories':result={generation:state.generation,entries:[],next_cursor:null,
        counts:{active:'0',deleted:'0',saved_active:'0',saved_deleted:'0'}};break;
      case 'items':result={generation:state.generation,entries:[],next_cursor:null};break;
      case 'find_name':result={generation:state.generation,entry:null};break;
      case 'find_original':result=null;break;
      default:assert.fail('Unexpected synthetic owned operation: '+request.op);
    }
    return {payload:JSON.stringify({version:2,result})};
  }});
  client.connect(hass());return {client,state,reconnect(){client.connect(hass());}};
}

for(const product of ['Flagship','Note'])test(product+' warned single Board Delete requires the exact name before dispatch',async()=>{
  for(const answer of ['accept','decline','stale']){
    const {client,state}=fixture({warning:true});
    if(product==='Note')client.product=product;
    await client.status();
    const names=[];
    client.confirmOwnedChange=createOwnedLibraryConsent(client,{
      sequence:()=>null,
      boardName:(id,revision)=>id===identity&&revision==='1'&&answer!=='stale'?'Reviewed board':null,
      confirmDelete:name=>{names.push(name);assert.equal(state.executes,0);return answer==='accept';},
    });
    const write=client.mutate('delete',{identity,revision:'1'});
    if(answer==='accept')await write;
    else await assert.rejects(write,{code:'owned_cancelled'});
    assert.deepEqual(names,answer==='stale'?[]:['Reviewed board']);
    assert.equal(state.executes,answer==='accept'?1:0);
    assert.equal(client.unresolved,false);
  }
});

test('Fenced no-dialog board delete uses transactional execution authority without an extra policy round trip',async()=>{
  const {client,state}=fixture();await client.status();
  await client.mutate('delete',{identity,revision:'1'},
    {requestDelta:true,expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1'});
  assert.deepEqual(state.frames.map(frame=>frame.op),['policy','prepare','execute']);
  assert.equal(state.executes,1);assert.equal(state.frames.at(-1).confirmed,false);
});

test('Confirmed or incompletely fenced deletes retain their pre-execute policy check',async()=>{
  for(const mode of ['warning','generation','collection','revision','delta']){
    const {client,state}=fixture({warning:mode==='warning'});await client.status();client.confirmOwnedChange=async()=>true;
    const options={requestDelta:true,expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1'};
    if(mode==='generation')delete options.expectedGeneration;
    if(mode==='collection')delete options.expectedCollection;
    if(mode==='revision')delete options.expectedPolicyRevision;
    if(mode==='delta')options.requestDelta=false;
    await client.mutate('delete',{identity,revision:'1'},options);
    assert.deepEqual(state.frames.map(frame=>frame.op),['policy','prepare','policy','execute']);
  }
});

test('Fenced deletes retain unknown originals after lost replies and authority rejections, without replay',async()=>{
  for(const failure of ['library_unavailable','connected_policy_changed','connected_unauthorized']){
    const {client,state}=fixture({failure});await client.status();
    await assert.rejects(client.mutate('delete',{identity,revision:'1'},
      {requestDelta:true,expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1'}));
    assert.equal(client.pending.phase,'unknown');assert.equal(state.executes,1);
    state.failure=null;assert.equal((await client.reconcile()).status,'committed');
    assert.equal(state.executes,1);assert.equal(state.frames.filter(frame=>frame.op==='prepare').length,1);
  }
});

test('A disconnected name lookup never submits an unscoped request',async()=>{
  const {client,state}=fixture();
  await assert.rejects(client.find('New name'),{code:'connected_unauthorized'});
  assert.deepEqual(state.frames,[]);
});

test('Owned creation uses a current policy and translates strict v2 committed metadata',async()=>{
  const {client,state}=fixture();await client.status();
  const result=await client.mutate('create',{name:'New board',category_id:identity,message:{version:1,bits:[]}});
  assert.equal(result.status,'committed');assert.deepEqual(result.references,[{id:identity,revision:'1'}]);assert.equal(state.executes,1);
  assert.deepEqual(state.frames.map(frame=>frame.op),['policy','prepare','policy','execute']);
  assert.equal(state.frames.at(-1).confirmed,false);assert.equal(state.frames.at(-1).collection,collection);
  assert.equal(await client.find('New name'),null);assert.equal(await client.originalReview('New name',true),null);
});

for(const product of ['Flagship','Note'])for(const [command,args] of [
  ['move_to_new_category',{identity,revision:'2',name:'Events'}],
  ['move_graphic_to_new_category',{identity,revision:'1',generation:'1',name:'Events'}],
  ['rotation_save',{identity,revision:'0',name:'Private draft',definition:{entries:[]}}],
  ['rotation_rename',{identity,revision:'2',name:'New name',category_id:nonce}],
  ['rotation_move',{identity,revision:'2',category_id:nonce}],
  ['rotation_delete',{identity,revision:'2'}],
])test(`${product} ${command} lost reply survives reload as an actor-scoped receipt without redispatching the write`,async()=>{
  const {client,state}=fixture({drop:true});client.product=product;await client.status();
  await assert.rejects(client.mutate(command,args),{code:'library_unavailable'});
  assert.equal(sessionStorage.length,1);
  const direct=['rotation_rename','rotation_move'].includes(command);
  const change=state.frames.find(frame=>frame.op===(direct?'direct':'execute'));
  const reserved=direct?{collection_id:collection,direct:true,nonce:change.nonce}:{collection_id:collection,sequence:'1',nonce};
  const compound=command.endsWith('_to_new_category');
  assert.deepEqual(JSON.parse(sessionStorage.getItem(client.pending.receiptKey)),{reserved,
    expectation:{generation:'1',identity,revision:args.revision,...(compound?{newCategory:true}:{})},
    scope:compound?'boardCategories':'rotations'});
  const other=new LibraryClient(client.values,product);
  other.connect({...client.hass,user:{id:'other'}});await other.status();await other.ownedPolicy();
  assert.equal(other.pending,null);
  const reloaded=new LibraryClient(client.values,product);reloaded.connect(client.hass);await reloaded.status();
  await assert.rejects(reloaded.mutate('create',{name:'Another draft'}),{code:'library_action_pending'});
  assert.equal(reloaded.pending.phase,'unknown');
  const recovered=await reloaded.reconcile();
  assert.equal(recovered.status,'committed');
  assert.deepEqual(recovered.references,[...(compound?[{id:collection,revision:'1'}]:[]),
    {id:identity,revision:String(Number(args.revision)+1)}]);
  const originals=state.frames.filter(frame=>frame.op===(direct?'reconcile_direct':'reconcile'));
  assert.equal(originals.length,1);assert.equal(originals[0].product??'Flagship',product);
  if(direct)assert.deepEqual([originals[0].nonce,originals[0].collection,originals[0].generation],[change.nonce,collection,'1']);
  else assert.deepEqual(originals[0].token,change.token);
  assert.equal(state.executes,1);assert.equal(state.frames.filter(frame=>frame.op==='prepare').length,direct?0:1);
  assert.equal(sessionStorage.length,0);
});

test('A mismatched rotation receipt leaves the original available for lookup',async()=>{
  const {client,state}=fixture();await client.status();
  const call=client.hass.callWS;
  client.hass.callWS=async message=>{
    const response=await call(message);
    if(JSON.parse(message.payload).op!=='execute')return response;
    const envelope=JSON.parse(response.payload);envelope.result.references=[[nonce,'1']];
    return {payload:JSON.stringify(envelope)};
  };
  await assert.rejects(client.mutate('rotation_save',{identity,revision:'0'}),{code:'invalid_library_response'});
  assert.equal(client.pending.phase,'unknown');
  assert.deepEqual((await client.reconcile()).references,[{id:identity,revision:'1'}]);
  assert.equal(state.executes,1);
});

test('A rotation move requires the exact next revision and recovers the original without executing again',async()=>{
  const {client,state}=fixture();await client.status();
  const call=client.hass.callWS;
  client.hass.callWS=async message=>{
    const response=await call(message),{op}=JSON.parse(message.payload);
    if(op!=='direct'&&op!=='reconcile_direct')return response;
    const receipt={generation:'2',references:[[identity,op==='direct'?'3':'2']],affected:null};
    return {payload:JSON.stringify({version:2,result:receipt})};
  };
  await assert.rejects(client.mutate('rotation_move',{identity,revision:'1',category_id:nonce}),{code:'invalid_library_response'});
  assert.equal(client.pending.phase,'unknown');
  assert.deepEqual((await client.reconcile()).references,[{id:identity,revision:'2'}]);
  assert.equal(state.executes,1);
});

test('A duplicate rotation archive reference cannot settle the original',async()=>{
  const {client,state}=fixture({archivesRotation:true});await client.status();
  const call=client.hass.callWS;
  client.hass.callWS=async message=>{
    const response=await call(message);
    if(JSON.parse(message.payload).op!=='execute')return response;
    const envelope=JSON.parse(response.payload);
    envelope.result.references[1]=[identity,'1'];
    return {payload:JSON.stringify(envelope)};
  };
  await assert.rejects(client.mutate('rotation_save',{identity,revision:'1'},{expectedArchive:true}),{code:'invalid_library_response'});
  assert.equal(client.pending.phase,'unknown');
  assert.equal((await client.reconcile()).status,'committed');
  assert.equal(state.executes,1);
});

for(const mode of ['review','acknowledgment','lookup'])test('A delayed '+mode+' cannot alter an original resolved by another request',async()=>{
  const {client,state}=fixture({drop:true});await client.status();
  await assert.rejects(client.mutate('rotation_save',{identity,revision:'0'}),{code:'library_unavailable'});
  const writer=client.ownedWriter,original=client.pending,review=await writer.review();
  const held=signal(),entered=signal(),policy=client.ownedPolicy.bind(client);
  let first=true;
  client.ownedPolicy=async()=>{
    const value=await policy();
    if(first){first=false;entered.release();await held.promise;}
    return value;
  };
  const late=mode==='review'?writer.review():mode==='lookup'?writer.reconcile():writer.acknowledge(review);
  await entered.promise;
  try{
    if(mode==='lookup')assert.equal((await writer.acknowledge(review)).status,'committed');
    else assert.equal((await writer.reconcile()).status,'committed');
  }finally{held.release();}
  await assert.rejects(late,{code:'library_action_pending'});
  assert.equal(client.pending,original);
  assert.equal(original.phase,'committed');
  assert.equal(state.frames.filter(frame=>frame.op==='reconcile').length,1);
  assert.equal(state.executes,1);
});

test('A rapid mixed write cannot reserve or clear the first review while policy is pending',async()=>{
  const {client,state}=fixture({warning:true});await client.status();
  const policy=signal(),confirmation=signal(),reviewing=signal(),call=client.hass.callWS;
  client.hass.callWS=async message=>{
    if(JSON.parse(message.payload).op==='policy')await policy.promise;
    return call(message);
  };
  client.confirmOwnedChange=()=>{reviewing.release();return confirmation.promise;};
  const first=client.mutate('overwrite',{identity,revision:'1',message:{}});
  await assert.rejects(client.mutate('add_category',{name:'Competing'}),{code:'library_action_pending'});
  assert.equal(client.pending,null);
  policy.release();await reviewing.promise;
  const pending=client.pending;
  await assert.rejects(client.reconcile(),{code:'library_action_pending'});
  await assert.rejects(client.mutate('move',{identity,revision:'1',category_id:nonce}),{code:'library_action_pending'});
  assert.equal(client.pending,pending);
  confirmation.release(true);
  assert.equal((await first).status,'committed');
  assert.deepEqual(state.frames.map(frame=>frame.op),['policy','prepare','policy','execute']);
});

test('Board and category writes wait for a local read before their one execute dispatch',async()=>{
  for(const [command,args] of [
    ['create',{name:'New board',category_id:identity,message:{}}],
    ['move',{identity,revision:'1',category_id:nonce}],
    ['add_category',{name:'New category'}],
    ['reorder_categories',{identities:[identity,nonce],generation:'1'}],
  ]){
    for(const disconnect of [false,true]){
      const {client,state}=fixture();await client.status();
      const held=signal(),reading=signal(),call=client.hass.callWS,policy=client.ownedPolicy.bind(client);
      const wait=client.waitForIdle.bind(client),waiting=signal();
      client.waitForIdle=()=>{waiting.release();return wait();};
      let checks=0,read;
      client.hass.callWS=async message=>{
        if(JSON.parse(message.payload).op==='items'){reading.release();await held.promise;}
        return call(message);
      };
      client.ownedPolicy=async()=>{
        const proof=await policy();
        if(++checks===(command==='move'?1:2))read=client.transport('request',{version:2,op:'items'},true);
        return proof;
      };
      const write=client.mutate(command,args);
      await reading.promise;
      await waiting.promise;
      assert.equal(client.pending.phase,'prepared');
      assert.equal(state.executes,0);
      if(disconnect)client.disconnect();
      held.release();
      if(disconnect){
        await assert.rejects(read,{code:'library_session_changed'});
        await assert.rejects(write,{code:'library_session_changed'});
        assert.equal(client.pending,null);
        assert.equal(state.executes,0);
      }else{
        await read;
        assert.equal((await write).status,'committed');
        assert.deepEqual(state.frames.map(frame=>frame.op),command==='move'?['policy','items','direct']:['policy','prepare','policy','items','execute']);
        assert.equal(state.executes,1);
      }
    }
  }
});

test('Authority retirement while execute is admitted preserves the unknown original despite a late success reply',async()=>{
  const {client,state}=fixture();await client.status();let release,entered;
  const gate=new Promise(resolve=>release=resolve),admitted=new Promise(resolve=>entered=resolve),call=client.hass.callWS;
  client.hass.callWS=async message=>{const reply=await call(message);if(JSON.parse(message.payload).op==='execute'){entered();await gate;}return reply;};
  const operation=client.mutate('add_category',{name:'Retained'});await admitted;const pending=client.pending;client.retire();client.cancelReads();release();
  await assert.rejects(operation,{code:'library_session_changed'});assert.equal(client.pending,pending);assert.equal(pending.phase,'unknown');assert.equal(state.executes,1);
  await assert.rejects(client.mutate('add_category',{name:'Never replayed'}),{code:'library_action_pending'});assert.equal(state.executes,1);
});

function holdReply(client,op,rejection=null){
  const held=signal(),admitted=signal(),call=client.hass.callWS;
  client.hass.callWS=async message=>{
    const response=await call(message);
    if(message.action==='request'&&JSON.parse(message.payload).op===op){
      admitted.release();
      await held.promise;
      if(rejection)throw Object.assign(Error('late rejection'),{code:rejection});
    }
    return response;
  };
  return {admitted:admitted.promise,release:held.release};
}

test('A delayed prepare cannot bind a reviewed delete to a different active collection',async()=>{
  const {client,state}=fixture();await client.status();
  const held=holdReply(client,'prepare');
  const operation=client.mutate('delete',{identity,revision:'1'},{
    requestDelta:true,expectedCollection:collection,expectedGeneration:'1',expectedPolicyRevision:'1',
  });
  await held.admitted;
  state.collection='44444444-4444-4444-8444-444444444444';
  await client.ownedPolicy(false,()=>{},'policy-total',true);
  held.release();
  await assert.rejects(operation,{code:'library_session_changed'});
  assert.equal(client.pending,null);assert.equal(state.executes,0);
});

test('A late validation error after an authority change cannot release the original',async()=>{
  const {client,state}=fixture();await client.status();
  const held=holdReply(client,'direct','stale_revision');
  const operation=client.mutate('rename',{identity,revision:'1',name:'Reviewed'});
  await held.admitted;
  const actor=client.hass.user;
  client.hass.user=browserUser();
  held.release();
  await assert.rejects(operation,{code:'library_session_changed'});
  assert.equal(client.pending.phase,'unknown');
  const reloaded=new LibraryClient(client.values);reloaded.connect({...client.hass,user:actor});await reloaded.status();
  assert.equal((await reloaded.reconcile()).status,'committed');
  assert.equal(state.executes,1);
});

for(const product of ['Flagship','Note'])for(const command of ['move','rotation_move'])
test(`${product} ${command} retains its exact original when another collection becomes active before the reply`,async()=>{
  const {client,state}=fixture({advance:true});client.product=product;await client.status();
  const held=holdReply(client,'direct');
  const operation=client.mutate(command,{identity,revision:'1',category_id:nonce},{
    savedMove:true,checkCurrent(){},expectedCollection:collection,expectedGeneration:'1',expectedPolicyRevision:'1',
  });
  await held.admitted;
  const original=client.pending;
  state.collection='44444444-4444-4444-8444-444444444444';
  await client.ownedPolicy();
  assert.equal(client.pending,null);
  await assert.rejects(client.mutate('rename',{identity,revision:'1',name:'Blocked'}),{code:'library_action_pending'});
  held.release();
  await assert.rejects(operation,{code:'library_action_pending'});
  assert.equal(client.pending,null);
  assert.equal(original.phase,'unknown');
  state.collection=collection;
  const reloaded=new LibraryClient(client.values,product);reloaded.connect(client.hass);await reloaded.status();
  const recovered=await reloaded.reconcile();
  assert.deepEqual(recovered.references,[{id:identity,revision:'2'}]);
  const lookups=state.frames.filter(frame=>frame.op==='reconcile_direct');
  assert.deepEqual(lookups.map(row=>[row.nonce,row.collection,row.generation,row.product??'Flagship']),
    [[original.reserved.nonce,collection,'1',product]]);
  assert.equal(state.executes,1);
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
  const options={expectedGeneration:'2',expectedCollection:collection,expectedPolicyRevision:'1',checkCurrent(){}};
  await assert.rejects(client.mutate('rotation_delete_category',{identity,revision:'1'},options),{code:'invalid_library_request'});
  await client.mutate('rotation_delete_category',{identity,revision:'1'},{...options,review:(_descriptor,required)=>!required});
  assert.equal(state.executes,1);
  const prepared=state.frames.find(frame=>frame.op==='prepare');
  assert.equal(prepared.generation,'2');assert.equal(prepared.policy_revision,'1');
  assert.equal(state.frames.at(-1).confirmed,false);
});

test('Rotation removal never accepts a generic prepared warning or a stale approved review',async()=>{
  for(const mode of ['empty','generation','authority','retired','confirmed']){
    const {client,state}=fixture({warning:true});await client.status();
    client.confirmOwnedChange=()=>assert.fail('Category review cannot use generic consent');
    const options={expectedGeneration:'1',expectedCollection:collection,expectedPolicyRevision:'1',
      checkCurrent(){if(mode==='retired'&&state.frames.some(frame=>frame.op==='prepare'))throw Object.assign(Error(),{code:'owned_cancelled'});},
      review:(_descriptor,required)=>{
        assert.equal(required,true);
        if(mode==='generation')state.generation='2';
        if(mode==='authority')state.revision='2';
        return mode!=='empty';
      }};
    const pending=client.mutate('rotation_delete_category',{identity,revision:'1'},options);
    if(mode==='confirmed'){
      await pending;assert.equal(state.executes,1);assert.equal(state.frames.at(-1).confirmed,true);
    }else{
      await assert.rejects(pending,{code:['retired','empty'].includes(mode)?'owned_cancelled':'stale_generation'});
      assert.equal(state.executes,0);
    }
    assert.equal(client.unresolved,false);
  }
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
  for(const code of ['library_busy','library_unavailable','connected_unauthorized','invalid_library_response','operation_expired','operation_mismatch']){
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

for(const product of ['Flagship','Note'])test(product+' retires stale Board and Rotation consent before dispatch',async()=>{
  const outcomes={cancel:'owned_cancelled',policy:'stale_generation',actor:'library_session_changed',
    role:'library_session_changed',reconnect:'library_session_changed',competing:'library_action_pending'};
  for(const command of ['overwrite','delete','rotation_delete'])for(const [mode,code] of Object.entries(outcomes)){
    const {client,state}=fixture({warning:true});
    client.product=product;
    await client.status();
    client.confirmOwnedChange=async()=>{
      if(mode==='policy')state.revision='2';
      if(mode==='actor')client.hass.user.id='replacement';
      if(mode==='role')client.hass.user.is_admin=true;
      if(mode==='reconnect'){
        client.hass.connection={connected:true};
        client.connect(client.hass);
        await client.status();
      }
      if(mode==='competing')client.externalPending=()=>true;
      return mode!=='cancel';
    };
    const args={identity,revision:'1',...(command==='overwrite'?{message:{}}:{})};
    await assert.rejects(client.mutate(command,args),{code});
    assert.equal(state.executes,0);assert.equal(client.pending,null);
    assert.equal(sessionStorage.length,0);
  }
});

for(const product of ['Flagship','Note'])test(product+' restores an unknown write only for the original actor after in-place turnover',async()=>{
  for(const command of ['delete','rotation_delete']){
    const {client,state}=fixture({drop:true});
    client.product=product;
    await client.status();
    await assert.rejects(client.mutate(command,{identity,revision:'1'}),{code:'library_unavailable'});
    const pending=client.pending,owner=client.hass.user.id;
    client.hass.user.id='replacement';
    await assert.rejects(client.reconcile(),{code:'library_session_changed'});
    assert.equal(client.pending,pending);
    client.connect(client.hass);
    await client.status();
    await client.ownedPolicy();
    assert.equal(client.pending,null);
    assert.equal(sessionStorage.length,1);
    const reloaded=new LibraryClient(client.values,product);
    reloaded.connect({...client.hass,user:{id:owner}});
    await reloaded.status();
    assert.equal((await reloaded.reconcile()).status,'committed');
    assert.deepEqual(state.frames.filter(row=>row.op==='reconcile').map(row=>row.token),[pending.reserved]);
    assert.equal(state.executes,1);
    assert.equal(sessionStorage.length,0);
  }
});

test('Lost replies retain one original and reconnect can only reconcile, never resend',async()=>{
  const {client,state,reconnect}=fixture({drop:true});await client.status();
  await assert.rejects(client.mutate('create',{name:'One create',category_id:identity,message:{}}),{code:'library_unavailable'});
  assert.equal(client.pending.phase,'unknown');assert.equal(client.unresolved,true);
  assert.equal(typeof client.retryOriginal,'undefined');
  await assert.rejects(client.mutate('create',{}),{code:'library_action_pending'});
  reconnect();await client.status();assert.equal((await client.reconcile()).status,'committed');assert.equal(state.executes,1);
  assert.equal(state.frames.filter(frame=>frame.op==='reconcile').length,1);
});

test('Unknown originals require a complete fresh review and an unchanged policy for acknowledgment',async()=>{
  const {client,state}=fixture({drop:true,committed:false});await client.status();await assert.rejects(client.mutate('create',{name:'Unknown',category_id:identity,message:{}}));
  assert.equal((await client.reconcile()).status,'pending');assert.equal(client.pending.phase,'unknown');
  const review=await client.ownedWriter.review();state.generation='2';
  await assert.rejects(client.ownedWriter.acknowledge(review),{code:'stale_generation'});assert.equal(client.unresolved,true);
  const current=await client.ownedWriter.review();
  assert.deepEqual(await client.ownedWriter.acknowledge(current),{status:'acknowledged'});
  assert.equal(client.pending,null);assert.equal(state.executes,1);
  assert.equal(sessionStorage.getItem(current.pending.receiptKey),null);
  await assert.rejects(client.ownedWriter.acknowledge(current),{code:'library_action_pending'});
});

for(const outcome of ['cancelled','retired','committed','acknowledged'])test('Shared original review '+outcome+' never resends',async()=>{
  const {client,state}=fixture({drop:true,committed:outcome==='committed'});
  await client.status();
  await assert.rejects(client.mutate('create',{name:'Unknown',category_id:identity,message:{}}));
  let retired=false,confirmations=0;
  const recover=()=>client.ownedWriter.reviewAndRecoverOriginal({
    admitted:()=>{if(retired)throw new Error('review retired');},
    confirm:()=>{confirmations++;retired=outcome==='retired';return outcome!=='cancelled';},
  });
  if(outcome==='retired')await assert.rejects(recover,/review retired/);
  else assert.equal((await recover())?.status,outcome==='cancelled'?undefined:outcome);
  const settled=outcome==='committed'||outcome==='acknowledged';
  assert.equal(client.unresolved,!settled);
  assert.equal(state.frames.filter(frame=>frame.op==='reconcile').length,outcome==='acknowledged'?2:1);
  assert.equal(confirmations,outcome==='committed'?0:1);
  if(outcome==='committed')assert.equal(state.frames.some(frame=>['categories','items','get_boards'].includes(frame.op)),false);
  assert.equal(state.executes,1);
});

test('An original that commits during review settles as recovered without a resend',async()=>{
  const {client,state}=fixture({drop:true,committed:false});
  await client.status();
  await assert.rejects(client.mutate('create',{name:'Unknown',category_id:identity,message:{}}));
  const recovered=await client.ownedWriter.reviewAndRecoverOriginal({confirm:()=>{
    state.committed=true;return true;
  }});
  assert.equal(recovered.status,'committed');
  assert.equal(client.unresolved,false);
  assert.equal(state.frames.filter(frame=>frame.op==='reconcile').length,2);
  assert.equal(state.executes,1);
});

test('A second view cannot open an overlapping review or acknowledge a replacement original',async()=>{
  const {client,state}=fixture({drop:true,committed:false});await client.status();
  await assert.rejects(client.mutate('create',{name:'Unknown',category_id:identity,message:{}}));
  const entered=signal(),approval=signal(),writer=client.ownedWriter;
  const recovery=writer.reviewAndRecoverOriginal({confirm:async()=>{entered.release();await approval.promise;return true;}});
  await entered.promise;
  const replacement={...client.pending};
  try{
    await assert.rejects(writer.reviewAndRecoverOriginal({confirm:()=>assert.fail('Review is already open')}),{code:'library_action_pending'});
    client.pending=replacement;
  }finally{approval.release();}
  await assert.rejects(recovery,{code:'library_action_pending'});
  assert.equal(client.pending,replacement);
  assert.equal(state.frames.filter(frame=>frame.op==='reconcile').length,1);
  assert.equal(state.executes,1);
});

test('A retired review authority cannot look up or acknowledge the retained original',async()=>{
  const {client,state}=fixture({drop:true});
  await client.status();
  await assert.rejects(client.mutate('create',{name:'Unknown',category_id:identity,message:{}}));
  const pending=client.pending;
  state.revision='2';
  await assert.rejects(client.ownedWriter.reviewAndRecoverOriginal({
    expected:{collection,generation:'1',revision:'1'},
    confirm:()=>assert.fail('A retired review must not open'),
  }),{code:'connected_unauthorized'});
  assert.equal(client.pending,pending);
  assert.equal(state.frames.some(frame=>frame.op==='reconcile'||frame.op==='page_items'),false);
  assert.equal(state.executes,1);
});

test('Retiring the shared review while its receipt is held preserves the original',async()=>{
  const {client,state}=fixture({drop:true});
  await client.status();
  await assert.rejects(client.mutate('create',{name:'Unknown',category_id:identity,message:{}}));
  const pending=client.pending,entered=signal(),held=signal(),transport=client.transport.bind(client);
  let retired=false;
  client.transport=async(...args)=>{
    const value=await transport(...args);
    if(args[1]?.op==='reconcile'){entered.release();await held.promise;}
    return value;
  };
  const recovery=client.ownedWriter.reviewAndRecoverOriginal({
    admitted:()=>{if(retired)throw new Error('review retired');},
    confirm:()=>true,
  });
  await entered.promise;
  retired=true;
  held.release();
  await assert.rejects(recovery,/review retired/);
  assert.equal(client.pending,pending);
  assert.equal(pending.phase,'unknown');
  assert.equal((await client.reconcile()).status,'committed');
  assert.equal(state.executes,1);
});
