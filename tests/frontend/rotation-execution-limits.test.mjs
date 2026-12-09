import test from 'node:test';
import assert from 'node:assert/strict';
import {validateRotation} from '../../custom_components/vestahome/frontend/rotation-definition.js';
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const message=bit=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill(bit))});
const definition=(count,bit='Blank')=>({version:1,frequency_minutes:2,duration_minutes:240,entries:Array.from({length:count},(_,i)=>({id:id(i+1),board:id(999),transition:null,message:message(bit)}))});
test('Execution limits reject oversize captured content and zero UUIDs before publication',()=>{
  const values=new Set(['Blank','RightParenthesis']);assert.equal(validateRotation(definition(120),values).entries.length,120);
  assert.throws(()=>validateRotation(definition(121),values));
  assert.throws(()=>validateRotation(definition(120,'RightParenthesis'),values),error=>error.code==='rotation_limit');
  const zero=definition(1);zero.entries[0].board='00000000-0000-0000-0000-000000000000';assert.throws(()=>validateRotation(zero,values));
});
