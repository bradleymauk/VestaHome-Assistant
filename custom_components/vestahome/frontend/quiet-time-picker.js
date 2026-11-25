import {selectionPicker} from './area-picker.js';

let formatter,formatterKey;
function captionFor(value,locale){
  if(!/^\d\d:\d\d$/.test(value))return 'Choose time';
  const key=JSON.stringify([locale.language,locale.time_format]);
  if(key!==formatterKey){formatter=new Intl.DateTimeFormat(locale.language||undefined,{hour:'numeric',minute:'2-digit',hour12:locale.time_format==='12'?true:locale.time_format==='24'?false:undefined,timeZone:'UTC'});formatterKey=key;}
  return formatter.format(new Date('2026-01-01T'+value+':00Z'));
}

// A native time input remains the draft value, but its OS popup is never shown.
// Build themed choices only on demand, and dispose their listeners with the row.
export function quietTimePicker(input,getLocale=()=>({})){
  const doc=input.ownerDocument||document,field=doc.createElement('div'),trigger=doc.createElement('button');
  field.className='quiet-time-field';trigger.type='button';trigger.className='quiet-time-trigger';
  const caption=doc.createElement('span'),icon=doc.createElement('span');icon.setAttribute('aria-hidden','true');icon.innerHTML='<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/></svg>';trigger.append(caption,icon);
  trigger.setAttribute('aria-haspopup','dialog');trigger.setAttribute('aria-expanded','false');input.hidden=true;field.append(input,trigger);
  let popup,hours,minutes,disposed=false;
  const label=()=>input.getAttribute('aria-label')||'Time';
  const sync=()=>{
    const text=captionFor(input.value,getLocale());if(caption.textContent!==text)caption.textContent=text;
    trigger.setAttribute('aria-label',label()+': '+text);trigger.disabled=input.disabled;
    if(popup&&input.disabled&&popup.matches(':popover-open'))popup.hidePopover();
  };
  const choice=(count,name)=>{
    const host=doc.createElement('label'),select=doc.createElement('select');host.textContent=name;
    const areas=Array.from({length:count},(_,n)=>({id:String(n).padStart(2,'0'),name:String(n).padStart(2,'0')}));
    for(const row of areas){const option=doc.createElement('option');option.value=row.id;option.textContent=row.name;select.append(option);}
    host.append(select);popup.append(host);host.append(selectionPicker(select,{groups:[{areas}],label:label()+' '+name,renderItem:row=>doc.createTextNode(row.name)}));return select;
  };
  const build=()=>{
    popup=doc.createElement('div');popup.className='quiet-time-popup';popup.setAttribute('popover','auto');popup.setAttribute('role','dialog');popup.setAttribute('aria-label',label());field.append(popup);
    hours=choice(24,'Hour');minutes=choice(60,'Minute');
    const apply=doc.createElement('button');apply.type='button';apply.className='primary';apply.textContent='Apply';
    apply.onclick=()=>{if(disposed||input.disabled)return;input.value=hours.value+':'+minutes.value;sync();input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));popup.hidePopover();trigger.focus();};popup.append(apply);
    popup.addEventListener('toggle',()=>trigger.setAttribute('aria-expanded',String(popup.matches(':popover-open'))));
  };
  trigger.onclick=()=>{
    if(disposed||input.disabled)return;if(!popup)build();
    [hours.value,minutes.value]=input.value.split(':');hours.syncSelectionPicker?.();minutes.syncSelectionPicker?.();
    const box=trigger.getBoundingClientRect(),view=doc.defaultView;popup.style.left=Math.max(8,Math.min(box.left,view.innerWidth-252))+'px';popup.style.top=(box.bottom+160>view.innerHeight?Math.max(8,box.top-150):box.bottom+4)+'px';popup.showPopover();
  };
  field.onkeydown=event=>{if(event.key!=='Escape'||!popup?.matches(':popover-open'))return;event.preventDefault();event.stopPropagation();popup.hidePopover();trigger.focus();};
  input.syncQuietTimePicker=sync;
  input.disposeQuietTimePicker=()=>{disposed=true;hours?.disposeAreaPicker?.();minutes?.disposeAreaPicker?.();if(popup?.matches(':popover-open'))popup.hidePopover();trigger.onclick=null;field.onkeydown=null;delete input.syncQuietTimePicker;delete input.disposeQuietTimePicker;};
  sync();return field;
}

export const quietTimeStyles=`
  .quiet-time-field{min-width:0;}
  .quiet-time-field>input[hidden]{display:none!important;}
  .shared-quiet-row td:has(.quiet-time-field)::after{content:none;}
  .activity-options td>label{display:flex;align-items:center;min-height:24px;cursor:pointer;}
  :host .quiet-time-trigger{display:flex;align-items:center;justify-content:space-between;width:100%;min-height:40px;padding:0 12px;background:var(--vh-surface-inset);border:1px solid var(--divider-color);font-variant-numeric:tabular-nums;}
  .quiet-time-trigger svg{width:16px;height:16px;flex:none;margin-inline-start:8px;fill:none;stroke:var(--vh-text-accent);stroke-width:1.7;}
  .quiet-time-popup[popover]{position:fixed;inset:auto;margin:0;width:244px;box-sizing:border-box;display:grid;grid-template-columns:1fr 1fr;gap:12px;padding:14px;background:var(--vh-surface-card);color:var(--vh-text-primary);border:1px solid var(--vh-text-accent);border-radius:8px;}
  .quiet-time-popup:not(:popover-open){display:none;}
  .quiet-time-popup>label{display:grid;gap:6px;margin:0;min-width:0;}
  .quiet-time-popup>button{grid-column:1/-1;}
  .quiet-time-popup .area-picker{min-width:0;width:100%;}
  .quiet-time-popup .area-options .area-option{justify-content:center;padding-inline:8px;white-space:nowrap;}
`;
