// Home Assistant can replace its panel element while Core registers panels
// again. Keep only the committed Playground edit in the current document.
const drafts=new WeakMap();
const RETENTION_MS=5*60*1000;

function scope(workspace){
  const location=workspace.ownerDocument?.defaultView?.location,user=workspace.hass?.user;
  return location?.pathname==='/vestahome'&&user?.is_admin===true&&user.id
    ?{user:user.id,search:location.search}:null;
}

export function retainReconnectDraft(workspace){
  const owner=scope(workspace),draft=workspace.flagshipDraft??workspace.draft,document=workspace.ownerDocument;
  const reconnecting=workspace.session.reconnecting||workspace.workspaceFailure==='reconnecting'||workspace.hass?.connection?.connected===false;
  if(!owner||!draft?.revision||!reconnecting)return;
  const previous=drafts.get(document);
  if(previous)clearTimeout(previous.timer);
  const retained={...owner,revision:draft.revision,state:draft.snapshot(),
    undo:structuredClone(draft.undoStack),redo:structuredClone(draft.redoStack)};
  retained.timer=setTimeout(()=>{if(drafts.get(document)===retained)drafts.delete(document);},RETENTION_MS);
  drafts.set(document,retained);
}

export function restoreReconnectDraft(workspace){
  const document=workspace.ownerDocument,retained=drafts.get(document);
  if(!retained||!workspace.capabilities?.boards.length)return;
  drafts.delete(document);clearTimeout(retained.timer);
  const owner=scope(workspace),draft=workspace.draft;
  if(owner?.user!==retained.user||owner.search!==retained.search||draft.revision
    ||![retained.state,...retained.undo,...retained.redo].every(entry=>entry.cells.every(value=>workspace.values.has(value))))return;
  Object.assign(draft,retained.state,{revision:retained.revision,undoStack:retained.undo,redoStack:retained.redo});
}
