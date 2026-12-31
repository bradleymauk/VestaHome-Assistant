import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {CategorySettingsPanel,reconcileCategoryRows} from '../../custom_components/vestahome/frontend/category-settings-panel.js';
import {SettingsInformation,diagnosticRows,detailRows,aboutHeaderBits,storageSize} from '../../custom_components/vestahome/frontend/settings-information.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {SHARED_LINKS,PACKAGE_INFO} from '../../custom_components/vestahome/frontend/settings-resources.js';
import {withRecordDom,recordNode} from './record-test-dom.mjs';

const deferred=()=>{let resolve;const promise=new Promise(done=>resolve=done);return {promise,resolve};};

test('Confirmed collection order moves retained nodes on either axis and respects reduced motion',()=>{
  for(const horizontal of [false,true])for(const reduced of [false,true]){
    const animations=[],root={activeElement:null};let focusCalls=0,moves=0;
    const host={children:[],getRootNode:()=>root,contains:node=>host.children.includes(node),ownerDocument:{defaultView:{matchMedia:()=>({matches:reduced})}},insertBefore(row,before){moves++;this.children=this.children.filter(item=>item!==row);this.children.splice(before?this.children.indexOf(before):this.children.length,0,row);root.activeElement=null;}};
    const make=()=>({isConnected:true,animate:frames=>animations.push(frames)});
    const a=make(),b=make();for(const row of [a,b]){row.getBoundingClientRect=()=>({top:host.children.indexOf(row)*40,left:host.children.indexOf(row)*230});row.focus=()=>{focusCalls++;root.activeElement=row;};}
    host.children=[a,b];root.activeElement=b;
    reconcileCategoryRows(host,[b,a],{horizontal});assert.deepEqual(host.children,[b,a]);assert.equal(moves,1);assert.equal(root.activeElement,b);assert.equal(focusCalls,1);assert.equal(animations.length,reduced?0:2);
    if(!reduced)assert.equal(animations[0][0].transform,`translate${horizontal?'X':'Y'}(${horizontal?230:40}px)`);
    reconcileCategoryRows(host,[b,a],{horizontal});assert.equal(moves,1);
  }
});

test('Category save rejection preserves the draft and marks its name invalid',async()=>{
  const {value}=fixture(),input={value:'Birthday',setAttribute(name,text){this[name]=text;},focus(){this.focused=true;}};
  value.editing='a';value.host.querySelectorAll=selector=>selector==='[data-category-id]'?[{dataset:{categoryId:'a'},querySelector:()=>input}]:[];
  value.client.mutate=async()=>{throw {code:'duplicate_category'};};
  await value.rename({id:'a',revision:'2'},input.value);
  assert.equal(value.editing,'a');assert.equal(input.value,'Birthday');assert.equal(input['aria-invalid'],'true');assert.equal(input.focused,true);assert.equal(value.q('[data-category-error]').textContent,UI_LABELS.LibraryCategoryNameExists);
});

test('About thumbnail uses WPF three-by-fifteen centered logical ABOUT without content or device reads',()=>{
  const bits=aboutHeaderBits({A:'A',B:'B',O:'O',U:'U',T:'T'});
  assert.equal(bits.length,45);assert.deepEqual(bits.slice(20,25),['A','B','O','U','T']);
  assert.equal(bits.filter(bit=>bit==='Blank').length,40);assert.ok(aboutHeaderBits({}).every(bit=>bit==='Blank'));
});
function fixture(){
  const nodes=new Map();const node=()=>({textContent:'',value:'',children:[],setAttribute(name,value){this[name]=value;},replaceChildren(...children){this.children=children;},append(...children){this.children.push(...children);},insertBefore(child,before){this.children=this.children.filter(item=>item!==child);const index=before?this.children.indexOf(before):this.children.length;this.children.splice(index,0,child);child.remove=()=>{this.children=this.children.filter(item=>item!==child);};},querySelectorAll(){return [];}});
  const value=Object.create(CategorySettingsPanel.prototype);value.generation=0;value.busy=false;value.page={generation:'3',cursor:null,entries:[]};
  value.settings={dialog:{open:true},pageName:'categories'};value.workspace={isConnected:true,hass:{connection:{}},draft:{cells:['A']}};
  value.library={working:false,savedId:'saved',names:{normalize:name=>{if(!name.trim())throw {code:'invalid_library_name'};return name.trim();}},buttons(){},recordResult(){}};
  value.client=value.library.client={owned:true,ownedPolicy:async()=>({collection:"library",policy_revision:"1",generation:"3",manage_categories:true}),busy:false,unresolved:false,status:async()=>({state:'ready'}),page:async()=>({generation:'3',entries:[],next_cursor:null})};
  value.host={querySelectorAll:()=>[]};value.q=selector=>{if(!nodes.has(selector))nodes.set(selector,node());return nodes.get(selector);};value.draw=()=>{};
  const input=node();value.create={open:false,querySelector:selector=>selector==='input'?input:node(),querySelectorAll:()=>[],close(){this.open=false;}};
  return {value,nodes,input};
}
test('Categories automatically read all metadata batches and adopt one list without paging controls',async()=>{
  const {value}=fixture(),calls=[],drawn=[],entries=Array.from({length:70},(_,id)=>({id:String(id),name:'Category '+id,active_count:0}));
  value.draw=()=>drawn.push(value.page.entries);
  value.client.page=async(command,options)=>{calls.push({command,...options});const start=Number(options.cursor||0);return {generation:'3',entries:entries.slice(start,start+32),next_cursor:start+32<entries.length?String(start+32):null};};
  await value.open();
  assert.deepEqual(calls.map(call=>call.cursor),[null,'32','64']);
  assert.ok(calls.every(call=>call.command==='page_categories'&&call.limit===32&&call.include_counts===true));
  assert.deepEqual(value.page.entries,entries);assert.equal(drawn.length,1);
  assert.equal(value.q('[data-category-rows]')['aria-busy'],'false');assert.equal(value.q('[data-category-status]').textContent,'');
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/category-settings-panel.js',import.meta.url),'utf8');
  assert.doesNotMatch(source,/data-category-first|data-category-next|First categories|More categories/);
});

test('Incomplete, mixed-generation, duplicate or looping category reads preserve existing rows without retrying',async()=>{
  for(const failure of ['network','generation','duplicate','cursor','empty']){
    const {value}=fixture(),original=value.page;let reads=0;
    value.draw=()=>assert.fail('Incomplete lists cannot replace existing rows');
    value.client.page=async()=>{reads++;if(reads===1)return {generation:'3',entries:[{id:'a'}],next_cursor:'next'};
      if(failure==='network')throw Error('synthetic private data');
      return {generation:failure==='generation'?'4':'3',entries:failure==='empty'?[]:[{id:failure==='duplicate'?'a':'b'}],next_cursor:failure==='cursor'||failure==='empty'?'next':null};};
    await value.open();assert.equal(reads,2);assert.equal(value.page,original);
    assert.ok(value.q('[data-category-error]').textContent);assert.doesNotMatch(value.q('[data-category-error]').textContent,/synthetic private data/);
    assert.equal(value.q('[data-category-status]').textContent,'');assert.equal(value.busy,false);
  }
});

test('Closing during a later category batch prevents adoption and further reads',async()=>{
  const {value}=fixture(),wait=deferred();let reads=0;
  value.draw=()=>assert.fail('Closed panel cannot adopt metadata');
  value.client.page=()=>{reads++;return reads===1?Promise.resolve({generation:'3',entries:[{id:'a'}],next_cursor:'next'}):wait.promise;};
  const loading=value.open();for(let step=0;step<10&&reads<2;step++)await Promise.resolve();
  assert.equal(reads,2);value.close();value.settings.dialog.open=false;
  wait.resolve({generation:'3',entries:[{id:'b'}],next_cursor:'later'});await loading;
  assert.equal(reads,2);assert.equal(value.page,null);assert.equal(value.busy,false);
});

test('Category display is not capped by the separate 5000-identity reorder request budget',async()=>{
  const {value}=fixture();let next=0;
  value.client.page=async()=>{const entries=Array.from({length:Math.min(32,5001-next)},()=>({id:String(next++)}));return {generation:'3',entries,next_cursor:next<5001?String(next):null};};
  await value.open();assert.equal(value.page.entries.length,5001);assert.equal(value.q('[data-category-error]').textContent,'');
});

test('Category rename saves a normalized name through the same Library client, without changing the board',async()=>{
  const {value}=fixture(),calls=[],before=structuredClone(value.workspace.draft);
  value.client.mutate=async(command,args)=>{calls.push({command,args});return {status:'committed',references:[]};};
  await value.rename({id:'category-a',revision:'2'},'  Weather  ');
  assert.deepEqual(calls,[{command:'rename_category',args:{identity:'category-a',revision:'2',name:'Weather'}}]);
  assert.deepEqual(value.workspace.draft,before);assert.equal(value.q('[data-category-status]').textContent,'');
});
test('Saved is protected, invalid names never dispatch, and removal requires an explicit reviewed row',async()=>{
  const {value}=fixture();value.client.mutate=()=>assert.fail('No mutation is admitted');
  await value.rename({id:'saved',revision:'1'},'Changed');await value.rename({id:'a',revision:'1'},' ');
  assert.match(value.q('[data-category-error]').textContent,/1–80/);
  await value.beginRemove({id:'saved',revision:'1'});await value.reorder({id:'saved'},-1);
});
test('Add is explicit and delete captures the reviewed revision/generation/disposition',async()=>{
  const {value,input}=fixture(),calls=[];value.client.mutate=async(command,args)=>{calls.push({command,args});return {status:'committed',references:[]};};
  input.value='Test';await value.add();assert.equal(calls.length,0);
  value.create.open=true;await value.add();assert.equal(value.create.open,false);assert.deepEqual(calls[0],{command:'add_category',args:{name:'Test'}});
  value.client.page=async()=>({generation:'3',entries:[{id:'a',revision:'7',name:'Test',active_count:'0'}],next_cursor:null});
  value.confirmRemoval=()=>assert.fail('An empty category needs no confirmation');await value.beginRemove({id:'a',revision:'7'});assert.deepEqual(calls[1],{command:'delete_category',args:{identity:'a',revision:'7',generation:'3',disposition:'keep'}});
});
test('Reorder reads the whole coherent permutation, leaves Saved last and rejects stale pages',async()=>{
  const {value}=fixture(),calls=[];value.library.savedId='saved';
  value.client.page=async()=>({generation:'3',entries:[{id:'a',revision:'1'},{id:'b',revision:'1'},{id:'saved',revision:'1'}],next_cursor:null});
  value.client.mutate=async(command,args)=>{calls.push({command,args});return {status:'committed',references:[]};};
  await value.open();
  await value.reorder({id:'a'},1);assert.deepEqual(calls,[{command:'reorder_categories',args:{identities:['b','a','saved'],generation:'3'}}]);
  await value.reorder({id:'b'},1);assert.equal(calls.length,1);
  value.client.mutate=async(_command,_args,options)=>{assert.equal(options.expectedGeneration,'3');throw {code:'stale_generation'};};await value.reorder({id:'a'},1);assert.equal(calls.length,1);assert.match(value.q('[data-category-error]').textContent,/Library changed/);
});
test('Category drag uses the same complete permutation and rejects a stale drag capture',async()=>{
  const {value}=fixture(),calls=[];value.client.page=async()=>({generation:'3',entries:[{id:'a',revision:'1'},{id:'b',revision:'1'},{id:'saved',revision:'1'}],next_cursor:null});
  value.client.mutate=async(command,args)=>{calls.push(args);return {status:'committed',references:[]};};
  await value.open();
  await value.reorder({id:'b'},null,{target:'a',after:false,generation:'3'});assert.deepEqual(calls[0].identities,['b','a','saved']);
  await value.reorder({id:'b'},null,{target:'a',after:false,generation:'2'});assert.equal(calls.length,1);
});
test('Unconfirmed category actions block fresh mutations and allow only original lookup',async()=>{
  const {value}=fixture();let calls=0,reconciles=0;
  value.client.mutate=async()=>{calls++;value.client.unresolved=true;value.client.pending={descriptor:{command:'rename_category'},phase:'unknown'};throw Error('synthetic private SQL/endpoint/key');};
  await value.rename({id:'a',revision:'1'},'Test');assert.equal(calls,1);assert.doesNotMatch(value.q('[data-category-error]').textContent,/private SQL/);
  await value.rename({id:'a',revision:'1'},'Again');assert.equal(calls,1);
  value.client.reconcile=async()=>{reconciles++;return {status:'pending'};};
  await value.outcome();assert.equal(reconciles,1);assert.equal(value.client.pending.phase,'unknown');
  assert.match(value.q('[data-category-status]').textContent,/Review the current Library/);
  value.client.reconcile=async()=>{reconciles++;value.client.unresolved=false;return {status:'committed',references:[]};};
  await value.outcome();assert.equal(reconciles,2);assert.equal(calls,1);
});
test('Closing, navigating or disconnecting retires Settings reads independently of the Library',async()=>{
  for(const change of ['close','connection','page']){
    const {value}=fixture(),wait=deferred();let adopted=0;value.client.page=()=>wait.promise;value.draw=()=>adopted++;
    const reading=value.open();await Promise.resolve();await Promise.resolve();assert.equal(value.busy,true);assert.equal(value.library.working,false);
    const owner={};value.library.workOwner=owner;value.library.working=true;
    if(change==='close'){value.close();value.settings.dialog.open=false;}else if(change==='connection')value.workspace.hass={connection:{}};else value.settings.pageName='general';
    wait.resolve({generation:'4',entries:[],next_cursor:null});await reading;assert.equal(adopted,0);
    assert.equal(value.library.workOwner,owner);assert.equal(value.library.working,true);assert.equal(value.busy,false);
  }
});
test('Category actions share Library busy/unresolved admission rather than creating another client or queue',async()=>{
  const {value}=fixture();value.client.mutate=()=>assert.fail('Busy owner must not dispatch');value.library.working=true;
  await value.rename({id:'a',revision:'1'},'Test');assert.equal(value.library.working,true);
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/category-settings-panel.js',import.meta.url),'utf8');
  assert.match(source,/this\.client=this\.library\.client/);assert.doesNotMatch(source,/new LibraryClient|localStorage|callWS|publish\(/);
});
test('Category rows render unsafe names as text, rename in the same row and omit Saved entirely',()=>{
  const previous=Object.getOwnPropertyDescriptor(globalThis,'document');
  const node=()=>({dataset:{},children:[],classList:{add(){}},append(...children){this.children.push(...children);},setAttribute(name,value){this[name]=value;}});
  globalThis.document={createElement:node};
  try{
    const {value}=fixture();value.draw=CategorySettingsPanel.prototype.draw;value.lock=()=>{};
    value.page={generation:'1',entries:[{id:'a',name:'<img src=synthetic>',active_count:'2',deleted_count:'1'},{id:'saved',name:'Saved',active_count:'0',deleted_count:'0'}]};
    value.draw();let rows=value.q('[data-category-rows]').children;assert.equal(rows.length,1);assert.equal(rows[0].children[1].textContent,'<img src=synthetic>');assert.equal(rows[0].children[2].textContent,'2');assert.equal(rows[0].draggable,true);assert.equal(rows.some(row=>row.dataset.categoryId==='saved'),false);assert.equal(value.page.entries.length,2);
    const [edit,remove]=rows[0].children[3].children;
    assert.match(edit.innerHTML,/viewBox="0 0 24 24" aria-hidden="true"/);assert.match(remove.innerHTML,/viewBox="0 0 24 24" aria-hidden="true"/);
    assert.equal(edit['aria-label'],UI_LABELS.LibraryCategoryEdit+' — <img src=synthetic>');assert.equal(remove.title,'delete — <img src=synthetic>');
    assert.doesNotMatch(edit.innerHTML+remove.innerHTML,/<img/);
    value.editing='a';value.draw();rows=value.q('[data-category-rows]').children;assert.equal(rows.length,1);assert.equal(rows[0].children[1].value,'<img src=synthetic>');assert.deepEqual(rows[0].children[3].children.map(button=>button.textContent),['cancel','save']);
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
  value.workspace.libraryPanel.client.status=async()=>({state:'ready'});await value.open();assert.equal(nodes.get('[data-diagnostics-status]').textContent,'');assert.equal(drawn.at(-1),'ready');
});
test('Data diagnostics use decimal units and discard a reply after authority changes',async()=>{
  assert.equal(storageSize(5_452_595),'5.45 mb');
  assert.equal(storageSize(115_343),'115.3 kb');
  assert.equal(storageSize(0),'0.0 kb');
  assert.equal(storageSize(null),'Unavailable');
  const wait=deferred(),button={},drawn=[],requests=[];
  const value=Object.create(SettingsInformation.prototype);
  const user={id:'admin',is_admin:true};
  value.activeTab='data';
  value.workspace={isConnected:true,hass:{connection:{},user,callWS:message=>{requests.push(message);return wait.promise;}}};
  value.settings={dialog:{open:true},pageName:'diagnostics',q:()=>button};
  value.drawData=(data,status)=>drawn.push({data,status});
  const first=value.refreshData();
  await value.refreshData();
  assert.deepEqual(requests,[{type:'vestahome/library',action:'storage_diagnostics'}]);
  value.workspace.hass.user={id:'other',is_admin:false};
  wait.resolve({total_bytes:123});await first;
  await value.refreshData();
  assert.equal(requests.length,1);
  assert.equal(drawn.length,1);
  assert.equal(button.disabled,false);
});
test('Data diagnostics use a friendly snapshot date and retain the precise time',()=>withRecordDom(()=>{
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const value=Object.create(SettingsInformation.prototype);value.settings={q};
  const captured=new Date(),timestamp=q('[data-diagnostics-captured]');
  const stores={library:1000,publication:2000,attribution:3000,settings:4000,roles:5000};
  const versions={library:0,publication:27,attribution:4,settings:'missing',roles:null};
  value.drawData({captured_at:captured.toISOString(),stores,versions});
  assert.deepEqual(q('[data-diagnostics-schema]').children.map(row=>row.children[1].textContent),
    ['0','27','4','Not created','Unavailable']);
  const sizes=q('[data-diagnostics-stores]').children.map(row=>row.children[1].textContent);
  assert.deepEqual(sizes.sort(),Object.values(stores).map(size=>storageSize(size)).sort());
  assert.match(timestamp.textContent,/^Snapshot at Today, /);
  assert.equal(timestamp.title,captured.toLocaleString());
  value.drawData(null,'Unavailable');
  assert.equal(timestamp.textContent,'Unavailable');
  assert.equal(timestamp.title,'');
}));
test('Data and Schema share one administrator snapshot and clear it on permission loss',()=>withRecordDom(async()=>{
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const value=Object.create(SettingsInformation.prototype),calls=[];
  const user={is_admin:true,id:'admin'};
  value.workspace={isConnected:true,hass:{user,connection:{},callWS:async message=>{
    calls.push(message);return {versions:{library:calls.length}};
  }}};
  value.settings={q,dialog:{open:true},pageName:'diagnostics'};
  value.tabs=['connection','data','schema'].map(name=>({id:name,dataset:{diagnosticsTab:name}}));
  value.panelFor=tab=>q(tab.id);value.tabNavigation={sync(){}};value.draw=()=>{};
  const library=()=>q('[data-diagnostics-schema]').children[0].children[1].textContent;
  value.show();value.select('schema');await Promise.resolve();
  assert.equal(library(),'1');
  value.select('data');value.select('schema');assert.equal(calls.length,1);
  await value.refreshData();assert.equal(library(),'2');
  user.is_admin=false;value.syncAuthority();value.select('schema');
  assert.equal(value.activeTab,'connection');assert.equal(library(),'Unavailable');
  assert.ok(value.tabs.slice(1).every(tab=>tab.hidden));assert.equal(calls.length,2);
}));
test('Read-only detail rows use text nodes and About has pinned safe links plus the actual package version',()=>{
  const previous=Object.getOwnPropertyDescriptor(globalThis,'document'),nodes=[];
  globalThis.document={createElement:tag=>({tag,textContent:''})};
  try{detailRows({replaceChildren:(...children)=>nodes.push(...children)},[['<img src=synthetic>','<script>']]);assert.equal(nodes[0].textContent,'<img src=synthetic>');assert.equal(nodes[1].textContent,'<script>');}
  finally{if(previous)Object.defineProperty(globalThis,'document',previous);else delete globalThis.document;}
  const manifest=JSON.parse(readFileSync(new URL('../../custom_components/vestahome/manifest.json',import.meta.url),'utf8'));assert.equal(PACKAGE_INFO.version,manifest.version);assert.equal(PACKAGE_INFO.documentation,manifest.documentation);
  assert.equal(SHARED_LINKS.VestaboardWebsiteUri,'https://www.vestaboard.com/');assert.equal(UI_LABELS.About,'About');assert.equal(UI_LABELS.Diagnostics,'Diagnostics');assert.equal(UI_LABELS.LibraryCategoriesHeading,'Categories');
});
test('Rendered About links retain separate-tab isolation after sharing their DOM owner',()=>withRecordDom(()=>{
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const letters=Object.fromEntries([...'ABOUT'].map(letter=>[letter,letter]));
  const settings={q,dialog:recordNode('dialog'),workspace:{libraryPanel:{client:{unresolved:false}},capabilities:{glyphs:letters,display:letters}}};
  new SettingsInformation(settings);
  const thumbnail=q('[data-about-board]');
  assert.equal(thumbnail.getAttribute('data-note-preview-frame'),'');
  assert.equal(thumbnail.getAttribute('data-flagship-preview'),null);
  assert.equal(thumbnail.children.map(cell=>cell.textContent||' ').join(''),' '.repeat(20)+'ABOUT'+' '.repeat(20));
  const links=q('[data-about-links]').children;
  assert.equal(links.length,4);
  assert.deepEqual(links.map(link=>link.href),[PACKAGE_INFO.documentation,PACKAGE_INFO.issue_tracker,'mailto:'+SHARED_LINKS.SupportEmail,SHARED_LINKS.VestaboardWebsiteUri]);
  for(const link of links){assert.equal(link.tag,'a');assert.equal(link.target,'_blank');assert.equal(link.rel,'noopener noreferrer');assert.equal(link.children.length,0);}
}));

test('Every new Settings label is generated, tabs follow WPF applicable order, and no fake release/log actions are added',()=>{
  for(const file of ['category-settings-panel.js','settings-information.js']){const source=readFileSync(new URL('../../custom_components/vestahome/frontend/'+file,import.meta.url),'utf8');for(const [,name]of source.matchAll(/UI_LABELS\.([A-Za-z0-9_]+)/g))assert.equal(typeof UI_LABELS[name],'string',name);}
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  assert.deepEqual([...source.matchAll(/data-page="([a-z-]+)" aria-controls/g)].map(match=>match[1]),['boards','categories','scheduling','general','customization','diagnostics','home-assistant','vestahome','about']);
  assert.equal((source.match(/class="settings-navigation-divider" role="presentation"/g)||[]).length,3);
  assert.match(source,/data-gateway-management/);
  const gateway=readFileSync(new URL('../../custom_components/vestahome/frontend/gateway-management-panel.js',import.meta.url),'utf8');assert.match(gateway,/Computer connections are unavailable/);
  for(const page of ['categories','diagnostics','about'])assert.ok(source.includes(`id="settings-${page}" role="tabpanel" aria-labelledby="settings-tab-${page}"`));
  const info=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-information.js',import.meta.url),'utf8');assert.match(info,/externalLink/);assert.doesNotMatch(info,/privacy\.html|clear.*log|download|fetch\(/i);
});
