// Native HA UI writes on the existing authenticated carrier. No persistence,
// reconnect or automatic replay; all role/ownership decisions remain server-owned.
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const COUNTER=/^(0|[1-9][0-9]{0,18})$/;
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const id=value=>typeof value==='string'&&UUID.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const count=value=>typeof value==='string'&&COUNTER.test(value)&&BigInt(value)<=9223372036854775807n;
const freeze=value=>{if(value&&typeof value==='object'){Object.values(value).forEach(freeze);Object.freeze(value);}return value;};

export class OwnedLibraryWriter {
  constructor(client,error,rolledBack){this.client=client;this.error=error;this.rolledBack=rolledBack;this.originals=[];}
  require(value){if(!value)throw this.error('invalid_library_response');}
  current(generation){if(!this.client.owned||this.client.generation!==generation||this.client.hass?.connection?.connected===false)throw this.error('library_session_changed');}
  outcome(value){
    this.require(object(value)&&Object.keys(value).length===3&&count(value.generation)&&Array.isArray(value.references)&&value.references.length<=64&&(value.affected===null||Number.isSafeInteger(value.affected)&&value.affected>=0));
    const references=value.references.map(reference=>{this.require(Array.isArray(reference)&&reference.length===2&&id(reference[0])&&count(reference[1])&&reference[1]!=='0');return Object.freeze({id:reference[0],revision:reference[1]});});
    return freeze({status:'committed',generation:value.generation,references,affected:value.affected===null?null:String(value.affected)});
  }
  async mutate(command,args,{expectedGeneration,expectedCollection,expectedPolicyRevision}={}){
    if(this.client.unresolved)throw this.error('library_action_pending');
    if(expectedGeneration!==undefined&&!count(expectedGeneration))throw this.error('invalid_library_request');
    if(expectedCollection!==undefined&&!id(expectedCollection)||expectedPolicyRevision!==undefined&&!count(expectedPolicyRevision))throw this.error('invalid_library_request');
    const generation=this.client.generation,descriptor=freeze(JSON.parse(JSON.stringify({command,arguments:args}))),policy=await this.client.ownedPolicy();this.current(generation);
    // A reviewed collection snapshot can fence prepare as well as execute. In
    // particular, an empty-category shortcut cannot adopt newly added content.
    if(expectedGeneration!==undefined&&expectedGeneration!==policy.generation)throw this.error('stale_generation');
    if(expectedCollection!==undefined&&expectedCollection!==policy.collection||expectedPolicyRevision!==undefined&&expectedPolicyRevision!==policy.policy_revision)throw this.error('library_session_changed');
    const request=freeze({version:2,op:'prepare',collection:policy.collection,generation:policy.generation,...descriptor});
    const prepared=await this.client.transport('request',request);this.current(generation);
    this.require(object(prepared)&&Object.keys(prepared).length===2&&typeof prepared.confirmation_required==='boolean'&&object(prepared.token)&&Object.keys(prepared.token).length===3);
    const reserved=freeze({...prepared.token});this.require(reserved.collection_id===policy.collection&&id(reserved.nonce)&&count(reserved.sequence)&&reserved.sequence!=='0');
    const pending={owned:true,descriptor,reserved,policy,generation,request,phase:'prepared',outcome:null};this.client.pending=pending;
    try{
      if(prepared.confirmation_required){
        if(!this.client.confirmOwnedChange||!await this.client.confirmOwnedChange(descriptor)){this.client.pending=null;throw this.error('owned_cancelled');}
        this.current(generation);
      }
      const live=await this.client.ownedPolicy();this.current(generation);
      if(live.collection!==policy.collection||live.generation!==policy.generation||live.policy_revision!==policy.policy_revision){this.client.pending=null;throw this.error('stale_generation');}
    }catch(error){if(pending.phase==='prepared'&&this.client.pending===pending)this.client.pending=null;throw error;}
    pending.phase='executing';
    try{
      const value=await this.client.transport('request',{...request,op:'execute',token:reserved,confirmed:prepared.confirmation_required});this.current(generation);
      const result=this.outcome(value);pending.phase='committed';pending.outcome=result;return result;
    }catch(error){
      // A typed validation rejection proves rollback; transport/authority or
      // malformed-result failures still retain the original without replay.
      if(this.rolledBack(error.code)&&this.client.pending===pending)this.client.pending=null;
      else pending.phase='unknown';
      throw error;
    }
  }
  async reconcile(){
    const pending=this.client.pending;if(!pending?.owned)throw this.error('library_action_pending');
    const generation=this.client.generation,policy=await this.client.ownedPolicy();this.current(generation);
    if(policy.collection!==pending.reserved.collection_id)throw this.error('library_session_changed');
    const value=await this.client.transport('request',{version:2,op:'reconcile',token:pending.reserved});this.current(generation);
    if(value===null){pending.phase='unknown';return Object.freeze({status:'pending'});}
    const result=this.outcome(value);pending.phase='committed';pending.outcome=result;return result;
  }
  async review(){
    const pending=this.client.pending;if(!pending?.owned||pending.phase!=='unknown')throw this.error('library_action_pending');
    const generation=this.client.generation,policy=await this.client.ownedPolicy();this.current(generation);
    if(policy.collection!==pending.reserved.collection_id)throw this.error('library_session_changed');
    const deadline=performance.now()+30000,items=[];let requests=0,bytes=0,boards=0;
    const check=value=>{this.current(generation);bytes+=new TextEncoder().encode(JSON.stringify(value)).length;if(++requests>1024||bytes>32*1024*1024||performance.now()>deadline)throw this.error('operation_too_large');};
    for(const options of [{op:'page_categories'},{op:'page_items',trashed:false},{op:'page_items',trashed:true}]){
      let cursor=null;const seen=new Set();
      do{
        const {op,...filters}=options,page=await this.client.page(op,{...filters,limit:64,cursor});check(page);
        if(page.generation!==policy.generation)throw this.error('stale_generation');
        if(op==='page_items')for(const row of page.entries){const item=await this.client.detail(row);check(item);if(item.revision!==row.revision)throw this.error('stale_revision');items.push(freeze(structuredClone(item)));boards++;}
        cursor=page.next_cursor;if(cursor){const key=JSON.stringify(cursor);if(seen.has(key))throw this.error('invalid_page_cursor');seen.add(key);}
      }while(cursor);
    }
    const live=await this.client.ownedPolicy();this.current(generation);
    if(live.collection!==policy.collection||live.generation!==policy.generation||live.policy_revision!==policy.policy_revision)throw this.error('stale_generation');
    return Object.freeze({pending,collection:policy.collection,generation:policy.generation,revision:policy.policy_revision,connection:generation,boards,items:Object.freeze(items)});
  }
  async acknowledge(review){
    if(!review||review.pending!==this.client.pending||review.pending.phase!=='unknown')throw this.error('library_action_pending');
    this.current(review.connection);const live=await this.client.ownedPolicy();this.current(review.connection);
    if(live.collection!==review.collection||live.generation!==review.generation||live.policy_revision!==review.revision)throw this.error('stale_generation');
    this.originals.push(freeze({token:review.pending.reserved,state:'acknowledged'}));this.client.pending=null;
  }
}
