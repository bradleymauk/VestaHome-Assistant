import test from 'node:test';
import assert from 'node:assert/strict';
import { Draft, validateMessage, boardText, writeCopy, COLOR_VALUES, TRANSITIONS, transitionIntensity } from '../custom_components/vestahome/frontend/editor.js';

const glyphs = Object.fromEntries([... ' ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'].map(c=>[c,c===' '?'Blank':c.toUpperCase()]));
const values = new Set(['Blank', ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ']);

test('all six alignments move occupied bounds without altering text, color or internal blanks', () => {
  for(const [axis,alignment,row,column] of [
    ['vertical','start',0,4],['vertical','center',2,4],['vertical','end',4,4],
    ['horizontal','start',1,0],['horizontal','center',1,9],['horizontal','end',1,19],
  ]) {
    const draft=new Draft(glyphs);draft.cells[26]='A';draft.cells[50]='Red';draft.caret=50;
    const original=draft.snapshot();draft.align(axis,alignment);
    assert.equal(draft.cells[row*22+column],'A');assert.equal(draft.cells[(row+1)*22+column+2],'Red');
    assert.equal(draft.cells.filter(value=>value!=='Blank').length,2);assert.equal(draft.caret,0);
    draft.history();assert.deepEqual(draft.snapshot(),original);draft.history(true);assert.equal(draft.cells[row*22+column],'A');
  }
});

test('alignment handles blanks, full geometry, no-ops, invalid values and odd center bias', () => {
  const draft=new Draft(glyphs);draft.align('horizontal','center');assert.equal(draft.undoStack.length,0);
  draft.paint('White');draft.align('horizontal','center');assert.equal(draft.cells[10],'White');
  const steps=draft.undoStack.length;draft.align('horizontal','center');assert.equal(draft.undoStack.length,steps);
  draft.cells=Array(132).fill('Black');draft.align('vertical','end');assert.ok(draft.cells.every(value=>value==='Black'));
  const original=draft.snapshot();assert.throws(()=>draft.align('unknown','start'));assert.throws(()=>draft.align('vertical','bad'));
  assert.deepEqual(draft.snapshot(),original);
});

test('single-bit color painting is validated, undoable and does not advance or duplicate history', () => {
  const draft=new Draft(glyphs);draft.select(25);draft.paint('Red');
  assert.equal(draft.cells[25],'Red');assert.equal(draft.caret,25);
  draft.paint('Red');assert.equal(draft.undoStack.length,1);
  draft.history();assert.equal(draft.cells[25],'Blank');draft.history(true);assert.equal(draft.cells[25],'Red');
  for(const value of COLOR_VALUES) {draft.paint(value);assert.equal(draft.cells[25],value);}
  assert.throws(()=>draft.paint('Heart'));draft.caret=132;assert.throws(()=>draft.paint('Blue'));
});

test('transition descriptors and illustrations retain all six existing strategies', () => {
  assert.deepEqual(TRANSITIONS.map(item=>item.value),['column','reverse-column','edges-to-center','row','diagonal','random']);
  for(const choice of TRANSITIONS) {
    assert.ok(choice.name&&choice.description);
    for(let row=0;row<6;row++)for(let column=0;column<11;column++) {
      const intensity=transitionIntensity(choice.value,row,column);assert.ok(intensity>=.15&&intensity<=1);
    }
  }
  assert.ok(transitionIntensity('column',0,0)>transitionIntensity('column',0,10));
  assert.equal(transitionIntensity('column',0,0),transitionIntensity('reverse-column',0,10));
  assert.equal(transitionIntensity('edges-to-center',0,0),transitionIntensity('edges-to-center',0,10));
  assert.throws(()=>transitionIntensity('unknown',0,0));
});

test('plain-text copy retains six rows, blanks and characters without native codes', () => {
  const cells=Array(132).fill('Blank'); cells[0]='A'; cells[1]='Red'; cells[131]='Degree';
  const text=boardText(cells,{Blank:' ',A:'A',Degree:'°'});
  const rows=text.split('\n');
  assert.equal(rows.length,6); assert.ok(rows.every(row=>row.length===22));
  assert.equal(rows[0].slice(0,3),'A  '); assert.equal(rows[5][21],'°');
  assert.throws(()=>boardText([],{}));
});

test('full-board text copy pastes back without skipping automatically wrapped rows', () => {
  const source=new Draft(glyphs); source.write('A'.repeat(132));
  const target=new Draft(glyphs);
  target.write(boardText(source.cells,{A:'A'}));
  assert.deepEqual(target.cells,source.cells); assert.equal(target.caret,132);
  assert.equal(target.undoStack.length,1); target.history();
  assert.ok(target.cells.every(cell=>cell==='Blank'));
  const rows=new Draft(glyphs); rows.write('B'.repeat(22)+'\nC');
  assert.equal(rows.cells[22],'C');
});

test('copy writes only on an explicit supported request and reports blocked access', async () => {
  const writes=[]; const clipboard={writeText:async text=>writes.push(text)};
  assert.equal(await writeCopy('ABC',clipboard,false),false); assert.deepEqual(writes,[]);
  assert.equal(await writeCopy('ABC',null,true),false);
  assert.equal(await writeCopy('ABC',clipboard,true),true); assert.deepEqual(writes,['ABC']);
  assert.equal(await writeCopy('ABC',{writeText:async()=>{throw new Error('synthetic denial');}},true),false);
});

test('blank geometry, typed advancement and immutable snapshots', () => {
  const draft = new Draft(glyphs);
  draft.write('abc');
  assert.deepEqual(draft.cells.slice(0,3),['A','B','C']);
  assert.equal(draft.caret,3);
  const message = draft.message(); message.bits[0][0]='Z';
  assert.equal(draft.cells[0],'A');
  assert.equal(validateMessage(draft.message(),values).length,132);
});

test('character and overflow errors are atomic, including paste', () => {
  for(const text of ['abc🙂','ab\ud800','x'.repeat(133),'x'.repeat(4097)]) {
    const draft=new Draft(glyphs); const previous=draft.snapshot();
    assert.throws(()=>draft.write(text));
    assert.deepEqual(draft.snapshot(),previous); assert.equal(draft.undoStack.length,0);
  }
});

test('full board retains an end sentinel instead of overwriting the last cell', () => {
  const draft=new Draft(glyphs); draft.write('A'.repeat(132));
  assert.equal(draft.caret,132);
  assert.throws(()=>draft.write('B'));
  assert.equal(draft.cells[131],'A');
  draft.erase(true); assert.equal(draft.caret,131); assert.equal(draft.cells[131],'Blank');
});

test('multiline paste starts following lines at the next row; CR and tab normalize', () => {
  const draft=new Draft(glyphs); draft.select(5); draft.write('ab\r\nc\td');
  assert.deepEqual(draft.cells.slice(5,7),['A','B']);
  assert.deepEqual(draft.cells.slice(22,25),['C','Blank','D']);
  assert.equal(draft.caret,25);
  draft.select(131); const previous=draft.snapshot();
  assert.throws(()=>draft.write('A\nB')); assert.deepEqual(draft.snapshot(),previous);
});

test('enter and navigation are bounded with no silent row overflow', () => {
  const draft=new Draft(glyphs); draft.move(-1); assert.equal(draft.caret,0);
  draft.nextRow(); assert.equal(draft.caret,22);
  draft.select(131); assert.throws(()=>draft.nextRow());
  draft.move(22); assert.equal(draft.caret,131);
  for(const index of [-1,132,1.5,NaN]) assert.throws(()=>draft.select(index));
});

test('delete, undo, redo and new edits preserve bounded history', () => {
  const draft=new Draft(glyphs); draft.write('AB'); draft.erase(true);
  assert.equal(draft.cells[1],'Blank'); draft.history(); assert.equal(draft.cells[1],'B');
  draft.history(true); assert.equal(draft.cells[1],'Blank'); draft.history(); draft.write('C');
  assert.equal(draft.redoStack.length,0);
  for(let i=0;i<80;i++){draft.select(0);draft.write('A');}
  assert.equal(draft.undoStack.length,50);
});

test('vocabulary comes from the backend, without JavaScript case expansion', () => {
  const draft=new Draft({...glyphs,'°':'Degree','ſ':'S'});
  draft.write('°ſ'); assert.deepEqual(draft.cells.slice(0,2),['Degree','S']);
  for(const text of ['ß','ı','♥']) assert.throws(()=>draft.write(text));
});

test('malformed or native-code messages never pass frontend admission', () => {
  const good=new Draft(glyphs).message();
  for(const bad of [null,{}, {...good,version:true},{...good,bits:[[1]]},{...good,bits:Array(6).fill(Array(22).fill('unknown'))}]) assert.throws(()=>validateMessage(bad,values));
});
