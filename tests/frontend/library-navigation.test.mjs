import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryNavigation,LibraryReadSlot,readStableLibraryPage} from '../../custom_components/vestahome/frontend/library-navigation.js';

test('Board wheel gestures use the active product adapter and leave unrelated scrolling alone',()=>{
  const list={scrollLeft:0,scrollWidth:100,clientWidth:100,querySelectorAll:()=>[]};
  const navigation=new LibraryNavigation({surface:{querySelector:()=>list}});
  const pages=[];
  for(const product of ['Flagship','Note']){
    const adapter={view:'boards',blocked:false,canPage:direction=>direction>0,navigate:direction=>pages.push([product,direction])};
    const wheel={deltaX:12,deltaY:0,preventDefault(){this.defaultPrevented=true;}};
    navigation.scrollBoards(wheel,adapter);
    assert.equal(wheel.defaultPrevented,true);
    const vertical={deltaX:0,deltaY:12,preventDefault(){assert.fail('Vertical wheel must stay available');}};
    navigation.scrollBoards(vertical,adapter);
    navigation.scrollBoards({deltaX:12,deltaY:0,preventDefault(){assert.fail('A retired window must not consume wheel input');}},{...adapter,blocked:true});
  }
  assert.deepEqual(pages,[['Flagship',1],['Note',1]]);
});

test('latest Library read cancels retry backoff and rejects a retired reply', {timeout:2000}, async()=>{
  const slot=new LibraryReadSlot();
  const first=slot.start(active=>active);
  let reply;
  const received=new Promise(resolve=>{reply=resolve;});
  const result=first.read(()=>received);
  const retired=assert.rejects(result,{code:'owned_cancelled'});
  const backoff=first.wait(14);
  const replacement=slot.start(active=>active);
  await backoff;
  reply('retired');
  await retired;
  slot.finish(first);
  assert.equal(await replacement.read(async()=>'verified'),'verified');
  slot.retire();
  assert.equal(replacement.current(),false);
});
import {readCategoryPages,readLibraryCategories} from '../../custom_components/vestahome/frontend/library-category-rail.js';
import {LibraryRecordRotations} from '../../custom_components/vestahome/frontend/library-record-rotations.js';

test('Library page reads share retry backoff and retire a superseded view before another request',async()=>{
  const attempts=[],waits=[];
  let current=true;
  const check=()=>{if(!current)throw Object.assign(new Error(),{code:'owned_cancelled'});};
  const read=async attempt=>{
    attempts.push(attempt);
    if(attempt<2)throw Object.assign(new Error(),{code:'stale_page'});
    return 'verified';
  };
  assert.equal(await readStableLibraryPage(read,check,async attempt=>waits.push(attempt)),'verified');
  assert.deepEqual(attempts,[0,1,2]);
  assert.deepEqual(waits,[1]);
  attempts.length=0;
  await assert.rejects(readStableLibraryPage(read,check,async()=>{current=false;}),{code:'owned_cancelled'});
  assert.deepEqual(attempts,[0,1]);
  attempts.length=0;waits.length=0;current=true;
  assert.equal(await readStableLibraryPage(read,check,async attempt=>waits.push(attempt),{delayFirstRetry:true}),'verified');
  assert.deepEqual(waits,[1,2]);
});

test('A retired Rotation catalog aborts shared retry backoff before a new view reads',async()=>{
  const policy={collection:'collection',policy_revision:'1',generation:'1'};
  const entered=Promise.withResolvers();
  let reads=0, commits=0, busy=true;
  const client={generation:1,owned:true,async ownedPolicy(){
    reads++;
    if(busy){entered.resolve();throw Object.assign(new Error(),{code:'library_busy'});}
    return policy;
  }};
  const owner={client,epoch:1,workspace:{isConnected:true},library:{open:true},view:'saved',pageScope:{authority:policy},
    reportLibraryReadFailure(){assert.fail('Superseded reads must not show a recovery prompt');}};
  const rotations=Object.assign(Object.create(LibraryRecordRotations.prototype),{
    owner,workspace:owner.workspace,epoch:1,section:'rotations',sync(){},
    async prepare(){return {catalog:{scope:policy}};},
    commit(){commits++;},
  });
  const old=rotations.openCatalog({waitForPreview:false});
  await entered.promise;
  const retired=rotations.catalogRead;
  rotations.retireCatalogRead();
  assert.equal(retired.signal.aborted,true);
  busy=false;
  await rotations.openCatalog({waitForPreview:false});
  await old;
  assert.deepEqual([reads,commits],[3,1]);
});

test('Preview reveal focuses its existing selected carousel row without a selection read or clearing preview',async()=>{
  const selected={id:'selected',revision:'1'},row={dataset:{item:'selected'},isConnected:true,focus(){this.focused=true;},scrollIntoView(){}},api={selected,working:false,unresolved:false,dragging:false,view:'boards',galleryReady:true,connected:true,entries:[selected],galleryOffset:0,pageScope:{},epoch:1,session:1,surface:{open:true,querySelectorAll:()=>[row]},selectLibraryItem(){assert.fail('Preview reveal must not start a selection read');}};
  await new LibraryNavigation(api).focusCarouselIdentity(selected.id,{revealOnly:true});assert.equal(row.focused,true);assert.equal(api.selected,selected);
});

for(const product of [null,'Note'])test(`${product??'Flagship'} category rails and pickers guard every metadata continuation`,async()=>{
  const cursor={identity:'first'},first={generation:'9',entries:[{id:'first'}],next_cursor:cursor},calls=[];
  const check=()=>{};
  const client={product,page:async(operation,options,valid)=>{
    assert.equal(valid,check);
    calls.push([operation,options]);return {generation:'9',entries:[{id:'second'}],next_cursor:null};
  }};
  const result=await readLibraryCategories(client,{include_counts:true},check,first);
  assert.deepEqual(calls,[['page_categories',{limit:32,cursor,include_counts:true}]]);
  assert.deepEqual(result.entries.map(entry=>entry.id),['first','second']);
  for(const page of [{generation:'10',entries:[],next_cursor:null},first,{...first,entries:[{id:'second'}]}]){
    client.page=async()=>page;
    await assert.rejects(readLibraryCategories(client,{},()=>{},first),{code:'stale_page'});
  }
});

test('Category paging checks collection and its request budget before following a cursor',async()=>{
  const first={generation:'9',entries:[{id:'first'}],next_cursor:{collection_id:'current',identity:'first'}};
  const read=()=>assert.fail('The unadmitted continuation must not be requested');
  await assert.rejects(readCategoryPages(read,()=>{},first,128,'retired'),{code:'connected_unauthorized'});
  await assert.rejects(readCategoryPages(read,()=>{},first,1,'current'),{code:'stale_page'});
});

test('Navigation port performs one bounded page read and rejects late session or scope replacement',async()=>{
  for(const mode of ['current','session','scope']){
    const scope={generation:'9',category_id:null},entry={id:'next'},row={dataset:{item:'next'},isConnected:true},events=[];let reads=0;
    const fields=new Map([['[data-category]',{value:''}],['[data-next]',{isConnected:true}],['[data-item]',row],['[data-items]',{}]]);
    const api={working:false,unresolved:false,dragging:false,connected:true,view:'saved',epoch:1,session:2,pageScope:scope,entries:[],itemNext:{cursor:'next'},modalOpen:false,
      surface:{open:true,querySelector:key=>fields.get(key),querySelectorAll:()=>[row]},
      items:async(cursor,valid,offset,options)=>{reads++;assert.deepEqual(cursor,{cursor:'next'});assert.equal(offset,0);assert.equal(options.expectedGeneration,'9');valid();api.pageScope={...scope};api.entries=[entry];api.itemNext=null;},
      run:async operation=>{await operation(()=>{});if(mode==='session')api.session++;if(mode==='scope')api.pageScope={...api.pageScope};},
      selectLibraryItem:item=>events.push(item.id)};
    await new LibraryNavigation(api).navigateLibraryPage(1,{selectionOffset:0});assert.equal(reads,1);assert.deepEqual(events,mode==='current'?['next']:[],mode);
  }
});

test('Saved uses the normal Library request owner and clears the previous category',async()=>{
  const category={value:'old-category'},status={textContent:'old-status'},calls=[];
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{view:'deleted',working:false,client:{unresolved:false},
    library:{dataset:{},querySelector:selector=>selector==='[data-category]'?category:status},
    run:async(_dialog,action)=>action(()=>{}),items:async(cursor,valid)=>{valid();calls.push({view:panel.view,category:category.value,cursor});}});
  await panel.switchLibraryView('saved');
  assert.deepEqual(calls,[{view:'saved',category:'',cursor:null}]);
  assert.equal(status.textContent,'');
  await panel.switchLibraryView('saved');assert.equal(calls.length,1);
  panel.client.unresolved=true;await panel.switchLibraryView('deleted');assert.equal(calls.length,1);
});

test('Production Library inserts Saved after Boards before the rotation editor inserts Rotations',async()=>{
  const source=await readFile(new URL('../../custom_components/vestahome/frontend/library-panel.js',import.meta.url),'utf8');
  const editor=await readFile(new URL('../../custom_components/vestahome/frontend/rotation-editor.js',import.meta.url),'utf8');
  assert.match(source,/insertAdjacentHTML\('afterend','<button data-view="saved">Saved<\/button>'\)/u);
  assert.match(editor,/insertBefore\(this.tab,q\(root,'\[data-view="boards"\]'\).nextSibling\)/u);
  assert.match(source,/data-view="boards"/u);assert.match(source,/data-view="deleted"/u);
});
