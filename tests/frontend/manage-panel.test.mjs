import test from 'node:test';
import assert from 'node:assert/strict';
import {ManagePanel,installManageCollection} from '../../custom_components/vestahome/frontend/manage-panel.js';
import {HistoryPanel} from '../../custom_components/vestahome/frontend/history-panel.js';
import {SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {observationConnection} from './rotation-refresh-fixture.mjs';

for(const Panel of [HistoryPanel,SchedulePanel])test(Panel.name+' updates the shared recovery footer once per control change',()=>{
  const manager=Object.create(ManagePanel.prototype),refresh={disabled:false};
  let updates=0;
  const panel={
    manager,client:{},workspace:{},dialog:{querySelectorAll:()=>[]},edit:{open:false},
    q:selector=>selector==='[data-refresh]'?refresh:{children:[]},
    syncConnected(){},syncCancelSelection(){},
    readRetry:{sync:()=>manager.syncRefresh()},
  };
  manager.active=Panel===HistoryPanel?'history':'scheduled';
  manager[manager.active]=panel;
  manager.refreshAction={};
  manager.refreshMenu={sync(){updates++;}};
  for(const disabled of [true,false]){
    refresh.disabled=disabled;
    updates=0;
    Panel.prototype.controls.call(panel);
    assert.equal(updates,1);
    assert.equal(manager.refreshAction.disabled,disabled);
  }
});

test('Both managed panels keep their original footer outside the rounded collection without replacing nodes or handlers',()=>{
  const previous=globalThis.document;
  const node=tag=>({tag,children:[],matches(selector){return selector.split(',').includes(this.tag);},append(child){if(child.parent){child.parent.children.splice(child.parent.children.indexOf(child),1);}child.parent=this;this.children.push(child);},insertBefore(child,target){child.parent=this;this.children.splice(this.children.indexOf(target),0,child);}});
  globalThis.document={createElement:node};
  try{
    for(const tag of ['scheduled','history']){
      const dialog=node(tag),title=node('.dialog-titlebar'),rows=node('rows'),footer=node('footer'),feedback=node('status'),button=node('button');let clicks=0;
      button.onclick=()=>clicks++;footer.append(feedback);footer.append(button);dialog.append(title);dialog.append(rows);dialog.append(footer);
      const collection=installManageCollection(dialog,footer);
      assert.equal(collection.className,'manage-collection');assert.deepEqual(dialog.children,[title,collection,footer]);
      assert.deepEqual(collection.children,[rows]);assert.deepEqual(footer.children,[feedback,button]);button.onclick();assert.equal(clicks,1);
    }
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});

function fixture(){
  const manager=Object.create(ManagePanel.prototype),events=[],tabs=['scheduled','history'].map(name=>({dataset:{manageTab:name},setAttribute(key,value){this[key]=value;}}));
  manager.heading={textContent:''};
  manager.dialog={open:false,querySelectorAll:()=>tabs,querySelector:()=>tabs[0],showModal(){this.open=true;events.push('window');},close(){this.open=false;}};
  for(const name of ['scheduled','history'])manager[name]={working:false,dialog:{open:false,close(){this.open=false;events.push('close '+name);}},q:()=>({click:()=>events.push('dismiss '+name)}),async open(...args){this.dialog.open=true;events.push({name,args});}};
  return {manager,events,tabs};
}

for(const product of ['Flagship','Note'])test(product+' owns one editor across History and Schedule, including teardown',async()=>{
  const {manager,events,tabs}=fixture(),trigger=manager.button={};
  const note=product==='Note',load=()=>true;
  manager.workspace={isConnected:true,_hass:{connection:{}},notePlayground:{active:note,canBrowse:true,loadCaptured:()=>load}};
  manager.scheduled.client={};
  await manager.open();
  const editor=manager.history.editor;
  assert.equal(editor.trigger,trigger);
  assert.equal(editor.product,product);
  assert.equal(editor.load,note?load:undefined);
  assert.equal(manager.scheduled.noteMode,note?trigger:null);
  assert.equal(manager.scheduled.noteScheduleScope,note?'virtual-boards':null);
  assert.equal(tabs[0].hidden,undefined);
  await manager.open('scheduled');
  assert.equal(manager.history.editor,editor);
  assert.equal(manager.historyWatch,null);
  assert.deepEqual(events,['window',{name:'history',args:[true]},'close history',{name:'scheduled',args:[false,true]}]);
  manager.retire();
  assert.equal(manager.history.editor,null);
  assert.equal(manager.scheduled.noteMode,null);
  assert.equal(manager.scheduled.noteScheduleScope,null);
});

test('Note original review opens Schedule while physical Note keeps its own target',async()=>{
  const {manager}=fixture();manager.button={};
  manager.workspace={isConnected:true,_hass:{connection:{}},notePlayground:{active:true,canBrowse:true,loadCaptured:()=>()=>true}};
  manager.scheduled.client={pendingNoteSchedule:{}};
  await manager.open();
  assert.equal(manager.active,'scheduled');
  assert.equal(manager.scheduled.noteScheduleScope,'virtual-boards');
  manager.retire();
  manager.workspace.notePlayground.physicalTarget={entry_id:'desk-note'};
  await manager.open('scheduled');
  assert.equal(manager.scheduled.noteScheduleScope,'physical-target');
  assert.equal(manager.scheduled.physicalNoteScheduleEntry,'desk-note');
});

for(const note of [true,false])test('History delayed open rechecks authority and draft before capturing '+(note?'Note':'Flagship'),async()=>{
  for (const change of ['user','draft','retire']){
    const {manager}=fixture(),held=Promise.withResolvers();
    manager.history.workDrain=held.promise;
    manager.workspace={draft:{},isConnected:true,_hass:{connection:{},user:{id:'first'}},notePlayground:{active:note,canBrowse:true,loadCaptured:()=>assert.fail('stale capture')}};
    manager.scheduled.client={};
    const opening=manager.open();
    if(change==='user')manager.workspace._hass.user={id:'second'};
    else if(change==='draft')manager.workspace.draft={};
    else manager.closeEditor();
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
test('Combined manager opens exactly one existing owner and switches tabs without a new window',async()=>{
  const {manager,events,tabs}=fixture();await manager.open('history');assert.deepEqual(events,['window',{name:'history',args:[true]}]);assert.equal(tabs[1]['aria-selected'],'true');assert.equal(tabs[0].tabIndex,-1);assert(tabs.every(tab=>!tab.disabled));
  assert.equal(manager.heading.textContent,`${UI_LABELS.HomeAssistantApplicationName} History`);
  events.length=0;await manager.open('history');assert.deepEqual(events,[]);await manager.open('scheduled');assert.deepEqual(events,['close history',{name:'scheduled',args:[false,true]}]);assert.equal(tabs[0]['aria-selected'],'true');assert.equal(manager.history.dialog.open,false);assert.equal(manager.scheduled.dialog.open,true);
  assert.equal(manager.heading.textContent,`${UI_LABELS.HomeAssistantApplicationName} Schedule`);
});
test('An admitted owner operation blocks tab changes; X delegates existing close ownership',async()=>{
  const {manager,events}=fixture();manager.history.working=true;await manager.open('scheduled');assert.deepEqual(events,[]);assert.equal(manager.dialog.open,false);
  manager.history.working=false;await manager.open('history');events.length=0;manager.dismiss();assert.deepEqual(events,['dismiss history']);
  manager.history.dialog.open=false;manager.dismiss();assert.equal(manager.dialog.open,false);
});

test('Loading a managed tab keeps native focus and opacity while guarding another tab activation',async()=>{
  const {manager,tabs,events}=fixture();let release;
  manager.history.open=async()=>{manager.history.working=true;manager.history.dialog.open=true;await new Promise(resolve=>release=resolve);manager.history.working=false;};
  const pending=manager.open('history');await Promise.resolve();await Promise.resolve();
  assert(tabs.every(tab=>!tab.disabled&&tab['aria-disabled']==='true'));
  await manager.open('scheduled');assert.equal(manager.active,'history');assert.equal(manager.scheduled.dialog.open,false);
  release();await pending;assert(tabs.every(tab=>tab['aria-disabled']==='false'));assert.deepEqual(events,['window']);
});
test('Failed opening releases tab controls without making a different owner active',async()=>{
  const {manager,tabs}=fixture();manager.history.open=async()=>{throw new Error('synthetic open');};await assert.rejects(manager.open('history'),/synthetic open/);assert(tabs.every(tab=>!tab.disabled));assert.equal(manager.scheduled.dialog.open,false);
});

test('A new manager waits for admitted work to drain and only the latest requested tab can open',async()=>{
  const {manager,events}=fixture();let release;manager.history.working=true;manager.history.workDrain=new Promise(resolve=>release=()=>{manager.history.working=false;resolve();});
  const old=manager.open('history'),latest=manager.open('scheduled');await Promise.resolve();assert.equal(manager.dialog.open,false);assert.equal(events.length,0);release();await Promise.all([old,latest]);assert.equal(manager.active,'scheduled');assert.deepEqual(events,['window',{name:'scheduled',args:[false,true]}]);
});
test('Connection retirement while a manager awaits old drainage cannot reopen an obsolete workspace',async()=>{
  const {manager,events}=fixture();let release;manager.workspace={isConnected:true,_hass:{connection:{}}};manager.history.workDrain=new Promise(resolve=>release=resolve);const pending=manager.open('history');manager.workspace._hass.connection={};release();await pending;assert.equal(manager.dialog.open,false);assert.deepEqual(events,[]);
});

test('Escape from a managed non-modal child delegates dismissal, respecting earlier consumers and composition',async()=>{
  const {manager,events}=fixture();await manager.open('history');events.length=0;let prevented=0,stopped=0;
  const event={key:'Escape',preventDefault(){prevented++;},stopPropagation(){stopped++;}};
  assert.equal(manager.cancelKey(event),true);assert.deepEqual(events,['dismiss history']);assert.equal(prevented,1);assert.equal(stopped,1);
  for(const extra of [{defaultPrevented:true},{isComposing:true},{key:'Enter'}])assert.equal(manager.cancelKey({...event,...extra}),false);
  assert.equal(events.length,1);
  manager.history.confirm={open:true,querySelector:()=>({click:()=>events.push('cancel confirmation')})};manager.dismiss();assert.equal(events.at(-1),'cancel confirmation');
  manager.history.confirm.open=false;manager.history.edit={open:true,querySelector:()=>({click:()=>events.push('cancel editor')})};manager.dismiss();assert.equal(events.at(-1),'cancel editor');
});
