import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {thumbnailFixture} from './thumbnail-render-fixture.mjs';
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

for(const view of ['saved','deleted'])test(view+' reused row handlers select the latest metadata',()=>withRecordDom(async document=>{
  const {value:owner}=thumbnailFixture(document);
  Object.assign(owner,{view,pageEntries:owner.pageEntries.slice(0,1)});
  const selected=[];
  owner.selectRecordItem=entry=>selected.push(entry);
  await owner.renderItems(()=>{});
  const original=owner.pageEntries[0],binding=owner.boardListRows.get(original.id);
  const revised={...original,revision:'2',name:'After',category_name:'Changed'};
  owner.pageEntries=[revised];
  await owner.renderItems(()=>{});
  assert.equal(owner.boardListRows.get(original.id).button,binding.button);
  await binding.button.onclick({});
  assert.deepEqual(selected,[revised]);
}));

test('Common Advanced and rotation-root labels consume authenticated WPF declarations',()=>{
  assert.equal(ADVANCED_LABELS.Horizontal,UI_LABELS.AdvancedEditorHorizontal);
  assert.equal(ADVANCED_LABELS.Vertical,UI_LABELS.AdvancedEditorVertical);
  assert.equal(ADVANCED_LABELS.Unsupported,UI_LABELS.AdvancedEditorUnsupported);
  assert.equal(ROTATION_LABELS.DefaultCategory,UI_LABELS.SavedMessagesHeading);
  assert.equal(ROTATION_LABELS.DefaultCategory,'Saved');
});

test('A move retains the same Saved controls and an incomplete filtered window cannot claim to be empty',()=>withRecordDom(async document=>{
  const {value:owner,list}=thumbnailFixture(document);
  const original=owner.pageEntries[0];
  Object.assign(owner,{view:'saved',pageEntries:[original],savedSelection:new Set([original.id]),
    categoryPage:{generation:'1',entries:[{id:'from',active_count:'1'},{id:'to',name:'Destination',active_count:'0'}]}});
  await owner.renderItems(()=>{});
  const row=owner.boardListRows.get(original.id).row,controls=row.querySelectorAll('button');
  const journal=new LibraryMoveProjection('boards');
  const move=async(entry,destination,generation)=>{
    const {authority,generation:base}=owner.pageScope;
    journal.record(entry,destination,generation);
    const projection=projectSavedBoardMove(owner,
      {generation:base,collection:authority.collection,policyRevision:authority.policy_revision},
      {generation,references:[{id:entry.id,revision:generation}]},journal,entry,destination);
    await owner.publishSavedMoveWindow(projection,()=>{});
  };
  await move(original,'to','2');
  assert.equal(owner.boardListRows.get(original.id).row,row);
  assert.deepEqual(row.querySelectorAll('button'),controls);
  assert.equal(row.parentElement,list);
  assert.equal(row.querySelector('[data-board-category-name]').textContent,'Destination');
  assert.equal(owner.pageScope.generation,'2');
  owner.pageScope.category_id='to';
  owner.itemNext={identity:original.id};
  await move(owner.pageEntries[0],'from','3');
  assert.equal(owner.boardListRows.size,0);
  assert.equal(owner.library.querySelector('[data-empty]').textContent,'Updating Library…');
}));
