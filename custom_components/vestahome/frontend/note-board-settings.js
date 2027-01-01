import {NOTE_COLUMNS,NOTE_ROWS,validateMessage,validNoteTransitionOptions} from './editor.js';
import {watchRefresh} from './refresh-subscription.js';
import {captureBrowserAuthority} from './record-read-scope.js';

export const VIRTUAL_NOTE_WORKSPACE_TARGET_ID = 'urn:vestahome:assistant-playground:note:v1';
export const VIRTUAL_NOTE_PLAYBACK_TARGET_ID = '871e0d15-b915-56a9-b614-8930634a34d8';
// The Schedule store and playback target have separate identities that currently share a wire value.
export const VIRTUAL_NOTE_SCHEDULE_STORE_ID = '871e0d15-b915-56a9-b614-8930634a34d8';
export const VIRTUAL_NOTE_STARTUP_ENTRY_ID = 'vestahome-virtual-note';
export const VIRTUAL_NOTE_DISPLAY_NAME = 'Playground Assistant Note';

export const validBoardName=name=>typeof name==='string'&&name.length>0&&name.length<=100&&name===name.trim()&&!/[\p{Cc}\p{Cs}\p{Cf}\p{Zl}\p{Zp}]/u.test(name);

export function noteBoardIdentity(snapshot){
  const name=snapshot?.name??snapshot?.profile?.name;
  return {entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,name:validBoardName(name)?name:VIRTUAL_NOTE_DISPLAY_NAME,product:'Note',virtual:true,
    appearance:snapshot?.profile?.appearance??'Black',area_id:snapshot?.profile?.area_id??null};
}

const currentReads=new WeakMap();

export function readCurrentNote(hass, operation, {fresh=false}={}) {
  const request={type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID};
  if(operation)request.operation=operation;
  const connection=hass.connection;
  // A confirmation or an original needs its own read after review. Only
  // simultaneous observations may consume the same outstanding reply.
  const shared=Boolean(connection&&!operation&&!fresh);
  const pending=shared?currentReads.get(connection):null;
  if(pending?.authority(hass))return pending.work;
  const owner={authority:captureBrowserAuthority(hass),work:null};
  // The HA object survives a socket reconnect. Its old reply cannot seed
  // the new session even if the same administrator is still signed in.
  let retired=false;
  const retire=()=>{
    retired=true;
    connection?.removeEventListener?.('disconnected',retire);
    if(shared&&currentReads.get(connection)===owner)currentReads.delete(connection);
  };
  const reply=hass.callWS(request);
  connection?.addEventListener?.('disconnected',retire);
  owner.work=Promise.resolve(reply).then(value=>{
    if(retired||shared&&currentReads.get(connection)!==owner||!owner.authority(hass)||connection?.connected===false)
      throw Object.assign(new Error('Board access changed.'),{code:'unauthorized'});
    return value;
  }).finally(retire);
  if(shared)currentReads.set(connection,owner);
  return owner.work;
}

export async function readVerifiedSnapshot(hass,values,options){
  if(hass?.user?.is_admin!==true||!hass.connection||hass.connection.connected===false)return null;
  const snapshot=readNoteSnapshot(await readCurrentNote(hass,undefined,options),values);
  return snapshot?.visible===false?{visible:false,revision:snapshot.revision}:snapshot;
}

// The selected editor also owns direct originals and reviewed readback.
// Passive consumers own only a visible frame and the lifetime of this binding.
export function observeSnapshot(view,{current=()=>true,accept,blocked=()=>false,changed=()=>{},read,invalidated,closed}){
  const authority=captureBrowserAuthority(view._hass);
  let pending,stopped=false,dirty=false;
  const active=()=>!stopped&&view.isConnected!==false&&authority(view._hass)&&current();
  const watcher=watchRefresh(view,{scope:'note_current',retryDelay:250,
    blocked:()=>!active()||Boolean(pending)||blocked(),
    // Only the built-in reader clears dirty. The editor owns its own revision
    // and must still allow manual Refresh while an original blocks observation.
    invalidated:()=>{dirty=!read;invalidated?.();},
    closed:()=>{pending=null;if(closed)closed();else{accept(null);changed();}},
    read:read??refresh});
  async function refresh(){
    if(pending||!active()||view._hass?.user?.is_admin!==true||view._hass.connection?.connected===false)return false;
    const ticket=pending={};dirty=false;
    changed();
    try{
      const snapshot=await readVerifiedSnapshot(view._hass,view.values??new Set(view.capabilities.logical_values));
      if(!active()||pending!==ticket||dirty)return false;
      accept(snapshot?.visible?snapshot:null);
      return true;
    }catch{
      if(active()&&pending===ticket&&!dirty)accept(null);
      return false;
    }finally{
      if(pending===ticket){pending=null;if(active())changed();watcher.poke();}
    }
  }
  return {...watcher,refresh,get pending(){return dirty||Boolean(pending);},
    stop(){stopped=true;pending=null;watcher.stop();}};
}

// Session snapshots expose validated cells. Editors, previews and durable
// captures all require the same typed row grid.
export function noteSnapshotFrame(bits) {
  if(!Array.isArray(bits)||bits.length!==NOTE_ROWS*NOTE_COLUMNS)throw new Error('Invalid Note snapshot.');
  return {version:1,rows:NOTE_ROWS,columns:NOTE_COLUMNS,
    bits:Array.from({length:NOTE_ROWS},(_,row)=>bits.slice(row*NOTE_COLUMNS,(row+1)*NOTE_COLUMNS))};
}

export function readNoteSnapshot(reply,values) {
  if(reply?.target_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID||!Number.isSafeInteger(reply.revision)||reply.revision<0||
    typeof reply.visible!=='boolean')return null;
  let bits;
  try {bits=validateMessage(reply.frame,values,'Note');}
  catch {return null;}
  if(reply.name!==undefined&&!validBoardName(reply.name))return null;
  const profile=reply.profile;
  if(profile!==undefined&&(!profile||!['Black','White'].includes(profile.appearance)||
    (profile.area_id!==null&&(typeof profile.area_id!=='string'||!/^[A-Za-z0-9_-]{1,128}$/.test(profile.area_id)))))return null;
  const rotationTransition=reply.rotation_transition;
  if(rotationTransition!==undefined&&(!reply.visible||!validNoteTransitionOptions(rotationTransition)))return null;
  return {revision:reply.revision,visible:reply.visible,bits,...(reply.name?{name:reply.name}:{}),
    ...(profile?{profile:{appearance:profile.appearance,area_id:profile.area_id}}:{}),
    ...(rotationTransition!==undefined?{rotationTransition}:{})};
}
