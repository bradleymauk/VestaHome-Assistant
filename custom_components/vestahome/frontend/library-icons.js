// Shared Library recovery glyph; names and accessibility help stay on controls.
export const LIBRARY_TRASH_PATH='M5 7L19 7M9 7L9 4 15 4 15 7M7 7L8 21 16 21 17 7M10 11L10 17M14 11L14 17';
export const LIBRARY_TRASH_ICON=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${LIBRARY_TRASH_PATH}"/></svg>`;
export const LIBRARY_EDIT_ICON='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 16l-1 5 5-1L21 7l-5-5zM14 4l6 6"/></svg>';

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
  for(const button of root?.querySelectorAll('[data-delete],[data-purge],[data-delete-selected],[data-purge-selected],[data-category-remove],[data-saved-action="delete"],[data-deleted-action="purge"],[data-context-action="delete"],[data-template-delete],[data-template-purge]')||[])
    trashButton(button,button.getAttribute('aria-label')||button.title||button.textContent,{iconOnly:button.dataset?.contextAction!=='delete'});
}
