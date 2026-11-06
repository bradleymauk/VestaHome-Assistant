import {CategorySettingsPanel} from './category-settings-panel.js';
import {RotationCategorySettings} from './rotation-category-settings.js';
import {UI_LABELS,ROTATION_LABELS} from './board-labels.js';
import {LIBRARY_EXPANDER_ICON} from './library-icons.js';

// Exactly one section owns the live rows and footer. Switching retires inline
// edits and outstanding read callbacks before another section can adopt data.
export class ApplicationCategorySettings{
  constructor(settings){
    this.settings=settings;this.host=settings.q('[data-category-settings]');this.selected='boards';this.sections=new Map();
    for(const [name,label,Panel]of [['boards',UI_LABELS.Boards,CategorySettingsPanel],['rotations',ROTATION_LABELS.Rotations,RotationCategorySettings]]){
      const section=document.createElement('section');section.dataset.categorySection=name;section.className='settings-category-section';
      section.innerHTML=`<button type="button" class="settings-category-expander" data-category-expander aria-expanded="false" aria-controls="settings-category-${name}-body">${LIBRARY_EXPANDER_ICON}<span>${label}</span></button><div id="settings-category-${name}-body" class="settings-category-card" data-category-body><div class="settings-category-toolbar" data-category-toolbar></div><div data-category-settings></div></div>`;
      this.host.append(section);const facade={workspace:settings.workspace,dialog:settings.dialog,q:selector=>section.querySelector(selector)};
      Object.defineProperty(facade,'pageName',{get:()=>settings.pageName==='categories'&&this.selected===name?'categories':''});
      const panel=new Panel(facade),footer=document.createElement('div');footer.dataset.categoryFooter=name;
      for(const key of ['refresh','error','status','outcome','retry'])footer.append(panel.q('[data-category-'+key+']'));
      section.append(footer);const header=section.querySelector('[data-category-expander]');header.onclick=()=>this.switchTo(this.selected===name?(name==='boards'?'rotations':'boards'):name);
      this.sections.set(name,{panel,section,header,footer,body:section.querySelector('[data-category-body]')});
    }
    this.sync();
  }
  sync(){for(const [name,row]of this.sections){const active=this.selected===name;row.header.setAttribute('aria-expanded',String(active));row.body.hidden=row.footer.hidden=!active;}}
  switchTo(name){if(name===this.selected||!this.sections.has(name)||this.settings.workspace.libraryPanel.working)return;this.sections.get(this.selected).panel.close();this.selected=name;this.sync();return this.open();}
  open(){this.sync();return this.sections.get(this.selected).panel.open();}
  close(){for(const row of this.sections.values())row.panel.close();}
}
