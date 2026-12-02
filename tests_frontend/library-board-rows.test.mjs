import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {reconcileBoardRecord} from '../custom_components/vestahome/frontend/library-board-rows.js';
import {ADVANCED_LABELS,ROTATION_LABELS} from '../custom_components/vestahome/frontend/board-labels.js';
import {UI_LABELS} from '../custom_components/vestahome/frontend/shared-labels.js';

for(const view of ['saved','deleted'])test(view+' row projection retains controls and handlers across metadata changes but retires other contexts',()=>withRecordDom(()=>{
  const owner=Object.create(LibraryPanel.prototype);owner.view=view;owner.boardListRows=new Map();
  const context={},item={id:'one',name:'Before',author:'Synthetic',category_name:'Saved',captured_utc:'2026-11-25T12:00:00Z',deleted_utc:'2026-11-25T13:00:00Z'};
  const button=recordNode('button'),first=reconcileBoardRecord(owner,item,button,context);owner.boardListRows.set(item.id,first);
  const controls=first.row.querySelectorAll('button'),handlers=controls.map(row=>row.onclick);
  const action=controls.find(control=>view==='saved'?control.dataset.savedAction==='edit':control.dataset.deletedAction==='restore');
  assert.equal(action.dataset.buttonFamily,view==='saved'?'Icon':'Primary');
  const next=reconcileBoardRecord(owner,{...item,name:'After',category_name:'Changed'},button,context);
  assert.equal(next.row,first.row);assert.equal(next.button,button);
  const updated=next.row.querySelectorAll('button');assert.deepEqual(updated,controls);assert.deepEqual(updated.map(row=>row.onclick),handlers);
  const category=next.row.querySelector('[data-board-category-name]');
  assert.equal(category.textContent,'Changed');assert.equal(category.title,'Changed');
  assert.notEqual(reconcileBoardRecord(owner,item,button,{}).row,first.row);
}));

test('Common Advanced and rotation-root labels consume authenticated WPF declarations',()=>{
  assert.equal(ADVANCED_LABELS.Horizontal,UI_LABELS.AdvancedEditorHorizontal);
  assert.equal(ADVANCED_LABELS.Vertical,UI_LABELS.AdvancedEditorVertical);
  assert.equal(ADVANCED_LABELS.Unsupported,UI_LABELS.AdvancedEditorUnsupported);
  assert.equal(ROTATION_LABELS.DefaultCategory,UI_LABELS.SavedMessagesHeading);
  assert.equal(ROTATION_LABELS.DefaultCategory,'Saved');
});
