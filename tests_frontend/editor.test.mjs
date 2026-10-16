import test from 'node:test';
import assert from 'node:assert/strict';
import { Draft, validateMessage, boardText, writeCopy } from '../custom_components/vestahome/frontend/editor.js';

const glyphs = Object.fromEntries([... ' ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'].map(c=>[c,c===' '?'Blank':c.toUpperCase()]));
const values = new Set(['Blank', ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ']);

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
