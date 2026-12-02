import {BOARD_TEXT as T} from './board-management-text.js';
import {selectionPicker} from './area-picker.js';

// Public native metadata only; never inspect a connection credential.
export function boardDisplayName(board,hass){
  if(board.virtual===true)return 'Playground Assistant';
  const device=Object.values(hass?.devices||{}).find(row=>row.identifiers?.some(([domain,id])=>domain==='vestahome'&&id===board.entry_id));
  const override=typeof device?.name_by_user==='string'?device.name_by_user.trim():'';
  return override&&override.length<=256?override:board.name;
}
export function boardRoom(board,hass){
  const room=document.createElement('span'),icon=document.createElement('ha-icon'),name=document.createElement('span');
  const device=Object.values(hass?.devices||{}).find(row=>row.config_entries?.includes(board.entry_id));
  const areaId=Object.hasOwn(board,'area_id')?board.area_id:device?.area_id,area=hass?.areas?.[areaId];
  room.className='board-identity-room';name.textContent=area?.name||T.noArea;
  icon.setAttribute('icon',area?.icon||'mdi:map-marker-outline');icon.setAttribute('aria-hidden','true');room.append(icon,name);return room;
}
export function boardIdentity(board,hass){
  const root=document.createElement('span'),brand=document.createElement('span'),body=document.createElement('span'),name=document.createElement('strong'),room=boardRoom(board,hass),details=document.createElement('span');
  const displayName=boardDisplayName(board,hass);
  brand.className='board-identity-bit';brand.dataset.finish=board.appearance||'Black';brand.setAttribute('aria-hidden','true');const initial=([...(displayName||'').trim()][0]||'').toUpperCase();brand.textContent=/^[A-Z0-9!?@#$&()+\-=:;,.%/'"]$/.test(initial)?initial:'';
  root.className='board-identity';
  name.textContent=displayName;
  body.append(name,room);details.className='board-identity-details';details.textContent=`${board.virtual?'Virtual':'Flagship'}\n${board.appearance||'Black'}`;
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
