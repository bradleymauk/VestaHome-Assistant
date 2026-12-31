import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {navigationRoot} from './library-test-dom.mjs';

// Product paging/selection ownership, not native browser focus or layout proof.
function fixture(view='saved') {
  const value=Object.create(LibraryPanel.prototype),nodes=new Map(),events=[];
  const q=selector=>{if(!nodes.has(selector))nodes.set(selector,{style:{},value:selector==='[data-category]'?'category':'',isConnected:true,replaceChildren(){}});return nodes.get(selector);};
  const previous={anchor:'before'},next={anchor:'after'},entries=[{id:'new',revision:'1',category_id:'category',is_original:false}];
  Object.assign(value,{view,epoch:1,library:{open:true,querySelector:q,querySelectorAll:()=>[]},workspace:{shadowRoot:{activeElement:null},isConnected:true},
    client:{owned:true,ownedPolicy:async()=>({collection:'library',policy_revision:'1',generation:'9'}),catalog:true,unresolved:false,page:async(op,args)=>{events.push({op,args});return {generation:'9',entries,next_cursor:null,previous_cursor:null};},deletedOriginals:async()=>({generation:'9',entries:[]}),mutate:()=>assert.fail('Paging cannot mutate')},
    categoryPage:{generation:'9'},categoryUsersOnly:view==='saved',pageScope:{authority:{collection:'library',policy_revision:'1'},generation:'9',users_only:view==='saved',category_id:'category',trashed:view==='deleted'},pageEntries:[{id:'old'}],itemPrevious:previous,itemNext:next,itemCursor:previous,
    savedSelection:new Set(['old','other']),deletedSelection:new Set(['old','other']),savedAnchor:'old',deletedAnchor:'other',selected:{id:'old'}});
  value.run=async(_dialog,operation)=>operation(()=>{if(value.epoch!==1||!value.library.open||!value.workspace.isConnected)throw {code:'library_session_changed'};});
  value.cancelLibraryHover=value.drawCategoryRail=value.drawGraphicColors=()=>{};value.closeInlineSaved=()=>events.push('cancel-inline');value.drawItems=async()=>{value.galleryReady=true;};
  navigationRoot(value.library);return {value,q,events,entries,previous,next};
}

function keyboardFixture(view='saved') {
  const base=fixture(view),{value,q,events}=base;let rows=[];
  const entry=id=>({id,revision:'1',category_id:'category',is_original:false,trashed:view==='deleted',message:{synthetic:id}});
  const old=['old0','old1','old2'].map(entry),fresh=['new0','new1','new2','new3'].map(entry);
  const render=()=>{rows=value.pageEntries.map(item=>({dataset:{item:item.id},isConnected:true,disabled:false,hidden:false,matches:()=>false,closest(selector){return selector==='[data-item]'?this:null;},getBoundingClientRect:()=>({height:40}),getAttribute(key){return this[key];},focus(){value.focused=item.id;},setAttribute(){}}));};
  value.pageEntries=old;render();value.library.querySelectorAll=()=>rows;q('[data-items]').clientHeight=120;q('[data-items]').contains=row=>rows.includes(row);
  Object.assign(q('[data-items]'),{clientTop:0,scrollTop:0,getBoundingClientRect:()=>({top:0})});
  value.drawItems=async()=>{render();value.galleryReady=true;};value.buttons=value.board=()=>{};value.workspace.edit=()=>assert.fail('Navigation cannot load or publish');
  value.client.get=async id=>{events.push({point:id});return [...old,...fresh].find(item=>item.id===id);};
  value.client.page=async(op,args)=>{events.push({op,args});return {generation:'9',entries:fresh,next_cursor:null,previous_cursor:null};};
  const key=(key,index,modifiers={})=>({key,target:rows[index],...modifiers,preventDefault(){this.defaultPrevented=true;},stopPropagation(){this.stopped=true;}});
  return {...base,key};
}

for(const view of ['saved','deleted'])test(view+' keyboard appends one bounded window and preserves the preceding rows',async()=>{
  for(const [name,index,identity] of [['ArrowDown',2,'new0'],['PageDown',1,'new1'],['End',1,'new3']]){
    const {value,key,events}=keyboardFixture(view),first=value.pageEntries[0];
    const event=key(name,index);await value.handleLibraryKey(event);
    assert.equal(event.defaultPrevented,true);assert.equal(value.pageEntries[0],first);
    assert.equal(value.selected.id,identity);assert.equal(value.focused,identity);
    assert.equal(events.filter(item=>item.point).length,1);
    assert.deepEqual(events.filter(item=>item.op),[{op:'page_items',args:{limit:32,cursor:{anchor:'after'},trashed:view==='deleted',category_id:'category',include_details:true,recent:true,...(view==='saved'?{users_only:true}:{})}}]);
  }
});


test('Control navigation remains page-bounded and cannot create an off-page selection',async()=>{
  for(const view of ['saved','deleted'])for(const modifiers of [{ctrlKey:true},{metaKey:true},{ctrlKey:true,shiftKey:true}]){
    const {value,key,events}=keyboardFixture(view);value.savedSelection=value.deletedSelection=new Set(['old2']);value.savedAnchor=value.deletedAnchor='old2';
    const row=key('PageDown',2,modifiers);row.target.focus=()=>{};row.target.scrollIntoView=()=>{};await value.handleLibraryKey(row);
    assert.equal(events.some(item=>item.op&&item.args.limit===32),false);assert.equal(events.some(item=>item.point?.startsWith('new')),false);
    assert.ok([...(view==='saved'?value.savedSelection:value.deletedSelection)].every(id=>id.startsWith('old')));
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

test('Empty endpoint and blocked direct jump requests never mutate or acquire a selection',async()=>{
  for(const mode of ['empty','busy','uncertain','drag','inline','modal','closed','invalid']){
    const {value,events}=keyboardFixture();if(mode==='empty'){value.pageEntries=[];value.itemNext=null;value.selected=null;}if(mode==='busy')value.working=true;if(mode==='uncertain')value.client.unresolved=true;if(mode==='drag')value.drag={};if(mode==='inline')value.inlineSaved={};if(mode==='modal')value.purge={open:true};if(mode==='closed')value.library.open=false;
    await value.jumpLibraryList(mode==='invalid'?'Other':'End');if(mode==='empty'){assert.equal(value.selected,null);assert.deepEqual(value.pageEntries,[]);}else assert.deepEqual(events,[]);
  }
});
