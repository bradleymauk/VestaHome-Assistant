import test from 'node:test';
import assert from 'node:assert/strict';
import {recordTabLoadFixture} from './record-tab-load-fixture.mjs';
import {withRecordDom,recordNode} from './record-test-dom.mjs';

async function fixture(document){
  const f=await recordTabLoadFixture(document,{saved:true,count:3});await f.admit();await f.view.selectSection('rotations');
  f.owner.names={normalize:name=>{if(!name.trim())throw {code:'invalid_library_name'};return name.trim();}};
  const editors=f.owner.getInlineEditors();
  // Form controls are a DOM boundary. Production attachment, retirement,
  // callbacks, row owners, policy reader, writer and receipts remain real.
  editors.createSaved=(item,row,kind)=>{
    const element=recordNode(),input=recordNode('input'),select=recordNode('select'),save=recordNode('button'),cancel=recordNode('button');
    input.value=item.name;input.select=()=>{};cancel.dataset.inlineCancel='';element.append(input,select,cancel,save);
    return {element,input,select,save,row,kind,identity:item.id,revision:item.revision,generation:f.owner.pageScope.generation,epoch:f.owner.epoch,session:f.owner.librarySession};
  };
  f.entry=f.view.filtered()[0];return f;
}

test('Saved rotation rows order trash/pencil/primary and hide single-row actions for a range',()=>withRecordDom(async document=>{
  const f=await fixture(document),record=f.view.rows.get(f.entry.id);
  assert.deepEqual(record.row.querySelector('.record-row-actions').children,[record.purge,record.edit,record.restore]);
  f.view.select(f.entry);f.view.select(f.view.filtered()[1],{shiftKey:true});
  for(const action of [record.purge,record.edit,record.restore])assert.equal(action.hidden,true);
  assert.equal(f.state.executions,0);
}));

test('Saved rotation action-button arrows navigate and extend the same selection without invoking actions',()=>withRecordDom(async document=>{
  const f=await fixture(document);f.view.select(f.entry);const action=f.view.rows.get(f.entry.id).edit;
  f.view.key({key:'ArrowDown',target:action,shiftKey:true,preventDefault(){},stopPropagation(){}});
  assert.equal(f.view.selection.size,2);assert.equal(f.state.executions,0);
}));

test('Saved rotation name search routes from actions without changing content and retires with metadata scope',()=>withRecordDom(async document=>{
  const f=await fixture(document);f.owner.names.key=text=>text.toUpperCase();
  const entries=f.view.filtered();entries[0].name='Alpha';entries[1].name='Beta';entries[2].name='Bravo';
  f.view.select(entries[0]);const action=f.view.rows.get(entries[0].id).edit;
  const key=(name,stamp)=>({key:name,timeStamp:stamp,target:action,preventDefault(){},stopPropagation(){}});
  f.view.key(key('b',1));assert.deepEqual([...f.view.selection],[entries[1].id]);
  f.view.key({...key('b',2),target:f.view.rows.get(entries[1].id).edit});assert.deepEqual([...f.view.selection],[entries[2].id]);
  assert.equal(f.state.executions,0);f.view.catalog={...f.view.catalog};
  f.view.key({...key('a',3),target:f.view.rows.get(entries[2].id).edit});assert.deepEqual([...f.view.selection],[entries[0].id]);
}));

test('Enter submits one Saved rotation metadata edit and retired key handlers cannot replay it',()=>withRecordDom(async document=>{
  const f=await fixture(document);await f.view.beginMetadataEdit(f.entry);const editing=f.owner.inlineSaved;editing.input.value='Saved with Enter';editing.select.value=f.folder;
  const event={key:'Enter',preventDefault(){},stopPropagation(){}};await editing.element.onkeydown(event);assert.equal(f.state.executions,1);assert.equal(f.owner.inlineSaved,null);
  await editing.element.onkeydown(event);assert.equal(f.state.executions,1);
}));

test('Saved rotation pencil captures name/category only, cancel writes nothing and save preserves its definition',()=>withRecordDom(async document=>{
  const f=await fixture(document),before=structuredClone(f.state.entries[0]);
  await f.view.beginMetadataEdit(f.entry);assert.equal(f.state.executions,0);
  let editing=f.owner.inlineSaved;assert.equal(editing.kind,'rotation');assert.equal(editing.row.hidden,true);
  editing.element.querySelector('[data-inline-cancel]').onclick();assert.equal(f.owner.inlineSaved,null);assert.equal(editing.row.hidden,false);
  await f.view.beginMetadataEdit(f.entry);editing=f.owner.inlineSaved;editing.input.value=' Renamed rotation ';editing.select.value=f.folder;
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,1);assert.equal(f.owner.inlineSaved,null);
  const after=f.state.entries.find(row=>row.id===f.entry.id);assert.equal(after.name,'Renamed rotation');assert.equal(after.category_id,f.folder);
  assert.deepEqual(after.definition,before.definition);assert.equal(after.private,before.private);assert.equal(after.created_utc,before.created_utc);
  assert.equal(f.owner.refreshes,1);
}));

for(const change of ['generation','authority','revision','session','denied'])test('Saved rotation metadata save refuses '+change+' before mutation',()=>withRecordDom(async document=>{
  const f=await fixture(document);await f.view.beginMetadataEdit(f.entry);const editing=f.owner.inlineSaved;editing.input.value='Must not write';
  if(change==='generation')f.state.generation++;if(change==='authority')f.state.revision='5';
  if(change==='revision')f.state.entries[0].revision='3';if(change==='session')f.owner.librarySession++;
  if(change==='denied')f.state.entries[0].can_edit=false;
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,0);
}));

test('An uncertain rotation metadata reply retires the draft and cannot resend it',()=>withRecordDom(async document=>{
  const f=await fixture(document);await f.view.beginMetadataEdit(f.entry);f.owner.inlineSaved.input.value='Uncertain edit';f.state.mode='unknown';f.state.failAt=1;
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,1);assert.equal(f.owner.inlineSaved,null);assert.equal(f.client.unresolved,true);
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,1);assert.ok(f.client.pending);
}));

test('Escape and deselecting a Saved rotation discard its entire unsaved draft',()=>withRecordDom(async document=>{
  const f=await fixture(document);
  await f.view.beginMetadataEdit(f.entry);let editing=f.owner.inlineSaved;
  editing.input.value='Discard on Escape';
  editing.element.onkeydown({key:'Escape',preventDefault(){},stopPropagation(){}});
  assert.equal(f.owner.inlineSaved,null);assert.equal(editing.input.value,'');assert.equal(editing.row.hidden,false);
  await f.view.beginMetadataEdit(f.entry);editing=f.owner.inlineSaved;editing.input.value='Discard on deselect';
  f.view.select(f.entry,{ctrlKey:true});assert.equal(f.owner.inlineSaved,null);assert.equal(f.view.selection.size,0);
  await f.view.beginMetadataEdit(f.entry);editing=f.owner.inlineSaved;
  f.view.select(f.view.filtered()[1]);assert.equal(f.owner.inlineSaved,null);assert.equal(editing.row.hidden,false);
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,0);
}));

test('Selection cannot cancel a submitted Saved rotation edit',()=>withRecordDom(async document=>{
  const f=await fixture(document);await f.view.beginMetadataEdit(f.entry);const editing=f.owner.inlineSaved;
  f.owner.working=true;f.view.select(f.view.filtered()[1]);assert.equal(f.owner.inlineSaved,editing);
  editing.element.onkeydown({key:'Escape',preventDefault(){},stopPropagation(){}});assert.equal(f.owner.inlineSaved,editing);
  f.owner.working=false;f.owner.closeInlineSaved(false);assert.equal(f.state.executions,0);
}));

test('Saved rotation double-click uses its primary owner, excludes controls/editors and ignores busy or retired rows',()=>withRecordDom(async document=>{
  const f=await fixture(document),record=f.view.rows.get(f.entry.id);let calls=0;
  f.owner.rotation.useSaved=async()=>{calls++;};
  await record.row.ondblclick({target:record.choice,stopPropagation(){}});assert.equal(calls,1);
  await record.row.ondblclick({target:record.edit,stopPropagation(){}});assert.equal(calls,1);
  f.owner.working=true;await record.row.ondblclick({target:record.row,stopPropagation(){}});f.owner.working=false;assert.equal(calls,1);
  await f.view.beginMetadataEdit(f.entry);await record.row.ondblclick({target:record.row,stopPropagation(){}});assert.equal(calls,1);
  f.owner.closeInlineSaved(false);f.view.clear();await record.row.ondblclick({target:record.row,stopPropagation(){}});assert.equal(calls,1);
}));
