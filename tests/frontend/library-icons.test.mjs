import test from 'node:test';
import assert from 'node:assert/strict';
import {LIBRARY_TRASH_PATH,LIBRARY_TRASH_ICON,LIBRARY_EDIT_ICON,editButton,trashButton,libraryTrashButtons,bundledMark} from '../../custom_components/vestahome/frontend/library-icons.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';

function button(label){const classes=new Set();return {textContent:label,title:'',attributes:{},classList:{add:name=>classes.add(name)},classes,children:[],setAttribute(key,value){this.attributes[key]=value;},getAttribute(key){return this.attributes[key]||null;},append(child){this.children.push(child);}};}

test('Bundled carousel and recovery marks expose the same tooltip as WPF',()=>{
  const previous=globalThis.document;globalThis.document={createElement:()=>button('')};
  try{for(const label of [false,true]){const mark=bundledMark({label});assert.equal(mark.title,'bundled');assert.equal(mark.attributes['aria-label'],'Bundled board');}}
  finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});

test('Category Edit and Delete use accessible compact icon controls with neutral and destructive colors',()=>{
  const edit=button('Edit'),remove=button('Delete'),call=()=>{};edit.onclick=call;remove.onclick=call;
  editButton(edit,'Edit — synthetic category');trashButton(remove,'Delete — synthetic category');
  assert.equal(edit.innerHTML,LIBRARY_EDIT_ICON);assert.ok(edit.classes.has('edit-button'));assert.ok(remove.classes.has('delete-button'));
  assert.equal(edit.attributes['aria-label'],edit.title);assert.equal(remove.attributes['aria-label'],remove.title);
  assert.equal(edit.onclick,call);assert.equal(remove.onclick,call);
  assert.match(styles,/\.settings-category-actions :is\(\.edit-button,\.delete-button\)\{width:46px;height:36px;min-width:46px;min-height:36px;/);
  assert.match(styles,/\.settings-category-actions \.edit-button\{color:var\(--vh-text-primary\);/);
  assert.match(styles,/button.delete-button[^}]*background:var\(--vh-text-error/);
});
test('Delete glyph matches WPF DeleteGeometry with a red silhouette and accessible contextual name',()=>{
  assert.equal(LIBRARY_TRASH_PATH,'M5 7L19 7M9 7L9 4 15 4 15 7M7 7L8 21 16 21 17 7M10 11L10 17M14 11L14 17');
  const control=button('Delete');trashButton(control,'Delete: synthetic board');assert.equal(control.innerHTML,LIBRARY_TRASH_ICON);assert.equal(control.attributes['aria-label'],'Delete: synthetic board');assert.equal(control.title,'Delete: synthetic board');assert(control.classes.has('delete-button'));
  assert.equal(control.attributes['data-icon-only'],'true');
  assert.match(styles,/button.delete-button[^}]*background:var\(--vh-text-error/);assert.match(styles,/dialog footer button:not\(.primary\)[^}]*border:1px solid/);
  for(const selector of ['dialog footer button','.history-actions button','.saved-board-actions button'])assert(styles.includes(selector+':not(.primary):not(.delete-button)'));
  assert(styles.includes('.schedule-panel [data-schedule-mutation]:not(.delete-button)'));
});
test('All Library destructive selectors share the glyph; explicit confirmation wording is retained',()=>{
  const control=button('Delete selected boards'),previous=globalThis.document;globalThis.document={createElement:()=>({})};
  try{trashButton(control,'Delete selected boards',{iconOnly:false});assert.equal(control.children[0].textContent,'Delete selected boards');}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
  let selector;libraryTrashButtons({querySelectorAll:value=>{selector=value;return [control];}});for(const key of ['data-delete','data-purge','data-delete-selected','data-purge-selected','data-template-delete','data-category-remove'])assert(selector.includes(key));assert(!selector.includes('data-context-action'));
});
