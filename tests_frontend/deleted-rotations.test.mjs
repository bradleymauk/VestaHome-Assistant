import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {deletedFixture,deletedId,deletedFlush} from './deleted-rotation-fixture.mjs';
import {DELETED_ROTATION_BATCH,DELETED_ROTATION_WINDOW,deletedRotationMetadata} from '../custom_components/vestahome/frontend/deleted-rotation-reader.js';

const event=(target,extra={})=>({target,preventDefault(){this.prevented=true;},stopPropagation(){},...extra});
async function fixture(action,count=40){return withRecordDom(async document=>{const value=await deletedFixture(document,count);await value.initialize();assert.equal(value.q('[data-error]').textContent,'');await action(value);});}

test('Same-authority Deleted refresh retains inert rows, selection and unchanged carousel DOM through a held read',()=>fixture(async({view,owner,state})=>{
  view.selectSection('rotations');const entry=view.filtered()[0],value=view.rows.get(entry.id),carousel=value.preview.querySelector('[data-occurrence]');view.select(entry);view.list.scrollTop=420;
  let release,held=false,entered;const ready=new Promise(resolve=>entered=resolve);state.hook=async request=>{if(request.op==='rotation_get'&&!held){held=true;entered();await new Promise(resolve=>release=resolve);}};
  const pending=owner.run(owner.library,async check=>{view.begin({retainPixels:true});const policy=await owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  await ready;assert.equal(view.rows.get(entry.id).row,value.row);assert.equal(value.choice.disabled,true);assert.equal(carousel.disabled,true);assert.equal(view.selection.has(entry.id),true);
  release();await pending;assert.equal(view.rows.get(entry.id).row,value.row);assert.equal(value.preview.querySelector('[data-occurrence]'),carousel);assert.equal(view.list.scrollTop,420);assert.equal(view.selection.has(entry.id),true);assert.equal(carousel.disabled,false);assert.equal(view.payloads.size,DELETED_ROTATION_WINDOW);
}));
test('Retained Deleted projection cannot be admitted under changed authority',()=>fixture(async({view,owner,state})=>{
  view.begin({retainPixels:true});state.revision='5';const policy=await owner.client.ownedPolicy();await assert.rejects(view.prepare(policy,()=>{}),{code:'connected_unauthorized'});view.clear();assert.equal(view.rows.size,0);assert.equal(view.payloads.size,0);
}));

test('Deferred editor visibility hides the old Deleted payload window until its normal authorized refresh commits',()=>fixture(async({view,owner})=>{
  view.selectSection('rotations');const retained=view.payloads.size;view.deferVisibility();assert.equal(view.host.hidden,true);assert.equal(view.nav.hidden,true);assert.equal(view.blocked(),true);assert.equal(view.payloads.size,retained);
  await owner.run(owner.library,async check=>{view.begin({retainPixels:true});const policy=await owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  assert.equal(view.visibilityPending,false);assert.equal(view.host.hidden,false);assert.equal(view.blocked(),false);
}));
test('Deleted category End/Home navigation waits for admitted data and focuses the resulting category',()=>fixture(async({view})=>{
  view.selectSection('rotations');const first=view.categories.querySelector('[data-deleted-rotation-category]'),lastId=[...view.categories.querySelectorAll('[data-deleted-rotation-category]')].at(-1).dataset.deletedRotationCategory;await view.categoryKey(event(first,{key:'End'}));assert.equal(view.category,lastId);const last=[...view.categories.querySelectorAll('[data-deleted-rotation-category]')].at(-1);assert.equal(last.focused,true);assert.equal(view.rows.size,view.filtered().length);await view.categoryKey(event(last,{key:'Home'}));assert.equal(view.category,'');assert.ok(view.rows.size>0);assert.equal(view.categories.querySelector('[data-deleted-rotation-category]').focused,true);
}));

test('Deleted initially preloads one real carousel batch and shares the existing category rail with exactly one open section',()=>fixture(async({view,state,boardRail,home,anchor,owner})=>{
  assert.equal(view.scope.generation,'100');assert.equal(view.payloads.size,DELETED_ROTATION_BATCH);assert.equal(state.requests.filter(row=>row.op==='rotation_get').length,DELETED_ROTATION_BATCH);assert.equal(view.rows.size,40);assert.equal(view.host.hidden,true);assert.equal(boardRail.parentElement,view.boardPanel);
  view.boardHeader.click();assert.equal(view.section,'rotations');assert.equal(view.host.hidden,false);assert.equal(view.boardHeader.getAttribute('aria-expanded'),'false');assert.equal(view.rotationHeader.getAttribute('aria-expanded'),'true');assert.equal(view.list.querySelectorAll('[data-rendered]').length,16);
  view.rotationHeader.click();assert.equal(view.section,'boards');owner.view='graphics';view.clear();assert.equal(boardRail.parentElement,home);assert.equal(boardRail.nextSibling,anchor);
}));

test('Native recovery flags enable restore independently of active editing and keep purge denied',()=>fixture(async({view,state})=>{
  Object.assign(state.entries[0],{can_edit:false,can_restore:true,can_purge:false});
  await view.owner.run(view.owner.library,async check=>{view.begin();const policy=await view.owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  view.selectSection('rotations');const entry=view.filtered()[0],row=view.rows.get(entry.id);view.select(entry);
  assert.equal(row.restore.disabled,false);assert.equal(row.purge.disabled,true);assert.equal(row.restore.textContent,'restore');
  const before=state.requests.length;await view.lifecycle('purge',[entry.id]);assert.equal(state.requests.length,before);
  assert.throws(()=>deletedRotationMetadata({...entry,can_restore:'true'}),{code:'stale_page'});
  assert.throws(()=>deletedRotationMetadata({...entry,can_purge:1}),{code:'stale_page'});
}));

test('Deleted headers display the author badge and date without the deleter name',()=>fixture(async({view,state})=>{
  state.entries[1].author=null;
  const first=state.entries[0],second=state.entries[1];first.author='Rotation author';first.author_accent='#f59e0b';first.deleted_by={name:'Deleting user',accent:null};second.deleted_utc=null;await view.owner.run(view.owner.library,async check=>{view.begin();const policy=await view.owner.client.ownedPolicy();view.commit(await view.prepare(policy,check),check);});
  const known=view.rows.get(first.id),unknown=view.rows.get(second.id);assert.equal(known.row.querySelector('.author-badge').getAttribute('aria-label'),'Rotation author');assert.ok(known.row.querySelector('[role="tooltip"]'));assert.equal(unknown.row.querySelector('.author-badge').title,undefined);assert.match(unknown.choice.getAttribute('aria-label'),/Unknown author/);assert.equal(unknown.row.querySelector('time').textContent,'deleted: date unavailable');assert.match(known.row.querySelector('time').textContent,/^deleted: /);assert.doesNotMatch(known.row.querySelector('time').textContent,/Deleting user/);assert.doesNotMatch(known.choice.getAttribute('aria-label'),/Deleting user/);
}));

test('Carousel clicks support Ctrl/Shift selection and only multi-selection exposes footer recovery controls',()=>fixture(async({view})=>{
  view.selectSection('rotations');const entries=view.filtered(),first=view.rows.get(entries[0].id),second=view.rows.get(entries[1].id),third=view.rows.get(entries[2].id);first.row.onclick(event(first.preview.querySelector('[data-occurrence]')));assert.deepEqual([...view.selection],[entries[0].id]);assert.equal(view.footer.hidden,true);
  third.row.onclick(event(third.row,{shiftKey:true}));assert.equal(view.selection.size,3);assert.equal(view.footer.hidden,false);assert.equal(first.restore.hidden,true);second.row.onclick(event(second.row,{ctrlKey:true}));assert.equal(view.selection.size,2);assert.equal(view.restore.textContent,'restore');view.selectSection('boards');assert.equal(view.selection.size,0);assert.equal(view.footer.hidden,true);
}));

test('Progressive payload retention stays bounded, reuses overlap and preserves offscreen metadata selection',()=>fixture(async({view,state})=>{
  view.selectSection('rotations');const entries=view.filtered();view.select(entries[0]);view.select(entries[35],{ctrlKey:true});await view.loadWindow(0);assert.equal(view.payloads.size,DELETED_ROTATION_WINDOW);assert.equal(state.requests.filter(row=>row.op==='rotation_get').length,24);await view.loadWindow(16);assert.equal(view.payloads.size,24);assert.equal(state.requests.filter(row=>row.op==='rotation_get').length,40);assert.equal(view.rows.get(entries[0].id).preview.children.length,0);assert.equal(view.rows.get(entries[0].id).row.getAttribute('aria-selected'),'true');assert.equal(view.selection.size,2);
}));

test('Keyboard range selection, Ctrl+A and End address metadata outside the first payload batch',()=>fixture(async({view})=>{
  view.selectSection('rotations');const entries=view.filtered(),first=view.rows.get(entries[0].id);view.select(entries[0]);view.key(event(first.choice,{key:'ArrowDown',shiftKey:true}));assert.equal(view.selection.size,2);view.key(event(first.choice,{key:'a',ctrlKey:true}));assert.equal(view.selection.size,40);view.key(event(first.choice,{key:'End'}));assert.deepEqual([...view.selection],[entries.at(-1).id]);await view.windowTask;assert.ok(view.payloads.has(entries.at(-1).id));
}));

test('Category switches retain current rows until the replacement payloads are ready, including empty categories',()=>fixture(async({view,state,folder,empty})=>{
  view.selectSection('rotations');const old=view.list.children[0];let release;state.hook=request=>request.op==='rotation_get'?new Promise(resolve=>release=resolve):null;const pending=view.selectCategory(folder);await deletedFlush();assert.equal(view.list.children[0],old);assert.equal(view.category,'');state.hook=null;release();await pending;assert.equal(view.category,folder);assert.equal(view.rows.size,20);assert.equal(view.payloads.size,8);await view.selectCategory(empty);assert.equal(view.rows.size,0);assert.equal(view.payloads.size,0);assert.equal(view.list.children[0].textContent,'no deleted rotations');
}));

test('Metadata pagination includes all records without loading their definitions eagerly',()=>fixture(async({view,state})=>{
  assert.equal(view.rows.size,125);assert.equal(state.requests.filter(row=>row.op==='rotation_items').length,2);assert.equal(state.requests.filter(row=>row.op==='rotation_get').length,8);
},125));

test('Restore captures selected metadata and preserves an unrelated editor draft without hydrating more definitions',()=>fixture(async({owner,view,state})=>{
  view.selectSection('rotations');const draft=owner.editorDraft,entries=view.filtered();view.select(entries[30]);view.select(entries[31],{ctrlKey:true});const gets=state.requests.filter(row=>row.op==='rotation_get').length;await view.lifecycle('restore');assert.deepEqual(state.requests.filter(row=>row.op==='execute').map(row=>row.arguments.identity),[entries[30].id,entries[31].id]);assert.equal(state.requests.filter(row=>row.op==='rotation_get').length,gets);assert.equal(owner.editorDraft,draft);assert.equal(owner.refreshes,1);assert.equal(view.payloads.size,0);assert.equal(view.scope,null);assert.equal(owner.library.querySelector('[data-status]').textContent,'');
}));

test('Purge is cancel-first and refreshes a committed reference-free receipt for the captured selection',()=>fixture(async({view,state,owner})=>{
  view.selectSection('rotations');const entries=view.filtered();view.select(entries[0]);let pending=view.lifecycle('purge');await deletedFlush();assert.ok(view.review.open);view.review.querySelector('footer').children.at(-1).click();await pending;assert.equal(state.executions,0);
  pending=view.lifecycle('purge');await deletedFlush();view.selection=new Set([entries[2].id]);view.review.querySelector('footer').children[0].click();await pending;assert.deepEqual(state.requests.filter(row=>row.op==='execute').map(row=>row.arguments.identity),[entries[0].id]);assert.equal(owner.refreshes,1);assert.equal(owner.library.querySelector('[data-error]').textContent,'');
}));

test('Unknown second batch outcome retains the exact original and stops remaining writes without replay',()=>fixture(async({view,state,client,owner})=>{
  view.selectSection('rotations');const entries=view.filtered();for(const [index,entry]of entries.slice(0,3).entries())view.select(entry,{ctrlKey:index>0});state.mode='unknown';state.failAt=2;await view.lifecycle('restore');assert.equal(state.executions,2);assert.equal(client.pending.phase,'unknown');assert.equal(client.pending.descriptor.arguments.identity,entries[1].id);assert.equal(view.payloads.size,0);assert.equal(owner.refreshes,0);await view.lifecycle('restore',[entries[2].id]);assert.equal(state.executions,2);assert.ok(owner.library.querySelector('[data-error]').textContent);
}));

test('Authority change after a committed member stops the remaining batch before another prepare',()=>fixture(async({view,state,owner})=>{
  view.selectSection('rotations');const entries=view.filtered();view.select(entries[0]);view.select(entries[1],{ctrlKey:true});state.hook=request=>{if(request.op==='policy'&&state.executions)state.revision='5';};await view.lifecycle('restore');assert.equal(state.executions,1);assert.equal(state.requests.filter(row=>row.op==='prepare').length,1);assert.equal(owner.invalidations,1);assert.equal(view.scope,null);
}));

test('Stale or inaccessible members fail the entire preflight before the first write',()=>fixture(async({view,state})=>{
  view.selectSection('rotations');const entries=view.filtered();view.select(entries[0]);view.select(entries[1],{ctrlKey:true});state.entries[1].revision='3';await view.lifecycle('restore');assert.equal(state.executions,0);assert.equal(state.requests.some(row=>row.op==='prepare'),false);assert.equal(view.scope,null);
}));

test('Denied row actions and cancelled role review cannot mutate another record',()=>fixture(async({view,state,owner})=>{
  view.selectSection('rotations');const entries=view.filtered();entries[0].can_edit=false;await view.lifecycle('restore',[entries[0].id]);assert.equal(state.executions,0);state.mode='role-cancel';await view.lifecycle('restore',[entries[1].id]);assert.equal(state.executions,0);assert.equal(owner.client.pending,null);
}));

test('Closing during confirmation retires the modal and selection without a purge',()=>fixture(async({view,owner,state})=>{
  view.selectSection('rotations');view.select(view.filtered()[0]);const pending=view.lifecycle('purge');await deletedFlush();const modal=view.review;owner.library.open=false;owner.epoch++;view.clear();await pending;assert.equal(modal.open,false);assert.equal(state.executions,0);assert.equal(view.scope,null);assert.equal(view.rows.size,0);assert.equal(view.payloads.size,0);
}));

test('Detached row actions and callbacks after refresh cannot select or recover a newer row',()=>fixture(async({view,state,initialize})=>{
  view.selectSection('rotations');const old=[...view.rows.values()][0],eventValue=event(old.restore);await initialize();view.selectSection('rotations');old.row.onclick(event(old.row));await old.restore.onclick(eventValue);assert.equal(state.executions,0);assert.equal(view.selection.size,0);
}));

test('Authority or malformed payload failures retire cached previews before adopting a scroll window',()=>fixture(async({view,state,owner})=>{
  view.selectSection('rotations');state.revision='5';await view.loadWindow(8);assert.equal(owner.invalidations,1);assert.equal(view.payloads.size,0);assert.equal(view.rows.size,0);
}));

test('Hidden/retired windows, modifier composition and repeated keys cannot drive Board paging or stale selection',()=>fixture(async({view,owner})=>{
  const entries=view.filtered(),first=view.rows.get(entries[0].id);view.select(entries[0]);assert.equal(view.selection.size,0);view.selectSection('rotations');for(const flags of [{isComposing:true},{repeat:true}])view.key(event(first.choice,{key:'End',...flags}));assert.equal(view.selection.size,0);owner.view='graphics';view.clear();view.key(event(first.choice,{key:'a',ctrlKey:true}));assert.equal(view.selection.size,0);
}));

test('Malformed newly reached payloads cannot enter a window or leave cached deleted pixels visible',()=>fixture(async({view,state,owner})=>{
  view.selectSection('rotations');state.entries[20].definition={...state.entries[20].definition,entries:[{id:deletedId(99),board:deletedId(98),message:{invalid:true},transition:null}]};await view.loadWindow(16);assert.equal(owner.invalidations,1);assert.equal(view.payloads.size,0);
}));

test('A retired held window cannot clear, invalidate or unlock a newly admitted view',()=>fixture(async({view,state,owner})=>{
  view.selectSection('rotations');const catalog=view.catalog,payloads=new Map(view.payloads);let release;state.hook=request=>request.op==='rotation_get'?new Promise(resolve=>release=resolve):null;const pending=view.loadWindow(16);await deletedFlush();owner.epoch++;view.clear();const freshScope={...catalog.scope},freshCatalog={...catalog,scope:freshScope};view.commit({epoch:view.epoch,catalog:freshCatalog,category:'',payloads},()=>{});const operation={};owner.workOwner=operation;owner.working=true;state.hook=null;release();await pending;assert.equal(owner.invalidations,0);assert.equal(view.scope,freshScope);assert.equal(view.payloads.size,8);assert.equal(owner.workOwner,operation);assert.equal(owner.working,true);
}));
