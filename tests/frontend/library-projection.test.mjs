import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {navigationRoot} from './library-test-dom.mjs';

// Metadata/control routing only; not a browser or installed HA verification.
function fixture(catalog=true) {
  const calls=[],nodes=new Map(),tabs=['saved','boards','deleted'].map(view=>({dataset:{view},setAttribute(){}}));
  const select={value:'',options:[],replaceChildren(...values){this.options=values;},get selectedOptions(){return this.options.filter(option=>option.value===this.value);}};
  const library={open:true,querySelector:key=>{if(key==='[data-category]')return select;if(!nodes.has(key))nodes.set(key,{style:{},replaceChildren(){}});return nodes.get(key);},querySelectorAll:()=>tabs};
  const category=()=>({id:'category',name:'Birthday',revision:'1',category_id:null});
  const item={id:'user',name:'Saved board',revision:'1',category_id:'category',...(catalog?{is_original:false}:{})};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{workspace:{isConnected:true},library,view:'saved',savedId:'saved',categoryUsersOnly:false,categoryPage:{generation:'9'},client:{owned:true,ownedPolicy:async()=>({collection:'library',policy_revision:'1',generation:'9'}),catalog,
    async boardDetails(entries){return entries.map(entry=>({...entry,trashed:false,hidden:false,purged:false}));},
    async page(op,options){calls.push({op,options});const users=options.users_only===true,active=users?'1':'31';return op==='page_items'?{generation:'9',entries:options.trashed?[]:[...(catalog&&!users?[{...item,id:'original',is_original:true}]:[]),item],next_cursor:null}:{generation:'9',entries:[{...category(),active_count:active,deleted_count:'0'}],next_cursor:null,counts:{active,deleted:'0',saved_active:'0',saved_deleted:'0'}};}}});
  value.drawCategoryRail=()=>{};value.clearSelection=()=>{value.selected=null;};value.drawItems=async()=>{};value.mutation=()=>assert.fail('Read-only projection');
  navigationRoot(library);return {value,calls,library};
}
async function options(operation) {
  const previous=globalThis.Option;globalThis.Option=class {constructor(text,value){this.textContent=text;this.value=value;}};
  try{await operation();}finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
}

test('Tab switching reloads counts for the requested projection even when generation has not changed',()=>options(async()=>{
  const {value,calls}=fixture();
  await value.items(null,()=>{});assert.deepEqual(value.pageEntries.map(entry=>entry.id),['user']);assert.equal(value.pageScope.users_only,true);assert.equal(value.categoryPage.counts.active,'1');
  assert.equal(calls[0].options.users_only,true);assert.equal(calls[1].options.users_only,true);
  assert.equal(calls[0].options.include_details,true);assert.equal(calls[1].options.include_details,undefined);
  calls.length=0;value.view='boards';await value.items(null,()=>{});assert.deepEqual(value.pageEntries.map(entry=>entry.id),['original','user']);assert.equal(value.categoryPage.counts.active,'31');assert.equal(value.categoryUsersOnly,false);assert.equal(calls.length,2);assert.equal(calls.every(call=>call.options.users_only===undefined),true);
  assert.equal(calls.every(call=>call.options.include_details===undefined),true);
  value.view='saved';await value.items(null,()=>{});calls.length=0;value.view='deleted';await value.items(null,()=>{});assert.equal(value.pageScope.trashed,true);assert.equal(calls.every(call=>call.options.users_only===undefined),true);assert.deepEqual(calls.map(call=>call.op),['page_items','page_categories']);
}));

test('Changing Library tabs removes an invisible category filter before the Deleted read',async()=>{
  const {value,library}=fixture();value.view='boards';library.querySelector('[data-category]').value='color-only';let read=0;
  value.run=async(_root,operation)=>operation(()=>{});value.items=async()=>{read++;assert.equal(value.view,'deleted');assert.equal(library.querySelector('[data-category]').value,'');};
  await value.switchLibraryView('deleted');assert.equal(read,1);await value.switchLibraryView('deleted');assert.equal(read,1);
});

test('Returning from Rotations rebuilds a Color Field-only Boards carousel',async()=>{
  const {value,library}=fixture();value.view='boards';value.galleryRotationActive=true;value.rotation={active:false};
  library.querySelector('[data-category]').value='color-only';let reads=0;
  value.run=async(_root,operation)=>operation(()=>{});
  value.items=async()=>{reads++;assert.equal(library.querySelector('[data-category]').value,'color-only');value.galleryRotationActive=false;};
  await value.switchLibraryView('boards');assert.equal(reads,1);
  await value.switchLibraryView('boards');assert.equal(reads,1);
});

test('A held tab read cannot own layout after a newer view starts',async()=>{
  const {value,library}=fixture();
  const reads=new Map(),resets=[],layouts=[],railStages=[];
  value.view='boards';
  value.run=(_dialog,operation)=>operation(()=>{});
  value.navigateLibraryItems=()=>new Promise(resolve=>reads.set(value.view,resolve));
  value.recordRotations={resetNavigation:()=>resets.push(value.view),active:()=>false};
  value.libraryLayout={view:view=>layouts.push(view)};
  value.categoryRail={beginView:view=>railStages.push(view)};
  const saved=value.switchLibraryView('saved'),deleted=value.switchLibraryView('deleted');
  assert.deepEqual(resets,['saved','deleted']);
  assert.deepEqual(layouts,['saved','deleted']);
  assert.deepEqual(railStages,['saved','deleted']);
  reads.get('saved')();
  await saved;
  assert.equal(value.view,'deleted');
  assert.equal(library.dataset.librarySwitching,'true');
  reads.get('deleted')();
  await deleted;
  assert.equal(library.dataset.librarySwitching,undefined);
});

test('The Library presents the active product title on every opening',()=>{
  const {value,library}=fixture();
  const shown=[];
  Object.assign(value,{libraryProductTitle:{},epoch:0,cancelLibraryHover(){},closeLibraryContext(){},closeInlineCategory(){},closeInlineSaved(){},buttons(){},
    getDialogLifecycle(){return {present:dialog=>{assert.equal(dialog,library);shown.push(this.libraryProductTitle.textContent);}};}});
  library.querySelectorAll=()=>[];
  for(const product of [null,'Note',null]){
    value.client={product};
    value.show(library);
  }
  assert.deepEqual(shown,['Flagship','Note','Flagship']);
});

for(const view of ['saved','deleted'])test(`${view} publishes its verified category rail without waiting for the rows`,async()=>{
  const {value}=fixture();value.view=view;
  const held=Promise.withResolvers(),events=[];
  value.pageScope={category_id:null};value.pageEntries=[];
  value.drawCategoryRail=ready=>events.push(ready?'rail':'pending');
  value.drawItems=()=>{events.push('rows');return held.promise;};
  const pending=value.publishBoardWindow(()=>{});
  assert.deepEqual(events,['rail','rows']);
  held.resolve();
  await pending;
  assert.deepEqual(events,['rail','rows']);
});

for(const product of ['Note','Flagship'])test(product+' Save opens directly and rejects a replaced editor before category admission',async()=>{
  const {value,library}=fixture();
  library.open=false;
  const calls=[],pending=Promise.withResolvers();
  const client={owned:true,hass:{},product,connect(){}};
  const draft={product,revision:1,message:()=>({bits:[product]})};
  Object.assign(value.workspace,{draft,stopPreview(){},selectedBoard:{canBrowse:true}});
  Object.assign(value,{client:{hass:{}},clients:new Map([[product,client]]),save:{open:false},
    run:(_dialog,action)=>action(()=>{}),presentSave(capture){this.capture=capture;calls.push('present');return true;},
    admitted:(_check,current)=>{assert.equal(current,client);return pending.promise;},
    categories:async()=>calls.push('categories'),
    openLibrary:()=>assert.fail('Editor Save must not enter Library browsing')});
  const saving=value.openSave();
  assert.deepEqual(calls,['present']);
  value.workspace.draft={...draft};
  pending.resolve();
  await assert.rejects(saving,{code:'library_session_changed'});
  assert.deepEqual(calls,['present']);
  await value.openSave();
  assert.deepEqual(calls,['present','present','categories']);
});

test('Changing Library tabs clears previous operation status before reading the next view',async()=>{
  for(const source of ['boards','deleted'])for(const destination of ['boards','deleted']){
    if(source===destination)continue;
    const {value,library}=fixture();value.view=source;const status=library.querySelector('[data-status]');status.textContent='Move/order saved. Nothing was published.';
    value.run=async(_root,operation)=>operation(()=>{});let release;const gate=new Promise(resolve=>release=resolve);
    value.items=async()=>{assert.equal(status.textContent,'');await gate;};
    const switching=value.switchLibraryView(destination);assert.equal(status.textContent,'');assert.equal(value.view,destination);
    release();await switching;assert.equal(status.textContent,'');
  }
});

test('Blocked, invalid or same-tab navigation preserves pending operation feedback',async()=>{
  for(const mode of ['working','unresolved','same','invalid']){
    const {value,library}=fixture();value.view='boards';value.working=mode==='working';value.client.unresolved=mode==='unresolved';
    const status=library.querySelector('[data-status]');status.textContent='Check original outcome before continuing.';
    value.run=()=>assert.fail('Blocked navigation must not dispatch or clear feedback');
    await value.switchLibraryView(mode==='same'?'boards':mode==='invalid'?'unknown':'saved');
    assert.equal(status.textContent,'Check original outcome before continuing.');assert.equal(value.view,'boards');
  }
});

test('Navigation retains previous pixels but invalidates targets while loading; failure removes stale rows',async()=>{
  for(const mode of ['success','failed']){
    const {value,library}=fixture();let release;const gate=new Promise(resolve=>release=resolve),items=library.querySelector('[data-items]'),old={id:'previous-row'},layout=[];
    items.children=[old];items.replaceChildren=function(...children){this.children=children;};value.pageEntries=[old];value.pageScope={authority:{collection:'library',policy_revision:'1'},generation:'8'};value.galleryReady=true;
    value.libraryLayout={view:view=>layout.push(view)};value.client.page=async()=>{await gate;if(mode==='failed')throw Object.assign(new Error('synthetic'),{code:'library_unavailable'});return {generation:'9',entries:[],next_cursor:null};};
    value.categoryPage={generation:'9'};value.categoryUsersOnly=true;value.drawItems=async()=>items.replaceChildren({id:'new-row'});
    const loading=value.items(null,()=>{});await Promise.resolve();assert.deepEqual(items.children,[old]);assert.equal(value.pageScope,null);assert.equal(value.pageEntries.length,0);assert.equal(value.galleryReady,false);assert.equal(library.dataset.libraryLoading,'true');assert.deepEqual(layout,[]);
    release();if(mode==='failed'){await assert.rejects(loading,{code:'library_unavailable'});assert.deepEqual(items.children,[]);assert.equal(value.pageScope,null);}else{await loading;assert.deepEqual(items.children,[{id:'new-row'}]);assert.deepEqual(layout,['saved']);}
    assert.equal(library.dataset.libraryLoading,'false');assert.equal(library.attributes['aria-busy'],undefined);
  }
});

test('Legacy Saved does not send catalog-only flags, while a stale count projection cannot be adopted',()=>options(async()=>{
  const legacy=fixture(false);await legacy.value.items(null,()=>{});assert.equal(legacy.calls.every(call=>call.options.users_only===undefined),true);
  const {value}=fixture();value.readCatalogCategories=async()=>({generation:'8',entries:[]});
  await assert.rejects(value.items(null,()=>{}),{code:'stale_page'});assert.deepEqual(value.pageEntries,[]);assert.equal(value.pageScope,null);
}));

test('Saved context and inline-edit admission probes keep the captured user-only projection',async()=>{
  const {value,calls}=fixture(),row={isConnected:true},item={id:'user',revision:'1',category_id:'category',is_original:false,trashed:false};
  Object.assign(value,{workspace:{isConnected:true},epoch:1,librarySession:2,pageScope:{generation:'9',category_id:null,users_only:true},categoryPage:{generation:'9'}});
  value.client.get=async(_id,op)=>op==='get_category'?{id:'category',revision:'1'}:item;
  for(const kind of ['item','category']){
    const target={...item,kind,id:kind==='item'?'user':'category',revision:'1',row,epoch:1,session:2,view:'saved',generation:'9',scope:null,users_only:true};
    await value.readLibraryContext(target,()=>{});assert.equal(calls.at(-1).options.users_only,true);
    await assert.rejects(value.readLibraryContext({...target,users_only:false},()=>{}),{code:'stale_generation'});
  }
});
