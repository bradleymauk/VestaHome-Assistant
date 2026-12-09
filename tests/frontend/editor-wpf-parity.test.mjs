import test from 'node:test';
import assert from 'node:assert/strict';
import {Draft} from '../../custom_components/vestahome/frontend/editor.js';

const glyphs={A:'A',B:'B',C:'C',' ':'Blank'},values=new Set(['Blank','A','B','C','Red','Blue']);
const at=(row,column)=>row*22+column;
function selection(start,end) {const draft=new Draft(glyphs);draft.select(start);draft.select(end,true);return draft;}

// Mirrors WPF ArrowNavigationAfterARangeStartsAtTheFirstSelectedBit and
// ShiftArrowNavigationPublishesARectangularSelection, without native input.
test('WPF parity: unmodified arrows collapse from the starting anchor in both drag directions',()=>{
  for(const [start,end] of [[at(2,3),at(4,6)],[at(4,6),at(2,3)]]) {
    for(const [delta,row,column] of [[-1,Math.floor(start/22),start%22-1],[1,Math.floor(start/22),start%22+1],[-22,Math.floor(start/22)-1,start%22],[22,Math.floor(start/22)+1,start%22]]){
      const draft=selection(start,end),before=[...draft.cells];draft.move(delta);
      assert.equal(draft.caret,at(row,column));assert.equal(draft.anchor,draft.caret);assert.equal(draft.indices().length,1);assert.deepEqual(draft.cells,before);assert.equal(draft.undoStack.length,0);
    }
  }
});
test('WPF parity: arrow and Shift-arrow navigation clamp each row/column without wrapping',()=>{
  for(const extend of [false,true])for(const [position,delta] of [[at(2,0),-1],[at(2,21),1],[at(0,5),-22],[at(5,8),22]]){
    const draft=selection(position,position);draft.move(delta,extend);assert.equal(draft.caret,position);assert.deepEqual(draft.indices(),[position]);
  }
  const draft=selection(at(0,21),at(0,21));draft.move(1,true);assert.equal(draft.indices().length,1);
  draft.move(22,true);assert.deepEqual(draft.indices(),[at(0,21),at(1,21)]);
});
test('WPF parity: Shift arrows extend/reduce from the active end while retaining the original anchor',()=>{
  const draft=selection(at(1,1),at(3,4));draft.move(-1,true);assert.equal(draft.anchor,at(1,1));assert.equal(draft.caret,at(3,3));assert.equal(draft.indices().length,9);
  draft.move(-22,true);assert.equal(draft.caret,at(2,3));assert.equal(draft.indices().length,6);
  draft.move(1);assert.equal(draft.caret,at(1,2));assert.equal(draft.indices().length,1);
});
test('WPF parity: copying one logical bit fills a forward/reversed selection and undo restores content plus selection',()=>{
  for(const value of ['A','Red','Blank'])for(const [start,end] of [[23,47],[47,23]]){
    const source=new Draft(glyphs);source.cells[0]=value;const copied=source.copy({});assert.equal(copied,value);
    const draft=selection(start,end);draft.cells.fill('Blue');const before=draft.snapshot();draft.paste(copied,values);
    assert.equal(draft.indices().length,6);assert.ok(draft.indices().every(index=>draft.cells[index]===value));assert.equal(draft.cells[0],'Blue');
    assert.equal(draft.anchor,start);assert.equal(draft.caret,end);assert.equal(draft.undoStack.length,1);
    draft.history();assert.deepEqual(draft.snapshot(),before);draft.history(true);assert.ok(draft.indices().every(index=>draft.cells[index]===value));
  }
});
test('WPF parity: logical names are trimmed/case-insensitive and no-op fill adds no undo or revision',()=>{
  const draft=selection(23,47);draft.paste(' rEd ',values);assert.ok(draft.indices().every(index=>draft.cells[index]==='Red'));
  const revision=draft.revision,history=draft.undoStack.length;draft.paste('RED',values);assert.equal(draft.revision,revision);assert.equal(draft.undoStack.length,history);
});
test('WPF parity: JSON rectangles paste at the active corner and reject overflow without any edits',()=>{
  const block=JSON.stringify({version:1,rows:1,columns:2,bits:[['A','Red']]});
  for(const [start,end] of [[23,47],[47,23]]){
    const draft=selection(start,end),before=draft.snapshot();draft.paste(block,values);assert.equal(draft.cells[end],'A');assert.equal(draft.cells[end+1],'Red');assert.deepEqual(draft.indices(),[end,end+1]);draft.history();assert.deepEqual(draft.snapshot(),before);
  }
  const draft=selection(0,131),before=draft.snapshot();assert.throws(()=>draft.paste(block,values));assert.deepEqual(draft.snapshot(),before);assert.equal(draft.undoStack.length,0);
});
test('External text paste remains available and malformed logical blocks stay atomic',()=>{
  const draft=new Draft(glyphs);draft.paste('ABC',values);assert.deepEqual(draft.cells.slice(0,3),['A','B','C']);
  const before=draft.snapshot();for(const value of ['{"version":1,"version":1}',JSON.stringify({version:1,rows:1,columns:1,bits:[['Unknown']]})]){assert.throws(()=>draft.paste(value,values));assert.deepEqual(draft.snapshot(),before);}
});
