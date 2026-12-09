import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {CurrentVisual} from '../../custom_components/vestahome/frontend/editor.js';

const recipes=JSON.parse(readFileSync(new URL('../../contracts/spec/test-vectors/animation-v1.json',import.meta.url),'utf8'));
const order=['A',...recipes.bits.find(item=>item.source==='Violet'&&item.target==='Blue').expected.slice(1),'Violet'];
const cells=value=>Array(132).fill(value);

test('Unchanged nonanimated Current observations retain pixels while a new presentation context paints',()=>{
  const f=fixture();f.accept(cells('A'),{animate:false});const count=f.renders.length;
  for(let index=0;index<200;index++)f.accept(cells('A'),{animate:false});
  assert.equal(f.renders.length,count);f.accept(cells('A'),{animate:false,context:'new glyph/appearance/stream'});assert.equal(f.renders.length,count+1);
  f.accept(cells('B'),{animate:false,context:'new glyph/appearance/stream'});assert.equal(f.renders.length,count+2);assert.equal(f.renders.at(-1).bits[0],'B');
});
function fixture(){let now=0,next=0;const timers=new Map(),renders=[];
  const clock={now:()=>now,set:callback=>{timers.set(++next,callback);return next;},clear:id=>timers.delete(id)};
  const visual=new CurrentVisual((bits,active)=>renders.push({bits,active}),clock);
  const accept=(bits,extra={})=>visual.accept(bits,{context:'virtual-stream',animate:true,order,finish:'Black',...extra});
  return {visual,timers,renders,accept,advance(ms){now+=ms;const pending=[...timers.values()];timers.clear();pending.forEach(callback=>callback());}};
}

test('Current first snapshot snaps, accepted changes animate and status repeats never restart',()=>{
  const f=fixture();f.accept(cells('Blank'));assert.equal(f.timers.size,0);
  const target=cells('A');f.accept(target,{options:{strategy:'column',step_size:2,step_interval_ms:100}});assert.equal(f.timers.size,1);assert.equal(f.renders.at(-1).active,true);
  const generation=f.visual.player.generation;f.accept(target,{options:{strategy:'row'}});assert.equal(f.visual.player.generation,generation);
  target[0]='Z';assert.equal(f.visual.target[0],'A');f.advance(100);assert.equal(f.timers.size,1);f.advance(20000);assert.equal(f.timers.size,0);assert.equal(f.renders.at(-1).active,false);assert.deepEqual(f.renders.at(-1).bits,cells('A'));
});

test('A newer virtual Current begins at the rendered frame and stale callbacks cannot paint',()=>{
  const f=fixture();f.accept(cells('Blank'));f.accept(cells('A'));f.advance(18);
  const shown=[...f.visual.cells],old=f.timers.values().next().value;f.accept(cells('B'));
  assert.deepEqual(f.renders.at(-1).bits,shown);const count=f.renders.length;old();assert.equal(f.renders.length,count);
  assert.throws(()=>f.accept(['bad']));assert.equal(f.timers.size,1);
  f.advance(5000);assert.deepEqual(f.renders.at(-1).bits,cells('B'));
});

test('Physical, unavailable and reduced-motion snapshots settle; stream changes and reset fence timers',()=>{
  const f=fixture();f.accept(cells('Blank'));f.accept(cells('A'));const old=f.timers.values().next().value;
  f.accept(cells('A'),{animate:false});assert.equal(f.timers.size,0);assert.equal(f.renders.at(-1).active,false);assert.deepEqual(f.renders.at(-1).bits,cells('A'));
  f.accept(cells('A'));assert.equal(f.timers.size,0);f.accept(cells('B'));f.accept(cells('Z'),{context:'replacement'});assert.equal(f.timers.size,0);assert.deepEqual(f.renders.at(-1).bits,cells('Z'));
  f.accept(cells('A'),{context:'replacement'});f.visual.settle();assert.equal(f.timers.size,0);assert.deepEqual(f.renders.at(-1).bits,cells('A'));
  f.accept(cells('B'),{context:'replacement'});f.visual.reset();const count=f.renders.length;old();assert.equal(f.renders.length,count);assert.equal(f.timers.size,0);assert.equal(f.visual.target,null);f.accept(cells('B'));assert.equal(f.timers.size,0);
});

test('Published targets beyond the simulation budget display completely without an animation failure',()=>{
  for(const options of [{strategy:'row',step_size:2147483647},{strategy:'column',step_interval_ms:2147483647}]){
    const f=fixture();f.accept(cells('Blank'));f.accept(cells('A'),{options});assert.equal(f.timers.size,0);assert.deepEqual(f.renders.at(-1).bits,cells('A'));assert.equal(f.renders.at(-1).active,false);
  }
});
