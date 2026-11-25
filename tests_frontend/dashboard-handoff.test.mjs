import test from 'node:test';
import assert from 'node:assert/strict';
import {DashboardHandoff,dashboardResourceForModule,dashboardResourceStatus,prepareDashboardCard,dashboardCardStub,observeDashboardContext,retireDashboardCard,openDashboardRoute,DASHBOARD_RESOURCE,DASHBOARD_ROUTE,DASHBOARD_RESOURCES_ROUTE} from '../custom_components/vestahome/frontend/dashboard-handoff.js';

function hass(boards=[{entry_id:'one',name:'One'}]){
  const calls=[],value={connection:{connected:true},user:{id:'admin-a',is_admin:true}};
  value.callWS=async command=>{calls.push(command);return {boards};};return {value,calls};
}

test('Dashboard resource uses the current public module directory so relative styles retire with a deployment',()=>{
  for(const revision of ['a'.repeat(24),'0123456789abcdef01234567']){
    const directory=`/vestahome-static/${revision}/`;
    const resource=dashboardResourceForModule('http://vestahome.invalid'+directory+'dashboard-handoff.js');
    assert.equal(resource,directory+'index.js');
    assert.equal(new URL('./styles.js','http://vestahome.invalid'+resource).pathname,directory+'styles.js');
  }
  for(const path of ['/vestahome-static/dashboard-handoff.js','/unrelated/'+ 'a'.repeat(24)+'/dashboard-handoff.js','/vestahome-static/not-a-revision/dashboard-handoff.js'])assert.equal(dashboardResourceForModule('http://vestahome.invalid'+path),'/vestahome-static/index.js');
  assert.equal(dashboardResourceForModule(import.meta.url),'/vestahome-static/index.js');
});

test('Dashboard setup reads registered modules, accepts cache versions and rejects unrelated or wrong-type resources',async()=>{
  for(const [resources,expected] of [
    [[{type:'module',url:DASHBOARD_RESOURCE}],'registered'],
    [[{type:'module',url:DASHBOARD_RESOURCE+'?v=example'}],'registered'],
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
    f.value.callWS=async()=>({boards:[{entry_id:'one'}]});assert.deepEqual(await dashboardCardStub(f.value),{});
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
    release({boards:[{entry_id:'one'},{entry_id:'two'}]});assert.deepEqual(await old,{});
  }
});
test('Dashboard navigation stays on the fixed HA settings route and preserves existing history state',()=>{
  const state={existing:'router'},calls=[],history={state,pushState:(...args)=>calls.push(args)},host={dispatchEvent:event=>calls.push(event)};
  assert.equal(openDashboardRoute(history,host),true);assert.deepEqual(calls[0],[state,'',DASHBOARD_ROUTE]);
  assert.equal(calls[1].type,'location-changed');assert.deepEqual(calls[1].detail,{replace:false});
  assert.equal(openDashboardRoute(null,host),false);
});
test('Authority retirement releases the native picker without waiting for an obsolete capability reply',async()=>{
  const f=hass();let release;f.value.callWS=()=>new Promise(resolve=>release=resolve);
  prepareDashboardCard(f.value,'one');const pending=dashboardCardStub(f.value);
  observeDashboardContext({...f.value,user:{id:'admin-a',is_admin:false}});
  assert.deepEqual(await pending,{});release({boards:[{entry_id:'one'}]});
});

class Node{
  constructor(){this.attrs={};this.children=[];this.style={};this.dataset={};this.disabled=false;}
  setAttribute(key,value){this.attrs[key]=value;}
  getAttribute(key){return this.attrs[key]??null;}
  addEventListener(){}
  append(...children){this.children.push(...children);}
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
  const w={isConnected:true,loading:false,session:{busy:false},entryId:'one',capabilities:{boards:[{entry_id:'one',name:'<private-looking HTML>'}]},hass:f.value,shadowRoot:root,getAttribute:()=> 'White'};
  return {...f,w,button,resourceCalls,owner:new DashboardHandoff(w)};
}

test('Guide silently admits registered setup, replaces instructions on errors and discards retired replies',async()=>{
  const saved=Object.getOwnPropertyDescriptor(globalThis,'document');globalThis.document={createElement:tag=>tag==='dialog'?new Dialog():new Node()};
  try{
    const f=workspace();f.owner.open();const dialog=f.owner.dialog;
    f.value.callWS=async()=>[{type:'module',url:DASHBOARD_RESOURCE}];
    await f.owner.checkResources();
    assert.equal(dialog.querySelector('[data-setup]').textContent,'');assert.equal(dialog.querySelector('[data-resource-details]').hidden,true);assert.equal(dialog.querySelector('[data-instructions]').hidden,false);
    f.value.callWS=async()=>[];await f.owner.checkResources();
    assert.equal(dialog.querySelector('[data-resource-details]').hidden,false);assert.equal(dialog.querySelector('[data-setup]').textContent,'Home Assistant Configuration Error');assert.equal(dialog.querySelector('[data-instructions]').hidden,true);
    f.value.callWS=async()=>{throw new Error('Synthetic private data');};await f.owner.checkResources();
    assert.equal(dialog.querySelector('[data-setup]').textContent,'Home Assistant Configuration Error');assert.equal(dialog.querySelector('[data-setup]').textContent.includes('private'),false);assert.equal(dialog.querySelector('[data-check]'),null);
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
    assert.match(dialog.innerHTML,/built-in Overview does not support this card/);assert.match(dialog.innerHTML,/>choose dashboard</);assert.match(dialog.innerHTML,/Add card → VestaHome board/);assert.match(dialog.innerHTML,/Save/);assert.equal(f.calls.length,0);assert.deepEqual(f.resourceCalls,[{type:'lovelace/resources'}]);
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

test('Navigation reentrancy can detach the workspace without erasing the selected-board handoff',async()=>{
  const saved=new Map(['document','history','window'].map(name=>[name,Object.getOwnPropertyDescriptor(globalThis,name)]));
  const f=workspace();globalThis.document={createElement:tag=>tag==='dialog'?new Dialog():new Node()};
  globalThis.history={state:{},pushState:()=>{}};globalThis.window={dispatchEvent:()=>{f.w.isConnected=false;f.owner.disconnect();}};
  try{f.owner.open();assert.equal(f.owner.continue(),true);assert.deepEqual(await dashboardCardStub(f.value),{entry_id:'one'});assert.deepEqual(f.calls,[{type:'vestahome/capabilities'}]);}
  finally{for(const [name,descriptor] of saved){if(descriptor)Object.defineProperty(globalThis,name,descriptor);else delete globalThis[name];}retireDashboardCard();}
});
