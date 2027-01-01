import test from 'node:test';
import assert from 'node:assert/strict';
import {bulkBoardFixture} from './library-bulk-fixture.mjs';
import {verifiedBulkBoardProjection} from '../../custom_components/vestahome/frontend/library-bulk-actions.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryRecovery} from '../../custom_components/vestahome/frontend/library-recovery.js';
import {recordNode} from './record-test-dom.mjs';

test('One missing delete delta rebuilds the verified Saved projection for the rest of a 200-board operation',async()=>{
  const measurements={};
  for(const useContinuation of [false,true]){
    const f=await bulkBoardFixture(200,{projection:true,deleteDeltaAfter:1});
    const panel=Object.create(LibraryPanel.prototype),library=f.api.library;
    for(const attribute of ['category','items','empty']){
      const node=recordNode();node.dataset[attribute]='';library.append(node);
    }
    library.querySelector('[data-category]').value=f.capture.filters.category_id;
    const noop=()=>{},refreshes=[];
    Object.assign(panel,{client:f.client,library,purge:f.api.purge,savedId:f.capture.filters.category_id,view:'saved',
      workspace:{},pageScope:f.api.pageScope,pageEntries:f.api.pageEntries,categoryUsersOnly:true,
      drawItems:noop,drawCategoryRail:noop,clearSelection:noop,cancelLibraryHover:noop,clearInlineLibraryPreview:noop,
      closeInlineCategory:noop,syncBundledRecoveryAction:noop,retainBoardListSelection:noop,
      invalidateOwnedLibrary:message=>assert.fail(message),
      async readCatalogCategories(){const active=String(f.state.entries.filter(row=>row.deleted_utc==null).length);
        return {generation:String(f.state.generation),counts:{active,saved_active:active},entries:[]};},
      installCategoryPage(_dialog,page,usersOnly){this.categoryPage=page;this.categoryUsersOnly=usersOnly;},
    });
    panel.categoryPage=await panel.readCatalogCategories();
    Object.defineProperties(f.api,{pageEntries:{get:()=>panel.pageEntries},pageScope:{get:()=>panel.pageScope}});
    Object.assign(f.api,{clearSelection:noop,applyBoardLifecycleDelta:panel.applyBoardLifecycleDelta.bind(panel),
      finishBulkDeletion:(...args)=>LibraryRecovery.prototype.finishBulkDeletion.call(f.recovery,...args),
      items:(cursor,valid,offset,options)=>{
        refreshes.push(f.state.executes);
        return panel.items(cursor,valid,offset,{...options,deleteContinuation:useContinuation?options.deleteContinuation:null});
      },
    });
    await f.recovery.executeOwnedBulk(f.capture,()=>{});
    assert.equal(f.state.executes,4);
    assert.deepEqual(panel.pageEntries.map(row=>row.id),[f.state.entries.at(-1).id]);
    assert.deepEqual(refreshes,useContinuation?[1]:[1,2,3]);
    measurements[useContinuation]={pages:f.state.frames.filter(row=>row.op==='items').length,
      policy:f.state.frames.filter(row=>row.op==='policy').length};
  }
  // A receipt that cannot project the visible window falls back before the closing policy read.
  assert.deepEqual(measurements,{false:{pages:9,policy:18},true:{pages:3,policy:15}});
});

for(const count of [64,128,200])for(const action of ['delete','restore','purge'])test(`${count} ${action}: admitted projection replaces repeated metadata scans`,async()=>{
  const f=await bulkBoardFixture(count,{action,projection:true});
  await f.recovery.executeOwnedBulk(f.capture,()=>{});
  assert.equal(f.state.executes,Math.ceil(count/64));assert.equal(f.visible.size,1);
  assert.equal(f.state.frames.filter(row=>row.op==='items').length,0);
  assert.equal(f.state.frames.filter(row=>row.op==='policy').length,(action==='purge'?3:2)*Math.ceil(count/64));
});

test('Projection checks the same captured client as the batch even when the panel has another client',async()=>{
  const f=await bulkBoardFixture(128,{projection:true,product:'Note'});
  f.api.capture={client:f.client};
  f.api.client={ownedPolicy(){assert.fail('Used the panel client for the captured batch');}};
  await f.recovery.executeOwnedBulk(f.capture,()=>{});
  assert.equal(f.state.executes,2);
  assert.equal(f.visible.size,1);
});

for(const mode of ['missing','permissions','original','scope'])test(`Projection ${mode} uses the full verified reader`,async()=>{
  const f=await bulkBoardFixture(128,{projection:true});
  if(mode==='missing')f.api.pageEntries.pop();
  if(mode==='missing')f.api.pageEntries.shift();
  if(mode==='permissions')delete f.api.pageEntries[0].can_delete;
  if(mode==='original')f.api.pageEntries[0].is_original=true;
  if(mode==='scope')f.api.pageScope.users_only=false;
  await f.recovery.executeOwnedBulk(f.capture,()=>{});
  assert.equal(f.state.executes,2);assert.ok(f.state.frames.some(row=>row.op==='items'));
});

for(const mode of ['policy','generation','retired','revision','denied'])test(`Fresh ${mode} check rejects projection before dispatch`,async()=>{
  const f=await bulkBoardFixture(200,{projection:true});
  if(mode==='policy')f.state.revision='2';
  if(mode==='generation')f.state.generation++;
  if(mode==='revision')f.api.pageEntries[0].revision='2';
  if(mode==='denied')f.api.pageEntries[0].can_delete=false;
  if(mode==='retired'){const policy=f.client.ownedPolicy.bind(f.client);f.client.ownedPolicy=async(...args)=>{const value=await policy(...args);f.api.pageScope={...f.api.pageScope};return value;};}
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}));assert.equal(f.state.executes,0);
});

test('Projection stops on generation drift after a committed batch',async()=>{
  const f=await bulkBoardFixture(200,{projection:true});f.state.afterCommit=()=>{f.state.generation++;};
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}),{code:'stale_generation'});assert.equal(f.state.executes,1);
});

test('Projection does not resume unsubmitted batches after lost-reply recovery',async()=>{
  const f=await bulkBoardFixture(200,{projection:true,dropAt:2});
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}));assert.equal(f.state.executes,2);
  const receipt=await f.client.reconcile();await f.recovery.confirmRecovered(f.api.library,receipt,()=>{});
  assert.equal(f.state.executes,2);assert.equal(f.visible.size,73);assert.equal(f.api.bulkSequence,null);
});

test('A normal refresh without explicit permission flags cannot reuse authority',async()=>{
  const f=await bulkBoardFixture(64,{projection:true});
  for(const row of f.api.pageEntries)delete row.can_restore;
  assert.equal(await verifiedBulkBoardProjection(f.client,f.api,f.capture.scope,f.capture.filters,f.capture.entries,'delete',()=>{}),null);
  assert.equal(f.state.frames.length,0);
});
