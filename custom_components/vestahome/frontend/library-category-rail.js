import {paintProjectionCount,reconcileCategoryRows} from './library-layout.js';
import {libraryError,walkLibraryBoardPages} from './library-client.js';
import {catalogCategoryName} from './catalog-display-text.js';

export function readLibraryCategories(client,options,valid,prepared=null,expectedCollection) {
  const read=cursor=>client.page('page_categories',{limit:32,cursor,...options},valid);
  return readCategoryPages(read,valid,prepared,client.product==='Note'?128:Infinity,expectedCollection);
}

export async function readCategoryPages(read,valid,prepared=null,maxPages=Infinity,expectedCollection) {
  const entries=[];
  let first=null,collection=expectedCollection,pages=0;
  await walkLibraryBoardPages(async cursor=>{
    const page=cursor===null&&prepared?prepared:await read(cursor);valid();
    first??=page;
    collection??=first.next_cursor?.collection_id;
    pages++;
    if(page.generation!==first.generation||page.policy_revision!==first.policy_revision)
      throw libraryError('stale_page');
    if(page.next_cursor&&collection!==undefined&&page.next_cursor.collection_id!==collection)
      throw libraryError('connected_unauthorized');
    if(page.next_cursor&&pages>=maxPages)throw libraryError('stale_page');
    return page;
  },page=>{entries.push(...page.entries);},{limit:Infinity});
  return pages===1?first:{...first,entries,next_cursor:null,
    ...(collection===undefined?{}:{cursor_collection:collection})};
}

export function libraryCategoryRows(page,selected,savedId,deleted=false) {
  const field=deleted?'deleted_count':'active_count',total=deleted?'deleted':'active';
  const rows=[{id:'',name:'All categories',count:page.counts[total]},...page.entries.filter(entry=>entry.id!==savedId).map(entry=>({id:entry.id,name:catalogCategoryName(entry),count:entry[field]}))];
  if(selected?.id&&selected.id!==savedId&&!rows.some(row=>row.id===selected.id))rows.push({id:selected.id,name:selected.name,count:null});
  rows.push({id:savedId,name:'Saved',count:page.counts[deleted?'saved_deleted':'saved_active']});
  return deleted?rows.filter(row=>!row.id||Number(row.count)>0||row.id!==savedId&&row.id===selected?.id):rows;
}

// Retains category row/label identity while projecting fresh counts and selection.
export class LibraryCategoryRail {
  constructor(api) {
    this.api=api;
    this.host=api.host;
    this.binding=0;
  }
  activate(api) {
    this.clear(this.api);
    this.api=api;
    this.binding++;
  }
  clear(api) {
    if(this.api!==api)return;
    this.host.replaceChildren();
    this.view=this.verifiedPage=this.projection=null;
    this.setPendingView(null);
    if(api)api.ready=false;
  }
  beginView(view) {
    this.setPendingView(['saved','deleted'].includes(view)&&this.view!==view?view:null);
  }
  setPendingView(view) {
    this.pendingView=view;
    this.host.inert=Boolean(view);
    // Keep the verified labels in place while destination counts are read.
    // The outgoing rows are inert until the destination projection commits.
    if(view)this.host.dataset.categoryPending='';
    else delete this.host.dataset.categoryPending;
  }
  retire(api) {
    if(this.api!==api)return;
    this.clear(api);
    this.api=null;
    this.binding++;
  }
  read(api,client,options,valid,prepared=null,expectedCollection) {
    const binding=this.binding;
    const check=()=>{
      valid();
      if(this.api!==api||this.binding!==binding)throw libraryError('library_session_changed');
    };
    check();
    return readLibraryCategories(client,options,check,prepared,expectedCollection);
  }
  publish(api,page,view,key) {
    if(this.api!==api)return false;
    const name=page.entries.find(row=>row.id===key)?.name;
    this.projection={page,view,key,name};
    this.draw(true);
    return true;
  }
  paintActiveCounts({active,saved_active,entries}){
    const api=this.api;
    if(!api)return;
    for(const button of this.host.querySelectorAll('[data-category-id]')){
      const id=button.dataset.categoryId,total=id===''?active:id===api.savedId?saved_active:entries[id];
      if(total!==undefined)paintProjectionCount(button,button.children[1],button.children[0].textContent,total);
    }
  }
  draw(ready=false,activeCounts=null,pending=false) {
    const api=this.api,host=this.host;
    if(!api)return;
    const projection=this.projection,page=projection?.page??api.page,view=projection?.view??api.view;
    if(this.pendingView&&(!ready||this.pendingView!==view))return;
    api.closeEditor();api.ready=ready;
    if(!page){this.clear(api);return;}
    // Retain row identity through selection/count refresh so the browser can
    // deliver a native double-click and restore focus to the same category.
    const retained=new Map([...host.querySelectorAll('[data-category-id]')].map(button=>[button.dataset.categoryId,button])),containers=[];
    const select=api.selector,selected=projection?{id:projection.key,name:projection.name}:
      {id:select.value,name:select.selectedOptions[0]?.textContent};
    const rows=libraryCategoryRows(page,selected,api.savedId,view==='deleted');
    const retainCounts=pending&&this.view===view&&this.verifiedPage===page;
    // A filtered tab transition is not a reorder. Animating its returning rows
    // exposes the old hit region until the transform ends under the pointer.
    const animate=this.view===view&&rows.length===retained.size&&rows.every(row=>retained.has(row.id));
    for(const row of rows){
      const button=retained.get(row.id)||document.createElement('button'),name=button.children[0]||document.createElement('span'),count=button.children[1]||document.createElement('span');button.type='button';button.dataset.categoryId=row.id;button.setAttribute('aria-pressed',String(row.id===selected.id));
      const newer=activeCounts&&(row.id===''?activeCounts.active:row.id===api.savedId?activeCounts.saved_active:activeCounts.entries[row.id]);
      const total=newer??(ready?row.count:retainCounts&&retained.has(row.id)?count.textContent:null);
      if(name.textContent!==row.name)name.textContent=row.name;
      paintProjectionCount(button,count,row.name,total);
      count.className='category-count';if(!retained.has(row.id))button.append(name,count);button.disabled=(api.working||!ready)&&api.selectingRow!==button;
      const current=()=>!this.pendingView&&this.api===api&&(projection?this.projection===projection:api.page===page&&api.view===view)
        &&button.isConnected!==false&&!button.disabled&&host.contains(button);
      button.onclick=event=>{if(current())return api.select(row,button,event);};button.ondblclick=()=>{if(current())return api.doubleClick(button);};const container=retained.has(row.id)?button.parentElement:document.createElement('div');container.className='category-row';if(!retained.has(row.id))container.append(button);containers.push(container);
    }
    reconcileCategoryRows(host,containers,{horizontal:host.ownerDocument?.defaultView?.getComputedStyle(host).display==='flex',animate});this.view=view;if(ready){this.verifiedPage=page;this.setPendingView(null);}api.syncInsets();
  }
}
