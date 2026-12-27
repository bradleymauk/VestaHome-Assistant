import {UI_LABELS} from './shared-labels.js';
import {createUuid} from './original-checkpoint.js';
import {SharedSettingsTransport} from './shared-settings-transport.js';
export const QUIET_TEXT=Object.freeze({
  title:UI_LABELS.QuietHoursHeading,enabled:UI_LABELS.QuietHoursEnabled,
  start:UI_LABELS.QuietHoursStart,end:UI_LABELS.QuietHoursEnd,invalid:UI_LABELS.QuietHoursInvalid,
  on:'Enabled',off:'Disabled',help:"An end earlier than the start is the following morning.",
  save:UI_LABELS.Save,confirm:'save shared Quiet Hours',cancel:UI_LABELS.Cancel,refresh:'refresh',original:'check original result',
  review:'Review shared Quiet Hours',reviewHelp:'Save this exact weekly policy for connected computers. Existing approved schedules retain their recorded approval. Local standalone Quiet Hours stay unchanged.',
  readOnly:'Only Admin or Home Assistant can change shared Quiet Hours.',unavailable:'Quiet Hours are unavailable. Check the connection and refresh.',
  admin:'A Home Assistant administrator can manage Quiet Hours.',initialize:'Enable scheduling in Schedule, then refresh Quiet Hours.',
  schedulePending:'Resolve the pending action in Schedule before editing Quiet Hours.',
  pending:'The outcome is not confirmed. Check the original result before making another change. Nothing will be sent again.',missing:'The original result is unavailable. Nothing has been sent again.',session:'Return to the original connection to check this result.',saved:'Shared Quiet Hours saved.',
  conflict:'Quiet Hours conflict',conflictApproved:'Quiet Hours conflict · override approved',approved:'Quiet Hours override approved',approve:'approve schedule',approvalTitle:'Approve this schedule during Quiet Hours?',approvalHelp:'Approve only this captured board, target, time and recurrence. The schedule records this approval and will not prompt again at execution. A later policy change can still block an unapproved occurrence.',
});
const T=QUIET_TEXT;
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join()===keys.slice().sort().join();
const require=v=>{if(!v)throw Error(T.unavailable);};
const uuid=v=>typeof v==='string'&&/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(v)&&v!=='00000000-0000-0000-0000-000000000000';
const counter=v=>typeof v==='string'&&/^[1-9][0-9]{0,18}$/.test(v)&&BigInt(v)<2n**63n;
export const quietSignature=value=>JSON.stringify([value.enabled,value.time_zone,value.days.map(row=>[row.day,row.enabled,row.start_minute,row.end_minute])]);
export function quietPolicy(value){
  require(exact(value,['enabled','time_zone','days'])&&typeof value.enabled==='boolean'&&typeof value.time_zone==='string'&&/^[A-Za-z0-9_+/-]{1,128}$/.test(value.time_zone)&&!value.time_zone.includes('//')&&!value.time_zone.startsWith('/')&&!value.time_zone.endsWith('/')&&Array.isArray(value.days)&&value.days.length===7);
  new Intl.DateTimeFormat('en',{timeZone:value.time_zone}).format(0);
  for(const [index,row]of value.days.entries())require(exact(row,['day','enabled','start_minute','end_minute'])&&row.day===index&&typeof row.enabled==='boolean'&&[row.start_minute,row.end_minute].every(v=>Number.isInteger(v)&&v>=0&&v<1440)&&(!row.enabled||row.start_minute!==row.end_minute));
  return Object.freeze({...value,days:Object.freeze(value.days.map(row=>Object.freeze({...row})))});
}
export function quietSnapshot(value,collection,operation){
  require(exact(value,operation?['collection','revision','quiet_hours','operation']:['collection','revision','quiet_hours'])&&uuid(value.collection)&&value.collection===collection&&counter(value.revision)&&(!operation||value.operation===operation));
  return Object.freeze({...value,quiet_hours:quietPolicy(value.quiet_hours)});
}
export class SharedQuietHoursClient{
  constructor(getHass){this.transport=new SharedSettingsTransport(getHass,T.unavailable);this.current=null;this.scope=null;this.pending=null;}
  close(){this.transport.retire();this.current=null;this.scope=null;}
  same(scope){return this.transport.current(scope?.authority);}
  capture(){return {authority:this.transport.capture(),epoch:this.transport.epoch};}
  call(request,scope){require(scope.epoch===this.transport.epoch);return this.transport.request(request,scope.authority);}
  async policy(scope){const value=await this.call({op:'policy'},scope);require(uuid(value?.collection)&&(value.policy_revision==='0'||counter(value.policy_revision))&&['User','Owner','Admin',null].includes(value.role)&&(value.role===null?value.group===null:uuid(value.group)));return value;}
  async check(scope){const policy=await this.policy(scope);if(policy.collection!==scope.policy.collection||policy.policy_revision!==scope.policy.policy_revision||policy.role!==scope.policy.role||policy.group!==scope.policy.group){if(this.scope===scope){this.current=null;this.scope=null;}throw Error(T.unavailable);}}
  get canEdit(){return Boolean(this.current&&this.same(this.scope)&&canManage(this.scope.policy));}
  async refresh(){
    this.current=null;const scope=this.scope=this.capture();scope.policy=await this.policy(scope);
    require(this.scope===scope);
    const result=quietSnapshot(await this.call({op:'quiet_hours'},scope),scope.policy.collection);
    await this.check(scope);require(this.scope===scope);return this.current=result;
  }
  async save(proposed){
    const scope=this.scope,current=this.current;require(!this.pending&&this.canEdit&&current);proposed=quietPolicy(proposed);require(quietSignature(proposed)!==quietSignature(current.quiet_hours));
    await this.check(scope);require(!this.pending&&scope===this.scope&&current===this.current);
    const pending=this.pending=Object.freeze({...scope,collection:current.collection,revision:current.revision,operation:createUuid(),proposed});
    const result=quietSnapshot(await this.call({op:'quiet_hours_update',collection:pending.collection,revision:pending.revision,operation:pending.operation,quiet_hours:proposed},scope),pending.collection,pending.operation);
    await this.check(scope);this.settle(result,pending);return await this.refresh();
  }
  verify(value,pending){require(BigInt(value.revision)===BigInt(pending.revision)+1n&&quietSignature(value.quiet_hours)===quietSignature(pending.proposed));}
  settle(value,pending){require(this.pending===pending&&this.same(pending));this.verify(value,pending);this.pending=null;}
  async original(){
    const pending=this.pending;require(pending);if(!this.same(pending))throw Error(T.session);
    const scope=this.capture();scope.policy=await this.policy(scope);
    require(scope.policy.collection===pending.collection);
    const raw=await this.call({op:'quiet_hours_original',operation:pending.operation},scope);if(raw===null)throw Error(T.missing);
    await this.check(scope);this.settle(quietSnapshot(raw,pending.collection,pending.operation),pending);return await this.refresh();
  }
}
const canManage=policy=>policy.role==='Admin'||policy.role===null&&policy.group===null;
