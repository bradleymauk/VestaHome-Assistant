import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {deletedFixture} from './deleted-rotation-fixture.mjs';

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
