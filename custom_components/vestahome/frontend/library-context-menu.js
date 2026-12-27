import {libraryTrashButtons} from './library-icons.js';

export function libraryMenuPosition(point,size,viewport) {
  return {left:Math.max(12,Math.min(point.x,viewport.width-size.width-12)),top:Math.max(12,Math.min(point.y,viewport.height-size.height-12))};
}

// Owns only the transient menu, origin and viewport subscription. Admission,
// point/generation checks and durable actions remain with their existing owners.
export class LibraryContextMenu {
  constructor(api) {
    if(!api.dialog){
      const {workspace,label}=api;
      const dialog=document.createElement('dialog'),choices=document.createElement('div');
      dialog.className='library-context';choices.setAttribute('role','menu');
      if(label){dialog.setAttribute('aria-label',label);choices.setAttribute('aria-label',label);}
      dialog.append(choices);workspace.shadowRoot.append(dialog);
      api={...api,dialog,choices,viewport:()=>workspace.ownerDocument.defaultView,active:()=>workspace.shadowRoot.activeElement};
    }
    this.api=api;
    const {dialog}=api;
    dialog.onclose=()=>{if(!dialog.open)this.close(false);};
    dialog.oncancel=event=>{event.preventDefault();this.close();};
    dialog.onclick=event=>{const box=dialog.getBoundingClientRect();if(event.target===dialog&&(event.clientX<box.left||event.clientX>box.right||event.clientY<box.top||event.clientY>box.bottom))this.close();};
    dialog.onkeydown=event=>this.key(event);
  }
  close(restore=true) {
    const target=this.target;this.target=null;this.scrollPositions=null;
    this.viewport?.removeEventListener('resize',this.resize);this.viewport=null;this.resize=null;
    if(this.api.dialog.open)this.api.dialog.close();this.api.choices.replaceChildren();
    if(restore&&target?.row.isConnected&&!target.row.disabled&&this.api.canRestore(target))target.row.focus();
  }
  show(target,actions,event) {
    this.close(false);this.target=target;
    const {dialog,choices}=this.api;
    try {
      let first=true;
      choices.replaceChildren(...actions.map(choice=>{const button=document.createElement('button');button.type='button';button.setAttribute('role','menuitem');button.disabled=choice.disabled===true;button.tabIndex=!button.disabled&&first?0:-1;if(!button.disabled)first=false;button.textContent=choice.label;button.dataset.contextAction=choice.action;button.onclick=()=>{if(!button.disabled&&this.target===target)return this.api.choose(choice.action);};return button;}));
      // Native right-click can queue a scroll event before the menu exists.
      // Dismiss only if an actual position changes after this opening snapshot.
      const surface=this.api.surface;this.scrollPositions=new Map((surface?[surface,...surface.querySelectorAll('*')]:[]).map(node=>[node,[node.scrollLeft||0,node.scrollTop||0]]));
      libraryTrashButtons(choices);dialog.showModal();
      const anchor=target.row.getBoundingClientRect(),viewport=this.api.viewport();
      const point=event&&(event.clientX||event.clientY)?{x:event.clientX,y:event.clientY}:{x:anchor.left,y:anchor.bottom};
      const position=libraryMenuPosition(point,dialog.getBoundingClientRect(),{width:viewport.innerWidth,height:viewport.innerHeight});dialog.style.left=position.left+'px';dialog.style.top=position.top+'px';
      this.viewport=viewport;this.resize=()=>{if(this.target===target)this.close();};viewport.addEventListener('resize',this.resize);
      return [...choices.querySelectorAll('button')].find(button=>!button.disabled);
    } catch(error) {this.close(false);throw error;}
  }
  scroll(event) {
    if(!this.target)return;
    const before=this.scrollPositions?.get(event.target);
    if(!before||before[0]!==event.target.scrollLeft||before[1]!==event.target.scrollTop)this.close(false);
  }
  key(event) {
    if(event.key==='Escape'||event.key==='Tab'){if(event.key==='Escape')event.preventDefault();this.close();return;}
    const buttons=[...this.api.choices.querySelectorAll('button')].filter(button=>!button.disabled),index=buttons.indexOf(this.api.active());let next;
    if(event.key==='ArrowDown')next=(index+1)%buttons.length;else if(event.key==='ArrowUp')next=(index-1+buttons.length)%buttons.length;else if(event.key==='Home')next=0;else if(event.key==='End')next=buttons.length-1;else return;
    if(!buttons.length)return;event.preventDefault();buttons.forEach((button,position)=>button.tabIndex=position===next?0:-1);buttons[next].focus();
  }
}
