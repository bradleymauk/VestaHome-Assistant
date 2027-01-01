import {validateMessage,validNoteTransitionOptions} from './editor.js';
import {validateRotation} from './rotation-definition.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID} from './note-board-settings.js';
import {captureBrowserAuthority} from './record-read-scope.js';
import {matchesProjectionValue} from './library-layout.js';

const fail=(code='connected_schedules_unavailable')=>Object.assign(new Error('Shared schedules are unavailable. Refresh before continuing.'),{code});
const superseded=()=>Object.assign(new Error('A newer Schedule read took precedence.'),{code:'connected_schedule_read_superseded'});
const require=value=>{if(!value)throw fail();};
const sameScheduleAuthority=(before,after)=>before.collection===after.collection&&before.policy_revision===after.policy_revision;
export function requireScheduleGeneration(page,prior,sameAuthority=true){
  if(prior&&page.store_id!==null&&page.store_id===prior.store_id&&BigInt(page.generation)<BigInt(prior.generation)){
    if(!sameAuthority)throw fail('connected_policy_changed');
    throw Object.assign(superseded(),{olderGeneration:true});
  }
}
const id=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&!/^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(value);
const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const object=value=>value&&typeof value==='object'&&!Array.isArray(value);
const text=(value,max,empty=false)=>typeof value==='string'&&value.length>=(empty?0:1)&&value.length<=max&&!/[\u0000-\u001f\u007f]/.test(value);
const optional=(value,max)=>value===null||text(value,max);
const immutable=value=>{if(value&&typeof value==='object'){Object.values(value).forEach(immutable);Object.freeze(value);}return value;};
export const validScheduleId=id;
export const validScheduleCounter=counter;
export const validScheduleRecurrence=value=>['once','daily','weekly'].includes(value);
export function connectedVirtualNoteCommand(command) {
  const {op,collection,confirmed,source_id,...fields}=command;
  const scope={collection,product:'Note'};
  if(op==='get')return {...scope,op:'schedule_get',id:fields.id,generation:fields.generation};
  if(op==='original')return {...scope,op:'schedule_original',store_id:fields.store_id,operation:fields.operation};
  if(op==='retime'){
    const {request_id:operation,...timing}=fields;
    return {...scope,...timing,op:'schedule_retime',operation,confirmed};
  }
  if(['create','edit','resume','delete','delete_selected'].includes(op))
    return {...scope,op:'schedule_change',change:{op,...fields},private:false,confirmed,...(source_id?{source_id}:{})};
  throw fail();
}
export const validScheduleLocal=value=>typeof value==='string'&&/^(?!0000)\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value)&&
  !Number.isNaN(Date.parse(value+'Z'))&&new Date(value+'Z').toISOString().slice(0,16)===value;
export async function exchangeSchedulePayload(hass,request,current,{limit=131072,error=fail}={}){
  if(!hass?.connection||hass.connection.connected===false||!hass.callWS||!current())throw error();
  const reply=await hass.callWS(request);
  if(!current()||hass.connection.connected===false||typeof reply?.payload!=='string'||
      new TextEncoder().encode(reply.payload).length>limit)throw error();
  return JSON.parse(reply.payload);
}
export function validScheduleRow(row){
  return object(row)&&id(row.id)&&id(row.series_id)&&Number.isSafeInteger(row.revision)&&row.revision>0
    &&text(row.target_id,64)&&text(row.zone,80)&&text(row.reason,80,true)
    &&['active','paused','claimed','missed','uncertain'].includes(row.state)
    &&validScheduleRecurrence(row.repeat)&&validScheduleLocal(row.local);
}
export function connectedScheduleRow(row,{payload=false,virtualNote=false}={}){
  require(validScheduleRow(row));
  for(const key of ['private','redacted','own_group','can_edit','can_cancel','quiet_conflict','quiet_approved'])require(typeof row[key]==='boolean');
  require(!row.redacted||row.private);
  require(!row.private||row.redacted||row.own_group&&(virtualNote||row.creator_computer==='vestahome_assistant'&&row.author==='VestaHome Assistant'&&row.content_kind==='rotation'));
  require(optional(row.author,100)&&optional(row.creator_computer,128)&&(row.author_accent===null||/^#[0-9a-fA-F]{6}$/.test(row.author_accent)));
  if(row.redacted)require(row.private&&!row.own_group&&!row.can_edit&&row.author===null&&row.author_accent===null&&row.creator_computer===null&&row.last_saver==null&&row.reason==='');
  if(Object.hasOwn(row,'can_retime'))require((virtualNote&&row.can_retime===false||!row.can_edit&&!row.own_group)&&typeof row.can_retime==='boolean');
  if(!payload||row.redacted)require(!Object.hasOwn(row,'message')&&!Object.hasOwn(row,'options'));
  return row;
}

// Reads only. No local store, initialization, mutation, handoff or fallback to v1.
export class ConnectedScheduleReader{
  constructor(getHass,values){this.getHass=getHass;this.values=values;this.scope=null;this.epoch=0;this.listRequest=0;}
  clear(){this.epoch++;this.scope=null;}
  async exchange(request,hass,epoch,admitted=()=>true){
    const currentAuthority=captureBrowserAuthority(hass);
    const current=()=>epoch===this.epoch&&currentAuthority(this.getHass())&&admitted();
    const value=await exchangeSchedulePayload(hass,{type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,...request})},
      current,{limit:request.installation?524288:262144});
    require(object(value)&&Object.keys(value).sort().join()==='result,version'&&value.version===2);return value.result;
  }
  async policy(hass,epoch,admitted){const policy=await this.exchange({op:'policy'},hass,epoch,admitted);require(object(policy)&&id(policy.collection)&&counter(policy.generation)&&counter(policy.policy_revision)&&policy.role===null&&policy.group===null);return policy;}
  async check(before,hass,epoch,admitted){
    const after=await this.policy(hass,epoch,admitted);
    if(!sameScheduleAuthority(before,after))throw fail('connected_policy_changed');
    if(after.generation!==before.generation)throw fail('schedule_projection_stale');
  }
  startList(admitted=()=>true){
    const hass=this.getHass(),epoch=this.epoch,authority=captureBrowserAuthority(hass);
    const current=()=>hass?.connection&&hass.connection.connected!==false
      &&authority(this.getHass())&&epoch===this.epoch&&admitted();
    require(current());
    const request=++this.listRequest;
    const check=()=>{
      require(current());
      if(request!==this.listRequest)throw superseded();
      return true;
    };
    return {hass,epoch,check};
  }
  async list(admitted=()=>true){return this.readList(this.startList(admitted));}
  async readVirtualNoteList(read){
    return this.readScheduleList(read,{product:'Note'},(page,policy)=>{
      if(!page||!sameScheduleAuthority(policy,page))throw fail('connected_policy_changed');
      return ()=>page;
    });
  }
  async verifyDisplayAuthority(page,admitted){
    const scope=this.scope,hass=this.getHass();
    const current=()=>this.scope===scope&&scope.currentAuthority(this.getHass())&&admitted();
    if(!scope||!current()||scope.page.collection!==page.collection||scope.page.store_id!==page.store_id
      ||scope.page.generation!==page.generation||scope.policy.policy_revision!==page.policy_revision)return false;
    const policy=await this.policy(hass,scope.epoch,current);
    return current()&&sameScheduleAuthority(scope.policy,policy);
  }
  async readScheduleList({hass,epoch,check},scope,prepare){
    try{
      const policy=await this.policy(hass,epoch,check);
      const page=await this.exchange({op:'schedules',collection:policy.collection,timing_edits:1,...scope},hass,epoch,check);
      const adopt=prepare(page,policy,{hass,epoch,check});
      await this.check(policy,hass,epoch,check);
      return adopt();
    }finally{
      // An obsolete failed exchange must not clear the newer projection either.
      check();
    }
  }
  async readList(read,project){
    return this.readScheduleList(read,project?{installation:true}:{},(result,policy,{hass,epoch,check})=>{
      if(project)require(result?.target&&sameScheduleAuthority(policy,result.target));
      const page=project?result.installation:result;
      const uninitialized=page?.state==='uninitialized';
      if(uninitialized){
        require(page.collection===policy.collection&&text(page.time_zone,80)&&typeof page.has_existing_data==='boolean'&&typeof page.can_initialize==='boolean'&&(!page.can_initialize||!page.has_existing_data)&&((page.store_id===null&&page.generation===null)||(id(page.store_id)&&counter(page.generation)))&&!Object.hasOwn(page,'entries')&&!Object.hasOwn(page,'executor'));
      }else{
        require(object(page)&&page.collection===policy.collection&&id(page.store_id)&&counter(page.generation)&&id(page.executor)&&text(page.time_zone,80)&&Array.isArray(page.entries)&&page.entries.length<=200);
        require(page.note_rotation_available===undefined||typeof page.note_rotation_available==='boolean');
        if(page.targets!==undefined){require(Array.isArray(page.targets)&&page.targets.length<=256);const targets=new Set();for(const target of page.targets){require(object(target)&&id(target.id)&&text(target.name,100)&&['Heart','Degree'].includes(target.special_bit)&&(target.product===undefined||target.product==='Note'&&target.special_bit==='Heart')&&!targets.has(target.id));targets.add(target.id);}}
        const ids=new Set();for(const row of page.entries){connectedScheduleRow(row);require(!ids.has(row.id));ids.add(row.id);}
      }
      const executor={...page,...(uninitialized?{entries:[],targets:[]}:{state:'ready'}),
          connected:true,policy_revision:policy.policy_revision,policy_generation:policy.generation};
      return ()=>{
        const projected=project?project(executor,result.target):executor;
        this.adopt(page,policy,hass,epoch,check);
        return projected;
      };
    });
  }
  adopt(page,policy,hass,epoch,check){
    check();
    const prior=this.scope;
    if(prior?.epoch===epoch&&prior.currentAuthority(hass)){
      const samePolicy=matchesProjectionValue(prior.policy,policy);
      // Only the same authority may continue displaying the previous page.
      if(page.collection===prior.page.collection)requireScheduleGeneration(page,prior.page,sameScheduleAuthority(prior.policy,policy));
      if(samePolicy&&matchesProjectionValue(prior.page,page)){
        immutable(page);
        return;
      }
    }
    this.scope={page:immutable(page),policy:immutable(policy),currentAuthority:captureBrowserAuthority(hass),connection:hass.connection,epoch};
  }
  async get(request,admitted=()=>true){
    const scope=this.scope,hass=this.getHass();require(scope&&scope.currentAuthority(hass)&&request.generation===scope.page.generation);
    const current=()=>admitted()&&this.scope===scope;
    const row=scope.page.entries.find(item=>item.id===request.id);require(row&&!row.redacted);
    const result=await this.exchange({op:row.content_kind==='rotation'?'schedule_rotation_get':'schedule_get',collection:scope.policy.collection,generation:scope.page.generation,id:row.id},hass,scope.epoch,current);
    await this.check(scope.policy,hass,scope.epoch,current);require(current());
    require(result?.collection===scope.policy.collection&&result.generation===scope.page.generation);const entry=connectedScheduleRow(result.entry,{payload:true});
    // Retime permission belongs to the timing_edits list projection.
    for(const key of Object.keys(row)){
      if(key!=='can_retime')require(JSON.stringify(entry[key])===JSON.stringify(row[key]));
    }
    const virtualNote=row.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
    if(row.content_kind==='rotation'){
      require(entry.message?.version===1&&entry.message.kind==='rotation');
      const target=scope.page.targets?.find(choice=>choice.id===row.target_id);
      const product=virtualNote||target?.product==='Note'?'Note':'Flagship';
      validateRotation(entry.message.definition,this.values,product);
    }else{
      require(!virtualNote);
      const target=scope.page.targets?.find(choice=>choice.id===row.target_id);
      if(target?.product==='Note'){
        const content=entry.message;
        require(object(content)&&Object.keys(content).sort().join()==='frame,kind,product,version'
          &&content.version===1&&content.kind==='board'&&content.product==='Note'&&validNoteTransitionOptions(entry.options));
        validateMessage(content.frame,this.values,'Note');
      }else validateMessage(entry.message,this.values);
    }
    return entry;
  }
}
