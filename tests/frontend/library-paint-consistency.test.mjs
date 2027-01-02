import test from 'node:test';
import {timing} from './workflow-timing-fixture.mjs';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {ROTATION_BLANK_ID} from '../../custom_components/vestahome/frontend/rotation-blank-source.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};
const message=color=>({bits:Array.from({length:6},()=>Array(22).fill(color))});
const board=(id,revision='1',color='Blank')=>({id,revision,name:id,category_id:'category',is_original:false,trashed:false,message:message(color),ownership:{private:false}});
const scope=generation=>({generation,category_id:'category',trashed:false,authority:{collection:'collection',policy_revision:'3'}});
const policy=generation=>({collection:'collection',policy_revision:'3',generation});

test('Only pending category moves leave layout while retained rows survive queue cancellation',()=>withRecordDom(()=>{
  const {value,list}=fixture(),rows=['active','queued','deleted','rotation'].map(id=>{const row=recordNode();row.dataset.item=id;list.append(row);return row;});
  value.carouselMutations={active:{id:'active',action:'move'},pending:[{id:'queued',action:'move'},{id:'deleted',action:'delete'},{id:'rotation',action:'move'}]};
  delete rows[3].dataset.item;rows[3].dataset.record='rotation';
  for(const row of rows)value.paintPendingBoard(row,true);
  assert.deepEqual(rows.map(row=>row.dataset.movePending),['true','true','false','true']);
  assert.match(styles,/\[data-move-pending="true"\]\{display:none!important;\}/);
  assert.deepEqual(list.children,rows);
  value.carouselMutations.active=null;value.carouselMutations.pending=[];
  for(const row of rows)value.paintPendingBoard(row,false);
  assert.ok(rows.every(row=>row.dataset.movePending==='false'));assert.deepEqual(list.children,rows);
}));

test('Seeded out-of-order thumbnail successes and failures never replace the newest selected frame',()=>withRecordDom(async()=>{
  for(let seed=1;seed<=32;seed++){
    const {value,list,detail,root,install,names}=fixture(),held=Array.from({length:3},()=>deferred());let reads=0;
    value.client.boardDetails=()=>held[reads++].promise;
    const pending=held.map(()=>value.drawItems(()=>{})),checked=pending.map(task=>assert.rejects(task,{code:'owned_cancelled'}));
    const fresh=board('current-'+seed,'2','Blue');install([fresh],'2');await value.drawItems(()=>{},null,[fresh]);await value.selectInitialLibraryItem(()=>{});
    const focus=list.children[0];root.activeElement=focus;list.scrollLeft=85;list.scrollTop=23;
    let state=seed;const order=[0,1,2].map(index=>({index,rank:(state=(Math.imul(state,1664525)+1013904223)>>>0)})).sort((a,b)=>a.rank-b.rank);
    for(const {index}of order){if((seed+index)%2)held[index].reject(libraryError('library_unavailable'));else held[index].resolve([board('obsolete-'+index)]);await checked[index];
      assert.deepEqual(names(),[fresh.id],`seed ${seed}, delivery ${index}`);assert.equal(value.selected.id,fresh.id);assert.equal(detail.paintedBits[0],'Blue');assert.equal(root.activeElement,focus);assert.equal(list.scrollLeft,85);assert.equal(list.scrollTop,23);assert.equal(value.galleryReady,true);assert.equal(value.invalidations,undefined);
    }
    assert.equal(value.thumbnailPayloads.size,1);
  }
}));

test('Closing page proof rebinds only its rendered thumbnail cache and initial selection makes no second read',()=>withRecordDom(async()=>{
  const {value}=fixture(),rows=value.pageEntries;
  value.client.ownedPolicy=async()=>policy('1');
  value.client.page=async()=>({generation:'1',entries:rows,next_cursor:null,previous_cursor:null});
  value.client.boardDetails=async()=>structuredClone(rows);
  await value.items(null,()=>{});assert.equal(value.thumbnailScope,value.pageScope);
  value.client.boardDetails=()=>assert.fail('Closing-proof thumbnails must not be downloaded again');
  await value.selectInitialLibraryItem(()=>{});assert.equal(value.selected.id,rows[0].id);
}));

test('Cold Boards opens before its first frame and navigation retires the held selection',()=>withRecordDom(async()=>{
  const {value,list,install}=fixture(),rows=value.pageEntries,held=deferred(),entered=deferred();
  value.client.ownedPolicy=async()=>policy('1');
  value.client.page=async()=>({generation:'1',entries:rows,next_cursor:null,previous_cursor:null});
  value.client.get=()=>{entered.resolve();return held.promise;};
  value.client.boardDetails=()=>assert.fail('Initial metadata must not wait for thumbnails');
  await value.items(null,()=>{},0,{reason:'initial'});
  await entered.promise;
  const pending=value.boardFrameRead.task;
  assert.equal(value.galleryReady,true);
  assert.equal(list.children.length,1);
  assert.equal(value.selected,null);
  assert.equal(value.library.dataset.libraryLoading,'false');
  const next=board('new','2','Orange');
  install([next],'2');await value.drawItems(()=>{},null,[next]);
  held.resolve(rows[0]);await pending;
  assert.deepEqual([...value.thumbnailPayloads.keys()],[next.id]);
  assert.equal(value.selected,null);
}));

test('Initial selection reuses only thumbnails admitted for the exact current page',()=>withRecordDom(async()=>{
  const {value}=fixture(),rows=value.pageEntries;await value.drawItems(()=>{},null,rows);
  value.client={get(){assert.fail('Verified initial thumbnail was read twice');}};
  await value.selectInitialLibraryItem(()=>{});assert.equal(value.selected.id,rows[0].id);
}));

test('Scrolling another four-card window retains the preview and preview reveal restores its row without losing selection',()=>withRecordDom(async()=>{
  const {value,list}=fixture(),rows=Array.from({length:8},(_,index)=>board('board-'+index));value.pageEntries=rows;
  value.run=async(_dialog,operation)=>operation(()=>{});value.client.boardDetails=async entries=>structuredClone(entries);
  await value.drawItems(()=>{},null,rows.slice(0,4));value.selected=rows[0];
  await value.navigateLibraryCarousel(1);assert.equal(value.galleryOffset,4);assert.equal(value.selected.id,rows[0].id);
  await value.focusCarouselIdentity(rows[0].id,{revealOnly:true});assert.equal(value.galleryOffset,0);assert.equal(value.selected.id,rows[0].id);assert.equal(list.querySelector('[data-item]').focused,true);
}));

test('Accepted move advances to another verified visible board without moving focus or scroll',()=>withRecordDom(async()=>{
  const {value,list,root}=fixture(),rows=[board('first'),board('second'),board('third')];value.pageEntries=rows;
  await value.drawItems(()=>{},null,rows);value.selected=rows[0];value.carouselMutations={pending:[{id:'first',type:'board'}]};
  const focus=list.querySelector('[data-item]');root.activeElement=focus;list.scrollLeft=85;
  value.advanceMovedBoardSelection('first');assert.equal(value.selected.id,'second');assert.equal(root.activeElement,focus);assert.equal(list.scrollLeft,85);
  value.carouselMutations.pending=rows.map(row=>({id:row.id,type:'board'}));value.advanceMovedBoardSelection('second');assert.equal(value.selected,null);
}));

function fixture(){
  const library=recordNode('dialog'),list=recordNode(),detail=recordNode(),selector=recordNode('select'),nodes=new Map();
  library.open=true;selector.value='category';selector.append(Object.assign(recordNode('option'),{value:'category',textContent:'Category'}));
  list.scrollLeft=85;list.scrollTop=23;list.classList.toggle=(name,enabled)=>enabled?list.classList.add(name):list.classList.remove(name);
  list.classList.contains=name=>list.className.split(' ').includes(name);
  const query=library.querySelector.bind(library);
  library.querySelector=key=>key==='[data-items]'?list:key==='[data-detail]'?detail:key==='[data-category]'?selector:query(key)||(nodes.has(key)?nodes.get(key):(nodes.set(key,recordNode()),nodes.get(key)));
  list.dataset.items='';detail.dataset.detail='';library.append(list,detail);
  const root={activeElement:null},rows=[board('old')];
  const value=Object.assign(Object.create(LibraryPanel.prototype),{library,workspace:{isConnected:true,shadowRoot:root},epoch:1,librarySession:1,
    view:'boards',pageScope:scope('1'),pageEntries:rows,categoryPage:{generation:'1',entries:[]},galleryOffset:0,galleryReady:true,
    savedSelection:new Set(),deletedSelection:new Set(),savedId:'saved',metadata:{display:{}},
    renderer:(element,bits)=>{element.paintedBits=[...bits];},closeInlineSaved(){},closeInlineCategory(){},drawGraphicColors(){},cancelLibraryHover(){},
    clearInlineLibraryPreview(){},syncBundledRecoveryAction(){},drawCategoryRail(){},buttons(){},libraryLayout:{view(){}},
    client:{owned:true,catalog:true,unresolved:false,ownedPolicy:async()=>policy('2')}});
  value.invalidateOwnedLibrary=()=>{value.invalidations=(value.invalidations||0)+1;list.replaceChildren();detail.replaceChildren();};
  const install=(entries,generation)=>{value.pageEntries=entries;value.pageScope=scope(generation);value.categoryPage={generation,entries:[]};};
  const names=()=>list.querySelectorAll('[data-item]').map(row=>row.querySelector('.item-label')?.textContent);
  return {value,list,detail,selector,root,install,names};
}

test('A delayed thumbnail render cannot replace restored rows, cache, preview or readiness',()=>withRecordDom(async()=>{
  for(const reject of [false,true]){
    const {value,list,detail,install,names}=fixture(),old=deferred();value.client.boardDetails=()=>old.promise;
    const pending=value.drawItems(()=>{});const rejected=assert.rejects(pending,{code:'owned_cancelled'});
    const restored=board('restored','2','Blue');install([restored],'2');await value.drawItems(()=>{},{scrollLeft:85},[restored]);
    value.client.boardDetails=async()=>[restored];await value.selectInitialLibraryItem(()=>{});
    if(reject)old.reject(libraryError('library_unavailable'));else old.resolve([board('old')]);
    await rejected;assert.deepEqual(names(),['restored']);assert.deepEqual([...value.thumbnailPayloads.keys()],['restored']);
    assert.equal(detail.paintedBits[0],'Blue');assert.equal(value.selected.id,'restored');assert.equal(value.galleryReady,true);assert.equal(list.scrollLeft,85);
  }
}));

test('Older same-scope render also retires when a newer visible frame was committed',()=>withRecordDom(async()=>{
  const {value,names}=fixture(),old=deferred();value.client.boardDetails=()=>old.promise;
  const first=board('first'),second=board('second','1','Green');value.pageEntries=[first,second];
  const pending=value.drawItems(()=>{}),rejected=assert.rejects(pending,{code:'owned_cancelled'});
  await value.drawItems(()=>{},null,[first,second]);old.resolve([first,second]);await rejected;
  assert.deepEqual(names(),['first','second']);assert.equal(value.galleryReady,true);
}));

test('A deferred refresh cannot overwrite a newer projection in the same category',()=>withRecordDom(async()=>{
  for(const fail of [false,true]){
    const {value,install,names}=fixture(),pending=deferred(),original=value.pageScope;let applied=0;
    value.prepareLibraryRefresh=()=>pending.promise;value.items=async()=>{applied++;};
    const refresh=value.refreshOwnedLibrary({epoch:1,session:1,scope:original});
    const restored=board('restored','2');install([restored],'2');await value.drawItems(()=>{},null,[restored]);
    if(fail)pending.reject(libraryError('library_unavailable'));else pending.resolve({category:'category'});
    assert.equal(await refresh,false);assert.equal(applied,0);assert.deepEqual(names(),['restored']);assert.equal(value.invalidations,undefined);
  }
}));

for(const view of ['saved','deleted'])test(`Flagship ${view} adopts a held refresh with the latest selection and only in its original category`,()=>withRecordDom(async()=>{
  for(const changesCategory of [false,true]){
    const {value,list,root}=fixture(),held=deferred(),trashed=view==='deleted';
    const rows=['one','two','three'].map(id=>({...board(id),trashed,
      captured_utc:'2026-11-25T12:00:00Z',deleted_utc:trashed?'2026-11-25T13:00:00Z':null}));
    const selection=view+'Selection',anchor=view+'Anchor';
    value.view=view;
    value.pageScope={...value.pageScope,trashed};
    value.pageEntries=rows;
    value.readCatalogCategories=async(_usersOnly,check,prepared)=>{
      check();return prepared;
    };
    value[selection]=new Set(['one']);
    value[anchor]='one';
    await value.drawItems(()=>{});
    const row=value.boardListRows.get('two'),button=row.button;
    const action=row.row.querySelector(trashed?'[data-deleted-action="restore"]':'[data-saved-action="edit"]');
    value.prepareLibraryRefresh=()=>held.promise;
    const active=value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
    value[selection]=new Set(['two','three']);
    value[anchor]='two';
    root.activeElement=action;
    list.scrollTop=27;
    list.scrollLeft=12;
    const category=changesCategory?null:'category';
    held.resolve({policy:policy('2'),category,resetPosition:changesCategory,quietBoards:true,
      categories:{generation:'2',entries:[{id:'category',name:'Category'}]},
      page:{generation:'2',entries:rows.map(entry=>({...entry,name:entry.name+' updated'})),next_cursor:null}});
    await active;
    assert.equal(value.pageScope.generation,'2');
    assert.deepEqual([...value[selection]],changesCategory?[]:['two','three']);
    assert.equal(value[anchor],changesCategory?null:'two');
    if(!changesCategory){
      assert.equal(value.boardListRows.get('two').row,row.row);
      assert.equal(button.getAttribute('aria-pressed'),'true');
      assert.equal(root.activeElement,action);
      assert.equal(list.scrollTop,27);
      assert.equal(list.scrollLeft,12);
    }
  }
}));

for(const product of ['Flagship','Note'])for(const view of ['saved','deleted','boards'])test(`${product} ${view} applies a peer rename without rereading its page`,t=>withRecordDom(async()=>{
  const trace=timing(t,true,false);
  const {value,list,root}=fixture(),trashed=view==='deleted';
  const previous={...board('old','1','Blue'),trashed,captured_utc:'2026-11-25T12:00:00Z'};
  value.client.product=product;
  const note=product==='Note',usersOnly=view==='saved'||note&&trashed;
  if(note){
    previous.message.bits=Array.from({length:3},()=>Array(15).fill('Blue'));
    Object.assign(value.categoryPage,{product,policy_revision:'3'});
  }
  const nextCursor={collection_id:'collection',generation:'1',identity:'old',position:'5',
    scope:[usersOnly?'catalog-user-items-recent':trashed?'catalog-items-recent':'catalog-items','category',trashed,product]};
  const projection={...policy('2'),move_floors:{[note?'note_renames':'board_renames']:'1'}};
  value.view=view;
  value.pageScope={...value.pageScope,trashed,recent:view!=='boards',...(trashed?{}:{users_only:usersOnly})};
  value.pageEntries=[previous];
  value.itemNext=nextCursor;
  value.categoryUsersOnly=view==='saved';
  value.categories=async(_dialog,_cursor,check,categories)=>{check();value.categoryPage=categories;};
  value.client.boardObservationPage=()=>assert.fail('The page reread is unnecessary');
  value.client.readPeerChanges=async(_policy,_kind,_generation,_check,options)=>{
    assert.deepEqual(options,{});
    return {renames:[{id:'old',revision:'2',category_id:'category',name:'Renamed',trashed:false}]};
  };
  value.client.page=()=>assert.fail('The page reread is unnecessary');
  value.client.get=async()=>({...previous,name:'Renamed',revision:'2'});
  value.client.ownedPolicy=async()=>projection;
  value.savedSelection=new Set(view==='saved'?['old']:[]);
  value.deletedSelection=new Set(trashed?['old']:[]);
  await value.drawItems(()=>{},null,view==='boards'?[previous]:null);
  const row=list.children[0];
  root.activeElement=row;
  list.scrollTop=31;
  value.selected=previous;
  const original=value.pageScope;
  await value.refreshOwnedLibrary({epoch:1,session:1,scope:original},null,projection);
  await value.boardFrameRead?.task;
  assert.deepEqual(trace.rows().filter(row=>row.operation==='peerRefresh').map(row=>[row.product,row.kind,row.outcome]),
    view==='boards'?[]:[[product,'boards','ready']]);
  assert.equal(value.pageScope.generation,'2');
  assert.equal(value.categoryPage.generation,'2');
  assert.equal(value.pageEntries[0].name,trashed?'old':'Renamed');
  assert.equal(value.selected.revision,trashed?'1':'2');
  assert.equal(value.selected.message.bits[0][0],'Blue');
  assert.deepEqual(value.itemNext,{...nextCursor,generation:'2'});
  if(view!=='boards'){
    assert.equal(list.children[0],row);
    assert.equal(list.scrollTop,31);
  }
}));

for(const product of ['Flagship','Note'])test(product+' falls back to one scoped read when a rename delta is unavailable',()=>withRecordDom(async()=>{
  const {value}=fixture(),projection={...policy('2'),move_floors:{[product==='Note'?'note_renames':'board_renames']:'1'}};
  value.client.product=product;
  value.view='saved';
  value.client.boardObservationPage=()=>assert.fail('Only the scoped fallback can browse');
  const reads=[];
  value.client.readPeerChanges=async()=>{reads.push('delta');return null;};
  value.prepareQuietBoardsRefresh=async()=>{reads.push('scoped');return null;};
  await value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope},null,projection);
  assert.deepEqual(reads,['delta','scoped']);
}));

for(const view of ['saved','deleted'])test(`Flagship ${view} keeps incoming rows offscreen until closing authority is verified`,()=>withRecordDom(async()=>{
  for(const revoke of [false,true]){
    const {value,list}=fixture(),closing=deferred(),entered=deferred(),trashed=view==='deleted';
    value.view=view;
    value.pageScope={...value.pageScope,trashed};
    value.pageEntries=[{...board('old'),trashed,captured_utc:'2026-11-25T12:00:00Z'}];
    await value.drawItems(()=>{});
    const old=list.children[0];
    let proofs=0;
    value.client.ownedPolicy=async()=>{
      if(++proofs===1)return policy('2');
      entered.resolve();
      return closing.promise;
    };
    value.client.page=async()=>({generation:'2',entries:[
      {...board('verified'),trashed,captured_utc:'2026-11-25T12:00:00Z'},
    ],next_cursor:null});
    value.client.deletedOriginals=async()=>null;
    value.readCatalogCategories=async(_usersOnly,check)=>{
      check();return {generation:'2',entries:[]};
    };
    const oldCategories=value.categoryPage;
    const work=value.items(null,()=>{});
    const result=revoke?assert.rejects(work,{code:'connected_unauthorized'}):work;
    await entered.promise;
    assert.deepEqual(list.children,[old]);
    assert.equal(value.pageScope,null);
    assert.equal(value.categoryPage,oldCategories);
    closing.resolve({...policy('2'),policy_revision:revoke?'4':'3'});
    await result;
    assert.deepEqual(list.querySelectorAll('[data-item]').map(row=>row.dataset.item),revoke?[]:['verified']);
    if(!revoke)assert.equal(value.pageScope.authority.policy_revision,'3');
  }
}));

test('A Flagship Board window checks closing authority after its held eager preview',()=>withRecordDom(async()=>{
  const {value,list}=fixture(),held=deferred(),entered=deferred(),calls=refreshTransport(value);
  await value.drawItems(()=>{},null,value.pageEntries);
  const old=list.children[0],categories=value.categoryPage;
  const details=value.client.boardDetails;
  value.client.boardDetails=async(...args)=>{
    entered.resolve();
    await held.promise;
    return details(...args);
  };
  let revision='3';
  value.client.ownedPolicy=async()=>{calls.push('policy');return {...policy('2'),policy_revision:revision};};
  const pending=value.items(null,()=>{});
  const rejected=assert.rejects(pending,{code:'connected_unauthorized'});
  await entered.promise;
  assert.deepEqual(list.children,[old]);
  assert.equal(value.categoryPage,categories);
  assert.equal(calls.filter(call=>call==='policy').length,1);
  revision='4';held.resolve();
  await rejected;
  assert.equal(calls.at(-1),'policy');
  assert.equal(list.children.length,0);
}));

test('Navigation retains its initiating category ticket, while a refresh retires it',()=>withRecordDom(async()=>{
  for(const reason of ['navigation','manual']){
    const {value}=fixture(),ticket={row:{isConnected:true},pendingEdit:true};
    value.categorySelection=ticket;
    refreshTransport(value);
    await value.items(null,()=>{},0,{reason});
    assert.equal(value.categorySelection,reason==='navigation'?ticket:null);
  }
}));

test('An obsolete failed page read cannot blank a newer restored projection',()=>withRecordDom(async()=>{
  const {value,names}=fixture(),old=deferred(),entered=deferred();let pages=0;
  value.client.page=async(op)=>{
    if(op==='page_categories')return {generation:'2',entries:[],counts:{active:'1',saved_active:'0',deleted:'0',saved_deleted:'0'},next_cursor:null};
    if(pages++===0){entered.resolve();return old.promise;}
    return {generation:'2',entries:[board('restored','2','Blue')],next_cursor:null};
  };
  value.client.boardDetails=async entries=>entries.map(row=>board(row.id,row.revision,'Blue'));
  const pending=value.items(null,()=>{}),rejected=assert.rejects(pending,{code:'owned_cancelled'});await entered.promise;
  await value.items(null,()=>{});old.reject(libraryError('library_unavailable'));await rejected;
  assert.deepEqual(names(),['restored']);assert.equal(value.invalidations,undefined);assert.equal(value.galleryReady,true);
}));

test('A quiet refresh cannot restore an old preview after the user selects another board',()=>withRecordDom(async()=>{
  const {value,detail}=fixture(),pending=deferred(),first=board('first'),next=board('next','1','Green');let applied=0;
  value.selected=first;value.prepareLibraryRefresh=()=>pending.promise;value.items=async()=>{applied++;};
  const refresh=value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
  value.selected=next;value.board(detail,next.message);pending.resolve({category:'category',selection:first});
  assert.equal(await refresh,false);assert.equal(applied,0);assert.equal(value.selected,next);assert.equal(detail.paintedBits[0],'Green');
  assert.equal(value.invalidations,undefined);
}));

function refreshTransport(value,{offscreen=false,revoke=false}={}){
  const rows=offscreen?[...Array.from({length:4},(_,i)=>board('visible-'+i)),board('old','2','Blue')]:[board('old','2','Blue')],calls=[];
  let policies=0;
  value.client.ownedPolicy=async()=>{calls.push('policy');return {...policy('2'),...(revoke&&policies++>0?{policy_revision:'4'}:{})};};
  value.client.get=async(id,op)=>op==='get_category'?{id:'category'}:rows.find(row=>row.id===id);
  value.client.page=async op=>{calls.push(op);return op==='page_items'?{generation:'2',entries:rows,next_cursor:null}:{generation:'2',entries:[{id:'category',name:'Category',active_count:'5',deleted_count:'0',revision:'1'}],counts:{active:'5',deleted:'0',saved_active:'0',saved_deleted:'0'},next_cursor:null};};
  value.client.boardDetails=async entries=>{calls.push('details:'+entries.map(row=>row.id).join(','));return entries.map(row=>({...row}));};
  return calls;
}

test('Changed selected revisions get a fresh prepared preview before the closing policy proof',()=>withRecordDom(async()=>{
  for(const offscreen of [false,true]){
    const {value}=fixture(),calls=refreshTransport(value,{offscreen});
    const prepared=await value.prepareLibraryRefresh(value.pageScope,()=>{},board('old'));
    assert.equal(prepared.selection.revision,'2');assert.equal(prepared.selection.message.bits[0][0],'Blue');assert.equal(calls.at(-1),'policy');
    assert.equal(calls.filter(call=>call.startsWith('details:')).length,offscreen?2:1);
  }
}));

test('Gallery refresh paints new metadata while the selected frame is held without moving focus or scroll',()=>withRecordDom(async()=>{
  const {value,list,detail,root,selector,names}=fixture(),selected=board('old');
  await value.drawItems(()=>{},{scrollLeft:85},[selected]);value.selected=selected;value.board(detail,selected.message);
  const row=list.querySelector('[data-item]');root.activeElement=row;row.focus=options=>{root.activeElement=row;if(!options?.preventScroll)list.scrollLeft=0;};
  const calls=refreshTransport(value),current=value.pageScope,entered=deferred(),held=deferred();
  const get=value.client.get;
  value.client.get=(id,op)=>{if(op==='get_category')return get(id,op);entered.resolve();return held.promise;};
  await value.refreshOwnedLibrary({epoch:1,session:1,scope:current});
  await entered.promise;
  const pending=value.boardFrameRead.task;
  assert.deepEqual(names(),['old']);assert.equal(value.pageScope.generation,'2');assert.equal(value.galleryReady,true);
  assert.equal(value.selected,null);assert.equal(value.thumbnailPayloads.size,0);
  assert.equal(calls.filter(call=>call.startsWith('details:')).length,0);
  assert.equal(list.scrollLeft,85);assert.equal(list.scrollTop,23);assert.equal(selector.value,'category');assert.equal(root.activeElement,row);
  held.resolve(board('old','2','Blue'));await pending;
  assert.equal(value.selected.revision,'2');assert.equal(detail.paintedBits[0],'Blue');
}));

test('A newer item selection intent prevents a held refresh frame from taking over the preview',()=>withRecordDom(async()=>{
  const {value,list}=fixture(),selected=board('old');
  await value.drawItems(()=>{},null,[selected]);value.selected=selected;
  refreshTransport(value);
  const held=deferred(),get=value.client.get;
  value.client.get=(id,op)=>op==='get_category'?get(id,op):held.promise;
  await value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
  const pending=value.boardFrameRead.task;
  const continuation=value.getSelectionContinuation(),intent=continuation.begin('item',list.children[0]);
  continuation.complete('item',intent,false);
  held.resolve(board('old','2','Blue'));await pending;
  assert.equal(value.thumbnailPayloads.get('old').revision,'2');
  assert.equal(value.selected,null);
}));

test('Gallery frames returned after the closing policy changed cannot fill the new tiles',()=>withRecordDom(async()=>{
  const {value,list}=fixture(),held=deferred();
  refreshTransport(value);
  const get=value.client.get;
  value.client.get=(id,op)=>op==='get_category'?get(id,op):held.promise;
  await value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
  const pending=value.boardFrameRead.task;
  assert.equal(list.children.length,1);
  value.client.ownedPolicy=async()=>({...policy('2'),policy_revision:'4'});
  held.resolve(board('old','2','Blue'));await pending;
  assert.equal(value.invalidations,1);
  assert.equal(list.children.length,0);
  assert.equal(value.thumbnailPayloads.size,0);
}));

for(const [view,code] of [['saved','stale_page'],['deleted','stale_page']])
test(`A ${view} background stage with ${code} falls back to a fresh authorized first page`,()=>withRecordDom(async()=>{
  const {value}=fixture();
  value.view=view;
  const scope=value.pageScope;
  value.prepareLibraryRefresh=async()=>{throw {code};};
  let reads=0;
  value.items=async(cursor,check,offset,options)=>{
    check();reads++;
    assert.equal(cursor,null);
    assert.equal(offset,0);
    assert.deepEqual(options,{authority:scope.authority,reason:'background'});
  };
  value.invalidateOwnedLibrary=()=>assert.fail('A stale stage must not revoke the Library');
  assert.equal(await value.refreshOwnedLibrary({epoch:1,session:1,scope}),true);
  assert.equal(reads,1);
}));

test('Boards quietly stages stale peer reads without clearing or repainting the existing preview',()=>withRecordDom(async()=>{
  const {value,list,detail}=fixture(),selected=board('old');
  await value.drawItems(()=>{},{scrollLeft:85},[selected]);value.selected=selected;value.board(detail,selected.message);
  const row=list.querySelector('[data-item]'),scope=value.pageScope,held=deferred();
  let attempts=0,commits=0;
  value.prepareLibraryRefresh=async()=>{
    if(++attempts===1)throw {code:'stale_generation'};
    if(attempts===2)throw {code:'stale_page'};
    await held.promise;
    return {policy:policy('2'),category:'category',selection:selected,offset:0};
  };
  value.waitForLibraryPageRetry=async()=>{};
  value.items=async(_cursor,valid,_offset,{prepared})=>{valid();assert.equal(prepared.quietBoards,true);commits++;};
  const read=value.refreshOwnedLibrary({epoch:1,session:1,scope});
  assert.equal(list.querySelector('[data-item]'),row);
  assert.equal(value.selected,selected);assert.equal(commits,0);
  held.resolve();await read;
  assert.equal(attempts,3);assert.equal(commits,1);assert.equal(value.invalidations,undefined);
}));

test('Changed authority during selected-preview staging rejects before publication',()=>withRecordDom(async()=>{
  const {value,list}=fixture();refreshTransport(value,{offscreen:true,revoke:true});
  await assert.rejects(value.prepareLibraryRefresh(value.pageScope,()=>{},board('old')),{code:'connected_unauthorized'});
  assert.equal(list.children.length,0);
}));

test('A complete Board observation paints the destination while newer moves are still arriving',()=>withRecordDom(async()=>{
  const {value,names}=fixture(),incoming=board('incoming','2','Blue');
  const categories={generation:'2',entries:[{id:'category',name:'Category',active_count:'1',deleted_count:'0',revision:'1'}],
    counts:{active:'1',saved_active:'0',deleted:'0',saved_deleted:'0'},next_cursor:null};
  value.client.boardObservationPage=async(category,observation,options)=>{
    assert.equal(category,'category');assert.equal(options.previewCount,4);
    return {generation:'2',entries:[incoming],previews:[incoming],next_cursor:null,category_page:categories,observation};
  };
  value.client.ownedPolicy=async()=>assert.fail('The authorized snapshot already includes the closing proof');
  await value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
  assert.deepEqual(names(),['incoming']);assert.equal(value.pageScope.generation,'2');
  assert.equal(value.thumbnailPayloads.get('incoming').message.bits[0][0],'Blue');
}));

for(const product of ['Note','Flagship'])for(const rotation of [false,true])
test(product+' '+(rotation?'Rotation sources':'Boards')+' category activation previews the first Board or the correct blank',()=>withRecordDom(async()=>{
  const {value,selector,detail,names}=fixture();
  const [rows,columns]=product==='Note'?[3,15]:[6,22];
  const frame=color=>({version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill(color))});
  const source={...board('first'),device_type:product,message:frame('White')};
  const evidence=product==='Note'?{product,policy_revision:'3'}:{};
  const blank={...evidence,id:ROTATION_BLANK_ID,name:'blank',generation:'2',immutable:true,message:frame('Blank'),excluded_source:null};
  const draft=[{id:'existing'}];
  if(rotation)value.rotation={active:true,boardsNav:{open:true},sourceNavigationRevision:1,syncSourceActions(){},entries:draft};
  value.client.product=evidence.product;
  value.client.boardObservationPage=async(category,observation)=>{
    const category_page={...evidence,generation:'2',entries:[{id:'category',name:'Category',active_count:'1',deleted_count:'0',revision:'1'},
      {id:'empty',name:'Empty',active_count:'0',deleted_count:'0',revision:'1'}],
      counts:{active:'1',saved_active:'0',deleted:'0',saved_deleted:'0'},next_cursor:null};
    return {...evidence,generation:'2',entries:category==='empty'?[]:[source],next_cursor:null,category_page,observation,...rotation?{rotation_blank:blank}:{}};
  };
  value.client.get=async()=>source;
  value.board=(node,frame)=>{if(node===detail)node.frame=frame;};
  value.waitForLibraryPageRetry=async()=>assert.fail('A valid category should not require a retry');
  value.run=async(_dialog,operation)=>operation(()=>{});
  value.getSelectionContinuation=()=>({begin:()=>({}),complete:()=>false});
  selector.value='empty';
  for(const [id,key] of [['category',0],['empty',1],['',0],['empty',0]]){
    await value.selectCategoryRow({id},{},{detail:key});
    await value.boardFrameRead?.task;
    const populated=id!=='empty';
    assert.deepEqual(names(),populated?rotation&&!id?['blank','first']:['first']:[]);
    assert.equal(value.selected?.id,populated?'first':undefined);
    assert.deepEqual(detail.frame,frame(populated?'White':'Blank'));
    if(rotation)assert.deepEqual(value.rotation.entries,[{id:'existing'}]);
  }
}));

for(const later of ['none','click','category','closed','session','view','generation'])test('Category adopts its first verified Board unless superseded by '+later,()=>withRecordDom(async()=>{
  const {value,names,detail,list}=fixture();
  const held=Promise.withResolvers();
  const entries=[board('incoming','2','Blue'),board('second','1','White')];
  const categories={generation:'2',entries:[{id:'category',name:'Category',active_count:'2',deleted_count:'0',revision:'1'}],
    counts:{active:'2',saved_active:'0',deleted:'0',saved_deleted:'0'},next_cursor:null};
  value.client.boardObservationPage=async(category,observation,options)=>{
    assert.equal(category,'category');
    assert.equal(options.previewCount,0);
    assert.equal(options.recent,false);
    return {generation:'2',entries,next_cursor:null,category_page:categories,observation};
  };
  value.client.ownedPolicy=async()=>policy('2');
  value.client.boardDetails=async()=>held.promise;
  try{
    await value.navigateLibraryItems(()=>{});
    assert.deepEqual(names(),['incoming','second']);
    assert.equal(value.library.dataset.libraryLoading,'false');
    assert.equal(value.thumbnailPayloads.size,0);
    assert.equal(value.selected,null);
    if(later==='click')value.selectCarouselBoard(entries[1]);
    if(later==='session')value.librarySession++;
    if(later==='category')value.pageScope={...value.pageScope,category_id:'other'};
    if(later==='generation')value.pageScope={...value.pageScope,generation:'3'};
    if(later==='view')value.view='deleted';
    if(later==='closed')value.library.open=false;
  }finally{held.resolve(entries);}
  await value.boardFrameRead?.task;
  if(later==='none'||later==='click'){
    const index=Number(later==='click');
    assert.equal(value.thumbnailPayloads.size,2);
    assert.equal(value.selected.id,entries[index].id);
    assert.equal(detail.paintedBits[0],entries[index].message.bits[0][0]);
    assert.equal(list.querySelectorAll('[data-item]')[index].getAttribute('aria-pressed'),'true');
  }else assert.equal(value.selected,null);
}));

for(const combined of [true,false])test(`Rotation Board navigation paints before held frames with the ${combined?'combined observation':'scoped fallback'}`,()=>withRecordDom(async()=>{
  const {value,names,selector}=fixture();
  const held=Promise.withResolvers(),entries=[board('source','2','Blue'),board('second','1','White')];
  const blank={id:ROTATION_BLANK_ID,name:'blank',generation:'2',immutable:true,message:message('Blank'),excluded_source:null};
  const categoryPage={generation:'2',entries:[{id:'category',name:'Category',active_count:'2',deleted_count:'0',revision:'1'}],
    counts:{active:'2',saved_active:'0',deleted:'0',saved_deleted:'0'},next_cursor:null};
  value.rotation={active:true,boardsNav:{open:true},sourceNavigationRevision:1,syncSourceActions(){}};
  const page={generation:'2',entries,next_cursor:null,category_page:categoryPage,rotation_blank:blank};
  value.pageScope=null;
  if(combined)value.client.boardObservationPage=async(category,observation,options)=>{
    assert.equal(category,selector.value||null);
    assert.equal(options.previewCount,0);
    assert.equal(options.rotationSources,true);
    return {...page,observation};
  };
  else{
    value.client.page=async operation=>operation==='page_categories'?categoryPage:page;
    value.client.rotationBlankSource=async()=>blank;
    value.client.get=async(_id,operation)=>{
      assert.equal(operation,'get_category');
      return categoryPage.entries[0];
    };
  }
  value.client.boardDetails=async()=>held.promise;
  let first;
  try{
    selector.value='';
    await value.navigateLibraryItems(()=>{});
    first=value.boardFrameRead.task;
    assert.deepEqual(names(),['blank','source','second']);
    assert.equal(value.rotationBlank,blank);
    assert.equal(value.categoryPage.counts.active,'2');
    assert.equal(value.galleryReady,true);
    assert.equal(value.thumbnailPayloads.has('source'),false);

    selector.value='category';
    value.rotation.sourceNavigationRevision++;
    await value.navigateLibraryItems(()=>{});
    assert.deepEqual(names(),['source','second']);
    assert.equal(value.library.dataset.libraryLoading,'false');
  }finally{held.resolve(entries);}
  await first;
  await value.boardFrameRead?.task;
  assert.deepEqual([...value.thumbnailPayloads.keys()],['source','second']);
  assert.equal(value.selected.id,'source');
  assert.equal(value.invalidations,undefined);
}));

for(const product of ['Flagship','Note'])for(const picker of [false,true])test(`A held ${product} ${picker?'Rotation source':'Board gallery'} preview survives 73 Rotation-only receipts`,()=>withRecordDom(async()=>{
  const {value,list}=fixture();
  const held=Promise.withResolvers(),entries=[board('first'),board('second')];
  value.client.product=product;
  const note=product==='Note';
  if(note)for(const entry of entries)entry.message.bits=Array.from({length:3},()=>Array(15).fill('Blank'));
  entries[0].ownership.private=true;
  const stamp=note?{product,policy_revision:'3'}:{};
  const metadata=entries.map(({message,ownership,...row})=>note?{...row,...(picker?{}:{private:ownership.private})}:{...row,ownership});
  const categories={...stamp,generation:'2',entries:[{id:'category',name:'Category',active_count:'2',revision:'1'}],
    counts:{active:'2',saved_active:'0'},next_cursor:null};
  if(picker)value.rotation={active:true,boardsNav:{open:true},sourceNavigationRevision:1,syncSourceActions(){}};
  value.client.boardObservationPage=async(_category,observation)=>({
    ...stamp,generation:'2',entries:metadata,next_cursor:null,category_page:categories,observation,
    ...(picker?{rotation_blank:{...stamp,id:ROTATION_BLANK_ID,generation:'2',immutable:true,excluded_source:null}}:{}),
  });
  value.client.boardDetails=async()=>held.promise;
  let generation='2';
  value.client.ownedPolicy=async()=>policy(generation);
  try{
    await value.navigateLibraryItems(()=>{});
    const pending=value.boardFrameRead.task,first=list.children[0];
    assert.equal(Boolean(first.querySelector('[data-board-status="private"]')),!note||!picker);
    value.client.boardObservationPage=()=>assert.fail('Rotation moves must not reread Board metadata');
    for(let receipt=1;receipt<=73;receipt++){
      generation=String(receipt+2);
      await value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope},null,
        {...policy(generation),move_floors:{[note?'note_rotations':'rotations']:'2'}});
      assert.equal(value.pageScope.generation,generation);
      assert.equal(value.categoryPage.counts.active,'2');
      assert.equal(value.boardFrameRead.task,pending);
      assert.equal(list.children[0],first);
    }
    held.resolve(entries);
    await pending;
    assert.ok(first.querySelector('[data-board-status="private"]'));
    assert.equal(value.thumbnailPayloads.size,2);
  }finally{held.resolve(entries);value.policyWatch?.cancel();}
}));

test('Rotation Board peer deltas reuse the verified window and recheck referenced draft sources',()=>withRecordDom(async()=>{
  const {value,selector}=fixture(),scope=value.pageScope;
  const selected=board('moved'),untouched=board('untouched');
  const blank={id:ROTATION_BLANK_ID,name:'blank',generation:'1',immutable:true,message:message('Blank'),excluded_source:null};
  const reference={id:'draft'};
  let verified=0;
  value.rotation={active:true,boardsNav:{open:true},draftRefresh:{
    begin:()=>reference,hasReferences:()=>true,
    validate:async(capture,proof,check)=>{check();assert.equal(capture,reference);assert.equal(proof.generation,'2');verified++;},
  }};
  selector.value='';scope.category_id=null;
  value.rotationBlank=blank;
  value.pageEntries=[{...blank,revision:'1',is_original:true,category_id:null},selected,untouched];
  value.thumbnailScope=scope;
  value.thumbnailPayloads=new Map([['untouched',untouched]]);
  value.categoryPage={generation:'1',entries:[{id:'category',name:'Category',active_count:'2'}],
    counts:{active:'2',saved_active:'0'},next_cursor:null};
  const next=policy('2');
  const move={id:'moved',revision:'2',category_id:'saved'};
  const counts={active:'2',saved_active:'1',entries:{category:'1',saved:'1'}};
  value.itemNext={collection_id:'collection',generation:'1',identity:'untouched',position:'2',scope:['catalog-items',null,false,'Flagship']};
  value.client.readPeerChanges=async()=>({rows:[move],counts});
  value.client.boardObservationPage=async()=>assert.fail('An applicable delta must not reload the Board window');
  const projected=await value.preparePeerBoardUpdate(scope,next,()=>{},selected);
  const prepared=await value.prepareQuietBoardsRefresh(scope,()=>{},selected,{rotationBoardPicker:true,projected});
  assert.equal(verified,1);
  assert.equal(prepared.draft,reference);
  assert.equal(prepared.blank.generation,'2');
  assert.equal(prepared.categories.counts.saved_active,'1');
  assert.deepEqual(prepared.page.next_cursor,{...value.itemNext,generation:'2'});
  assert.deepEqual(prepared.page.entries.map(row=>[row.id,row.category_id]),[['moved','saved'],['untouched','category']]);
  assert.deepEqual([...prepared.deferredFrames.cache.keys()],['untouched']);
  assert.equal(prepared.selection,null);
  assert.equal(prepared.deferredFrames.selection.revision,'2');
  value.client.readPeerChanges=async()=>({rows:[{...move,id:ROTATION_BLANK_ID}],counts});
  assert.equal(await value.preparePeerBoardUpdate(scope,next,()=>{},selected),null);
}));

test('Saved Boards stage peer observations without replacing the visible Library with a retry screen',()=>withRecordDom(async()=>{
  const {value}=fixture(),scope=value.pageScope,incoming=board('incoming','2','Blue');
  value.view='saved';value.recordRotations={section:'boards'};
  const page={generation:'2',entries:[incoming],category_page:{generation:'2',entries:[{id:'category'}],next_cursor:null},observation:scope.authority};
  value.client.boardObservationPage=async(_category,_authority,options)=>{
    assert.equal(options.previewCount,0);
    return page;
  };
  value.items=async(_cursor,valid,_offset,{prepared})=>{
    valid();assert.equal(prepared.quietBoards,true);assert.equal(prepared.page,page);
    value.pageEntries=prepared.page.entries;
  };
  value.invalidateOwnedLibrary=()=>assert.fail('A verified observation must keep Saved available');
  await value.refreshOwnedLibrary({epoch:1,session:1,scope});
  assert.deepEqual(value.pageEntries,[incoming]);
}));

test('Switching from Boards to Deleted reads the destination with the current authority in one observation',()=>withRecordDom(async()=>{
  const {value}=fixture(),scope=value.pageScope;
  value.client.boardObservationPage=async(category,authority,options)=>{
    assert.equal(category,null);assert.equal(authority,scope.authority);assert.equal(options.trashed,true);
    return {generation:'2',entries:[],category_page:{generation:'2',entries:[],next_cursor:null},observation:authority};
  };
  value.items=async(cursor,valid,offset,{prepared,reason})=>{
    valid();assert.equal(cursor,null);assert.equal(offset,0);assert.equal(reason,'navigation');
    assert.equal(prepared.categories.generation,'2');assert.equal(prepared.policy.generation,'2');
  };
  await value.loadLibraryView('deleted',()=>{});
  assert.equal(value.view,'deleted');
}));

test('Saved and Deleted start at the top of their own All view and retain scroll only on refresh',()=>withRecordDom(async()=>{
  const {value,list}=laterPageFixture({view:'saved'});
  value.pageScope={...value.pageScope,category_id:null};
  await value.drawItems(()=>{});
  assert.equal(list.scrollTop,0);
  list.scrollTop=240;list.scrollLeft=16;
  await value.drawItems(()=>{});
  assert.equal(list.scrollTop,240);assert.equal(list.scrollLeft,16);
  value.navigateLibraryItems=valid=>{
    const trashed=value.view==='deleted';
    value.pageScope={...value.pageScope,trashed};
    value.pageEntries=value.pageEntries.map(row=>({...row,trashed,deleted_utc:trashed?'2026-11-18T13:00:00Z':null}));
    return value.drawItems(valid);
  };
  await value.loadLibraryView('deleted',()=>{});
  assert.equal(list.scrollTop,0);assert.equal(list.scrollLeft,0);
  list.scrollTop=80;
  await value.loadLibraryView('saved',()=>{});
  assert.equal(list.scrollTop,0);
}));

test('Saved category navigation uses its requested category with freshly acquired authority',()=>withRecordDom(async()=>{
  const {value,selector}=fixture(),incoming=board('incoming','2','Blue');
  value.view='saved';value.pageScope=null;value.recordRotations={section:'boards'};selector.value='category';
  value.client.ownedPolicy=async()=>policy('2');
  value.client.boardObservationPage=async(category,observation)=>{
    assert.equal(category,'category');assert.equal(observation.policy_revision,policy('2').policy_revision);
    return {generation:'3',entries:[incoming],category_page:{generation:'3',entries:[{id:category}],next_cursor:null},observation};
  };
  value.items=async(_cursor,valid,_offset,{prepared})=>{
    valid();assert.equal(prepared.category,'category');assert.equal(prepared.page.entries[0],incoming);
  };
  await value.navigateLibraryItems(()=>{});
}));

test('Peer Board counts advance during page recovery and ignore old or retired replies',()=>withRecordDom(async()=>{
  const {value}=fixture(),paints=[];
  value.workspace.capabilities={observation_version:1};
  value.getCategoryRail=()=>({paintActiveCounts:snapshot=>paints.push(snapshot.entries)});
  const response=(generation,source,destination)=>({generation,active:'73',saved_active:'0',entries:{source,destination}});
  let reply=response('2','72','1');
  value.client.boardCategoryCounts=async authority=>{assert.deepEqual(authority,scope('1').authority);return reply;};
  value.watchBoardCategoryCounts();
  const watcher=value.boardCountWatch.watcher;
  // Opening Rotations must use the same observation as the Boards tab.
  value.rotation={active:true,boardsNav:{open:true}};
  value.watchBoardCategoryCounts();
  assert.equal(value.boardCountWatch.watcher,watcher);
  value.pageScope=null;
  await watcher.invalidate();
  reply=response('3','70','3');await watcher.invalidate();
  reply=response('2','72','1');await watcher.invalidate();
  assert.deepEqual(paints,[{source:'72',destination:'1'},{source:'70',destination:'3'}]);
  const late=deferred();reply=late.promise;
  const running=watcher.invalidate();await Promise.resolve();
  value.rotation.boardsNav.open=false;
  value.watchBoardCategoryCounts();
  late.resolve(response('4','69','4'));
  await running;
  assert.equal(paints.length,2);
  value.rotation.boardsNav.open=true;
  value.watchBoardCategoryCounts();
  assert.equal(value.boardCountWatch.watcher,watcher);
  assert.deepEqual(paints.at(-1),{source:'69',destination:'4'});
  value.stopBoardCountWatch();
}));

test('Late thumbnails cannot publish after category, view, window, session or lifecycle retirement',()=>withRecordDom(async()=>{
  for(const mode of ['category','view','offset','session','epoch','closed']){
    const {value,list,selector}=fixture(),pending=deferred();value.client.boardDetails=()=>pending.promise;
    const reading=value.drawItems(()=>{}),rejected=assert.rejects(reading,{code:'owned_cancelled'});
    if(mode==='category')selector.value='other';if(mode==='view')value.view='deleted';if(mode==='offset')value.galleryOffset=4;
    if(mode==='session')value.librarySession++;if(mode==='epoch')value.epoch++;if(mode==='closed')value.library.open=false;
    pending.resolve([board('old')]);await rejected;assert.equal(list.children.length,0,mode);assert.equal(value.thumbnailPayloads,undefined,mode);
  }
}));

test('Prepared thumbnails must match current row identity, revision, category and lifecycle',()=>withRecordDom(async()=>{
  for(const change of [{id:'other'},{revision:'9'},{category_id:'other'},{trashed:true},{is_original:true}]){
    const {value,names,detail}=fixture(),current=board('old','1','Blue');await value.drawItems(()=>{},null,[current]);
    value.selected=current;value.board(detail,current.message);
    await assert.rejects(value.drawItems(()=>{},null,[{...current,...change,message:message('Orange') }]),{code:'stale_revision'});
    assert.deepEqual(names(),['old']);assert.equal(detail.paintedBits[0],'Blue');assert.equal(value.selected,current);
  }
}));

test('An unchanged offscreen selected revision reuses verified content without another detail read',()=>withRecordDom(async()=>{
  const {value}=fixture(),calls=refreshTransport(value,{offscreen:true}),selected=board('old','2','Blue');
  const prepared=await value.prepareLibraryRefresh(value.pageScope,()=>{},selected);
  assert.deepEqual(prepared.selection.message,selected.message);assert.equal(calls.filter(call=>call.startsWith('details:')).length,1);
  assert.equal(calls.at(-1),'policy');
}));

function laterPageFixture({backwards=false,view='boards',generation='2'}={}){
  const f=fixture(),{value}=f,trashed=view==='deleted',users=view==='saved',recent=view!=='boards';
  const query=(users?'catalog-user-':'catalog-')+'items'+(recent?'-recent':'');
  const cursor=(identity,stamp='1')=>({collection_id:'collection',generation:stamp,position:'99',identity,scope:[query,'category',trashed,'Flagship']});
  const record=id=>({...board(id,'2','Blue'),trashed,captured_utc:'2026-11-18T12:00:00Z',deleted_utc:trashed?'2026-11-18T13:00:00Z':null,category_name:'Category'});
  const rows=Array.from({length:8},(_,i)=>record('later-'+i)),first=[record('first')];
  Object.assign(value,{view,pageEntries:rows,pageScope:{...scope('1'),trashed,...(users?{users_only:true}:{}),...(recent?{recent:true}:{})},
    galleryOffset:4,itemPageAnchor:cursor('boundary'),itemBackwards:backwards,itemPrevious:cursor('later-0'),itemCursor:cursor('later-0'),itemNext:cursor('later-7')});
  const requests=[];
  value.client.ownedPolicy=async()=>policy(generation);value.client.get=async()=>({id:'category'});
  value.client.deletedOriginals=async()=>({generation,entries:[]});
  value.client.page=async(op,options)=>{
    if(op==='page_categories')return {generation,entries:[{id:'category',name:'Category',revision:'1',active_count:'50',deleted_count:'8'}],counts:{active:'50',deleted:'8',saved_active:'50',saved_deleted:'8'},next_cursor:null};
    requests.push(options);const entries=options.cursor||options.backwards?rows:first;
    return {generation,entries,previous_cursor:entries===rows?cursor('later-0',generation):null,next_cursor:cursor(entries.at(-1).id,generation)};
  };
  value.client.boardDetails=async entries=>entries.map(entry=>({...entry,message:message('Blue')}));
  return {...f,rows,first,requests,cursor};
}

test('Deferred refresh retains the verified later-page boundary and direction for Boards, Saved and Deleted',()=>withRecordDom(async()=>{
  for(const view of ['boards','saved','deleted'])for(const backwards of [false,true]){
    const {value,rows,requests}=laterPageFixture({view,backwards}),anchor=value.itemPageAnchor;
    const prepared=await value.prepareLibraryRefresh(value.pageScope,()=>{});
    assert.deepEqual(prepared.page.entries,rows);assert.deepEqual(requests[0].cursor,{...anchor,generation:'2'});
    assert.equal(Boolean(requests[0].backwards),backwards);assert.equal(anchor.generation,'1');
    assert.equal(prepared.cursor.generation,'2');assert.equal(prepared.backwards,backwards);assert.equal(prepared.offset,4);
    assert.equal(requests.length,1);assert.equal(Boolean(requests[0].users_only),view==='saved');assert.equal(Boolean(requests[0].recent),view!=='boards');
  }
}));

test('Later-page adoption preserves selected preview, focus, scroll, frame and future navigation boundaries',()=>withRecordDom(async()=>{
  const {value,list,detail,root,rows,selector,names}=laterPageFixture(),selected={...rows[4],revision:'1',message:message('Green')};
  await value.drawItems(()=>{},{scrollLeft:85},rows.slice(4));value.selected=selected;value.board(detail,selected.message);
  const focused=list.querySelector('[data-item]');root.activeElement=focused;
  focused.focus=options=>{root.activeElement=focused;if(!options?.preventScroll)list.scrollTop=0;};
  await value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
  assert.deepEqual(names(),rows.slice(4).map(row=>row.name));assert.equal(value.selected.id,selected.id);assert.equal(value.selected.revision,'2');
  assert.equal(detail.paintedBits[0],'Blue');assert.equal(value.galleryOffset,4);assert.equal(value.itemPageAnchor.identity,'boundary');
  assert.equal(value.itemPageAnchor.generation,'2');assert.equal(value.itemPrevious.generation,'2');assert.equal(value.itemNext.generation,'2');
  assert.equal(list.scrollLeft,85);assert.equal(list.scrollTop,23);assert.equal(root.activeElement,focused);assert.equal(selector.value,'category');
}));

test('An empty or unrelated retained window falls back once to a coherent first page',()=>withRecordDom(async()=>{
  for(const empty of [false,true]){
    const {value,requests,first}=laterPageFixture(),read=value.client.page;
    value.client.page=async(op,options)=>{const result=await read(op,options);return op==='page_items'&&options.cursor?{...result,entries:empty?[]:[board('unrelated','2')]}:result;};
    const prepared=await value.prepareLibraryRefresh(value.pageScope,()=>{});
    assert.deepEqual(prepared.page.entries,first);assert.equal(requests.length,2);assert.equal(requests[1].cursor,null);
    assert.equal(prepared.cursor,null);assert.equal(prepared.backwards,false);assert.equal(prepared.offset,0);assert.equal(prepared.resetPosition,true);
  }
}));

test('Invalid collection, generation, query or missing page anchors use the first-page fallback',()=>withRecordDom(async()=>{
  for(const change of [{collection_id:'foreign'},{generation:'0'},{scope:['catalog-items','other',false,'Flagship']},{position:'0'},null]){
    const {value,requests,first}=laterPageFixture();value.itemPageAnchor=change===null?null:{...value.itemPageAnchor,...change};
    const prepared=await value.prepareLibraryRefresh(value.pageScope,()=>{});
    assert.deepEqual(prepared.page.entries,first);assert.equal(requests.length,1);assert.equal(requests[0].cursor,null);
    assert.equal(prepared.resetPosition,true);assert.equal(prepared.offset,0);
  }
}));

test('A rejected positional hint falls back once, but transport or generation failures never retry as first page',()=>withRecordDom(async()=>{
  for(const code of ['invalid_page_cursor','library_unavailable','stale_page']){
    const {value,requests}=laterPageFixture(),read=value.client.page;
    value.client.page=async(op,options)=>{if(op==='page_items'&&options.cursor){requests.push(options);throw libraryError(code);}return read(op,options);};
    const result=value.prepareLibraryRefresh(value.pageScope,()=>{});
    if(code==='invalid_page_cursor'){const prepared=await result;assert.equal(prepared.resetPosition,true);assert.equal(requests.length,2);}
    else{await assert.rejects(result,{code});assert.equal(requests.length,1);}
  }
}));

test('Backwards end pages and unchanged-generation cursors keep their exact query shape',()=>withRecordDom(async()=>{
  for(const end of [false,true]){
    const {value,requests,rows}=laterPageFixture({generation:'1',backwards:end});
    if(end)value.itemPageAnchor=null;
    const prepared=await value.prepareLibraryRefresh(value.pageScope,()=>{});
    assert.deepEqual(prepared.page.entries,rows);assert.equal(prepared.resetPosition,false);assert.equal(requests.length,1);
    assert.equal(requests[0].cursor?.generation??null,end?null:'1');assert.equal(Boolean(requests[0].backwards),end);
  }
}));

test('New carousel frame or page navigation retires an already staged quiet refresh',()=>withRecordDom(async()=>{
  for(const mode of ['frame','anchor','direction']){
    const {value}=laterPageFixture(),pending=deferred();let applied=0;
    value.prepareLibraryRefresh=()=>pending.promise;value.items=async()=>{applied++;};
    const refresh=value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
    if(mode==='frame')value.galleryOffset=0;if(mode==='anchor')value.itemPageAnchor={...value.itemPageAnchor};if(mode==='direction')value.itemBackwards=true;
    pending.resolve({category:'category'});assert.equal(await refresh,false);assert.equal(applied,0);assert.equal(value.invalidations,undefined);
  }
}));

test('A later-page preview read still requires closing policy and generation agreement',()=>withRecordDom(async()=>{
  for(const field of ['collection','policy_revision','generation']){
    const {value,list}=laterPageFixture();let calls=0;
    value.client.ownedPolicy=async()=>({...policy('2'),...(calls++?{[field]:'changed'}:{})});
    await assert.rejects(value.prepareLibraryRefresh(value.pageScope,()=>{},value.pageEntries[4]),{code:field==='generation'?'stale_page':'connected_unauthorized'});
    assert.equal(list.children.length,0);assert.equal(value.pageScope.generation,'1');
  }
}));

test('Saved and Deleted later-page refreshes preserve single and bulk selection, inline preview, focus and vertical scroll',()=>withRecordDom(async document=>{
  for(const view of ['saved','deleted'])for(const multiple of [false,true]){
    const {value,list,root,rows,selector}=laterPageFixture({view}),create=document.createElement;
    document.createElement=tag=>{const element=create(tag);element.focus=options=>{root.activeElement=element;if(!options?.preventScroll)list.scrollTop=0;};return element;};
    try{
      value.clearInlineLibraryPreview=LibraryPanel.prototype.clearInlineLibraryPreview;
      value.buttons=()=>value.syncInlineLibraryPreview();
      await value.drawItems(()=>{});
      value.selected=multiple?null:{...rows[1],revision:'1',message:message('Green')};
      const key=view==='saved'?'savedSelection':'deletedSelection',anchor=view==='saved'?'savedAnchor':'deletedAnchor';
      value[key]=new Set(multiple?[rows[1].id,rows[2].id]:[rows[1].id]);value[anchor]=rows[1].id;value.syncInlineLibraryPreview();
      root.activeElement=list.querySelectorAll('[data-item]')[1];list.scrollTop=230;
      await value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
      assert.deepEqual([...value[key]],multiple?[rows[1].id,rows[2].id]:[rows[1].id]);assert.equal(value[anchor],rows[1].id);
      assert.equal(root.activeElement.dataset.item,rows[1].id);assert.equal(list.scrollTop,230);assert.equal(selector.value,'category');
      if(multiple){assert.equal(value.selected,null);assert.equal(value.inlineBoardPreview,null);}
      else{assert.equal(value.selected.revision,'2');assert.equal(value.inlineBoardPreview.element.paintedBits[0],'Blue');assert.equal(value.inlineBoardPreview.host.dataset[view==='saved'?'savedRow':'deletedRow'],rows[1].id);}
    }finally{document.createElement=create;}
  }
}));

test('A removed category resets page position and gives focus to the fallback list instead of a detached row',()=>withRecordDom(async()=>{
  const {value,list,root,rows,requests,selector,names}=laterPageFixture();
  await value.drawItems(()=>{},{scrollLeft:85},rows.slice(4));value.selected={...rows[4]};root.activeElement=list.querySelector('[data-item]');
  list.focus=options=>{assert.equal(options.preventScroll,true);root.activeElement=list;};
  value.client.get=async()=>{throw libraryError('category_missing');};
  await value.refreshOwnedLibrary({epoch:1,session:1,scope:value.pageScope});
  assert.equal(requests.length,1);assert.equal(requests[0].category_id,null);assert.equal(requests[0].cursor,null);
  assert.deepEqual(names(),['first']);assert.equal(value.galleryOffset,0);assert.equal(value.itemPageAnchor,null);assert.equal(value.itemBackwards,false);
  assert.equal(selector.value,'');assert.equal(value.selected,null);assert.equal(root.activeElement,list);assert.equal(list.scrollLeft,0);assert.equal(list.scrollTop,0);
}));
