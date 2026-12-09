import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryMoveBenchmark,moveBenchmarkEnabled} from '../../custom_components/vestahome/frontend/library-move-benchmark.js';
import {CarouselMutations} from '../../custom_components/vestahome/frontend/carousel-mutations.js';
import {RotationBrowser} from '../../custom_components/vestahome/frontend/rotation-browser.js';
import {RotationCategories} from '../../custom_components/vestahome/frontend/rotation-categories.js';
import {recordNode} from './record-test-dom.mjs';

function fixture(t,search='?vestahome_timing=1&vestahome_move_benchmark=1'){
  const previous=Object.getOwnPropertyDescriptor(globalThis,'location'),doc=globalThis.document,debug=console.debug;
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search}});
  globalThis.document={createElement:recordNode};console.debug=()=>{};
  t.after(()=>{globalThis.document=doc;console.debug=debug;if(previous)Object.defineProperty(globalThis,'location',previous);else delete globalThis.location;});
  let release;const held=new Promise(resolve=>{release=resolve;}),sent=[];
  const panel={library:Object.assign(recordNode(),{open:true}),client:{hass:{user:{is_admin:true}}},view:'boards',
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

function rotationFixture(t){
  const f=fixture(t),p=f.panel;
  const rows=Array.from({length:4},(_,i)=>({id:'rotation-'+i,name:'Reviewed rotation '+i,revision:'1',category_id:'source',can_edit:true,definition:{entries:[]}}));
  p.workspace={isConnected:true};p.getCarouselMutations=()=>p.carouselMutations;
  p.admitsCarouselGesture=()=>!p.client.unresolved&&p.library.open&&p.workspace.isConnected;
  const e=p.rotation={owner:p,active:true,rotationsNav:{open:true},showDeleted:false,scope:'rotations-source',epoch:2,
    navigation:{loaded:true,collection:'collection',policyRevision:'1',generation:'1',selected:'source',items:rows,categories:p.categoryPage.entries},
    run:async action=>action(()=>{})};
  e.browser=Object.assign(Object.create(RotationBrowser.prototype),{editor:e,records:new Map(rows.map(row=>[row.id,row])),
    verified:{collection:'collection',policyRevision:'1',generation:'1'}});
  e.categories=Object.assign(Object.create(RotationCategories.prototype),{editor:e,
    async moveCurrent(drag,category){f.sent.push({id:drag.id,command:'rotation_move',category:category.id});await new Promise(resolve=>{f.release=resolve;});return !p.client.unresolved;}});
  f.ui.sync();return {...f,editor:e,rows};
}

test('Reviewed rotation burst uses the real category-move and carousel queue admission',async t=>{
  const f=rotationFixture(t);f.ui.destination.value='target';
  // The synthetic boundary holds each mutation; it does not implement admission.
  let release;const held=new Promise(resolve=>{release=resolve;});
  f.editor.categories.moveCurrent=async(drag,category)=>{f.sent.push({id:drag.id,command:'rotation_move',category:category.id});await held;return true;};
  await f.ui.queue();assert.equal(f.sent.length,1);assert.equal(f.panel.carouselMutations.pending.length,2);
  assert.equal(f.ui.status.textContent,'Accepted 3 of 3 reviewed rotation moves; queue depth at admission: 3.');
  assert.equal(f.ui.remove.hidden,true);release();await f.panel.carouselMutations.task;
  assert.deepEqual(f.sent.map(row=>row.id),['rotation-0','rotation-1','rotation-2']);
});

for(const [name,change] of [
  ['changed rotation epoch',f=>f.editor.epoch++],
  ['changed rotation category',f=>{f.editor.scope='other';f.editor.navigation.selected='other';}],
  ['replaced record',f=>f.editor.browser.records.set(f.rows[0].id,{...f.rows[0]})],
  ['revoked permission',f=>{f.rows[0].can_edit=false;}],
  ['retired authority',f=>{f.editor.navigation.policyRevision='2';}],
  ['Deleted rotations',f=>{f.editor.showDeleted=true;}],
  ['collapsed rotations',f=>{f.editor.rotationsNav.open=false;}],
])test('Rotation diagnostic rejects '+name,async t=>{
  const f=rotationFixture(t);f.ui.destination.value='target';change(f);await f.ui.queue();assert.deepEqual(f.sent,[]);
});

test('Rotation diagnostic cannot delete, purge or continue past an unresolved original',async t=>{
  const f=rotationFixture(t);f.ui.destination.value='target';await f.ui.queue('delete');await f.ui.queue('purge');assert.deepEqual(f.sent,[]);
  let release;const held=new Promise(resolve=>{release=resolve;});
  f.editor.categories.moveCurrent=async drag=>{f.sent.push(drag.id);await held;return false;};
  await f.ui.queue();f.panel.client.unresolved=true;release();await f.panel.carouselMutations.task;
  assert.deepEqual(f.sent,['rotation-0']);assert.equal(f.panel.carouselMutations.pending.length,0);
});
