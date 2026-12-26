import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {PATTERN_COLORS,createColorPattern,ColorPatternState} from '../../custom_components/vestahome/frontend/color-pattern.js';

const vectors=JSON.parse(readFileSync(new URL('../../contracts/spec/test-vectors/color-pattern-v1.json',import.meta.url),'utf8'));
// The pin supplies inputs, placement and solid colors. Retire these frozen draws
// with the authenticated import of the seven-color vectors.
const draws=JSON.parse(readFileSync(new URL('../fixtures/color-pattern-random.json',import.meta.url),'utf8'));
test('Browser generator independently matches every cell of both products in all seventeen cases',()=>{
  assert.equal(vectors.schemaVersion,1);assert.deepEqual(PATTERN_COLORS,vectors.palette);assert.equal(vectors.cases.length,17);
  for(const {id,color,randomColors,density,seed,rows:pattern} of vectors.cases){
    let draw=0;
    const expected=[...pattern.join('')].map(symbol=>vectors.legend[randomColors&&symbol!=='.'?draws[seed][draw++]:symbol]);
    if(randomColors)assert.equal(expected.includes('Black'),false);
    for(const [product,rows,columns] of [['Flagship',6,22],['Note',3,15]]){
      const message=createColorPattern({color,randomColors,density,seed},product);
      const bits=Array.from({length:rows},(_,row)=>expected.slice(row*columns,(row+1)*columns));
      assert.deepEqual(message,{version:1,rows,columns,bits},id);
      assert.equal(Object.isFrozen(message.bits[0]),true);
    }
  }
});
test('Pattern inputs reject coercion, non-finite or out-of-range values and unknown members',()=>{
  const base={color:'Blue',randomColors:false,density:.5,seed:42};
  for(const invalid of [null,undefined,[],{...base,extra:true},{...base,seed:undefined}])assert.throws(()=>createColorPattern(invalid),{code:'invalid_color_pattern'});
  for(const [key,values] of Object.entries({color:['Blank','blue',true,null],randomColors:[1,'true',null],density:[-.1,1.1,NaN,Infinity,-Infinity,true,'0.5'],seed:[true,42.5,'42',-2147483649,2147483648]}))for(const value of values)assert.throws(()=>createColorPattern({...base,[key]:value}),{code:'invalid_color_pattern'});
});
test('Note uses the same seeded stream and palette in its own 3 by 15 frame',()=>{
  const settings={color:'Blue',randomColors:true,density:.42,seed:42};
  const flagship=createColorPattern(settings),note=createColorPattern(settings,'Note');
  assert.equal(note.rows,3);assert.equal(note.columns,15);
  assert.deepEqual(note.bits.flat(),flagship.bits.flat().slice(0,45));
  assert.throws(()=>createColorPattern(settings,'Unknown'),{code:'invalid_color_pattern'});
});
test('Color state preserves its seed on mode/color edits, retains hidden solid color, and renews density only on a real change',()=>{
  let calls=0;const state=new ColorPatternState({seedSource:()=>++calls});assert.equal(calls,1);assert.deepEqual(state.snapshot(),{color:'Orange',randomColors:false,density:1,seed:1});
  state.configure({color:'Blue'});state.configure({randomColors:true});const random=createColorPattern(state.snapshot());state.configure({color:'Red'});assert.deepEqual(createColorPattern(state.snapshot()),random);assert.equal(calls,1);state.configure({randomColors:false});assert.equal(state.color,'Red');
  assert.equal(state.configure({percent:37.5}),true);assert.equal(calls,2);assert.equal(state.snapshot().density,.375);assert.equal(state.configure({percent:37.5}),false);assert.equal(calls,2);assert.equal(state.configure({}),false);assert.equal(Object.isFrozen(state.snapshot()),true);
});
test('Failed controls or entropy never partially change options or request persistence',()=>{
  const state=new ColorPatternState({seedSource:()=>42}),before=state.snapshot();for(const change of [{percent:NaN},{percent:101},{percent:'50'},{randomColors:1},{color:'Blank'},{extra:1},null]){assert.throws(()=>state.configure(change),{code:'invalid_color_pattern'});assert.deepEqual(state.snapshot(),before);}
  state.seedSource=()=>NaN;assert.throws(()=>state.configure({percent:25}),{code:'invalid_color_pattern'});assert.deepEqual(state.snapshot(),before);
});
