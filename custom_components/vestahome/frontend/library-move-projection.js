import {sortLibraryRecordDates} from './library-record-rotation-reader.js';

// A classified generation is useful for presentation only. It must never
// stand in for the live policy or record proof required by a write.
const stamp=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
export function onlyLibraryMovesSince(policy,kind,generation){
  const floor=policy?.move_floors?.[kind],head=policy?.generation;
  return stamp(floor)&&stamp(head)&&stamp(generation)&&BigInt(floor)<=BigInt(generation)&&BigInt(generation)<BigInt(head);
}

const moveFloors={
  Flagship:{boards:'boards',rotations:'rotations',renames:'board_renames',edits:'board_edits',changes:'rotation_changes'},
  Note:{boards:'notes',rotations:'note_rotations',renames:'note_renames',edits:'note_edits',changes:'note_rotation_changes'},
};
export const libraryMoveFloor=(product,kind)=>moveFloors[product??'Flagship']?.[kind];

// A Rotation move anywhere leaves Board frames intact. Board moves need
// fresh point evidence even when a product's page might be unaffected.
export function previewPolicyAllowsProgress(policy,generation,{freshPoint=false}={}){
  return policy.generation===generation||Object.values(moveFloors).some(floors=>
    onlyLibraryMovesSince(policy,floors.rotations,generation)||freshPoint&&onlyLibraryMovesSince(policy,floors.boards,generation));
}

function matchesPeerDelta(delta,base,policy){
  return delta?.format===1&&delta.collection===policy.collection
    &&delta.policy_revision===policy.policy_revision&&delta.base_generation===base
    &&delta.generation===policy.generation&&delta.category_order===null&&delta.categories===undefined;
}

// A committed edit can retain a frame only when the receipt proves the exact
// reviewed row and this same authority has observed the next generation.
export function verifiedSavedBoardEdit(result,base,policy,prior,expected,product){
  const delta=result?.delta,reference=result?.references?.[0];
  if(!prior||prior.is_original===true||result?.status!=='committed'||result.affected!=null
    ||result.references?.length!==1||!matchesPeerDelta(delta,base,policy)||result.generation!==policy.generation
    ||peerGenerationGap(policy,base)!==1n||Object.keys(delta).length!==7
    ||!Array.isArray(delta.entries)||delta.entries.length!==1)return null;
  const [row]=delta.entries;
  if(!row||row.id!==prior.id||row.id!==reference.id||!stamp(prior.revision)||!stamp(row.revision)
    ||row.revision!==reference.revision||BigInt(row.revision)!==BigInt(prior.revision)+1n
    ||row.name!==expected.name||row.category_id!==expected.category||row.device_type!==product
    ||row.is_original!==false||row.trashed!==false||row.frame_unchanged!==true||Object.hasOwn(row,'message'))return null;
  return row;
}

export function peerGenerationGap(policy,base){
  if(!stamp(policy?.generation)||!stamp(base))return 0n;
  return BigInt(policy.generation)-BigInt(base);
}

function scopedDelta(delta,base,policy,note,fields){
  return matchesPeerDelta(delta,base,policy)&&delta.product===(note?'Note':undefined)
    &&(!fields||Object.keys(delta).length===fields+Number(note)&&Array.isArray(delta.entries)&&!delta.entries.length);
}

export function verifiedRotationPeerRows(delta,base,policy,{note=false}={}){
  const gap=peerGenerationGap(policy,base);
  if(gap<1n||gap>128n||!scopedDelta(delta,base,policy,note,9)
    ||!Array.isArray(delta.rotations)||!Array.isArray(delta.rotation_categories))return null;
  const {rotations,rotation_categories:categories}=delta;
  if(!rotations.length&&!categories.length||rotations.length+categories.length>32||categories.length>gap)return null;
  const identities=new Set();
  for(const row of [...rotations,...categories]){
    if(typeof row?.id!=='string'||!stamp(row.revision)||row.revision==='0'||identities.has(row.id))return null;
    identities.add(row.id);
  }
  return {rotations,categories};
}

export function verifiedBoardRenameRows(delta,base,policy,{note=false}={}){
  if(!scopedDelta(delta,base,policy,note,8)||!Array.isArray(delta.board_renames))return null;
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

export function verifiedBoardEditRows(delta,base,policy,{note=false}={}){
  if(!scopedDelta(delta,base,policy,note,9)||!Array.isArray(delta.board_edits))return null;
  const gap=peerGenerationGap(policy,base),rows=delta.board_edits;
  if(gap<1n||gap>128n||rows.length>32||rows.length>gap)return null;
  const seen=new Set(),positions=new Set();
  for(const row of rows){
    if(typeof row?.id!=='string'||typeof row.category_id!=='string'||!stamp(row.revision)||row.revision==='0'
      ||row.trashed!==false||typeof row.name!=='string'||Object.keys(row).length!==8||seen.has(row.id)
      ||typeof row.captured_utc!=='string'||!Number.isFinite(Date.parse(row.captured_utc))
      ||!Number.isSafeInteger(row.position)||row.position<0||positions.has(row.position)
      ||!Array.isArray(row.tags)||row.tags.length>5||row.tags.some(tag=>typeof tag!=='string'||tag.length===0))return null;
    seen.add(row.id);positions.add(row.position);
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
  if(!scopedDelta(delta,base,policy,note)||delta.board_renames!==undefined)return null;
  if(!Array.isArray(delta.entries)||kind==='rotations'&&delta.entries.length
    ||kind==='boards'&&delta.rotations!==undefined)return null;
  const compact=delta.moves;
  if((note||withCounts)&&!compact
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
// Only verified intervals preserving membership and order may advance these
// anchors. A stale cursor invalidates the entire retained set, including Back.
export function rebaseBoardCursors(cursors,base,generation,scope){
  if(cursors.some(cursor=>cursor&&(cursor.generation!==base.generation||cursor.collection_id!==base.collection
    ||!sameBoardCursor(cursor,scope))))return null;
  return cursors.map(cursor=>cursor?{...cursor,generation}:null);
}

const pageCursorKeys=['itemCursor','itemPrevious','itemNext','itemPageAnchor'];

// Normalize the wire defaults once. Every connected cursor identifies a
// product, even when the request omits it.
export function boardPageQuery({product,catalog},{users_only,recent,category_id,trashed}){
  const note=product==='Note';
  const usersOnly=users_only??note;
  const prefix=usersOnly?'catalog-user-':'catalog-';
  return {note,usersOnly,catalog:note?!usersOnly:catalog,cursor(items){
    const kind=items?(recent?'items-recent':'items'):'categories';
    return [prefix+kind,items?category_id??null:null,items&&Boolean(trashed),
      product??'Flagship'];
  }};
}

export const boardCursorScope=(client,options)=>boardPageQuery(client,options).cursor(true);

export function sameBoardCursor(cursor,expected){
  return Array.isArray(cursor.scope)&&cursor.scope.length===expected.length&&expected.every((value,i)=>value===cursor.scope[i]);
}

// Capture the actual presentation before a closing policy read. A matching
// generation alone cannot distinguish two page requests for the same category.
export function captureBoardPage(panel,base,{gallery,records=false,complete=false}){
  const {client,pageScope:scope,categoryPage:rail,rotationBlank:blank,view}=panel;
  if(!scope?.authority||gallery&&view!=='boards'||!gallery&&!records
    ||Boolean(scope.trashed)!==(view==='deleted')||Boolean(scope.recent)!==records
    ||Boolean(scope.users_only)!==(view==='saved')
    ||scope.generation!==base.generation||rail?.generation!==base.generation
    ||scope.authority.collection!==base.collection||scope.authority.policy_revision!==base.policyRevision
    ||gallery&&blank&&blank.generation!==base.generation)return null;
  const read=()=>pageCursorKeys.map(key=>panel[key]);
  const captured=read();
  if(complete&&captured.some(Boolean))return null;
  const cursorScope=boardCursorScope(client,scope);
  return (generation,entries=rail.entries)=>{
    if(panel.view!==view||panel.client!==client||panel.pageScope!==scope||panel.categoryPage!==rail
      ||gallery&&panel.rotationBlank!==blank)return false;
    const current=read();
    if(current.length!==captured.length||current.some((cursor,i)=>cursor!==captured[i]))return false;
    const rebased=rebaseBoardCursors(captured,base,generation,cursorScope);
    if(!rebased)return false;
    panel.pageScope={...scope,generation};
    panel.categoryPage={...rail,entries,generation};
    for(const [index,cursor] of rebased.entries())if(cursor)panel[pageCursorKeys[index]]=cursor;
    if(panel.thumbnailScope===scope)panel.thumbnailScope=panel.pageScope;
    if(gallery){
      if(blank)panel.rotationBlank={...blank,generation};
      if(panel.boardFramesPending===scope)panel.boardFramesPending=panel.pageScope;
      if(panel.boardFrameRead?.scope===scope)panel.boardFrameRead.scope=panel.pageScope;
    }
    return true;
  };
}

// Recaptured edits can change ordering. Only a complete Saved window has
// enough information to apply the new timestamp and membership locally.
export function projectSavedBoardMetadataWindow(rows,categories,category,savedId,prior,entry,generation){
  if(categories.next_cursor)return null;
  const byId=new Map(categories.entries.map(folder=>[folder.id,folder]));
  const count=row=>typeof row?.active_count==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(row.active_count)
    ?BigInt(row.active_count):null;
  const source=count(byId.get(prior.category_id)),destination=count(byId.get(entry.category_id));
  const total=category?count(byId.get(category)):count({active_count:categories.counts?.active});
  if(source===null||source<1n||destination===null||total!==BigInt(rows.length))return null;
  const moved=prior.category_id!==entry.category_id;
  const entries=moved?categories.entries.map(folder=>folder.id===prior.category_id
    ?{...folder,active_count:String(source-1n)}:folder.id===entry.category_id
      ?{...folder,active_count:String(destination+1n)}:folder):categories.entries;
  const counts={...categories.counts},saved=entries.find(folder=>folder.id===savedId);
  if(saved&&Object.hasOwn(counts,'saved_active'))counts.saved_active=saved.active_count;
  const next={...prior,name:entry.name,revision:entry.revision,category_id:entry.category_id,
    category_name:byId.get(entry.category_id).name,captured_utc:entry.captured_utc};
  return {rows:sortLibraryRecordDates(rows.map(row=>row===prior?next:row)
    .filter(row=>!category||row.category_id===category),'captured_utc'),
    categories:{...categories,generation,entries,counts}};
}

export function projectBoardPeerWindow(previous,categories,generation,delta,{category,savedId,trashed,hasContinuation}){
  if(delta?.renames){
    const entries=trashed?previous:projectBoardRenameWindow(previous,delta.renames);
    return entries&&{entries,categories:{...categories,generation},retainsBoardWindow:true};
  }
  if(!delta?.counts)return null;
  if(delta.edits){
    if(trashed)return {entries:previous,categories:{...categories,generation},retainsBoardWindow:true};
    if(categories.counts.active!==delta.counts.active)return null;
    const byId=new Map(previous.map(row=>[row.id,row]));
    // A recaptured Board may jump over a cursor. Let the scoped read supply
    // the new anchors instead of carrying obsolete page positions forward.
    if(delta.edits.some(edit=>{
      const row=byId.get(edit.id);
      return row?edit.captured_utc!==row.captured_utc:!category||edit.category_id===category;
    }))return null;
    const moves=delta.edits.map(({id,category_id,revision})=>({id,category_id,revision}));
    const next=projectBoardMovePresentation(previous,categories,category,savedId,generation,{rows:moves,counts:delta.counts},false);
    if(!next||hasContinuation&&!next.retainsBoardWindow)return null;
    const edits=new Map(delta.edits.map(edit=>[edit.id,edit]));
    return {...next,entries:next.entries.map(row=>{
      const edit=edits.get(row.id);
      return edit?{...row,name:edit.name,tags:edit.tags}:row;
    })};
  }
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

// A verified move changes only membership and revision. Reuse the admitted
// metadata, including ownership, rather than trusting an optional wire delta.
// A partial destination has no proof of the arriving row's sort position.
export function projectSavedBoardMove(boards,scope,receipt,journal,moved,destination){
  const page=boards.pageScope,categories=boards.categoryPage;
  if(page?.generation!==scope.generation||page.authority?.collection!==scope.collection||
    page.authority.policy_revision!==scope.policyRevision||categories?.generation!==scope.generation)return null;
  const baseline=new Map(categories.entries.map(row=>[row.id,row.active_count]));
  if(boards.savedId&&!baseline.has(boards.savedId))baseline.set(boards.savedId,categories.counts?.saved_active);
  if(categories.next_cursor||!stamp(baseline.get(moved.category_id))||baseline.get(moved.category_id)==='0'
    ||!stamp(baseline.get(destination)))return null;
  // A held row render can lag several receipts. Advance this page by exactly
  // one receipt without including later journal entries in its counts.
  const counts=journal.counts('boards',scope.generation,baseline,receipt.generation);
  const next={...categories,generation:receipt.generation,
    entries:categories.entries.map(row=>({...row,active_count:counts.get(row.id)}))};
  if(categories.counts&&counts.has(boards.savedId))
    next.counts={...categories.counts,saved_active:counts.get(boards.savedId)};
  const previous=boards.pageEntries,category=page.category_id;
  const prior=previous.find(row=>row.id===moved.id);
  const complete=boards.completeBoardWindow;
  const label=categories.entries.find(row=>row.id===destination)?.name??(destination===boards.savedId?'Saved':null);
  const current=prior??moved;
  if(prior&&(prior.revision!==moved.revision||prior.category_id!==moved.category_id))return null;
  const updated=projectPeerBoardMove(current,{...receipt.references[0],category_id:destination});
  if(!updated)return null;
  const row={...updated,category_name:label};
  let entries=previous;
  if(prior)entries=category&&category!==destination?previous.filter(entry=>entry!==prior)
    :previous.map(entry=>entry===prior?row:entry);
  else if(category===destination){
    if(!complete||baseline.get(destination)!==String(previous.length))return null;
    entries=sortLibraryRecordDates([...previous,row],'captured_utc');
  }else if(!category||category===moved.category_id)return null;
  return {previous,entries,categories:next,complete};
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
  counts(kind,generation,baseline,through=null){
    if(kind!==this.kind||generation==null)return null;
    const counts=new Map(baseline);
    for(const {prior,destination,generation:revision}of this.receipts.values()){
      if(BigInt(revision)<=BigInt(generation)||through!==null&&BigInt(revision)>BigInt(through))continue;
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
