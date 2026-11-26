import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {recordIdentity} from '../custom_components/vestahome/frontend/record-identity.js';
import {HistoryPanel} from '../custom_components/vestahome/frontend/history-panel.js';
import {SchedulePanel} from '../custom_components/vestahome/frontend/schedule-panel.js';
import {rotationTimingCaption} from '../custom_components/vestahome/frontend/rotation-components.js';
import {recordRow,recordListStyles} from '../custom_components/vestahome/frontend/record-row.js';
import {styles} from '../custom_components/vestahome/frontend/styles.js';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';

test('Saved Deleted rotations and History use the same selection metadata and action frame',()=>withRecordDom(()=>{
  const item={id:'row',name:'Example',author:'Codex',category_name:'Music',captured_utc:'2026-11-04T12:00:00Z',created_utc:'2026-11-04T12:00:00Z'},owner=Object.create(LibraryPanel.prototype);
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const history={q,epoch:1,client:{pending:null},metadata:{display:{}},workspace:{values:new Set(['Blank'])},renderer(){},clear(){}};
  HistoryPanel.prototype.adopt.call(history,{schema_version:5,initialized:true,entries:[{id:'history',target_name:'Target',published_utc:item.created_utc,source:'playground',kind:'board'}]});
  const rows=[owner.savedBoardRow(item,recordNode('button')),owner.deletedBoardRow(item,recordNode('button')),recordRow(item).row,q('[data-entries]').children[0]];
  for(const row of rows){assert.equal(row.dataset.recordListRow,'');const [body,actions]=row.children;assert.equal(body.dataset.recordListSelection,'');assert.equal(body.children[0].dataset.recordListChoice,'');assert.equal(body.children[1].dataset.recordListMetadata,'');assert.equal(actions.dataset.recordListActions,'');assert.equal(actions.getAttribute('role'),'group');}
}));

test('Common row styles reserve metadata and actions independently of hidden controls and keep primary info color',()=>{
  assert.match(recordListStyles,/grid-template-columns:minmax\(0,1fr\) max-content/);
  assert.match(recordListStyles,/white-space:nowrap;overflow:hidden;text-overflow:ellipsis/);
  assert.match(recordListStyles,/grid-template-columns:minmax\(0,1fr\) var\(--record-list-category-width\)/);
  assert.match(recordListStyles,/--record-list-action-width:138px;--record-list-icon-width:46px/);
  assert.match(recordListStyles,/not\(:has\(\[data-saved-editor\]\)\)/);
  assert.match(styles,/:host \.connected-role-controls>\.connected-role-info\{color:var\(--vh-text-accent\);\}/);
  assert.ok(styles.includes(recordListStyles));
});

test('History row whitespace preserves selection modifiers while preview clicks only restore focus',()=>withRecordDom(()=>{
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);},calls=[];
  const history={q,epoch:1,dialog:{open:true},client:{pending:null},metadata:{display:{}},workspace:{isConnected:true,values:new Set(['Blank'])},renderer(){},clear(){},select:(entry,event)=>calls.push({entry,event})};
  const entry={id:'history',target_name:'Target',published_utc:'2026-11-04T12:00:00Z',source:'playground',kind:'board'};
  HistoryPanel.prototype.adopt.call(history,{schema_version:5,initialized:true,entries:[entry]});
  const row=q('[data-entries]').children[0],choice=row.querySelector('[data-history-select]'),metadata=row.children[0].children[1];
  const event={target:metadata,ctrlKey:true,shiftKey:true};row.onclick(event);assert.deepEqual(calls,[{entry,event}]);assert.equal(choice.focused,true);
  const preview=recordNode();preview.dataset.detail='';row.append(preview);row.onclick({target:preview});assert.equal(choice.focused,true);assert.equal(calls.length,1);
  row.onclick({target:choice});assert.equal(calls.length,1);
}));

test('Saved and Deleted board headers share the same author and name/date identity structure',()=>withRecordDom(()=>{
  const item={id:'row',name:'Example',author:'Codex',category_name:'Music',captured_utc:'2026-11-04T12:00:00Z',deleted_utc:'2026-11-05T12:00:00Z'},panel=Object.create(LibraryPanel.prototype);
  const saved=panel.savedBoardRow(item,recordNode('button')),deleted=panel.deletedBoardRow(item,recordNode('button'));
  const shape=row=>{const choice=row.querySelector('.saved-author-metadata'),identity=choice.querySelector('.record-identity');return {children:choice.children.length,identity:identity.children.map(node=>node.tag),name:identity.children[0].textContent};};
  assert.deepEqual(shape(saved),shape(deleted));assert.equal(shape(saved).children,2);assert.deepEqual(shape(saved).identity,['span','time']);
  assert.equal(saved.querySelector('.record-identity-date').dateTime,item.captured_utc);assert.equal(deleted.querySelector('.record-identity-date').dateTime,item.deleted_utc);
}));

test('Private Saved boards and rotations use an accessible shield before the category without a visible Private label',()=>withRecordDom(()=>{
  const item={id:'private-row',name:'Private example',author:'Codex',author_accent:'#3B82F6',category_name:'Music',created_utc:'2026-11-04T12:00:00Z',captured_utc:'2026-11-04T12:00:00Z',ownership:{private:true}};
  const panel=Object.create(LibraryPanel.prototype),board=panel.savedBoardRow(item,recordNode('button')),rotation=recordRow(item).row;
  for(const row of [board,rotation]){
    const category=row.querySelector('.saved-board-category')||row.querySelector('.record-row-category'),badge=category.children[0];
    assert.equal(category.textContent,'Music');assert.equal(badge.dataset.boardStatus,'private');assert.equal(badge.getAttribute('aria-label'),'private');assert.equal(badge.title,'private');assert.equal(badge.textContent,'');
    assert.equal((row.querySelector('.saved-author-metadata')||row.querySelector('.record-row-select')).querySelector('[data-board-status="private"]'),null);
  }
  assert.equal(recordRow({...item,ownership:{private:false}}).row.querySelector('[data-board-status="private"]'),null);
}));

test('Shared identity renders untrusted names as text and keeps date in its own semantic element',()=>withRecordDom(()=>{
  const {label,name,date}=recordIdentity('<img src=x onerror=x>','November 4, 2026',{dateTime:'2026-11-04T12:00:00Z'});assert.equal(name.textContent,'<img src=x onerror=x>');assert.equal(name.innerHTML,undefined);assert.equal(date.tag,'time');assert.equal(date.dateTime,'2026-11-04T12:00:00Z');assert.deepEqual(label.children,[name,date]);
}));

test('Scheduled frequency/state/zone/ownership badges are outside the common name/date identity',()=>withRecordDom(()=>{
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{q,client:{connected:true,pending:null},workspace:{capabilities:{display:{}},values:new Set(['B','Blank'])},renderer(){},syncConnected(){},syncCancelSelection(){},connectedWatch:{resume(){}}});
  const entry={id:'schedule',target_id:'target',local:'2030-01-02T03:04',zone:'America/New_York',repeat:'weekly',state:'active',reason:'',author:'Publisher',redacted:false,can_edit:true,can_cancel:true,quiet_conflict:true,quiet_approved:false};
  SchedulePanel.prototype.adopt.call(panel,{state:'ready',connected:true,store_id:'store',generation:'1',policy_revision:'1',targets:[{id:'target',name:'Board room'}],entries:[entry]});
  const row=q('[data-rows]').children[0],choice=row.querySelector('.schedule-select'),identity=choice.querySelector('.record-identity'),metadata=choice.querySelector('.record-row-metadata');assert.equal(identity.children[0].textContent,'Board room');assert.equal(identity.children[1].dateTime,entry.local);assert.equal(identity.contains(metadata),false);assert.equal(metadata.querySelector('.schedule-repeat').textContent,'Weekly');assert.equal(metadata.querySelector('.schedule-state').textContent,'Active');assert.equal(identity.querySelector('.quiet-hours-badge').getAttribute('role'),'status');assert.equal(choice.querySelector('.author-badge').getAttribute('aria-label'),'Publisher');assert.ok(choice.querySelector('[role="tooltip"]'));
}));

test('History uses the same identity stack without putting the publication-kind label in the date',()=>withRecordDom(()=>{
  const nodes=new Map(),q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};const panel={q,epoch:1,client:{pending:null},metadata:{display:{}},workspace:{values:new Set(['B','Blank'])},renderer(){},clear(){}};
  const entry={id:'history',identity:'run',kind:'rotation',source:'playground',target_name:'Board room',published_utc:'2026-11-04T12:00:00Z',author:'Publisher'};HistoryPanel.prototype.adopt.call(panel,{schema_version:5,initialized:true,entries:[entry]});
  const choice=q('[data-entries]').children[0].querySelector('.history-select'),identity=choice.querySelector('.record-identity');assert.equal(identity.children[0].textContent,'Board room');assert.equal(identity.children[1].dateTime,entry.published_utc);assert.doesNotMatch(identity.children[1].textContent,/Published|Playground/);assert.match(choice.getAttribute('aria-description'),/rotation/);assert.equal(choice.querySelector('.author-badge').getAttribute('aria-label'),'Publisher');assert.ok(choice.querySelector('[role="tooltip"]'));
}));

test('Schedule and History rotation previews use one timing caption',()=>{
  assert.equal(rotationTimingCaption({frequency_minutes:5,duration_minutes:20}),'Every 5 minutes · 20 minutes total');
});
