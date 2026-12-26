import {libraryError} from './library-client.js';
import {createUuid} from './original-checkpoint.js';
import {ROTATION_PREVIEW_BATCH_SIZE} from './rotation-preview-reader.js';

export const canChangeRotation=(row,command)=>Boolean(row&&(row['can_'+command]??row.can_edit)===true);

export function validRotationTarget(row,trashed){
  return row?.trashed===trashed&&typeof row.can_edit==='boolean'
    &&['can_restore','can_purge'].every(key=>!Object.hasOwn(row,key)||typeof row[key]==='boolean');
}

function checkTarget(expected,row,command){
  if(!validRotationTarget(row,command==='restore'||command==='purge')||row.id!==expected.id
    ||row.revision!==expected.revision||row.category_id!==expected.category_id)throw libraryError('stale_revision');
  if(!canChangeRotation(row,command))throw libraryError('connected_unauthorized');
}

// A verified current catalog can prove unchanged lifecycle targets. Otherwise
// fetch only reviewed identities, in order, without opening any definitions.
export async function verifyRotationTargets(client,scope,rows,command,check,projection=null){
  if(projection){
    for(const row of rows)checkTarget(row,projection.get(row.id),command);
    return;
  }
  const {collection,generation}=scope;
  for(let offset=0;offset<rows.length;offset+=ROTATION_PREVIEW_BATCH_SIZE){
    check();
    const batch=rows.slice(offset,offset+ROTATION_PREVIEW_BATCH_SIZE);
    const request={version:2,op:'rotation_metadata_batch',collection,generation,identities:batch.map(row=>row.id)};
    const fresh=await client.readRequest(request,check).catch(error=>{
      if(error.code==='unknown_rotation')throw libraryError('stale_revision');
      throw error;
    });
    check();
    if(fresh?.generation!==generation||!Array.isArray(fresh.entries)||fresh.entries.length!==batch.length)
      throw libraryError('stale_revision');
    for(const [index,row] of batch.entries())checkTarget(row,fresh.entries[index],command);
  }
}

export function addRotationCategory(root,name){
  return {command:'rotation_add_category',args:{identity:createUuid(),name,parent:root.id}};
}

export function renameRotationCategory(entry,name){
  return {command:'rotation_update_category',args:{identity:entry.id,revision:entry.revision,name,parent:entry.parent}};
}

// Every Rotation edit carries its reviewed authority even when the view
// cannot apply a delta. The owned writer checks it before reserving a write.
export function writeRotation(client,base,check,{command,args,scope=base,review},options={}){
  check();
  const {collection,policyRevision,generation}=scope;
  if(!collection||!policyRevision||!generation)throw libraryError('stale_generation');
  return client.mutate(command,args,{
    ...(review?{review}:{}),
    ...options,expectedGeneration:generation,expectedCollection:collection,
    expectedPolicyRevision:policyRevision,checkCurrent:check,
  });
}

// Rename and move together produce a single recoverable operation.
export function rotationMetadataChange(original,name,category){
  const args={identity:original.id,revision:original.revision};
  if(category!==original.category_id)args.category_id=category;
  if(name!==original.name)return {command:'rotation_rename',args:{...args,name}};
  return category!==original.category_id?{command:'rotation_move',args}:null;
}
