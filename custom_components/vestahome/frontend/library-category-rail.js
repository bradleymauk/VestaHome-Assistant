import {reconcileCategoryRows} from './library-layout.js';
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
  return deleted?rows.filter(row=>!row.id||row.id===selected?.id||Number(row.count)>0):rows;
}

// Retains category row/label identity while projecting fresh counts and selection.
export class LibraryCategoryRail {
  constructor(api) {this.api=api;}
  draw(ready=false) {
    this.api.closeEditor();this.api.ready=ready;const host=this.api.host;if(!this.api.page){host.replaceChildren();return;}
    // Retain row identity through selection/count refresh so the browser can
    // deliver a native double-click and restore focus to the same category.
    const retained=new Map([...host.querySelectorAll('[data-category-id]')].map(button=>[button.dataset.categoryId,button])),containers=[];
    const select=this.api.selector,selected={id:select.value,name:select.selectedOptions[0]?.textContent},page=this.api.page,view=this.api.view;
    const rows=libraryCategoryRows(this.api.page,selected,this.api.savedId,this.api.view==='deleted');
    // A filtered tab transition is not a reorder. Animating its returning rows
    // exposes the old hit region until the transform ends under the pointer.
    const animate=this.view===view&&rows.length===retained.size&&rows.every(row=>retained.has(row.id));
    for(const row of rows){
      const button=retained.get(row.id)||document.createElement('button'),name=button.children[0]||document.createElement('span'),count=button.children[1]||document.createElement('span');button.type='button';button.dataset.categoryId=row.id;button.setAttribute('aria-pressed',String(row.id===selected.id));name.textContent=row.name;count.textContent=ready&&row.count!==null?row.count:'—';count.className='category-count';button.setAttribute('aria-label',row.name+(ready&&row.count!==null?' ('+row.count+')':' (count unavailable)'));if(!retained.has(row.id))button.append(name,count);button.disabled=(this.api.working||!ready)&&this.api.selectingRow!==button;
      const current=()=>this.api.page===page&&this.api.view===view&&button.isConnected!==false&&!button.disabled&&host.contains(button);
      button.onclick=event=>{if(current())return this.api.select(row,button,event);};button.ondblclick=()=>{if(current())return this.api.doubleClick(button);};const container=retained.has(row.id)?button.parentElement:document.createElement('div');container.className='category-row';if(!retained.has(row.id))container.append(button);containers.push(container);
    }
    reconcileCategoryRows(host,containers,{horizontal:host.ownerDocument?.defaultView?.getComputedStyle(host).display==='flex',animate});this.view=view;this.api.syncInsets();
  }
}
