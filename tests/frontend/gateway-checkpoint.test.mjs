import test from 'node:test';
import assert from 'node:assert/strict';
import {GatewayCheckpointPanel,checkpointState} from '../../custom_components/vestahome/frontend/gateway-checkpoint-panel.js';

test('Durable enrollment blocks activation and recovery checks both checkpoint advances',()=>fixture(async({panel,parent,q})=>{
  const pending={pendingGeneration:'1',pendingDigest:'b'.repeat(64),checkpointRevision:'2',enrollmentPending:true};
  panel.state=checkpointState(state(pending));panel.draw();
  assert.equal(q('[data-checkpoint-activate]').hidden,true);
  panel.state=checkpointState(state({...pending,phase:'reviewed',operation:'recover',confirmation:'confirm-a'}));
  parent.workspace.hass.callWS=async()=>state({phase:'recovered',digest:'b'.repeat(64),generation:'1',checkpointRevision:'4',enrollmentPending:false});
  await panel.run('confirm','recover');
  assert.equal(panel.state?.phase,'recovered');
}));

const state=(change={})=>({state:'checkpoint',checkpoint:{phase:'inspected',origin:'https://synthetic.invalid',coordinator:'coordinator-a',history:'history-a',identityRevision:'1',checkpointRevision:'1',generation:'0',digest:'a'.repeat(64),pendingGeneration:null,pendingDigest:null,operation:null,confirmation:null,...change}});
function node(){return {textContent:'',checked:false,hidden:false,disabled:false,children:[],replaceChildren(...children){this.children=children;},append(...children){this.children.push(...children);}};}
async function fixture(action){
  const previous=globalThis.document;globalThis.document={createElement:()=>node()};
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,node());return nodes.get(selector);},calls=[];
  const parent={q,state:{state:'ready',pending:null},generation:0,busy:false,unresolved:false,active:()=>true,workspace:{hass:{connection:{},callWS:async command=>{calls.push(command);return state();}}},lock(){panel.lock();}};
  const panel=new GatewayCheckpointPanel(parent);panel.draw();
  try{await action({panel,parent,q,calls});}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
}

test('Checkpoint inspection is never automatic and unavailable providers disable the action',()=>fixture(async({panel,parent,q,calls})=>{
  assert.deepEqual(calls,[]);parent.state={state:'unavailable',pending:null};panel.lock();assert.equal(q('[data-checkpoint-inspect]').disabled,true);assert.match(q('[data-checkpoint-inspect]').title,/provider/);await panel.run('inspect');assert.deepEqual(calls,[]);
}));

test('Inspection, unchecked consent, review and confirmation are distinct explicit commands',()=>fixture(async({panel,parent,q,calls})=>{
  await panel.run('inspect');assert.deepEqual(calls,[{type:'vestahome/gateway/manage',action:'checkpoint-inspect'}]);
  assert.equal(q('[data-checkpoint-inspect]').hidden,true);assert.equal(q('[data-checkpoint-consent]').checked,false);await panel.run('review','activate');assert.equal(calls.length,1);
  q('[data-checkpoint-consent]').checked=true;parent.workspace.hass.callWS=async command=>{calls.push(command);return state(command.action==='checkpoint-review'?{phase:'reviewed',operation:'activate',confirmation:'confirm-a'}:{phase:'active'});};
  await panel.run('review','activate');assert.equal(q('[data-checkpoint-confirm]').hidden,false);await panel.run('confirm','activate');assert.equal(calls[2].confirmation,'confirm-a');assert.equal(panel.state.phase,'active');assert.match(q('[data-checkpoint-status]').textContent,/explicitly Resume/);
}));

test('Prepared state only offers recovery and accepts only the exact successor',()=>fixture(async({panel,parent,q})=>{
  const prepared={pendingGeneration:'1',pendingDigest:'b'.repeat(64),checkpointRevision:'2'};panel.state=checkpointState(state(prepared));panel.draw();assert.equal(q('[data-checkpoint-activate]').hidden,true);
  panel.state=checkpointState(state({...prepared,phase:'reviewed',operation:'recover',confirmation:'confirm-a'}));parent.workspace.hass.callWS=async()=>state({phase:'recovered',digest:'b'.repeat(64),generation:'1',checkpointRevision:'3'});
  await panel.run('confirm','recover');assert.equal(panel.state.phase,'recovered');assert.match(q('[data-checkpoint-status]').textContent,/without activating/);
}));

test('Lost confirmation and changed review context cannot replay or enable confirmation',()=>fixture(async({panel,parent,q,calls})=>{
  panel.state=checkpointState(state({phase:'reviewed',operation:'activate',confirmation:'confirm-a'}));parent.workspace.hass.callWS=async command=>{calls.push(command);throw Error('private-marker');};await panel.run('confirm','activate');assert.equal(panel.state,null);await panel.run('confirm','activate');assert.equal(calls.length,1);assert.doesNotMatch(q('[data-gateway-error]').textContent,/private-marker/);
  panel.state=checkpointState(state());q('[data-checkpoint-consent]').checked=true;parent.workspace.hass.callWS=async()=>state({phase:'reviewed',operation:'activate',confirmation:'confirm-b',history:'other'});await panel.run('review','activate');assert.equal(panel.state,null);assert.equal(q('[data-checkpoint-confirm]').hidden,true);
}));

test('Close and connection replacement fence late replies and clear consent',()=>fixture(async({panel,parent,q})=>{
  for(const close of [()=>{parent.generation++;panel.close();},()=>{parent.workspace.hass.connection={};}]){
    let resolve;parent.workspace.hass.callWS=()=>new Promise(yes=>{resolve=yes;});const operation=panel.run('inspect');close();resolve(state());await operation;assert.equal(panel.state,null);assert.equal(q('[data-checkpoint-consent]').checked,false);
  }
}));

test('Checkpoint metadata is text only, rejects malformed fields and exposes no seed action',()=>fixture(async({panel,parent,q})=>{
  parent.workspace.hass.callWS=async()=>state({origin:'<img src=synthetic>'});await panel.run('inspect');assert.ok(q('[data-checkpoint-details]').children.some(child=>child.textContent==='<img src=synthetic>'));
  for(const value of [null,{},state({digest:'bad'}),state({identityRevision:'0'}),state({generation:'01'}),state({pendingGeneration:'2'}),state({phase:'active',operation:'activate'}),{...state(),extra:true}])assert.throws(()=>checkpointState(value));
  panel.state=checkpointState(state({digest:null,history:null,identityRevision:null,generation:null,checkpointRevision:'0'}));panel.draw();assert.equal(q('[data-checkpoint-recover]').hidden,true);assert.equal(q('[data-checkpoint-activate]').hidden,true);assert.match(q('[data-checkpoint-status]').textContent,/First-use and migration are not available/);
}));
