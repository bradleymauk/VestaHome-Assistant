import {buttonFamily} from './button-families.js';
import {boardIdentity} from './board-identity.js';
import {trashButton} from './library-icons.js';
import {themedTooltip} from './themed-tooltip.js';

export const ACTION_STATES=Object.freeze({ready:'Ready',running:'Running',unavailable:'Unavailable',unknown:'State unavailable'});
export const actionElement=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
const icon=name=>{const node=actionElement('ha-icon');node.setAttribute('icon',name);node.setAttribute('aria-hidden','true');return node;};
export function actionState(action){return action?.available===false?'unavailable':action?.state||'unknown';}
export function actionStateBadge(action){
  const status=actionState(action),badge=actionElement('span'),help=actionElement('span',ACTION_STATES[status]);badge.className='script-state-badge';badge.dataset.actionState=status;badge.tabIndex=0;badge.setAttribute('aria-label',ACTION_STATES[status]);
  badge.append(icon(({ready:'mdi:check-circle-outline',running:'mdi:play-circle-outline',unavailable:'mdi:alert-circle-outline',unknown:'mdi:help-circle-outline'})[status]));themedTooltip(badge,help);return badge;
}

export function publishActionCard(target,actions,{choose,inspect,remove,text,hass,identity=target}){
  const card=actionElement('article'),heading=actionElement('h4'),body=actionElement('div');heading.append(boardIdentity({...identity,...target},hass));
  card.className='publish-action-card';card.dataset.entryId=target.entry_id;heading.className='publish-action-board-title';body.className='publish-action-card-content';
  const selected=target.selection,action=selected?actions.find(row=>row.registry_id===selected.registry_id):null;
  if(selected){
    const details=actionElement('div'),name=actionElement(action&&target.available?'a':'span',selected.entity_id.startsWith('script.')?action?.name||text.missing:text.unsupported);
    details.className='publish-action-identity';name.className='publish-action-name';
    if(action&&target.available){name.href=`/vestahome?more-info-entity-id=${encodeURIComponent(action.entity_id)}`;name.onclick=event=>{if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;event.preventDefault();inspect(target,action);};}
    const state=actionStateBadge(target.available?action:{available:false});state.className+=' publish-action-state';
    details.append(name,state);body.append(icon('mdi:script-text-outline'),details);
  }else{const empty=actionElement('span',text.noneAttached);empty.className='publish-action-empty';body.append(empty);}
  const commands=actionElement('div');commands.className='publish-action-card-actions';
  if(selected){const clear=actionElement('button');clear.type='button';trashButton(clear,`${text.remove}: ${target.name}`);clear.onclick=()=>remove?.(target);commands.append(clear);}
  const button=buttonFamily(actionElement('button',selected?text.replace:text.attach),'Primary');button.type='button';button.className='primary';
  button.setAttribute('aria-label',`${selected?text.replace:text.attach}: ${target.name}`);button.onclick=()=>choose(target,button);commands.append(button);body.append(commands);card.append(heading,body);return card;
}
