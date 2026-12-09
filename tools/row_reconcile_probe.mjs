import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {reconcileCategoryRows} from '../custom_components/vestahome/frontend/library-layout.js';
import {recordNode} from '../tests/frontend/record-test-dom.mjs';

if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use the pinned Node runtime.');
const cases=[];
for(const size of [20,64,128]){
  const host=recordNode();let dirty=false,barriers=0,reads=0,animations=0;
  const row=()=>{
    const node=recordNode(),remove=node.remove;
    node.remove=()=>{dirty=true;remove.call(node);};
    node.getBoundingClientRect=()=>{reads++;if(dirty){barriers++;dirty=false;}return {top:host.children.indexOf(node)*100};};
    node.animate=()=>{animations++;dirty=true;return {cancel(){dirty=true;}};};return node;
  };
  const insert=host.insertBefore;host.insertBefore=(...args)=>{dirty=true;insert.apply(host,args);};
  let rows=Array.from({length:size},row);host.append(...rows);host.scrollTop=123;host.scrollLeft=17;
  for(let step=0;step<3;step++){
    rows=rows.slice(1);if(step===2)rows.push(...Array.from({length:3},row));
    reconcileCategoryRows(host,rows);
  }
  assert.equal(host.children.length,size);assert.equal(host.scrollTop,123);assert.equal(host.scrollLeft,17);
  cases.push({rows:size,geometry_reads:reads,animations,read_after_dirty_write_barriers:barriers});
}
process.stdout.write(JSON.stringify({boundary:'Production reconcileCategoryRows; synthetic DOM tracks geometry reads after DOM/animation writes. Barrier counts are causal proxies, not measured browser reflow counts or latency.',cases},null,2)+'\n');
