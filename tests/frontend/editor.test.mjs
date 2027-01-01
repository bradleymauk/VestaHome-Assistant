import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Draft, validateMessage, writeCopy, COLOR_VALUES, TRANSITIONS, transitionIntensity, transitionOptions, transitionLimit, transitionGroups, previewTimeline, applicationPreviewTimeline, PreviewPlayer } from '../../custom_components/vestahome/frontend/editor.js';

const glyphs = Object.fromEntries([... ' ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'].map(c=>[c,c===' '?'Blank':c.toUpperCase()]));
const values = new Set(['Blank', ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ']);
const animationVectors=JSON.parse(readFileSync(new URL('../../contracts/spec/test-vectors/animation-v1.json',import.meta.url),'utf8'));
const flapOrder=['A',...animationVectors.bits.find(item=>item.source==='Violet'&&item.target==='Blue').expected.slice(1),'Violet'];

test('Note transition strategies visit all 45 cells once',()=>{
  for(const strategy of ['column','reverse-column','edges-to-center','row','diagonal','random']){
    const cells=transitionGroups(strategy,1,()=>.25,'Note').flat();
    assert.deepEqual(cells.sort((left,right)=>left-right),Array.from({length:45},(_,index)=>index));
  }
  assert.deepEqual(transitionGroups('edges-to-center',1,()=>.25,'Note').at(-1),[7,22,37]);
  assert.equal(transitionLimit('row','Note'),3);
});

test('Application flap speed changes cadence without mutating the logical source or target',()=>{
  const source=Array(132).fill('Blank'),target=Array(132).fill('A'),before=[...source];
  const slow=applicationPreviewTimeline(source,target,flapOrder,'Black',{},1),fast=applicationPreviewTimeline(source,target,flapOrder,'Black',{},5);
  assert.deepEqual(slow.map(frame=>frame.changes),fast.map(frame=>frame.changes));assert.ok(slow.at(-1).at>fast.at(-1).at);
  assert.deepEqual(source,before);assert.deepEqual(target,Array(132).fill('A'));assert.deepEqual(applicationPreviewTimeline(source,source,flapOrder,'Black'),[]);
});

test('A logical value and a pasted block use the same frame alphabet before any edit',()=>{
  const vocabulary=new Set([...values,'Degree']);
  for(const product of ['Flagship','Note'])for(const text of ['Degree',JSON.stringify({version:1,rows:1,columns:2,bits:[['A','Degree']]})]){
    const draft=new Draft(glyphs,product);
    draft.select(3);
    const before=draft.snapshot();
    if(product==='Note'){
      assert.throws(()=>draft.paste(text,vocabulary));
      assert.deepEqual(draft.snapshot(),before);
      assert.equal(draft.revision,0);
      assert.equal(draft.undoStack.length,0);
    }else{
      draft.paste(text,vocabulary);
      assert.ok(validateMessage(draft.message(),vocabulary,product).includes('Degree'));
      draft.history();
      assert.deepEqual(draft.snapshot(),before);
    }
  }
});

test('Full selection copies exact colors and blanks without shifting at the board edge',()=>{
  for(const product of ['Flagship','Note']){
    const source=new Draft(glyphs,product),target=new Draft(glyphs,product),vocabulary=new Set([...values,'Red','Blue']);
    source.cells[0]='A';source.cells[source.columns+2]='Red';source.cells[source.cellCount-1]='Blue';
    source.select(source.cellCount-1,true);
    const original=source.snapshot(),text=source.copy();
    target.paste(text,vocabulary);assert.deepEqual(target.cells,original.cells);assert.deepEqual(source.snapshot(),original);
    target.history();assert.deepEqual(target.cells,Array(source.cellCount).fill('Blank'));
    target.select(1);assert.throws(()=>target.paste(text,vocabulary));assert.deepEqual(target.cells,Array(source.cellCount).fill('Blank'));
  }
});

test('single selected bit copies only that logical cell and pastes at the final cell',()=>{
  for(const value of ['A','Red','Blank']) {
    const source=new Draft(glyphs);source.cells[24]=value;source.select(24);
    const text=source.copy();
    assert.equal(text,value);
    const target=new Draft(glyphs);target.select(131);
    target.paste(text,new Set([...values,'Red']));
    assert.equal(target.cells[131],value);
    assert.deepEqual(target.cells.slice(0,131),Array(131).fill('Blank'));
    target.history();assert.equal(target.cells[131],'Blank');
    assert.equal(source.cells[24],value);
  }
});

test('transition options omit Classic/defaults and validate whole-number semantic bounds',()=>{
  assert.deepEqual(transitionOptions('',NaN,NaN),{});
  for(const [strategy,limit] of [['row',6],['diagonal',27],['random',132],['column',22],['edges-to-center',22]]) {
    assert.equal(transitionLimit(strategy),limit);
    assert.deepEqual(transitionOptions(strategy,limit,0),{strategy,step_size:limit});
    assert.equal(transitionOptions(strategy,1,10000).step_interval_ms,10000);
    for(const size of [0,limit+1,1.5,NaN])assert.throws(()=>transitionOptions(strategy,size,0));
    for(const delay of [-1,10001,.5,NaN])assert.throws(()=>transitionOptions(strategy,1,delay));
  }
});

test('browser logical activation groups consume the existing shared transition recipes',()=>{
  for(const recipe of animationVectors.transitions) {
    const groups=transitionGroups(recipe.strategy,recipe.stepSize,()=>.25);
    assert.equal(new Set(groups.flat()).size,132);assert.equal(groups.flat().length,132);
    if(recipe.axis==='random') {let count=0;assert.deepEqual(groups.map(group=>count+=group.length),recipe.changedCounts);continue;}
    const expected=recipe.groups.map(group=>Array.from({length:132},(_,index)=>index).filter(index=>group.includes(recipe.axis==='row'?Math.floor(index/22):recipe.axis==='diagonal'?Math.floor(index/22)+index%22:index%22)).sort((a,b)=>a-b));
    assert.deepEqual(groups.map(group=>[...group].sort((a,b)=>a-b)),expected);
  }
});

test('preview uses shared forward flap/finish recipes and preserves source and target',()=>{
  assert.equal(flapOrder.length,64);
  for(const recipe of animationVectors.bits) {
    const source=Array(132).fill('A'),target=[...source];source[0]=recipe.source;target[0]=recipe.target;
    const timeline=previewTimeline(source,target,flapOrder,recipe.appearance,'',1,0);
    assert.deepEqual(timeline.map(frame=>frame.changes[0][1]),recipe.expected);
    assert.equal(source[0],recipe.source);assert.equal(target[0],recipe.target);
    assert.deepEqual(timeline.map(frame=>frame.at),recipe.expected.map((_,index)=>(index+1)*18));
  }
  const source=Array(132).fill('A'),target=Array(132).fill('B');
  const timed=previewTimeline(source,target,flapOrder,'Black','column',1,100);
  assert.equal(timed.at(-1).at,2118);assert.equal(timed.flatMap(frame=>frame.changes).length,132);
  assert.deepEqual(previewTimeline(source,source,flapOrder,'Black','',1,0),[]);
  assert.throws(()=>previewTimeline(source,target,[],'Black','',1,0));
});

test('preview player owns one timer and fences stopped/replaced late callbacks',()=>{
  let now=0,next=0;const callbacks=new Map(),renders=[];let finished=0;
  const clock={now:()=>now,set:callback=>{callbacks.set(++next,callback);return next;},clear:timer=>callbacks.delete(timer)};
  const player=new PreviewPlayer(cells=>renders.push(cells),()=>finished++,clock);
  const source=Array(132).fill('A'),events=[{at:18,changes:[[0,'B']]},{at:36,changes:[[1,'C']]}];
  player.play(source,events);assert.equal(callbacks.size,1);const stale=callbacks.values().next().value;
  player.stop();assert.equal(callbacks.size,0);stale();assert.equal(renders.at(-1)[0],'A');
  player.play(source,events);const timer=callbacks.keys().next().value,run=callbacks.get(timer);callbacks.delete(timer);now=40;run();
  assert.equal(callbacks.size,0);assert.equal(player.active,false);assert.equal(finished,1);assert.equal(renders.at(-1)[0],'B');assert.equal(renders.at(-1)[1],'C');
  player.play(source,events);const old=callbacks.values().next().value;player.play(source,[]);old();assert.equal(finished,2);assert.equal(callbacks.size,0);
});

test('rectangular selection supports reversed bounds, fill/delete and selection-aware undo',()=>{
  const draft=new Draft(glyphs);draft.select(46);draft.select(23,true);
  assert.deepEqual(draft.indices(),[23,24,45,46]);const selected=draft.snapshot();
  draft.paint('Blue');assert.ok(draft.indices().every(index=>draft.cells[index]==='Blue'));
  draft.history();assert.deepEqual(draft.snapshot(),selected);draft.history(true);
  draft.write('A');assert.ok(draft.indices().every(index=>draft.cells[index]==='A'));
  draft.erase();assert.ok(draft.indices().every(index=>draft.cells[index]==='Blank'));
  draft.history();assert.ok(draft.indices().every(index=>draft.cells[index]==='A'));
  draft.move(1);assert.equal(draft.indices().length,1);draft.move(22,true);assert.equal(draft.indices().length,2);
});

test('logical rectangle copy/paste preserves colors, validates canonical documents and rejects overflow atomically',()=>{
  const draft=new Draft(glyphs);draft.select(0);draft.select(23,true);draft.paint('Red');
  const text=draft.copy();const target=new Draft(glyphs);target.select(25);target.paste(text,new Set([...values,'Red']));
  assert.deepEqual(target.indices(),[25,26,47,48]);assert.ok(target.indices().every(index=>target.cells[index]==='Red'));
  target.history();assert.ok(target.cells.every(value=>value==='Blank'));
  for(const bad of [text.replace('Red','Unknown'),text.replace('"version":1','"version":1,"version":1'),text.replace('"version":1','"version":2'),'{bad',text.slice(0,-1)+',"extra":0}']) {
    const before=target.snapshot();assert.throws(()=>target.paste(bad,new Set([...values,'Red'])));assert.deepEqual(target.snapshot(),before);
  }
  target.select(131);const before=target.snapshot();assert.throws(()=>target.paste(text,new Set([...values,'Red'])));assert.deepEqual(target.snapshot(),before);
  assert.throws(()=>target.paste('{'.repeat(8193),values));
});

test('plain text over a rectangle starts at its top-left and remains atomic',()=>{
  const draft=new Draft(glyphs);draft.select(0);draft.select(131,true);const before=draft.snapshot();
  draft.paste('HELLO',values);assert.deepEqual(draft.cells.slice(0,5),[...'HELLO']);assert.equal(draft.caret,5);
  draft.history();assert.deepEqual(draft.snapshot(),before);assert.throws(()=>draft.paste('A'.repeat(133),values));assert.deepEqual(draft.snapshot(),before);
});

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

test('row alignment moves each selected row independently and preserves selection and undo',()=>{
  for(const [alignment,first,second] of [['start',0,0],['center',9,10],['end',19,21]]){
    const draft=new Draft(glyphs);
    draft.cells[27]='A';draft.cells[29]='Red';draft.cells[47]='B';draft.cells[72]='C';
    draft.select(51);draft.select(0,true);
    const original=draft.snapshot();
    draft.alignRows(alignment);
    const expected=Array(132).fill('Blank');
    expected[22+first]='A';expected[24+first]='Red';expected[44+second]='B';expected[72]='C';
    assert.deepEqual(draft.cells,expected);
    assert.equal(draft.caret,original.caret);assert.equal(draft.anchor,original.anchor);
    draft.alignRows(alignment);assert.equal(draft.undoStack.length,1);
    draft.history();assert.deepEqual(draft.snapshot(),original);
  }
  const draft=new Draft(glyphs);
  draft.cells[27]='A';draft.cells[47]='B';draft.select(23);draft.alignRows('start');
  assert.equal(draft.cells[22],'A');assert.equal(draft.cells[47],'B');
});

for(const [product,rows,columns,glyph] of [['Flagship',6,22,'Degree'],['Note',3,15,'Heart']])
test(`${product} aligns, copies, pastes and clears its whole typed draft`,()=>{
  const accepted=new Set(['Blank','A','B','Red',glyph]);
  const draft=new Draft({A:'A',B:'B'},product);
  draft.cells[4]='A';draft.cells[6]='Red';draft.cells[columns+3]=glyph;draft.cells[2*columns+2]='B';
  draft.select(0);draft.select(columns+3,true);
  const before=draft.snapshot();
  draft.alignRows('end');
  assert.equal(draft.cells[columns-3],'A');
  assert.equal(draft.cells[columns-1],'Red');
  assert.equal(draft.cells[2*columns-1],glyph);
  assert.equal(draft.cells[2*columns+2],'B');
  assert.equal(draft.caret,before.caret);
  draft.history();assert.deepEqual(draft.snapshot(),before);
  draft.align('vertical','end');
  assert.equal(draft.message().bits[rows-1][2],'B');
  const frame=draft.message();
  draft.select(0);draft.select(rows*columns-1,true);
  const copied=draft.copy();
  const replacement=new Draft({},product);
  replacement.paste(copied,accepted);
  assert.deepEqual(replacement.message(),frame);
  replacement.clear();assert.ok(replacement.cells.every(value=>value==='Blank'));
  replacement.history();assert.deepEqual(replacement.message(),frame);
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

test('transition descriptors include default omission and all six existing strategies', () => {
  assert.deepEqual(TRANSITIONS.map(item=>item.value),['','column','reverse-column','edges-to-center','row','diagonal','random']);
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

test('Full-board text paste preserves explicit line breaks after automatically wrapped rows', () => {
  const source=new Draft(glyphs);source.write('A'.repeat(132));
  const target=new Draft(glyphs);
  target.write(Array(6).fill('A'.repeat(22)).join('\n'));
  assert.deepEqual(target.cells,source.cells); assert.equal(target.caret,131);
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

test('full board retains the last selected cell and quietly consumes exhausted typing', () => {
  const draft=new Draft(glyphs); draft.write('A'.repeat(132));
  assert.equal(draft.caret,131);
  draft.type('B');
  assert.equal(draft.cells[131],'A');
  draft.erase(true);assert.equal(draft.caret,131);assert.equal(draft.cells[131],'Blank');
  draft.type('B');assert.equal(draft.cells[131],'B');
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
  draft.select(131); draft.nextRow();assert.equal(draft.caret,131);
  draft.move(22); assert.equal(draft.caret,131);
  for(const index of [-1,132,1.5,NaN]) assert.throws(()=>draft.select(index));
});

test('delete, undo, redo and new edits preserve bounded history', () => {
  const draft=new Draft(glyphs); draft.write('AB'); draft.select(1);draft.erase(true);
  assert.equal(draft.cells[1],'Blank'); draft.history(); assert.equal(draft.cells[1],'B');
  draft.history(true); assert.equal(draft.cells[1],'Blank'); draft.history(); draft.write('C');
  assert.equal(draft.redoStack.length,0);
  for(let i=0;i<80;i++){draft.select(0);draft.write(i%2?'A':'B');}
  assert.equal(draft.undoStack.length,25);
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
