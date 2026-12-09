import test from 'node:test';
import assert from 'node:assert/strict';
import {SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {HistoryPanel} from '../../custom_components/vestahome/frontend/history-panel.js';
import {recordNavigationIndex} from '../../custom_components/vestahome/frontend/record-navigation.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {withRecordDom,recordNode} from './record-test-dom.mjs';

function schedule(){
  const panel=Object.create(SchedulePanel.prototype),nodes=new Map();panel.q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  panel.client={connected:true,pending:null};panel.workspace={capabilities:{display:{}},values:new Set(['B','Blank'])};panel.renderer=()=>{};panel.syncConnected=()=>{};panel.connectedWatch={resume(){}};
  panel.dialog={querySelectorAll:()=>panel.q('[data-rows]').querySelectorAll('.schedule-select')};
  panel.edit={open:false};
  panel.page={state:'ready',connected:true,store_id:'store',generation:'1',policy_revision:'1',targets:[{id:'target',name:'Board'}],entries:[]};
  panel.page.entries=Array.from({length:8},(_,index)=>({id:String(index),target_id:'target',local:'2030-01-02T03:04',zone:'UTC',repeat:'weekly',state:index===1?'missed':'active',reason:index===1?'late':'',redacted:index===7,can_retime:index===1,can_edit:index!==1&&index!==7,can_cancel:index!==7}));
  const page=panel.page;panel.page=null;panel.adopt(page);return panel;
}
const key=(choice,name,extra={})=>({key:name,target:choice,currentTarget:choice,preventDefault(){this.prevented=true;},...extra});

test('Shared record navigation clamps page and boundary keys without wrapping or accepting commands',()=>{
  assert.equal(recordNavigationIndex('PageDown',2,8,4),6);assert.equal(recordNavigationIndex('PageDown',6,8,4),7);assert.equal(recordNavigationIndex('PageUp',2,8,4),0);assert.equal(recordNavigationIndex('ArrowUp',0,8),0);assert.equal(recordNavigationIndex('End',1,8),7);assert.equal(recordNavigationIndex('Home',7,8),0);assert.equal(recordNavigationIndex('Enter',1,8),null);assert.equal(recordNavigationIndex('Home',0,0),null);
});
test('Connected Schedule uses WPF row actions and separates edit permission from cancellation',()=>withRecordDom(()=>{
  const panel=schedule(),rows=panel.q('[data-rows]').children;
  assert.equal(rows[0].querySelector('.schedule-select').getAttribute('role'),'option');
  assert.ok(rows[0].querySelector('.schedule-device-bit'));
  assert.doesNotMatch(rows[0].className,/schedule-row-error/);
  assert.match(rows[1].className,/schedule-row-error/);
  assert.deepEqual(rows[0].querySelector('.schedule-actions').children.map(button=>button.dataset.scheduleAction),['edit','delete']);
  const edit=rows[1].querySelector('[data-schedule-action="edit"]');
  assert.equal(edit.textContent,'edit schedule');
  assert.equal(edit.disabled,false);
  assert.equal(edit.title,'Edit timing and target');
  assert.equal(rows[1].querySelector('[data-schedule-action="delete"]').disabled,false);
  assert.equal(rows[1].querySelector('.schedule-reason').parentElement,rows[1].querySelector('.record-row-metadata'));
  assert.equal(rows[1].querySelector('.schedule-device-bit').getAttribute('aria-hidden'),'true');
  assert(rows[1].querySelector('[data-board-status="synced"]'));
  assert.equal(rows[0].querySelector('[data-schedule-action="delete"]').getAttribute('aria-label'),UI_LABELS.CancelPublish+': 2030-01-02T03:04');
  assert(rows[7].querySelector('.schedule-actions').children.every(button=>button.disabled));
  const captures=[];panel.dialog.open=true;panel.run=action=>action();panel.beginEdit=capture=>captures.push(capture);
  panel.client.request=()=>assert.fail('Retime fetched captured content');
  edit.click();
  assert.deepEqual(captures,[{id:'1',timingOnly:true,definition:{target_id:'target',local:'2030-01-02T03:04',repeat:'weekly'}}]);
}));
test('Schedule page keys select through the point-read owner; modified arrows move focus only',()=>withRecordDom(()=>{
  const panel=schedule(),rows=panel.q('[data-rows]').children,choice=rows[0].querySelector('.schedule-select'),reads=[];panel.selectEntry=entry=>reads.push(entry.id);
  panel.key(key(choice,'PageDown'),panel.page.entries[0],0);assert.deepEqual(reads,['5']);assert.equal(rows[5].querySelector('.schedule-select').focused,true);
  panel.key(key(choice,'End',{ctrlKey:true}),panel.page.entries[0],0);assert.equal(reads.length,1);assert.equal(rows[7].querySelector('.schedule-select').focused,true);
  assert.equal(rows.filter(row=>row.querySelector('.schedule-select').tabIndex===0).length,1);
}));
test('Schedule Delete and row button open the same single cancellation review',()=>withRecordDom(()=>{
  const panel=schedule(),calls=[],row=panel.q('[data-rows]').children[0],choice=row.querySelector('.schedule-select');
  panel.ask=(op,entry)=>calls.push([op,entry.id]);panel.cancelEntries=()=>assert.fail('Wrote without review');
  for(const extra of [{isComposing:true},{altKey:true},{repeat:true},{defaultPrevented:true}])panel.key(key(choice,'Delete',extra),panel.page.entries[0],0);
  panel.key(key(choice,'Delete'),panel.page.entries[7],7);assert.equal(calls.length,0);
  panel.key(key(choice,'Delete'),panel.page.entries[0],0);
  row.querySelector('[data-schedule-action="delete"]').onclick();
  assert.deepEqual(calls,[['delete','0'],['delete','0']]);panel.client.pending={};panel.key(key(choice,'Delete'),panel.page.entries[0],0);assert.equal(calls.length,2);
}));

test('Schedule action-button arrows use the same bounded selection and never activate the button',()=>withRecordDom(async()=>{
  const panel=schedule(),rows=panel.q('[data-rows]').children,action=rows[0].querySelector('[data-schedule-action="edit"]');let selected;
  panel.selectEntry=async entry=>{selected=entry.id;};
  await rows[0].onkeydown(key(action,'ArrowDown',{currentTarget:rows[0]}));assert.equal(selected,'1');assert.equal(rows[1].querySelector('.schedule-select').focused,true);
}));
test('Scheduled Shift range and Select All skip entries without cancellation permission',()=>withRecordDom(()=>{
  const panel=schedule(),entries=panel.page.entries,choices=panel.q('[data-rows]').querySelectorAll('.schedule-select');
  panel.cancelSelection=new Set();panel.selectedId=entries[1].id;entries[3].can_cancel=false;
  panel.toggleCancellation(entries[4],{shiftKey:true});
  assert.deepEqual([...panel.cancelSelection],['1','2','4']);
  panel.key(key(choices[4],'ArrowDown',{shiftKey:true}),entries[4],4);
  assert.deepEqual([...panel.cancelSelection],['1','2','4','5']);
  panel.key(key(choices[5],'a',{ctrlKey:true}),entries[5],5);
  assert.deepEqual([...panel.cancelSelection],['0','1','2','4','5','6']);
}));
test('Private Schedule selection changes focus/selection without fetching or revealing content',()=>withRecordDom(()=>{
  const panel=schedule(),row=panel.q('[data-rows]').children[7],choice=row.querySelector('.schedule-select');panel.client.request=()=>assert.fail('Private row fetched content');panel.run=()=>assert.fail('Private row admitted content');
  panel.selectEntry(panel.page.entries[7],row,choice);assert.equal(panel.selectedId,'7');assert.equal(choice.getAttribute('aria-selected'),'true');assert.equal(choice.focused,true);assert.equal(row.querySelector('.schedule-inline-preview'),null);
}));
test('Schedule metadata replacement retains selected identity, then focuses its adjacent survivor after removal',()=>withRecordDom(()=>{
  const panel=schedule();panel.selectedId='3';panel.adopt({...panel.page,generation:'2'});assert.equal(panel.refreshFocus().getAttribute('aria-selected'),'true');
  panel.adopt({...panel.page,generation:'3',entries:panel.page.entries.filter(entry=>entry.id!=='3')});assert.equal(panel.selectedId,'4');assert.equal(panel.refreshFocus().getAttribute('aria-selected'),'true');
}));
test('History supports Command selection and page navigation without triggering a publication',()=>withRecordDom(()=>{
  const host=recordNode(),entries=Array.from({length:8},(_,index)=>({id:String(index)}));for(const entry of entries){const row=recordNode(),choice=recordNode('button');choice.dataset.historySelect='';row.append(choice);host.append(row);}
  const panel=Object.create(HistoryPanel.prototype);panel.scope={entries};panel.q=()=>host;panel.clear=()=>{};panel.controls=()=>{};const selects=[];panel.select=(entry,event)=>selects.push([entry.id,event]);const choice=host.children[0].children[0];
  panel.key(key(choice,'PageDown'),entries[0],0);assert.equal(selects[0][0],'5');panel.key(key(choice,'End',{metaKey:true}),entries[0],0);assert.equal(selects.length,1);
  panel.key(key(choice,'a',{metaKey:true}),entries[0],0);assert.equal(panel.selection.size,8);panel.key(key(choice,' ',{metaKey:true}),entries[0],0);assert.equal(selects.at(-1)[1].ctrlKey,true);
}));

test('History action-button arrows navigate without invoking publication or deletion',()=>withRecordDom(()=>{
  const host=recordNode(),entries=[{id:'one'},{id:'two'}];
  for(const entry of entries){const row=recordNode();row.className='history-row';const choice=recordNode('button');choice.dataset.historySelect='';row.append(choice);host.append(row);}
  const action=recordNode('button');host.children[0].append(action);const panel=Object.create(HistoryPanel.prototype);panel.scope={entries};panel.q=()=>host;let selected;
  panel.select=entry=>{selected=entry.id;};panel.key(key(action,'ArrowDown',{currentTarget:host.children[0]}),entries[0],0);
  assert.equal(selected,'two');assert.equal(host.children[1].children[0].focused,true);
}));
test('Schedule double-click waits for its exact admitted preview and cannot edit after panel retirement',()=>withRecordDom(async()=>{
  for(const retire of [false,true]){
    const panel=schedule(),row=panel.q('[data-rows]').children[0],choice=row.querySelector('.schedule-select');panel.epoch=1;panel.dialog.open=true;let release,edits=0;
    panel.selectEntry=()=>{panel.working=true;return new Promise(resolve=>release=()=>{panel.working=false;resolve();});};panel.editEntry=()=>edits++;
    const preview=choice.onclick();choice.onclick();const edit=choice.ondblclick();assert.equal(edits,0);
    if(retire){panel.epoch++;panel.dialog.open=false;}
    release();await preview;await edit;assert.equal(edits,retire?0:1);
  }
}));
