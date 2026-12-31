import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {thumbnailFixture} from './thumbnail-render-fixture.mjs';

async function fixture(action){
  const previous=globalThis.document;
  const {recordNode}=await import('./record-test-dom.mjs');
  globalThis.document={createElement:tag=>recordNode(tag)};
  const f=thumbnailFixture(globalThis.document,{size:64,category:'from'}),v=f.value,reads=[];
  let generation='1';const server=[...f.rows,...Array.from({length:32},(_,i)=>({...f.rows[0],id:'tail-'+i}))];
  const boundary=()=>({identity:v.pageEntries.at(-1).id,position:'31',generation:v.pageScope.generation,collection_id:'collection',scope:['catalog-items','from',false,'Flagship']});
  v.itemNext=boundary();v.client.ownedPolicy=async()=>{reads.push('policy');return {collection:'collection',policy_revision:'3',generation};};
  v.client.page=async(_op,options)=>{reads.push('page');return {generation,entries:server.filter(row=>row.category_id==='from').slice(0,32),previous_cursor:null,next_cursor:{...boundary(),generation}};};
  v.client.boardDetails=async rows=>{reads.push('thumbnails');return structuredClone(rows);};
  await f.draw();reads.length=0;
  const move=async(index,waiting=true)=>{
    const entry=server[index],source={...entry,generation:v.pageScope.generation},revision=String(BigInt(entry.revision)+1n);
    generation=String(BigInt(generation)+1n);Object.assign(entry,{revision,category_id:'to'});
    v.carouselMutations={pending:waiting?[{type:'board',action:'move',ordinary:true,current:()=>true}]:[]};
    return v.applyBoardMoveDelta(source,{id:'to'},{generation,references:[{id:source.id,revision}],delta:{
      format:1,collection:'collection',policy_revision:'3',base_generation:source.generation,generation,category_order:null,
      entries:[{id:source.id,revision,category_id:'to',is_original:false,trashed:false,position:index}],
    }},()=>{},true);
  };
  // Fake server records must not mutate the captured page metadata.
  for(let i=0;i<server.length;i++)server[i]=structuredClone(server[i]);
  try{await action({...f,reads,move,server});}finally{f.cleanup();globalThis.document=previous;}
}

test('Three verified queued filtered moves settle one page and one missing thumbnail batch',()=>fixture(async f=>{
  const v=f.value,selected=v.pageEntries[3],tile=f.list.children[3];v.selected=selected;f.root.activeElement=tile;
  assert.equal(await f.move(0),true);assert.equal(await f.move(1),true);
  assert.deepEqual(f.reads,['policy','policy']);assert.equal(v.pageEntries.length,30);assert.equal(v.pageScope.generation,'3');
  assert.equal(await f.move(2,false),true);
  assert.deepEqual(f.reads,['policy','policy','page','thumbnails','policy']);
  assert.equal(v.pageEntries.length,32);assert.equal(v.pageScope.generation,'4');assert.equal(v.deferredBoardMove,null);
  assert.equal(v.categoryPage.entries[0].active_count,'61');assert.equal(v.categoryPage.entries[1].active_count,'3');
  assert.equal(v.selected.id,selected.id);assert.equal(f.root.activeElement,tile);assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);
  assert.equal(f.selector.value,'from');assert.equal(v.railFocus,'from');
}));

test('A stale queued successor drains the last verified move through one settlement',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.move(0),true);const deferred=v.deferredBoardMove;
  assert.ok(deferred);v.run=async(_dialog,action)=>{await action(()=>{});return true;};
  await v.finishDeferredBoardMove();assert.equal(v.deferredBoardMove,null);
  assert.deepEqual(f.reads,['policy','page','thumbnails','policy']);assert.equal(v.pageScope.generation,'2');
}));

test('Deferred move closing proof rejects changed authority without adopting the page',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.move(0),true);const scope=v.pageScope,page=v.pageEntries;
  v.client.ownedPolicy=async()=>({collection:'collection',policy_revision:'99',generation:'2'});
  assert.equal(await v.finishBoardMoveProjection(v.deferredBoardMove.projection,()=>{}),false);
  assert.equal(v.pageScope,scope);assert.equal(v.pageEntries,page);
}));

test('Deferred move retirement cannot overwrite a changed category or page',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.move(0),true);f.selector.value='elsewhere';
  v.run=()=>assert.fail('Retired category must not start settlement');v.pageScope={...v.pageScope,category_id:'elsewhere'};
  await v.finishDeferredBoardMove();assert.equal(v.deferredBoardMove,null);assert.equal(f.selector.value,'elsewhere');
}));

test('Malformed final page refuses a deferred move and preserves full refresh fallback',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.move(0),true);v.client.page=async()=>({generation:'2',entries:[{...f.server[4],category_id:'wrong'}]});
  assert.equal(await v.finishBoardMoveProjection(v.deferredBoardMove.projection,()=>{}),false);
  const calls=[];v.run=async(_dialog,action)=>{await action(()=>{});return true;};
  v.categories=async()=>calls.push('categories');v.items=async()=>calls.push('items');
  await v.finishDeferredBoardMove();assert.deepEqual(calls,['categories','items']);
}));

test('Prepared and executing owned originals admit another gesture, never unknown or unrelated originals',()=>{
  const v=Object.assign(Object.create(LibraryPanel.prototype),{library:{open:true},workspace:{isConnected:true},working:true,
    carouselMutations:{active:{id:'first'}},client:{owned:true,unresolved:true,pending:{descriptor:{arguments:{identity:'first'}}}}});
  v.carouselMutations.active.client=v.client;
  for(const phase of ['prepared','executing']){v.client.pending.phase=phase;assert.equal(v.admitsCarouselGesture(),true);}
  for(const phase of ['unknown','failed']){v.client.pending.phase=phase;assert.equal(v.admitsCarouselGesture(),false);}
  v.client.pending.phase='prepared';v.client.pending.descriptor.arguments.identity='other';assert.equal(v.admitsCarouselGesture(),false);
  v.client.pending.descriptor.arguments.identity='first';v.client.externalPending=()=>true;assert.equal(v.admitsCarouselGesture(),false);
});

test('Unknown receipt holds keep deferred settlement from issuing reads',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.move(0),true);v.client.unresolved=true;
  v.run=()=>assert.fail('Unknown original cannot start settlement');await v.finishDeferredBoardMove();
  assert.deepEqual(f.reads,['policy']);
}));
