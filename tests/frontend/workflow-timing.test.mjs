import {captureScheduleScope} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {noteBoardIdentity} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {beginWorkflowTiming} from '../../custom_components/vestahome/frontend/workflow-timing.js';
import {WorkspaceErrorOverlay} from '../../custom_components/vestahome/frontend/workspace-error.js';
import {historyRenderFixture} from './history-render-fixture.mjs';
import {scheduleRenderFixture} from './schedule-render-fixture.mjs';
import {withRecordDom} from './record-test-dom.mjs';
import {timing} from './workflow-timing-fixture.mjs';

test('Workflow timing is off by default and adds no clock dependency',t=>{
  const clock=timing(t,false);
  let reads=0;performance.now=()=>++reads;
  beginWorkflowTiming('schedule')('ready');
  assert.equal(reads,0);assert.deepEqual(clock.rows(),[]);
});

test('Only the closed workflow dimensions are logged once and timing faults remain local',t=>{
  const clock=timing(t),finish=beginWorkflowTiming('preview','Note','boards');
  clock.advance(12.34);finish('ready');finish('failed');
  beginWorkflowTiming('secret')('ready');beginWorkflowTiming('history','secret')('ready');
  beginWorkflowTiming('preview','Note','secret')('ready');beginWorkflowTiming('schedule')('secret');
  beginWorkflowTiming('startup')('ready','secret','current');
  beginWorkflowTiming('startup')('ready','all','transport');
  beginWorkflowTiming('reconnect')('ready','Note','private');
  beginWorkflowTiming('reconnect')('ready','all','current');
  assert.deepEqual(clock.rows(),[{v:1,client:'HA',operation:'preview',kind:'boards',product:'Note',outcome:'ready',elapsedMs:12.3}]);
  const fail=()=>{throw Error('synthetic failure');};
  console.info=fail;assert.doesNotThrow(()=>beginWorkflowTiming('reconnect')('ready','all','transport'));
  const held=beginWorkflowTiming('schedule');performance.now=fail;
  assert.doesNotThrow(()=>held('ready'));assert.doesNotThrow(()=>beginWorkflowTiming('startup')('ready'));
});

for(const product of ['Flagship','Note'])test(product+' workspace startup and loss include waiting for editor readiness',t=>{
  const clock=timing(t),connection=new EventTarget(),note={active:product==='Note',pending:true,ready:true};
  const session={ready:false,product},host={isConnected:true,_hass:{connection},session,loading:true,notePlayground:note};
  const overlay=new WorkspaceErrorOverlay(host);overlay.sync=()=>{};
  const sync=()=>overlay.syncWorkspace(sync);
  sync();clock.advance(20);host.loading=false;sync();
  assert.deepEqual(clock.rows(),[]);
  const failed=()=>{session.ready=true;session.state={read_success:false,stale:true};note.pending=false;note.currentReadFailed=true;note.snapshot={visible:true};sync();};
  const verified=()=>{session.state={read_success:true,stale:false};note.currentReadFailed=false;sync();sync();};
  failed();assert.deepEqual(clock.rows(),[]);
  clock.advance(10);verified();
  session.ready=false;note.pending=true;
  connection.dispatchEvent(new Event('disconnected'));clock.advance(45);
  connection.dispatchEvent(new Event('disconnected'));clock.advance(12);
  connection.dispatchEvent(new Event('ready'));assert.equal(clock.rows().length,2);
  failed();assert.equal(clock.rows().length,2);
  clock.advance(5);verified();
  assert.deepEqual(clock.rows(),[
    {v:1,client:'HA',operation:'startup',product,milestone:'current',outcome:'ready',elapsedMs:30},
    {v:1,client:'HA',operation:'reconnect',product:'all',milestone:'transport',outcome:'ready',elapsedMs:57},
    {v:1,client:'HA',operation:'reconnect',product,milestone:'current',outcome:'ready',elapsedMs:62},
  ]);
  connection.dispatchEvent(new Event('disconnected'));overlay.retireWorkflow('superseded');
  assert.equal(clock.rows().at(-1).outcome,'superseded');
  overlay.stopObserving();
});

test('A hidden roster and failed setup never count as verified Current',t=>{
  const clock=timing(t),host={isConnected:true,loading:true,session:{ready:false},
    capabilities:{has_hidden_boards:true,boards:[]}};
  const overlay=new WorkspaceErrorOverlay(host);
  overlay.observeWorkflow(false,false);
  host.loading=false;
  overlay.observeWorkflow(false,false);
  overlay.observeWorkflow(true,false);
  host.workspaceFailure='setup_error';
  overlay.observeWorkflow(false,false);
  assert.deepEqual(clock.rows().map(row=>[row.milestone,row.outcome]),[
    ['workspace','ready'],['workspace','failed'],
  ]);
});

test('Foreground list adoption measures one read, excluding background observation and stale History',t=>withRecordDom(async document=>{
  const clock=timing(t);
  const history=historyRenderFixture(document,1);
  try{
    const {panel}=history;
    panel.editor={product:'Note'};
    panel.readHistoryPage=async()=>{clock.advance(18);return {...history.page,revision:'3'};};
    await panel.refresh();await panel.observe();await panel.refresh(false,{background:true});
    panel.readHistoryPage=async()=>history.page;
    await panel.refresh();
  }finally{history.cleanup();}
  const schedule=scheduleRenderFixture(document,1);
  try{
    const {panel}=schedule;
    panel.client.list=async()=>{clock.advance(22);return schedule.page;};
    await panel.refresh();await panel.observe();await panel.refresh({background:true});
    panel.client.list=async()=>{panel.dialog.open=false;return schedule.page;};
    await panel.refresh();
  }finally{schedule.cleanup();}
  assert.deepEqual(clock.rows(),[
    {v:1,client:'HA',operation:'history',product:'all',outcome:'ready',elapsedMs:18},
    {v:1,client:'HA',operation:'history',product:'all',outcome:'superseded',elapsedMs:0},
    {v:1,client:'HA',operation:'schedule',product:'all',outcome:'ready',elapsedMs:22},
    {v:1,client:'HA',operation:'schedule',product:'all',outcome:'cancelled',elapsedMs:0},
  ]);
}));

test('Virtual Note emits a single Schedule duration after both scopes are adopted',t=>withRecordDom(async document=>{
  const clock=timing(t),schedule=scheduleRenderFixture(document,1);
  try{
    const {panel}=schedule,reads=[];
    panel.scheduleScope=captureScheduleScope(noteBoardIdentity());
    panel.workspace.notePlayground={available:true};
    panel.client.list=async({includeVirtual})=>{
      reads.push(includeVirtual);
      assert.deepEqual(clock.rows(),[]);
      clock.advance(22);
      return {state:'ready',entries:[]};
    };
    await panel.refresh();
    assert.deepEqual(reads,[true]);
    assert.deepEqual(clock.rows(),[{v:1,client:'HA',operation:'schedule',product:'all',outcome:'ready',elapsedMs:22}]);
  }finally{schedule.cleanup();}
}));
