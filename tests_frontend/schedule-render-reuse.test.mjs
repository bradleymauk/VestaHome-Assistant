import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {scheduleRenderFixture} from './schedule-render-fixture.mjs';
import {ownScheduleCancel} from '../custom_components/vestahome/frontend/schedule-panel.js';

const fixture=action=>withRecordDom(async document=>{const f=scheduleRenderFixture(document);try{await action(f);}finally{f.cleanup();}});
const choice=row=>row.querySelector('.schedule-select');
const action=(row,kind)=>row.querySelector(`[data-schedule-action="${kind}"]`);
const deferred=()=>{let resolve;return {promise:new Promise(yes=>{resolve=yes;}),resolve};};

test('Unchanged connected Schedule still allocates and paints nothing',()=>fixture(async f=>{
  await f.select();const before=f.stats(),page=f.panel.page,preview=f.host.querySelector('.schedule-inline-preview');
  f.panel.adopt(structuredClone(page));assert.equal(f.panel.page,page);assert.deepEqual(f.stats(),before);assert.equal(f.host.querySelector('.schedule-inline-preview'),preview);
}));

test('One changed row retains every wrapper/action and the unchanged selected preview, focus and scroll',()=>fixture(async f=>{
  await f.select();const rows=[...f.host.children],button=action(rows[0],'edit'),preview=f.host.querySelector('.schedule-inline-preview'),before=f.stats();
  f.root.activeElement=button;f.host.scrollTop=235;f.host.scrollLeft=19;
  f.adopt(page=>{page.entries[0].state='missed';page.entries[0].revision++;});
  assert.equal(f.stats().created-before.created,18);assert.equal(f.stats().paints-before.paints,1);
  assert.ok(f.host.children.every((row,index)=>row===rows[index]));assert.equal(action(rows[0],'edit'),button);
  assert.equal(f.host.querySelector('.schedule-inline-preview'),preview);assert.equal(f.root.activeElement,button);assert.equal(f.host.scrollTop,235);assert.equal(f.host.scrollLeft,19);
  assert.equal(f.panel.selectedId,f.page.entries.at(-1).id);assert.equal(f.panel.scheduleRows.size,32);
}));

test('Cancellation selection retains only surviving eligible schedules and its eligible anchor',()=>fixture(async f=>{
  const ids=f.page.entries.slice(0,4).map(row=>row.id);f.panel.cancelSelection=new Set(ids);f.panel.cancelAnchor=ids[3];
  f.adopt(page=>{page.entries[0].can_cancel=false;page.entries[1].state='claimed';page.entries.splice(2,1);});
  assert.deepEqual([...f.panel.cancelSelection],[ids[3]]);assert.equal(f.panel.cancelAnchor,ids[3]);assert.equal(f.panel.bulkCancel.hidden,true);
  f.adopt(page=>{page.entries.find(row=>row.id===ids[3]).can_cancel=false;});assert.equal(f.panel.cancelSelection.size,0);assert.equal(f.panel.cancelAnchor,null);
}));

test('In-place metadata changes cannot bypass permission and preview invalidation on the unchanged-page path',()=>fixture(async f=>{
  await f.select(0);f.panel.cancelSelection=new Set([f.panel.page.entries[0].id]);
  f.panel.page.entries[0].state='claimed';f.panel.adopt(f.panel.page);f.panel.controls();
  assert.equal(action(f.host.children[0],'delete').disabled,true);assert.equal(action(f.host.children[0],'edit').disabled,true);
  assert.equal(f.panel.cancelSelection.size,0);assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
}));

test('Changed focused author metadata falls back to the retained selection button without scrolling',()=>fixture(async f=>{
  const row=f.host.children[0];f.root.activeElement=row.querySelector('.author-badge');f.host.scrollTop=235;f.host.scrollLeft=19;
  f.adopt(page=>{page.entries[0].author='<New author>';page.entries[0].author_accent='#22C55E';});
  assert.equal(f.root.activeElement,choice(row));assert.equal(choice(row).querySelector('.author-badge').getAttribute('aria-label'),'<New author>');
  assert.equal(f.host.scrollTop,235);assert.equal(f.host.scrollLeft,19);
}));

test('Remaining multi-selection hides row actions and the retained preview without losing it',()=>fixture(async f=>{
  await f.select();const preview=f.host.querySelector('.schedule-inline-preview'),ids=f.page.entries.slice(-2).map(row=>row.id);
  f.panel.cancelSelection=new Set(ids);f.panel.cancelAnchor=ids[0];f.adopt();
  assert.deepEqual([...f.panel.cancelSelection],ids);assert.equal(f.panel.bulkCancel.hidden,false);assert.equal(preview.hidden,true);
  assert.ok(f.host.children.every(row=>row.querySelector('.schedule-actions').hidden));
  f.panel.cancelSelection=new Set([ids[1]]);f.panel.syncCancelSelection();assert.equal(preview.hidden,false);assert.equal(f.host.querySelector('.schedule-inline-preview'),preview);
}));

test('Ctrl-click adds to the ordinary selection and shrinking reads only the surviving preview',()=>fixture(async f=>{
  await f.select(0);
  const [a,b]=f.host.children,old=a.querySelector('.schedule-inline-preview');
  await choice(b).onclick({ctrlKey:true});
  assert.deepEqual([...f.panel.cancelSelection],[a.dataset.identity,b.dataset.identity]);
  assert.equal(old.hidden,true);assert.equal(choice(a).getAttribute('aria-expanded'),'false');
  await choice(a).onclick({ctrlKey:true});
  assert.equal(a.querySelector('.schedule-inline-preview'),null);
  assert.equal(choice(a).getAttribute('aria-selected'),'false');
  assert.equal(choice(b).getAttribute('aria-selected'),'true');
  assert.equal(choice(b).getAttribute('aria-expanded'),'true');
  assert.equal(f.reads.at(-1).id,b.dataset.identity);
  await choice(b).onclick({ctrlKey:true});
  assert.equal(choice(b).getAttribute('aria-selected'),'false');
  assert.equal(choice(b).getAttribute('aria-expanded'),'false');
  assert.deepEqual(f.writes,[]);
}));

test('Scheduled edit opens inside the schedule surface and clears the read-only preview',()=>fixture(async f=>{
  await f.select(0);
  const {panel,host}=f;
  host.after(panel.edit);
  panel.edit.show=()=>{panel.edit.open=true;};
  panel.edit.showModal=()=>assert.fail('Schedule editing must stay in the Schedule surface');
  panel.presentEditor();
  assert.equal(panel.edit.parentElement,panel.dialog);
  assert.equal(panel.edit.open,true);
  assert.equal(host.inert,true);
  assert.equal(host.querySelector('.schedule-inline-preview'),null);
  assert.equal(choice(host.children[0]).getAttribute('aria-expanded'),'false');
  ownScheduleCancel({preventDefault(){},stopPropagation(){}},panel.dialog,panel.edit,panel.confirm);
  assert.equal(panel.edit.open,false);
  assert.equal(panel.dialog.open,true);
  assert.deepEqual(f.writes,[]);
}));

test('Rapid Ctrl-click while a preview read is pending keeps selection and paints only the survivor',()=>fixture(async f=>{
  const [a,b]=f.host.children,original=f.panel.client.request,held=deferred(),started=deferred();
  f.panel.client.request=async request=>{if(request.id===a.dataset.identity){started.resolve();await held.promise;}return original(request);};
  const open=f.select(0);
  await started.promise;
  await choice(b).onclick({ctrlKey:true});
  assert.equal(f.panel.cancelSelection.size,2);
  const shrink=choice(a).onclick({ctrlKey:true});
  assert.equal(choice(a).getAttribute('aria-selected'),'false');
  assert.equal(choice(b).getAttribute('aria-selected'),'true');
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
  held.resolve();
  await Promise.all([open,shrink]);
  assert.equal(a.querySelector('.schedule-inline-preview'),null);
  assert.equal(choice(b).getAttribute('aria-expanded'),'true');
  assert.deepEqual(f.reads.map(read=>read.id),[a.dataset.identity,b.dataset.identity]);
  assert.deepEqual(f.writes,[]);
}));

test('Schedule edit marks the current row action only after a verified response',()=>fixture(async f=>{
  const {panel,host}=f,id=panel.page.entries[0].id;
  const definition={target_id:'target-a',local:'2027-01-01T12:00',repeat:'daily'};
  panel.page.connected=false;
  let adopted;
  panel.adopt=page=>{adopted=page;};
  panel.capture={id,definition,connection:panel.workspace._hass.connection,epoch:panel.epoch,scope:panel.page};
  panel.edit.open=true;
  panel.edit.querySelector=selector=>({value:definition[{'[data-target]':'target_id','[data-local]':'local','[data-repeat]':'repeat'}[selector]]});
  const response=deferred();
  panel.client.change=async request=>{f.writes.push(request);return response.promise;};
  const save=panel.save();
  assert.equal(panel.edit.open,true);
  assert.equal(action(host.children[0],'edit').dataset.savedFeedback,undefined);
  assert.equal(f.writes[0].op,'edit');
  const verified=structuredClone(panel.page);
  response.resolve(verified);
  await save;
  assert.equal(adopted,verified);
  assert.equal(panel.edit.open,false);
  assert.equal(action(host.children[0],'edit').dataset.savedFeedback,'');
  action(host.children[0],'edit').closest('dialog').listeners.get('close')();
}));

test('Four cancellation settlement preserves survivor preview, action focus and scroll through foreground cleanup',()=>fixture(async f=>{
  await f.select();const rows=[...f.host.children],button=action(rows.at(-1),'edit'),preview=f.host.querySelector('.schedule-inline-preview'),before=f.stats();
  f.root.activeElement=button;f.host.scrollTop=235;f.host.scrollLeft=19;
  await f.panel.cancelEntries(f.panel.page.entries.slice(0,4));
  assert.equal(f.host.children.length,28);assert.equal(f.stats().created,before.created);assert.equal(f.stats().paints,before.paints);
  assert.ok(f.host.children.every((row,index)=>row===rows[index+4]));assert.equal(f.host.querySelector('.schedule-inline-preview'),preview);
  assert.equal(f.root.activeElement,button);assert.equal(f.host.scrollTop,235);assert.equal(f.host.scrollLeft,19);
  assert.equal(f.writes.length,1);assert.equal(f.writes[0].op,'delete_selected');assert.equal(f.writes[0].entries.length,4);assert.equal(f.panel.scheduleRows.size,28);
}));

test('Single cancellation reviews the exact row, dismisses without writing and discards a stale review',()=>fixture(async f=>{
  const row=f.host.children[0],button=action(row,'delete'),id=f.panel.page.entries[0].id;
  f.adopt();button.onclick();assert.equal(f.panel.confirm.open,true);assert.equal(f.writes.length,0);
  f.panel.confirm.close();await f.panel.confirmChoice();assert.equal(f.writes.length,0);
  button.onclick();f.adopt(page=>{page.entries[0].revision++;});
  await f.panel.confirmChoice();assert.equal(f.writes.length,0);
  button.onclick();f.panel.page.entries[0].revision++;
  await f.panel.confirmChoice();assert.equal(f.writes.length,0);
  button.onclick();await f.panel.confirmChoice();await f.panel.confirmChoice();
  assert.equal(f.writes.length,1);assert.equal(f.writes[0].generation,'3');assert.equal(f.writes[0].id,id);
  const remaining=f.host.children[0],cancel=action(remaining,'delete');
  f.adopt(page=>{page.entries[0].can_cancel=false;page.entries[0].can_edit=false;});
  assert.equal(cancel.disabled,true);assert.equal(action(remaining,'edit').disabled,true);await cancel.onclick();assert.equal(f.writes.length,1);
  f.adopt(page=>{page.entries[0].can_cancel=true;page.entries[0].can_edit=true;page.entries[0].state='claimed';});
  assert.equal(cancel.disabled,true);await cancel.onclick();assert.equal(f.writes.length,1);
}));

test('Retimed-only permissions update current action semantics without replacing the focus target',()=>fixture(async f=>{
  const button=action(f.host.children[0],'edit');f.adopt(page=>{Object.assign(page.entries[0],{own_group:false,can_edit:false,can_retime:true});});
  assert.equal(action(f.host.children[0],'edit'),button);assert.equal(button.disabled,false);assert.equal(button.title,'Edit timing and target');
}));

test('A newly redacted selected row removes private preview and attribution, denies reads and writes',()=>fixture(async f=>{
  await f.select(0);const row=f.host.children[0],reads=f.reads.length;
  f.adopt(page=>{Object.assign(page.entries[0],{private:true,redacted:true,own_group:false,can_edit:false,can_cancel:false,creator_computer:null,author:null,author_accent:null});});
  assert.equal(f.host.children[0],row);assert.equal(row.querySelector('.schedule-inline-preview'),null);assert.equal(choice(row).querySelector('.author-badge'),null);
  assert.ok(choice(row).querySelector('[data-board-status="private"]'));assert.equal(action(row,'edit').disabled,true);assert.equal(action(row,'delete').disabled,true);
  await choice(row).onclick({});assert.equal(f.reads.length,reads);await action(row,'delete').onclick();assert.equal(f.writes.length,0);
}));

test('Opening a captured private schedule uses the same preview permission as selecting it',()=>fixture(async f=>{
  f.adopt(page=>{
    page.entries[0].private=true;
    Object.assign(page.entries[1],{private:true,redacted:true,creator_computer:null,author:null,author_accent:null});
  });
  const [allowed,redacted]=f.panel.page.entries;
  await f.panel.selectCapturedSchedule(allowed.id);
  assert.equal(f.reads.at(-1).id,allowed.id);
  assert.ok(f.host.children[0].querySelector('.schedule-inline-preview'));
  const reads=f.reads.length;
  await f.panel.selectCapturedSchedule(redacted.id);
  assert.equal(f.panel.selectedId,redacted.id);
  assert.equal(f.reads.length,reads);
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
}));

test('Target and display/special-bit changes cannot leave stale glyphs or preview pixels',()=>fixture(async f=>{
  await f.select();const before=f.stats().paints;f.adopt(page=>{page.targets[0].name='Workshop renamed';});
  assert.equal(f.stats().paints-before,16);assert.equal(f.host.children[0].querySelector('.schedule-device-bit').children[0].textContent,'W');
  f.panel.workspace.capabilities.display.W='Changed';f.panel.adopt(structuredClone(f.panel.page));
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);assert.equal(f.host.children[0].querySelector('.schedule-device-bit').children[0].textContent,'Changed');
  await f.select();f.panel.workspace.specialBit='Degree';f.panel.adopt(structuredClone(f.panel.page));assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
}));

test('A revised selected schedule retires the prior preview until an explicit verified read',()=>fixture(async f=>{
  await f.select();const preview=f.host.querySelector('.schedule-inline-preview');f.adopt(page=>{page.entries.at(-1).revision++;});
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);assert.equal(choice(f.host.children.at(-1)).getAttribute('aria-expanded'),'false');
  await f.select();assert.notEqual(f.host.querySelector('.schedule-inline-preview'),preview);assert.equal(f.reads.at(-1).generation,'2');
}));

test('Reordering rows rebinds keyboard indices without changing selected identity',()=>fixture(async f=>{
  await f.select();const selected=f.panel.selectedId,last=f.host.children.at(-1);f.adopt(page=>{page.entries.unshift(page.entries.pop());});
  assert.equal(f.host.children[0],last);assert.equal(f.panel.selectedId,selected);
  const label=choice(last);label.onkeydown({target:label,currentTarget:label,key:'ArrowDown',ctrlKey:true,preventDefault(){}});
  assert.equal(f.root.activeElement,choice(f.host.children[1]));
}));

test('Removing a focused schedule selects a nearby surviving schedule without changing scroll',()=>fixture(async f=>{
  await f.select(5);f.root.activeElement=action(f.host.children[5],'delete');f.host.scrollTop=235;
  f.adopt(page=>{page.entries.splice(5,1);});assert.equal(f.panel.selectedId,f.page.entries[6].id);assert.equal(f.host.scrollTop,235);
  assert.equal(f.root.activeElement,action(f.host.children[5],'delete'));
}));

test('New policy, store, epoch or connection cannot reuse the prior protected row context',()=>fixture(async f=>{
  for(const change of [page=>{page.policy_revision='2';},page=>{page.store_id=f.page.executor;},page=>{page.executor=f.page.collection;},()=>{f.panel.epoch++;},()=>{f.panel.workspace._hass.connection={connected:true};}]){
    const previous=f.host.children[0];await f.select();f.adopt(change);assert.notEqual(f.host.children[0],previous);assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
  }
}));

test('Late preview replies cannot append or steal focus from a newer page selection',()=>fixture(async f=>{
  const pending=deferred();f.panel.client.request=()=>pending.promise;
  const row=f.host.children[0],reading=f.panel.selectEntry(f.panel.page.entries[0],row,choice(row));
  await Promise.resolve();f.adopt();f.panel.selectedId=f.panel.page.entries[1].id;const next=choice(f.host.children[1]);f.root.activeElement=next;
  pending.resolve({message:{bits:Array.from({length:6},()=>Array(22).fill('Blank'))}});await reading;
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);assert.equal(f.root.activeElement,next);
}));

test('Failure and disconnect release all row/preview records while retaining the pending original',()=>fixture(async f=>{
  await f.select();const receipt={operation:'synthetic-original'};f.panel.client.pending=receipt;f.panel.client.writer.pending=receipt;
  await f.panel.cancelEntries(f.panel.page.entries.slice(0,4));assert.equal(f.writes.length,0);
  f.panel.failRead({code:'schedules_unavailable'});assert.equal(f.panel.scheduleRows,null);assert.equal(f.host.children.length,0);assert.equal(f.panel.bulkCancel.hidden,true);
  assert.equal(f.panel.client.pending,receipt);assert.equal(f.panel.client.writer.pending,receipt);
  f.panel.adopt(structuredClone(f.page));f.panel.closeDisconnected();assert.equal(f.panel.scheduleRows,null);assert.equal(f.host.children.length,0);assert.equal(f.panel.client.pending,receipt);
}));

test('Not-ready and empty pages retire obsolete rows and cancellation selection safely',()=>fixture(async f=>{
  f.panel.cancelSelection=new Set(f.page.entries.slice(0,2).map(row=>row.id));f.adopt(page=>{page.state='uninitialized';page.entries=[];});
  assert.equal(f.panel.scheduleRows,null);assert.equal(f.host.children.length,0);assert.equal(f.panel.cancelSelection.size,0);
  f.panel.adopt({...structuredClone(f.page),entries:[]});assert.equal(f.panel.scheduleRows.size,0);assert.equal(f.host.children.length,0);
}));
