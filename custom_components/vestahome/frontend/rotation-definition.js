import {ROTATION_LABELS} from './board-labels.js';
import {validateMessage,boardTransitionOptions} from './editor.js';
import {ROTATION_BLANK_ID} from './rotation-blank-source.js';

export function validateRotation(value,values,product='Flagship'){
  const require=condition=>{if(!condition)throw new Error('Invalid rotation.');};
  const note=product==='Note';
  require((note?value?.version===2&&value.product==='Note':
    product==='Flagship'&&value?.version===1&&!Object.hasOwn(value,'product'))&&
    Array.isArray(value.entries)&&value.entries.length<=120);
  require(Number.isInteger(value.frequency_minutes)&&[2,...Array.from({length:12},(_,i)=>(i+1)*5)].includes(value.frequency_minutes));
  require(Number.isInteger(value.duration_minutes)&&value.duration_minutes>=10&&value.duration_minutes<=240&&value.duration_minutes%5===0);
  if(new TextEncoder().encode(JSON.stringify(value)).length>245760)throw Object.assign(new Error(ROTATION_LABELS.RotationLimit),{code:'rotation_limit'});
  const ids=new Set(),uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
  for(const entry of value.entries){
    require(uuid.test(entry.id)&&uuid.test(entry.board)&&entry.id!=='00000000-0000-0000-0000-000000000000'&&entry.board!=='00000000-0000-0000-0000-000000000000'&&!ids.has(entry.id));ids.add(entry.id);validateMessage(entry.message,values,product);
    if(entry.board===ROTATION_BLANK_ID)require(entry.message.bits.every(row=>row.every(bit=>bit==='Blank')));
    if(entry.transition!==null){const t=entry.transition;boardTransitionOptions(t.strategy,t.step_size??1,t.step_interval_ms??0,note?"Note":"Flagship");}
  }
  return value;
}
