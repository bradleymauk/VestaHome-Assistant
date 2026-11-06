// Read-only previews share one lifetime owner. Readers supply generation fences.
import {authorBadge} from './author-badge.js';
export function rowHoverPosition(anchor,bounds,viewport){
  const below=anchor.bottom+8,above=anchor.top-bounds.height-8;
  const top=below+bounds.height<=viewport.height-8?below:above>=8?above:null;
  return top===null?null:{left:Math.max(8,Math.min(anchor.left,viewport.width-bounds.width-8)),top};
}

export class BoardHover {
  constructor(dialog,paint,{escapeThrough=()=>false,settled=()=>{}}={}) {
    this.dialog=dialog;this.paint=paint;this.epoch=0;this.settled=settled;
    this.host=document.createElement('div');this.host.className='library-hover';this.host.hidden=true;this.host.setAttribute('role','tooltip');
    this.caption=document.createElement('div');this.caption.hidden=true;this.board=document.createElement('div');this.board.className='board';this.host.append(this.caption,this.board);dialog.append(this.host);
    dialog.addEventListener('close',()=>this.cancel());dialog.addEventListener('scroll',()=>this.cancel(),true);dialog.addEventListener('pointerdown',()=>this.cancel(),true);
    this.escape=event=>{if(event.key==='Escape'&&!this.host.hidden){if(!escapeThrough()){event.preventDefault();event.stopPropagation();}this.cancel();}};dialog.addEventListener('keydown',this.escape,true);
  }
  bind(row,read,valid=()=>true) {
    const start=event=>{if(event.pointerType==='touch')return;this.cancel();const epoch=this.epoch;this.timer=setTimeout(()=>{this.timer=null;this.show(row,read,valid,epoch);},400);};
    row.addEventListener('pointerenter',start);row.addEventListener('focus',start);row.addEventListener('pointerleave',()=>this.cancel());row.addEventListener('blur',()=>this.cancel());
  }
  cancel() {this.epoch++;clearTimeout(this.timer);this.timer=null;this.host.hidden=true;this.board.replaceChildren();this.viewport?.removeEventListener('resize',this.resize);this.viewport=null;}
  async show(row,read,valid,epoch=this.epoch) {
    if(this.busy||!this.dialog.open||!row.isConnected||!valid())return;this.busy=true;
    try {
      if(row.querySelector?.('.author-badge:hover,.author-badge:focus-visible,.script-state-badge:hover'))return;
      const group=row.closest?.('[data-saved-row],[data-deleted-row],.history-row');
      if(group?.querySelector('.library-inline-board-preview'))return;
      const result=await read();
      if(epoch!==this.epoch||!this.dialog.open||!row.isConnected||!valid())return;
      this.caption.replaceChildren(authorBadge(result.author,{date:result.captured_utc,installed:result.is_original===true,accent:result.author_accent}));const date=document.createElement('span');date.textContent=result.is_original===true?'installed':result.captured_utc?new Intl.DateTimeFormat(undefined,{month:'long',day:'numeric',year:'numeric'}).format(new Date(result.captured_utc)):'';this.caption.append(date);this.caption.hidden=!date.textContent&&!result.author;this.host.setAttribute('aria-label',result.name);this.paint(this.board,result.message);this.host.hidden=false;
      const box=row.getBoundingClientRect(),view=row.ownerDocument.defaultView,bounds=this.host.getBoundingClientRect();
      if(group){const anchor=group.getBoundingClientRect(),position=rowHoverPosition({left:box.left,top:anchor.top,bottom:anchor.bottom},bounds,{width:view.innerWidth,height:view.innerHeight});if(!position){this.host.hidden=true;return;}this.host.style.top=position.top+'px';this.host.style.left=position.left+'px';}
      else{this.host.style.left=Math.max(8,Math.min(box.right+8,view.innerWidth-bounds.width-8))+'px';this.host.style.top=Math.max(8,Math.min(box.top,view.innerHeight-bounds.height-8))+'px';}
      this.viewport=view;this.resize=()=>this.cancel();view.addEventListener('resize',this.resize);
    } catch { /* Hover cannot change selection or mutation outcomes. */ }
    finally {this.busy=false;this.settled();}
  }
}
