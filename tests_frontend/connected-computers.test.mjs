import test from 'node:test';
import assert from 'node:assert/strict';
import {ConnectedComputers,connectedComputerState,connectedComputerReview} from '../custom_components/vestahome/frontend/connected-computers.js';
import {ComputerPanel} from '../custom_components/vestahome/frontend/computer-panel.js';
import {CONNECTED_COMPUTER_TEXT as T} from '../custom_components/vestahome/frontend/connected-computer-text.js';



const group='11111111-1111-4111-8111-111111111111',other='22222222-2222-4222-8222-222222222222';
const state=()=>({revision:'5',auto_approve:false,restore_pending:false,computers:[{client:'desktop',label:'desktop',approved:true,group,role:'User'},{client:'laptop',label:'laptop',approved:true,group:other,role:'Owner'}]});
const review=(kind='link')=>({revision:5,kind,source:'desktop',target:kind==='link'||kind==='replace'?'laptop':'desktop',source_group:group,target_group:kind==='link'||kind==='replace'?other:group,role:'User',shares_private_access:['link','replace'].includes(kind),revokes_source:['replace','revoke'].includes(kind)});
const receipt=value=>({actor:'a'.repeat(64),fingerprint:'b'.repeat(64),revision:6,group:value.target_group,role:value.role,kind:value.kind,review:value});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};
class Element{
  constructor(tag='div'){this.tagName=tag;this.children=[];this.dataset={};this.attributes={};this.className='';this.textContent='';this.handlers={};this.style={setProperty(name,value){this[name]=value;}};}
  append(...nodes){for(const node of nodes){node.parentElement=this;this.children.push(node);}}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(name,value){this.attributes[name]=value;}
  getAttribute(name){return this.attributes[name]??null;}
  addEventListener(name,action){this.handlers[name]=action;}
  querySelectorAll(selector){const tags=selector.split(',');return this.children.flatMap(node=>[...(tags.includes(node.tagName)?[node]:[]),...node.querySelectorAll(selector)]);}
  querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
  focus(){this.focused=true;}
  remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(node=>node!==this);}
}
function fixture(handler=async()=>state()){
  const calls=[],hass={connection:{connected:true},callWS:async command=>{const request=JSON.parse(command.payload);calls.push(request);return {payload:JSON.stringify({version:2,result:await handler(request)})};}};
  const panel={workspace:{hass},busy:false,gateway:{active:()=>true,busy:false}};
  const manager=new ConnectedComputers(panel);manager.state=connectedComputerState(state());manager.feedback=new Element('p');manager.lock=()=>{};manager.draw=()=>{};
  return {manager,panel,calls,hass};
}

test('Standing consent requires confirmation and rejects a changed state before confirmation',async()=>{
  const {manager,panel,calls}=fixture();let apply;
  panel.confirm=(title,body,confirm)=>{assert.equal(title,T.autoEnable);assert.equal(body,T.autoWarning);apply=confirm;};
  manager.reviewAuto(true);assert.deepEqual(calls,[]);assert.equal(typeof apply,'function');
  manager.state=connectedComputerState({...state(),revision:'6'});await apply();assert.deepEqual(calls,[]);
});
test('Lost standing consent reply retains its original and lookup never repeats enabling',async()=>{
  const result={actor:'a'.repeat(64),revision:6,enabled:true};
  const {manager,calls}=fixture(async request=>{if(request.op==='computer_auto')throw Error('lost');if(request.op==='computer_auto_original')return result;return {...state(),revision:'6',auto_approve:true};});
  await manager.commitAuto(true,'5');const operation=manager.pending.operation;
  await manager.commitAuto(true,'5');assert.equal(manager.feedback.textContent,T.uncertain);
  await manager.checkOriginal();assert.equal(manager.pending,null);assert.equal(manager.state.auto_approve,true);
  assert.deepEqual(calls.map(row=>row.op),['computer_auto','computer_auto_original','computer_status']);assert.equal(calls[1].operation,operation);
});
test('Standing consent remains blocked for absent or mismatched originals and replaced connections',async()=>{
  let result=null;const {manager,calls,hass}=fixture(async request=>{if(request.op==='computer_auto')throw Error('lost');return result;});
  await manager.commitAuto(true,'5');await manager.checkOriginal();assert.ok(manager.pending);
  result={actor:'b'.repeat(64),revision:6,enabled:false};await manager.checkOriginal();assert.ok(manager.pending);
  const count=calls.length;hass.connection={connected:true};await manager.checkOriginal();assert.equal(calls.length,count);assert.equal(manager.feedback.textContent,T.session);
});
test('Restored access and existing consent cannot submit another approval change',async()=>{
  const {manager,calls}=fixture();manager.state=connectedComputerState({...state(),restore_pending:true});await manager.commitAuto(true,'5');
  manager.state=connectedComputerState({...state(),auto_approve:true});await manager.commitAuto(true,'5');assert.deepEqual(calls,[]);
});
test('Connected computer metadata rejects unknown roles, duplicate clients, group disagreement and extra identities',()=>{
  assert.equal(connectedComputerState(state()).computers[0].role,'User');
  for(const change of [{role:'SuperAdmin'},{client:'desktop'},{token:'never-admitted'}]){const value=state();value.computers[1]={...value.computers[1],...change};assert.throws(()=>connectedComputerState(value));}
  const value=state();value.computers[1].group=group;assert.throws(()=>connectedComputerState(value));
  for(const auto_approve of [null,undefined,'true',1])assert.throws(()=>connectedComputerState({...state(),auto_approve}));
  for(const revision of ['01','-1','9223372036854775807'])assert.throws(()=>connectedComputerState({...state(),revision}));
});
test('Management review binds the displayed operation and refuses unsafe revisions or mismatched access flags',()=>{
  const proposal=review();assert.ok(Object.isFrozen(connectedComputerReview(proposal,proposal)));
  for(const change of [{source:'other'},{role:'Admin'},{shares_private_access:false},{revision:9007199254740992}])assert.throws(()=>connectedComputerReview({...proposal,...change},proposal));
});
test('Link review asks the server for the lower role and never commits before confirmation',async()=>{
  const {manager,calls}=fixture(async()=>review());let displayed;manager.confirm=(proposal,snapshot)=>{displayed={proposal,snapshot};};
  await manager.review('link','desktop','laptop');
  assert.deepEqual(calls,[{version:2,op:'computer_review',kind:'link',source:'desktop',target:'laptop'}]);
  assert.equal(displayed.proposal.role,'User');assert.equal(displayed.snapshot.revision,'5');
});
test('A review from an older policy revision cannot open confirmation',async()=>{
  const {manager}=fixture(async()=>({...review(),revision:4}));manager.confirm=()=>assert.fail('stale confirmation');
  await manager.review('link','desktop','laptop');assert.equal(manager.feedback.textContent,T.error);
});
test('Lost commit reply retains the original UUID; lookup never sends a second commit',async()=>{
  const proposal=review(),{manager,calls}=fixture(async request=>{if(request.op==='computer_commit')throw Error('synthetic lost reply');if(request.op==='computer_original')return receipt(proposal);return {...state(),revision:'6'};});
  await manager.commit(proposal);const operation=manager.pending.operation;assert.equal(manager.feedback.textContent,T.uncertain);
  await manager.checkOriginal();assert.equal(manager.pending,null);assert.equal(manager.feedback.textContent,T.saved);
  assert.deepEqual(calls.map(call=>call.op),['computer_commit','computer_original','computer_status']);assert.equal(calls[1].operation,operation);
});
test('An absent original keeps mutation blocked and does not resend',async()=>{
  const {manager,calls}=fixture(async request=>{if(request.op==='computer_commit')throw Error('lost');return null;});
  await manager.commit(review());await manager.checkOriginal();await manager.commit(review());
  assert.ok(manager.pending);assert.equal(manager.feedback.textContent,T.originalMissing);assert.equal(calls.length,2);
});
test('A mismatched original cannot clear the pending operation',async()=>{
  const {manager}=fixture(async request=>{if(request.op==='computer_commit')throw Error('lost');return receipt({...review(),role:'Admin'});});
  await manager.commit(review());await manager.checkOriginal();assert.ok(manager.pending);assert.equal(manager.feedback.textContent,T.uncertain);
});
test('Closing or replacing the exact connection rejects a late review and preserves uncertain work',async()=>{
  const wait=deferred(),{manager,panel,hass,calls}=fixture(()=>wait.promise);manager.confirm=()=>assert.fail('closed review');
  const task=manager.review('link','desktop','laptop');manager.close();wait.resolve(review());await task;assert.equal(manager.busy,false);
  manager.pending={operation:group,review:review(),hass,connection:hass.connection};hass.connection={connected:true};panel.workspace.hass=hass;
  await manager.checkOriginal();assert.equal(manager.feedback.textContent,T.session);assert.equal(calls.length,1);
});
test('A confirmed result followed by failed refresh disables old metadata without pretending the write is unknown',async()=>{
  const {manager}=fixture(async request=>{if(request.op==='computer_commit')return receipt(review());throw Error('refresh failed');});
  await manager.commit(review());assert.equal(manager.pending,null);assert.equal(manager.state,null);assert.equal(manager.feedback.textContent,T.error);
});
test('Restore release checks the displayed state again after confirmation',async()=>{
  const {manager,panel,calls}=fixture();manager.state=connectedComputerState({...state(),restore_pending:true});let confirm;
  panel.confirm=(_title,_text,apply)=>{confirm=apply;};await manager.releaseRestore();manager.state=connectedComputerState({...state(),revision:'6',restore_pending:true});await confirm();assert.deepEqual(calls,[]);
});
test('A restore hold can be explicitly reviewed before resolving an older pending change',async()=>{
  const {manager,panel}=fixture();manager.state=connectedComputerState({...state(),restore_pending:true});manager.pending={operation:group,review:review()};let offered=false;
  panel.confirm=()=>{offered=true;};await manager.releaseRestore();assert.equal(offered,true);assert.ok(manager.pending);
});
test('Rows expose roles and reviewed management actions without old execution switches; empty target is a field error',()=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const {manager,calls}=fixture();const row=manager.row(manager.state.computers[0]);assert.equal(row.querySelectorAll('input').length,0);
    assert.deepEqual(row.querySelectorAll('button').map(node=>node.textContent),[T.changeRole,T.revoke,T.link,T.replace]);
    const role=row.querySelector('select'),change=row.querySelectorAll('button').find(node=>node.textContent===T.changeRole);assert.equal(change.disabled,true);role.value='Owner';role.onchange();assert.equal(change.disabled,false);role.value='User';role.onchange();assert.equal(change.disabled,true);
    assert.ok(row.querySelectorAll('button').filter(node=>[T.link,T.replace].includes(node.textContent)).every(node=>node.disabled));
    row.querySelectorAll('button').find(node=>node.textContent===T.link).onclick();const target=row.querySelectorAll('select')[1];assert.equal(target.getAttribute('aria-invalid'),'true');assert.equal(target.parentElement.dataset.invalid,'true');assert.deepEqual(calls,[]);
    target.value='laptop';target.onchange();assert.ok(row.querySelectorAll('button').filter(node=>[T.link,T.replace].includes(node.textContent)).every(node=>!node.disabled));
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});
test('The normal Computers entry selects v2 metadata and refuses a downgrade to old switches',async()=>{
  const panel=Object.create(ComputerPanel.prototype),error=new Element(),adopted=[];let result={version:2,result:state()};
  Object.assign(panel,{epoch:0,busy:false,workspace:{hass:{callWS:async()=>result}},gateway:{active:()=>true},roles:{busy:false,adopt:value=>adopted.push(value),draw(){}},q:()=>error,lock(){},page(){},draw:()=>assert.fail('legacy draw')});
  await panel.run();assert.equal(panel.loadFailed,false);assert.equal(adopted.length,1);
  result={revision:'1',auto_approve:false,restore_pending:false,ready:true,computers:[]};await panel.run();assert.equal(panel.roles.state,null);assert.ok(error.textContent);assert.equal(adopted.length,1);
});

test('Grouped overview shares one role per group and opens details without sending management commands',()=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const {manager,calls}=fixture(),parent=new Element();manager.host=new Element();parent.append(manager.host);
    manager.draw=()=>ConnectedComputers.prototype.draw.call(manager);
    manager.state=connectedComputerState({...state(),computers:[state().computers[0],{client:'linked',approved:false,group,role:'User'},state().computers[1]]});manager.draw();
    const groups=manager.host.children.filter(node=>node.className==='connected-group');assert.equal(groups.length,2);
    const guideIndex=manager.host.children.findIndex(node=>node.className==='connected-role-guide');
    assert.equal(manager.host.children[guideIndex-1].tagName.toLowerCase(),'hr');
    assert.equal(manager.host.children[guideIndex-1].className,'connected-overview-divider');
    assert.ok(guideIndex>manager.host.children.indexOf(groups.at(-1)));
    assert.equal(groups[0].children[0].children[0].children[1].textContent,T.userUnavailable);assert.equal(groups[0].children[0].children[1].textContent,'User');
    assert.equal(groups[0].children[0].children[1].title,T.roleHelp.User);
    assert.equal(manager.host.querySelectorAll('select').length,0);
    manager.host.querySelectorAll('button').find(node=>node.getAttribute('aria-label')==='details — desktop').onclick();
    assert.equal(manager.selected,'desktop');assert.equal(manager.host.querySelector('h3').textContent,'desktop');assert.equal(manager.host.querySelector('h3').focused,true);
    assert.ok(manager.host.querySelectorAll('summary').some(node=>node.textContent===T.technical));assert.equal(manager.host.querySelectorAll('select').length,2);
    manager.host.querySelectorAll('button').find(node=>node.getAttribute('aria-label')==='Back to VestaHome Users').onclick();
    assert.equal(manager.selected,null);assert.equal(manager.host.querySelectorAll('select').length,0);assert.deepEqual(calls,[]);
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});

test('Friendly computer name is displayed while enrollment identity stays under technical details',()=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const {manager}=fixture(),parent=new Element();manager.host=new Element();parent.append(manager.host);
    const client='5bfff83c1e75436890317ccfb606a657';
    manager.state=connectedComputerState({...state(),computers:[{client,approved:true,group,role:'User',label:'Office PC'}]});
    manager.draw=()=>ConnectedComputers.prototype.draw.call(manager);manager.draw();
    const card=manager.host.children.find(node=>node.className==='connected-group');
    assert.equal(card.querySelector('strong').textContent,'Office PC');
    const action=card.querySelector('button');assert.equal(action.getAttribute('aria-label'),'details — Office PC');action.onclick();
    assert.equal(manager.selected,client);assert.equal(manager.host.querySelector('h3').textContent,'Office PC');
    const technical=manager.host.querySelectorAll('details').find(node=>node.querySelector('summary')?.textContent===T.technical);
    assert.ok(technical.querySelectorAll('td').some(node=>node.textContent===client));
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});

test('Refresh drops a vanished detail selection and pending or restored access keeps management locked',()=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const {manager}=fixture(),parent=new Element();manager.host=new Element();parent.append(manager.host);manager.draw=()=>ConnectedComputers.prototype.draw.call(manager);manager.lock=()=>ConnectedComputers.prototype.lock.call(manager);
    manager.selected='missing';manager.draw();assert.equal(manager.selected,null);
    manager.pending={operation:group};manager.draw();assert.ok(manager.host.querySelectorAll('button').every(node=>node===manager.originalButton||node.disabled));assert.equal(manager.originalButton.disabled,false);
    manager.state=connectedComputerState({...state(),restore_pending:true});manager.draw();assert.equal(manager.restoreButton.disabled,false);assert.ok(manager.host.querySelectorAll('button').filter(node=>![manager.originalButton,manager.restoreButton].includes(node)).every(node=>node.disabled));
    manager.close();assert.equal(manager.selected,null);
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});

test('Shared user heading uses admitted group name and accent; detail identity and glyph remain outside scrolling content',()=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const {manager,panel,calls}=fixture(),parent=new Element(),fixed=new Element(),subtitle=new Element('p');
    fixed.querySelector=()=>subtitle;manager.host=new Element();parent.append(manager.host);panel.gateway.settings={q:()=>fixed};
    manager.state=connectedComputerState({...state(),group_customizations:{[group]:{name:'Alex',accent:'#123456'}}});manager.draw=()=>ConnectedComputers.prototype.draw.call(manager);manager.draw();
    const card=manager.host.children.find(node=>node.className==='connected-group');
    assert.equal(card.children[0].children[0].children[1].textContent,'Alex');
    assert.equal(card.children[0].children[0].children[0].style['--vh-text-on-accent'],'#fff');
    manager.navigate('desktop');assert.equal(manager.profileHeader.parentElement,fixed);assert.equal(subtitle.hidden,true);
    assert.ok(manager.profileHeader.querySelector('button').innerHTML.includes('<svg'));
    assert.equal(manager.profileHeader.querySelector('h3').textContent,'desktop');assert.equal(manager.host.querySelector('h3'),null);
    assert.equal(manager.host.querySelectorAll('button').some(node=>node.getAttribute('aria-label')==='Back to VestaHome Users'),false);
    manager.navigate(null);assert.equal(manager.profileHeader,null);assert.equal(fixed.children.length,0);assert.equal(manager.host.querySelector('h3').textContent,'Users');assert.deepEqual(manager.host.children.slice(0,3).map(node=>node.tagName.toLowerCase()),['hr','label','hr']);assert.match(manager.host.children[1].title,/New computers join/);assert.equal(subtitle.hidden,false);assert.deepEqual(calls,[]);
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});

test('Group customization metadata cannot introduce identities or unsafe badge styling',()=>{
  for(const profile of [{name:'Alex',accent:'url(untrusted)'},{name:' ',accent:'#123456'},{name:'Alex',accent:'#123456',user:'untrusted'}])assert.throws(()=>connectedComputerState({...state(),group_customizations:{[group]:profile}}));
  assert.throws(()=>connectedComputerState({...state(),group_customizations:{['99999999-9999-4999-8999-999999999999']:{name:'Alex',accent:'#123456'}}}));
});
test('Computer details expose reported version and role descriptions without inventing a missing version',()=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const {manager}=fixture();let row=manager.row({...manager.state.computers[0],app_version:'1.2.3'});
    assert.ok(row.querySelectorAll('p').some(node=>node.textContent==='VestaHome version: 1.2.3'));
    const role=row.querySelector('select');assert.deepEqual(role.children.map(node=>node.title),['User','Owner','Admin'].map(name=>T.roleHelp[name]));
    assert.equal(role.getAttribute('aria-label'),T.role);assert.equal(role.parentElement.tagName,'div');assert.ok(!role.title);
    role.value='Owner';role.onchange();assert.equal(role.getAttribute('aria-description'),T.roleHelp.Owner);
    const revoke=row.querySelectorAll('button').find(node=>node.textContent===T.revoke);assert.equal(revoke.dataset.buttonFamily,'Destructive');
    const table=row.querySelector('table');assert.equal(table.className,'connected-technical-table');assert.deepEqual(table.querySelectorAll('th').map(node=>node.textContent),[T.enrollment,T.group]);assert.ok(table.querySelectorAll('th').every(node=>node.scope==='row'));
    row=manager.row(manager.state.computers[0]);assert.ok(row.querySelectorAll('p').some(node=>node.textContent==='VestaHome version: Unavailable'));
    const value=state();value.computers[0].app_version='untrusted<version>';assert.throws(()=>connectedComputerState(value));
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});
test('A replaced HA connection cannot populate the normal Computers screen with a late role list',async()=>{
  const wait=deferred(),panel=Object.create(ComputerPanel.prototype),error=new Element();
  const hass={connection:{connected:true},callWS:()=>wait.promise};
  Object.assign(panel,{epoch:0,busy:false,workspace:{hass},gateway:{active:()=>true},roles:{busy:false,adopt:()=>assert.fail('old role metadata')},q:()=>error,lock(){},page(){},draw:()=>assert.fail('legacy fallback')});
  const pending=panel.run();hass.connection={connected:true};wait.resolve({version:2,result:state()});await pending;assert.equal(panel.busy,false);
});
test('An open Users screen refreshes names and badge accents on a newer accepted revision',async()=>{
  const {manager,panel,calls}=fixture(async()=>({...state(),revision:'6',group_customizations:{[group]:{name:'Sam',accent:'#A855F7'}}}));
  manager.adopt=value=>{manager.state=connectedComputerState(value);panel.gateway.active=()=>false;};
  manager.watch();await manager.refreshWatch.invalidate();assert.equal(manager.state.group_customizations[group].name,'Sam');assert.equal(manager.state.group_customizations[group].accent,'#A855F7');manager.refreshWatch.stop();
  assert.deepEqual(calls,[{version:2,op:'computer_status'}]);
});
test('Closing Users while watching rejects late metadata without reopening it',async()=>{
  const wait=deferred(),{manager}=fixture(()=>wait.promise);manager.watch();const task=manager.refreshWatch.invalidate();await Promise.resolve();manager.close();wait.resolve({policy_revision:'6'});await task;assert.equal(manager.state,null);
});
