import {UI_LABELS} from './shared-labels.js';

// One dismissal surface; delegate to the existing Cancel/Close owner, never submit.
export function dialogChrome(dialog,selector='[data-close]') {
  if(dialog.querySelector(':scope > .dialog-titlebar [data-dialog-dismiss]'))return;
  const original=[...dialog.querySelectorAll(selector)].find(control=>control.closest('dialog')===dialog),title=dialog.querySelector(':scope > h2');
  if(!original||!title)return;
  const header=document.createElement('div');header.className='dialog-titlebar';
  title.before(header);header.append(title);
  const move=original.textContent.trim().toLowerCase()==='close',close=move?original:document.createElement('button');
  if(original.textContent.trim().toLowerCase()==='cancel')original.textContent=UI_LABELS.Cancel;
  close.hidden=false;close.type='button';close.dataset.dialogDismiss='';close.title=UI_LABELS.Close;close.setAttribute('aria-label',UI_LABELS.Close);
  close.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  if(!move)close.onclick=()=>{if(!original.disabled)original.click();};
  header.append(close);syncDialogChrome(dialog,selector);
}

export function syncDialogChrome(dialog,selector='[data-close]') {
  const close=dialog.querySelector(':scope > .dialog-titlebar [data-dialog-dismiss]'),original=[...dialog.querySelectorAll(selector)].find(control=>control.closest('dialog')===dialog);
  if(close&&original&&close!==original)close.disabled=original.disabled;
}
