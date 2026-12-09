import {appendLibraryRecordPreviewBadges,appendRecordListFrame,paintBoardRowCategory} from './record-row.js';
import {matchesProjectionValue,reconcileCategoryRows,retainedProjectionRow} from './library-layout.js';
import {matchesLibraryBoardRecord} from './library-client.js';
import {authorBadge} from './author-badge.js';
import {recordIdentity} from './record-identity.js';
import {UI_LABELS,BOARD_LABELS} from './board-labels.js';
import {LIBRARY_EDIT_ICON,LIBRARY_TRASH_ICON,bundledMark} from './library-icons.js';
import {buttonFamily} from './button-families.js';

export function libraryEmptyText(view,{product='Flagship',category=null,rotations=false}={}){
  const items=rotations?'rotations':'boards';
  if(category||view==='boards')return `no ${product} ${items} in this category`;
  return `no ${view} ${product} ${items}`;
}

// Both Saved and Deleted adopt an already verified record window here. The
// caller owns the scope and supplies its authorized row actions and selection.
export function adoptLibraryBoardRecords(host,entries,{previous,selected,render,horizontal=false,positions}){
  const records=new Map();
  for(const item of entries){
    const prior=retainedProjectionRow(previous,item.id,host,true);
    const record=render(item,prior);
    const pressed=String(selected?.has(item.id)===true);
    if(record.button.getAttribute('aria-pressed')!==pressed)record.button.setAttribute('aria-pressed',pressed);
    records.set(item.id,record);
  }
  if(horizontal)host.classList.add('thumbnail-list');
  else host.classList.remove('thumbnail-list');
  reconcileCategoryRows(host,[...records.values()].map(record=>record.row),{animate:horizontal,horizontal,positions});
  return records;
}

// The caller admits the selected frame. This owner only reconciles its
// inline visual and attribution within the caller's presentation context.
export function reconcileInlineBoardPreview(previous,host,item,{context,display,variant,renderer,paint,synced}){
  const cells=item.message?.bits.flat()??[];
  const reuse=previous?.host===host&&previous.element.parentElement===host
    &&previous.owner.id===item.id&&previous.owner.is_original===item.is_original&&previous.context===context;
  if(!reuse)previous?.element.remove();
  const element=reuse?previous.element:document.createElement('div');
  element.className='board library-inline-board-preview';element.dataset.inlineBoardPreview='';
  const repaint=!reuse||previous.revision!==item.revision||previous.display!==display
    ||previous.variant!==variant||previous.renderer!==renderer||!matchesProjectionValue(previous.cells,cells);
  const attribution=JSON.stringify([item.is_original,item.author,item.author_accent,item.captured_utc,
    item.private,item.ownership?.private,synced]);
  let badges=previous?.badges??[];
  if(repaint)paint(element,item.message);
  if(repaint||previous.attribution!==attribution){
    if(!repaint)for(const badge of badges)badge.remove();
    const before=new Set(element.children);
    if(item.is_original===true)element.append(bundledMark());
    appendLibraryRecordPreviewBadges(element,item,{date:item.captured_utc,synced});
    badges=[...element.children].filter(node=>!before.has(node));
  }
  if(!reuse)host.append(element);
  return {element,host,owner:item,cells,display,context,revision:item.revision,variant,renderer,attribution,badges};
}

export function libraryBoardRecordRow(item,button,{deleted=false,name=item.name,capturedLabel,synced=false,activate}){
  const row=document.createElement('div'),category=document.createElement('span'),actions=document.createElement('div');
  row.className='saved-board-row library-record-board-row';
  row.dataset[deleted?'deletedRow':'savedRow']=item.id;
  const timestamp=deleted?item.deleted_utc:item.captured_utc;
  const displayDate=deleted&&!timestamp?'':capturedLabel(timestamp);
  const detail=deleted?UI_LABELS.DeletedDatePrefix+(displayDate||UI_LABELS.DeletedDateUnavailable):displayDate;
  const {label,date}=recordIdentity(name,detail,{nameClass:'saved-board-name',
    dateClass:deleted?'saved-board-time deleted-board-type':'saved-board-time',
    dateTime:timestamp,tooltip:deleted?null:timestamp});
  date.dataset[deleted?'deletedType':'savedCaptured']='';
  date.id=(deleted?'library-deleted-type-':'library-saved-time-')+item.id;
  category.className='saved-board-category';
  if(!deleted){category.dataset.savedCategory='';category.id='library-saved-category-'+item.id;}
  paintBoardRowCategory(category,item,synced);
  button.className=(button.className||'')+' saved-author-metadata';
  button.replaceChildren(authorBadge(item.author,{accent:item.author_accent}),label);
  button.setAttribute('aria-describedby',deleted?date.id:date.id+' '+category.id);
  actions.className='saved-board-actions';
  actions.dataset[deleted?'deletedActions':'savedActions']='';
  actions.setAttribute('role','group');
  actions.setAttribute('aria-label',item.name+(deleted?' recovery actions':' actions'));
  const commands=deleted
    ? [['purge',BOARD_LABELS.PermanentlyDeleteItem,'Destructive',LIBRARY_TRASH_ICON],['restore',UI_LABELS.RestoreMessage,'Primary']]
    : [['delete',BOARD_LABELS.DeleteTitleCase,'Destructive',LIBRARY_TRASH_ICON,BOARD_LABELS.DeleteSavedMessages],
      ['edit',UI_LABELS.LibraryCategoryEdit,'Icon',LIBRARY_EDIT_ICON],['load',UI_LABELS.UseInPlayground,'Primary',null,UI_LABELS.LoadSavedMessageTooltip]];
  for(const [command,text,family,icon,title=text] of commands){
    const control=buttonFamily(document.createElement('button'),family);
    control.type='button';control.dataset[deleted?'deletedAction':'savedAction']=command;
    control.title=title;control.setAttribute('aria-label',text+' — '+item.name);
    if(!deleted)control.setAttribute('aria-description',title);
    if(icon){control.className='saved-icon';control.innerHTML=icon;}
    else{control.className='primary';control.textContent=text;}
    control.onclick=event=>{event.stopPropagation();return activate(command);};
    control.ondblclick=event=>event.stopPropagation();
    actions.append(control);
  }
  if(deleted&&item.is_original===true){
    const origin=document.createElement('span');origin.className='deleted-board-origin';
    origin.append(bundledMark({label:true}));button.append(origin);
  }
  appendRecordListFrame(row,button,category,actions,{selectionClass:deleted?'saved-row-selection deleted-row-selection':'saved-row-selection'});
  return {row,actions};
}

function boardRecordMetadataSignature(item,synced){
  return {
    identity:JSON.stringify([item.name,item.author,item.author_accent,item.captured_utc,item.deleted_utc]),
    category:JSON.stringify([item.category_name,item.private,item.ownership?.private,synced]),
    name:item.name,
  };
}

// Keep the live action and focus targets. The same row builder supplies the
// localized labels, badge and accessibility text for either product.
function updateBoardRecordMetadata(row,button,item,synced,previous,next,build){
  if(previous.category!==next.category)paintBoardRowCategory(row.children[0].children[1],item,synced);
  if(previous.identity===next.identity)return;
  const freshButton=document.createElement('button'),fresh=build(freshButton);
  button.replaceChildren(...freshButton.children);
  button.setAttribute('aria-describedby',freshButton.getAttribute('aria-describedby'));
  if(previous.name===next.name)return;
  const actions=row.children[1],updated=fresh.children[1];
  actions.setAttribute('aria-label',updated.getAttribute('aria-label'));
  const controls=[...actions.querySelectorAll('button')];
  [...updated.querySelectorAll('button')].forEach((source,index)=>{
    const target=controls[index];target.title=source.title;
    for(const attribute of ['aria-label','aria-description']){
      const value=source.getAttribute(attribute);
      if(value===null)target.removeAttribute(attribute);
      else target.setAttribute(attribute,value);
    }
  });
}

// Presentation-only reconciliation; the Library retains admission and actions.
export function reconcileBoardRecord(item,button,{context,prior,synced,build}){
  const signature=boardRecordMetadataSignature(item,synced);
  if(prior?.context===context&&prior.original===item.is_original&&prior.button===button&&prior.row.contains(button)){
    updateBoardRecordMetadata(prior.row,button,item,synced,prior.signature,signature,choice=>build(choice).row);
    prior.signature=signature;
    if(prior.item&&!matchesLibraryBoardRecord(item,prior.item))prior.item=null;
    return prior;
  }
  return {...build(button),button,signature,context,original:item.is_original};
  }
