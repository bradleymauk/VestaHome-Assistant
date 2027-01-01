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
  v.itemPrevious=v.itemPageAnchor={...boundary(),identity:'prior'};
  v.itemNext=boundary();v.client.ownedPolicy=async()=>{reads.push('policy');return {collection:'collection',policy_revision:'3',generation};};
  v.client.page=async(_op,options)=>{reads.push('page');return {generation,entries:server.filter(row=>!row.trashed&&row.category_id==='from').slice(0,32),previous_cursor:null,next_cursor:{...boundary(),generation}};};
  v.client.boardDetails=async rows=>{reads.push('thumbnails');return structuredClone(rows);};
  await f.draw();reads.length=0;
  const mutate=async(action,index,waiting=true)=>{
    const entry=server[index],source={...entry,generation:v.pageScope.generation},revision=String(BigInt(entry.revision)+1n);
    generation=String(BigInt(generation)+1n);Object.assign(entry,action==='move'?{revision,category_id:'to'}:{revision,trashed:true});
    v.carouselMutations={pending:waiting?[{type:'board',action,ordinary:true,current:()=>true}]:[]};
    const receipt={generation,references:[{id:source.id,revision}],affected:null,delta:{
      format:1,collection:'collection',policy_revision:'3',base_generation:source.generation,generation,category_order:null,
      entries:[action==='move'?{id:source.id,revision,category_id:'to',is_original:false,trashed:false,position:index}:entry],
    }};
    return action==='move'?v.applyBoardMoveDelta(source,{id:'to'},receipt,()=>{},true)
      :v.applyBoardLifecycleDelta([source],'delete',receipt,()=>{},true);
  };
  // Fake server records must not mutate the captured page metadata.
  for(let i=0;i<server.length;i++)server[i]=structuredClone(server[i]);
  try{await action({...f,reads,mutate,server});}finally{f.cleanup();globalThis.document=previous;}
}

for(const action of ['move','delete']){
test(action+' / Three verified queued filtered changes settle one page and one missing thumbnail batch',()=>fixture(async f=>{
  const v=f.value,selected=v.pageEntries[3],tile=f.list.children[3];v.selected=selected;f.root.activeElement=tile;
  assert.equal(await f.mutate(action,0),true);assert.equal(await f.mutate(action,1),true);
  assert.deepEqual(f.reads,['policy','policy']);assert.equal(v.pageEntries.length,30);assert.equal(v.pageScope.generation,'3');
  assert.equal(await f.mutate(action,2,false),true);
  assert.deepEqual(f.reads,['policy','policy','page','thumbnails','policy']);
  assert.equal(v.pageEntries.length,32);assert.equal(v.pageScope.generation,'4');assert.equal(v.deferredBoardWindow,null);
  assert.equal(v.categoryPage.entries[0].active_count,'61');assert.equal(v.categoryPage.entries[1].active_count,action==='move'?'3':'0');
  assert.equal(v.selected.id,selected.id);assert.equal(f.root.activeElement,tile);assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);
  assert.equal(f.selector.value,'from');assert.equal(v.railFocus,'from');
}));

test(action+' / A stale queued successor drains the last verified window through one settlement',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.mutate(action,0),true);const deferred=v.deferredBoardWindow;
  assert.ok(deferred);v.run=async(_dialog,action)=>{await action(()=>{});return true;};
  await v.finishDeferredBoardWindow();assert.equal(v.deferredBoardWindow,null);
  assert.deepEqual(f.reads,['policy','page','thumbnails','policy']);assert.equal(v.pageScope.generation,'2');
}));

test(action+' / Deferred window closing proof rejects changed authority without adopting the page',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.mutate(action,0),true);const scope=v.pageScope,page=v.pageEntries;
  v.client.ownedPolicy=async()=>({collection:'collection',policy_revision:'99',generation:'2'});
  assert.equal(await v.finishBoardWindow(v.deferredBoardWindow.projection,()=>{}),false);
  assert.equal(v.pageScope,scope);assert.equal(v.pageEntries,page);
}));

test(action+' / Deferred window retirement cannot overwrite a changed category or page',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.mutate(action,0),true);f.selector.value='elsewhere';
  v.run=()=>assert.fail('Retired category must not start settlement');v.pageScope={...v.pageScope,category_id:'elsewhere'};
  await v.finishDeferredBoardWindow();assert.equal(v.deferredBoardWindow,null);assert.equal(f.selector.value,'elsewhere');
}));

test(action+' / Malformed final page refuses a deferred window and preserves full refresh fallback',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.mutate(action,0),true);v.client.page=async()=>({generation:'2',entries:[{...f.server[4],category_id:'wrong'}]});
  assert.equal(await v.finishBoardWindow(v.deferredBoardWindow.projection,()=>{}),false);
  const calls=[];v.run=async(_dialog,action)=>{await action(()=>{});return true;};
  v.categories=async()=>calls.push('categories');v.items=async()=>calls.push('items');
  await v.finishDeferredBoardWindow();assert.deepEqual(calls,['categories','items']);
}));

test(action+' / Unknown receipt holds keep deferred settlement from issuing reads',()=>fixture(async f=>{
  const v=f.value;assert.equal(await f.mutate(action,0),true);v.client.unresolved=true;
  v.run=()=>assert.fail('Unknown original cannot start settlement');await v.finishDeferredBoardWindow();
  assert.deepEqual(f.reads,['policy']);assert.equal(v.deferredBoardWindow,null);
  assert.deepEqual(f.list.children.map(row=>row.dataset.item),f.rows.slice(1,4).map(row=>row.id));
}));

test(action+' / changed scope during the last thumbnail read cannot adopt the old window',()=>fixture(async f=>{
  const v=f.value;
  assert.equal(await f.mutate(action,0),true);
  const before=v.pageEntries;
  v.client.boardDetails=async rows=>{f.selector.value='changed';return rows;};
  assert.equal(await v.finishBoardWindow(v.deferredBoardWindow.projection,()=>{}),false);
  assert.equal(v.pageEntries,before);
}));
}

test('Prepared and executing owned originals admit another gesture, never unknown or unrelated originals',()=>{
  const v=Object.assign(Object.create(LibraryPanel.prototype),{library:{open:true},workspace:{isConnected:true},working:true,
    carouselMutations:{active:{id:'first'}},client:{owned:true,unresolved:true,pending:{descriptor:{arguments:{identity:'first'}}}}});
  v.carouselMutations.active.client=v.client;
  for(const phase of ['prepared','executing']){v.client.pending.phase=phase;assert.equal(v.admitsCarouselGesture(),true);}
  for(const phase of ['unknown','failed']){v.client.pending.phase=phase;assert.equal(v.admitsCarouselGesture(),false);}
  v.client.pending.phase='prepared';v.client.pending.descriptor.arguments.identity='other';assert.equal(v.admitsCarouselGesture(),false);
  v.client.pending.descriptor.arguments.identity='first';v.client.externalPending=()=>true;assert.equal(v.admitsCarouselGesture(),false);
});
