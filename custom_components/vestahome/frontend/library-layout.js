// Product presentation and a browser-local width preference only. No content,
// credentials, HA calls or board commands are persisted here.
import {flagshipPreviewGeometry} from './preview-geometry.js';
import {selectionPicker} from './area-picker.js';
export const LIBRARY_RAIL = Object.freeze({minimum:130,maximum:360,initial:170});
const RAIL_PREFERENCE='vestahome.library.category-width.v1';
export const SAVE_CATEGORY_ADD='add';
const rowAnimations=new WeakMap();

// These functions receive admitted presentation data only. Owning readers
// must still verify session, scope, revision and any redaction before reuse.
export function matchesProjectionValue(previous,current){
  if(Array.isArray(previous)&&Array.isArray(current))return previous===current
    ||previous.length===current.length&&previous.every((value,index)=>value===current[index]);
  return previous===current||previous!=null&&current!=null&&JSON.stringify(previous)===JSON.stringify(current);
}

export function retainedProjectionRow(records,id,host,sameContext){
  const prior=sameContext?records?.get(id):null;
  return prior?.row.parentElement===host?prior:null;
}

// Keep keyboard reveal inside the records viewport so it cannot move the dialog.
export function revealLibraryRecord(list,row){
  if(!row||!list.clientHeight)return;
  const viewportTop=list.getBoundingClientRect().top+list.clientTop;
  const viewportBottom=viewportTop+list.clientHeight;
  const {top,bottom}=row.getBoundingClientRect();
  if((top>=viewportTop&&bottom<=viewportBottom)||(top<viewportTop&&bottom>viewportBottom))return;
  if(top<viewportTop)list.scrollTop+=top-viewportTop;
  else if(bottom>viewportBottom)list.scrollTop+=bottom-viewportBottom;
}

export function captureLibraryListScroll(list,sameView){
  const top=sameView?list.scrollTop:0,left=sameView?list.scrollLeft:0;
  return ()=>{list.scrollTop=top;list.scrollLeft=left;};
}

// Retain exact row and action focus only if the user has not moved elsewhere.
export function captureLibraryFocus(list,root,categoryHost=null){
  const active=()=>root?.activeElement??document.activeElement;
  const focused=active();
  const row=focused?.closest?.('[data-saved-row],[data-deleted-row]');
  const item=list.contains(focused)
    ?row?.dataset.savedRow??row?.dataset.deletedRow??focused?.closest?.('[data-item]')?.dataset.item:null;
  const category=categoryHost?focused?.closest?.('[data-category-id]')?.dataset.categoryId:null;
  const action=focused?.dataset?.savedAction??focused?.dataset?.deletedAction;
  return (fallback=null)=>{
    if(item==null&&category==null)return;
    const current=active();
    if(current&&current!==focused&&current!==document.body&&current!==root?.host)return;
    const target=item==null
      ?[...categoryHost.querySelectorAll('[data-category-id]')].find(node=>node.dataset.categoryId===category)
      :[...list.querySelectorAll('[data-item]')].find(node=>node.dataset.item===item);
    const group=target?.closest?.('[data-saved-row],[data-deleted-row]');
    const matchingAction=action&&[...group?.querySelectorAll('button')??[]]
      .find(node=>(node.dataset.savedAction??node.dataset.deletedAction)===action&&!node.disabled);
    const next=matchingAction||(target&&!target.disabled&&target)||fallback;
    if(next!==current)next?.focus({preventScroll:true});
    return next;
  };
}

export function captureLibraryBoardViewport(list,surface,root=list.getRootNode?.()){
  const restoreFocus=captureLibraryFocus(list,root,surface);
  const restoreScroll=captureLibraryListScroll(list,true);
  return (keepScroll=true)=>{
    restoreFocus(list);
    if(keepScroll)restoreScroll();
    else{list.scrollTop=0;list.scrollLeft=0;}
  };
}

export function paintProjectionCount(button,count,caption,value){
  const text=String(value??'—');
  const label=caption+(text==='—'?' (count unavailable)':' ('+text+')');
  if(String(count.textContent)!==text)count.textContent=value??'—';
  if(button.getAttribute?.('aria-label')!==label)button.setAttribute('aria-label',label);
}

// Rehost existing nodes only: admission, receipts and command handlers stay owned
// by the panel. The layout overlay never dispatches or retries an operation.
export function installLibraryRecoverySurface(root,layout,{label,focusTarget}){
  const host=document.createElement('section');host.dataset.libraryRecovery='';host.hidden=true;
  host.setAttribute('role','region');host.setAttribute('aria-label',label);
  for(const selector of ['[data-error]','[data-status]','.outcome'])host.append(root.querySelector(selector));
  layout.append(host);
  const sync=()=>{
    const notice=host.querySelector('.rotation-notice'),original=notice?.querySelector('[data-check-original-publication]');
    const rotation=notice&&!notice.hidden&&(notice.querySelector('[data-rotation-status]')?.textContent.trim()||original&&!original.hidden);
    const visible=Boolean(host.querySelector('[data-error]').textContent.trim()||host.querySelector('[data-status]').textContent.trim()||!host.querySelector('.outcome').hidden||host.querySelector('.screen-recovery-actions')?.hidden===false||rotation);
    const active=root.getRootNode?.().activeElement??root.ownerDocument?.activeElement;
    const restore=!visible&&!host.hidden&&active&&host.contains(active);
    host.hidden=!visible;
    if(restore&&root.open){const target=focusTarget();if(target&&!target.disabled)target.focus({preventScroll:true});}
  };
  return {host,sync};
}

// Animate only a confirmed projection. Retain nodes and focus; motion never
// changes collection order, submits a write or replays an uncertain operation.
export function reconcileCategoryRows(host,rows,{horizontal=false,positions=null,animate=true}={}){
  const previous=[...host.children];
  // A previous projection must not keep transforming a retained hit target.
  for(const row of previous){rowAnimations.get(row)?.cancel?.();rowAnimations.delete(row);}
  if(!positions&&previous.length===rows.length&&previous.every((row,index)=>row===rows[index]))return;
  const scrollTop=host.scrollTop,scrollLeft=host.scrollLeft;
  const axis=horizontal?'left':'top',motion=animate&&!host.ownerDocument?.defaultView?.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  // Only retained rows have an animation origin. New/detached rows and explicit
  // nonanimated reconciliation must not force layout to measure unused bounds.
  const desired=new Set(rows);
  if(motion)positions??=new Map(previous.filter(row=>desired.has(row)).map(row=>[row,row.getBoundingClientRect?.()[axis]]));
  const focused=host.getRootNode?.().activeElement;
  for(const child of previous)if(!desired.has(child))child.remove();
  rows.forEach((row,index)=>{if(host.children[index]!==row)host.insertBefore(row,host.children[index]||null);});
  if(focused?.isConnected&&host.contains(focused)&&host.getRootNode().activeElement!==focused)focused.focus({preventScroll:true});
  // DOM scroll anchoring may move the rail when filtered rows return. Let the
  // browser clamp an obsolete offset, but do not choose a new scroll anchor.
  if(Number.isFinite(scrollTop))host.scrollTop=scrollTop;
  if(Number.isFinite(scrollLeft))host.scrollLeft=scrollLeft;
  if(!motion)return;
  const movements=[];
  // Finish the layout-read phase before starting any animation. Interleaving
  // transform writes with the next row's bounds forces repeated style/layout
  // synchronization, especially when many verified rows shift after a move.
  for(const row of rows){const before=positions.get(row);if(!Number.isFinite(before))continue;const after=row.getBoundingClientRect?.()[axis];
    if(Number.isFinite(after)&&before!==after&&row.animate)movements.push({row,distance:before-after});
  }
  for(const {row,distance}of movements){const animation=row.animate([{transform:`translate${horizontal?'X':'Y'}(${distance}px)`},{transform:`translate${horizontal?'X':'Y'}(0)`}],{duration:140,easing:'ease-out'});animation?.finished?.catch(()=>{});rowAnimations.set(row,animation);}
}

// Native drag images are translucent even when their source is opaque. Use a
// retained in-page visual, with no live identity or input ownership, instead.
export function libraryDragPreview(row,event,{label,loadBoard,board:explicitBoard}={}){
  if(!event.dataTransfer?.setDragImage||!row.cloneNode||!row.ownerDocument)return;
  const document=row.ownerDocument,image=document.createElement('canvas');
  const readyBoard=explicitBoard!==undefined?null:row.matches?.('.board')?row:row.querySelector?.('[data-thumbnail]')||row.querySelector?.('[data-inline-board-preview]');
  const board=explicitBoard!==undefined?explicitBoard:label!==undefined&&!readyBoard?.hasAttribute('data-flagship-preview')?null:readyBoard;
  const visual=(node,isBoard)=>{
    for(const name of ['data-category-id','data-item','id','tabindex'])node.removeAttribute(name);
    for(const child of node.querySelectorAll('[id]'))child.removeAttribute('id');
    for(const child of node.querySelectorAll('.settings-category-actions,.bundled-badge,.author-preview'))child.remove();
    node.classList.add('library-drag-preview');node.classList.remove('category-dragging');node.draggable=false;
    if(isBoard){node.classList.add('library-board-drag-preview');node.removeAttribute('data-thumbnail');node.style.width='210px';}
    node.setAttribute('aria-hidden','true');node.inert=true;return node;
  };
  let preview;
  if(board)preview=visual(board.cloneNode(true),true);
  else if(label!==undefined){preview=visual(document.createElement('div'),false);preview.textContent=label;preview.hidden=label==='';}
  else{preview=visual(row.cloneNode(true),false);preview.style.width=`${row.getBoundingClientRect().width}px`;}
  // Keep the transparent native image in the rendered document so the browser
  // can capture it instead of falling back to its default ghost of the tile.
  image.width=image.height=1;
  image.style.cssText='position:fixed;left:0;top:0;pointer-events:none;';
  image.setAttribute('aria-hidden','true');
  document.body.append(image);
  event.dataTransfer.setDragImage(image,0,0);
  row.parentElement.append(preview);
  let ended=false,lastPoint=event;
  const move=point=>{if(ended)return;lastPoint=point;const view=document.defaultView,size=preview.getBoundingClientRect();preview.style.left=`${Math.max(8,Math.min(point.clientX+16,view.innerWidth-size.width-8))}px`;preview.style.top=`${Math.max(8,Math.min(point.clientY+16,view.innerHeight-size.height-8))}px`;};
  const cleanup=()=>{if(ended)return;ended=true;preview.remove();image.remove();document.removeEventListener('dragover',move,true);document.removeEventListener('dragend',cleanup,true);document.removeEventListener('drop',cleanup,true);document.removeEventListener('keydown',cancel,true);};
  const cancel=key=>{if(key.key==='Escape')cleanup();};
  document.addEventListener('dragover',move,true);document.addEventListener('dragend',cleanup,true);document.addEventListener('drop',cleanup,true);document.addEventListener('keydown',cancel,true);move(event);
  if(!board&&loadBoard)Promise.resolve().then(()=>ended?null:loadBoard()).then(node=>{if(!node||ended)return;const next=visual(node,true);preview.replaceWith(next);preview=next;move(lastPoint);}).catch(()=>{});
  return cleanup;
}

export function installCategoryAddOption(select,onAdd) {
  const separator=document.createElement('hr'),add=new Option(SAVE_CATEGORY_ADD,'__add_category__');
  separator.dataset.categoryAddSeparator='';add.dataset.categoryAdd='';select.dataset.categoryPicker='';select.append(separator,add);let previous=select.value;
  select.onchange=()=>{if(select.value==='__add_category__'){select.value=previous;return onAdd();}else previous=select.value;};
  select.libraryCategoryAdd=onAdd;
  if(select.selectionPickerTrigger)refreshInlineCategoryPicker(select);
}

export function refreshInlineCategoryPicker(select) {
  if(!select.ownerDocument)return;
  const prior=select.selectionPickerTrigger?.parentElement;
  const items=[...select.options].filter(option=>!Object.hasOwn(option.dataset,'categoryAdd'))
    .map(option=>({id:option.value,name:option.textContent}));
  const action=select.libraryCategoryAdd?{label:SAVE_CATEGORY_ADD,accessibleLabel:'Add category',run:select.libraryCategoryAdd}:null;
  const picker=selectionPicker(select,{groups:[{areas:items}],label:select.getAttribute('aria-label'),action,scrollOptionsHeight:260,
    renderItem:item=>{const text=select.ownerDocument.createElement('span');text.textContent=item.name;return text;}});
  picker.classList.add('library-category-picker');
  if(prior)prior.replaceWith(picker);else select.after(picker);
}

export function installSaveCategoryAction(dialog,onAdd,help) {
  const select=dialog.querySelector('[data-category]');dialog.dataset.saveBoard='';select.title=help;installCategoryAddOption(select,onAdd);return select;
}

export function libraryRailPreference(storage=()=>globalThis.window?.localStorage) {
  return {
    read(){try{const value=storage()?.getItem(RAIL_PREFERENCE);if(typeof value==='string'&&/^[0-9]{3}$/.test(value)&&Number(value)>=LIBRARY_RAIL.minimum&&Number(value)<=LIBRARY_RAIL.maximum)return Number(value);}catch{/* Storage may be denied in private or embedded browsing. */}return LIBRARY_RAIL.initial;},
    write(value){try{storage()?.setItem(RAIL_PREFERENCE,String(libraryRailWidth(value)));}catch{/* A cosmetic preference must never block Library use. */}}
  };
}

export function libraryRailWidth(value,available=1000) {
  const maximum=Math.min(LIBRARY_RAIL.maximum,Math.max(LIBRARY_RAIL.minimum,available-340));
  return Math.round(Math.max(LIBRARY_RAIL.minimum,Math.min(maximum,Number.isFinite(value)?value:LIBRARY_RAIL.initial)));
}

export function blankLibraryMessage(product='Flagship') {
  const [rows,columns]=product==='Note'?[3,15]:[6,22];
  return {version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('Blank'))};
}

export function installLibraryLayout(root,layout,sidebar,content,{categoryTabs=false,preference=libraryRailPreference(),onResize=()=>{}}={}) {
  root.classList.add('desktop-library');layout.dataset.libraryLayout='';sidebar.dataset.librarySidebar='';content.dataset.libraryContent='';
  const detail=root.querySelector('.library-detail');detail.dataset.libraryDetail='';
  const splitter=document.createElement('div');splitter.dataset.librarySplitter='';splitter.tabIndex=0;splitter.title='Drag to resize categories. Arrow keys also adjust width.';splitter.setAttribute('role','separator');splitter.setAttribute('aria-label','Resize category sidebar');splitter.setAttribute('aria-orientation','vertical');splitter.setAttribute('aria-valuemin',String(LIBRARY_RAIL.minimum));
  layout.insertBefore(splitter,content);
  let preferred=preference.read(),width=preferred,drag=null;
  const syncInsets=()=>{
    const rail=sidebar.getBoundingClientRect();
    // The scrollport reserves its gutter even when the destination has no rows.
    for(const selector of ['[data-category-rail]','.rotation-categories','.library-record-rotation-categories']){
      const list=sidebar.querySelector(selector);
      if(!list?.clientWidth)continue;
      const padding=parseFloat(list.ownerDocument.defaultView.getComputedStyle(list).paddingInlineEnd)||0;
      const inset=Math.max(8,rail.right-list.getBoundingClientRect().left-list.clientWidth+padding);
      layout.style.setProperty('--library-content-inset',`${inset}px`);
      return;
    }
  };
  const apply=(value,persist=false)=>{const measured=layout.getBoundingClientRect().width,available=measured>0?measured:1000;width=libraryRailWidth(value,available);layout.style.setProperty('--library-rail',`${width}px`);splitter.setAttribute('aria-valuenow',String(width));splitter.setAttribute('aria-valuemax',String(libraryRailWidth(LIBRARY_RAIL.maximum,available)));syncInsets();onResize();if(persist&&preferred!==width){preferred=width;preference.write(width);}};
  splitter.onkeydown=event=>{const next=event.key==='Home'?LIBRARY_RAIL.minimum:event.key==='End'?LIBRARY_RAIL.maximum:event.key==='ArrowLeft'?width-(event.shiftKey?20:10):event.key==='ArrowRight'?width+(event.shiftKey?20:10):null;if(next!==null&&!drag){event.preventDefault();event.stopPropagation();apply(next,true);}};
  splitter.onpointerdown=event=>{if(drag||event.button!==0)return;event.preventDefault();splitter.focus();drag={id:event.pointerId,x:event.clientX,width,preferred};splitter.setPointerCapture(event.pointerId);};
  splitter.onpointermove=event=>{if(drag?.id===event.pointerId)apply(drag.width+event.clientX-drag.x);};
  const release=(commit=false)=>{const active=drag;drag=null;if(!active)return;if(commit&&width!==active.width)apply(width,true);else apply(active.preferred);if(splitter.hasPointerCapture(active.id))splitter.releasePointerCapture(active.id);};
  splitter.onpointerup=event=>{if(event.pointerId===drag?.id)release(true);};
  splitter.onpointercancel=splitter.onlostpointercapture=()=>release();
  let observer=null;
  let utilitiesOpen=null;
  const stopDrag=()=>{root.classList.remove('library-dragging');const utilities=sidebar.querySelector('details.library-utilities');if(utilities&&utilitiesOpen!==null)utilities.open=utilitiesOpen;utilitiesOpen=null;};
  const stopObserving=()=>{const previous=observer;observer=null;previous?.disconnect();};
  const retire=()=>{stopObserving();release();stopDrag();};
  const observe=()=>{
    if(observer||!root.open||typeof ResizeObserver!=='function')return;
    const current=new ResizeObserver(()=>{if(observer===current&&root.open&&!drag)apply(preferred);});
    observer=current;current.observe(layout);
  };
  root.addEventListener('dragstart',event=>{if(event.target.closest('[data-item]')){root.classList.add('library-dragging');const utilities=sidebar.querySelector('details.library-utilities');if(utilities){utilitiesOpen=utilities.open;utilities.open=true;}}});
  for(const type of ['dragend','drop'])root.addEventListener(type,stopDrag);
  const style=document.createElement('style');style.textContent=`
    .desktop-library [data-library-layout]{position:relative;}
    .desktop-library [data-library-recovery]{position:absolute;inset-block-start:12px;inset-inline-end:12px;inset-inline-start:calc(var(--library-rail,170px) + 30px);z-index:4;box-sizing:border-box;max-height:calc(100% - 24px);overflow:auto;display:flex;flex-direction:column;gap:8px;padding:12px;background:var(--vh-surface-window);border:1px solid var(--divider-color);border-radius:8px;overflow-wrap:anywhere;}
    .desktop-library [data-library-layout].flat>[data-library-recovery]{inset-inline-start:12px;}
    .desktop-library [data-library-recovery][hidden],.desktop-library [data-library-recovery] p:empty,.desktop-library [data-library-recovery] .outcome[hidden]{display:none;}
    .desktop-library [data-library-recovery] p{margin:0;white-space:pre-line;}
    .desktop-library [data-library-recovery] .outcome{margin:0;padding:0;border:0;display:flex;flex-wrap:wrap;gap:8px;}
    .desktop-library [data-library-recovery]>.rotation-notice{position:static;inset:auto;z-index:auto;width:auto;max-width:none;margin:0;padding:0;border:0;background:transparent;}
    .desktop-library{--library-record-category-width:var(--record-list-category-width,175px);--library-start-width:min(1175px,calc(100% - 40px));width:var(--library-start-width);height:min(900px,calc(100dvh - 48px));min-width:var(--library-start-width);max-width:calc(100% - 40px);min-height:min(600px,calc(100dvh - 48px));max-height:calc(100dvh - 48px);resize:both;display:flex;flex-direction:column;gap:10px;overflow:hidden}
    .desktop-library:not([open]){display:none}.desktop-library>h2,.desktop-library>p,.desktop-library>footer,.desktop-library>.library-tabs,.desktop-library>.tabs{flex:none;margin:0}
    .desktop-library>.dialog-titlebar{flex:none;position:relative}
    .desktop-library>.dialog-titlebar>[data-library-product-title]{position:absolute;inset-inline:0;inset-block-start:50%;transform:translateY(-50%);text-align:center;pointer-events:none;color:var(--vh-text-primary)}
    .desktop-library [data-library-layout]{border:1px solid var(--divider-color);border-radius:12px;padding:4px 8px;background:var(--vh-surface-card)}
    .library-thumbnail-visual{display:block;position:relative;min-width:0;width:max-content;justify-self:center}.bundled-badge{position:absolute;left:-4px;bottom:-4px;display:grid;place-items:center;box-sizing:border-box;width:20px;height:20px;border-radius:3px;border:0;background:transparent;color:var(--vh-text-primary);font:bold 14px/1 system-ui;pointer-events:auto}
    .library-thumbnail-visual>.author-preview{right:-4px;bottom:-4px;width:20px;height:20px;font-size:12px}
    .library-thumbnail-visual>.bundled-badge{left:auto;right:-4px}
    .library-thumbnail-status{display:flex;justify-content:flex-end;align-items:center;gap:4px;min-height:16px;}
    .library-thumbnail-status svg{display:block;width:16px;height:16px;}
    .library-thumbnail-status [data-board-status="private"]{color:var(--vh-brand-orange);}
    .library-thumbnail-status [data-board-status="synced"]{color:var(--vh-library-sync-color,#18bcf2);}
    .library-thumbnail-status [data-board-status="pending"]{color:var(--vh-text-secondary);}
    .desktop-library>p:empty,.desktop-library>.library-hover:empty{display:none}
    .desktop-library>.outcome{margin-top:0}
    .desktop-library .library-tabs,.desktop-library>.tabs{justify-content:start;min-height:44px;background:var(--vh-surface-card);border:1px solid var(--divider-color);border-radius:24px;gap:0;padding:0 12px;}
    .desktop-library .library-tabs>[data-view],.desktop-library .library-tabs>[data-rotation-tab],.desktop-library .library-tabs>[data-advanced-tab]{border:0;border-radius:0;color:var(--vh-text-primary);border-bottom:3px solid transparent;}
    .desktop-library .library-tabs>[data-view][aria-pressed="true"],.desktop-library .library-tabs>[data-rotation-tab][aria-pressed="true"],.desktop-library .library-tabs>[data-advanced-tab][aria-pressed="true"]{outline:none;background:var(--vh-surface-inset);border-bottom-color:var(--vh-text-accent);}
    .desktop-library [data-view="deleted"]{margin-left:auto}
    .desktop-library [data-library-layout]{display:grid;grid-template-columns:var(--library-rail,170px) 6px minmax(0,1fr);gap:8px;flex:1;min-height:0;overflow:hidden;margin-top:0}
    .desktop-library [data-library-layout].flat{padding:20px;}
    /* Scroll the category lists, leaving their disclosure headings in place. */
    .desktop-library [data-library-sidebar]{min-width:0;min-height:0;display:flex;flex-direction:column;gap:8px;overflow:clip;padding:0;border:0;max-height:none;scrollbar-gutter:auto}
    .desktop-library [data-library-sidebar]>details[open]{overflow:clip;scrollbar-gutter:auto}
    .desktop-library [data-library-sidebar]>details[open]::details-content{display:flex;flex-direction:column;flex:1;min-height:0}
    .desktop-library [data-categories],.desktop-library [data-category-rail]{flex:1;min-height:0;overflow:auto;max-height:none;align-content:start}
    .desktop-library [data-category-rail]{box-sizing:border-box;grid-template-columns:minmax(0,1fr);overflow-x:hidden}
    .desktop-library [data-category-rail][data-category-pending] .category-count{visibility:hidden}
    .desktop-library [data-library-sidebar] :is([data-category-rail],.rotation-categories){padding-inline-end:8px;scrollbar-gutter:stable}
    .desktop-library .category-row{min-width:0}
    .desktop-library [data-library-sidebar] [data-category-id]{display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%;min-width:0;box-sizing:border-box;text-align:left}
    .desktop-library [data-library-sidebar] [data-category-id]>span:first-child{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .desktop-library [data-library-sidebar] .category-count{flex:none;margin-left:auto;text-align:right;font-variant-numeric:tabular-nums}
    .desktop-library [data-category-id][hidden]{display:none}
    .desktop-library [data-library-sidebar],.desktop-library [data-category-rail]{background:transparent}
    .desktop-library [data-library-sidebar] [data-category-id]{background:transparent;border-color:transparent}
    .desktop-library [data-library-sidebar] [data-category-id]:hover:not(:disabled){background:var(--vh-surface-action);border-color:var(--divider-color)}
    .desktop-library [data-library-sidebar] [data-category-id][aria-pressed="true"]{background:var(--vh-surface-selected);border-color:var(--vh-text-accent)}
    .desktop-library .category-inline-editor{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-items:center;gap:8px;min-width:0;box-sizing:border-box;height:auto;min-height:44px;padding:0 5px}
    .desktop-library .category-inline-editor>input{grid-column:1/-1}
    .desktop-library .category-inline-editor>[data-category-inline-cancel]{grid-column:2}
    .desktop-library .category-inline-editor input{box-sizing:border-box;min-width:0;width:100%;height:44px;margin:0}
    .desktop-library .category-inline-editor button{min-width:44px;padding-inline:8px}
    .desktop-library [data-add-category]{display:block;flex:none;align-self:center;border:1px solid var(--divider-color);margin: auto auto 10px}
    .desktop-library[data-rotation-active="true"] .category-sidebar>details>[data-add-category]{display:none}
    .desktop-library [data-library-content]{position:relative;min-width:0;min-height:0;display:flex;flex-direction:column;overflow:auto;padding-inline-start:var(--library-content-inset,8px)}
    .desktop-library [data-library-layout].flat [data-library-content]{padding-inline-start:0}
    .desktop-library[data-library-view] button[data-library-busy]:disabled{opacity:1;cursor:progress}
    .desktop-library .deleted-section-header:disabled{opacity:1;cursor:default}
    .desktop-library [data-library-splitter]{display:flex;align-items:center;justify-content:center;cursor:col-resize;border-inline:1px solid var(--divider-color);border-radius:4px;touch-action:none;min-height:100%}
    .desktop-library [data-library-splitter]::after{content:"";width:4px;height:40px;border-radius:2px;background:var(--vh-text-secondary)}
    .desktop-library [data-library-splitter]:hover{background:var(--secondary-background-color)}
    .desktop-library [data-library-splitter]:focus-visible{outline:2px solid var(--vh-text-accent);outline-offset:-2px}
    .desktop-library [data-library-detail]{display:flex;flex-direction:column;justify-content:center;align-items:center;flex:1;min-height:180px;margin:12px 0 0;gap:12px}
    .desktop-library [data-library-detail]>.board{width:100%;max-width:100%;box-sizing:border-box;flex:none}.desktop-library [data-library-detail]>p{margin:0;font-size:12px;color:var(--vh-text-secondary)}
    .desktop-library [data-library-layout].flat{grid-template-columns:minmax(0,1fr)}.desktop-library [data-library-layout].flat>[data-library-sidebar],.desktop-library [data-library-layout].flat>[data-library-splitter]{display:none}
    .desktop-library[data-library-view="saved"] [data-library-detail],.desktop-library[data-library-view="deleted"] [data-library-detail]{display:none}
    .desktop-library:not([data-library-view="boards"]) .graphic-colors{display:none}
    .desktop-library .saved-board-row>[data-item]{display:block;text-align:left;color:var(--vh-text-primary)}
    .desktop-library .saved-board-row>[data-item]:is([aria-pressed="true"],:focus-visible){outline:none}
    .desktop-library .saved-board-row:has(>[data-item]:focus-visible){outline:2px solid var(--vh-text-accent);outline-offset:-2px}
    .desktop-library .saved-board-row:has(>[data-item][aria-pressed="true"]){background:var(--vh-surface-selected)}
    .saved-row-selection{display:grid;grid-template-columns:minmax(0,1fr) var(--library-record-category-width);align-items:center;gap:8px;min-width:0;padding-inline-end:8px;border-radius:8px}
    .desktop-library .saved-row-selection>[data-item]{display:block;min-width:0;width:100%;text-align:left;border-color:transparent;background:transparent;color:var(--vh-text-primary);box-shadow:none}
    .desktop-library .saved-row-selection>[data-item]:is(:focus,[aria-pressed="true"]){outline:none}
    .saved-row-selection:has(>[data-item]:focus){outline:none}
    .desktop-library .saved-row-selection:hover{box-shadow:none}
    .desktop-library .saved-row-selection:has([data-saved-editor]){display:block;padding:0;box-shadow:none;outline:none}
    .desktop-library .saved-row-selection>[data-item][hidden]{display:none}
    .saved-row-selection:has([data-saved-editor])>.saved-board-category{display:none}
    .desktop-library .saved-inline-editor{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr) max-content;gap:8px;align-items:center;min-width:0}
    .desktop-library .saved-inline-editor label{min-width:0;margin:0}
    .desktop-library .saved-inline-editor :is(input,select){box-sizing:border-box;width:100%;min-width:0;height:40px;margin:0;background-color:var(--vh-surface-inset);border:1px solid transparent;color:var(--vh-text-primary)}
    .desktop-library .saved-inline-editor .saved-edit-actions{display:flex;gap:8px;justify-self:end}
    .desktop-library .saved-inline-editor .saved-edit-actions>button{height:36px;min-height:36px;max-height:36px;min-width:62px}
    .desktop-library .saved-inline-editor select[hidden]{display:none}
    .desktop-library .saved-inline-editor .library-category-picker{width:100%;margin:0}
    .desktop-library .saved-inline-editor .library-category-picker .area-trigger{box-sizing:border-box;height:40px;min-height:40px;margin:0;background:var(--vh-surface-inset);border:1px solid transparent}
    .desktop-library .saved-inline-editor .library-category-picker .area-trigger:is(:focus-visible,[aria-expanded="true"]){outline:2px solid var(--vh-text-accent);outline-offset:-2px}
    .desktop-library .library-category-picker .area-options{overflow:hidden;padding:0;background:var(--vh-surface-inset)}
    .desktop-library .library-category-picker .area-scroll-options{overflow-y:auto;overscroll-behavior:contain}
    .desktop-library .library-category-picker .area-options button.area-option{min-height:30px;padding:4px 12px}
    .desktop-library .library-category-picker .area-action-divider{margin:7px 8px;border-color:var(--vh-text-accent)}
    .desktop-library .library-category-picker .area-action-footer{padding:0 8px 4px}
    .desktop-library .library-category-picker .area-footer-action{width:100%;height:34px;min-height:34px;padding:4px 12px;background:transparent;border-color:transparent;color:var(--vh-text-accent)}
    .desktop-library .saved-inline-editor input[aria-invalid="true"]{border-color:transparent;outline:3px solid var(--vh-text-error);outline-offset:-3px;box-shadow:none}
    .desktop-library .saved-inline-editor [data-inline-cancel]{background:var(--vh-surface-inset);border:1px solid var(--vh-text-accent);color:var(--vh-text-primary)}
    .desktop-library .carousel-inline-editor [data-inline-cancel]{background:var(--vh-surface-window);border:1px solid var(--vh-text-secondary);color:var(--vh-text-primary)}
    .desktop-library .saved-board-row:focus-within{outline:2px solid var(--vh-text-accent);outline-offset:-2px}
    .desktop-library .saved-board-row:has(.saved-row-selection>[data-item][aria-pressed="true"]){background:var(--vh-surface-selected);border-color:var(--vh-text-accent)}
    .desktop-library .saved-row-selection:has(>[data-item]:focus),.desktop-library .deleted-row-selection:has(>[data-item]:focus){outline:none}
    .desktop-library .saved-board-row .saved-row-selection>[data-item]:is(:focus,:focus-visible){outline:none;box-shadow:none}
    .desktop-library[data-library-view="boards"] .thumbnail-list .item-label[hidden]{display:none}
    .desktop-library.library-dragging [data-add-category]{border:2px dotted var(--vh-text-accent)}
    .desktop-library.library-dragging [data-add-category][data-drop-position="move"],.desktop-library [data-category-id][data-drop-position="move"]{outline:2px solid var(--vh-text-accent);outline-offset:-2px;border-radius:4px}
    .bundled-badge svg,.bundled-row-label svg,[data-restore-bundled]>svg{width:20px;height:20px;flex:none}
    .bundled-row-label,[data-restore-bundled]{display:inline-flex;align-items:center;gap:8px}
    .deleted-board-origin{display:inline-flex;align-items:center;color:var(--vh-text-secondary);flex:none}
    .deleted-board-origin:has(.bundled-row-label){margin-inline-end:25px}
    .library-record-board-row .saved-board-actions:has(.deleted-board-origin){gap:0}
    .library-record-board-row .saved-board-actions:has(.deleted-board-origin) [data-deleted-action="restore"]{margin-inline-start:6px}
    .saved-row-selection>.saved-board-category{min-width:0;text-align:start;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
    .saved-row-selection time{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
    .desktop-library .deleted-row-selection>[data-item]{display:block;min-width:0;width:100%;text-align:left;border-color:transparent;background:transparent;color:var(--vh-text-primary);box-shadow:none}
    .desktop-library .deleted-row-selection>[data-item]:is(:focus,[aria-pressed="true"]){outline:none}
    .deleted-row-selection:has(>[data-item]:focus){outline:none}
    .desktop-library .deleted-row-selection:hover{box-shadow:none}
    .desktop-library .saved-board-row:hover:not(:focus-within):not(:has([data-item][aria-pressed="true"])){box-shadow:inset 0 0 0 1px var(--vh-accent-color)}
    .library-record-board-row .bundled-row-label{display:inline-flex;align-items:center;margin:0}
    .deleted-row-selection>.deleted-board-origin{margin-inline-end:0}
    .desktop-library .saved-board-row:not(.library-record-board-row){grid-template-columns:minmax(0,1fr) 260px}
    .desktop-library .saved-board-row.library-record-board-row{grid-template-columns:minmax(0,1fr) auto}
    .desktop-library .saved-board-actions{justify-content:flex-end;align-items:center}
    .desktop-library .library-record-board-row .saved-row-selection>[data-item]{display:grid;grid-template-columns:28px minmax(0,1fr);align-items:center;gap:0 15px;min-height:44px;padding:0;line-height:18px;}
    @media(max-width:700px){.desktop-library .saved-board-row:not(.library-record-board-row),.desktop-library .saved-board-row.library-record-board-row{grid-template-columns:minmax(0,1fr)}.desktop-library .saved-board-actions{grid-column:1}.desktop-library .saved-row-selection{grid-template-columns:minmax(0,1fr)}.desktop-library .saved-row-selection>.saved-board-category{padding-inline-start:55px}}
    .library-inline-board-preview{position:relative}
    .durable-library[data-restore-original="true"]{border-color:var(--vh-text-accent)}
    .desktop-library .saved-board-row :is(time,.deleted-board-type){margin-inline-start:10px;}
    .desktop-library .deleted-board-type{display:block;font-size:12px;color:var(--vh-text-secondary);margin-top:3px}
    .desktop-library .saved-board-row>.library-inline-board-preview{grid-column:1/-1;box-sizing:border-box;justify-self:center;width:min(calc(100% - 38px),var(--inline-board-preview-width,640px));margin:8px 38px 8px 0;pointer-events:auto}
    .desktop-library .library-record-board-row>.library-inline-board-preview{--deleted-board-extra-inset:25px;width:calc(min(100% - 38px - 2 * var(--deleted-preview-inset),var(--inline-board-preview-width,640px)) - 2 * var(--deleted-board-extra-inset));margin-inline:0;}
    .desktop-library .saved-board-actions .saved-icon{background:var(--secondary-background-color,var(--divider-color))}
    .desktop-library .saved-board-actions :is(.saved-icon,.delete-button){width:46px;min-width:46px;max-width:46px;flex:0 0 46px;padding:4px;}
    .desktop-library .saved-board-actions :is([data-saved-action="delete"],[data-deleted-action="purge"]){background:var(--vh-text-error);color:var(--vestahome-destructive-text-color,#fff)}
    .desktop-library .saved-list,.desktop-library .flat-list{flex:1;max-height:none;min-height:0;overflow:auto;align-content:start}
    .desktop-library:is([data-library-view="saved"],[data-library-view="deleted"]) [data-library-content]{display:grid;grid-template-rows:auto minmax(0,1fr);overflow:hidden;row-gap:0;}
    .desktop-library:is([data-library-view="saved"],[data-library-view="deleted"]) .library-utilities{grid-row:1;grid-column:1}
    .desktop-library:is([data-library-view="saved"],[data-library-view="deleted"]) [data-items]{grid-row:2;grid-column:1;border:1px solid var(--divider-color);border-radius:6px;}
    .desktop-library:is([data-library-view="saved"],[data-library-view="deleted"]) [data-empty]{grid-row:2;grid-column:1;display:grid;place-items:center;text-align:center;color:var(--vh-text-secondary);margin:0;padding:12px;pointer-events:none}
    .desktop-library:is([data-library-view="saved"],[data-library-view="deleted"]) [data-empty]:empty{display:none}
    .desktop-library .saved-author-metadata{row-gap:0;line-height:1.25;}.desktop-library .saved-author-metadata>:is(time,.deleted-board-type){grid-column:2;margin-top:0;}
    .desktop-library[data-library-view="boards"] [data-library-content]{--library-carousel-top-gap:24px;box-sizing:border-box;padding-top:var(--library-carousel-top-gap);display:grid;grid-template-rows:clamp(60px,25%,190px) auto auto minmax(0,1fr);gap:8px;overflow:hidden}
    .desktop-library[data-library-view="boards"] [data-items]{grid-row:1;grid-column:1;box-sizing:border-box;height:100%;min-height:0;max-height:none;margin:0 38px;padding-inline:0;overflow:auto;align-content:center;border:1px solid var(--divider-color);border-radius:6px;background:var(--vh-surface-inset,var(--secondary-background-color))}
    .desktop-library[data-library-view="boards"] .thumbnail-list>[data-item]{position:relative;}
    .desktop-library[data-library-view="boards"] .saved-list.thumbnail-list{grid-template-columns:repeat(4,230px);scrollbar-width:thin;}
    .desktop-library[data-library-view="boards"] .thumbnail-list .item-label{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
    .desktop-library[data-library-view="boards"] .thumbnail-list>[data-item]+[data-item]::before{content:"";position:absolute;inset-block:8px;inset-inline-start:-3px;width:1px;background:var(--divider-color);pointer-events:none;}
    .desktop-library .thumbnail-list button{grid-template-columns:minmax(0,1fr);justify-content:stretch;background:transparent;border-color:transparent}
    .desktop-library .thumbnail-list button[aria-pressed="true"]{background:var(--vh-surface-selected);border-color:var(--vh-text-accent)}
    .desktop-library .thumbnail-list [data-thumbnail]{width:210px;height:auto;min-width:0;aspect-ratio:${flagshipPreviewGeometry.width}/${flagshipPreviewGeometry.height}}
    .desktop-library .thumbnail-list [data-thumbnail]:has(.library-thumbnail-note-frame){display:grid;place-items:center}
    .desktop-library .thumbnail-list .library-thumbnail-note-frame{width:100%}
    .desktop-library[data-library-view="boards"] [data-carousel]{grid-row:1;grid-column:1;display:grid;grid-template-columns:32px minmax(0,1fr) 32px;align-items:center;min-width:0;margin:0;gap:6px;pointer-events:none;background:transparent}
    .desktop-library[data-library-view="boards"] [data-carousel] button{width:32px;min-width:32px;height:72px;padding:0;display:grid;place-items:center;line-height:1;pointer-events:auto;border:1px solid var(--divider-color);background:var(--secondary-background-color);border-radius:6px}
    .desktop-library [data-carousel] button>svg{display:block;width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}
    .desktop-library [data-carousel] button:hover:not(:disabled){border-color:var(--vh-text-accent);background:var(--divider-color)}.desktop-library [data-carousel] button:disabled{opacity:.45}
    .desktop-library [data-carousel-prev]{grid-column:1}.desktop-library [data-carousel-next]{grid-column:3}
    .desktop-library [data-carousel-position]{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
    .desktop-library[data-library-view="boards"] .graphic-colors{grid-row:3;min-width:0;min-height:156px;margin:0;overflow:visible}
    .desktop-library .graphic-color-options{box-sizing:border-box;min-width:0;flex-wrap:wrap;gap:12px 18px;margin-inline:20px;padding:8px 12px}.desktop-library .graphic-swatches{flex-wrap:wrap;min-width:0;gap:8px}
    .desktop-library .graphic-density-label{margin-top:20px}
    .desktop-library .graphic-colors .field-label,.desktop-library .graphic-color-options label{color:var(--vh-text-primary);}
    .desktop-library .graphic-colors input[type="range"]{display:block;box-sizing:border-box;width:calc(100% - 40px);max-width:100%;min-width:0;margin:0 20px;padding:0}
    .desktop-library[data-library-view="boards"] [data-library-detail]{grid-row:4;container-type:size;min-height:0;margin:0;gap:10px;padding-inline:30px;box-sizing:border-box;overflow:hidden}
    .desktop-library[data-library-view="boards"] [data-library-detail]>.board{width:min(100%,max(0px,calc((100cqh - 40px) * 3.4)))}
    .desktop-library[data-library-view="boards"] [data-empty]{position:absolute;inset:var(--library-carousel-top-gap) 0 auto;display:grid;place-items:center;height:clamp(60px,25%,190px);margin:0;padding:8px;pointer-events:none;color:var(--vh-text-secondary)}
    .desktop-library details.library-utilities{font-size:12px}.desktop-library .library-utilities .paging{margin:8px 0;gap:4px}
    .desktop-library .library-organization-controls{display:none!important}
    .desktop-library footer{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:var(--vh-action-gap) var(--vh-action-feedback-gap);height:var(--vh-action-height);min-height:var(--vh-action-height);max-height:var(--vh-action-height);margin-top:0;overflow:auto;}
    .desktop-library [data-library-footer-info]{grid-column:1/3;display:flex;align-items:center;gap:12px;min-width:0;max-height:var(--vh-action-height);overflow:auto;font-size:12px;overflow-wrap:anywhere}.desktop-library [data-library-footer-info] p{margin:0}.desktop-library [data-library-footer-info] p:empty{display:none}
    .desktop-library [data-library-footer-actions]{grid-column:3;display:flex;gap:var(--vh-action-gap);align-items:center;justify-content:end;flex-wrap:nowrap}
    .desktop-library[data-rotation-composing="true"]>footer>[data-library-footer-info]{grid-row:2;align-self:start;max-height:none;flex-wrap:wrap;overflow:visible}
    .desktop-library[data-rotation-composing="true"]>footer>[data-library-footer-actions]{grid-row:2}
    dialog[data-compact-category]{width:min(420px,calc(100% - 40px));max-width:420px;height:fit-content;max-height:90vh;overflow:auto}
  `;root.append(style);
  // Hidden dialogs may not be measurable; Graphics admission/resize reapplies
  // the preferred width without replacing it with a temporary viewport clamp.
  apply(preferred);
  function view(value,{showCategories=value==='boards'||['saved','deleted'].includes(value)&&root.dataset.deletedCategories==='true'}={}){
    root.dataset.libraryView=value;
    layout.classList.toggle('flat',!showCategories);
    if(showCategories){apply(preferred);observe();}else stopObserving();
    const utilities=sidebar.querySelector('details.library-utilities')||content.querySelector('details.library-utilities');
    if(categoryTabs&&utilities){
      if(showCategories){
        const add=sidebar.querySelector('[data-add-category]');
        sidebar.insertBefore(utilities,add?.parentElement===sidebar?add:null);
      }else content.insertBefore(utilities,content.children[0]);
    }
  }
  return {splitter,apply,syncInsets,retire,view,width:()=>width};
}
