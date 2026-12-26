// Home Assistant can replace its panel element while Core registers panels
// again. Keep only the committed Playground edit in the current document.
const drafts=new WeakMap();
const RETENTION_MS=5*60*1000;

function scope(workspace){
  const location=workspace.ownerDocument?.defaultView?.location,user=workspace.hass?.user;
  return location?.pathname==='/vestahome'&&user?.is_admin===true&&user.id
    ?{user:user.id,search:location.search}:null;
}

function snapshot(draft){
  if(!draft?.revision)return null;
  return {revision:draft.revision,product:draft.product,source:draft.savedBoardSource,state:draft.snapshot(),
    undo:structuredClone(draft.undoStack),redo:structuredClone(draft.redoStack)};
}

function restore(draft,saved,values){
  if(!saved||!draft||draft.revision||draft.product!==saved.product
    ||![saved.state,...saved.undo,...saved.redo].every(edit=>edit.cells.length===draft.cellCount
      &&edit.cells.every(value=>values.has(value))))return;
  const {revision,source}=saved;
  Object.assign(draft,saved.state,{revision,undoStack:saved.undo,redoStack:saved.redo,
    saved:source?{source,revision}:null});
}

export function retainReconnectDraft(workspace){
  const owner=scope(workspace),document=workspace.ownerDocument;
  const reconnecting=workspace.session.reconnecting||workspace.workspaceFailure==='reconnecting'||workspace.hass?.connection?.connected===false;
  if(!owner||!reconnecting)return;
  const flagship=snapshot(workspace.flagshipDraft??workspace.draft);
  const note=snapshot(workspace.notePlayground?.virtualDraft);
  if(!flagship&&!note)return;
  const previous=drafts.get(document);
  if(previous)clearTimeout(previous.timer);
  const retained={...owner,flagship,note};
  retained.timer=setTimeout(()=>{if(drafts.get(document)===retained)drafts.delete(document);},RETENTION_MS);
  drafts.set(document,retained);
}

export function restoreReconnectDraft(workspace){
  const document=workspace.ownerDocument,retained=drafts.get(document);
  if(!retained||!workspace.capabilities)return;
  const owner=scope(workspace);
  if(owner?.user===retained.user&&owner.search===retained.search
    &&!workspace.capabilities.boards.length&&!workspace.notePlayground?.available)return;
  drafts.delete(document);clearTimeout(retained.timer);
  if(owner?.user!==retained.user||owner.search!==retained.search)return;
  if(workspace.capabilities.boards.length)
    restore(workspace.flagshipDraft??workspace.draft,retained.flagship,workspace.values);
  // A physical Note draft is tied to the existing authority and board binding.
  // Never adopt it as a virtual edit when Home Assistant recreates the panel.
  const note=workspace.notePlayground;
  if(note?.available)restore(note.virtualDraft,retained.note,note.values);
}
