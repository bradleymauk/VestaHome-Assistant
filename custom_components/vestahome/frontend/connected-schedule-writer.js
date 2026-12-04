// One explicit dispatch. Only receipt metadata survives an uncertain outcome;
// closing/reconnecting never repeats the frozen schedule definition.
const fail=code=>Object.assign(new Error('Review the original schedule action before continuing.'),{code});
const require=value=>{if(!value)throw fail('invalid_schedule_response');};
const freeze=value=>{if(value&&typeof value==='object'){Object.values(value).forEach(freeze);Object.freeze(value);}return value;};

export class ConnectedScheduleWriter{
  constructor(reader){this.reader=reader;this.pending=null;this.busy=false;}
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
  async change(payload){
    if(this.busy||this.pending)throw fail('schedule_action_pending');
    const reader=this.reader,scope=reader.scope,hass=reader.getHass();
    require(scope&&scope.connection===hass?.connection&&payload.store_id===scope.page.store_id&&payload.generation===scope.page.generation&&['create','edit','delete','retime','delete_selected','resume'].includes(payload.op));
    const batch=payload.op==='delete_selected';
    const row=scope.page.entries.find(row=>row.id===payload.id);
    if(batch){
      require(Array.isArray(payload.entries)&&payload.entries.length>=2&&payload.entries.length<=200&&new Set(payload.entries.map(entry=>entry.id)).size===payload.entries.length);
      require(payload.entries.every(entry=>scope.page.entries.some(row=>row.id===entry.id&&row.revision===entry.revision&&row.state!=='claimed'&&row.can_cancel===true)));
    }else require(payload.op==='create'?!row:row&&row.state!=='claimed'&&(payload.op==='delete'?row.can_cancel:payload.op==='retime'?row.can_retime===true:row.can_edit&&!row.redacted));
    const change=freeze(structuredClone(payload));
    if(change.op==='delete'||batch)require(change.confirm===true&&change.confirmed===true);
    require(typeof change.request_id==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(change.request_id));
    if(change.op==='resume')require(row.state==='paused'&&row.revision===change.revision&&scope.page.targets?.some(target=>target.id===row.target_id));
    else if(change.op!=='delete'&&!batch)require(scope.page.targets?.some(target=>target.id===change.definition?.target_id));
    this.busy=true;
    try{
      await reader.check(scope.policy,hass,scope.epoch);require(reader.scope===scope);
      // Retain before dispatch, including a policy failure after a successful commit.
      this.pending=freeze({connected:true,collection:scope.page.collection,store_id:scope.page.store_id,operation:change.request_id});
      const {confirmed=false,...command}=change;
      const rotation=change.op!=='resume'&&(command.definition?.message?.kind==='rotation'||row?.content_kind==='rotation');
      const request=change.op==='retime'
        ? {op:'schedule_retime',collection:scope.page.collection,store_id:change.store_id,generation:change.generation,id:row.id,revision:String(row.revision),operation:change.request_id,policy_revision:scope.policy.policy_revision,target_id:change.definition.target_id,local:change.definition.local,repeat:change.definition.repeat,confirmed}
        : {op:rotation?'schedule_rotation_change':'schedule_change',collection:scope.page.collection,change:command,private:rotation,confirmed};
      const result=await reader.exchange(request,hass,scope.epoch);
      if(batch)require(result?.collection===scope.page.collection&&result.operation_id===change.request_id&&result.outcome==='committed');
      const receipt=await this.lookup(hass,scope.epoch);
      require(receipt?.outcome==='committed');
      await reader.check(scope.policy,hass,scope.epoch);
      this.pending=null;
      return await reader.list();
    }finally{
      // A server refusal can also happen during delivery or original lookup,
      // after commit. Without an exact receipt, its code cannot prove rollback.
      this.busy=false;
    }
  }
  async lookup(hass,epoch){
    const original=this.pending;require(original);
    const value=await this.reader.exchange({op:'schedule_original',collection:original.collection,store_id:original.store_id,operation:original.operation},hass,epoch);
    require(value===null||value.collection===original.collection&&value.operation_id===original.operation&&value.outcome==='committed');return value;
  }
  async reconcile(){
    if(this.busy)throw fail('schedule_action_pending');
    const reader=this.reader,hass=reader.getHass(),epoch=reader.epoch;this.busy=true;
    try{
      const policy=await reader.policy(hass,epoch);require(policy.collection===this.pending?.collection);
      const receipt=await this.lookup(hass,epoch);
      await reader.check(policy,hass,epoch);
      if(receipt===null)throw fail('schedule_action_pending');
      this.pending=null;return await reader.list();
    }finally{this.busy=false;}
  }
  async acknowledge(reviewed){
    if(this.busy||!this.pending)throw fail('schedule_action_pending');
    this.busy=true;
    try{
      const original=this.pending,page=await this.reader.list();
      require(original===this.pending&&page.collection===original.collection&&page.store_id===original.store_id&&page.collection===reviewed.collection&&page.store_id===reviewed.store_id&&page.generation===reviewed.generation&&page.policy_revision===reviewed.policy_revision);
      // Explicit acknowledgment of the displayed current snapshot, never a
      // claim that a missing receipt means failure and never a resend.
      this.pending=null;return page;
    }finally{this.busy=false;}
  }
}
