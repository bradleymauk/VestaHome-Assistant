import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {navigationRoot} from './library-test-dom.mjs';

// Product paging/selection ownership, not native browser focus or layout proof.
function fixture(view='saved') {
  const value=Object.create(LibraryPanel.prototype),nodes=new Map(),events=[];
  const q=selector=>{if(!nodes.has(selector))nodes.set(selector,{style:{},value:selector==='[data-category]'?'category':'',isConnected:true,replaceChildren(){}});return nodes.get(selector);};
  const previous={anchor:'before'},next={anchor:'after'},entries=[{id:'new',revision:'1',category_id:'category',is_original:false}];
  Object.assign(value,{view,epoch:1,library:{open:true,querySelector:q,querySelectorAll:()=>[]},workspace:{isConnected:true},
    client:{catalog:true,unresolved:false,page:async(op,args)=>{events.push({op,args});return {generation:'9',entries,next_cursor:null,previous_cursor:null};},deletedOriginals:async()=>({generation:'9',entries:[]}),mutate:()=>assert.fail('Paging cannot mutate')},
    categoryPage:{generation:'9'},categoryUsersOnly:view==='saved',pageScope:{generation:'9',category_id:'category',trashed:view==='deleted'},pageEntries:[{id:'old'}],itemPrevious:previous,itemNext:next,itemCursor:previous,
    savedSelection:new Set(['old','other']),deletedSelection:new Set(['old','other']),savedAnchor:'old',deletedAnchor:'other',selected:{id:'old'}});
  value.run=async(_dialog,operation)=>operation(()=>{if(value.epoch!==1||!value.library.open||!value.workspace.isConnected)throw {code:'library_session_changed'};});
  value.cancelLibraryHover=value.drawCategoryRail=value.drawGraphicColors=()=>{};value.closeInlineSaved=()=>events.push('cancel-inline');value.drawItems=async()=>{value.galleryReady=true;};
  navigationRoot(value.library);return {value,q,events,entries,previous,next};
}

function keyboardFixture(view='saved') {
  const base=fixture(view),{value,q,events}=base;let rows=[];
  const entry=id=>({id,revision:'1',category_id:'category',is_original:false,trashed:view==='deleted',message:{synthetic:id}});
  const old=['old0','old1','old2'].map(entry),fresh=['new0','new1','new2','new3'].map(entry);
  const render=()=>{rows=value.pageEntries.map(item=>({dataset:{item:item.id},isConnected:true,disabled:false,hidden:false,matches:()=>false,closest(selector){return selector==='[data-item]'?this:null;},getBoundingClientRect:()=>({height:40}),setAttribute(){}}));};
  value.pageEntries=old;render();value.library.querySelectorAll=()=>rows;q('[data-items]').clientHeight=120;q('[data-items]').contains=row=>rows.includes(row);
  value.drawItems=async()=>{render();value.galleryReady=true;};value.buttons=value.board=()=>{};value.workspace.edit=()=>assert.fail('Navigation cannot load or publish');
  value.client.get=async id=>{events.push({point:id});return [...old,...fresh].find(item=>item.id===id);};
  value.client.page=async(op,args)=>{events.push({op,args});return args.limit===1?{generation:'9'}:{generation:'9',entries:fresh,next_cursor:null,previous_cursor:null};};
  const key=(key,index,modifiers={})=>({key,target:rows[index],...modifiers,preventDefault(){this.defaultPrevented=true;},stopPropagation(){this.stopped=true;}});
  return {...base,key};
}

test('Saved and Deleted Previous retain scope/projection and clear all selection before reading, without mutations',async()=>{
  for(const view of ['saved','deleted']){
    const {value,events,previous,q}=fixture(view),read=value.client.page;
    value.client.page=async(op,args)=>{assert.equal(value.savedSelection.size,0);assert.equal(value.deletedSelection.size,0);assert.equal(value.selected,null);return read(op,args);};
    await value.navigateLibraryPage(-1);
    assert.deepEqual(events.find(event=>event.op),{op:'page_items',args:{limit:32,cursor:previous,trashed:view==='deleted',category_id:'category',backwards:true,include_details:true,recent:true,...(view==='saved'?{users_only:true}:{})}});
    assert.equal(value.savedAnchor,null);assert.equal(value.deletedAnchor,null);assert.equal(value.selected,null);assert.deepEqual(value.pageEntries.map(entry=>entry.id),['new']);assert.equal(value.focusAfterElement,q('[data-item]'));
  }
});

test('Next uses the same generation fence and preserves paging-button focus when another page remains',async()=>{
  const {value,events,next,q}=fixture();value.client.page=async(op,args)=>{events.push({op,args});return {generation:'9',entries:[{id:'new'}],previous_cursor:{anchor:'before-new'},next_cursor:{anchor:'after-new'}};};
  await value.navigateLibraryPage(1);assert.equal(events.find(event=>event.op).args.cursor,next);assert.equal(events.find(event=>event.op).args.backwards,undefined);assert.equal(value.focusAfterElement,q('[data-next]'));
  await value.navigateLibraryPage(-1);assert.equal(value.focusAfterElement,q('[data-previous]'));
});

test('Empty page fallback is programmatically focusable without selecting any item',async()=>{
  const {value,q}=fixture();value.library.querySelector=selector=>selector==='[data-item]'?null:q(selector);value.client.page=async()=>({generation:'9',entries:[],next_cursor:null,previous_cursor:null});
  await value.navigateLibraryPage(-1);assert.equal(value.focusAfterElement,q('[data-items]'));assert.equal(q('[data-items]').tabIndex,-1);assert.equal(value.selected,null);assert.equal(value.savedSelection.size,0);
});

test('First-page Previous and busy uncertain detached modal or invalid requests preserve selection without reading',async()=>{
  for(const mode of ['first','busy','uncertain','detached','closed','modal','drag','view','direction']){
    const {value,events}=fixture();if(mode==='first')value.itemPrevious=null;if(mode==='busy')value.working=true;if(mode==='uncertain')value.client.unresolved=true;if(mode==='detached')value.workspace.isConnected=false;if(mode==='closed')value.library.open=false;if(mode==='modal')value.purge={open:true};if(mode==='drag')value.drag={};if(mode==='view')value.view='other';
    await value.navigateLibraryPage(mode==='direction'?0:-1);assert.deepEqual(events,[]);assert.deepEqual([...value.savedSelection],['old','other']);
  }
});

test('Late generation category tab session and failed page reads cannot retain old targets or select new ones',async()=>{
  for(const mode of ['generation','category','view','session','failed']){
    const {value,q}=fixture();value.client.page=async()=>{if(mode==='failed')throw {code:'library_unavailable'};if(mode==='category')q('[data-category]').value='other';if(mode==='view')value.view='deleted';if(mode==='session')value.epoch++;return {generation:mode==='generation'?'10':'9',entries:[{id:'new'}],previous_cursor:null,next_cursor:null};};
    await assert.rejects(value.navigateLibraryPage(-1),{code:mode==='generation'?'stale_page':mode==='failed'?'library_unavailable':'library_session_changed'});
    assert.deepEqual(value.pageEntries,[]);assert.equal(value.pageScope,null);assert.equal(value.itemPrevious,null);assert.equal(value.itemNext,null);assert.equal(value.savedSelection.size,0);assert.equal(value.deletedSelection.size,0);assert.equal(value.selected,null);
  }
});

test('Previous metadata control is distinct from Graphics carousel and explains disabled recovery states',()=>{
  const {value,q}=fixture();value.syncLibraryPaging();assert.equal(q('[data-previous]').hidden,false);assert.equal(q('[data-previous]').disabled,false);
  value.itemPrevious=value.itemCursor=null;value.syncLibraryPaging();assert.equal(q('[data-previous]').disabled,true);assert.match(q('[data-previous]').title,/first page/);
  value.client.unresolved=true;value.syncLibraryPaging();assert.match(q('[data-previous]').title,/original outcome/);
  value.client.unresolved=false;value.working=true;value.syncLibraryPaging();assert.match(q('[data-previous]').title,/Wait/);
  value.working=false;value.view='graphics';value.syncLibraryPaging();assert.equal(q('[data-previous]').hidden,true);assert.equal(q('[data-library-paging]').hidden,true);
});

test('Plain arrows cross Saved/Deleted page boundaries, replace old selection and point-validate the new row',async()=>{
  for(const view of ['saved','deleted'])for(const [name,index,identity,reverse] of [['ArrowDown',2,'new0',false],['ArrowUp',0,'new3',true]]){
    const {value,key,events}=keyboardFixture(view),event=key(name,index);await value.handleLibraryKey(event);
    assert.equal(event.defaultPrevented,true);assert.equal(event.stopped,true);const pages=events.filter(item=>item.op);assert.equal(pages.length,2);assert.equal(pages[0].args.limit,32);assert.equal(pages[0].args.backwards===true,reverse);assert.equal(pages[1].args.limit,1);
    assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],[identity]);assert.equal(value.selected.id,identity);assert.equal(value.focusAfterElement.dataset.item,identity);assert.equal(events.filter(item=>item.point).length,1);
  }
});

test('Plain Page Up/Down carries viewport distance into at most one adjacent metadata page',async()=>{
  for(const view of ['saved','deleted'])for(const [name,index,identity] of [['PageDown',1,'new1'],['PageUp',1,'new2']]){
    const {value,key,events}=keyboardFixture(view);await value.handleLibraryKey(key(name,index));assert.equal(value.selected.id,identity);assert.equal(events.filter(item=>item.op&&item.args.limit===32).length,1);
  }
  const {value,key,q}=keyboardFixture();q('[data-items]').clientHeight=10000;await value.handleLibraryKey(key('PageDown',2));assert.equal(value.selected.id,'new3');
});

test('Modified navigation remains page-bounded and cannot create an off-page selection',async()=>{
  for(const view of ['saved','deleted'])for(const modifiers of [{shiftKey:true},{ctrlKey:true},{metaKey:true},{ctrlKey:true,shiftKey:true}]){
    const {value,key,events}=keyboardFixture(view);value.savedSelection=value.deletedSelection=new Set(['old2']);value.savedAnchor=value.deletedAnchor='old2';
    const row=key('PageDown',2,modifiers);row.target.focus=()=>{};row.target.scrollIntoView=()=>{};await value.handleLibraryKey(row);
    assert.equal(events.some(item=>item.op&&item.args.limit===32),false);assert.equal(events.some(item=>item.point?.startsWith('new')),false);
    assert.ok([...(view==='saved'?value.savedSelection:value.deletedSelection)].every(id=>id.startsWith('old')));
  }
});

test('Collection edge navigation never invents another page, and stale pointed reads cannot select a new row',async()=>{
  for(const view of ['saved','deleted']){
    const edge=keyboardFixture(view);edge.value.itemNext=null;await edge.value.handleLibraryKey(edge.key('ArrowDown',2));assert.equal(edge.events.some(item=>item.op&&item.args.limit===32),false);
    const {value,key}=keyboardFixture(view);value.client.get=async()=>({...value.pageEntries[0],revision:'2'});
    await assert.rejects(value.handleLibraryKey(key('ArrowDown',2)),{code:'stale_revision'});assert.equal(value.selected,null);assert.equal(value.savedSelection.size,0);assert.equal(value.deletedSelection.size,0);assert.equal(value.focusAfterElement,null);
  }
});

test('Late keyboard page hand-off cannot select from a replacement page, session or disconnected owner',async()=>{
  for(const mode of ['scope','session','disconnected']){
    const {value,key}=keyboardFixture();value.selectLibraryItem=()=>assert.fail('Obsolete page selection');
    const run=value.run;value.run=async(dialog,operation)=>{await run(dialog,operation);if(mode==='scope')value.pageScope={...value.pageScope};if(mode==='session')value.librarySession=99;if(mode==='disconnected')value.workspace.isConnected=false;};
    await value.handleLibraryKey(key('ArrowDown',2));assert.equal(value.selected,null);
  }
});

test('Plain Saved/Deleted Home/End selects collection endpoints with one bounded query and pointed validation',async()=>{
  for(const view of ['saved','deleted'])for(const [name,identity] of [['Home','new0'],['End','new3']]){
    const {value,key,events}=keyboardFixture(view),event=key(name,1);await value.handleLibraryKey(event);
    const requests=events.filter(item=>item.op);assert.equal(requests.length,2);assert.deepEqual(requests[0].args,{limit:32,cursor:null,trashed:view==='deleted',category_id:'category',include_details:true,recent:true,...(name==='End'?{backwards:true}:{}),...(view==='saved'?{users_only:true}:{})});
    assert.equal(requests[1].args.limit,1);assert.equal(value.selected.id,identity);assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],[identity]);assert.equal(value.focusAfterElement.dataset.item,identity);assert.equal(event.defaultPrevented,true);
  }
});

test('Endpoint already on the current page reuses metadata while still validating the pointed item',async()=>{
  for(const view of ['saved','deleted'])for(const [name,identity] of [['Home','old0'],['End','old2']]){
    const {value,key,events}=keyboardFixture(view);value.itemPrevious=value.itemNext=null;await value.handleLibraryKey(key(name,1));
    assert.equal(events.some(item=>item.op&&item.args.limit===32),false);assert.equal(events.filter(item=>item.point).length,1);assert.equal(value.selected.id,identity);
  }
});

test('Modified Home/End stays page-bounded for focus-only and range selection',async()=>{
  for(const view of ['saved','deleted'])for(const name of ['Home','End'])for(const modifiers of [{ctrlKey:true},{metaKey:true},{shiftKey:true},{ctrlKey:true,shiftKey:true}]){
    const {value,key,events}=keyboardFixture(view);value.savedSelection=value.deletedSelection=new Set(['old1']);value.savedAnchor=value.deletedAnchor='old1';
    const event=key(name,1,modifiers);for(const row of value.library.querySelectorAll('[data-item]')){row.focus=()=>{};row.scrollIntoView=()=>{};}
    await value.handleLibraryKey(event);assert.equal(events.some(item=>item.op&&item.args.limit===32),false);assert.ok([...(view==='saved'?value.savedSelection:value.deletedSelection)].every(id=>id.startsWith('old')));
  }
});

test('Endpoint selection rejects generation category view and failed page reads before admitting targets',async()=>{
  for(const view of ['saved','deleted'])for(const mode of ['generation','category','view','failed']){
    const {value,key,q,events}=keyboardFixture(view);value.client.page=async()=>{if(mode==='failed')throw {code:'library_unavailable'};if(mode==='category')q('[data-category]').value='other';if(mode==='view')value.view='graphics';return {generation:mode==='generation'?'10':'9',entries:[{id:'new'}],next_cursor:null,previous_cursor:null};};
    await assert.rejects(value.handleLibraryKey(key('End',1)),{code:mode==='generation'?'stale_page':mode==='failed'?'library_unavailable':'library_session_changed'});assert.equal(value.selected,null);assert.deepEqual(value.pageEntries,[]);assert.equal(events.some(item=>item.point),false);
  }
});

test('Endpoint point-read failures and late owner/page replacement cannot select or advance row focus',async()=>{
  for(const view of ['saved','deleted']){
    const stale=keyboardFixture(view);stale.value.client.get=async()=>({...stale.value.pageEntries[0],revision:'2'});
    await assert.rejects(stale.value.handleLibraryKey(stale.key('End',1)),{code:'stale_revision'});assert.equal(stale.value.selected,null);assert.equal(stale.value.focusAfterElement,null);
    for(const mode of ['scope','session','detached-row']){
      const {value,key}=keyboardFixture(view);value.client.get=()=>assert.fail('No obsolete endpoint read');const run=value.run;
      value.run=async(dialog,operation)=>{await run(dialog,operation);if(mode==='scope')value.pageScope={...value.pageScope};if(mode==='session')value.librarySession=99;if(mode==='detached-row')for(const row of value.library.querySelectorAll('[data-item]'))row.isConnected=false;};
      await value.handleLibraryKey(key('End',1));assert.equal(value.selected,null);
    }
  }
});

test('Empty endpoint and blocked direct jump requests never mutate or acquire a selection',async()=>{
  for(const mode of ['empty','busy','uncertain','drag','inline','modal','closed','invalid']){
    const {value,events}=keyboardFixture();if(mode==='empty')value.client.page=async()=>({generation:'9',entries:[],next_cursor:null,previous_cursor:null});if(mode==='busy')value.working=true;if(mode==='uncertain')value.client.unresolved=true;if(mode==='drag')value.drag={};if(mode==='inline')value.inlineSaved={};if(mode==='modal')value.purge={open:true};if(mode==='closed')value.library.open=false;
    await value.jumpLibraryList(mode==='invalid'?'Other':'End');if(mode==='empty'){assert.equal(value.selected,null);assert.deepEqual(value.pageEntries,[]);}else assert.deepEqual(events,[]);
  }
});
