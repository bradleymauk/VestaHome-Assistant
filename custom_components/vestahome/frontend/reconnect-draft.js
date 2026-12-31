import {Draft} from './editor.js';
import {captureBrowserAuthority} from './record-read-scope.js';

// Home Assistant can replace the panel while it registers integrations again.
// A document handoff is separate from the live, roster-bound editor cache.
const handoffs=new WeakMap();
const RETENTION_MS=5*60*1000;

function scope(workspace){
  const location=workspace.ownerDocument?.defaultView?.location,user=workspace.hass?.user;
  return location?.pathname==='/vestahome'&&user?.is_admin===true&&user.id&&workspace.hass.connection
    ?{authority:captureBrowserAuthority(workspace.hass),search:location.search}:null;
}

// A rename changes presentation only. The same entry routed through another
// shared binding, authority, product or delivery must not inherit its edits.
export function draftBinding(target){
  return target?.entry_id&&JSON.stringify([target.entry_id,target.product??'Flagship',
    Boolean(target.virtual),target.shared_board??null,target.publication_mode??null]);
}

export class EditorDrafts {
  constructor(getHass,unbound=null){
    this.getHass=getHass;
    this.entries=new Map();
    this.unbound=unbound;
  }

  clear(){
    this.entries.clear();
    this.unbound=null;
  }

  current(target){
    const entry=this.entries.get(target.entry_id);
    return entry&&entry.key===draftBinding(target)&&entry.authority(this.getHass())?entry.draft:null;
  }

  select(target,glyphs){
    const current=this.current(target);
    if(current)return current;
    const key=draftBinding(target),hass=this.getHass();
    // A draft typed before initial discovery can attach to its first board.
    // Never use a bound draft as the starting point for a different target.
    const first=key&&this.unbound?.product===(target.product??'Flagship');
    const draft=first?this.unbound:new Draft(glyphs,target.product);
    if(first)this.unbound=null;
    if(key)this.entries.set(target.entry_id,{key,draft,authority:captureBrowserAuthority(hass)});
    return draft;
  }

}

// Invalidate active and waiting drafts together when a verified roster changes.
export function reconcileEditorDrafts(workspace,targets){
  const visible=new Set(targets.map(draftBinding));
  for(const [id,entry] of workspace.editorDrafts?.entries??[])
    if(!visible.has(entry.key)||!entry.authority(workspace.hass))workspace.editorDrafts.entries.delete(id);
  const retained=handoffs.get(workspace.ownerDocument);
  if(!retained)return;
  for(const [id,entry] of retained.edits)
    if(!visible.has(entry.key))retained.edits.delete(id);
  if(!retained.edits.size||!retained.authority(workspace.hass))discardReconnectDraft(workspace);
}

function snapshot(draft){
  if(!draft?.revision&&!draft?.savedBoardSource)return null;
  return {revision:draft.revision,product:draft.product,source:draft.savedBoardSource,state:draft.snapshot(),
    undo:structuredClone(draft.undoStack),redo:structuredClone(draft.redoStack)};
}

function restore(draft,saved,values){
  if(!saved||!draft||draft.revision||draft.savedBoardSource||draft.product!==saved.product
    ||![saved.state,...saved.undo,...saved.redo].every(edit=>edit.cells.length===draft.cellCount
      &&edit.cells.every(value=>values.has(value))))return;
  const {revision,source}=saved;
  Object.assign(draft,saved.state,{revision,undoStack:saved.undo,redoStack:saved.redo,
    saved:source?{source,revision}:null});
}

export function retainReconnectDraft(workspace){
  const owner=scope(workspace),document=workspace.ownerDocument;
  const reconnecting=workspace.session.reconnecting||workspace.workspaceFailure==='reconnecting'||workspace.hass?.connection?.connected===false;
  discardReconnectDraft(workspace);
  if(!owner||!reconnecting||!workspace.editorDrafts)return;
  const edits=new Map();
  for(const [id,{key,draft,authority}] of workspace.editorDrafts.entries){
    const saved=authority(workspace.hass)&&snapshot(draft);
    if(saved)edits.set(id,{key,saved});
  }
  if(!edits.size)return;
  const retained={...owner,edits,expires:Date.now()+RETENTION_MS};
  retained.timer=setTimeout(()=>{if(handoffs.get(document)===retained)handoffs.delete(document);},RETENTION_MS);
  handoffs.set(document,retained);
}

export function discardReconnectDraft(workspace){
  const document=workspace.ownerDocument,retained=handoffs.get(document);
  if(retained){clearTimeout(retained.timer);handoffs.delete(document);}
}

// Only consume the matching edit once the selected target has been verified.
// The roster can arrive before a virtual target's visibility is known.
export function restoreReconnectDraft(workspace,target,values){
  const retained=handoffs.get(workspace.ownerDocument);
  if(!retained)return;
  const owner=scope(workspace);
  if(!owner||!retained.authority(workspace.hass)||retained.search!==owner.search||Date.now()>=retained.expires)
    return discardReconnectDraft(workspace);
  if(!target||workspace.hass.connection.connected===false)return;
  const entry=workspace.editorDrafts.entries.get(target.entry_id);
  const key=draftBinding(target);
  if(!entry||entry.draft!==workspace.draft||entry.key!==key||!entry.authority(workspace.hass))return;
  const edit=retained.edits.get(target.entry_id);
  retained.edits.delete(target.entry_id);
  if(!retained.edits.size)discardReconnectDraft(workspace);
  if(edit?.key===key)restore(entry.draft,edit.saved,values);
}
