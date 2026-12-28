import test from 'node:test';
import assert from 'node:assert/strict';
import {timing} from './workflow-timing-fixture.mjs';
import {recordTabLoadFixture} from './record-tab-load-fixture.mjs';
import {withRecordDom} from './record-test-dom.mjs';
import {beginLibraryTiming,beginLibraryReadTiming,beginLibraryReadyTiming,beginLibraryPageRetry,beginSavedMoveTiming,captureSavedMoveCounts,libraryPaintTiming,libraryTurnTiming,measureLibraryWork} from '../../custom_components/vestahome/frontend/library-timing.js';

for(const product of [null,'Note'])test(`${product??'Flagship'} visible Rotation windows report readiness separately from peer refresh`,t=>withRecordDom(async document=>{
  const trace=timing(t,true,false);
  const f=await recordTabLoadFixture(document,{product,saved:true,count:2});
  await f.admit();
  await f.view.selectSection('rotations');
  assert.equal(f.view.payloads.size,2);
  assert.equal(await f.view.refreshVisibleCatalog(),true);
  await f.view.windowTask;
  const summaries=trace.rows().map(row=>[row.operation,row.product,row.kind,row.outcome]);
  assert.deepEqual(summaries,[['preview',product??'Flagship','rotations','ready'],
    ['peerRefresh',product??'Flagship','rotations','ready']]);
}));

function fixture(t,search){
  const saved=new Map(['location','performance','requestAnimationFrame'].map(key=>[key,Object.getOwnPropertyDescriptor(globalThis,key)])),debug=console.debug,logs=[],frames=[];let ticks=0;
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search}});
  Object.defineProperty(globalThis,'performance',{configurable:true,value:{now(){return ++ticks*10;}}});
  Object.defineProperty(globalThis,'requestAnimationFrame',{configurable:true,value:callback=>frames.push(callback)});
  console.debug=(...args)=>logs.push(args);
  t.after(()=>{console.debug=debug;for(const [key,value] of saved){if(value)Object.defineProperty(globalThis,key,value);else delete globalThis[key];}});
  return {logs,frames,ticks:()=>ticks};
}

test('Control attribution is opt-in, closed and observes failures without changing their result',t=>{
  const f=fixture(t,'');assert.equal(measureLibraryWork('rotation-target-preview',()=>42),42);assert.equal(f.ticks(),0);
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:'?vestahome_timing=1'}});
  const failure=new Error('synthetic');assert.throws(()=>measureLibraryWork('rotation-target-preview',()=>{throw failure;}),error=>error===failure);
  for(const stage of ['rotation-controls','rotation-browser-controls','rotation-footer','move-diagnostic','board-preview-paint','rotation-row-state','rotation-row-build','rotation-row-reconcile','rotation-row-focus'])measureLibraryWork(stage,()=>true);
  measureLibraryWork('private label',()=>true);assert.equal(f.logs.length,10);assert.ok(f.logs.every(row=>row.length===3));
});
test('Library stage timing is disabled by default without reading a clock or scheduling paint',t=>{
  const value=fixture(t,'');beginLibraryTiming('prepare')();libraryPaintTiming();
  assert.equal(value.ticks(),0);assert.deepEqual(value.logs,[]);assert.deepEqual(value.frames,[]);
});
test('Explicit timing emits one closed stage and numeric duration, never arbitrary labels',t=>{
  const value=fixture(t,'?vestahome_timing=1'),finish=beginLibraryTiming('execute-receipt');finish();finish();beginLibraryTiming('PRIVATE content')();
  assert.deepEqual(value.logs,[['VestaHome Library timing','execute-receipt','10.0']]);assert.equal(value.ticks(),2);
  console.debug=()=>{throw Error('synthetic logging failure');};assert.doesNotThrow(beginLibraryTiming('prepare'));
});
test('Paint timing observes two frames without blocking the operation',t=>{
  const value=fixture(t,'?vestahome_timing=1');libraryPaintTiming();assert.equal(value.logs.length,0);
  value.frames.shift()();assert.equal(value.logs.length,0);value.frames.shift()();
  assert.equal(value.logs[0][1],'paint-ready');
});

test('Stale page retry diagnostics are opt-in and omit free-form failure codes',t=>{
  const f=fixture(t,'');beginLibraryPageRetry('saved','page')('stale_page');
  assert.deepEqual(f.logs,[]);assert.equal(f.ticks(),0);
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:'?vestahome_timing=1'}});
  beginLibraryPageRetry('saved','page')(null);
  beginLibraryPageRetry('deleted','navigation')('connected_unauthorized');
  beginLibraryPageRetry('saved','manual')('private details');
  beginLibraryPageRetry('private view','page')(null);
  assert.deepEqual(f.logs.map(row=>row.slice(1)),[
    ['saved','page','verified','10.0'],
    ['deleted','navigation','authority-changed','10.0'],
    ['saved','manual','failed','10.0']
  ]);
});

test('Execute wire, decode and verification timings remain opt-in, closed and one-shot',t=>{
  const f=fixture(t,'');
  for(const stage of ['execute-wire','response-decode','receipt-verify'])beginLibraryTiming(stage)();
  assert.equal(f.ticks(),0);assert.deepEqual(f.logs,[]);
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:'?vestahome_timing=1'}});
  for(const stage of ['execute-wire','response-decode','receipt-verify']){const finish=beginLibraryTiming(stage);finish();finish();}
  assert.deepEqual(f.logs.map(row=>row[1]),['execute-wire','response-decode','receipt-verify']);
  assert.ok(f.logs.every(row=>row.length===3&&row[2]==='10.0'));
});

test('Bulk move timing distinguishes verified receipts, settlement and visible paint',t=>{
  const f=fixture(t,'?vestahome_timing=1'),original=console.info;
  console.info=(...args)=>f.logs.push(args);
  t.after(()=>{console.info=original;});
  const move=beginSavedMoveTiming('boards',2,'Note');
  move.receipt(true);move.receipt(false);move.finish(true,()=>true);move.finish(false,()=>false);
  assert.equal(f.logs.length,0);
  f.frames.shift()();f.frames.shift()();
  assert.deepEqual(JSON.parse(f.logs[0][1]),{v:1,client:'HA',side:'writer',product:'Note',withDelta:1,kind:'boards',requested:2,verified:2,outcome:'settled',
    firstReceiptMs:10,lastReceiptMs:20,settledMs:30,countPaintMs:40});
  const incomplete=beginSavedMoveTiming('rotations',70,'Flagship');
  incomplete.receipt();incomplete.finish(false,()=>false);
  assert.deepEqual(JSON.parse(f.logs[1][1]),{v:1,client:'HA',side:'writer',product:'Flagship',withDelta:0,kind:'rotations',requested:70,verified:1,outcome:'incomplete',
    firstReceiptMs:10,lastReceiptMs:10,settledMs:20,countPaintMs:null});
});

for(const kind of ['boards','rotations'])test(`Bulk ${kind} timing requires every touched numeric label in view`,()=>{
  const buttons=['a','b','dest'].map((id,index)=>{
    const button={dataset:{[kind==='boards'?'categoryId':'deletedRotationCategory']:id}};
    button.children=[{}, {isConnected:true,textContent:'3',parentElement:button,
      getBoundingClientRect:()=>({x:index*10,y:0,width:10,height:10,right:index*10+10,bottom:10})}];
    return button;
  });
  let clipped=false;
  const root={querySelectorAll:()=>buttons,getRootNode:()=>({
    elementFromPoint:x=>({closest:()=>clipped?null:buttons[Math.floor(x/10)]}),
  })};
  const ready=captureSavedMoveCounts(root,kind,[{category_id:'a'},{category_id:'b'}],'dest');
  assert.equal(ready(),false);
  buttons[2].children[1].textContent='5';
  assert.equal(ready(),false);
  for(const button of buttons.slice(0,2))button.children[1].textContent='2';
  assert.equal(ready(),true);
  clipped=true;
  assert.equal(ready(),false);
});

test('Bulk summaries reach the integration without browser console timing opt-in',async t=>{
  const f=fixture(t,''),reports=[];
  const move=beginSavedMoveTiming('boards',70,'Flagship',summary=>reports.push(summary));
  for(let index=0;index<70;index++)move.receipt();
  move.finish(true,()=>true);
  f.frames.shift()();f.frames.shift()();
  await Promise.resolve();
  assert.equal(reports.length,1);
  assert.equal(reports[0].verified,70);
  assert.equal(reports[0].outcome,'settled');
  assert.ok(reports[0].countPaintMs>reports[0].settledMs);
  assert.deepEqual(f.logs,[]);
});

test('Event-loop timing is opt-in and never waits for its measurement callback',t=>{
  const value=fixture(t,''),callbacks=[],original=setTimeout;
  globalThis.setTimeout=callback=>callbacks.push(callback);t.after(()=>{globalThis.setTimeout=original;});
  libraryTurnTiming();assert.equal(callbacks.length,0);assert.equal(value.ticks(),0);
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:'?vestahome_timing=1'}});
  libraryTurnTiming();assert.equal(value.logs.length,0);assert.equal(callbacks.length,1);
  callbacks[0]();assert.deepEqual(value.logs,[['VestaHome Library timing','event-loop','10.0']]);
});

test('Read profiling emits fixed operation families only and stays inert without explicit opt-in',t=>{
  const f=fixture(t,'');beginLibraryReadTiming('rotation_items')();assert.equal(f.ticks(),0);
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:'?vestahome_timing=1'}});
  for(const op of ['page_items','page_categories','rotation_categories','rotation_items','get_boards','deleted_originals'])beginLibraryReadTiming(op)();
  beginLibraryReadTiming('PRIVATE record')();beginLibraryReadTiming('__proto__')();
  assert.deepEqual(f.logs.map(row=>row[1]),['items-wire','categories-wire','rotation-categories-wire','rotation-items-wire','board-details-wire','originals-wire']);assert.equal(f.logs.length,6);
});

test('Usable-ready measures through two frames and suppresses a retired page',t=>{
  const f=fixture(t,'?vestahome_timing=1'),finish=beginLibraryReadyTiming();finish(()=>true);assert.equal(f.logs.length,0);
  f.frames.shift()();assert.equal(f.logs.length,0);f.frames.shift()();assert.equal(f.logs[0][1],'usable-ready');
  beginLibraryReadyTiming()(()=>false);f.frames.shift()();f.frames.shift()();assert.equal(f.logs.length,1);
});

test('Usable-ready is entirely inert in ordinary browsing',t=>{
  const f=fixture(t,'');beginLibraryReadyTiming()(()=>{assert.fail('Default diagnostics must not examine the page');});assert.equal(f.ticks(),0);assert.deepEqual(f.frames,[]);assert.deepEqual(f.logs,[]);
});
