import test from 'node:test';
import assert from 'node:assert/strict';
import {bulkBoardFixture} from './library-bulk-fixture.mjs';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';

for(const action of ['delete','restore'])test(`Fenced ${action} batches keep fresh preparation and omit only Execute policy`,async()=>{
  const f=await bulkBoardFixture(200,{action,projection:true});
  await f.recovery.executeOwnedBulk(f.capture,()=>{});
  assert.equal(f.state.executes,4);
  assert.equal(f.state.frames.filter(row=>row.op==='policy').length,8);
  const prepares=f.state.frames.filter(row=>row.op==='prepare');
  assert.equal(prepares.length,4);
  assert.ok(prepares.every(row=>row.policy_revision===f.capture.scope.policyRevision));
  assert.equal(f.visible.size,1);assert.equal(f.client.unresolved,false);
});

test('A role change immediately before the next bulk Prepare leaves that suffix unsent',async()=>{
  const f=await bulkBoardFixture(128,{action:'restore',projection:true}),carrier=f.client.hass.callWS;
  let prepares=0;
  f.client.hass.callWS=async frame=>{
    const request=JSON.parse(frame.payload);
    if(request.op==='prepare'){
      assert.equal(request.policy_revision,'1');
      if(++prepares===2)f.state.revision='2';
      if(request.policy_revision!==f.state.revision)throw Object.assign(new Error(),{code:'connected_policy_changed'});
    }
    return carrier(frame);
  };
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}),{code:'stale_policy'});
  assert.equal(prepares,2);
  assert.equal(f.state.executes,1);
  assert.equal(f.client.unresolved,false);
});

for(const missing of ['expectedGeneration','expectedCollection','expectedPolicyRevision','requestDelta'])test(`Missing ${missing} retains the separate policy fence`,async()=>{
  const f=await bulkBoardFixture(1,{action:'restore'}),row=f.capture.entries[0];
  const options={expectedGeneration:'1',expectedCollection:f.capture.scope.collection,expectedPolicyRevision:'1',requestDelta:true};
  delete options[missing];
  await f.client.mutate('restore_selected',{identities:[row.id],generation:'1'},options);
  assert.deepEqual(f.state.frames.map(row=>row.op),['policy','prepare','policy','execute']);
});

test('A prepared warning still requires confirmation and its separate live policy fence',async()=>{
  const f=await bulkBoardFixture(64,{action:'purge',projection:true});let confirmations=0;
  f.client.confirmOwnedChange=async()=>{confirmations++;return true;};
  await f.recovery.executeOwnedBulk(f.capture,()=>{});
  assert.equal(confirmations,1);assert.equal(f.state.executes,1);
  assert.equal(f.state.frames.filter(row=>row.op==='policy').length,3);
});

for(const change of ['revocation','generation','disconnect'])test(`Drift after fenced Prepare stops continuation: ${change}`,async()=>{
  const f=await bulkBoardFixture(128,{action:'restore',projection:true}),carrier=f.client.hass.callWS;
  let reservedRevision;
  f.client.hass.callWS=async frame=>{
    const request=JSON.parse(frame.payload);
    if(request.op==='execute'&&reservedRevision!==f.state.revision)throw libraryError('connected_unauthorized');
    const reply=await carrier(frame);
    if(request.op==='prepare'){
      reservedRevision=f.state.revision;
      if(change==='revocation')f.state.revision='2';
      if(change==='generation')f.state.generation++;
      if(change==='disconnect')f.client.disconnect();
    }
    return reply;
  };
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}));
  assert.equal(f.state.frames.filter(row=>row.op==='prepare').length,1);
  assert.equal(f.visible.size,129);
  if(change==='revocation')assert.equal(f.client.pending.phase,'unknown');
  if(change==='disconnect')assert.equal(f.state.executes,0);
});
