import {readFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {CurrentVisual} from '../custom_components/vestahome/frontend/editor.js';
import {renderBoard} from '../custom_components/vestahome/frontend/board-renderer.js';
import {recordNode,withRecordDom} from '../tests/frontend/record-test-dom.mjs';
if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use pinned Node.');
const results=[];
for(const count of [64,128,200]){
  const samples=[];
  for(let sample=0;sample<11;sample++)await withRecordDom(()=>{
    const host=recordNode(),cells=Array(132).fill('A');let paints=0;
    const visual=new CurrentVisual(bits=>{paints++;renderBoard(host,bits,{A:'A'});});
    const accept=()=>visual.accept(cells,{context:'physical',animate:false});accept();paints=0;const start=performance.now();
    for(let index=0;index<count;index++)accept();
    if(sample)samples.push({paints,ms:performance.now()-start});
  });
  results.push({updates:count,paints:samples[0].paints,median_ms:+samples.map(row=>row.ms).toSorted((a,b)=>a-b)[5].toFixed(3)});
}
process.stdout.write(JSON.stringify({boundary:'Production CurrentVisual/renderBoard, synthetic DOM; unchanged physical snapshots; excludes HA/network/layout',results},null,2)+'\n');
