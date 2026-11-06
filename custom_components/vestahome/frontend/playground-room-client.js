import {boardManagementSnapshot} from './board-settings-client.js';
import {ROOM_TEXT as T} from './playground-room-text.js';

const failure=()=>Object.assign(new Error(T.unavailable),{code:'room_setup_unavailable'});
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
export function roomSetupSnapshot(value){
  if(!exact(value,['version','required','entry_id','review','settings'])||value.version!==1||typeof value.required!=='boolean')throw failure();
  const settings=value.settings===null?null:boardManagementSnapshot(value.settings);
  if(value.required){
    if(typeof value.entry_id!=='string'||!/^[A-Za-z0-9_-]{1,128}$/.test(value.entry_id)||typeof value.review!=='string'||!/^[a-f0-9]{64}$/.test(value.review)||!settings||settings.recovery)throw failure();
    const row=settings.boards.find(row=>row.entry_id===value.entry_id);
    if(!row?.virtual||!row.available||row.device_id===null)throw failure();
  }else if(value.entry_id!==null||value.review!==null)throw failure();
  return Object.freeze({...value,settings});
}

// Uncertain saves are resolved by a fresh read, never an automatic repeat.
export class PlaygroundRoomClient{
  constructor(getHass){this.getHass=getHass;this.epoch=0;this.busy=false;this.uncertain=false;this.current=null;}
  invalidate(){this.epoch++;this.current=null;}
  async request(action,settings){
    if(this.busy||(action==='assign'&&this.uncertain))throw failure();
    const hass=this.getHass(),connection=hass?.connection,epoch=this.epoch;
    if(!connection||connection.connected===false)throw failure();
    this.busy=true;if(action==='assign')this.uncertain=true;
    try{
      const reply=await hass.callWS({type:'vestahome/playground_room_setup',action,...(action==='assign'?{settings:JSON.stringify(settings)}:{})});
      if(epoch!==this.epoch||connection!==this.getHass()?.connection||connection.connected===false)throw failure();
      const value=roomSetupSnapshot(reply);this.current=value;this.uncertain=false;return value;
    }catch{throw failure();}finally{this.busy=false;}
  }
  read(){return this.request('read');}
  assign(area){
    if(!this.current?.required||area!==null&&!this.current.settings.areas.some(row=>row.area_id===area))return Promise.reject(failure());
    return this.request('assign',{entry_id:this.current.entry_id,review:this.current.review,area_id:area});
  }
}
