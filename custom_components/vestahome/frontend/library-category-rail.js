import {paintProjectionCount,reconcileCategoryRows} from './library-layout.js';
import {libraryError} from './library-client.js';
import {catalogCategoryName} from './catalog-display-text.js';

export async function readLibraryCategories(client,options,valid,prepared=null) {
  const read=cursor=>client.page('page_categories',{limit:32,cursor,...options});
  const first=prepared??await read(null);valid();
  if(!first.next_cursor)return first;
  const entries=[],seen=new Set(),cursors=new Set();
  let page=first;
  while(true){
    if(page.generation!==first.generation)throw libraryError('stale_page');
    for(const entry of page.entries){
      if(seen.has(entry.id))throw libraryError('stale_page');
      seen.add(entry.id);entries.push(entry);
    }
    const cursor=page.next_cursor;
    if(!cursor)return {...first,entries,next_cursor:null};
    const key=JSON.stringify(cursor);
    if(!page.entries.length||cursors.has(key))throw libraryError('stale_page');
    cursors.add(key);page=await read(cursor);valid();
  }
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
  constructor(api) {this.api=api;}
  paintActiveCounts({active,saved_active,entries}){
    for(const button of this.api.host.querySelectorAll('[data-category-id]')){
      const id=button.dataset.categoryId,total=id===''?active:id===this.api.savedId?saved_active:entries[id];
      if(total!==undefined)paintProjectionCount(button,button.children[1],button.children[0].textContent,total);
    }
  }
  draw(ready=false,activeCounts=null,pending=false) {
    this.api.closeEditor();this.api.ready=ready;const host=this.api.host;if(!this.api.page){this.verifiedPage=null;host.replaceChildren();return;}
    // Retain row identity through selection/count refresh so the browser can
    // deliver a native double-click and restore focus to the same category.
    const retained=new Map([...host.querySelectorAll('[data-category-id]')].map(button=>[button.dataset.categoryId,button])),containers=[];
    const select=this.api.selector,selected={id:select.value,name:select.selectedOptions[0]?.textContent},page=this.api.page,view=this.api.view;
    const rows=libraryCategoryRows(this.api.page,selected,this.api.savedId,this.api.view==='deleted');
    const retainCounts=pending&&this.view===view&&this.verifiedPage===page;
    // A filtered tab transition is not a reorder. Animating its returning rows
    // exposes the old hit region until the transform ends under the pointer.
    const animate=this.view===view&&rows.length===retained.size&&rows.every(row=>retained.has(row.id));
    for(const row of rows){
      const button=retained.get(row.id)||document.createElement('button'),name=button.children[0]||document.createElement('span'),count=button.children[1]||document.createElement('span');button.type='button';button.dataset.categoryId=row.id;button.setAttribute('aria-pressed',String(row.id===selected.id));
      const newer=activeCounts&&(row.id===''?activeCounts.active:row.id===this.api.savedId?activeCounts.saved_active:activeCounts.entries[row.id]);
      const total=newer??(ready?row.count:retainCounts&&retained.has(row.id)?count.textContent:null);
      if(name.textContent!==row.name)name.textContent=row.name;
      paintProjectionCount(button,count,row.name,total);
      count.className='category-count';if(!retained.has(row.id))button.append(name,count);button.disabled=(this.api.working||!ready)&&this.api.selectingRow!==button;
      const current=()=>this.api.page===page&&this.api.view===view&&button.isConnected!==false&&!button.disabled&&host.contains(button);
      button.onclick=event=>{if(current())return this.api.select(row,button,event);};button.ondblclick=()=>{if(current())return this.api.doubleClick(button);};const container=retained.has(row.id)?button.parentElement:document.createElement('div');container.className='category-row';if(!retained.has(row.id))container.append(button);containers.push(container);
    }
    reconcileCategoryRows(host,containers,{horizontal:host.ownerDocument?.defaultView?.getComputedStyle(host).display==='flex',animate});this.view=view;if(ready)this.verifiedPage=page;this.api.syncInsets();
  }
}
