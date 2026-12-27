import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationCarousel,rotationOccurrenceCaption} from '../../custom_components/vestahome/frontend/rotation-components.js';
import {validateRotation} from '../../custom_components/vestahome/frontend/rotation-definition.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {connectedScheduleRow} from '../../custom_components/vestahome/frontend/connected-schedule-reader.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
import {isBundledSource} from '../../custom_components/vestahome/frontend/bundled-source-identities.js';
import {renderBoard} from '../../custom_components/vestahome/frontend/board-renderer.js';
const first='11111111-1111-4111-8111-111111111111',second='22222222-2222-4222-8222-222222222222';
const message=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const entry=id=>({id,board:first,message:message(),transition:null});
const definition=()=>({version:1,frequency_minutes:5,duration_minutes:20,entries:[entry(first),entry(second)]});
const values=new Set(['Blank']);

test('Unchanged carousel availability does not perform a layout pass',()=>{
  let layouts=0,stops=0;
  const carousel=Object.create(RotationCarousel.prototype),option={disabled:false};
  Object.assign(carousel,{disabled:false,holds:[{stop(){stops++;}}],items:{querySelectorAll:()=>[option]},sync(){layouts++;}});
  for(let index=0;index<500;index++)carousel.setDisabled(false);
  assert.equal(layouts,0);
  carousel.setDisabled(true);carousel.setDisabled(true);
  assert.equal(option.disabled,true);assert.equal(stops,1);assert.equal(layouts,1);
  carousel.setDisabled(false);
  assert.equal(option.disabled,false);assert.equal(layouts,2);
});

test('Rotation refresh retains unchanged pixels and badges while updating saver, privacy and sync',()=>withRecordDom(()=>{
    const entries=definition().entries,carousel=new RotationCarousel(recordNode(),(node,value)=>renderBoard(node,value.bits.flat(),{A:'a'},-1,[],'Preview'));
    const occurrences=entries.map(item=>({id:item.id,board:item.board,private:true,synced:true,last_saver:null}));
    occurrences[0].last_saver={name:'Codex',accent:'#3B82F6',saved_utc:'2026-11-20T12:00:00Z'};
    carousel.render(entries,first,{occurrences,synced:true});
    const option=carousel.items.children[0],author=option.querySelector('.author-preview');
    assert.equal(author.getAttribute('aria-label'),'Codex');assert.equal(author.style['--vh-author-accent'],'#3B82F6');assert.equal(author.tabIndex,-1);
    assert.match(option.getAttribute('aria-label'),/Codex.*private/);
    const preview=carousel.items.children[0].children[0],cells=[...preview.children].slice(0,132),status=carousel.items.children[0].children[2],badges=[...status.children];
    assert.deepEqual(badges.map(node=>node.dataset.boardStatus),['private','synced']);
    entries[0].message.bits[0][0]='A';carousel.render(entries,second,{occurrences,synced:true});
    assert.ok(carousel.items.children[0].children[0]===preview);assert.ok(cells.every((cell,index)=>preview.children[index]===cell));assert.equal(cells[0].textContent,'a');assert.ok(badges.every((badge,index)=>status.children[index]===badge));
    occurrences[0].private=false;occurrences[0].last_saver=null;carousel.render(entries,second,{occurrences,synced:true});
    assert.equal(option.querySelectorAll('.author-preview').length,1);
    assert.equal(option.querySelector('.author-preview').getAttribute('aria-label'),'Unknown author');
    assert.deepEqual([...status.children].map(node=>node.dataset.boardStatus),['synced']);assert.equal(option.getAttribute('aria-selected'),'false');
    occurrences[0].synced=false;carousel.render(entries,second,{occurrences,synced:true});
    assert.equal(status.children.length,0);
    carousel.dispose();assert.equal(carousel.records.size,0);
}));

test('Rotation timing accepts the approved endpoints and refuses invalid intervals',()=>{
  for(const frequency of [2,5,60])for(const duration of [10,20,240])assert.equal(validateRotation({...definition(),frequency_minutes:frequency,duration_minutes:duration},values).frequency_minutes,frequency);
  for(const frequency of [0,1,3,61])assert.throws(()=>validateRotation({...definition(),frequency_minutes:frequency},values));
  for(const duration of [5,11,241])assert.throws(()=>validateRotation({...definition(),duration_minutes:duration},values));
});

test('Rotation definitions admit Note only under a matching product scope',()=>{
  const note={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const rotation={...definition(),version:2,product:'Note',entries:definition().entries.map(entry=>({...entry,message:note}))};
  assert.equal(validateRotation(rotation,values,'Note'),rotation);
  assert.throws(()=>validateRotation(rotation,values));
  const mixed={...rotation,entries:[rotation.entries[0],entry(second)]};
  assert.throws(()=>validateRotation(mixed,values,'Note'));
  const transition={strategy:'column',step_size:1,step_interval_ms:50};
  const wave={...rotation,entries:[{...rotation.entries[0],transition}]};
  assert.equal(validateRotation(wave,values,'Note'),wave);
  assert.throws(()=>validateRotation({...wave,entries:[{...wave.entries[0],transition:{...transition,strategy:'edges-to-center'}}]},values,'Note'));
});

test('Shared occurrence captions match the WPF ordinal/transition/step/delay presentation',()=>{
  assert.equal(rotationOccurrenceCaption({transition:null},1),'1 · Classic · step 1 · 0 ms');assert.equal(rotationOccurrenceCaption({transition:{strategy:'column',step_size:2,step_interval_ms:75}},17),'17 · Wave · step 2 · 75 ms');
});
test('Rotation validation preserves repeated sources but refuses duplicate occurrence IDs and logical overflow',()=>{
  assert.equal(validateRotation(definition(),values).entries.length,2);
  const duplicate=definition();duplicate.entries[1].id=first;assert.throws(()=>validateRotation(duplicate,values));
  const bad=definition();bad.entries[0].message.bits[0].push('Blank');assert.throws(()=>validateRotation(bad,values));
});
test('Moving an occurrence preserves identity, message and per-board transition',()=>{
  const entries=definition().entries,owner=Object.assign(Object.create(RotationEditor.prototype),{entries,selected:first,owner:{working:false,client:{unresolved:false}},render(){this.renders=(this.renders||0)+1;}});
  entries[0].transition={strategy:'column',step_size:1,step_interval_ms:25};
  RotationEditor.prototype.move.call(owner,1);assert.equal(entries[1].id,first);assert.equal(entries[1].transition.strategy,'column');
  RotationEditor.prototype.move.call(owner,1);assert.equal(owner.renders,1);
});
test('Busy editor callbacks cannot reorder or remove a captured rotation',()=>{
  const entries=definition().entries,owner=Object.assign(Object.create(RotationEditor.prototype),{entries,selected:first,owner:{working:true,client:{unresolved:false}},render(){assert.fail('Busy callback rendered');}});
  RotationEditor.prototype.move.call(owner,1);RotationEditor.prototype.remove.call(owner);assert.equal(owner.entries.length,2);assert.equal(owner.entries[0].id,first);
});

test('only the current closed Library session can retire a rotation draft',()=>{
  const calls=[],editor={owner:{library:{open:true}},close(){calls.push('close');},resetDraft(force){calls.push(force);}};
  RotationEditor.prototype.libraryClosed.call(editor);assert.deepEqual(calls,[]);
  editor.owner.library.open=false;RotationEditor.prototype.libraryClosed.call(editor);assert.deepEqual(calls,['close',true]);
});
test('Carousel uses actual logical board controls, ordered options and accessible selection',()=>{
  const previous=globalThis.document;
  const element=()=>recordNode();
  globalThis.document={createElement:element};
  try{
    const host=element(),painted=[],selected=[];
    const entries=definition().entries;entries[1].name='Heart';
    const carousel=new RotationCarousel(host,(node,value)=>painted.push(value),id=>selected.push(id));carousel.render(entries,second);
    assert.equal(host.attributes.role,'group');assert.equal(carousel.items.attributes.role,'listbox');assert.equal(painted.length,2);assert.equal(carousel.items.children[1].attributes['aria-selected'],'true');
    assert.equal(carousel.items.children[1].title,'2 · Classic · step 1 · 0 ms · Heart');assert.equal(carousel.items.children[1].attributes['aria-label'],carousel.items.children[1].title);
    carousel.render(entries,second,{offset:32});assert.equal(carousel.items.children[1].title,'34 · Classic · step 1 · 0 ms · Heart');
    carousel.items.children[0].onclick();assert.deepEqual(selected,[first]);assert.equal(carousel.items.children[0].draggable,true);
    const scroll=[];carousel.items.scrollWidth=800;carousel.items.clientWidth=300;carousel.items.scrollLeft=0;carousel.items.scrollBy=value=>scroll.push(value);carousel.sync();
    assert.equal(carousel.previous.disabled,true);assert.equal(carousel.next.disabled,false);carousel.next.onclick();assert.deepEqual(scroll,[{left:238,behavior:'smooth'}]);
    host.ownerDocument={defaultView:{matchMedia:()=>({matches:true})}};carousel.next.onclick();assert.equal(scroll[1].behavior,'instant');
    carousel.setDisabled(true);carousel.next.onclick();assert.equal(scroll.length,2);assert.equal(carousel.previous.disabled,true);assert.equal(carousel.next.disabled,true);
    carousel.render([]);assert.equal(host.children.length,0);
  }finally{globalThis.document=previous;}
});

test('Every shared rotation carousel marks known package identities without changing wire definitions',()=>{
  const previous=globalThis.document;globalThis.document={createElement:()=>recordNode()};
  try{
    const entries=definition().entries;entries[0].board='b34fa6e0-4d76-4fcb-9f82-51dad74b0002';const before=JSON.stringify(entries);
    const carousel=new RotationCarousel(recordNode(),()=>{});carousel.render(entries);
    assert.equal(isBundledSource(entries[0].board),true);assert.equal(isBundledSource('b34fa6e0-4d76-4fcb-9f82-51dad74bdead'),false);
    assert.equal(carousel.items.children[0].children[0].children.filter(node=>node.className==='bundled-badge').length,1);
    assert.equal(carousel.items.children[1].children[0].children.filter(node=>node.className==='bundled-badge').length,0);
    assert.equal(JSON.stringify(entries),before);
  }finally{globalThis.document=previous;}
});
test('Private Assistant rotation metadata is admitted while private peer identity injection stays refused',()=>{
  const row={id:first,series_id:first,revision:1,target_id:first,local:'2027-01-01T12:00',zone:'UTC',repeat:'daily',state:'active',reason:'',private:true,redacted:false,own_group:true,can_edit:true,can_cancel:true,creator_computer:'vestahome_assistant',author:'VestaHome Assistant',author_accent:null,quiet_conflict:false,quiet_approved:false,content_kind:'rotation'};
  assert.equal(connectedScheduleRow(row),row);assert.throws(()=>connectedScheduleRow({...row,creator_computer:'another-computer',own_group:false}));
});
