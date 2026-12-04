import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {historyRenderFixture,historyRenderId} from './history-render-fixture.mjs';
const fixture=action=>withRecordDom(async document=>{const f=historyRenderFixture(document);try{await action(f);}finally{f.cleanup();}});

test('typed Note History previews in both editors and loads only into Note',()=>fixture(async f=>{
  const {panel,host}=f;
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('A'))};
  f.adopt(page=>{page.entries[0].target_id='urn:vestahome:assistant-playground:note:v1';});
  panel.client.get=async (_scope,entry)=>({...entry,message:frame});
  await panel.select(panel.scope.entries[0]);
  assert.match(panel.q('[data-preview]').className,/history-note-frame/);
  assert.equal(host.children[0].querySelector('[data-row-action="load"]').disabled,true);
  let loaded;
  panel.readOnlyNote=true;
  panel.loadNoteFrame=value=>{loaded=value;return true;};
  panel.dialog.close=()=>{panel.dialog.open=false;};
  f.adopt();
  await panel.select(panel.scope.entries[0]);
  assert.equal(panel.q('[data-load]').disabled,false);
  panel.run=operation=>operation(()=>{});
  await panel.load();
  assert.equal(loaded,frame);
}));

test('Note History preserves Flagship previews, blocks use and clears the preview on product change',()=>fixture(async f=>{
  const {panel,host}=f;
  await panel.select(panel.scope.entries[0]);
  const flagshipRow=host.children[0];
  assert.equal(flagshipRow.querySelector('[data-row-action="load"]').disabled,false);
  panel.readOnlyNote=true;
  f.adopt();
  assert.equal(host.children.length,f.page.entries.length);
  assert.notEqual(host.children[0],flagshipRow);
  assert.equal(panel.preview,null);
  const noteRow=host.children[0];
  const load=noteRow.querySelector('[data-row-action="load"]');
  assert.equal(load.disabled,true);
  await panel.select(panel.scope.entries[0]);
  assert.equal(panel.q('[data-detail]').hidden,false);
  assert.equal(panel.q('[data-load]').disabled,true);
  const before=f.reads.length;
  await panel.load();
  await load.onclick({stopPropagation(){}});
  assert.equal(f.reads.length,before);
  assert.equal(f.writes.length,0);
  panel.readOnlyNote=false;
  f.adopt();
  assert.equal(panel.preview,null);
  assert.equal(host.children[0].querySelector('[data-row-action="load"]').disabled,false);
}));

test('History Ctrl-toggle back to one record shows that remaining record author and capture date',()=>fixture(async f=>{
  f.adopt(page=>{page.entries[0].author='First author';page.entries[1].author='Second author';});
  const [first,second]=f.panel.scope.entries;await f.panel.select(first);await f.panel.select(second,{ctrlKey:true});await f.panel.select(second,{ctrlKey:true});
  assert.equal(f.panel.selected.id,first.id);assert.equal(f.panel.q('[data-preview]').querySelector('.author-preview').getAttribute('aria-label'),'First author');assert.equal(f.writes.length,0);
}));

test('History background insertion preserves surviving rows, selected preview, focus and both scroll axes',()=>fixture(async f=>{
  const {panel,host,root}=f,selected=panel.scope.entries[12];await panel.select(selected);
  const rows=[...host.children],preview=panel.q('[data-detail]'),focused=rows[12].querySelector('[data-row-action="load"]');
  root.activeElement=focused;host.scrollTop=345;host.scrollLeft=19;const before=f.stats();
  f.adopt(page=>{page.entries.unshift({...page.entries[0],id:historyRenderId(90),identity:historyRenderId(90)});page.entries.pop();});
  assert.equal(host.children[13],rows[12]);assert.equal(root.activeElement,focused);assert.equal(host.scrollTop,345);assert.equal(host.scrollLeft,19);assert.equal(preview.parentElement,rows[12]);assert.equal(preview.hidden,false);assert.equal(panel.selected.id,selected.id);
  assert.equal(f.stats().paints-before.paints,1);assert.equal(f.writes.length,0);
}));

test('Unchanged History adoption allocates and paints nothing and bounds its retained rows',()=>fixture(async f=>{
  const rows=[...f.host.children],before=f.stats();for(let i=0;i<20;i++)f.adopt();
  assert.deepEqual(f.stats(),before);assert.ok(f.host.children.every((row,index)=>row===rows[index]));assert.equal(f.panel.historyRows.size,30);
}));

test('Reused History actions, keyboard indexes and hover readers use the new verified scope',()=>fixture(async f=>{
  const row=f.host.children[5];f.adopt(page=>page.entries.reverse());
  const entry=f.panel.scope.entries.find(entry=>entry.id===row.dataset.identity),calls=[];
  f.panel.select=async(value,event)=>{calls.push({value,event});f.panel.selected=value;f.panel.preview={};};f.panel.load=()=>calls.push('load');
  await row.querySelector('[data-row-action="load"]').onclick({stopPropagation(){}});assert.equal(calls[0].value,entry);assert.equal(calls[1],'load');
  let captured;f.panel.key=(_event,value,index)=>captured={value,index};row.querySelector('[data-history-select]').onkeydown({});assert.equal(captured.index,24);assert.equal(captured.value,entry);
  const binding=f.hoverReads.find(item=>item.row===row.querySelector('[data-history-select]'));assert.equal(binding.valid(),true);await binding.read();assert.equal(f.reads.at(-1).scope,f.panel.scope);assert.equal(f.reads.at(-1).entry,entry);
}));

test('History metadata or authority changes invalidate rows and selected previews instead of reusing stale state',()=>fixture(async f=>{
  await f.panel.select(f.panel.scope.entries[2]);const row=f.host.children[2];
  f.adopt(page=>page.entries[2].author_accent='#FF8000');assert.notEqual(f.host.children[2],row);assert.equal(f.panel.preview,null);
  const old=[...f.host.children];f.panel.client.generation++;f.adopt();assert.ok(f.host.children.every((row,index)=>row!==old[index]));assert.equal(f.panel.historyRows.size,30);
  const binding=f.hoverReads.find(item=>item.row===old[0].querySelector('[data-history-select]'));assert.equal(binding.valid(),false);assert.equal(f.writes.length,0);
}));

test('Retired History handlers and hover validity cannot act after replacement or authority retirement',()=>withRecordDom(async document=>{
  let cases=0;
  for(const mode of ['removed','metadata','store','epoch','generation','connection','closed','disconnected']){
    const f=historyRenderFixture(document,4);
    try{
      const row=f.host.children[0],choice=row.querySelector('[data-history-select]'),binding=f.hoverReads.find(item=>item.row===choice),calls=[];
      f.panel.select=()=>calls.push('select');f.panel.key=()=>calls.push('key');f.panel.ask=()=>calls.push('delete');f.panel.load=()=>calls.push('load');
      if(mode==='removed')f.adopt(page=>page.entries.shift());if(mode==='metadata')f.adopt(page=>page.entries[0].target_name='Changed');if(mode==='store')f.adopt(page=>page.store_id=historyRenderId(900));
      if(mode==='epoch')f.panel.epoch++;if(mode==='generation')f.panel.client.generation++;if(mode==='connection')f.panel.workspace._hass.connection={connected:true};if(mode==='closed')f.panel.dialog.open=false;if(mode==='disconnected')f.panel.workspace.isConnected=false;
      choice.onclick({});cases++;choice.onkeydown({key:'Delete'});cases++;
      for(const action of row.querySelectorAll('[data-row-action]')){await action.onclick({stopPropagation(){}});cases++;}
      assert.equal(binding.valid(),false,mode);cases++;assert.deepEqual(calls,[],mode);assert.equal(f.writes.length,0,mode);
    }finally{f.cleanup();}
  }
  assert.equal(cases,40);
}));

test('Retained History rows do not accumulate hover bindings through repeated updates',()=>fixture(async f=>{
  const count=f.hoverReads.length;for(let i=0;i<50;i++)f.adopt();assert.equal(f.hoverReads.length,count);
  f.panel.readFailed(new Error('synthetic read failure'));assert.equal(f.panel.historyRows,null);assert.equal(f.host.children.length,0);assert.match(f.panel.q('[data-notice]').textContent,/History unavailable/);
}));

test('In-place History metadata changes and display changes cannot retain a stale preview or target cue',()=>fixture(async f=>{
  await f.panel.select(f.panel.scope.entries[0]);const before=f.host.children[0];
  f.panel.scope.entries[0].author='Changed in place';f.panel.adopt(f.panel.scope,{retain:true});f.panel.controls();
  assert.notEqual(f.host.children[0],before);assert.equal(f.panel.preview,null);assert.equal(f.panel.q('[data-detail]').hidden,true);
  const rows=[...f.host.children];f.panel.metadata.display.S='Updated glyph';f.adopt();assert.ok(f.host.children.every((row,index)=>row!==rows[index]));
}));
