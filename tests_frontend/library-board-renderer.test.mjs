import test from 'node:test';
import assert from 'node:assert/strict';
import {renderBoard} from '../custom_components/vestahome/frontend/board-renderer.js';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

const bits=()=>Array.from({length:6},()=>Array(22).fill('Blank'));
const owner={metadata:{display:{Blank:'',A:'A'}},renderer:renderBoard};
test('Library board drawing retains cells while observing changed content and current accessible text',()=>withRecordDom(()=>{
  const host=recordNode(),message={bits:bits()};LibraryPanel.prototype.board.call(owner,host,message);const first=host.children[0];
  for(let index=0;index<100;index++)LibraryPanel.prototype.board.call(owner,host,message);
  assert.equal(host.children[0],first);message.bits[0][0]='A';LibraryPanel.prototype.board.call(owner,host,message);
  assert.equal(host.children[0],first);assert.equal(first.textContent,'A');assert.match(host.getAttribute('aria-label'),/A/);
}));
test('Retained Library pixels match fresh rendering across color, special-bit, caret, selection and glyph changes',()=>withRecordDom(()=>{
  const retained=recordNode();retained.dataset.libraryBoardRender='true';
  for(const variant of ['Heart','Degree'])for(const caret of [-1,5]){
    const cells=bits().flat();cells[0]='Heart';cells[1]='Degree';cells[2]='Red';cells[3]='A';
    const fresh=recordNode();renderBoard(fresh,cells,{A:'new glyph'},caret,[2,5],'Preview',variant);renderBoard(retained,cells,{A:'new glyph'},caret,[2,5],'Preview',variant);
    const shape=host=>host.children.map(cell=>[cell.className,cell.textContent,cell.dataset.color]);assert.deepEqual(shape(retained),shape(fresh));
    cells.fill('Blank');renderBoard(fresh,cells,{},-1,[],'Empty',variant);renderBoard(retained,cells,{},-1,[],'Empty',variant);assert.deepEqual(shape(retained),shape(fresh));assert.equal(retained.getAttribute('aria-label'),fresh.getAttribute('aria-label'));
  }
}));
test('Library retention drops obsolete decorations and external clears release the entire previous cell tree',()=>withRecordDom(()=>{
  const host=recordNode(),message={bits:bits()};LibraryPanel.prototype.board.call(owner,host,message);const first=host.children[0];host.append(recordNode());
  LibraryPanel.prototype.board.call(owner,host,message);assert.equal(host.children.length,132);assert.equal(host.children[0],first);
  host.replaceChildren();LibraryPanel.prototype.board.call(owner,host,message);assert.notEqual(host.children[0],first);assert.equal(host.children.length,132);
}));
test('Default renderer ownership remains fresh for main/other editors without the Library marker',()=>withRecordDom(()=>{
  const host=recordNode();renderBoard(host,bits().flat(),{});const first=host.children[0];renderBoard(host,bits().flat(),{});assert.notEqual(host.children[0],first);
}));
