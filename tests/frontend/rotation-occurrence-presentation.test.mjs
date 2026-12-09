import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationCarousel} from '../../custom_components/vestahome/frontend/rotation-components.js';
import {validateOccurrencePresentation} from '../../custom_components/vestahome/frontend/rotation-preview-reader.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
const id='11111111-1111-4111-8111-111111111111',board='22222222-2222-4222-8222-222222222222';
const entry={id,board,message:{bits:Array.from({length:6},()=>Array(22).fill('Blank'))},transition:null};
const occurrence=()=>({id,board,private:true,synced:true,last_saver:{name:'Codex',accent:'#3B82F6',saved_utc:'2026-11-20T12:00:00Z'}});
test('Native occurrences render the board saver, privacy and sync separately and update without stale badges',()=>withRecordDom(()=>{
  const host=recordNode(),carousel=new RotationCarousel(host,node=>node.replaceChildren());
  const first=occurrence();carousel.render([entry],null,{occurrences:[first],synced:true});
  let option=carousel.items.children[0],author=option.querySelector('.author-preview');
  assert.equal(author.getAttribute('aria-label'),'Codex');assert.equal(author.style['--vh-author-accent'],'#3B82F6');assert.equal(author.tabIndex,-1);
  assert.ok(option.querySelector('[data-board-status="private"]'));assert.ok(option.querySelector('[data-board-status="synced"]'));assert.match(option.getAttribute('aria-label'),/Codex.*private/);
  carousel.render([entry],null,{occurrences:[{...first,private:false,last_saver:null}],synced:true});
  option=carousel.items.children[0];assert.equal(option.querySelectorAll('.author-preview').length,1);assert.equal(option.querySelector('.author-preview').getAttribute('aria-label'),'Unknown author');assert.equal(option.querySelector('[data-board-status="private"]'),null);
}));
test('Occurrence metadata rejects changed identity, cardinality, privacy and malformed saver fields',()=>{
  const value={definition:{entries:[entry]},occurrences:[occurrence()]},reject=()=>Error('invalid occurrence');
  validateOccurrencePresentation(value,reject);
  for(const bad of [[],[{...occurrence(),id:board}],[{...occurrence(),board:id}],[{...occurrence(),private:1}],[{...occurrence(),last_saver:{name:'Codex',accent:'red',saved_utc:'bad'}}]])assert.throws(()=>validateOccurrencePresentation({...value,occurrences:bad},reject),/invalid occurrence/);
});
