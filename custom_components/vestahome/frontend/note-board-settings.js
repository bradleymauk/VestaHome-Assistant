import {validateMessage,validNoteTransitionOptions} from './editor.js';
import {captureBrowserAuthority} from './record-read-scope.js';

export const VIRTUAL_NOTE_WORKSPACE_TARGET_ID = 'urn:vestahome:assistant-playground:note:v1';
export const VIRTUAL_NOTE_PLAYBACK_TARGET_ID = '871e0d15-b915-56a9-b614-8930634a34d8';
// The Schedule store and playback target have separate identities that currently share a wire value.
export const VIRTUAL_NOTE_SCHEDULE_STORE_ID = '871e0d15-b915-56a9-b614-8930634a34d8';
export const VIRTUAL_NOTE_STARTUP_ENTRY_ID = 'vestahome-virtual-note';
export const VIRTUAL_NOTE_DISPLAY_NAME = 'Playground Assistant Note';

export function noteBoardIdentity(snapshot){
  return {entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,name:VIRTUAL_NOTE_DISPLAY_NAME,product:'Note',virtual:true,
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

// A settings read is tied to one connection and the current Boards page.
// The server's revision and committed outcome remain authoritative.
export class NoteBoardSettings {
  constructor(hass, active, changed) {
    this.hass = hass;
    this.active = active;
    this.changed = changed;
    this.owner = null;
    this.snapshot = null;
    this.busy = false;
    this.pending = null;
    this.needsRefresh = false;
  }

  close() {
    this.owner = this.snapshot = null;
    this.busy = false;
    this.needsRefresh = false;
  }

  current(owner) {
    const hass = this.hass();
    return Boolean(owner && this.owner === owner && this.active() && hass?.user?.is_admin === true &&
      hass.user.id === owner.user && hass.connection === owner.connection);
  }

  async refresh(values, snapshot) {
    const hass = this.hass();
    const recovering=this.needsRefresh||this.snapshot!==null;
    this.close();
    if (!this.active() || hass?.user?.is_admin !== true) return;
    const owner = this.owner = {connection:hass.connection,user:hass.user.id,values};
    try {
      if(this.pending)await this.pending.catch(()=>{});
      if(!this.current(owner))return;
      const reply = snapshot === undefined
        ? (await hass.callWS({type:'vestahome/board_management',action:'read_workspace'})).note
        : snapshot;
      if (this.current(owner)) this.snapshot = readNoteSnapshot(reply,values);
    } catch {
      // The optional target is unavailable. Existing board settings still load.
    }
    if (this.current(owner)) {
      this.needsRefresh=recovering&&!this.snapshot;
      this.changed();
    }
  }

  async change(field) {
    const previous=this.snapshot;
    if(!previous||!['visible','favorite'].includes(field)||field==='favorite'&&!previous.visible)return;
    return this.write(previous,values=>writeReviewedNotePreference(this.hass(),previous,field,values));
  }

  async saveProfile(previous,profile) {
    const expected=Object.freeze({appearance:profile.appearance,area_id:profile.area_id});
    return this.write(previous,values=>writeReviewedNoteSettings(this.hass,previous,{profile:expected},values));
  }

  async write(previous,send) {
    const owner=this.owner;
    if(!this.current(owner)||!previous||previous!==this.snapshot||this.pending||this.busy)return false;
    this.busy=true;
    this.changed();
    let request;
    try {
      request=send(owner.values);
      this.pending=request;
      const {snapshot,applied}=await request;
      if(!this.current(owner))return;
      this.snapshot=snapshot;
      this.needsRefresh=false;
      return applied;
    } catch {
      if(this.current(owner)){this.snapshot=null;this.needsRefresh=true;}
      return false;
    } finally {
      if(this.pending===request)this.pending=null;
      if(this.current(owner)){this.busy=false;this.changed();}
    }
  }
}

export function writeReviewedNotePreference(hass,previous,field,values) {
  return writeReviewedNoteSettings(()=>hass,previous,{[field]:!previous[field]},values);
}

function sameNoteProfile(left,right) {
  return left?.appearance===right?.appearance&&left?.area_id===right?.area_id;
}

async function writeReviewedNoteSettings(getHass,previous,change,values) {
  const hass=getHass(),authority=captureBrowserAuthority(hass);
  const visible=change.visible??previous.visible;
  const favorite=visible&&(change.favorite??previous.favorite);
  const profile=change.profile??previous.profile;
  const changed=visible!==previous.visible||favorite!==previous.favorite||!sameNoteProfile(profile,previous.profile);
  const reply=await hass.callWS({
    type:'vestahome/board_management',action:'save',
    settings:JSON.stringify({target:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,revision:previous.revision,...change}),
  });
  const snapshot=readNoteSnapshot(reply,values);
  if(!authority(getHass())||hass.connection?.connected===false||!snapshot||
    snapshot.revision<previous.revision||typeof reply.committed!=='boolean'||reply.committed&&(
      snapshot.revision!==previous.revision+Number(changed)||snapshot.visible!==visible||
      snapshot.favorite!==favorite||profile&&!sameNoteProfile(snapshot.profile,profile)))
    throw new Error('The Note settings could not be verified.');
  return {snapshot,applied:reply.committed};
}

// Settings supplies the visible identity and finish. The paired binding comes
// from capabilities and must survive presentation-only registry refreshes.
export function physicalNoteTargets(capabilities,snapshot){
  const known=new Map((capabilities??[]).map(board=>[board.entry_id,board]));
  return snapshot.boards.filter(board=>board.product==='Note'&&board.available&&board.visible!==false)
    .map(board=>({...known.get(board.entry_id),...board}));
}

export function readNoteSnapshot(reply,values) {
  if(reply?.target_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID||!Number.isSafeInteger(reply.revision)||reply.revision<0||
    typeof reply.visible!=='boolean'||typeof reply.favorite!=='boolean'||!reply.visible&&reply.favorite)return null;
  let bits;
  try {bits=validateMessage(reply.frame,values,'Note');}
  catch {return null;}
  const profile=reply.profile;
  if(profile!==undefined&&(!profile||!['Black','White'].includes(profile.appearance)||
    (profile.area_id!==null&&(typeof profile.area_id!=='string'||!/^[A-Za-z0-9_-]{1,128}$/.test(profile.area_id)))))return null;
  const rotationTransition=reply.rotation_transition;
  if(rotationTransition!==undefined&&(!reply.visible||!validNoteTransitionOptions(rotationTransition)))return null;
  return {revision:reply.revision,visible:reply.visible,favorite:reply.favorite,bits,
    ...(profile?{profile:{appearance:profile.appearance,area_id:profile.area_id}}:{}),
    ...(rotationTransition!==undefined?{rotationTransition}:{})};
}
