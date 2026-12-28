// Checkpoints identify an operation for recovery. Only the caller can verify
// its receipt or admit an explicit acknowledgment of a missing original.
export const browserOriginalActor=hass=>JSON.stringify([hass?.user?.id,hass?.user?.is_admin]);

export function createUuid(){
  const bytes=crypto.getRandomValues(new Uint8Array(16));
  bytes[6]=bytes[6]&15|64;bytes[8]=bytes[8]&63|128;
  const hex=Array.from(bytes,value=>value.toString(16).padStart(2,'0')).join('');
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}

export class BrowserOriginals{
  constructor(){this.byActor=new Map();}
  read(actor){return this.byActor.get(actor)??null;}
  write(actor,value){if(value===null)this.byActor.delete(actor);else this.byActor.set(actor,value);}
}

export function readOriginalCheckpoint(key,limit=512){
  if(!key)return null;
  try{
    const stored=globalThis.sessionStorage?.getItem(key);
    return stored&&stored.length<=limit?JSON.parse(stored):null;
  }catch{return null;}
}

export function retainOriginalCheckpoint(key,original,{exclusive=false,limit=512}={}){
  if(!key)return false;
  try{
    const storage=globalThis.sessionStorage,encoded=JSON.stringify(original);
    if(!storage||exclusive&&(storage.getItem(key)!=null||encoded.length>limit))return false;
    storage.setItem(key,encoded);
    return !exclusive||storage.getItem(key)===encoded;
  }catch{return false;}
}

export function requireOriginalCheckpoint(key,original,limit){
  if(!retainOriginalCheckpoint(key,original,{exclusive:true,limit}))
    throw Object.assign(new Error('Cannot save the recovery reference. No change was sent.'),{code:'checkpoint_unavailable'});
}

export function forgetOriginalCheckpoint(key,identityOf,identity,limit=512){
  const stored=readOriginalCheckpoint(key,limit);
  if(stored&&identityOf(stored)===identity){
    try{globalThis.sessionStorage?.removeItem(key);}
    catch{/* A later session may check the same original again. */}
  }
}

// The admin, target and product own a single tab checkpoint. A read of
// Current alone can never resolve a send, even when the frame matches.
export function directPublication(hass,entry,product){
  const user=hass?.user,connection=hass?.connection;
  const key=user?.is_admin===true&&user.id&&entry
    ?'vestahome.direct-publication.'+JSON.stringify([user.id,product,entry]):null;
  const pending=()=>readOriginalCheckpoint(key)?.operation;
  const forget=operation=>forgetOriginalCheckpoint(key,value=>value.operation,operation);
  return {
    pending,
    async send(request,current){
      const operation=createUuid();
      requireOriginalCheckpoint(key,{operation});
      try{
        if(!current()||connection?.connected===false){
          forget(operation);
          throw new Error('Retired publication.');
        }
        const reply=await hass.callWS({...request,operation});
        if(!current()||pending()!==operation||reply?.operation!==operation||reply.publish_status!=='acknowledged')
          throw new Error('Unverified publication acknowledgement.');
        forget(operation);
        return reply;
      }catch(error){
        if(current()&&['quiet_hours','connected_policy_required','target_unavailable','board_unavailable',
          'invalid_request','invalid_message','invalid_transition'].includes(error?.code))forget(operation);
        throw error;
      }
    },
    async check(current){
      const operation=pending();
      if(!operation||!current())throw new Error('Publication reference unavailable.');
      const reply=await hass.callWS({type:'vestahome/current',entry_id:entry,operation,...(product==='Note'?{product}:{})});
      if(!current()||pending()!==operation||reply?.operation!==operation||reply.entry_id!==entry
        ||!['published','blocked','uncertain',null].includes(reply.state))throw new Error('Unverified publication outcome.');
      return {operation,state:reply.state,finish:()=>{if(current())forget(operation);}};
    },
    async refresh({current,observe,confirmMissing,notify}){
      const original=await this.check(current);
      if(!current())return false;
      const observed=await observe();
      if(!observed)return false;
      const valid=()=>current()&&observed.current()&&pending()===original.operation;
      if(!valid())return false;
      const known=['published','blocked'].includes(original.state);
      notify(known?(original.state==='published'?'Original publication confirmed.':'Original publication blocked.')
        :'The original outcome is unknown. No publication was retried.',original.state!=='published');
      if(known){original.finish();return true;}
      if(!confirmMissing)return false;
      return settleReviewedOriginal({current:valid,confirm:()=>confirmMissing(observed.review),read:()=>this.check(valid),
        settle:fresh=>{if(fresh.state!==original.state)return false;fresh.finish();return true;}});
    },
  };
}

// A closing read must still belong to the original and the view that was approved.
export async function settleReviewedOriginal({current,confirm,read,settle}){
  if(!current()||!await confirm()||!current())return false;
  const fresh=await read();
  return current()&&settle(fresh);
}
