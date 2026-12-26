import {ROTATION_LABELS,rotationCategoryDeleteHelp} from './board-labels.js';
import {libraryError} from './library-client.js';
import {validateRotation} from './rotation-definition.js';
import {readRotationPreviewPage} from './rotation-preview-reader.js';
import {libraryMoveFloor,onlyLibraryMovesSince,peerGenerationGap} from './library-move-projection.js';
export const rotationCategoryDisplayName=row=>row.parent===null?ROTATION_LABELS.DefaultCategory:row.name;
export const rotationDisplayCategories=rows=>rows.map(row=>row.parent===null?{...row,name:rotationCategoryDisplayName(row)}:row);
export function groupRotationsByCategory(items){
  const groups=new Map();
  for(const item of items){
    const group=groups.get(item.category_id);
    if(group)group.push(item);else groups.set(item.category_id,[item]);
  }
  return groups;
}

export async function readRotationCategoryReview(request,policy,category,check,source=null){
  const result=await request('rotation_category_review',{category_id:category.id,generation:policy.generation,policy_revision:policy.policy_revision,...(source?{source}: {})},policy,check);
  check();
  if(result?.collection!==policy.collection||result.generation!==policy.generation||result.policy_revision!==policy.policy_revision
    ||result.category?.id!==category.id||result.category.revision!==category.revision||result.category.parent!==category.parent
    ||(source?result.source?.id!==source:result.category.name!==category.name
      ||![result.rotations,result.folders].every(n=>Number.isSafeInteger(n)&&n>=0)))
    throw new Error('Rotation Library changed.');
  return result;
}

// Settings and the Library review the same operation. Rail counts deliberately
// describe only the visible product and cannot authorize a category removal.
export async function reviewRotationCategoryRemoval(request,policy,category,scope,check,confirm){
  if(scope?.collection!==policy.collection||scope.policyRevision!==policy.policy_revision)
    throw libraryError('stale_generation');
  const {category:target,rotations,folders}=await readRotationCategoryReview(request,policy,category,check);
  const parent=(scope.categories??scope.entries).find(row=>row.id===target.parent);
  if(!parent||parent.parent!==null&&scope.generation!==policy.generation)throw libraryError('stale_generation');
  const affected=rotations>0||folders>0;
  if(affected){
    const title=ROTATION_LABELS.DeleteCategoryHeading.replace('{0}',()=>target.name);
    const help=rotationCategoryDeleteHelp(rotations,folders,rotationCategoryDisplayName(parent));
    const decision=await confirm(title,help);check();
    if(decision!=='remove')return null;
  }
  return {
    command:'rotation_delete_category',args:{identity:target.id,revision:target.revision},
    scope:{collection:policy.collection,policyRevision:policy.policy_revision,generation:policy.generation},
    review:({command,arguments:args},required)=>command==='rotation_delete_category'
      &&args.identity===target.id&&args.revision===target.revision&&required===affected
  };
}
const validId=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const validGeneration=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;

// Only the folder tree must be complete for path validation and the count rail.
export async function rotationMetadataPages(request,check,op,args={},firstPage=null){
  if(!['rotation_categories','rotation_category_counts'].includes(op))throw libraryError('invalid_library_request');
  const entries=[],ids=new Set();let cursor=null,generation=null,scope=null;
  do{
    const limit=firstPage?256:100;
    check();const page=firstPage??await request(op,{...args,limit,cursor});check();firstPage=null;
    if(page?.format!==1||!validGeneration(page.generation)||!Array.isArray(page.entries)||page.entries.length>limit)throw new Error('Rotation Library changed.');
    if(generation!==null&&page.generation!==generation)throw libraryError('stale_page');
    generation=page.generation;
    for(const row of page.entries){if(!validId(row.id)||ids.has(row.id)||cursor&&row.id<=cursor.last)throw new Error('Rotation Library changed.');ids.add(row.id);entries.push(row);}
    const next=page.next;
    if(next!==null){if(!next||!page.entries.length||next.generation!==generation||!validId(next.collection)||typeof next.scope!=='string'||next.last!==page.entries.at(-1).id||cursor&&(next.collection!==cursor.collection||next.scope!==scope||next.last<=cursor.last))throw new Error('Rotation Library changed.');scope=next.scope;}
    cursor=next;
  }while(cursor!==null);
  return {entries,generation};
}

const ROTATION_METADATA_LIMIT=256;
const pageRequest=({trashed,category,next=null})=>({
  tags:[],match_all:false,trashed,sort:'recent',...(category?{category_id:category}:{}),
  limit:ROTATION_METADATA_LIMIT,cursor:next
});

// SQLite orders by UTC ticks, then identity. Date.parse alone loses the
// final four digits, which are part of the server's seek boundary.
export function rotationTicks(value){
  const millis=value==null?NaN:Date.parse(value);
  if(!Number.isFinite(millis))return null;
  const fraction=typeof value==='string'?/\.(\d{1,7})/.exec(value)?.[1]||'':'';
  return BigInt(millis)*10000n+BigInt(fraction.padEnd(7,'0').slice(3));
}
function admitPage(page,scope,prior=[]){
  const {collection,generation,category,trashed,counts,next:cursor}=scope;
  if(page?.format!==1||!validGeneration(page.generation)||page.generation!==generation
    ||!Array.isArray(page.entries)||page.entries.length>ROTATION_METADATA_LIMIT
    ||cursor&&!page.entries.length)throw libraryError('stale_page');
  const ids=new Set(prior.map(row=>row.id));
  let boundary=cursor?.last;
  for(const row of page.entries){
    if(!validId(row?.id)||ids.has(row.id)||category&&row.category_id!==category
      ||row.trashed!==trashed||!counts.has(row.category_id))throw libraryError('invalid_library_response');
    // A complete page can still display an unavailable deletion date. A
    // continuation must always have a verifiable chronological boundary.
    if(trashed&&row.deleted_utc==null&&!cursor&&!page.next){ids.add(row.id);continue;}
    const ticks=rotationTicks(trashed?row.deleted_utc:row.created_utc);
    if(ticks===null)throw libraryError('invalid_library_response');
    if(boundary){
      const [stamp,id]=boundary.split(':');
      if(ticks>BigInt(stamp)||ticks===BigInt(stamp)&&row.id<=id)throw libraryError('invalid_library_response');
    }
    boundary=String(ticks)+':'+row.id;
    ids.add(row.id);
  }
  const next=page.next;
  if(next!==null&&(!next||!page.entries.length||next.generation!==generation||next.collection!==collection
    ||typeof next.scope!=='string'||!next.scope||cursor&&next.scope!==cursor.scope||next.last!==boundary))
    throw libraryError('invalid_library_response');
  const entries=[...prior,...page.entries];
  const remaining=new Map(counts);
  for(const row of entries){
    if(!(remaining.get(row.category_id)>0))throw libraryError('invalid_library_response');
    remaining.set(row.category_id,remaining.get(row.category_id)-1);
  }
  const more=category?remaining.get(category)>0:[...remaining.values()].some(count=>count>0);
  if(more!==Boolean(next))throw libraryError('stale_page');
  return {entries,generation,window:category||cursor||next?{...scope,next}:null};
}

// A missing receipt needs a fresh, complete snapshot independent of browse caches.
// Require the real category counts even if a single page claims to be complete.
export async function readRotationReview(client,check,policy,read){
  const {collection,generation}=policy,product=client.product??'Flagship';
  const request=(op,args)=>read(()=>client.readRequest({version:2,op,collection,...args},check));
  const stale=()=>libraryError('stale_page');
  const rotations=[],seen=new Set();
  let categories;
  for(const trashed of [false,true]){
    const rail=await rotationMetadataPages(request,check,'rotation_category_counts',{trashed});
    if(rail.generation!==generation||rail.entries.filter(row=>row.parent===null).length!==1)throw stale();
    const labels=new Map(rotationCategoryOptions(rail.entries).map(row=>[row.id,row.label]));
    const counts=new Map();
    for(const row of rail.entries){
      const total=row[trashed?'deleted_count':'active_count'];
      if(!validGeneration(row.revision)||row.revision==='0'||!Number.isSafeInteger(total)||total<0)throw stale();
      counts.set(row.id,total);
    }
    const folders=rail.entries.map(({id,revision})=>({id,revision,name:labels.get(id)}));
    if(categories&&JSON.stringify(folders)!==JSON.stringify(categories))throw stale();
    categories=folders;
    let items={window:{collection,generation,product,trashed,counts},entries:[]};
    do{
      const page=await request('rotation_items',pageRequest(items.window));
      items=admitPage(page,items.window,items.entries);
    }while(items.window?.next);
    const previews=await readRotationPreviewPage(request,generation,items.entries,check,(value,row)=>{
      if(!value||seen.has(row.id)||!validGeneration(row.revision)||row.revision==='0'
        ||typeof row.name!=='string'||!row.name||row.name.length>80
        ||value.id!==row.id||value.revision!==row.revision||value.category_id!==row.category_id
        ||value.name!==row.name||value.trashed!==trashed||value.private!==row.private
        ||value.can_edit!==row.can_edit)throw stale();
      validateRotation(value.definition,client.values,product);
      seen.add(row.id);
    },stale);
    for(const row of items.entries){
      const value=previews.get(row.id);
      rotations.push({...value,product,categoryName:labels.get(value.category_id)});
    }
  }
  return {rotations,categories};
}

async function readObservedRotationMetadata(request,check,policy,{trashed,category,product}){
  check();
  const page=await request('rotation_items',{...pageRequest({trashed,category}),observation_policy_revision:policy.policy_revision});check();
  if(page?.observation_policy_revision!==policy.policy_revision)throw libraryError('connected_unauthorized');
  if(!page.categories)throw libraryError('invalid_library_response');
  const counted=Boolean(page.next||category);
  const categories=await rotationMetadataPages(request,check,counted?'rotation_category_counts':'rotation_categories',counted?{trashed}:{},page.categories);
  check();
  if(categories.generation!==page.generation)throw libraryError('stale_page');
  const counts=new Map();
  for(const row of categories.entries){
    const value=counted?row[trashed?'deleted_count':'active_count']:0;
    if(!Number.isSafeInteger(value)||value<0)throw libraryError('invalid_library_response');
    counts.set(row.id,value);
  }
  if(category&&!counts.has(category))throw libraryError('category_missing');
  if(!counted&&Array.isArray(page.entries))for(const row of page.entries){
    if(!counts.has(row?.category_id))throw libraryError('invalid_library_response');
    counts.set(row.category_id,counts.get(row.category_id)+1);
  }
  const items=admitPage(page,{collection:policy.collection,policyRevision:policy.policy_revision,
    generation:page.generation,category,trashed,counts,product});
  items.moveFloors=page.move_floors;
  return [categories,items];
}

export async function appendRotationPage(client,check,scope,{window,entries}){
  if(!window?.next||window.product!==(client.product??'Flagship')||window.collection!==scope.collection
    ||window.policyRevision!==scope.policyRevision||window.generation!==scope.generation
    ||window.next.generation!==window.generation)throw libraryError('stale_page');
  check();
  try{
    const page=await client.readRequest({version:2,op:'rotation_items',collection:scope.collection,...pageRequest(window)},check);
    check();
    return admitPage(page,window,entries);
  }catch(error){
    if(['stale_page','invalid_page_cursor','invalid_library_response'].includes(error.code)){
      const cache=observedCatalogs.get(client),slot=window.trashed?'deleted':'active';
      if(cache?.[slot]?.category===window.category&&cache[slot].result?.[1].generation===scope.generation)cache[slot]=null;
    }
    throw error;
  }
}

// Only a verified removal or move of already admitted rows can rebase a
// continuation. These edits cannot change the order of the unseen suffix.
export function advanceRotationWindow(window,generation,removed=[],destination=null){
  if(!window)return null;
  const counts=new Map(window.counts);
  for(const prior of removed){
    if(!(counts.get(prior.category_id)>0)||destination&&!counts.has(destination))throw libraryError('stale_page');
    counts.set(prior.category_id,counts.get(prior.category_id)-1);
    if(destination)counts.set(destination,counts.get(destination)+1);
  }
  return {...window,generation,counts,next:window.next&&{...window.next,generation}};
}

const observedCatalogs=new WeakMap();

async function advanceObservedCatalog(previous,client,check,policy,trashed){
  if(!previous?.result||previous.policy.collection!==policy.collection
    ||previous.policy.policy_revision!==policy.policy_revision)return null;
  const [categories,items]=previous.result;
  const base=items.generation;
  const advance=(entries,folders=categories.entries,window=advanceRotationWindow(items.window,policy.generation))=>[
    {...categories,entries:folders,generation:policy.generation},
    {...items,entries,generation:policy.generation,moveFloors:policy.move_floors,window}];
  if(onlyLibraryMovesSince(policy,libraryMoveFloor(client.product,'boards'),base))return advance(items.entries);
  if(trashed||!onlyLibraryMovesSince(policy,libraryMoveFloor(client.product,'rotations'),base)||!client.readPeerChanges){
    // Inserts and lifecycle changes can move the seek boundary. Only a
    // complete projection proves membership outside the reviewed prefix.
    if(items.window)return null;
    const delta=await client.readRotationPeerChanges?.(policy,base,check);
    if(!delta)return null;
    const projected=projectRotationPeerChanges(categories.entries,items.entries,delta,trashed,peerGenerationGap(policy,base));
    return projected?advance(projected.entries,projected.categories):null;
  }
  const changes=(await client.readPeerChanges(policy,'rotations',base,check))?.rows;
  if(!changes?.length)return null;
  const entries=new Map(items.entries.map(row=>[row.id,row]));
  const categoryIds=new Set(categories.entries.map(row=>row.id));
  const window=advanceRotationWindow(items.window,policy.generation);
  for(const changed of changes){
    const prior=entries.get(changed.id);
    if(!prior||!categoryIds.has(changed.category_id)||BigInt(changed.revision)<=BigInt(prior.revision))return null;
    if(window){
      if(!(window.counts.get(prior.category_id)>0))return null;
      window.counts.set(prior.category_id,window.counts.get(prior.category_id)-1);
      window.counts.set(changed.category_id,window.counts.get(changed.category_id)+1);
    }
    if(window?.category&&changed.category_id!==window.category)entries.delete(changed.id);
    else entries.set(changed.id,{...prior,category_id:changed.category_id,revision:changed.revision});
  }
  return advance([...entries.values()],categories.entries,window);
}

function projectRotationPeerChanges(categories,entries,delta,trashed,gap){
  const categoryRows=new Map(categories.map(row=>[row.id,row]));
  const rotationRows=new Map(entries.map(row=>[row.id,row]));
  const exactAdvance=(prior,changed)=>{
    const revision=BigInt(changed.revision)-BigInt(prior?.revision??0);
    return revision>0n&&revision<=gap;
  };
  try{
    for(const folder of delta.categories){
      const prior=categoryRows.get(folder.id);
      if(prior?.parent===null||!exactAdvance(prior,folder))return null;
      categoryRows.set(folder.id,folder);
    }
    const folders=[...categoryRows.values()];
    if(folders.filter(row=>row.parent===null).length!==1)return null;
    rotationCategoryOptions(folders);
    for(const changed of delta.rotations){
      if(!categoryRows.has(changed.category_id))return null;
      const prior=rotationRows.get(changed.id);
      if(prior&&(!exactAdvance(prior,changed)||prior.created_utc!==changed.created_utc
        ||['owner_group','creator_computer','lineage'].some(key=>prior.ownership?.[key]!==changed.ownership[key])))return null;
      if(changed.trashed===trashed)rotationRows.set(changed.id,changed);
      else rotationRows.delete(changed.id);
    }
    return {categories:folders,entries:[...rotationRows.values()].sort((left,right)=>left.id<right.id?-1:left.id>right.id?1:0)};
  }catch{
    return null;
  }
}

// Browse surfaces share an authenticated metadata snapshot. Each caller
// still checks its own navigation and performs its own closing authority proof.
export async function readPresentedRotations(client,check,policy,{trashed=false,category='',extent=0,refill=false}={}){
  check();
  let cache=observedCatalogs.get(client);
  if(!cache||cache.generation!==client.generation||cache.epoch!==client.readEpoch){
    cache={generation:client.generation,epoch:client.readEpoch,active:null,deleted:null};
    observedCatalogs.set(client,cache);
  }
  const slot=trashed?'deleted':'active';
  const product=client.product??'Flagship';
  const key=JSON.stringify([policy.collection,policy.policy_revision,policy.generation,product,category]);
  let entry=cache[slot];
  if(refill||entry?.key!==key){
    const current=()=>{
      if(cache.generation!==client.generation||cache.epoch!==client.readEpoch)
        throw libraryError('owned_cancelled');
    };
    const request=(op,args)=>client.readRequest({version:2,op,collection:policy.collection,...args},current);
    const previous=!refill&&entry?.category===category&&entry.product===product?entry:null;
    entry={key,policy,product,category,result:null,task:null};
    const staged=entry;
    staged.task=(async()=>{
      const result=await advanceObservedCatalog(previous,client,current,policy,trashed)
        ??await readObservedRotationMetadata(request,current,policy,{trashed,category,product});
      current();
      staged.result=result;
      return result;
    })();
    cache[slot]=entry;
  }
  let result;
  try{result=await entry.task;}
  catch(error){if(cache[slot]===entry)cache[slot]=null;throw error;}
  if(cache.generation!==client.generation||cache.epoch!==client.readEpoch)throw libraryError('owned_cancelled');
  check();
  const [categories,items]=structuredClone(result);
  // On refresh, recheck only the prefix the user has already requested.
  while(items.window?.next&&items.entries.length<extent){
    Object.assign(items,await appendRotationPage(client,check,items.window,items));
  }
  return [categories,items];
}

export function rotationCategoryOptions(categories){
  const byId=new Map(categories.map(row=>[row.id,row]));
  if(byId.size!==categories.length)throw new Error('Rotation category tree changed.');
  return categories.map(row=>{
    const names=[],seen=new Set();let current=row;
    while(current){if(seen.has(current.id)||typeof current.name!=='string'||!current.name.length)throw new Error('Rotation category tree changed.');seen.add(current.id);names.unshift(rotationCategoryDisplayName(current));if(current.parent!==null&&!byId.has(current.parent))throw new Error('Rotation category tree changed.');current=current.parent===null?null:byId.get(current.parent);}
    return {id:row.id,label:names.join(' / ')};
  }).sort((a,b)=>a.label.localeCompare(b.label)||a.id.localeCompare(b.id));
}
