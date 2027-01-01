import test from 'node:test';
import assert from 'node:assert/strict';
import {BOARD_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {bulkBoardFixture} from './library-bulk-fixture.mjs';
import {projectBoardRemovalWindow,readBulkBoardSelection,VerifiedLibraryBatches} from '../../custom_components/vestahome/frontend/library-bulk-actions.js';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {deletedFixture,deletedPanel} from './deleted-rotation-fixture.mjs';
import {LibraryClient,libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

for(const count of [64,128,200])for(const action of ['delete','restore','purge']){
test(`${count} board ${action}: bounded verified transactions retain the survivor`,async()=>{
  const f=await bulkBoardFixture(count,{action});await f.recovery.executeOwnedBulk(f.capture,()=>{});
  assert.equal(f.state.executes,Math.ceil(count/64));assert.equal(f.visible.size,1);assert.equal(f.settled.length,Math.ceil(count/64));
  const writes=f.state.frames.filter(row=>row.op==='execute');assert.deepEqual(writes.map(row=>row.arguments.identities.length),Array.from({length:Math.ceil(count/64)},(_,index)=>Math.min(64,count-index*64)));
  assert.equal(new Set(writes.flatMap(row=>row.arguments.identities)).size,count);assert.equal(f.client.unresolved,false);
});
}
test('Lost second reply stops 200-board plan; original recovery settles only that batch',async()=>{
  const f=await bulkBoardFixture(200,{dropAt:2});
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}),error=>{assert.deepEqual(error.bulkProgress,{completed:64,total:200,uncertain:true});return true;});
  assert.equal(f.state.executes,2);assert.equal(f.client.pending.phase,'unknown');assert.equal(f.visible.size,137);
  const receipt=await f.client.reconcile();
  assert.equal(await f.api.bulkSequence.recover({...receipt},()=>{}),false);
  assert.equal(f.visible.size,137);
  await f.recovery.confirmRecovered(f.api.library,receipt,()=>{});
  assert.equal(f.state.executes,2);assert.equal(f.visible.size,73);assert.equal(f.client.unresolved,false);assert.match(f.api.library.querySelector('[data-error]').textContent,/128 of 200/);
  assert.equal(f.api.bulkSequence,null);
});

function deletedBoardPanel(document,client,capture){
  const panel=deletedPanel(document,client),{owner}=panel;
  // Only the surrounding category and DOM rendering are stubs. Refresh the
  // visible metadata from the synthetic store, never the requested selection.
  owner.categories=async()=>{};
  owner.items=async(_cursor,check,_offset,{reason})=>{
    const policy=await client.ownedPolicy(false,check);
    owner.pageEntries=await readBulkBoardSelection(client,{collection:policy.collection,
      policyRevision:policy.policy_revision,generation:policy.generation},capture.filters,check);
    owner.pageScope={...capture.filters,generation:policy.generation,authority:policy};
    owner.refreshReason=reason;
  };
  return panel;
}

async function recoverMiddleAfterReload(document,panel,frames,selected,capture){
  const {client}=panel,checkpoint=client.pending.receiptKey,hass=client.hass;
  assert.match(panel.q('[data-error]').textContent,/64 of 200/);
  assert.equal(client.pending.phase,'unknown');
  client.disconnect();
  const fresh=new LibraryClient(client.values,client.product);
  fresh.connect(hass);
  await fresh.status();
  const start=frames.length;
  const reloaded=capture?deletedBoardPanel(document,fresh,capture):deletedPanel(document,fresh);
  if(capture)await fresh.ownedPolicy();
  else await reloaded.view.selectSection('rotations');
  assert.equal(fresh.pending.descriptor.command,'recovered_original');
  assert.equal(await reloaded.owner.runSurfaceAction('reconcile'),true,reloaded.q('[data-error]').textContent);
  const receipt=fresh.pending.outcome;
  if(capture){
    assert.equal(reloaded.owner.refreshReason,'receipt-recovery');
    assert.deepEqual(reloaded.owner.pageEntries.slice(0,-1).map(row=>row.id),selected.slice(128));
  }else{
    assert.equal(reloaded.owner.refreshes,0,'Do not refresh hidden Boards');
    assert.equal(frames.slice(start).filter(frame=>frame.op==='rotation_items').length,1,'Reuse the verified startup page');
    assert.equal(reloaded.view.scope.generation,receipt.generation);
    assert.equal(reloaded.view.host.hidden,false);
    assert.deepEqual(reloaded.view.filtered().slice(0,-1).map(row=>row.id),selected.slice(128));
  }
  assert.equal(receipt.status,'committed');
  assert.equal(receipt.affected,'64');
  assert.equal(sessionStorage.getItem(checkpoint),null);
  const changes=frames.filter(frame=>frame.op==='prepare'||frame.op==='execute');
  assert.deepEqual(changes.map(frame=>frame.op),['prepare','execute','prepare','execute']);
  for(const [index,frame] of changes.entries()){
    const ids=frame.arguments.identities??frame.arguments.targets.map(row=>row.identity);
    const start=index<2?0:64;
    assert.deepEqual(ids,selected.slice(start,start+64));
    assert.equal(frame.product,client.product==='Flagship'?undefined:client.product);
  }
  const lookups=frames.filter(frame=>frame.op==='reconcile');
  assert.equal(lookups.length,1);
  assert.deepEqual(lookups[0].token,changes.at(-1).token);
  assert.equal(lookups[0].product,client.product==='Flagship'?undefined:client.product);
}

for(const product of ['Flagship','Note'])test(product+' uses the same verified Saved totals for sparse and full removal receipts',()=>{
  const page={collection:'collection',generation:'1',revision:'2'};
  const args={identities:['board'],revisions:['3']};
  const categories={generation:'1',counts:{active:'1',deleted:'0',saved_active:'1',saved_deleted:'0'},
    entries:[{id:'saved',active_count:'1',deleted_count:'0'}]};
  const delta={format:1,collection:page.collection,policy_revision:page.revision,base_generation:'1',generation:'2',category_order:null,
    entries:[{id:'board',revision:'4',position:0,deleted_utc:'2026-03-15T12:00:00Z'}]};
  const result={status:'committed',generation:'2',affected:'1',references:[],delta};
  const project=fields=>projectBoardRemovalWindow({command:'delete_selected',args,result,page,categories,product,
    rows:[{id:'board',revision:'3',category_id:'saved',is_original:false,...fields}],category:'saved',savedId:'saved'});
  for(const fields of [{},{can_delete:true}]){
    const updated=project(fields);
    assert.deepEqual(updated.categories.counts,{active:'0',deleted:'1',saved_active:'0',saved_deleted:'1'});
    assert.deepEqual(updated.rows,[]);
  }
  for(const fields of [{can_delete:false},{can_delete:null},{is_original:true},{revision:'4'}])assert.equal(project(fields),null);
  assert.equal(categories.counts.saved_active,'1');
});

for(const product of [null,'Note']){
  test(`${product??'Flagship'} stops permission reads at the last selected Board and rechecks authority`,async()=>{
    const f=await bulkBoardFixture(200,{action:'restore',product});
    f.capture.entries=[f.capture.entries[0],f.capture.entries[70]];
    await f.recovery.executeOwnedBulk(f.capture,()=>{});
    assert.equal(f.state.executes,1);
    assert.deepEqual(f.state.frames.filter(row=>row.op==='items').map(row=>row.limit),[64,64]);
    const lastPage=f.state.frames.findLastIndex(row=>row.op==='items');
    assert.equal(f.state.frames[lastPage+1].op,'policy');
    assert.deepEqual(f.state.frames.find(row=>row.op==='execute').arguments.identities,f.capture.entries.map(row=>row.id));
  });
  test(`${product??'Flagship'} Board reload recovers only batch two and never prepares the suffix`,()=>withRecordDom(async document=>{
    const {client,state,capture}=await bulkBoardFixture(200,{action:'restore',dropAt:2,product});
    const panel=deletedBoardPanel(document,client,capture),selected=capture.entries.map(row=>row.id);
    await panel.owner.items(null,()=>{},0,{reason:'initial'});
    panel.owner.deletedSelection=new Set(selected);
    await panel.owner.runSurfaceAction('restore_selected');
    assert.equal(panel.owner.refreshReason,'mutation-fallback',panel.q('[data-error]').textContent);
    assert.deepEqual(panel.owner.pageEntries.slice(0,-1).map(row=>row.id),selected.slice(64));
    await recoverMiddleAfterReload(document,panel,state.frames,selected,capture);
  }));
  test(`${product??'Flagship'} Rotation reload recovers only batch two and never prepares the suffix`,()=>withRecordDom(async document=>{
    const f=await deletedFixture(document,201,product);
    await f.initialize();await f.view.selectSection('rotations');
    const selected=f.view.filtered().slice(0,200).map(row=>row.id);
    f.view.selection=new Set(selected);
    f.state.mode='unknown';f.state.failAt=2;
    let visible;
    f.state.hook=request=>{
      if(request.op==='execute'&&f.state.executions===1)visible=f.view.filtered().map(row=>row.id);
    };
    await f.view.restore.onclick();
    assert.deepEqual(visible.slice(0,-1),selected.slice(64));
    await recoverMiddleAfterReload(document,f,f.state.requests,selected);
  }));
}

for(const action of ['delete','restore','purge'])test(`Malformed ${action} receipt holds its original and stops remaining batches`,async()=>{
  const f=await bulkBoardFixture(200,{action}),call=f.client.hass.callWS;
  f.client.hass.callWS=async frame=>{const response=await call(frame);if(JSON.parse(frame.payload).op!=='execute')return response;const value=JSON.parse(response.payload);value.result.affected=0;return {payload:JSON.stringify(value)};};
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}),{code:'invalid_library_response'});assert.equal(f.state.executes,1);assert.equal(f.client.pending.phase,'unknown');
  const result=await f.client.reconcile();await f.recovery.confirmRecovered(f.api.library,result,()=>{});assert.equal(f.state.executes,1);assert.equal(f.visible.size,137);
});
for(const mode of ['permission','revision','policy','generation','cancel','settlement'])test(`Partial completion stops before batch two after ${mode}`,async()=>{
  const f=await bulkBoardFixture(200);let cancelled=false;
  f.state.afterCommit=()=>{
    if(mode==='permission')f.state.entries[64].can_delete=false;
    if(mode==='revision')f.state.entries[64].revision='2';
    if(mode==='policy')f.state.revision='2';
    if(mode==='generation')f.state.generation++;
    if(mode==='cancel')cancelled=true;
  };
  if(mode==='settlement')f.api.finishBulkDeletion=async()=>false;
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{if(cancelled)throw Object.assign(Error('cancelled'),{code:'owned_cancelled'});}),error=>{assert.equal(error.bulkProgress.completed,64);return true;});
  assert.equal(f.state.executes,1);assert.equal(f.visible.has(f.capture.entries.at(-1).id),true);
});
test('Permission projection preflight refuses a denied late target before any writes',async()=>{
  const f=await bulkBoardFixture(200);f.state.entries[199].can_delete=false;
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}),{code:'connected_unauthorized'});assert.equal(f.state.executes,0);
});
test('Metadata collection rejects duplicate pages and authority turnover',async()=>{
  for(const mode of ['duplicate','authority']){
    const f=await bulkBoardFixture(128),page=f.client.page.bind(f.client);let reads=0;
    f.client.page=async(...args)=>{const result=await page(...args);if(++reads===2){if(mode==='duplicate')result.entries[0]=f.state.entries[0];else f.state.revision='2';}return result;};
    await assert.rejects(readBulkBoardSelection(f.client,f.capture.scope,f.capture.filters,()=>{}),{code:mode==='duplicate'?'invalid_library_response':'connected_unauthorized'});assert.equal(f.state.executes,0);
  }
});
for(const [fault,code] of [['category','stale_page'],['lifecycle','stale_page'],['cursor','invalid_page_cursor']])
  test('Bulk Board review rejects a mismatched '+fault+' before dispatch',async()=>{
    const f=await bulkBoardFixture(128),read=f.client.page.bind(f.client);
    let firstCursor;
    f.client.page=async(op,args,check)=>{
      const page=await read(op,args,check);
      if(!args.cursor)firstCursor=page.next_cursor;
      else if(fault==='cursor')page.next_cursor=firstCursor;
      else if(fault==='category')page.entries[0]={...page.entries[0],category_id:'different category'};
      else page.entries[0]={...page.entries[0],trashed:true};
      return page;
    };
    await assert.rejects(readBulkBoardSelection(f.client,f.capture.scope,f.capture.filters,()=>{}),{code});
    assert.equal(f.state.executes,0);
  });
test('Confirmation is bound to the reviewed subset and cannot approve a different descriptor',async()=>{
  const f=await bulkBoardFixture(128,{action:'purge'}),original=f.client.confirmOwnedChange;
  f.client.confirmOwnedChange=async descriptor=>{assert.equal(f.api.bulkSequence.confirms({...descriptor,command:'delete_selected'}),false);assert.equal(f.api.bulkSequence.confirms({...descriptor,arguments:{...descriptor.arguments,identities:[f.state.entries.at(-1).id]}}),false);return original(descriptor);};
  await f.recovery.executeOwnedBulk(f.capture,()=>{});assert.equal(f.state.executes,2);
});

test('A no-conflict Restore capture cannot implicitly approve a newly required overwrite warning',async()=>{
  const f=await bulkBoardFixture(128,{action:'restore'}),call=f.client.hass.callWS;
  f.client.hass.callWS=async frame=>{const response=await call(frame);if(JSON.parse(frame.payload).op!=='prepare')return response;const value=JSON.parse(response.payload);value.result.confirmation_required=true;return {payload:JSON.stringify(value)};};
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}),{code:'owned_cancelled'});assert.equal(f.state.executes,0);assert.equal(f.client.unresolved,false);
});
for(const count of [128,200])test(`${count} rotation restores use production view continuation and preserve category and scroll`,()=>withRecordDom(async document=>{
  const f=await deletedFixture(document,count+1);await f.initialize();await f.view.selectSection('rotations');
  const entries=f.view.filtered().slice(0,count);f.view.selection=new Set(entries.map(row=>row.id));f.view.list.scrollTop=420;
  await f.view.lifecycle('restore');assert.equal(f.state.executions,Math.ceil(count/64));assert.equal(f.owner.refreshes,0);assert.equal(f.view.filtered().length,1);assert.equal(f.view.category,'');assert.equal(f.view.list.scrollTop,420);
  assert.equal(f.q('[data-error]').textContent,'');assert.equal(f.owner.bulkSequence,null);
}));
test('A continuation object cannot be reused to replay its reviewed selection',async()=>{
  const client={unresolved:false};let writes=0;
  const run=new VerifiedLibraryBatches(client,{validate:async()=>{},write:async()=>({status:'committed',generation:String(++writes+1),affected:'1'}),settle:async()=>{},check:()=>{}});
  await run.run([{id:'one'}],{generation:'1'});await assert.rejects(run.run([{id:'one'}],{generation:'1'}));assert.equal(writes,1);
});

test('Category-wide board selection collects metadata across pages and preserves focus/scroll without writes',()=>withRecordDom(async()=>{
  const f=await bulkBoardFixture(200);f.state.entries[100].can_delete=false;
  const p=Object.create(LibraryPanel.prototype),library=recordNode('dialog'),list=recordNode('div');library.open=true;list.dataset.items='';list.scrollTop=420;library.append(list);
  Object.assign(p,{library,client:f.client,view:'saved',pageScope:{generation:'1',category_id:f.capture.filters.category_id,authority:{collection:f.capture.scope.collection,policy_revision:'1'}},pageEntries:[],workspace:{shadowRoot:{}},run(){assert.fail('Selection must not acquire the global Library lock');},clearInlineLibraryPreview(){},async drawItems(){list.replaceChildren(...this.pageEntries.map(entry=>{const row=recordNode('button');row.dataset.item=entry.id;return row;}));},buttons(){}});
  assert.equal(await p.selectAllRecordBoards(),true);assert.equal(p.pageEntries.length,201);assert.equal(p.savedSelection.size,200);assert.equal(p.savedSelection.has(f.state.entries[100].id),false);assert.equal(p.itemNext,null);assert.equal(list.scrollTop,420);assert.equal(f.state.executes,0);

  const visible=p.pageEntries,source=p.savedSelection,scope=p.pageScope;
  for(const change of ['focus','selection','category']){
    const entered=Promise.withResolvers(),release=Promise.withResolvers(),read=f.client.page.bind(f.client);
    p.workspace.shadowRoot.activeElement=list.children[0];
    f.client.page=async(...args)=>{entered.resolve();await release.promise;return read(...args);};
    const pending=p.selectAllRecordBoards();
    await entered.promise;
    if(change==='focus')p.workspace.shadowRoot.activeElement=list.children[1];
    else if(change==='selection')p.savedSelection=new Set([f.state.entries[0].id]);
    else p.pageScope={...scope,category_id:'other'};
    release.resolve();
    assert.equal(await pending,false);
    assert.equal(p.pageEntries,visible);
    if(change==='selection')assert.equal(p.savedSelection.size,1);
    f.client.page=read;p.savedSelection=source;p.pageScope=scope;
  }
}));

function captureBoardDialog(document,f,view){
  const {api,capture,recovery}=f,purge=api.purge;
  purge.open=false;
  for(const [tag,key]of [['h2',null],['p',null],['button','submit'],['button','close'],['ul','recoveryItems']]){
    const node=document.createElement(tag);
    if(key)node.dataset[key]='';
    purge.append(node);
  }
  Object.assign(api,{view,pageEntries:structuredClone(capture.entries),
    [view+'Selection']:new Set(capture.entries.map(row=>row.id)),
    pageScope:{generation:capture.generation,category_id:capture.filters.category_id,
      authority:{collection:capture.scope.collection,policy_revision:capture.scope.policyRevision}},
    run:(_dialog,action)=>action(()=>{}),show(dialog){dialog.open=true;},
    hasRestoreConflict:(...args)=>recovery.hasRestoreConflict(...args)});
  return purge;
}

for(const changed of ['connection','view','category','permission'])test('Retire a saved selection after changed '+changed,()=>withRecordDom(async document=>{
  const f=await bulkBoardFixture(73),dialog=captureBoardDialog(document,f,'saved');
  if(changed==='permission'){
    f.state.entries[72].can_delete=false;
    await assert.rejects(f.recovery.openSavedDeletion(),{code:'connected_unauthorized'});
  }else{
    await f.recovery.openSavedDeletion();
    if(changed==='connection')f.client.generation++;
    if(changed==='view')f.api.view='deleted';
    if(changed==='category')f.api.pageScope.category_id='new';
    await f.recovery.deleteBulkSelection();
  }
  assert.equal(dialog.open,false);
  assert.equal(f.state.executes,0);
}));

test('One immutable 200-board review authorizes the exact sequential batches',()=>withRecordDom(async document=>{
  const f=await bulkBoardFixture(200),purge=captureBoardDialog(document,f,'saved');
  f.client.get=()=>assert.fail('Deletion review is metadata-only');
  await f.recovery.openSavedDeletion();assert.equal(f.state.executes,0);assert.equal(f.recovery.bulkCapture.entries.length,200);assert.equal(purge.querySelector('[data-recovery-items]').children.length,200);
  assert.equal(purge.getAttribute('aria-label'),BOARD_LABELS.DeleteSavedMessagesConfirmationTitle);
  assert.equal(purge.querySelector('[data-close]').focused,true);
  f.api.pageEntries[0].name='Renamed externally';
  assert.equal(f.recovery.bulkCapture.entries[0].name,f.capture.entries[0].name);
  assert.ok(Object.isFrozen(f.recovery.bulkCapture.entries[0]));
  f.api.savedSelection.clear();await f.recovery.deleteBulkSelection();assert.equal(f.state.executes,4);assert.equal(f.visible.size,1);assert.equal(purge.open,false);
}));

test('Deleted Board purge reviews only exact saved rows and sends once after confirmation',()=>withRecordDom(async document=>{
  const f=await bulkBoardFixture(2,{action:'purge'}),purge=captureBoardDialog(document,f,'deleted');
  const original={...f.state.entries.at(-1),name:'Color Field',is_original:true};
  f.api.pageEntries.push(original);
  f.api.deletedSelection.add(original.id);
  f.client.get=()=>assert.fail('Purge review is metadata-only');
  await f.recovery.openBulkDeleted(true);
  assert.equal(purge.getAttribute('aria-label'),BOARD_LABELS.DeleteManageItemsConfirmationTitle);
  assert.equal(f.state.executes,0);
  assert.equal(purge.querySelector('[data-close]').focused,true);
  assert.deepEqual(purge.querySelector('[data-recovery-items]').children.map(node=>node.textContent),
    f.capture.entries.map(row=>row.name));
  await f.recovery.restoreBulkSelection();
  await f.recovery.deleteBulkSelection();
  assert.equal(f.state.executes,0);
  f.api.deletedSelection.clear();
  await f.recovery.purgeBulkSelection();
  await f.recovery.purgeBulkSelection();
  assert.equal(f.state.executes,1);
  const write=f.state.frames.find(row=>row.op==='execute');
  assert.deepEqual(write.arguments.identities,f.capture.entries.map(row=>row.id));
  assert.deepEqual(write.arguments.revisions,f.capture.entries.map(row=>row.revision));
  assert.equal(purge.open,false);
}));

test('Deleted Board restore uses the retained writer and rejects stale selected revisions',()=>withRecordDom(async document=>{
  const f=await bulkBoardFixture(2,{action:'restore'}),purge=captureBoardDialog(document,f,'deleted');
  f.state.entries[0].revision='2';
  await assert.rejects(f.recovery.openBulkDeleted(false),{code:'stale_revision'});
  assert.equal(f.state.executes,0);
  assert.equal(purge.open,false);
  f.api.pageEntries[0].revision='2';
  await f.recovery.openBulkDeleted(false);
  assert.equal(purge.open,false);
  assert.equal(f.state.executes,1);
  assert.deepEqual(f.state.frames.find(row=>row.op==='execute').arguments.revisions,['2','1']);
}));

test('Saved Board bulk review rejects unavailable authority or stale and invalid selections',()=>withRecordDom(async document=>{
  for(const mode of ['unavailable','unresolved','off-page','original','stale']){
    const f=await bulkBoardFixture(2),purge=captureBoardDialog(document,f,'saved');
    if(mode==='unavailable')f.client.owned=false;
    if(mode==='unresolved')f.client.pending={phase:'unknown'};
    if(mode==='off-page')f.api.savedSelection.add('missing');
    if(mode==='original')f.api.pageEntries[0].is_original=true;
    if(mode==='stale'){
      delete f.api.pageScope.authority;
      f.state.generation++;
    }
    if(mode==='unavailable'||mode==='unresolved')await f.recovery.openSavedDeletion();
    else await assert.rejects(f.recovery.openSavedDeletion(),{code:mode==='stale'?'stale_generation':'invalid_saved_selection'});
    assert.equal(purge.open,false);
    assert.equal(f.state.executes,0);
  }
}));

for(const command of ['delete','purge'])test(`200 rotation ${command} confirms once and keeps the surviving row`,()=>withRecordDom(async document=>{
  const f=await deletedFixture(document,201);if(command==='delete'){f.owner.view='saved';for(const row of f.state.entries)Object.assign(row,{trashed:false,deleted_utc:null});}
  await f.initialize();await f.view.selectSection('rotations');const survivor=f.view.filtered().at(-1),node=f.view.rows.get(survivor.id).row;
  f.view.selection=new Set(f.view.filtered().slice(0,200).map(row=>row.id));f.view.list.scrollTop=420;
  const work=f.view.lifecycle(command);for(let index=0;index<300&&!f.view.review?.open;index++)await Promise.resolve();
  assert.equal(f.view.review.querySelector('[data-purge-names]').children.length,200);f.view.review.querySelector('footer').children.at(-1).click();await work;
  assert.equal(f.state.executions,4);assert.equal(f.owner.refreshes,0);assert.equal(f.view.rows.get(survivor.id).row,node);assert.equal(f.view.list.scrollTop,420);assert.equal(f.q('[data-error]').textContent,'');
}));

test('Production rotation lost-reply recovery resolves one original without continuing the plan',()=>withRecordDom(async document=>{
  const f=await deletedFixture(document,201);await f.initialize();await f.view.selectSection('rotations');f.owner.purge=recordNode('dialog');
  f.view.selection=new Set(f.view.filtered().slice(0,200).map(row=>row.id));
  const call=f.client.hass.callWS;let receipt;
  f.client.hass.callWS=async frame=>{
    const request=JSON.parse(frame.payload);
    if(request.op==='reconcile')return {payload:JSON.stringify({version:2,result:receipt})};
    const response=await call(frame);
    if(request.op==='execute'&&f.state.executions===2){const {delta,...committed}=JSON.parse(response.payload).result;receipt=committed;throw libraryError('library_unavailable');}
    return response;
  };
  await f.view.lifecycle('restore');assert.equal(f.state.executions,2);assert.equal(f.client.pending.phase,'unknown');assert.match(f.q('[data-error]').textContent,/64 of 200/);
  const result=await f.client.reconcile();await f.owner.confirmRecovered(f.owner.library,result,()=>{});
  assert.equal(f.state.executions,2);assert.equal(f.owner.refreshes,1);assert.match(f.q('[data-error]').textContent,/128 of 200/);assert.equal(f.owner.bulkSequence,null);
}));

test('A lost large-batch reply validates deferred visibility without treating its own deletions as revocation',async()=>{
  const f=await bulkBoardFixture(200,{dropAt:2});await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}));
  const panel=Object.create(LibraryPanel.prototype),library=recordNode('dialog');library.open=true;
  const remaining=[...f.capture.entries.slice(64),f.state.entries.at(-1)],scope={category_id:f.capture.filters.category_id,trashed:false,users_only:true,generation:'2',authority:{collection:f.capture.scope.collection,policy_revision:'1'}};
  for(const entry of remaining){const row=recordNode('div'),button=recordNode('button');row.dataset.savedRow=entry.id;button.dataset.item=entry.id;row.append(button);library.append(row);}
  Object.assign(panel,{client:f.client,library,pageScope:scope,pageEntries:remaining,bulkSequence:f.api.bulkSequence,epoch:1,librarySession:1,workspace:{isConnected:true},cancelLibraryHover(){},clearInlineLibraryPreview(){}});
  f.client.get=()=>assert.fail('Deferred visibility must not read individual board payloads');
  const policy=await f.client.ownedPolicy();await panel.validateDeferredVisibility({epoch:1,session:1,scope},policy);
  assert.equal(library.children.filter(row=>row.hidden).length,64);assert.equal(library.children.filter(row=>!row.hidden).length,73);assert.equal(panel.bulkSequence,f.api.bulkSequence);assert.equal(f.client.pending.phase,'unknown');assert.equal(f.state.executes,2);
  f.state.revision='2';await assert.rejects(panel.validateDeferredVisibility({epoch:1,session:1,scope},policy),{code:'connected_unauthorized'});
});

test('An uncertain rotation batch hides its payloads without scanning or exposing the hidden Boards section',()=>withRecordDom(async document=>{
  const f=await deletedFixture(document,201);await f.initialize();await f.view.selectSection('rotations');
  f.view.selection=new Set(f.view.filtered().slice(0,200).map(row=>row.id));f.view.list.scrollTop=420;f.state.mode='unknown';f.state.failAt=2;
  await f.view.lifecycle('restore');assert.equal(f.state.executions,2);assert.equal(f.client.pending.phase,'unknown');
  const pending=f.client.pending,sequence=f.owner.bulkSequence,scope={category_id:null,trashed:true,generation:'101',authority:{collection:f.collection,policy_revision:'4'}};
  Object.assign(f.owner,{pageScope:scope,pageEntries:[{id:'hidden-board'}]});
  f.client.page=()=>assert.fail('Rotation uncertainty must not enumerate board pages');f.client.get=()=>assert.fail('Hidden Boards must not fetch payloads');
  const before=f.state.requests.length,policy=await f.client.ownedPolicy();await f.owner.validateDeferredVisibility({epoch:1,session:1,scope},policy);
  assert.deepEqual(f.state.requests.slice(before).map(row=>row.op),['policy','policy','policy']);
  assert.equal(f.view.host.hidden,true);assert.equal(f.view.nav.hidden,false);assert.equal(f.view.boardPanel.hidden,true);assert.equal(f.owner.library.dataset.deletedKind,'rotations');assert.equal(f.view.section,'rotations');assert.equal(f.view.list.scrollTop,420);
  assert.equal(f.client.pending,pending);assert.equal(f.owner.bulkSequence,sequence);assert.equal(f.state.executions,2);assert.equal(f.view.blocked(),true);
  f.state.revision='5';await assert.rejects(f.owner.validateDeferredVisibility({epoch:1,session:1,scope},policy),{code:'connected_unauthorized'});assert.equal(f.state.executions,2);
}));
