import {UI_LABELS} from './board-labels.js';

// Rehost the existing action. Its screen keeps read admission, failure state,
// busy fencing and synchronization; this menu never starts a second refresh.
export function installRecoveryRefresh(action,host,{label=UI_LABELS.DiagnosticsRefresh,isNeeded=()=>false}={}){
  // Retain the caller's read action; Refresh no longer has a title-bar menu.
  const row=document.createElement('div');row.className='screen-recovery-actions';action.textContent=label;action.removeAttribute('role');row.append(action);host.insertBefore(row,host.children[0]||null);
  const sync=()=>{row.hidden=!isNeeded();action.hidden=row.hidden;};sync();return {sync};
}

// Settings retain one conditional read action in the fixed footer. Only message
// text may scroll; an actionable control must never enter that scroll container.
export function installSettingsRefresh(action,host,isNeeded){
  action.dataset.settingsRefresh='';host.append(action);
  const sync=()=>{action.hidden=!isNeeded();};sync();return {sync};
}
