// Presentation lifetime only. The reader and writer still verify authority,
// generation, visibility and the exact contents of every operation.
export function recordReadCurrent(owner,dialog,admitted=()=>true){
  const {workspace}=owner;
  const currentAuthority=captureBrowserAuthority(workspace._hass),session=owner.librarySession;
  return libraryReadCurrent(owner,()=>workspace===owner.workspace&&session===owner.librarySession
    &&currentAuthority(workspace._hass)&&isPresentationAttached(owner,dialog)&&admitted());
}

export function libraryReadCurrent(owner,admitted){
  const {epoch,client}=owner,generation=client.generation;
  const sameAuthority=captureBrowserAuthority(client.hass);
  return ()=>epoch===owner.epoch&&client===owner.client&&generation===client.generation
    &&sameAuthority(client.hass)&&client.hass?.connection?.connected!==false&&admitted();
}

export function isPresentationAttached(owner,dialog){
  return owner.workspace.isConnected!==false&&owner.workspace._hass?.connection?.connected!==false&&dialog?.open!==false;
}

// Board reads can outlive a tab or expander without losing transport authority.
// Only the view that requested them may adopt their rows or preview.
export function captureBoardView(owner){
  const {workspace,library,view,librarySession,viewTransition,client}=owner;
  const section=owner.recordRotations?.section;
  const navigationRevision=owner.recordRotations?.navigationRevision;
  const rotationActive=owner.rotation?.active;
  const rotationSection=owner.rotation?.rotationsNav?.open;
  const currentAuthority=captureBrowserAuthority(workspace._hass);
  return ()=>workspace===owner.workspace&&library===owner.library&&view===owner.view
    &&librarySession===owner.librarySession&&viewTransition===owner.viewTransition&&client===owner.client
    &&section===owner.recordRotations?.section&&navigationRevision===owner.recordRotations?.navigationRevision
    &&rotationActive===owner.rotation?.active
    &&rotationSection===owner.rotation?.rotationsNav?.open
    &&currentAuthority(workspace._hass)&&isPresentationAttached(owner,library);
}

// Product-scoped originals stay with the client that submitted the command.
// Category writes explicitly use the shared catalog client even from Note.
export function activeLibraryClient(owner){
  return owner.capture?.client??owner.client;
}

export function libraryRecoveryClient(owner){
  const active=activeLibraryClient(owner),catalog=owner.catalogClient??owner.client;
  // An outstanding Board or Rotation never crosses products. Only a shared
  // category operation can require the catalog lane while Note is visible.
  if(active!==catalog&&!active.unresolved&&catalog.unresolved
    &&catalog.pending?.reviewScope==='boardCategories'&&active.actor===catalog.actor
    &&active.originalCollection===catalog.originalCollection)return catalog;
  return active;
}

export function canReadLibraryPresentation(owner){
  return !libraryWriteBlocked(owner)||Boolean(owner.canBrowseSavedMove);
}

// Category selection reads have no mutation slot. An unresolved original still
// pauses a new bulk selection, while a verified move can keep browsing alive.
export function canReadLibraryBoardSelection(owner){
  return !activeLibraryClient(owner).unresolved&&canReadLibraryPresentation(owner);
}

// These are UI rules. The action still owns exact target and authority checks.
export function canUseVerifiedLibraryContent(owner,ready,canDefer=false){
  return Boolean(ready&&(!libraryWriteBlocked(owner)||canDefer&&owner.canBrowseSavedMove));
}

export function canEditLocalLibraryDraft(owner,draftReady){
  return Boolean(draftReady&&canReadLibraryPresentation(owner));
}

export function libraryWriteBlocked(owner){
  return Boolean(owner.working||libraryRecoveryClient(owner).unresolved);
}

export function libraryReadFailure(code){
  if(code==='owned_cancelled')return 'retired';
  if(['unauthorized','connected_unauthorized','connected_policy_changed','library_session_changed','stale_policy','stale_collection'].includes(code))
    return 'authority';
  if(['stale_page','stale_generation','library_busy'].includes(code))return 'retry';
  if(['library_unavailable','library_not_ready','library_closed'].includes(code))return 'unavailable';
  return 'failed';
}

// A page can be overtaken by ordinary commits without losing display authority.
export function compareLibraryProjection(policy,{closing=policy,pages=[],product=null}={}){
  if(closing.collection!==policy.collection||closing.policy_revision!==policy.policy_revision)return 'authority';
  if(pages.some(page=>[page?.cursor_collection,page?.next_cursor?.collection_id,page?.previous_cursor?.collection_id]
    .some(collection=>collection!==undefined&&collection!==policy.collection)))return 'authority';
  if(product&&pages.some(page=>(page?.product??'Flagship')!==product))return 'stale';
  if(product&&pages.some(page=>(product!=='Flagship'||page.policy_revision!==undefined)
    &&page.policy_revision!==policy.policy_revision))return 'authority';
  return closing.generation===policy.generation&&pages.every(page=>page?.generation===policy.generation)?'current':'stale';
}

export function retainRecordPreview(previous,sameAuthority,stillMatches){
  return previous&&sameAuthority&&stillMatches(previous)?previous:null;
}

// A speculative frame cannot repaint a retired tile or change an action's outcome.
export async function publishLibraryBoardFrame(current,read,publish,failed){
  if(!current())return;
  try{
    const frame=await read();
    if(current()&&frame)publish(frame);
  }catch(error){
    if(current())await failed?.(error);
  }
}

export function retainRecordSelection(entries,selected,sameContext){
  return new Set(sameContext?entries.filter(entry=>selected?.has(entry.id)).map(entry=>entry.id):[]);
}
export function sameBrowserAuthority(before,after){
  return before?.connection===after?.connection&&before?.user?.id===after?.user?.id
    &&before?.user?.is_admin===after?.user?.is_admin;
}

export function captureBrowserAuthority(hass){
  const connection=hass?.connection,id=hass?.user?.id,admin=hass?.user?.is_admin;
  return next=>connection===next?.connection&&id===next?.user?.id&&admin===next?.user?.is_admin;
}
