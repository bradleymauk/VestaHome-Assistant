import test from 'node:test';
import assert from 'node:assert/strict';
import {bulkBoardFixture} from './library-bulk-fixture.mjs';
import {verifiedBulkBoardProjection} from '../custom_components/vestahome/frontend/library-bulk-actions.js';

for(const count of [64,128,200])for(const action of ['delete','restore','purge'])test(`${count} ${action}: admitted projection replaces repeated metadata scans`,async()=>{
  const f=await bulkBoardFixture(count,{action,projection:true});
  await f.recovery.executeOwnedBulk(f.capture,()=>{});
  assert.equal(f.state.executes,Math.ceil(count/64));assert.equal(f.visible.size,1);
  assert.equal(f.state.frames.filter(row=>row.op==='items').length,0);
  assert.equal(f.state.frames.filter(row=>row.op==='policy').length,(action==='purge'?3:2)*Math.ceil(count/64));
});

for(const mode of ['missing','permissions','original','scope'])test(`Projection ${mode} uses the full verified reader`,async()=>{
  const f=await bulkBoardFixture(128,{projection:true});
  if(mode==='missing')f.api.pageEntries.pop();
  if(mode==='missing')f.api.pageEntries.shift();
  if(mode==='permissions')delete f.api.pageEntries[0].can_delete;
  if(mode==='original')f.api.pageEntries[0].is_original=true;
  if(mode==='scope')f.api.pageScope.users_only=false;
  await f.recovery.executeOwnedBulk(f.capture,()=>{});
  assert.equal(f.state.executes,2);assert.ok(f.state.frames.some(row=>row.op==='items'));
});

for(const mode of ['policy','generation','retired','revision','denied'])test(`Fresh ${mode} check rejects projection before dispatch`,async()=>{
  const f=await bulkBoardFixture(200,{projection:true});
  if(mode==='policy')f.state.revision='2';
  if(mode==='generation')f.state.generation++;
  if(mode==='revision')f.api.pageEntries[0].revision='2';
  if(mode==='denied')f.api.pageEntries[0].can_delete=false;
  if(mode==='retired'){const policy=f.client.ownedPolicy.bind(f.client);f.client.ownedPolicy=async(...args)=>{const value=await policy(...args);f.api.pageScope={...f.api.pageScope};return value;};}
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}));assert.equal(f.state.executes,0);
});

test('Projection stops on generation drift after a committed batch',async()=>{
  const f=await bulkBoardFixture(200,{projection:true});f.state.afterCommit=()=>{f.state.generation++;};
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}),{code:'stale_generation'});assert.equal(f.state.executes,1);
});

test('Projection does not resume unsubmitted batches after lost-reply recovery',async()=>{
  const f=await bulkBoardFixture(200,{projection:true,dropAt:2});
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}));assert.equal(f.state.executes,2);
  const receipt=await f.client.reconcile();await f.recovery.confirmRecovered(f.api.library,receipt,()=>{});
  assert.equal(f.state.executes,2);assert.equal(f.visible.size,73);assert.equal(f.api.bulkSequence,null);
});

test('A normal refresh without explicit permission flags cannot reuse authority',async()=>{
  const f=await bulkBoardFixture(64,{projection:true});
  for(const row of f.api.pageEntries)delete row.can_restore;
  assert.equal(await verifiedBulkBoardProjection(f.api,f.capture.scope,f.capture.filters,f.capture.entries,'delete',()=>{}),null);
  assert.equal(f.state.frames.length,0);
});
