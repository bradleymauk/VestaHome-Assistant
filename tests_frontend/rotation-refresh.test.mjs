import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {refreshFixture,withRefreshClock,refreshId,observe} from './rotation-refresh-fixture.mjs';
import {libraryError} from '../custom_components/vestahome/frontend/library-client.js';

const run=action=>withRecordDom(()=>withRefreshClock(action));

test('An active carousel queue defers observation policy reads and drains the retained invalidation afterward',()=>run(async()=>{
  const {panel,state}=await refreshFixture({active:false});state.requests.length=0;
  panel.pageScope={...panel.pageScope,generation:state.generation};
  panel.carouselMutations={active:{id:'queued'},pending:[]};panel.watchOwnedLibrary();
  try{
    await observe(panel);assert.equal(state.requests.length,0);
    panel.carouselMutations.active=null;panel.policyWatch.poke();await panel.policyWatch.subscription.drain();
    assert.equal(state.requests.filter(request=>request.op==='policy').length,1);
    assert.ok(state.requests.every(request=>request.op==='policy'));
  }finally{panel.policyWatch?.cancel();}
}));

test('Boards refresh verifies a retained draft and defers the hidden Rotation catalog until it opens',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false});
  try{
    await panel.run(panel.library,check=>panel.items(null,check));
    assert.equal(panel.pageScope.generation,state.generation);
    assert.equal(panel.library.querySelector('[data-error]').textContent,'');
    const catalogRead=({op})=>['rotation_categories','rotation_items'].includes(op);
    assert.equal(state.requests.some(catalogRead),false);
    assert.ok(state.requests.some(({op})=>op==='get'));
    assert.ok(state.requests.some(({op})=>op==='rotation_metadata'));
    await editor.open();
    assert.ok(state.requests.some(({op})=>op==='rotation_categories'));
    assert.ok(state.requests.some(({op})=>op==='rotation_items'));
    assert.ok(state.requests.some(({op})=>op==='get'));
    assert.equal(panel.library.querySelector('[data-error]').textContent,'');
  }finally{panel.policyWatch?.cancel();}
}));

test('Category refresh keeps only Rotations highlighted while admitted source checks are held',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();let release,entered;
  state.sourceGate=new Promise(resolve=>{release=resolve;});const started=new Promise(resolve=>{entered=resolve;});
  state.hook=request=>{if(request.op==='get')entered();};
  const work=panel.run(panel.library,check=>panel.items(null,check));await started;
  try{assert.equal(panel.library.querySelector('[data-view]').attributes['aria-pressed'],'false');assert.equal(editor.tab.attributes['aria-pressed'],'true');}
  finally{release();await work;panel.policyWatch?.cancel();}
}));

test('An admitted empty Board category retains the Rotation composer through a held refresh and still clears on denial',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();editor.entries=[];editor.cleanDraft=null;editor.saved=null;editor.render();
  assert.equal(panel.pageEntries.length,0);assert.equal(editor.browser.records.size,0);
  let release,entered;const held=new Promise(resolve=>{release=resolve;}),started=new Promise(resolve=>{entered=resolve;});
  state.hook=async request=>{if(request.op==='policy'){entered();await held;}};
  const work=panel.run(panel.library,check=>panel.items(null,check));await started;
  assert.equal(editor.refreshPending,true);assert.equal(editor.refreshRetained,true);assert.equal(editor.host.hidden,false);
  release();await work;assert.equal(editor.refreshPending,false);assert.equal(editor.host.hidden,false);
  state.hook=request=>{if(request.op==='policy')throw libraryError('connected_unauthorized');};
  await panel.run(panel.library,check=>panel.items(null,check));assert.equal(panel.pageScope,null);assert.equal(panel.railReady,false);
  panel.policyWatch?.cancel();
}));

test('Failed native target metadata clears pending UI and permits a fresh tab open without losing the draft',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false}),before=editor.draftSnapshot();
  const call=panel.workspace._hass.callWS;
  panel.workspace._hass.callWS=command=>command.type==='vestahome/capabilities'?Promise.reject(libraryError('library_unavailable')):call(command);
  await editor.open();
  assert.equal(editor.active,false);assert.equal(editor.refreshPending,false);assert.equal(panel.working,false);
  assert.equal(editor.draftSnapshot(),before);assert.ok(panel.library.querySelector('[data-error]').textContent);
  assert.equal(state.requests.filter(row=>row.op==='targets_activate').length,0);
  panel.workspace._hass.callWS=call;await editor.open();
  assert.equal(editor.active,true);assert.equal(editor.refreshPending,false);assert.equal(panel.library.querySelector('[data-error]').textContent,'');
  assert.equal(editor.draftSnapshot(),before);panel.policyWatch?.cancel();
}));

test('Opening Rotation reads native targets and Library metadata without activation or touching the draft',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false}),entries=structuredClone(editor.entries),baseline=editor.cleanDraft;
  await editor.open();
  assert.equal(panel.library.querySelector('[data-error]').textContent,'');assert.equal(editor.active,true);assert.equal(editor.refreshPending,false);
  assert.deepEqual(editor.entries,entries);assert.equal(editor.cleanDraft,baseline);
  const operations=state.requests.map(row=>row.op);assert.ok(operations.includes('rotation_categories'));
  assert.ok(operations.every(op=>!['targets_activate','schedules','prepare','execute','rotation_publish_execute'].includes(op)));
  assert.equal(editor.target.children[1].value,refreshId(200));assert.equal(panel.workspace.capabilities.boards[0].shared_board,refreshId(200));panel.policyWatch?.cancel();
}));

test('Opening Rotation exposes an inert structural editor while metadata is held, then restores admission',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false}),call=panel.workspace._hass.callWS;let release;
  const held=new Promise(resolve=>release=resolve);panel.workspace._hass.callWS=async command=>{if(command.type==='vestahome/capabilities')await held;return call(command);};
  const pending=editor.open();assert.equal(editor.host.hidden,false);assert.equal(editor.host.inert,true);assert.equal(editor.opening,true);assert.equal(editor.carousel.disabled,true);
  release();await pending;assert.equal(editor.host.hidden,false);assert.equal(editor.host.inert,false);assert.equal(editor.opening,false);assert.equal(state.requests.some(row=>row.op==='targets_activate'),false);panel.policyWatch?.cancel();
}));

test('A fresh native target stays browseable and only explicit execution activation resolves its portable identity',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false});state.boards=[{entry_id:'native-playground',name:'Playground'}];
  await editor.open();editor.target.value='native-playground';
  assert.equal(editor.targetPreview.native().entry_id,'native-playground');
  await editor.discoverPending(()=>{});
  assert.ok(state.requests.every(row=>!['targets_activate','rotation_publish_pending'].includes(row.op)));
  state.hook=request=>{if(request.op==='targets_activate')state.boards[0].shared_board=refreshId(200);};
  assert.equal(await editor.activateTarget(()=>{}),refreshId(200));
  assert.equal(editor.target.value,refreshId(200));assert.equal(state.requests.filter(row=>row.op==='targets_activate').length,1);
  assert.ok(state.requests.every(row=>!['rotation_publish_prepare','rotation_publish_execute'].includes(row.op)));panel.policyWatch?.cancel();
}));

test('Execution activation refuses a target changed while metadata was awaiting',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false});await editor.open();editor.target.value=refreshId(200);
  state.hook=request=>{if(request.op==='targets_activate')editor.target.value='changed';};
  await assert.rejects(editor.activateTarget(()=>{}),{code:'library_session_changed'});
  assert.ok(state.requests.every(row=>!['rotation_publish_prepare','rotation_publish_execute'].includes(row.op)));panel.policyWatch?.cancel();
}));

test('Ordinary generation changes refresh metadata while preserving edited pixels, order, timing, name and clean baseline',()=>run(async clock=>{
  const {panel,editor,state,client,collection}=await refreshFixture({browsing:true}),before=editor.draftSnapshot(),baseline=editor.cleanDraft,original=editor.saved,pending={phase:'unknown',descriptor:{command:'rotation_save'},reserved:{nonce:'retained'}};client.pending=pending;editor.pending={collection,operation:'original-publication'};
  try{panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.draftSnapshot(),before);assert.equal(editor.cleanDraft,baseline);assert.equal(editor.saved,original);assert.equal(editor.active,true);assert.equal(editor.refreshPending,false);assert.equal(editor.browser.records.size,1);assert.equal(panel.pageScope.generation,'2');assert.equal(panel.pageScope.authority.policy_revision,'7');assert.equal(client.pending,pending);assert.equal(editor.pending.operation,'original-publication');assert.equal(clock.queue.size,0);assert.equal(state.requests.filter(request=>request.op==='get').length,1);assert.ok(state.requests.every(request=>!['prepare','execute','rotation_publish_execute'].includes(request.op)));assert.equal(panel.library.querySelector('[data-error]').textContent,'');assert.equal(panel.library.querySelector('[data-status]').textContent,'');}
  finally{panel.policyWatch?.cancel();}
}));

test('Admitted draft and browser previews retain inert pixels during source revalidation',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture({browsing:true});const cached=recordNode();cached.textContent='Old source thumbnail';panel.library.querySelector('[data-items]').append(cached);panel.selected={name:'Old cached source'};let release;state.sourceGate=new Promise(resolve=>{release=resolve;});panel.watchOwnedLibrary();const pending=observe(panel);for(let i=0;i<200&&!state.requests.some(request=>request.op==='get');i++)await Promise.resolve();assert.ok(state.requests.some(request=>request.op==='get'));assert.equal(editor.refreshPending,true);assert.equal(editor.host.hidden,true);assert.equal(editor.browser.host.hidden,false);assert.equal(editor.browser.records.size,0);assert.equal(editor.carousel.host.querySelectorAll('[data-occurrence]').length,2);assert.equal(panel.library.querySelector('[data-items]').children[0],cached);assert.equal(panel.working,false);assert.equal(editor.target.disabled,true);assert.equal(panel.selected,null);release();await pending;assert.equal(editor.refreshPending,false);assert.equal(editor.browser.host.hidden,false);assert.equal(editor.carousel.host.querySelectorAll('[data-occurrence]').length,2);panel.policyWatch?.cancel();
}));

test('Quiet metadata staging preserves dirty rotation controls and drains before a foreground action dispatches',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture({browsing:true}),draft=editor.draftSnapshot();let release,actions=0;
  state.metadataGate=new Promise(resolve=>release=resolve);panel.watchOwnedLibrary();const observation=observe(panel);
  for(let i=0;i<200&&!state.requests.some(request=>request.op==='items');i++)await Promise.resolve();
  assert.ok(panel.libraryObservation);assert.equal(panel.working,false);assert.equal(editor.draftSnapshot(),draft);assert.equal(editor.refreshPending,undefined);
  const action=panel.run(panel.library,async valid=>{valid();actions++;});await Promise.resolve();await Promise.resolve();assert.equal(actions,0);
  release();await Promise.all([observation,action]);assert.equal(actions,1);assert.equal(editor.draftSnapshot(),draft);assert.equal(panel.libraryObservation,null);panel.policyWatch?.cancel();
}));

test('An open editor defers adoption but revalidates all old background content, including nonselected private sources',()=>run(async clock=>{
  for(const denied of [false,true]){
    const {panel,editor,state,source,client}=await refreshFixture({browsing:true}),draft=editor.draftSnapshot(),receipt={owned:true,phase:'unknown'};
    panel.edit=recordNode('dialog');panel.edit.open=true;const input=recordNode('input');input.value='Unsaved name';panel.edit.append(input);
    panel.pageEntries=[{id:source,is_original:false,revision:'2',category_id:refreshId(2)}];panel.selected=null;client.pending=receipt;
    if(denied)state.sourceMode='denied';panel.watchOwnedLibrary();await observe(panel);
    assert.ok(state.requests.some(request=>request.op==='get'&&request.identity===source&&request.presentation===true));assert.equal(client.pending,receipt);
    if(denied){assert.equal(panel.edit.open,false);assert.equal(panel.pageScope,null);assert.equal(editor.entries.length,0);}
    else{assert.equal(panel.edit.open,true);assert.equal(input.value,'Unsaved name');assert.equal(editor.draftSnapshot(),draft);assert.equal(panel.pageScope.generation,'1');assert.equal(panel.policyWatch.deferred.validated,true);}
    panel.policyWatch?.cancel();
  }
}));

test('Foreground intent drains staged metadata then skips obsolete remaining Library reads without retiring the receipt',()=>run(async()=>{
  for(let cycle=0;cycle<16;cycle++){
    const {panel,editor,state,client}=await refreshFixture({browsing:true});
    const draft=editor.draftSnapshot(),receipt={owned:true,phase:'unknown'};client.pending=receipt;
    let release,actions=0;state.metadataGate=new Promise(resolve=>release=resolve);
    panel.watchOwnedLibrary();const observation=observe(panel);
    for(let turn=0;turn<200&&!state.requests.some(request=>request.op==='items');turn++)await Promise.resolve();
    assert.ok(state.requests.some(request=>request.op==='items'));
    const reads=state.requests.length;
    const action=panel.run(panel.library,async valid=>{valid();actions++;});
    await Promise.resolve();assert.equal(actions,0);
    release();await Promise.all([observation,action]);
    assert.equal(actions,1);assert.equal(state.requests.length,reads,'Retired staging must not read categories, thumbnails or a closing policy');
    assert.equal(editor.draftSnapshot(),draft);assert.equal(client.pending,receipt);assert.equal(panel.libraryObservation,null);
    assert.equal(panel.library.querySelector('[data-error]').textContent,'');panel.policyWatch?.cancel();
  }
}));

test('A superseding foreground failure preserves the original receipt and does not revive obsolete staging',()=>run(async()=>{
  const {panel,state,client}=await refreshFixture({browsing:true}),receipt={owned:true,phase:'unknown'};client.pending=receipt;
  let release;state.metadataGate=new Promise(resolve=>release=resolve);panel.watchOwnedLibrary();const observation=observe(panel);
  for(let turn=0;turn<200&&!state.requests.some(request=>request.op==='items');turn++)await Promise.resolve();
  const reads=state.requests.length;
  const action=panel.run(panel.library,async()=>{throw libraryError('stale_revision');});
  release();await Promise.all([observation,action]);
  assert.equal(state.requests.length,reads);assert.equal(client.pending,receipt);
  assert.notEqual(panel.library.querySelector('[data-error]').textContent,'');assert.equal(panel.working,false);panel.policyWatch?.cancel();
}));

test('Authority retirement during staged metadata prevents late private draft adoption and preserves the original receipt',()=>run(async clock=>{
  const {panel,editor,state,client}=await refreshFixture({browsing:true}),receipt={owned:true,phase:'unknown'};client.pending=receipt;let release;
  state.metadataGate=new Promise(resolve=>release=resolve);panel.watchOwnedLibrary();const observation=observe(panel);
  for(let i=0;i<200&&!state.requests.some(request=>request.op==='items');i++)await Promise.resolve();
  panel.invalidateOwnedLibrary();release();await observation;assert.equal(panel.pageScope,null);assert.equal(editor.entries.length,0);assert.equal(client.pending,receipt);assert.equal(panel.libraryObservation,null);panel.policyWatch?.cancel();
}));

test('Policy and collection changes retire cached draft content even when the content generation is unchanged',()=>run(async clock=>{
  for(const mode of ['policy','collection']){const {panel,editor,state}=await refreshFixture();state.generation='1';if(mode==='policy')state.revision='8';else state.collection=refreshId(101);panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.saved,null);assert.equal(editor.active,false);assert.equal(editor.host.querySelector('[data-name]').value,'');assert.equal(panel.pageScope,null);assert.equal(state.requests.filter(request=>request.op==='get').length,0);assert.equal(clock.queue.size,0);}
}));

test('Explicit refresh cannot silently rebind a cached draft to a different authority before the observer polls',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();state.revision='8';await assert.rejects(panel.items(null,()=>{}),{code:'connected_unauthorized'});assert.equal(editor.entries.length,0);assert.equal(panel.pageScope,null);assert.equal(state.requests.filter(request=>request.op==='get').length,0);panel.policyWatch?.cancel();
}));

test('Denied, deleted, missing and malformed private source responses cannot retain captured private pixels',()=>run(async clock=>{
  for(const sourceMode of ['denied','deleted','missing','private-response']){const {panel,editor,state}=await refreshFixture();state.sourceMode=sourceMode;panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.carousel.host.children.length,0);assert.equal(editor.browser.records.size,0);assert.equal(editor.host.querySelector('[data-name]').value,'');assert.equal(panel.pageScope,null);assert.equal(clock.queue.size,0);}
}));

test('A formerly public saved rotation becoming private retires its cached title and definition',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture();state.savedPrivate=true;panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.saved,null);assert.equal(editor.host.querySelector('[data-name]').value,'');assert.equal(panel.pageScope,null);
}));

test('Deleting the saved draft source follows WPF retirement rather than reattaching an unavailable original',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture();state.savedDeleted=true;panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.saved,null);assert.equal(panel.pageScope,null);
}));

test('Sources retained only in the dirty baseline are revalidated before that baseline can remain cached',()=>run(async clock=>{
  const {panel,editor,state,source}=await refreshFixture();editor.entries=editor.entries.filter(entry=>entry.board!==source);editor.saved=null;state.sourceMode='denied';panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(JSON.parse(editor.cleanDraft).entries.length,0);assert.equal(editor.host.querySelector('[data-name]').value,'');assert.equal(panel.pageScope,null);
}));

test('Bundled sources use the same authenticated presentation read rather than a broader technical snapshot',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture(),before=editor.draftSnapshot();state.sourceMode='original';panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.draftSnapshot(),before);assert.equal(state.requests.find(request=>request.op==='get').presentation,true);panel.policyWatch?.cancel();
}));

test('A retained Color Field source is rejected before requesting its payload or publishing anything',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture();editor.entries[0].board='b34fa6e0-4d76-4fcb-9f82-51dad74b0001';editor.cleanDraft=null;editor.saved=null;panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(panel.pageScope,null);assert.equal(state.requests.some(request=>['get','prepare','execute','rotation_publish_execute'].includes(request.op)),false);
}));

test('A changed public saved record detaches its stale overwrite binding but retains a dirty draft for an explicit save',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture(),before=editor.draftSnapshot();state.savedRevision='2';panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.draftSnapshot(),before);assert.equal(editor.saved,null);assert.equal(editor.cleanDraft,null);assert.match(editor.host.querySelector('[data-rotation-status]').textContent,/draft is retained/);assert.ok(state.requests.every(request=>!['prepare','execute'].includes(request.op)));panel.policyWatch?.cancel();
}));

test('Authority or generation changes during revalidation cannot reveal an unvalidated draft',()=>run(async clock=>{
  for(const mode of ['policy','generation']){const {panel,editor,state}=await refreshFixture();state.hook=request=>{if(request.op==='rotation_items'){if(mode==='policy')state.revision='8';else state.generation='3';}};panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.refreshPending,false);assert.equal(editor.active,false);assert.equal(panel.pageScope,null);}
}));

test('Inactive cached drafts are also revalidated before a later Rotation activation',()=>run(async clock=>{
  const {panel,editor}=await refreshFixture({active:false}),before=editor.draftSnapshot();panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.active,false);assert.equal(editor.host.hidden,true);assert.equal(editor.draftSnapshot(),before);assert.equal(editor.refreshPending,false);panel.policyWatch?.cancel();
}));

test('Removed browse filters fall back to All without discarding an unrelated authorized rotation draft',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture(),before=editor.draftSnapshot();panel.library.querySelector('[data-category]').value=refreshId(44);state.filterMissing=true;panel.watchOwnedLibrary();await observe(panel);assert.equal(panel.library.querySelector('[data-category]').value,'');assert.equal(editor.draftSnapshot(),before);assert.equal(panel.pageScope.generation,'2');panel.policyWatch?.cancel();
}));

test('An uncommitted but still-valid draft category is retained instead of reverting to the saved original category',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture();state.extraCategory=true;editor.host.querySelector('[data-rotation-category]').value=refreshId(4);const before=editor.draftSnapshot();panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.draftSnapshot(),before);assert.equal(editor.host.querySelector('[data-rotation-category]').value,refreshId(4));panel.policyWatch?.cancel();
}));

test('Closing/reopening during a source read prevents late retirement or adoption into the new draft',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();let release;state.sourceGate=new Promise(resolve=>{release=resolve;});const oldEpoch=panel.epoch;
  const pending=panel.items(null,()=>{if(panel.epoch!==oldEpoch)throw libraryError('owned_cancelled');});for(let i=0;i<30;i++)await Promise.resolve();panel.epoch++;panel.librarySession++;editor.epoch++;editor.host.querySelector('[data-name]').value='New session draft';editor.refreshPending=false;const newScope={generation:'9',newSession:true};panel.pageScope=newScope;release();await assert.rejects(pending,{code:'owned_cancelled'});assert.equal(panel.pageScope,newScope);assert.equal(editor.host.querySelector('[data-name]').value,'New session draft');assert.equal(editor.entries.length,2);panel.policyWatch?.cancel();
}));

test('Reset retires the old work owner; its completion cannot unlock or consume focus from a new connection',()=>run(async()=>{
  const {panel}=await refreshFixture();let finishOld,finishNew;const old=panel.run(panel.library,async check=>{await new Promise(resolve=>{finishOld=resolve;});check();});for(let i=0;i<5;i++)await Promise.resolve();panel.reset();assert.equal(panel.working,false);panel.library.open=true;
  const nextFocus=recordNode('button'),current=panel.run(panel.library,async check=>{await new Promise(resolve=>{finishNew=resolve;});check();});for(let i=0;i<5;i++)await Promise.resolve();panel.focusAfterElement=nextFocus;finishOld();await old;assert.equal(panel.working,true);assert.equal(panel.focusAfterElement,nextFocus);assert.equal(nextFocus.focused,undefined);finishNew();await current;assert.equal(panel.working,false);assert.equal(nextFocus.focused,true);panel.policyWatch?.cancel();
}));

test('Authority retirement while mutation admission drains a read cancels the rotation callback before any write',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();panel.policyWatch={start(){},cancel(){},async drain(){editor.invalidate();}};let admitted=false;await editor.run(async()=>{admitted=true;await panel.client.mutate('rotation_delete',{identity:editor.saved?.id,revision:'1'});});assert.equal(admitted,false);assert.equal(state.requests.some(request=>['prepare','execute'].includes(request.op)),false);assert.equal(panel.working,false);
}));
