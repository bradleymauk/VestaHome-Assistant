import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {refreshFixture,withRefreshClock,refreshId,observe} from './rotation-refresh-fixture.mjs';
import {LibraryClient,libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {RotationComposerLayout} from '../../custom_components/vestahome/frontend/rotation-composer-layout.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationTargetPreview} from '../../custom_components/vestahome/frontend/rotation-target-preview.js';
import {readPresentedRotations} from '../../custom_components/vestahome/frontend/rotation-metadata.js';

const run=action=>withRecordDom(()=>withRefreshClock(action));

test('Rotation editor deletion retains its captured scope and resets only on commit',async()=>{
  for(const product of ['Note','Flagship']){
    for(const status of ['committed','uncertain']){
      const target={id:refreshId(515),revision:'3'};
      const scope={collection:refreshId(516),generation:'8',policyRevision:'5'};
      let resets=0,refreshes=0,writes=0;
      const editor={active:true,saved:target,savedSelect:{value:target.id},navigation:{...scope},
        run:action=>action(()=>{}),resetDraft(){resets++;},async refreshSources(){refreshes++;},
        owner:{client:{product,async mutate(command,args,options){
          writes++;
          assert.equal(command,'rotation_delete');
          assert.deepEqual(args,{identity:target.id,revision:target.revision});
          assert.deepEqual([options.expectedCollection,options.expectedGeneration,options.expectedPolicyRevision],
            [scope.collection,scope.generation,scope.policyRevision]);
          options.checkCurrent();
          return {status};
        }}},
      };
      await RotationEditor.prototype.delete.call(editor);
      const committed=status==='committed';
      assert.equal(writes,1);
      assert.equal(editor.saved,committed?null:target);
      assert.equal(resets,Number(committed));
      assert.equal(refreshes,Number(committed));
    }
  }
});

test('Note and Flagship adopt verified passive Rotation lifecycle and category edits without rereading pages',async()=>{
  for(const product of ['Flagship','Note']){
    const note=product==='Note',client=new LibraryClient(new Set(),product),requests=[];
    const collection=refreshId(507),root=refreshId(508),folder=refreshId(509),id=refreshId(510);
    const rootRow={id:root,parent:null,revision:'1',name:'Default'};
    const rotation={id,category_id:root,revision:'1',name:'Paused',kind:'rotation',available:true,can_edit:true,
      trashed:false,tags:[],private:false,created_utc:'2026-11-03T12:00:00Z',deleted_utc:null,
      ownership:{owner_group:refreshId(511),creator_computer:refreshId(512),lineage:id,private:false}};
    const deleted={...rotation,category_id:folder,revision:'2',trashed:true,available:false,deleted_utc:'2026-11-03T13:00:00Z'};
    const restored={...rotation,category_id:folder,revision:'3'};
    const category={id:folder,parent:root,revision:'1',name:'New folder'};
    let generation='1',rotations=[rotation],categories=[rootRow],delta=null;
    const policy=()=>({collection,policy_revision:'5',generation,move_floors:{[note?'note_rotation_changes':'rotation_changes']:'1'}});
    const check=()=>{};
    const read=trashed=>readPresentedRotations(client,check,policy(),{trashed});
    const push=(base,rows,folders)=>({format:1,collection,policy_revision:'5',generation,base_generation:base,
      category_order:null,entries:[],rotations:rows,rotation_categories:folders,...(note?{product:'Note'}:{})});
    client.readRequest=async request=>{
      requests.push(request);
      if(request.op==='library_peer_delta')return {delta};
      assert.equal(request.op,'rotation_items');
      return {format:1,generation,next:null,entries:rotations.filter(row=>row.trashed===request.trashed),
        observation_policy_revision:'5',categories:{format:1,generation,next:null,entries:categories}};
    };
    assert.deepEqual((await read(false))[1].entries,[rotation]);
    assert.deepEqual((await read(true))[1].entries,[]);
    generation='3';delta=push('1',[deleted],[category]);
    assert.deepEqual((await read(false))[1].entries,[]);
    assert.deepEqual((await read(true))[1].entries,[deleted]);
    assert.deepEqual((await read(false))[0].entries,[rootRow,category]);
    generation='4';delta=push('3',[restored],[]);
    assert.deepEqual((await read(false))[1].entries,[restored]);
    assert.deepEqual((await read(true))[1].entries,[]);
    assert.equal(requests.filter(row=>row.op==='rotation_items').length,2);
    assert.equal(requests.filter(row=>row.rotation_metadata===true&&row.product===(note?'Note':undefined)).length,4);

    generation='5';rotations=[{...restored,revision:'4'}];categories=[rootRow,category];
    delta=push('4',[{...restored,revision:'8'}],[]);
    assert.deepEqual((await read(false))[1].entries,rotations);
    assert.equal(requests.filter(row=>row.op==='rotation_items').length,3);
  }
});

test('The unpaired Flagship Rotation tab opens the direct composer with native target selection',()=>run(async()=>{
  const {panel,editor,state,client}=await refreshFixture({active:false});
  const board={entry_id:'native-flagship',name:'Flagship',publication_mode:'direct',shared_board:refreshId(400)};
  const virtual={entry_id:'native-playground',name:'Playground',virtual:true};
  client.owned=false;state.requests.length=0;
  Object.assign(panel.workspace,{entryId:board.entry_id,capabilities:{boards:[virtual,board]},
    session:{entryId:board.entry_id,verifiedCurrent:true},draft:{message:()=>state.board}});
  for(const key of ['modeNow','new']){
    const control=recordNode('button');control.dataset[key]='';editor.host.append(control);
  }
  for(const selector of ['[data-rotation-name]','[data-rotation-category]']){
    const control=editor.host.querySelector(selector),label=recordNode('label');
    control.remove();label.append(control);editor.host.append(label);
  }
  editor.addCurrent=recordNode('button');
  await editor.open();
  assert.equal(editor.active,true);assert.equal(editor.host.hidden,false);
  assert.equal(editor.tab.hidden,false);assert.equal(editor.target.value,board.entry_id);
  assert.deepEqual(editor.target.children.map(option=>option.value),['',board.entry_id]);
  assert.equal(editor.rotationsNav.hidden,true);
  assert.equal(editor.host.querySelector('[data-save]').hidden,true);
  assert.equal(state.requests.length,0);
  panel.policyWatch?.cancel();
}));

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
    assert.ok(state.requests.some(request=>request.op==='get_boards'&&request.metadata_only));
    assert.ok(state.requests.some(({op})=>op==='rotation_metadata'));
    await editor.open();
    await editor.chooseNavigation('rotations');
    assert.ok(state.requests.some(request=>request.op==='rotation_items'&&request.observation_policy_revision==='7'));
    assert.equal(state.requests.some(({op})=>op==='rotation_categories'),false);
    assert.ok(state.requests.some(request=>request.op==='get_boards'&&request.metadata_only));
    assert.equal(panel.library.querySelector('[data-error]').textContent,'');
  }finally{panel.policyWatch?.cancel();}
}));

function installTabs(panel,editor){
  const strip=recordNode('div'),boards=panel.library.querySelector('[data-view]'),saved=recordNode('button'),advanced=recordNode('button');
  saved.dataset.view='saved';advanced.dataset.view='advanced';editor.tab.dataset.rotationTab='';
  panel.advanced={tab:advanced,host:recordNode()};
  strip.querySelectorAll=()=>[boards,editor.tab,saved,advanced];
  panel.installLibraryTabs(strip);
  return {boards,saved,advanced};
}

test('Repeating an active tab retains expanders, selection and draft without reading or redrawing',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();
  try{
    const {boards,saved,advanced}=installTabs(panel,editor);
    const requests=state.requests.length;
    editor.open=panel.advanced.open=panel.loadLibraryView=()=>assert.fail('Reopened active tab');
    editor.rotationsNav.open=true;editor.boardsNav.open=false;
    const snapshot=editor.draftSnapshot();
    await editor.tab.onclick();
    assert.equal(editor.rotationsNav.open,true);assert.equal(editor.boardsNav.open,false);
    assert.equal(editor.draftSnapshot(),snapshot);
    editor.active=false;
    for(const product of ['Flagship','Note']){
      panel.client.product=product;
      for(const tab of [boards,saved,advanced]){
        panel.view=tab.dataset.view;panel.tabNavigation.sync();await tab.onclick();
        assert.equal(tab.getAttribute('aria-selected'),'true');
      }
    }
    assert.equal(state.requests.length,requests);
  }finally{panel.policyWatch?.cancel();}
}));

test('A held Library read keeps tabs enabled and only admits the latest live choice after success',()=>run(async()=>{
  const {panel,editor}=await refreshFixture();
  const {boards,saved}=installTabs(panel,editor),requests=[];
  panel.switchLibraryView=view=>requests.push(view);
  const original=panel.library.querySelectorAll.bind(panel.library);
  panel.library.querySelectorAll=selector=>selector.startsWith('.library-tabs ')?[boards,saved,editor.tab]:original(selector);
  try{
    for(const mode of ['repeat','changed','success']){
      let release;
      const held=new Promise(resolve=>{release=resolve;});
      const work=panel.run(panel.library,()=>held,{readOnly:true});
      panel.syncLibraryTabAvailability();
      assert.ok(!boards.disabled&&!saved.disabled&&!editor.tab.disabled);
      saved.click=()=>saved.onclick();
      boards.onclick();saved.onclick();
      if(mode==='repeat')editor.tab.onclick();
      if(mode==='changed')panel.librarySession++;
      assert.deepEqual(requests,[]);
      release();await work;
    }
    assert.deepEqual(requests,['saved']);
  }finally{panel.policyWatch?.cancel();}
}));

test('Category refresh keeps only Rotations highlighted while admitted source checks are held',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();let release,entered;
  installTabs(panel,editor);
  state.sourceGate=new Promise(resolve=>{release=resolve;});const started=new Promise(resolve=>{entered=resolve;});
  state.hook=request=>{if(request.op==='get_boards'&&request.metadata_only)entered();};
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

test('Failed native target metadata leaves Library navigation open and permits a fresh target read',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false}),before=editor.draftSnapshot();
  const call=panel.workspace._hass.callWS;
  panel.workspace._hass.callWS=command=>command.type==='vestahome/capabilities'?Promise.reject(libraryError('library_unavailable')):call(command);
  await editor.open();
  await editor.targetRead;
  assert.equal(editor.active,true);assert.equal(editor.refreshPending,false);assert.equal(panel.working,false);
  assert.equal(editor.draftSnapshot(),before);assert.equal(panel.library.querySelector('[data-error]').textContent,'');
  assert.equal(state.requests.filter(row=>row.op==='targets_activate').length,0);
  panel.workspace._hass.callWS=call;await editor.open();
  assert.equal(editor.active,true);assert.equal(editor.refreshPending,false);assert.equal(panel.library.querySelector('[data-error]').textContent,'');
  assert.equal(editor.draftSnapshot(),before);panel.policyWatch?.cancel();
}));

test('Opening Rotation reads native targets and Library metadata without activation or touching the draft',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false}),entries=structuredClone(editor.entries),baseline=editor.cleanDraft;
  await editor.open();
  await editor.targetRead;
  assert.equal(panel.library.querySelector('[data-error]').textContent,'');assert.equal(editor.active,true);assert.equal(editor.refreshPending,false);
  assert.deepEqual(editor.entries,entries);assert.equal(editor.cleanDraft,baseline);
  const operations=state.requests.map(row=>row.op);assert.ok(!operations.includes('rotation_categories'));
  assert.ok(state.requests.some(request=>request.op==='items'&&request.rotation_sources));
  assert.ok(operations.every(op=>!['targets_activate','schedules','prepare','execute','rotation_publish_execute'].includes(op)));
  assert.equal(editor.target.children[1].value,refreshId(200));assert.equal(panel.workspace.capabilities.boards[0].shared_board,refreshId(200));panel.policyWatch?.cancel();
}));

test('Opening the previously unopened Rotation Board picker during peer writes publishes the atomic page without the hidden catalog',()=>run(async()=>{
  const {panel,editor,state,root}=await refreshFixture({active:false});
  editor.entries=[];editor.saved=null;editor.markDraftClean();editor.navigation.clear();
  state.includeBoard=true;
  let previews;
  const draw=panel.drawItems.bind(panel);
  panel.drawItems=(check,graphics,prepared)=>{previews=prepared;return draw(check,graphics,prepared);};
  state.hook=request=>{
    if(request.op==='items'&&request.rotation_sources){
      assert.equal(request.preview_count,undefined);
      state.generation=String(Number(state.generation)+1);
    }
    if(['rotation_categories','rotation_items','rotation_blank_source','get_boards'].includes(request.op))
      assert.fail('The first visible picker page must not wait for '+request.op);
  };
  try{
    await editor.open();
    assert.equal(panel.pageScope.generation,'3');
    assert.equal(panel.railReady,true);
    assert.equal(panel.galleryReady,true);
    assert.deepEqual(panel.pageEntries.map(row=>row.name),['blank','Source board']);
    assert.equal(previews.size,0);
    assert.equal(panel.categoryPage.counts.active,'1');
    assert.equal(panel.library.querySelector('[data-empty]').textContent,'');
    assert.equal(panel.working,false);
    assert.equal(editor.refreshPending,false);
    panel.library.querySelector('[data-category]').value=root;
    await panel.run(panel.library,check=>panel.navigateLibraryItems(check),{readOnly:true});
    assert.equal(panel.pageScope.generation,'4');
    assert.equal(panel.pageScope.category_id,root);
    assert.deepEqual(panel.pageEntries.map(row=>row.name),['Source board']);
    assert.equal(previews.size,0);
    assert.equal(panel.railReady,true);
    assert.equal(panel.library.querySelector('[data-error]').textContent,'');
    state.revision='8';
    await panel.run(panel.library,check=>panel.navigateLibraryItems(check),{readOnly:true});
    assert.equal(panel.pageScope,null);
    assert.equal(panel.pageEntries.length,0);
    assert.equal(panel.railReady,false);
  }finally{panel.policyWatch?.cancel();}
}));

test('Both Rotation category rails accept clicks during a Saved Board move',()=>run(async()=>{
  const {panel,editor,client,state,root}=await refreshFixture();
  editor.entries=[];editor.saved=null;editor.markDraftClean();
  panel.working=true;panel.railReady=true;
  const move=panel.beginSavedMoveBrowsing('boards',[],root,()=>{});
  try{
    // The hidden Saved expander is irrelevant on the Rotation editor tab.
    panel.recordRotations={section:'rotations',active:()=>false,begin(){}};
    panel.library.querySelector('[data-category]').replaceChildren(new Option('All categories',''),new Option('Saved',root));
    const category=recordNode('button');panel.library.append(category);
    state.includeBoard=true;
    await panel.selectCategoryRow({id:root},category);
    await move.navigationTask;
    assert.equal(panel.pageScope.category_id,root);
    assert.ok(state.requests.some(request=>request.op==='items'&&request.rotation_sources&&request.category_id===root));
    assert.equal(panel.working,true);

    const authority=panel.pageScope.authority,rows=editor.navigation.items;
    editor.boardsNav.open=false;editor.rotationsNav.open=true;
    editor.navigation.update(editor.navigation.categories,rows,{
      collection:authority.collection,policyRevision:authority.policy_revision,generation:panel.pageScope.generation
    });
    editor.refreshPending=true;editor.refreshRetained=false;
    let visited;
    editor.navigation.onSelect=id=>{visited=id;return editor.categorySelected();};
    editor.sync();
    const button=editor.navigation.host.querySelector(`[data-rotation-category-id="${root}"]`);
    assert.equal(button.disabled,false);
    assert.equal(editor.browser.host.hidden,false);
    await button.click();
    assert.equal(visited,root);
    assert.equal(panel.working,true);
    assert.equal(editor.browser.previewEligible(),true);
    client.pending={phase:'unknown'};
    editor.sync();
    assert.equal(button.disabled,true);
    assert.equal(editor.browser.previewEligible(),false);
    assert.ok(state.requests.every(({op})=>!['prepare','execute','rotation_publish_execute'].includes(op)));
  }finally{
    panel.retireSavedMoveBrowsing();
    panel.policyWatch?.cancel();
    panel.stopBoardCountWatch();
  }
}));

test('A cold Boards tab retains its count and thumbnail during incoming Rotation generations',()=>run(async()=>{
  const {panel,editor,state,source}=await refreshFixture({active:false});
  editor.entries=[];editor.saved=null;editor.markDraftClean();
  panel.view='saved';state.includeBoard=true;
  const paints=[],draw=panel.drawItems.bind(panel);
  panel.drawItems=(check,scope,previews,metadataOnly)=>{
    panel.boardFramesPending=metadataOnly?panel.pageScope:null;
    paints.push(previews);return draw(check,scope,previews,metadataOnly);
  };
  let pointPreview;
  panel.fillBoardFrames=()=>pointPreview=panel.client.get(source);
  let remoteMoves=0;
  const advance=count=>{remoteMoves+=count;state.generation=String(Number(state.generation)+count);};
  state.hook=request=>{
    // Simulate a peer's Rotation-only receipt overtaking each Board page.
    if(request.op==='items'&&request.observation&&remoteMoves<73)advance(1);
  };
  try{
    await panel.switchLibraryView('boards');
    assert.equal(remoteMoves,1);
    assert.equal(panel.pageEntries[0].id,source);
    assert.equal(panel.categoryPage.counts.active,'1');
    assert.equal(paints[0],undefined,'A cold gallery must not reuse thumbnails from the preceding view');
    assert.equal(panel.galleryReady,true);
    const preview=await pointPreview;
    assert.equal(preview.id,source);
    for(let index=0;index<3;index++){
      advance(23);
      await panel.refreshOwnedLibrary({epoch:panel.epoch,session:panel.librarySession,scope:panel.pageScope});
      assert.equal(panel.pageEntries[0].id,source);
      assert.equal(panel.categoryPage.counts.active,'1');
      assert.deepEqual(paints.at(-1)[0].message,preview.message);
      assert.equal(panel.library.querySelector('[data-error]').textContent,'');
    }
    assert.equal(remoteMoves,73);
    assert.equal(paints.length,4);
  }finally{panel.policyWatch?.cancel();}
}));

test('A peer Rotation move keeps the composer timing and target stable while publication rechecks authority',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();
  state.includeBoard=true;
  await editor.targetPreview.refreshTargets(()=>{});
  editor.targetPreview.populate(refreshId(200));
  const footer=recordNode('footer');
  for(const key of ['frequency','duration','submit-rotation','mode-schedule','save'])
    footer.append(editor.host.querySelector('[data-'+key+']'));
  footer.append(editor.target.parentElement);
  panel.library.append(footer);
  editor.layout=Object.assign(Object.create(RotationComposerLayout.prototype),{
    editor,footer,addSource:recordNode('button'),empty:recordNode('p'),clear:recordNode('button'),minimum:recordNode('p')
  });
  await panel.items(null,()=>{});
  const frequency=footer.querySelector('[data-frequency]'),duration=footer.querySelector('[data-duration]');
  const now=footer.querySelector('[data-submit-rotation]'),target=editor.target,option=target.children[1];
  panel.workspace.shadowRoot.activeElement=frequency;
  assert.equal(now.disabled,false);
  panel.watchOwnedLibrary();
  state.requests.length=0;
  try{
    for(const count of [1,24,24,24]){
      const held=Promise.withResolvers(),entered=Promise.withResolvers();
      state.generation=String(Number(state.generation)+count);
      state.hook=request=>{if(request.op==='items'){entered.resolve();return held.promise;}};
      const observation=observe(panel);
      try{
        await entered.promise;
        assert.equal(footer.hidden,false);
        assert.equal(frequency.disabled,false);
        assert.equal(duration.disabled,false);
        assert.equal(target.disabled,false);
        assert.equal(now.disabled,true);
        duration.value='35';
      }finally{held.resolve();await observation;}
      assert.equal(panel.workspace.shadowRoot.activeElement,frequency);
      assert.equal(footer.querySelector('[data-frequency]'),frequency);
      assert.equal(footer.querySelector('[data-duration]'),duration);
      assert.equal(target.children[1],option);
      assert.equal(target.value,refreshId(200));
      assert.equal(duration.value,'35');
      assert.equal(now.disabled,false);
      assert.equal(panel.library.querySelector('[data-error]').textContent,'');
    }
    assert.equal(panel.pageScope.generation,state.generation);
    assert.ok(state.requests.every(({op})=>!['rotation_categories','rotation_items','prepare','execute','rotation_publish_execute'].includes(op)));
  }finally{panel.policyWatch?.cancel();}
}));

test('Foreground tab navigation retires the peer refresh backoff immediately',()=>run(async clock=>{
  const {panel}=await refreshFixture({active:false});
  panel.libraryObservation=panel.waitForObservationRetry(4);
  assert.equal(clock.queue.size,1);
  try{
    let navigated=false;
    await panel.run(panel.library,check=>{check();navigated=true;},{readOnly:true});
    assert.ok(navigated);
    assert.equal(clock.queue.size,0);
    assert.equal(panel.working,false);
  }finally{panel.policyWatch?.cancel();}
}));

test('Opening Rotation restores editor navigation even while native target metadata is held',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false}),call=panel.workspace._hass.callWS;let release;
  const held=new Promise(resolve=>release=resolve);panel.workspace._hass.callWS=async command=>{if(command.type==='vestahome/capabilities')await held;return call(command);};
  const pending=editor.open();assert.equal(editor.host.hidden,false);assert.equal(editor.host.inert,true);assert.equal(editor.opening,true);assert.equal(editor.carousel.disabled,true);
  try{
    await pending;
    assert.equal(editor.host.hidden,false);assert.equal(editor.host.inert,false);assert.equal(editor.opening,false);
    assert.equal(state.requests.some(row=>row.op==='targets_activate'),false);
  }finally{release();await editor.targetRead;panel.policyWatch?.cancel();}
}));

test('A fresh native target stays browseable and only explicit execution activation resolves its portable identity',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false});state.boards=[{entry_id:'native-playground',name:'Playground'}];
  await editor.open();await editor.targetRead;editor.target.value='native-playground';
  assert.equal(editor.targetPreview.native().entry_id,'native-playground');
  await editor.discoverPending(()=>{});
  assert.ok(state.requests.every(row=>!['targets_activate','rotation_publish_pending'].includes(row.op)));
  state.hook=request=>{if(request.op==='targets_activate')state.boards[0].shared_board=refreshId(200);};
  assert.equal(await editor.activateTarget(()=>{}),refreshId(200));
  assert.equal(editor.target.value,refreshId(200));assert.equal(state.requests.filter(row=>row.op==='targets_activate').length,1);
  assert.ok(state.requests.every(row=>!['rotation_publish_prepare','rotation_publish_execute'].includes(row.op)));panel.policyWatch?.cancel();
}));

for(const product of ['Flagship','Note'])for(const scenario of ['fresh','bound','replaced','wrong evidence','switch during read','lost activation reply'])test(
  product+' Rotation activation verifies one selected binding — '+scenario,()=>run(async()=>{
    const changed=scenario==='replaced';
    const collection=refreshId(100),id=refreshId(200),note=product==='Note',calls=[];
    const board={entry_id:'desk',name:'Desk',publication_mode:'connected',product,...(changed?{shared_board:refreshId(201)}:scenario==='bound'?{shared_board:id}:{})};
    const peer={entry_id:'peer',product:note?'Flagship':'Note',name:'Fresh peer'};
    const roster=row=>({boards:[note?peer:row,note?row:peer]});
    const workspace={values:new Set(['Blank']),capabilities:{boards:[board]},_hass:{async callWS(request){
      calls.push(request.type);
      if(request.type==='vestahome/capabilities')return roster({...board,shared_board:id});
      assert.fail('Shared activation must use target_observed');
    }}};
    const target=recordNode('select'),label=recordNode('label');label.append(target);
    const editor=Object.assign(Object.create(RotationEditor.prototype),{target,scheduleMode:true,
      owner:{workspace,client:{product},pageScope:{authority:{collection}}},
      async request(op,args){
        calls.push(op);
        if(op==='targets_activate'){
          if(scenario==='lost activation reply')throw Error('lost activation');
          return {format:1,collection,targets:[]};
        }
        assert.equal(op,'target_observed');assert.equal(args.target,id);
        if(scenario==='switch during read')workspace.capabilities.boards.find(row=>row.entry_id==='desk').shared_board=refreshId(202);
        const rows=note?3:6,columns=note?15:22;
        return {format:1,collection,target:scenario==='wrong evidence'?refreshId(201):id,
          message:{version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('Blank'))}};
      }});
    editor.targetPreview=new RotationTargetPreview(editor);
    editor.targetPreview.populate(board.shared_board??board.entry_id);
    assert.deepEqual(calls,[]);
    if(scenario==='lost activation reply'){
      await assert.rejects(editor.activateTarget(()=>{}),/lost activation/);
      assert.deepEqual(calls,['targets_activate']);
      assert.equal(target.value,board.entry_id);
      return;
    }
    if(!['fresh','bound'].includes(scenario))await assert.rejects(editor.activateTarget(()=>{}),{code:'library_session_changed'});
    else assert.equal(await editor.activateTarget(()=>{}),id);
    assert.equal(workspace.capabilities.boards.find(row=>row.entry_id==='peer'),peer);
    assert.equal(target.value,changed?board.shared_board:id);
    assert.deepEqual(calls,['targets_activate','vestahome/capabilities',...(changed?[]:['target_observed'])]);
  }));

test('Execution activation refuses a target changed while metadata was awaiting',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({active:false});await editor.open();editor.target.value=refreshId(200);
  state.hook=request=>{if(request.op==='targets_activate')editor.target.value='changed';};
  await assert.rejects(editor.activateTarget(()=>{}),{code:'library_session_changed'});
  assert.ok(state.requests.every(row=>!['rotation_publish_prepare','rotation_publish_execute'].includes(row.op)));panel.policyWatch?.cancel();
}));

test('Ordinary generation changes refresh metadata while preserving edited pixels, order, timing, name and clean baseline',()=>run(async clock=>{
  const {panel,editor,state,client,collection}=await refreshFixture({browsing:true}),before=editor.draftSnapshot(),baseline=editor.cleanDraft,original=editor.saved,pending={phase:'unknown',descriptor:{command:'rotation_save'},reserved:{nonce:'retained'}};client.pending=pending;editor.pending={collection,operation:'original-publication'};
  try{panel.watchOwnedLibrary();await observe(panel);await editor.rotationBrowseRead?.task;assert.equal(editor.draftSnapshot(),before);assert.equal(editor.cleanDraft,baseline);assert.equal(editor.saved,original);assert.equal(editor.active,true);assert.equal(editor.refreshPending,false);assert.equal(editor.browser.records.size,1);assert.equal(panel.pageScope.generation,'2');assert.equal(panel.pageScope.authority.policy_revision,'7');assert.equal(client.pending,pending);assert.equal(editor.pending.operation,'original-publication');assert.equal(clock.queue.size,0);assert.equal(state.requests.filter(request=>request.op==='get_boards'&&request.metadata_only).length,1);assert.ok(state.requests.every(request=>!['prepare','execute','rotation_publish_execute'].includes(request.op)));assert.equal(panel.library.querySelector('[data-error]').textContent,'');assert.equal(panel.library.querySelector('[data-status]').textContent,'');}
  finally{panel.policyWatch?.cancel();}
}));

test('A peer Board move overtaking draft revalidation keeps the Rotation Board picker and skips the hidden catalog',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture(),before=editor.draftSnapshot();
  await panel.items(null,()=>{});
  state.requests.length=0;state.generation='3';
  let moved=false;
  state.hook=request=>{
    if(request.op==='get_boards'&&request.metadata_only&&!moved){moved=true;state.generation='4';assert.equal(editor.host.hidden,false);assert.equal(panel.railReady,true);}
  };
  try{
    panel.watchOwnedLibrary();await observe(panel);
    assert.equal(moved,true);assert.equal(panel.pageScope.generation,'4');assert.equal(panel.railReady,true);
    assert.equal(editor.draftSnapshot(),before);assert.equal(editor.refreshPending,false);assert.equal(editor.host.hidden,false);
    assert.equal(editor.navigation.generation,'2');
    assert.ok(state.requests.every(({op})=>!['rotation_categories','rotation_items','prepare','execute'].includes(op)));
    await editor.chooseNavigation('rotations');
    assert.equal(editor.navigation.generation,'4');
    assert.ok(state.requests.some(({op})=>op==='rotation_items'));
  }finally{panel.policyWatch?.cancel();}
}));

test('Admitted draft and browser previews retain inert pixels during source revalidation',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture({browsing:true});const cached=recordNode();cached.textContent='Old source thumbnail';panel.library.querySelector('[data-items]').append(cached);const selection=panel.selected={name:'Old cached source'};let release;state.sourceGate=new Promise(resolve=>{release=resolve;});panel.watchOwnedLibrary();const pending=observe(panel);for(let i=0;i<200&&!state.requests.some(request=>request.op==='get_boards'&&request.metadata_only);i++)await Promise.resolve();assert.ok(state.requests.some(request=>request.op==='get_boards'&&request.metadata_only));assert.equal(editor.refreshPending,true);assert.equal(editor.host.hidden,true);assert.equal(editor.browser.host.hidden,false);assert.equal(editor.browser.records.size,0);assert.equal(editor.carousel.host.querySelectorAll('[data-occurrence]').length,2);assert.equal(panel.library.querySelector('[data-items]').children[0],cached);assert.equal(panel.working,false);assert.equal(editor.target.disabled,true);assert.equal(panel.selected,selection);release();await pending;await editor.rotationBrowseRead?.task;assert.equal(panel.selected,null);assert.equal(editor.refreshPending,false);assert.equal(editor.browser.host.hidden,false);assert.equal(editor.carousel.host.querySelectorAll('[data-occurrence]').length,2);panel.policyWatch?.cancel();
}));

test('Quiet metadata staging preserves dirty rotation controls and drains before a foreground action dispatches',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture({browsing:true}),draft=editor.draftSnapshot();let release,actions=0;
  state.metadataGate=new Promise(resolve=>release=resolve);panel.watchOwnedLibrary();const observation=observe(panel);
  for(let i=0;i<200&&!state.requests.some(request=>request.op==='items');i++)await Promise.resolve();
  assert.ok(panel.libraryObservation);assert.equal(panel.working,false);assert.equal(editor.draftSnapshot(),draft);assert.equal(editor.refreshPending,true);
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
  for(const mode of ['policy','collection']){const {panel,editor,state}=await refreshFixture();state.generation='1';if(mode==='policy')state.revision='8';else state.collection=refreshId(101);panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.saved,null);assert.equal(editor.active,false);assert.equal(editor.host.querySelector('[data-rotation-name]').value,'');assert.equal(panel.pageScope,null);assert.equal(state.requests.filter(request=>request.op==='get_boards'&&request.metadata_only).length,0);assert.equal(clock.queue.size,0);}
}));

test('Explicit refresh cannot silently rebind a cached draft to a different authority before the observer polls',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();state.revision='8';await assert.rejects(panel.items(null,()=>{}),{code:'connected_unauthorized'});assert.equal(editor.entries.length,0);assert.equal(panel.pageScope,null);assert.equal(state.requests.filter(request=>request.op==='get_boards'&&request.metadata_only).length,0);panel.policyWatch?.cancel();
}));

test('Denied, deleted, missing and malformed private source responses cannot retain captured private pixels',()=>run(async clock=>{
  for(const sourceMode of ['denied','deleted','missing','private-response']){const {panel,editor,state}=await refreshFixture();state.sourceMode=sourceMode;panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.carousel.host.children.length,0);assert.equal(editor.browser.records.size,0);assert.equal(editor.host.querySelector('[data-rotation-name]').value,'');assert.equal(panel.pageScope,null);assert.equal(clock.queue.size,0);}
}));

test('A formerly public saved rotation becoming private retires its cached title and definition',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture();state.savedPrivate=true;panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.saved,null);assert.equal(editor.host.querySelector('[data-rotation-name]').value,'');assert.equal(panel.pageScope,null);
}));

test('Deleting the saved draft source follows WPF retirement rather than reattaching an unavailable original',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture();state.savedDeleted=true;panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(editor.saved,null);assert.equal(panel.pageScope,null);
}));

test('Sources retained only in the dirty baseline are revalidated before that baseline can remain cached',()=>run(async clock=>{
  const {panel,editor,state,source}=await refreshFixture();editor.entries=editor.entries.filter(entry=>entry.board!==source);editor.saved=null;state.sourceMode='denied';panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(JSON.parse(editor.cleanDraft).entries.length,0);assert.equal(editor.host.querySelector('[data-rotation-name]').value,'');assert.equal(panel.pageScope,null);
}));

test('Bundled sources use the same authenticated presentation read rather than a broader technical snapshot',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture(),before=editor.draftSnapshot();state.sourceMode='original';panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.draftSnapshot(),before);assert.equal(state.requests.find(request=>request.op==='get_boards').metadata_only,true);panel.policyWatch?.cancel();
}));

test('A retained Color Field source is rejected before requesting its payload or publishing anything',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture();editor.entries[0].board='b34fa6e0-4d76-4fcb-9f82-51dad74b0001';editor.cleanDraft=null;editor.saved=null;panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.entries.length,0);assert.equal(panel.pageScope,null);assert.equal(state.requests.some(request=>['get','prepare','execute','rotation_publish_execute'].includes(request.op)),false);
}));

test('A changed public saved record detaches its stale overwrite binding but retains a dirty draft for an explicit save',()=>run(async clock=>{
  const {panel,editor,state}=await refreshFixture(),before=editor.draftSnapshot();state.savedRevision='2';panel.watchOwnedLibrary();await observe(panel);assert.equal(editor.draftSnapshot(),before);assert.equal(editor.saved,null);assert.equal(editor.cleanDraft,null);assert.match(editor.host.querySelector('[data-rotation-status]').textContent,/draft is retained/);assert.ok(state.requests.every(request=>!['prepare','execute'].includes(request.op)));panel.policyWatch?.cancel();
}));

test('Rotation observation retires on real authority loss and keeps rows across ordinary Board writes',()=>run(async()=>{
  for(const mode of ['policy','generation']){
    const {panel,editor,state}=await refreshFixture({browsing:true});
    state.hook=request=>{if(request.op==='rotation_items'){if(mode==='policy')state.revision='8';else state.generation='3';}};
    panel.watchOwnedLibrary();
    await observe(panel);await editor.rotationBrowseRead?.task;
    assert.equal(editor.refreshPending,false);
    if(mode==='policy'){
      assert.equal(editor.entries.length,0);assert.equal(editor.active,false);assert.equal(panel.pageScope,null);
    }else{
      assert.equal(editor.entries.length,2);assert.equal(editor.active,true);assert.equal(editor.navigation.generation,'3');
      assert.equal(editor.browser.records.size,1);assert.equal(panel.library.querySelector('[data-error]').textContent,'');
    }
    panel.policyWatch?.cancel();
  }
}));

test('A peer Board move burst keeps the verified Rotation row and actions and refreshes the Board picker on return',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture({browsing:true});
  await editor.refreshRotationBrowse();
  const row=editor.browser.host.querySelector('[data-record]');
  const action=row.querySelector('[data-rotation-row-edit]');
  assert.equal(action.disabled,false);
  const changes=[];
  let disabled=action.disabled;
  Object.defineProperty(action,'disabled',{get:()=>disabled,set:value=>{changes.push(value);disabled=value;}});
  panel.watchOwnedLibrary();
  state.moveFloors={boards:editor.navigation.generation};
  state.requests.length=0;
  try{
    for(const count of [1,24,24,24]){
      state.generation=String(Number(state.generation)+count);
      await observe(panel);
      assert.equal(editor.browser.verified.generation,state.generation);
      assert.equal(editor.browser.host.querySelector('[data-record]'),row);
      assert.equal(action.disabled,false);
    }
    assert.deepEqual(changes,[]);
    assert.ok(state.requests.every(({op})=>['policy','rotation_items','board_category_counts'].includes(op)));
    assert.equal(editor.boardPickerRefreshPending,true);
    await editor.chooseNavigation('boards');
    assert.equal(panel.pageScope.generation,state.generation);
    assert.equal(editor.boardPickerRefreshPending,false);
  }finally{panel.policyWatch?.cancel();panel.stopBoardCountWatch();}
}));

test('A Note Board move interval retains the open Rotation preview without fetching the catalog',()=>run(async()=>{
  const {panel,editor,state,client}=await refreshFixture({browsing:true});
  await editor.refreshRotationBrowse();
  const previous=editor.browser.verified;
  const row=editor.browser.host.querySelector('[data-record]');
  client.product='Note';
  state.requests.length=0;
  try{
    assert.equal(await editor.retainBrowseAfterBoardMoves({
      collection:state.collection,policy_revision:state.revision,generation:'75',
      move_floors:{notes:previous.generation,boards:'75'},
    },()=>{}),true);
    assert.equal(editor.browser.verified.generation,'75');
    assert.equal(editor.browser.host.querySelector('[data-record]'),row);
    assert.deepEqual(state.requests,[]);
  }finally{panel.policyWatch?.cancel();panel.stopBoardCountWatch();}
}));

test('Rotation metadata and Board counts can finish while a peer preview is held',()=>run(async()=>{
  const {panel,client,state,collection,savedId}=await refreshFixture();
  const held=Promise.withResolvers(),started=Promise.withResolvers(),check=()=>{};
  state.hook=request=>{if(request.op==='rotation_get'&&request.preview_revision){
    started.resolve();return held.promise;
  }};
  const preview=client.readRequest({version:2,op:'rotation_get',collection,identity:savedId,
    preview_revision:'1',policy_revision:state.revision,presentation:true},check);
  await started.promise;
  try{
    const counts=await client.boardCategoryCounts(panel.pageScope.authority,check);
    const metadata=await client.readRequest({version:2,op:'rotation_items',collection,tags:[],match_all:false,
      trashed:false,sort:'recent',limit:256,cursor:null,observation_policy_revision:state.revision},check);
    assert.equal(counts.generation,state.generation);
    assert.equal(metadata.entries[0].id,savedId);
  }finally{held.resolve();await preview;}
}));

for(const kind of ['boards','rotations'])for(const origin of ['HA','WPF'])
test(`HA Rotation Browse converges during ${kind} moves from ${origin}`,()=>run(async()=>{
  const {panel,editor,state,root,savedId}=await refreshFixture();
  const destination=refreshId(4);
  state.extraCategory=true;state.includeBoard=true;
  // Open the Rotation list for the first time while the batch is underway.
  const before=state.generation;
  const setFloors=()=>{state.moveFloors={boards:state.generation,rotations:state.generation,[kind]:before};};
  const sampleRows=Array.from({length:73},(_,index)=>({id:index===0?savedId:refreshId(1000+index),
    name:'Move record '+index,revision:'1',category_id:root,trashed:false,can_edit:true,available:true,
    private:false,created_utc:'2026-11-03T12:00:00Z',tags:[]}));
  if(kind==='boards'){
    sampleRows[0].id=refreshId(1000);
    state.boardMoveRows=sampleRows.map(row=>({...row}));
  }
  const start=kind==='rotations'?await panel.client.readRequest({version:2,op:'rotation_get',collection:state.collection,identity:savedId}):null;
  if(start)state.moreRotations=sampleRows.slice(1).map(row=>({...start,...row,ownership:{...start.ownership,lineage:row.id}}));
  let move;
  if(origin==='HA'){
    panel.working=true;move=panel.beginSavedMoveBrowsing(kind,[],destination,()=>{});
  }
  const advance=rows=>{
    const changed=[];
    for(const prior of rows){
      state.generation=String(Number(state.generation)+1);
      if(kind==='rotations'){
        if(prior.id===savedId){state.savedCategory=destination;state.savedRevision='2';}
        else{
          const row=state.moreRotations.find(row=>row.id===prior.id);
          row.category_id=destination;row.revision='2';
        }
        changed.push({...prior,category_id:destination,revision:'2'});
      }else state.boardMoveRows.find(row=>row.id===prior.id).category_id=destination;
      if(move)panel.publishSavedMoveCounts(move,prior,destination,state.generation,
        {collection:state.collection,policyRevision:state.revision});
    }
    state.rotationPeerChanges=changed;
    setFloors();
  };
  advance(sampleRows.slice(-1));
  try{
    await editor.chooseNavigation('rotations');
    await editor.rotationBrowseRead?.task;
    const original=editor.browser.records.get(savedId),oldRow=editor.browser.host.querySelector('[data-record]');
    assert.ok(original?.definition);
    assert.equal(editor.rotationBrowseRead,null);
    if(origin==='WPF')panel.watchOwnedLibrary();
    state.requests.length=0;
    let moved=0;
    for(const count of kind==='rotations'&&origin==='WPF'?[72]:[1,24,24,23]){
      advance(sampleRows.slice(moved,moved+count));
      moved+=count;
      if(move)await move.galleryRefresh;
      else await observe(panel);
      assert.equal(editor.navigation.generation,state.generation);
      const row=editor.browser.records.get(savedId);
      assert.deepEqual(row.definition,original.definition);
      assert.equal(row.category_id,kind==='rotations'?destination:root);
      const control=editor.browser.host.querySelector(`[data-record="${savedId}"]`)?.querySelector('.record-row-select');
      assert.ok(control);
      assert.equal(control.disabled,false);
      if(kind==='rotations')assert.equal(editor.navigation.items.filter(row=>row.category_id===destination).length,moved+1);
      else{
        const counts=await panel.client.boardCategoryCounts(panel.pageScope.authority,()=>{});
        assert.equal(counts.saved_active,String(72-moved));
        assert.equal(counts.entries[destination],String(moved+1));
      }
      if(kind==='boards')assert.equal(editor.browser.host.querySelector('[data-record]'),oldRow);
    }
    assert.equal(Number(state.generation)-Number(before),73);
    assert.ok(state.requests.every(({op})=>['policy','rotation_items','board_category_counts','library_peer_delta'].includes(op)));
    if(kind==='rotations')assert.ok(state.requests.some(({op})=>op==='library_peer_delta'));
    if(kind==='rotations'&&origin==='WPF')assert.ok(state.requests.some(request=>request.op==='library_peer_delta'
      &&request.compact_moves&&Number(request.generation)-Number(request.base_generation)===72));
    if(move){panel.working=false;panel.retireSavedMoveBrowsing();}
    await editor.chooseNavigation('boards');
    assert.equal(panel.pageScope.generation,state.generation);
    assert.ok(panel.pageEntries.some(row=>row.name==='Source board'));
  }finally{panel.working=false;panel.retireSavedMoveBrowsing();panel.policyWatch?.cancel();panel.stopBoardCountWatch();}
}));

test('A complete Saved Board page applies a verified peer delta and falls back when it is missing',()=>run(async()=>{
  const {panel,state,source,root}=await refreshFixture({active:false});
  const destination=refreshId(4),base=state.generation;
  const authority={collection:state.collection,policy_revision:state.revision};
  const scope={authority,generation:base,category_id:null,users_only:true};
  panel.view='saved';panel.pageScope=scope;panel.categoryUsersOnly=true;
  panel.categoryPage={generation:base,next_cursor:null,counts:{active:'1',saved_active:'1'},
    entries:[{id:root,name:'Saved',active_count:'1'},{id:destination,name:'Another',active_count:'0'}]};
  panel.savedId=root;
  panel.pageEntries=[{id:source,name:'Source board',revision:'2',category_id:root,is_original:false}];
  state.generation='3';
  const policy={...authority,generation:'3',move_floors:{boards:base,rotations:'3'}};
  state.boardPeerChanges=[{...panel.pageEntries[0],category_id:destination,revision:'3',trashed:false}];
  state.boardPeerCounts={active:'1',saved_active:'0',entries:{[root]:'0',[destination]:'1'}};
  const projection=await panel.preparePeerBoardUpdate(scope,policy,()=>{},null);
  assert.equal(projection.page.entries[0].category_id,destination);
  assert.deepEqual(projection.categories.entries.map(row=>row.active_count),['0','1']);
  assert.equal(projection.categories.counts.saved_active,'0');
  const sourceCategory=await panel.preparePeerBoardUpdate({...scope,category_id:root},policy,()=>{},null);
  assert.deepEqual(sourceCategory.page.entries,[]);
  assert.equal(sourceCategory.categories.counts.active,'1');
  panel.pageEntries=[];
  assert.equal(await panel.preparePeerBoardUpdate({...scope,category_id:destination},policy,()=>{},null),null,
    'An incoming row whose metadata is not retained needs the scoped Board read.');
  state.declinePeerDelta=true;
  assert.equal(await panel.preparePeerBoardUpdate(scope,policy,()=>{},null),null);
  state.declinePeerDelta=false;

  panel.view='boards';panel.categoryUsersOnly=false;panel.galleryOffset=0;
  panel.pageEntries=[{...state.boardPeerChanges[0],revision:'2',category_id:root}];
  const gallery=await panel.preparePeerBoardUpdate({...scope,users_only:false},policy,()=>{},null);
  assert.equal(gallery.page.entries[0].category_id,destination);
  assert.deepEqual(gallery.deferredFrames.cache,new Map());
  assert.equal(state.requests.at(-1).users_only,false);

  panel.view='deleted';
  const deleted={...panel.pageEntries[0],trashed:true};
  panel.pageEntries=[deleted];
  const archiveScope={...scope,users_only:false,trashed:true,recent:true};
  panel.itemNext={collection_id:state.collection,generation:base,scope:['catalog-items-recent',null,true,'Note']};
  assert.equal(await panel.preparePeerBoardUpdate(archiveScope,policy,()=>{},null),null);
  panel.itemNext.scope=['catalog-items-recent',null,true,'Flagship'];
  const archived=await panel.preparePeerBoardUpdate(archiveScope,policy,()=>{},null);
  assert.deepEqual(archived.page.entries,[deleted]);
  assert.equal(archived.page.next_cursor.generation,policy.generation);
  assert.equal(archived.categories.generation,policy.generation);
}));

test('A non-authority Rotation catalog failure retains the verified rows and category',()=>run(async()=>{
  const {panel,editor,state,savedId}=await refreshFixture({browsing:true});
  await editor.rotationBrowseRead?.task;
  const row=editor.browser.records.get(savedId),scope=panel.pageScope,navigation=editor.navigation.selected;
  state.generation=String(Number(state.generation)+1);
  state.hook=request=>{if(request.op==='rotation_items')throw libraryError('library_unavailable');};
  await editor.refreshRotationBrowse();
  assert.equal(panel.pageScope,scope);
  assert.equal(editor.browser.records.get(savedId),row);
  assert.equal(editor.navigation.selected,navigation);
  state.hook=null;
  await panel.retryVisibleLibrary();
  assert.equal(editor.navigation.generation,state.generation);
}));

test('A cold Rotations expander paints current previews, skips changed revisions and keeps tab navigation available',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();
  state.moreRotations=[4,5,6].map(n=>({...editor.saved,id:refreshId(n),ownership:{...editor.saved.ownership,lineage:refreshId(n)}}));
  let enter,release;
  const last=refreshId(6),started=new Promise(resolve=>{enter=resolve;});
  const held=new Promise(resolve=>{release=resolve;});
  state.hook=async request=>{
    if(request.preview_revision===undefined)return;
    state.generation=String(Number(state.generation)+1);
    if(request.identity===refreshId(4))state.moreRotations.find(row=>row.id===request.identity).revision='2';
    if(request.identity===last){enter();await held;}
  };
  const browse=editor.chooseNavigation('rotations');
  await started;
  try{
    assert.equal(panel.working,false);
    assert.equal(editor.browser.records.size,4);
    assert.equal([...editor.browser.records.values()].filter(row=>row.definition).length,2);
    assert.equal(editor.browser.records.get(refreshId(4)).definition,undefined);
    assert.equal(editor.browser.authorized(),false);
    assert.equal((await panel.client.ownedPolicy()).generation,state.generation);
    await editor.chooseNavigation('boards');
    assert.equal(editor.boardsNav.open,true);
  }finally{release();await browse;panel.policyWatch?.cancel();}
  assert.equal(editor.browser.records.size,0);
  assert.equal(panel.library.querySelector('[data-error]').textContent,'');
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
  const pending=panel.items(null,()=>{if(panel.epoch!==oldEpoch)throw libraryError('owned_cancelled');});for(let i=0;i<30;i++)await Promise.resolve();panel.epoch++;panel.librarySession++;editor.epoch++;editor.host.querySelector('[data-rotation-name]').value='New session draft';editor.refreshPending=false;const newScope={generation:'9',newSession:true};panel.pageScope=newScope;release();await assert.rejects(pending,{code:'owned_cancelled'});assert.equal(panel.pageScope,newScope);assert.equal(editor.host.querySelector('[data-rotation-name]').value,'New session draft');assert.equal(editor.entries.length,2);panel.policyWatch?.cancel();
}));

test('Reset retires the old work owner; its completion cannot unlock or consume focus from a new connection',()=>run(async()=>{
  const {panel}=await refreshFixture();let finishOld,finishNew;const old=panel.run(panel.library,async check=>{await new Promise(resolve=>{finishOld=resolve;});check();});for(let i=0;i<5;i++)await Promise.resolve();panel.reset();assert.equal(panel.working,false);panel.library.open=true;
  const nextFocus=recordNode('button'),current=panel.run(panel.library,async check=>{await new Promise(resolve=>{finishNew=resolve;});check();});for(let i=0;i<5;i++)await Promise.resolve();panel.focusAfterElement=nextFocus;finishOld();await old;assert.equal(panel.working,true);assert.equal(panel.focusAfterElement,nextFocus);assert.equal(nextFocus.focused,undefined);finishNew();await current;assert.equal(panel.working,false);assert.equal(nextFocus.focused,true);panel.policyWatch?.cancel();
}));

test('Authority retirement while mutation admission drains a read cancels the rotation callback before any write',()=>run(async()=>{
  const {panel,editor,state}=await refreshFixture();panel.policyWatch={start(){},cancel(){},async drain(){editor.invalidate();}};let admitted=false;await editor.run(async()=>{admitted=true;await panel.client.mutate('rotation_delete',{identity:editor.saved?.id,revision:'1'});});assert.equal(admitted,false);assert.equal(state.requests.some(request=>['prepare','execute'].includes(request.op)),false);assert.equal(panel.working,false);
}));
