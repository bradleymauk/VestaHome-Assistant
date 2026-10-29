import test from 'node:test';
import assert from 'node:assert/strict';
import {ConnectedComputers,connectedComputerState,connectedComputerReview} from '../custom_components/vestahome/frontend/connected-computers.js';
import {ComputerPanel} from '../custom_components/vestahome/frontend/computer-panel.js';
import {CONNECTED_COMPUTER_TEXT as T} from '../custom_components/vestahome/frontend/connected-computer-text.js';

const group='11111111-1111-4111-8111-111111111111',other='22222222-2222-4222-8222-222222222222';
const state=()=>({revision:'5',restore_pending:false,computers:[{client:'desktop',approved:true,group,role:'User'},{client:'laptop',approved:true,group:other,role:'Owner'}]});
const review=(kind='link')=>({revision:5,kind,source:'desktop',target:kind==='link'||kind==='replace'?'laptop':'desktop',source_group:group,target_group:kind==='link'||kind==='replace'?other:group,role:'User',shares_private_access:['link','replace'].includes(kind),revokes_source:['replace','revoke'].includes(kind)});
const receipt=value=>({actor:'a'.repeat(64),fingerprint:'b'.repeat(64),revision:6,group:value.target_group,role:value.role,kind:value.kind,review:value});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};
class Element{
  constructor(tag='div'){this.tagName=tag;this.children=[];this.dataset={};this.attributes={};this.className='';this.textContent='';this.handlers={};}
  append(...nodes){for(const node of nodes){node.parentElement=this;this.children.push(node);}}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(name,value){this.attributes[name]=value;}
  getAttribute(name){return this.attributes[name]??null;}
  addEventListener(name,action){this.handlers[name]=action;}
  querySelectorAll(selector){const tags=selector.split(',');return this.children.flatMap(node=>[...(tags.includes(node.tagName)?[node]:[]),...node.querySelectorAll(selector)]);}
}
function fixture(handler=async()=>state()){
  const calls=[],hass={connection:{connected:true},callWS:async command=>{const request=JSON.parse(command.payload);calls.push(request);return {payload:JSON.stringify({version:2,result:await handler(request)})};}};
  const panel={workspace:{hass},roleMode:true,busy:false,gateway:{active:()=>true,busy:false}};
  const manager=new ConnectedComputers(panel);manager.state=connectedComputerState(state());manager.feedback=new Element('p');manager.lock=()=>{};manager.draw=()=>{};
  return {manager,panel,calls,hass};
}

test('Connected computer metadata rejects unknown roles, duplicate clients, group disagreement and extra identities',()=>{
  assert.equal(connectedComputerState(state()).computers[0].role,'User');
  for(const change of [{role:'SuperAdmin'},{client:'desktop'},{token:'never-admitted'}]){const value=state();value.computers[1]={...value.computers[1],...change};assert.throws(()=>connectedComputerState(value));}
  const value=state();value.computers[1].group=group;assert.throws(()=>connectedComputerState(value));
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
    row.querySelectorAll('button').find(node=>node.textContent===T.link).onclick();const target=row.querySelectorAll('select')[1];assert.equal(target.getAttribute('aria-invalid'),'true');assert.equal(target.parentElement.dataset.invalid,'true');assert.deepEqual(calls,[]);
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});
test('The normal Computers entry selects v2 metadata and refuses a downgrade to old switches',async()=>{
  const panel=Object.create(ComputerPanel.prototype),error=new Element(),adopted=[];let result={version:2,result:state()};
  Object.assign(panel,{epoch:0,busy:false,roleMode:false,workspace:{hass:{callWS:async()=>result}},gateway:{active:()=>true},roles:{busy:false,adopt:value=>adopted.push(value),draw(){}},q:()=>error,lock(){},page(){},draw:()=>assert.fail('legacy draw')});
  await panel.run();assert.equal(panel.roleMode,true);assert.equal(adopted.length,1);
  result={revision:'1',auto_approve:false,restore_pending:false,ready:true,computers:[]};await panel.run();assert.equal(panel.roles.state,null);assert.ok(error.textContent);assert.equal(adopted.length,1);
});
test('A replaced HA connection cannot populate the normal Computers screen with a late role list',async()=>{
  const wait=deferred(),panel=Object.create(ComputerPanel.prototype),error=new Element();
  const hass={connection:{connected:true},callWS:()=>wait.promise};
  Object.assign(panel,{epoch:0,busy:false,roleMode:false,workspace:{hass},gateway:{active:()=>true},roles:{busy:false,adopt:()=>assert.fail('old role metadata')},q:()=>error,lock(){},page(){},draw:()=>assert.fail('legacy fallback')});
  const pending=panel.run();hass.connection={connected:true};wait.resolve({version:2,result:state()});await pending;assert.equal(panel.roleMode,false);assert.equal(panel.busy,false);
});
