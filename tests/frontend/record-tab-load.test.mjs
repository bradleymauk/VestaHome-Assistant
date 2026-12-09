import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {recordTabLoadFixture} from './record-tab-load-fixture.mjs';
import {readPresentedRotations} from '../../custom_components/vestahome/frontend/rotation-metadata.js';
import {LibraryMoveProjection} from '../../custom_components/vestahome/frontend/library-move-projection.js';

test('Rotation views share a single authorized catalog request and retire it on session replacement',()=>withRecordDom(async document=>{
  const {client,state}=await recordTabLoadFixture(document,{saved:true,count:4});
  const policy=await client.ownedPolicy(),started=Promise.withResolvers(),release=Promise.withResolvers();
  state.hook=async ({op})=>{if(op==='rotation_items'){started.resolve();await release.promise;}};
  let retired=false;
  const first=readPresentedRotations(client,()=>{if(retired)throw Error('left view');},policy);
  const second=readPresentedRotations(client,()=>{},policy);
  await started.promise;
  retired=true;release.resolve();
  await assert.rejects(first,/left view/);
  assert.equal((await second)[1].entries.length,4);
  assert.equal(state.requests.filter(row=>row.op==='rotation_items').length,1);
  client.cancelReads();
  await readPresentedRotations(client,()=>{},policy);
  assert.equal(state.requests.filter(row=>row.op==='rotation_items').length,2);
}));

test('A verified Rotation move feeds membership and counts without double-applying a receipt or a newer baseline',()=>{
  const moves=new LibraryMoveProjection('rotations'),row={id:'r',revision:'4',category_id:'source'};
  const counts=new Map([['source','1'],['target','0']]);
  moves.record(row,'target','10');
  moves.record(row,'target','10');
  assert.deepEqual(moves.projectRotations([row],'9'),[{...row,revision:'5',category_id:'target'}]);
  assert.deepEqual([...moves.counts('rotations','9',counts)],[['source','0'],['target','1']]);
  assert.deepEqual([...moves.counts('rotations','10',counts)],[...counts]);
  assert.equal(row.category_id,'source');
});

for(const saved of [false,true])test((saved?'Saved':'Deleted')+' Boards admit without reading or rendering the collapsed rotation catalog',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{saved});await f.admit();
  assert.deepEqual(f.state.requests.map(row=>row.op),['policy','policy']);assert.equal(f.view.scope,null);assert.equal(f.view.catalog,null);assert.equal(f.view.rows.size,0);assert.equal(f.view.rotationHeader.disabled,false);assert.equal(f.view.blocked(),true);
  const before=f.state.requests.length;await f.view.selectSection('rotations');const calls=f.state.requests.slice(before).map(row=>row.op);
  assert.equal(calls.filter(op=>op==='policy').length,3);assert.equal(calls.filter(op=>op==='rotation_items').length,1);assert.equal(calls.filter(op=>op==='rotation_categories').length,0);
  assert.equal(calls.filter(op=>op==='rotation_get_batch').length,1);assert.equal(f.view.rows.size,129);assert.equal(f.view.scope.generation,String(f.state.generation));assert.equal(f.owner.refreshes,0);assert.equal(f.state.executions,0);assert.notEqual(f.owner.library.dataset.libraryLoading,'true');
}));

for(const saved of [false,true])test((saved?'Saved':'Deleted')+' Rotation rows paint while their first preview batch is held',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{saved,count:4});await f.admit();
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  f.state.hook=async request=>{if(request.op==='rotation_get_batch'){entered.resolve();await release.promise;}};
  const loading=f.view.selectSection('rotations');
  try{
    await entered.promise;
    assert.equal(f.view.rows.size,4);assert.equal(f.view.payloads.size,0);assert.equal(f.owner.working,false);
  }finally{release.resolve();}
  await loading;assert.equal(f.view.payloads.size,4);
}));

test('A changed Board generation does not block a separately verified Rotation catalog',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document);await f.admit();f.state.generation++;
  await f.view.selectSection('rotations');assert.equal(f.owner.refreshes,0);assert.equal(f.state.requests.some(row=>row.op==='rotation_items'),true);assert.equal(f.view.scope.generation,String(f.state.generation));assert.equal(f.state.executions,0);
}));

test('Saved Rotation rows stay visible while a peer Board move overtakes preview loading',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{saved:true,count:4});await f.admit();
  let moved=false;
  f.state.hook=request=>{
    if(request.op==='rotation_get_batch'&&!moved){
      assert.equal(f.view.rows.size,4);
      f.state.generation++;moved=true;
    }
    if(moved&&request.op==='rotation_categories'){
      assert.equal(f.view.host.hidden,false);
      assert.equal(f.view.rows.size,4);
    }
  };
  await f.view.selectSection('rotations');
  assert.equal(moved,true);
  assert.ok(BigInt(f.view.scope.generation)<=BigInt(f.state.generation));
  assert.equal(f.view.payloads.size,4);
  assert.equal(f.owner.refreshes,0);
  assert.equal(f.owner.invalidations,0);
  assert.equal(f.state.executions,0);
}));

test('Changed authority before expansion reveals no cached catalog and performs no mutation',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document);await f.admit();f.state.revision='5';await f.view.selectSection('rotations');
  assert.equal(f.view.scope,null);assert.equal(f.view.rows.size,0);assert.equal(f.owner.invalidations,1);assert.equal(f.state.requests.some(row=>row.op==='rotation_items'),false);assert.equal(f.state.executions,0);
}));

test('Retirement and a failed closing proof cannot reveal deferred rotation rows',()=>withRecordDom(async document=>{
  for(const mode of ['generation','authority','closed','epoch']){
    const f=await recordTabLoadFixture(document,{count:4});await f.admit();let policies=0;
    f.state.hook=async request=>{if(request.op!=='policy'||++policies!==2)return;if(mode==='generation')f.state.generation++;if(mode==='authority')f.state.revision='5';if(mode==='closed')f.owner.library.open=false;if(mode==='epoch')f.owner.epoch++;};
    await f.view.selectSection('rotations');
    if(mode==='generation'){
      assert.equal(f.view.rows.size,4);assert.equal(f.owner.refreshes,0);
      assert.equal(f.state.requests.filter(row=>row.op==='rotation_items').length,1);
    }else{assert.equal(f.view.scope,null,mode);assert.equal(f.view.rows.size,0,mode);}
    assert.equal(f.state.executions,0,mode);
    if(mode==='authority')assert.equal(f.owner.invalidations,1);
  }
}));

test('Reopening a deferred catalog retains a remembered category only when fresh metadata still admits it',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{count:4});f.view.category=f.folder;await f.admit();await f.view.selectSection('rotations');assert.equal(f.view.category,f.folder);
  await f.view.selectSection('boards');await f.admit();
  f.state.generation++;
  f.state.categories=f.state.categories.filter(row=>row.id!==f.folder);
  for(const entry of f.state.entries)entry.category_id=f.root;
  await f.view.selectSection('rotations');
  assert.equal(f.view.category,'');
  assert.equal(f.view.categories.querySelector('[data-deleted-rotation-category]').dataset.deletedRotationCategory,'');
}));

test('Pending originals prevent expansion, and a repeated open coalesces without blocking navigation',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{count:4});await f.admit();
  f.client.externalPending=()=>true;const before=f.state.requests.length;await f.view.selectSection('rotations');assert.equal(f.state.requests.length,before);assert.equal(f.view.section,'boards');f.client.externalPending=null;
  let release,entered;const gate=new Promise(resolve=>release=resolve),reading=new Promise(resolve=>entered=resolve);
  f.state.hook=async request=>{if(request.op==='rotation_items'){entered();await gate;}};
  const first=f.view.selectSection('rotations');await reading;await f.view.selectSection('rotations');assert.equal(f.state.requests.filter(row=>row.op==='rotation_items').length,1);assert.equal(f.owner.working,false);release();await first;assert.equal(f.view.scope.generation,String(f.state.generation));assert.equal(f.state.executions,0);
}));

for(const saved of [true,false])test((saved?'Saved':'Deleted')+' cold Rotations paint counts and previews during a peer Board burst', {timeout:5000},()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{saved,count:129});await f.admit();
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  let moves=69,previews=0;
  f.state.generation+=moves;
  f.state.hook=async request=>{
    if(request.op==='rotation_items'&&moves<73){f.state.generation++;moves++;}
    if(request.op==='policy'&&moves<73){f.state.generation++;moves++;}
    if(request.preview_revision!==undefined){
      if(++previews===3){entered.resolve();await release.promise;}
      if(moves<73){f.state.generation++;moves++;}
    }
  };
  const opening=f.view.selectSection('rotations');
  try{
    await entered.promise;
    assert.equal(moves,73);
    assert.equal(f.view.rows.size,129);
    assert.equal(f.view.payloads.size,2);
    assert.equal(f.view.host.hidden,false);
    assert.equal(f.view.boardHeader.disabled,false);
    assert.equal(f.owner.working,false);
    assert.equal(f.owner.invalidations,0);
    await f.client.ownedPolicy();
    await f.view.selectSection('boards');
    assert.equal(f.view.section,'boards');
  }finally{release.resolve();await opening;}
  assert.equal(f.view.host.hidden,true);
}));
