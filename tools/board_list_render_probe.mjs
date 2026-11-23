import {performance} from 'node:perf_hooks';
import {readFileSync} from 'node:fs';
import {withRecordDom} from '../tests_frontend/record-test-dom.mjs';
import {boardListFixture} from '../tests_frontend/board-list-render-fixture.mjs';

if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use the pinned Node runtime.');
const median=values=>values.toSorted((a,b)=>a-b)[Math.floor(values.length/2)],cases=[];
for(const view of ['saved','deleted'])for(const size of [8,32])for(const action of ['refresh','rename','bulk-settle']){
  const samples=[];
  for(let i=0;i<11;i++)await withRecordDom(async document=>{
    const f=await boardListFixture(document,{size,view});
    try{
      f.select();const wrappers=[...f.list.children],before=f.stats(),start=performance.now();
      if(action==='bulk-settle')await f.settle();else await f.refresh(action==='rename'?rows=>{rows[0].name='Renamed';}:null);
      const after=f.stats();if(i)samples.push({ms:performance.now()-start,created:after.created-before.created,paints:after.detailPaints-before.detailPaints,
        reused:f.list.children.filter(row=>wrappers.includes(row)).length,rows:f.list.children.length,preview:Boolean(f.value.inlineBoardPreview)});
    }finally{f.cleanup();}
  });
  cases.push({view,size,action,samples:10,...samples[0],median_ms:Number(median(samples.map(row=>row.ms)).toFixed(3))});delete cases.at(-1).ms;
}
process.stdout.write(JSON.stringify({node:process.version,boundary:'Actual LibraryPanel rows, refresh and verified delta paths; synthetic transport/DOM, no browser or HA latency measurement.',cases},null,2)+'\n');
