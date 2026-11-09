import {authorBadge} from './author-badge.js';
import {friendlyDate} from './date-display.js';
import {buttonFamily} from './button-families.js';
import {recordIdentity} from './record-identity.js';

export function appendPrivacyBadge(host, record){
  if(record.ownership?.private!==true)return;
  const badge=document.createElement('span');
  badge.className='text-secondary';
  badge.textContent='Private';
  badge.title='Private to its owning group and the Home Assistant controller';
  host.append(badge);
}

// Shared header geometry for saved records. Action and preview owners retain
// their lifetimes and permissions; this component never infers an actor.
export function recordRow(record,{select,edit,actions=[],dateText=null,actor=undefined}={}){
  const row=document.createElement('article'),header=document.createElement('div'),choice=buttonFamily(document.createElement('button'),'Secondary'),buttons=document.createElement('div'),{label}=recordIdentity(record.name,dateText??friendlyDate(record.created_utc),{className:'record-row-label',nameClass:'record-row-name',dateClass:'record-row-date',dateTime:record.created_utc});
  row.className='record-row';row.dataset.record=record.id;header.className='record-row-header';choice.type='button';choice.className='record-row-select';choice.setAttribute('aria-pressed','false');choice.setAttribute('aria-label',record.name);
  const person=actor!==undefined?actor:record.last_saver,explicit=actor!==undefined||Object.hasOwn(record,'last_saver');
  choice.append(authorBadge(explicit?person?.name:record.author,{accent:explicit?person?.accent:record.author_accent}),label);buttons.className='record-row-actions';buttons.setAttribute('role','group');buttons.setAttribute('aria-label',record.name+' actions');buttons.append(...actions);header.append(choice,buttons);row.append(header);
  appendPrivacyBadge(choice,record);
  row.onclick=event=>{if(!event.target.closest('[data-record-action]'))select?.(event);};row.ondblclick=event=>{if(!event.target.closest('[data-record-action]'))edit?.(event);};
  for(const action of actions){action.dataset.recordAction='';action.addEventListener('click',event=>event.stopPropagation());action.addEventListener('dblclick',event=>event.stopPropagation());}
  return {row,choice,buttons};
}
