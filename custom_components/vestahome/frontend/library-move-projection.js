// A classified generation is useful for presentation only. It must never
// stand in for the live policy or record proof required by a write.
const stamp=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
export function onlyLibraryMovesSince(policy,kind,generation){
  const floor=policy?.move_floors?.[kind],head=policy?.generation;
  return stamp(floor)&&stamp(head)&&stamp(generation)&&BigInt(floor)<=BigInt(generation)&&BigInt(generation)<BigInt(head);
}

export const libraryMoveFloor=(product,kind)=>product==='Note'
  ?kind==='rotations'?'note_rotations':'notes'
  :kind;

function matchesPeerDelta(delta,base,policy){
  return delta?.format===1&&delta.collection===policy.collection
    &&delta.policy_revision===policy.policy_revision&&delta.base_generation===base
    &&delta.generation===policy.generation&&delta.category_order===null&&delta.categories===undefined;
}

export function peerGenerationGap(policy,base){
  if(!stamp(policy?.generation)||!stamp(base))return 0n;
  return BigInt(policy.generation)-BigInt(base);
}

export function verifiedBoardRenameRows(delta,base,policy,{note=false}={}){
  if(!matchesPeerDelta(delta,base,policy)||delta.product!==(note?'Note':undefined)
    ||Object.keys(delta).length!==(note?9:8)||!Array.isArray(delta.entries)||delta.entries.length
    ||!Array.isArray(delta.board_renames))return null;
  const gap=peerGenerationGap(policy,base);
  const rows=delta.board_renames;
  if(gap<1n||gap>128n||rows.length>32||rows.length>gap)return null;
  const seen=new Set();
  for(const row of rows){
    if(typeof row?.id!=='string'||typeof row.category_id!=='string'||!stamp(row.revision)||row.revision==='0'
      ||row.trashed!==false||typeof row.name!=='string'||Object.keys(row).length!==5||seen.has(row.id))return null;
    seen.add(row.id);
  }
  return rows;
}

function projectBoardRenameWindow(rows,renames){
  if(!renames.length)return rows;
  const changed=new Map(renames.map(row=>[row.id,row]));
  const projected=[];
  for(const row of rows){
    const rename=changed.get(row.id);
    if(!rename){projected.push(row);continue;}
    if(row.is_original===true||rename.category_id!==row.category_id
      ||!stamp(row.revision)||BigInt(rename.revision)<=BigInt(row.revision))return null;
    projected.push({...row,name:rename.name,revision:rename.revision});
  }
  return projected;
}

export function verifiedMoveRows(delta,kind,base,policy,{note=false,withCounts=false}={}){
  if(!matchesPeerDelta(delta,base,policy)||delta.board_renames!==undefined)return null;
  if(!Array.isArray(delta.entries)||kind==='rotations'&&delta.entries.length
    ||kind==='boards'&&delta.rotations!==undefined)return null;
  const compact=delta.moves;
  if(delta.product!==(note?'Note':undefined)||(note||withCounts)&&!compact
    ||(!note&&!withCounts||kind!=='boards')&&delta.active_counts!==undefined)return null;
  if(compact&&(compact.kind!==kind||delta.entries.length||delta.rotations!==undefined))return null;
  const rows=compact?compact.rows:kind==='boards'?delta.entries:delta.rotations??[];
  const gap=compact?peerGenerationGap(policy,base):0n;
  if(!Array.isArray(rows)||(compact?gap<1n||gap>128n||rows.length>gap:rows.length>32))return null;
  const identities=new Set();
  for(const row of rows){
    if(typeof row?.id!=='string'||typeof row.category_id!=='string'||!stamp(row.revision)||row.revision==='0'
      ||(compact?Object.keys(row).length!==3:row.trashed!==false)
      ||identities.has(row.id))return null;
    identities.add(row.id);
  }
  return rows;
}

export function projectPeerBoardMove(previous,move){
  if(!previous||previous.id!==move.id||previous.is_original===true
    ||move.is_original===true||move.name!==undefined&&move.name!==previous.name
    ||!stamp(previous.revision)||!stamp(move.revision)||BigInt(move.revision)<=BigInt(previous.revision))return null;
  return {...previous,revision:move.revision,category_id:move.category_id};
}

function projectBoardMoveWindow(rows,category,oldTotal,total,moves,names){
  const present=new Set(rows.map(row=>row.id));
  if(category&&moves.some(row=>row.category_id===category&&!present.has(row.id)))return null;
  const changed=new Map(moves.map(row=>[row.id,row]));
  const projected=[];
  for(const row of rows){
    const move=changed.get(row.id);
    if(!move){projected.push(row);continue;}
    const next=projectPeerBoardMove(row,move);
    if(!next)return null;
    if(!category||next.category_id===category)projected.push({...next,category_name:names.get(next.category_id)});
  }
  return BigInt(total)===BigInt(oldTotal)-BigInt(rows.length-projected.length)
    &&(projected.length||total==='0')?projected:null;
}

// Missing metadata at the destination requires a scoped read. Counts alone
// cannot identify or authorize the new row or its preview.
function projectBoardMovePresentation(previous,categories,category,savedId,generation,{rows,counts},trashed){
  const names=new Map(categories.entries.map(row=>[row.id,row.name]));
  if(!names.has(savedId))names.set(savedId,'Saved');
  const totals=counts.entries;
  if(Object.keys(totals).length!==names.size||[...names.keys()].some(key=>!Object.hasOwn(totals,key))
    ||rows.some(row=>!names.has(row.category_id))||totals[savedId]!==counts.saved_active)return null;
  const oldTotal=category?(category===savedId?categories.counts.saved_active??categories.entries.find(row=>row.id===savedId)?.active_count
    :categories.entries.find(row=>row.id===category)?.active_count):categories.counts.active;
  const total=category?totals[category]:counts.active;
  if(!trashed&&(oldTotal==null||total==null))return null;
  const entries=trashed?previous:projectBoardMoveWindow(previous,category,oldTotal,total,rows,names);
  if(!entries)return null;
  // The move projector only removes rows. Equal lengths prove that the
  // positional window's existing members and creation order survived.
  return {entries,retainsBoardWindow:entries.length===previous.length,
    categories:{...categories,generation,counts:{...categories.counts,active:counts.active,saved_active:counts.saved_active},
    entries:categories.entries.map(folder=>({...folder,active_count:totals[folder.id]}))}};
}

// Both products can retain an authenticated page only if the delta supplies
// its metadata and any existing continuation still describes the same window.
export function projectBoardPeerWindow(previous,categories,generation,delta,{category,savedId,trashed,hasContinuation}){
  if(delta?.renames){
    const entries=trashed?previous:projectBoardRenameWindow(previous,delta.renames);
    return entries&&{entries,categories:{...categories,generation},retainsBoardWindow:true};
  }
  if(!delta?.counts)return null;
  const next=projectBoardMovePresentation(previous,categories,category,savedId,generation,delta,trashed);
  return next&&(!hasContinuation||next.retainsBoardWindow)?next:null;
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
    return this.projectRows('rotations',rows,generation);
  }
  projectRows(kind,rows,generation){
    if(this.kind!==kind)return rows;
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
