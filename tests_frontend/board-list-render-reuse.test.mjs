import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {boardListFixture} from './board-list-render-fixture.mjs';

const fixture=(view,action)=>withRecordDom(async document=>{const f=await boardListFixture(document,{view});try{await action(f);}finally{f.cleanup();}});
const choice=row=>row.querySelector('[data-item]');
const metadata=row=>row.querySelector('[data-board-category-name]');

for(const view of ['saved','deleted']){
  test(`${view}: cloned refresh preserves every row, action, preview pixels, badges, selection and scroll`,()=>fixture(view,async f=>{
    f.select();const rows=[...f.list.children],actions=rows[0].children[1],preview=f.value.inlineBoardPreview.element,cell=preview.children[0],before=f.stats();
    const selected=choice(rows.at(-1));f.root.activeElement=selected;
    await f.refresh();assert.equal(f.stats().created,before.created);assert.equal(f.stats().detailPaints,before.detailPaints);
    assert.ok(f.list.children.every((row,index)=>row===rows[index]));assert.equal(f.list.children[0].children[1],actions);
    assert.equal(f.value.inlineBoardPreview.element,preview);assert.equal(preview.children[0],cell);assert.ok(preview.querySelector('.author-badge'));
    assert.deepEqual([...f.value[view+'Selection']],[f.rows.at(-1).id]);assert.equal(selected.getAttribute('aria-pressed'),'true');
    assert.equal(f.root.activeElement,selected);assert.equal(f.list.scrollTop,23);assert.equal(f.list.scrollLeft,85);
    assert.equal(f.value.boardListRows.size,32);
  }));

  test(`${view}: changed metadata updates safe text, badge, date and labels while retaining action focus`,()=>fixture(view,async f=>{
    const row=f.list.children[0],action=row.children[1].querySelectorAll('button')[0],other=f.list.children[1],before=f.stats();f.root.activeElement=action;
    await f.refresh(rows=>{Object.assign(rows[0],{name:'<Renamed>',author:'Other',author_accent:'#22C55E',category_name:'<Other category>',captured_utc:'2026-11-18T12:00:00Z',deleted_utc:view==='deleted'?'2026-11-18T13:00:00Z':null});rows[0].ownership.private=false;});
    assert.equal(f.list.children[0],row);assert.equal(f.list.children[1],other);assert.equal(row.children[1].querySelectorAll('button')[0],action);assert.equal(f.root.activeElement,action);
    assert.equal(choice(row).getAttribute('aria-label'),'<Renamed>');assert.equal(metadata(row).textContent,'<Other category>');assert.equal(metadata(row).innerHTML,undefined);
    assert.match(action.getAttribute('aria-label'),/<Renamed>/);assert.equal(choice(row).querySelector('.author-badge').textContent,'O');
    assert.equal(choice(row).querySelector('.author-badge').style['--vh-author-accent'],'#22C55E');
    assert.equal(choice(row).children.at(-1).textContent==='Private',false);assert.ok(f.stats().created-before.created<20);
  }));

  test(`${view}: multi-selection remains selected with actions hidden and no inline preview after refresh`,()=>fixture(view,async f=>{
    const ids=[f.rows[4].id,f.rows[5].id];f.select(ids);const anchor=f.value[view+'Anchor'];
    await f.refresh();assert.deepEqual([...f.value[view+'Selection']],ids);assert.equal(f.value[view+'Anchor'],anchor);assert.equal(f.value.inlineBoardPreview,null);
    for(const row of f.list.children){assert.equal(row.children[1].hidden,true);for(const control of row.children[1].querySelectorAll('button'))assert.equal(control.disabled,true);}
    for(const id of ids)assert.equal(f.list.querySelector(`[data-item="${id}"]`).getAttribute('aria-pressed'),'true');
  }));

  test(`${view}: verified bulk settlement reuses survivors and retains their selected preview and focused action`,()=>fixture(view,async f=>{
    f.select();const row=f.list.children.at(-1),action=row.children[1].querySelectorAll('button').at(-1),preview=f.value.inlineBoardPreview.element,before=f.stats();f.root.activeElement=action;
    await f.settle(8);assert.equal(f.list.children.length,24);assert.equal(f.list.children.at(-1),row);assert.equal(f.value.boardListRows.size,24);
    assert.equal(f.stats().created,before.created);assert.equal(f.stats().detailPaints,before.detailPaints);assert.equal(f.value.inlineBoardPreview.element,preview);
    assert.equal(f.value.selected.id,f.rows.at(-1).id);assert.equal(f.root.activeElement,action);assert.equal(f.list.scrollTop,23);assert.equal(f.list.scrollLeft,85);
    assert.equal(f.value.pageScope.generation,'2');assert.equal(f.requests.filter(op=>op==='policy').length,view==='saved'?2:1);
  }));

  test(`${view}: fresh selected message, display, revision and attribution repaint/update without stale cells`,()=>fixture(view,async f=>{
    f.select();const preview=f.value.inlineBoardPreview.element,before=f.stats().detailPaints;
    await f.refresh(rows=>{rows.at(-1).message.bits[0][0]='White';rows.at(-1).revision='2';});
    assert.equal(f.stats().detailPaints-before,1);assert.equal(f.value.inlineBoardPreview.element,preview);assert.equal(preview.children[0].dataset.color,'White');
    assert.equal(f.value.selected.revision,'2');const after=f.stats().detailPaints;
    f.value.metadata.display.White='W';f.value.syncInlineLibraryPreview();assert.equal(f.stats().detailPaints-after,1);assert.equal(preview.children[0].textContent,'W');
    const painted=f.stats().detailPaints;f.value.selected={...f.value.selected,author:'New',author_accent:'#22C55E',ownership:{private:true}};f.value.syncInlineLibraryPreview();
    assert.equal(f.stats().detailPaints,painted);assert.equal(preview.querySelector('.author-badge').textContent,'N');assert.ok(preview.querySelector('[data-board-status="private"]'));
  }));

  test(`${view}: cached action closures resolve fresh entries and still reject denied commit verification`,()=>fixture(view,async f=>{
    const action=f.list.children[0].children[1].querySelectorAll('button')[0],id=f.rows[0].id;
    await f.refresh(rows=>{rows[0].revision='2';rows[0].name='Current';});
    let verified,mutations=0;f.value.run=async(_dialog,operation)=>operation(()=>{});
    const deny=async target=>{verified=target;throw Object.assign(new Error('Denied'),{code:'connected_unauthorized'});};
    if(view==='deleted')f.value.getLibraryRecovery().readOrdinaryDeletedBoard=deny;
    else f.value.readLibraryContext=deny;
    f.value.mutation=()=>mutations++;
    await assert.rejects(action.onclick({stopPropagation(){}}),{code:'connected_unauthorized'});
    assert.equal(verified.id,id);assert.equal(verified.revision,'2');assert.equal(verified.generation,'1');assert.equal(mutations,0);
    f.value.client.unresolved=true;f.value.buttons();assert.equal(action.disabled,true);
  }));

  test(`${view}: close, reset and authority invalidation release retained row and preview records`,()=>fixture(view,async f=>{
    f.select();f.value.retireLibraryDialog(f.value.library);assert.equal(f.value.boardListRows,null);assert.equal(f.value.inlineBoardPreview,null);
    f.value.pageScope={generation:'1',category_id:null,trashed:view==='deleted',authority:{collection:'collection',policy_revision:'3'}};await f.draw();f.select();
    f.value.clearDrag=f.value.closeLibraryContext=()=>{};f.value.reset();assert.equal(f.value.boardListRows,null);assert.equal(f.value.inlineBoardPreview,null);
  }));
}

test('A late Saved refresh cannot replace a newer page, row cache, selection or preview',()=>fixture('saved',async f=>{
  f.select();const original=f.value.prepareLibraryRefresh.bind(f.value);let release;
  f.value.prepareLibraryRefresh=async(...args)=>{const stage=await original(...args);await new Promise(resolve=>{release=resolve;});return stage;};
  const pending=f.value.refreshOwnedLibrary({epoch:f.value.epoch,session:f.value.librarySession,scope:f.value.pageScope});
  while(!release)await new Promise(resolve=>setTimeout(resolve,0));
  f.value.pageEntries=structuredClone(f.value.pageEntries.slice(1));f.value.pageScope={...f.value.pageScope,generation:'2'};await f.draw();f.value.buttons();
  const cache=f.value.boardListRows,rows=[...f.list.children],preview=f.value.inlineBoardPreview.element;release();await pending;
  assert.equal(f.value.boardListRows,cache);assert.deepEqual(f.list.children,rows);assert.equal(f.value.inlineBoardPreview.element,preview);
}));

test('Current role loss clears protected rows and preview without changing the unresolved receipt',()=>fixture('deleted',async f=>{
  f.select();const receipt={id:'original'};f.value.client.unresolved=receipt;f.value.clearDrag=f.value.closeLibraryContext=()=>{};
  f.value.invalidateOwnedLibrary();assert.equal(f.value.boardListRows,null);assert.equal(f.value.inlineBoardPreview,null);assert.equal(f.list.children.length,0);assert.equal(f.value.client.unresolved,receipt);
}));

test('Changed closing authority refuses refreshed rows and retires cached pixels while retaining the original receipt',()=>fixture('saved',async f=>{
  f.select();const receipt={id:'unresolved-original'};f.value.client.unresolved=receipt;f.value.clearDrag=f.value.closeLibraryContext=()=>{};let reads=0;
  f.value.client.ownedPolicy=async()=>({collection:'collection',generation:'1',policy_revision:++reads>=3?'4':'3'});
  await assert.rejects(f.refresh(),{code:'connected_unauthorized'});
  assert.equal(f.value.boardListRows,null);assert.equal(f.value.inlineBoardPreview,null);assert.equal(f.list.children.length,0);assert.equal(f.value.client.unresolved,receipt);
}));

test('Changing list view or replacing a page bounds row records and clears unavailable selected preview',()=>fixture('saved',async f=>{
  f.select();f.value.pageEntries=structuredClone(f.rows.slice(0,4));await f.draw();f.value.buttons();
  assert.equal(f.value.boardListRows.size,4);assert.equal(f.value.selected,null);assert.equal(f.value.inlineBoardPreview,null);assert.equal(f.value.savedSelection.size,0);
  f.value.view='deleted';f.value.pageScope={...f.value.pageScope,trashed:true};for(const row of f.value.pageEntries)row.trashed=true;
  const prior=f.list.children[0];await f.draw();f.value.buttons();assert.notEqual(f.list.children[0],prior);assert.equal(f.value.boardListRows.size,4);
  assert.equal(f.list.children[0].dataset.deletedRow,f.rows[0].id);
}));

test('A changed selected-preview author badge hands focus back to the retained row without scrolling',()=>fixture('saved',async f=>{
  f.select();const preview=f.value.inlineBoardPreview.element;f.root.activeElement=preview.querySelector('.author-badge');
  f.value.selected={...f.value.selected,author:'Other'};f.value.syncInlineLibraryPreview();
  assert.equal(f.root.activeElement,choice(f.list.children.at(-1)));assert.equal(f.list.scrollTop,23);assert.equal(f.list.scrollLeft,85);
  assert.equal(f.value.inlineBoardPreview.element,preview);assert.equal(preview.querySelector('.author-badge').textContent,'O');
}));

test('Bundled Deleted rows retain the bundled mark, deny purge and keep restore independent',()=>fixture('deleted',async f=>{
  f.value.pageEntries[0].is_original=true;await f.draw();f.value.buttons();const row=f.list.children[0],controls=row.children[1].querySelectorAll('button');
  assert.ok(row.querySelector('.bundled-row-label'));assert.equal(controls[0].disabled,true);assert.equal(controls[1].disabled,false);
  assert.equal(f.value.deletedRowTarget(choice(row)).is_original,true);f.value.run=()=>assert.fail('Bundled purge must not dispatch');await controls[0].onclick({stopPropagation(){}});
}));
