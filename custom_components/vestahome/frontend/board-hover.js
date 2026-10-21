// Read-only previews share one lifetime owner. Readers supply generation fences.
export class BoardHover {
  constructor(dialog,paint,{escapeThrough=()=>false}={}) {
    this.dialog=dialog;this.paint=paint;this.epoch=0;
    this.host=document.createElement('div');this.host.className='library-hover';this.host.hidden=true;this.host.setAttribute('role','tooltip');
    this.caption=document.createElement('div');this.board=document.createElement('div');this.board.className='board';this.host.append(this.caption,this.board);dialog.append(this.host);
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
      const result=await read();
      if(epoch!==this.epoch||!this.dialog.open||!row.isConnected||!valid())return;
      this.caption.textContent=result.name;this.paint(this.board,result.message);this.host.hidden=false;
      const box=row.getBoundingClientRect(),view=row.ownerDocument.defaultView,bounds=this.host.getBoundingClientRect();
      this.host.style.left=Math.max(8,Math.min(box.right+8,view.innerWidth-bounds.width-8))+'px';this.host.style.top=Math.max(8,Math.min(box.top,view.innerHeight-bounds.height-8))+'px';
      this.viewport=view;this.resize=()=>this.cancel();view.addEventListener('resize',this.resize);
    } catch { /* Hover cannot change selection or mutation outcomes. */ }
    finally {this.busy=false;}
  }
}
