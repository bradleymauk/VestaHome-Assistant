export function libraryCategoryRows(page,selected,savedId,deleted=false) {
  const field=deleted?'deleted_count':'active_count',total=deleted?'deleted':'active';
  const rows=[{id:'',name:'All categories',count:page.counts[total]},...page.entries.filter(entry=>entry.id!==savedId).map(entry=>({id:entry.id,name:entry.name,count:entry[field]}))];
  if(selected?.id&&selected.id!==savedId&&!rows.some(row=>row.id===selected.id))rows.push({id:selected.id,name:selected.name,count:null});
  rows.push({id:savedId,name:'Saved',count:page.counts[deleted?'saved_deleted':'saved_active']});return rows;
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
    for(const row of libraryCategoryRows(this.api.page,selected,this.api.savedId,this.api.view==='deleted')){
      const button=retained.get(row.id)||document.createElement('button'),name=button.children[0]||document.createElement('span'),count=button.children[1]||document.createElement('span');button.type='button';button.dataset.categoryId=row.id;button.setAttribute('aria-pressed',String(row.id===selected.id));name.textContent=row.name;count.textContent=ready&&row.count!==null?row.count:'—';count.className='category-count';button.setAttribute('aria-label',row.name+(ready&&row.count!==null?' ('+row.count+')':' (count unavailable)'));if(!retained.has(row.id))button.append(name,count);button.disabled=(this.api.working||!ready)&&this.api.selectingRow!==button;
      const current=()=>this.api.page===page&&this.api.view===view&&button.isConnected!==false&&!button.disabled&&host.contains(button);
      button.onclick=event=>{if(current())return this.api.select(row,button,event);};button.ondblclick=()=>{if(current())return this.api.doubleClick(button);};const container=retained.has(row.id)?button.parentElement:document.createElement('div');container.className='category-row';if(!retained.has(row.id))container.append(button);containers.push(container);
    }
    containers.forEach((container,index)=>{if(host.children[index]!==container)host.insertBefore(container,host.children[index]||null);});for(const container of [...host.children])if(!containers.includes(container))container.remove();this.api.syncInsets();
  }
}
