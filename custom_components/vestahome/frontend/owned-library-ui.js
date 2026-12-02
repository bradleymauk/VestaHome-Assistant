import {dialogChrome,confirmDialogOnEnter} from './dialog-chrome.js';
import {BOARD_LABELS,UI_LABELS,permanentBoardDeletePrompt} from './board-labels.js';

// Explicit user intent can cover an ordinary prepared warning, never a
// destructive purge, a different descriptor or an unknown original outcome.
export function acceptsPreparedOwnedIntent(client,descriptor,acceptImmediateIntent){
  const accepted=client.pending?.owned===true&&client.pending.phase==='prepared'
    &&client.pending.descriptor===descriptor&&Object.isFrozen(descriptor)
    &&!['purge','purge_original','purge_selected','rotation_purge','rotation_purge_selected'].includes(descriptor.command);
  if(accepted)acceptImmediateIntent?.();return accepted;
}

// A production confirmation view over the retained v2 writer. It never grants
// permissions, invents retries, or replaces the normal Library rows/editors.
export function installOwnedLibraryWrites(panel){
  const q=(root,selector)=>root.querySelector(selector),dialog=document.createElement('dialog');
  dialog.className='durable-library owned-library-review';dialog.setAttribute('aria-label','Review Shared Library change');
  dialog.innerHTML='<h2>Review Shared Library change</h2><div data-save-fields hidden></div><div class="save-review-action"><p data-summary></p><button data-save-confirm class="primary" hidden>confirm change</button></div><p data-before-label hidden>Current saved board</p><div class="board" data-before hidden></div><p data-after-label hidden>New board content</p><div class="board" data-after hidden></div><div data-current-review hidden></div><footer><button data-close>cancel</button><button data-submit class="primary">confirm change</button></footer>';
  const style=document.createElement('style');style.textContent='dialog.owned-library-review{width:min(680px,calc(100% - 40px));max-width:680px}.owned-library-review [data-current-review] details{padding:8px 0}.owned-library-review summary{cursor:pointer}.owned-library-review [data-current-review] .board{margin-top:8px}';panel.workspace.shadowRoot.append(style);
  panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
  confirmDialogOnEnter(dialog,'[data-save-confirm]:not([hidden]),[data-submit]:not([hidden]):not([data-explicit-review])');
  const names=document.createElement('ul'),submit=q(dialog,'[data-submit]');
  q(dialog,'[data-summary]').after(names);
  names.dataset.purgeNames='';
  names.tabIndex=0;
  let settle=null;
  const finish=value=>{const resolve=settle;settle=null;if(dialog.open)dialog.close();for(const selector of ['[data-before]','[data-after]','[data-current-review]','[data-save-fields]'])q(dialog,selector).replaceChildren();q(dialog,'[data-summary]').textContent='';resolve?.(value);};
  q(dialog,'[data-close]').onclick=()=>finish(false);dialog.addEventListener('cancel',event=>{event.preventDefault();finish(false);});dialog.addEventListener('close',()=>{if(!dialog.open)finish(false);});

  submit.onclick=()=>{if(dialog.open&&settle)finish(true);};
  q(dialog,'[data-save-confirm]').onclick=()=>submit.click();
  const show=(summary,before=null,after=null,acknowledge=false,items=[],purgeNames=[],saveFields=null)=>{
    finish(false);q(dialog,'[data-summary]').textContent=summary;
    const purge=purgeNames.length>0,heading=purge?BOARD_LABELS.DeleteManageItemsConfirmationTitle:'Review Shared Library change';
    const saving=saveFields!==null;
    dialog.toggleAttribute('data-save-review',saving);
    dialog.toggleAttribute('data-permanent-delete',purge);dialog.setAttribute('aria-label',saving?UI_LABELS.SaveBoardHeading:heading);q(dialog,'h2').textContent=saving?UI_LABELS.SaveBoardHeading:heading;
    const fields=q(dialog,'[data-save-fields]');fields.replaceChildren();fields.hidden=!saving;
    if(saving){
      const help=document.createElement('p');help.textContent='Save to the connected Shared Library. Nothing is published.';fields.append(help);
      for(const [title,value]of [[UI_LABELS.SaveMessageNamePlaceholder,saveFields.name],[UI_LABELS.Category,saveFields.category]]){const label=document.createElement('label'),input=document.createElement('input');label.textContent=title;input.value=value;input.disabled=true;input.setAttribute('aria-label',title);label.append(input);fields.append(label);}
      const privacy=document.createElement('label'),check=document.createElement('input'),categoryRow=document.createElement('div');privacy.className='save-review-private';check.type='checkbox';check.checked=saveFields.private===true;check.disabled=true;privacy.append(check,document.createTextNode('Private'));categoryRow.className='save-review-category-row';categoryRow.append(fields.lastElementChild,privacy);fields.append(categoryRow);
    }
    q(dialog,'[data-save-confirm]').hidden=!saving;q(dialog,'[data-save-confirm]').disabled=false;submit.hidden=saving;
    names.hidden=!purge;names.replaceChildren(...purgeNames.map(name=>{const item=document.createElement('li');item.textContent=name;return item;}));
    submit.toggleAttribute('data-explicit-review',acknowledge);
    submit.textContent=purge?'confirm':acknowledge?'acknowledge unknown outcome':'confirm change';submit.disabled=false;
    for(const [selector,message] of [['[data-before]',before],['[data-after]',after]]){const host=q(dialog,selector);host.hidden=!message;host.replaceChildren();if(message)panel.board(host,message);}
    q(dialog,'[data-before-label]').hidden=!saving||!before;q(dialog,'[data-after-label]').hidden=!saving||!after;
    const current=q(dialog,'[data-current-review]');current.replaceChildren();current.hidden=!acknowledge;
    for(const item of items){const row=document.createElement('details'),title=document.createElement('summary'),preview=document.createElement('div');title.textContent=`${item.name} · ${item.trashed||item.hidden||item.purged?'Deleted':'Saved'}`;preview.className='board';row.append(title,preview);row.addEventListener('toggle',()=>{if(row.open&&!preview.childElementCount)panel.board(preview,item.message);});current.append(row);}
    dialog.showModal();q(dialog,'[data-close]').focus();return new Promise(resolve=>{settle=resolve;});
  };
  panel.client.nameKey=value=>panel.names.key(value);
  panel.client.confirmOwnedChange=(descriptor,acceptImmediateIntent)=>{
    if(panel.bulkSequence?.confirms(descriptor))return Promise.resolve(true);
    const args=descriptor.arguments,identity=args.identity??args.review?.original_id;
    const target=panel.target?.id===identity?panel.target:panel.selected?.id===identity?panel.selected:null;
    if(['rotation_purge','rotation_purge_selected'].includes(descriptor.command)){
      const labels=(args.targets??[{identity}]).map(row=>panel.recordRotations?.catalog?.entries.find(entry=>entry.id===row.identity)?.name??'Selected rotation');
      return show(`Delete the ${labels.length} selected rotation${labels.length===1?'':'s'}? This cannot be undone.`,null,null,false,[],labels);
    }
    if(['purge','purge_original','purge_selected'].includes(descriptor.command)){
      const ids=Array.isArray(args.identities)?args.identities:[identity];
      const labels=ids.map(id=>panel.pageEntries?.find(entry=>entry.id===id)?.name??(target?.id===id?target?.name:null)??'Selected board');
      return show(permanentBoardDeletePrompt(labels.length),null,null,false,[],labels);
    }
    // The initiating Save/Move/Edit action owns this exact frozen intent. The
    // writer still binds consent to its current reservation, rechecks authority
    // and verifies the original receipt; no unknown outcome is approved here.
    return Promise.resolve(acceptsPreparedOwnedIntent(panel.client,descriptor,acceptImmediateIntent));
  };
  const reviewButtons=[];
  for(const host of [panel.save,panel.overwrite,panel.library,panel.purge,panel.edit,panel.categoryCreate,panel.categoryEdit,panel.categoryDelete]){
    const button=document.createElement('button');button.type='button';button.textContent='review current Library';button.dataset.ownedAcknowledge='';q(host,'.outcome').append(button);reviewButtons.push(button);
    button.onclick=()=>panel.run(host,async valid=>{
      const review=await panel.client.ownedWriter.review();valid();
      if(!await show(`Review ${review.boards} currently visible boards below. The original outcome remains unknown. Acknowledge only after reviewing the current Library; this will not resend the action.`,null,null,true,review.items))return;
      valid();await panel.client.ownedWriter.acknowledge(review);valid();q(host,'[data-status]').textContent='';
    });
  }
  return {
    cancel(){finish(false);},
    sync(){
      for(const button of reviewButtons){button.hidden=!panel.client.pending?.owned||panel.client.pending.phase!=='unknown';button.disabled=panel.working;}
    },
  };
}
