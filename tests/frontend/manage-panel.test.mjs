import test from 'node:test';
import assert from 'node:assert/strict';
import {SelectedBoardSession} from '../../custom_components/vestahome/frontend/session.js';
import {VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {ManagePanel,installManageCollection} from '../../custom_components/vestahome/frontend/manage-panel.js';
import {HistoryPanel} from '../../custom_components/vestahome/frontend/history-panel.js';
import './library-session.mjs';
import {scheduleRecovery,ScheduleClient,SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {historyRenderFixture} from './history-render-fixture.mjs';
import {scheduleRenderFixture} from './schedule-render-fixture.mjs';
import {withRecordDom} from './record-test-dom.mjs';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {observationConnection} from './rotation-refresh-fixture.mjs';

for(const [name,render] of [['history',historyRenderFixture],['scheduled',scheduleRenderFixture]]){
  test(name+' updates the shared recovery footer once per control change',()=>withRecordDom(document=>{
    const {panel,cleanup}=render(document,1);
    try{
      const {manager}=panel,refresh=panel.q('[data-refresh]');
      assert.equal(manager.active,name);
      let updates=0;
      manager.refreshMenu={sync(){updates++;}};
      for(const [busy,disabled] of [[true,false],[false,true],[false,false]]){
        panel.working=busy;
        refresh.disabled=disabled;
        updates=0;
        panel.controls();
        assert.equal(updates,1);
        assert.equal(manager.refreshAction.disabled,busy||disabled);
        assert.equal(refresh.hidden,true);
      }
    }finally{cleanup();}
  }));
}

test('Manage retains footer handlers outside its collection',()=>withRecordDom(document=>{
  const dialog=document.createElement('dialog'),rows=document.createElement('div');
  const footer=document.createElement('footer'),feedback=document.createElement('p'),button=document.createElement('button');
  let clicks=0;button.onclick=()=>clicks++;footer.append(feedback,button);dialog.append(rows,footer);
  const collection=installManageCollection(dialog,footer);
  assert.equal(collection.className,'manage-collection');assert.deepEqual(dialog.children,[collection,footer]);
  assert.deepEqual(collection.children,[rows]);assert.deepEqual(footer.children,[feedback,button]);button.click();assert.equal(clicks,1);
}));

function fixture(){
  const manager=Object.create(ManagePanel.prototype),events=[],tabs=['scheduled','history'].map(name=>({dataset:{manageTab:name},setAttribute(key,value){this[key]=value;}}));
  manager.workspace=selectedWorkspace(false,{connection:{}});
  manager.heading={textContent:''};
  manager.dialog={open:false,querySelectorAll:()=>tabs,querySelector:()=>tabs[0],showModal(){this.open=true;events.push('window');},close(){this.open=false;}};
  for(const name of ['scheduled','history'])manager[name]={
    working:false,epoch:0,focusInitial(){},closeFocus(){return null;},
    dialog:{open:false,show(){this.open=true;},close(){this.open=false;events.push('close '+name);}},
    async refresh(){assert.ok(this.dialog.open);events.push('refresh '+name);},
  };
  return {manager,events,tabs};
}

function selectedWorkspace(note,hass,physical=false){
  const target={entry_id:note?(physical?'desk-note':VIRTUAL_NOTE_WORKSPACE_TARGET_ID):'flagship',product:note?'Note':'Flagship',virtual:!physical};
  const workspace={isConnected:true,_hass:{...hass,user:{is_admin:true,...hass.user}},draft:{},entryId:target.entry_id,values:new Set(),
    notePlayground:{canBrowse:true},session:{entryId:target.entry_id}};
  workspace.selectedBoard=new SelectedBoardSession(workspace);
  workspace.selectedBoard.bound=target;
  return workspace;
}

for(const product of ['Flagship','Note'])test(product+' owns one editor across History and Schedule, including teardown',async()=>{
  const {manager,events,tabs}=fixture(),trigger=manager.button={};
  const note=product==='Note';
  manager.workspace=selectedWorkspace(note,{connection:{}});
  manager.scheduled.client={};
  await manager.open();
  const editor=manager.history.editor;
  assert.equal(editor.trigger,trigger);
  assert.equal(editor.product,product);
  assert.equal(editor.draft,manager.workspace.draft);
  assert.equal(editor.values,manager.workspace.values);
  assert.equal(editor.current(),true);
  assert.equal(manager.scheduled.scheduleScope,editor.scheduleScope);
  assert.equal(editor.scheduleScope.journal,note?'virtual-board':'installation');
  assert.equal(tabs[0].hidden,undefined);
  await manager.open('scheduled');
  assert.equal(manager.history.editor,editor);
  manager.workspace.draft={};
  assert.equal(editor.current(),false);
  assert.equal(manager.historyWatch,null);
  assert.deepEqual(events,['window','refresh history','close history','refresh scheduled']);
  manager.retire();
  assert.equal(manager.history.editor,null);
  assert.equal(manager.scheduled.scheduleScope,null);
});

for(const product of ['Note','Flagship'])for(const physical of [true,false]){
  test(product+' '+(physical?'physical':'virtual')+' Manage follows the effective Schedule ledger after restart without dispatch',async()=>{
    const note=product==='Note',journal=note&&!physical?'virtual-board':'installation';
    const id='00000000-0000-4000-8000-000000000011';
    for(const ledger of ['none','note','native','connected']){
      const {manager}=fixture(),held=Promise.withResolvers();
      const hass={connection:{},user:{id:'manage-'+product+'-'+physical+'-'+ledger,is_admin:true},
        callWS:()=>assert.fail('Manage dispatched a change')};
      manager.workspace=selectedWorkspace(note,hass,physical);
      const writer=new ScheduleClient(()=>hass,new Set());
      const client=manager.scheduled.client=new ScheduleClient(()=>hass,new Set());
      client.connected=ledger==='connected';
      manager.scheduled.workDrain=held.promise;
      const opening=manager.open();
      const [store,record]={
        none:[],note:[writer.noteOriginals,{request_id:id,revision:4}],
        native:[writer.localOriginals,{request_id:id,store_id:id,op:'create',fingerprint:'a'.repeat(64)}],
        connected:[writer.writer.originals,{connected:true,collection:id,store_id:id,operation:id}],
      }[ledger];
      if(store)store.retain(store.key,record);
      held.resolve();await opening;
      const pending=ledger!=='none';
      assert.equal(manager.active,pending?'scheduled':'history',ledger);
      const scope=manager.scheduled.scheduleScope;
      assert.ok(Object.isFrozen(scope));
      assert.equal(scope.journal,journal);
      assert.equal(scope.entry,manager.workspace.entryId);
      manager.retire();await manager.open('history');assert.equal(manager.active,'history');
      assert.deepEqual(scheduleRecovery(client)?.original??null,pending?record:null);
      manager.retire();
      if(store)store.forget(store.key,store.pending);
    }
  });
}

for(const note of [true,false])test('History delayed open rechecks authority and draft before capturing '+(note?'Note':'Flagship'),async()=>{
  for (const change of ['user','draft','target','owner','retire']){
    const {manager}=fixture(),held=Promise.withResolvers();
    manager.history.workDrain=held.promise;
    manager.workspace=selectedWorkspace(note,{connection:{},user:{id:'first'}});
    manager.scheduled.client={};
    const opening=manager.open();
    if(change==='user')manager.workspace._hass.user={id:'second'};
    else if(change==='draft')manager.workspace.draft={};
    else if(change==='target')manager.workspace.selectedBoard.generation++;
    else if(change==='owner')manager.workspace.selectedBoard=new SelectedBoardSession(manager.workspace);
    else manager.retire();
    held.resolve();await opening;
    assert.equal(manager.dialog.open,false);
    assert.equal(manager.history.editor??null,null);
  }
});

test('History reads on observation while visible and drops its subscription on close',async()=>{
  const {manager}=fixture(),connection=observationConnection();let reads=0;
  manager.workspace={isConnected:true,hass:{connection},capabilities:{observation_version:1}};
  manager.dialog.open=true;manager.active='history';manager.history.scope={};manager.history.observe=()=>reads++;
  manager.watchHistory();const watch=manager.historyWatch;manager.watchHistory();assert.equal(manager.historyWatch,watch);
  await connection.signal('history');await watch.drain();assert.equal(reads,1);
  await connection.signal('note_history');await watch.drain();assert.equal(reads,2);
  manager.active='scheduled';await connection.signal('note_history');await watch.drain();assert.equal(reads,2);
  manager.active='history';manager.workspace.isConnected=false;await connection.signal('history');await watch.drain();assert.equal(reads,2);
  manager.stopHistoryWatch();assert.equal(manager.historyWatch,null);
});
for(const panel of [HistoryPanel,SchedulePanel])test(panel.name+' refresh cannot open a retired tab or dispatch work',async()=>{
  const owner=Object.assign(Object.create(panel.prototype),{dialog:{open:false},run:()=>assert.fail('closed tab dispatched')});
  assert.equal(owner.open,undefined);await owner.refresh();assert.equal(owner.dialog.open,false);
});
test('Only a visible recovery action supersedes focus on the active tab',()=>{
  const {manager,tabs}=fixture();
  manager.active='scheduled';manager.refreshAction={hidden:true};
  assert.equal(manager.refreshFocus(),tabs[0]);
  manager.refreshAction.hidden=false;
  assert.equal(manager.refreshFocus(),manager.refreshAction);
});

test('Combined manager opens exactly one existing owner and switches tabs without a new window',async()=>{
  const {manager,events,tabs}=fixture();await manager.open('history');assert.deepEqual(events,['window','refresh history']);assert.equal(tabs[1]['aria-selected'],'true');assert.equal(tabs[0].tabIndex,-1);assert(tabs.every(tab=>!tab.disabled));
  assert.equal(manager.heading.textContent,`${UI_LABELS.HomeAssistantApplicationName} History`);
  events.length=0;await manager.open('history');assert.deepEqual(events,[]);await manager.open('scheduled');assert.deepEqual(events,['close history','refresh scheduled']);assert.equal(tabs[0]['aria-selected'],'true');assert.equal(manager.history.dialog.open,false);assert.equal(manager.scheduled.dialog.open,true);
  assert.equal(manager.heading.textContent,`${UI_LABELS.HomeAssistantApplicationName} Schedule`);
});
test('An admitted operation blocks tab changes and the manager returns focus once on close',async()=>{
  const {manager,events}=fixture();manager.history.working=true;await manager.open('scheduled');assert.deepEqual(events,[]);assert.equal(manager.dialog.open,false);
  manager.workspace={isConnected:true};manager.button={focus:()=>events.push('focus opener')};
  manager.history.working=false;await manager.open('history');events.length=0;
  manager.dismiss();assert.equal(manager.dialog.open,false);
  assert.equal(manager.history.dialog.open,false);assert.equal(manager.history.editor,null);
  manager.finishClose();
  assert.deepEqual(events,['close history','focus opener']);
});

test('Loading a managed tab keeps native focus and opacity while guarding another tab activation',async()=>{
  const {manager,tabs,events}=fixture();let release;
  manager.history.refresh=async()=>{manager.history.working=true;await new Promise(resolve=>release=resolve);manager.history.working=false;};
  const pending=manager.open('history');await Promise.resolve();await Promise.resolve();
  assert(tabs.every(tab=>!tab.disabled&&tab['aria-disabled']==='true'));
  await manager.open('scheduled');assert.equal(manager.active,'history');assert.equal(manager.scheduled.dialog.open,false);
  release();await pending;assert(tabs.every(tab=>tab['aria-disabled']==='false'));assert.deepEqual(events,['window']);
});
test('Failed opening releases tab controls without making a different owner active',async()=>{
  const {manager,tabs}=fixture();manager.history.refresh=async()=>{throw new Error('synthetic open');};await assert.rejects(manager.open('history'),/synthetic open/);assert(tabs.every(tab=>!tab.disabled));assert.equal(manager.scheduled.dialog.open,false);
});

test('A new manager waits for admitted work to drain and only the latest requested tab can open',async()=>{
  const {manager,events}=fixture();let release;manager.history.working=true;manager.history.workDrain=new Promise(resolve=>release=()=>{manager.history.working=false;resolve();});
  const old=manager.open('history'),latest=manager.open('scheduled');await Promise.resolve();assert.equal(manager.dialog.open,false);assert.equal(events.length,0);release();await Promise.all([old,latest]);assert.equal(manager.active,'scheduled');assert.deepEqual(events,['window','refresh scheduled']);
});
test('Connection retirement while a manager awaits old drainage cannot reopen an obsolete workspace',async()=>{
  const {manager,events}=fixture();let release;manager.workspace={isConnected:true,_hass:{connection:{}}};manager.history.workDrain=new Promise(resolve=>release=resolve);const pending=manager.open('history');manager.workspace._hass.connection={};release();await pending;assert.equal(manager.dialog.open,false);assert.deepEqual(events,[]);
});

test('Escape from a managed non-modal child delegates dismissal, respecting earlier consumers and composition',async()=>{
  const {manager,events}=fixture();await manager.open('history');events.length=0;let prevented=0,stopped=0;
  const event={key:'Escape',preventDefault(){prevented++;},stopPropagation(){stopped++;}};
  assert.equal(manager.cancelKey(event),true);assert.equal(manager.dialog.open,false);assert.equal(prevented,1);assert.equal(stopped,1);
  for(const extra of [{defaultPrevented:true},{isComposing:true},{key:'Enter'}])assert.equal(manager.cancelKey({...event,...extra}),false);
  assert.deepEqual(events,['close history']);
});

test('Escape unwinds Schedule confirmation, edit, then Manage one press at a time',async()=>{
  const {manager,events}=fixture();await manager.open('scheduled');events.length=0;
  const event={key:'Escape',preventDefault(){},stopPropagation(){}};
  for(const name of ['confirm','edit']){
    const inner=manager.scheduled[name]={open:true,querySelector:selector=>{assert.equal(selector,'[data-cancel]');return {click(){inner.open=false;events.push(name);}};}};
  }
  manager.cancelKey(event);manager.cancelKey({...event,repeat:true});assert.deepEqual(events,['confirm']);assert(manager.dialog.open);
  manager.cancelKey(event);assert.deepEqual(events,['confirm','edit']);assert(manager.dialog.open);
  manager.cancelKey(event);assert.equal(manager.dialog.open,false);
});
