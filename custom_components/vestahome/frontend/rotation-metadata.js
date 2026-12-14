import {ROTATION_LABELS} from './board-labels.js';
import {libraryError} from './library-client.js';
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
    ||(source?result.source?.id!==source:!Number.isSafeInteger(result.rotations)||result.rotations<0))
    throw new Error('Rotation Library changed.');
  return result;
}
// Metadata only: definitions remain point reads. Every page belongs to one
// captured generation; never adopt a partial tree after a concurrent edit.
export async function rotationMetadataPages(request,check,op,args={},firstPage=null){
  const validId=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
  const entries=[],ids=new Set();let cursor=null,generation=null,scope=null;
  do{
    const limit=firstPage?256:100;
    check();const page=firstPage??await request(op,{...args,limit,cursor});check();firstPage=null;
    if(page?.format!==1||typeof page.generation!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(page.generation)||BigInt(page.generation)>=2n**63n||!Array.isArray(page.entries)||page.entries.length>limit)throw new Error('Rotation Library changed.');
    if(generation!==null&&page.generation!==generation)throw libraryError('stale_page');
    generation=page.generation;
    for(const row of page.entries){if(!validId(row.id)||ids.has(row.id)||cursor&&row.id<=cursor.last)throw new Error('Rotation Library changed.');ids.add(row.id);entries.push(row);}
    const next=page.next;
    if(next!==null){if(!next||!page.entries.length||next.generation!==generation||!validId(next.collection)||typeof next.scope!=='string'||next.last!==page.entries.at(-1).id||cursor&&(next.collection!==cursor.collection||next.scope!==scope||next.last<=cursor.last))throw new Error('Rotation Library changed.');scope=next.scope;}
    cursor=next;
  }while(cursor!==null);
  return {entries,generation};
}

export async function readObservedRotationMetadata(request,check,policy,{trashed=false}={}){
  const filter={tags:[],match_all:false,trashed};
  const page=await request('rotation_items',{...filter,limit:256,cursor:null,observation_policy_revision:policy.policy_revision});check();
  if(page?.observation_policy_revision!==policy.policy_revision)throw libraryError('connected_unauthorized');
  if(!page.categories)throw libraryError('invalid_library_response');
  const [categories,items]=await Promise.all([
    rotationMetadataPages(request,check,'rotation_categories',{},page.categories),
    rotationMetadataPages(request,check,'rotation_items',filter,page)
  ]);check();
  if(categories.generation!==items.generation)throw libraryError('stale_page');
  items.moveFloors=page.move_floors;
  return [categories,items];
}

const observedCatalogs=new WeakMap();

async function advanceObservedCatalog(previous,client,check,policy,trashed){
  if(!previous?.result||previous.policy.collection!==policy.collection
    ||previous.policy.policy_revision!==policy.policy_revision)return null;
  const [categories,items]=previous.result;
  const base=items.generation;
  const advance=(entries,folders=categories.entries)=>[{...categories,entries:folders,generation:policy.generation},
    {...items,entries,generation:policy.generation,moveFloors:policy.move_floors}];
  if(onlyLibraryMovesSince(policy,libraryMoveFloor(client.product,'boards'),base))return advance(items.entries);
  if(trashed||!onlyLibraryMovesSince(policy,libraryMoveFloor(client.product,'rotations'),base)||!client.readPeerChanges){
    const delta=await client.readRotationPeerChanges?.(policy,base,check);
    if(!delta)return null;
    const projected=projectRotationPeerChanges(categories.entries,items.entries,delta,trashed,peerGenerationGap(policy,base));
    return projected?advance(projected.entries,projected.categories):null;
  }
  const changes=(await client.readPeerChanges(policy,'rotations',base,check))?.rows;
  if(!changes?.length)return null;
  const entries=new Map(items.entries.map(row=>[row.id,row]));
  const categoryIds=new Set(categories.entries.map(row=>row.id));
  for(const changed of changes){
    const prior=entries.get(changed.id);
    if(!prior||!categoryIds.has(changed.category_id)||BigInt(changed.revision)<=BigInt(prior.revision))return null;
    entries.set(changed.id,{...prior,category_id:changed.category_id,revision:changed.revision});
  }
  return advance([...entries.values()]);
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
export async function readPresentedRotations(client,check,policy,{trashed=false}={}){
  check();
  let cache=observedCatalogs.get(client);
  if(!cache||cache.generation!==client.generation||cache.epoch!==client.readEpoch){
    cache={generation:client.generation,epoch:client.readEpoch,active:null,deleted:null};
    observedCatalogs.set(client,cache);
  }
  const slot=trashed?'deleted':'active';
  const key=JSON.stringify([policy.collection,policy.policy_revision,policy.generation]);
  let entry=cache[slot];
  if(entry?.key!==key){
    const current=()=>{
      if(cache.generation!==client.generation||cache.epoch!==client.readEpoch)
        throw libraryError('owned_cancelled');
    };
    const request=(op,args)=>client.readRequest({version:2,op,collection:policy.collection,...args},current);
    const previous=entry;
    entry={key,policy,result:null,task:null};
    const staged=entry;
    staged.task=(async()=>{
      const result=await advanceObservedCatalog(previous,client,current,policy,trashed)
        ??await readObservedRotationMetadata(request,current,policy,{trashed});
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
  return structuredClone(result);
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
