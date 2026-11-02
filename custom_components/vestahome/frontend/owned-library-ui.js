import {dialogChrome} from './dialog-chrome.js';

// A production confirmation view over the retained v2 writer. It never grants
// permissions, invents retries, or replaces the normal Library rows/editors.
export function installOwnedLibraryWrites(panel){
  const q=(root,selector)=>root.querySelector(selector),dialog=document.createElement('dialog');
  dialog.className='durable-library owned-library-review';dialog.setAttribute('aria-label','Review Shared Library change');
  dialog.innerHTML='<h2>Review Shared Library change</h2><p data-summary></p><div class="board" data-before hidden></div><div class="board" data-after hidden></div><div data-current-review hidden></div><label class="owned-confirm"><input type="checkbox" data-confirm>I reviewed this specific change.</label><footer><button data-close>cancel</button><button data-submit class="primary" disabled>confirm change</button></footer>';
  const style=document.createElement('style');style.textContent='dialog.owned-library-review{width:min(680px,calc(100% - 40px));max-width:680px}.owned-library-review .owned-confirm{display:flex;gap:8px;align-items:center}.owned-library-review [data-confirm]{width:auto}.owned-library-review [data-current-review] details{padding:8px 0}.owned-library-review summary{cursor:pointer}.owned-library-review [data-current-review] .board{margin-top:8px}';panel.workspace.shadowRoot.append(style);
  panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
  let settle=null;
  const finish=value=>{const resolve=settle;settle=null;if(dialog.open)dialog.close();resolve?.(value);};
  q(dialog,'[data-close]').onclick=()=>finish(false);dialog.addEventListener('cancel',event=>{event.preventDefault();finish(false);});dialog.addEventListener('close',()=>{if(!dialog.open)finish(false);});
  q(dialog,'[data-confirm]').onchange=()=>{q(dialog,'[data-submit]').disabled=!q(dialog,'[data-confirm]').checked;};
  q(dialog,'[data-submit]').onclick=()=>{if(q(dialog,'[data-confirm]').checked)finish(true);};
  const show=(summary,before=null,after=null,acknowledge=false,items=[])=>{
    finish(false);q(dialog,'[data-summary]').textContent=summary;q(dialog,'[data-confirm]').checked=false;q(dialog,'[data-submit]').disabled=true;
    q(dialog,'[data-submit]').textContent=acknowledge?'acknowledge unknown outcome':'confirm change';
    for(const [selector,message] of [['[data-before]',before],['[data-after]',after]]){const host=q(dialog,selector);host.hidden=!message;host.replaceChildren();if(message)panel.board(host,message);}
    const current=q(dialog,'[data-current-review]');current.replaceChildren();current.hidden=!acknowledge;
    for(const item of items){const row=document.createElement('details'),title=document.createElement('summary'),preview=document.createElement('div');title.textContent=`${item.name} · ${item.trashed||item.hidden||item.purged?'Deleted':'Saved'}`;preview.className='board';row.append(title,preview);row.addEventListener('toggle',()=>{if(row.open&&!preview.childElementCount)panel.board(preview,item.message);});current.append(row);}
    dialog.showModal();q(dialog,'[data-close]').focus();return new Promise(resolve=>{settle=resolve;});
  };
  panel.client.nameKey=value=>panel.names.key(value);
  panel.client.confirmOwnedChange=descriptor=>{
    const args=descriptor.arguments,identity=args.identity??args.review?.original_id;
    const target=panel.target?.id===identity?panel.target:panel.selected?.id===identity?panel.selected:null;
    const name=target?.name??args.name??'the selected shared or bundled board';
    return show(`This changes ${name} for everyone who can access it. Review and confirm this prepared change.`,args.review?.message??target?.message??null,args.message??null);
  };
  const copy=document.createElement('button');copy.type='button';copy.dataset.ownedCopy='';copy.textContent='save a copy';
  const load=q(panel.library,'[data-load]');load.before(copy);
  copy.onclick=()=>{
    if(copy.disabled||!panel.client.owned||!panel.selected)return;
    const source=structuredClone(panel.selected);panel.openSave();panel.ownedCopySource=source;
    panel.capture.message=structuredClone(source.message);q(panel.save,'[data-library-name]').value=source.name+' copy';panel.buttons();
  };
  const reviewButtons=[];
  for(const host of [panel.save,panel.overwrite,panel.library,panel.purge,panel.edit,panel.categoryCreate,panel.categoryEdit,panel.categoryDelete]){
    const button=document.createElement('button');button.type='button';button.textContent='review current Library';button.dataset.ownedAcknowledge='';q(host,'.outcome').append(button);reviewButtons.push(button);
    button.onclick=()=>panel.run(host,async valid=>{
      const review=await panel.client.ownedWriter.review();valid();
      if(!await show(`Review ${review.boards} currently visible boards below. The original outcome remains unknown. Acknowledge only after reviewing the current Library; this will not resend the action.`,null,null,true,review.items))return;
      valid();await panel.client.ownedWriter.acknowledge(review);valid();q(host,'[data-status]').textContent='Unknown original acknowledged after a fresh Library review. Nothing was resent.';
    });
  }
  return {
    cancel(){finish(false);},
    sync(){
      copy.hidden=!panel.client.owned;copy.disabled=panel.working||panel.client.unresolved||!panel.selected||panel.view==='deleted';
      for(const button of reviewButtons){button.hidden=!panel.client.pending?.owned||panel.client.pending.phase!=='unknown';button.disabled=panel.working;}
    },
  };
}
