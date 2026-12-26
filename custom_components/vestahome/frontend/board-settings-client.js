// HA-owned metadata only: never browser storage, board I/O or a sync protocol.
import {noteBoardIdentity,validBoardName,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,VIRTUAL_NOTE_STARTUP_ENTRY_ID} from './note-board-settings.js';
import {captureBrowserAuthority} from './record-read-scope.js';

const identity=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
export const BOARD_POLL_INTERVAL=Object.freeze({minimum:5,maximum:180,initial:30,increment:15});
export const validBoardPollInterval=value=>Number.isInteger(value)&&value>=BOARD_POLL_INTERVAL.minimum&&value<=BOARD_POLL_INTERVAL.maximum;
const validBoardFields=(row,keys)=>{
  if(!row||typeof row!=='object'||Array.isArray(row))return false;
  const optional=['special_bit','board_id','origin','subscribe_to_updates','product','poll_interval_minutes','visible'];
  return exact(row,[...keys,...optional.filter(key=>Object.hasOwn(row,key))])
    &&(!Object.hasOwn(row,'product')||row.product==='Note'&&row.virtual===false&&row.special_bit!=='Degree')
    &&(!Object.hasOwn(row,'visible')||typeof row.visible==='boolean')
    &&(!Object.hasOwn(row,'special_bit')||['Heart','Degree'].includes(row.special_bit))
    &&(!Object.hasOwn(row,'board_id')||typeof row.board_id==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(row.board_id))
    &&(!Object.hasOwn(row,'origin')||typeof row.origin==='string'&&row.origin.length<=2048)
    &&(!Object.hasOwn(row,'subscribe_to_updates')||typeof row.subscribe_to_updates==='boolean')
    &&(!Object.hasOwn(row,'poll_interval_minutes')||row.virtual===false&&validBoardPollInterval(row.poll_interval_minutes));
};
const codes=new Set(['settings_unavailable','settings_busy','settings_closed','invalid_board_settings','stale_board_settings','board_settings_changed','board_settings_limit','unauthorized']);
export const boardSettingsFailureCode=code=>codes.has(code)?code:'settings_unavailable';
const failure=code=>Object.assign(new Error('Board settings were not confirmed. Reload before saving again.'),{code:boardSettingsFailureCode(code)});
function nativeBoards(rows,{review=false}={}){
  if(!Array.isArray(rows)||rows.length>256)throw failure('invalid_board_settings');
  const keys=['entry_id','name','virtual','device_id','area_id','polling','appearance'];
  if(!review)keys.push('available');
  const seen=new Set();
  return Object.freeze(rows.map(row=>{
    const routing=review?[]:['publication_mode','shared_board'].filter(key=>Object.hasOwn(row??{},key));
    if(!validBoardFields(row,[...keys,...routing])||!identity(row.entry_id)||row.entry_id===VIRTUAL_NOTE_STARTUP_ENTRY_ID||
      routing.includes('publication_mode')&&(row.virtual||!['direct','connected'].includes(row.publication_mode))||
      routing.includes('shared_board')&&!identity(row.shared_board)||
      seen.has(row.entry_id)||typeof row.name!=='string'||[...row.name].length>256||
      typeof row.virtual!=='boolean'||typeof row.polling!=='boolean'||(!review&&typeof row.available!=='boolean')||
      ((review||row.appearance!==null)&&!['Black','White'].includes(row.appearance))||
      (row.device_id!==null&&!identity(row.device_id))||(row.area_id!==null&&!identity(row.area_id))||
      (row.device_id===null&&row.area_id!==null))throw failure('invalid_board_settings');
    seen.add(row.entry_id);
    return Object.freeze(review?{...row,available:false}:{...row});
  }));
}

function reviewedProfile(profile){
  const named=Object.hasOwn(profile??{},'name');
  if(named&&!validBoardName(profile.name)||!exact(profile,['appearance','area_id',...(named?['name']:[])])||!['Black','White'].includes(profile.appearance)||
    (profile.area_id!==null&&!identity(profile.area_id)))throw failure('invalid_board_settings');
  return profile;
}

export function boardManagementSnapshot(value){
  if(!exact(value,['version','revision','preferred_entry_id','boards','areas','baseline','recovery'])||
    value.version!==2||typeof value.revision!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(value.revision)||
    BigInt(value.revision)>9223372036854775807n||(value.preferred_entry_id!==null&&!identity(value.preferred_entry_id))||
    !Array.isArray(value.areas)||value.areas.length>1024||typeof value.baseline!=='string'||
    !/^[a-f0-9]{64}$/.test(value.baseline))throw failure('invalid_board_settings');
  const boards=nativeBoards(value.boards),seen=new Set();
  const areas=value.areas.map(row=>{
    if(!exact(row,['area_id','name'])||!identity(row.area_id)||seen.has(row.area_id)||
      typeof row.name!=='string'||[...row.name].length>256)throw failure('invalid_board_settings');
    seen.add(row.area_id);
    return Object.freeze({...row});
  });
  let recovery=null;
  if(value.recovery!==null){
    const review=value.recovery;
    const hasNote=Object.hasOwn(review?.requested??{},'note');
    const renamed=Object.hasOwn(review?.requested??{},'note_name');
    if(!exact(review,['can_finish','requested'])||typeof review.can_finish!=='boolean'||
      renamed&&(hasNote||!validBoardName(review.requested.note_name))||
      !exact(review.requested,['preferred_entry_id','boards',...(hasNote?['note']:renamed?['note_name']:[])])||
      (review.requested.preferred_entry_id!==null&&!identity(review.requested.preferred_entry_id)))
      throw failure('invalid_board_settings');
    const native=nativeBoards(review.requested.boards,{review:true});
    const rows=hasNote?Object.freeze([...native,
      Object.freeze(noteBoardIdentity({profile:reviewedProfile(review.requested.note)}))]):native;
    const requested=Object.freeze({preferred_entry_id:review.requested.preferred_entry_id,boards:rows,
      ...(renamed?{note_name:review.requested.note_name}:{})});
    recovery=Object.freeze({can_finish:review.can_finish,requested});
  }
  return Object.freeze({...value,boards,areas:Object.freeze(areas),recovery});
}

// Native registry identities and the virtual target use one Settings row model.
// The workspace URN remains the device identity for labels, selection and links.
export const boardSettingsId=board=>board.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID
  ?VIRTUAL_NOTE_STARTUP_ENTRY_ID:board.entry_id;

const selectableStartup=(snapshot,target)=>target===null||snapshot.boards.some(board=>
  boardSettingsId(board)===target&&board.available&&board.visible!==false);

export function boardWorkspaceSnapshot(reply){
  if(!exact(reply,['boards','note']))throw failure('invalid_board_settings');
  const snapshot=boardManagementSnapshot(reply.boards),note=reply.note;
  if(note===null)return snapshot;
  if(!exact(note,['target_id','revision','visible','profile','device_id'])||note.target_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID||
    !Number.isSafeInteger(note.revision)||note.revision<0||typeof note.visible!=='boolean'||
    !note.visible&&snapshot.preferred_entry_id===VIRTUAL_NOTE_STARTUP_ENTRY_ID)throw failure('invalid_board_settings');
  reviewedProfile(note.profile);
  if(note.device_id===null?note.profile.area_id!==null:!identity(note.device_id))throw failure('invalid_board_settings');
  const target=Object.freeze({...noteBoardIdentity(note),available:true,visible:note.visible,
    device_id:note.device_id,target_revision:note.revision,polling:false});
  return Object.freeze({...snapshot,boards:Object.freeze([...snapshot.boards,target])});
}

function verifyTarget(before,board,change,result){
  const target=result.boards.find(row=>row.entry_id===board.entry_id);
  const visible=change.visible??(board.visible!==false);
  const preferred=!visible&&before.preferred_entry_id===boardSettingsId(board)?null:before.preferred_entry_id;
  const revision=BigInt(result.revision)-BigInt(before.revision);
  // A native visibility write materializes the default for a missing finish.
  const appearance=change.profile?.appearance??board.appearance??'Black';
  const area=change.profile?change.profile.area_id:board.area_id;
  const special=change.profile?.special_bit??board.special_bit??'Heart';
  const visibilityChanged=(board.visible!==false)!==visible;
  // Native Area edits are bound by the registry baseline, not the Current revision.
  const changed=visibilityChanged||appearance!==board.appearance;
  if(!target||result.recovery||target.virtual!==board.virtual||target.product!==board.product||
    target.device_id!==board.device_id||target.board_id!==board.board_id||
    (change.profile?.name!==undefined&&target.name!==change.profile.name)||
    (target.visible!==false)!==visible||target.area_id!==area||
    (target.appearance!==appearance&&!(target.appearance===null&&board.appearance===null&&!change.profile))||
    (target.special_bit??'Heart')!==special||result.preferred_entry_id!==preferred||
    revision<0n||revision>1n)throw failure('board_settings_changed');
  if(board.target_revision!==undefined){
    if(target.target_revision!==board.target_revision+Number(changed)||
      revision!==BigInt(preferred!==before.preferred_entry_id))throw failure('board_settings_changed');
  }else if(visibilityChanged&&revision!==1n)throw failure('board_settings_changed');
}

export class BoardSettingsClient {
  constructor(getHass){this.getHass=getHass;this.generation=0;this.busy=false;this.uncertain=false;}
  invalidate(){this.generation++;this.busy=false;this.review=null;}
  async request(action,settings,verify){
    const reading=action==='read_workspace';
    if(this.busy||['save','set_startup','save_target'].includes(action)&&this.uncertain)throw failure('settings_busy');
    const hass=this.getHass(),connection=hass?.connection,generation=++this.generation;
    const authorized=captureBrowserAuthority(hass);
    if(!connection||connection.connected===false)throw failure('settings_unavailable');
    if(!hass.user?.id||hass.user.is_admin!==true)throw failure('unauthorized');
    const command={type:'vestahome/board_management',action,...(!reading?{settings:JSON.stringify(settings)}:{})};
    this.busy=true;this.review=null;if(!reading)this.uncertain=true;
    try{
      const reply=await hass.callWS(command);
      if(this.generation!==generation||!authorized(this.getHass())||connection.connected===false)
        throw failure('board_settings_changed');
      const admitted=reading||action==='save_target'||action==='set_startup'?boardWorkspaceSnapshot(reply):boardManagementSnapshot(reply);
      verify?.(admitted);
      this.uncertain=Boolean(admitted.recovery);
      if(admitted.recovery)this.review={baseline:admitted.baseline,canFinish:admitted.recovery.can_finish,authorized};
      return admitted;
    }catch(error){
      throw failure(typeof error?.code==='string'?error.code:'settings_unavailable');
    }finally{if(this.generation===generation)this.busy=false;}
  }
  readWorkspace(){return this.request('read_workspace');}
  save(settings){return this.request('save',settings);}
  async saveTarget(before,board,change){
    if(before.recovery||!before.boards.includes(board))throw failure('board_settings_changed');
    const reviewed=change.profile?{profile:{...change.profile}}:{visible:change.visible};
    return this.request('save_target',{revision:before.revision,baseline:before.baseline,entry_id:boardSettingsId(board),
      ...(board.target_revision===undefined?{}:{target_revision:board.target_revision}),...reviewed},
    result=>verifyTarget(before,board,reviewed,result));
  }
  setStartup(before,target){
    if(before.recovery||!selectableStartup(before,target))
      throw failure('board_settings_changed');
    return this.request('set_startup',{revision:before.revision,baseline:before.baseline,preferred_entry_id:target},result=>{
      if(result.recovery||result.preferred_entry_id!==target||!selectableStartup(result,target)||
        BigInt(result.revision)!==BigInt(before.revision)+BigInt(target!==before.preferred_entry_id))
        throw failure('board_settings_changed');
    });
  }
  async recover(baseline,keepCurrent=false){
    const review=this.review;
    if(!review||review.baseline!==baseline||!review.authorized(this.getHass())||(!keepCurrent&&!review.canFinish))
      throw failure('board_settings_changed');
    return this.request(keepCurrent?'keep_current':'finish',{baseline,confirm:true},result=>{
      if(result.recovery)throw failure('board_settings_changed');
    });
  }
}
