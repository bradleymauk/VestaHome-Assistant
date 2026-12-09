import test from 'node:test';
import assert from 'node:assert/strict';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
import {refreshFixture,withRefreshClock} from './rotation-refresh-fixture.mjs';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';

test('Initial owned Library opening gets categories with the board page rather than prefetching them',()=>withRecordDom(()=>withRefreshClock(async()=>{
  const {panel,state}=await refreshFixture({active:false});panel.show=()=>{};panel.run=async(_dialog,operation)=>operation(()=>{});panel.selectInitialLibraryItem=async()=>{};
  await panel.openLibrary();assert.equal(state.requests.filter(row=>row.op==='items'&&row.include_categories).length,1);assert.equal(state.requests.some(row=>row.op==='categories'),false);assert.equal(panel.categoryPage.generation,panel.pageScope.generation);panel.policyWatch?.cancel();
})));

for(const view of ['boards','saved','deleted'])test(view+' batches category counts and reconciles the selected category and list position',()=>withRecordDom(()=>withRefreshClock(async()=>{
  const {panel,state,root}=await refreshFixture({active:false});panel.view=view;
  const selector=panel.library.querySelector('[data-category]'),list=panel.library.querySelector('[data-items]');selector.value=root;list.scrollTop=143;
  await panel.items(null,()=>{});
  assert.equal(state.requests.filter(row=>row.op==='items'&&row.include_categories).length,1);
  assert.equal(state.requests.some(row=>row.op==='categories'),false);
  assert.equal(selector.value,view==='deleted'?'':root);assert.equal(list.scrollTop,143);
  if(view==='deleted')assert.deepEqual(state.requests.filter(row=>row.op==='items').map(row=>row.category_id),[root,null]);
  assert.equal(panel.categoryPage.generation,panel.pageScope.generation);
  assert.equal(panel.pageScope.authority.policy_revision,'7');panel.policyWatch?.cancel();
})));

test('An explicit null supplement uses the normal paged category fallback',()=>withRecordDom(()=>withRefreshClock(async()=>{
  const {panel,client,state}=await refreshFixture({active:false});panel.view='saved';
  const original=client.hass;client.connect({...original,async callWS(frame){
    const reply=await original.callWS(frame);if(frame.action==='request'&&JSON.parse(frame.payload).include_categories){const body=JSON.parse(reply.payload);body.result.category_page=null;return {payload:JSON.stringify(body)};}return reply;
  }});
  await panel.items(null,()=>{});assert.equal(state.requests.filter(row=>row.op==='categories').length,1);assert.equal(panel.categoryPage.generation,panel.pageScope.generation);panel.policyWatch?.cancel();
})));

test('A category cache with the admitted generation is reused without requesting another supplement',()=>withRecordDom(()=>withRefreshClock(async()=>{
  const {panel,state}=await refreshFixture({active:false});panel.view='saved';await panel.items(null,()=>{});
  const start=state.requests.length;
  await panel.items(null,()=>{});
  const requests=state.requests.slice(start);assert.equal(requests.filter(row=>row.op==='items').length,1);assert.equal(requests.some(row=>row.include_categories||row.op==='categories'),false);panel.policyWatch?.cancel();
})));

test('Flagship scroll recovery refreshes the current category and keeps authority on a transient failure',()=>withRecordDom(()=>withRefreshClock(async()=>{
  const {panel,state,root}=await refreshFixture({active:false});
  const saved=recordNode('button');saved.dataset.view='saved';panel.library.append(saved);
  panel.view='saved';
  panel.library.querySelector('[data-category]').value=root;
  await panel.items(null,()=>{});
  const list=panel.library.querySelector('[data-items]');list.scrollTop=143;
  panel.run=()=>assert.fail('Continuous paging must not lock the Library');
  panel.itemNext={synthetic:true};
  state.generation='3';
  const before=state.requests.length;
  await panel.getContinuousBoards().load();
  assert.equal(panel.pageScope.generation,'3');
  assert.equal(panel.pageScope.category_id,root);
  assert.equal(list.scrollTop,143);
  assert.equal(saved.focused,undefined);
  assert.ok(state.requests.slice(before).filter(row=>row.op==='items').every(row=>row.category_id===root));
  const verified=panel.pageScope;
  panel.itemNext={synthetic:true};
  state.hook=request=>{if(request.op==='policy')throw libraryError('library_unavailable');};
  await panel.getContinuousBoards().load();
  assert.equal(panel.pageScope,verified);
  assert.match(panel.library.querySelector('[data-error]').textContent,/could not be refreshed/);
  state.hook=null;
  state.revision='8';
  await panel.getContinuousBoards().load();
  assert.equal(panel.pageScope,null);
  assert.match(panel.library.querySelector('[data-error]').textContent,/access changed/);
  panel.policyWatch?.cancel();
})));
