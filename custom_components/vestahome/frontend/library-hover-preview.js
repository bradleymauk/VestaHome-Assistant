import {authorBadge} from './author-badge.js';
import {rowHoverPosition} from './board-hover.js';

// One transient read/render owner. It cannot select, edit, publish or persist.
export class LibraryHoverPreview {
  constructor(api) {this.api=api;this.timer=null;this.ticket=0;this.owner=null;this.task=null;this.viewport=null;this.resize=null;}
  schedule(row,request) {
    this.cancel();const ticket=this.ticket;
    this.timer=setTimeout(()=>{if(ticket!==this.ticket)return;this.timer=null;request(row);},400);
  }
  cancel() {
    this.ticket++;if(this.timer!==null)clearTimeout(this.timer);this.timer=null;
    this.viewport?.removeEventListener?.('resize',this.resize);this.viewport=this.resize=null;this.owner=null;
    const {host,title,board}=this.api.surface();
    if(host){host.hidden=true;title?.replaceChildren();board.replaceChildren();}
  }
  request(row) {
    if(this.task)return;
    const owner=this.api.capture(row);if(!owner)return;
    this.cancel();this.owner=owner;
    const task=this.read(owner);this.task=task;
    task.then(()=>{if(this.task===task)this.task=null;this.api.settled?.();});return task;
  }
  async read(owner) {
    const valid=()=>this.owner===owner&&this.api.current(owner);
      try {
        if(owner.readVerified){
          const item=await owner.readVerified(valid);
          if(valid()&&!owner.group?.querySelector('.library-inline-board-preview'))this.show(owner,item);
          return;
        }
        const entry=owner.entry,item=await this.api.read(entry);if(!valid())return;
        if(item.id!==entry.id||item.revision!==entry.revision||Boolean(item.is_original)!==Boolean(entry.is_original)||Boolean(this.api.trashed(item))!==Boolean(owner.scope.trashed)||item.category_id!==entry.category_id||(item.is_original&&item.purged))return;
        const page=await this.api.page(owner.scope);if(!valid()||page.generation!==owner.scope.generation)return;
        if(owner.group?.querySelector('.library-inline-board-preview'))return;
        this.show(owner,item);
      } catch {/* Speculative reads never alter foreground outcomes. */}
  }
  show(owner,item) {
    const {host,title,board}=this.api.surface();
    title.replaceChildren(authorBadge(item.author,{accent:item.author_accent}));
    const created=document.createElement('span');created.textContent=item.is_original===true?'bundled':item.captured_utc?new Intl.DateTimeFormat(undefined,{month:'long',day:'numeric',year:'numeric'}).format(new Date(item.captured_utc)):'';
    title.append(created);title.hidden=false;host.setAttribute('aria-label',item.name);
    this.api.draw(board,item.message);host.hidden=false;
    const box=owner.row.getBoundingClientRect(),viewport=this.api.viewport(),anchor=owner.group?.getBoundingClientRect()||box;
    const position=rowHoverPosition({left:box.left,top:anchor.top,bottom:anchor.bottom},host.getBoundingClientRect(),{width:viewport.innerWidth,height:viewport.innerHeight});
    if(!position){this.cancel();return;}
    host.style.left=position.left+'px';host.style.top=position.top+'px';
    this.viewport=viewport;this.resize=()=>this.cancel();viewport.addEventListener?.('resize',this.resize);
  }
}
