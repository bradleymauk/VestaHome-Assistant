// Development-only DOM/paint attribution. Uses product carousel/bit renderer;
// geometry and DOM calls are controlled boundaries, never HA or browser control.
import {performance} from 'node:perf_hooks';
import {readFileSync} from 'node:fs';
import {RotationCarousel} from '../custom_components/vestahome/frontend/rotation-components.js';
import {recordNode} from '../tests_frontend/record-test-dom.mjs';
import {renderBoard} from '../custom_components/vestahome/frontend/board-renderer.js';

if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use the pinned Node runtime.');
const mode=process.argv[2]??'eager';if(!['eager','deferred'].includes(mode))throw Error('Choose eager or deferred.');
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const entries=count=>Array.from({length:count},(_,i)=>({id:id(i+1),board:id(999),name:'Synthetic '+i,transition:null,
  message:{version:1,rows:6,columns:22,bits:Array.from({length:6},(_,r)=>Array.from({length:22},(_,c)=>(r+c+i)%2?'Blank':'White'))}}));
function countNodes(root){let count=0,stack=[root];while(stack.length){const node=stack.pop();count++;stack.push(...node.children);}return count;}
function measure(count){
  const frames=[],document={defaultView:{requestAnimationFrame(callback){frames.push(callback);return frames.length;},cancelAnimationFrame(){},matchMedia:()=>({matches:false})}};
  let created=0,paints=0;
  document.createElement=tag=>{
    created++;const node=recordNode(tag);node.ownerDocument=document;
    Object.defineProperty(node,'offsetLeft',{get:()=>node.dataset.occurrence?9+node.parentElement.children.indexOf(node)*238:0});
    node.getBoundingClientRect=()=>{const left=node.offsetLeft-(node.dataset.occurrence?node.parentElement.scrollLeft||0:0);return {left,top:0,width:node.dataset.occurrence?230:500,height:140,right:left+(node.dataset.occurrence?230:500),bottom:140};};
    return node;
  };
  const prior=globalThis.document;globalThis.document=document;
  try{
    const host=document.createElement('div'),carousel=new RotationCarousel(host,(node,value)=>{paints++;renderBoard(node,value.bits.flat(),{},-1,[],'Synthetic preview');},()=>{},{deferOffscreen:mode==='deferred'});
    carousel.items.clientWidth=500;carousel.items.scrollLeft=0;carousel.items.scrollWidth=count*238+18;
    const data=entries(count),start=performance.now();carousel.render(data);while(frames.length)frames.shift()();const coldMs=performance.now()-start;
    const cold={paints,created,nodes:countNodes(host),cells:host.querySelectorAll('.cell').length,ms:coldMs};
    const oldCreated=created,oldPaints=paints,repeat=performance.now();carousel.render(data);while(frames.length)frames.shift()();
    const refresh={paints:paints-oldPaints,created:created-oldCreated,nodes:countNodes(host),ms:performance.now()-repeat};
    const scrollCreated=created,scrollPaints=paints,scroll=performance.now();carousel.items.scrollLeft=Math.max(0,(count-3)*238);carousel.sync();
    const end={paints:paints-scrollPaints,created:created-scrollCreated,nodes:countNodes(host),ms:performance.now()-scroll};
    carousel.dispose?.();host.replaceChildren();return {cold,refresh,end};
  }finally{if(prior===undefined)delete globalThis.document;else globalThis.document=prior;}
}
const median=values=>values.toSorted((a,b)=>a-b)[Math.floor(values.length/2)];
const cases=[];
for(const count of [2,12,120]){
  measure(count);const rows=Array.from({length:20},()=>measure(count));
  const metrics={};for(const phase of ['cold','refresh','end'])metrics[phase]={
    paints_per_rotation:rows[0][phase].paints,created_nodes_per_rotation:rows[0][phase].created,
    retained_nodes_per_rotation:rows[0][phase].nodes,median_ms:Number(median(rows.map(row=>row[phase].ms)).toFixed(3)),
    ...(phase==='cold'?{cells_per_rotation:rows[0].cold.cells,twenty_row_paints:20*rows[0].cold.paints,twenty_row_retained_nodes:20*rows[0].cold.nodes}:{}),
  };
  cases.push({occurrences:count,samples:20,...metrics});
}
process.stdout.write(JSON.stringify({mode,node:process.version,viewport_dip:500,
  boundary:'Product carousel/renderBoard; synthetic geometry/record DOM. Sequential samples; no browser layout, GPU or peak-memory timing.',cases},null,2)+'\n');
