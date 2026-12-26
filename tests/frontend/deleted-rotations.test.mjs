import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {deletedFixture,deletedId,deletedFlush} from './deleted-rotation-fixture.mjs';
import {LIBRARY_RECORD_INITIAL_PREVIEW_COUNT,LIBRARY_RECORD_ROTATION_WINDOW,libraryRecordRotationMetadata} from '../../custom_components/vestahome/frontend/library-record-rotation-reader.js';
import {RotationDraftRefresh,detachDeletedRotationDraft} from '../../custom_components/vestahome/frontend/rotation-draft-refresh.js';
import {LibraryRecovery} from '../../custom_components/vestahome/frontend/library-recovery.js';

const event=(target,extra={})=>({target,preventDefault(){this.prevented=true;},stopPropagation(){},...extra});

for(const saved of [true,false])for(const knownBoardScope of [true,false])test(`${saved?'Saved':'Deleted'} Rotation expansion reads through Board churn (prior Board authority ${knownBoardScope})`,()=>withRecordDom(async document=>{
  const {owner,view,state}=await deletedFixture(document,2);
  owner.view=saved?'saved':'deleted';
  for(const row of state.entries)Object.assign(row,{trashed:!saved,deleted_utc:saved?null:row.deleted_utc});
  owner.pageScope=knownBoardScope?{generation:'99',authority:{collection:state.collection,policy_revision:state.revision}}:null;
  owner.items=()=>assert.fail('Rotation expansion should not reread the hidden Board list');
  let moved=false;
  state.hook=request=>{
    if(request.op==='rotation_items'&&!moved){moved=true;state.generation++;}
  };
  await view.selectSection('rotations');
  assert.equal(moved,true);
  assert.equal(view.scope.generation,'101');
  assert.equal(owner.pageScope?.generation,knownBoardScope?'99':undefined);
  assert.equal(view.host.hidden,false);
  assert.equal(view.rows.size,2);
  assert.ok(view.categories.children.length>1);
  assert.equal(owner.invalidations,0);
  assert.equal(state.executions,0);
}));

for(const product of [null,'Note'])for(const bulk of [false,true])test(`${product??'Flagship'} verified Saved rotation ${bulk?'bulk':'single'} deletion preserves the draft without rereading its deleted saved link`,()=>withRecordDom(async document=>{
  const {view,owner,state,initialize,client}=await deletedFixture(document,2,product);
  owner.view='saved';for(const row of state.entries)Object.assign(row,{trashed:false,deleted_utc:null});
  await initialize();await view.selectSection('rotations');
  const target=view.filtered()[0],editor=owner.rotation;
  const stored=state.entries.find(row=>row.id===target.id);stored.ownership={private:false};
  client.validateRotationSources=async identities=>assert.ok(identities.every(id=>id===stored.definition.entries[0].board));
  const draft=structuredClone(stored.definition.entries);draft.reverse();const before=JSON.stringify(draft);
  Object.assign(editor,{epoch:1,saved:target,entries:draft,cleanDraft:JSON.stringify({entries:stored.definition.entries}),navigation:{selected:''},savedSelect:{value:target.id},browser:{retirePreview(){},host:{querySelector(){return null;}}},draftSnapshot:()=>JSON.stringify({entries:draft}),sync(){}});
  editor.owner=owner;editor.draftRefresh=new RotationDraftRefresh(editor);
  owner.items=async(_cursor,check)=>{const capture=editor.draftRefresh.begin({retainPixels:true});await editor.draftRefresh.validate(capture,await client.ownedPolicy(),check);};
  state.mode='omit-delta';
  const work=view.lifecycle('delete',bulk?view.filtered().map(row=>row.id):[target.id]);
  await deletedFlush();view.review.querySelector('footer').children.at(-1).click();
  await work;
  assert.equal(state.entries.find(row=>row.id===target.id).trashed,true);
  assert.equal(owner.library.querySelector('[data-error]').textContent,'');
  assert.equal(editor.saved,null);assert.equal(editor.savedSelect.value,'');
  assert.equal(editor.entries,draft);assert.equal(JSON.stringify(editor.entries),before);
  assert.equal(state.executions,1);assert.equal(client.unresolved,false);
}));

test('Deletion detachment never adopts another identity or revision and leaves source refusal intact',()=>withRecordDom(async document=>{
  const {owner,state,client}=await deletedFixture(document,1),editor=owner.rotation,source=state.entries[0];
  Object.assign(editor,{saved:{id:source.id,revision:'2'},savedSelect:{value:source.id},entries:[source.definition.entries[0]],cleanDraft:JSON.stringify({entries:[]}),epoch:1,owner,navigation:{selected:''},draftSnapshot:()=>JSON.stringify({entries:editor.entries})});
  assert.equal(detachDeletedRotationDraft(editor,[{id:deletedId(90),revision:'2'}]),false);
  assert.equal(detachDeletedRotationDraft(editor,[{id:source.id,revision:'1'}]),false);
  assert.equal(editor.saved.revision,'2');
  assert.equal(detachDeletedRotationDraft(editor,[{id:source.id,revision:'2'}]),true);
  client.validateRotationSources=async()=>{throw Object.assign(Error('synthetic'),{code:'connected_unauthorized'});};
  const refresh=new RotationDraftRefresh(editor),capture={epoch:1,content:JSON.stringify({entries:editor.entries}),saved:null,category:''};
  await assert.rejects(refresh.validate(capture,await client.ownedPolicy(),()=>{}),{code:'connected_unauthorized'});
}));

for(const product of [null,'Note'])test(`${product??'Flagship'} lost delete reply retains the saved binding until verified original-only recovery without replay`,()=>withRecordDom(async document=>{
  const f=await deletedFixture(document,1,product);f.owner.purge={open:false};f.owner.view='saved';const row=f.state.entries[0];Object.assign(row,{trashed:false,deleted_utc:null});
  await f.initialize();await f.view.selectSection('rotations');
  const editor=f.owner.rotation;editor.saved={id:row.id,revision:row.revision};editor.savedSelect={value:row.id};
  f.state.mode='unknown';f.state.failAt=1;
  const work=f.view.lifecycle('delete',[row.id]);await deletedFlush();f.view.review.querySelector('footer').children.at(-1).click();
  await work;assert.equal(f.client.unresolved,true);assert.equal(editor.saved.revision,'2');
  const result=await f.client.reconcile();f.owner.recordResult=()=>{};
  await new LibraryRecovery(f.owner).confirmRecovered(f.owner.library,result,()=>{});
  assert.equal(editor.saved,null);assert.equal(editor.savedSelect.value,'');assert.equal(f.state.executions,1);
}));
async function fixture(action,count=40){return withRecordDom(async document=>{const value=await deletedFixture(document,count);await value.initialize();assert.equal(value.q('[data-error]').textContent,'');await action(value);});}

test('Saved uses active previews, preserves peer View, and confirms only the captured eligible deletes',()=>withRecordDom(async document=>{
  const {view,owner,state,initialize}=await deletedFixture(document,4);
  owner.view='saved';
  const [peer,first,second,deleted]=state.entries;
  for(const entry of [peer,first,second])Object.assign(entry,{trashed:false,deleted_utc:null});
  Object.assign(peer,{can_edit:false,private:true,author:'Peer'});
  await initialize();await view.selectSection('rotations');
  assert.equal(view.rows.has(deleted.id),false);
  assert.ok(state.requests.some(request=>request.op==='rotation_items'&&request.trashed===false));
  const row=view.rows.get(peer.id);
  assert.ok(row.preview.querySelector('[data-rendered]'));
  assert.equal(row.preview.children.find(node=>node.className.split(' ').includes('author-preview')).getAttribute('aria-label'),'Peer');
  assert.ok(row.preview.querySelector('[data-board-status="private"]'));
  assert.ok(row.preview.querySelector('[data-board-status="synced"]'));
  assert.equal(row.purge.disabled,true);assert.equal(row.restore.disabled,false);
  assert.equal(row.restore.dataset.buttonFamily,'Primary');assert.equal(row.restore.dataset.recordUse,'');
  let adopted;owner.rotation.useSaved=async(read,current)=>{current();adopted=await read(current,await owner.client.ownedPolicy());return true;};
  await view.useSaved(row.entry);assert.equal(adopted.id,peer.id);
  view.key(event(row.choice,{key:'a',ctrlKey:true}));assert.deepEqual([...view.selection],[first.id,second.id]);
  assert.equal(row.restore.hidden,true);assert.equal(view.footer.hidden,false);assert.equal(view.restore.hidden,true);
  const pending=view.lifecycle('delete');await deletedFlush();
  assert.equal(state.executions,0);
  assert.deepEqual(view.review.querySelector('[data-purge-names]').children.map(item=>item.textContent),[first.name,second.name]);
  view.review.querySelector('footer').children.at(-1).click();await pending;
  assert.deepEqual(state.entries.filter(entry=>entry.trashed).map(entry=>entry.id),[first.id,second.id,deleted.id]);
  assert.equal(state.executions,1);assert.equal(owner.refreshes,0);assert.equal(view.rows.get(peer.id),row);assert.equal(owner.library.querySelector('[data-error]').textContent,'');
}));

test('Same-authority Deleted refresh retains inert rows, selection and unchanged carousel DOM through a held read',()=>fixture(async({view,owner,state})=>{
  await view.selectSection('rotations');const entry=view.filtered()[0],value=view.rows.get(entry.id),carousel=value.preview.querySelector('[data-occurrence]');view.select(entry);view.list.scrollTop=420;
  let release,held=false,entered;const ready=new Promise(resolve=>entered=resolve);state.hook=async request=>{if(request.op==='rotation_items'&&!held){held=true;entered();await new Promise(resolve=>release=resolve);}};
  const pending=owner.run(owner.library,async check=>{view.begin({retainPixels:true});const policy=await owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  await ready;assert.equal(view.rows.get(entry.id).row,value.row);assert.equal(value.choice.disabled,true);assert.equal(carousel.disabled,true);assert.equal(view.selection.has(entry.id),true);
  release();await pending;await view.windowTask;assert.equal(view.rows.get(entry.id).row,value.row);assert.equal(value.preview.querySelector('[data-occurrence]'),carousel);assert.equal(view.list.scrollTop,420);assert.equal(view.selection.has(entry.id),true);assert.equal(carousel.disabled,false);assert.equal(view.payloads.size,LIBRARY_RECORD_ROTATION_WINDOW);
}));
test('Retained Deleted projection cannot be admitted under changed authority',()=>fixture(async({view,owner,state})=>{
  view.begin({retainPixels:true});state.revision='5';const policy=await owner.client.ownedPolicy();await assert.rejects(view.prepare(policy,()=>{}),{code:'connected_unauthorized'});view.clear();assert.equal(view.rows.size,0);assert.equal(view.payloads.size,0);
}));

test('Deferred editor visibility hides the old Deleted payload window until its normal authorized refresh commits',()=>fixture(async({view,owner})=>{
  await view.selectSection('rotations');const retained=view.payloads.size;view.deferVisibility();assert.equal(view.host.hidden,true);assert.equal(view.nav.hidden,false);assert.equal(view.boardPanel.hidden,true);assert.equal(owner.library.dataset.deletedKind,'rotations');assert.equal(view.rotationHeader.getAttribute('aria-expanded'),'true');assert.equal(view.blocked(),true);assert.equal(view.payloads.size,retained);
  await owner.run(owner.library,async check=>{view.begin({retainPixels:true});const policy=await owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  assert.equal(view.visibilityPending,false);assert.equal(view.host.hidden,false);assert.equal(view.blocked(),false);
}));
test('Deleted category End/Home navigation waits for admitted data and focuses the resulting category',()=>fixture(async({view})=>{
  await view.selectSection('rotations');const first=view.categories.querySelector('[data-deleted-rotation-category]'),lastId=[...view.categories.querySelectorAll('[data-deleted-rotation-category]')].at(-1).dataset.deletedRotationCategory;await view.categoryKey(event(first,{key:'End'}));assert.equal(view.category,lastId);const last=[...view.categories.querySelectorAll('[data-deleted-rotation-category]')].at(-1);assert.equal(last.focused,true);assert.equal(view.rows.size,view.filtered().length);await view.categoryKey(event(last,{key:'Home'}));assert.equal(view.category,'');assert.ok(view.rows.size>0);assert.equal(view.categories.querySelector('[data-deleted-rotation-category]').focused,true);
}));

test('Deleted Rotations returns to All when Saved loses its last item',()=>fixture(async({view,state,root,folder,initialize})=>{
  const categories=()=>[...view.categories.querySelectorAll('[data-deleted-rotation-category]')].map(row=>row.dataset.deletedRotationCategory);
  await view.selectSection('rotations');
  assert.deepEqual(categories(),['',folder,root]);
  await view.selectCategory(root);
  assert.equal(view.category,root);
  state.entries.find(row=>row.category_id===root).trashed=false;
  await initialize();
  assert.deepEqual(categories(),['',folder]);
  assert.equal(view.category,'');
  assert.equal(view.filtered().length,1);
},2));

test('Deleted defers previews until expansion and requests one batch and shares the existing category rail with exactly one open section',()=>fixture(async({view,state,boardRail,home,anchor,owner})=>{
  assert.equal(view.scope.generation,'100');assert.equal(view.payloads.size,0);assert.equal(state.requests.filter(row=>row.op.startsWith('rotation_get')).length,0);assert.equal(view.rows.size,40);assert.equal(view.host.hidden,true);assert.equal(boardRail.parentElement,view.boardPanel);
  await view.selectSection('rotations');assert.equal(state.requests.filter(row=>row.op==='rotation_get_batch').length,1);assert.equal(state.requests.filter(row=>row.op==='rotation_get').length,0);assert.equal(view.payloads.size,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT);assert.equal(view.section,'rotations');assert.equal(view.host.hidden,false);assert.equal(view.boardHeader.getAttribute('aria-expanded'),'false');assert.equal(view.rotationHeader.getAttribute('aria-expanded'),'true');assert.equal(view.list.querySelectorAll('[data-rendered]').length,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT*2);
  view.rotationHeader.click();assert.equal(view.section,'boards');owner.view='boards';view.clear();assert.equal(boardRail.parentElement,home);assert.equal(boardRail.nextSibling,anchor);
}));

test('Native recovery flags enable restore independently of active editing and keep purge denied',()=>fixture(async({view,state})=>{
  Object.assign(state.entries[0],{can_edit:false,can_restore:true,can_purge:false});
  await view.owner.run(view.owner.library,async check=>{view.begin();const policy=await view.owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  await view.selectSection('rotations');const entry=view.filtered()[0],row=view.rows.get(entry.id);view.select(entry);
  assert.equal(row.restore.disabled,false);assert.equal(row.purge.disabled,true);assert.equal(row.restore.textContent,'restore');
  const before=state.requests.length;await view.lifecycle('purge',[entry.id]);assert.equal(state.requests.length,before);
  assert.throws(()=>libraryRecordRotationMetadata({...entry,can_restore:'true'}),{code:'stale_page'});
  assert.throws(()=>libraryRecordRotationMetadata({...entry,can_purge:1}),{code:'stale_page'});
}));

test('Bulk Restore and permanent deletion use different eligible subsets',()=>fixture(async({view,state})=>{
  Object.assign(state.entries[0],{can_restore:true,can_purge:false});
  Object.assign(state.entries[1],{can_restore:false,can_purge:true});
  Object.assign(state.entries[2],{can_restore:false,can_purge:false});
  await view.owner.run(view.owner.library,async check=>{view.begin();const policy=await view.owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  await view.selectSection('rotations');
  const [first,second,third]=view.filtered();view.select(first);view.select(second,{ctrlKey:true});view.select(third,{ctrlKey:true});
  assert.deepEqual(view.selectedFor('restore'),[first.id]);assert.deepEqual(view.selectedFor('purge'),[second.id]);
  assert.equal(view.restore.disabled,false);assert.equal(view.purge.disabled,false);
  assert.equal(view.restore.dataset.buttonFamily,'Primary');assert.equal(view.restore.className,'primary');
  await view.lifecycle('restore');assert.equal(view.rows.has(first.id),false);assert.equal(view.rows.has(second.id),true);
}));

test('Preview batches continue a byte-limited suffix without rereading the prefix',()=>fixture(async({view,state})=>{
  state.previewLimit=2;
  await view.selectSection('rotations');
  const batch=state.requests.find(request=>request.op==='rotation_get_batch');
  assert.equal(batch.identities.length,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT);
  assert.deepEqual(state.requests.filter(request=>request.op==='rotation_get_batch').slice(1).map(request=>request.identities[0]),batch.identities.filter((_,index)=>index>0&&index%2===0));assert.equal(state.requests.filter(request=>request.op==='rotation_get').length,0);
  assert.equal(view.payloads.size,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT);
}));

test('A reordered preview batch leaves only verified metadata without a point-read retry',()=>fixture(async({view,state,owner})=>{
  state.reversePreviews=true;
  await view.selectSection('rotations');
  assert.equal(view.payloads.size,0);
  assert.equal(view.rows.size,state.entries.length);
  assert.equal(owner.invalidations,0);
  assert.equal(state.requests.filter(request=>request.op==='rotation_get').length,0);
}));

test('Deleted headers display the author badge and date without the deleter name',()=>fixture(async({view,state})=>{
  state.entries[1].author=null;
  const first=state.entries[0],second=state.entries[1];first.author='Rotation author';first.author_accent='#f59e0b';first.deleted_by={name:'Deleting user',accent:null};second.deleted_utc=null;await view.owner.run(view.owner.library,async check=>{view.begin();const policy=await view.owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  const known=view.rows.get(first.id),unknown=view.rows.get(second.id);assert.equal(known.row.querySelector('.author-badge').getAttribute('aria-label'),'Rotation author');assert.ok(known.row.querySelector('[role="tooltip"]'));assert.equal(unknown.row.querySelector('.author-badge').title,undefined);assert.match(unknown.choice.getAttribute('aria-label'),/Unknown author/);assert.equal(unknown.row.querySelector('time').textContent,'deleted: date unavailable');assert.match(known.row.querySelector('time').textContent,/^deleted: /);assert.doesNotMatch(known.row.querySelector('time').textContent,/Deleting user/);assert.doesNotMatch(known.choice.getAttribute('aria-label'),/Deleting user/);
}));

test('Carousel clicks support Ctrl/Shift selection and only multi-selection exposes footer recovery controls',()=>fixture(async({view})=>{
  await view.selectSection('rotations');const entries=view.filtered(),first=view.rows.get(entries[0].id),second=view.rows.get(entries[1].id),third=view.rows.get(entries[2].id),cell=first.preview.querySelector('[data-occurrence]');
  cell.onclick(event(cell));first.row.onclick(event(cell));assert.deepEqual([...view.selection],[entries[0].id]);assert.equal(view.footer.hidden,true);
  const thirdCell=third.preview.querySelector('[data-occurrence]');thirdCell.onclick(event(thirdCell,{shiftKey:true}));third.row.onclick(event(thirdCell,{shiftKey:true}));assert.equal(view.selection.size,3);assert.equal(view.footer.hidden,false);assert.equal(first.restore.hidden,true);second.row.onclick(event(second.row,{ctrlKey:true}));assert.equal(view.selection.size,2);assert.equal(view.restore.textContent,'restore');view.selectSection('boards');assert.equal(view.selection.size,0);assert.equal(view.footer.hidden,true);
}));

test('Progressive payload retention stays bounded, reuses overlap and preserves offscreen metadata selection',()=>fixture(async({view,state})=>{
  await view.selectSection('rotations');const entries=view.filtered();view.select(entries[0]);view.select(entries[35],{ctrlKey:true});await view.loadWindow(0);assert.equal(view.payloads.size,LIBRARY_RECORD_ROTATION_WINDOW);assert.equal(state.requests.filter(row=>row.op==='rotation_get_batch').length,2);await view.loadWindow(16);assert.equal(view.payloads.size,24);assert.equal(state.requests.filter(row=>row.op==='rotation_get_batch').length,3);assert.equal(view.rows.get(entries[0].id).preview.children.length,0);assert.equal(view.rows.get(entries[0].id).row.getAttribute('aria-selected'),'true');assert.equal(view.selection.size,2);
}));

test('Keyboard range selection, Ctrl+A and End address metadata outside the first payload batch',()=>fixture(async({view})=>{
  await view.selectSection('rotations');const entries=view.filtered(),first=view.rows.get(entries[0].id);view.select(entries[0]);view.key(event(first.choice,{key:'ArrowDown',shiftKey:true}));assert.equal(view.selection.size,2);view.key(event(first.choice,{key:'a',ctrlKey:true}));assert.equal(view.selection.size,40);view.key(event(first.choice,{key:'End'}));assert.deepEqual([...view.selection],[entries.at(-1).id]);await view.windowTask;assert.ok(view.payloads.has(entries.at(-1).id));
}));

test('Category switches paint replacement metadata before previews and still show the empty category',()=>fixture(async({view,state,folder,empty})=>{
  await view.selectSection('rotations');let release;state.hook=request=>request.op==='rotation_get_batch'?new Promise(resolve=>release=resolve):null;const pending=view.selectCategory(folder);await deletedFlush();assert.equal(view.category,folder);assert.equal(view.rows.size,20);assert.ok(view.payloads.size<20);state.hook=null;release();await pending;assert.equal(view.payloads.size,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT);await view.selectCategory(empty);assert.equal(view.rows.size,0);assert.equal(view.payloads.size,0);assert.equal(view.list.children[0].textContent,'no Flagship rotations in this category');
}));

test('Opening a large metadata window stops at its first cursor and defers definitions',()=>fixture(async({view,state})=>{
  assert.equal(view.rows.size,256);assert.equal(state.requests.filter(row=>row.op==='rotation_items').length,1);assert.equal(state.requests.filter(row=>row.op==='rotation_get_batch').length,0);
  assert.ok(view.catalog.window.next);
},301));

test('Restore captures selected metadata and preserves an unrelated editor draft without hydrating more definitions',()=>fixture(async({owner,view,state})=>{
  await view.selectSection('rotations');const draft=owner.editorDraft,entries=view.filtered();view.select(entries[30]);view.select(entries[31],{ctrlKey:true});const gets=state.requests.filter(row=>row.op==='rotation_get_batch').length;await view.lifecycle('restore');const writes=state.requests.filter(row=>row.op==='execute');assert.equal(writes.length,1);assert.equal(writes[0].command,'rotation_restore_selected');assert.deepEqual(writes[0].arguments.targets.map(row=>row.identity),[entries[30].id,entries[31].id]);assert.equal(state.requests.filter(row=>row.op==='rotation_get_batch').length,gets);assert.equal(owner.editorDraft,draft);assert.equal(owner.refreshes,0);assert.equal(view.payloads.size,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT);assert.equal(view.scope.generation,'101');assert.equal(view.rows.size,38);assert.equal(owner.library.querySelector('[data-status]').textContent,'');
}));

test('Purge is cancel-first and verifies one removal delta for the captured selection',()=>fixture(async({view,state,owner})=>{
  await view.selectSection('rotations');const entries=view.filtered();view.select(entries[0]);view.select(entries[1],{ctrlKey:true});
  let pending=view.lifecycle('purge');await deletedFlush();assert.ok(view.review.open);
  assert.deepEqual(view.review.querySelector('[data-purge-names]').children.map(row=>row.textContent),entries.slice(0,2).map(entry=>entry.name));
  view.review.querySelector('footer').children[0].click();await pending;assert.equal(state.executions,0);
  pending=view.lifecycle('purge');await deletedFlush();view.selection=new Set([entries[2].id]);view.review.querySelector('footer').children.at(-1).click();await pending;
  assert.deepEqual(state.requests.filter(row=>row.op==='execute').map(row=>row.arguments.targets.map(target=>target.identity)),[[entries[0].id,entries[1].id]]);
  assert.equal(owner.refreshes,0);assert.equal(view.filtered().length,entries.length-2);assert.equal(owner.library.querySelector('[data-error]').textContent,'');
}));

for(const changedTarget of [false,true])test(`Deleted rotation purge revalidates ${changedTarget?'changed targets':'an unrelated Saved move'} after confirmation`,()=>fixture(async({view,state,owner,folder})=>{
  await view.selectSection('rotations');
  const reviewed=view.filtered()[0],moved=state.entries.find(row=>row.id!==reviewed.id);
  Object.assign(moved,{trashed:false,deleted_utc:null});
  const pending=view.lifecycle('purge',[reviewed.id]);await deletedFlush();assert.ok(view.review.open);
  const changed=changedTarget?state.entries.find(row=>row.id===reviewed.id):moved;
  changed.revision=String(BigInt(changed.revision)+1n);
  if(!changedTarget)changed.category_id=folder;
  state.generation++;
  const reads=state.requests.length;
  view.review.querySelector('footer').children.at(-1).click();await pending;
  assert.equal(state.executions,changedTarget?0:1);
  assert.equal(state.entries.some(row=>row.id===reviewed.id),changedTarget);
  assert.ok(state.entries.some(row=>row.id===moved.id));
  if(!changedTarget){
    assert.equal(owner.library.querySelector('[data-error]').textContent,'');
    const requests=state.requests.slice(reads);
    assert.deepEqual(requests.filter(row=>row.op==='rotation_metadata_batch').map(row=>row.identities),[[reviewed.id]]);
    assert.equal(requests.some(row=>row.op==='rotation_items'),false);
  }
},3));

for(const mode of ['omit-delta','bad-delta']){
  test(`A committed purge refreshes once when the removal delta is unusable (${mode})`,()=>fixture(async({view,state,owner})=>{
    state.mode=mode;await view.selectSection('rotations');view.select(view.filtered()[0]);
    const pending=view.lifecycle('purge');await deletedFlush();view.review.querySelector('footer').children.at(-1).click();
    await pending;assert.equal(state.executions,1);assert.equal(owner.refreshes,1);
  }));
}

test('Unknown batch outcome retains the exact selection and never replays it',()=>fixture(async({view,state,client,owner})=>{
  await view.selectSection('rotations');const entries=view.filtered();for(const [index,entry]of entries.slice(0,3).entries())view.select(entry,{ctrlKey:index>0});state.mode='unknown';state.failAt=1;await view.lifecycle('restore');assert.equal(state.executions,1);assert.equal(client.pending.phase,'unknown');assert.deepEqual(client.pending.descriptor.arguments.targets.map(row=>row.identity),entries.slice(0,3).map(row=>row.id));assert.equal(view.payloads.size,0);assert.equal(owner.refreshes,0);await view.lifecycle('restore',[entries[2].id]);assert.equal(state.executions,1);assert.ok(owner.library.querySelector('[data-error]').textContent);
}));

test('Authority change after a committed batch discards its projection without another prepare',()=>fixture(async({view,state,owner})=>{
  await view.selectSection('rotations');const entries=view.filtered();view.select(entries[0]);view.select(entries[1],{ctrlKey:true});state.hook=request=>{if(request.op==='policy'&&state.executions)state.revision='5';};await view.lifecycle('restore');assert.equal(state.executions,1);assert.equal(state.requests.filter(row=>row.op==='prepare').length,1);assert.equal(owner.invalidations,1);assert.equal(view.scope,null);
}));

test('Stale or inaccessible members fail the entire preflight before the first write',()=>fixture(async({view,state})=>{
  await view.selectSection('rotations');const entries=view.filtered();view.select(entries[0]);view.select(entries[1],{ctrlKey:true});state.entries[1].revision='3';await view.lifecycle('restore');assert.equal(state.executions,0);assert.equal(state.requests.filter(row=>row.op==='prepare').length,1);assert.equal(view.scope,null);
}));

test('Denied row actions and cancelled role review cannot mutate another record',()=>fixture(async({view,state,owner})=>{
  await view.selectSection('rotations');const entries=view.filtered();entries[0].can_edit=false;await view.lifecycle('restore',[entries[0].id]);assert.equal(state.executions,0);state.mode='role-cancel';await view.lifecycle('restore',[entries[1].id]);assert.equal(state.executions,0);assert.equal(owner.client.pending,null);
}));

test('Closing during confirmation retires the modal and selection without a purge',()=>fixture(async({view,owner,state})=>{
  await view.selectSection('rotations');view.select(view.filtered()[0]);const pending=view.lifecycle('purge');await deletedFlush();const modal=view.review;owner.library.open=false;owner.epoch++;view.clear();await pending;assert.equal(modal.open,false);assert.equal(state.executions,0);assert.equal(view.scope,null);assert.equal(view.rows.size,0);assert.equal(view.payloads.size,0);
}));

test('Detached row actions and callbacks after refresh cannot select or recover a newer row',()=>fixture(async({view,state,initialize})=>{
  await view.selectSection('rotations');const old=[...view.rows.values()][0],eventValue=event(old.restore);await initialize();await view.selectSection('rotations');old.row.onclick(event(old.row));await old.restore.onclick(eventValue);assert.equal(state.executions,0);assert.equal(view.selection.size,0);
}));

test('Authority or malformed payload failures retire cached previews before adopting a scroll window',()=>fixture(async({view,state,owner})=>{
  await view.selectSection('rotations');state.revision='5';await view.loadWindow(8);assert.equal(owner.invalidations,1);assert.equal(view.payloads.size,0);assert.equal(view.rows.size,0);
}));

test('Hidden/retired windows and modifier composition cannot drive Board paging or stale selection',()=>fixture(async({view,owner})=>{
  const entries=view.filtered(),first=view.rows.get(entries[0].id);view.select(entries[0]);assert.equal(view.selection.size,0);await view.selectSection('rotations');for(const flags of [{isComposing:true},{altKey:true}])view.key(event(first.choice,{key:'End',...flags}));assert.equal(view.selection.size,0);owner.view='boards';view.clear();view.key(event(first.choice,{key:'a',ctrlKey:true}));assert.equal(view.selection.size,0);
}));

test('Malformed newly reached payloads cannot enter a window or leave cached deleted pixels visible',()=>fixture(async({view,state,owner})=>{
  await view.selectSection('rotations');state.entries[20].definition={...state.entries[20].definition,entries:[{id:deletedId(99),board:deletedId(98),message:{invalid:true},transition:null}]};await view.loadWindow(16);assert.equal(owner.invalidations,0);assert.equal(view.payloads.size,0);assert.equal(view.rows.size,state.entries.length);
}));

test('A retired held window cannot clear, invalidate or unlock a newly admitted view',()=>fixture(async({view,state,owner})=>{
  await view.selectSection('rotations');const catalog=view.catalog,payloads=new Map(view.payloads);let release;state.hook=request=>request.op==='rotation_get_batch'?new Promise(resolve=>release=resolve):null;const pending=view.loadWindow(16);await deletedFlush();owner.epoch++;view.clear();const freshScope={...catalog.scope},freshCatalog={...catalog,scope:freshScope};view.commit({epoch:view.epoch,catalog:freshCatalog,category:'',payloads},()=>{});const operation={};owner.workOwner=operation;owner.working=true;state.hook=null;release();await pending;assert.equal(owner.invalidations,0);assert.equal(view.scope,freshScope);assert.equal(view.payloads.size,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT);assert.equal(owner.workOwner,operation);assert.equal(owner.working,true);
}));

test('Note Saved and Deleted use shared Rotation rows and typed previews on cold expansion',()=>withRecordDom(async document=>{
  const {owner,view,state,client,collection}=await deletedFixture(document,2);
  client.product='Note';
  owner.client={owned:true,generation:1,
    ownedPolicy:async()=>assert.fail('A Note Rotation must not use the Flagship connection'),
    transport:async()=>assert.fail('A Note Rotation must not use the Flagship connection')};
  Object.assign(owner,{noteLibraryOpener:{},view:'saved'});
  Object.assign(owner.getBoardPresentation(),{client,
    reviewPage:null,clearSelection(){}});
  owner.boardNavigation=owner.boardPresentation;
  for(const [index,row] of state.entries.entries()){
    row.trashed=index===1;
    if(!row.trashed)row.deleted_utc=null;
    row.definition={...row.definition,version:2,product:'Note',entries:row.definition.entries.map(entry=>({...entry,
      message:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))}}))};
  }
  for(const tab of ['saved','deleted']){
    owner.view=tab;
    view.resetNavigation();
    await view.selectSection('rotations');
    await view.windowTask;
    assert.equal(view.rows.size,1);
    assert.equal(view.host.hidden,false);
    assert.equal(view.payloads.values().next().value.definition.entries[0].message.rows,3);
    assert.equal(view.categories.children[0].children[1].textContent,'1');
  }
  const held=Promise.withResolvers(),release=Promise.withResolvers();
  state.hook=async request=>{
    if(!['rotation_get','rotation_get_batch'].includes(request.op))return;
    state.hook=null;
    held.resolve();
    await release.promise;
  };
  owner.view='saved';
  view.resetNavigation();
  await view.selectSection('rotations',{waitForPreview:false});
  await held.promise;
  owner.view='deleted';
  view.resetNavigation();
  await view.selectSection('rotations',{waitForPreview:false});
  release.resolve();
  await view.windowTask;
  assert.equal(view.rows.size,1);
  assert.equal(view.payloads.size,1);
  assert.ok([...view.payloads.values()].every(row=>row.trashed));
  assert.ok(state.requests.filter(request=>request.op.startsWith('rotation_')).every(request=>request.product==='Note'));
  assert.equal(owner.refreshes,0);
}));
