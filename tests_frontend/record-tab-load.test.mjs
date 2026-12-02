import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {recordTabLoadFixture} from './record-tab-load-fixture.mjs';

for(const saved of [false,true])test((saved?'Saved':'Deleted')+' Boards admit without reading or rendering the collapsed rotation catalog',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{saved});await f.admit();
  assert.deepEqual(f.state.requests.map(row=>row.op),['policy','policy']);assert.equal(f.view.scope,null);assert.equal(f.view.catalog,null);assert.equal(f.view.rows.size,0);assert.equal(f.view.rotationHeader.disabled,false);assert.equal(f.view.blocked(),true);
  const before=f.state.requests.length;await f.view.selectSection('rotations');const calls=f.state.requests.slice(before).map(row=>row.op);
  assert.equal(calls.filter(op=>op==='policy').length,3);assert.equal(calls.filter(op=>op==='rotation_items').length,2);assert.equal(calls.filter(op=>op==='rotation_categories').length,1);
  assert.equal(calls.filter(op=>op==='rotation_get_batch').length,1);assert.equal(f.view.rows.size,129);assert.equal(f.view.scope.generation,String(f.state.generation));assert.equal(f.owner.refreshes,0);assert.equal(f.state.executions,0);assert.equal(f.owner.library.dataset.libraryLoading,'false');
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

test('A changed generation falls back to the current page rather than adopting a mismatched rotation catalog',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document);await f.admit();f.state.generation++;
  await f.view.selectSection('rotations');assert.equal(f.owner.refreshes,1);assert.equal(f.state.requests.some(row=>row.op==='rotation_items'),false);assert.equal(f.view.scope,null);assert.equal(f.state.executions,0);
}));

test('Changed authority before expansion reveals no cached catalog and performs no mutation',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document);await f.admit();f.state.revision='5';await f.view.selectSection('rotations');
  assert.equal(f.view.scope,null);assert.equal(f.view.rows.size,0);assert.equal(f.owner.invalidations,1);assert.equal(f.state.requests.some(row=>row.op==='rotation_items'),false);assert.equal(f.state.executions,0);
}));

test('Retirement and a failed closing proof cannot reveal deferred rotation rows',()=>withRecordDom(async document=>{
  for(const mode of ['generation','authority','closed','epoch']){
    const f=await recordTabLoadFixture(document,{count:4});await f.admit();let policies=0;
    f.state.hook=async request=>{if(request.op!=='policy'||++policies!==2)return;if(mode==='generation')f.state.generation++;if(mode==='authority')f.state.revision='5';if(mode==='closed')f.owner.library.open=false;if(mode==='epoch')f.owner.epoch++;};
    await f.view.selectSection('rotations');assert.equal(f.view.scope,null,mode);assert.equal(f.view.rows.size,0,mode);assert.equal(f.state.executions,0,mode);
    if(mode==='generation')assert.equal(f.owner.refreshes,1);if(mode==='authority')assert.equal(f.owner.invalidations,1);
  }
}));

test('Reopening a deferred catalog retains a remembered category only when fresh metadata still admits it',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{count:4});f.view.category=f.folder;await f.admit();await f.view.selectSection('rotations');assert.equal(f.view.category,f.folder);
  await f.view.selectSection('boards');await f.admit();f.state.categories=f.state.categories.filter(row=>row.id!==f.folder);for(const entry of f.state.entries)entry.category_id=f.root;await f.view.selectSection('rotations');assert.equal(f.view.category,'');assert.equal(f.view.categories.querySelector('[data-deleted-rotation-category]').dataset.deletedRotationCategory,'');
}));

test('Pending originals prevent expansion and repeated expansion clicks coalesce behind the accepted read',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{count:4});await f.admit();
  f.client.externalPending=()=>true;const before=f.state.requests.length;await f.view.selectSection('rotations');assert.equal(f.state.requests.length,before);assert.equal(f.view.section,'boards');f.client.externalPending=null;
  let release,entered;const gate=new Promise(resolve=>release=resolve),reading=new Promise(resolve=>entered=resolve);
  f.state.hook=async request=>{if(request.op==='rotation_categories'){entered();await gate;}};
  const first=f.view.selectSection('rotations');await reading;await f.view.selectSection('rotations');assert.equal(f.state.requests.filter(row=>row.op==='rotation_categories').length,1);release();await first;assert.equal(f.view.scope.generation,String(f.state.generation));assert.equal(f.state.executions,0);
}));
