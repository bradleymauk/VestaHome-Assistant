import {BOARD_TEXT as T} from './board-management-text.js';
import {libraryChevron} from './library-icons.js';
import {UI_LABELS} from './shared-labels.js';

let sequence=0;
// HA preserves registry order when constructing its Areas/Floors hierarchy.
// Keep that order; IDs, not labels or icons, remain the settings value.
export function areaGroups(hass,allowed){
  const admitted=new Map(allowed.map(row=>[row.area_id,row])),seen=new Set();
  const native=Object.values(hass?.areas||{}).filter(row=>admitted.has(row.area_id));
  const rows=[...native,...allowed.filter(row=>!native.some(area=>area.area_id===row.area_id))];
  const floors=Object.values(hass?.floors||{}),known=new Set(floors.map(row=>row.floor_id));
  const levels=new Map([[-1,'mdi:home-floor-negative-1'],[0,'mdi:home-floor-0'],[1,'mdi:home-floor-1'],[2,'mdi:home-floor-2'],[3,'mdi:home-floor-3']]);
  const groups=floors.map(floor=>({id:floor.floor_id,name:floor.name,icon:floor.icon||levels.get(floor.level)||'mdi:home',areas:[]}));
  const byId=new Map(groups.map(group=>[group.id,group])),unassigned={id:null,name:UI_LABELS.HomeAssistantRoomPickerNoFloor,icon:null,areas:[]};
  for(const row of rows){
    if(seen.has(row.area_id))continue;seen.add(row.area_id);
    const area={id:row.area_id,name:admitted.get(row.area_id).name,icon:row.icon||'mdi:map-marker-outline'};
    (known.has(row.floor_id)?byId.get(row.floor_id):unassigned).areas.push(area);
  }
  return [...groups.filter(group=>group.areas.length),...(unassigned.areas.length?[unassigned]:[])];
}

export function areaPicker(select,{hass,areas,label=T.area}){
  return selectionPicker(select,{groups:areaGroups(hass,areas),label,empty:true});
}

// Shared popover behavior keeps keyboard, theme and owner admission identical.
export function selectionPicker(select,{groups,label,empty=false,renderItem=null,action=null,popupWidthScale=1,scrollOptionsHeight=null}){
  select.disposeAreaPicker?.();select.hidden=true;
  const view=document.defaultView||globalThis.window,host=document.createElement('div'),trigger=document.createElement('button'),popup=document.createElement('div');
  host.className='area-picker';trigger.type='button';trigger.className='area-trigger';trigger.dataset.boardRowAction='';
  trigger.dataset.boardUnavailable=select.dataset.unavailable||'false';
  popup.id=`vestahome-area-options-${++sequence}`;popup.className='area-options';popup.hidden=true;popup.setAttribute('popover','auto');popup.setAttribute('role','listbox');popup.setAttribute('aria-label',label);
  trigger.setAttribute('role','combobox');trigger.setAttribute('aria-haspopup','listbox');trigger.setAttribute('aria-controls',popup.id);trigger.setAttribute('aria-expanded','false');trigger.setAttribute('aria-label',label);
  const choices=[],items=new Map();let listeners=null,disposed=false;
  const options=scrollOptionsHeight===null?popup:document.createElement('div');
  if(options!==popup){options.className='area-scroll-options';popup.append(options);}
  const icon=value=>{const node=document.createElement('ha-icon');node.setAttribute('icon',value);node.setAttribute('aria-hidden','true');return node;};
  const close=(focus=false)=>{if(typeof popup.hidePopover==='function'&&popup.matches?.(':popover-open'))popup.hidePopover();popup.hidden=true;trigger.setAttribute('aria-expanded','false');listeners?.abort();listeners=null;if(focus)trigger.focus();};
  let displayedItem,displayedName;
  const sync=()=>{
    if(disposed)return;
    const item=items.get(select.value),name=item?.name??(select.selectedOptions?.[0]?.textContent||T.noArea);
    if(item!==displayedItem||name!==displayedName){
      const selected=item??{name,icon:'mdi:map-marker-off-outline'};
      const text=document.createElement('span'),chevron=document.createElement('span');text.textContent=name;chevron.innerHTML=libraryChevron();chevron.className='area-chevron';
      trigger.replaceChildren(...(renderItem?[renderItem(selected),chevron]:[icon(selected.icon),text,chevron]));
      displayedItem=item;displayedName=name;
    }
    if(trigger.disabled!==select.disabled)trigger.disabled=select.disabled;
    for(const attr of ['aria-invalid','aria-describedby']){
      const value=select.getAttribute?.(attr);
      if(trigger.getAttribute?.(attr)===value)continue;
      if(value==null)trigger.removeAttribute?.(attr);else trigger.setAttribute(attr,value);
    }
    for(const button of choices){
      const selected=button.dataset.areaValue===select.value,pressed=String(selected),tabIndex=selected?0:-1;
      if(button.getAttribute?.('aria-selected')!==pressed)button.setAttribute('aria-selected',pressed);
      if(button.tabIndex!==tabIndex)button.tabIndex=tabIndex;
    }
    if(trigger.disabled&&!popup.hidden)close();
  };
  const add=(parent,item,noArea=false)=>{
    items.set(item.id,item);const button=document.createElement('button'),text=document.createElement('span');button.type='button';button.className='area-option';button.dataset.areaValue=item.id;if(noArea)button.dataset.noArea='';button.setAttribute('role','option');text.textContent=item.name;button.append(...(renderItem?[renderItem(item)]:[icon(item.icon),text]));
    button.onclick=()=>{if(disposed||select.disabled||trigger.disabled||button.disabled)return;select.value=item.id;sync();close(true);select.dispatchEvent(new Event('input',{bubbles:true}));select.dispatchEvent(new Event('change',{bubbles:true}));};
    choices.push(button);parent.append(button);
  };
  const divider=parent=>{
    const line=document.createElement('div');line.className='area-action-divider';line.setAttribute('role','presentation');parent.append(line);
  };
  if(empty)add(options,{id:'',name:T.noArea,icon:'mdi:map-marker-off-outline'},true);
  for(const group of groups){
    if(group.dividerBefore)divider(options);
    const section=document.createElement('div');if(group.name){const heading=document.createElement('div'),text=document.createElement('span');section.setAttribute('role','group');section.setAttribute('aria-label',group.name);heading.className='area-floor';heading.dataset.floorHeading=group.id||'';text.textContent=group.name;if(group.icon)heading.append(icon(group.icon));heading.append(text);section.append(heading);}for(const item of group.areas)add(section,item);options.append(section);
  }
  if(action){
    const footer=document.createElement('div'),button=document.createElement('button');
    footer.className='area-action-footer';footer.setAttribute('role','presentation');
    button.type='button';button.className='area-footer-action';button.textContent=action.label;
    button.setAttribute('role','option');button.setAttribute('aria-label',action.accessibleLabel);
    button.onclick=()=>{if(disposed||select.disabled||trigger.disabled)return;close(true);action.run();};
    choices.push(button);footer.append(button);divider(popup);popup.append(footer);
  }
  const place=()=>{
    // The bounded category list reserves the divider, action and popup borders.
    const footerHeight=55,preferredHeight=scrollOptionsHeight===null?360:scrollOptionsHeight+footerHeight;
    const rect=trigger.getBoundingClientRect(),width=Math.min(rect.width*popupWidthScale,(view?.innerWidth||1200)-16),below=(view?.innerHeight||800)-rect.bottom-12,above=rect.top-12,up=below<(scrollOptionsHeight===null?160:preferredHeight)&&above>below,height=Math.max(80,Math.min(preferredHeight,up?above:below));
    popup.style.width=`${width}px`;popup.style.left=`${Math.max(8,Math.min(rect.left,(view?.innerWidth||1200)-width-8))}px`;popup.style.top=up?'auto':`${rect.bottom+4}px`;popup.style.bottom=up?`${(view?.innerHeight||800)-rect.top+4}px`:'auto';popup.style.maxHeight=`${height}px`;
    if(options!==popup)options.style.maxHeight=`${Math.min(scrollOptionsHeight,Math.max(0,height-footerHeight))}px`;
  };
  const open=()=>{
    if(disposed||select.disabled||trigger.disabled||!choices.length)return;sync();place();popup.hidden=false;
    if(typeof popup.showPopover==='function')popup.showPopover();trigger.setAttribute('aria-expanded','true');
    listeners?.abort();listeners=new AbortController();view?.addEventListener?.('resize',()=>close(),{signal:listeners.signal});view?.addEventListener?.('scroll',event=>{if(!popup.contains(event.target))close();},{capture:true,signal:listeners.signal});
    (choices.find(row=>row.dataset.areaValue===select.value)||choices[0]).focus();
  };
  trigger.onclick=()=>popup.hidden?open():close(true);
  trigger.onkeydown=event=>{if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();open();}};
  popup.ontoggle=event=>{if(event.newState==='closed')close();};
  popup.onkeydown=event=>{
    if(disposed)return;
    if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close(true);return;}
    const index=choices.indexOf(event.target);let next;
    if(event.key==='ArrowDown')next=(index+1)%choices.length;else if(event.key==='ArrowUp')next=(index-1+choices.length)%choices.length;else if(event.key==='Home')next=0;else if(event.key==='End')next=choices.length-1;
    else if(event.key.length===1&&!event.ctrlKey&&!event.metaKey){for(let step=1;step<=choices.length;step++){const candidate=(index+step)%choices.length;if((items.get(choices[candidate].dataset.areaValue)?.name??choices[candidate].textContent).toLocaleLowerCase().startsWith(event.key.toLocaleLowerCase())){next=candidate;break;}}}
    if(next!==undefined){event.preventDefault();choices[next].focus();}
  };
  const dialog=select.closest?.('dialog'),dialogClosed=()=>close();dialog?.addEventListener('close',dialogClosed);
  select.addEventListener('change',sync);
  select.syncSelectionPicker=sync;
  if(options!==popup)select.selectionPickerTrigger=trigger;
  select.syncAreaPicker=()=>{const disabled=trigger.disabled;sync();trigger.disabled||=disabled;if(trigger.disabled)close();};
  const dispose=()=>{if(disposed)return;disposed=true;close();select.removeEventListener('change',sync);dialog?.removeEventListener('close',dialogClosed);if(select.disposeAreaPicker===dispose){delete select.syncSelectionPicker;delete select.syncAreaPicker;delete select.disposeAreaPicker;delete select.selectionPickerTrigger;}};
  select.disposeAreaPicker=dispose;
  host.append(trigger,popup);sync();return host;
}

export const areaPickerStyles=`
  .area-picker{margin-inline-start:var(--board-field-inset);width:calc(100% - var(--board-field-inset));min-width:0;}
  .area-trigger{display:flex;align-items:center;gap:10px;width:100%;min-height:44px;padding:8px 12px;text-align:start;}
  .area-trigger>span:not(.area-chevron){flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  .area-chevron svg{width:14px;height:14px;fill:none;stroke:var(--vh-text-accent);stroke-width:1.7;transform:rotate(90deg);}
  .area-picker ha-icon,.area-options ha-icon{width:20px;height:20px;flex:none;color:var(--vh-accent-color);}
  .area-options{position:fixed;inset:auto;margin:0;padding:4px 0;overflow:auto;box-sizing:border-box;border:1px solid var(--divider-color);border-radius:8px;background:var(--card-background-color);color:var(--vh-text-primary);box-shadow:0 8px 24px rgb(0 0 0 / .3);}
  .area-action-divider{margin:6px 10px;border-top:1px solid var(--divider-color);}
  .area-action-footer{display:flex;justify-content:center;padding:2px 10px 6px;}
  .area-options .area-action-divider{margin-inline:8px;border-color:var(--vh-text-accent);}
  :host .area-options button.area-footer-action{width:100%;min-height:34px;padding:4px 12px;border:1px solid transparent;background:transparent;color:var(--vh-text-accent);}
  :host .area-options button.area-footer-action:is(:hover,:focus-visible){background:var(--vh-surface-selected);}
  .area-floor{display:flex;align-items:center;gap:8px;padding:10px 12px;color:var(--vh-text-primary);background:color-mix(in srgb,var(--vh-accent-color) 14%,var(--vh-surface-inset));border-block:1px solid var(--vh-border-subtle);font-weight:600;}
  :host .area-picker .area-options button.area-option{display:flex;align-items:center;justify-content:flex-start;gap:10px;width:100%;min-height:36px;padding:7px 12px 7px 32px;border:0;border-radius:0;background:transparent;color:var(--vh-text-primary);text-align:start;}
  :host .area-picker .area-options button.area-option[data-no-area]{padding-inline-start:12px;}
  :host .area-picker .area-options button.area-option[aria-selected="true"],:host .area-picker .area-options button.area-option:hover{background:var(--secondary-background-color);}
  label[data-invalid="true"] .area-trigger{border-color:var(--vh-text-error);}
`;
