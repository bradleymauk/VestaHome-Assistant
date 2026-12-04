import {validateMessage} from './editor.js';
import {validateRotation} from './rotation-components.js';

const fail=()=>Object.assign(new Error('Shared schedules are unavailable. Refresh before continuing.'),{code:'connected_schedules_unavailable'});
const require=value=>{if(!value)throw fail();};
const id=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&!/^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(value);
const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const object=value=>value&&typeof value==='object'&&!Array.isArray(value);
const text=(value,max,empty=false)=>typeof value==='string'&&value.length>=(empty?0:1)&&value.length<=max&&!/[\u0000-\u001f\u007f]/.test(value);
const optional=(value,max)=>value===null||text(value,max);
const immutable=value=>{if(value&&typeof value==='object'){Object.values(value).forEach(immutable);Object.freeze(value);}return value;};
export function connectedScheduleRow(row,{payload=false}={}){
  require(object(row)&&id(row.id)&&id(row.series_id)&&Number.isSafeInteger(row.revision)&&row.revision>0&&text(row.target_id,64)&&text(row.zone,80)&&text(row.reason,80,true)&&['active','paused','claimed','missed','uncertain'].includes(row.state)&&['once','daily','weekly'].includes(row.repeat));
  require(typeof row.local==='string'&&/^(?!0000)\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(row.local)&&!Number.isNaN(Date.parse(row.local+'Z'))&&new Date(row.local+'Z').toISOString().slice(0,16)===row.local);
  for(const key of ['private','redacted','own_group','can_edit','can_cancel','quiet_conflict','quiet_approved'])require(typeof row[key]==='boolean');
  require(!row.redacted||row.private);
  require(!row.private||row.redacted||row.own_group&&row.creator_computer==='vestahome_assistant'&&row.author==='VestaHome Assistant'&&row.content_kind==='rotation');
  require(optional(row.author,100)&&optional(row.creator_computer,128)&&(row.author_accent===null||/^#[0-9a-fA-F]{6}$/.test(row.author_accent)));
  if(row.redacted)require(row.private&&!row.own_group&&!row.can_edit&&row.author===null&&row.author_accent===null&&row.creator_computer===null&&row.reason==='');
  if(Object.hasOwn(row,'can_retime'))require(!row.can_edit&&!row.own_group&&typeof row.can_retime==='boolean');
  if(!payload||row.redacted)require(!Object.hasOwn(row,'message')&&!Object.hasOwn(row,'options'));
  return row;
}

// Reads only. No local store, initialization, mutation, handoff or fallback to v1.
export class ConnectedScheduleReader{
  constructor(getHass,values){this.getHass=getHass;this.values=values;this.scope=null;this.epoch=0;}
  clear(){this.epoch++;this.scope=null;}
  async exchange(request,hass,epoch){
    require(hass?.connection?.connected!==false&&hass?.callWS);
    const reply=await hass.callWS({type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,...request})});
    require(epoch===this.epoch&&this.getHass()?.connection===hass.connection&&hass.connection.connected!==false&&typeof reply?.payload==='string'&&new TextEncoder().encode(reply.payload).length<=262144);
    const value=JSON.parse(reply.payload);require(object(value)&&Object.keys(value).sort().join()==='result,version'&&value.version===2);return value.result;
  }
  async policy(hass,epoch){const policy=await this.exchange({op:'policy'},hass,epoch);require(object(policy)&&id(policy.collection)&&counter(policy.generation)&&counter(policy.policy_revision)&&policy.role===null&&policy.group===null);return policy;}
  async check(before,hass,epoch){const after=await this.policy(hass,epoch);require(after.collection===before.collection&&after.generation===before.generation&&after.policy_revision===before.policy_revision);}
  async list(){
    const hass=this.getHass(),epoch=this.epoch,policy=await this.policy(hass,epoch);
    const page=await this.exchange({op:'schedules',collection:policy.collection,timing_edits:1},hass,epoch);
    if(page?.state==='uninitialized'){
      require(page.collection===policy.collection&&text(page.time_zone,80)&&typeof page.has_existing_data==='boolean'&&typeof page.can_initialize==='boolean'&&(!page.can_initialize||!page.has_existing_data)&&((page.store_id===null&&page.generation===null)||(id(page.store_id)&&counter(page.generation)))&&!Object.hasOwn(page,'entries')&&!Object.hasOwn(page,'executor'));
      await this.check(policy,hass,epoch);this.scope={page:immutable(page),policy:immutable(policy),connection:hass.connection,epoch};return {...page,entries:[],targets:[],connected:true,policy_revision:policy.policy_revision};
    }
    require(object(page)&&page.collection===policy.collection&&id(page.store_id)&&counter(page.generation)&&id(page.executor)&&text(page.time_zone,80)&&Array.isArray(page.entries)&&page.entries.length<=200);
    if(page.targets!==undefined){require(Array.isArray(page.targets)&&page.targets.length<=256);const targets=new Set();for(const target of page.targets){require(object(target)&&id(target.id)&&text(target.name,100)&&['Heart','Degree'].includes(target.special_bit)&&!targets.has(target.id));targets.add(target.id);}}
    const ids=new Set();for(const row of page.entries){connectedScheduleRow(row);require(!ids.has(row.id));ids.add(row.id);}
    await this.check(policy,hass,epoch);this.scope={page:immutable(page),policy:immutable(policy),connection:hass.connection,epoch};return {...page,state:'ready',connected:true,policy_revision:policy.policy_revision};
  }
  async get(request){
    const scope=this.scope,hass=this.getHass();require(scope&&scope.connection===hass?.connection&&request.generation===scope.page.generation);
    const row=scope.page.entries.find(item=>item.id===request.id);require(row&&!row.redacted);
    const result=await this.exchange({op:row.content_kind==='rotation'?'schedule_rotation_get':'schedule_get',collection:scope.policy.collection,generation:scope.page.generation,id:row.id},hass,scope.epoch);
    require(result?.collection===scope.policy.collection&&result.generation===scope.page.generation);const entry=connectedScheduleRow(result.entry,{payload:true});
    // Retime permission belongs to the timing_edits list projection.
    for(const key of Object.keys(row)){
      if(key!=='can_retime')require(JSON.stringify(entry[key])===JSON.stringify(row[key]));
    }
    if(row.content_kind==='rotation'){require(entry.message?.version===1&&entry.message.kind==='rotation');validateRotation(entry.message.definition,this.values);}else validateMessage(entry.message,this.values);
    await this.check(scope.policy,hass,scope.epoch);require(this.scope===scope);return entry;
  }
}
