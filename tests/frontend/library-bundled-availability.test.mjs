import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {readFileSync} from 'node:fs';
import {navigationRoot} from './library-test-dom.mjs';

// Exercise product presentation and its admitted metadata boundary, not a demo UI.
function fixture() {
  const panel=Object.create(LibraryPanel.prototype),nodes=new Map(),events=[];
  const control=selector=>{if(!nodes.has(selector))nodes.set(selector,{style:{},value:'user-category',textContent:'',replaceChildren(){}});return nodes.get(selector);};
  Object.assign(panel,{workspace:{isConnected:true},view:'deleted',categoryPage:{generation:'7'},categoryUsersOnly:false,library:{querySelector:control,querySelectorAll:()=>[]},
    client:{owned:true,ownedPolicy:async()=>({collection:'library',policy_revision:'1',generation:'7'}),catalog:true,unresolved:false,page:async(op,args)=>{events.push([op,args]);return {generation:'7',entries:[],next_cursor:null};},deletedOriginals:async()=>assert.fail('Deleted must not read global originals')}});
  panel.cancelLibraryHover=panel.drawCategoryRail=panel.clearSelection=()=>{};panel.drawItems=async()=>{};
  navigationRoot(panel.library);return {panel,events};
}

test('A removed Deleted category falls back to All categories without reading board frames',async()=>{
  const {panel,events}=fixture();await panel.items(null,()=>{});
  assert.equal(panel.pageEntries.length,0);assert.equal(panel.pageScope.category_id,null);
  assert.deepEqual(events.filter(event=>event[0]==='page_items').map(event=>event[1].category_id),['user-category',null]);
  assert.equal(events[0][0],'page_items');
  assert.equal(events.some(event=>Array.isArray(event)&&event[0]==='get'),false);
});

test('An existing Deleted category stays selected when its last board is restored',async()=>{
  const {panel,events}=fixture();panel.categoryPage.entries=[{id:'user-category'}];
  await panel.items(null,()=>{});
  assert.equal(panel.pageScope.category_id,'user-category');
  assert.deepEqual(events.filter(event=>event[0]==='page_items').map(event=>event[1].category_id),['user-category']);
});

test('Deleted offers selected recovery and has no restore-all-bundled control',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/library-panel.js',import.meta.url),'utf8');
  assert.match(source,/data-restore-selected/);
  assert.doesNotMatch(source,/data-restore-bundled|RestoreAllBundled/);
});

test('Failed, stale and detached Deleted metadata reads admit no page targets',async()=>{
  for(const mode of ['failed','stale','detached']){
    const {panel}=fixture();panel.pageScope={generation:'7'};
    let detached=false;panel.client.page=async()=>{if(mode==='failed')throw new Error('synthetic failure');detached=mode==='detached';return {generation:mode==='stale'?'8':'7',entries:[]};};
    await assert.rejects(panel.items(null,()=>{if(detached)throw new Error('detached');},0,{expectedGeneration:'7'}),mode==='stale'?{code:'stale_page'}:mode==='failed'?/synthetic failure/:/detached/);
    assert.equal(panel.pageScope,null);assert.deepEqual(panel.pageEntries,[]);
  }
});
