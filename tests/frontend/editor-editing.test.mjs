import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {Draft,EDIT_HISTORY_CAPACITY,EDIT_TEXT} from '../../custom_components/vestahome/frontend/editor.js';

const glyphs=Object.fromEntries([...' ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'].map(c=>[c,c===' '?'Blank':c.toUpperCase()]));
const values=new Set(['Blank',...'ABCDEFGHIJKLMNOPQRSTUVWXYZ','Red','Orange','Yellow','Green','Blue','Violet','White','Black','Heart']);

test('Pinned shared Enter, clipboard and 25-entry undo vectors match actual Draft operations',()=>{
  const vectors=JSON.parse(readFileSync(new URL('../../contracts/spec/test-vectors/playground-editing-v1.json',import.meta.url),'utf8'));
  assert.equal(EDIT_HISTORY_CAPACITY,vectors.undoCapacity);
  for(const item of vectors.enter){const d=new Draft(glyphs);d.select(item.start[0]*22+item.start[1]);d.nextRow();assert.equal(d.caret,item.expected[0]*22+item.expected[1]);}
  for(const item of vectors.clipboard){const d=new Draft(glyphs);if(item.valid)d.paste(item.text,values);else assert.throws(()=>d.paste(item.text,values),{message:EDIT_TEXT.invalidClipboard});}
});

test('Backspace clears current before moving left across a row; Delete advances; range keeps bounds',()=>{
  for(const product of ['Note','Flagship'])for(const backward of [false,true]){
    const d=new Draft(glyphs,product),start=d.columns;
    d.cells[start-1]='A';d.cells[start]='B';d.select(start);const before=d.snapshot();
    d.erase(backward);assert.equal(d.cells[start-1],'A');assert.equal(d.cells[start],'Blank');
    assert.equal(d.caret,start+(backward?-1:1));
    d.history();assert.deepEqual(d.snapshot(),before);d.history(true);assert.equal(d.cells[start],'Blank');
    const last=d.cellCount-1,corner=last-d.columns-2;
    d.cells.fill('A');d.select(last);d.select(corner,true);const selected=d.snapshot();
    d.erase(backward);
    assert.equal(d.caret,corner);assert.equal(d.anchor,last);assert.equal(d.indices().length,6);
    assert.ok(d.indices().every(i=>d.cells[i]==='Blank'));assert.equal(d.cells[corner-1],'A');
    d.history();assert.deepEqual(d.snapshot(),selected);
  }
});

test('Shift colors fill single/range; CapsLock text is not a color; Heart requires explicit capability',()=>{
  for(const [key,value] of Object.entries({R:'Red',O:'Orange',Y:'Yellow',G:'Green',B:'Blue',V:'Violet',W:'White',K:'Black'})){
    const d=new Draft(glyphs);d.type(key,{shift:true});assert.equal(d.cells[0],value);assert.equal(d.caret,1);
    d.select(23);d.select(47,true);d.type(key,{shift:true});assert.ok(d.indices().every(i=>d.cells[i]===value));assert.equal(d.caret,47);
  }
  const d=new Draft(glyphs);d.type('R');assert.equal(d.cells[0],'R');d.type('H',{shift:true});assert.equal(d.cells[1],'H');
  d.type('H',{shift:true,supportsHeart:true});assert.equal(d.cells[2],'Heart');
});

test('Final cell, unsupported direct typing and Enter exhaustion stay quiet without an unusable caret',()=>{
  const d=new Draft(glyphs);d.select(131);d.type('A');assert.equal(d.caret,131);assert.equal(d.exhausted,true);
  const before=d.snapshot();d.type('B');d.erase();d.nextRow();assert.deepEqual(d.snapshot(),before);
  d.paint('Red');assert.equal(d.cells[131],'Red');d.select(0);const selected=d.snapshot();d.type('_');assert.deepEqual(d.snapshot(),selected);
  assert.throws(()=>d.paste('_',values),/Unsupported character/);
  d.select(25);d.nextRow();assert.equal(d.caret,44);assert.equal(d.anchor,44);
});

test('No-op erase/type/fill/clear preserve redo and content revision; Clear preserves range and restores it',()=>{
  for(const operation of [d=>d.erase(),d=>d.type(' '),d=>d.fill('Blank'),d=>d.clear()]){
    const d=new Draft(glyphs);d.fill('A');d.history();const revision=d.revision;operation(d);
    assert.equal(d.revision,revision);assert.equal(d.redoStack.length,1);assert.equal(d.undoStack.length,0);d.history(true);assert.equal(d.cells[0],'A');
  }
  const d=new Draft(glyphs);d.cells.fill('A');d.select(47);d.select(23,true);const before=d.snapshot();d.clear();
  assert.equal(d.caret,23);assert.equal(d.anchor,47);assert.ok(d.cells.every(v=>v==='Blank'));d.history();assert.deepEqual(d.snapshot(),before);
});

test('Undo and redo retain exactly 25 changed boards with independent selection snapshots',()=>{
  assert.equal(EDIT_HISTORY_CAPACITY,25);const d=new Draft(glyphs);
  for(let i=0;i<30;i++){d.select(i);d.fill('A');}assert.equal(d.undoStack.length,25);
  for(let i=0;i<25;i++)d.history();assert.equal(d.cells.filter(v=>v==='A').length,5);assert.equal(d.redoStack.length,25);
  for(let i=0;i<25;i++)d.history(true);assert.equal(d.cells.filter(v=>v==='A').length,30);assert.equal(d.undoStack.length,25);
});

test('Clipboard allows whitespace/order/casing while rejecting duplicate aliases, unknown fields and numeric names atomically',()=>{
  const d=new Draft(glyphs);d.paste('{ "Bits": [["A","Red"]], "Columns": 2, "Rows": 1, "Version": 1 }',values);
  assert.deepEqual(d.cells.slice(0,2),['A','Red']);const before=d.snapshot();
  for(const text of ['{"version":1,"Version":1,"rows":1,"columns":1,"bits":[["A"]]}','{"version":1,"rows":1,"columns":1,"bits":[["1"]],"extra":0}','{"version":1,"rows":1,"columns":1,"bits":[[1]]}','{"version":1,"rows":1,"columns":1,"bits":[["999"]]}']){
    assert.throws(()=>d.paste(text,values),{message:EDIT_TEXT.invalidClipboard});assert.deepEqual(d.snapshot(),before);
  }
  d.select(131);assert.throws(()=>d.paste('{"version":1,"rows":1,"columns":2,"bits":[["A","B"]]}',values),{message:EDIT_TEXT.pasteOverflow});
});
