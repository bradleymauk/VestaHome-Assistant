import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID} from './note-board-settings.js';
import {validScheduleId} from './connected-schedule-reader.js';
import {readOriginalCheckpoint,retainOriginalCheckpoint,forgetOriginalCheckpoint} from './original-checkpoint.js';
import {captureBrowserAuthority} from './record-read-scope.js';
// One explicit dispatch. Only receipt metadata survives an uncertain outcome;
// closing/reconnecting never repeats the frozen schedule definition.
const fail=code=>Object.assign(new Error('Review the original schedule action before continuing.'),{code});
const require=value=>{if(!value)throw fail('invalid_schedule_response');};
const freeze=value=>{if(value&&typeof value==='object'){Object.values(value).forEach(freeze);Object.freeze(value);}return value;};

// The native administrator list can omit grants. Shared lists (including
// virtual Note) must explicitly permit each action, even before UI projection.
const shared=page=>Boolean(page.connected||page.collection);
const granted=(page,row,key)=>shared(page)?row[key]===true:row[key]!==false;
export const canGroupScheduleCancellation=page=>Array.isArray(page?.entries);
export const canPublishScheduleNow=(page,row)=>Boolean(row&&!shared(page)&&!row.redacted
  &&(!page.note||page.targets?.some(target=>target.id===row.target_id))
  &&['active','missed','uncertain'].includes(row.state));
export const canCancelSchedule=(page,row)=>Boolean(row&&row.state!=='claimed'&&granted(page,row,'can_cancel'));
export function canResumeSchedule(page,row){
  if(row?.state!=='paused'||row.redacted||!granted(page,row,'can_edit'))return false;
  if(!shared(page)&&!page.note)return true; // Native targets come from the workspace.
  if(row.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
    return row.content_kind==='rotation'&&page.note_rotation_available===true;
  return page.targets?.some(target=>target.id===row.target_id)===true;
}

// The missed child is historical evidence. Its series, or an independent
// missed one-off, can still be rescheduled under the reviewed permissions.
export const missedSeriesSnapshot=row=>row.state==='missed'&&row.series_id!=null&&row.series_id!==row.id;
export function scheduleEditMode(page,row){
  if(!row||row.state==='claimed'||missedSeriesSnapshot(row)||page.note&&!page.targets?.length)return null;
  if(row.can_retime===true)return 'retime';
  if(row.redacted||!granted(page,row,'can_edit'))return null;
  return 'edit';
}

export function admitScheduleAction(page,change){
  require(page&&Array.isArray(page.entries)&&change.store_id===page.store_id&&change.generation===page.generation
    &&validScheduleId(change.request_id));
  const {op,id,entries}=change;
  if(op==='delete'||op==='delete_selected')
    require(change.confirm===true&&(!shared(page)||page.note||change.confirmed===true));
  if(op==='delete_selected'){
    require(canGroupScheduleCancellation(page)&&Array.isArray(entries)&&entries.length>=2&&entries.length<=200);
    const remaining=new Map(page.entries.map(row=>[row.id,row]));
    for(const item of entries){
      const row=remaining.get(item.id);
      require(canCancelSchedule(page,row)&&row.revision===item.revision);
      remaining.delete(item.id);
    }
    return;
  }
  const row=page.entries.find(row=>row.id===id);
  if(op==='create')require(!row);
  else if(op==='publish_now')require(canPublishScheduleNow(page,row)&&row.revision===change.revision&&change.confirm===true);
  else if(op==='delete')require(canCancelSchedule(page,row));
  else if(op==='resume')require(canResumeSchedule(page,row)&&row.revision===change.revision);
  else require((op==='edit'||op==='retime')&&scheduleEditMode(page,row)===op);
  return row;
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

// An exact receipt cannot release the checkpoint if its accompanying page
// regresses a newer read. Admit that page while the original still owns it.
export async function recoverScheduleChange({current,lookup,verified,acknowledged=()=>false,adopt=value=>value,forget,missing}){
  require(current());
  const reply=await lookup();
  require(current());
  if(verified(reply)||acknowledged(reply)){
    const result=adopt(reply);
    forget();
    return result;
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
    require(scope&&scope.connection===hass?.connection&&validScheduleId(scope.page.collection));
    const row=admitScheduleAction(scope.page,payload);
    const batch=payload.op==='delete_selected';
    const change=freeze(structuredClone(payload));
    if(change.op!=='resume'&&change.op!=='delete'&&!batch)require(admittedDestination(scope.page,row,change));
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
