import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {LibraryNavigation} from '../custom_components/vestahome/frontend/library-navigation.js';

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

test('Retained Saved links open Boards using the normal Library request owner',async()=>{
  const category={value:'old-category'},status={textContent:'old-status'},calls=[];
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{view:'deleted',working:false,client:{unresolved:false},
    library:{querySelector:selector=>selector==='[data-category]'?category:status},
    run:async(_dialog,action)=>action(()=>{}),items:async(cursor,valid)=>{valid();calls.push({view:panel.view,category:category.value,cursor});}});
  await panel.switchLibraryView('saved');
  assert.deepEqual(calls,[{view:'graphics',category:'',cursor:null}]);
  assert.equal(status.textContent,'');
  await panel.switchLibraryView('saved');assert.equal(calls.length,1);
  panel.client.unresolved=true;await panel.switchLibraryView('deleted');assert.equal(calls.length,1);
});

test('Production Library markup exposes Boards and Deleted without a Saved tab',async()=>{
  const source=await readFile(new URL('../custom_components/vestahome/frontend/library-panel.js',import.meta.url),'utf8');
  assert.doesNotMatch(source,/data-view=["']saved["']/u);
  assert.match(source,/data-view="graphics"/u);assert.match(source,/data-view="deleted"/u);
});
