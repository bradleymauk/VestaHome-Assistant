import {libraryRecoveryClient} from './record-read-scope.js';
import {dialogChrome,confirmDialogOnEnter} from './dialog-chrome.js';
import {BOARD_LABELS,UI_LABELS,OVERWRITE_PREVIOUS_CONTENTS,savedBoardDeletePrompt,permanentBoardDeletePrompt,permanentRotationDeletePrompt} from './board-labels.js';
import {libraryError} from './library-client.js';
import {ownsPreparedReview} from './owned-library-writer.js';

export function unknownLibraryOriginal(client){
  const original=client.pending;
  return original?.owned&&original.phase==='unknown'?original:null;
}

// Explicit user intent can cover an ordinary prepared warning, never a
// destructive purge, a different descriptor or an unknown original outcome.
export function acceptsPreparedOwnedIntent(client,descriptor,acceptImmediateIntent){
  const accepted=ownsPreparedReview(client,descriptor)
    &&!['delete','delete_selected','purge','purge_original','purge_selected','rotation_purge','rotation_purge_selected'].includes(descriptor.command);
  if(accepted)acceptImmediateIntent?.();return accepted;
}

export function createOwnedLibraryConsent(client,{sequence,boardName,rotationName,confirmPurge,confirmDelete}){
  return (descriptor,acceptImmediateIntent)=>{
    const active=sequence();
    if(active?.client===client&&active.confirms(descriptor))return Promise.resolve(true);
    const {command,arguments:args}=descriptor,identity=args.identity??args.review?.original_id;
    if(command==='delete'){
      const name=ownsPreparedReview(client,descriptor)&&boardName(identity,args.revision);
      return name?confirmDelete(name):Promise.resolve(false);
    }
    if(['rotation_purge','rotation_purge_selected'].includes(command)){
      const names=(args.targets??[{identity}]).map(row=>rotationName(row.identity)??'Selected rotation');
      return confirmPurge(names,'rotation');
    }
    if(['purge','purge_original','purge_selected'].includes(command)){
      const names=(args.identities??[identity]).map(id=>boardName(id)??'Selected board');
      return confirmPurge(names,'board');
    }
    return Promise.resolve(acceptsPreparedOwnedIntent(client,descriptor,acceptImmediateIntent));
  };
}

// A production confirmation view over the retained v2 writer. It never grants
// permissions, invents retries, or replaces the normal Library rows/editors.
export function installOwnedLibraryWrites(panel){
  const q=(root,selector)=>root.querySelector(selector),dialog=document.createElement('dialog');
  dialog.className='durable-library owned-library-review';dialog.setAttribute('aria-label','Review Shared Library change');
  dialog.innerHTML='<h2>Review Shared Library change</h2><div data-save-fields hidden></div><div class="save-review-action"><p data-summary></p><button data-save-confirm class="primary" hidden>confirm change</button></div><p data-overwrite-help hidden></p><p data-before-label hidden>Current saved board</p><div class="board" data-before hidden></div><p data-after-label hidden>New board content</p><div class="board" data-after hidden></div><div data-current-review hidden></div><footer><button data-close>cancel</button><button data-submit class="primary">confirm change</button></footer>';
  q(dialog,'[data-overwrite-help]').textContent=OVERWRITE_PREVIOUS_CONTENTS;
  const style=document.createElement('style');style.textContent='dialog.owned-library-review{width:min(680px,calc(100% - 40px));max-width:680px}.owned-library-review [data-current-review] details{padding:8px 0}.owned-library-review summary{cursor:pointer}.owned-library-review [data-current-review] .board{margin-top:8px}';panel.workspace.shadowRoot.append(style);
  panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
  style.textContent+=' .owned-library-review[data-overwrite-review] [data-overwrite-help]{color:var(--vh-text-secondary)}.owned-library-review[data-overwrite-review] :is([data-before],[data-after]){width:calc(100% - 60px);margin-inline:30px}';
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
  const show=(summary,before=null,after=null,acknowledge=false,review=null,purgeNames=[],saveFields=null,overwrite=false,deleting=false)=>{
    finish(false);q(dialog,'[data-summary]').textContent=summary;
    const purge=purgeNames.length>0&&!deleting,heading=deleting?BOARD_LABELS.DeleteSavedMessagesConfirmationTitle:overwrite?BOARD_LABELS.OverwriteExistingBoardHeading:
      purge?BOARD_LABELS.DeleteManageItemsConfirmationTitle:'Review Shared Library change';
    const saving=saveFields!==null;
    dialog.toggleAttribute('data-save-review',saving);
    dialog.toggleAttribute('data-overwrite-review',overwrite);
    q(dialog,'[data-overwrite-help]').hidden=!overwrite;
    dialog.toggleAttribute('data-permanent-delete',purge);dialog.setAttribute('aria-label',saving?UI_LABELS.SaveBoardHeading:heading);q(dialog,'h2').textContent=saving?UI_LABELS.SaveBoardHeading:heading;
    const fields=q(dialog,'[data-save-fields]');fields.replaceChildren();fields.hidden=!saving;
    if(saving){
      const help=document.createElement('p');help.textContent='Save to the connected Shared Library. Nothing is published.';fields.append(help);
      for(const [title,value]of [[UI_LABELS.SaveMessageNamePlaceholder,saveFields.name],[UI_LABELS.Category,saveFields.category]]){const label=document.createElement('label'),input=document.createElement('input');label.textContent=title;input.value=value;input.disabled=true;input.setAttribute('aria-label',title);label.append(input);fields.append(label);}
      const privacy=document.createElement('label'),check=document.createElement('input'),categoryRow=document.createElement('div');privacy.className='save-review-private';check.type='checkbox';check.checked=saveFields.private===true;check.disabled=true;privacy.append(check,document.createTextNode('Private'));categoryRow.className='save-review-category-row';categoryRow.append(fields.lastElementChild,privacy);fields.append(categoryRow);
    }
    q(dialog,'[data-save-confirm]').hidden=!saving;q(dialog,'[data-save-confirm]').disabled=false;submit.hidden=saving;
    names.hidden=!purgeNames.length;names.replaceChildren(...purgeNames.map(name=>{const item=document.createElement('li');item.textContent=name;return item;}));
    submit.toggleAttribute('data-explicit-review',acknowledge);
    submit.textContent=deleting?BOARD_LABELS.DeleteTitleCase:overwrite?BOARD_LABELS.Overwrite:purge?'confirm':acknowledge?'acknowledge unknown outcome':'confirm change';submit.disabled=false;
    for(const [selector,message] of [['[data-before]',before],['[data-after]',after]]){const host=q(dialog,selector);host.hidden=!message;host.replaceChildren();if(message)panel.board(host,message);}
    q(dialog,'[data-before-label]').hidden=!(saving||overwrite)||!before;q(dialog,'[data-after-label]').hidden=!(saving||overwrite)||!after;
    const current=q(dialog,'[data-current-review]');current.replaceChildren();current.hidden=!acknowledge;
    if(acknowledge&&review)renderOriginalReview(current,review,(host,message)=>panel.board(host,message));
    dialog.showModal();q(dialog,'[data-close]').focus();return new Promise(resolve=>{settle=resolve;});
  };
  const confirmPurge=(labels,kind='board')=>show(kind==='rotation'
    ?permanentRotationDeletePrompt(labels.length)
    :permanentBoardDeletePrompt(labels.length),null,null,false,[],labels);
  const confirmDelete=name=>show(savedBoardDeletePrompt(1),null,null,false,[],[name],null,false,true);
  for(const client of panel.clients?.values()??[panel.client]){
    client.nameKey=value=>panel.names.key(value);
    client.confirmOwnedChange=createOwnedLibraryConsent(client,{
      sequence:()=>panel.bulkSequence,confirmPurge,confirmDelete,
      boardName:(id,revision)=>{
        const matches=row=>row?.id===id&&(!revision||row.revision===revision);
        return (panel.pageEntries?.find(matches)??[panel.target,panel.selected].find(matches))?.name;
      },
      rotationName:id=>panel.recordRotations?.catalog?.entries.find(row=>row.id===id)?.name,
    });
  }
  const confirmLibraryReview=review=>{
    const kind=review.scope.startsWith('rotation')?'rotations':'boards';
    const count=review.rotations.length+review.boards;
    const shared=review.categories.length?' and shared categories for both Note and Flagship':'';
    return show(`Review ${count} currently visible ${kind}${shared}. The original outcome remains unknown. Acknowledge only after reviewing the current Library. This will not resend the action.`,null,null,true,review);
  };
  const reviewCurrent=host=>panel.run(host,async valid=>{
    const view=panel.view,scope=panel.pageScope,client=panel.client;
    const current=()=>{
      valid();
      if(host===panel.library&&(view!==panel.view||scope!==panel.pageScope||client!==panel.client))
        throw libraryError('owned_cancelled');
    };
    const original=await libraryRecoveryClient(panel).ownedWriter.reviewAndRecoverOriginal({admitted:current,confirm:confirmLibraryReview});
    current();
    if(original?.status==='committed')await panel.confirmRecovered(host,original,valid);
    else if(original)q(host,'[data-status]').textContent='';
  });
  const reviewButtons=[];
  for(const host of [panel.save,panel.overwrite,panel.library,panel.purge,panel.edit,panel.categoryCreate,panel.categoryEdit,panel.categoryDelete]){
    const button=document.createElement('button');button.type='button';button.textContent='review current Library';button.dataset.ownedAcknowledge='';q(host,'.outcome').append(button);reviewButtons.push(button);
    if(host!==panel.library)button.onclick=()=>reviewCurrent(host);
  }
  return {
    confirmPurge,reviewCurrent,confirmLibraryReview,
    confirmOverwrite:(name,before,after)=>show(`${name}:`,before,after,false,[],[],null,true),
    confirmCurrentReview:(message='Acknowledge the original outcome after reviewing the current Library. This will not resend the action.')=>show(message,null,null,true),
    cancel(){finish(false);},
    sync(){
      for(const button of reviewButtons){button.hidden=!unknownLibraryOriginal(libraryRecoveryClient(panel));button.disabled=panel.working;}
    },
  };
}

export function renderOriginalReview(host,review,paint){
  if(review.categories.length){
    const list=document.createElement('ol');
    for(const category of review.categories){
      const name=document.createElement('li');name.textContent=category.name;list.append(name);
    }
    host.append(list);
  }
  for(const item of [...review.items,...review.rotations]){
    const row=document.createElement('details'),title=document.createElement('summary');
    title.textContent=[item.product,item.name,item.trashed||item.hidden||item.purged?'Deleted':'Saved',
      item.categoryName,item.private||item.ownership?.private?'Private':null,...(item.tags??[]).map(tag=>'#'+tag)].filter(Boolean).join(' · ');
    row.append(title);
    row.addEventListener('toggle',()=>{
      if(!row.open){row.replaceChildren(title);return;}
      if(row.childElementCount>1)return;
      if(item.definition){
        const timing=document.createElement('p');
        timing.textContent=`Every ${item.definition.frequency_minutes} minutes for ${item.definition.duration_minutes} minutes`;
        row.append(timing);
      }
      for(const {message} of item.definition?.entries??[item]){
        const preview=document.createElement('div');preview.className='board';row.append(preview);paint(preview,message);
      }
    });
    host.append(row);
  }
}
