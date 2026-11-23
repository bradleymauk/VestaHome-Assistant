const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value);

export function savedDeleteDelta(result,scope,policy,count,rotation=false){
  const delta=result.delta;
  const pruned=!rotation&&delta&&Object.hasOwn(delta,'rotations');
  if(!delta||Object.keys(delta).length!==(rotation||pruned?8:7)||delta.format!==1
    ||delta.collection!==scope.collection||policy.collection!==scope.collection
    ||delta.policy_revision!==scope.policyRevision||policy.policy_revision!==scope.policyRevision
    ||delta.base_generation!==scope.generation||delta.generation!==result.generation
    ||policy.generation!==result.generation||!counter(result.generation)||!counter(scope.generation)
    ||BigInt(result.generation)!==BigInt(scope.generation)+1n||result.affected!==String(count)
    ||result.references?.length!==0||delta.category_order!==null||!Array.isArray(delta.entries))return null;
  if(rotation&&delta.entries.length)return null;
  // Board views consume only the board rows. The rotation view verifies its own
  // catalog when it opens at the new generation.
  if(pruned&&(!Array.isArray(delta.rotations)||!delta.rotations.length||delta.rotations.length>32))return null;
  const rows=rotation?delta.rotations:delta.entries;
  return Array.isArray(rows)&&rows.length===count?rows:null;
}

export function savedDeleteRevises(row,expected){
  return expected&&counter(row?.revision)&&counter(expected.revision)
    &&BigInt(row.revision)===BigInt(expected.revision)+1n
    &&typeof row.deleted_utc==='string'&&Number.isFinite(Date.parse(row.deleted_utc));
}
