import {DelayedHover} from './board-hover.js';

// The Guide shares logical cell rendering, enlarged to WPF's 60x66 samples.
export function guideBit(workspace,value){
  if(value==='Heart'||value==='Degree')value=workspace.specialBit||'Heart';
  const visual=document.createElement('span');visual.className='cell';visual.textContent=workspace.capabilities.display[value]||(value==='Heart'?'♥':'');visual.dataset.color=value;visual.dataset.finish=workspace.getAttribute?.('finish')||'Black';visual.setAttribute('aria-label',value);return visual;
}

export class GuideBitHover extends DelayedHover {
  constructor(dialog,workspace){
    super(dialog,'guide-bit-tooltip');this.workspace=workspace;
  }
  bind(row,entry){
    row.tabIndex=0;row.setAttribute('aria-label',entry.key);
    this.bindDelay(row,()=>this.show(row,entry));
  }
  cancel(){super.cancel();this.host.replaceChildren();}
  show(row,entry){
    if(!this.dialog.open||!row.isConnected)return;
    const values=document.createElement('span');values.className='guide-bit-values';
    for(const [index,value]of entry.values.entries()){if(index){const dash=document.createElement('span');dash.textContent='–';values.append(dash);}values.append(guideBit(this.workspace,value));}
    const shortcut=document.createElement('span');shortcut.textContent=entry.key;this.host.replaceChildren(values,shortcut);this.host.setAttribute('aria-label',entry.key);this.host.hidden=false;
    const box=row.getBoundingClientRect(),view=row.ownerDocument.defaultView,bounds=this.host.getBoundingClientRect();
    this.host.style.left=Math.max(8,Math.min(box.left,view.innerWidth-bounds.width-8))+'px';
    this.host.style.top=Math.max(8,Math.min(box.bottom+8+bounds.height<=view.innerHeight-8?box.bottom+8:box.top-bounds.height-8,view.innerHeight-bounds.height-8))+'px';
    this.watchViewport(view);
  }
}
