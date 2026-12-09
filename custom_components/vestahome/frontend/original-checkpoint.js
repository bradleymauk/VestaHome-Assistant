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

export function retainOriginalCheckpoint(key,original){
  if(!key)return;
  try{globalThis.sessionStorage?.setItem(key,JSON.stringify(original));}
  catch{/* The live owner still retains the original in memory. */}
}

export function forgetOriginalCheckpoint(key,identityOf,identity,limit=512){
  const stored=readOriginalCheckpoint(key,limit);
  if(stored&&identityOf(stored)===identity){
    try{globalThis.sessionStorage?.removeItem(key);}
    catch{/* A later session may check the same original again. */}
  }
}

// A closing read must still belong to the original and the view that was approved.
export async function settleReviewedOriginal({current,confirm,read,settle}){
  if(!current()||!await confirm()||!current())return false;
  const fresh=await read();
  return current()&&settle(fresh);
}
