const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value);

export function savedRotationDeleteDelta(result,scope,policy,count){
  const delta=result.delta;
  if(!delta||Object.keys(delta).length!==8||delta.format!==1
    ||delta.collection!==scope.collection||policy.collection!==scope.collection
    ||delta.policy_revision!==scope.policyRevision||policy.policy_revision!==scope.policyRevision
    ||delta.base_generation!==scope.generation||delta.generation!==result.generation
    ||policy.generation!==result.generation||!counter(result.generation)||!counter(scope.generation)
    ||BigInt(result.generation)!==BigInt(scope.generation)+1n||result.affected!==String(count)
    ||result.references?.length!==0||delta.category_order!==null||!Array.isArray(delta.entries)||delta.entries.length)return null;
  return Array.isArray(delta.rotations)&&delta.rotations.length===count?delta.rotations:null;
}

export function savedDeleteRevises(row,expected){
  return expected&&counter(row?.revision)&&counter(expected.revision)
    &&BigInt(row.revision)===BigInt(expected.revision)+1n
    &&typeof row.deleted_utc==='string'&&Number.isFinite(Date.parse(row.deleted_utc));
}
