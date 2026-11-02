import {quietPolicy,quietSignature,QUIET_TEXT as T} from './shared-quiet-hours-client.js';
export function quietScheduleBlocked(policy,local){
  policy=quietPolicy(policy);if(!policy.enabled)return false;
  if(typeof local!=='string'||!/^(?!0000)\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(local))throw Error(T.invalid);
  const date=new Date(local+'Z');if(Number.isNaN(date.valueOf())||date.toISOString().slice(0,16)!==local)throw Error(T.invalid);
  const day=date.getUTCDay(),previous=(day+6)%7,minute=date.getUTCHours()*60+date.getUTCMinutes();
  return policy.days.some(row=>row.enabled&&(row.day===day&&minute>=row.start_minute&&(row.end_minute<row.start_minute||minute<row.end_minute)||row.day===previous&&row.end_minute<row.start_minute&&minute<row.end_minute));
}
const signature=value=>JSON.stringify(['target_id','local','repeat','message','options'].map(key=>value[key]));
export async function reviewScheduleQuietHours(client,definition,{approvedDefinition=null,valid,review}){
  const frozen=structuredClone(definition),policy=await client.refresh(),scope=client.scope;valid();
  if(!quietScheduleBlocked(policy.quiet_hours,frozen.local))return false;
  if(approvedDefinition&&signature(approvedDefinition)===signature(frozen))return false;
  if(!client.canEdit)throw Error(T.conflict);
  if(!await review(frozen,policy.quiet_hours.time_zone))return null;
  valid();const fresh=await client.refresh();valid();
  if(fresh.collection!==policy.collection||fresh.revision!==policy.revision||quietSignature(fresh.quiet_hours)!==quietSignature(policy.quiet_hours)||scope.policy.policy_revision!==client.scope.policy.policy_revision)throw Error(T.unavailable);
  return true;
}
