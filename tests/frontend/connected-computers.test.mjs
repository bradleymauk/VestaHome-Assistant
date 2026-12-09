import test from 'node:test';
import assert from 'node:assert/strict';
import {ConnectedComputers,connectedComputerState,connectedComputerReview} from '../../custom_components/vestahome/frontend/connected-computers.js';
import {ComputerPanel} from '../../custom_components/vestahome/frontend/computer-panel.js';
import {CONNECTED_COMPUTER_TEXT as T} from '../../custom_components/vestahome/frontend/connected-computer-text.js';



const group='11111111-1111-4111-8111-111111111111',other='22222222-2222-4222-8222-222222222222';
const state=()=>({revision:'5',auto_approve:false,restore_pending:false,computers:[{client:'desktop',label:'desktop',approved:true,group,role:'User'},{client:'laptop',label:'laptop',approved:true,group:other,role:'Owner'}]});
const review=(kind='link')=>({revision:5,kind,source:'desktop',target:kind==='link'||kind==='replace'?'laptop':'desktop',source_group:group,target_group:kind==='link'||kind==='replace'?other:group,role:'User',shares_private_access:['link','replace'].includes(kind),revokes_source:['replace','revoke','forget'].includes(kind)});
const receipt=value=>({actor:'a'.repeat(64),fingerprint:'b'.repeat(64),revision:6,group:value.target_group,role:value.role,kind:value.kind,review:value});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};
class Element{
  constructor(tag='div'){this.tagName=tag;this.children=[];this.dataset={};this.attributes={};this.className='';this.textContent='';this.handlers={};this.style={setProperty(name,value){this[name]=value;}};}
  append(...nodes){for(const node of nodes){node.parentElement=this;this.children.push(node);}}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(name,value){this.attributes[name]=value;}
  getAttribute(name){return this.attributes[name]??null;}
  addEventListener(name,action){this.handlers[name]=action;}
  removeEventListener(name,action){if(this.handlers[name]===action)delete this.handlers[name];}
  querySelectorAll(selector){const tags=selector.split(',');return this.children.flatMap(node=>[...(tags.includes(node.tagName)?[node]:[]),...node.querySelectorAll(selector)]);}
  querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
  focus(){this.focused=true;}
  showModal(){this.open=true;}
  close(){this.open=false;this.onclose?.();}
  get isConnected(){return Boolean(this.parentElement);}
  remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(node=>node!==this);}
}
function fixture(handler=async()=>state()){
  const calls=[],hass={connection:{connected:true},callWS:async command=>{const request=JSON.parse(command.payload);calls.push(request);return {payload:JSON.stringify({version:2,result:await handler(request)})};}};
  const panel={workspace:{hass},busy:false,gateway:{active:()=>true,busy:false}};
  const manager=new ConnectedComputers(panel);manager.state=connectedComputerState(state());manager.feedback=new Element('p');manager.lock=()=>{};manager.draw=()=>{};
  return {manager,panel,calls,hass};
}

test('Linked computers show friendly names and status without exposing enrollment identifiers',t=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  t.after(()=>{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;});
  for(const approved of [true,false])for(const label of ['Codex Test Harness',undefined]){
    const {manager,calls}=fixture(),snapshot=state();snapshot.computers[1]={client:'technical-enrollment',group,role:'User',approved,...(label?{label}:{})};
    manager.state=connectedComputerState(snapshot);
    const linked=manager.row(manager.state.computers[0]).querySelectorAll('li');
    assert.deepEqual(linked.map(node=>node.children.map(child=>child.textContent)),[[label||T.computerUnavailable,approved?T.approved:T.revoked]]);
    assert.equal(linked[0].children[1].className,'connected-role '+(approved?'text-success':'text-warning'));
    assert.deepEqual(calls,[]);
  }
});

test('Linked pending statuses use the same warning and review badges as computer cards',t=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  t.after(()=>{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;});
  for(const unpair of [false,true]){
    const {manager,panel}=fixture(),peer=manager.state.computers[1];
    panel.gateway.computerPair=client=>!unpair&&client===peer.client?{state:'requested'}:null;
    panel.gateway.computerUnpair=client=>unpair&&client===peer.client?{state:'requested'}:null;
    const badge=manager.computerStatus(peer);
    assert.equal(badge.textContent,unpair?T.unpairPending:T.pairPending);
    assert.equal(badge.className,'connected-role '+(unpair?'error':'text-warning'));
  }
});

test('Forget is offered only for a revoked computer and review uses its name and a destructive confirmation',t=>{
  const {manager,panel,calls}=fixture(),snapshot=state();
  snapshot.computers[0].approved=false;snapshot.computers[0].label='Old test harness';
  manager.state=connectedComputerState(snapshot);panel.workspace.shadowRoot=new Element();
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  t.after(()=>{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;});
  const revoked=manager.row(manager.state.computers[0]);
  assert.ok(revoked.querySelectorAll('button').some(node=>node.textContent===T.forget));
  assert.equal(manager.row(manager.state.computers[1]).querySelectorAll('button').some(node=>node.textContent===T.forget),false);
  manager.confirm(review('forget'),manager.state);
  const dialog=manager.confirmation;
  assert.equal(dialog.querySelector('h2').textContent,T.forgetTitle);
  assert.equal(dialog.querySelectorAll('span').some(node=>node.textContent==='Old test harness'),true);
  assert.equal(dialog.querySelectorAll('button').find(node=>node.textContent===T.confirmForget).dataset.buttonFamily,'Destructive');
  dialog.querySelectorAll('button').find(node=>node.textContent===T.cancel).onclick();
  assert.deepEqual(calls,[]);
});

test('A lost Forget response checks its original and returns to the list without repeating the write',async()=>{
  const proposal=review('forget'),after={...state(),revision:'6'};
  after.computers=after.computers.slice(1);
  const {manager,calls}=fixture(async request=>{
    if(request.op==='computer_commit')throw Error('lost');
    if(request.op==='computer_original')return receipt(proposal);
    return after;
  });
  manager.selected='desktop';
  await manager.commit(proposal);
  assert.ok(manager.pending);
  await manager.checkOriginal();
  assert.equal(manager.pending,null);
  assert.equal(manager.state.computers.some(row=>row.client==='desktop'),false);
  assert.deepEqual(calls.map(row=>row.op),['computer_commit','computer_original','computer_status']);
});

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
test('The role review uses the group badge and computer names without exposing client identifiers',t=>{
  const {manager,panel,calls}=fixture(),snapshot=state();
  snapshot.computers[0].label='Office PC';
  snapshot.computers[1]={client:'hidden-technical-id',approved:true,group,role:'User'};
  snapshot.group_customizations={[group]:{name:'Brad',accent:'#aa8833'}};
  manager.state=connectedComputerState(snapshot);
  panel.workspace.shadowRoot=new Element();
  const previous=globalThis.document;
  globalThis.document={createElement:tag=>new Element(tag)};
  t.after(()=>{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;});
  manager.confirm({...review('role'),role:'Owner'},manager.state);
  const rows=panel.workspace.shadowRoot.querySelectorAll('li');
  assert.equal(rows.length,2);
  assert.deepEqual(rows.map(row=>row.children.map(child=>child.textContent)),[
    ['B','Office PC'],['B',T.computerUnavailable],
  ]);
  assert.equal(rows[0].children[0].style['--vh-author-accent'],'#aa8833');
  assert.deepEqual(calls,[]);
});
test('Approve computer works in one click on local HTTP without crypto.randomUUID',async t=>{
  const own=Object.getOwnPropertyDescriptor(crypto,'randomUUID');
  Object.defineProperty(crypto,'randomUUID',{value:undefined,configurable:true});
  t.after(()=>{if(own)Object.defineProperty(crypto,'randomUUID',own);else delete crypto.randomUUID;});
  const proposal={...review('approve'),role:'Owner'};
  const {manager,calls}=fixture(async request=>{
    if(request.op==='computer_review')return proposal;
    if(request.op==='computer_commit')return receipt(proposal);
    const after=state();after.computers[0].role='Owner';return {...after,revision:'6'};
  });
  const before=state();before.computers[0].approved=false;
  manager.state=connectedComputerState(before);
  manager.confirm=()=>assert.fail('extra confirmation');
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const row=manager.row(manager.state.computers[0]);
    row.querySelector('select').value='Owner';
    await row.querySelectorAll('button').find(node=>node.textContent===T.approve).onclick();
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
  assert.equal(calls[0].role,'Owner');
  assert.equal(calls[1].review.role,'Owner');
  assert.deepEqual(calls.map(call=>call.op),['computer_review','computer_commit','computer_status']);
  assert.equal(calls[1].confirmed,true);
  assert.match(calls[1].operation,/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.equal(manager.state.computers[0].approved,true);
  assert.equal(manager.feedback.textContent,'');
});
test('A stale status cannot claim a verified approval succeeded',async()=>{
  const proposal=review('approve');
  const {manager}=fixture(async request=>request.op==='computer_commit'?receipt(proposal):state());
  await manager.commit(proposal);
  assert.equal(manager.state,null);
  assert.equal(manager.feedback.textContent,T.error);
  assert.equal(manager.needsReadRetry,true);
  manager.adopt({...state(),revision:'6'});
  assert.equal(manager.needsReadRetry,false);
  assert.equal(manager.feedback.textContent,'');
});
test('A review from an older policy revision cannot open confirmation',async()=>{
  const {manager}=fixture(async()=>({...review(),revision:4}));manager.confirm=()=>assert.fail('stale confirmation');
  await manager.review('link','desktop','laptop');assert.equal(manager.feedback.textContent,T.error);
});
test('Lost commit reply can be checked after HA replaces its state wrapper on the same connection',async()=>{
  const proposal=review(),{manager,panel,hass,calls}=fixture(async request=>{if(request.op==='computer_commit')throw Error('synthetic lost reply');if(request.op==='computer_original'){panel.workspace.hass={...hass};return receipt(proposal);}return {...state(),revision:'6'};});
  await manager.commit(proposal);const operation=manager.pending.operation;assert.equal(manager.feedback.textContent,T.uncertain);
  panel.workspace.hass={...hass};
  await manager.checkOriginal();assert.equal(manager.pending,null);assert.equal(manager.feedback.textContent,'');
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
    assert.deepEqual(row.querySelectorAll('button').filter(node=>!['combobox','option'].includes(node.getAttribute('role'))).map(node=>node.textContent),['',T.changeRole,T.revoke,T.link,T.replace]);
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

test('Role info compares every role without submitting the selected pending role',()=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const {manager,panel,calls}=fixture();
    panel.workspace.shadowRoot=new Element();
    const row=manager.row({...manager.state.computers[0],approved:false}),role=row.querySelector('select');
    const info=row.querySelectorAll('button').find(node=>node.getAttribute('aria-haspopup')==='dialog');
    assert.equal(info.parentElement.children[1],info);assert.equal(info.parentElement.children[0],role);
    role.value='Admin';info.onclick();
    const dialog=panel.workspace.shadowRoot.querySelector('dialog');
    assert.equal(dialog.open,true);assert.equal(dialog.getAttribute('aria-label'),T.rolePermissions);
    assert.deepEqual(dialog.querySelector('thead').querySelectorAll('th').map(node=>node.textContent),[T.permission,'User','Owner','Admin']);
    const marks=dialog.querySelectorAll('td').map(cell=>cell.children[0].getAttribute('aria-label'));
    assert.ok(marks.includes('Allowed'));assert.ok(marks.includes('Not allowed'));
    dialog.querySelector('button').onclick();
    assert.equal(panel.workspace.shadowRoot.querySelector('dialog'),null);assert.equal(info.focused,true);
    assert.equal(role.value,'Admin');assert.deepEqual(calls,[]);
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});

test('Grouped overview shares one role per group and opens details without sending management commands',()=>{
  const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};
  try{
    const {manager,calls}=fixture(),parent=new Element();manager.host=new Element();parent.append(manager.host);
    manager.draw=()=>ConnectedComputers.prototype.draw.call(manager);
    manager.state=connectedComputerState({...state(),computers:[state().computers[0],{client:'linked',approved:false,group,role:'User'},state().computers[1]]});manager.draw();
    const groups=manager.host.children.filter(node=>node.className==='connected-group');assert.equal(groups.length,2);
    const approvalRow=groups[0].children[2];
    assert.deepEqual(approvalRow.children.map(node=>node.textContent),[T.computerUnavailable,T.revoked,T.details]);
    const guideIndex=manager.host.children.findIndex(node=>node.className==='connected-role-guide');
    assert.equal(manager.host.children[guideIndex-1].tagName.toLowerCase(),'hr');
    assert.equal(manager.host.children[guideIndex-1].className,'connected-overview-divider');
    assert.ok(guideIndex>manager.host.children.indexOf(groups.at(-1)));
    assert.equal(groups[0].children[0].children[0].children[1].textContent,T.userUnavailable);assert.equal(groups[0].children[0].children[1].textContent,'User');
    assert.equal(groups[0].children[0].children[1].title,T.roleHelp.User);
    const guide=manager.host.children[guideIndex],picker=guide.querySelector('select');
    assert.match(guide.querySelector('summary').innerHTML,/settings-category-expander-icon/);
    assert.equal(manager.host.querySelectorAll('select').length,1);
    const marks=()=>guide.querySelectorAll('li').map(item=>item.children[0].getAttribute('aria-label'));
    assert.ok(marks().includes('Not allowed'));
    const userMarks=marks();picker.value='Admin';picker.onchange();
    assert.notDeepEqual(marks(),userMarks);
    manager.host.querySelectorAll('button').find(node=>node.getAttribute('aria-label')==='details — desktop').onclick();
    assert.equal(manager.selected,'desktop');assert.equal(manager.host.querySelector('h3').textContent,'desktop');assert.equal(manager.host.querySelector('h3').focused,true);
    assert.ok(manager.host.querySelectorAll('summary').some(node=>node.querySelector('span')?.textContent===T.technical));assert.equal(manager.host.querySelectorAll('select').length,2);
    manager.host.querySelectorAll('button').find(node=>node.getAttribute('aria-label')==='Back to VestaHome Users').onclick();
    assert.equal(manager.selected,null);assert.equal(manager.host.querySelectorAll('select').length,1);assert.deepEqual(calls,[]);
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
    const technical=manager.host.querySelectorAll('details').find(node=>node.querySelector('summary')?.querySelector('span')?.textContent===T.technical);
    assert.match(technical.querySelector('summary').innerHTML,/settings-category-expander-icon/);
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
    const [metadata,table]=row.querySelectorAll('table');
    assert.deepEqual(metadata.querySelectorAll('th').map(node=>node.textContent),[T.platform,T.version]);
    assert.ok(metadata.querySelectorAll('th').every(node=>node.scope==='row'));
    assert.deepEqual(metadata.querySelectorAll('td').map(node=>node.textContent),[T.platformUnknown,'1.2.3']);
    const role=row.querySelector('select');assert.deepEqual(role.children.map(node=>node.title),['User','Owner','Admin'].map(name=>T.roleHelp[name]));
    assert.equal(role.getAttribute('aria-label'),T.role);assert.equal(role.parentElement.tagName,'div');assert.ok(!role.title);
    role.value='Owner';role.onchange();assert.equal(role.getAttribute('aria-description'),T.roleHelp.Owner);
    const revoke=row.querySelectorAll('button').find(node=>node.textContent===T.revoke);assert.equal(revoke.dataset.buttonFamily,'Destructive');
    assert.equal(table.className,'connected-technical-table');assert.deepEqual(table.querySelectorAll('th').map(node=>node.textContent),[T.enrollment,T.group]);assert.ok(table.querySelectorAll('th').every(node=>node.scope==='row'));
    row=manager.row(manager.state.computers[0]);assert.equal(row.querySelector('table').querySelectorAll('td')[1].textContent,T.versionUnavailable);
    const value=state();value.computers[0].app_version='untrusted<version>';assert.throws(()=>connectedComputerState(value));
    for(const platform of ['Windows','macOS']){
      const reported=state();reported.computers[0].platform=platform;
      const computer=connectedComputerState(reported).computers[0];
      assert.equal(manager.row(computer).querySelector('table').querySelector('td').textContent,platform);
    }
    const invalid=state();invalid.computers[0].platform='untrusted<platform>';assert.throws(()=>connectedComputerState(invalid));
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
