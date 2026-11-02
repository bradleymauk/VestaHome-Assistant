import {libraryError} from './library-client.js';
const q=(root,selector)=>root.querySelector(selector);

export const LIBRARY_THUMBNAILS=4;
// Scroll the admitted four-card window before fetching another one. Fractional
// layout rounding must not strand an enabled arrow at a subpixel edge.
export function libraryCarouselScrollState(list) {
  const width=list?.clientWidth,left=list?.scrollLeft,extent=list?.scrollWidth;
  if(![width,left,extent].every(Number.isFinite)||width<=0)return {previous:false,next:false};
  return {previous:left>1,next:extent-width-left>1};
}
export function libraryCarouselScrollTarget(list,direction) {
  const cards=[...list.querySelectorAll('[data-item]')],origin=cards[0]?.offsetLeft??0,positions=cards.map(card=>card.offsetLeft-origin),maximum=Math.max(0,list.scrollWidth-list.clientWidth);
  const target=direction<0?positions.findLast(left=>left<list.scrollLeft-1)??0:positions.find(left=>left>list.scrollLeft+1)??maximum;
  return Math.max(0,Math.min(maximum,target));
}

// Owns navigation admission and scope-bound continuations. The client/payload,
// collection storage and mutation owners remain behind explicit callbacks.
export class LibraryNavigation {
  constructor(api) {this.api=api;}
  navigateLibraryCarousel(direction,{selectEdge=false}={}) {
    if(this.api.working||this.api.unresolved||this.api.dragging||this.api.view!=='graphics'||!this.api.galleryReady||![-1,1].includes(direction))return;
    const list=q(this.api.surface,'[data-items]'),scroll=libraryCarouselScrollState(list);
    if(!selectEdge&&(direction<0?scroll.previous:scroll.next)){this.api.cancelHover();list.scrollLeft=libraryCarouselScrollTarget(list,direction);this.api.syncCarouselButtons();const arrow=q(this.api.surface,direction<0?'[data-carousel-prev]':'[data-carousel-next]');if(arrow.disabled&&this.api.activeElement===arrow)[...list.querySelectorAll('[data-item]')].at(direction<0?0:-1)?.focus();return;}
    const offset=this.api.galleryOffset+direction*LIBRARY_THUMBNAILS,crossing=offset<0||offset>=this.api.entries.length,cursor=direction<0?this.api.itemPrevious:this.api.itemNext;
    if(crossing&&!cursor)return;
    const focused=this.api.activeElement,scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session;
    let admittedScope=null;
    const task=this.api.run(async valid=>{
      const current=()=>{valid();if(this.api.view!=='graphics'||(q(this.api.surface,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      if(crossing)await this.api.items(cursor,current,direction<0?Number.MAX_SAFE_INTEGER:0,{backwards:direction<0,expectedGeneration:scope.generation});
      else{this.api.galleryOffset=offset;await this.api.drawItems(valid);}
      valid();admittedScope=this.api.pageScope;list.scrollLeft=direction<0?list.scrollWidth:0;const visible=libraryCarouselScrollState(list),edge=focused===q(this.api.surface,'[data-carousel-prev]')&&this.api.galleryOffset===0&&!this.api.itemPrevious&&!visible.previous||focused===q(this.api.surface,'[data-carousel-next]')&&this.api.galleryOffset+LIBRARY_THUMBNAILS>=this.api.entries.length&&!this.api.itemNext&&!visible.next;
      this.api.focusAfterElement=focused?.isConnected&&!edge?focused:this.api.surface.querySelector('[data-item]');
    });
    if(!selectEdge)return task;
    return Promise.resolve(task).then(()=>this.focusCarouselBoundary(direction,{scope,admittedScope,epoch,session}));
  }
  async jumpLibraryCarousel(key) {
    if(this.api.working||this.api.unresolved||this.api.dragging||this.api.view!=='graphics'||!this.api.galleryReady||!this.api.pageScope||!['Home','End'].includes(key))return;
    const end=key==='End',scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session;
    if(!(end?this.api.itemNext:this.api.itemPrevious)){const entry=end?this.api.entries.at(-1):this.api.entries[0];if(entry)return this.api.focusCarouselIdentity(entry.id);return;}
    let admittedScope=null;
    await this.api.run(async valid=>{
      const current=()=>{valid();if(this.api.view!=='graphics'||(q(this.api.surface,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.api.items(null,current,end?Number.MAX_SAFE_INTEGER:0,{backwards:end,expectedGeneration:scope.generation});current();admittedScope=this.api.pageScope;
    });
    return this.focusCarouselBoundary(end?-1:1,{scope,admittedScope,epoch,session});
  }
  focusCarouselBoundary(direction,{scope,admittedScope,epoch,session}) {
    if(this.api.working||this.api.unresolved||this.api.dragging||!this.api.galleryReady||!this.api.surface.open||!this.api.connected||this.api.view!=='graphics'||this.api.epoch!==epoch||this.api.session!==session||this.api.pageScope!==admittedScope||this.api.pageScope===scope||this.api.pageScope?.generation!==scope.generation||this.api.pageScope?.category_id!==scope.category_id)return;
    const entry=direction<0?this.api.entries.at(-1):this.api.entries[0];if(entry)return this.api.focusCarouselIdentity(entry.id);
  }
  async focusCarouselIdentity(identity) {
    if(this.api.working||this.api.unresolved||this.api.dragging||this.api.view!=='graphics'||!this.api.galleryReady)return;
    const index=this.api.entries.findIndex(entry=>entry.id===identity);if(index<0)return;
    const scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session,offset=Math.floor(index/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS;
    if(offset!==this.api.galleryOffset)await this.api.run(async valid=>{this.api.galleryOffset=offset;await this.api.drawItems(valid);});
    if(this.api.working||this.api.unresolved||!this.api.galleryReady||this.api.view!=='graphics'||this.api.pageScope!==scope||this.api.epoch!==epoch||this.api.session!==session||!this.api.surface.open||!this.api.connected)return;
    const row=[...this.api.surface.querySelectorAll('[data-item]')].find(value=>value.dataset.item===identity);if(!row?.isConnected||row.disabled)return;
    row.scrollIntoView?.({block:'nearest',inline:'nearest'});
    this.api.focusAfterElement=row;return this.api.selectLibraryItem(this.api.entries[index],row,{});
  }

  syncLibraryPaging() {
    const first=q(this.api.surface,'[data-first]'),previous=q(this.api.surface,'[data-previous]'),next=q(this.api.surface,'[data-next]'),host=q(this.api.surface,'[data-library-paging]');
    // Reserve the same strip throughout a dialog session, including invalidation
    // before a page read. Cursor loss must never move the list or preview.
    host.hidden=this.api.view==='graphics';
    host.style.visibility=this.api.itemCursor||this.api.itemNext?'visible':'hidden';
    first.disabled=this.api.working||this.api.unresolved||!this.api.itemCursor;
    previous.hidden=this.api.view==='graphics';previous.disabled=this.api.working||this.api.unresolved||!this.api.itemPrevious;
    previous.title=this.api.unresolved?'Check the original outcome before changing pages.':this.api.working?'Wait for the current Library operation.':!this.api.itemPrevious?'Already on the first page.':'Previous items';
    next.disabled=this.api.working||this.api.unresolved||!this.api.itemNext;
  }
  navigateLibraryPage(direction,{selectionOffset=null}={}) {
    if(this.api.working||this.api.unresolved||this.api.dragging||!this.api.surface.open||!this.api.connected||!this.api.pageScope||!['graphics','saved','deleted'].includes(this.api.view)||![-1,1].includes(direction))return;
    if(this.api.modalOpen)return;
    if(selectionOffset!==null&&(!Number.isInteger(selectionOffset)||Math.abs(selectionOffset)>64||!['saved','deleted'].includes(this.api.view)))return;
    const cursor=direction<0?this.api.itemPrevious:this.api.itemNext;if(!cursor)return;
    const view=this.api.view,scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session;let admittedScope=null;
    const task=this.api.run(async valid=>{
      const current=()=>{valid();if(this.api.view!==view||(q(this.api.surface,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.api.items(cursor,current,0,{backwards:direction<0,expectedGeneration:scope.generation});current();
      admittedScope=this.api.pageScope;
      const button=q(this.api.surface,direction<0?'[data-previous]':'[data-next]'),usable=direction<0?this.api.view!=='graphics'&&this.api.itemPrevious:this.api.itemNext;
      const row=q(this.api.surface,'[data-item]'),fallback=row||q(this.api.surface,'[data-items]');if(!row)fallback.tabIndex=-1;
      this.api.focusAfterElement=selectionOffset===null?(button.isConnected&&usable?button:fallback):null;
    });
    if(selectionOffset===null)return task;
    return Promise.resolve(task).then(()=>this.completeListPageSelection(selectionOffset,{view,scope,admittedScope,epoch,session}));
  }
  async jumpLibraryList(key) {
    if(this.api.working||this.api.unresolved||this.api.dragging||this.api.hasInlineEditor||!this.api.surface.open||!this.api.connected||!this.api.pageScope||!['saved','deleted'].includes(this.api.view)||!['Home','End'].includes(key))return;
    if(this.api.modalOpen)return;
    const end=key==='End',view=this.api.view,scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session;
    if(!(end?this.api.itemNext:this.api.itemPrevious))return this.selectListPageIndex(end?this.api.entries.length-1:0);
    let admittedScope=null;
    await this.api.run(async valid=>{
      const current=()=>{valid();if(this.api.view!==view||(q(this.api.surface,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.api.items(null,current,0,{backwards:end,expectedGeneration:scope.generation});current();admittedScope=this.api.pageScope;this.api.focusAfterElement=null;
    });
    return this.completeListPageSelection(end?-1:0,{view,scope,admittedScope,epoch,session});
  }
  completeListPageSelection(offset,{view,scope,admittedScope,epoch,session}) {
    if(this.api.working||this.api.unresolved||this.api.dragging||!this.api.surface.open||!this.api.connected||this.api.view!==view||this.api.epoch!==epoch||this.api.session!==session||this.api.pageScope!==admittedScope||this.api.pageScope===scope||this.api.pageScope?.generation!==scope.generation||this.api.pageScope?.category_id!==scope.category_id)return;
    return this.selectListPageIndex(Math.max(0,Math.min(this.api.entries.length-1,offset<0?this.api.entries.length+offset:offset)));
  }
  selectListPageIndex(index) {
    const entry=this.api.entries[index];if(!entry||!['saved','deleted'].includes(this.api.view))return;
    const row=[...this.api.surface.querySelectorAll('[data-item]')].find(item=>item.dataset.item===entry.id);if(!row?.isConnected||row.disabled||row.hidden)return;
    return this.api.view==='saved'?this.api.selectLibraryItem(entry,row,{}):this.api.selectDeletedItem(entry,{});
  }

  syncCarouselButtons() {
    const graphics=this.api.view==='graphics',scroll=libraryCarouselScrollState(q(this.api.surface,'[data-items]')),blocked=this.api.working||this.api.unresolved||!graphics||!this.api.galleryReady;
    q(this.api.surface,'[data-carousel]').hidden=!graphics;
    q(this.api.surface,'[data-carousel-prev]').disabled=blocked||!scroll.previous&&this.api.galleryOffset===0&&!this.api.itemPrevious;
    q(this.api.surface,'[data-carousel-next]').disabled=blocked||!scroll.next&&this.api.galleryOffset+LIBRARY_THUMBNAILS>=this.api.entries.length&&!this.api.itemNext;
  }
}
