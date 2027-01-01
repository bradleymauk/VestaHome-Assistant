import test from 'node:test';
import assert from 'node:assert/strict';
import {DashboardHandoff,dashboardResourceStatus,prepareDashboardCard,dashboardCardStub,observeDashboardContext,retireDashboardCard,openDashboardRoute,DASHBOARD_RESOURCE,DASHBOARD_ROUTE,DASHBOARD_RESOURCES_ROUTE} from '../../custom_components/vestahome/frontend/dashboard-handoff.js';
import {VIRTUAL_NOTE_WORKSPACE_TARGET_ID,readCurrentNote} from '../../custom_components/vestahome/frontend/note-board-settings.js';

test('Note cards and the workspace join the same read without borrowing the original lookup',async()=>{
  const f=hass(),held=Promise.withResolvers();
  f.value.callWS=request=>{f.calls.push(request);return request.operation?Promise.resolve(null):held.promise;};
  const cardRead=readCurrentNote(f.value),workspaceRead=readCurrentNote(f.value);
  assert.equal(cardRead,workspaceRead);
  assert.equal(f.calls.length,1);
  await readCurrentNote(f.value,'synthetic-original');
  assert.equal(f.calls.length,2);
  held.resolve({revision:2});
  assert.deepEqual(await workspaceRead,{revision:2});
});

test('A Note card suggestion verifies the exact visible Note and discards a retired Current reply',async()=>{
  const f=hass(),calls=[];
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const reply={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,frame};
  f.value.callWS=async request=>{
    calls.push(request);
    if(request.type==='vestahome/capabilities')return {boards:[],logical_values:['Blank']};
    assert.deepEqual(request,{type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID});
    return reply;
  };
  try{
    assert.equal(prepareDashboardCard(f.value,VIRTUAL_NOTE_WORKSPACE_TARGET_ID),true);
    assert.deepEqual(await dashboardCardStub(f.value),{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID});
    reply.visible=false;
    assert.deepEqual(await dashboardCardStub(f.value),{});
    assert.equal(calls.length,4);
    let start,release;
    const started=new Promise(resolve=>{start=resolve;});
    f.value.callWS=request=>request.type==='vestahome/capabilities'
      ? Promise.resolve({boards:[],logical_values:['Blank']})
      : new Promise(resolve=>{release=resolve;start();});
    prepareDashboardCard(f.value,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    const pending=dashboardCardStub(f.value);
    await started;
    retireDashboardCard();
    assert.deepEqual(await pending,{});
    release({...reply,visible:true});
  }finally{retireDashboardCard();}
});

function hass(boards=[{entry_id:'one',name:'One',product:'Flagship'}]){
  const calls=[],value={connection:{connected:true},user:{id:'admin-a',is_admin:true}};
  value.callWS=async command=>{calls.push(command);return {boards};};return {value,calls};
}

test('Dashboard setup reads registered modules, accepts cache versions and rejects unrelated or wrong-type resources',async()=>{
  assert.equal(DASHBOARD_RESOURCE,'/vestahome-static/index.js');
  for(const [resources,expected] of [
    [[{type:'module',url:DASHBOARD_RESOURCE}],'registered'],
    [[{type:'module',url:DASHBOARD_RESOURCE+'?v=example'}],'registered'],
    [[{type:'module',url:'/vestahome-static/'+ 'a'.repeat(24)+'/index.js'}],'missing'],
    [[{type:'js',url:DASHBOARD_RESOURCE}],'missing'],
    [[{type:'module',url:'https://unrelated.invalid'+DASHBOARD_RESOURCE}],'missing'],
    [[{type:'module',url:DASHBOARD_RESOURCE+'.other'}],'missing'],
    [[],'missing'],[{},'unavailable'],[null,'unavailable']
  ]){
    const f=hass();f.value.callWS=async command=>{assert.deepEqual(command,{type:'lovelace/resources'});return resources;};
    assert.equal(await dashboardResourceStatus(f.value),expected);
  }
  const denied=hass();denied.value.callWS=async()=>{throw new Error('Synthetic private failure');};
  assert.equal(await dashboardResourceStatus(denied.value),'unavailable');
  for(const change of [{connection:null},{connection:{connected:false}},{user:{is_admin:false}}]){
    const f=hass();Object.assign(f.value,change);assert.equal(await dashboardResourceStatus(f.value),'unavailable');assert.deepEqual(f.calls,[]);
  }
});
test('Explicit selected-board intent uses the documented stub with fresh authorized capabilities only',async()=>{
  const f=hass();retireDashboardCard();assert.deepEqual(await dashboardCardStub(f.value),{});assert.equal(f.calls.length,0);
  assert.equal(prepareDashboardCard(f.value,'one','White'),true);
  assert.deepEqual(await dashboardCardStub(f.value),{entry_id:'one'});
  assert.deepEqual(await dashboardCardStub(f.value),{entry_id:'one'});
  assert.deepEqual(f.calls,[{type:'vestahome/capabilities'},{type:'vestahome/capabilities'}]);
  retireDashboardCard();assert.deepEqual(await dashboardCardStub(f.value),{});
});
test('Removed, hidden or denied targets clear the intent instead of carrying a stale board into the picker',async()=>{
  for(const mode of ['missing','denied']){
    const f=hass([]);prepareDashboardCard(f.value,'one');
    if(mode==='denied')f.value.callWS=async()=>{throw new Error('Synthetic private failure');};
    assert.deepEqual(await dashboardCardStub(f.value),{});
    f.value.callWS=async()=>({boards:[{entry_id:'one',product:'Flagship'}]});assert.deepEqual(await dashboardCardStub(f.value),{});
  }
});
test('Connection replacement, sign-out, user change and administrator loss retire the in-memory intent',async()=>{
  for(const change of [{connection:{connected:true}},{connection:{connected:false}},{user:{id:'other',is_admin:true}},{user:{id:'admin-a',is_admin:false}},{user:null}]){
    const f=hass();prepareDashboardCard(f.value,'one');observeDashboardContext({...f.value,...change});
    assert.deepEqual(await dashboardCardStub(f.value),{});
  }
  const f=hass();prepareDashboardCard(f.value,'one');assert.equal(prepareDashboardCard({...f.value,user:{id:'admin-a',is_admin:false}},'one'),false);assert.deepEqual(await dashboardCardStub(f.value),{});
});
test('Late authorization replies cannot resurrect a replaced, retired or authority-lost intent',async()=>{
  for(const mode of ['replace','retire','authority']){
    const f=hass();let release;f.value.callWS=()=>new Promise(resolve=>release=resolve);
    prepareDashboardCard(f.value,'one');const old=dashboardCardStub(f.value);
    if(mode==='replace')prepareDashboardCard(f.value,'two');else if(mode==='retire')retireDashboardCard();else observeDashboardContext({...f.value,user:{id:'other',is_admin:true}});
    release({boards:[{entry_id:'one',product:'Flagship'},{entry_id:'two',product:'Flagship'}]});assert.deepEqual(await old,{});
  }
});
test('Dashboard navigation opens a new same-origin tab and severs its opener',()=>{
  const f=dashboardTab(),context={user:'admin-a',entryId:'one',finish:'White'};
  assert.equal(openDashboardRoute(context,f.host),true);
  assert.deepEqual(f.calls,[['about:blank','_blank'],'https://ha.invalid'+DASHBOARD_ROUTE]);
  assert.equal(f.tab.opener,null);
  assert.equal(openDashboardRoute(context,{...f.host,open:()=>null}),false);
});

function dashboardTab(){
  const calls=[],data=new Map(),storage={setItem:(key,value)=>data.set(key,value),getItem:key=>data.get(key),removeItem:key=>data.delete(key)};
  const tab={opener:{},sessionStorage:storage,location:{replace:url=>calls.push(url)}};
  return {calls,data,tab,storage,host:{location:{href:'https://ha.invalid/vestahome'},open:(...args)=>{calls.push(args);return tab;}}};
}
function setTestGlobal(t,name,value){
  const previous=Object.getOwnPropertyDescriptor(globalThis,name);
  Object.defineProperty(globalThis,name,{configurable:true,writable:true,value});
  t.after(()=>{if(previous)Object.defineProperty(globalThis,name,previous);else delete globalThis[name];});
}
test('Authority retirement releases the native picker without waiting for an obsolete capability reply',async()=>{
  const f=hass();let release;f.value.callWS=()=>new Promise(resolve=>release=resolve);
  prepareDashboardCard(f.value,'one');const pending=dashboardCardStub(f.value);
  observeDashboardContext({...f.value,user:{id:'admin-a',is_admin:false}});
  assert.deepEqual(await pending,{});release({boards:[{entry_id:'one',product:'Flagship'}]});
});

class Node{
  constructor(){this.attrs={};this.children=[];this.style={};this.dataset={};this.disabled=false;}
  setAttribute(key,value){this.attrs[key]=value;}
  getAttribute(key){return this.attrs[key]??null;}
  addEventListener(){}
  append(...children){this.children.push(...children);}
  after(child){this.afterNode=child;}
  prepend(...children){this.children.unshift(...children);}
  remove(){this.removed=true;}
  focus(){this.focused=true;}
  closest(){return this.dialog;}
  querySelector(){return null;}
}
class Dialog extends Node{
  constructor(){super();this.nodes=new Map();for(const selector of ['h2','[data-board]','[data-resources]','[data-resource]','[data-close]','[data-continue]','[data-error]','[data-setup]','[data-resource-details]','[data-instructions]']){const node=new Node();node.dialog=this;this.nodes.set(selector,node);}}
  querySelector(selector){return this.nodes.get(selector)??null;}
  querySelectorAll(selector){return this.nodes.has(selector)?[this.nodes.get(selector)]:[];}
  showModal(){this.open=true;}
  close(){this.open=false;this.onclose?.();}
}
function workspace(){
  const f=hass(),button=new Node(),root=new Node();root.querySelector=()=>button;
  const resourceCalls=[],callWS=f.value.callWS;f.value.callWS=command=>{if(command.type==='lovelace/resources'){resourceCalls.push(command);return Promise.resolve([]);}return callWS(command);};
  const w={get editorSelectionPaused(){return this.loading||this.session.busy;},isConnected:true,loading:false,session:{busy:false},entryId:'one',capabilities:{boards:[{entry_id:'one',name:'<private-looking HTML>'}]},hass:f.value,shadowRoot:root,getAttribute:()=> 'White'};
  return {...f,w,button,resourceCalls,owner:new DashboardHandoff(w)};
}

test('Dashboard handoff admits a configured physical Note only while it stays selectable',async()=>{
  const f=workspace();
  const note={entry_id:'physical-note',name:'Desk Note',product:'Note'};
  f.w.entryId=note.entry_id;f.w.capabilities.boards=[note];
  assert.equal(f.owner.board,note);
  assert.equal(f.owner.available,true);
  prepareDashboardCard(f.value,note.entry_id);
  f.value.callWS=async()=>({boards:f.w.capabilities.boards});
  assert.deepEqual(await dashboardCardStub(f.value),{entry_id:note.entry_id});
  f.w.capabilities.boards=[];
  assert.equal(f.owner.available,false);
  assert.deepEqual(await dashboardCardStub(f.value),{});
  retireDashboardCard();
});

test('Guide silently admits registered setup, replaces instructions on errors and discards retired replies',async()=>{
  const saved=Object.getOwnPropertyDescriptor(globalThis,'document');globalThis.document={createElement:tag=>tag==='dialog'?new Dialog():new Node()};
  try{
    const f=workspace();f.owner.open();const dialog=f.owner.dialog;
    f.value.callWS=async()=>[{type:'module',url:DASHBOARD_RESOURCE}];
    await f.owner.checkResources();
    assert.equal(dialog.querySelector('[data-setup]').textContent,'');assert.equal(dialog.querySelector('[data-resource-details]').hidden,true);assert.equal(dialog.querySelector('[data-instructions]').hidden,false);
    f.value.callWS=async()=>[];await f.owner.checkResources();
    assert.equal(dialog.querySelector('[data-resource-details]').hidden,false);assert.equal(dialog.querySelector('[data-setup]').textContent,'The VestaHome dashboard resource is missing.');assert.equal(dialog.querySelector('[data-instructions]').hidden,true);
    f.value.callWS=async()=>{throw new Error('Synthetic private data');};await f.owner.checkResources();
    assert.equal(dialog.querySelector('[data-setup]').textContent,'Could not check Home Assistant dashboard resources.');
    assert.equal(dialog.querySelector('[data-resource-details]').hidden,true);
    assert.equal(f.owner.resourceRetry.hidden,false);
    let release;f.value.callWS=()=>new Promise(resolve=>release=resolve);const pending=f.owner.checkResources();
    f.value.user={id:'different',is_admin:true};f.owner.sync();release([{type:'module',url:DASHBOARD_RESOURCE}]);await pending;
    assert.equal(f.owner.continueButton.disabled,true);assert.notEqual(dialog.querySelector('[data-setup]').textContent,'Dashboard card is ready.');
    f.owner.disconnect();
  }finally{if(saved)Object.defineProperty(globalThis,'document',saved);else delete globalThis.document;retireDashboardCard();}
});

test('An in-memory card suggestion never hides or disables the dashboard action or causes placement reads',()=>{
  const f=workspace();
  try{
    prepareDashboardCard(f.value,'one','White');f.owner.sync();
    assert.equal(f.button.disabled,false);assert.notEqual(f.button.hidden,true);
    assert.equal(f.button.title,'Add to HA dashboard');assert.equal(f.calls.length,0);
    retireDashboardCard();f.owner.sync();assert.equal(f.button.disabled,false);
  }finally{retireDashboardCard();}
});
test('A visible Note uses the selected session for dashboard handoff',()=>{
  const f=workspace();
  f.w.entryId=VIRTUAL_NOTE_WORKSPACE_TARGET_ID;
  f.w.notePlayground={active:true,canBrowse:true,snapshot:{visible:true,
    profile:{appearance:'White',area_id:'office'}}};
  f.owner.sync();
  assert.equal(f.owner.board.entry_id,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.equal(f.owner.board.appearance,'White');
  assert.equal(f.owner.board.area_id,'office');
  assert.equal(f.button.disabled,false);
  f.w.notePlayground.snapshot={visible:false};
  f.owner.sync();
  assert.equal(f.button.disabled,true);
});
test('Workspace action is unavailable to a missing board, offline/non-admin user or in-flight publication',()=>{
  for(const mode of ['board','offline','user','busy','loading','detached']){
    const f=workspace();if(mode==='board')f.w.entryId='missing';if(mode==='offline')f.value.connection.connected=false;if(mode==='user')f.value.user.is_admin=false;if(mode==='busy')f.w.session.busy=true;if(mode==='loading')f.w.loading=true;if(mode==='detached')f.w.isConnected=false;
    f.owner.sync();assert.equal(f.button.disabled,true);assert.equal(f.owner.open(),undefined);
    assert.ok(f.button.attrs['aria-description']);assert.ok(f.button.title.startsWith('Add to HA dashboard'));assert.ok(f.button.title.includes(f.button.attrs['aria-description']));
    if(mode==='user')assert.match(f.button.attrs['aria-description'],/administrator/);
  }
});
test('Guided dialog uses the selected board as text and explicit native setup/save instructions, without content or persistence writes',async()=>{
  const saved=Object.getOwnPropertyDescriptor(globalThis,'document');globalThis.document={createElement:tag=>tag==='dialog'?new Dialog():new Node()};
  try{
    const f=workspace(),draft={content:'Synthetic draft'},state={current:'Synthetic current'};f.w.draft=draft;f.w.session.state=state;
    f.owner.open();const dialog=f.owner.dialog;assert.equal(dialog.open,true);assert.equal(dialog.attrs['aria-labelledby'],'dashboard-handoff-title');
    assert.equal(dialog.querySelector('[data-board]').children[0].children[1].children[0].textContent,'<private-looking HTML>');assert.equal(dialog.innerHTML.includes('<private-looking HTML>'),false);
    assert.equal(dialog.querySelector('[data-resource]').value,DASHBOARD_RESOURCE);assert.equal(dialog.querySelector('[data-resources]').href,DASHBOARD_RESOURCES_ROUTE);
    assert.match(dialog.innerHTML,/built-in Overview does not support this card/);assert.match(dialog.innerHTML,/>Open dashboards</);assert.match(dialog.innerHTML,/Add card → VestaHome board/);assert.match(dialog.innerHTML,/Save/);assert.equal(f.calls.length,0);assert.deepEqual(f.resourceCalls,[{type:'lovelace/resources'}]);
    assert.doesNotMatch(dialog.innerHTML,/save any Playground draft/i);
    f.w.entryId='other';f.owner.sync();assert.equal(f.owner.continueButton.disabled,true);assert.match(f.owner.error.textContent,/changed/);
    f.owner.disconnect();assert.equal(dialog.removed,true);assert.equal(f.w.draft,draft);assert.equal(f.w.session.state,state);assert.equal(f.calls.length,0);
  }finally{if(saved)Object.defineProperty(globalThis,'document',saved);else delete globalThis.document;retireDashboardCard();}
});
test('An open guide pauses for same-context busy/loading without a false or sticky context-change error',()=>{
  const saved=Object.getOwnPropertyDescriptor(globalThis,'document');globalThis.document={createElement:tag=>tag==='dialog'?new Dialog():new Node()};
  try{
    const f=workspace();f.owner.open();
    for(const property of ['busy','loading']){
      const target=property==='busy'?f.w.session:f.w;
      target[property]=true;f.owner.sync();
      assert.equal(f.owner.continueButton.disabled,true);assert.equal(f.owner.error.textContent,'');assert.equal(f.owner.continue(),false);
      target[property]=false;f.owner.sync();
      assert.equal(f.owner.continueButton.disabled,false);assert.equal(f.owner.error.textContent,'');
    }
    assert.equal(f.calls.length,0);f.owner.disconnect();
  }finally{if(saved)Object.defineProperty(globalThis,'document',saved);else delete globalThis.document;retireDashboardCard();}
});

test('An open guide permanently rejects target/context/authority loss even after the original context returns',()=>{
  const saved=Object.getOwnPropertyDescriptor(globalThis,'document');globalThis.document={createElement:tag=>tag==='dialog'?new Dialog():new Node()};
  try{
    for(const mode of ['entry','connection','offline','user','authority','board']){
      const f=workspace(),original={entryId:f.w.entryId,connection:f.value.connection,user:f.value.user,boards:f.w.capabilities.boards};f.owner.open();
      if(mode==='entry')f.w.entryId='other';
      if(mode==='connection')f.value.connection={connected:true};
      if(mode==='offline')f.value.connection.connected=false;
      if(mode==='user')f.value.user={id:'other',is_admin:true};
      if(mode==='authority')f.value.user={id:'admin-a',is_admin:false};
      if(mode==='board')f.w.capabilities.boards=[];
      f.owner.sync();assert.equal(f.owner.continueButton.disabled,true);assert.match(f.owner.error.textContent,/changed/);
      f.w.entryId=original.entryId;f.value.connection=original.connection;f.value.connection.connected=true;f.value.user=original.user;f.w.capabilities.boards=original.boards;
      f.owner.sync();assert.equal(f.owner.continueButton.disabled,true);assert.match(f.owner.error.textContent,/changed/);assert.equal(f.owner.continue(),false);assert.equal(f.calls.length,0);
      f.owner.disconnect();f.owner.open();assert.equal(f.owner.continueButton.disabled,false);assert.equal(f.owner.error.textContent,'');f.owner.disconnect();
    }
  }finally{if(saved)Object.defineProperty(globalThis,'document',saved);else delete globalThis.document;retireDashboardCard();}
});

test('Open dashboards preserves the Playground draft and the destination reauthorizes the selected board',async t=>{
  const f=workspace(),destination=dashboardTab(),draft={content:'Synthetic draft'};f.w.draft=draft;
  setTestGlobal(t,'document',{createElement:tag=>tag==='dialog'?new Dialog():new Node()});
  setTestGlobal(t,'window',destination.host);
  try{
    f.owner.open();assert.equal(f.owner.continue(),true);assert.equal(f.owner.dialog,null);
    assert.equal(f.w.draft,draft);assert.equal(f.w.isConnected,true);assert.equal(f.calls.length,0);
    setTestGlobal(t,'sessionStorage',destination.storage);
    assert.deepEqual(await dashboardCardStub(f.value),{entry_id:'one'});
    assert.deepEqual(f.calls,[{type:'vestahome/capabilities'}]);assert.equal(destination.data.size,0);
  }finally{retireDashboardCard();}
});

test('A destination discards expired or different-user suggestions without making a capabilities request',async t=>{
  const f=hass(),destination=dashboardTab();setTestGlobal(t,'sessionStorage',destination.storage);
  for(const mode of ['expired','user']){
    assert.equal(openDashboardRoute({user:mode==='user'?'other':'admin-a',entryId:'one',finish:'Black'},destination.host),true);
    if(mode==='expired'){const [key]=destination.data.keys();destination.data.set(key,JSON.stringify({user:'admin-a',entryId:'one',finish:'Black',expires:Date.now()-1}));}
    assert.deepEqual(await dashboardCardStub(f.value),{});assert.equal(destination.data.size,0);assert.equal(f.calls.length,0);
  }
});
