import test from 'node:test';
import assert from 'node:assert/strict';
import {browserUser} from './library-session.mjs';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
import {LibraryClient,libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {renderOriginalReview} from '../../custom_components/vestahome/frontend/owned-library-ui.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
function fixture(product){
  const token={collection_id:id(1),sequence:'1',nonce:id(2)};
  const requests=[],state={revision:'2',receipt:null},calls=op=>requests.filter(row=>row.op===op||op==='execute'&&row.op==='direct'||op==='reconcile'&&row.op==='reconcile_direct');
  const hass={user:browserUser(),connection:{connected:true},async callWS(frame){
    const request=JSON.parse(frame.payload),note=request.product==='Note';
    requests.push(request);
    const reply=result=>({payload:JSON.stringify({version:2,result})});
    const rotationPage=entries=>reply({format:1,generation:'1',next:null,entries});
    const boardPage=(entries,extra)=>reply({generation:'1',entries,next_cursor:null,...(note?{product:'Note',policy_revision:'2'}:{}),...extra});
    const message={version:1,rows:note?3:6,columns:note?15:22};
    message.bits=Array.from({length:message.rows},()=>Array(message.columns).fill('Blank'));
    const board={id:id(10),category_id:id(3),name:'Visible board',revision:'1',...(note?{}:{
      is_original:false,ownership:{owner_group:null,creator_computer:null,private:false,lineage:id(10)}})};
    const metadata=trashed=>({id:id(trashed?6:5),name:trashed?'Prior':'Kept',category_id:id(4),revision:'1',can_edit:true,private:false,trashed,
      created_utc:'2026-11-03T10:00:00Z',deleted_utc:trashed?'2026-11-04T12:00:00Z':null});
    switch(request.op){
      case 'policy':return reply({collection:id(1),generation:state.receipt?.generation??'1',policy_revision:state.revision,group:null,role:null,aliases:{},note_library_version:state.disabled?0:1});
      case 'prepare':return reply({token,confirmation_required:false});
      case 'direct':case 'execute':throw libraryError('library_unavailable');
      case 'reconcile_direct':case 'reconcile':
        if(request.op==='reconcile_direct')assert.equal(request.nonce,calls('direct')[0].nonce);
        else assert.deepEqual(request.token,token);
        if(state.expired)throw libraryError('operation_expired');
        return reply(state.receipt);
      case 'rotation_category_counts':return rotationPage([
        {id:id(3),name:'Root',revision:'1',parent:null,active_count:0,deleted_count:0},
        {id:id(4),name:'Family',revision:'1',parent:id(3),active_count:1,deleted_count:1},
        {id:id(7),name:'Empty',revision:'1',parent:id(3),active_count:0,deleted_count:0},
      ]);
      case 'rotation_items':return rotationPage(request.trashed&&state.gap?[]:[metadata(request.trashed)]);
      case 'rotation_get':return reply({...metadata(request.identity===id(6)),revision:state.stale?'3':'1',
        definition:{version:note?2:1,...(note?{product:'Note'}:{}),frequency_minutes:5,duration_minutes:20,
          entries:[1,2].map(i=>({id:id(30+i),board:board.id,transition:null,message}))}});
      case 'categories':return boardPage([{id:id(3),category_id:null,name:'Family',revision:'1',active_count:'1',deleted_count:'0'}],
        {counts:{active:'1',deleted:'0',saved_active:'1',saved_deleted:'0'}});
      case 'items':return boardPage(request.trashed?[]:[board]);
      case 'get_boards':return reply({generation:'1',remaining_ids:[],entries:[{...board,device_type:note?'Note':'Flagship',
        ownership:{owner_group:null,creator_computer:null,private:false,lineage:board.id},is_original:false,
        captured_utc:'2026-01-01T00:00:00Z',trashed:false,deleted_utc:null,message}]});
      default:assert.fail('Unexpected reader '+request.op);
    }
  }};
  const load=async()=>{
    const client=LibraryClient.roster(new Set(['Blank'])).get(product);
    client.connect(hass);client.owned=client.catalog=true;await client.ownedPolicy();
    return client;
  };
  const loseReply=async command=>{
    const client=await load();
    const args=command==='rotation_move'||command==='move'?{identity:id(5),revision:'1',category_id:id(4)}
      :{identity:id(4),revision:'1',name:'Unconfirmed name'};
    await assert.rejects(client.mutate(command,args),{code:'library_unavailable'});
    assert.equal(calls('execute').length,1);
    const checkpoint=sessionStorage.getItem(client.pending.receiptKey);
    assert.ok(checkpoint&&!checkpoint.includes('Unconfirmed name'));
    assert.deepEqual(Object.keys(JSON.parse(checkpoint)).sort(),['expectation','reserved','scope']);
    return load();
  };
  return {state,load,calls,loseReply};
}

for(const product of ['Flagship','Note']){
  test(product+' Board move review shows current membership in this product only',async()=>{
    const {calls,loseReply}=fixture(product),client=await loseReply('move');
    const result=await client.ownedWriter.reviewAndRecoverOriginal({confirm:review=>{
      assert.deepEqual(review.items.map(item=>[item.product,item.categoryName]),[[product,'Family']]);
      return true;
    }});
    assert.equal(result.status,'acknowledged');assert.equal(calls('execute').length,1);
  });
  test(product+' missing shared Rotation folder receipt reviews both products and lifecycles after reload',()=>withRecordDom(async()=>{
    const {state,calls,loseReply}=fixture(product);
    const client=await loseReply('rotation_update_category'),key=client.pending.receiptKey;
    state.expired=true;
    const result=await client.ownedWriter.reviewAndRecoverOriginal({confirm:review=>{
      assert.equal(review.items.length,0);assert.equal(review.categories.length,3);
      const host=recordNode(),frames=[];
      renderOriginalReview(host,review,(_,message)=>frames.push(message));
      assert.match(host.children[0].children[2].textContent,/Empty/);
      for(const [index,row] of host.querySelectorAll('details').entries()){
        assert.match(row.children[0].textContent,index%2?/Prior · Deleted/:/Kept · Saved/);
        assert.match(row.children[0].textContent,/Family/);
        row.open=true;row.listeners.get('toggle')();
      }
      assert.deepEqual(frames.map(frame=>frame.rows).sort(),[3,3,3,3,6,6,6,6]);
      return true;
    }});
    assert.equal(result.status,'acknowledged');assert.equal(sessionStorage.getItem(key),null);
    assert.equal(calls('reconcile').length,2);assert.equal(calls('execute').length,1);
  }));
  test(product+' exact Rotation receipt arriving during review wins over acknowledgment',async()=>{
    const {state,calls,loseReply}=fixture(product),client=await loseReply('rotation_move');
    const result=await client.ownedWriter.reviewAndRecoverOriginal({confirm:review=>{
      assert.deepEqual(review.rotations.map(row=>row.product),[product,product]);
      state.receipt={generation:'2',affected:null,references:[[id(5),'2']]};return true;
    }});
    assert.equal(result.status,'committed');assert.equal(calls('reconcile').length,2);
    assert.equal(calls('execute').length,1);
  });
}

for(const product of ['Flagship','Note'])test(product+' shared Board folder review includes peer membership and exact frames after reload',async()=>{
  const {state,calls,loseReply}=fixture(product),client=await loseReply('rename_category');
  const original=client.pending;
  state.disabled=true;
  await assert.rejects(client.ownedWriter.reviewAndRecoverOriginal({confirm:()=>assert.fail('incomplete roster')}),{code:'invalid_library_response'});
  assert.equal(client.pending,original);
  assert.equal(calls('categories').length,0);
  state.disabled=false;
  const result=await client.ownedWriter.reviewAndRecoverOriginal({confirm:review=>{
    assert.deepEqual(review.items.map(row=>[row.product,row.categoryName,row.message.rows]),[['Flagship','Family',6],['Note','Family',3]]);
    return true;
  }});
  assert.equal(result.status,'acknowledged');assert.equal(calls('execute').length,1);
});

for(const failure of ['stale','gap','authority'])test('Rotation review retains original after '+failure,async()=>{
  const {state,calls,loseReply}=fixture('Note'),client=await loseReply('rotation_move');
  const original=client.pending;state[failure]=true;
  let confirmations=0;
  await assert.rejects(client.ownedWriter.reviewAndRecoverOriginal({confirm:()=>{
    confirmations++;state.revision='3';return true;
  }}),{code:failure==='authority'?'connected_unauthorized':'stale_page'});
  assert.equal(confirmations,failure==='authority'?1:0);
  assert.equal(client.pending,original);assert.ok(sessionStorage.getItem(original.receiptKey));
  assert.equal(calls('execute').length,1);
});

for(const fault of ['missing','full','discarded','unreadable','occupied'])test('Library Execute is never dispatched when checkpoint is '+fault,async()=>{
  const {load,calls}=fixture('Flagship'),client=await load();
  if(fault==='missing')delete globalThis.sessionStorage;
  if(fault==='full')sessionStorage.setItem=()=>{throw new Error('Quota');};
  if(fault==='discarded')sessionStorage.setItem=()=>{};
  if(fault==='unreadable')sessionStorage.getItem=()=>{throw new Error('Denied');};
  if(fault==='occupied')sessionStorage.getItem=()=>'invalid';
  await assert.rejects(client.mutate('rename',{identity:id(5),revision:'1',name:'New'}),{code:'library_checkpoint_unavailable'});
  assert.equal(calls('execute').length,0);assert.equal(client.pending,null);
});
