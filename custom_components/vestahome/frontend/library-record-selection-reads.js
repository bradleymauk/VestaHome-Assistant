import {libraryError,matchesLibraryBoardRecord,openLibraryPresentation,readVerifiedLibraryBoard} from './library-client.js';
import {revealLibraryRecord} from './library-layout.js';
import {recordSelection} from './record-navigation.js';
import {captureBoardView,publishLibraryBoardFrame,recordReadCurrent,retainRecordSelection} from './record-read-scope.js';
import {onlyLibraryMovesSince} from './library-move-projection.js';
import {beginWorkflowTiming} from './workflow-timing.js';

export function boardPreviewNeedsMetadata(code){
  return code==='stale_generation'||code==='stale_revision'||code==='item_gone'||code==='item_missing';
}

function previewPolicyAllowsProgress(policy,generation,{freshPoint=false}={}){
  if(policy.generation===generation)return true;
  const kinds=freshPoint?['rotations','note_rotations','boards','notes']:['rotations','note_rotations'];
  return kinds.some(kind=>onlyLibraryMovesSince(policy,kind,generation));
}

export async function readLibraryBoardPresentationPreview(client,entry,check,{
  authority,generation,cached,scope,readPoint}){
  if(matchesLibraryBoardRecord(entry,cached,scope)){
    const policy=await openLibraryPresentation(client,check,authority);
    if(previewPolicyAllowsProgress(policy,generation))return cached;
  }
  const point=await readPoint();
  check();
  if(!matchesLibraryBoardRecord(entry,point,scope))throw libraryError('stale_revision');
  const proof=await openLibraryPresentation(client,check,authority);
  if(!previewPolicyAllowsProgress(proof,generation,{freshPoint:true}))throw libraryError('stale_generation');
  return point;
}

export function planLibraryBoardSelection(entries,current,identity,view,anchor,event={}){
  const selected=recordSelection(entries,current,identity,view==='boards'?{}:{
    toggle:event?.ctrlKey||event?.metaKey,range:event?.shiftKey,anchor:event?.selectionAnchor??anchor,
  });
  if(!selected||selected.identities.length<2)return selected;
  const canInclude=row=>view==='saved'?row.can_delete!==false
    :!Object.hasOwn(row,'can_restore')&&!Object.hasOwn(row,'can_purge')||row.can_restore||row.can_purge;
  const allowed=new Set(entries.filter(canInclude).map(row=>row.id));
  return {...selected,identities:selected.identities.filter(id=>allowed.has(id))};
}

export function retainLibraryBoardSelection(entries,selected,anchor,sameScope){
  return {
    selected:retainRecordSelection(entries,selected,sameScope),
    anchor:sameScope&&entries.some(row=>row.id===anchor)?anchor:null,
  };
}

// One selected-frame read can drain while subsequent selection events replace
// the waiting intent. Scope and record proof come from the surface.
export class SelectedBoardPreviewReads{
  constructor(eligible=()=>true){this.eligible=eligible;}
  retire(){
    this.previewTiming?.('superseded');this.previewTiming=null;
    this.pending=null;this.latest=null;
  }
  select(read){
    this.previewTiming?.('superseded');
    this.previewTiming=read.previewProduct?beginWorkflowTiming('preview',read.previewProduct,'boards'):null;
    this.pending=this.latest=read;
    return this.sync();
  }
  sync(){
    if(this.task||!this.pending||!this.eligible())return this.task??Promise.resolve();
    const task=Promise.resolve().then(()=>this.drain());
    this.task=task;
    return task.finally(()=>{
      if(this.task===task)this.task=null;
      if(this.pending&&this.eligible())return this.sync();
    });
  }
  async drain(){
    while(this.pending&&this.eligible()){
      const selection=this.pending,finish=this.previewTiming;
      this.pending=null;
      const current=()=>this.latest===selection&&selection.current();
      const check=()=>{if(!current())throw libraryError('owned_cancelled');};
      try{
        await publishLibraryBoardFrame(current,()=>selection.read(check,current),frame=>{
          selection.publish(frame);finish?.('ready');
        },error=>{
          finish?.(error.code==='owned_cancelled'?'cancelled':'failed');
          if(error.code!=='owned_cancelled')return selection.failed(error);
        });
      }finally{
        finish?.('superseded');
        if(this.latest===selection){this.latest=null;this.previewTiming=null;}
      }
    }
  }
}

// Switching product retires the old presentation without waiting for its transport.
export class LibraryBoardPreviewOwner{
  forSurface(eligible){
    const token={},reads=new SelectedBoardPreviewReads(eligible);
    return {
      select:read=>{
        if(this.token!==token)this.retireActive?.();
        this.token=token;
        this.retireActive=()=>reads.retire();
        return reads.select(read);
      },
      retire:()=>{
        reads.retire();
        if(this.token===token){this.token=null;this.retireActive=null;}
      },
      sync:()=>this.token===token?reads.sync():Promise.resolve(),
    };
  }
}

// Record-list selection and closing proof for the Flagship catalog.
export class LibraryRecordSelectionReads{
  constructor(panel,{detail,trashed,previewOwner=new LibraryBoardPreviewOwner()}){
    this.panel=panel;this.detail=detail;this.trashed=trashed;
    this.previews=previewOwner.forSurface(()=>this.eligible());
  }
  // A busy read carrier is not a disabled selection surface. LibraryClient
  // serializes these guarded reads; foreground owners still retire the intent.
  eligible(){
    const p=this.panel;
    return !p.client.unresolved&&(!p.working&&!p.carouselMutations?.active||p.canNavigateRecordsDuringSavedMove)
      &&p.workspace.isConnected&&p.library.open&&['saved','deleted'].includes(p.view)&&p.pageScope;
  }
  retire(){this.previews.retire();delete this.panel.library.dataset.recordSelectionPending;}
  select(entry,event={}){
    if(!this.eligible()||!this.panel.pageEntries.includes(entry))return Promise.resolve();
    return this.applySelection(entry,event,this.panel.pageEntries,true);
  }
  selectDuringMove(entry,event={}){
    const p=this.panel;
    if(!p.canNavigateRecordsDuringSavedMove||!p.pageScope?.authority)return false;
    const entries=p.visibleBoardMoveEntries().filter(row=>p.view==='saved'||row.can_restore||row.can_purge);
    if(!entries.includes(entry))return false;
    this.applySelection(entry,event,entries);
    return true;
  }
  applySelection(entry,event,entries){
    const p=this.panel,saved=p.view==='saved',key=saved?'savedSelection':'deletedSelection',anchor=saved?'savedAnchor':'deletedAnchor';
    const selected=planLibraryBoardSelection(entries,p[key]||[],entry.id,p.view,p[anchor],event);
    const read={scope:p.pageScope,view:p.view,selected};
    const remaining=selected.identities.length===1&&entries.find(row=>row.id===selected.identities[0]);
    const move=p.canNavigateRecordsDuringSavedMove?p.savedMoveBrowsing:null;
    const viewing=captureBoardView(p);
    const current=recordReadCurrent(p,p.library,()=>{
      if(!viewing()||!this.eligible())return false;
      if(read.scope===p.pageScope)return true;
      const next=p.pageScope;
      return Boolean(move&&p.savedMoveBrowsing===move&&remaining&&next.authority
        &&next.category_id===read.scope.category_id
        &&next.authority.collection===read.scope.authority.collection
        &&next.authority.policy_revision===read.scope.authority.policy_revision
        &&p.visibleBoardMoveEntries().some(row=>matchesLibraryBoardRecord(remaining,row)));
    });
    const retain=Boolean(read.scope.authority)&&selected.identities.length===1&&selected.identities[0]===entry.id
      &&matchesLibraryBoardRecord(entry,p.selected,{trashed:!saved});
    p[key]=new Set(selected.identities);p[anchor]=selected.anchor;
    if(!retain)p.selected=null;
    p.cancelLibraryHover?.();p.closeLibraryContext?.(false);p.closeInlineSaved?.(false);
    p.library.dataset.recordSelectionPending='true';
    for(const row of p.library.querySelectorAll('[data-item]')){const pressed=String(p[key].has(row.dataset.item));if(row.getAttribute('aria-pressed')!==pressed)row.setAttribute('aria-pressed',pressed);}
    const list=p.library.querySelector('[data-items]');
    const choice=[...p.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===entry.id);
    if(choice&&list?.contains(choice)){
      choice.focus({preventScroll:true});
      revealLibraryRecord(list,choice);
    }
    p.buttons();
    return this.queuePreview(read,current);
  }
  queuePreview(read,current,recover=true){
    const p=this.panel;
    return this.previews.select({
      previewProduct:read.scope.authority&&read.selected.identities.length===1
        &&!p.boardListRows?.get(read.selected.identities[0])?.item?.message?'Flagship':null,
      current,
      read:check=>this.readSelected(read,check),
      publish:({point,binding})=>{
        if(binding&&point&&p.boardListRows?.get(point.id)===binding)binding.item=point;
        p.selected=point;delete p.library.dataset.recordSelectionPending;p.buttons();
      },
      failed:error=>this.failed(error,read,recover),
    });
  }
  sync(){return this.previews.sync();}
  async readSelected(read,check){
    const p=this.panel;
    const {authority,generation}=read.scope;
    check();let point=null,binding=null;
    if(read.selected.identities.length===1){
      const entry=p.pageEntries.find(row=>row.id===read.selected.identities[0]);
      if(!entry)throw libraryError('stale_revision');
      binding=read.scope.authority?p.boardListRows?.get(entry.id):null;
      const readPoint=async()=>{
        const item=await readVerifiedLibraryBoard(p.client,entry,check,{preview:true},this.detail);
        if(this.trashed(item)!==(read.view==='deleted')||(read.view==='saved'&&item.is_original===true))throw libraryError('stale_revision');
        return item;
      };
      if(authority){
        point=await readLibraryBoardPresentationPreview(p.client,entry,check,{
          authority,generation,cached:read.view==='saved'&&binding?.item?.is_original===true?null:binding?.item,
          scope:{trashed:read.view==='deleted'},readPoint,
        });
        return {point,binding};
      }
      point=await readPoint();
    }
    const proof=authority
      ?await openLibraryPresentation(p.client,check,authority)
      :await p.client.page('page_items',{category_id:read.scope.category_id,trashed:read.view==='deleted',
        ...(read.view==='saved'&&p.client.catalog?{users_only:true}:{}),limit:1},check);
    check();
    if(authority?!previewPolicyAllowsProgress(proof,generation,{freshPoint:Boolean(point)}):proof.generation!==generation)
      throw libraryError('stale_generation');
    return {point,binding};
  }
  async failed(error,read,recover){
    const p=this.panel;
    delete p.library.dataset.recordSelectionPending;
    if(error.code==='connected_unauthorized')p.invalidateOwnedLibrary?.();
    if(p.canNavigateRecordsDuringSavedMove&&boardPreviewNeedsMetadata(error.code))return;
    if(recover&&boardPreviewNeedsMetadata(error.code)){
      if(read.scope.authority){
        const identity=read.selected.identities[0],saved=read.view==='saved';
        const selection=()=>saved?p.savedSelection:p.deletedSelection;
        const viewing=captureBoardView(p);
        const current=recordReadCurrent(p,p.library,()=>viewing()&&p.view===read.view
          &&p.pageScope?.category_id===read.scope.category_id&&selection()?.size===1&&selection().has(identity));
        await p.refreshOwnedLibrary({epoch:p.epoch,session:p.librarySession,scope:read.scope});
        const scope=p.pageScope;
        if(!current()||scope===read.scope||!p.pageEntries.some(row=>row.id===identity))return;
        const fresh={...read,scope};
        p.library.dataset.recordSelectionPending='true';
        // The failed read must drain before the replacement starts in this same queue.
        void this.queuePreview(fresh,()=>current()&&p.pageScope===scope&&this.eligible(),false);
        return;
      }
      return p.run(p.library,valid=>p.items(null,valid),{readOnly:true});
    }
    return p.run(p.library,()=>{throw error;},{readOnly:true});
  }
}
