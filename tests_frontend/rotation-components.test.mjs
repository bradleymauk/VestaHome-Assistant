import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationCarousel,validateRotation} from '../custom_components/vestahome/frontend/rotation-components.js';
import {RotationEditor} from '../custom_components/vestahome/frontend/rotation-editor.js';
import {connectedScheduleRow} from '../custom_components/vestahome/frontend/connected-schedule-reader.js';
const first='11111111-1111-4111-8111-111111111111',second='22222222-2222-4222-8222-222222222222';
const message=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const entry=id=>({id,board:first,message:message(),transition:null});
const definition=()=>({version:1,frequency_minutes:5,duration_minutes:20,entries:[entry(first),entry(second)]});
const values=new Set(['Blank']);

test('Rotation timing accepts the approved endpoints and refuses invalid intervals',()=>{
  for(const frequency of [2,5,60])for(const duration of [10,20,240])assert.equal(validateRotation({...definition(),frequency_minutes:frequency,duration_minutes:duration},values).frequency_minutes,frequency);
  for(const frequency of [0,1,3,61])assert.throws(()=>validateRotation({...definition(),frequency_minutes:frequency},values));
  for(const duration of [5,11,241])assert.throws(()=>validateRotation({...definition(),duration_minutes:duration},values));
});
test('Rotation validation preserves repeated sources but refuses duplicate occurrence IDs and logical overflow',()=>{
  assert.equal(validateRotation(definition(),values).entries.length,2);
  const duplicate=definition();duplicate.entries[1].id=first;assert.throws(()=>validateRotation(duplicate,values));
  const bad=definition();bad.entries[0].message.bits[0].push('Blank');assert.throws(()=>validateRotation(bad,values));
});
test('Moving an occurrence preserves identity, message and per-board transition',()=>{
  const entries=definition().entries,owner={entries,selected:first,owner:{working:false},render(){this.renders=(this.renders||0)+1;}};
  entries[0].transition={strategy:'column',step_size:1,step_interval_ms:25};
  RotationEditor.prototype.move.call(owner,1);assert.equal(entries[1].id,first);assert.equal(entries[1].transition.strategy,'column');
  RotationEditor.prototype.move.call(owner,1);assert.equal(owner.renders,1);
});
test('Busy editor callbacks cannot reorder or remove a captured rotation',()=>{
  const entries=definition().entries,owner={entries,selected:first,owner:{working:true},render(){assert.fail('Busy callback rendered');}};
  RotationEditor.prototype.move.call(owner,1);RotationEditor.prototype.remove.call(owner);assert.equal(owner.entries.length,2);assert.equal(owner.entries[0].id,first);
});
test('Carousel uses actual logical board controls, ordered options and accessible selection',()=>{
  const previous=globalThis.document;
  const element=()=>({children:[],attributes:{},dataset:{},classList:{add(){}},setAttribute(key,value){this.attributes[key]=value;},append(...children){this.children.push(...children);},replaceChildren(...children){this.children=children;}});
  globalThis.document={createElement:element};
  try{
    const host=element(),painted=[],selected=[];
    new RotationCarousel(host,(node,value)=>painted.push(value),id=>selected.push(id)).render(definition().entries,second);
    assert.equal(host.attributes.role,'listbox');assert.equal(painted.length,2);assert.equal(host.children[1].attributes['aria-selected'],'true');
    host.children[0].onclick();assert.deepEqual(selected,[first]);assert.equal(host.children[0].draggable,true);
  }finally{globalThis.document=previous;}
});
test('Private Assistant rotation metadata is admitted while private peer identity injection stays refused',()=>{
  const row={id:first,series_id:first,revision:1,target_id:first,local:'2027-01-01T12:00',zone:'UTC',repeat:'daily',state:'active',reason:'',private:true,redacted:false,own_group:true,can_edit:true,can_cancel:true,creator_computer:'vestahome_assistant',author:'VestaHome Assistant',author_accent:null,quiet_conflict:false,quiet_approved:false,content_kind:'rotation'};
  assert.equal(connectedScheduleRow(row),row);assert.throws(()=>connectedScheduleRow({...row,creator_computer:'another-computer',own_group:false}));
});
