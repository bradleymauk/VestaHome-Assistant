import {validateMessage,validNoteTransitionOptions} from './editor.js';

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

export function readCurrentNote(hass, operation) {
  const request={type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID};
  if(operation)return hass.callWS({...request,operation});
  const connection=hass.connection,user=hass.user;
  const pending=currentReads.get(connection);
  if(pending&&pending.user===user&&pending.admin===user?.is_admin)return pending.work;
  const owner={user,admin:user?.is_admin,work:null};
  owner.work=Promise.resolve(hass.callWS(request)).finally(()=>{
    if(currentReads.get(connection)===owner)currentReads.delete(connection);
  });
  currentReads.set(connection,owner);
  return owner.work;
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
