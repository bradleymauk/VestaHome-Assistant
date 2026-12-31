import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {TemplatePanel} from '../../custom_components/vestahome/frontend/template-panel.js';

const board={id:'00000000-0000-4000-8000-000000000001',revision:'2',name:'Saved check',is_original:false,trashed:true,message:{synthetic:true}};
const template={id:'warm-welcome',revision:'2',name:'Warm welcome',is_template:true};
const state=()=>({state:'ready',store_id:'00000000-0000-4000-8000-000000000002',generation:'1',entries:[{id:template.id,revision:'2',hidden:true,purged:false}],catalog:[{id:template.id,name:template.name}]});
function node(){return {textContent:'',open:false,classList:{add(){},remove(){}},append(...rows){this.children=[...(this.children||[]),...rows];},replaceChildren(...rows){this.children=rows;},setAttribute(key,value){this[key]=value;},showModal(){this.open=true;},close(){this.open=false;},focus(){}};}
function fixture(){
  const nodes=new Map(),q=key=>{if(!nodes.has(key))nodes.set(key,node());return nodes.get(key);},events=[];
  const owner=Object.assign(Object.create(LibraryPanel.prototype),{buttons(){},workspace:{isConnected:true},working:false,library:{open:true,dataset:{},querySelector:q,querySelectorAll:()=>[]},view:'deleted',pageEntries:[board],pageScope:{authority:{collection:'library',policy_revision:'1'},generation:'3',category_id:null},deletedSelection:new Set(),client:{owned:true,ownedPolicy:async()=>({collection:'library',policy_revision:'1',generation:'3'}),unresolved:false,page:async()=>({generation:'3'}),get:async()=>board},run:async(_dialog,action)=>action(()=>{}),board(){}});
  const value=Object.assign(Object.create(TemplatePanel.prototype),{owner,state:state(),deleted:{querySelector:q,querySelectorAll:()=>[]},client:{pending:null,status:async()=>state(),change:()=>assert.fail('Review must not write')},mixed:{mutate:async args=>{events.push(args);return {affected:'2'};}},recoveryDialog:{querySelector:q,setAttribute(){},showModal(){this.open=true;},close(){this.open=false;}}});owner.templates=value;
  value.finishRecovery=async result=>events.push(result);return {owner,value,events,nodes};
}
async function withDocument(action){const previous=globalThis.document;globalThis.document={createElement:()=>node()};try{await action();}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}}

test('Active Deleted selection is board-only while deferred recovery owners remain testable',async()=>{
  const {owner}=fixture();await owner.selectDeletedItem(board);assert.deepEqual([...owner.deletedSelection],[board.id]);
  await owner.selectDeletedItem(template,{ctrlKey:true});assert.deepEqual([...owner.deletedSelection],[board.id]);
});

test('Deferred template metadata cannot be admitted into the active Deleted selection',async()=>{
  const {owner,value}=fixture();value.client.status=()=>assert.fail('Deferred UI must not read Templates');await owner.selectDeletedItem(template);assert.deepEqual([...owner.deletedSelection],[]);
});

test('Mixed review captures exact names and descriptors without mutation; submission uses that frozen snapshot',()=>withDocument(async()=>{
  const {owner,value,events,nodes}=fixture();owner.deletedSelection=new Set([board.id,template.id]);await value.openRecovery(false);assert.deepEqual(events,[]);assert.equal(value.recoveryDialog.open,true);assert.equal(owner.focusAfterElement,nodes.get('[data-mixed-cancel]'));
  const capture=value.recoveryCapture;assert.deepEqual(capture.arguments.board_ids,[board.id]);assert.deepEqual(capture.arguments.template_ids,[template.id]);assert.ok(Object.isFrozen(capture.arguments.board_ids));assert.deepEqual(nodes.get('[data-mixed-review-list]').children.map(row=>row.textContent),['Saved check · saved board','Warm welcome · template']);owner.deletedSelection.clear();await value.submitRecovery();assert.equal(events[0],capture.arguments);assert.deepEqual(events[1],{affected:'2'});assert.equal(value.recoveryDialog.open,false);
}));

test('Permanent mixed review keeps confirmation in its exact descriptor and never purges on open',()=>withDocument(async()=>{
  const {owner,value,events,nodes}=fixture();owner.deletedSelection=new Set([board.id,template.id]);await value.openRecovery(true);assert.equal(value.recoveryCapture.arguments.command,'purge');assert.equal(value.recoveryCapture.arguments.confirm,true);assert.match(nodes.get('[data-mixed-description]').textContent,/cannot be recovered/);assert.equal(events.length,0);value.recoveryDialog.close();assert.equal(events.length,0);
}));

test('Shared review rejects off-page selections and stale board generations before showing a dialog',()=>withDocument(async()=>{
  for(const mode of ['off-page','stale']){const {owner,value}=fixture();owner.deletedSelection=new Set([board.id,template.id]);if(mode==='off-page')owner.deletedSelection.add('not-admitted');else owner.client.page=async()=>({generation:'4'});await assert.rejects(value.openRecovery(false));assert.notEqual(value.recoveryDialog.open,true);}
}));

test('Unknown mixed outcomes block ordinary Library mutations without creating an unrelated receipt',async()=>{
  const client=new LibraryClient(new Set(['Blank']));client.owned=true;client.externalPending=()=>true;client.transport=()=>assert.fail('Unknown mixed action must block new Library writes');assert.equal(client.unresolved,true);await assert.rejects(client.mutate('delete',{identity:board.id,revision:'2'}),{code:'library_action_pending'});client.externalPending=()=>false;assert.equal(client.unresolved,false);
});

test('Template-only selection uses one original template receipt, not an empty mixed board operation',()=>withDocument(async()=>{
  const {owner,value,events}=fixture();owner.deletedSelection=new Set([template.id]);value.client.change=async(_state,command,ids,options)=>{events.push({command,ids,options});return {generation:'2'};};value.mixed.mutate=()=>assert.fail('No empty mixed batch');await value.openRecovery(false);await value.submitRecovery();assert.deepEqual(events[0],{command:'restore',ids:[template.id],options:{confirm:false}});assert.deepEqual(events[1],{affected:'1'});
}));

test('Committed recovery does not become an unknown action when only display refresh fails',async()=>{
  const {owner,value,nodes}=fixture();owner.clearSelection=()=>owner.deletedSelection.clear();owner.categories=async()=>{throw new Error('Synthetic display failure');};await TemplatePanel.prototype.finishRecovery.call(value,{affected:'2'},()=>{});assert.match(nodes.get('[data-error]').textContent,/committed/);assert.match(nodes.get('[data-error]').textContent,/do not repeat/);
});

test('Restore all bundled captures both fixed registries across categories, excluding user saves and purged starters',()=>withDocument(async()=>{
  const {owner,value,events,nodes}=fixture();owner.client.catalog=true;owner.pageScope.category_id='other-category';owner.deletedSelection=new Set([board.id]);
  const original={id:board.id,revision:'3',name:'Color field',is_original:true},calls=[];
  owner.client.deletedOriginals=async()=>{calls.push('originals');return {generation:'3',entries:[original]};};owner.client.page=async(op,args)=>{calls.push({op,args});return {generation:'3'};};
  value.client.status=async initialize=>{assert.notEqual(initialize,true);calls.push('templates');return {...state(),entries:[...state().entries,{id:'birthday-greeting',revision:'3',hidden:true,purged:true}],catalog:[...state().catalog,{id:'birthday-greeting',name:'Birthday'}]};};
  await value.openBundled();assert.deepEqual(calls,['originals','templates',{op:'page_items',args:{trashed:true,limit:1}}]);assert.deepEqual(value.recoveryCapture.arguments.board_ids,[original.id]);assert.deepEqual(value.recoveryCapture.arguments.template_ids,[template.id]);assert.equal(value.recoveryCapture.bundled,true);assert.match(nodes.get('[data-mixed-title]').textContent,/all bundled/);assert.match(nodes.get('[data-mixed-description]').textContent,/active saved replacements/);assert.deepEqual(nodes.get('[data-mixed-review-list]').children.map(row=>row.textContent),['Color field · bundled original','Warm welcome · template']);assert.deepEqual(events,[]);
  await value.submitRecovery();assert.equal(events[0].command,'restore');assert.equal(events[0].confirm,false);
}));

test('Global bundled restore fails closed when either registry cannot be read or changes during capture',()=>withDocument(async()=>{
  for(const mode of ['templates-unavailable','library-changed','session-changed']){
    const {owner,value}=fixture();owner.client.catalog=true;owner.client.deletedOriginals=async()=>({generation:'3',entries:[{...board,is_original:true}]});value.client.status=async()=>{if(mode==='templates-unavailable')throw new Error('Synthetic unavailable');return state();};owner.client.page=async()=>({generation:mode==='library-changed'?'4':'3'});if(mode==='session-changed')owner.run=async(_dialog,action)=>action(()=>{throw new Error('obsolete');});
    await assert.rejects(value.openBundled());assert.notEqual(value.recoveryDialog.open,true);assert.equal(value.recoveryCapture,undefined);
  }
}));

test('Graphics-only bundled review uses one Library receipt and never initializes template storage',()=>withDocument(async()=>{
  const {owner,value,events}=fixture();owner.client.catalog=true;owner.client.deletedOriginals=async()=>({generation:'3',entries:[{...board,is_original:true}]});value.client.status=async()=>({state:'uninitialized',catalog:[]});value.mixed.mutate=()=>assert.fail('No empty template batch');owner.mutation=async(command,args)=>{events.push({command,args});return {affected:'1'};};await value.openBundled();await value.submitRecovery();assert.deepEqual(events[0],{command:'restore_selected',args:{identities:[board.id],generation:'3'}});
}));

test('Template-only global restore works with a legacy Library without catalog queries',()=>withDocument(async()=>{
  const {owner,value,events}=fixture();owner.client.catalog=false;owner.client.deletedOriginals=()=>assert.fail('Legacy store must not load a catalog');value.client.change=async(_state,command,ids,options)=>{events.push({command,ids,options});return {generation:'2'};};await value.openBundled();await value.submitRecovery();assert.deepEqual(events[0],{command:'restore',ids:[template.id],options:{confirm:false}});
}));

test('An empty global bundled snapshot reports a no-op without a dialog, reservation or file creation',()=>withDocument(async()=>{
  const {owner,value,nodes,events}=fixture();owner.client.catalog=true;owner.client.deletedOriginals=async()=>({generation:'3',entries:[]});value.client.status=async()=>({state:'uninitialized',catalog:[]});await value.openBundled();assert.match(nodes.get('[data-status]').textContent,/No deleted bundled items/);assert.notEqual(value.recoveryDialog.open,true);assert.equal(value.recoveryCapture,undefined);assert.deepEqual(events,[]);
}));
