import {rotationMetadataPages,rotationCategoryOptions} from './rotation-metadata.js';
import {validateRotation} from './rotation-components.js';
import {libraryError} from './library-client.js';

export const DELETED_ROTATION_BATCH=8;
export const DELETED_ROTATION_WINDOW=24;
const counter=value=>typeof value==='string'&&/^[1-9][0-9]{0,18}$/.test(value)&&BigInt(value)<2n**63n;
function rotationTimestamp(value){
  if(typeof value!=='string')return false;
  const match=/^((?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.\d{1,7})?(Z|[+-](?:(?:0\d|1[0-3]):[0-5]\d|14:00))$/.exec(value);
  if(!match)return false;
  const local=new Date(match[1]+'Z');
  return Number.isFinite(local.valueOf())&&local.toISOString().slice(0,19)===match[1];
}
export function deletedRotationMetadata(row){
  if(!row||typeof row.name!=='string'||!row.name.length||row.name.length>80||!counter(row.revision)||row.trashed!==true||typeof row.can_edit!=='boolean')throw libraryError('stale_page');
  if(row.deleted_utc!==null&&row.deleted_utc!==undefined&&!rotationTimestamp(row.deleted_utc))throw libraryError('stale_page');
  for(const key of ['can_restore','can_purge'])if(Object.hasOwn(row,key)&&typeof row[key]!=='boolean')throw libraryError('stale_page');
  return row;
}
export function rotationDeletedScope(policy){return {collection:policy.collection,policyRevision:policy.policy_revision,generation:policy.generation};}
export async function deletedRotationPolicy(client,scope,check){
  const policy=rotationDeletedScope(await client.ownedPolicy());check();
  if(scope&&(policy.collection!==scope.collection||policy.policyRevision!==scope.policyRevision))throw libraryError('connected_unauthorized');
  if(scope&&policy.generation!==scope.generation)throw libraryError('stale_page');return policy;
}
export async function readDeletedRotations(client,scope,check){
  await deletedRotationPolicy(client,scope,check);
  const request=(op,args)=>client.transport('request',{version:2,op,collection:scope.collection,...args});
  const categories=await rotationMetadataPages(request,check,'rotation_categories'),items=await rotationMetadataPages(request,check,'rotation_items',{trashed:true,tags:[],match_all:false});check();
  if(categories.generation!==scope.generation||items.generation!==scope.generation)throw libraryError('stale_page');
  rotationCategoryOptions(categories.entries);const ids=new Set(categories.entries.map(row=>row.id));
  if(categories.entries.filter(row=>row.parent===null).length!==1)throw libraryError('stale_page');
  for(const row of items.entries){deletedRotationMetadata(row);if(!ids.has(row.category_id))throw libraryError('stale_page');}
  await deletedRotationPolicy(client,scope,check);
  return {scope,categories:categories.entries,entries:items.entries.sort((a,b)=>(Date.parse(b.deleted_utc)||0)-(Date.parse(a.deleted_utc)||0)||a.id.localeCompare(b.id))};
}
export async function readDeletedRotationPayloads(client,scope,entries,values,check){
  const payloads=new Map();
  for(const row of entries){
    const value=await client.transport('request',{version:2,op:'rotation_get',collection:scope.collection,identity:row.id});check();deletedRotationMetadata(value);
    if(value.id!==row.id||value.revision!==row.revision||value.category_id!==row.category_id||value.can_edit!==row.can_edit||['can_restore','can_purge'].some(key=>value[key]!==row[key]))throw libraryError('stale_revision');
    validateRotation(value.definition,values);payloads.set(row.id,value);
  }
  return payloads;
}
