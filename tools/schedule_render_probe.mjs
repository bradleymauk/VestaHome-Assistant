import {performance} from 'node:perf_hooks';
import {readFileSync} from 'node:fs';
import {withRecordDom} from '../tests_frontend/record-test-dom.mjs';
import {scheduleRenderFixture} from '../tests_frontend/schedule-render-fixture.mjs';

if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use the pinned Node runtime.');
const median=values=>values.toSorted((a,b)=>a-b)[Math.floor(values.length/2)],cases=[];
for(const size of [8,32,200])for(const action of ['unchanged','one-change','target-change','cancel-four']){
  const samples=[];
  for(let i=0;i<11;i++)await withRecordDom(async document=>{
    const f=scheduleRenderFixture(document,size);
    try{
      await f.select();const rows=[...f.host.children],preview=f.host.querySelector('.schedule-inline-preview'),before=f.stats(),start=performance.now();
      if(action==='unchanged')f.panel.adopt(structuredClone(f.panel.page));
      else if(action==='one-change')f.adopt(page=>{page.entries[0].state='missed';page.entries[0].revision++;});
      else if(action==='target-change')f.adopt(page=>{page.targets[0].name='Renamed board';});
      else await f.panel.cancelEntries(f.panel.page.entries.slice(0,4));
      const after=f.stats();if(i)samples.push({ms:performance.now()-start,created:after.created-before.created,paints:after.paints-before.paints,
        reused:f.host.children.filter(row=>rows.includes(row)).length,rows:f.host.children.length,preview_retained:f.host.querySelector('.schedule-inline-preview')===preview});
    }finally{f.cleanup();}
  });
  cases.push({size,action,samples:10,...samples[0],median_ms:Number(median(samples.map(row=>row.ms)).toFixed(3))});delete cases.at(-1).ms;
}
process.stdout.write(JSON.stringify({node:process.version,boundary:'Actual SchedulePanel adoption/cancellation/preview and renderBoard; synthetic verified metadata, DOM and transport. No browser/HA latency measurement.',cases},null,2)+'\n');
