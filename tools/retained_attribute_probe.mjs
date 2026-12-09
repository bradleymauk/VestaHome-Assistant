import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {renderBoard} from '../custom_components/vestahome/frontend/board-renderer.js';
import {recordNode,withRecordDom} from '../tests/frontend/record-test-dom.mjs';
if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use pinned Node.');
const cases=[];
for(const count of [64,128,200])for(const mode of ['unchanged','caret','changed']){
  const samples=[];
  for(let sample=0;sample<11;sample++)await withRecordDom(()=>{
    const host=recordNode(),cells=Array(132).fill('Blank'),display={A:'A'};
    host.dataset.retainBoardCells='true';renderBoard(host,cells,display,mode==='caret'?0:-1);
    const first=host.children[0],set=host.setAttribute;let writes=0;
    host.setAttribute=(...args)=>{writes++;return set.apply(host,args);};
    const started=performance.now();
    for(let index=0;index<count;index++){
      if(mode==='changed')cells[0]=index%2?'A':'Blank';
      renderBoard(host,cells,display,mode==='caret'?index%132:-1);
    }
    assert.equal(host.children[0],first);assert.equal(host.children.length,132);
    if(mode==='changed')assert.match(host.getAttribute('aria-label'),/A/);
    if(sample)samples.push({ms:performance.now()-started,writes});
  });
  cases.push({updates:count,mode,attribute_writes:samples[0].writes,median_ms:+samples.map(row=>row.ms).toSorted((a,b)=>a-b)[5].toFixed(3)});
}
process.stdout.write(JSON.stringify({boundary:'Production renderBoard with owned synthetic DOM; excludes browser layout, accessibility service and HA/network latency.',samples:10,cases},null,2)+'\n');
