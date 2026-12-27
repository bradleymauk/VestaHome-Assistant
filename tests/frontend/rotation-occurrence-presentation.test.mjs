import test from 'node:test';
import assert from 'node:assert/strict';
import {validateOccurrencePresentation} from '../../custom_components/vestahome/frontend/rotation-preview-reader.js';
const id='11111111-1111-4111-8111-111111111111',board='22222222-2222-4222-8222-222222222222';
const entry={id,board,message:{bits:Array.from({length:6},()=>Array(22).fill('Blank'))},transition:null};
const occurrence=()=>({id,board,private:true,synced:true,last_saver:{name:'Codex',accent:'#3B82F6',saved_utc:'2026-11-20T12:00:00Z'}});
test('Occurrence metadata rejects changed identity, cardinality, privacy and malformed saver fields',()=>{
  const value={definition:{entries:[entry]},occurrences:[occurrence()]},reject=()=>Error('invalid occurrence');
  validateOccurrencePresentation(value,reject);
  for(const bad of [[],[{...occurrence(),id:board}],[{...occurrence(),board:id}],[{...occurrence(),private:1}],[{...occurrence(),last_saver:{name:'Codex',accent:'red',saved_utc:'bad'}}]])assert.throws(()=>validateOccurrencePresentation({...value,occurrences:bad},reject),/invalid occurrence/);
});
