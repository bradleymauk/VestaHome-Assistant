import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {RotationNavigation} from '../custom_components/vestahome/frontend/rotation-navigation.js';
import {recordNode,withRecordDom} from '../tests/frontend/record-test-dom.mjs';

if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use the pinned Node runtime.');
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const cases=[];
for(const size of [128,512,2500])for(const selected of ['',id(2)]){
  const samples=[];
  for(let sample=0;sample<11;sample++)await withRecordDom(document=>{
    const categories=Array.from({length:80},(_,i)=>({id:id(i+1),name:'Folder '+i,parent:i?id(1):null}));
    const items=Array.from({length:size},(_,i)=>({id:id(i+100),name:'Rotation '+i,category_id:id(i<3?2:i%80+1)}));
    const host=recordNode(),selector=recordNode('select'),nav=new RotationNavigation(host,selector,()=>{});
    nav.update(categories,items,{collection:id(9999),generation:'1',policyRevision:'1'});nav.select(selected);
    const buttons=[...host.children],options=[...selector.children],create=document.createElement,Option=globalThis.Option;
    let created=0;document.createElement=tag=>{created++;return create(tag);};
    globalThis.Option=class extends Option{constructor(...args){super(...args);created++;}};
    const started=performance.now();
    try{
      let current=items;
      for(let index=0;index<3;index++){
        const next=current.map((row,n)=>n===index?{...row,category_id:id(80)}:row);current=next;
        nav.update(categories,next,{collection:id(9999),generation:String(index+2),policyRevision:'1'});
      }
      assert.equal(nav.items.length,size);
      if(sample)samples.push({ms:performance.now()-started,created,
        reused_buttons:host.children.filter(row=>buttons.includes(row)).length,
        reused_options:selector.children.filter(row=>options.includes(row)).length});
    }finally{document.createElement=create;globalThis.Option=Option;}
  });
  const median=values=>values.toSorted((a,b)=>a-b)[Math.floor(values.length/2)];
  cases.push({size,selection:selected?'category':'all',samples:10,created:samples[0].created,
    reused_buttons:samples[0].reused_buttons,reused_options:samples[0].reused_options,
    median_ms:+median(samples.map(row=>row.ms)).toFixed(3)});
}
process.stdout.write(JSON.stringify({boundary:'Production RotationNavigation; synthetic metadata and DOM. No browser, paint or HA latency measurement.',cases},null,2)+'\n');
