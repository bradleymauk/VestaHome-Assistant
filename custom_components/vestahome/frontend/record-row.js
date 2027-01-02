import {authorBadge,appendAuthorPreview} from './author-badge.js';
import {boardStatusBadge,paintBoardStatuses} from './library-icons.js';
import {friendlyDate} from './date-display.js';
import {buttonFamily} from './button-families.js';
import {recordIdentity} from './record-identity.js';

// Base frame and Browse interaction states share this owner with list sizing.
// The caller emits this at the original cascade position.
export const recordFrameStyles=`
  .record-row{box-sizing:border-box;min-width:0;padding:8px;border:1px solid transparent;border-radius:6px;}
  .record-row[data-selected="true"]{background:var(--vh-surface-selected);outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .record-row:focus-within{outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .record-row-header{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,150px) auto;align-items:center;gap:16px;min-width:0;}
  .record-row-category,.desktop-library .saved-board-category{position:relative;display:block;box-sizing:border-box;padding-inline-start:var(--record-list-privacy-width);min-width:0;color:var(--vh-text-secondary);}
  .library-record-privacy{position:absolute;inset-inline-start:0;top:50%;transform:translateY(-50%);display:inline-flex;width:16px;height:16px;color:var(--vh-text-accent);}
  .library-record-privacy>svg{width:100%;height:100%;}
  /* The inset frame belongs to the destination layout. Only the outgoing
     contents and scrollbars must disappear while the next read is pending. */
  .desktop-library:is([data-library-switching="true"],[data-rotation-opening="true"]) :is([data-items],.library-record-rotation-list){overflow:hidden!important;pointer-events:none;}
  .desktop-library[data-library-switching="true"] :is([data-items],.library-record-rotation-list)>*,
  .desktop-library[data-library-switching="true"] :is([data-detail],[data-empty]),
  .desktop-library[data-rotation-opening="true"] [data-items]>*,
  .desktop-library[data-rotation-opening="true"] :is([data-rotation-editor],.rotation-browser){visibility:hidden;}
  .record-row-category:empty{display:none;}
  .record-row-header:not(:has(.record-row-category:not(:empty))){grid-template-columns:minmax(0,1fr) auto;}
  .record-row-header>.record-row-select{display:flex;align-items:center;justify-content:flex-start;gap:16px;min-width:0;width:100%;padding:6px 0;text-align:left;background:transparent;border-color:transparent;outline:none;box-shadow:none;}
  .durable-library .record-row-header>.record-row-select:is(:focus,:focus-visible,[aria-pressed="true"]){outline:none;box-shadow:none;border-color:transparent;}
  .record-row-label{display:grid;gap:2px;min-width:0;}
  .record-row-name{overflow-wrap:anywhere;font-weight:400;}
  .record-row-date{margin-inline-start:10px;font-size:12px;overflow-wrap:anywhere;}
  .record-row-actions{display:flex;justify-content:flex-end;align-items:start;gap:8px;}
  .record-row-actions>button{width:44px;min-width:44px;height:36px;padding:6px;}
  .record-row-actions svg{width:22px;height:22px;stroke:currentColor;fill:none;stroke-width:1.7;}
  .rotation-browse-row>.rotation-carousel{margin:8px 27px;min-width:0;}
  .durable-library .rotation-browse-row{--record-list-action-width:80px;--record-list-category-width:150px;background:var(--vh-surface-card);}
  .durable-library .rotation-browse-row .record-row-category{display:block;}
  .durable-library .rotation-browse-row[data-selected="true"]{background:var(--vh-surface-selected);}
  .durable-library .rotation-browse-row>.rotation-preview-attribution{position:relative;display:grid;grid-template-columns:minmax(0,1fr);grid-column:1/-1;grid-row:2;margin:0 27px;min-width:0;}
  .durable-library .rotation-browse-row>.rotation-record-timing{grid-column:1/-1;grid-row:3;margin:0;text-align:center;}
  .durable-library .rotation-browse-row>.rotation-preview-attribution>.library-record-preview-status{position:static;justify-self:end;}
  .durable-library .rotation-browse-row .record-row-actions>button{width:36px;min-width:36px;height:36px;padding:6px;flex:none;}
  .durable-library .rotation-browse-row .record-row-actions>.delete-button{width:46px;min-width:46px;}
  .durable-library .rotation-browse-row .record-row-actions>.edit-button{background:var(--vh-accent-color);color:var(--vh-text-on-accent);border-color:var(--vh-text-accent);}
`;

// Common list frame only. Callers keep selection, permissions, dates, actions
// and preview ownership. History has no separate category or metadata column.
export function appendRecordListFrame(row,choice,metadata,actions,{selectionClass='saved-row-selection'}={}){
  row.dataset.recordListRow='';choice.dataset.recordListChoice='';actions.dataset.recordListActions='';
  if(selectionClass===null){row.append(choice,actions);return choice;}
  const selection=document.createElement('div');selection.className=selectionClass;
  selection.dataset.recordListSelection='';
  selection.append(choice);
  if(metadata){metadata.dataset.recordListMetadata='';selection.append(metadata);}
  row.append(selection,actions);return selection;
}

const selectedChoice='[data-record-list-choice]:is([aria-pressed="true"],[aria-selected="true"])';
const selectedRow=`[data-record-list-row]:is([data-selected="true"],:not([data-selected]):has(>${selectedChoice},>[data-record-list-selection]>${selectedChoice}))`;
export const recordListStyles=`
  :host{--record-list-category-width:150px;--record-list-privacy-width:26px;--record-list-action-width:138px;--record-list-icon-width:46px;--record-list-action-height:36px;--vh-collection-divider:color-mix(in srgb,var(--vh-text-primary) 18%,transparent);}
  :host dialog.durable-library:is([data-library-view="saved"],[data-library-view="deleted"]){--record-list-category-width:175px;}
  :host [data-record-list-row]{position:relative;box-sizing:border-box;margin:4px 0 9px;padding:8px;min-height:56px;border:1px solid transparent;border-radius:6px;}
  :host [data-record-list-row]:not(:has([data-saved-editor])){display:grid;grid-template-columns:minmax(0,1fr) max-content;align-items:center;gap:8px;min-width:0;font-size:12px;line-height:18px;}
  @media(min-width:701px){
    :host dialog.durable-library .library-record-board-row:not(:has([data-saved-editor])){grid-template-rows:minmax(44px,auto);align-content:start;}
    :host dialog.durable-library .library-record-board-row:not(:has([data-saved-editor]))>:is([data-record-list-selection],[data-record-list-actions]){grid-row:1;}
  }
  :host [data-record-list-row]::after{content:'';position:absolute;inset-inline:4px;bottom:-5px;height:1px;background:var(--vh-collection-divider);pointer-events:none;}
  :host ${selectedRow}{border-color:var(--record-row-accent,var(--vh-text-accent));background:var(--vh-surface-selected);}
  :host [data-record-list-row]:focus-within,:host ${selectedRow}{outline:2px solid var(--record-row-accent,var(--vh-text-accent));outline-offset:-2px;}
  :host dialog.durable-library [data-record-list-row]:has(>[data-saved-editor][data-invalid="true"]){outline:3px solid var(--vh-text-error);outline-offset:-3px;border-color:transparent;box-shadow:none;}
  :host dialog.durable-library [data-record-list-row]:has(>[data-saved-editor]){display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:auto;align-items:center;}
  :host dialog.durable-library [data-record-list-row]:has(>[data-saved-editor])>:not([data-saved-editor]){display:none;}
  :host [data-record-list-row][data-saved-editing]>:not([data-saved-editor]){display:none!important;}
  :host [data-record-list-row][data-saved-editing]>[data-saved-editor]{grid-column:1/-1;grid-row:1;}
  :host [data-record-list-row] button[data-record-list-choice]{min-height:38px;background:transparent;border-color:transparent;}
  :host [data-record-list-row] button[data-record-list-choice]:is(:hover,:focus,:focus-visible,[aria-expanded="true"]){outline:none;box-shadow:none;border-color:transparent;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-row]>[data-record-list-selection]{display:grid;grid-template-columns:minmax(0,1fr) var(--record-list-category-width);align-items:center;gap:8px;min-width:0;padding-inline-end:8px;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-row]>[data-record-list-selection]>[data-record-list-choice]{display:grid;grid-template-columns:28px minmax(0,1fr) auto;gap:0 15px;align-items:center;min-width:0;min-height:36px;padding:0;width:100%;font:inherit;text-align:start;background:transparent;border-color:transparent;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-choice]>.author-badge{grid-column:1;grid-row:1;margin:0;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-choice]>.record-identity{grid-column:2;grid-row:1;gap:0;min-width:0;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-choice] .record-identity-date{margin-block-start:0;margin-inline-start:10px;font-size:12px;line-height:18px;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-metadata]{position:relative;box-sizing:border-box;min-width:0;padding-inline-start:var(--record-list-privacy-width);text-align:start;color:var(--vh-text-secondary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
  :host dialog.durable-library [data-record-list-metadata][data-board-category]{display:grid;grid-template-columns:16px 16px minmax(0,1fr);align-items:center;gap:4px;padding-inline-start:0;}
  :host dialog.durable-library .library-record-rotation-row [data-record-list-metadata]{padding-inline-start:40px;}
  [data-board-category]>[data-board-status]{display:inline-flex;width:16px;height:16px;align-items:center;}
  [data-board-category]>[data-board-status="private"]{grid-column:1;grid-row:1;color:var(--vh-text-accent);}
  [data-board-category]>[data-board-status="synced"]{grid-column:2;grid-row:1;}
  [data-board-category]>[data-board-status]>svg{width:100%;height:100%;}
  [data-board-category-name]{grid-column:3;grid-row:1;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;line-clamp:2;min-width:0;max-height:36px;line-height:18px;overflow:hidden;overflow-wrap:anywhere;white-space:normal;}
  :host [data-record-list-actions]{display:flex;align-items:center;justify-content:flex-end;gap:var(--vh-action-gap);padding:0;}
  /* Keep the metadata column anchored when per-row actions are suppressed. */
  :host [data-record-list-row]:not(:has([data-saved-editor]))>[data-record-list-actions][hidden]{display:flex!important;visibility:hidden;}
  :host [data-record-list-actions]>button[hidden]{display:inline-flex!important;visibility:hidden;}
  :host [data-record-list-actions]>button{box-sizing:border-box;height:var(--record-list-action-height);min-height:var(--record-list-action-height);max-height:var(--record-list-action-height);}
  :host [data-record-list-row]>[data-record-list-actions]>button:is([data-button-family="Icon"],[data-button-family="Secondary"]){border-color:var(--vh-surface-action);background:var(--vh-surface-action);color:var(--vh-text-primary);}
  :host ${selectedRow}>[data-record-list-actions]>button:is([data-button-family="Icon"],[data-button-family="Secondary"]){border-color:var(--vh-text-accent);background:var(--vh-surface-window);}
  :host [data-record-list-actions]>[data-schedule-action="edit"]{width:var(--record-list-action-width);min-width:var(--record-list-action-width);max-width:var(--record-list-action-width);}
  :host [data-record-list-actions]>[data-schedule-action="delete"]{width:var(--record-list-icon-width);min-width:var(--record-list-icon-width);max-width:var(--record-list-icon-width);padding:4px;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-actions]>.delete-button{width:var(--record-list-icon-width);min-width:var(--record-list-icon-width);max-width:var(--record-list-icon-width);padding:4px;flex:none;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-actions]>:is([data-saved-action="delete"],[data-deleted-action="purge"],[data-row-action="delete"],[data-record-purge]){width:var(--record-list-icon-width);min-width:var(--record-list-icon-width);max-width:var(--record-list-icon-width);padding:4px;flex:none;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-actions]>:is([data-saved-action="load"],[data-deleted-action="restore"],[data-row-action="load"],[data-record-use],[data-record-restore]){width:var(--record-list-action-width);min-width:var(--record-list-action-width);max-width:var(--record-list-action-width);padding-inline:8px;white-space:nowrap;}
  :host :is(dialog.durable-library,dialog.history-panel) [data-record-list-row]>:is([data-detail],.library-record-rotation-preview){grid-column:1/-1;}
  :host dialog.durable-library .rotation-browse-row[data-record-list-row]{grid-template-rows:auto max-content auto;}
  :host dialog.durable-library .rotation-browse-row>[data-record-list-selection]{grid-row:1;}
  :host dialog.durable-library .rotation-browse-row>[data-record-list-actions]{grid-row:1;}
  :host dialog.history-panel [data-record-list-row]>[data-record-list-selection]{grid-template-columns:minmax(0,1fr);}
  :host dialog.history-panel [data-record-list-row]>[data-record-list-selection]>.history-select[data-record-list-choice]{grid-template-columns:46px 28px minmax(0,1fr);}
  :host dialog.history-panel .history-select[data-record-list-choice]>.history-initial{box-sizing:border-box;width:36px;height:36px;}
  :host dialog.history-panel .history-select[data-record-list-choice]>.author-badge{grid-column:2;}
  :host dialog.history-panel .history-select[data-record-list-choice]>.record-identity{grid-column:3;}
  :host .durable-library [data-record-list-selection]:has([data-saved-editor]){display:block;padding:0;}
  @media(max-width:700px){:host :is(dialog.durable-library,dialog.history-panel) [data-record-list-row]:not(:has([data-saved-editor])){grid-template-columns:minmax(0,1fr);}:host :is(dialog.durable-library,dialog.history-panel) [data-record-list-row]>[data-record-list-selection]{grid-template-columns:minmax(0,1fr);}:host :is(dialog.durable-library,dialog.history-panel) [data-record-list-metadata]{padding-inline-start:55px;}:host :is(dialog.durable-library,dialog.history-panel) [data-record-list-actions]{grid-column:1;}:host dialog.durable-library .rotation-browse-row>[data-record-list-actions]{grid-row:2;}:host dialog.durable-library .rotation-browse-row>.rotation-preview-attribution{grid-row:3;}:host dialog.durable-library .rotation-browse-row>.rotation-record-timing{grid-row:4;}}
`;

export const isPrivateRecord=record=>record.ownership?.private===true||record.private===true;
export function appendLibraryRecordPreviewBadges(host,record,{date=null,synced=false,author=true}={}){
  if(author)appendAuthorPreview(host,record,{date});
  const isPrivate=isPrivateRecord(record);
  if(!isPrivate&&!synced)return;
  const badges=document.createElement('span');badges.className='library-thumbnail-status library-record-preview-status';
  paintBoardStatuses(badges,{isPrivate,synced});
  host.append(badges);
}

function appendPrivacyBadge(host, record){
  if(!isPrivateRecord(record))return;
  const badge=boardStatusBadge('private');
  badge.classList.add('library-record-privacy');
  host.insertBefore(badge,host.firstChild);
}

export function paintBoardRowCategory(host,record,synced){
  const name=document.createElement('span');
  name.dataset.boardCategoryName='';name.textContent=record.category_name??'';name.title=name.textContent;
  host.dataset.boardCategory='';
  paintBoardStatuses(host,{isPrivate:isPrivateRecord(record),synced},name);
}

// Shared header geometry for saved records. Action and preview owners retain
// their lifetimes and permissions; this component never infers an actor.
export function recordRow(record,{select,edit,actions=[],dateText=null,actor=undefined}={}){
  const row=document.createElement('article'),choice=buttonFamily(document.createElement('button'),'Secondary'),buttons=document.createElement('div'),{label}=recordIdentity(record.name,dateText??friendlyDate(record.created_utc),{className:'record-row-label',nameClass:'record-row-name',dateClass:'record-row-date',dateTime:record.created_utc});
  row.className='record-row';row.dataset.record=record.id;choice.type='button';choice.className='record-row-select';choice.setAttribute('aria-pressed','false');choice.setAttribute('aria-label',record.name);
  const person=actor!==undefined?actor:record.last_saver,explicit=actor!==undefined||Object.hasOwn(record,'last_saver');
  choice.append(authorBadge(explicit?person?.name:record.author,{accent:explicit?person?.accent:record.author_accent}),label);buttons.className='record-row-actions';buttons.setAttribute('role','group');buttons.setAttribute('aria-label',record.name+' actions');buttons.append(...actions);
  const category=document.createElement('span');category.className='record-row-category';category.textContent=record.category_name||'';
  appendPrivacyBadge(category,record);appendRecordListFrame(row,choice,category,buttons,{selectionClass:'record-row-header'});
  row.onclick=event=>{
    const control=event.target.closest('button,input,select,textarea,a,[contenteditable="true"]');
    if(event.target.closest('[data-record-action]')||control&&control!==choice)return;
    choice.focus({preventScroll:true});select?.(event);
  };row.ondblclick=event=>{if(!event.target.closest('[data-record-action]'))edit?.(event);};
  for(const action of actions){action.dataset.recordAction='';action.addEventListener('click',event=>event.stopPropagation());action.addEventListener('dblclick',event=>event.stopPropagation());}
  return {row,choice,buttons};
}
