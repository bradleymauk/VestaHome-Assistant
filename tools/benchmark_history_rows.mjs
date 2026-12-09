// Offline product-UI benchmark; no origin, credentials or production paths.
import {withRecordDom} from '../tests/frontend/record-test-dom.mjs';
import {historyRenderFixture} from '../tests/frontend/history-render-fixture.mjs';
import '../tests/frontend/isolation.mjs';
const percentile=(values,fraction)=>values.toSorted((a,b)=>a-b)[Math.floor((values.length-1)*fraction)];
for(const size of [10,30])await withRecordDom(async document=>{
  const start=performance.now(),f=historyRenderFixture(document,size),initialMs=performance.now()-start;
  try{for(const mode of ['unchanged','one-row']){
    const before=f.stats(),samples=[];
    for(let i=0;i<25;i++){const start=performance.now();f.adopt(mode==='one-row'?page=>{page.entries[0].target_name='Updated board '+i;}:undefined);samples.push(performance.now()-start);}
    const after=f.stats();console.log(JSON.stringify({size,mode,iterations:samples.length,initialMs,p50Ms:percentile(samples,.5),p95Ms:percentile(samples,.95),created:after.created-before.created,paints:after.paints-before.paints}));
  }}finally{f.cleanup();}
});
