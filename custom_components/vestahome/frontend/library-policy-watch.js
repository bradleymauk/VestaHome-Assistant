import {watchRefresh} from './refresh-subscription.js';
import {libraryError,openLibraryPresentation,retainedCapturedTime} from './library-client.js';
import {captureBoardPage,verifiedSavedBoardEdit,projectSavedBoardMetadataWindow,libraryMoveFloor,onlyLibraryMovesSince,projectBoardPeerWindow,rebaseBoardCursors} from './library-move-projection.js';

import {activeLibraryClient,captureBrowserAuthority} from './record-read-scope.js';

// A peer change only proves what the Library contains now. It cannot replace
// the receipt for this particular edit, even at the same row revision.
export async function readSavedBoardEdit(surface,scope,rows,{command,args},result,check){
  const {client,categoryPage:categories}=surface;
  const prior=rows.find(row=>row.id===args.identity);
  if(!result.delta||!scope?.authority||scope!==surface.pageScope||surface.view!=='saved'
    ||!prior||prior.revision!==args.revision)return null;
  const {collection,policy_revision:policyRevision}=scope.authority;
  const advance=captureBoardPage(surface,{collection,policyRevision,generation:scope.generation},
    {records:true,complete:command!=='rename'});
  if(!advance)return null;
  const policy=await openLibraryPresentation(client,check,scope.authority);check();
  const entry=verifiedSavedBoardEdit(result,scope.generation,policy,prior,
    {name:args.name??prior.name,category:args.category_id??prior.category_id},client.product??'Flagship');
  if(!entry||command!=='edit'&&entry.captured_utc!==prior.captured_utc
    ||command!=='rename'&&!retainedCapturedTime(entry.captured_utc))return null;
  const projection=command==='rename'
    ?{rows:rows.map(row=>row===prior?{...row,name:entry.name,revision:entry.revision}:row),
      categories:{...categories,generation:result.generation}}
    :projectSavedBoardMetadataWindow(rows,categories,scope.category_id,surface.savedId,prior,entry,result.generation);
  return ()=>{check();return projection&&advance(result.generation)?projection:null;};
}

// Keep the visible query and its counts on a single generation. A rejected
// interval or cursor owns exactly one scoped refill, never an aggregate read.
export async function reconcileBoardWindow({client,scope,policy,check,categories,cursors,cursorScope,
  usersOnly,category,savedId,trashed,rows,advance,adopt,refill,canProject=true}){
  check();
  if(!scope?.authority||!policy)return refill();
  const {generation,authority}=scope;
  if(authority.collection!==policy.collection||authority.policy_revision!==policy.policy_revision)
    throw libraryError('connected_unauthorized');
  if(client.unresolved||categories?.generation!==generation||categories.next_cursor)return refill();
  if(onlyLibraryMovesSince(policy,libraryMoveFloor(client.product,'rotations'),generation))
    return advance()?true:refill(policy);
  if(!canProject||!client.readPeerChanges||scope.category_id!==category||Boolean(scope.trashed)!==trashed)return refill();
  const base={collection:authority.collection,generation};
  const rebased=rebaseBoardCursors(cursors,base,policy.generation,cursorScope);
  if(!rebased)return refill();
  const delta=await client.readPeerChanges(policy,'boards',generation,check,usersOnly===undefined?{}:{usersOnly});
  check();
  const changes=delta?.renames??delta?.edits??delta?.rows;
  if(!changes)return refill();
  const previous=rows(changes);
  if(!previous)return refill();
  const next=projectBoardPeerWindow(previous,categories,policy.generation,delta,{
    category,savedId,trashed,hasContinuation:cursors.some(Boolean),
  });
  return next?adopt({previous,next,rebased,delta}):refill();
}

// An edit or drag can defer replacing rows, never checking whether they are
// still visible. Both presentations bind their observation to the same owner.
export function watchLibraryWindow(panel,{records=null,workspace=panel.workspace,scope='library',invalidated}={}){
  const client=activeLibraryClient(panel),connection=client.generation,product=client.product;
  const authority=captureBrowserAuthority(client.hass);
  const session=panel.librarySession;
  const current=review=>review.session===panel.librarySession&&review.client===activeLibraryClient(panel)
    &&review.product===review.client.product&&review.connection===review.client.generation&&review.authority(review.client.hass)
    &&(records?Boolean(records.draft):panel.library.open&&review.epoch===panel.epoch&&review.scope===panel.pageScope);
  const blocked=()=>panel.working||activeLibraryClient(panel).busy||records?.loading||records?.changing
    ||Boolean(panel.hoverTask||panel.carouselMutations?.active);
  const contentBlocked=()=>blocked()||Boolean(panel.drag||records?.drag||records?.rename||panel.inlineSaved||panel.inlineCategory)
    ||Boolean(activeLibraryClient(panel).unresolved&&panel.bulkSequence?.inFlight?.pending&&panel.bulkSequence.inFlight.pending===activeLibraryClient(panel).pending)
    ||[panel.save,panel.overwrite,panel.edit,panel.purge,panel.categoryCreate,panel.categoryEdit,panel.categoryDelete,panel.contextMenu].some(dialog=>dialog?.open);
  const context=records?{
    window:()=>records.showingRotations?.()?panel.recordRotations?.scope:records.boardListScope,
    session,connection,product,records,client,authority,
  }:{epoch:panel.epoch,session,connection,product,client,authority,scope:panel.pageScope,
    observedGeneration:()=>panel.rotation?.boardPickerRefreshPending&&panel.rotation.rotationsNav.open
      ?panel.rotation.browser.verified?.generation:undefined};
  const watcher=(records?records.watcher:panel.policyWatch)??new LibraryPolicyWatch({
    read:()=>activeLibraryClient(panel).ownedPolicy(),workspace,scope,blocked,contentBlocked,current,
    invalidated:()=>{if(watcher.context&&current(watcher.context))invalidated?.();},
    validateDeferred:(review,policy)=>panel.validateDeferredVisibility(review,policy),
    changed:async(review,policy)=>records?Boolean(await records.refreshObserved(policy)):panel.refreshOwnedLibrary(review,null,policy),
    revoked:diagnostic=>panel.invalidateOwnedLibrary(
      ['library_not_ready','library_unavailable','library_store_missing'].includes(diagnostic?.reason)
        ? 'Library is unavailable. Retry when Home Assistant is ready.' : undefined,diagnostic),
  });
  watcher.start(context);
  return watcher;
}

// Owns subscription reads and one bounded contention retry. The catalog
// replaces its scope on navigation. Continuous lists keep a subscription
// and capture the currently visible window at the start of each read.
export class LibraryPolicyWatch {
  constructor({read,current,blocked,revoked,changed,workspace,scope,invalidated,subscribe,contentBlocked=blocked,validateDeferred=async()=>{}}) {
    this.read=read;this.current=current;this.blocked=blocked;this.revoked=revoked;this.changed=changed;
    this.ticket=0;this.timer=null;this.pending=false;this.context=null;this.busyFailures=0;
    this.subscribe=subscribe??(options=>workspace?.capabilities?.observation_version===1
      ?watchRefresh(workspace,{scope,invalidated,retryDelay:250,...options}):null);
    this.contentBlocked=contentBlocked;
    this.validateDeferred=validateDeferred;
  }
  start(context) {
    const old=this.context;
    if(old&&this.current(old)&&old.epoch===context.epoch&&old.session===context.session&&old.scope===context.scope){this.subscription?.resume();return;}
    this.cancel();this.context=context;const ticket=this.ticket;
    this.subscription=this.subscribe?.({read:()=>this.poll(ticket,context),blocked:()=>!this.valid(ticket,context)||this.blocked(),closed:reason=>{if(this.valid(ticket,context)){this.cancel();this.revoked({phase:'subscription',reason});}}});
  }
  cancel() {
    this.ticket++;if(this.timer!==null)clearTimeout(this.timer);
    this.subscription?.stop();this.subscription=null;this.deferred=null;
    this.timer=null;this.context=null;this.pending=false;this.busyFailures=0;
  }
  async drain(){try{if(this.context?.window)await this.subscription?.drain?.();await this.reading;await this.validation;}catch{/* The policy owner handles revocation; no write is retried. */}}
  valid(ticket,context) {return ticket===this.ticket&&this.context===context&&this.current(context);}
  poke(){
    if(this.pending)return;
    let deferred=this.deferred;
    if(deferred?.context.window&&deferred.scope!==deferred.context.window())deferred=this.deferred=null;
    if(deferred&&this.valid(deferred.ticket,deferred.context)&&!this.contentBlocked()){
      this.deferred=null;
      const moving=deferred.context.window;
      if(!moving)this.cancel();
      const refreshTicket=this.ticket;
      const operation=Promise.resolve(this.changed(deferred.context,deferred.policy)).catch(error=>{
        if(this.ticket===refreshTicket&&(!moving||this.valid(refreshTicket,deferred.context)&&moving()===deferred.scope))
          this.revoked({phase:'deferred-refresh',reason:error?.code});
      });
      if(moving){
        this.pending=true;
        this.reading=operation.finally(()=>{
          if(this.valid(refreshTicket,deferred.context)){this.pending=false;this.subscription?.poke();}
        });
      }
      return;
    }
    if(deferred&&!deferred.validated&&this.valid(deferred.ticket,deferred.context)&&!this.blocked()){this.poll(deferred.ticket,deferred.context);return;}
    this.subscription?.poke();
  }
  retry(ticket,context) {
    if(!this.valid(ticket,context)||this.pending||!this.subscription)return;
    this.timer=setTimeout(()=>{this.timer=null;this.subscription?.retry();},1000);
  }
  async poll(ticket,context) {
    if(!this.valid(ticket,context)||this.pending)return;
    if(this.timer!==null){clearTimeout(this.timer);this.timer=null;}
    if(this.blocked())return false;
    this.pending=true;
    let reading;
    const scope=context.window?context.window():context.scope;
    try {
      if(!scope)return await this.changed(context);
      reading=this.read();this.reading=reading;
      const policy=await reading;
      if(!this.valid(ticket,context))return;
      if(context.window&&scope!==context.window())return false;
      this.busyFailures=0;
      const authority=scope.authority??(scope.collection?{collection:scope.collection,policy_revision:scope.revision??scope.policyRevision}:null);
      if(authority&&(policy.collection!==authority.collection||policy.policy_revision!==authority.policy_revision)){this.cancel();this.revoked({phase:'policy',reason:'authority_changed'});return;}
      const observed=context.observedGeneration?.()??scope.generation;
      if(policy.generation!==observed){
        if(authority&&this.changed){
          if(this.contentBlocked()&&(!context.window||!this.blocked())){
            const deferred=this.deferred={ticket,context,policy,scope,validated:false};
            if(!this.blocked()){
              const validation=this.validation=this.validateDeferred(context.window?{...context,scope}:context,policy);
              try{await validation;if(this.valid(ticket,context))deferred.validated=true;}
              finally{if(this.validation===validation)this.validation=null;}
            }
            if(this.valid(ticket,context)){
              this.pending=false;
              if(!this.contentBlocked())this.poke();
            }
            return;
          }
          if(this.blocked()){this.pending=false;return false;}
          if(!context.window)this.cancel();
          return await this.changed(context,policy);
        }else{this.cancel();this.revoked({phase:'policy',reason:'missing_authority'});}
        return;
      }
      this.pending=false;
    } catch(error) {
      if(!this.valid(ticket,context))return;
      if(context.window&&scope!==context.window())return false;
      if(['stale_page','stale_generation'].includes(error?.code)){
        // A moving generation cannot authorize the retained draft. Retry
        // the visibility read or finish the ordinary refresh when it unlocks.
        this.pending=false;this.retry(ticket,context);return false;
      }
      // A single exhausted contention window is not evidence of revocation.
      // Keep the verified view for one scheduled probe; repeated failures still
      // fail closed and fresh server authority remains mandatory for writes.
      if(error?.code==='library_busy'&&++this.busyFailures<2){this.pending=false;this.retry(ticket,context);return;}
      this.cancel();this.revoked({phase:'policy',reason:error?.code});
    }finally{
      if(this.reading===reading)this.reading=null;
      if(context.window&&this.valid(ticket,context))this.pending=false;
    }
  }
}
