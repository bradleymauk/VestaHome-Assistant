import {hasBoardLifecyclePermissions,libraryError,readLibraryBoardPage,walkLibraryBoardPages} from './library-client.js';
import {beginLibraryTiming} from './library-timing.js';
import {captureLibraryBoardViewport} from './library-layout.js';
import {libraryReadFailure} from './record-read-scope.js';

export const LIBRARY_BATCH_SIZE=64;
export const LIBRARY_SELECTION_LIMIT=5000;
export function selectionBudget(){
  const deadline=performance.now()+30000;
  let bytes=0;
  return page=>{
    bytes+=new TextEncoder().encode(JSON.stringify(page)).length;
    if(bytes>16*1024*1024||performance.now()>deadline)throw libraryError('bulk_selection_limit');
  };
}
const sameAuthority=(a,b)=>a.collection===b.collection&&a.policyRevision===b.policyRevision;
export const bulkScope=policy=>({collection:policy.collection,policyRevision:policy.policy_revision,generation:policy.generation});
export function boardBatchArguments(rows,generation){
  if(rows.some(row=>typeof row.revision!=='string'||!/^[1-9][0-9]{0,18}$/.test(row.revision)))throw libraryError('stale_revision');
  return {identities:rows.map(row=>row.id),generation,revisions:rows.map(row=>row.revision)};
}
export const isBoardRemovalBatch=command=>['delete_selected','restore_selected','purge_selected'].includes(command);

// Verify every selected ID before filtering out protected originals.
export function selectedBoardRows(entries,selection,command){
  const rows=entries.filter(row=>selection?.has(row.id));
  if(!rows.length||rows.length!==selection.size||rows.length>LIBRARY_SELECTION_LIMIT
    ||new Set(rows.map(row=>row.id)).size!==rows.length)return null;
  if(command==='delete_selected'&&rows.some(row=>row.is_original===true))return null;
  const eligible=command==='purge_selected'?rows.filter(row=>row.is_original!==true):rows;
  return eligible.length?eligible:null;
}

export function boardLifecycleBatches(client,{command,check,filters,projection,refreshScope,write,settle,reviewed=false}){
  if(!isBoardRemovalBatch(command))throw libraryError('invalid_library_request');
  const action=command.split('_')[0];
  return new VerifiedLibraryBatches(client,{
    command,check,reviewed,settle,
    validate:async(current,remaining,valid,first)=>{
      // Only the first chunk can rebase an exact Deleted review. Subsequent
      // chunks must follow the preceding receipt's generation.
      const policy=first?await refreshScope?.(current,valid):undefined;
      const admitted=policy??current,visible=projection();
      await verifyBoardSelection(client,visible,admitted,filters,remaining,action,valid,policy);
      return admitted;
    },
    write:(batch,base)=>write(command,boardBatchArguments(batch,base.generation),{
      expectedGeneration:base.generation,expectedCollection:base.collection,
      expectedPolicyRevision:base.policyRevision,checkCurrent:check,
      requestDelta:command==='purge_selected'||batch.every(row=>!row.is_original),
    }),
  });
}

const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value);

// A rail can carry both lifecycle counts or just the active Saved projection.
// The bundled catalog also carries Saved totals outside the user categories.
export function projectBoardRemovalCounts(categories,byCategory,generation,command,savedId){
  if(!categories?.counts||categories.next_cursor||!Array.isArray(categories.entries))return null;
  const deleting=command==='delete_selected'||command==='delete',purging=command==='purge_selected'||command==='purge';
  const changes={active:purging?0:deleting?-1:1,deleted:deleting?1:-1};
  const counts={...categories.counts},entries=categories.entries.map(row=>({...row}));
  const total=[...byCategory.values()].reduce((sum,n)=>sum+n,0);
  if([...byCategory.keys()].some(id=>id!==savedId&&!entries.some(row=>row.id===id)))return null;
  function adjust(row,key,amount){
    if(!counter(row[key])||BigInt(row[key])+BigInt(amount)<0n)return false;
    row[key]=String(BigInt(row[key])+BigInt(amount));
    return true;
  }
  for(const [key,sign] of Object.entries(changes)){
    if(!sign||key==='deleted'&&deleting&&savedId&&!Object.hasOwn(counts,key))continue;
    if(!adjust(counts,key,total*sign)||savedId&&!adjust(counts,'saved_'+key,(byCategory.get(savedId)??0)*sign))return null;
    for(const row of entries)if(!adjust(row,key+'_count',(byCategory.get(row.id)??0)*sign))return null;
  }
  return {...categories,entries,counts,generation};
}

// Sparse display rows may omit permissions. Only post-commit projection can
// use them: dispatch still requires verifyBoardSelection and a live allow.
const permitsProjection=(row,permission)=>!Object.hasOwn(row,permission)||row[permission]===true;

// Single and batch receipts have different wire shapes. Single lifecycle writes
// always prove exactly one reviewed row, even when Purge returns no reference.
function projectSingleBoardRemoval({command,args,result,page,categories,rows,product,savedId}){
  const prior=rows.find(row=>row.id===args?.identity&&row.revision===args?.revision);
  const delta=result?.delta,deleting=command==='delete',purging=command==='purge';
  if(!prior||prior.is_original!==false||!permitsProjection(prior,'can_'+command)||!counter(prior.revision)
    ||!delta||delta.format!==1||delta.collection!==page.collection||delta.policy_revision!==page.revision
    ||delta.base_generation!==page.generation||delta.generation!==result.generation||delta.category_order!==null
    ||!counter(result.generation)||!counter(page.generation)||BigInt(result.generation)!==BigInt(page.generation)+1n
    ||categories?.generation!==page.generation||result.affected!==null
    ||!Array.isArray(delta.entries)||delta.entries.length!==(purging?0:1)||result.references?.length!==delta.entries.length
    ||Object.keys(delta).some(key=>!['format','collection','base_generation','generation','policy_revision','entries','category_order',...(deleting?['rotations']:[])].includes(key)))return null;
  if(!purging){
    const [row]=delta.entries,[reference]=result.references;
    if(row?.id!==prior.id||row.is_original!==false||row.trashed!==deleting||row.category_id!==prior.category_id
      ||row.device_type!==undefined&&row.device_type!==product||!counter(row.revision)
      ||BigInt(row.revision)!==BigInt(prior.revision)+1n||reference?.id!==row.id||reference.revision!==row.revision)return null;
  }
  const rail=projectBoardRemovalCounts(categories,new Map([[prior.category_id,1]]),delta.generation,command,savedId);
  if(!rail)return null;
  return {rows:rows.filter(row=>row.id!==prior.id),categories:rail,removed:new Set([prior.id])};
}

// The catalog can prove a single bounded window of a larger selection. For
// complete windows also require the surviving membership to match the rail.
export function projectBoardRemovalWindow(input){
  const {command,args,result,page,categories,rows,category,product,savedId,partial=false}=input;
  if(['delete','restore','purge'].includes(command))return projectSingleBoardRemoval(input);
  if(!isBoardRemovalBatch(command))return null;
  const delta=result?.delta,deleting=command==='delete_selected',purging=command==='purge_selected';
  const proof=purging?delta?.removed:delta?.entries;
  const pruned=deleting&&delta&&Object.hasOwn(delta,'rotations');
  if(pruned&&(!Array.isArray(delta.rotations)||!delta.rotations.length||delta.rotations.length>32
    ||delta.rotations.some(row=>!row?.id||!counter(row.revision))))return null;
  if(!delta||!Array.isArray(args?.identities)||!Array.isArray(args.revisions)||args.revisions.length!==args.identities.length
    ||!counter(result.generation)||!counter(page.generation)||result.status!=='committed'
    ||BigInt(result.generation)!==BigInt(page.generation)+1n||result.references?.length!==0
    ||result.affected!==String(args.identities.length)||!args.identities.length
    ||delta.format!==1||delta.collection!==page.collection||delta.policy_revision!==page.revision
    ||delta.base_generation!==page.generation||delta.generation!==result.generation||delta.category_order!==null
    ||Object.keys(delta).length!==(purging||pruned?8:7)||!Array.isArray(delta.entries)
    ||purging&&delta.entries.length!==0||!Array.isArray(proof)||proof.length!==args.identities.length
    ||categories?.generation!==page.generation||categories.next_cursor)return null;
  const visible=new Map(rows.map(row=>[row.id,row]));
  const selected=new Map(args.identities.map((id,index)=>[id,args.revisions[index]]));
  if(selected.size!==args.identities.length)return null;
  const positions=new Set(),removedByCategory=new Map();
  const permission=purging?'can_purge':deleting?'can_delete':'can_restore';
  for(const entry of proof){
    if(purging&&(!Array.isArray(entry)||entry.length!==2))return null;
    const id=purging?entry[0]:entry?.id,revision=purging?entry[1]:entry?.revision,prior=visible.get(id);
    if(!prior||!selected.has(id)||prior.revision!==selected.get(id)||!permitsProjection(prior,permission)||prior.is_original!==false
      ||!counter(prior.revision)||!counter(revision)||BigInt(revision)!==BigInt(prior.revision)+(purging?0n:1n))return null;
    if(!purging){
      if(!validLifecycleEntry(entry,prior,deleting,product)||positions.has(entry.position))return null;
      positions.add(entry.position);
    }
    selected.delete(id);
    removedByCategory.set(prior.category_id,(removedByCategory.get(prior.category_id)??0)+1);
  }
  const rail=projectBoardRemovalCounts(categories,removedByCategory,result.generation,command,savedId);
  if(!rail)return null;
  const removed=new Set(args.identities),remaining=rows.filter(row=>!removed.has(row.id));
  const key=deleting?'active':'deleted';
  const visibleCount=category&&category===savedId?rail.counts['saved_'+key]
    :category?rail.entries.find(row=>row.id===category)?.[key+'_count']:rail.counts[key];
  if(!counter(visibleCount)||(partial?BigInt(remaining.length)>BigInt(visibleCount):String(remaining.length)!==visibleCount))return null;
  return {rows:remaining,categories:rail,removed};
}

function validLifecycleEntry(entry,prior,deleting,product){
  if(!Number.isSafeInteger(entry.position)||entry.position<0)return false;
  if(deleting){
    const deleted=Date.parse(entry.deleted_utc),captured=Date.parse(prior.captured_utc);
    return Object.keys(entry).length===4&&typeof entry.deleted_utc==='string'&&Number.isFinite(deleted)
      &&(!Number.isFinite(captured)||deleted>=captured);
  }
  return Object.keys(entry).length===8&&entry.is_original===false&&entry.trashed===false
    &&entry.device_type===product&&entry.category_id===prior.category_id&&typeof entry.name==='string'
    &&Boolean(entry.name.trim())&&entry.name.length<=80;
}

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
    return args?.generation===flight.base.generation&&Array.isArray(args.identities)&&args.identities.length===flight.batch.length
      &&args.identities.every((id,index)=>id===flight.batch[index].id)
      &&(args.revisions===undefined||Array.isArray(args.revisions)&&args.revisions.length===flight.batch.length
        &&args.revisions.every((revision,index)=>revision===flight.batch[index].revision));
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

export async function readBulkBoardSelection(client,scope,filters,check,policy,targets=null){
  const before=policy??bulkScope(await client.ownedPolicy(false,check,'validation-policy'));check();
  if(!sameAuthority(before,scope))throw libraryError('connected_unauthorized');
  if(before.generation!==scope.generation)throw libraryError('stale_generation');
  // Select All needs the entire category. A fixed selection only needs pages
  // through its last target, followed by the same closing authority check.
  const entries=[],charge=selectionBudget(),missing=targets&&new Set(targets.map(row=>row.id));
  await walkLibraryBoardPages(async cursor=>{
    const page=await readLibraryBoardPage(client,{...filters,limit:64,cursor,include_details:true,include_permissions:true},check);
    if(page.generation!==scope.generation)throw libraryError('stale_generation');
    if(page.policy_revision!==undefined&&page.policy_revision!==scope.policyRevision||
      page.next_cursor?.collection_id!==undefined&&page.next_cursor.collection_id!==scope.collection)
      throw libraryError('connected_unauthorized');
    charge(page);
    return page;
  },page=>{
    for(const row of page.entries){
      if(entries.length>=LIBRARY_SELECTION_LIMIT)throw libraryError('bulk_selection_limit');
      entries.push(row);
      missing?.delete(row.id);
    }
    return missing?.size!==0;
  },{limit:64,rowError:'invalid_library_response',cursorError:'invalid_page_cursor'});
  const after=bulkScope(await client.ownedPolicy(false,check,'validation-policy'));check();
  if(!sameAuthority(after,scope))throw libraryError('connected_unauthorized');
  if(after.generation!==scope.generation)throw libraryError('stale_generation');
  return entries;
}

const pendingCategorySelections=new WeakMap();

export function selectLibraryBoardCategory(client,scope,filters,options){
  return selectLibraryCategory({
    ...options,read:check=>readBulkBoardSelection(client,scope,filters,check),
    permitted:row=>filters.trashed?row.can_restore||row.can_purge:row.can_delete
  });
}

// Category-wide selection is a read owned by the originating list and focus.
// It must not replace a newer selection or take admission away from navigation.
export async function selectLibraryCategory({
  list,surface,root=list.getRootNode?.(),current,stillVisible,publish,failed,read,permitted}){
  const focused=root?.activeElement;
  let retired=false;
  const focusLeft=()=>{retired=true;};
  const active=()=>!retired&&current()&&root?.activeElement===focused;
  if(pendingCategorySelections.get(list)?.())return false;
  pendingCategorySelections.set(list,active);
  list.addEventListener('focusout',focusLeft);
  const check=()=>{if(pendingCategorySelections.get(list)!==active||!active())throw libraryError('owned_cancelled');};
  try{
    const entries=await read(check);
    check();
    const allowed=entries.filter(permitted);
    const restoreViewport=captureLibraryBoardViewport(list,surface,root);
    await publish(entries,new Set(allowed.map(row=>row.id)),allowed[0]?.id??null);
    if(pendingCategorySelections.get(list)===active&&stillVisible())restoreViewport();
    return true;
  }catch(error){
    const failure=libraryReadFailure(error.code);
    if(pendingCategorySelections.get(list)===active&&active()&&failure!=='retired')failed(failure,error);
    return false;
  }finally{
    list.removeEventListener('focusout',focusLeft);
    if(pendingCategorySelections.get(list)===active)pendingCategorySelections.delete(list);
  }
}

// Initial consent and every subsequent batch require the same projection proof.
export async function verifyBoardSelection(client,surface,scope,filters,entries,action,valid,policy){
  if(surface&&await verifiedBulkBoardProjection(client,surface,scope,filters,entries,action,valid,policy))return;
  const rows=await readBulkBoardSelection(client,scope,filters,valid,policy,entries);
  verifyBulkBoardTargets(rows,entries,action);
}

function verifyBulkBoardTargets(rows,expected,command){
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
// Ordinary page refreshes lack permission flags and require a verified read.
export async function verifiedBulkBoardProjection(client,api,scope,filters,expected,command,check,livePolicy){
  const page=api.pageEntries,context=api.pageScope;
  if(!context?.authority||!Array.isArray(page)||expected.some(row=>row.is_original===true)
    ||context.authority.collection!==scope.collection||context.authority.policy_revision!==scope.policyRevision||context.generation!==scope.generation
    ||context.category_id!==filters.category_id||context.trashed!==filters.trashed
    ||Boolean(context.recent)!==Boolean(filters.recent)||Boolean(context.users_only)!==Boolean(filters.users_only))return null;
  const rows=new Map(page.map(row=>[row.id,row]));
  if(rows.size!==page.length||expected.some(row=>!rows.has(row.id)||rows.get(row.id).is_original!==false||!hasBoardLifecyclePermissions(rows.get(row.id))))return null;
  const policy=livePolicy??bulkScope(await client.ownedPolicy(false,check,'validation-policy'));check();
  if(!sameAuthority(policy,scope))throw libraryError('connected_unauthorized');
  if(policy.generation!==scope.generation)throw libraryError('stale_generation');
  if(api.pageEntries!==page||api.pageScope!==context)throw libraryError('owned_cancelled');
  verifyBulkBoardTargets(page,expected,command);
  return page;
}
