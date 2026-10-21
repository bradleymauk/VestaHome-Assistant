import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {CategorySettingsPanel} from '../custom_components/vestahome/frontend/category-settings-panel.js';
import {SettingsInformation,diagnosticRows,detailRows} from '../custom_components/vestahome/frontend/settings-information.js';
import {UI_LABELS} from '../custom_components/vestahome/frontend/shared-labels.js';
import {SHARED_LINKS,PACKAGE_INFO} from '../custom_components/vestahome/frontend/settings-resources.js';

const deferred=()=>{let resolve;const promise=new Promise(done=>resolve=done);return {promise,resolve};};
function fixture(){
  const nodes=new Map();const node=()=>({textContent:'',value:'',children:[],replaceChildren(...children){this.children=children;},append(...children){this.children.push(...children);},querySelectorAll(){return [];}});
  const value=Object.create(CategorySettingsPanel.prototype);value.generation=0;value.busy=false;value.page={generation:'3',cursor:null,entries:[]};
  value.settings={dialog:{open:true},pageName:'categories'};value.workspace={isConnected:true,hass:{connection:{}},draft:{cells:['A']}};
  value.library={working:false,savedId:'saved',names:{normalize:name=>{if(!name.trim())throw {code:'invalid_library_name'};return name.trim();}},buttons(){},recordResult(){}};
  value.client=value.library.client={busy:false,unresolved:false,status:async()=>({state:'ready'}),page:async()=>({generation:'3',entries:[],next_cursor:null})};
  value.host={querySelectorAll:()=>[]};value.q=selector=>{if(!nodes.has(selector))nodes.set(selector,node());return nodes.get(selector);};value.draw=()=>{};
  const input=node();value.create={open:false,querySelector:selector=>selector==='input'?input:node(),querySelectorAll:()=>[],close(){this.open=false;}};
  return {value,nodes,input};
}
test('Category rename saves a normalized name through the same Library client, without changing the board',async()=>{
  const {value}=fixture(),calls=[],before=structuredClone(value.workspace.draft);
  value.client.mutate=async(command,args)=>{calls.push({command,args});return {status:'committed',references:[]};};
  await value.rename({id:'category-a',revision:'2'},'  Weather  ');
  assert.deepEqual(calls,[{command:'rename_category',args:{identity:'category-a',revision:'2',name:'Weather'}}]);
  assert.deepEqual(value.workspace.draft,before);assert.match(value.q('[data-category-status]').textContent,/Nothing was published/);
});
test('Saved is protected, invalid names never dispatch, and removal requires an explicit reviewed row',async()=>{
  const {value}=fixture();value.client.mutate=()=>assert.fail('No mutation is admitted');
  await value.rename({id:'saved',revision:'1'},'Changed');await value.rename({id:'a',revision:'1'},' ');
  assert.match(value.q('[data-category-error]').textContent,/1–80/);
  await value.remove({id:'a',revision:'1'},'delete');await value.reorder({id:'saved'},-1);
});
test('Add is explicit and delete captures the reviewed revision/generation/disposition',async()=>{
  const {value,input}=fixture(),calls=[];value.client.mutate=async(command,args)=>{calls.push({command,args});return {status:'committed',references:[]};};
  input.value='Test';await value.add();assert.equal(calls.length,0);
  value.create.open=true;await value.add();assert.equal(value.create.open,false);assert.deepEqual(calls[0],{command:'add_category',args:{name:'Test'}});
  value.removing='a';await value.remove({id:'a',revision:'7'},'keep');assert.deepEqual(calls[1],{command:'delete_category',args:{identity:'a',revision:'7',generation:'3',disposition:'keep'}});
});
test('Reorder reads the whole coherent permutation, leaves Saved last and rejects stale pages',async()=>{
  const {value}=fixture(),calls=[];value.library.savedId='saved';
  value.client.page=async()=>({generation:'3',entries:[{id:'a',revision:'1'},{id:'b',revision:'1'},{id:'saved',revision:'1'}],next_cursor:null});
  value.client.mutate=async(command,args)=>{calls.push({command,args});return {status:'committed',references:[]};};
  await value.reorder({id:'a'},1);assert.deepEqual(calls,[{command:'reorder_categories',args:{identities:['b','a','saved'],generation:'3'}}]);
  await value.reorder({id:'b'},1);assert.equal(calls.length,1);
  value.page.generation='2';await value.reorder({id:'a'},1);assert.equal(calls.length,1);assert.match(value.q('[data-category-error]').textContent,/Library changed/);
});
test('Category drag uses the same complete permutation and rejects a stale drag capture',async()=>{
  const {value}=fixture(),calls=[];value.client.page=async()=>({generation:'3',entries:[{id:'a',revision:'1'},{id:'b',revision:'1'},{id:'saved',revision:'1'}],next_cursor:null});
  value.client.mutate=async(command,args)=>{calls.push(args);return {status:'committed',references:[]};};
  await value.reorder({id:'b'},null,{target:'a',after:false,generation:'3'});assert.deepEqual(calls[0].identities,['b','a','saved']);
  await value.reorder({id:'b'},null,{target:'a',after:false,generation:'2'});assert.equal(calls.length,1);
});
test('Unconfirmed category actions block fresh mutations and never auto replay; only explicit original outcome/retry is available',async()=>{
  const {value}=fixture();let calls=0,reconciles=0,retries=0;
  value.client.mutate=async()=>{calls++;value.client.unresolved=true;value.client.pending={descriptor:{command:'rename_category'},phase:'unknown'};throw Error('synthetic private SQL/endpoint/key');};
  await value.rename({id:'a',revision:'1'},'Test');assert.equal(calls,1);assert.doesNotMatch(value.q('[data-category-error]').textContent,/private SQL/);
  await value.rename({id:'a',revision:'1'},'Again');assert.equal(calls,1);
  value.client.reconcile=async()=>{reconciles++;value.client.pending.phase='prepared';return {status:'pending'};};
  await value.outcome(false);assert.equal(reconciles,1);assert.equal(retries,0);
  value.client.retryOriginal=async()=>{retries++;value.client.unresolved=false;return {status:'committed',references:[]};};
  await value.outcome(true);assert.equal(retries,1);assert.equal(calls,1);
});
test('Closing/navigating/disconnecting fences late category replies but retains the in-flight shared owner',async()=>{
  for(const change of ['close','connection','page']){
    const {value}=fixture(),wait=deferred();let adopted=0;value.client.page=()=>wait.promise;value.draw=()=>adopted++;
    const reading=value.open();await Promise.resolve();await Promise.resolve();assert.equal(value.library.working,true);
    if(change==='close'){value.close();value.settings.dialog.open=false;}else if(change==='connection')value.workspace.hass={connection:{}};else value.settings.pageName='general';
    wait.resolve({generation:'4',entries:[],next_cursor:null});await reading;assert.equal(adopted,0);assert.equal(value.library.working,false);assert.equal(value.busy,false);
  }
});
test('Category actions share Library busy/unresolved admission rather than creating another client or queue',async()=>{
  const {value}=fixture();value.client.mutate=()=>assert.fail('Busy owner must not dispatch');value.library.working=true;
  await value.rename({id:'a',revision:'1'},'Test');assert.equal(value.library.working,true);
  const source=readFileSync(new URL('../custom_components/vestahome/frontend/category-settings-panel.js',import.meta.url),'utf8');
  assert.match(source,/this\.client=this\.library\.client/);assert.doesNotMatch(source,/new LibraryClient|localStorage|callWS|publish\(/);
});
test('Category rows render unsafe names as text, rename in the same row and protect Saved controls',()=>{
  const previous=Object.getOwnPropertyDescriptor(globalThis,'document');
  const node=()=>({dataset:{},children:[],append(...children){this.children.push(...children);},setAttribute(name,value){this[name]=value;}});
  globalThis.document={createElement:node};
  try{
    const {value}=fixture();value.draw=CategorySettingsPanel.prototype.draw;value.lock=()=>{};
    value.page={generation:'1',entries:[{id:'a',name:'<img src=synthetic>',active_count:'2',deleted_count:'1'},{id:'saved',name:'Saved',active_count:'0',deleted_count:'0'}]};
    value.draw();let rows=value.q('[data-category-rows]').children;assert.equal(rows.length,2);assert.equal(rows[0].children[0].textContent,'<img src=synthetic>');assert.equal(rows[0].draggable,true);assert.equal(rows[1].draggable,false);
    for(const button of rows[1].children[2].children)assert.ok(Object.hasOwn(button.dataset,'protected'));
    value.editing='a';value.draw();rows=value.q('[data-category-rows]').children;assert.equal(rows.length,2);assert.equal(rows[0].children[0].value,'<img src=synthetic>');
  }finally{if(previous)Object.defineProperty(globalThis,'document',previous);else delete globalThis.document;}
});
test('Diagnostics admits only fixed status labels and never reads private payloads or echoes arbitrary errors',()=>{
  const secret='synthetic-private-key-message-url';const state={publish_status:secret,readback_status:secret,history_status:secret,read_success:false,stale:true};
  Object.defineProperty(state,'current',{get(){assert.fail('No message payload reads');}});
  const rows=diagnosticRows({hass:{connection:{}},session:{state},libraryPanel:{client:{unresolved:true}},entryId:secret});
  assert.doesNotMatch(JSON.stringify(rows),new RegExp(secret));assert.ok(rows.some(([label,value])=>label==='Observation'&&value==='Stale'));
});
test('Diagnostic refresh uses only Library status, rejects late replies and redacts failure details',async()=>{
  const wait=deferred(),nodes=new Map(),value=Object.create(SettingsInformation.prototype),drawn=[];
  value.generation=0;value.busy=false;value.workspace={isConnected:true,hass:{connection:{}},libraryPanel:{client:{status:()=>wait.promise}}};
  value.settings={dialog:{open:true},pageName:'diagnostics',q:selector=>{if(!nodes.has(selector))nodes.set(selector,{textContent:''});return nodes.get(selector);}};value.draw=state=>drawn.push(state);
  const read=value.open();value.close();wait.resolve({state:'ready'});await read;assert.deepEqual(drawn,[undefined]);
  value.workspace.libraryPanel.client.status=async()=>{throw Error('synthetic private detail');};await value.open();
  assert.doesNotMatch(nodes.get('[data-diagnostics-status]').textContent,/private detail/);assert.equal(drawn.at(-1),'Unavailable');
});
test('Read-only detail rows use text nodes and About has pinned safe links plus the actual package version',()=>{
  const previous=Object.getOwnPropertyDescriptor(globalThis,'document'),nodes=[];
  globalThis.document={createElement:tag=>({tag,textContent:''})};
  try{detailRows({replaceChildren:(...children)=>nodes.push(...children)},[['<img src=synthetic>','<script>']]);assert.equal(nodes[0].textContent,'<img src=synthetic>');assert.equal(nodes[1].textContent,'<script>');}
  finally{if(previous)Object.defineProperty(globalThis,'document',previous);else delete globalThis.document;}
  const manifest=JSON.parse(readFileSync(new URL('../custom_components/vestahome/manifest.json',import.meta.url),'utf8'));assert.equal(PACKAGE_INFO.version,manifest.version);assert.equal(PACKAGE_INFO.documentation,manifest.documentation);
  assert.equal(SHARED_LINKS.VestaboardWebsiteUri,'https://www.vestaboard.com/');assert.equal(UI_LABELS.About,'About');assert.equal(UI_LABELS.Diagnostics,'Diagnostics');assert.equal(UI_LABELS.LibraryCategoriesHeading,'Categories');
});
test('Every new Settings label is generated, tabs follow WPF applicable order, and no fake release/log actions are added',()=>{
  for(const file of ['category-settings-panel.js','settings-information.js']){const source=readFileSync(new URL('../custom_components/vestahome/frontend/'+file,import.meta.url),'utf8');for(const [,name]of source.matchAll(/UI_LABELS\.([A-Za-z0-9_]+)/g))assert.equal(typeof UI_LABELS[name],'string',name);}
  const source=readFileSync(new URL('../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  assert.deepEqual([...source.matchAll(/data-page="([a-z]+)" aria-controls/g)].map(match=>match[1]),['boards','categories','general','diagnostics','about','scheduling']);
  for(const page of ['categories','diagnostics','about'])assert.ok(source.includes(`id="settings-${page}" role="tabpanel" aria-labelledby="settings-tab-${page}"`));
  const info=readFileSync(new URL('../custom_components/vestahome/frontend/settings-information.js',import.meta.url),'utf8');assert.match(info,/noopener noreferrer/);assert.doesNotMatch(info,/privacy\.html|clear.*log|download|fetch\(/i);
});
