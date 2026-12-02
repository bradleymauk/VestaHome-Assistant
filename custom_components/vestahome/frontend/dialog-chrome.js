import {UI_LABELS} from './board-labels.js';

const saveFeedbacks=new WeakMap();
// Native disabled buttons lose focus during an asynchronous read. Restore only
// that vacated focus, never a newer editor, external control or dialog choice.
export function restoreActionFocus(root,button,wasFocused){
  const document=button?.ownerDocument;
  if(!wasFocused||!button?.isConnected||button.disabled||root.activeElement||!document)return;
  if(document.activeElement!==document.body&&document.activeElement!==root.host)return;
  button.focus();
}

// Change only overlaid paint, never the label's measured size or commit outcome.
export function savedFeedback(button,{label:feedbackLabel='Saved'}={}){
  if(!button?.isConnected)return Promise.resolve();
  saveFeedbacks.get(button)?.();
  const label=button.getAttribute('aria-label'),dialog=button.closest('dialog');button.dataset.savedFeedback='';button.setAttribute('aria-label',feedbackLabel);
  return new Promise(resolve=>{let timer;const clear=()=>{clearTimeout(timer);dialog?.removeEventListener('close',clear);if(saveFeedbacks.get(button)===clear){saveFeedbacks.delete(button);delete button.dataset.savedFeedback;if(label===null)button.removeAttribute('aria-label');else button.setAttribute('aria-label',label);}resolve();};saveFeedbacks.set(button,clear);dialog?.addEventListener('close',clear,{once:true});timer=setTimeout(clear,1000);});
}

const escapeDialogs=new WeakSet();
const confirmDialogs=new WeakSet();

// Enter confirms only this open review; retained actions still own admission.
// Consume auto-repeat so it cannot submit a subsequent review.
export function confirmDialogOnEnter(dialog,selector='[data-confirm]'){
  if(confirmDialogs.has(dialog))return;
  confirmDialogs.add(dialog);
  dialog.addEventListener('keydown',event=>{
    if(event.key!=='Enter'||event.defaultPrevented||event.isComposing||event.keyCode===229||event.ctrlKey||event.metaKey||event.altKey||event.shiftKey||!dialog.open||event.composedPath().find(node=>node instanceof HTMLDialogElement)!==dialog||event.target.closest?.('button,a[href],input,textarea,select,summary,[role="button"],[contenteditable]:not([contenteditable="false"])'))return;
    const button=typeof selector==='string'?dialog.querySelector(selector):selector;
    if(!button||button.hidden)return;
    event.preventDefault();event.stopPropagation();
    if(!event.repeat&&!button.disabled)button.click();
  });
}

export function dismissDialogOnEscape(dialog,canDismiss=()=>true) {
  if(escapeDialogs.has(dialog))return;
  escapeDialogs.add(dialog);
  dialog.addEventListener('keydown',event=>{
    if(event.key!=='Escape'||event.defaultPrevented||event.isComposing||!dialog.open||
      event.composedPath().find(node=>node instanceof HTMLDialogElement)!==dialog)return;
    event.preventDefault();event.stopPropagation();
    if(event.repeat||!canDismiss()||dialog.getAttribute('closedby')==='none')return;
    if(typeof dialog.requestClose==='function')dialog.requestClose();
    else if(dialog.dispatchEvent(new Event('cancel',{cancelable:true})))dialog.close();
  });
}

// One dismissal surface; delegate to the existing Cancel/Close owner, never submit.
export function dialogChrome(dialog,selector='[data-close]') {
  dismissDialogOnEscape(dialog,()=>![...dialog.querySelectorAll(selector)].find(control=>control.closest('dialog')===dialog)?.disabled);
  if(dialog.querySelector(':scope > .dialog-titlebar [data-dialog-dismiss]'))return;
  const original=[...dialog.querySelectorAll(selector)].find(control=>control.closest('dialog')===dialog),title=dialog.querySelector(':scope > h2');
  if(!original||!title)return;
  const header=document.createElement('div');header.className='dialog-titlebar';
  title.before(header);header.append(title);
  const metadata=dialog.querySelector(':scope > [data-dialog-header-meta]');if(metadata)header.append(metadata);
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

// Cancel only an idle inline draft; clicks inside its row and admitted work keep ownership.
export function dismissRowEditOnOutsidePointer(scope,{row,blocked,cancel}) {
  const handler=event=>{const current=row();if(current&&!blocked()&&!current.contains(event.target))cancel();};
  scope.addEventListener('pointerdown',handler,true);
  return ()=>scope.removeEventListener('pointerdown',handler,true);
}
