import test from 'node:test';
import assert from 'node:assert/strict';
import {bulkBoardFixture} from './library-bulk-fixture.mjs';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';

for(const count of [64,128,200])for(const action of ['delete','restore'])for(const mode of ['success','retired','lost'])test(`${count} board ${action} with coalesced background reads: ${mode}`,async()=>{
  const dropAt=mode==='lost'?Math.min(2,Math.ceil(count/64)):0;
  const f=await bulkBoardFixture(count,{action,projection:true,dropAt}),carrier=f.client.hass.callWS;
  let release,entered,held=false,retired=false,policyDispatches=0;
  const gate=new Promise(resolve=>{release=resolve;}),started=new Promise(resolve=>{entered=resolve;});
  f.client.hass.callWS=async frame=>{
    if(frame.action==='request'&&JSON.parse(frame.payload).op==='policy'){
      policyDispatches++;
      if(!held){held=true;entered();await gate;}
    }
    return carrier(frame);
  };
  const background=Array.from({length:16},()=>f.client.ownedPolicy());
  const drained=Promise.allSettled(background);
  await started;assert.equal(policyDispatches,1);
  const foreground=f.recovery.executeOwnedBulk(f.capture,()=>{if(retired)throw libraryError('owned_cancelled');});
  const outcome=foreground.then(value=>({value}),error=>({error}));
  try{
    assert.equal(f.state.executes,0);
    if(mode==='retired')retired=true;
    release();const result=await outcome;
    assert.ok((await drained).every(row=>row.status==='fulfilled'));
    if(mode==='retired'){
      assert.equal(result.error.code,'owned_cancelled');assert.equal(f.state.executes,0);
      assert.equal(f.visible.size,count+1);assert.equal(f.client.unresolved,false);
    }else if(mode==='lost'){
      assert.equal(result.error.code,'library_unavailable');assert.equal(f.client.pending.phase,'unknown');
      assert.equal(f.state.executes,dropAt);
      const original=await f.client.reconcile();await f.recovery.confirmRecovered(f.api.library,original,()=>{});
      assert.equal(f.state.executes,dropAt);assert.equal(f.visible.size,count+1-Math.min(count,dropAt*64));
      assert.equal(f.client.unresolved,false);assert.equal(f.api.bulkSequence,null);
    }else{
      assert.equal(result.error,undefined);assert.equal(f.state.executes,Math.ceil(count/64));
      assert.equal(f.visible.size,1);assert.equal(f.client.unresolved,false);
      // Sixteen identical background callers consume one exchange, not sixteen.
      assert.equal(policyDispatches,1+2*Math.ceil(count/64));
      assert.equal(f.state.frames.filter(row=>row.op==='items').length,0);
    }
    assert.ok(f.state.frames.filter(row=>row.op==='execute').every(row=>row.arguments.identities.length<=64));
  }finally{release();await outcome;await drained;}
});
