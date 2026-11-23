import {selectionPicker} from './area-picker.js';
import {authorBadge} from './author-badge.js';
import {CONNECTED_COMPUTER_TEXT as T} from './connected-computer-text.js';

// Protocol identities remain option values. Display attribution comes only
// from the verified management projection, including its missing-name policy.
export function computerPicker(select,computers,profiles){
  const items=[{id:'',name:T.choose},...computers.map(row=>{
    const profile=profiles?.[row.group],username=profile?.name||T.userUnavailable,computer=row.label||T.computerUnavailable;
    return {id:row.client,name:`${username} ${computer}`,username,computer,accent:profile?.accent};
  })];
  const host=selectionPicker(select,{groups:[{areas:items}],label:T.target,popupWidthScale:2,renderItem:item=>{
    const content=document.createElement('span');content.className='computer-picker-identity';
    if(!item.id){content.textContent=T.choose;return content;}
    const badge=authorBadge(item.username===T.userUnavailable?null:item.username,{accent:item.accent,showTooltip:false});
    badge.setAttribute('aria-hidden','true');
    const lines=document.createElement('span'),username=document.createElement('span'),computer=document.createElement('span');
    lines.className='computer-picker-lines';username.textContent=item.username;computer.textContent=item.computer;
    lines.append(username,computer);content.append(badge,lines);return content;
  }});
  host.className+=' connected-computer-picker';return host;
}
