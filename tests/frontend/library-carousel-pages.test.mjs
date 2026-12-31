import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryCarouselScrollState,libraryCarouselScrollTarget} from '../../custom_components/vestahome/frontend/library-panel.js';
import {navigationRoot} from './library-test-dom.mjs';

test('Paging keeps enabled controls visually steady but blocked, without brightening unavailable controls',async()=>{
  for(const fail of [false,true]){
    const make=disabled=>({disabled,attributes:new Map(),setAttribute(key,value){this.attributes.set(key,value);},removeAttribute(key){this.attributes.delete(key);}});
    const active=make(false),unavailable=make(true),error={textContent:''},library={open:true,querySelector:()=>error,querySelectorAll:()=>[active,unavailable]};
    const value=Object.assign(Object.create(LibraryPanel.prototype),{library,workspace:{isConnected:true},epoch:1,working:false});
    value.cancelLibraryHover=value.closeLibraryContext=value.clearDrag=()=>{};value.buttons=()=>{active.disabled=value.working;};
    let release;const pending=new Promise(resolve=>{release=resolve;});
    const operation=value.run(library,async()=>{await pending;if(fail)throw {code:'library_unavailable'};});
    assert.equal(value.working,true);assert.equal(active.disabled,true);assert.equal(active.attributes.has('data-library-busy'),true);
    assert.equal(unavailable.disabled,true);assert.equal(unavailable.attributes.has('data-library-busy'),false);
    release();await operation;
    assert.equal(value.working,false);assert.equal(active.disabled,false);assert.equal(active.attributes.has('data-library-busy'),false);assert.equal(unavailable.disabled,true);
  }
});

test('A failed Deleted tab read gives refresh guidance while uncertain writes retain original-outcome guidance',async()=>{
 for(const readOnly of [true,false]){
  const error={textContent:''},library={open:true,querySelector:()=>error,querySelectorAll:()=>[]};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{library,workspace:{isConnected:true},epoch:1,working:false});
  value.cancelLibraryHover=value.closeLibraryContext=value.clearDrag=value.buttons=()=>{};
  await value.run(library,async()=>{throw {code:'invalid_library_response'};},{readOnly});
  if(readOnly){assert.match(error.textContent,/could not be refreshed/);assert.doesNotMatch(error.textContent,/operation not confirmed|original outcome/);}
  else assert.match(error.textContent,/operation not confirmed.*original outcome/);
 }
});

// Real panel routing over bounded synthetic metadata; no native focus claim.
function fixture() {
  const nodes=new Map(),events=[],value=Object.create(LibraryPanel.prototype);
  const q=key=>{if(!nodes.has(key))nodes.set(key,{style:{},value:'',isConnected:true,textContent:'',replaceChildren(){}});return nodes.get(key);};
  const first=Array.from({length:32},(_,index)=>({id:String(index)})),last=[{id:'32'},{id:'33'}],after={anchor:'after-31'},before={anchor:'before-32'};
  const library={open:true,querySelector:q,querySelectorAll:()=>[]};
  Object.assign(value,{library,view:'boards',galleryReady:true,galleryOffset:28,pageEntries:first,pageScope:{generation:'7',category_id:null,trashed:false},categoryPage:{generation:'7'},categoryUsersOnly:false,itemNext:after,itemPrevious:null,
    workspace:{isConnected:true,shadowRoot:{activeElement:q('[data-carousel-next]')}},client:{owned:true,ownedPolicy:async()=>({collection:'library',policy_revision:'1',generation:'7'}),catalog:false,unresolved:false,page:async(op,args)=>{events.push({op,args});return {generation:'7',entries:args.backwards?first:last,next_cursor:args.backwards?after:null,previous_cursor:args.backwards?null:before};}}});
  value.run=async(_dialog,operation)=>operation(()=>{});value.buttons=value.cancelLibraryHover=value.drawCategoryRail=value.clearSelection=()=>{};
  value.client.boardDetails=async entries=>entries.map(entry=>({...entry,trashed:false}));value.waitForLibraryPageRetry=async()=>{};
  value.drawItems=async()=>{value.galleryReady=true;events.push({window:value.galleryOffset,identities:value.pageEntries.slice(value.galleryOffset,value.galleryOffset+4).map(entry=>entry.id)});};
  navigationRoot(library);return {value,events,nodes,q,first,last,after,before};
}

function narrowFixture() {
  const f=fixture(),list=f.q('[data-items]');let left=0;
  list.clientWidth=192;list.scrollWidth=530;
  Object.defineProperty(list,'scrollLeft',{configurable:true,get:()=>left,set:value=>{left=Math.max(0,Math.min(list.scrollWidth-list.clientWidth,value));}});
  list.querySelectorAll=()=>Array.from({length:4},(_,index)=>({offsetLeft:100+index*134,focus:()=>f.events.push({focused:index})}));
  return {...f,list};
}

test('Narrow card scrolling uses measured card starts and clamps the last card into view',()=>{
  const {list}=narrowFixture();assert.deepEqual(libraryCarouselScrollState(list),{previous:false,next:true});
  const forward=[];while(libraryCarouselScrollState(list).next){list.scrollLeft=libraryCarouselScrollTarget(list,1);forward.push(list.scrollLeft);}
  assert.deepEqual(forward,[134,268,338]);assert.deepEqual(libraryCarouselScrollState(list),{previous:true,next:false});
  const backward=[];while(libraryCarouselScrollState(list).previous){list.scrollLeft=libraryCarouselScrollTarget(list,-1);backward.push(list.scrollLeft);}
  assert.deepEqual(backward,[268,134,0]);
  for(const invalid of [undefined,{}, {clientWidth:0,scrollWidth:530,scrollLeft:0},{clientWidth:192,scrollWidth:NaN,scrollLeft:0}])assert.deepEqual(libraryCarouselScrollState(invalid),{previous:false,next:false});
  assert.deepEqual(libraryCarouselScrollState({clientWidth:192,scrollWidth:192.5,scrollLeft:0}),{previous:false,next:false});
});

test('Rendered card edges resolve zoomed scroll ranges without stranding the next arrow',async()=>{
  for(const scale of [.75,1,1.25,1.5]){
    const {value,list,events}=narrowFixture();let left=0;
    list.clientWidth=729;list.scrollWidth=938;
    Object.defineProperty(list,'scrollLeft',{configurable:true,get:()=>left,set:position=>{left=Math.max(0,Math.min(198.857,position));}});
    list.getBoundingClientRect=()=>({left:100,right:100+729*scale});
    list.querySelectorAll=()=>[0,236,472,708].map(position=>({offsetLeft:position,getBoundingClientRect:()=>({left:100+(position-left)*scale,right:100+(position-left+219.857)*scale})}));
    assert.equal(libraryCarouselScrollState(list).next,true);
    await value.navigateLibraryCarousel(1);
    assert.equal(list.scrollLeft,198.857);
    assert.deepEqual(libraryCarouselScrollState(list),{previous:true,next:false});
    await value.navigateLibraryCarousel(1);
    assert.ok(events.some(event=>event.op==='page_items'));
  }
});

test('Narrow arrows reveal all admitted cards before requesting the next metadata page',async()=>{
  const {value,list,events,q,last}=narrowFixture(),selection={id:'28'};value.selected=selection;
  for(const expected of [134,268,338]){await value.navigateLibraryCarousel(1);assert.equal(list.scrollLeft,expected);assert.deepEqual(events,[]);assert.equal(value.galleryOffset,28);assert.equal(value.selected,selection);assert.equal(q('[data-carousel-prev]').disabled,false);}
  await value.navigateLibraryCarousel(1);assert.deepEqual(value.pageEntries,last);assert.equal(list.scrollLeft,0);assert.equal(events.filter(event=>event.op).length,1);
});

test('An unscrollable zoomed card overhang advances instead of repeating the same clamped position',async()=>{
  const {value,list,events,last}=narrowFixture();let left=641.1428833;
  list.clientWidth=277;list.scrollWidth=938;
  Object.defineProperty(list,'scrollLeft',{configurable:true,get:()=>left,set:position=>{left=Math.max(0,Math.min(641.1428833,position));}});
  list.getBoundingClientRect=()=>({left:301.9910889,right:600.2857361});
  list.querySelectorAll=()=>[0,236,472,708].map(position=>({offsetLeft:position,getBoundingClientRect:()=>({left:312.8482361+position-left,right:542.8482513+position-left})}));
  assert.equal(libraryCarouselScrollState(list).next,true);
  await value.navigateLibraryCarousel(1);
  assert.deepEqual(value.pageEntries,last);assert.equal(list.scrollLeft,0);
  assert.equal(events.filter(event=>event.op==='page_items').length,1);
});

test('A measured final clamp disables the arrow until rows or viewport geometry change',async()=>{
  const {value,list,q}=narrowFixture();let left=641.1428833;
  value.galleryOffset=0;value.pageEntries=value.pageEntries.slice(0,4);value.itemNext=null;
  list.clientWidth=277;list.scrollWidth=938;
  Object.defineProperty(list,'scrollLeft',{configurable:true,get:()=>left,set:position=>{left=Math.max(0,Math.min(641.1428833,position));}});
  list.getBoundingClientRect=()=>({left:301.9910889,right:600.2857361});
  const rows=[0,236,472,708].map(position=>({offsetLeft:position,getBoundingClientRect:()=>({left:312.8482361+position-left,right:542.8482513+position-left})}));
  list.querySelectorAll=()=>rows;
  await value.navigateLibraryCarousel(1);
  assert.equal(q('[data-carousel-next]').disabled,true);
  assert.equal(libraryCarouselScrollState(list).next,false);
  list.clientWidth=278;assert.equal(libraryCarouselScrollState(list).next,true);
  list.clientWidth=277;rows[3]={...rows[3]};assert.equal(libraryCarouselScrollState(list).next,true);
});

test('Narrow previous returns to the prior window right edge before scrolling its cards',async()=>{
  const {value,list,events}=narrowFixture();value.galleryOffset=4;value.workspace.shadowRoot.activeElement=null;
  await value.navigateLibraryCarousel(-1);assert.equal(value.galleryOffset,0);assert.equal(list.scrollLeft,338);assert.equal(events.length,1);
  events.length=0;await value.navigateLibraryCarousel(-1);assert.equal(list.scrollLeft,268);assert.deepEqual(events,[]);
});

test('True collection-edge arrows remain available while cards are offscreen and give focus back at the edge',async()=>{
  const {value,list,events,q}=narrowFixture();value.pageEntries=value.pageEntries.slice(0,4);value.galleryOffset=0;value.itemNext=null;
  value.syncCarouselButtons();assert.equal(q('[data-carousel-prev]').disabled,true);assert.equal(q('[data-carousel-next]').disabled,false);
  for(let index=0;index<3;index++)await value.navigateLibraryCarousel(1);
  assert.equal(q('[data-carousel-next]').disabled,true);assert.deepEqual(events,[{focused:3}]);
  value.workspace.shadowRoot.activeElement=q('[data-carousel-prev]');events.length=0;
  for(let index=0;index<3;index++)await value.navigateLibraryCarousel(-1);
  assert.equal(list.scrollLeft,0);assert.equal(q('[data-carousel-prev]').disabled,true);assert.deepEqual(events,[{focused:0}]);
  list.clientWidth=600;list.scrollWidth=600;value.syncCarouselButtons();assert.equal(q('[data-carousel-next]').disabled,true);
});

test('Narrow scrolling cannot bypass busy unresolved drag non-Graphics or not-ready admission',async()=>{
  for(const mode of ['busy','unresolved','drag','saved','not-ready']){
    const {value,list,events}=narrowFixture();if(mode==='busy')value.working=true;if(mode==='unresolved')value.client.unresolved=true;if(mode==='drag')value.drag={};if(mode==='saved')value.view='saved';if(mode==='not-ready')value.galleryReady=false;
    await value.navigateLibraryCarousel(1);assert.equal(list.scrollLeft,0);assert.deepEqual(events,[]);
  }
});

test('Next crosses one metadata page; Previous returns to its last window without a browser page cache',async()=>{
  const {value,events,q,first,last,after,before}=fixture();await value.navigateLibraryCarousel(1);
  assert.deepEqual(value.pageEntries,last);assert.equal(value.galleryOffset,0);assert.equal(value.itemNext,null);assert.deepEqual(value.itemPrevious,before);
  assert.deepEqual(events[0],{op:'page_items',args:{limit:32,cursor:after,trashed:false,category_id:null}});
  assert.deepEqual(events[1],{window:0,identities:['32','33']});assert.equal(value.focusAfterElement,q('[data-item]'));
  events.length=0;value.workspace.shadowRoot.activeElement=q('[data-carousel-prev]');await value.navigateLibraryCarousel(-1);
  assert.deepEqual(value.pageEntries,first);assert.equal(value.galleryOffset,28);assert.equal(value.itemPrevious,null);assert.deepEqual(value.itemNext,after);assert.equal(value.itemCursor,null);
  assert.deepEqual(events[0],{op:'page_items',args:{limit:32,cursor:before,trashed:false,category_id:null,backwards:true}});
  assert.deepEqual(events[1].identities,['28','29','30','31']);assert.equal(value.focusAfterElement,q('[data-carousel-prev]'));
  assert.equal(Object.keys(value).some(key=>/history|cache|breadcrumb/i.test(key)),false);
});

test('Page arrows retain focus when usable and true collection edges make no metadata request',async()=>{
  const {value,events,q}=fixture();value.client.page=async()=>({generation:'7',entries:Array.from({length:32},(_,i)=>({id:String(i+32)})),previous_cursor:{},next_cursor:{}});
  await value.navigateLibraryCarousel(1);assert.equal(value.focusAfterElement,q('[data-carousel-next]'));
  events.length=0;value.galleryOffset=0;value.itemPrevious=null;await value.navigateLibraryCarousel(-1);assert.deepEqual(events,[]);
  value.galleryOffset=28;value.itemNext=null;await value.navigateLibraryCarousel(1);assert.deepEqual(events,[]);
});

test('Changed generation category view and closed session cannot admit a cross-page window or preserve stale cursors',async()=>{
  for(const mode of ['generation','category','view','closed','failed']){
    const {value,events,q}=fixture();value.run=async(_dialog,operation)=>operation(()=>{if(!value.library.open)throw {code:'library_session_changed'};});
    value.client.page=async()=>{if(mode==='failed')throw {code:'library_unavailable'};if(mode==='category')q('[data-category]').value='changed';if(mode==='view')value.view='saved';if(mode==='closed')value.library.open=false;return {generation:mode==='generation'?'8':'7',entries:[{id:'new'}],next_cursor:null,previous_cursor:{}};};
    await assert.rejects(value.navigateLibraryCarousel(1),{code:mode==='generation'?'stale_page':mode==='failed'?'library_unavailable':'library_session_changed'});
    assert.equal(value.galleryReady,false);assert.deepEqual(value.pageEntries,[]);assert.equal(value.itemNext,null);assert.equal(value.itemPrevious,null);assert.equal(events.some(event=>'window' in event),false);
  }
});

test('Keyboard Left/Right cross only at page edges and select the pointed boundary after successful admission',async()=>{
  const {value,events,q}=fixture(),row={dataset:{item:'31'},matches:()=>false,closest:selector=>selector==='[data-item]'?row:null};q('[data-items]').contains=target=>target===row;
  value.focusCarouselIdentity=async id=>events.push({selected:id});
  await value.handleLibraryKey({key:'ArrowRight',target:row,preventDefault(){}});assert.deepEqual(events.at(-1),{selected:'32'});
  row.dataset.item='32';value.galleryOffset=0;events.length=0;await value.handleLibraryKey({key:'ArrowLeft',target:row,preventDefault(){}});assert.deepEqual(events.at(-1),{selected:'31'});
  value.itemPrevious=null;row.dataset.item='0';events.length=0;value.galleryOffset=0;await value.handleLibraryKey({key:'ArrowLeft',target:row,preventDefault(){}});assert.deepEqual(events,[]);
});

test('Late boundary selection after a changed session cannot select a row',async()=>{
  for(const mode of ['session','scope']){
    const {value}=fixture();value.epoch=1;value.focusCarouselIdentity=()=>assert.fail('Obsolete pointed selection');
    value.run=async(_dialog,operation)=>{await operation(()=>{});if(mode==='session')value.epoch++;else value.pageScope={...value.pageScope};};
    await value.navigateLibraryCarousel(1,{selectEdge:true});
  }
});

test('Graphics Home/End reach collection endpoints with one bounded page query, never a page walk',async()=>{
  const {value,events,q,first,last}=fixture();value.focusCarouselIdentity=async id=>events.push({selected:id});
  value.client.page=async(op,args)=>{events.push({op,args});return {generation:'7',entries:args.backwards?last:first,previous_cursor:args.backwards?{}:null,next_cursor:args.backwards?null:{}};};
  const row={dataset:{item:'31'},matches:()=>false,closest:selector=>selector==='[data-item]'?row:null};q('[data-items]').contains=target=>target===row;
  await value.handleLibraryKey({key:'End',target:row,preventDefault(){}});assert.deepEqual(events[0],{op:'page_items',args:{limit:32,cursor:null,trashed:false,category_id:null,backwards:true}});assert.deepEqual(events.at(-1),{selected:'33'});assert.equal(events.filter(event=>event.op).length,1);
  events.length=0;row.dataset.item='33';await value.handleLibraryKey({key:'Home',target:row,preventDefault(){}});assert.deepEqual(events[0],{op:'page_items',args:{limit:32,cursor:null,trashed:false,category_id:null}});assert.deepEqual(events.at(-1),{selected:'0'});assert.equal(events.filter(event=>event.op).length,1);
  events.length=0;await value.jumpLibraryCarousel('Home');assert.deepEqual(events,[{selected:'0'}]);
});

test('Endpoint navigation rejects stale generation category view and failed replies before selection',async()=>{
  for(const mode of ['generation','category','view','failed']){
    const {value,q}=fixture();value.focusCarouselIdentity=()=>assert.fail('Unadmitted endpoint');
    value.client.page=async()=>{if(mode==='failed')throw {code:'library_unavailable'};if(mode==='category')q('[data-category]').value='changed';if(mode==='view')value.view='saved';return {generation:mode==='generation'?'8':'7',entries:[{id:'endpoint'}],next_cursor:null,previous_cursor:{}};};
    await assert.rejects(value.jumpLibraryCarousel('End'),{code:mode==='generation'?'stale_page':mode==='failed'?'library_unavailable':'library_session_changed'});assert.equal(value.galleryReady,false);assert.deepEqual(value.pageEntries,[]);
  }
});

test('Endpoint navigation is inert while busy uncertain dragging not-ready or outside Graphics',async()=>{
  for(const mode of ['busy','uncertain','drag','not-ready','saved','invalid']){
    const {value,events}=fixture();if(mode==='busy')value.working=true;if(mode==='uncertain')value.client.unresolved=true;if(mode==='drag')value.drag={};if(mode==='not-ready')value.galleryReady=false;if(mode==='saved')value.view='saved';
    await value.jumpLibraryCarousel(mode==='invalid'?'Other':'End');assert.deepEqual(events,[]);
  }
});

test('Late endpoint selection requires the exact admitted page and original session',async()=>{
  for(const mode of ['scope','session','closed']){
    const {value}=fixture();value.epoch=1;value.focusCarouselIdentity=()=>assert.fail('Obsolete endpoint');
    value.run=async(_dialog,operation)=>{await operation(()=>{});if(mode==='scope')value.pageScope={...value.pageScope};if(mode==='session')value.epoch++;if(mode==='closed')value.library.open=false;};
    await value.jumpLibraryCarousel('End');
  }
});
