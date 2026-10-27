// HA has a fixed product identity. Authentication identity remains server-owned.
import {authorBadge,ASSISTANT_AUTHOR} from './author-badge.js';
export const PROFILE_TEXT=Object.freeze({name:'VestaHome Assistant'});
export class ProfilePanel{
  constructor(panel){
    this.panel=panel;this.name=ASSISTANT_AUTHOR;
    this.row=document.createElement('div');this.row.className='profile-setting profile-fixed';
    const name=document.createElement('span');name.textContent=this.name;
    this.row.append(authorBadge(this.name),name);
    panel.q('.settings-application-controls').prepend(this.row);
  }
  disconnect(){}
}
