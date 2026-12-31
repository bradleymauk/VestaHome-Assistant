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
export const sharedSchedulePage=page=>Boolean(page.connected||page.collection);
const granted=(page,row,key)=>sharedSchedulePage(page)?row[key]===true:row[key]!==false;
export const canGroupScheduleCancellation=page=>Array.isArray(page?.entries);
export const canPublishScheduleNow=(page,row)=>Boolean(row&&!sharedSchedulePage(page)&&!row.redacted
  &&(!page.note||page.targets?.some(target=>target.id===row.target_id))
  &&['active','missed','uncertain'].includes(row.state));
export const canCancelSchedule=(page,row)=>Boolean(row&&row.state!=='claimed'&&granted(page,row,'can_cancel'));
export const isNoteRotation=message=>message?.kind==='rotation'&&message.definition?.product==='Note';
// The server derives this grant from existing editable rows. An initial create
// instead uses the selected target and its reviewed, typed Rotation definition.
export function canTargetVirtualRotation(page,op,original,message){
  if(!sharedSchedulePage(page)||page.note)return false;
  if(op!=='create'&&page.note_rotation_available!==true)return false;
  if(op==='resume')return original?.content_kind==='rotation';
  if(op==='retime')return original?.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID&&!message;
  return (op==='edit'||op==='create')&&isNoteRotation(message);
}
export function canResumeSchedule(page,row){
  if(row?.state!=='paused'||row.redacted||!granted(page,row,'can_edit'))return false;
  if(!sharedSchedulePage(page)&&!page.note)return true; // Native targets come from the workspace.
  if(row.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
    return canTargetVirtualRotation(page,'resume',row);
  return page.targets?.some(target=>target.id===row.target_id)===true;
}

// The missed child is historical evidence. Its series, or an independent
// missed one-off, can still be rescheduled under the reviewed permissions.
export const missedSeriesSnapshot=row=>row.state==='missed'&&row.series_id!=null&&row.series_id!==row.id;
export function scheduleEditMode(page,row){
  if(!row||row.state==='claimed'||missedSeriesSnapshot(row)||page.note&&!page.targets?.length)return null;
  if(row.can_retime===true){
    if(row.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID&&!canTargetVirtualRotation(page,'retime',row))return null;
    return 'retime';
  }
  if(row.redacted||!granted(page,row,'can_edit'))return null;
  return 'edit';
}

export function admitScheduleAction(page,change){
  require(page&&Array.isArray(page.entries)&&change.store_id===page.store_id&&change.generation===page.generation
    &&validScheduleId(change.request_id));
  const {op,id,entries}=change;
  if(op==='delete'||op==='delete_selected')
    require(change.confirm===true&&(!sharedSchedulePage(page)||page.note||change.confirmed===true));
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

// The virtual Note Rotation is outside the general target roster. A private
// retime has no definition to inspect and must keep the exact reviewed target.
function admitConnectedChange(page,change){
  const row=admitScheduleAction(page,change);
  const {op,definition}=change;
  if(op==='delete_selected'||op==='delete'||op==='resume')return row;
  if(definition?.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
    require(canTargetVirtualRotation(page,op,row,definition.message));
  else{
    require(op!=='retime'||row.target_id!==VIRTUAL_NOTE_PLAYBACK_TARGET_ID);
    require(page.targets?.some(target=>target.id===definition?.target_id));
  }
  return row;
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
  // The journal determines only receipt format and wire operation. All three
  // transports share the same actor fence, dispatch and checkpoint lifetime.
  async run(original,current,exchange,{send=false,refused=()=>false}={}){
    const key=this.key,authority=captureBrowserAuthority(this.getHass());
    const active=()=>current()&&authority(this.getHass())&&this.key===key;
    require(active()&&original);
    if(send)this.retain(key,original);
    const owns=()=>active()&&this.pending===original;
    require(owns());
    let proof;
    try{proof=await exchange(owns,original);}
    catch(error){if(send&&refused(error)&&owns())this.forget(key,original);throw error;}
    require(owns());
    if(proof.resolved)this.forget(key,original);
    return proof.page;
  }
  dispatch(original,current,sendVerified,refused=()=>false){
    return this.run(original,current,async owns=>({resolved:true,page:await sendVerified(owns)}),{send:true,refused});
  }
  recover(current,lookup){return this.run(this.pending,current,lookup);}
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
    const batch=payload.op==='delete_selected';
    const change=freeze(structuredClone(payload));
    const row=admitConnectedChange(scope.page,change);
    this.busy=true;
    const key=this.originals.key;
    try{
      await reader.check(scope.policy,hass,scope.epoch);
      // The review belongs to the unsent command. Once dispatched, only
      // authority and the persisted operation identify its original.
      require(reader.scope===scope&&this.originals.key===key&&!this.pending&&admit());
      if(!batch&&change.op!=='delete')require(admitConnectedChange(scope.page,change)===row);
      // Retain before dispatch, including a policy failure after a successful commit.
      const {confirmed=false,savedRotation,rotationPrivate=false,source_id,...command}=change;
      const rotation=change.op!=='resume'&&(command.definition?.message?.kind==='rotation'||row?.content_kind==='rotation');
      const request=change.op==='retime'
        ? {op:'schedule_retime',collection:scope.page.collection,store_id:change.store_id,generation:change.generation,id:row.id,revision:String(row.revision),operation:change.request_id,policy_revision:scope.policy.policy_revision,target_id:change.definition.target_id,local:change.definition.local,repeat:change.definition.repeat,confirmed}
        : {op:rotation?'schedule_rotation_change':'schedule_change',collection:scope.page.collection,change:command,private:rotation&&(row?.private===true||rotationPrivate===true),confirmed,
          ...(savedRotation?{saved_rotation:savedRotation}:{}),...(source_id?{source_id}:{})};
      const original={connected:true,collection:scope.page.collection,store_id:scope.page.store_id,operation:change.request_id};
      await this.originals.dispatch(original,()=>scope.epoch===reader.epoch,async()=>{
        const result=await reader.exchange(request,hass,scope.epoch);
        if(batch)require(result?.collection===scope.page.collection&&result.operation_id===change.request_id&&result.outcome==='committed');
        const receipt=await this.lookup(hass,scope.epoch,original);
        require(receipt?.outcome==='committed');
        await reader.check(scope.policy,hass,scope.epoch);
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
  async recover(reviewed,admitted=()=>true){
    if(this.busy||!this.pending)throw fail('schedule_action_pending');
    const reader=this.reader,hass=reader.getHass(),epoch=reader.epoch;this.busy=true;
    try{
      const page=await this.originals.recover(()=>admitted()&&epoch===reader.epoch,async(current,original)=>{
        const matches=page=>page.collection===original.collection&&page.store_id===original.store_id
          &&page.collection===reviewed.collection&&page.store_id===reviewed.store_id
          &&page.generation===reviewed.generation&&page.policy_revision===reviewed.policy_revision;
        if(reviewed)require(matches(await reader.list(current))&&current());
        const policy=await reader.policy(hass,epoch);require(policy.collection===original.collection&&current());
        const receipt=await this.lookup(hass,epoch,original);
        await reader.check(policy,hass,epoch);
        if(receipt)return {resolved:true};
        if(!reviewed)throw fail('schedule_action_pending');
        const fresh=await reader.list(current);
        require(matches(fresh));
        return {resolved:true,page:fresh};
      });
      return page??await reader.list(admitted);
    }finally{this.busy=false;}
  }
}
