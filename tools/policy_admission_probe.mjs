// Offline request topology and imposed waits through the production client/writer.
// No live URL, credentials or application data is accepted.
import {performance} from 'node:perf_hooks';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {bulkBoardFixture} from '../tests_frontend/library-bulk-fixture.mjs';
import {libraryError} from '../custom_components/vestahome/frontend/library-client.js';

export async function profilePolicy(records,mode='warm',enabled=true){
  assert.ok([64,128,200].includes(records));assert.ok(['warm','admission','busy-retry'].includes(mode));
  const saved=Object.getOwnPropertyDescriptor(globalThis,'location'),debug=console.debug,logs=[];
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:enabled?'?vestahome_timing=1':''}});
  console.debug=(...row)=>{if(row[0]==='VestaHome Library timing')logs.push(row);};
  let release,timer,background;
  try{
    const f=await bulkBoardFixture(records,{action:'restore',projection:true}),carrier=f.client.hass.callWS;
    let gate=mode==='admission',retry=mode==='busy-retry';
    f.client.hass.callWS=async frame=>{
      if(frame.action==='request'&&JSON.parse(frame.payload).op==='policy'){
        if(gate){gate=false;await new Promise(resolve=>{release=resolve;});}
        if(retry){retry=false;throw libraryError('library_busy');}
      }
      return carrier(frame);
    };
    const settle=f.api.finishBulkRecovery;
    f.api.finishBulkRecovery=async function(...args){
      // Projection is the existing fixture sink. This extra closing read models
      // the production view proof; it is not a replacement UI implementation.
      await f.client.ownedPolicy(false,null,'settlement-policy');
      return settle.apply(this,args);
    };
    if(mode==='admission'){
      background=f.client.transport('request',{version:2,op:'policy'});
      timer=setTimeout(()=>release?.(),20);
    }
    const started=performance.now();
    await f.client.ownedPolicy(); // Captured selection's initial authority proof.
    await f.recovery.executeOwnedBulk(f.capture,()=>{});
    await background;
    const elapsedMs=Number((performance.now()-started).toFixed(2));
    // Drain the production event-loop diagnostics before restoring the logger.
    await new Promise(resolve=>setTimeout(resolve,0));
    assert.equal(f.state.executes,Math.ceil(records/64));assert.equal(f.client.unresolved,false);
    const phases={};for(const [,stage,value] of logs){const span=phases[stage]??={count:0,totalMs:0};span.count++;span.totalMs+=Number(value);}
    for(const span of Object.values(phases))span.totalMs=Number(span.totalMs.toFixed(2));
    return {records,mode,enabled,elapsedMs,
      imposedAdmissionMs:mode==='admission'?20:0,imposedRetry:mode==='busy-retry',
      // Rejected carrier attempts have no admitted synthetic frame.
      admittedPolicyReads:f.state.frames.filter(row=>row.op==='policy').length,
      writes:f.state.executes,phases};
  }finally{
    clearTimeout(timer);release?.();await background?.catch(()=>{});
    console.debug=debug;if(saved)Object.defineProperty(globalThis,'location',saved);else delete globalThis.location;
  }
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const results=[];
  for(const records of [64,128,200])for(const mode of ['warm','admission','busy-retry'])results.push(await profilePolicy(records,mode));
  console.log(JSON.stringify({kind:'offline-policy-admission',note:'Synthetic carrier and projection sink; 20-ms admission and 50-ms idempotent-read retry are imposed inputs, not HA measurements. Nested timings must not be summed.',results},null,2));
}
