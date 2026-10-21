import test from 'node:test';
import assert from 'node:assert/strict';
import {guideKeyColumns} from '../custom_components/vestahome/frontend/playground-guide.js';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {styles} from '../custom_components/vestahome/frontend/styles.js';
import {UI_LABELS} from '../custom_components/vestahome/frontend/shared-labels.js';
import {EDIT_TEXT} from '../custom_components/vestahome/frontend/editor.js';
import {SchedulePanel} from '../custom_components/vestahome/frontend/schedule-panel.js';

test('Shared fields, alignment and clipboard validation retain WPF wording',()=>{
  assert.equal(UI_LABELS.Category,'Category');assert.equal(UI_LABELS.Recurrence,'Recurrence');
  assert.equal(UI_LABELS.BoardAppearanceLabel,'Board appearance');
  assert.equal(UI_LABELS.SaveMessageNamePlaceholder,'Name');assert.equal(UI_LABELS.AddLibraryCategory,'add category');
  assert.equal(UI_LABELS.DeletedHeading,'Deleted');assert.equal(UI_LABELS.Overwrite,'Overwrite');
  for(const direction of ['Left','Center','Right','Top','Middle','Bottom'])assert.equal(UI_LABELS['Align'+direction],'Align '+direction.toLowerCase());
  assert.equal(EDIT_TEXT.pasteOverflow,UI_LABELS.SelectionPasteOverflow);assert.equal(EDIT_TEXT.invalidClipboard,UI_LABELS.InvalidClipboardBitValue);
});

test('Schedule empty state uses its pinned WPF message, not initialization guidance',()=>{
  const nodes=new Map(),value=Object.create(SchedulePanel.prototype);
  value.q=selector=>{if(!nodes.has(selector))nodes.set(selector,{replaceChildren(){this.textContent='';}});return nodes.get(selector);};
  value.adopt({state:'ready',entries:[],quiet:{enabled:false,periods:[]}});
  assert.equal(value.q('[data-rows]').textContent,UI_LABELS.ScheduleEmpty);
  value.adopt({state:'uninitialized'});
  assert.match(value.q('[data-rows]').textContent,/Existing or damaged stores will not be overwritten/);
  assert.notEqual(value.q('[data-rows]').textContent,UI_LABELS.ScheduleEmpty);
});

test('Shared WPF strings and Guide/inline-preview geometry have one production owner',()=>{
  assert.equal(UI_LABELS.Cancel,'cancel');assert.equal(UI_LABELS.ScheduleHeading,'Schedule');assert.equal(UI_LABELS.SaveBoardHeading,'Save board');
  assert.match(styles,/--inline-board-preview-width:640px/);
  assert.match(styles,/\.history-panel \[data-detail\]>\.board,\.schedule-editor \.board\{width:min\(100%,var\(--inline-board-preview-width\)\);margin:8px auto/);
  assert.match(styles,/\.guide-tabs button\{[^}]*justify-content:flex-start;text-align:left/);
  assert.match(styles,/\.guide-tabs \[aria-selected="true"\]\{border-color:var\(--primary-color\)/);
  assert.doesNotMatch(styles,/\.guide-tabs \[aria-selected="true"\]\{border-bottom/);
});

test('Guide bit content uses an inner flex wrapper without breaking shared table-row borders',()=>{
  assert.match(styles,/\.guide-bits\s*\{\s*vertical-align:middle;/);
  assert.match(styles,/\.guide-bit-values\{display:flex;/);
  assert.match(styles,/\.guide-keymap tr\{height:45px;/);
  assert.match(styles,/\.playground-guide table\{align-self:start;/);
  assert.doesNotMatch(styles,/\.guide-bits\s*\{[^}]*display:flex/);
});

test('Guide uses WPF summary and canonical punctuation columns, not aliases or unsupported Heart',()=>{
  const glyphs={A:'A',Z:'Z',0:'Zero',9:'Nine',' ':'Blank','!':'ExclamationMark','*':'Degree','°':'Degree','ſ':'S'},values=new Set(['Red','Blue','Heart']);
  const columns=guideKeyColumns(glyphs,values);assert.equal(columns.length,3);assert.deepEqual(columns[0].map(entry=>entry.key),['A – Z','0 – 9','Shift + R','Shift + B']);
  assert.deepEqual(columns.slice(1).flat().map(entry=>entry.key),['!','*','Space']);
  assert.equal(guideKeyColumns(glyphs,values,{supportsHeart:true})[0].at(-1).key,'Shift + H');
});

test('Add category while saving retains the captured board and name and selects the new category',async()=>{
  const previous=globalThis.Option;globalThis.Option=class {constructor(text,value){this.text=text;this.value=value;}};
  try{
    const select={options:[{value:'saved'}],add(option){this.options.push(option);}},input={value:'Pending board'},calls=[];
    const value=Object.create(LibraryPanel.prototype),save={open:true,querySelector:selector=>selector==='[data-category]'?select:input};
    Object.assign(value,{save,library:{open:false},categoryParent:save,capture:{message:{retained:true}},categoryCreate:{close(){calls.push('close');}},client:{get:async()=>({id:'new-category',name:'New category'})}});
    const capture=value.capture;value.categories=async parent=>{assert.equal(parent,save);calls.push('categories');};value.items=()=>assert.fail('Saving must not refresh a hidden Library');
    await value.finishCategoryCreation({references:[{id:'new-category'}]},()=>{});
    assert.equal(select.value,'new-category');assert.equal(input.value,'Pending board');assert.equal(value.capture,capture);assert.equal(value.focusAfter,save);assert.deepEqual(calls,['categories','close']);
  }finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
});

test('Opening or cancelling the Save category dialog cannot write a category or draft',()=>{
  const value=Object.create(LibraryPanel.prototype),input={value:'old',focus(){}},save={open:true},library={open:false};
  Object.assign(value,{save,library,client:{unresolved:false},categoryCreate:{querySelector:()=>input},working:false});
  value.show=dialog=>assert.equal(dialog,value.categoryCreate);value.mutation=()=>assert.fail('Opening is not a mutation');value.openAddCategory(save);assert.equal(value.categoryParent,save);assert.equal(input.value,'');
  value.working=true;input.value='retain';value.openAddCategory(save);assert.equal(input.value,'retain');
});

test('Both workspace boards reserve the same action rail without reducing the command row',()=>{
  assert.match(styles,/\.workspace-board\s*\{[^}]*grid-template-columns:54px minmax\(0,1fr\) 54px/);
  assert.match(styles,/\.workspace-board::before\s*\{[^}]*height:calc\(\(100cqw - 70px - 60px\)/);
  assert.match(styles,/\.workspace-board>\.board-action-rail\s*\{[^}]*grid-column:3;grid-row:1/);
  assert.match(styles,/\.board-action-rail button\s*\{[^}]*width:44px/);
  assert.match(styles,/\.guide-keymap\{[^}]*repeat\(3,minmax\(0,1fr\)\)/);
});

test('Schedule preview has one effective width/margin owner shared with History',()=>{
  const rules=[...styles.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter(([,selectors])=>selectors.split(',').some(selector=>selector.trim()==='.schedule-editor .board'));
  assert.equal(rules.length,1);
  assert.match(rules[0][2],/width:min\(100%,var\(--inline-board-preview-width\)\)/);
  assert.match(rules[0][2],/margin:8px auto/);
  assert.match(rules[0][1],/\.history-panel \[data-detail\]>\.board/);
});
