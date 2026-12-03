// A classified generation is useful for presentation only. It must never
// stand in for the live policy or record proof required by a write.
const stamp=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
export function onlyLibraryMovesSince(policy,kind,generation){
  const floor=policy?.move_floors?.[kind],head=policy?.generation;
  return stamp(floor)&&stamp(head)&&stamp(generation)&&BigInt(floor)<=BigInt(generation)&&BigInt(generation)<BigInt(head);
}

export function verifiedMoveRows(delta,kind,base,policy){
  if(delta?.format!==1||delta.collection!==policy.collection
    ||delta.policy_revision!==policy.policy_revision||delta.base_generation!==base
    ||delta.generation!==policy.generation||delta.category_order!==null||delta.categories!==undefined)return null;
  if(!Array.isArray(delta.entries)||kind==='rotations'&&delta.entries.length
    ||kind==='boards'&&delta.rotations!==undefined)return null;
  const rows=kind==='boards'?delta.entries:delta.rotations??[];
  if(!Array.isArray(rows)||rows.length>32)return null;
  const identities=new Set();
  for(const row of rows){
    if(typeof row?.id!=='string'||typeof row.category_id!=='string'||!stamp(row.revision)||row.trashed!==false
      ||identities.has(row.id))return null;
    identities.add(row.id);
  }
  return rows;
}

export function retainedRotationMovePreview(previous,row){
  if(!previous?.definition||previous.id!==row.id||!previous.ownership||!row.ownership)return null;
  const {category_id:previousCategory,revision:previousRevision,definition,occurrences,...prior}=previous;
  const {category_id:category,revision,...next}=row;
  if(BigInt(revision)<BigInt(previousRevision)||Object.keys(next).some(key=>
    JSON.stringify(prior[key])!==JSON.stringify(next[key])))return null;
  return {...row,definition,occurrences};
}

// One journal per admitted move. Entries arrive only after the writer has
// verified the receipt. Views project newer memberships onto their own page.
export class LibraryMoveProjection {
  constructor(kind){
    this.kind=kind;
    this.receipts=new Map();
  }
  record(prior,destination,generation){
    this.receipts.set(generation+':'+prior.id,{prior,destination,generation});
  }
  counts(kind,generation,baseline){
    if(kind!==this.kind||generation==null)return null;
    const counts=new Map(baseline);
    for(const {prior,destination,generation:revision}of this.receipts.values()){
      if(BigInt(revision)<=BigInt(generation))continue;
      for(const [id,change]of [[prior.category_id,-1n],[destination,1n]]){
        const value=counts.get(id);
        if(value!=null&&BigInt(value)+change>=0n)counts.set(id,String(BigInt(value)+change));
      }
    }
    return counts;
  }
  projectRotations(rows,generation){
    if(this.kind!=='rotations')return rows;
    const changes=new Map();
    for(const change of this.receipts.values()){
      if(BigInt(change.generation)>BigInt(generation))changes.set(change.prior.id,change);
    }
    if(!changes.size)return rows;
    return rows.map(row=>{
      const change=changes.get(row.id);
      if(!change||row.revision!==change.prior.revision||row.category_id!==change.prior.category_id)return row;
      return {...row,category_id:change.destination,revision:String(BigInt(row.revision)+1n)};
    });
  }
}
