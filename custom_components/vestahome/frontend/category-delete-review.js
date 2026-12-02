import {dialogChrome,confirmDialogOnEnter} from './dialog-chrome.js';
import {buttonFamily} from './button-families.js';
import {UI_LABELS} from './board-labels.js';

// Both category types use the same modal geometry and dismissal lifetime.
export function categoryDeleteReview(owner,title,help,choices,{purgeNames}={}){
  const dialog=document.createElement('dialog'),heading=document.createElement('h2'),description=document.createElement('p'),footer=document.createElement('footer');
  dialog.className='durable-library category-delete-review';dialog.setAttribute('aria-label',title);heading.textContent=title;description.textContent=help;description.className='text-primary';
  const buttons=choices.map(([label,value,family])=>{const button=buttonFamily(document.createElement('button'),family);button.type='button';if(family==='Primary')button.className='primary';if(family==='Destructive')button.className='danger';button.textContent=label;footer.append(button);return {button,value};});
  const cancel=buttonFamily(document.createElement('button'),'Secondary');cancel.type='button';cancel.textContent=UI_LABELS.Cancel;cancel.dataset.close='';
  dialog.append(heading,description);
  if(purgeNames){
    dialog.dataset.permanentDelete='';
    const names=document.createElement('ul');
    names.dataset.purgeNames='';
    names.tabIndex=0;
    for(const name of purgeNames){
      const row=document.createElement('li');
      row.textContent=name;
      names.append(row);
    }
    dialog.append(names);
    footer.insertBefore(cancel,buttons[0].button);
  }else footer.append(cancel);
  dialog.append(footer);owner.workspace.shadowRoot.append(dialog);dialogChrome(dialog,'[data-close]');owner.review=dialog;
  if(buttons.length===1)confirmDialogOnEnter(dialog,buttons[0].button);
  return new Promise(resolve=>{let settled=false;const finish=value=>{if(settled)return;settled=true;if(owner.review===dialog)owner.review=null;dialog.close();dialog.remove();resolve(value);};cancel.onclick=()=>finish(null);for(const row of buttons)row.button.onclick=()=>finish(row.value);dialog.oncancel=event=>{event.preventDefault();finish(null);};dialog.onclose=()=>finish(null);dialog.showModal();cancel.focus();});
}
