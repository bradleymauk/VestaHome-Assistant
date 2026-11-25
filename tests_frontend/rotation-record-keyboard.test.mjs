import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {deletedFixture,deletedFlush} from './deleted-rotation-fixture.mjs';

const key=(target,name,flags={})=>({target,key:name,preventDefault(){this.prevented=true;},stopPropagation(){},...flags});
for(const saved of [false,true])test(`${saved?'Saved':'Deleted'} rotation Shift+Arrow starts at focused row and repeats without losing its anchor`,()=>withRecordDom(async document=>{
  const {view,owner,state,initialize}=await deletedFixture(document,12);
  if(saved){owner.view='saved';for(const entry of state.entries){entry.trashed=false;entry.deleted_utc=null;}}
  await initialize();await view.selectSection('rotations');
  const entries=view.filtered(),rows=entries.map(entry=>view.rows.get(entry.id));
  view.key(key(rows[0].choice,'ArrowDown',{shiftKey:true}));
  assert.deepEqual([...view.selection],entries.slice(0,2).map(entry=>entry.id));
  for(let index=1;index<5;index++)view.key(key(rows[index].choice,'ArrowDown',{shiftKey:true,repeat:true}));
  assert.deepEqual([...view.selection],entries.slice(0,6).map(entry=>entry.id));
  assert.equal(view.anchor,entries[0].id);assert.equal(rows[5].choice.focused,true);
  view.key(key(rows[5].choice,'ArrowUp',{shiftKey:true,repeat:true}));
  assert.deepEqual([...view.selection],entries.slice(0,5).map(entry=>entry.id));
  assert.equal(rows[4].choice.focused,true);
  const selected=[...view.selection];
  for(const flags of [{isComposing:true},{keyCode:229},{altKey:true}])view.key(key(rows[4].choice,'ArrowDown',{shiftKey:true,...flags}));
  assert.deepEqual([...view.selection],selected);
  let actions=0;view.lifecycle=()=>actions++;
  view.key(key(rows[4].choice,'Delete',{repeat:true}));assert.equal(actions,0);
}));

test('Rotation keyboard range filters denied records while retaining preview-only access',()=>withRecordDom(async document=>{
  const {view,state,initialize}=await deletedFixture(document,5);
  Object.assign(state.entries[1],{can_edit:false,can_restore:false,can_purge:false});
  await initialize();await view.selectSection('rotations');const entries=view.filtered();
  view.key(key(view.rows.get(entries[0].id).choice,'End',{shiftKey:true}));
  assert.equal(view.selection.has(entries[1].id),false);assert.equal(view.selection.size,4);
  view.select(entries[1]);assert.deepEqual([...view.selection],[entries[1].id]);
  assert.equal(view.restore.disabled,true);assert.equal(view.purge.disabled,true);
}));

for(const saved of [false,true])test(`${saved?'Saved':'Deleted'} rotation padding/category/preview clicks establish the row keyboard caret`,()=>withRecordDom(async document=>{
  const {view,owner,state,initialize}=await deletedFixture(document,40);
  if(saved){owner.view='saved';for(const entry of state.entries){entry.trashed=false;entry.deleted_utc=null;}}
  await initialize();await view.selectSection('rotations');const entries=view.filtered(),record=view.rows.get(entries[3].id);
  for(const target of [record.row,record.row.querySelector('.record-row-category'),record.preview]){
    record.choice.focused=false;record.row.onclick({target});assert.equal(record.choice.focused,true);
    assert.equal(record.choice.tabIndex,0);assert.equal(view.rows.get(entries[0].id).choice.tabIndex,-1);
    view.key(key(record.choice,'ArrowDown',{shiftKey:true}));assert.deepEqual([...view.selection],entries.slice(3,5).map(row=>row.id));
  }
  record.choice.focused=false;record.row.onclick({target:record.purge});assert.equal(record.choice.focused,false);
  const input=recordNode('input');record.preview.append(input);record.row.onclick({target:input});assert.equal(record.choice.focused,false);
  // Nonempty preview cells select their containing rotation, independently of
  // carousel arrows and without requiring the user to click its title first.
  const occurrence=record.carousel.items.children[0];occurrence.onclick();assert.equal(record.choice.focused,true);
  assert.deepEqual([...view.selection],[entries[3].id]);
  view.key(key(record.choice,'ArrowDown',{ctrlKey:true}));assert.deepEqual([...view.selection],[entries[3].id]);
  assert.equal(view.rows.get(entries[4].id).choice.tabIndex,0);assert.equal(record.choice.tabIndex,-1);
  for(let index=3;index<32;index++)view.key(key(view.rows.get(entries[index].id).choice,'ArrowDown',{shiftKey:true,repeat:true}));
  await deletedFlush();await view.windowTask;
  assert.equal(view.selection.size,30);assert.ok(view.payloads.has(entries[32].id));
  assert.ok(view.rows.get(entries[32].id).carousel.items.children.length>0);assert.equal(state.executions,0);
}));

test('A loaded retained empty rotation is labeled distinctly from an unread preview',()=>withRecordDom(async document=>{
  const {view,state,initialize}=await deletedFixture(document,40);state.entries[0].definition={...state.entries[0].definition,entries:[]};
  await initialize();await view.selectSection('rotations');const entries=view.filtered(),empty=view.rows.get(entries[0].id),deferred=view.rows.get(entries[30].id);
  assert.equal(empty.preview.getAttribute('aria-label'),null);assert.equal(empty.preview.querySelector('.rotation-empty').textContent,'no boards included');
  assert.ok(deferred.preview.getAttribute('aria-label'));assert.equal(deferred.preview.querySelector('.rotation-empty'),null);
}));
