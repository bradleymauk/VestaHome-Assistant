import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';
import {installLibrarySurfaceActions} from '../../custom_components/vestahome/frontend/library-surface-actions.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryOrder,moveLibraryIdentity,insertLibraryIdentity,libraryThumbnails,LIBRARY_THUMBNAILS,libraryCategoryRows,libraryItemCommand,libraryTrashed} from '../../custom_components/vestahome/frontend/library-panel.js';
import {recordSelection} from '../../custom_components/vestahome/frontend/record-navigation.js';
import {navigationRoot} from './library-test-dom.mjs';
import {LibraryCategoryRail} from '../../custom_components/vestahome/frontend/library-category-rail.js';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

test('A held preview from the prior product cannot block or replace the current preview',async()=>{
  const owner=new LibraryBoardPresentation().previews;
  const flagship=owner.forSurface(()=>true),note=owner.forSurface(()=>true),painted=[];
  let release;
  const previous=flagship.select({current:()=>true,
    read:()=>new Promise(resolve=>{release=resolve;}),
    publish:frame=>painted.push(frame),failed:error=>{throw error;}});
  await Promise.resolve();
  await note.select({current:()=>true,read:()=>Promise.resolve('Note'),
    publish:frame=>painted.push(frame),failed:error=>{throw error;}});
  flagship.retire();
  release('Flagship');
  await previous;
  assert.deepEqual(painted,['Note']);
});

test('The Library original-review control keeps one handler across product switches',async()=>{
  const controls=new Map(),calls=[];
  const surface={querySelector(selector){
    if(!controls.has(selector))controls.set(selector,{});
    return controls.get(selector);
  }};
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{
    library:surface,
    client:{unresolved:false},
    ownedUi:{reviewCurrent:host=>calls.push(host===surface?'flagship':'incorrect surface')},
    boardPresentation:{client:{unresolved:true},acknowledgeOriginal:()=>calls.push('acknowledge')},
  });
  installLibrarySurfaceActions(surface,action=>panel.runSurfaceAction(action));
  const button=surface.querySelector('[data-owned-acknowledge]'),handler=button.onclick;
  await button.onclick();
  panel.noteLibraryOpener={};panel.boardNavigation=panel.boardPresentation;
  await button.onclick();
  panel.client.unresolved=true;panel.client.pending={reviewScope:'boards'};
  await button.onclick(); // Neither pending Board can steal the sibling's action.
  panel.boardPresentation.client.unresolved=false;
  panel.client.pending={reviewScope:'boardCategories'};
  await button.onclick(); // A shared category has its own catalog receipt.
  panel.noteLibraryOpener=panel.boardNavigation=null;
  await button.onclick();
  assert.strictEqual(button.onclick,handler);
  assert.deepEqual(calls,['flagship','acknowledge','acknowledge','flagship','flagship']);
});

test('Note Library shows empty compatible tabs and returns to the Flagship read path on close',()=>withRecordDom(async()=>{
  const library=recordNode('dialog'),status=recordNode('p'),trigger=recordNode('button');
  status.setAttribute('role','status');library.append(status);
  const rotation=recordNode('button'),advanced=recordNode('button'),boards=recordNode('button'),empty=recordNode('p'),category=recordNode('select');
  rotation.hidden=false;advanced.hidden=false;
  boards.dataset.view='boards';empty.dataset.empty='';category.dataset.category='';
  library.append(boards,empty,category);
  const calls=[];
  const nodes=new Map([['[data-status]',status],['[data-empty]',empty],['[data-category]',category],['[data-view="boards"]',boards]]);
  library.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const rail=recordNode();
  rail.dataset.categoryRail='';
  library.append(rail);
  const flagshipRailSource={host:rail};
  const categoryRail=new LibraryCategoryRail(flagshipRailSource);
  const boardPresentation=new LibraryBoardPresentation();
  boardPresentation.bindTypedRecords(library,new LibraryClient(new Set(),'Note'),{},'saved',categoryRail);
  boardPresentation.client.statusWhenIdle=async()=>{};
  boardPresentation.client.ownedPolicy=async()=>({collection:'collection',generation:'1',policy_revision:'1'});
  boardPresentation.client.readRequest=async request=>({product:'Note',generation:'1',policy_revision:'1',entries:[],
    counts:{active:'0',deleted:'0'},next_cursor:null});
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{
    library,boardPresentation,categoryRail,flagshipRailSource,rotation:{tab:rotation},advanced:{tab:advanced},workspace:{isConnected:true},
    client:{owned:true,hass:{}},tabNavigation:{sync(){}},
    show(dialog){this.getDialogLifecycle().present(dialog);},run(_dialog,action){return action(()=>{});},
    admitted:async()=>calls.push('admission'),items:async()=>calls.push('items'),selectInitialLibraryItem:async()=>calls.push('selection'),
  });
  panel.workspace.notePlayground={active:true,canBrowse:true,loadCaptured:()=>()=>false};
  await panel.openEditorLibrary(trigger);
  assert.ok(Object.hasOwn(library.dataset,'libraryBoardSource'));
  assert.equal(empty.textContent,'no Note boards in this category');
  const noteCategory=rail.children[0];
  assert.ok(noteCategory);
  assert.equal(panel.getCategoryRail(),boardPresentation.rail);
  categoryRail.clear(flagshipRailSource);
  assert.equal(rail.children[0],noteCategory);
  const retiredClick=noteCategory.children[0].onclick;
  panel.currentPeerBoardCounts=()=>{throw new Error('Flagship counts have no lease on the Note rail');};
  panel.paintPeerBoardCounts();
  assert.equal(rotation.hidden,false);
  assert.equal(advanced.hidden,false);
  await panel.switchLibraryView('saved');
  assert.equal(empty.textContent,'no saved Note boards');
  await panel.switchLibraryView('deleted');
  assert.equal(empty.textContent,'no deleted Note boards');
  assert.deepEqual(calls,[]);
  const retire=boardPresentation.close.bind(boardPresentation);
  let retirements=0, lateClose;
  boardPresentation.close=()=>{retirements++;return retire();};
  library.close=()=>{library.open=false;lateClose=library.onclose;};
  panel.closeNoteLibrary();
  panel.workspace.notePlayground.active=false;
  assert.equal(retirements,1);
  assert.equal(boardPresentation.reviewPage,null);
  assert.equal(trigger.focused,true);
  assert.ok(!Object.hasOwn(library.dataset,'libraryBoardSource'));
  assert.equal(rotation.hidden,false);
  await panel.openLibrary();
  lateClose();
  assert.equal(retirements,1);
  assert.equal(panel.view,'boards');
  const liveNoteRefresh=boardPresentation.refresh;
  boardPresentation.refresh=()=>{throw new Error('A retired Note category handled a click');};
  retiredClick({});
  boardPresentation.refresh=liveNoteRefresh;
  const flagshipCategory=recordNode();
  rail.append(flagshipCategory);
  const flagshipRead=boardPresentation.startPage(current=>current);
  panel.closeNoteLibrary();
  assert.equal(flagshipRead.current(),true,'Note teardown must not clear a later Flagship ticket');
  assert.deepEqual(rail.children,[flagshipCategory]);
  assert.deepEqual(calls,['admission','items','selection']);
  await panel.openLibrary();
  const flagshipSession=panel.librarySession;
  let retiredFlagshipReads=0;
  panel.client.cancelReads=()=>{retiredFlagshipReads++;};
  library.close();
  panel.workspace.notePlayground.active=true;
  await panel.openEditorLibrary(trigger);
  assert.equal(retiredFlagshipReads,1,'The pending Flagship close must retire before Note presents');
  assert.equal(flagshipRead.current(),false);
  assert.ok(panel.librarySession>flagshipSession);
  lateClose();
  assert.ok(library.open);
  assert.ok(Object.hasOwn(library.dataset,'libraryBoardSource'));
  assert.equal(empty.textContent,'no Note boards in this category');
}));

test('Deleted selection follows Ctrl toggle and Shift ranges in visible order, never off-page identities',()=>{
  const entries=['a','b','c','d'].map(id=>({id}));
  assert.deepEqual(recordSelection(entries,['off-page'],'b'),{identities:['b'],anchor:'b'});
  assert.deepEqual(recordSelection(entries,['a','b'],'b',{toggle:true}),{identities:['a'],anchor:'b'});
  assert.deepEqual(recordSelection(entries,['d'],'a',{range:true,anchor:'c'}),{identities:['a','b','c'],anchor:'c'});
  assert.deepEqual(recordSelection(entries,['d'],'a',{range:true,toggle:true,anchor:'b'}),{identities:['a','b','d'],anchor:'b'});
  assert.deepEqual(recordSelection(entries,['d'],'a',{range:true,anchor:'off-page'}),{identities:['a'],anchor:'a'});
  assert.equal(recordSelection(entries,[],'missing'),null);
});

test('Committed bulk recovery is refresh-only after lost-reply reconciliation, never another mutation',async()=>{
  const value=panel(),events=[];value.client.pending.descriptor.command='restore_selected';value.bulkCapture=null;value.library.querySelector=()=>({textContent:''});value.finishBulkRecovery=async(result,_valid,capture)=>events.push([result.affected,capture]);value.purge.open=false;
  await value.confirmRecovered(value.library,{affected:'2',references:[]},()=>{});assert.deepEqual(events,[['2',null]]);
});

test('Drag insertion preserves complete membership, before/after placement and Saved last',()=>{
  const entries=['a','b','c','saved'].map(id=>({id})),before=structuredClone(entries);
  assert.deepEqual(insertLibraryIdentity(entries,'c','a'),['c','a','b','saved']);
  assert.deepEqual(insertLibraryIdentity(entries,'a','c',true),['b','c','a','saved']);
  assert.deepEqual(insertLibraryIdentity(entries,'a','saved',false,'saved'),['b','c','a','saved']);
  assert.equal(insertLibraryIdentity(entries,'a','b'),null);assert.equal(insertLibraryIdentity(entries,'b','b'),null);assert.deepEqual(entries,before);
  for(const args of [['saved','a',false],['a','saved',true]])assert.throws(()=>insertLibraryIdentity(entries,...args,'saved'),{code:'protected_category'});
  assert.throws(()=>insertLibraryIdentity(entries,'missing','a'),{code:'invalid_order'});
  assert.throws(()=>insertLibraryIdentity([{id:'a'},{id:'a'}],'a','a'),{code:'invalid_order'});
});

test('Drop ordering validates the captured generation and both visible revisions before mutation',async()=>{
  for(const mode of ['good','generation','source','target']){
    const value=Object.create(LibraryPanel.prototype),events=[];value.library={querySelector:()=>({textContent:''})};value.savedId='saved';
    value.client={page:async()=>({generation:mode==='generation'?'5':'4',entries:[{id:'a',revision:mode==='source'?'2':'1'},{id:'b',revision:mode==='target'?'2':'1'},{id:'c',revision:'1'}],next_cursor:null})};
    value.run=async(_dialog,operation)=>operation(()=>{});value.mutation=async(command,args)=>events.push({command,args});value.categories=async()=>{};value.items=async()=>{};
    const task=value.applyDrop({kind:'item',id:'a',revision:'1',scope:'category',generation:'4'},{kind:'item',id:'b',revision:'1',after:true});
    if(mode==='good'){await task;assert.deepEqual(events,[{command:'reorder_items',args:{category_id:'category',identities:['b','a','c'],generation:'4'}}]);}else{await assert.rejects(task,{code:mode==='generation'?'stale_generation':'stale_revision'});assert.deepEqual(events,[]);}
  }
});

test('Category rail uses bounded page counts, protected Saved last and unknown off-page selection',()=>{
  const page={entries:[{id:'a',name:'Birthday',active_count:'3',deleted_count:'1'},{id:'saved',name:'Saved',active_count:'2',deleted_count:'0'}],counts:{active:'9007199254740993',deleted:'4',saved_active:'2',saved_deleted:'0'}};
  const before=structuredClone(page),rows=libraryCategoryRows(page,{id:'other',name:'Other'},'saved');
  assert.deepEqual(rows.map(row=>[row.id,row.count]),[['','9007199254740993'],['a','3'],['other',null],['saved','2']]);assert.deepEqual(page,before);
  assert.deepEqual(libraryCategoryRows(page,{id:'a'},'saved',true).map(row=>row.count),['4','1']);
  assert.deepEqual(libraryCategoryRows(page,{id:'saved'},'saved',true).map(row=>row.id),['','a']);
  page.counts.saved_deleted='3';
  assert.deepEqual(libraryCategoryRows(page,{id:'saved'},'saved',true).map(row=>row.id),['','a','saved']);
  const large={...page,entries:Array.from({length:32},(_,index)=>({id:String(index),name:'Category',active_count:'0',deleted_count:'0'}))};
  assert.equal(libraryCategoryRows(large,{id:'extra',name:'Extra'},'saved').length,35);
});

test('A verified move updates a complete filtered or All gallery, while stale proofs fall back',async()=>{
  const source={id:'board',revision:'1',generation:'4',category_id:'from'},target={id:'to'};
  const result={generation:'5',references:[{id:source.id,revision:'2'}],delta:{
    format:1,collection:'collection',policy_revision:'3',base_generation:'4',generation:'5',category_order:null,
    entries:[{id:source.id,revision:'2',category_id:target.id,is_original:false,trashed:false,position:2}],
  }};
  for(const mode of ['verified','all','bad-position','stale']){
    const all=mode==='all'||mode==='bad-position',applies=mode==='verified'||mode==='all';
    const value=panel(),list={scrollLeft:80},category={value:all?'':'from'},empty={},draws=[];
    const moved={id:'board',revision:'1',category_id:'from',is_original:false};
    const other=['one','two'].map(id=>({id,revision:'1',category_id:'to',is_original:false}));
    value.library.querySelector=selector=>({'[data-items]':list,'[data-category]':category,'[data-empty]':empty}[selector]);
    Object.assign(value,{view:'boards',savedId:'to',galleryOffset:0,
      pageScope:{generation:'4',category_id:all?null:'from',trashed:false,authority:{collection:'collection',policy_revision:'3'}},
      categoryPage:{generation:'4',entries:[{id:'from',active_count:'1'},{id:'to',active_count:'2'}],counts:{active:'3',saved_active:'2'}},
      pageEntries:all?[moved,...other]:[moved],
      drawItems:async(_valid,retained)=>draws.push(retained.scrollLeft),drawCategoryRail:()=>{}});
    value.client.ownedPolicy=async()=>({collection:'collection',policy_revision:'3',generation:mode==='stale'?'6':'5'});
    value.client.get=async id=>({...other.find(row=>row.id===id)||{...moved,revision:'2',category_id:'to'},trashed:false});
    value.client.page=async()=>({generation:'5'});
    const receipt=structuredClone(result);
    if(mode==='bad-position')receipt.delta.entries[0].position=3;
    assert.equal(await value.applyBoardMoveDelta(source,target,receipt,()=>{}),applies);
    assert.equal(category.value,all?'':'from');
    assert.deepEqual(draws,applies?[80]:[]);
    assert.equal(value.pageEntries.length,all?3:mode==='verified'?0:1);
    if(mode==='all')assert.deepEqual(value.pageEntries,[...other,{...moved,revision:'2',category_id:'to'}]);
    if(applies){
      assert.equal(value.pageScope.generation,'5');
      assert.deepEqual(value.categoryPage.entries.map(row=>row.active_count),['0','3']);
      assert.equal(value.categoryPage.counts.saved_active,'3');
    }
  }
});

test('Paginated board moves reload the current page and fall back if the new page is stale or empty',async()=>{
  const source={kind:'item',id:'board',revision:'1',generation:'4',category_id:'from'};
  const target={kind:'move',id:'to'};
  const moved={...source,is_original:false,trashed:false};
  const replacement={id:'remaining',revision:'1',category_id:'from',is_original:false,trashed:false};
  const anchor={identity:'boundary',generation:'4',position:'100',collection_id:'collection',scope:['catalog-items','from',false]};
  const next={...anchor,identity:replacement.id,generation:'5',position:'101'};
  const result={status:'committed',generation:'5',references:[{id:'board',revision:'2'}],delta:{
    format:1,collection:'collection',policy_revision:'3',base_generation:'4',generation:'5',category_order:null,
    entries:[{id:'board',revision:'2',category_id:'to',is_original:false,trashed:false,position:2}],
  }};
  for(const mode of ['verified','bundled','first','stale','empty','empty-first','wrong-anchor',
    'duplicate-rows','wrong-category','foreign-boundary','echoed-anchor','superseded-page','changed-offset']){
    const original=mode==='bundled';
    const board=original?{...moved,is_original:true,hidden:false,purged:false}:moved;
    const receipt=structuredClone(result);
    if(original)Object.assign(receipt.delta.entries[0],{is_original:true,hidden:false,purged:false});
    const value=panel(),category={value:'from'},list={scrollLeft:80},events=[],addedPage=['first','empty-first'].includes(mode)?null:anchor;
    const nodes={'[data-category]':category,'[data-items]':list,'[data-empty]':{},'[data-status]':{}};
    value.library.querySelector=selector=>nodes[selector];
    Object.assign(value,{view:'boards',savedId:'to',galleryOffset:0,
      itemPageAnchor:mode==='wrong-anchor'?{...anchor,generation:'3'}:addedPage,itemNext:{},itemBackwards:Boolean(addedPage),
      pageScope:{generation:'4',category_id:'from',trashed:false,authority:{collection:'collection',policy_revision:'3'}},
      categoryPage:{generation:'4',entries:[{id:'from',active_count:'33'},{id:'to',active_count:'1'}],counts:{active:'34',saved_active:'1'}},
      pageEntries:[board],run:async(_dialog,operation)=>operation(()=>{}),
      mutation:async(command,_args,_valid,options)=>{assert.equal(command,original?'move_original':'move');assert.deepEqual(options,{requestDelta:true});return receipt;},
      categories:async()=>events.push('categories'),items:async()=>events.push('full refresh'),
      drawItems:async(_valid,retained)=>events.push(['scroll',retained.scrollLeft]),drawCategoryRail:()=>{}});
    Object.assign(value.client,{owned:true,catalog:true,
      ownedPolicy:async()=>{
        if(mode==='superseded-page')value.pageEntries=[{...replacement,id:'newer-page'}];
        return {collection:'collection',policy_revision:'3',generation:'5'};
      },
      get:async id=>id==='board'?board:replacement,
      boardDetails:async rows=>rows.map(row=>row.id==='board'?board:replacement),
      page:async(_op,options)=>{
        events.push(options);
        if(mode==='changed-offset')value.galleryOffset=12;
        const entries={
          empty:[], 'empty-first':[], 'duplicate-rows':[replacement,replacement],
          'wrong-category':[{...replacement,category_id:'to'}], 'echoed-anchor':[{...replacement,id:anchor.identity}],
        }[mode]??[replacement];
        return {generation:mode==='stale'?'6':'5',entries,previous_cursor:null,
          next_cursor:mode==='foreign-boundary'?{...next,collection_id:'other'}:next};
      }});
    await value.applyDrop(source,target);
    assert.equal(category.value,'from');
    assert.equal(value.railFocus,'from');
    if(!['wrong-anchor','superseded-page'].includes(mode)){
      assert.deepEqual(events[0],{limit:32,cursor:addedPage?{...anchor,generation:'5'}:null,category_id:'from',trashed:false,
        ...(addedPage?{backwards:true}:{})});
    }
    if(mode==='verified'||mode==='bundled'||mode==='first'){
      assert.equal(events.filter(event=>event?.limit===32).length,1);
      assert.deepEqual(events.at(-1),['scroll',80]);
      assert.ok(!events.includes('categories'));
      assert.deepEqual(value.pageEntries,[replacement]);
      assert.equal(value.itemNext,next);
      assert.equal(value.itemPageAnchor?.generation,addedPage?'5':undefined);
      assert.deepEqual(value.categoryPage.entries.map(row=>row.active_count),['32','2']);
      assert.equal(value.categoryPage.counts.saved_active,'2');
    }else{
      assert.deepEqual(events.slice(-2),['categories','full refresh']);
      assert.equal(value.categoryPage.generation,'4');
      assert.equal(events.some(event=>Array.isArray(event)&&event[0]==='scroll'),false);
    }
  }
});

test('A verified purge delta cannot replace a newer Deleted projection after its policy read',async()=>{
  const value=panel(),deleted={id:'board',revision:'2',category_id:'from',is_original:false},projection=[deleted];
  const scope={generation:'4',category_id:null,authority:{collection:'collection',policy_revision:'3'}};
  const categories={generation:'4',entries:[{id:'from',deleted_count:'1'}],counts:{deleted:'1',saved_deleted:'0'}};
  Object.assign(value,{view:'deleted',pageScope:scope,categoryPage:categories,deletedOriginalSnapshot:{generation:'4'},pageEntries:projection});
  value.client.pending={descriptor:{command:'purge_selected'},policy:{collection:'collection',policy_revision:'3'}};
  const newer=[{...deleted,id:'other'}];
  value.client.ownedPolicy=async()=>{
    value.pageEntries=newer;
    return {collection:'collection',policy_revision:'3',generation:'5'};
  };
  const delta={format:1,collection:'collection',policy_revision:'3',base_generation:'4',generation:'5',
    category_order:null,entries:[],removed:[[deleted.id,deleted.revision]]};
  assert.equal(await value.applyBoardPurgeDelta({generation:'4',entries:[deleted]},{generation:'5',delta},()=>{}),false);
  assert.equal(value.pageEntries,newer);assert.equal(value.pageScope,scope);assert.equal(value.categoryPage,categories);
});

function panel() {
  const value=Object.create(LibraryPanel.prototype);
  Object.assign(value,{workspace:{isConnected:true},library:{open:true},save:{open:false},edit:{},purge:{},undo:[],librarySession:1,undoOwner:1,client:{pending:{reserved:{nonce:'first'},descriptor:{command:'delete'}}}});
  return value;
}

test('Item refresh never admits rail counts or destructive targets from a different generation',async()=>{
  for(const mode of ['same','refresh','stale','detached']){
    const value=Object.create(LibraryPanel.prototype),events=[],nodes=new Map(),itemPage={generation:'4',entries:[{id:'item',category_id:'category'}],next_cursor:null};
    value.workspace={isConnected:true};
    value.library=navigationRoot({querySelector(selector){if(!nodes.has(selector))nodes.set(selector,{style:{},value:'category',replaceChildren(){},textContent:''});return nodes.get(selector);},querySelectorAll(){return [];}});
    value.view='saved';value.categoryPage={generation:mode==='same'?'4':'3'};value.selected={id:'old'};
    value.drawCategoryRail=ready=>events.push(['rail',Boolean(ready)]);value.clearSelection=()=>{value.selected=null;};value.drawItems=async()=>events.push(['draw']);
    value.client={page:async()=>itemPage};value.readCatalogCategories=async()=>{
      events.push(['categories']);return {generation:mode==='stale'?'5':'4'};
    };
    value.installCategoryPage=(_dialog,page)=>{value.categoryPage=page;};
    const valid=()=>{if(mode==='detached')throw new Error('detached');};
    if(mode==='stale'||mode==='detached'){
      await assert.rejects(value.items(null,valid),mode==='stale'?{code:'stale_page'}:/detached/);
      assert.deepEqual(value.pageEntries,[]);assert.equal(value.selected,null);assert.equal(value.pageScope,null);assert.equal(value.railReady,false);assert.deepEqual(events,mode==='stale'?[['categories'],['rail',false]]:[['rail',false]]);
    }else{
      await value.items(null,valid);
      assert.equal(value.pageScope.generation,'4');
      assert.deepEqual(events,mode==='refresh'?[['categories'],['rail',true],['draw']]:[['rail',true],['draw']]);
    }
  }
});

function stagedBoardWindow(value,generation){
  value.library.querySelectorAll=()=>[];
  const categories={generation,entries:[]};
  value.installCategoryPage=(_dialog,page)=>{value.categoryPage=page;};
  return {page:{generation,entries:[],next_cursor:null},categories,scope:{},entries:[],offset:0};
}

test('A committed bulk deletion retries only a transient display read, then preserves the verified outcome on failure',async()=>{
  for(const mode of ['stale_page','library_busy','persistent','authority']){
    const value=panel(),nodes=new Map(),invalidations=[],readPolicies=[];
    value.library=navigationRoot({querySelector(selector){
      if(!nodes.has(selector))nodes.set(selector,{classList:{contains:()=>false},contains:()=>false,replaceChildren(){},textContent:''});
      return nodes.get(selector);
    }});
    value.view='saved';
    const authority={collection:'collection',policy_revision:'3'};
    value.pageScope={generation:'4',authority};
    value.client={owned:true,ownedPolicy:async()=>({...authority,policy_revision:mode==='authority'?'8':'3',generation:'5'})};
    value.drawCategoryRail=value.clearSelection=value.cancelLibraryHover=value.clearInlineLibraryPreview=value.closeInlineCategory=()=>{};
    value.invalidateOwnedLibrary=message=>invalidations.push(message);
    value.readCatalogBoardWindow=async(_cursor,valid,_offset,{retainedBoards})=>{
      valid();readPolicies.push(retainedBoards.renderAuthority);
      value.pageScope=null;
      if(mode==='persistent'||readPolicies.length===1)throw {code:mode==='persistent'?'stale_page':mode};
      return stagedBoardWindow(value,'5');
    };
    value.publishBoardWindow=async valid=>valid();
    const message='64 of 129 selected boards were moved to Deleted.';
    const result=value.items(null,()=>{},0,{reason:'mutation-fallback',committedDelete:message});
    if(mode==='persistent'||mode==='authority'){
      await assert.rejects(result,{code:mode==='persistent'?'stale_page':'connected_unauthorized'});
      assert.deepEqual(invalidations,[message]);
      assert.equal(value.library.querySelector('[data-empty]').textContent,'');
      assert.equal(readPolicies.length,mode==='persistent'?2:0);
    }else{
      await result;
      assert.equal(readPolicies.length,2);
      assert.deepEqual(value.pageScope.authority,authority);
      assert.deepEqual(invalidations,[]);
    }
  }
});

test('A Saved page superseded by peer writes retries the first page under the same authority',async()=>{
  for(const mode of ['settled','persisting','revoked']){
    const value=panel(),nodes=new Map(),reads=[],failures=[];
    const authority={collection:'collection',policy_revision:'3'};
    value.library=navigationRoot({querySelector(selector){
      if(!nodes.has(selector))nodes.set(selector,{classList:{contains:()=>false},contains:()=>false,replaceChildren(){},textContent:''});
      return nodes.get(selector);
    }});
    value.view='saved';value.pageScope={generation:'4',authority};
    value.client={owned:true,ownedPolicy:async()=>({...authority,policy_revision:reads.length&&mode==='revoked'?'8':'3',
      generation:reads.length?'5':'4'})};
    value.drawCategoryRail=value.clearSelection=value.cancelLibraryHover=value.clearInlineLibraryPreview=value.closeInlineCategory=()=>{};
    value.invalidateOwnedLibrary=message=>failures.push(message);
    const backoff=[];
    value.waitForLibraryPageRetry=async attempt=>backoff.push(attempt);
    value.publishBoardWindow=async valid=>valid();
    value.readCatalogBoardWindow=async(cursor,valid,_offset,{retainedBoards})=>{
      valid();reads.push(cursor);value.pageScope=null;
      if(reads.length<4||mode==='persisting')throw {code:'stale_page'};
      return stagedBoardWindow(value,retainedBoards.renderAuthority.generation);
    };
    const cursor={generation:'4'},read=value.items(cursor,()=>{},0,{reason:'page',expectedGeneration:'4'});
    if(mode==='settled'){
      await read;assert.equal(value.pageScope.generation,'5');assert.deepEqual(value.pageScope.authority,authority);
      assert.deepEqual(failures,[]);
    }else{
      await assert.rejects(read,{code:mode==='revoked'?'connected_unauthorized':'stale_page'});
      assert.equal(failures.length,mode==='revoked'?1:0);
      if(mode==='persisting')assert.match(nodes.get('[data-error]').textContent,/This Library view could not be refreshed/);
    }
    assert.deepEqual(reads,[cursor,...Array(mode==='revoked'?0:mode==='persisting'?14:3).fill(null)]);
    assert.equal(backoff.length,mode==='revoked'?0:mode==='persisting'?13:2);
  }
});

test('Board and Rotation tab reads restart a stale page under the same authority',async()=>{
  for(const view of ['boards','saved','deleted']){
    for(const rotations of [false,true])for(const revoked of [false,true]){
      const value=panel(),nodes=new Map(),reads=[],invalidations=[];
      value.library=navigationRoot({querySelector(selector){
        if(!nodes.has(selector))nodes.set(selector,{classList:{contains:()=>false},contains:()=>false,replaceChildren(){},textContent:''});
        return nodes.get(selector);
      }});
      value.view=view;
      const authority={collection:'collection',policy_revision:'3'};
      const prepared=rotations?null:{policy:{...authority,generation:'4'},quietBoards:true};
      const replacement=prepared&&!revoked?{policy:{...authority,generation:'5'},quietBoards:true}:null;
      value.pageScope={generation:'4',authority};
      value.client={owned:true,ownedPolicy:async()=>({...authority,policy_revision:revoked&&reads.length?'5':'3',generation:reads.length?'5':'4'})};
      if(replacement)value.prepareBoardObservationPage=async scope=>{
        assert.deepEqual(scope.authority,authority);
        return replacement;
      };
      if(rotations&&view==='boards')value.rotation={active:true,refreshRotations:async(_valid,policy)=>policy.generation};
      if(rotations&&view!=='boards')value.recordRotations={section:'rotations',active:()=>true,begin(){},prepare:async()=>null};
      value.drawCategoryRail=value.clearSelection=value.cancelLibraryHover=value.clearInlineLibraryPreview=value.closeInlineCategory=()=>{};
      value.invalidateOwnedLibrary=message=>invalidations.push(message);
      value.publishBoardWindow=async valid=>valid();
      value.readCatalogBoardWindow=async(cursor,valid,_offset,options)=>{
        valid();reads.push([cursor,options.prepared]);
        if(reads.length===1)throw {code:'stale_page'};
        return stagedBoardWindow(value,'5');
      };
      const read=value.items(null,()=>{},0,{reason:'navigation',prepared});
      if(revoked){
        await assert.rejects(read,{code:'connected_unauthorized'});
        assert.equal(invalidations.length,1);
        assert.deepEqual(reads,[[null,prepared]]);
      }else{
        await read;
        assert.deepEqual(reads,[[null,prepared],[null,replacement]]);
        assert.deepEqual(value.pageScope,{generation:'5',authority});
        assert.deepEqual(invalidations,[]);
      }
    }
  }
});

test('Owned visible thumbnails use one batch, validate revisions and retain session cancellation',async()=>{
  const entries=[{id:'user',revision:'2'},{id:'original',revision:'1',is_original:true}],scope={category_id:'category',trashed:false,generation:'4'};
  for(const mode of ['good','identity','revision','category','lifecycle','original','denied','detach']){
    let reads=0;
    const client={owned:true,async boardDetails(rows,generation){reads++;assert.deepEqual(rows,entries);assert.equal(generation,'4');if(mode==='denied')throw {code:'unauthorized'};return rows.map((row,index)=>({...row,id:mode==='identity'&&index===0?'other':row.id,revision:mode==='revision'?'9':row.revision,is_original:mode==='original'?true:row.is_original,category_id:mode==='category'?'other':'category',trashed:mode==='lifecycle',hidden:mode==='lifecycle',purged:false}));}};
    const pending=libraryThumbnails(client,entries,scope,()=>{if(mode==='detach')throw new Error('detached');});
    if(mode==='good')assert.equal((await pending).length,2);
    else await assert.rejects(pending,mode==='detach'?/detached/:{code:mode==='denied'?'unauthorized':'stale_revision'});
    assert.equal(reads,1);
  }
  assert.deepEqual(await libraryThumbnails({owned:true},[],scope,()=>{}),[]);
});

test('Legacy visible thumbnails read at most four payloads sequentially and fence generation before returning',async()=>{
  const entries=Array.from({length:LIBRARY_THUMBNAILS},(_,index)=>({id:String(index),revision:'2'})),scope={category_id:'category',trashed:false,generation:'9007199254740993'},events=[];
  let busy=false;
  const client={async get(id){assert.equal(busy,false);busy=true;events.push(id);await Promise.resolve();busy=false;return {id,revision:'2',category_id:'category',trashed:false,message:{synthetic:true}};},async page(operation,options){assert.equal(busy,false);assert.equal(operation,'page_items');assert.deepEqual(options,{category_id:'category',trashed:false,limit:1});events.push('fence');return {generation:scope.generation};}};
  const items=await libraryThumbnails(client,entries,scope,()=>events.push('valid'));
  assert.equal(items.length,4);assert.deepEqual(events,['0','valid','1','valid','2','valid','3','valid','fence','valid']);
  await assert.rejects(libraryThumbnails(client,[...entries,entries[0]],scope,()=>{}),{code:'invalid_library_request'});
  assert.deepEqual(await libraryThumbnails({},[],null,()=>{}),[]);
});

test('Thumbnail mismatches, changed generations, failed reads and detached sessions expose no partial batch',async()=>{
  const entries=[{id:'first',revision:'1'},{id:'second',revision:'1'}],scope={category_id:'category',trashed:false,generation:'4'};
  for(const mode of ['identity','revision','category','lifecycle','generation','failure','detach']){
    let reads=0,fences=0;const client={async get(id){reads++;if(mode==='failure')throw new Error('synthetic read failure');return {id:mode==='identity'?'different':id,revision:mode==='revision'?'2':'1',category_id:mode==='category'?'other':'category',trashed:mode==='lifecycle'};},async page(){fences++;return {generation:'5'};}};
    await assert.rejects(libraryThumbnails(client,entries,scope,()=>{if(mode==='detach')throw new Error('detached');}),mode==='failure'?/synthetic read failure/:mode==='detach'?/detached/:{code:mode==='generation'?'stale_page':'stale_revision'});
    assert.equal(reads,mode==='generation'?2:1);assert.equal(fences,mode==='generation'?1:0);
  }
});

test('Permanent Library retains only five undo references and deduplicates receipt replay',()=>{
  const value=panel();
  for(let index=0;index<6;index++){value.client.pending.reserved.nonce=String(index);value.recordResult('delete',{references:[{id:String(index),revision:'2'}]});}
  assert.deepEqual(value.undo.map(entry=>entry.id),['1','2','3','4','5']);
  value.recordResult('delete',{references:[{id:'5',revision:'2'}]});
  assert.equal(value.undo.length,5);
  assert.deepEqual(Object.keys(value.undo[0]),['id','revision']);
});

test('Ordering gathers metadata pages with one generation, scope and hard request budget',async()=>{
  let calls=0,validations=0;const cursor={opaque:'cursor'};
  const client={page:async(operation,options)=>{assert.equal(operation,'page_items');assert.equal(options.category_id,'category');assert.equal(options.trashed,false);assert.equal(options.limit,64);calls++;assert.equal(options.cursor,calls===1?null:cursor);return {generation:'9007199254740993',entries:[{id:String(calls),revision:'2'}],next_cursor:calls===1?cursor:null};}};
  const snapshot=await libraryOrder(client,'page_items',{category_id:'category',trashed:false},()=>validations++);
  assert.equal(snapshot.generation,'9007199254740993');assert.equal(validations,2);assert.deepEqual(snapshot.entries.map(entry=>entry.id),['1','2']);
});

test('Ordering rejects stale, repeated, interrupted or oversized metadata without returning a partial order',async()=>{
  for(const mode of ['stale','repeat','oversize','empty']){
    let calls=0,total=0;
    const client={page:async()=>{calls++;const size=mode==='oversize'?64:mode==='empty'?0:1;return {generation:mode==='stale'?String(calls):'1',entries:Array.from({length:size},()=>({id:mode==='repeat'?'same':String(total++),revision:'1'})),next_cursor:{page:calls}};}};
    await assert.rejects(libraryOrder(client,'page_categories',{},()=>{}),{code:mode==='stale'?'stale_page':mode==='repeat'?'invalid_order':'operation_too_large'});
    assert.ok(calls<=79);
  }
  await assert.rejects(libraryOrder({page:async()=>({generation:'1',entries:[],next_cursor:null})},'page_categories',{},()=>{throw new Error('detached');}),/detached/);
});

test('Ordering admits exactly 5000 identities and preserves Saved last without mutating metadata',async()=>{
  let offset=0;const snapshot=await libraryOrder({page:async()=>{const count=Math.min(64,5000-offset),entries=Array.from({length:count},()=>({id:String(offset++),revision:'1'}));return {generation:'9',entries,next_cursor:offset===5000?null:{position:offset}};}},'page_categories',{},()=>{});
  assert.equal(snapshot.entries.length,5000);
  const entries=[{id:'a'},{id:'b'},{id:'saved'}];assert.deepEqual(moveLibraryIdentity(entries,'b',-1,'saved'),['b','a','saved']);
  assert.deepEqual(entries.map(entry=>entry.id),['a','b','saved']);
  for(const [id,direction] of [['a',-1],['b',1],['saved',-1]])assert.equal(moveLibraryIdentity(entries,id,direction,'saved'),null);
  assert.throws(()=>moveLibraryIdentity(entries,'missing',1,'saved'),{code:'stale_generation'});
  assert.throws(()=>moveLibraryIdentity(entries,'a',0,'saved'),{code:'invalid_order'});
});

test('Reconciled category mutations refresh categories and close nested confirmation exactly once',async()=>{
  for(const command of ['rename_category','delete_category']){
    const value=panel(),events=[],status={textContent:''};const dialog={querySelector:()=>status,close:()=>events.push('close')};
    value.categoryEdit=command==='rename_category'?dialog:{};value.categoryDelete=command==='delete_category'?dialog:{};
    value.client.pending.descriptor.command=command;value.refreshCategory=async valid=>{valid();events.push('refresh');};
    await value.confirmRecovered(dialog,{references:[]},()=>events.push('valid'));
    assert.deepEqual(events,['valid','refresh','close']);assert.equal(value.undo.length,0);
  }
});

test('Category rename retains name-field focus after async admission; removal stays Cancel-first',async()=>{
  for(const rename of [true,false]){
    const value=panel(),focused=[],dialog={open:true,querySelector:selector=>({textContent:'',focus:()=>focused.push(selector)})};
    value.workspace={isConnected:true};value.buttons=()=>{};value.epoch=1;value.working=false;value.library.querySelector=()=>({textContent:''});value.library.querySelectorAll=()=>[];
    if(rename)value.categoryEdit=dialog;else value.categoryDelete=dialog;
    await value.run(value.library,async()=>{value.focusAfter=dialog;});
    assert.deepEqual(focused,[rename?'[data-library-name]':'[data-close]']);
  }
});

test('Nested review focus supersedes a validation field in its parent dialog',async()=>{
  const value=panel(),focused=[],dialog={open:true,contains:()=>false,querySelector:()=>({focus:()=>focused.push('cancel')})};
  value.workspace={isConnected:true};value.buttons=()=>{};value.epoch=1;value.working=false;value.library.querySelector=()=>({textContent:''});value.library.querySelectorAll=()=>[];
  await value.run(value.library,async()=>{value.focusAfter=dialog;value.focusAfterElement={isConnected:true,disabled:false,focus:()=>focused.push('parent-name')};});
  assert.deepEqual(focused,['cancel']);
});

test('Reconciled deletion cannot recreate an undo stack from a closed or previous Library session',()=>{
  const value=panel();value.library.open=false;
  value.recordResult('delete',{references:[{id:'old',revision:'2'}]});assert.equal(value.undo.length,0);
  value.client.pending.reserved.nonce='second';value.library.open=true;value.librarySession=2;
  value.recordResult('delete',{references:[{id:'old',revision:'2'}]});assert.equal(value.undo.length,0);
  value.client.pending.reserved.nonce='third';value.undoOwner=2;
  value.recordResult('delete',{references:[{id:'current',revision:'2'}]});assert.equal(value.undo[0].id,'current');
});

test('Reconciled nested edit or purge refreshes the parent before closing, without another mutation',async()=>{
  for(const command of ['rename','move','purge']){
    const value=panel(),events=[],status={textContent:''};
    const dialog={open:true,querySelector:()=>status,close(){events.push('close');this.open=false;}};
    if(command==='purge')value.purge=dialog;else value.edit=dialog;
    value.client.pending.descriptor.command=command;
    value.items=async(cursor,valid)=>{assert.equal(cursor,null);valid();events.push('refresh');};
    const receipt={status:'committed',references:[]};
    const invalid=Object.assign(new Error('retired'),{code:'owned_cancelled'});
    await assert.rejects(value.confirmRecovered(dialog,receipt,()=>{throw invalid;}),{code:'owned_cancelled'});
    assert.deepEqual(events,[]);
    assert.ok(dialog.open);
    await value.confirmRecovered(dialog,receipt,()=>{assert.ok(dialog.open);});
    assert.deepEqual(events,['refresh','close']);
    assert.equal(status.textContent,'');
    assert.equal(value.undo.length,0);
  }
});

test('Original lifecycle routing never submits an immutable identity as a user mutation',()=>{
  const item={id:'original',revision:'9007199254740993',is_original:true};
  for(const [command,expected] of [['delete','hide_original'],['restore','restore_original'],['purge','purge_original'],['move','move_original'],['new-category','move_graphic_to_new_category']])assert.deepEqual(libraryItemCommand(command,item,'9007199254740994'),{command:expected,args:{identity:item.id,revision:item.revision,generation:'9007199254740994'}});
  assert.throws(()=>libraryItemCommand('rename',item,'1'),{code:'invalid_library_request'});
  assert.deepEqual(libraryItemCommand('move',{id:'user',revision:'2'},'3'),{command:'move',args:{identity:'user',revision:'2'}});
  assert.equal(libraryTrashed({...item,hidden:false,purged:false}),false);assert.equal(libraryTrashed({...item,hidden:true,purged:false}),true);
});

test('Mixed carousel reads typed originals and users without a collection payload cache',async()=>{
  const entries=[{id:'original',revision:'2',is_original:true},{id:'user',revision:'3',is_original:false}],calls=[];
  const client={get:async(id,op)=>{calls.push([id,op]);return {id,revision:id==='original'?'2':'3',is_original:id==='original',hidden:false,purged:false,trashed:false,category_id:'category'};},page:async()=>({generation:'4'})};
  const items=await libraryThumbnails(client,entries,{category_id:'category',trashed:false,generation:'4'},()=>{});assert.equal(items.length,2);assert.deepEqual(calls,[['original','get_original'],['user','get']]);
  client.get=async()=>({id:'original',revision:'2',is_original:false,trashed:false,category_id:'category'});await assert.rejects(libraryThumbnails(client,entries,{category_id:'category',trashed:false,generation:'4'},()=>{}),{code:'stale_revision'});
});

test('Dragging an original to a category uses the captured generation and original move owner',async()=>{
  const value=Object.create(LibraryPanel.prototype),events=[];value.library={querySelector:()=>({textContent:''})};
  value.client={get:async(id,op)=>{assert.equal(op,'get_original');return {id,revision:'2',is_original:true,hidden:false,purged:false,category_id:'old'};}};
  value.run=async(_dialog,op)=>op(()=>{});value.mutation=async(command,args)=>events.push({command,args});value.categories=value.items=async()=>{};
  await value.applyDrop({kind:'item',id:'original',is_original:true,revision:'2',generation:'8',category_id:'old'},{kind:'move',id:'new'});
  assert.deepEqual(events,[{command:'move_original',args:{identity:'original',revision:'2',generation:'8',category_id:'new'}}]);
});

function queuedBoardPanel(entries){
  const value=panel(),calls=[],node={value:'old'},generation='10';
  Object.assign(value,{
    library:{open:true,querySelector:()=>node,querySelectorAll:()=>[]},
    workspace:{isConnected:true},view:'boards',railReady:true,savedId:'saved',pageEntries:entries,
    pageScope:{category_id:'old',trashed:false,generation,authority:{collection:'collection',policy_revision:'4'}},
    categoryPage:{entries:[{id:'new',revision:'3'}]},
    client:{owned:true,get:async(id,op)=>{
      calls.push(['detail',id,op]);
      return {...entries.find(row=>row.id===id),hidden:false,purged:false,trashed:false};
    }},
    buttons:()=>{},
    run:async(_dialog,operation)=>{await operation(()=>{});return true;},
    applyBoardMoveDelta:async()=>true,applyBoardLifecycleDelta:async()=>true,
    categories:async()=>{},items:async()=>{},
  });
  return {value,calls};
}

test('Five waiting board moves and deletes use verified metadata and send a fresh fence for each write',async()=>{
  const entries=Array.from({length:6},(_,i)=>({id:'board'+i,revision:'2',category_id:'old',is_original:false}));
  const {value,calls}=queuedBoardPanel(entries);
  let release;
  const held=new Promise(resolve=>release=resolve);
  value.mutation=async(command,args,_valid,options)=>{
    calls.push([command,args,options]);
    if(args.identity==='board0')await held;
    return {status:'committed'};
  };
  const advance=async()=>{value.pageScope={...value.pageScope,generation:String(Number(value.pageScope.generation)+1)};return true;};
  value.applyBoardMoveDelta=value.applyBoardLifecycleDelta=advance;
  entries.forEach((row,index)=>assert.equal(value.enqueueBoardMutation(row.id,index%2?'delete':'move',{kind:'move',id:'new'}),true));
  assert.equal(value.carouselMutations.pending.length,5);
  release();await value.carouselMutations.task;
  assert.deepEqual(calls,entries.map(({id,revision},index)=>[
    index%2?'delete':'move',{identity:id,revision,...(index%2?{}:{category_id:'new'})},
    {requestDelta:true,expectedGeneration:String(10+index),expectedCollection:'collection',expectedPolicyRevision:'4'},
  ]));
});

test('Queued board actions stop when policy, permission or the waiting board revision changes',async()=>{
  for(const change of ['policy','permission','revision']){
    const entries=['first','next'].map(id=>({id,revision:'2',category_id:'old',is_original:false}));
    const {value,calls}=queuedBoardPanel(entries);
    let release;
    const held=new Promise(resolve=>release=resolve);
    value.mutation=async(command,args)=>{calls.push([command,args.identity]);await held;return {status:'committed'};};
    assert.equal(value.enqueueBoardMutation('first','delete'),true);
    assert.equal(value.enqueueBoardMutation('next','delete'),true);
    if(change==='policy')value.pageScope.authority={...value.pageScope.authority,policy_revision:'5'};
    else value.pageEntries=[entries[0],{...entries[1],...(change==='permission'?{can_delete:false}:{revision:'3'})}];
    release();await value.carouselMutations.task;
    assert.deepEqual(calls,[['delete','first']],change);
  }
});

test('Queued bundled board deletes still read original detail and use the separate hide command',async()=>{
  const {value,calls}=queuedBoardPanel([{id:'original',revision:'2',category_id:'old',is_original:true}]);
  value.mutation=async(command,args)=>calls.push([command,args]);
  assert.equal(value.enqueueBoardMutation('original','delete'),true);
  await value.carouselMutations.task;
  assert.deepEqual(calls,[['detail','original','get_original'],['hide_original',{identity:'original',revision:'2',generation:'10'}]]);
});

test('Restoring a bundled original with an active replacement requires review, not mutation',async()=>{
  const value=panel(),calls=[];value.selected={id:'original',is_original:true};value.pageScope={generation:'9'};value.client.originalReview=async()=>({generation:'9',target_id:'replacement'});value.showItemConfirmation=command=>calls.push(command);value.run=async(_dialog,operation)=>operation(()=>{});value.mutation=()=>assert.fail('No mutation before confirmation');
  await value.changeItem('restore');assert.deepEqual(calls,['restore']);
});

test('Shared restore checks admitted original detail without demanding overwrite rights for an unlinked original',async()=>{
  for(const mode of ['unlinked','linked','retired-link','stale']){
    const value=panel(),entry={id:'original',is_original:true,revision:'2'},reads=[];value.client.owned=true;
    value.client.get=async(id,op)=>{reads.push([id,op]);if(id==='replacement')return {id,trashed:mode==='retired-link'};return {...entry,revision:mode==='stale'?'3':'2',replacement_id:['linked','retired-link'].includes(mode)?'replacement':null};};
    value.client.originalReview=async()=>{assert.equal(mode,'linked');reads.push('review');return {generation:'9',overlay_revision:'2',target_id:'replacement'};};
    if(mode==='stale')await assert.rejects(value.hasRestoreConflict([entry],'9',()=>{}),{code:'stale_generation'});
    else assert.equal(await value.hasRestoreConflict([entry],'9',()=>{}),mode==='linked');
    assert.deepEqual(reads,mode==='linked'?[['original','get_original'],['replacement',undefined],'review']:mode==='retired-link'?[['original','get_original'],['replacement',undefined]]:[['original','get_original']]);
  }
});

test('Five deletion undos retain typed original references, not board payloads, and deduplicate replay',()=>{
  const value=panel();value.recordResult('hide_original',{references:[{id:'original',revision:'2'}]});value.recordResult('hide_original',{references:[{id:'original',revision:'2'}]});
  assert.deepEqual(value.undo,[{id:'original',revision:'2',is_original:true}]);
});

test('Undo reveals the restored card window before assigning native focus without another mutation',async()=>{
  const value=panel(),gallery={},restored={dataset:{item:'restored'}},nodes={textContent:''},mutations=[];let reads=0,draws=0;
  value.view='boards';value.galleryOffset=0;value.pageEntries=Array.from({length:5},(_,index)=>({id:index===4?'restored':String(index)}));value.undo=[{id:'restored',revision:'2'}];
  value.library.querySelector=selector=>selector==='[data-items]'?gallery:nodes;value.library.querySelectorAll=()=>draws?[restored]:[];
  value.run=async(_dialog,action)=>action(()=>{});value.client.get=async()=>({id:'restored',revision:'2',trashed:reads++===0,is_original:false});value.mutation=async(command,args)=>mutations.push([command,args]);value.categories=value.items=async()=>{};
  value.drawItems=async valid=>{valid();draws++;assert.equal(value.galleryOffset,4);};
  await value.undoDelete();assert.equal(draws,1);assert.equal(value.focusAfterElement,restored);assert.equal(mutations.length,1);assert.equal(value.undo.length,0);
});

test('Original undo revalidates visibility, revision and link before attempting any restoration',async()=>{
  for(const mode of ['good','replaced','stale']){
    const value=panel(),events=[],nodes={textContent:''};value.library.querySelector=()=>nodes;value.library.querySelectorAll=()=>[];value.undo=[{id:'original',revision:'2',is_original:true}];
    value.run=async(_dialog,op)=>op(()=>{});let reads=0;value.client.get=async(_id,op)=>{assert.equal(op,'get_original');reads++;return {id:'original',name:'Candle',revision:mode==='stale'?'3':'2',is_original:true,hidden:reads===1,purged:false,replacement_id:mode==='replaced'?'user':null};};value.client.page=async()=>({generation:'9'});value.mutation=async(command,args)=>events.push({command,args});value.categories=value.items=async()=>{};
    if(mode==='good'){await value.undoDelete();assert.deepEqual(events,[{command:'restore_original',args:{identity:'original',revision:'2',generation:'9'}}]);assert.equal(value.undo.length,0);}else{await assert.rejects(value.undoDelete(),{code:mode==='stale'?'stale_revision':'stale_catalog_review'});assert.deepEqual(events,[]);assert.equal(value.undo.length,1);}
  }
});

test('Reconciled catalog replacement closes Save without creating or replaying a new mutation',async()=>{
  const value=panel(),events=[];value.save.open=true;value.client.pending.descriptor.command='replace_original';value.saved=()=>events.push('saved');const dialog={querySelector:()=>({textContent:''})};
  await value.confirmRecovered(dialog,{references:[{id:'replacement',revision:'1'}]},()=>{});assert.deepEqual(events,['saved']);assert.equal(value.undo.length,0);
});

test('Saving a bundled name reviews the actual existing payload before any create or replacement',async()=>{
  const value=panel(),events=[],nodes=new Map();value.save={querySelector(selector){if(!nodes.has(selector))nodes.set(selector,{value:selector==='[data-library-name]'?' Candle ':'Saved'});return nodes.get(selector);}};
  value.overwrite={querySelector(selector){if(!nodes.has('overwrite'+selector))nodes.set('overwrite'+selector,{textContent:'',focus:()=>events.push('cancel-focus')});return nodes.get('overwrite'+selector);}};
  const review={original_id:'original',generation:'9',target_id:'replacement',message:{synthetic:'existing replacement'}};value.capture={message:{synthetic:'draft'}};value.names={normalize:value=>value.trim()};
  value.run=async(_dialog,op)=>op(()=>{});value.checkCapture=()=>{};value.client.catalog=true;value.client.originalReview=async(name,byName)=>{assert.equal(name,'Candle');assert.equal(byName,true);return review;};value.client.find=()=>assert.fail('Reserved name must not use user collision path');value.mutation=()=>assert.fail('Review is not consent');value.board=(_element,message)=>events.push(message);value.show=dialog=>assert.equal(dialog,value.overwrite);
  await value.saveDraft();
  assert.deepEqual(value.target,{review,capture:value.capture});assert.deepEqual(events,[review.message,'cancel-focus']);assert.match(nodes.get('overwritep').textContent,/previous saved replacement/);
});

test('Moving an original to a new category submits one generation-fenced atomic command',async()=>{
  const value=panel(),events=[],select={options:[],insertBefore(option){this.options.push(option);},value:''};value.library.querySelector=()=>select;value.savedId='saved';
  const input={value:'  sAvEd  '},error={textContent:''};input.setAttribute=(name,value)=>input[name]=value;input.removeAttribute=name=>delete input[name];
  value.editTarget={id:'original',revision:'2',is_original:true};value.editGeneration='7';value.editMode='new-category';value.edit={dataset:{},querySelector:selector=>selector==='[data-error]'?error:input,close:()=>events.push('close')};value.names={normalize:value=>value,key:value=>value.trim().toUpperCase()};value.run=async(_dialog,op)=>op(()=>{});
  value.client.owned=true;value.editAuthority={collection:'collection',policy_revision:'1'};value.pageScope={generation:'7',authority:{...value.editAuthority}};
  value.mutation=async(command,args,_valid,options)=>{assert.equal(options.expectedGeneration,'7');assert.equal(options.expectedCollection,'collection');assert.equal(options.expectedPolicyRevision,'1');options.checkCurrent();events.push({command,args});return {references:[{id:'category',revision:'1'},{id:'original',revision:'3'}]};};value.categories=value.items=async()=>{};value.client.get=async()=>({id:'category',name:'Events'});
  const prior=globalThis.Option;globalThis.Option=class{constructor(text,value){this.text=text;this.value=value;}};
  try {
    assert.equal(value.refreshCategoryNameFeedback(value.edit,input,select),true);
    assert.equal(error.textContent,'Category already exists');
    await value.submitEdit();
    assert.deepEqual(events,[]);
    input.value='Events';
    assert.equal(value.refreshCategoryNameFeedback(value.edit,input,select),false);
    assert.equal(error.textContent,'');
    value.pageScope.authority.policy_revision='2';
    await assert.rejects(value.submitEdit(),{code:'connected_unauthorized'});
    assert.deepEqual(events,[]);
    value.pageScope.authority.policy_revision='1';
    await value.submitEdit();
  }finally{if(prior===undefined)delete globalThis.Option;else globalThis.Option=prior;}
  assert.deepEqual(events,[{command:'move_graphic_to_new_category',args:{identity:'original',revision:'2',generation:'7',name:'Events'}},'close']);assert.equal(select.value,'category');
});
