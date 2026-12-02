import test from 'node:test';
import assert from 'node:assert/strict';
import {boardTypeChoices} from '../custom_components/vestahome/frontend/board-setup-fields.js';
import {BoardSettingsPanel} from '../custom_components/vestahome/frontend/board-settings-panel.js';
import {renderBoard} from '../custom_components/vestahome/frontend/board-renderer.js';
import {styles} from '../custom_components/vestahome/frontend/styles.js';
import {withRecordDom} from './record-test-dom.mjs';

test('Setup Note previews own 3x15 cells without Flagship positioning; Array retains four Notes and unsupported admission',()=>withRecordDom(document=>{
  const panel={snapshot:{areas:[]},workspace:{capabilities:{display:{},glyphs:{}},libraryPanel:{renderer:renderBoard}}};
  panel.thumbnail=(...args)=>BoardSettingsPanel.prototype.thumbnail.call(panel,...args);
  const content=document.createElement('div'),submitted=[];
  boardTypeChoices({panel},content,value=>submitted.push(value),['board']);
  const cards=content.children[0],flagship=cards.children[0],note=cards.children[1],array=cards.children[2];
  for(const card of cards.children)assert.equal(card.children[0].className,'board-type-preview');
  assert.deepEqual(cards.children.map(card=>card.children[1].textContent),['Vestaboard','Note','Note Array']);
  const flagshipBoard=flagship.children[0].children[0];
  assert.equal(flagshipBoard.children.length,132);
  assert.notEqual(flagshipBoard.getAttribute('data-flagship-preview'),null);
  const notes=[note.children[0].children[0],...array.children[0].children[0].children];
  assert.equal(notes.length,5);
  for(const board of notes){
    assert.equal(board.children.length,45);
    assert.equal(board.getAttribute('data-flagship-preview'),null);
    assert.ok(Object.hasOwn(board.dataset,'setupNote'));
    assert.ok(board.children.every(cell=>cell.className==='cell'));
  }
  assert.equal(note.disabled,true);assert.equal(array.disabled,true);
  note.click();array.click();assert.equal(submitted.length,0);
  flagship.click();assert.deepEqual(submitted,[{next_step_id:'board'}]);
  assert.match(styles,/\.board-type-cards \.board\[data-setup-note\]\{[^}]*display:grid;[^}]*aspect-ratio:auto;[^}]*grid-template-columns:repeat\(15,minmax\(0,1fr\)\);grid-template-rows:repeat\(3,minmax\(0,1fr\)\);/);
  assert.doesNotMatch(styles,/\[data-setup-note\]>\.cell:nth-child/);
}));
