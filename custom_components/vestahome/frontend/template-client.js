import {validateMessage} from './editor.js';

const fail=()=>Object.assign(new Error('Templates response could not be verified.'),{code:'invalid_template_response'});
const require=value=>{if(!value)throw fail();};
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const keys=(value,names)=>object(value)&&Object.keys(value).length===names.length&&names.every(key=>Object.hasOwn(value,key));
const count=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&!/^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(value);
export const PRESET_IDS=Object.freeze(['warm-welcome','birthday-greeting','meeting-reminder','be-right-back']);
export function templateParameters(value) {
  return keys(value,['heading','message'])&&Object.values(value).every(text=>typeof text==='string'&&text.length<=80&&!/[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(text));
}
export function templateStatus(value) {
  const ready=value?.state==='ready';
  require(keys(value,ready?['state','store_id','generation','entries','catalog']:['state','catalog'])&&(ready||value.state==='uninitialized'));
  require(Array.isArray(value.catalog)&&value.catalog.length===PRESET_IDS.length);
  value.catalog.forEach((entry,index)=>{
    require(keys(entry,['id','name','category','description','defaults'])&&entry.id===PRESET_IDS[index]&&templateParameters(entry.defaults));
    for(const field of ['name','category','description'])require(typeof entry[field]==='string'&&entry[field].length>0&&entry[field].length<=(field==='description'?240:80));
  });
  if(ready){
    require(uuid(value.store_id)&&count(value.generation)&&Array.isArray(value.entries)&&value.entries.length===PRESET_IDS.length&&new Set(value.entries.map(entry=>entry.id)).size===PRESET_IDS.length);
    for(const entry of value.entries)require(keys(entry,['id','revision','hidden','purged'])&&PRESET_IDS.includes(entry.id)&&count(entry.revision)&&entry.revision!=='0'&&BigInt(entry.revision)<=BigInt(value.generation)+1n&&typeof entry.hidden==='boolean'&&typeof entry.purged==='boolean'&&(!entry.purged||entry.hidden));
  }
  return value;
}
export function templateRequestId(random=bytes=>crypto.getRandomValues(bytes)) {
  const bytes=random(new Uint8Array(16));bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
  const hex=[...bytes].map(value=>value.toString(16).padStart(2,'0')).join('');return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}
export class TemplateClient {
  constructor(hass,values){this.hass=hass;this.values=values;this.pending=null;}
  async request(request) {
    const hass=this.hass(),connection=hass?.connection;require(connection);
    const reply=await hass.callWS({type:'vestahome/templates',payload:JSON.stringify(request)});
    if(this.hass()?.connection!==connection)throw Object.assign(new Error('Connection changed.'),{code:'library_session_changed'});
    require(keys(reply,['payload'])&&typeof reply.payload==='string'&&reply.payload.length<=16384);
    try{return JSON.parse(reply.payload);}catch{throw fail();}
  }
  async status(initialize=false){return templateStatus(await this.request({op:initialize?'initialize':'status'}));}
  async preview(state,id,parameters,deleted=false){
    require(state&&['ready','uninitialized'].includes(state.state)&&PRESET_IDS.includes(id)&&templateParameters(parameters));
    const args={op:deleted?'preview_deleted':'preview',id,parameters:structuredClone(parameters),store_id:state.store_id??null,generation:state.generation??null};
    const reply=await this.request(args);
    require(keys(reply,['id','store_id','generation','parameters','message','warning_count'])&&reply.id===id&&reply.store_id===args.store_id&&reply.generation===args.generation&&templateParameters(reply.parameters)&&JSON.stringify(reply.parameters)===JSON.stringify(args.parameters)&&Number.isInteger(reply.warning_count)&&reply.warning_count>=0&&reply.warning_count<=160);
    validateMessage(reply.message,this.values);return reply;
  }
  async change(state,op,identities,{confirm=false,requestId=templateRequestId()}={}){
    require(!this.pending&&state.state==='ready'&&['hide','restore','purge'].includes(op)&&Array.isArray(identities)&&identities.length>0&&identities.length<=4&&new Set(identities).size===identities.length&&identities.every(id=>PRESET_IDS.includes(id))&&uuid(requestId));
    this.pending=Object.freeze({op,request_id:requestId,store_id:state.store_id,generation:state.generation,identities:Object.freeze([...identities]),...(op==='purge'?{confirm}: {})});
    return this.retryOriginal();
  }
  async retryOriginal(){
    const request=this.pending;require(request);
    try{
      const reply=await this.request(request);
      require(keys(reply,['store_id','generation'])&&reply.store_id===request.store_id&&count(reply.generation)&&BigInt(reply.generation)===BigInt(request.generation)+1n);
      this.pending=null;return reply;
    }catch(error){if(['stale_templates','template_missing','template_operation_reused','template_store_changed','invalid_template_request','template_confirmation_required','library_busy','library_not_ready','library_closed','unauthorized'].includes(error.code))this.pending=null;throw error;}
  }
}

// Mixed actions use the Library's reserved token, not a second template receipt.
// No automatic execute after an unknown reply: reconcile, then explicitly retry.
const MIXED_FIELDS=['command','board_ids','generation','store_id','template_generation','template_ids','confirm'];
const MIXED_ROLLBACK=new Set(['invalid_mixed_recovery','mixed_recovery_confirmation_required','mixed_recovery_not_ready','unsafe_mixed_recovery_journal','invalid_library_request','invalid_template_request','invalid_identity','invalid_operation','operation_too_large','stale_generation','stale_revision','stale_templates','template_store_changed','invalid_recovery_selection','invalid_deleted_selection','item_missing','item_gone','original_missing','original_gone','category_missing']);
export function mixedRecoveryArguments(value) {
  require(keys(value,MIXED_FIELDS)&&['restore','purge'].includes(value.command)&&count(value.generation)&&count(value.template_generation)&&BigInt(value.generation)<2n**63n-1n&&BigInt(value.template_generation)<2n**63n-1n&&uuid(value.store_id)&&typeof value.confirm==='boolean'&&value.confirm===(value.command==='purge'));
  require(Array.isArray(value.board_ids)&&Array.isArray(value.template_ids)&&value.board_ids.length>0&&value.template_ids.length>0&&value.template_ids.length<=4&&value.board_ids.length+value.template_ids.length<=64&&value.board_ids.every(uuid)&&value.template_ids.every(id=>PRESET_IDS.includes(id))&&new Set(value.board_ids).size===value.board_ids.length&&new Set(value.template_ids).size===value.template_ids.length);
  return Object.freeze({...value,board_ids:Object.freeze([...value.board_ids]),template_ids:Object.freeze([...value.template_ids])});
}
function mixedToken(value) {
  require(keys(value,['collection_id','sequence','nonce'])&&uuid(value.collection_id)&&count(value.sequence)&&value.sequence!=='0'&&uuid(value.nonce));return Object.freeze({...value});
}
function mixedOutcome(value,pending) {
  if(keys(value,['status'])&&value.status==='pending')return value;
  require(keys(value,['status','generation','references','affected'])&&value.status==='committed'&&count(value.generation)&&BigInt(value.generation)===BigInt(pending.arguments.generation)+1n&&Array.isArray(value.references)&&value.references.length===0&&value.affected===String(pending.arguments.board_ids.length+pending.arguments.template_ids.length));return Object.freeze({...value,references:Object.freeze([])});
}
export class MixedRecoveryClient {
  constructor(client){this.client=client;this.pending=null;this.busy=false;}
  get unresolved(){return Boolean(this.pending&&this.pending.phase!=='committed');}
  async mutate(values){
    require(!this.unresolved&&!this.busy);const args=mixedRecoveryArguments(values);this.busy=true;
    let reserved;
    try{reserved=mixedToken(await this.client.request({op:'mixed_prepare',arguments:args}));}
    catch(error){if(error.code==='invalid_template_response')throw Object.assign(new Error('Mixed operation preparation was not confirmed. Nothing was executed.'),{code:'mixed_prepare_unconfirmed'});throw error;}
    finally{this.busy=false;}
    this.pending={arguments:args,reserved,phase:'prepared',outcome:null};return this.executeOriginal();
  }
  async executeOriginal(){
    const pending=this.pending;require(pending&&pending.phase==='prepared'&&!this.busy);this.busy=true;pending.phase='executing';
    try{const result=mixedOutcome(await this.client.request({op:'mixed_execute',arguments:pending.arguments,token:pending.reserved}),pending);require(result.status==='committed');pending.phase='committed';pending.outcome=result;return result;}
    catch(error){if(MIXED_ROLLBACK.has(error.code))this.pending=null;else pending.phase='unknown';throw error;}
    finally{this.busy=false;}
  }
  async reconcile(){
    const pending=this.pending;require(pending&&!this.busy);this.busy=true;
    try{const result=mixedOutcome(await this.client.request({op:'mixed_reconcile',arguments:pending.arguments,token:pending.reserved}),pending);pending.phase=result.status==='committed'?'committed':'prepared';pending.outcome=result.status==='committed'?result:null;return result;}
    finally{this.busy=false;}
  }
  retryOriginal(){return this.executeOriginal();}
}
