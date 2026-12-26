// Offline only: production readers/writer/continuation over disposable synthetic
// carriers. No URL, credentials, production path or UI automation is accepted.
import {performance} from 'node:perf_hooks';
import assert from 'node:assert/strict';
import {bulkBoardFixture} from '../tests/frontend/library-bulk-fixture.mjs';
import {deletedFixture} from '../tests/frontend/deleted-rotation-fixture.mjs';
import {withRecordDom} from '../tests/frontend/record-test-dom.mjs';

const median=values=>[...values].sort((a,b)=>a-b)[Math.floor(values.length/2)];
const results=[];
for(const size of [64,128,200]){
  for(const projection of [false,true])for(const action of ['delete','restore','purge']){
    const samples=[];let counts;
    for(let repeat=0;repeat<9;repeat++){
      const f=await bulkBoardFixture(size,{action,projection});f.state.frames=[];
      const start=performance.now();await f.recovery.executeOwnedBulk(f.capture,()=>{});samples.push(performance.now()-start);
      assert.equal(f.visible.size,1);assert.equal(f.state.executes,Math.ceil(size/64));
      counts={writes:f.state.executes,reads:f.state.frames.filter(row=>['policy','items'].includes(row.op)).length,metadataPages:f.state.frames.filter(row=>row.op==='items').length};
    }
    results.push({surface:'boards',projection,action,records:size,medianMs:Number(median(samples).toFixed(2)),...counts});
  }
  const serial=[];
  for(let repeat=0;repeat<5;repeat++){
    const f=await bulkBoardFixture(size),start=performance.now();let generation='1';
    for(const entry of f.capture.entries){const result=await f.client.mutate('delete_selected',{identities:[entry.id],generation},{expectedGeneration:generation,expectedCollection:f.capture.scope.collection,expectedPolicyRevision:'1'});generation=result.generation;}
    serial.push(performance.now()-start);assert.equal(f.state.executes,size);
  }
  results.push({surface:'boards',action:'one-at-a-time reference',records:size,medianMs:Number(median(serial).toFixed(2)),writes:size,reads:2*size,metadataPages:0});
  const rotation=[];let counts;
  for(let repeat=0;repeat<5;repeat++)await withRecordDom(async document=>{
    const f=await deletedFixture(document,size+1);await f.initialize();await f.view.selectSection('rotations');f.state.requests=[];
    f.view.selection=new Set(f.view.filtered().slice(0,size).map(row=>row.id));f.view.list.scrollTop=420;
    const start=performance.now();await f.view.lifecycle('restore');rotation.push(performance.now()-start);
    assert.equal(f.state.executions,Math.ceil(size/64));assert.equal(f.view.filtered().length,1);assert.equal(f.view.list.scrollTop,420);assert.equal(f.owner.refreshes,0);
    counts={writes:f.state.executions,reads:f.state.requests.filter(row=>!['prepare','execute','direct'].includes(row.op)).length,metadataPages:f.state.requests.filter(row=>['rotation_items','rotation_categories'].includes(row.op)).length,fullRefreshes:f.owner.refreshes};
  });
  results.push({surface:'rotations',action:'restore',records:size,medianMs:Number(median(rotation).toFixed(2)),...counts});
}
console.log(JSON.stringify({kind:'synthetic CPU and request-count benchmark; review and real network latency excluded; boards use a projection sink (DOM and settlement proof reads excluded); rotations use the production row view',node:process.version,results},null,2));
