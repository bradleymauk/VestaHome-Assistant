import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {LibraryNavigation} from '../custom_components/vestahome/frontend/library-navigation.js';
import {readLibraryCategories} from '../custom_components/vestahome/frontend/library-category-rail.js';

test('Preview reveal focuses its existing selected carousel row without a selection read or clearing preview',async()=>{
  const selected={id:'selected',revision:'1'},row={dataset:{item:'selected'},isConnected:true,focus(){this.focused=true;},scrollIntoView(){}},api={selected,working:false,unresolved:false,dragging:false,view:'graphics',galleryReady:true,connected:true,entries:[selected],galleryOffset:0,pageScope:{},epoch:1,session:1,surface:{open:true,querySelectorAll:()=>[row]},selectLibraryItem(){assert.fail('Preview reveal must not start a selection read');}};
  await new LibraryNavigation(api).focusCarouselIdentity(selected.id,{revealOnly:true});assert.equal(row.focused,true);assert.equal(api.selected,selected);
});

test('Category rails and pickers read all metadata in one generation before rendering',async()=>{
  const cursor={identity:'first'},first={generation:'9',entries:[{id:'first'}],next_cursor:cursor},calls=[];
  const client={page:async(operation,options)=>{calls.push([operation,options]);return {generation:'9',entries:[{id:'second'}],next_cursor:null};}};
  const result=await readLibraryCategories(client,{include_counts:true},()=>{},first);
  assert.deepEqual(calls,[['page_categories',{limit:32,cursor,include_counts:true}]]);
  assert.deepEqual(result.entries.map(entry=>entry.id),['first','second']);
  for(const page of [{generation:'10',entries:[],next_cursor:null},first,{...first,entries:[{id:'second'}]}]){
    client.page=async()=>page;
    await assert.rejects(readLibraryCategories(client,{},()=>{},first),{code:'stale_page'});
  }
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
  const source=await readFile(new URL('../custom_components/vestahome/frontend/library-panel.js',import.meta.url),'utf8');
  const editor=await readFile(new URL('../custom_components/vestahome/frontend/rotation-editor.js',import.meta.url),'utf8');
  assert.match(source,/insertAdjacentHTML\('afterend','<button data-view="saved">Saved<\/button>'\)/u);
  assert.match(editor,/insertBefore\(this.tab,q\(root,'\[data-view="graphics"\]'\).nextSibling\)/u);
  assert.match(source,/data-view="graphics"/u);assert.match(source,/data-view="deleted"/u);
});
