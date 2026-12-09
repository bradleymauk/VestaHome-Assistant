import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {thumbnailFixture} from './thumbnail-render-fixture.mjs';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';

const fixture=action=>withRecordDom(async document=>{const f=thumbnailFixture(document);try{await f.draw();await action(f);}finally{f.cleanup();}});
const tile=(f,index=0)=>f.list.children[index];
const pixels=row=>row.querySelector('[data-thumbnail]');

test('Cold Flagship Rotation sources paint metadata before held frames and retire across expander navigation',()=>withRecordDom(async document=>{
  const f=thumbnailFixture(document);
  try{
    const {value,rows}=f;
    const entered=Promise.withResolvers(),held=Promise.withResolvers();
    const visibleFrames=Promise.withResolvers();
    value.rotation={active:true,boardsNav:{open:true},sourceNavigationRevision:1,syncSourceActions(){
      if(value.thumbnailPayloads.size===3)visibleFrames.resolve();
    }};
    let batches=0;
    value.client.boardDetails=async (_entries,_generation,check,options)=>{
      assert.equal(options.visible,true);
      check();
      batches++;
      throw libraryError('stale_generation');
    };
    value.client.get=identity=>{
      if(identity===rows[0].id){entered.resolve();return held.promise;}
      return Promise.resolve(rows.find(row=>row.id===identity));
    };
    await value.drawItems(()=>{},null,null,true);
    const tile=f.list.children[0],visual=pixels(tile);
    const pending=value.fillBoardFrames();
    await entered.promise;
    assert.equal(f.list.children.length,4);
    assert.equal(tile.getAttribute('aria-label'),rows[0].name);
    assert.equal(visual.children.length,0);
    await visibleFrames.promise;
    assert.equal(value.thumbnailPayloads.size,3);
    assert.ok(pixels(f.list.children[1]).children.length>0);
    value.rotation.sourceNavigationRevision++;
    held.resolve(rows[0]);
    await pending;
    assert.equal(visual.children.length,0);
    assert.equal(value.thumbnailPayloads.size,3);

    await value.fillBoardFrames();
    assert.equal(f.list.children[0],tile);
    assert.equal(pixels(tile),visual);
    assert.ok(visual.children.length>0);
    assert.equal(value.thumbnailPayloads.size,4);
    assert.equal(batches,1);
  }finally{f.cleanup();}
}));

test('Unchanged cloned payloads retain actual cells, author tooltip, labels and status with zero paints',()=>fixture(async f=>{
  const row=tile(f),visual=pixels(row),cell=visual.children[0],badge=row.querySelector('.author-badge'),label=row.querySelector('.item-label'),before=f.stats();
  f.root.activeElement=badge;await f.draw();
  assert.equal(f.stats().paints,before.paints);assert.equal(f.stats().created,before.created);assert.equal(tile(f),row);
  assert.equal(pixels(row),visual);assert.equal(visual.children[0],cell);assert.equal(row.querySelector('.item-label'),label);assert.equal(f.root.activeElement,badge);
  assert.equal(f.value.thumbnailVisuals.size,4);assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);
}));

test('Labels, author accent, privacy and pending badges update independently of unchanged board pixels',()=>fixture(async f=>{
  const row=tile(f),cell=pixels(row).children[0],before=f.stats().paints,entry=f.value.pageEntries[0];
  entry.name='Renamed';entry.author='Brad';entry.author_accent='#F97316';entry.ownership.private=false;f.value.client.unresolved=true;
  await f.draw();
  assert.equal(f.stats().paints,before);assert.equal(pixels(row).children[0],cell);assert.equal(row.getAttribute('aria-label'),'Renamed');assert.equal(row.title,'Renamed');
  assert.equal(row.querySelector('.item-label').textContent,'Renamed');assert.equal(row.querySelector('.author-badge').textContent,'B');
  assert.equal(row.querySelector('.author-badge').style['--vh-author-accent'],'#F97316');
  assert.ok(row.querySelector('[data-board-status="pending"]'));assert.equal(row.querySelector('[data-board-status="private"]'),null);
  assert.equal(row.querySelector('[data-board-status="synced"]'),null);
}));

test('In-place message and display changes, revision and special-bit changes cannot retain stale cells',()=>fixture(async f=>{
  let before=f.stats().paints;
  f.value.pageEntries[0].message.bits[0][0]='Blue';await f.draw();assert.equal(f.stats().paints-before,1);assert.equal(pixels(tile(f)).children[0].dataset.color,'Blue');
  before=f.stats().paints;f.value.pageEntries[0].revision='2';await f.draw();assert.equal(f.stats().paints-before,1);
  before=f.stats().paints;f.value.metadata.display.Blue='B';await f.draw();assert.equal(f.stats().paints-before,4);assert.equal(pixels(tile(f)).children[0].textContent,'B');
  before=f.stats().paints;f.value.workspace.specialBit='Degree';await f.draw();assert.equal(f.stats().paints-before,4);
}));

test('Externally updated pending badges reconcile without repainting unchanged pixels',()=>fixture(async f=>{
  const record=f.value.thumbnailVisuals.get(f.rows[0].id),before=f.stats().paints,pending=document.createElement('span');pending.dataset.boardStatus='pending';
  record.badges.replaceChildren(pending);await f.draw();assert.equal(f.stats().paints,before);
  assert.ok(record.badges.querySelector('[data-board-status="private"]'));assert.ok(record.badges.querySelector('[data-board-status="synced"]'));
  assert.equal(record.badges.querySelector('[data-board-status="pending"]'),null);
}));

test('Collection, role policy, session, lifecycle epoch and category boundaries invalidate visual reuse',()=>fixture(async f=>{
  for(const change of [()=>f.value.pageScope.authority.collection='other',()=>f.value.pageScope.authority.policy_revision='4',
    ()=>f.value.librarySession++,()=>f.value.epoch++,()=>{f.value.pageScope.category_id='from';f.selector.value='from';for(const row of f.rows)row.category_id='from';}]){
    const before=f.stats().paints;change();await f.draw();assert.equal(f.stats().paints-before,4);
  }
}));

test('Three individual verified deletes paint only refill boards and retain surviving selection, focus and both scroll axes',()=>fixture(async f=>{
  const selected=f.rows[3],row=tile(f,3),cell=pixels(row).children[0];f.value.selected=selected;f.root.activeElement=row;
  f.value.board(f.detail,selected.message);const before=f.stats();
  for(let i=0;i<3;i++)await f.remove();
  assert.equal(f.stats().paints-before.paints,3);assert.equal(f.stats().detailPaints,before.detailPaints);
  assert.equal(f.value.selected.id,selected.id);assert.equal(tile(f),row);assert.equal(pixels(row).children[0],cell);
  assert.equal(row.getAttribute('aria-pressed'),'true');assert.equal(f.root.activeElement,row);assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);
  assert.equal(f.selector.value,'');assert.equal(f.value.thumbnailVisuals.size,4);assert.equal(f.reads.filter(x=>x==='policy').length,3);
}));

test('Queued delete settlement retains the untouched survivor pixels and paints three new tiles once',()=>fixture(async f=>{
  const selected=f.rows[3],row=tile(f,3),cell=pixels(row).children[0];f.value.selected=selected;f.root.activeElement=row;
  const before=f.stats().paints;
  await f.remove(true);await f.remove(true);assert.equal(f.stats().paints,before);
  await f.remove();assert.equal(f.stats().paints-before,3);assert.equal(f.value.selected.id,selected.id);
  assert.equal(pixels(tile(f)).children[0],cell);assert.equal(f.root.activeElement,row);assert.equal(f.value.deferredBoardDelete,null);
  assert.equal(f.reads.filter(x=>x==='policy').length,3);assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);
}));

test('All-category moves repaint only revised boards while preserving selected revision, focused row and scroll',()=>fixture(async f=>{
  const row=tile(f);f.value.selected=f.rows[0];f.root.activeElement=row;const before=f.stats().paints;
  await f.move();assert.equal(f.stats().paints-before,1);assert.equal(f.value.selected.revision,'2');assert.equal(f.value.selected.id,f.rows[0].id);
  assert.equal(f.list.children[2],row);assert.equal(f.root.activeElement,row);assert.equal(row.getAttribute('aria-pressed'),'true');
  await f.move();await f.move();assert.equal(f.stats().paints-before,3);assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);
  assert.equal(f.reads.filter(x=>x==='policy').length,3);
}));

test('Deleting the selected focused row clears its preview and focuses the list without scrolling',()=>fixture(async f=>{
  f.value.selected=f.rows[0];f.root.activeElement=tile(f);f.value.board(f.detail,f.rows[0].message);
  await f.remove();assert.equal(f.value.selected,null);assert.equal(f.root.activeElement,f.list);assert.equal(f.value.focusAfterElement,f.list);
  assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);
}));

test('An interim queued removal gives focus to the list immediately and bounds the final visual frame',()=>fixture(async f=>{
  f.value.selected=f.rows[0];f.root.activeElement=tile(f);await f.remove(true);
  assert.equal(f.value.selected,null);assert.equal(f.root.activeElement,f.list);assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);assert.equal(f.value.thumbnailVisuals.size,3);
  await f.remove(true);await f.remove();assert.equal(f.value.thumbnailVisuals.size,4);
}));

test('Replacing a focused author badge falls back to the list and foreground cleanup preserves scroll',()=>fixture(async f=>{
  f.root.activeElement=tile(f).querySelector('.author-badge');f.rows[0].author='Other';await f.draw();
  assert.equal(f.root.activeElement,f.list);const owner={};f.value.workOwner=owner;f.value.focusAfter=f.value.library;
  f.value.finishWork(owner,f.value.epoch,[]);assert.equal(f.root.activeElement,f.list);assert.equal(f.list.scrollLeft,85);assert.equal(f.list.scrollTop,23);
}));

test('Dialog retirement and reset release all retained thumbnail records',()=>fixture(async f=>{
  f.value.deferredBoardMove={scope:f.value.pageScope};f.value.deferredBoardDelete={scope:f.value.pageScope};
  f.value.retireLibraryDialog(f.value.library);assert.equal(f.value.thumbnailVisuals,null);assert.equal(f.value.thumbnailPayloads,null);assert.equal(f.list.children.length,0);
  assert.equal(f.value.deferredBoardMove,null);assert.equal(f.value.deferredBoardDelete,null);
  f.value.pageScope={generation:'1',category_id:null,trashed:false,authority:{collection:'collection',policy_revision:'3'}};
  await f.draw();assert.equal(f.value.thumbnailVisuals.size,4);
  f.value.deferredBoardMove={scope:f.value.pageScope};f.value.deferredBoardDelete={scope:f.value.pageScope};
  f.value.clearDrag=f.value.closeLibraryContext=()=>{};f.value.reset();assert.equal(f.value.thumbnailVisuals,null);assert.equal(f.value.thumbnailPayloads,null);
  assert.equal(f.value.deferredBoardMove,null);assert.equal(f.value.deferredBoardDelete,null);
}));

test('Malformed prepared content and retired reads cannot publish or replace retained visual records',()=>fixture(async f=>{
  const cache=f.value.thumbnailVisuals,cell=pixels(tile(f)).children[0];
  await assert.rejects(f.value.drawItems(()=>{},null,[{...f.rows[0],revision:'9'},...f.rows.slice(1,4)]),{code:'stale_revision'});
  assert.equal(f.value.thumbnailVisuals,cache);assert.equal(pixels(tile(f)).children[0],cell);
  let complete;f.value.client.boardDetails=()=>new Promise(resolve=>{complete=resolve;});
  const pending=f.value.drawItems(()=>{}),rejected=assert.rejects(pending,{code:'owned_cancelled'});
  await f.draw();const newest=f.value.thumbnailVisuals;complete(structuredClone(f.rows.slice(0,4)));await rejected;
  assert.equal(f.value.thumbnailVisuals,newest);assert.equal(pixels(tile(f)).children[0],cell);
}));

test('Current authority loss discards visual records and pixels without touching receipt recovery state',()=>fixture(async f=>{
  const receipt={id:'synthetic-original'},recovery={};f.value.client.unresolved=receipt;f.value.libraryRecovery={retire(){recovery.retired=true;}};
  f.value.clearDrag=f.value.closeLibraryContext=()=>{};f.value.rotation={invalidate(){}};
  f.value.invalidateOwnedLibrary();assert.equal(f.value.thumbnailVisuals,null);assert.equal(f.value.thumbnailPayloads,null);
  assert.equal(f.list.children.length,0);assert.equal(f.value.client.unresolved,receipt);assert.equal(recovery.retired,true);
}));

test('A stale closing proof refuses delete projection and leaves full-refresh fallback available',()=>fixture(async f=>{
  f.value.client.ownedPolicy=async()=>({...f.value.pageScope.authority,generation:'999'});
  // remove() asserts verified adoption; inspect the production failure directly.
  const entry=f.rows[0],before=f.stats().paints;
  assert.equal(await f.value.applyBoardLifecycleDelta([entry],'delete',{generation:'2',affected:null,references:[{id:entry.id,revision:'2'}],delta:{
    format:1,...f.value.pageScope.authority,base_generation:'1',generation:'2',category_order:null,entries:[{...entry,revision:'2',trashed:true}],
  }},()=>{}),false);
  assert.equal(f.stats().paints,before);assert.equal(f.value.pageScope.generation,'1');assert.equal(f.list.children.length,4);
}));
