import test from 'node:test';
import assert from 'node:assert/strict';
import {GatewayManagementPanel,managementState,pairingContext} from '../../custom_components/vestahome/frontend/gateway-management-panel.js';

const pending=()=>({id:'request-a',state:'requested',operation:'pair',client:'client-a',origin:'https://synthetic.invalid',coordinator:'coordinator-a',history:'history-a',scopes:['content'],boards:['board-a'],confirmation:null});
const page=(change={})=>({state:'ready',pending:{...pending(),...change}});
const deferred=()=>{let resolve,reject;return {promise:new Promise((yes,no)=>{resolve=yes;reject=no;}),resolve,reject};};
const context=()=>({state:'context',context:{origin:'https://synthetic.invalid/',coordinator:'coordinator-a',history:'history-a',identityRevision:'1',registryRevision:'0'}});
const recoveryList={type:'vestahome/library',action:'request',payload:'{"version":2,"op":"merge_legacy_reviews"}'};
function node(){return {textContent:'',checked:false,hidden:false,disabled:false,children:[],dataset:{},classList:{add(){}},style:{setProperty(name,value){this[name]=value;}},setAttribute(){},querySelectorAll(){return [];},closest(){return null;},prepend(...children){this.children.unshift(...children);},replaceChildren(...children){this.children=children;},append(...children){this.children.push(...children);}};}
async function fixture(action){
  const previous=globalThis.document;
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,node());return nodes.get(selector);},host={...node(),querySelector:q};
  globalThis.document={createElement:()=>({...node(),querySelector:q})};
  const calls=[],workspace={isConnected:true,hass:{connection:{},callWS:async command=>{calls.push(command);return page();}}};
  const settings={workspace,dialog:{open:true},pageName:'vestahome',q:selector=>selector==='[data-gateway-management]'?host:q(selector)};
  try{await action({panel:new GatewayManagementPanel(settings),nodes,q,calls,workspace,settings});}
  finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
}

test('Management starts unavailable and cannot approve or perform automatic setup',()=>fixture(async({panel,q,calls,workspace})=>{
  assert.match(q('[data-gateway-summary]').textContent,/Computer connections are unavailable/);assert.equal(q('[data-gateway-approve]').hidden,true);assert.deepEqual(calls,[]);
  workspace.hass.callWS=async command=>{calls.push(command);return {state:'unavailable',pending:null};};await panel.open();assert.deepEqual(calls,[{type:'vestahome/computers',action:'status'},recoveryList,{type:'vestahome/gateway/manage',action:'status'}]);assert.equal(q('[data-gateway-review]').hidden,true);
}));

test('Computer status finishes before pairing status starts, and failed reads cannot claim no pending request',()=>fixture(async({panel,q,calls,workspace})=>{
  const held=deferred();workspace.hass.callWS=async command=>{calls.push(command);if(command.type==='vestahome/computers')return held.promise;return command.action==='enrollment-list'?{state:'enrollment-requests',requests:[]}:{state:'ready',pending:null};};
  const opening=panel.open();assert.equal(calls.length,1);assert.equal(calls[0].type,'vestahome/computers');
  held.reject(Error('synthetic'));await opening;
  assert.equal(calls.length,4);assert.deepEqual(calls[1],recoveryList);assert.equal(calls[2].type,'vestahome/gateway/manage');assert.equal(calls[3].action,'enrollment-list');
  assert.equal(q('[data-gateway-summary]').hidden,true);assert.match(panel.computers.q('[data-computer-error]').textContent,/unavailable/);
}));

test('Installation inspection is explicit read-only text and cannot approve a request',()=>fixture(async({panel,q,calls,workspace})=>{
  workspace.hass.callWS=async command=>{calls.push(command);return context();};
  await panel.inspectInstallation();assert.deepEqual(calls,[{type:'vestahome/gateway/manage',action:'context'}]);
  assert.equal(q('[data-gateway-installation]').children.length,10);assert.equal(panel.state,null);assert.equal(q('[data-gateway-consent]').checked,false);
  for(const change of [{identityRevision:'0'},{registryRevision:'01'},{registryRevision:'9223372036854775808'},{coordinator:'history-a'},{extra:0}])assert.throws(()=>pairingContext({state:'context',context:{...context().context,...change}}));
}));

test('Closed or replaced browser cannot display a late installation inspection',()=>fixture(async({panel,q,workspace})=>{
  const wait=deferred();workspace.hass.callWS=()=>wait.promise;const read=panel.inspectInstallation();panel.close();wait.resolve(context());await read;
  assert.equal(q('[data-gateway-installation]').children.length,0);assert.equal(panel.state,null);
}));

test('Review requires dialog confirmation, then a distinct server confirmation before Approve',()=>fixture(async({panel,q,calls,workspace})=>{
  await panel.open();assert.equal(q('[data-gateway-consent]').checked,false);await panel.act('review');assert.equal(calls.length,3);
  let confirm;
  panel.computers.confirm=(_title,_description,apply)=>{confirm=apply;};
  workspace.hass.callWS=async command=>{calls.push(command);return command.action==='review'?page({state:'reviewed',confirmation:'confirmation-a'}):{state:'committed',pending:null};};
  q('[data-gateway-review]').onclick();assert.equal(calls.length,3);
  await confirm();assert.deepEqual(calls[3],{type:'vestahome/gateway/manage',action:'review',request:'request-a',scopes:['content'],boards:['board-a']});
  assert.equal(q('[data-gateway-approve]').hidden,false);await panel.act('approve');assert.equal(calls[4].confirmation,'confirmation-a');assert.equal(panel.state.state,'committed');assert.equal(calls.length,6);
}));

test('Computer pairing approval uses the matching content-only request and server confirmation',()=>fixture(async({panel,q,calls,workspace})=>{
  panel.computers.roles.state={computers:[{client:'client-a'},{client:'client-b'}]};
  panel.computers.roles.draw=()=>{};
  panel.computers.run=async()=>{};
  panel.state=page({boards:[]});panel.draw();
  assert.equal(q('[data-gateway-details]').hidden,true);
  await panel.approveComputerPair('client-b');assert.deepEqual(calls,[]);
  workspace.hass.callWS=async command=>{
    calls.push(command);
    return command.action==='review'?page({boards:[],state:'reviewed',confirmation:'confirmation-a'}):{state:'committed',pending:null};
  };
  await panel.approveComputerPair('client-a');
  assert.deepEqual(calls.map(({action,request,confirmation})=>[action,request,confirmation]),[
    ['review','request-a',undefined],['approve','request-a','confirmation-a'],
  ]);
}));

test('Unpair review belongs to the matching computer and approves only the reviewed request',()=>fixture(async({panel,q,calls,workspace})=>{
  panel.computers.roles.state={computers:[{client:'client-a'},{client:'client-b'}]};
  panel.computers.roles.draw=()=>{};
  panel.computers.run=async()=>{};
  let approve;
  panel.computers.confirm=(_title,_description,apply)=>{approve=apply;};
  panel.state={state:'ready',pending:null};
  workspace.hass.callWS=async command=>{calls.push(command);return page({operation:'unpair'});};
  await panel.refreshPairing();
  assert.deepEqual(calls.splice(0).map(command=>command.action),['status']);
  assert.equal(q('[data-gateway-details]').hidden,true);
  panel.reviewComputerUnpair('client-b');assert.equal(approve,undefined);
  panel.reviewComputerUnpair('client-a');assert.equal(typeof approve,'function');assert.deepEqual(calls,[]);
  workspace.hass.callWS=async command=>{
    calls.push(command);
    return command.action==='review'?page({operation:'unpair',state:'reviewed',confirmation:'confirmation-a'}):{state:'committed',pending:null};
  };
  await approve();
  assert.deepEqual(calls.map(({action,request,confirmation})=>[action,request,confirmation]),[
    ['review','request-a',undefined],['approve','request-a','confirmation-a'],
  ]);
}));

test('An open Computers page adds and clears proved enrollment requests on quiet refresh',()=>fixture(async({panel,q,calls,workspace})=>{
  const request='aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee';
  let requests=[];
  workspace.hass.callWS=async command=>{
    calls.push(command);
    return command.action==='enrollment-list'?{state:'enrollment-requests',requests}:{state:'ready',pending:null};
  };
  await panel.run('status');calls.length=0;
  requests=[{request,label:'Codex Test Harness'}];
  await panel.refreshPairing();
  assert.deepEqual(calls.splice(0).map(command=>command.action),['status','enrollment-list']);
  assert.equal(q('[data-gateway-enrollment]').hidden,false);
  assert.equal(panel.enrollments[0].request,request);
  requests=[];
  await panel.refreshPairing();
  assert.equal(q('[data-gateway-enrollment]').hidden,true);
  assert.deepEqual(panel.enrollments,[]);
}));

test('A retired Computers page discards an enrollment read already in flight',()=>fixture(async({panel,workspace})=>{
  const response=deferred(),requested=deferred();
  workspace.hass.callWS=async command=>{
    if(command.action==='status')return {state:'ready',pending:null};
    requested.resolve();
    return response.promise;
  };
  const read=panel.refreshPairing();
  await requested.promise;
  panel.close();
  response.resolve({state:'enrollment-requests',requests:[{request:'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',label:'Codex Test Harness'}]});
  assert.equal(await read,false);assert.deepEqual(panel.enrollments,[]);
}));

test('Library recovery displays the verified computer and sends only the confirmed review identifier',()=>fixture(async({panel,q,calls,workspace})=>{
  const review='cbef58c8-c1b5-43ac-9238-0b2171c34630',operation='ed6422c1-54ba-4da7-89e9-b2229bf404d9';
  workspace.hass.callWS=async command=>{
    calls.push(command);
    const payload=JSON.parse(command.payload);
    const result=payload.op==='merge_legacy_reviews'?{reviews:[{review,operation,kind:'category',computer:'Office PC'}]}:{state:'held',closed:true};
    return {payload:JSON.stringify({version:2,result})};
  };
  const buttons=[{...node(),focus(){}},{...node(),focus(){}}];
  const native=globalThis.document.createElement;
  globalThis.document.createElement=tag=>tag==='dialog'?{
    ...node(),querySelector:q,querySelectorAll:()=>buttons,showModal(){},close(){this.onclose?.();},remove(){},
  }:native(tag);
  workspace.shadowRoot=node();
  await panel.recovery.open();
  assert.equal(panel.recovery.host.hidden,false);
  assert.equal(q('dl').children[1].textContent,'Office PC');
  assert.equal(q('code').textContent,operation);
  const button=q('.library-recovery-actions').children[0];
  button.focus=()=>{};
  button.onclick();
  assert.deepEqual(calls,[recoveryList]);
  await buttons[1].onclick();
  assert.deepEqual(JSON.parse(calls[1].payload),{version:2,op:'merge_legacy_confirm',review});
  assert.equal(q('[data-recovery-state]').textContent,'merge closed');
}));

test('A lost Approve reply blocks replay until manual status refresh and uncertain state has no mutation actions',()=>fixture(async({panel,q,calls,workspace})=>{
  panel.state=page({state:'reviewed',confirmation:'confirmation-a'});panel.draw();
  workspace.hass.callWS=async command=>{calls.push(command);throw Error('synthetic-private');};await panel.act('approve');assert.equal(panel.unresolved,true);await panel.act('approve');assert.equal(calls.length,1);assert.doesNotMatch(q('[data-gateway-error]').textContent,/synthetic-private/);
  workspace.hass.callWS=async command=>{calls.push(command);return page({state:'uncertain'});};await panel.open();assert.equal(panel.state.pending.state,'uncertain');for(const action of ['review','approve','reject'])assert.equal(q(`[data-gateway-${action}]`).hidden,true);
}));

test('Navigation, close and replaced HA connection cannot adopt a late review',()=>fixture(async({panel,workspace,settings})=>{
  for(const change of [()=>panel.close(),()=>{settings.pageName='boards';},()=>{workspace.hass.connection={};}]){
    settings.pageName='vestahome';const wait=deferred();workspace.hass.callWS=()=>wait.promise;const read=panel.open();change();wait.resolve(page({state:'reviewed',confirmation:'late'}));await read;assert.equal(panel.state,null);
  }
}));

test('Foreign browser confirmation remains unavailable and permission content is rendered as text only',()=>fixture(async({panel,q,workspace})=>{
  workspace.hass.callWS=async()=>page({state:'reviewed',origin:'<img src=synthetic>',confirmation:null});await panel.open();assert.equal(q('[data-gateway-approve]').hidden,true);assert.ok(q('[data-gateway-details]').children.some(child=>child.textContent==='<img src=synthetic>'));
}));

test('Management response admission rejects extra fields, invalid permissions and duplicate grants',()=>{
  for(const value of [null,{},page({scopes:['publish']}),page({boards:['board-a','board-a']}),page({confirmation:{}}),{...page(),private:'secret'},page({state:'anything'})])assert.throws(()=>managementState(value));
  assert.deepEqual(managementState({state:'unavailable',pending:null}),{state:'unavailable',pending:null});
});

test('A changed review identity or permission snapshot cannot enable approval',()=>fixture(async({panel,q,workspace})=>{
  for(const change of [{id:'other-request'},{coordinator:'other-coordinator'},{boards:[]},{scopes:['content','credential']}]){
    panel.state=page();panel.unresolved=false;q('[data-gateway-consent]').checked=true;
    workspace.hass.callWS=async()=>page({state:'reviewed',confirmation:'confirmation-a',...change});
    await panel.act('review');assert.equal(panel.state,null);assert.equal(panel.unresolved,true);assert.equal(q('[data-gateway-approve]').hidden,true);
  }
}));

test('Guided enrollment displays a safe computer label and approves only its exact request',()=>fixture(async({panel,q,calls,workspace})=>{
  const request='cbef58c8-c1b5-43ac-9238-0b2171c34630',label='<img src=synthetic>';
  workspace.hass.callWS=async command=>{
    calls.push(command);
    if(command.action==='enrollment-list')return {state:'enrollment-requests',requests:[{request,label,profile:{name:'Alex',accent:'#F59E0B',preview:'Realistic'}}]};
    if(command.action==='enrollment-approve')return {state:'enrollment-approved',request};
    if(command.action==='enrollment-deny')return {state:'enrollment-denied',request};
    return {state:'ready',pending:null};
  };
  await panel.open();
  const list=q('[data-gateway-enrollment-requests]');
  const card=list.children[0];assert.equal(card.className,'connected-pairing-card');assert.equal(card.children[0].children[1].textContent,'Alex');assert.equal(card.children[0].children[0].textContent,'A');
  assert.equal(card.children[1].textContent,label);assert.equal(card.children[2].children[1].dataset.buttonFamily,'Primary');
  await card.children[2].children[1].onclick();
  assert.deepEqual(calls.at(-1),{type:'vestahome/gateway/manage',action:'enrollment-approve',request,confirmed:true});
  assert.equal(list.children.length,0);
  await panel.open();
  await list.children[0].children[2].children[0].onclick();
  assert.deepEqual(calls.at(-1),{type:'vestahome/gateway/manage',action:'enrollment-deny',request,confirmed:true});
  assert.equal(list.children.length,0);
}));

test('Approved enrollment stays visible with a confirmed cancellation action',()=>fixture(async({panel,q,calls,workspace})=>{
  const request='cbef58c8-c1b5-43ac-9238-0b2171c34630';
  let approved=false,confirmation;
  workspace.hass.callWS=async command=>{
    calls.push(command);
    if(command.action==='enrollment-list')return {state:'enrollment-requests',requests:[{request,label:'Codex Test Harness',...(approved?{approved:true}:{})}]};
    if(command.action==='enrollment-deny')return {state:'enrollment-denied',request};
    return {state:'ready',pending:null};
  };
  await panel.run('status');
  approved=true;await panel.refreshPairing();
  const card=q('[data-gateway-enrollment-requests]').children[0],actions=card.children[2];
  assert.equal(actions.children[1].hidden,true);
  assert.match(card.children[1].textContent,/Approved.*waiting/);
  panel.computers.confirm=(_title,_help,apply,_label,options)=>{assert.equal(options.destructive,true);confirmation=apply;};
  const count=calls.length;
  actions.children[0].onclick();
  assert.equal(calls.length,count);
  await confirmation();
  assert.deepEqual(calls.at(-1),{type:'vestahome/gateway/manage',action:'enrollment-deny',request,confirmed:true});
  assert.equal(q('[data-gateway-enrollment-requests]').children.length,0);
}));
