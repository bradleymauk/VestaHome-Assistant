import {readPresentedRotations,rotationTicks,rotationCategoryOptions,rotationDisplayCategories} from './rotation-metadata.js';
import {validateRotation} from './rotation-definition.js';
import {readRotationPreviewPage,readVisibleRotationPreviews} from './rotation-preview-reader.js';
import {libraryError} from './library-client.js';

export const LIBRARY_RECORD_INITIAL_PREVIEW_COUNT=20;
export const LIBRARY_RECORD_ROTATION_WINDOW=24;
const counter=value=>typeof value==='string'&&/^[1-9][0-9]{0,18}$/.test(value)&&BigInt(value)<2n**63n;
function rotationTimestamp(value){
  if(typeof value!=='string')return false;
  const match=/^((?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.\d{1,7})?(Z|[+-](?:(?:0\d|1[0-3]):[0-5]\d|14:00))$/.exec(value);
  if(!match)return false;
  const local=new Date(match[1]+'Z');
  return Number.isFinite(local.valueOf())&&local.toISOString().slice(0,19)===match[1];
}
export function libraryRecordRotationMetadata(row,trashed=true){
  if(!row||typeof row.name!=='string'||!row.name.length||row.name.length>80||!counter(row.revision)||row.trashed!==trashed||typeof row.can_edit!=='boolean')throw libraryError('stale_page');
  if(row.deleted_utc!==null&&row.deleted_utc!==undefined&&!rotationTimestamp(row.deleted_utc))throw libraryError('stale_page');
  for(const key of ['can_restore','can_purge'])if(Object.hasOwn(row,key)&&typeof row[key]!=='boolean')throw libraryError('stale_page');
  return row;
}
export function rotationRecordScope(policy){
  return {collection:policy.collection,policyRevision:policy.policy_revision,generation:policy.generation,
    ...(policy.move_floors?{moveFloors:policy.move_floors}:{})};
}
export async function libraryRecordRotationPolicy(client,scope,check){
  const policy=rotationRecordScope(await client.ownedPolicy(false,check));check();
  if(scope&&(policy.collection!==scope.collection||policy.policyRevision!==scope.policyRevision))throw libraryError('connected_unauthorized');
  if(scope&&policy.generation!==scope.generation)throw libraryError('stale_page');return policy;
}
export function sortLibraryRotationRecords(entries,trashed){
  return sortLibraryRecordDates(entries,trashed?'deleted_utc':'created_utc');
}
export function sortLibraryRecordDates(entries,field){
  const dates=new Map(entries.map(row=>[row,rotationTicks(row[field])]));
  return entries.sort((a,b)=>{const left=dates.get(a),right=dates.get(b);return left===right?(a.id===b.id?0:a.id<b.id?-1:1):left===null?1:right===null?-1:left>right?-1:1;});
}

export async function readLibraryRecordRotations(client,scope,check,trashed=true,observed=false,options={}){
  // Library.items owns the initial and closing policy proof for this staged catalog.
  const [categories,items]=await readPresentedRotations(client,check,
    {collection:scope.collection,policy_revision:scope.policyRevision,generation:scope.generation,move_floors:scope.moveFloors},
    {trashed,...options,refill:!observed||options.refill});
  if(observed)scope={...scope,generation:items.generation};
  else if(items.generation!==scope.generation)throw libraryError('stale_page');
  check();
  rotationCategoryOptions(categories.entries);const ids=new Set(categories.entries.map(row=>row.id));
  if(categories.entries.filter(row=>row.parent===null).length!==1)throw libraryError('stale_page');
  for(const row of items.entries){libraryRecordRotationMetadata(row,trashed);if(!ids.has(row.category_id))throw libraryError('stale_page');}
  return {scope,window:items.window,moveFloors:items.moveFloors,categories:rotationDisplayCategories(categories.entries),entries:sortLibraryRotationRecords(items.entries,trashed)};
}
export async function readObservedRecordPreviews(client,scope,entries,values,check,trashed,paint){
  const request=(op,args)=>client.readRequest({version:2,op,collection:scope.collection,...args},check);
  return readVisibleRotationPreviews(request,scope.policyRevision,entries,check,
    (value,row)=>validatePreview(value,row,values,trashed,client.product??'Flagship'),paint,()=>libraryError('stale_page'));
}
export async function readLibraryRecordRotationPayloads(client,scope,entries,values,check,trashed=true){
  const request=(op,args)=>client.readRequest({version:2,op,collection:scope.collection,...args},check);
  return readRotationPreviewPage(request,scope.generation,entries,check,
    (value,row)=>validatePreview(value,row,values,trashed,client.product??'Flagship'),()=>libraryError('stale_page'));
}
function validatePreview(value,row,values,trashed,product){
  libraryRecordRotationMetadata(value,trashed);
  if(value.id!==row.id||value.revision!==row.revision||value.category_id!==row.category_id||value.can_edit!==row.can_edit||['can_restore','can_purge'].some(key=>value[key]!==row[key]))throw libraryError('stale_revision');
  validateRotation(value.definition,values,product);
}
