import test from 'node:test';
import assert from 'node:assert/strict';
import {recordTabLoadFixture} from './record-tab-load-fixture.mjs';
import {withRecordDom,recordNode} from './record-test-dom.mjs';

import {rotationCategoryCreation} from '../../custom_components/vestahome/frontend/rotation-category-creation.js';

async function fixture(document,product=null){
  const f=await recordTabLoadFixture(document,{saved:true,count:3,product});
  for(const row of f.state.entries)row.kind='rotation';
  await f.admit();await f.view.selectSection('rotations');
  for(const row of f.view.rows.values())row.row.hidden=false;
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
  const event={key:'Enter',target:editing.input,preventDefault(){},stopPropagation(){}};await editing.element.onkeydown(event);assert.equal(f.state.executions,1);assert.equal(f.owner.inlineSaved,null);
  await editing.element.onkeydown(event);assert.equal(f.state.executions,1);
}));

test('Saved rotation pencil captures name/category only, cancel writes nothing and save preserves its definition',()=>withRecordDom(async document=>{
  const f=await fixture(document),before=structuredClone(f.state.entries[0]);
  await f.view.beginMetadataEdit(f.entry);assert.equal(f.state.executions,0);
  let editing=f.owner.inlineSaved;assert.equal(editing.kind,'rotation');assert.equal(editing.element.parentElement,editing.row);
  assert.ok(editing.select.options.some(option=>option.dataset.categoryAddSeparator===''));
  assert.ok(editing.select.options.some(option=>option.dataset.categoryAdd===''));
  editing.element.onkeydown({key:'Enter',target:editing.select,preventDefault(){assert.fail('Picker must own Enter');},stopPropagation(){}});
  editing.element.querySelector('[data-inline-cancel]').onclick();assert.equal(f.owner.inlineSaved,null);assert.equal(editing.row.hidden,false);
  await f.view.beginMetadataEdit(f.entry);editing=f.owner.inlineSaved;editing.input.value=' Renamed rotation ';editing.select.value=f.folder;
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,1);assert.equal(f.owner.inlineSaved,null);
  const [sent]=f.state.requests.filter(row=>row.op==='direct');
  assert.equal(sent.command,'rotation_rename');
  assert.deepEqual(sent.arguments,{identity:before.id,revision:before.revision,name:'Renamed rotation',category_id:f.folder});
  const after=f.state.entries.find(row=>row.id===f.entry.id);assert.equal(after.name,'Renamed rotation');assert.equal(after.category_id,f.folder);
  assert.deepEqual(after.definition,before.definition);assert.equal(after.private,before.private);assert.equal(after.created_utc,before.created_utc);
  assert.equal(f.owner.refreshes,0);
  assert.equal(f.view.rows.get(after.id).entry.name,after.name);
  assert.equal(f.view.rows.get(after.id).entry.category_id,after.category_id);
}));

for(const product of ['Flagship','Note'])test(product+' Saved rename never requests or transfers a definition and keeps the exact preview',()=>withRecordDom(async document=>{
  const f=await fixture(document,product);
  f.state.moveDelta=true;
  const entry=f.entry,preview=f.view.payloads.get(entry.id);
  assert.ok(preview?.definition);
  f.state.requests.length=0;
  await f.view.beginMetadataEdit(entry);
  f.owner.inlineSaved.input.value='Renamed';
  await f.owner.saveInlineSaved();
  const writes=f.state.requests.filter(row=>['prepare','execute','direct'].includes(row.op));
  assert.deepEqual(writes.map(request=>request.op),['direct']);
  assert.ok(writes[0].nonce);
  assert.equal(writes[0].policy_revision,f.state.revision);
  for(const request of writes){
    assert.equal(request.command,'rotation_rename');
    assert.equal(request.product??'Flagship',product);
    assert.deepEqual(request.arguments,{identity:entry.id,revision:entry.revision,name:'Renamed'});
  }
  assert.ok(f.state.requests.slice(f.state.requests.indexOf(writes[0])+1).some(row=>row.op==='policy'));
  assert.equal(f.state.requests.some(row=>['rotation_get','rotation_get_batch','rotation_items'].includes(row.op)),false);
  assert.equal(f.view.rows.get(entry.id).entry.name,'Renamed');
  assert.equal(f.view.payloads.get(entry.id)?.definition,preview.definition);
}));

test('Saved rotation Add verifies the new category and retains the unsaved edit',()=>withRecordDom(async document=>{
  const f=await fixture(document);
  f.owner.rotation.owner=f.owner;
  f.owner.names.key=name=>name.trim().toUpperCase();
  rotationCategoryCreation(f.owner.rotation).name=async()=> 'New inline folder';
  await f.view.beginMetadataEdit(f.entry);
  const edit=f.owner.inlineSaved;
  edit.input.value='Still a draft';
  const add=edit.select.options.find(option=>option.dataset.categoryAdd==='');
  edit.select.value=add.value;
  await edit.select.onchange();
  const folder=f.state.categories.find(row=>row.name==='New inline folder');
  assert.ok(folder);assert.equal(f.owner.inlineSaved,edit);assert.equal(edit.input.value,'Still a draft');
  assert.equal(edit.select.value,folder.id);assert.equal(f.state.executions,1);
  assert.equal(f.state.entries.find(row=>row.id===f.entry.id).name,f.entry.name);
  await f.owner.saveInlineSaved();
  assert.equal(f.state.executions,2);
  assert.equal(f.state.entries.find(row=>row.id===f.entry.id).category_id,folder.id);
}));

test('A category-only Saved Rotation edit uses the same revision-bound move as drag and preserves its definition',()=>withRecordDom(async document=>{
  const f=await fixture(document),before=structuredClone(f.state.entries[0]);
  await f.view.beginMetadataEdit(f.entry);
  f.owner.inlineSaved.select.value=f.folder;
  f.state.requests.length=0;
  await f.owner.saveInlineSaved();
  const sent=f.state.requests.filter(row=>row.op==='direct');
  assert.equal(sent.length,1);
  assert.equal(sent[0].command,'rotation_move');
  assert.deepEqual(sent[0].arguments,{identity:before.id,revision:before.revision,category_id:f.folder});
  const after=f.state.entries.find(row=>row.id===before.id);
  assert.equal(after.category_id,f.folder);
  assert.equal(after.name,before.name);
  assert.deepEqual(after.definition,before.definition);
  assert.equal(f.view.rows.get(after.id).entry.category_id,f.folder);
}));

test('Deferred visibility checks an open Saved Rotation edit as a Rotation',()=>withRecordDom(async document=>{
  const f=await fixture(document);
  f.state.entries.find(row=>row.id===f.entry.id).ownership={
    owner_group:null,creator_computer:null,lineage:f.entry.id,private:false,
  };
  await f.view.beginMetadataEdit(f.entry);
  const scope=f.owner.pageScope,epoch=f.owner.epoch,session=f.owner.librarySession;
  f.owner.pageEntries=[];
  const before=f.state.requests.length,policy=await f.client.ownedPolicy();
  await f.owner.validateDeferredVisibility({epoch,session,scope},policy);
  const requests=f.state.requests.slice(before).filter(row=>row.op!=='policy');
  assert.deepEqual(requests.map(row=>[row.op,row.identity]),[['rotation_metadata',f.entry.id]]);
}));

for(const change of ['generation','authority','revision','session','denied'])test('Saved rotation metadata save refuses '+change+' before mutation',()=>withRecordDom(async document=>{
  const f=await fixture(document);await f.view.beginMetadataEdit(f.entry);const editing=f.owner.inlineSaved;editing.input.value='Must not write';
  if(change==='generation')f.state.generation++;if(change==='authority')f.state.revision='5';
  if(change==='revision')f.state.entries[0].revision='3';if(change==='session')f.owner.librarySession++;
  if(change==='denied')f.state.entries[0].can_edit=false;
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,0);
}));

for(const product of ['Flagship','Note'])test(product+' Saved rotation revocation after commit retires the view without resending',()=>withRecordDom(async document=>{
  const f=await fixture(document,product);
  await f.view.beginMetadataEdit(f.entry);
  f.owner.inlineSaved.input.value='Committed before revocation';
  const mutate=f.client.mutate.bind(f.client);
  f.client.mutate=async(...args)=>{
    const result=await mutate(...args);
    f.state.revision=String(Number(f.state.revision)+1);
    return result;
  };
  await f.owner.saveInlineSaved();
  assert.equal(f.owner.inlineSaved,null);
  assert.equal(f.state.executions,1);
  assert.equal(f.client.unresolved,false);
  assert.equal(f.owner.invalidations,1);
  assert.equal(f.view.rows.size,0);
  assert.equal(f.view.payloads.size,0);
}));

test('A duplicate Saved rotation marks the row and name while retaining the draft',()=>withRecordDom(async document=>{
  const f=await fixture(document);await f.view.beginMetadataEdit(f.entry);
  const edit=f.owner.inlineSaved;edit.input.value='Taken';edit.select.value=f.folder;
  f.client.mutate=async()=>{throw {code:'duplicate_name'};};
  await f.owner.saveInlineSaved();
  assert.equal(f.owner.inlineSaved,edit);assert.equal(edit.select.value,f.folder);
  assert.equal(edit.input.getAttribute('aria-invalid'),'true');assert.equal(edit.element.dataset.invalid,'true');assert.equal(edit.duplicate,true);
  f.client.mutate=()=>assert.fail('An unchanged duplicate cannot submit again');
  await f.owner.saveInlineSaved();
  edit.input.value='Corrected';edit.input.oninput();
  assert.equal(edit.input.getAttribute('aria-invalid'),null);assert.equal(edit.element.dataset.invalid,undefined);
}));

test('An uncertain rotation metadata reply retires the draft and cannot resend it',()=>withRecordDom(async document=>{
  const f=await fixture(document);await f.view.beginMetadataEdit(f.entry);f.owner.inlineSaved.input.value='Uncertain edit';f.state.mode='unknown';f.state.failAt=1;
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,1);assert.equal(f.owner.inlineSaved,null);assert.equal(f.client.unresolved,true);
  await f.owner.saveInlineSaved();assert.equal(f.state.executions,1);assert.ok(f.client.pending);
}));

test('Escape and deselecting a Saved rotation discard its entire unsaved draft',()=>withRecordDom(async document=>{
  const f=await fixture(document);
  await f.view.beginMetadataEdit(f.entry);let editing=f.owner.inlineSaved;
  const {row,choice,preview}=f.view.rows.get(f.entry.id);choice.focused=false;
  const original=row.children.filter(child=>child!==editing.element);
  assert.equal(editing.element.parentElement,row);assert.equal(row.dataset.savedEditing,'');assert.ok(original.includes(preview));
  assert.ok([...editing.select.children].every(option=>!option.textContent.includes(' / ')));
  editing.input.value='Discard on Escape';
  editing.element.onkeydown({key:'Escape',preventDefault(){},stopPropagation(){}});
  assert.equal(f.owner.inlineSaved,null);assert.equal(editing.input.value,'');assert.equal(editing.row.hidden,false);
  assert.equal(choice.focused,true);assert.equal(row.dataset.savedEditing,undefined);assert.deepEqual(row.children,original);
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
