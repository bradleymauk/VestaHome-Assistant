import {BOARD_TEXT as T} from './board-management-text.js';
import {selectionPicker} from './area-picker.js';
import {noteBoardIdentity,validBoardName,VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from './note-board-settings.js';

export function visibleConfiguredTargets(capabilities,{includeNotes=true}={}){
  const boards=Array.isArray(capabilities?.boards)?capabilities.boards.filter(board=>board?.visible!==false):[];
  if(!includeNotes)return boards;
  const seen=new Set(boards.map(board=>board.entry_id));
  const notes=Array.isArray(capabilities?.note_boards)?capabilities.note_boards:[];
  return [...boards,...notes.filter(board=>{
    if(board?.product!=='Note'||board.visible===false||typeof board.entry_id!=='string'||!board.entry_id||seen.has(board.entry_id)||board.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID)return false;
    seen.add(board.entry_id);return true;
  })];
}

// Caller already filtered eligibility. Explicit deep links stay strict and
// virtual Note still needs its separate visibility read before selection.
export function fallbackTarget(targets,preferred,retained){
  return targets.find(board=>board.entry_id===preferred)
    ||targets.find(board=>board.entry_id===retained)||targets.find(board=>!board.virtual)||targets[0];
}

// The reviewed Settings rows carry current routing even after an initially hidden
// target is shown. Never reuse a binding from a previous picker or a selected frame.
export function applyWorkspaceTargets(workspace,value){
  const rows=value.boards.filter(row=>row.available&&row.visible!==false&&row.entry_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID)
    .map(row=>Object.fromEntries(['entry_id','name','product','virtual','appearance','area_id','special_bit','shared_board','publication_mode']
      .filter(key=>Object.hasOwn(row,key)).map(key=>[key,row[key]])));
  workspace.boardSettings=value;
  workspace.capabilities={...workspace.capabilities,preferred_entry_id:value.preferred_entry_id,
    boards:rows.filter(row=>row.product!=='Note'),note_boards:rows.filter(row=>row.product==='Note')};
  return workspace.capabilities;
}

// A verified roster supersedes Current immediately, even while a dialog owns
// the picker. Retire the background Flagship stream too when Note is active.
export function reconcileEditorTarget(workspace,previous,settings){
  const note=workspace.notePlayground,capabilities=workspace.capabilities;
  const targets=visibleConfiguredTargets(capabilities);
  const retained=workspace.entryId;
  const before=previous?.boards?.find(row=>row.entry_id===retained);
  const after=targets.find(row=>row.entry_id===retained&&row.product!=='Note');
  const lostFlagship=retained&&(!after||before&&(before.shared_board!==after.shared_board
    ||Boolean(before.virtual)!==Boolean(after.virtual)));
  const virtual=settings?.boards.find(row=>row.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  const physical=note?.physicalTarget;
  const notes=targets.filter(row=>row.product==='Note');
  note?.retainPhysicalDrafts?.(notes);
  const lostNote=note?.active&&(physical
    ?!note.updatePhysicalTarget(notes.find(row=>row.entry_id===physical.entry_id))
    :settings&&(!virtual?.available||virtual.visible===false));
  if(lostFlagship||lostNote){
    workspace.entryId=null;
    workspace.session?.retireTarget();
    if(lostNote)workspace.leaveNotePlayground();
    else if(!note?.active){
      workspace.publicationReview?.close();
      workspace.stopPreview?.();
      workspace.stopCurrentMotion?.();
      workspace.startCurrentMotion?.();
    }
    workspace.update();
  }
  if(!lostNote){
    note?.observeSettings?.(virtual,workspace.noteCurrentWatch);
    if(physical)workspace.syncNotePlayground();
  }
}

export function virtualNoteTarget(workspace,verifiedFallback){
  const note=workspace?.notePlayground;
  if(note?.available===false)return null;
  const saved=workspace?.boardSettings?.boards?.find(row=>row.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  const current=note?.physicalTarget?null:note?.snapshot;
  if(saved&&(!current||!(current.revision>saved.target_revision)))return saved.visible===false||saved.available===false?null:saved;
  if(current?.visible===false)return null;
  if(current?.visible===true)return noteBoardIdentity(current);
  return verifiedFallback?noteBoardIdentity(verifiedFallback):null;
}

export function workspaceTargets(workspace){
  const targets=visibleConfiguredTargets(workspace.capabilities);
  const virtual=virtualNoteTarget(workspace);
  if(virtual)targets.push(virtual);
  return targets;
}

export function workspaceTarget(workspace,entry,product){
  const matches=workspaceTargets(workspace).filter(row=>row.entry_id===entry&&(row.product??'Flagship')===product);
  return matches.length===1?matches[0]:null;
}

// Both Playgrounds share a config entry. Bind presentation to the device identifier.
function targetDevice(board,hass){
  const target=board.entry_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:board.entry_id;
  return Object.values(hass?.devices||{}).find(row=>row.identifiers?.some(([domain,id])=>domain==='vestahome'&&id===target));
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
  const picker=selectionPicker(select,{groups:[{areas:rows}],label,action,
    renderItem:row=>row.entry_id?boardIdentity(row,hass):Object.assign(document.createElement('span'),{textContent:row.name})});
  picker.classList.add(pickerClass);
  if(optionsClass)picker.querySelector('.area-options').classList.add(optionsClass);
  select.after(picker);return picker;
}
export const boardIdentityStyles=`
  .board-identity{display:flex;align-items:center;gap:12px;min-width:0;flex:1;text-align:start;}
  .board-identity-bit{display:grid;place-items:center;box-sizing:border-box;flex:none;width:40px;height:40px;border:1px solid var(--vh-accent-color);border-radius:3px;background:var(--vh-bit-surface,linear-gradient(#303233 49%,#252728 49%));color:var(--vh-text-primary);font:500 26px/1 ui-monospace,monospace;}
  .board-identity-bit[data-finish="White"]{background:var(--vh-bit-white-surface,linear-gradient(#f7f6f0 49%,#ecebe5 49%));color:#202326;}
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
