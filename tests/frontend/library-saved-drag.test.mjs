import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {recordTabLoadFixture} from './record-tab-load-fixture.mjs';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {rotationCategoryOrder} from '../../custom_components/vestahome/frontend/rotation-category-order.js';
import {rotationCategoryCreation} from '../../custom_components/vestahome/frontend/rotation-category-creation.js';
import {LibraryCategoryRail} from '../../custom_components/vestahome/frontend/library-category-rail.js';
import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryNames} from '../../custom_components/vestahome/frontend/library-names.js';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {readRotationPreviewPage} from '../../custom_components/vestahome/frontend/rotation-preview-reader.js';

// Mirror of VestaHome spec/test-vectors/saved-move-73-v1.json.
const sharedMoveText=readFileSync(new URL('./fixtures/saved-move-73-v1.json',import.meta.url),'utf8');
assert.equal(createHash('sha256').update(sharedMoveText.replaceAll('\r\n','\n')).digest('hex'),'35b783bddba7a54b0f965238cd32d9d3d20a347e765e510dd2eb6466fa6b7bf9');
const sharedMoveCorpus=JSON.parse(sharedMoveText);

function applySharedMoveCorpus(f,kind){
  const boards=kind==='boards';
  assert.equal(f.state.entries.length,sharedMoveCorpus.rows.length);
  for(const [index,row] of f.state.entries.entries()){
    const shared=sharedMoveCorpus.rows[index];
    row.id=boards?shared.boardId:shared.rotationId;
    row.name=boards?shared.boardName:shared.rotationName;
    row.revision=String(sharedMoveCorpus.revision);
    row.created_utc=sharedMoveCorpus.createdUtc;
    const template=row.definition;
    row.definition={...template,frequency_minutes:sharedMoveCorpus.frequencyMinutes,
      duration_minutes:sharedMoveCorpus.durationMinutes,
      entries:sharedMoveCorpus.occurrenceIds.map((id,index)=>({...template.entries[index],id,
        board:sharedMoveCorpus.rows[index].boardId}))};
  }
}

async function fixture(document,kind='rotations',count=3,sourceCategory=null,product=null){
  const f=await recordTabLoadFixture(document,{saved:true,count,product});
  if(count===sharedMoveCorpus.rows.length)applySharedMoveCorpus(f,kind);
  if(sourceCategory)for(const entry of f.state.entries)entry.category_id=f[sourceCategory];
  await f.admit();
  await f.view.selectSection(kind);
  // Refresh projections are separate read boundaries. The actual guarded client,
  // writer, receipts, metadata reads and operation/session owner remain in use.
  f.owner.categories=async()=>{};
  f.drag=f.view.savedDrag;
  f.owner.pageScope.category_id=null;
  if(kind==='boards'){
    adoptBoardCounts(f,f.owner.pageScope.generation);
    f.owner.pageEntries=f.state.entries.map(({definition,...row})=>({...row,is_original:false}));
    f.owner.savedSelection=new Set();
    f.client.get=async identity=>{const category=f.state.categories.find(value=>value.id===identity);if(category)return category;const row=f.state.entries.find(value=>value.id===identity);return {...row,is_original:false};};
    for(const entry of f.owner.pageEntries){const row=recordNode();row.dataset.savedRow=entry.id;f.owner.library.append(row);}
  }
  f.entries=kind==='boards'?f.owner.pageEntries:f.view.filtered();
  f.owner.names={normalize:name=>name.trim()};
  f.owner.rotation.owner=f.owner;
  f.select=entries=>{if(kind==='boards')f.owner.savedSelection=new Set(entries.map(row=>row.id));else f.view.selection=new Set(entries.map(row=>row.id));};
  return f;
}

// Preserve the actual Board renderers and gesture owner. Seed the already
// admitted bounded window, as if the user had selected all three pages.
async function openSavedBoards(f){
  const {owner,client,view,boardRail,state}=f;
  const host=owner.library;
  for(const key of ['empty','detail','ownedAcknowledge','reconcile','retryLibrary','load','deleteSelected',
    'restoreSelected','purgeSelected','carouselPosition']){
    const control=recordNode('button');control.dataset[key]='';host.append(control);
  }
  const outcome=recordNode();outcome.className='outcome';host.append(outcome);
  for(const fake of host.querySelectorAll('[data-saved-row]'))fake.remove();
  owner.savedId=f.root;
  const rows=f.entries.map(row=>({...row,captured_utc:row.created_utc,category_name:state.categories.find(cat=>cat.id===row.category_id).name,
    ownership:{private:true,owner_group:null,creator_computer:null,lineage:row.id}}));
  if(client.product==='Note'){
    const panel=owner.getBoardPresentation();
    const rail=new LibraryCategoryRail({host:boardRail});
    owner.client=new LibraryClient(new Set());
    owner.boardNavigation=panel;owner.noteLibraryOpener=host;
    panel.bindTypedRecords(host,client,{},owner.savedId,rail,owner.names);
    panel.savedDrag=view.savedDrag;
    rail.activate(panel.railSource);
    const {authority,generation}=owner.pageScope;
    Object.assign(panel,{view:'saved',category:'',completePage:true,categoryProjection:owner.categoryPage,
      reviewPage:{generation,collection:authority.collection,revision:authority.policy_revision,connection:client.generation},
      pageGeneration:generation,draft:()=>owner.editorDraft,selected:new Set()});
    panel.renderCategories(panel.categoryProjection);
    panel.publishBoardRows(null,rows,{sameView:false});
    owner.pageScope=owner.categoryPage=null;
    owner.pageEntries=[];
  }else{
    owner.pageEntries=rows;
    owner.pageScope.users_only=true;
    owner.pageScope.recent=true;
    owner.pageScope.trashed=false;
    await owner.renderItems(()=>{});
  }
  f.entries=view.boards.pageEntries;
  assert.equal(f.entries.length,state.entries.length);
  assert.equal(host.querySelectorAll('[data-saved-row]').length,state.entries.length);
  assert.equal(view.boards,client.product==='Note'?owner.boardPresentation:owner);
  for(const row of f.entries)view.boards.savedSelection.add(row.id);
}

function adoptBoardCounts(f,generation){
  f.owner.categoryUsersOnly=true;
  f.owner.categoryPage={generation,counts:{active:String(f.state.entries.length),saved_active:'0'},
    entries:f.state.categories.map(row=>({...row,active_count:String(f.state.entries.filter(entry=>entry.category_id===row.id).length)}))};
}

for(const kind of ['boards','rotations'])for(const stale of [false,true])test(`Saved ${kind}: 73-row preflight ${stale?'rejects a stale last row':'uses bounded reads'}`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind,73);f.select(f.entries);
  const source=f.drag.capture(kind,f.entries[0]);
  if(stale)f.state.entries.at(-1).revision='3';
  const result=await f.drag.drop(source,{id:f.empty});
  const reads=f.state.requests.filter(row=>row.op===(kind==='boards'?'get_boards':'rotation_metadata_batch'));
  assert.deepEqual(reads.map(row=>row.identities.length),kind==='boards'?[16,16,16,16,9]:[20,20,20,13]);
  assert.ok(reads.every(row=>row.generation===source.scope.generation));
  if(kind==='boards')assert.ok(reads.every(row=>row.metadata_only===true&&!Object.hasOwn(row,'frame_format')));
  assert.equal(f.state.executions,stale?0:73);
  assert.equal(Boolean(result),!stale);
}));

// Dispatch at the same delegated DOM boundary as the native pointer gesture.
function dragEvents(f){
  const data=new Map(),transfer={get types(){return [...data.keys()];},clearData(){data.clear();},setData(type,value){data.set(type,value);}};
  return {transfer,fire(type,target,options={}){
    const {dataTransfer=transfer,relatedTarget=null}=options;
    const event={target,relatedTarget,dataTransfer,clientY:10,defaultPrevented:false,stopped:false,
      preventDefault(){this.defaultPrevented=true;},stopImmediatePropagation(){this.stopped=true;}};
    const result=f.owner.library.listeners.get(type)(event);
    return {event,result};
  }};
}

for(const kind of ['boards','rotations'])for(const create of [false,true])test(`Saved ${kind}: delegated drag dispatches ${create?'drop-to-add':'a category move'}`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind),entry=f.entries[0];
  const row=kind==='boards'?f.owner.library.querySelector(`[data-saved-row="${entry.id}"]`):f.view.rows.get(entry.id).row;
  const target=create?(kind==='boards'?f.view.boardAdd:f.view.rotationAdd):
    (kind==='boards'?recordNode('button'):f.view.categories.querySelector(`[data-deleted-rotation-category="${f.empty}"]`));
  const label=recordNode('span');
  if(create){
    rotationCategoryCreation(f.owner.rotation).name=async()=> 'New event destination';
  }else if(kind==='boards'){
    target.dataset.categoryId=f.empty;target.append(recordNode('span'),recordNode('span'));
    f.view.boardRail.append(target);
  }
  target.append(label);
  if(!create){target.children[0].textContent='Empty';target.children[1].textContent='0';}
  const child=recordNode('span');row.append(child);
  const events=dragEvents(f);
  const started=events.fire('dragstart',child).event;
  assert.equal(started.defaultPrevented,false);assert.equal(started.stopped,true);
  assert.equal(f.drag.source.kind,kind);assert.equal(events.transfer.effectAllowed,'move');
  assert.equal(events.fire('dragover',label).event.defaultPrevented,true);
  assert.equal(target.dataset.dropPosition,'move');
  const drop=events.fire('drop',label);
  assert.equal(drop.event.defaultPrevented,true);assert.equal(drop.event.stopped,true);
  assert.equal(await drop.result,true);
  assert.equal(f.drag.source,null);assert.equal(target.dataset.dropPosition,undefined);
  assert.equal(f.state.executions,create?2:1);
  const destination=create?f.state.categories.find(category=>category.name==='New event destination').id:f.empty;
  assert.equal(f.state.entries.find(item=>item.id===entry.id).category_id,destination);
  if(!create)assert.equal(target.children[1].textContent,'1');
}));

test('Saved drag retires a replaced gesture even when its new source is ineligible',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards'),events=dragEvents(f);
  const [first,second]=f.entries;
  const row=entry=>f.owner.library.querySelector(`[data-saved-row="${entry.id}"]`);
  events.fire('dragstart',row(first));assert.equal(f.drag.source.entries[0].id,first.id);
  second.can_move=false;
  assert.equal(events.fire('dragstart',row(second)).event.defaultPrevented,true);
  assert.equal(f.drag.source,null);
  assert.equal(events.fire('drop',f.view.boardAdd).event.defaultPrevented,false);
  assert.equal(f.state.executions,0);
}));

test('Saved drag clears its target on exit inside the Library and ignores missing transfer data',()=>withRecordDom(async document=>{
  const f=await fixture(document),events=dragEvents(f),target=f.view.rotationAdd;
  events.fire('dragstart',f.view.rows.get(f.entries[0].id).row);
  events.fire('dragover',target);assert.equal(target.dataset.dropPosition,'move');
  events.fire('dragleave',target,{relatedTarget:f.view.rotationPanel});
  assert.equal(target.dataset.dropPosition,undefined);assert.ok(f.drag.source);
  assert.equal(events.fire('dragover',target,{dataTransfer:null}).event.defaultPrevented,false);
  assert.equal(target.dataset.dropPosition,undefined);
  events.fire('dragend',target);assert.equal(f.drag.source,null);
  assert.equal(f.state.executions,0);
}));

for(const kind of ['boards','rotations'])for(const count of [1,3])test(`Saved ${kind}: ${count}-item drag uses verified moves and preserves content`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind),entries=f.entries.slice(0,count);f.select(entries);
  f.state.moveDelta=true;
  const before=f.state.entries.map(row=>structuredClone(row.definition)),source=f.drag.capture(kind,entries[0]);assert.equal(source.entries.length,count);
  const destination=kind==='boards'?recordNode('button'):f.view.categories.querySelector(`[data-deleted-rotation-category="${f.empty}"]`);
  if(kind==='boards'){
    destination.dataset.categoryId=f.empty;destination.append(recordNode('span'),recordNode('span'));
    destination.children[1].textContent='0';f.view.boardRail.append(destination);
  }
  const counter=destination.children[1];
  const seen=[];
  f.state.hook=request=>{if(request.op==='direct')seen.push(Number(counter.textContent));};
  const policyBefore=f.state.requests.filter(row=>row.op==='policy').length;
  const result=await f.drag.drop(source,{id:f.empty});assert.equal(result,true);assert.equal(f.state.executions,count);
  for(const entry of entries)assert.equal(f.state.entries.find(row=>row.id===entry.id).category_id,f.empty);
  assert.deepEqual(f.state.entries.map(row=>row.definition),before);
  assert.equal(f.client.unresolved,false);assert.equal(f.q('[data-error]').textContent,'');
  assert.equal(f.state.requests.filter(row=>row.op==='policy').length-policyBefore,count+2);
  assert.deepEqual(seen,Array.from({length:count},(_,index)=>index));
  assert.equal(counter.textContent,String(count));
  const sent=f.state.requests.filter(row=>['prepare','execute','direct'].includes(row.op));
  assert.equal(sent.length,count);
  assert.equal(new Set(sent.map(row=>row.nonce)).size,count);
  assert.ok(sent.every(row=>row.op==='direct'&&row.nonce&&row.policy_revision===source.scope.policyRevision));
  assert.ok(sent.every(row=>row.command===(kind==='boards'?'move':'rotation_move')));
}));

function addLibraryTabs(f){
  const tabs=recordNode(),boards=recordNode('button'),saved=recordNode('button'),deleted=recordNode('button'),category=recordNode('select');
  tabs.className='library-tabs';boards.dataset.view='boards';saved.dataset.view='saved';deleted.dataset.view='deleted';category.dataset.category='';
  tabs.append(boards,saved,deleted);f.owner.library.append(tabs,category);
  f.owner.rotation.close=()=>{};
}

function addRecoveryControls(f){
  const outcome=recordNode('div'),retry=recordNode('button');
  outcome.className='outcome';retry.dataset.retryLibrary='';outcome.append(retry);f.owner.library.append(outcome);
  return ()=>{f.owner.syncRecoveryControls(f.owner.library);return !outcome.hidden;};
}

function arrow(target,key,shiftKey=false){
  return {target,key,shiftKey,preventDefault(){this.defaultPrevented=true;},stopPropagation(){}};
}

for(const view of ['saved','deleted'])for(const section of ['boards','rotations'])test(
  `Saved bulk move allows ${view} ${section} category navigation`,()=>withRecordDom(async document=>{
    const f=await fixture(document,'boards');addLibraryTabs(f);f.select(f.entries);
    const picker=f.owner.library.querySelector('[data-category]');
    picker.append(new Option('All categories',''),new Option('Family',f.folder));
    const empty=recordNode('p');empty.dataset.empty='';f.owner.library.append(empty);
    const list=f.owner.library.querySelector('[data-items]');
    const available={...f.entries[0],id:'000004c4-1111-4111-8111-111111111111',category_id:f.folder};
    const availableRow=recordNode('button');availableRow.dataset.item=available.id;
    list.append(availableRow);f.owner.pageEntries=[...f.entries,available];
    f.owner.railReady=true;
    const boardCategory=recordNode('button');boardCategory.dataset.categoryId=f.folder;
    boardCategory.append(recordNode('span'),recordNode('span'));
    boardCategory.onclick=event=>f.owner.selectCategoryRow({id:f.folder},boardCategory,event);
    f.view.boardRail.append(boardCategory);
    if(view==='deleted')f.state.entries.push({...f.state.entries[0],id:'000004c3-1111-4111-8111-111111111111',
      trashed:true,deleted_utc:'2026-11-04T12:00:00Z',category_id:f.folder});
    f.owner.items=async(_cursor,valid)=>{
      const policy=await f.client.ownedPolicy(false,valid);
      f.owner.pageScope={generation:policy.generation,category_id:picker.value||null,authority:{collection:policy.collection,policy_revision:policy.policy_revision}};
      if(f.view.section==='rotations')f.view.commit(await f.view.prepare(policy,valid),valid);
      f.view.sync();
    };
    f.state.hook=async request=>{
      if(request.op!=='direct')return;
      const step=f.state.executions;
      if(step)await f.owner.savedMoveBrowsing.navigationTask;
      if(step===0&&view==='deleted')f.owner.switchLibraryView('deleted');
      if(step===1&&section==='rotations'){
        assert.equal(f.view.rotationHeader.disabled,false);
        f.view.rotationHeader.click();
      }
      if(step!==2)return;
      assert.equal(f.owner.view,view);
      assert.equal(f.view.section,section);
      const category=section==='boards'?boardCategory:f.view.categories.querySelector(`[data-deleted-rotation-category="${f.folder}"]`);
      assert.equal(category.disabled,false);
      category.click();
      if(section==='boards'){
        assert.equal(boardCategory.getAttribute('aria-pressed'),'true');
        assert.equal(availableRow.hasAttribute('data-move-filtered'),false);
        assert.equal(list.inert,true);
      }
    };
    assert.equal(await f.drag.drop(f.drag.capture('boards',f.entries[0]),{id:f.empty}),true);
    assert.equal(f.state.executions,3);
    assert.equal(section==='boards'?picker.value:f.view.category,f.folder);
    assert.equal(f.owner.savedMoveBrowsing,null);
    if(section==='boards')assert.equal(list.inert,false);
  }));

for(const kind of ['boards','rotations'])test(`Saved ${kind}: counts keep advancing after a category switch`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind);addLibraryTabs(f);f.select(f.entries);
  const picker=f.owner.library.querySelector('[data-category]');
  picker.append(new Option('All categories',''),new Option('Family',f.folder));
  const empty=recordNode('p');empty.dataset.empty='';f.owner.library.append(empty);
  f.owner.railReady=true;
  const boardButtons=new Map();
  for(const id of [f.folder,f.empty]){
    const button=recordNode('button');button.dataset.categoryId=id;
    button.append(recordNode('span'),recordNode('span'));
    button.onclick=event=>f.owner.selectCategoryRow({id},button,event);
    f.view.boardRail.append(button);boardButtons.set(id,button);
  }
  const paintBoards=()=>{
    for(const [id,button] of boardButtons)
      button.children[1].textContent=String(f.state.entries.filter(row=>row.category_id===id).length);
  };
  const category=id=>kind==='boards'?boardButtons.get(id):f.view.categories.querySelector(`[data-deleted-rotation-category="${id}"]`);
  paintBoards();
  f.owner.items=async(_cursor,check)=>{
    const policy=await f.client.ownedPolicy(false,check);
    if(policy.generation!==String(f.state.generation))throw libraryError('stale_page');
    f.owner.pageScope={generation:policy.generation,category_id:picker.value||null,
      authority:{collection:policy.collection,policy_revision:policy.policy_revision}};
    if(kind==='rotations')f.view.commit(await f.view.prepare(policy,check),check);
    else {adoptBoardCounts(f,policy.generation);paintBoards();}
  };
  const interim=[];
  f.state.hook=request=>{
    if(request.op!=='direct')return;
    interim.push(Number(category(f.empty).children[1].textContent));
    if(f.state.executions===0)category(f.folder).click();
  };
  assert.equal(await f.drag.drop(f.drag.capture(kind,f.entries[0]),{id:f.empty}),true);
  assert.deepEqual(interim,[0,1,2]);
  assert.equal(category(f.empty).children[1].textContent,'3');
}));

for(const kind of ['boards','rotations'])test(`Saved ${kind}: a destination shows the first verified row before the next receipt`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind);addLibraryTabs(f);f.select(f.entries);f.state.moveDelta=true;
  const {owner,view}=f;
  const picker=owner.library.querySelector('[data-category]');
  picker.append(new Option('All categories',''),new Option('Destination',f.empty));
  const empty=recordNode('p');empty.dataset.empty='';owner.library.append(empty);
  owner.railReady=true;
  const category=recordNode('button');category.dataset.categoryId=f.empty;
  category.append(recordNode('span'),recordNode('span'));view.boardRail.append(category);
  owner.renderItems=async check=>check();owner.syncSavedRowActions=()=>{};
  owner.items=async(_cursor,check)=>{
    const policy=await f.client.ownedPolicy(false,check);
    owner.pageScope={generation:policy.generation,category_id:picker.value||null,
      authority:{collection:policy.collection,policy_revision:policy.policy_revision}};
    if(kind==='rotations')view.commit(await view.prepare(policy,check),check);
    else owner.pageEntries=f.state.entries.filter(row=>row.category_id===f.empty).map(row=>({...row}));
  };
  const projected=[];
  f.state.hook=async request=>{
    if(request.op!=='direct')return;
    if(f.state.executions===0){
      if(kind==='boards')owner.selectCategoryRow({id:f.empty},category);
      else view.selectCategory(f.empty);
      return;
    }
    await owner.savedMoveBrowsing.navigationTask;
    projected.push(kind==='boards'?owner.pageEntries.length:view.visibleEntries().length);
  };
  assert.equal(await f.drag.drop(f.drag.capture(kind,f.entries[0]),{id:f.empty}),true);
  assert.deepEqual(projected,[1,2]);
}));

test('A stale navigation read defers presentation and leaves all captured moves admitted',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards');addLibraryTabs(f);f.select(f.entries);
  const recovered=[];
  f.owner.items=async(_cursor,valid)=>{valid();recovered.push(f.state.executions);};
  f.state.hook=request=>{
    if(request.op!=='direct'||f.state.executions!==0)return;
    f.owner.queueSavedMoveTab(recordNode('button'),async check=>{check();throw libraryError('stale_page');});
  };
  assert.equal(await f.drag.drop(f.drag.capture('boards',f.entries[0]),{id:f.empty}),true);
  assert.equal(f.state.executions,f.entries.length);
  assert.deepEqual(recovered,[f.entries.length]);
  assert.equal(f.client.unresolved,false);
}));

for(const [kind,product] of [['boards',null],['boards','Note'],['rotations',null],['rotations','Note']])
for(const [source,destination] of [['folder','empty'],['empty','folder']])
for(const held of [false,true])
test(`73 Saved ${product??'Flagship'} ${kind} writes from ${source} settle ${held?'with a held preview':'with deltas'}`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind,73,source,product);addLibraryTabs(f);
  if(kind==='boards')await openSavedBoards(f);else f.select(f.entries);
  const draft=structuredClone(f.owner.editorDraft);
  f.state.moveDelta=!held;
  const entered=Promise.withResolvers(),release=Promise.withResolvers(),completed=Promise.withResolvers();
  const timing=[];
  const counts=[];
  // Attribute only synchronous work in each call. Nested spans overlap.
  const stages={};
  function observe(host,method){
    const original=host[method];
    assert.equal(typeof original,'function');
    const stage=stages[method]={calls:0,ms:0};
    host[method]=function(...args){
      const start=performance.now();
      try{return original.apply(this,args);}
      finally{stage.calls++;stage.ms+=performance.now()-start;}
    };
  }
  if(kind==='rotations'){
    for(const name of ['render','renderCategories','sync','settleSavedMoveSourceRotation','projectSettledSavedRotation','applyCommittedMetadata'])observe(f.view,name);
  }else{
    observe(f.view.boards,'publishSavedMoveWindow');
    observe(f.view.boards,'refillBoardWindow');
  }
  const generation=String(f.state.generation);
  const publish=f.owner.publishSavedMoveCounts;
  let started;
  let previewTask,acceptedPreview=false;
  f.owner.publishSavedMoveCounts=function(...args){
    publish.apply(this,args);
    const initial=new Map([[f[source],'73'],[f[destination],'0']]);
    const current=this.savedMoveCategoryCounts(kind,generation,initial);
    counts.push({source:Number(current.get(f[source])),destination:Number(current.get(f[destination])),
      projectedMs:performance.now()-started});
    if(counts.length===f.entries.length)completed.resolve();
  };
  f.owner.workspace.hass={async callWS(frame){if(frame.action==='bulk_timing')timing.push(frame.payload);}};
  f.owner.items=async(_cursor,check)=>{check();};
  if(kind==='boards'){
    observe(f.owner,'items');
    observe(f.owner,'categories');
  }
  const requestStart=f.state.requests.length;
  if(held)f.state.hook=async request=>{
    if(request.op==='rotation_get_batch'){entered.resolve();await release.promise;return;}
    if(request.op!=='direct')return;
    if(f.state.executions===0){
      f.owner.queueSavedMoveTab(recordNode('button'),async check=>{
        const capturedGeneration=String(f.state.generation);
        const request=(op,args)=>f.client.readRequest({version:2,op,collection:f.state.collection,...args},check);
        await readRotationPreviewPage(request,capturedGeneration,f.entries.slice(0,2),check,
          ()=>{acceptedPreview=true;},()=>libraryError('stale_page'));
      });
      previewTask=f.owner.savedMoveBrowsing.navigationTask;
    }
  };
  const captured=f.drag.capture(kind,f.entries[0]);
  started=performance.now();
  const drop=f.drag.drop(captured,{id:f[destination]});
  if(held)try{
    await Promise.race([entered.promise,drop.then(()=>assert.fail('Browse never dispatched'))]);
    await Promise.race([completed.promise,new Promise((_,reject)=>{
      const timer=setTimeout(()=>reject(Error('A preview exchange held up the final verified count')),10000);completed.promise.then(()=>clearTimeout(timer));
    })]);
    if(!product)assert.equal(f.client.busy,true);
    const settlementDeadline=AbortSignal.timeout(1000);
    const whileHeld=await Promise.race([drop,new Promise(resolve=>settlementDeadline.addEventListener('abort',()=>resolve(false),{once:true}))]);
    assert.equal(whileHeld,true,'Write settlement must finish while the obsolete browse exchange is held');
  }finally{release.resolve();}
  assert.equal(await drop,true);
  assert.equal(f.state.executions,f.entries.length);
  assert.equal(f.state.requests.some(row=>['reconcile_direct','reconcile'].includes(row.op)),false);
  assert.equal(f.client.unresolved,false);
  await previewTask;
  assert.equal(acceptedPreview,false);
  assert.ok(f.state.entries.every(entry=>entry.category_id===f[destination]));
  assert.equal(timing.length,1);
  const summary=timing[0];
  assert.equal(summary.v,1);
  assert.equal(summary.side,'writer');
  assert.equal(summary.client,'HA');
  assert.equal(summary.product,product??'Flagship');
  assert.equal(summary.kind,kind);
  assert.equal(summary.outcome,'settled');
  assert.equal(summary.verified,73);
  assert.equal(summary.withDelta,held?0:73);
  for(const [index,count] of counts.entries()){
    assert.equal(count.source,72-index);
    assert.equal(count.destination,index+1);
  }
  assert.equal(counts.length,73);
  if(kind==='boards'){
    const presenter=f.view.boards;
    const requests=f.state.requests.slice(requestStart);
    const metadata=requests.filter(row=>row.op==='get_boards');
    assert.deepEqual(metadata.map(row=>row.identities.length),[16,16,16,16,9]);
    assert.ok(metadata.every(row=>row.metadata_only===true&&row.generation===generation));
    assert.equal(requests.filter(row=>row.op==='direct'&&row.command==='move').length,73);
    assert.equal(requests.some(row=>['categories','items'].includes(row.op)),false);
    assert.equal(stages.items.calls+stages.categories.calls,0);
    assert.equal(stages.publishSavedMoveWindow.calls,73);
    assert.equal(stages.refillBoardWindow.calls,0);
    assert.equal(presenter.pageScope.generation,String(f.state.generation));
    assert.equal(presenter.savedSelection.size,73);
    assert.equal(presenter.categoryPage.entries.find(row=>row.id===f[destination]).active_count,'73');
    assert.equal(presenter.categoryPage.entries.find(row=>row.id===f[source]).active_count,'0');
    assert.equal(presenter.pageEntries.length,73);
    assert.ok(presenter.pageEntries.every(row=>row.category_id===f[destination]&&row.ownership.private));
    assert.deepEqual(f.owner.editorDraft,draft);
  }
  if(kind==='rotations'&&!held){
    assert.equal(stages.render.calls,73,'Each still-visible receipt updates the list once');
    assert.equal(stages.renderCategories.calls,73,'One category rail update per verified receipt');
    assert.equal(f.view.scope.generation,String(summary.verified+Number(generation)));
    assert.equal(f.view.rows.size,73);
    assert.equal(f.view.selection.size,73);
    for(const value of f.view.rows.values()){
      assert.equal(value.entry.category_id,f[destination]);
      assert.notEqual(value.row.inert,true);
      assert.equal(value.row.dataset.savedMovePending,undefined);
    }
  }
  assert.ok(summary.firstReceiptMs<=summary.lastReceiptMs&&summary.lastReceiptMs<=summary.settledMs);
  const countProjectionMs=Math.round(counts.at(-1).projectedMs*10)/10;
  for(const stage of Object.values(stages))stage.ms=Math.round(stage.ms*10)/10;
  console.info('Offline 73-item Saved move',held?'heldPreview':'quiet',source,JSON.stringify({...summary,countProjectionMs}));
  console.info('Offline projection',JSON.stringify({product:summary.product,kind,source,held,stages}));
}));

for(const product of [null,'Note'])for(const mode of ['lost reply','policy change'])
test(`${product??'Flagship'} Saved Board ${mode} stops the suffix across a fresh client`,()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards',3,'folder',product);
  addLibraryTabs(f);
  await openSavedBoards(f);
  const {state,client,drag,entries}=f;
  const draft=structuredClone(f.owner.editorDraft);
  if(mode==='lost reply'){
    state.mode='unknown';state.failAt=2;
  }else{
    f.owner.rotation.invalidate=()=>{};
    state.hook=request=>{if(request.op==='policy'&&state.executions===1)state.revision='5';};
  }
  const source=drag.capture('boards',entries[0]);
  assert.ok(source);
  await drag.drop(source,{id:f.empty});
  const sent=state.requests.filter(request=>request.op==='direct');
  assert.equal(sent.length,mode==='lost reply'?2:1);
  assert.equal(client.unresolved,mode==='lost reply');
  const fresh=new LibraryClient(new Set(['Blank']),product);
  fresh.connect(client.hass);
  await fresh.status();
  await fresh.ownedPolicy();
  assert.equal(fresh.unresolved,mode==='lost reply');
  if(fresh.unresolved){
    const exact=await fresh.reconcile();
    assert.equal(exact.status,'committed');
    assert.deepEqual(exact.references,[{id:entries[1].id,revision:String(Number(entries[1].revision)+1)}]);
  }
  const lookup=state.requests.filter(request=>request.op==='reconcile_direct');
  assert.deepEqual(lookup.map(row=>[row.nonce,row.generation]),sent.slice(1).map(row=>[row.nonce,row.generation]));
  assert.equal(state.requests.filter(request=>request.op==='direct').length,sent.length);
  assert.equal(state.executions,sent.length);
  assert.ok(state.entries.slice(sent.length).every(row=>row.category_id===f.folder));
  assert.deepEqual(f.owner.editorDraft,draft);
}));

for(const product of ['Flagship','Note'])test(product+' Saved Rotation drag keeps the verified preview, selection and draft without reloading',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{saved:true,count:3,product});
  for(const row of f.state.entries)Object.assign(row,{kind:'rotation',private:true,ownership:{
    owner_group:null,creator_computer:null,lineage:row.id,private:true,
  }});
  await f.admit();await f.view.selectSection('rotations');
  const {view,owner,state}=f,entry=view.filtered()[0],preview=view.payloads.get(entry.id);
  const draft=structuredClone(owner.editorDraft);
  assert.ok(preview?.definition);
  view.select(entry);state.moveDelta=true;state.requests.length=0;
  const source=view.savedDrag.capture('rotations',entry);
  assert.equal(await view.savedDrag.drop(source,{id:f.empty}),true);
  assert.equal(owner.refreshes,0);
  assert.equal(state.requests.some(row=>['rotation_items','rotation_get','rotation_get_batch'].includes(row.op)),false);
  assert.equal(view.payloads.get(entry.id)?.definition,preview.definition);
  assert.equal(view.payloads.get(entry.id)?.category_id,f.empty);
  const current=view.rows.get(entry.id);
  assert.equal(current.entry.private,true);
  assert.equal(current.entry.revision,String(Number(entry.revision)+1));
  assert.equal(current.entry.category_id,f.empty);
  assert.deepEqual([...view.selection],[entry.id]);
  assert.deepEqual(owner.editorDraft,draft);
  assert.notEqual(current.row.inert,true);
}));

for(const product of ['Flagship','Note'])test(product+' Saved Rotation missing a middle delta refills the visible catalog once without replay',()=>withRecordDom(async document=>{
  const f=await fixture(document,'rotations',3,'folder',product);
  f.select(f.entries);
  f.state.requests.length=0;
  f.state.hook=request=>{
    if(request.op==='direct')f.state.moveDelta=f.state.executions!==1;
  };
  assert.equal(await f.drag.drop(f.drag.capture('rotations',f.entries[0]),{id:f.empty}),true);
  const requests=op=>f.state.requests.filter(row=>row.op===op);
  assert.equal(requests('direct').length,3);
  assert.equal(requests('reconcile_direct').length,0);
  assert.equal(requests('rotation_items').length,1);
  assert.equal(f.owner.refreshes,0);
  assert.equal(f.view.scope.generation,String(f.state.generation));
  assert.equal(f.view.rows.size,3);
  for(const {entry} of f.view.rows.values())assert.equal(entry.category_id,f.empty);
}));

test('HA opens a cold Note Rotation view during a WPF burst and settles it from one compact delta',()=>withRecordDom(async document=>{
  const f=await recordTabLoadFixture(document,{saved:true,count:73,product:'Note'});
  const {state,view}=f;
  const [first,...rest]=state.entries;
  Object.assign(first,{category_id:f.empty,revision:'3'});state.generation++;
  await f.admit();
  assert.equal(view.catalog,null);
  const held=Promise.withResolvers(),entered=Promise.withResolvers();
  state.hook=request=>{
    if(!request.op.startsWith('rotation_get'))return;
    entered.resolve();return held.promise;
  };
  try{
    await view.selectSection('rotations',{waitForPreview:false});
    await entered.promise;
    assert.equal(view.catalog.entries.filter(row=>row.category_id===f.empty).length,1);
    const base=String(state.generation);
    state.requests.length=0;
    state.moveFloors={notes:String(state.generation+rest.length),note_rotations:base};
    state.peerMoves=rest.map(row=>{
      Object.assign(row,{category_id:f.empty,revision:'3'});state.generation++;
      return {id:row.id,category_id:row.category_id,revision:row.revision};
    });
    assert.equal(await view.refreshVisibleCatalog({moveOnly:true}),true);
    assert.equal(view.catalog.entries.filter(row=>row.category_id===f.empty).length,73);
    assert.equal(view.categories.querySelector(`[data-deleted-rotation-category="${f.empty}"]`).children[1].textContent,'73');
    assert.equal(state.requests.filter(row=>row.op==='library_peer_delta'&&row.product==='Note').length,1);
    assert.ok(state.requests.every(row=>!['rotation_items','rotation_categories','items'].includes(row.op)));
  }finally{held.resolve();await view.windowTask;}
}));

for(const kind of ['boards','rotations'])test(`Saved ${kind}: a held row paint cannot delay 73 verified moves or settlement`,{timeout:10000},()=>withRecordDom(async document=>{
  const f=await fixture(document,kind,73,'folder');
  f.select(f.entries);
  f.owner.items=async(_cursor,check)=>check();
  const entered=Promise.withResolvers(),release=Promise.withResolvers(),painted=Promise.withResolvers();
  let receipts=0;
  const publish=f.owner.publishSavedMoveCounts;
  f.owner.publishSavedMoveCounts=function(...args){publish.apply(this,args);receipts++;};
  f.drag.projectSettledRow=async(_kind,_entry,_destination,_scope,_result,_move,check)=>{
    entered.resolve();
    await release.promise;
    assert.throws(check,{code:'owned_cancelled'});
    painted.resolve();
  };
  const drop=f.drag.drop(f.drag.capture(kind,f.entries[0]),{id:f.empty});
  try{
    await Promise.race([entered.promise,drop.then(()=>assert.fail('Row paint did not start'))]);
    assert.equal(await drop,true);
    assert.equal(receipts,73);
    assert.equal(f.state.executions,73);
    assert.ok(f.state.entries.every(row=>row.category_id===f.empty));
  }finally{release.resolve();}
  await painted.promise;
}));

for(const kind of ['boards','rotations'])test(`Saved ${kind}: the latest destination loads between verified move receipts`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind);addLibraryTabs(f);
  const recoveryVisible=addRecoveryControls(f);
  f.select(f.entries);
  const opened=[];
  f.owner.items=async(_cursor,valid)=>{
    const policy=await f.client.ownedPolicy(false,valid);
    opened.push([f.owner.view,f.state.executions]);f.owner.pageScope={generation:policy.generation};
  };
  f.state.hook=request=>{
    if(request.op!=='direct')return;
    if(f.state.executions!==0){
      assert.equal(f.owner.view,'deleted');
      assert.equal(f.client.pending.phase,'executing');
      assert.equal(recoveryVisible(),false);
      return;
    }
    f.owner.switchLibraryView('boards');
    f.owner.switchLibraryView('deleted');
    assert.equal(f.owner.view,'saved');
  };
  assert.equal(await f.drag.drop(f.drag.capture(kind,f.entries[0]),{id:f.empty}),true);
  assert.ok(opened.length>0&&opened.every(([view])=>view==='deleted'));
  assert.equal(opened.at(-1)[1],f.entries.length);
  assert.equal(f.owner.savedMoveBrowsing,null);
  assert.equal(f.state.executions,f.entries.length);
  assert.equal(recoveryVisible(),false);
}));

test('A newer move-time tab intent paints before a retired read returns',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards');
  const entered=Promise.withResolvers(),release=Promise.withResolvers(),painted=[];
  const button=recordNode('button');
  f.owner.working=true;
  const move=f.owner.beginSavedMoveBrowsing('boards',f.entries,f.empty,()=>{});
  try{
    assert.equal(f.owner.queueSavedMoveTab(button,async current=>{
      entered.resolve();
      await release.promise;
      current();
      painted.push('retired');
    }),true);
    const oldRead=move.navigationTask;
    await entered.promise;
    assert.equal(f.owner.queueSavedMoveTab(button,async current=>{
      current();
      painted.push('latest');
    }),true);
    await move.navigationTask;
    assert.deepEqual(painted,['latest']);
    release.resolve();
    await oldRead;
    assert.deepEqual(painted,['latest']);
    assert.equal(move.navigationDeferred,false);
  }finally{release.resolve();f.owner.retireSavedMoveBrowsing();f.owner.working=false;}
}));

for(const mode of ['restore','purge','cancel','changed','uncertain'])test(`Deleted Board ${mode} waits for the Saved move and keeps the original review`,()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards');addLibraryTabs(f);f.select(f.entries);
  const entry={id:'deleted-board',name:'Deleted board',revision:'1',category_id:f.empty,is_original:false,can_restore:true,can_purge:true};
  const choice=recordNode('button');choice.dataset.item=entry.id;f.owner.library.append(choice);
  const admissions=[];f.owner.dispatchDeletedRow=async(target,command,options)=>admissions.push([target.id,target.revision,command,options.queued,f.state.executions]);
  f.owner.items=async(_cursor,valid)=>{
    const policy=await f.client.ownedPolicy(false,valid);
    f.owner.pageScope={generation:policy.generation,authority:{collection:policy.collection,policy_revision:policy.policy_revision}};
    f.owner.pageEntries=[{...entry,revision:mode==='changed'&&f.state.executions>1?'2':'1'}];
  };
  f.state.hook=async request=>{
    if(request.op!=='direct')return;
    if(f.state.executions===0)f.owner.switchLibraryView('deleted');
    if(f.state.executions===1){
      await f.owner.savedMoveBrowsing.navigationTask;
      assert.equal(f.owner.view,'deleted');assert.equal(f.owner.canQueueSavedMoveRecovery,true);
      const review=['purge','cancel'].includes(mode);
      f.owner.activateDeletedRow(choice,review?'purge':'restore');
      if(review){
        const dialog=f.owner.workspace.shadowRoot.querySelector('dialog');assert.equal(dialog.open,true);
        const [cancel,confirm]=dialog.querySelector('footer').children;
        (mode==='cancel'?cancel:confirm).click();assert.equal(dialog.open,false);
      }
      assert.equal(f.owner.canQueueSavedMoveRecovery,false);assert.deepEqual(admissions,[]);
    }
  };
  if(mode==='uncertain'){f.state.mode='unknown';f.state.failAt=2;}
  await f.drag.drop(f.drag.capture('boards',f.entries[0]),{id:f.empty});
  const expected=['restore','purge','changed'].includes(mode)?[[entry.id,'1',mode==='purge'?'purge':'restore',true,3]]:[];
  assert.deepEqual(admissions,expected);
}));

test('A reviewed Deleted rotation batch completes after leaving Deleted on the same carrier',()=>withRecordDom(async document=>{
  const f=await fixture(document,'rotations');addLibraryTabs(f);f.select(f.entries);
  const target={...f.state.entries[0],id:'000004c1-1111-4111-8111-111111111111',name:'Disposable deleted rotation',trashed:true,deleted_utc:'2026-11-04T12:00:00Z'};
  f.state.entries.push(target);
  const other={...target,id:'000004c2-1111-4111-8111-111111111111',name:'Other deleted rotation'};
  f.state.entries.push(other);
  f.owner.items=async(_cursor,valid)=>{
    const policy=await f.client.ownedPolicy(false,valid);
    f.owner.pageScope={generation:policy.generation,authority:{collection:policy.collection,policy_revision:policy.policy_revision}};
    if(f.owner.view==='deleted'&&f.view.section==='rotations')f.view.commit(await f.view.prepare(policy,valid),valid);
  };
  f.state.hook=async request=>{
    if(request.op!=='direct')return;
    if(f.state.executions===0)f.owner.switchLibraryView('deleted');
    if(f.state.executions===1){await f.owner.savedMoveBrowsing.navigationTask;f.view.selectSection('rotations');}
    if(f.state.executions===2){
      await f.owner.savedMoveBrowsing.navigationTask;
      f.view.rows.get(target.id).purge.click();
      const dialog=f.owner.workspace.shadowRoot.querySelector('dialog');assert.equal(dialog.open,true);
      dialog.querySelector('footer').children[1].click();assert.equal(dialog.open,false);
      const entries=f.view.visibleEntries();
      assert.equal(entries.length,2);
      const key=arrow(f.view.rows.get(entries[0].id).choice,'ArrowDown');
      f.view.key(key);assert.equal(key.defaultPrevented,true);assert.deepEqual([...f.view.selection],[entries[1].id]);
      assert.equal(f.view.rows.get(entries[1].id).choice.disabled,false);
      f.owner.switchLibraryView('saved');
    }
  };
  assert.equal(await f.drag.drop(f.drag.capture('rotations',f.entries[0]),{id:f.empty}),true);
  assert.equal(f.owner.view,'saved');assert.equal(f.state.executions,4);
  assert.deepEqual(f.state.requests.filter(row=>['direct','execute'].includes(row.op)).map(row=>row.command),['rotation_move','rotation_move','rotation_move','rotation_purge_selected']);
  assert.equal(f.state.entries.some(row=>row.id===target.id),false);
}));

test('Opening Saved Rotations hydrates an exact preview before a local Board move settles',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards');
  f.select(f.entries);
  const rotation={...f.state.entries[0],id:'000004c3-1111-4111-8111-111111111111'};
  f.state.entries.push(rotation);
  f.owner.items=async()=>{throw Error('Saved Rotations must not reload the Board page');};
  let during;
  f.state.hook=async request=>{
    if(request.op!=='direct')return;
    if(f.state.executions===0)f.view.selectSection('rotations');
    if(f.state.executions!==1)return;
    await f.owner.savedMoveBrowsing.navigationTask;
    await f.view.windowTask;
    during={section:f.view.section,row:f.view.rows.has(rotation.id),preview:f.view.payloads.has(rotation.id),writeBlocked:f.view.blocked()};
  };
  const completed=await f.drag.drop(f.drag.capture('boards',f.entries[0]),{id:f.empty});
  assert.deepEqual(during,{section:'rotations',row:true,preview:true,writeBlocked:true});
  assert.equal(completed,true);
  assert.equal(f.state.executions,3);
}));

test('Deleted Board multi-select can queue one reviewed batch during a Saved move',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards');addLibraryTabs(f);f.select(f.entries);
  const entries=['one','two'].map(id=>({id,name:id,revision:'1',category_id:f.empty,is_original:false,can_restore:true,can_purge:true}));
  const choices=entries.map(entry=>{const choice=recordNode('button');choice.dataset.item=entry.id;choice.matches=()=>false;return choice;});
  f.q('[data-items]').append(...choices);
  f.owner.items=async(_cursor,valid)=>{
    const policy=await f.client.ownedPolicy(false,valid);
    f.owner.pageScope={generation:policy.generation,authority:{collection:policy.collection,policy_revision:policy.policy_revision}};
    f.owner.pageEntries=entries;
  };
  const captured=[];f.owner.getLibraryRecovery=()=>({executeOwnedBulk(capture,_valid,reviewed){captured.push({capture,reviewed,moveCount:f.state.executions});}});
  f.state.hook=async request=>{
    if(request.op!=='direct')return;
    if(f.state.executions===0)f.owner.switchLibraryView('deleted');
    if(f.state.executions===1){
      await f.owner.savedMoveBrowsing.navigationTask;
      f.owner.selectDeletedItem(entries[0]);
      const key=arrow(choices[0],'ArrowDown',true);f.owner.handleLibraryKey(key);
      assert.equal(key.defaultPrevented,true);assert.equal(choices[1].focused,true);
      f.owner.openBulkPurge();
      const dialog=f.owner.workspace.shadowRoot.querySelector('dialog');
      assert.deepEqual(dialog.querySelector('[data-purge-names]').children.map(row=>row.textContent),['one','two']);
      dialog.querySelector('footer').children[1].click();assert.deepEqual(captured,[]);
    }
  };
  assert.equal(await f.drag.drop(f.drag.capture('boards',f.entries[0]),{id:f.empty}),true);
  assert.equal(captured.length,1);assert.equal(captured[0].reviewed,true);assert.equal(captured[0].moveCount,3);
  assert.equal(captured[0].capture.command,'purge_selected');assert.deepEqual(captured[0].capture.entries,entries);
}));

test('Switching from Saved to Boards keeps the carousel and reads usable during the move',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards',5);addLibraryTabs(f);f.select(f.entries);
  const {owner,state}=f;
  for(const key of ['carousel','carouselPrev','carouselNext','carouselPosition','empty']){
    const control=recordNode('button');control.dataset[key]='';owner.library.append(control);
  }
  owner.selectInitialLibraryItem=async()=>{};
  owner.items=async(_cursor,valid)=>{
    valid();owner.galleryReady=true;owner.galleryOffset=0;owner.pageEntries=f.entries;
  };
  const painted=[];
  owner.drawItems=async valid=>{valid();painted.push(owner.galleryOffset);};
  let browse;
  state.hook=async request=>{
    if(request.op!=='direct')return;
    if(state.executions===0)owner.switchLibraryView('boards');
    if(state.executions===1){
      await owner.savedMoveBrowsing.navigationTask;
      assert.equal(owner.view,'boards');
      assert.equal(owner.boardCategoryNavigationBusy,false);
      owner.syncCarouselButtons();
      assert.equal(f.q('[data-carousel-next]').disabled,false);
      browse=owner.navigateLibraryCarousel(1);
    }
    if(state.executions===2){
      await browse;
      assert.deepEqual(painted,[4]);
      assert.equal(owner.canBrowseBoardGallery,true);
      assert.equal(owner.working,true);
    }
  };
  assert.equal(await f.drag.drop(f.drag.capture('boards',f.entries[0]),{id:f.empty}),true);
  assert.equal(state.executions,5);
  assert.equal(f.client.unresolved,false);
}));

for(const kind of ['boards','rotations'])for(const settled of [true,false])test(`Saved ${kind} move ${settled?'dispatches':'discards'} the newest draft-load request`,()=>withRecordDom(async document=>{
  const {owner}=await fixture(document,kind);
  owner.working=true;
  const move=owner.beginSavedMoveBrowsing(kind,[],'destination'),loads=[];
  assert.equal(owner.queueSavedMoveDraftLoad(()=>loads.push('old')),true);
  assert.equal(owner.queueSavedMoveDraftLoad(()=>loads.push('latest')),true);
  assert.deepEqual(loads,[]);
  owner.working=false;
  await owner.finishSavedMoveBrowsing(move,settled);
  assert.deepEqual(loads,settled?['latest']:[]);
  assert.equal(owner.savedMoveBrowsing,null);
}));

for(const changed of [false,true])test(`Queued Use in Playground ${changed?'rejects a changed':'loads the same'} Board revision`,()=>withRecordDom(async document=>{
  const {owner,entries}=await fixture(document,'boards'),entry=entries[0],button=recordNode('button');
  button.dataset.item=entry.id;owner.library.append(button);
  let loaded=0;
  owner.workspace.edit=()=>{loaded++;};
  owner.library.close=()=>{owner.library.open=false;};
  owner.readLibraryContext=async target=>({...target,message:{}});
  owner.working=true;
  const move=owner.beginSavedMoveBrowsing('rotations',[],'destination');
  assert.equal(owner.canQueueBoardDraftLoad(entry),true);
  await owner.activateSavedRow(button,'load');
  assert.equal(loaded,0);
  if(changed)owner.pageEntries=[{...entry,revision:String(BigInt(entry.revision)+1n)},...entries.slice(1)];
  owner.working=false;
  await owner.finishSavedMoveBrowsing(move,true);
  assert.equal(loaded,changed?0:1);
}));

for(const changed of [false,true])test(`Queued Use in editor ${changed?'rejects a changed':'loads the same'} Rotation revision`,()=>withRecordDom(async document=>{
  const {owner,view}=await fixture(document,'rotations');
  const row=view.rows.values().next().value,entry=row.entry;
  let loaded=0;
  owner.rotation.useSaved=async()=>{loaded++;return true;};
  owner.working=true;
  const move=owner.beginSavedMoveBrowsing('boards',[],'destination');
  assert.equal(view.canQueueDraftLoad(entry),true);
  assert.equal(await view.useSaved(entry),true);
  assert.equal(loaded,0);
  if(changed)row.entry={...entry,revision:String(BigInt(entry.revision)+1n)};
  owner.working=false;
  await owner.finishSavedMoveBrowsing(move,true);
  assert.equal(loaded,changed?0:1);
}));

test('The Boards rail and Saved consume the same receipt-driven count updates',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards');
  const {owner,state,folder,empty}=f;
  const initial=String(state.generation);
  owner.view='boards';owner.categoryUsersOnly=false;
  owner.rotation.active=true;
  owner.rotation.boardsNav={open:true};
  owner.categoryPage={generation:initial,counts:{active:'73',saved_active:'0'},
    entries:[{id:folder,active_count:'73'},{id:empty,active_count:'0'}]};
  const painted=[];
  owner.getCategoryRail=()=>({paintActiveCounts(snapshot){painted.push([snapshot.entries[folder],snapshot.entries[empty]]);}});
  const move=owner.beginSavedMoveBrowsing('boards',[],empty);
  for(let index=0;index<73;index++)
    owner.publishSavedMoveCounts(move,{category_id:folder},empty,String(state.generation+index+1));
  assert.deepEqual(painted,Array.from({length:73},(_,index)=>[String(72-index),String(index+1)]));
  owner.rotation.boardsNav.open=false;
  assert.equal(owner.savedBoardMoveCounts(),null);
  owner.view='saved';owner.categoryUsersOnly=true;
  assert.equal(owner.savedBoardMoveCounts().entries[empty],'73');
  owner.retireSavedMoveBrowsing();
}));

for(const view of ['boards','saved','deleted'])
test(`A cold ${view} Board view observes the catalog while all 73 Rotation moves verify`,{timeout:10000},()=>withRecordDom(async document=>{
  const f=await fixture(document,'rotations',73,'folder');addLibraryTabs(f);f.select(f.entries);
  const {owner,state}=f;
  const source=state.entries[0].definition.entries[0];
  const board={id:source.board,name:'Unaffected board',revision:'1',category_id:f.folder,is_original:false,
    ownership:{owner_group:null,creator_computer:null,lineage:source.board,private:false},
    message:source.message,device_type:'Flagship',captured_utc:'2026-11-03T10:00:00Z',trashed:view==='deleted',
    deleted_utc:view==='deleted'?'2026-11-03T11:00:00Z':null,
    ...(view==='deleted'?{can_delete:false,can_restore:true,can_purge:true}:{})};
  state.observedBoards=[board];
  const seen=[];
  owner.items=async(_cursor,check,_offset,{prepared}={})=>{
    check();
    if(!prepared)return;
    seen.push(state.executions);
    assert.equal(prepared.categories.counts[view==='deleted'?'deleted':'active'],'1');
    assert.equal(prepared.page.entries[0].id,board.id);
    if(view==='boards')assert.equal(prepared.thumbnails,undefined,'The navigation snapshot is metadata-only.');
    owner.pageEntries=prepared.page.entries;
    owner.pageScope={generation:prepared.page.generation,authority:{collection:state.collection,policy_revision:state.revision}};
  };
  state.hook=async request=>{
    if(request.op!=='direct')return;
    if(state.executions===0){
      if(view==='saved')f.view.selectSection('boards');
      else owner.switchLibraryView(view);
    }
    if(state.executions===3){
      await owner.savedMoveBrowsing.navigationTask;
      assert.ok(seen.length,'The Board snapshot should be ready during the Rotation move.');
    }
  };
  assert.equal(await f.drag.drop(f.drag.capture('rotations',f.entries[0]),{id:f.empty}),true);
  assert.ok(seen[0]>0&&seen[0]<73);
  assert.equal(state.executions,73);
  assert.equal(owner.pageEntries[0].id,board.id);
  assert.equal(f.client.unresolved,false);
  assert.equal(f.q('[data-error]').textContent,'');
}));

test('Returning to Saved during a move selects unaffected Boards and skips the captured moving rows',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards');addLibraryTabs(f);f.select(f.entries);
  const others=['left','right'].map(id=>({id,name:id,revision:'1',category_id:f.empty,is_original:false}));
  const rows=[others[0],f.entries[2],others[1]].map(entry=>{
    const choice=recordNode('button');choice.dataset.item=entry.id;choice.matches=()=>false;return choice;
  });
  f.q('[data-items]').append(...rows);
  f.owner.items=async(_cursor,valid)=>{
    const policy=await f.client.ownedPolicy(false,valid);
    f.owner.pageScope={generation:policy.generation,authority:{collection:policy.collection,policy_revision:policy.policy_revision}};
    f.owner.pageEntries=f.owner.view==='saved'?[others[0],f.entries[2],others[1]]:[];
  };
  f.state.hook=async request=>{
    if(request.op!=='direct')return;
    if(f.state.executions===0)f.owner.switchLibraryView('deleted');
    if(f.state.executions===1){await f.owner.savedMoveBrowsing.navigationTask;f.owner.switchLibraryView('saved');}
    if(f.state.executions===2){
      await f.owner.savedMoveBrowsing.navigationTask;
      assert.equal(f.owner.view,'saved');
      await f.owner.selectLibraryItem(others[0],rows[0],{});
      assert.equal(rows[0].focused,true);
      assert.equal(rows[0].getAttribute('aria-pressed'),'true');
      assert.equal(f.owner.selected,null);
      const key=arrow(rows[0],'ArrowDown');f.owner.handleLibraryKey(key);
      assert.equal(key.defaultPrevented,true);assert.equal(rows[2].focused,true);
      assert.deepEqual([...f.owner.savedSelection],[others[1].id]);
      assert.equal(rows[1].focused,undefined);
    }
  };
  assert.equal(await f.drag.drop(f.drag.capture('boards',f.entries[0]),{id:f.empty}),true);
  assert.equal(f.state.executions,3);
}));

test('Saved source Board rows stay visible but inactive until their matching receipts',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards');
  const entries=f.entries.filter(entry=>entry.category_id===f.entries[0].category_id);
  f.owner.pageEntries=entries;f.select(entries);
  f.owner.pageScope.category_id=entries[0].category_id;
  const rows=entries.map(entry=>f.owner.library.querySelector(`[data-saved-row="${entry.id}"]`));
  f.q('[data-items]').append(...rows);
  f.owner.boardListRows=new Map(entries.map((entry,index)=>[entry.id,{row:rows[index]}]));
  f.state.hook=async request=>{
    if(request.op!=='direct')return;
    const settled=f.state.executions;
    assert.equal(f.owner.pageEntries.length,entries.length-settled);
    assert.equal(f.q('[data-items]').children.length,entries.length-settled);
    for(const row of rows.slice(settled)){assert.notEqual(row.hidden,true);assert.equal(row.inert,true);}
    assert.deepEqual(f.owner.visibleBoardMoveEntries(),[]);
  };
  assert.equal(await f.drag.drop(f.drag.capture('boards',entries[0]),{id:f.empty}),true);
  assert.equal(f.state.executions,entries.length);
}));

test('Saved source Rotation rows stay visible but inactive until their matching receipts',()=>withRecordDom(async document=>{
  const f=await fixture(document,'rotations',6);
  const entries=f.entries.filter(entry=>entry.category_id===f.entries[0].category_id);
  await f.view.selectCategory(entries[0].category_id);
  f.select(entries);
  const rows=entries.map(entry=>f.view.rows.get(entry.id).row);
  f.state.hook=async request=>{
    if(request.op!=='direct')return;
    const settled=f.state.executions;
    assert.equal(f.view.rows.size,entries.length-settled);
    for(const row of rows.slice(settled)){assert.notEqual(row.hidden,true);assert.equal(row.inert,true);}
    assert.deepEqual(f.view.visibleEntries(),[]);
  };
  assert.equal(await f.drag.drop(f.drag.capture('rotations',entries[0]),{id:f.empty}),true);
  assert.equal(f.state.executions,entries.length);
}));

test('Saved Board drop-to-create refuses a duplicate without creating or moving anything',()=>withRecordDom(async document=>{
  const f=await fixture(document,'boards'),rotation=f.owner.rotation;
  f.owner.names=new LibraryNames({maximumUtf16Units:80,trimCodePoints:[32],ordinalUpperPairs:[[97,65],[115,83],[100,68],[102,70]]});
  f.owner.categoryPage={entries:[{name:'asdf'}]};
  let dialog;rotation.draftReview={dialog:()=>recordNode('dialog'),button:()=>recordNode('button'),show:node=>{dialog=node;node.open=true;}};
  const pending=f.drag.drop(f.drag.capture('boards',f.entries[0]),{create:true});
  for(let step=0;step<100&&!dialog;step++)await Promise.resolve();
  assert.ok(dialog);const input=dialog.querySelector('input'),[cancel,save]=dialog.querySelector('footer').children;
  input.value='  AsDf  ';input.oninput();assert.equal(save.disabled,true);assert.equal(input.getAttribute('aria-invalid'),'true');
  cancel.onclick();await pending;assert.equal(f.state.requests.some(row=>['direct','prepare','execute'].includes(row.op)),false);
}));

for(const kind of ['boards','rotations'])test(`Saved ${kind}: stale member refuses the entire drag before prepare`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind);f.select(f.entries);const source=f.drag.capture(kind,f.entries[0]);
  f.state.entries[1].revision='9';await f.drag.drop(source,{id:f.empty});
  assert.equal(f.state.executions,0);assert.equal(f.state.requests.some(row=>['direct','prepare'].includes(row.op)),false);
}));

for(const phase of ['write-policy','prepare','execute-policy'])test(`Saved rotation retirement during ${phase} prevents execute`,()=>withRecordDom(async document=>{
  const f=await fixture(document);f.select(f.entries);const source=f.drag.capture('rotations',f.entries[0]);
  if(phase!=='write-policy'){f.state.mode='role-cancel';f.client.confirmOwnedChange=async()=>true;}
  let policies=0;
  f.state.hook=request=>{
    if(request.op==='policy')policies++;
    if(phase==='prepare'&&request.op==='prepare'||request.op==='policy'&&policies===(phase==='write-policy'?2:phase==='execute-policy'?4:0))f.owner.librarySession++;
  };
  await f.drag.drop(source,{id:f.empty});
  assert.equal(f.state.executions,0);
  assert.equal(f.client.unresolved,false);
  assert.equal(f.state.requests.filter(row=>row.op==='prepare').length,phase==='write-policy'?0:1);
}));

for(const product of [null,'Note'])test(`Saved ${product??'Flagship'} Rotation recovers an uncertain second move without resending or replaying the suffix`,()=>withRecordDom(async document=>{
  const f=await fixture(document,'rotations',3,null,product);f.select(f.entries);const source=f.drag.capture('rotations',f.entries[0]);
  addLibraryTabs(f);
  const recoveryVisible=addRecoveryControls(f);
  f.state.hook=request=>{if(request.op==='direct'&&f.state.executions===0)f.owner.switchLibraryView('deleted');};
  f.state.moveDelta=true;f.state.mode='unknown';f.state.failAt=2;await f.drag.drop(source,{id:f.empty});
  assert.equal(f.owner.view,'deleted');assert.equal(f.state.executions,2);assert.equal(f.client.unresolved,true);assert.notEqual(f.state.entries[2].category_id,f.empty);
  assert.equal(f.client.pending.phase,'unknown');assert.equal(recoveryVisible(),true);
  await f.drag.drop(source,{id:f.empty});assert.equal(f.state.executions,2);
  const original=await f.client.reconcile();
  assert.equal(original.status,'committed');
  assert.deepEqual(original.references,[{id:source.entries[1].id,revision:'3'}]);
  const sends=f.state.requests.filter(row=>row.op==='direct');
  const lookups=f.state.requests.filter(row=>row.op==='reconcile_direct');
  assert.equal(sends.length,2);
  assert.deepEqual(lookups.map(row=>[row.nonce,row.generation]),[[sends[1].nonce,sends[1].generation]]);
  assert.equal(f.state.executions,2);
  assert.equal(f.client.unresolved,false);
  assert.notEqual(f.state.entries[2].category_id,f.empty);
}));

test('Saved rotation rejected confirmation starts no mutation',()=>withRecordDom(async document=>{
  const f=await fixture(document);f.select(f.entries);const source=f.drag.capture('rotations',f.entries[0]);
  f.state.mode='role-cancel';await f.drag.drop(source,{id:f.empty});assert.equal(f.state.executions,0);
}));

test('Saved drag refuses missing permission hints, changed section and retired sessions',()=>withRecordDom(async document=>{
  const f=await fixture(document);f.entries[0].can_edit=false;assert.equal(f.drag.capture('rotations',f.entries[0]),null);
  f.entries[0].can_edit=true;const source=f.drag.capture('rotations',f.entries[0]);
  f.view.section='boards';await f.drag.drop(source,{id:f.empty});assert.equal(f.state.executions,0);
  f.view.section='rotations';f.owner.librarySession++;await f.drag.drop(source,{id:f.empty});assert.equal(f.state.executions,0);
}));

test('Saved rotation category sorting shares Browse preference ownership and protects Saved',()=>withRecordDom(async document=>{
  const f=await fixture(document),category=f.view.catalog.categories.find(row=>row.id===f.folder),source=f.drag.capture('rotations',category,true);
  await f.drag.drop(source,{id:f.empty,after:true});
  const order=rotationCategoryOrder(f.owner.workspace),projected=order.project(f.collection,f.view.catalog.categories,f.root);
  assert.deepEqual(projected.map(row=>row.id),[f.root,f.empty,f.folder]);assert.equal(f.state.executions,0);
  assert.equal(f.view.categories.querySelectorAll('button').some(row=>row.dataset.deletedRotationCategory===f.empty),true);
}));

test('Both Saved add-category targets stay outside their scrollable category lists',()=>withRecordDom(async document=>{
  const f=await fixture(document);
  assert.equal(f.view.boardAdd.parentElement,f.view.boardPanel);assert.equal(f.view.boardRail.parentElement,f.view.boardPanel);
  assert.equal(f.view.boardAdd.nextSibling,null);assert.equal(f.view.rotationAdd.parentElement,f.view.rotationPanel);
  assert.equal(f.view.categories.nextSibling,f.view.rotationAdd);assert.equal(f.view.rotationAdd.hidden,false);
  assert.equal(f.view.categories.querySelectorAll('button').filter(row=>row.dataset.deletedRotationCategory===f.empty).length,1);
}));

test('Saved drag rejects cross-expander and external drop payloads',()=>withRecordDom(async document=>{
  const f=await fixture(document);f.drag.source=f.drag.capture('rotations',f.entries[0]);
  const target=recordNode('button');target.dataset.categoryId=f.folder;target.hasAttribute=name=>name==='data-category-id';
  const event={target:{closest:()=>target},dataTransfer:{types:['application/x-vestahome-saved-records']},clientY:10};
  assert.equal(f.drag.plan(event),null);event.dataTransfer.types=[];assert.equal(f.drag.plan(event),null);
  f.drag.clear();assert.equal(f.drag.source,null);
}));

for(const kind of ['boards','rotations'])for(const cancelled of [false,true])test(`Saved ${kind}: drop-to-create ${cancelled?'cancels without writes':'creates once then moves the frozen selection'}`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind);f.select(f.entries);const source=f.drag.capture(kind,f.entries[0]);
  rotationCategoryCreation(f.owner.rotation).name=async()=>cancelled?null:'New drag destination';
  await f.drag.drop(source,{create:true});
  assert.equal(f.state.executions,cancelled?0:4);assert.equal(f.client.unresolved,false);
  if(!cancelled){const created=f.state.categories.find(row=>row.name==='New drag destination');assert.ok(created);assert.equal(f.state.entries.every(row=>row.category_id===created.id),true);}
}));

for(const kind of ['boards','rotations'])test(`Saved ${kind}: a mixed-category drag leaves already-correct records untouched`,()=>withRecordDom(async document=>{
  const f=await fixture(document,kind);f.select(f.entries);const source=f.drag.capture(kind,f.entries[0]);
  const unchanged=f.state.entries.find(row=>row.category_id===f.folder),revision=unchanged.revision;
  await f.drag.drop(source,{id:f.folder});assert.equal(f.state.executions,2);assert.equal(unchanged.revision,revision);
  assert.equal(f.state.entries.every(row=>row.category_id===f.folder),true);
}));

test('Saved rotation add-category click creates only a category without moving the current selection',()=>withRecordDom(async document=>{
  const f=await fixture(document);f.select(f.entries);const before=f.state.entries.map(row=>row.category_id);
  rotationCategoryCreation(f.owner.rotation).name=async()=>'Empty new category';
  await f.drag.createCategory('rotations');assert.equal(f.state.executions,1);assert.deepEqual(f.state.entries.map(row=>row.category_id),before);
}));
