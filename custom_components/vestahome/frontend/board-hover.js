// Read-only previews share one lifetime owner. Readers supply generation fences.
import {authorBadge} from './author-badge.js';
export function rowHoverPosition(anchor,bounds,viewport){
  const below=anchor.bottom+8,above=anchor.top-bounds.height-8;
  const top=below+bounds.height<=viewport.height-8?below:above>=8?above:null;
  return top===null?null:{left:Math.max(8,Math.min(anchor.left,viewport.width-bounds.width-8)),top};
}

export class DelayedHover {
  constructor(dialog,className,escapeThrough=()=>false) {
    this.dialog=dialog;this.epoch=0;
    this.host=document.createElement('div');this.host.className=className;this.host.hidden=true;this.host.setAttribute('role','tooltip');dialog.append(this.host);
    this.dismiss=()=>this.cancel();
    dialog.addEventListener('close',this.dismiss);dialog.addEventListener('scroll',this.dismiss,true);dialog.addEventListener('pointerdown',this.dismiss,true);
    dialog.addEventListener('keydown',event=>{
      if(event.key!=='Escape')return;
      if(!this.host.hidden&&!escapeThrough()){event.preventDefault();event.stopPropagation();}
      this.cancel();
    },true);
  }
  bindDelay(row,show) {
    const start=event=>{
      if(event.pointerType==='touch')return;
      this.cancel();const epoch=this.epoch;
      this.timer=setTimeout(()=>{this.timer=null;if(epoch===this.epoch)show(epoch);},400);
    };
    row.addEventListener('pointerenter',start);row.addEventListener('focus',start);
    row.addEventListener('pointerleave',this.dismiss);row.addEventListener('blur',this.dismiss);
  }
  watchViewport(view) {
    this.viewport=view;view.addEventListener('resize',this.dismiss);
  }
  cancel() {
    this.epoch++;clearTimeout(this.timer);this.timer=null;this.host.hidden=true;
    this.viewport?.removeEventListener('resize',this.dismiss);this.viewport=null;
  }
}

export class BoardHover extends DelayedHover {
  constructor(dialog,paint,{escapeThrough=()=>false,settled=()=>{}}={}) {
    super(dialog,'library-hover',escapeThrough);this.paint=paint;this.settled=settled;
    this.caption=document.createElement('div');this.caption.hidden=true;this.board=document.createElement('div');this.board.className='board';this.host.append(this.caption,this.board);
  }
  bind(row,read,valid=()=>true) {this.bindDelay(row,epoch=>this.show(row,read,valid,epoch));}
  cancel() {super.cancel();this.board.replaceChildren();}
  async show(row,read,valid,epoch=this.epoch) {
    if(this.busy||!this.dialog.open||!row.isConnected||!valid())return;this.busy=true;
    try {
      if(row.querySelector?.('.author-badge:hover,.author-badge:focus-visible,.script-state-badge:hover'))return;
      const group=row.closest?.('[data-saved-row],[data-deleted-row],.history-row');
      if(group?.querySelector('.library-inline-board-preview'))return;
      const result=await read();
      if(epoch!==this.epoch||!this.dialog.open||!row.isConnected||!valid())return;
      this.caption.replaceChildren(authorBadge(result.author,{date:result.captured_utc,installed:result.is_original===true,accent:result.author_accent}));const date=document.createElement('span');date.textContent=result.is_original===true?'bundled':result.captured_utc?new Intl.DateTimeFormat(undefined,{month:'long',day:'numeric',year:'numeric'}).format(new Date(result.captured_utc)):'';this.caption.append(date);this.caption.hidden=!date.textContent&&!result.author;this.host.setAttribute('aria-label',result.name);this.paint(this.board,result.message);this.host.hidden=false;
      const box=row.getBoundingClientRect(),view=row.ownerDocument.defaultView,bounds=this.host.getBoundingClientRect();
      if(group){const anchor=group.getBoundingClientRect(),position=rowHoverPosition({left:box.left,top:anchor.top,bottom:anchor.bottom},bounds,{width:view.innerWidth,height:view.innerHeight});if(!position){this.host.hidden=true;return;}this.host.style.top=position.top+'px';this.host.style.left=position.left+'px';}
      else{this.host.style.left=Math.max(8,Math.min(box.right+8,view.innerWidth-bounds.width-8))+'px';this.host.style.top=Math.max(8,Math.min(box.top,view.innerHeight-bounds.height-8))+'px';}
      this.watchViewport(view);
    } catch { /* Hover cannot change selection or mutation outcomes. */ }
    finally {this.busy=false;this.settled();}
  }
}
