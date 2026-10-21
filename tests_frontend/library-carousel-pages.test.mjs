import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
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

// Real panel routing over bounded synthetic metadata; no native focus claim.
function fixture() {
  const nodes=new Map(),events=[],value=Object.create(LibraryPanel.prototype);
  const q=key=>{if(!nodes.has(key))nodes.set(key,{style:{},value:'',isConnected:true,textContent:'',replaceChildren(){}});return nodes.get(key);};
  const first=Array.from({length:32},(_,index)=>({id:String(index)})),last=[{id:'32'},{id:'33'}],after={anchor:'after-31'},before={anchor:'before-32'};
  const library={open:true,querySelector:q,querySelectorAll:()=>[]};
  Object.assign(value,{library,view:'graphics',galleryReady:true,galleryOffset:28,pageEntries:first,pageScope:{generation:'7',category_id:null,trashed:false},categoryPage:{generation:'7'},categoryUsersOnly:false,itemNext:after,itemPrevious:null,
    workspace:{isConnected:true,shadowRoot:{activeElement:q('[data-carousel-next]')}},client:{catalog:false,unresolved:false,page:async(op,args)=>{events.push({op,args});return {generation:'7',entries:args.backwards?first:last,next_cursor:args.backwards?after:null,previous_cursor:args.backwards?null:before};}}});
  value.run=async(_dialog,operation)=>operation(()=>{});value.cancelLibraryHover=value.drawCategoryRail=value.clearSelection=()=>{};
  value.drawItems=async()=>{value.galleryReady=true;events.push({window:value.galleryOffset,identities:value.pageEntries.slice(value.galleryOffset,value.galleryOffset+4).map(entry=>entry.id)});};
  navigationRoot(library);return {value,events,nodes,q,first,last,after,before};
}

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
