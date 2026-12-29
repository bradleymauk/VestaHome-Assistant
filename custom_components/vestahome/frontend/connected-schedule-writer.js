import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID} from './note-board-settings.js';
import {validScheduleId} from './connected-schedule-reader.js';
import {readOriginalCheckpoint,retainOriginalCheckpoint,forgetOriginalCheckpoint} from './original-checkpoint.js';
import {captureBrowserAuthority} from './record-read-scope.js';
// One explicit dispatch. Only receipt metadata survives an uncertain outcome;
// closing/reconnecting never repeats the frozen schedule definition.
const fail=code=>Object.assign(new Error('Review the original schedule action before continuing.'),{code});
const require=value=>{if(!value)throw fail('invalid_schedule_response');};
const freeze=value=>{if(value&&typeof value==='object'){Object.values(value).forEach(freeze);Object.freeze(value);}return value;};

// The missed child is historical evidence. Its series, or an independent
// missed one-off, can still be rescheduled under the reviewed permissions.
export const missedSeriesSnapshot=row=>row.state==='missed'&&row.series_id!=null&&row.series_id!==row.id;
export function scheduleEditMode(page,row){
  if(!row||row.state==='claimed'||missedSeriesSnapshot(row)||page.note&&!page.targets?.length)return null;
  if(row.can_retime===true)return 'retime';
  if(row.redacted||row.can_edit===false||(page.connected||page.collection)&&row.can_edit!==true)return null;
  return 'edit';
}

// Dispatch once, retain until the product adapter has verified the original.
export async function settleScheduleChange({retain,sendVerified,forget,forgetRefusal=()=>false}){
  retain();
  let result;
  try{result=await sendVerified();}
  catch(error){if(forgetRefusal(error))forget();throw error;}
  forget();
  return result;
}

// Both adapters may read an original after loss of a reply. The captured
// checkpoint and review must still own the view when the lookup settles.
export async function recoverScheduleChange({current,lookup,verified,acknowledged=()=>false,forget,missing}){
  require(current());
  const reply=await lookup();
  require(current());
  if(verified(reply)||acknowledged(reply)){
    forget();
    return reply;
  }
  return missing(reply);
}

// The virtual Note Rotation is outside the general target roster. A private
// retime has no definition to inspect and must keep the exact reviewed target.
function admittedDestination(page,row,{op,definition}){
  const virtual=definition?.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
  if(op==='retime'&&(virtual||row.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID))
    return virtual&&row.target_id===definition.target_id&&!definition.message;
  return virtual?definition.message?.kind==='rotation'&&definition.message.definition?.product==='Note'
    :page.targets?.some(target=>target.id===definition?.target_id);
}

// Browser recovery is tied to the current administrator and retains only the
// product's original-outcome proof inputs. Neither slot stores a definition.
export class ScheduleOriginalCheckpoint{
  constructor(getHass,product,validate,identity,limit=512){
    Object.assign(this,{getHass,product,validate,identity,limit});
    this.cache=new Map();
  }
  get key(){
    const user=this.getHass()?.user;
    return user?.is_admin===true&&typeof user.id==='string'&&user.id
      ? 'vestahome.schedule.'+this.product+'.original:'+encodeURIComponent(user.id):null;
  }
  get pending(){
    const key=this.key;
    if(!this.cache.has(key)){
      const original=readOriginalCheckpoint(key,this.limit);
      if(this.validate(original))this.cache.set(key,freeze(original));
    }
    return this.cache.get(key)??null;
  }
  retain(key,original){
    if(!key||key!==this.key)throw fail('connected_unauthorized');
    // Only dispatch if this administrator can recover the exact operation on
    // reload. Never replace an unreadable or already occupied checkpoint.
    if(!this.validate(original)||!retainOriginalCheckpoint(key,original,{exclusive:true}))
      throw fail('schedule_checkpoint_unavailable');
    this.cache.set(key,freeze(original));
  }
  forget(key,original){
    if(this.cache.get(key)!==original)return;
    this.cache.delete(key);
    forgetOriginalCheckpoint(key,this.identity,this.identity(original));
  }
}

export class ConnectedScheduleWriter{
  constructor(reader){
    this.reader=reader;this.busy=false;
    this.originals=new ScheduleOriginalCheckpoint(()=>reader.getHass(),'connected',
      value=>value?.connected===true&&Object.keys(value).length===4&&validScheduleId(value.collection)&&validScheduleId(value.store_id)&&validScheduleId(value.operation),
      value=>[value.collection,value.store_id,value.operation].join("/"));
  }
  get pending(){return this.originals.pending;}
  async initialize(){
    if(this.busy||this.pending)throw fail('schedule_action_pending');
    const reader=this.reader,scope=reader.scope,hass=reader.getHass();
    require(scope&&scope.connection===hass?.connection&&scope.page.state==='uninitialized'&&scope.page.can_initialize===true&&!scope.page.has_existing_data);
    this.busy=true;
    try{
      await reader.check(scope.policy,hass,scope.epoch);require(reader.scope===scope);
      await reader.exchange({op:'schedule_initialize',collection:scope.policy.collection,store_id:scope.page.store_id,generation:scope.page.generation,confirmed:true},hass,scope.epoch);
      return await reader.list();
    }finally{this.busy=false;}
  }
  async change(payload,admit=()=>true){
    if(this.busy||this.pending)throw fail('schedule_action_pending');
    const reader=this.reader,scope=reader.scope,hass=reader.getHass();
    require(scope&&scope.connection===hass?.connection&&payload.store_id===scope.page.store_id&&payload.generation===scope.page.generation&&['create','edit','delete','retime','delete_selected','resume'].includes(payload.op));
    const batch=payload.op==='delete_selected';
    const row=scope.page.entries.find(row=>row.id===payload.id);
    if(batch){
      require(Array.isArray(payload.entries)&&payload.entries.length>=2&&payload.entries.length<=200&&new Set(payload.entries.map(entry=>entry.id)).size===payload.entries.length);
      require(payload.entries.every(entry=>scope.page.entries.some(row=>row.id===entry.id&&row.revision===entry.revision&&row.state!=='claimed'&&row.can_cancel===true)));
    }else require(payload.op==='create'?!row:row&&row.state!=='claimed'&&(payload.op==='delete'?row.can_cancel:
      payload.op==='resume'?row.can_edit&&!row.redacted:scheduleEditMode(scope.page,row)===payload.op));
    const change=freeze(structuredClone(payload));
    if(change.op==='delete'||batch)require(change.confirm===true&&change.confirmed===true);
    require(typeof change.request_id==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(change.request_id));
    if(change.op==='resume')require(row.state==='paused'&&row.revision===change.revision&&(
      row.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        ? row.content_kind==='rotation'&&scope.page.note_rotation_available===true
        : scope.page.targets?.some(target=>target.id===row.target_id)));
    else if(change.op!=='delete'&&!batch)require(admittedDestination(scope.page,row,change));
    this.busy=true;
    const key=this.originals.key;
    try{
      await reader.check(scope.policy,hass,scope.epoch);
      // The review belongs to the unsent command. Once dispatched, only
      // authority and the persisted operation identify its original.
      require(reader.scope===scope&&this.originals.key===key&&!this.pending&&admit());
      // Retain before dispatch, including a policy failure after a successful commit.
      const {confirmed=false,savedRotation,rotationPrivate=false,source_id,...command}=change;
      const rotation=change.op!=='resume'&&(command.definition?.message?.kind==='rotation'||row?.content_kind==='rotation');
      const request=change.op==='retime'
        ? {op:'schedule_retime',collection:scope.page.collection,store_id:change.store_id,generation:change.generation,id:row.id,revision:String(row.revision),operation:change.request_id,policy_revision:scope.policy.policy_revision,target_id:change.definition.target_id,local:change.definition.local,repeat:change.definition.repeat,confirmed}
        : {op:rotation?'schedule_rotation_change':'schedule_change',collection:scope.page.collection,change:command,private:rotation&&(row?.private===true||rotationPrivate===true),confirmed,
          ...(savedRotation?{saved_rotation:savedRotation}:{}),...(source_id?{source_id}:{})};
      const original={connected:true,collection:scope.page.collection,store_id:scope.page.store_id,operation:change.request_id};
      await settleScheduleChange({
        retain:()=>this.originals.retain(key,original),
        sendVerified:async()=>{
          const result=await reader.exchange(request,hass,scope.epoch);
          if(batch)require(result?.collection===scope.page.collection&&result.operation_id===change.request_id&&result.outcome==='committed');
          const receipt=await this.lookup(hass,scope.epoch,original);
          require(receipt?.outcome==='committed');
          await reader.check(scope.policy,hass,scope.epoch);
        },
        forget:()=>this.originals.forget(key,original),
      });
      return await reader.list();
    }finally{
      // A server refusal can also happen during delivery or original lookup,
      // after commit. Without an exact receipt, its code cannot prove rollback.
      this.busy=false;
    }
  }
  async lookup(hass,epoch,original){
    require(original&&original===this.pending);
    const value=await this.reader.exchange({op:'schedule_original',collection:original.collection,store_id:original.store_id,operation:original.operation},hass,epoch);
    require(original===this.pending&&(value===null||value.collection===original.collection&&value.operation_id===original.operation&&value.outcome==='committed'));return value;
  }
  reconcile(admitted){return this.recover(null,admitted);}
  acknowledge(reviewed,admitted){return this.recover(reviewed,admitted);}
  async recover(reviewed,admitted=()=>true){
    if(this.busy||!this.pending)throw fail('schedule_action_pending');
    const reader=this.reader,hass=reader.getHass(),epoch=reader.epoch;this.busy=true;
    const authority=captureBrowserAuthority(hass);
    try{
      const key=this.originals.key,original=this.pending;
      const current=()=>admitted()&&original===this.pending&&key===this.originals.key
        &&epoch===reader.epoch&&authority(reader.getHass());
      const matches=page=>page.collection===original.collection&&page.store_id===original.store_id
        &&page.collection===reviewed.collection&&page.store_id===reviewed.store_id
        &&page.generation===reviewed.generation&&page.policy_revision===reviewed.policy_revision;
      require(current());
      if(reviewed)require(matches(await reader.list(current))&&current());
      const policy=await reader.policy(hass,epoch);require(policy.collection===original?.collection);
      const result=await recoverScheduleChange({
        current,
        lookup:async()=>{
          const receipt=await this.lookup(hass,epoch,original);
          await reader.check(policy,hass,epoch);
          return receipt;
        },
        verified:receipt=>receipt?.outcome==='committed',
        forget:()=>this.originals.forget(key,original),
        missing:async()=>{
          if(!reviewed)throw fail('schedule_action_pending');
          // Confirm absence against the same reviewed Schedule after lookup.
          const page=await reader.list(current);
          require(matches(page)&&current());
          this.originals.forget(key,original);
          return page;
        },
      });
      return result.outcome==='committed'?await reader.list(admitted):result;
    }finally{this.busy=false;}
  }
}
