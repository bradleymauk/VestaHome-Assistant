import {BOARD_TEXT as T} from './board-management-text.js';
import {selectionPicker} from './area-picker.js';
import {draftBinding,reconcileEditorDrafts} from './reconnect-draft.js';
import {noteBoardIdentity,validBoardName,VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from './note-board-settings.js';

// Preserve the roster entry. A preference or a picker value is never proof
// of a portable publication binding or a Schedule store.
export function boardRoute(board){
  const entry=board?.entry_id,snapshot=entry===VIRTUAL_NOTE_WORKSPACE_TARGET_ID;
  const playback=snapshot?VIRTUAL_NOTE_PLAYBACK_TARGET_ID:board?.shared_board;
  return {entry,snapshot,playback,preference:snapshot?VIRTUAL_NOTE_STARTUP_ENTRY_ID:entry,
    selection:board?.publication_mode==='direct'?entry:playback||entry};
}

// Native entries have one ordered roster. A snapshot-only target can only be
// appended after its independent visibility proof, never by a capabilities row.
export async function readBoardCapabilities(hass){
  const value=await hass.callWS({type:'vestahome/capabilities'});
  if(!Array.isArray(value.boards)||value.boards.length>256)throw new Error('Invalid board roster.');
  const seen=new Set();
  for(const row of value.boards){
    const id=row?.entry_id;
    if(typeof id!=='string'||!id||seen.has(id)||id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID||id===VIRTUAL_NOTE_STARTUP_ENTRY_ID
      ||!['Flagship','Note'].includes(row.product)||row.product==='Note'&&row.virtual)
      throw new Error('Invalid board identity.');
    seen.add(id);
  }
  return {...value,boards:visibleConfiguredTargets(value)};
}

export function visibleConfiguredTargets(capabilities,verified){
  const rows=capabilities?.boards?.filter(board=>board.visible!==false&&board.available!==false&&board.entry_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID)??[];
  if(verified&&verified.visible!==false&&verified.available!==false)rows.push(verified);
  return rows;
}

// An explicit entry must resolve exactly. Only preferences may fall back.
export function resolveRosterTarget(targets,entry,preferred,key=row=>row.entry_id){
  const id=entry||(preferred===VIRTUAL_NOTE_STARTUP_ENTRY_ID?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:preferred);
  const matches=id?targets.filter(row=>key(row)===id):[];
  if(matches.length===1)return matches[0];
  if(!entry&&!matches.length)return targets.find(board=>!board.virtual)||targets[0];
}

// The reviewed Settings rows carry current routing even after an initially hidden
// target is shown. Never reuse a binding from a previous picker or a selected frame.
export function applyWorkspaceTargets(workspace,value){
  const rows=visibleConfiguredTargets(value).filter(row=>row.available)
    .map(row=>Object.fromEntries(['entry_id','name','product','virtual','appearance','area_id','special_bit','shared_board','publication_mode']
      .filter(key=>Object.hasOwn(row,key)).map(key=>[key,row[key]])));
  // Retiring a hidden selection releases its frame. Retain only reviewed
  // target metadata so the picker cannot resurrect an older Settings row.
  const saved=value.boards.find(row=>row.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  const virtual=saved&&snapshotTarget(workspace,saved);
  workspace.boardSettings=saved&&saved!==virtual?{...value,boards:value.boards.map(row=>row===saved?virtual:row)}:value;
  return adoptWorkspaceRoster(workspace,{...workspace.capabilities,preferred_entry_id:value.preferred_entry_id,boards:rows},{settings:true});
}

// Reconcile the selected binding and every retained draft with one roster.
// A changed display name does not authorize a changed delivery identity.
export function adoptWorkspaceRoster(workspace,capabilities,{settings=false,activation,retain=false}={}){
  const selection=workspace.selectedBoard,previous=workspace.capabilities;
  workspace.capabilities=retain?Object.assign(previous,capabilities):capabilities;
  if(!selection&&!workspace.editorDrafts&&!workspace.picker)return workspace.capabilities;
  const targets=workspaceTargets(workspace);
  const virtual=workspace.boardSettings?.boards.find(row=>row.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  const current=workspace.entryId&&resolveRosterTarget(targets,workspace.entryId);
  if(activation&&activation===current?.entry_id)selection?.adoptActivatedTarget(current);
  if(settings||selection?.bound&&!current||capabilities.boards.length||capabilities.setup_status==='ready'||capabilities.has_hidden_boards)
    reconcileEditorDrafts(workspace,targets);
  const retained=selection?.bound??visibleConfiguredTargets(previous).find(row=>row.entry_id===workspace.entryId);
  if(workspace.entryId&&(!current||retained&&draftBinding(retained)!==draftBinding(current))){
    workspace.retireSelectedBoard();
    workspace.update();
  }else{
    if(selection?.bound&&current)selection.updateTarget(current);
    selection?.activeAdapter?.observeSettings(virtual,selection.watch);
    if(selection?.bound)workspace.update();
  }
  return workspace.capabilities;
}

function snapshotTarget(workspace,saved,verified){
  const snapshot=workspace?.notePlayground?.snapshot;
  const current=verified?.revision>(snapshot?.revision??-1)?verified:snapshot;
  if(saved&&!(current?.revision>saved.target_revision))return saved;
  if(current?.visible!==undefined)return {...saved,...noteBoardIdentity(current),visible:current.visible,target_revision:current.revision};
  return null;
}

export function virtualNoteTarget(workspace,verifiedFallback,{current}={}){
  if(workspace?.notePlayground?.available===false)return null;
  // Schedule revisions describe a separate journal. A Schedule target
  // supplies a fallback identity only and never competes with Current.
  const target=snapshotTarget(workspace,workspace?.boardSettings?.boards?.find(row=>row.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID),current);
  return target?.available===false||target?.visible===false?null:target??(verifiedFallback?noteBoardIdentity(verifiedFallback):null);
}

export function workspaceTargets(workspace,current,capabilities=workspace?.capabilities){
  return visibleConfiguredTargets(capabilities,virtualNoteTarget(workspace,null,{current}));
}

// Startup and card discovery share the same eligibility proof. A reviewed
// identity can choose an observer, never supply its Current or enable writes.
export function authorizedBoardTargets(capabilities,hass,current,workspace){
  if(hass?.user?.is_admin!==true||hass.connection?.connected===false)return [];
  return workspaceTargets(workspace,current,capabilities);
}

export function workspaceTarget(workspace,entry,product,current){
  const board=entry&&resolveRosterTarget(workspaceTargets(workspace,current),entry);
  return board&&(!product||(board.product??'Flagship')===product)?board:null;
}

// A retained adapter can outlive a selection. Only the selected entry in the
// current roster can supply actions, including while a new stream is opening.
export function selectedWorkspaceTarget(workspace){
  const {entryId,selectedBoard,notePlayground}=workspace;
  if(!entryId||selectedBoard?.bound&&selectedBoard.bound.entry_id!==entryId)return null;
  if(entryId===VIRTUAL_NOTE_WORKSPACE_TARGET_ID&&(!notePlayground?.canBrowse||notePlayground.snapshot?.visible!==true))return null;
  return workspaceTarget(workspace,entryId,selectedBoard?.bound?.product);
}

// Both Playgrounds share a config entry. Bind presentation to the device identifier.
function targetDevice(board,hass){
  return Object.values(hass?.devices||{}).find(row=>row.identifiers?.some(([domain,id])=>domain==='vestahome'&&id===board.entry_id));
}
export function boardDisplayName(board,hass){
  const device=targetDevice(board,hass);
  const override=typeof device?.name_by_user==='string'?device.name_by_user.trim():'';
  if(validBoardName(override))return override;
  const registered=typeof device?.name==='string'?device.name.trim():'';
  return validBoardName(registered)?registered:board.name;
}
function boardAreaId(board,hass){
  if(Object.hasOwn(board,'area_id'))return board.area_id;
  const device=targetDevice(board,hass);
  if(device||board.virtual)return device?.area_id;
  // An abbreviated registry may provide only the physical entry and room.
  const matches=Object.values(hass?.devices||{}).filter(row=>row.config_entries?.includes(board.entry_id));
  return matches.length===1&&!matches[0].identifiers?.length?matches[0].area_id:null;
}
export function boardRoom(board,hass){
  const room=document.createElement('span'),icon=document.createElement('ha-icon'),name=document.createElement('span');
  const area=hass?.areas?.[boardAreaId(board,hass)];
  room.className='board-identity-room';name.textContent=area?.name||T.noArea;
  icon.setAttribute('icon',area?.icon||'mdi:map-marker-outline');icon.setAttribute('aria-hidden','true');room.append(icon,name);return room;
}
export function boardIdentity(board,hass){
  const root=document.createElement('span'),brand=document.createElement('span'),body=document.createElement('span'),name=document.createElement('strong'),room=boardRoom(board,hass),details=document.createElement('span');
  const displayName=boardDisplayName(board,hass);
  brand.className='board-identity-bit';brand.dataset.finish=board.appearance||'Black';
  if(board.virtual===true)brand.dataset.virtual='true';
  brand.setAttribute('aria-hidden','true');const initial=([...(displayName||'').trim()][0]||'').toUpperCase();brand.textContent=/^[A-Z0-9!?@#$&()+\-=:;,.%/'"]$/.test(initial)?initial:'';
  root.className='board-identity';
  name.textContent=displayName;
  body.append(name,room);details.className='board-identity-details';details.textContent=`${board.product==='Note'?'Note':'Flagship'}\n${board.appearance||'Black'}`;
  root.append(brand,body,details);return root;
}
export function installBoardTargetPicker(select,hass,{rows,label,action=null,pickerClass='board-target-picker',optionsClass='board-target-options'}){
  // Group presentation only. The original roster still determines fallback and favorite selection.
  const physical=[],virtual=[];
  for(const row of rows)(row.virtual===true?virtual:physical).push(row);
  const groups=[{areas:physical},{areas:virtual,dividerBefore:physical.length>0}].filter(group=>group.areas.length);
  const picker=selectionPicker(select,{groups,label,action,
    renderItem:row=>row.entry_id?boardIdentity(row,hass):Object.assign(document.createElement('span'),{textContent:row.name})});
  picker.classList.add(pickerClass);
  if(optionsClass)picker.querySelector('.area-options').classList.add(optionsClass);
  select.after(picker);return picker;
}
export const boardIdentityStyles=`
  .board-identity{display:flex;align-items:center;gap:12px;min-width:0;flex:1;text-align:start;}
  .board-identity-bit{display:grid;place-items:center;box-sizing:border-box;flex:none;width:40px;height:40px;border:1px solid var(--vh-accent-color);border-radius:3px;background:var(--vh-bit-surface,linear-gradient(#303233 49%,#252728 49%));color:var(--vh-text-primary);font:500 26px/1 ui-monospace,monospace;}
  .board-identity-bit[data-finish="White"]{background:var(--vh-bit-white-surface,linear-gradient(#f7f6f0 49%,#ecebe5 49%));color:#202326;}
  .area-picker .board-identity-bit[data-virtual="true"]+span>strong,
  .board-identity-bit[data-virtual="true"]{color:var(--vh-virtual-identity-color,#18bcf2);}
  .board-identity>span:not(.board-identity-details):not(.board-identity-bit){display:grid;gap:4px;min-width:0;flex:1;}
  .board-identity strong{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600;}
  .board-identity-room{display:flex;align-items:center;gap:6px;min-height:20px;line-height:20px;color:var(--vh-text-secondary);font-weight:400;}
  .board-identity-room ha-icon{--mdc-icon-size:20px;display:inline-flex;align-items:center;justify-content:center;flex:0 0 20px;width:20px;height:20px;line-height:20px;color:var(--vh-text-accent);}
  .board-identity-details{flex:0 0 64px;width:64px;white-space:pre-line;text-align:start;color:var(--vh-text-secondary);font-weight:400;}
  :host .live-heading>.board-target-picker{--board-field-inset:0px;flex:0 1 360px;width:360px;max-width:calc(100% - 46px);min-width:0;margin:0;}
  .board-target-picker>.area-trigger{min-height:64px;}
  :host .area-picker .area-options.board-target-options button.area-option{padding:10px 12px;}
  .board-delete-review .board-delete-body{margin-inline-start:30px;}
  .board-delete-review .board-delete-body>p{margin:16px 0;}
  .board-delete-review .board-identity{margin:22px 0;padding:10px;border:1px solid var(--vh-accent-color);border-radius:6px;}
`;
