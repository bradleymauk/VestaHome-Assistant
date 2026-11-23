// Actual LibraryPanel renderer and verified delta paths; synthetic DOM/transport only.
import {performance} from 'node:perf_hooks';
import {readFileSync} from 'node:fs';
import {withRecordDom} from '../tests_frontend/record-test-dom.mjs';
import {thumbnailFixture} from '../tests_frontend/thumbnail-render-fixture.mjs';

if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use the pinned Node runtime.');
const median=values=>values.toSorted((a,b)=>a-b)[Math.floor(values.length/2)];
const cases=[];
for(const size of [8,16,32])for(const action of ['refresh','three-deletes','queued-three-deletes','three-moves']){
  const samples=[];
  for(let i=0;i<21;i++)await withRecordDom(async document=>{
    const f=thumbnailFixture(document,{size});
    try{
      await f.draw();const before=f.stats(),start=performance.now();
      if(action==='refresh')await f.draw();
      else if(action==='three-moves')for(let j=0;j<3;j++)await f.move();
      else for(let j=0;j<3;j++)await f.remove(action==='queued-three-deletes'&&j<2);
      const after=f.stats();if(i)samples.push({ms:performance.now()-start,paints:after.paints-before.paints,detailPaints:after.detailPaints-before.detailPaints,created:after.created-before.created,reads:[...f.reads]});
    }finally{f.cleanup();}
  });
  cases.push({library_size:size,metadata_page:Math.min(size,32),action,samples:20,thumbnail_paints:samples[0].paints,detail_paints:samples[0].detailPaints,
    created_nodes:samples[0].created,policy_reads:samples[0].reads.filter(x=>x==='policy').length,median_ms:Number(median(samples.map(x=>x.ms)).toFixed(3))});
}
process.stdout.write(JSON.stringify({node:process.version,boundary:'Actual LibraryPanel delta/painter; synthetic record DOM and complete metadata page. No browser layout, GPU, HA latency or peak-memory measurement.',cases},null,2)+'\n');
