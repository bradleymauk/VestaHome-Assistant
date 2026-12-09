import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {navigationRoot} from './library-test-dom.mjs';

// Exercise product presentation and its admitted metadata boundary, not a demo UI.
function fixture() {
  const panel=Object.create(LibraryPanel.prototype),nodes=new Map(),events=[];
  const control=selector=>{if(!nodes.has(selector))nodes.set(selector,{style:{},value:'user-category',textContent:'',replaceChildren(){}});return nodes.get(selector);};
  Object.assign(panel,{workspace:{isConnected:true},view:'deleted',categoryPage:{generation:'7'},categoryUsersOnly:false,library:{querySelector:control,querySelectorAll:()=>[]},
    client:{catalog:true,unresolved:false,page:async(op,args)=>{events.push([op,args]);return {generation:'7',entries:[],next_cursor:null};},deletedOriginals:async()=>{events.push('originals');return {generation:'7',entries:[{id:'hidden-original'}]};}}});
  panel.cancelLibraryHover=panel.drawCategoryRail=panel.clearSelection=()=>{};panel.drawItems=async()=>{};
  navigationRoot(panel.library);return {panel,button:control('[data-restore-bundled]'),events};
}

test('A removed Deleted category falls back to All categories and retains bundled recovery',async()=>{
  const {panel,button,events}=fixture();await panel.items(null,()=>{});panel.syncBundledRecoveryAction();
  assert.equal(panel.pageEntries.length,0);assert.equal(panel.pageScope.category_id,null);assert.equal(button.hidden,false);assert.equal(button.disabled,false);
  assert.deepEqual(events.filter(event=>event[0]==='page_items').map(event=>event[1].category_id),['user-category',null]);
  assert.equal(events.filter(event=>event==='originals').length,1);assert.equal(events[0][0],'page_items');
  assert.equal(events.some(event=>Array.isArray(event)&&event[0]==='get'),false);
});

test('An existing Deleted category stays selected when its last board is restored',async()=>{
  const {panel,events}=fixture();panel.categoryPage.entries=[{id:'user-category'}];
  await panel.items(null,()=>{});
  assert.equal(panel.pageScope.category_id,'user-category');
  assert.deepEqual(events.filter(event=>event[0]==='page_items').map(event=>event[1].category_id),['user-category']);
});

test('Hide and restore refreshes toggle availability; empty and user-save-only Deleted do not offer bundled recovery',async()=>{
  const {panel,button}=fixture();let entries=[];panel.client.deletedOriginals=async()=>({generation:'7',entries});
  for(const hidden of [false,true,false]){
    entries=hidden?[{id:'bundled'}]:[];await panel.items(null,()=>{});panel.syncBundledRecoveryAction();assert.equal(button.hidden,!hidden);
  }
  panel.client.page=async()=>({generation:'7',entries:[{id:'deleted-user-save',is_original:false}],next_cursor:null});
  await panel.items(null,()=>{});panel.syncBundledRecoveryAction();assert.equal(button.hidden,true);
  panel.client.catalog=false;panel.client.deletedOriginals=()=>assert.fail('Legacy user-only stores have no catalog query');
  await panel.items(null,()=>{});panel.syncBundledRecoveryAction();assert.equal(button.hidden,true);
});

test('Failed, stale and detached metadata reads clear prior bundled availability and admit no page targets',async()=>{
  for(const mode of ['failed','stale','detached']){
    const {panel,button}=fixture();panel.deletedOriginalSnapshot={generation:'7',entries:[{id:'old'}]};panel.pageScope={generation:'7'};
    let detached=false;panel.client.deletedOriginals=async()=>{assert.equal(button.hidden,true);if(mode==='failed')throw new Error('synthetic failure');detached=mode==='detached';return {generation:mode==='stale'?'8':'7',entries:[{id:'new'}]};};
    await assert.rejects(panel.items(null,()=>{if(detached)throw new Error('detached');}),mode==='stale'?{code:'stale_page'}:mode==='failed'?/synthetic failure/:/detached/);
    assert.equal(panel.deletedOriginalSnapshot,null);assert.equal(panel.pageScope,null);assert.deepEqual(panel.pageEntries,[]);assert.equal(button.hidden,true);
  }
});

test('Other tabs, mismatched generation, busy and uncertain states cannot enable bundled recovery',()=>{
  const {panel,button}=fixture();panel.pageScope={generation:'7'};panel.deletedOriginalSnapshot={generation:'7',entries:[{id:'original'}]};
  for(const view of ['boards','saved']){panel.view=view;panel.syncBundledRecoveryAction();assert.equal(button.hidden,true);}
  panel.view='deleted';panel.deletedOriginalSnapshot.generation='8';panel.syncBundledRecoveryAction();assert.equal(button.hidden,true);
  panel.deletedOriginalSnapshot.generation='7';panel.working=true;panel.syncBundledRecoveryAction();assert.equal(button.hidden,false);assert.equal(button.disabled,true);
  panel.working=false;panel.client.unresolved=true;panel.syncBundledRecoveryAction();assert.equal(button.disabled,true);
});

test('Deferred templates never enable the active bundled-board action',()=>{
  const {panel,button}=fixture();panel.pageScope={generation:'7'};panel.client.catalog=false;panel.templates={state:{state:'ready'},deletedEntries:()=>assert.fail('Deferred UI must not read Templates')};panel.syncBundledRecoveryAction();assert.equal(button.hidden,true);assert.equal(button.disabled,true);
});
