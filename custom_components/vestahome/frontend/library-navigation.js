import {libraryError} from './library-client.js';
import {beginLibraryPageRetry} from './library-timing.js';
const q=(root,selector)=>root.querySelector(selector);

export const LIBRARY_THUMBNAILS=4;
export const MAX_LIBRARY_READ_RETRIES=14;
const FIRST_PAGE_RETRY_DELAY_MS=250;
const MAX_PAGE_RETRY_DELAY_MS=4000;
const STALE_PAGE_CODES=new Set(['stale_page','stale_generation']);
const STALE_PAGE_RETRY_REASONS=new Set(['initial','navigation','page','manual','background']);

export function canRetryStaleLibraryPage(view,reason,rotationActive,code,attempt){
  // A Rotation draft still fails closed when background revalidation loses
  // its generation. Foreground navigation can rebuild under fresh proof.
  const eligibleView=view==='saved'||view==='deleted'
    ||view==='boards'&&(!rotationActive||reason!=='background');
  return eligibleView&&STALE_PAGE_CODES.has(code)&&STALE_PAGE_RETRY_REASONS.has(reason)
    &&attempt<MAX_LIBRARY_READ_RETRIES;
}

export function waitForLibraryRetryDelay(attempt,signal=null){
  const delay=Math.min(MAX_PAGE_RETRY_DELAY_MS,FIRST_PAGE_RETRY_DELAY_MS*2**(attempt-1));
  return new Promise(resolve=>{
    if(signal?.aborted){resolve();return;}
    const complete=()=>{clearTimeout(timer);signal?.removeEventListener('abort',complete);resolve();};
    const timer=setTimeout(complete,delay);
    signal?.addEventListener('abort',complete,{once:true});
  });

}
// A stale projection retries within the same navigation. The caller owns
// the product authority and may retire its read at each await boundary.
export async function readStableLibraryPage(read,check,wait,{retry=true,retryBusy=false,delayFirstRetry=false}={}){
  for(let attempt=0;;attempt++){
    try{return await read(attempt);}
    catch(error){
      check();
      if(!retry||attempt===MAX_LIBRARY_READ_RETRIES
        ||!STALE_PAGE_CODES.has(error.code)&&!(retryBusy&&error.code==='library_busy'))throw error;
      if(attempt||delayFirstRetry)await wait(attempt+Number(delayFirstRetry));
      check();
    }
  }
}

// One latest read per surface. Retiring it releases retry delays immediately.
// A dispatched transport reply still drains, and its closing proof is checked.
export class LibraryReadSlot {
  #active=null;

  start(capture) {
    this.retire();
    const controller=new AbortController();
    const current=capture(()=>this.#active?.signal===controller.signal&&!controller.signal.aborted);
    const check=()=>{if(!current())throw libraryError('owned_cancelled');};
    const wait=attempt=>waitForLibraryRetryDelay(attempt,controller.signal);
    const ticket={current,check,wait,signal:controller.signal,retire:()=>controller.abort(),
      read:(operation,options)=>readStableLibraryPage(async attempt=>{
        check();
        const value=await operation(attempt);
        check();
        return value;
      },check,wait,options)};
    this.#active=ticket;
    return ticket;
  }

  finish(ticket) {
    if(this.#active===ticket)this.#active=null;
  }

  retire() {
    const ticket=this.#active;
    this.#active=null;
    ticket?.retire();
  }
}
const measuredClamps=new WeakMap();
function rememberClamp(list,direction){
  const cards=list.querySelectorAll?.('[data-item]'),frame=list.getBoundingClientRect?.();
  if(!cards?.length||!(list.clientWidth>0)||!Number.isFinite(list.scrollWidth))return;
  measuredClamps.set(list,{direction,left:list.scrollLeft,width:list.clientWidth,extent:list.scrollWidth,
    first:cards[0],last:cards[cards.length-1],frameWidth:frame?.right-frame?.left});
}
// Scroll the admitted four-card window before fetching another one. Fractional
// layout rounding must not strand an enabled arrow at a subpixel edge.
export function libraryCarouselScrollState(list) {
  const width=list?.clientWidth,left=list?.scrollLeft,extent=list?.scrollWidth;
  if(![width,left,extent].every(Number.isFinite)||width<=0)return {previous:false,next:false};
  const cards=list.querySelectorAll?.('[data-item]'),frame=list.getBoundingClientRect?.();
  const first=cards?.[0]?.getBoundingClientRect?.(),last=cards?.[cards.length-1]?.getBoundingClientRect?.();
  const known=measuredClamps.get(list),clamp=known&&known.left===left&&known.width===width&&known.extent===extent
    &&known.first===cards?.[0]&&known.last===cards?.[cards.length-1]
    &&Object.is(known.frameWidth,frame?.right-frame?.left)?known.direction:0;
  // Zoomed layout can clamp scrollLeft below scrollWidth-clientWidth. Navigate
  // onward once the actual cards fit; trailing padding is not another card.
  if([frame?.left,frame?.right,first?.left,last?.right].every(Number.isFinite)&&frame.right>frame.left)
    return {previous:clamp!==-1&&first.left<frame.left-1,next:clamp!==1&&last.right>frame.right+1};
  return {previous:clamp!==-1&&left>1,next:clamp!==1&&extent-width-left>1};
}
export function libraryCarouselScrollTarget(list,direction) {
  const cards=[...list.querySelectorAll('[data-item]')],origin=cards[0]?.offsetLeft??0,positions=cards.map(card=>card.offsetLeft-origin),maximum=Math.max(0,list.scrollWidth-list.clientWidth);
  const target=direction<0?positions.findLast(left=>left<list.scrollLeft-1)??0:positions.find(left=>left>list.scrollLeft+1)??maximum;
  return Math.max(0,Math.min(maximum,target));
}

// Owns navigation admission and scope-bound continuations. The client/payload,
// collection storage and mutation owners remain behind explicit callbacks.
export function libraryListPageDirection(event,list){
  if(!event.deltaY||event.ctrlKey||event.shiftKey)return 0;
  const direction=Math.sign(event.deltaY);
  const atEdge=direction<0?list.scrollTop<=1:list.scrollHeight-list.clientHeight-list.scrollTop<=1;
  return atEdge?direction:0;
}

export class LibraryNavigation {
  constructor(api) {this.api=api;}
  get carouselBlocked(){return this.api.carouselBlocked??(this.api.working||this.api.unresolved);}

  async recoverStalePage({view,reason,authority,attempt,check,admitted,current,readTicket}){
    const finishRetry=beginLibraryPageRetry(view,reason);
    const options={authority,reason,pageRetry:attempt+1,readTicket};
    try{
      if(reason==='navigation'&&!attempt&&this.api.canPrepareRetryBoardPage){
        try{
          options.prepared=await this.api.prepareRetryBoardPage(authority,check);
          check();
        }catch(error){
          check();
          if(!STALE_PAGE_CODES.has(error.code)&&error.code!=='library_busy'){
            this.api.invalidateRead(error.code);
            throw error;
          }
        }
      }
      if(!options.prepared){
        this.api.surface.dataset.stalePageRecovery='';
        q(this.api.surface,'[data-empty]').textContent='Updating Library…';
        if(attempt)await this.api.waitForPageRetry(attempt,readTicket?.signal);
      }
      check();
      const result=await this.api.items(null,admitted,0,options);
      finishRetry(null);
      return result;
    }catch(error){
      finishRetry(error?.code);
      throw error;
    }finally{
      if(current())delete this.api.surface.dataset.stalePageRecovery;
    }
  }
  navigateLibraryCarousel(direction,{selectEdge=false}={}) {
    if(this.carouselBlocked||this.api.dragging||this.api.view!=='boards'||!this.api.galleryReady||![-1,1].includes(direction))return;
    const list=q(this.api.surface,'[data-items]'),scroll=libraryCarouselScrollState(list);
    if(!selectEdge&&(direction<0?scroll.previous:scroll.next)){
      this.api.cancelHover();const before=list.scrollLeft;list.scrollLeft=libraryCarouselScrollTarget(list,direction);
      // At desktop zoom the browser can clamp below its reported scroll extent
      // while a card still overhangs. An unmoving edge must not trap navigation.
      if(Math.abs(list.scrollLeft-before)>1){this.api.syncCarouselButtons();const arrow=q(this.api.surface,direction<0?'[data-carousel-prev]':'[data-carousel-next]');if(arrow.disabled&&this.api.activeElement===arrow)[...list.querySelectorAll('[data-item]')].at(direction<0?0:-1)?.focus();return;}
      rememberClamp(list,direction);this.api.syncCarouselButtons();
    }
    const offset=this.api.galleryOffset+direction*LIBRARY_THUMBNAILS,crossing=offset<0||offset>=this.api.entries.length,cursor=direction<0?this.api.itemPrevious:this.api.itemNext;
    if(crossing&&!cursor)return;
    const focused=this.api.activeElement,scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session;
    let admittedScope=null;
    const task=this.api.run(async valid=>{
      const current=()=>{valid();if(this.api.view!=='boards'||(q(this.api.surface,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      if(crossing)await this.api.items(cursor,current,direction<0?Number.MAX_SAFE_INTEGER:0,{backwards:direction<0,expectedGeneration:scope.generation,reason:'page'});
      else{this.api.galleryOffset=offset;await this.api.drawItems(valid,{preserveSelection:true});}
      valid();admittedScope=this.api.pageScope;list.scrollLeft=direction<0?list.scrollWidth:0;const visible=libraryCarouselScrollState(list),edge=focused===q(this.api.surface,'[data-carousel-prev]')&&this.api.galleryOffset===0&&!this.api.itemPrevious&&!visible.previous||focused===q(this.api.surface,'[data-carousel-next]')&&this.api.galleryOffset+LIBRARY_THUMBNAILS>=this.api.entries.length&&!this.api.itemNext&&!visible.next;
      this.api.focusAfterElement=focused?.isConnected&&!edge?focused:this.api.surface.querySelector('[data-item]');
    });
    if(!selectEdge)return task;
    return Promise.resolve(task).then(()=>this.focusCarouselBoundary(direction,{scope,admittedScope,epoch,session}));
  }
  scrollBoards(event,adapter=this.navigationWindow()){
    if(event.defaultPrevented)return;
    if(adapter.view!=='boards')return this.scrollLibraryList(event,adapter);
    const delta=Math.abs(event.deltaX)>Math.abs(event.deltaY)?event.deltaX:event.shiftKey?event.deltaY:0;
    const direction=Math.sign(delta);
    if(!direction||adapter.blocked)return;
    const list=q(this.api.surface,'[data-items]'),scroll=libraryCarouselScrollState(list);
    const canScroll=direction<0?scroll.previous:scroll.next;
    if(!canScroll&&!adapter.canPage(direction))return;
    event.preventDefault();
    if(canScroll&&adapter.scrollWindow){
      const before=list.scrollLeft;
      list.scrollLeft=libraryCarouselScrollTarget(list,direction);
      if(Math.abs(list.scrollLeft-before)>1)return;
      rememberClamp(list,direction);
    }
    return adapter.navigate(direction);
  }
  observeBoardScroll(){
    const window=this.api.boardWindow?.();
    if(window)return window.observe();
    this.api.syncCarouselButtons();
    return this.api.observeBoards();
  }
  pageBoardCarousel(direction){
    const window=this.navigationWindow();
    if(window.view==='boards'&&!window.blocked&&window.canPage(direction))return window.navigate(direction);
  }
  handleBoardCarouselKey(event){
    if(event.ctrlKey||event.metaKey||event.altKey||event.shiftKey
      ||!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
    const window=this.navigationWindow();
    const row=event.target.closest('[data-item]');
    if(window.view!=='boards'||window.blocked||!row||!q(this.api.surface,'[data-items]').contains(row))return;
    const index=window.entries.findIndex(entry=>entry.id===row.dataset.item);
    if(index<0)return;
    event.preventDefault();event.stopPropagation?.();
    if(event.key==='Home'||event.key==='End')return window.jump(event.key);
    const direction=event.key==='ArrowLeft'?-1:1;
    const target=window.entries[index+direction];
    if(target)return window.focus(target.id);
    if(window.canPage(direction))return window.navigate(direction,{selectEdge:true,selectionOffset:direction<0?-1:0});
  }
  navigationWindow(){
    const window=this.api.boardWindow?.();
    if(window)return window;
    const {view}=this.api;
    if(view==='boards')return {view,blocked:this.carouselBlocked||this.api.dragging||!this.api.galleryReady,
      entries:this.api.entries,jump:key=>this.api.jumpCarousel?.(key),focus:id=>this.api.focusCarouselIdentity(id),
      canPage:direction=>{
        const offset=this.api.galleryOffset+direction*LIBRARY_THUMBNAILS;
        return offset>=0&&offset<this.api.entries.length||Boolean(direction<0?this.api.itemPrevious:this.api.itemNext);
      },
      navigate:(direction,options)=>this.api.moveCarousel?this.api.moveCarousel(direction,options):this.navigateLibraryCarousel(direction,options)};
    return {view,continuous:this.api.continuous,observe:()=>this.api.observeBoards(),
      blocked:this.api.working||this.api.unresolved||this.api.dragging||this.api.modalOpen||this.api.hasInlineEditor||!this.api.pageScope,
      canPage:direction=>Boolean(direction<0?this.api.itemPrevious:this.api.itemNext),
      navigate:direction=>this.navigateLibraryPage(direction,{fromScroll:true})};
  }
  async jumpLibraryCarousel(key) {
    if(this.carouselBlocked||this.api.dragging||this.api.view!=='boards'||!this.api.galleryReady||!this.api.pageScope||!['Home','End'].includes(key))return;
    const end=key==='End',scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session;
    if(!(end?this.api.itemNext:this.api.itemPrevious)){const entry=end?this.api.entries.at(-1):this.api.entries[0];if(entry)return this.api.focusCarouselIdentity(entry.id);return;}
    let admittedScope=null;
    await this.api.run(async valid=>{
      const current=()=>{valid();if(this.api.view!=='boards'||(q(this.api.surface,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.api.items(null,current,end?Number.MAX_SAFE_INTEGER:0,{backwards:end,expectedGeneration:scope.generation,reason:'page'});current();admittedScope=this.api.pageScope;
    });
    return this.focusCarouselBoundary(end?-1:1,{scope,admittedScope,epoch,session});
  }
  focusCarouselBoundary(direction,{scope,admittedScope,epoch,session}) {
    if(this.carouselBlocked||this.api.dragging||!this.api.galleryReady||!this.api.surface.open||!this.api.connected||this.api.view!=='boards'||this.api.epoch!==epoch||this.api.session!==session||this.api.pageScope!==admittedScope||this.api.pageScope===scope||this.api.pageScope?.generation!==scope.generation||this.api.pageScope?.category_id!==scope.category_id)return;
    const entry=direction<0?this.api.entries.at(-1):this.api.entries[0];if(entry)return this.api.focusCarouselIdentity(entry.id);
  }
  async focusCarouselIdentity(identity,{revealOnly=false}={}) {
    if(this.carouselBlocked||this.api.dragging||this.api.view!=='boards'||!this.api.galleryReady)return;
    if(revealOnly&&this.api.selected?.id!==identity)return;
    const index=this.api.entries.findIndex(entry=>entry.id===identity);if(index<0)return;
    const scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session,offset=Math.floor(index/LIBRARY_THUMBNAILS)*LIBRARY_THUMBNAILS;
    if(offset!==this.api.galleryOffset)await this.api.run(async valid=>{this.api.galleryOffset=offset;await this.api.drawItems(valid,revealOnly?{preserveSelection:true}:null);});
    if(this.carouselBlocked||!this.api.galleryReady||this.api.view!=='boards'||this.api.pageScope!==scope||this.api.epoch!==epoch||this.api.session!==session||!this.api.surface.open||!this.api.connected)return;
    const row=[...this.api.surface.querySelectorAll('[data-item]')].find(value=>value.dataset.item===identity);if(!row?.isConnected||row.disabled)return;
    row.scrollIntoView?.({block:'nearest',inline:'nearest'});
    const list=this.api.surface.querySelector?.('[data-items]');
    if((index===0||index===this.api.entries.length-1)&&list?.clientWidth>0&&Number.isFinite(list.scrollWidth)){
      const direction=index===0?-1:1;
      list.scrollLeft=direction<0?0:list.scrollWidth;rememberClamp(list,direction);this.api.syncCarouselButtons();
    }
    if(revealOnly){if(this.api.selected?.id===identity)row.focus?.({preventScroll:true});return;}
    this.api.focusAfterElement=row;return this.api.selectLibraryItem(this.api.entries[index],row,{});
  }

  scrollLibraryList(event,adapter=this.navigationWindow()) {
    if(adapter.continuous){if(event.deltaY>0)return adapter.observe();return;}
    if(!['saved','deleted'].includes(adapter.view)||adapter.blocked)return;
    const direction=libraryListPageDirection(event,q(this.api.surface,'[data-items]'));
    if(!direction||!adapter.canPage(direction))return;
    event.preventDefault();
    return adapter.navigate(direction);
  }
  navigateLibraryPage(direction,{selectionOffset=null,fromScroll=false,modifiers={}}={}) {
    if(this.api.working||this.api.unresolved||this.api.dragging||!this.api.surface.open||!this.api.connected||!this.api.pageScope||!['boards','saved','deleted'].includes(this.api.view)||![-1,1].includes(direction))return;
    if(this.api.modalOpen)return;
    if(this.api.continuous)return direction>0?this.api.appendBoards({selectionOffset,modifiers}):undefined;
    if(selectionOffset!==null&&(!Number.isInteger(selectionOffset)||Math.abs(selectionOffset)>64||!['saved','deleted'].includes(this.api.view)))return;
    const cursor=direction<0?this.api.itemPrevious:this.api.itemNext;if(!cursor)return;
    const view=this.api.view,scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session;let admittedScope=null;
    const task=this.api.run(async valid=>{
      const current=()=>{valid();if(this.api.view!==view||(q(this.api.surface,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.api.items(cursor,current,0,{backwards:direction<0,expectedGeneration:scope.generation,reason:'page'});current();
      admittedScope=this.api.pageScope;
      const list=q(this.api.surface,'[data-items]'),row=q(this.api.surface,'[data-item]');
      if(!row)list.tabIndex=-1;
      if(fromScroll)list.scrollTop=direction<0?list.scrollHeight:0;
      const edge=fromScroll&&direction<0?([...this.api.surface.querySelectorAll('[data-item]')].at(-1)||row):row;
      this.api.focusAfterElement=selectionOffset===null?(edge||list):null;
    });
    if(selectionOffset===null)return task;
    return Promise.resolve(task).then(()=>this.completeListPageSelection(selectionOffset,{view,scope,admittedScope,epoch,session}));
  }
  async jumpLibraryList(key) {
    if(this.api.working||this.api.unresolved||this.api.dragging||this.api.hasInlineEditor||!this.api.surface.open||!this.api.connected||!this.api.pageScope||!['saved','deleted'].includes(this.api.view)||!['Home','End'].includes(key))return;
    if(this.api.modalOpen)return;
    if(this.api.continuous)return key==='End'?this.api.endBoards():this.selectListPageIndex(0);
    const end=key==='End',view=this.api.view,scope=this.api.pageScope,epoch=this.api.epoch,session=this.api.session;
    if(!(end?this.api.itemNext:this.api.itemPrevious))return this.selectListPageIndex(end?this.api.entries.length-1:0);
    let admittedScope=null;
    await this.api.run(async valid=>{
      const current=()=>{valid();if(this.api.view!==view||(q(this.api.surface,'[data-category]').value||null)!==scope.category_id)throw libraryError('library_session_changed');};
      await this.api.items(null,current,0,{backwards:end,expectedGeneration:scope.generation,reason:'page'});current();admittedScope=this.api.pageScope;this.api.focusAfterElement=null;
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
    const isBoardsView=this.api.view==='boards',scroll=libraryCarouselScrollState(q(this.api.surface,'[data-items]')),blocked=this.carouselBlocked||!isBoardsView||!this.api.galleryReady;
    q(this.api.surface,'[data-carousel]').hidden=!isBoardsView;
    q(this.api.surface,'[data-carousel-prev]').disabled=blocked||!scroll.previous&&this.api.galleryOffset===0&&!this.api.itemPrevious;
    q(this.api.surface,'[data-carousel-next]').disabled=blocked||!scroll.next&&this.api.galleryOffset+LIBRARY_THUMBNAILS>=this.api.entries.length&&!this.api.itemNext;
  }
}
