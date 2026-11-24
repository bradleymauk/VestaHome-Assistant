// Explicit administrator-only, page-local diagnostics. All writes enter the
// ordinary gesture queue; this panel never sends or recovers a command itself.
import {measureLibraryWork} from './library-timing.js';
export function moveBenchmarkEnabled(panel){
  const query=new URLSearchParams(globalThis.location?.search||'');
  return query.get('vestahome_timing')==='1'&&query.get('vestahome_move_benchmark')==='1'
    &&panel.client.hass?.user?.is_admin===true;
}
export class LibraryMoveBenchmark{
  constructor(panel){
    this.panel=panel;
    this.isolated=new URLSearchParams(globalThis.location?.search||'').get('vestahome_move_settlement')==='isolated';
    const node=tag=>document.createElement(tag);
    this.root=node('section');this.root.setAttribute('aria-label','Reviewed three-board move diagnostic');
    this.root.style.cssText='border:1px solid var(--divider-color);padding:8px;margin:8px 0';
    this.heading=node('strong');this.heading.textContent=`Move diagnostic: ${this.isolated?'isolated':'coalesced'} settlement`;
    this.review=node('ul');this.destination=node('select');this.destination.setAttribute('aria-label','Diagnostic move destination');
    this.review.style.cssText='margin:4px 0;padding-left:24px';
    this.run=node('button');this.run.textContent='Queue reviewed moves';this.run.onclick=()=>this.queue();
    this.remove=node('button');this.remove.textContent='Queue reviewed deletes';this.remove.onclick=()=>this.queue('delete');
    this.status=node('p');this.status.setAttribute('role','status');
    this.status.style.cssText='margin:4px 0';
    this.root.append(this.heading,this.review,this.destination,this.run,this.remove,this.status);
    panel.library.append(this.root);
  }
  context(){
    const p=this.panel,e=p.rotation;
    if(p.view!=='graphics')return null;
    if(e?.active){
      if(!e.rotationsNav?.open||e.showDeleted||!e.browser?.authorized())return null;
      return {kind:'rotation',scope:e.scope,epoch:e.epoch,category:e.navigation.selected,
        categories:e.navigation.categories,rows:[...e.browser.records.values()].filter(row=>e.browser.canQueue(row,'move'))};
    }
    return {kind:'board',scope:p.pageScope,epoch:p.epoch,category:p.pageScope?.category_id,
      categories:p.categoryPage?.entries||[],rows:(p.pageEntries||[]).filter(row=>row.is_original===false&&p.canQueueBoard(row.id,'move'))};
  }
  sync(){return measureLibraryWork('move-diagnostic',()=>this.syncControls());}
  syncControls(){
    const p=this.panel,active=p.carouselMutations?.active,c=this.context();
    this.root.hidden=!p.library.open||!c;
    if(!c)return;
    this.root.setAttribute('aria-label',`Reviewed three-${c.kind} move diagnostic`);
    this.heading.textContent=c.kind==='rotation'?'Rotation move diagnostic: production settlement':`Move diagnostic: ${this.isolated?'isolated':'coalesced'} settlement`;
    this.remove.hidden=c.kind==='rotation';
    if(active||p.working||p.client.unresolved){this.run.disabled=this.remove.disabled=true;this.destination.disabled=true;return;}
    const rows=c.rows.slice(0,3);
    const categories=c.categories.filter(row=>row.id!==c.category);
    const signature=JSON.stringify(categories.map(row=>[row.id,row.name]));
    if(signature!==this.categories){
      const previous=this.destination.value;this.destination.replaceChildren();
      for(const row of [{id:'',name:'Choose diagnostic destination'},...categories]){
        const option=document.createElement('option');option.value=row.id;option.textContent=row.name;this.destination.append(option);
      }
      this.destination.value=categories.some(row=>row.id===previous)?previous:'';this.categories=signature;
    }
    const previous=new Map(this.capture?.rows.map((row,index)=>[row.id,this.checks[index].checked]));this.checks=[];
    this.review.replaceChildren(...rows.map(row=>{const item=document.createElement('li'),label=document.createElement('label'),check=document.createElement('input');
      label.style.cssText='display:flex;align-items:center;gap:8px;margin:0';check.style.cssText='width:18px;min-width:18px;height:18px;margin:0';
      check.type='checkbox';check.checked=previous.get(row.id)??true;check.setAttribute('aria-label',`Review move: ${row.name}`);this.checks.push(check);
      const name=document.createElement('span');name.textContent=row.name;label.append(check,name);item.append(label);return item;}));
    this.capture={...c,rows,session:p.librarySession};
    this.destination.disabled=false;this.run.disabled=!rows.length||!c.category;
    this.remove.disabled=c.kind==='rotation'||!rows.length||!rows.every(row=>p.canQueueBoard(row.id,'delete'));
  }
  queue(action='move'){
    const p=this.panel,c=this.capture,id=this.destination.value,rows=c?.rows.filter((_,index)=>this.checks[index].checked)||[];
    const now=this.context();
    if(!['move','delete'].includes(action)||!moveBenchmarkEnabled(p)||(action==='move'?this.run:this.remove).disabled||p.working||p.carouselMutations?.active||p.client.unresolved
      ||!c||!now||c.kind!==now.kind||c.scope!==now.scope||c.epoch!==now.epoch||c.session!==p.librarySession||!rows.length||rows.length>3
      ||c.kind==='rotation'&&action!=='move'
      ||action==='move'&&!now.categories.some(row=>row.id===id&&id!==c.category)
      ||!rows.every(row=>now.rows.includes(row)&&(c.kind==='rotation'||p.canQueueBoard(row.id,action)))){
      this.status.textContent=action==='delete'?'Review the current page and deletion permissions before running.':'Review the current page and choose a destination before running.';return;
    }
    if(c.kind==='rotation')return this.queueRotations(rows,now.categories.find(row=>row.id===id));
    let accepted=0;
    for(const row of rows)if(action==='delete'?p.enqueueBoardMutation(row.id,'delete'):p.enqueueBoardMutation(row.id,'move',{kind:'move',id}))accepted++;
    const depth=(p.carouselMutations?.pending.length||0)+(p.carouselMutations?.active?1:0);
    this.status.textContent=`Accepted ${accepted} of ${rows.length} reviewed ${action==='delete'?'deletes':'moves'}; queue depth at admission: ${depth}.`;
    try{console.debug('VestaHome Library move diagnostic','action',action,'accepted',accepted,'depth',depth);}catch{/* Diagnostics cannot fail a write. */}
    this.sync();
  }
  async queueRotations(rows,category){
    const p=this.panel,e=p.rotation;
    const results=await Promise.all(rows.map(row=>e.categories.move({id:row.id,revision:row.revision,
      epoch:e.epoch,scope:e.scope,collection:e.navigation.collection},category)));
    const accepted=results.filter(value=>value===true).length;
    const depth=(p.carouselMutations?.pending.length||0)+(p.carouselMutations?.active?1:0);
    this.status.textContent=`Accepted ${accepted} of ${rows.length} reviewed rotation moves; queue depth at admission: ${depth}.`;
    try{console.debug('VestaHome Library move diagnostic','action','rotation_move','accepted',accepted,'depth',depth);}catch{/* Diagnostics cannot fail a write. */}
    this.sync();
  }
}
