import {actionIcon} from './action-icons.js';
// Shared Library recovery glyph; names and accessibility help stay on controls.
export const LIBRARY_TRASH_PATH='M5 7L19 7M9 7L9 4 15 4 15 7M7 7L8 21 16 21 17 7M10 11L10 17M14 11L14 17';
export const LIBRARY_TRASH_ICON=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${LIBRARY_TRASH_PATH}"/></svg>`;
export const LIBRARY_EDIT_ICON='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 16l-1 5 5-1L21 7l-5-5zM14 4l6 6"/></svg>';
export const LIBRARY_SAVE_ICON=actionIcon('save');
export const LIBRARY_COPY_ICON='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 8H21V21H8ZM3 16V3H16"/></svg>';
export function cancelPublishButton(button,label,{iconOnly=true}={}){
  button.classList.add('delete-button');button.title=label;button.setAttribute('aria-label',label);
  button.setAttribute('data-icon-only',String(iconOnly));button.innerHTML=actionIcon('cancelPublish');
  if(!iconOnly){const text=document.createElement('span');text.textContent=label;button.append(text);}
  return button;
}
// Shared WPF Theme.Buttons source-editor geometries; presentation only.
const sourceEditorPaths=Object.freeze({
  format:'M5,6 L19,6 M5,12 L15,12 M5,18 L19,18 M2,6 L2,6 M2,12 L2,12 M2,18 L2,18',
  compact:'M5,7 L19,7 M5,12 L15,12 M5,17 L19,17 M2,7 L2,7 M2,12 L2,12 M2,17 L2,17',
  repair:'M14,4 A5,5 0 0 0 8,10 L3,15 9,21 14,16 A5,5 0 0 0 20,10 L16,12 12,8 Z M5,17 L7,19',
  undo:'M9,7 L4,12 9,17 M5,12 L14,12 A6,6 0 0 1 20,18',
  redo:'M15,7 L20,12 15,17 M19,12 L10,12 A6,6 0 0 0 4,18',
});
export function sourceEditorIcon(action){if(!Object.hasOwn(sourceEditorPaths,action))throw new TypeError('Unknown source action.');return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${sourceEditorPaths[action]}"/></svg>`;}
export const LIBRARY_BUNDLED_ICON='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="1" y="1" width="22" height="22" rx="3" fill="var(--vh-surface-inset)" stroke="var(--vh-text-accent)" stroke-width="1.2"/><path d="M7 7l5 11 5-11" fill="none" stroke="var(--vh-text-primary)" stroke-width="2"/></svg>';
const boardStatusIcons = {
  private: ['private', '<path fill="currentColor" d="M12 2 3 6v5c0 5 3.6 9.2 9 11 5.4-1.8 9-6 9-11V6z"/>'],
  synced: ['synced with VestaHome Assistant', '<path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="m4 12 5 5L20 6"/>'],
  pending: ['sync pending', '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/><path fill="none" stroke="currentColor" stroke-width="2" d="M12 6v6l4 2"/>'],
};
export function boardStatusBadge(state) {
  const [label, glyph] = boardStatusIcons[state];
  const badge = document.createElement('span');
  badge.dataset.boardStatus = state;
  badge.setAttribute('role', 'img');
  badge.setAttribute('aria-label', label);
  badge.title = label;
  badge.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">' + glyph + '</svg>';
  return badge;
}
export const boardStatusStyles=`
  [data-board-status="synced"]{color:var(--vh-library-sync-color,#18bcf2);}
  [data-board-status="pending"]{color:var(--vh-text-secondary);}
`;

// A pending command can replace a badge independently of the retained row.
// Compare the rendered states so returning to a verified page repairs stale badges.
export function paintBoardStatuses(host,{isPrivate,synced,pending=false},...after){
  const states=[];
  if(isPrivate)states.push('private');
  if(synced)states.push(pending?'pending':'synced');
  if(host.children.length===states.length+after.length&&
    states.every((state,index)=>host.children[index].dataset.boardStatus===state)&&
    after.every((node,index)=>host.children[states.length+index]===node))return;
  host.replaceChildren(...states.map(boardStatusBadge),...after);
}
// Shared WPF Theme.Inputs disclosure: 18-DIP circle and centered 4-by-8 chevron.
export const LIBRARY_EXPANDER_ICON='<svg class="settings-category-expander-icon" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="8.5"/><path d="M7 5l4 4-4 4"/></svg>';

// Symmetric vector geometry avoids font-baseline offsets in carousel buttons.
export function libraryChevron(direction){
  const path=direction==='down'?'M6 9l6 6 6-6':direction<0?'M15 6l-6 6 6 6':'M9 6l6 6-6 6';
  return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
}

export function bundledMark({label=false}={}) {
  const mark=document.createElement('span');mark.className=label?'bundled-row-label':'bundled-badge';
  mark.setAttribute('aria-label','Bundled board');mark.title='bundled';mark.innerHTML=LIBRARY_BUNDLED_ICON;
  if(label){const text=document.createElement('span');text.textContent='bundled';mark.append(text);}
  return mark;
}

export function editButton(button,label) {
  button.classList.add('edit-button');button.title=label;button.setAttribute('aria-label',label);
  button.innerHTML=LIBRARY_EDIT_ICON;
  return button;
}

// Preserve contextual accessible names; confirmations retain their explicit wording.
export function trashButton(button,label,{iconOnly=true}={}) {
  button.setAttribute('data-icon-only',String(iconOnly));
  button.classList.add('delete-button');button.title=label;button.setAttribute('aria-label',label);
  button.innerHTML=LIBRARY_TRASH_ICON;
  if(!iconOnly){const text=document.createElement('span');text.textContent=label;button.append(text);}
  return button;
}

export function libraryTrashButtons(root) {
  for(const button of root?.querySelectorAll('[data-delete],[data-purge],[data-delete-selected],[data-purge-selected],[data-category-remove],[data-saved-action="delete"],[data-deleted-action="purge"],[data-template-delete],[data-template-purge]')||[])
    trashButton(button,button.getAttribute('aria-label')||button.title||button.textContent,{iconOnly:true});
}
