import test from 'node:test';
import assert from 'node:assert/strict';
import {guideBit} from '../../custom_components/vestahome/frontend/guide-bit-hover.js';
import {renderBoard} from '../../custom_components/vestahome/frontend/board-renderer.js';
import {boardFinishStyles} from '../../custom_components/vestahome/frontend/board-finish-styles.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

test('Black shares the black board face without replacing the logical Blank value',()=>withRecordDom(()=>{
  const board=recordNode(),cells=Array(132).fill('Blank');
  cells[1]='Black';
  renderBoard(board,cells,{Blank:'',Black:''});
  assert.equal(board.children[0].dataset.color,undefined);
  assert.equal(board.children[1].dataset.color,'Black');
  assert.deepEqual(cells.slice(0,2),['Blank','Black']);
  assert.match(styles,/--vh-bit-black:#000;/);
}));

test('Keyboard samples retain the logical blank and explicitly follow either board finish',()=>withRecordDom(()=>{
  for(const finish of ['Black','White']){
    const bit=guideBit({getAttribute:()=>finish,capabilities:{display:{Blank:''}}},'Blank');
    assert.equal(bit.dataset.finish,finish);assert.equal(bit.dataset.color,'Blank');assert.equal(bit.textContent,'');
    assert.equal(bit.getAttribute('aria-label'),'Blank');
  }
}));

test('Empty board rendering keeps 132 logical blanks while editor-only outlines leave rendered boards clean',()=>withRecordDom(()=>{
  const board=recordNode(),cells=Array(132).fill('Blank');renderBoard(board,cells,{Blank:''});
  assert.equal(board.children.length,132);assert.ok(board.children.every(cell=>cell.textContent===''&&cell.dataset.color===undefined));
  assert.deepEqual(cells,Array(132).fill('Blank'));
  assert.match(boardFinishStyles,/board\[data-finish="Black"\][^{]*\{background:#000/);
  assert.match(boardFinishStyles,/board\[data-finish="White"\][^{]*\{background:#fff/);
  assert.match(boardFinishStyles,/\.edit>\.board \.cell,:host \.playground-guide \.cell\{box-shadow:inset/);
  assert.match(boardFinishStyles,/border:0;box-shadow:none/);
  assert.match(boardFinishStyles,/\.edit>\.board \.cell\.active\{box-shadow:inset 0 0 0 2px var\(--vh-text-accent\)/);
}));
