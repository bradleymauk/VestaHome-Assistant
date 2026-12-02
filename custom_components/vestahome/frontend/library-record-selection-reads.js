import {libraryError} from './library-client.js';
import {revealLibraryRecord} from './library-layout.js';

// Read-only presentation intent. Mutation owners still capture and authorize
// their own selection, revisions, prepared token and receipt independently.
export class LibraryRecordSelectionReads{
  constructor(panel,{range,detail,trashed}){this.panel=panel;this.range=range;this.detail=detail;this.trashed=trashed;this.serial=0;}
  // A busy read carrier is not a disabled selection surface. LibraryClient
  // serializes these guarded reads; foreground owners still retire the intent.
  eligible(){const p=this.panel;return !p.working&&!p.client.unresolved&&!p.carouselMutations?.active&&p.workspace.isConnected&&p.library.open&&['saved','deleted'].includes(p.view)&&p.pageScope;}
  retire(){this.serial++;this.latest=null;delete this.panel.library.dataset.recordSelectionPending;}
  select(entry,event={}){
    if(!this.eligible()||!this.panel.pageEntries.includes(entry))return Promise.resolve();
    const p=this.panel,saved=p.view==='saved',key=saved?'savedSelection':'deletedSelection',anchor=saved?'savedAnchor':'deletedAnchor';
    const selected=this.range(p.pageEntries,p[key]||[],entry.id,{toggle:event.ctrlKey||event.metaKey,range:event.shiftKey,anchor:event.selectionAnchor??p[anchor]});
    if(selected.identities.length>1){const allowed=new Set(p.pageEntries.filter(row=>saved?row.can_delete!==false:!Object.hasOwn(row,'can_restore')&&!Object.hasOwn(row,'can_purge')||row.can_restore||row.can_purge).map(row=>row.id));selected.identities=selected.identities.filter(id=>allowed.has(id));}
    const read={serial:++this.serial,scope:p.pageScope,epoch:p.epoch,session:p.librarySession,view:p.view,entry,selected};
    this.latest=read;p[key]=new Set(selected.identities);p[anchor]=selected.anchor;p.selected=null;p.cancelLibraryHover?.();p.closeLibraryContext?.(false);p.closeInlineSaved?.(false);
    p.library.dataset.recordSelectionPending='true';
    for(const row of p.library.querySelectorAll('[data-item]')){const pressed=String(p[key].has(row.dataset.item));if(row.getAttribute('aria-pressed')!==pressed)row.setAttribute('aria-pressed',pressed);}
    const list=p.library.querySelector('[data-items]');
    const choice=[...p.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===entry.id);
    if(choice&&list.contains(choice)){
      choice.focus({preventScroll:true});
      revealLibraryRecord(list,choice);
    }
    p.buttons();return this.sync();
  }
  current(read){const p=this.panel;return read.serial===this.serial&&read.scope===p.pageScope&&read.epoch===p.epoch&&read.session===p.librarySession&&read.view===p.view&&this.eligible();}
  sync(){
    if(this.task||!this.latest||!this.eligible())return this.task??Promise.resolve();
    const task=Promise.resolve().then(()=>this.drain());this.task=task;
    return task.finally(()=>{if(this.task===task)this.task=null;if(this.latest&&this.eligible())return this.sync();});
  }
  async drain(){
    while(this.latest&&this.eligible()){
      const read=this.latest;this.latest=null;
      const check=()=>{if(!this.current(read))throw libraryError('owned_cancelled');};
      const p=this.panel;
      try{
        check();let point=null;
        if(read.selected.identities.length===1){
          const entry=p.pageEntries.find(row=>row.id===read.selected.identities[0]);if(!entry)throw libraryError('stale_revision');
          point=await this.detail(p.client,entry,check);check();
          if(point.id!==entry.id||point.revision!==entry.revision||this.trashed(point)!==(read.view==='deleted')||Boolean(point.is_original)!==Boolean(entry.is_original)||(read.view==='saved'&&point.is_original===true))throw libraryError('stale_revision');
        }
        const proof=read.scope.authority?await p.client.ownedPolicy(false,check):await p.client.page('page_items',{category_id:read.scope.category_id,trashed:read.view==='deleted',...(read.view==='saved'&&p.client.catalog?{users_only:true}:{}),limit:1},check);check();
        if(read.scope.authority&&(proof.collection!==read.scope.authority.collection||proof.policy_revision!==read.scope.authority.policy_revision))throw libraryError('connected_unauthorized');
        if(proof.generation!==read.scope.generation)throw libraryError('stale_generation');
        p.selected=point;delete p.library.dataset.recordSelectionPending;p.buttons();
      }catch(error){
        if(!this.current(read)||error.code==='owned_cancelled')continue;
        delete p.library.dataset.recordSelectionPending;
        if(error.code==='connected_unauthorized')p.invalidateOwnedLibrary?.();
        await p.run(p.library,async valid=>{
          if(['stale_generation','stale_revision'].includes(error.code)){await p.items(null,valid);return;}
          throw error;
        },{readOnly:true});
      }
    }
  }
}
