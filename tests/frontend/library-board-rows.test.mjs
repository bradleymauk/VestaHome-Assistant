import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';
import {adoptLibraryBoardRecords} from '../../custom_components/vestahome/frontend/library-board-rows.js';
import {LibraryMoveProjection,projectBoardPeerWindow,projectSavedBoardMove} from '../../custom_components/vestahome/frontend/library-move-projection.js';

test('Metadata-only peer edits retain a verified frame and reject a recaptured row or a mismatched scope',()=>{
  const savedId='saved',category='folder',captured_utc='2026-12-01T12:00:00Z';
  const prior={id:'board',revision:'1',category_id:category,name:'Before',captured_utc,message:[['A']]};
  const edit={id:prior.id,revision:'2',category_id:category,name:'After',captured_utc,tags:['NewTag']};
  const categories={generation:'1',counts:{active:'2',saved_active:'0'},entries:[
    {id:savedId,name:'Saved',active_count:'0'},{id:category,name:'Folder',active_count:'2'},
  ]};
  const counts={active:'2',saved_active:'0',entries:{[savedId]:'0',[category]:'2'}};
  const scope={category,savedId,trashed:false,hasContinuation:true};
  const project=(edits,proof=counts)=>projectBoardPeerWindow([prior],categories,'2',{edits,counts:proof},scope);
  const next=project([edit]);
  assert.equal(next.retainsBoardWindow,true);
  assert.equal(next.entries[0].name,'After');
  assert.equal(next.entries[0].message,prior.message);
  assert.equal(next.entries[0].revision,'2');
  assert.equal(project([{...edit,captured_utc:'2026-12-02T12:00:00Z'}]),null);
  assert.equal(project([edit],{...counts,active:'1'}),null);
});
import {ADVANCED_LABELS,ROTATION_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/shared-labels.js';

for(const view of ['saved','deleted'])test(view+' row projection retains controls and handlers across metadata changes but retires other contexts',()=>withRecordDom(()=>{
  const owner=Object.create(LibraryPanel.prototype);owner.view=view;owner.boardListRows=new Map();
  const context={},item={id:'one',name:'Before',author:'Synthetic',category_name:'Saved',captured_utc:'2026-11-25T12:00:00Z',deleted_utc:'2026-11-25T13:00:00Z'};
  const list=recordNode('div'),button=recordNode('button');
  const adopt=(record,scope=context)=>{
    owner.boardListRows=adoptLibraryBoardRecords(list,[record],{previous:owner.boardListRows,selected:new Set([record.id]),
      render:(entry,prior)=>owner.boardListRow(entry,button,scope,prior)});
    return owner.boardListRows.get(record.id);
  };
  const first=adopt(item);
  assert.equal(button.getAttribute('aria-pressed'),'true');
  const controls=first.row.querySelectorAll('button'),handlers=controls.map(row=>row.onclick);
  const action=controls.find(control=>view==='saved'?control.dataset.savedAction==='edit':control.dataset.deletedAction==='restore');
  assert.equal(action.dataset.buttonFamily,view==='saved'?'Icon':'Primary');
  const identity=button.querySelector('.record-identity'),badge=button.querySelector('.author-badge');
  assert.ok(identity);assert.ok(badge);
  const recategorized=adopt({...item,category_name:'Changed'});
  assert.equal(recategorized.row,first.row);
  assert.equal(button.querySelector('.record-identity'),identity);
  assert.equal(button.querySelector('.author-badge'),badge);
  const next=adopt({...item,name:'After',category_name:'Changed'});
  assert.equal(next.row,first.row);assert.equal(next.button,button);
  const updated=next.row.querySelectorAll('button');assert.deepEqual(updated,controls);assert.deepEqual(updated.map(row=>row.onclick),handlers);
  const category=next.row.querySelector('[data-board-category-name]');
  assert.equal(category.textContent,'Changed');assert.equal(category.title,'Changed');
  next.row.remove();
  const reattached=adopt(item);
  assert.notEqual(reattached.row,next.row);
  assert.notEqual(adopt(item,{}).row,reattached.row);
}));

for(const view of ['saved','deleted'])test('Note '+view+' reuses the record binding and its handlers see the latest metadata',()=>withRecordDom(()=>{
  const owner=Object.create(LibraryBoardPresentation.prototype),selected=[];
  Object.assign(owner,{view,client:{},categoryNames:new Map(),rowBindings:new Map(),hoverRows:new WeakMap(),
    selectRow:(record,epoch)=>selected.push([record,epoch])});
  const original={id:'one',revision:'1',name:'Before',author:'Synthetic',category_name:'Saved'};
  const host=recordNode('div');
  owner.find=()=>host;
  owner.selected=new Set([original.id]);
  owner.epoch=1;
  owner.reconcileBoardRows([original],null,false);
  const binding=owner.rowBindings.get(original.id),row=binding.row;
  const controls=row.querySelectorAll('button'),handlers=controls.map(control=>control.onclick);
  const revised={...original,revision:'2',name:'After',category_name:'Changed'};
  owner.epoch=2;
  owner.reconcileBoardRows([revised],owner.rowBindings,true);
  assert.equal(host.children[0],row);
  assert.equal(binding.button.getAttribute('aria-pressed'),'true');
  assert.equal(owner.rowBindings.get(original.id),binding);
  assert.deepEqual(row.querySelectorAll('button'),controls);
  assert.deepEqual(controls.map(control=>control.onclick),handlers);
  binding.button.onclick({});
  assert.deepEqual(selected,[[revised,2]]);
  assert.equal(row.querySelector('[data-board-category-name]').textContent,'Changed');
}));

test('Common Advanced and rotation-root labels consume authenticated WPF declarations',()=>{
  assert.equal(ADVANCED_LABELS.Horizontal,UI_LABELS.AdvancedEditorHorizontal);
  assert.equal(ADVANCED_LABELS.Vertical,UI_LABELS.AdvancedEditorVertical);
  assert.equal(ADVANCED_LABELS.Unsupported,UI_LABELS.AdvancedEditorUnsupported);
  assert.equal(ROTATION_LABELS.DefaultCategory,UI_LABELS.SavedMessagesHeading);
  assert.equal(ROTATION_LABELS.DefaultCategory,'Saved');
});

test('A Note move receipt keeps the existing Saved row and action controls in All categories',()=>withRecordDom(()=>{
  const owner=Object.create(LibraryBoardPresentation.prototype);
  const host=recordNode('div'),empty=recordNode('div');
  const page={generation:'1',collection:'library',revision:'1',connection:1};
  Object.assign(owner,{view:'saved',category:'',epoch:1,client:{generation:1},reviewPage:page,categoryNames:new Map([['new','Destination']]),
    categoryProjection:{generation:'1',entries:[{id:'old',active_count:'1'},{id:'new',name:'Destination',active_count:'0'}]},
    rowBindings:new Map(),hoverRows:new WeakMap(),selected:new Set(['one']),completePage:true,
    find:selector=>selector==='[data-items]'?host:selector==='[data-empty]'?empty:null,
    renderCategories:()=>{},updateSelectionActions:()=>{}});
  const original={id:'one',revision:'1',name:'Synthetic',category_id:'old'};
  owner.reconcileBoardRows([original],null,false);
  const row=host.children[0];
  const controls=row.querySelectorAll('button');
  const journal=new LibraryMoveProjection('boards');journal.record(original,'new','2');
  const settle=(row,destination,generation)=>owner.publishSavedMoveWindow(projectSavedBoardMove(owner,
    {generation:owner.reviewPage.generation,collection:page.collection,policyRevision:page.revision},
    {generation,references:[{id:row.id,revision:generation}]},journal,row,destination));
  settle(original,'new','2');
  assert.equal(owner.rowBindings.get(original.id).row,row);
  assert.deepEqual(row.querySelectorAll('button'),controls);
  assert.equal(row.parentElement,host);
  assert.equal(row.querySelector('[data-board-category-name]').textContent,'Destination');
  assert.equal(owner.reviewPage.generation,'2');
  assert.equal(empty.textContent,'');
  owner.category='new';
  owner.completePage=false;
  const moved=owner.rowBindings.get(original.id).record;
  journal.record(moved,'old','3');
  settle(moved,'old','3');
  assert.equal(owner.rowBindings.size,0);
  assert.equal(empty.textContent,'','An incomplete window cannot prove that the category is empty');
}));
