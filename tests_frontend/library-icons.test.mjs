import test from 'node:test';
import assert from 'node:assert/strict';
import {LIBRARY_TRASH_PATH,LIBRARY_TRASH_ICON,trashButton,libraryTrashButtons} from '../custom_components/vestahome/frontend/library-icons.js';
import {styles} from '../custom_components/vestahome/frontend/styles.js';

function button(label){const classes=new Set();return {textContent:label,title:'',attributes:{},classList:{add:name=>classes.add(name)},classes,children:[],setAttribute(key,value){this.attributes[key]=value;},getAttribute(key){return this.attributes[key]||null;},append(child){this.children.push(child);}};}
test('Delete glyph matches WPF DeleteGeometry with a red silhouette and accessible contextual name',()=>{
  assert.equal(LIBRARY_TRASH_PATH,'M5 7L19 7M9 7L9 4 15 4 15 7M7 7L8 21 16 21 17 7M10 11L10 17M14 11L14 17');
  const control=button('Delete');trashButton(control,'Delete: synthetic board');assert.equal(control.innerHTML,LIBRARY_TRASH_ICON);assert.equal(control.attributes['aria-label'],'Delete: synthetic board');assert.equal(control.title,'Delete: synthetic board');assert(control.classes.has('delete-button'));
  assert.match(styles,/button.delete-button[^}]*background:var\(--error-color/);assert.match(styles,/dialog footer button:not\(.primary\)[^}]*border:1px solid/);
  for(const selector of ['dialog footer button','.history-actions button','.saved-board-actions button'])assert(styles.includes(selector+':not(.primary):not(.delete-button)'));
  assert(styles.includes('.schedule-panel [data-schedule-mutation]:not(.delete-button)'));
});
test('All Library destructive selectors share the glyph; explicit confirmation wording is retained',()=>{
  const control=button('Delete selected items'),previous=globalThis.document;globalThis.document={createElement:()=>({})};
  try{trashButton(control,'Delete selected items',{iconOnly:false});assert.equal(control.children[0].textContent,'Delete selected items');}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
  let selector;libraryTrashButtons({querySelectorAll:value=>{selector=value;return [control];}});for(const key of ['data-delete','data-purge','data-delete-selected','data-purge-selected','data-context-action','data-template-delete','data-category-remove'])assert(selector.includes(key));
});
