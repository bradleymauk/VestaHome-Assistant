// The Guide shares logical cell rendering, enlarged to WPF's 60x66 samples.
export function guideBit(workspace,value){
  if(value==='Heart'||value==='Degree')value=workspace.specialBit||'Heart';
  const visual=document.createElement('span');visual.className='cell';visual.textContent=workspace.capabilities.display[value]||(value==='Heart'?'♥':'');visual.dataset.color=value;visual.dataset.finish=workspace.getAttribute?.('finish')||'Black';visual.setAttribute('aria-label',value);return visual;
}

export class GuideBitHover {
  constructor(dialog,workspace){
    this.dialog=dialog;this.workspace=workspace;this.host=document.createElement('div');this.host.className='guide-bit-tooltip';this.host.hidden=true;this.host.setAttribute('role','tooltip');dialog.append(this.host);
    dialog.addEventListener('close',()=>this.cancel());dialog.addEventListener('scroll',()=>this.cancel(),true);dialog.addEventListener('pointerdown',()=>this.cancel(),true);
    dialog.addEventListener('keydown',event=>{if(event.key==='Escape'&&!this.host.hidden){event.preventDefault();event.stopPropagation();this.cancel();}},true);
  }
  bind(row,entry){
    row.tabIndex=0;row.setAttribute('aria-label',entry.key);
    const start=event=>{if(event.pointerType==='touch')return;this.cancel();this.timer=setTimeout(()=>{this.timer=null;this.show(row,entry);},400);};
    row.addEventListener('pointerenter',start);row.addEventListener('focus',start);row.addEventListener('pointerleave',()=>this.cancel());row.addEventListener('blur',()=>this.cancel());
  }
  cancel(){clearTimeout(this.timer);this.timer=null;this.host.hidden=true;this.host.replaceChildren();this.viewport?.removeEventListener('resize',this.resize);this.viewport=null;}
  show(row,entry){
    if(!this.dialog.open||!row.isConnected)return;
    const values=document.createElement('span');values.className='guide-bit-values';
    for(const [index,value]of entry.values.entries()){if(index){const dash=document.createElement('span');dash.textContent='–';values.append(dash);}values.append(guideBit(this.workspace,value));}
    const shortcut=document.createElement('span');shortcut.textContent=entry.key;this.host.replaceChildren(values,shortcut);this.host.setAttribute('aria-label',entry.key);this.host.hidden=false;
    const box=row.getBoundingClientRect(),view=row.ownerDocument.defaultView,bounds=this.host.getBoundingClientRect();
    this.host.style.left=Math.max(8,Math.min(box.left,view.innerWidth-bounds.width-8))+'px';
    this.host.style.top=Math.max(8,Math.min(box.bottom+8+bounds.height<=view.innerHeight-8?box.bottom+8:box.top-bounds.height-8,view.innerHeight-bounds.height-8))+'px';
    this.viewport=view;this.resize=()=>this.cancel();view.addEventListener('resize',this.resize);
  }
}
