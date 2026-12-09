import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {renderBoard} from '../custom_components/vestahome/frontend/board-renderer.js';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {recordNode,withRecordDom} from '../tests/frontend/record-test-dom.mjs';
if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use pinned Node.');
const cases=[];
for(const count of [64,128,200]){
  const samples=[];
  for(let sample=0;sample<11;sample++)await withRecordDom(document=>{
    let created=0;const create=document.createElement;document.createElement=tag=>{created++;return create(tag);};
    const host=recordNode(),owner={metadata:{display:{Blank:'',A:'A'}},renderer:renderBoard},message={bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
    LibraryPanel.prototype.board.call(owner,host,message);const first=host.children[0];created=0;const started=performance.now();
    for(let index=0;index<count;index++){message.bits[0][0]=index%2?'A':'Blank';LibraryPanel.prototype.board.call(owner,host,message);}
    assert.equal(host.children.length,132);assert.equal(host.children[0].textContent,'A');
    if(sample)samples.push({ms:performance.now()-started,created,retained:host.children[0]===first});
  });
  cases.push({paints:count,created_cells:samples[0].created,retained_first_cell:samples[0].retained,median_ms:+samples.map(row=>row.ms).toSorted((a,b)=>a-b)[5].toFixed(3)});
}
process.stdout.write(JSON.stringify({boundary:'Production LibraryPanel.board and renderBoard; synthetic DOM and changing logical messages. Excludes browser layout and HA/network latency.',samples:10,cases},null,2)+'\n');
