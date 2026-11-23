import {dialogChrome} from './dialog-chrome.js';
import {buttonFamily} from './button-families.js';
import {actionStateBadge,actionElement as element} from './publish-action-cards.js';
import {boardIdentity} from './board-identity.js';
import {trashButton} from './library-icons.js';
import {scriptGroups,scriptPickerMetadata} from './script-picker-details.js';
import {boardFeedback} from './board-feedback.js';

// The popup borrows a frozen catalog/baseline; only its explicit commit calls the existing save owner.
export class PublishActionPicker{
  constructor(owner,target,opener,text){
    this.owner=owner;this.target=target;this.current=owner.current;this.epoch=owner.epoch;this.opener=opener;this.text=text;
    this.dialog=element('dialog');this.dialog.className='publish-action-picker';
    const heading=element('h2',target.selection?text.replaceTitle:text.attachTitle),subtitle=element('div');subtitle.className='publish-action-picker-subtitle';
    const identity=owner.workspace.boardSettings?.boards.find(row=>row.entry_id===target.entry_id)||owner.workspace.capabilities?.boards.find(row=>row.entry_id===target.entry_id)||target;
    subtitle.append(boardIdentity({...identity,...target},owner.workspace.hass));
    this.search=element('input');this.search.type='search';this.search.placeholder=text.search;this.search.setAttribute('aria-label',text.search);
    this.choices=element('select');this.choices.hidden=true;this.choices.setAttribute('aria-label',text.action);this.key=target.selection?.registry_id||'';
    this.list=element('div');this.list.className='script-picker-list';this.list.setAttribute('role','listbox');this.list.setAttribute('aria-label',text.action);this.buttons=[];this.metadata=null;
    this.empty=element('p',text.empty);this.empty.className='muted';
    const fields=element('div');fields.className='publish-action-picker-fields';const searchLabel=element('label',text.search);searchLabel.append(this.search);fields.append(searchLabel,element('span',text.action),this.list,this.choices,this.empty);
    this.feedback=element('p');const footer=element('footer');
    this.remove=element('button');trashButton(this.remove,text.remove);this.remove.type='button';this.remove.hidden=!target.selection;this.remove.onclick=()=>this.commit('');
    const cancel=element('button',text.cancel);cancel.type='button';cancel.dataset.close='';cancel.onclick=()=>this.close();
    this.confirm=buttonFamily(element('button',target.selection?text.replace:text.attach),'Primary');this.confirm.className='primary';this.confirm.type='button';this.confirm.onclick=()=>this.commit(this.key);
    footer.append(cancel,this.remove,this.confirm);this.dialog.append(heading,subtitle,fields,this.feedback,footer);owner.workspace.shadowRoot.append(this.dialog);
    this.search.oninput=()=>this.options();this.choices.onchange=()=>{this.key=this.choices.value;this.lock();};this.list.onkeydown=event=>this.keydown(event);
    this.dialog.oncancel=event=>{event.preventDefault();this.close();};this.dialog.onclose=()=>this.retire();dialogChrome(this.dialog);this.options();this.dialog.showModal();this.search.focus();this.loadMetadata();
  }
  admitted(){return this.owner.current===this.current&&this.owner.active(this.epoch)&&!this.owner.busy;}
  lock(){const row=this.current.actions.find(action=>action.registry_id===this.key),visible=[...this.choices.options].some(option=>option.value===this.key&&!option.disabled);this.confirm.disabled=!this.admitted()||!visible||!row?.available;for(const button of this.buttons){const selected=button.dataset.scriptChoice===this.key;button.setAttribute('aria-selected',String(selected));button.tabIndex=selected?0:-1;}if(!this.buttons.some(button=>button.tabIndex===0)){const first=this.buttons.find(button=>!button.disabled);if(first)first.tabIndex=0;}}
  options(){
    const focused=this.dialog?.getRootNode?.().activeElement?.closest?.('[data-script-choice]')?.dataset.scriptChoice;
    const query=this.search.value.trim().toLocaleLowerCase();this.choices.replaceChildren();this.list.replaceChildren();this.buttons=[];let count=0;
    const header=element('div');header.className='script-picker-head';header.append(element('span','Name'),element('span','Area'));this.list.append(header);
    for(const group of scriptGroups(this.current.actions,this.owner.workspace.hass,this.metadata,query)){
      const section=element('div');
      if(group.name!=='Scripts'){
        const heading=element('h3',group.name);section.setAttribute('role','group');section.setAttribute('aria-label',group.name);heading.className='script-picker-category';section.append(heading);
      }
      for(const row of group.rows){
        const option=element('option',row.name);option.value=row.registry_id;option.disabled=!row.available;this.choices.append(option);
        const button=element('button'),icon=element('ha-icon'),name=element('span',row.name),area=element('span',row.area);button.type='button';button.className='script-picker-row';button.dataset.scriptChoice=row.registry_id;button.setAttribute('role','option');button.setAttribute('aria-label',`${row.name} · ${row.area}`);button.disabled=!row.available;icon.setAttribute('icon',row.icon);icon.setAttribute('aria-hidden','true');area.className='script-picker-area';button.append(icon,name,area,actionStateBadge(row));button.onclick=()=>{if(button.disabled||!this.admitted())return;this.key=row.registry_id;this.choices.value=this.key;this.lock();};this.buttons.push(button);section.append(button);count++;
      }this.list.append(section);
    }
    this.choices.value=this.key;this.empty.hidden=count!==0;this.lock();if(focused)this.buttons.find(button=>button.dataset.scriptChoice===focused)?.focus();
  }
  keydown(event){const enabled=this.buttons.filter(button=>!button.disabled),current=enabled.findIndex(button=>button.contains(event.target));let index;if(event.key==='ArrowDown')index=(current+1)%enabled.length;else if(event.key==='ArrowUp')index=(current-1+enabled.length)%enabled.length;else if(event.key==='Home')index=0;else if(event.key==='End')index=enabled.length-1;if(index!==undefined&&enabled[index]){event.preventDefault();enabled[index].focus();enabled[index].click();}}
  async loadMetadata(){
    const hass=this.owner.workspace.hass;if(!hass?.callWS)return;const connection=hass.connection;
    const current=()=>this.dialog.open&&this.admitted()&&this.owner.workspace.hass?.connection===connection;
    try{const metadata=await scriptPickerMetadata(hass,this.current.actions,current);if(!metadata||!current())return;this.metadata=metadata;this.options();boardFeedback(this.feedback);}
    catch{if(current())boardFeedback(this.feedback,'Script categories and Areas could not be refreshed. Close and reopen this picker to try again.','error');}
  }
  async commit(key){if(!this.admitted()){this.close();return;}const target=this.target;this.close();await this.owner.persist(target,key);if(this.owner.active(this.epoch))this.owner.focusTarget(target.entry_id);}
  close(){if(this.dialog.open)this.dialog.close();this.retire();}
  retire(){if(this.owner.picker===this)this.owner.picker=null;this.dialog.remove();if(this.opener?.isConnected)this.opener.focus();}
}
