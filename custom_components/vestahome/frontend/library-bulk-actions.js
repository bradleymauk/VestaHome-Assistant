import {libraryError,readLibraryBoardPage,walkLibraryBoardPages} from './library-client.js';
import {beginLibraryTiming} from './library-timing.js';
import {captureLibraryBoardViewport} from './library-layout.js';
import {libraryReadFailure} from './record-read-scope.js';

export const LIBRARY_BATCH_SIZE=64;
export const LIBRARY_SELECTION_LIMIT=5000;
const sameAuthority=(a,b)=>a.collection===b.collection&&a.policyRevision===b.policyRevision;
export const bulkScope=policy=>({collection:policy.collection,policyRevision:policy.policy_revision,generation:policy.generation});
export function bulkFailureText(progress){
  return `${progress.completed} of ${progress.total} selected records have verified committed outcomes. Remaining batches were stopped. ${progress.uncertain?'Check the original outcome before making another change.':'Refresh and review the remaining records before another change.'}`;
}

// A UI selection is not a transaction. Each bounded write retains its own
// preparation and original receipt. Recovery never resumes the remaining plan.
export class VerifiedLibraryBatches{
  constructor(client,{validate,write,settle,check,command,reviewed=false}){Object.assign(this,{client,validate,write,settle,check,command,reviewed});this.completed=0;}
  confirms(descriptor){return this.reviewed&&!this.stopped&&this.matchesBatch(descriptor);}
  matchesBatch(descriptor){
    const flight=this.inFlight,args=descriptor?.arguments;
    if(!flight||descriptor?.command!==this.command)return false;
    if(Array.isArray(args?.targets))return args.targets.length===flight.batch.length&&args.targets.every((row,index)=>row.identity===flight.batch[index].id&&row.revision===flight.batch[index].revision);
    return args?.generation===flight.base.generation&&Array.isArray(args.identities)&&args.identities.length===flight.batch.length&&args.identities.every((id,index)=>id===flight.batch[index].id);
  }
  async run(entries,scope){
    if(this.started||!entries.length||new Set(entries.map(row=>row.id)).size!==entries.length)throw libraryError('invalid_library_request');
    if(entries.length>LIBRARY_SELECTION_LIMIT)throw libraryError('bulk_selection_limit');
    this.started=true;this.entries=Object.freeze(entries.map(row=>Object.freeze({...row})));this.scope={...scope};
    try{
      for(let start=0;start<this.entries.length;start+=LIBRARY_BATCH_SIZE){
        this.check();if(this.client.unresolved)throw libraryError('library_action_pending');
        const remaining=this.entries.slice(start),finishValidation=beginLibraryTiming('bulk-validation');
        try{this.scope=await this.validate(this.scope,remaining,this.check,start===0)??this.scope;}finally{finishValidation();}this.check();
        const batch=remaining.slice(0,LIBRARY_BATCH_SIZE),base={...this.scope};
        this.inFlight={batch,base};
        let result;
        try{result=await this.write(batch,base);}
        catch(error){
          const pending=this.client.pending;
          if(pending&&this.matchesBatch(pending.descriptor)&&pending.policy?.generation===base.generation)this.inFlight.pending=pending;
          if(this.inFlight.pending?.phase==='committed'){this.accept(pending.outcome,batch,base);this.inFlight=null;}
          throw error;
        }
        this.accept(result,batch,base);this.inFlight=null;
        this.check();const finishSettlement=beginLibraryTiming('bulk-settlement');
        try{await this.settle(batch,result,base,this.check);}finally{finishSettlement();}this.check();
        this.scope={...base,generation:result.generation};
      }
      this.finished=true;
    }catch(error){this.stopped=true;error.bulkProgress=this.progress();throw error;}
  }
  accept(result,batch,base){
    if(result?.status!=='committed'||result.affected!==String(batch.length)||typeof result.generation!=='string'||!/^\d{1,19}$/.test(result.generation)||BigInt(result.generation)>9223372036854775807n||BigInt(result.generation)<=BigInt(base.generation))throw libraryError('invalid_library_response');
    this.completed+=batch.length;
  }
  progress(){return {completed:this.completed,total:this.entries.length,uncertain:Boolean(this.inFlight?.pending&&this.client.unresolved)};}
  async recover(result,check){
    const flight=this.inFlight;
    if(!this.stopped||!flight?.pending||this.client.pending!==flight.pending
      ||flight.pending.phase!=='committed'||flight.pending.outcome!==result)return false;
    this.accept(result,flight.batch,flight.base);this.inFlight=null;
    await this.settle(flight.batch,result,flight.base,check,true);check();return true;
  }
}

export async function readBulkBoardSelection(client,scope,filters,check,policy){
  const before=policy??bulkScope(await client.ownedPolicy(false,check,'validation-policy'));check();
  if(!sameAuthority(before,scope))throw libraryError('connected_unauthorized');
  if(before.generation!==scope.generation)throw libraryError('stale_generation');
  const entries=[],deadline=performance.now()+30000;let bytes=0;
  await walkLibraryBoardPages(async cursor=>{
    const page=await readLibraryBoardPage(client,{...filters,limit:64,cursor,include_details:true,include_permissions:true},check);
    if(page.generation!==scope.generation)throw libraryError('stale_generation');
    if(page.policy_revision!==undefined&&page.policy_revision!==scope.policyRevision||
      page.next_cursor?.collection_id!==undefined&&page.next_cursor.collection_id!==scope.collection)
      throw libraryError('connected_unauthorized');
    bytes+=new TextEncoder().encode(JSON.stringify(page)).length;
    if(bytes>16*1024*1024||performance.now()>deadline)throw libraryError('bulk_selection_limit');
    return page;
  },page=>{
    for(const row of page.entries){
      if(entries.length>=LIBRARY_SELECTION_LIMIT)throw libraryError('bulk_selection_limit');
      for(const action of ['delete','restore','purge'])if(typeof row['can_'+action]!=='boolean')throw libraryError('invalid_library_response');
      entries.push(row);
    }
  },{limit:64,rowError:'invalid_library_response',cursorError:'invalid_page_cursor'});
  const after=bulkScope(await client.ownedPolicy(false,check,'validation-policy'));check();
  if(!sameAuthority(after,scope))throw libraryError('connected_unauthorized');
  if(after.generation!==scope.generation)throw libraryError('stale_generation');
  return entries;
}

const pendingBoardSelections=new WeakMap();

// Category-wide selection is a read owned by the originating list and focus.
// It must not replace a newer selection or take admission away from navigation.
export async function selectLibraryBoardCategory(client,scope,filters,{
  list,surface,root=list.getRootNode?.(),current,stillVisible,publish,failed}){
  const focused=root?.activeElement;
  let retired=false;
  const focusLeft=()=>{retired=true;};
  const active=()=>!retired&&current()&&root?.activeElement===focused;
  if(pendingBoardSelections.get(list)?.())return false;
  pendingBoardSelections.set(list,active);
  list.addEventListener('focusout',focusLeft);
  const check=()=>{if(pendingBoardSelections.get(list)!==active||!active())throw libraryError('owned_cancelled');};
  try{
    const entries=await readBulkBoardSelection(client,scope,filters,check);
    check();
    const permitted=entries.filter(row=>filters.trashed?row.can_restore||row.can_purge:row.can_delete);
    const restoreViewport=captureLibraryBoardViewport(list,surface,root);
    await publish(entries,new Set(permitted.map(row=>row.id)),permitted[0]?.id??null);
    if(pendingBoardSelections.get(list)===active&&stillVisible())restoreViewport();
    return true;
  }catch(error){
    const failure=libraryReadFailure(error.code);
    if(pendingBoardSelections.get(list)===active&&active()&&failure!=='retired')failed(failure);
    return false;
  }finally{
    list.removeEventListener('focusout',focusLeft);
    if(pendingBoardSelections.get(list)===active)pendingBoardSelections.delete(list);
  }
}

export function verifyBulkBoardTargets(rows,expected,command){
  const live=new Map(rows.map(row=>[row.id,row]));
  for(const row of expected){const current=live.get(row.id);
    if(!current||current.revision!==row.revision||Boolean(current.is_original)!==Boolean(row.is_original)||row.category_id!==undefined&&current.category_id!==row.category_id)throw libraryError('stale_revision');
    if(command&&!current['can_'+command]){
      const error=libraryError('connected_unauthorized');
      // The active role may still display this item even when this action is denied.
      error.targetDenied=true;
      throw error;
    }
  }
}

// Only the current admitted UI projection qualifies. A fresh global generation
// proves unchanged remaining revisions after our verified target-only delta.
// Ordinary page refreshes lack permission flags and deliberately use full reads.
export async function verifiedBulkBoardProjection(api,scope,filters,expected,command,check,livePolicy){
  const page=api.pageEntries,context=api.pageScope;
  if(!context?.authority||!Array.isArray(page)||expected.some(row=>row.is_original===true)
    ||context.authority.collection!==scope.collection||context.authority.policy_revision!==scope.policyRevision||context.generation!==scope.generation
    ||context.category_id!==filters.category_id||context.trashed!==filters.trashed
    ||Boolean(context.recent)!==Boolean(filters.recent)||Boolean(context.users_only)!==Boolean(filters.users_only))return null;
  const rows=new Map(page.map(row=>[row.id,row]));
  if(rows.size!==page.length||expected.some(row=>!rows.has(row.id)||rows.get(row.id).is_original!==false||['delete','restore','purge'].some(action=>typeof rows.get(row.id)['can_'+action]!=='boolean')))return null;
  const policy=livePolicy??bulkScope(await api.client.ownedPolicy(false,check,'validation-policy'));check();
  if(!sameAuthority(policy,scope))throw libraryError('connected_unauthorized');
  if(policy.generation!==scope.generation)throw libraryError('stale_generation');
  if(api.pageEntries!==page||api.pageScope!==context)throw libraryError('owned_cancelled');
  verifyBulkBoardTargets(page,expected,command);
  return page;
}
