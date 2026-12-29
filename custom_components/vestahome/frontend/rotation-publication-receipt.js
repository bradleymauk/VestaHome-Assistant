import {validScheduleId} from './connected-schedule-reader.js';
import {libraryError} from './library-client.js';

const identity=['collection','operation','target'];
const receipt=[...identity,'permit','name','zone','quiet_blocked','fingerprint','rotation_name','active_run'];
const original=[...identity,'publisher','revision','archived','acknowledged_slots','state'];
export const rotationRunStates=new Set(['active','completed','replaced','interrupted','uncertain','empty','blocked','acknowledged']);
const exact=(row,keys)=>!!row&&Object.keys(row).length===keys.length&&keys.every(key=>Object.hasOwn(row,key));
const text=(value,max)=>typeof value==='string'&&value.trim()&&value.length<=max&&!/[\x00-\x1f\x7f-\x9f]/.test(value);
const require=value=>{if(!value)throw libraryError('invalid_library_response');};

export function validRotationReference(row,collection,target){
  return exact(row,identity)&&identity.every(key=>validScheduleId(row[key]))&&row.collection===collection&&row.target===target;
}

// Verify the inner result. The Library transport authenticates only its envelope.
// A permit never doubles as a recovery reference or as evidence of a sent slot.
export function verifyRotationOutcome(row,expected,phase){
  require(row&&identity.every(key=>validScheduleId(row[key])&&row[key]===expected[key]));
  if(phase==='original'){
    require(exact(row,original)&&rotationRunStates.has(row.state)
      &&typeof row.revision==='string'&&/^[1-9]\d{0,18}$/.test(row.revision)&&BigInt(row.revision)<2n**63n
      &&(row.publisher===null||typeof row.publisher==='string'&&/^[!-~]{1,256}$/.test(row.publisher))
      &&typeof row.archived==='boolean'&&(row.archived
        ?row.acknowledged_slots===null&&!['active','uncertain'].includes(row.state)
        :Number.isInteger(row.acknowledged_slots)&&row.acknowledged_slots>=0&&row.acknowledged_slots<=120));
  }else{
    require(exact(row,[...receipt,'state','first_acknowledged'])&&validScheduleId(row.permit)
      &&text(row.name,100)&&text(row.zone,80)&&text(row.rotation_name,80)
      &&typeof row.quiet_blocked==='boolean'&&typeof row.first_acknowledged==='boolean'
      &&typeof row.fingerprint==='string'&&/^[a-f0-9]{64}$/.test(row.fingerprint)
      &&(row.active_run===null||validScheduleId(row.active_run)&&row.active_run!==row.operation));
    if(phase==='prepare')require(row.rotation_name===expected.rotation_name&&row.state==='prepared'&&!row.first_acknowledged);
    else require(phase==='execute'&&receipt.every(key=>row[key]===expected[key])
      &&['publishing','running','blocked','uncertain','expired'].includes(row.state));
  }
  return Object.freeze({...row});
}
