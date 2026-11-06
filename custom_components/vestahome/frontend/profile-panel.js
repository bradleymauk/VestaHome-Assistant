// HA has a fixed product identity. Authentication identity remains server-owned.
import {authorBadge,ASSISTANT_AUTHOR} from './author-badge.js';
import {presentationSettings} from './presentation-settings.js';
import {boardFeedback} from './board-feedback.js';
import {savedFeedback} from './dialog-chrome.js';
export const PROFILE_TEXT=Object.freeze({name:'VestaHome Assistant',title:'Customization',previews:'Board previews',description:'Choose how boards appear in VestaHome.',simple:'simple',realistic:'realistic',save:'save',cancel:'cancel',failed:'Customization could not be saved.'});
export class ProfilePanel{
  constructor(panel){
    this.panel=panel;this.name=ASSISTANT_AUTHOR;
    this.row=document.createElement('div');this.row.className='profile-setting profile-fixed';
    const name=document.createElement('span');name.textContent=this.name;
    this.row.append(authorBadge(this.name),name);
    this.form=document.createElement('form');this.form.className='settings-customization-controls';this.form.append(this.row);
    const heading=document.createElement('h4'),description=document.createElement('p');heading.textContent=PROFILE_TEXT.previews;description.textContent=PROFILE_TEXT.description;description.className='muted';this.form.append(heading,description);
    this.choices=document.createElement('div');this.choices.className='settings-preview-choices';this.choices.setAttribute('role','radiogroup');this.choices.setAttribute('aria-label',PROFILE_TEXT.previews);this.buttons=[];
    for(const style of ['simple','realistic']){
      const button=document.createElement('button'),board=document.createElement('div'),caption=document.createElement('span');button.type='button';button.dataset.previewStyle=style;button.setAttribute('role','radio');board.className='board';board.dataset.finish='Black';board.setAttribute('aria-hidden','true');caption.textContent=PROFILE_TEXT[style];
      const cells=Array(132).fill('Blank'),glyphs=panel.workspace.capabilities?.glyphs||{};for(const [line,text] of [[2,'WELCOME TO'],[3,'VESTAHOME']])for(const [index,character] of [...text].entries())cells[line*22+Math.floor((22-text.length)/2)+index]=glyphs[character]||'Blank';
      for(let row=0;row<6;row++){cells[row*22]='Orange';cells[row*22+21]='Blue';}
      panel.workspace.paintBoard(board,cells,panel.workspace.capabilities.display,-1,[],'Board preview example');button.append(board,caption);button.onclick=()=>{this.draft=style;this.sync();};button.onkeydown=event=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){event.preventDefault();this.draft=event.key==='Home'?'simple':event.key==='End'?'realistic':this.draft==='simple'?'realistic':'simple';this.sync();this.buttons.find(row=>row.dataset.previewStyle===this.draft).focus();}};this.choices.append(button);this.buttons.push(button);
    }
    this.feedback=document.createElement('p');this.feedback.dataset.customizationError='';boardFeedback(this.feedback);const footer=document.createElement('footer'),cancel=document.createElement('button');this.saveButton=document.createElement('button');cancel.type='button';cancel.textContent=PROFILE_TEXT.cancel;cancel.onclick=()=>panel.close();this.saveButton.type='submit';this.saveButton.className='primary';this.saveButton.textContent=PROFILE_TEXT.save;footer.append(cancel,this.saveButton);this.form.append(this.choices,this.feedback,footer);panel.q('[data-customization]').append(this.form);this.form.onsubmit=event=>{event.preventDefault();this.save();};this.open();
  }
  sync(){for(const button of this.buttons){const selected=button.dataset.previewStyle===this.draft;button.setAttribute('aria-checked',String(selected));button.tabIndex=selected?0:-1;}}
  open(){this.draft=this.panel.current.previewStyle||'realistic';boardFeedback(this.feedback);this.sync();}
  save(){const previous=this.panel.current;try{const next=presentationSettings({...previous,previewStyle:this.draft});this.panel.apply(next);if(!this.panel.preference.write(next)){this.panel.apply(previous);throw new Error();}boardFeedback(this.feedback);return savedFeedback(this.saveButton);}catch{boardFeedback(this.feedback,PROFILE_TEXT.failed,'error');}}
  disconnect(){this.open();}
}
