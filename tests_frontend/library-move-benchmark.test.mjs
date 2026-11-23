import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryMoveBenchmark,moveBenchmarkEnabled} from '../custom_components/vestahome/frontend/library-move-benchmark.js';
import {CarouselMutations} from '../custom_components/vestahome/frontend/carousel-mutations.js';
import {recordNode} from './record-test-dom.mjs';

function fixture(t,search='?vestahome_timing=1&vestahome_move_benchmark=1'){
  const previous=Object.getOwnPropertyDescriptor(globalThis,'location'),doc=globalThis.document,debug=console.debug;
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search}});
  globalThis.document={createElement:recordNode};console.debug=()=>{};
  t.after(()=>{globalThis.document=doc;console.debug=debug;if(previous)Object.defineProperty(globalThis,'location',previous);else delete globalThis.location;});
  let release;const held=new Promise(resolve=>{release=resolve;}),sent=[];
  const panel={library:Object.assign(recordNode(),{open:true}),client:{hass:{user:{is_admin:true}}},view:'graphics',
    pageScope:{category_id:'source'},categoryPage:{entries:[{id:'source',name:'Source'},{id:'target',name:'Target'}]},
    pageEntries:Array.from({length:4},(_,i)=>({id:String(i),name:'Reviewed '+i,is_original:false})),epoch:1,librarySession:2,
    canQueueBoard(id,action){return !this.client.unresolved&&this.pageEntries.some(row=>row.id===id&&(action==='delete'?row.can_delete!==false:row.can_move!==false))&&this.carouselMutations.canAccept(id,'board',action);},
    enqueueBoardMutation(id,action,target){return this.carouselMutations.enqueue({id,type:'board',action,current:()=>!this.client.unresolved,run:async()=>{sent.push({id,action,target});await held;return !this.client.unresolved;}});}};
  panel.carouselMutations=new CarouselMutations(()=>{},()=>{});
  const ui=new LibraryMoveBenchmark(panel);ui.sync();return {panel,ui,sent,release};
}
test('Diagnostic requires both explicit opt-ins and an administrator',t=>{
  const {panel}=fixture(t,'');assert.equal(moveBenchmarkEnabled(panel),false);
  for(const search of ['?vestahome_timing=1','?vestahome_move_benchmark=1','?vestahome_timing=1&vestahome_move_benchmark=1']){
    globalThis.location.search=search;assert.equal(moveBenchmarkEnabled(panel),search.includes('&'));
  }
  panel.client.hass.user.is_admin=false;assert.equal(moveBenchmarkEnabled(panel),false);
});
test('Review uses names, omits originals and denied rows, and never dispatches automatically',t=>{
  const {panel,ui,sent}=fixture(t);panel.pageEntries[0].is_original=true;panel.pageEntries[1].can_move=false;ui.sync();
  assert.deepEqual(ui.review.children.map(row=>row.children[0].children[1].textContent),['Reviewed 2','Reviewed 3']);assert.deepEqual(sent,[]);
});
test('Explicit reviewed click admits three before the first execution settles',async t=>{
  const {panel,ui,sent,release}=fixture(t);ui.destination.value='target';ui.run.click();
  assert.equal(sent.length,1);assert.equal(panel.carouselMutations.pending.length,2);
  assert.equal(ui.status.textContent,'Accepted 3 of 3 reviewed moves; queue depth at admission: 3.');
  assert.equal(ui.run.disabled,true);release();await panel.carouselMutations.task;
  assert.deepEqual(sent.map(row=>row.id),['0','1','2']);assert.ok(sent.every(row=>row.action==='move'&&row.target.id==='target'));
});
for(const [name,change] of [
  ['Missing destination',()=>{}],
  ['Retired page',f=>{f.ui.destination.value='target';f.panel.pageScope={category_id:'source'};}],
  ['Changed permission',f=>{f.ui.destination.value='target';f.panel.pageEntries[0].can_move=false;}],
  ['Pending original',f=>{f.ui.destination.value='target';f.panel.client.unresolved=true;}],
])test(name+' prevents diagnostic dispatch',t=>{
  const f=fixture(t);change(f);f.ui.run.click();assert.deepEqual(f.sent,[]);
});
test('Unchecked rows are excluded from fixture cleanup moves',async t=>{
  const {panel,ui,sent,release}=fixture(t);ui.destination.value='target';ui.checks[2].checked=false;ui.run.click();
  assert.equal(panel.carouselMutations.pending.length,1);release();await panel.carouselMutations.task;
  assert.deepEqual(sent.map(row=>row.id),['0','1']);
});
test('Isolated settlement is explicit and normal mode stays coalesced',t=>{
  const f=fixture(t);assert.equal(f.ui.isolated,false);
  globalThis.location.search+='&vestahome_move_settlement=isolated';assert.equal(new LibraryMoveBenchmark(f.panel).isolated,true);
});
test('Reviewed delete burst admits three through the recoverable production queue without a destination',async t=>{
  const {panel,ui,sent,release}=fixture(t);assert.equal(ui.destination.value,'');ui.remove.click();
  assert.equal(sent.length,1);assert.equal(panel.carouselMutations.pending.length,2);assert.equal(ui.status.textContent,'Accepted 3 of 3 reviewed deletes; queue depth at admission: 3.');
  assert.equal(ui.remove.disabled,true);release();await panel.carouselMutations.task;
  assert.deepEqual(sent.map(row=>row.id),['0','1','2']);assert.ok(sent.every(row=>row.action==='delete'&&row.target===undefined));
});
for(const [name,change] of [
  ['denied delete',f=>{f.panel.pageEntries[0].can_delete=false;}],
  ['replaced source',f=>{f.panel.pageEntries[0]={...f.panel.pageEntries[0]};}],
  ['changed epoch',f=>{f.panel.epoch++;}],
  ['changed session',f=>{f.panel.librarySession++;}],
  ['changed page',f=>{f.panel.pageScope={...f.panel.pageScope};}],
  ['original target',f=>{f.panel.pageEntries[0].is_original=true;}],
  ['rotation section',f=>{f.panel.rotation={active:true};}],
  ['Saved tab',f=>{f.panel.view='saved';}],
  ['lost original',f=>{f.panel.client.unresolved=true;}],
  ['removed opt-in',()=>{globalThis.location.search='';}],
  ['lost admin',f=>{f.panel.client.hass.user.is_admin=false;}],
])test('Diagnostic deletes reject '+name+' without dispatch',t=>{const f=fixture(t);change(f);f.ui.remove.click();assert.deepEqual(f.sent,[]);});
test('Diagnostic cannot dispatch purge or unchecked recoverable targets',async t=>{
  const f=fixture(t);f.ui.queue('purge');assert.deepEqual(f.sent,[]);f.ui.checks[1].checked=false;f.ui.remove.click();f.release();await f.panel.carouselMutations.task;assert.deepEqual(f.sent.map(row=>row.id),['0','2']);
});
