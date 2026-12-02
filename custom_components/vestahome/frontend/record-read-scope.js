// Presentation lifetime only. The reader and writer still verify authority,
// generation, visibility and the exact contents of every operation.
export function recordReadCurrent(owner,dialog,admitted=()=>true){
  const {epoch,workspace,client}=owner;
  const generation=client.generation,connection=workspace._hass?.connection,session=owner.librarySession;
  return ()=>epoch===owner.epoch&&workspace===owner.workspace&&client===owner.client&&generation===client.generation&&session===owner.librarySession
    &&connection===workspace._hass?.connection&&isPresentationAttached(owner,dialog)&&admitted();
}

export function isPresentationAttached(owner,dialog){
  return owner.workspace.isConnected!==false&&owner.workspace._hass?.connection?.connected!==false&&dialog?.open!==false;
}

export function canReadLibraryPresentation(owner){
  return (!owner.working&&!owner.client.unresolved)||Boolean(owner.canBrowseSavedMove);
}

export function retainRecordPreview(previous,sameAuthority,stillMatches){
  return previous&&sameAuthority&&stillMatches(previous)?previous:null;
}

export function retainRecordSelection(entries,selected,sameContext){
  return new Set(sameContext?entries.filter(entry=>selected?.has(entry.id)).map(entry=>entry.id):[]);
}
