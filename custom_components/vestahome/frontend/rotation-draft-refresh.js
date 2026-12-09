import {libraryError} from './library-client.js';
import {ROTATION_LABELS} from './board-labels.js';

const content=editor=>JSON.stringify({entries:JSON.parse(editor.draftSnapshot()).entries});

// Call only after the original deletion receipt is verified. Detach the exact
// saved revision, not the editable draft; refresh still admits every source.
export function detachDeletedRotationDraft(editor,targets){
  const saved=editor?.saved;
  if(!saved||!targets.some(row=>row.id===saved.id&&row.revision===saved.revision))return false;
  editor.saved=null;if(editor.savedSelect.value===saved.id)editor.savedSelect.value='';
  return true;
}

// One read-only refresh borrows the editor's existing draft. No copied payload
// store, write, retry or execution state is introduced. Hidden content is only
// revealed after every distinct source and the enclosing authority are current.
export class RotationDraftRefresh{
  constructor(editor){this.editor=editor;}
  begin({retainPixels=false}={}){
    const editor=this.editor,capture={epoch:editor.epoch,content:content(editor),saved:editor.saved,category:editor.navigation.selected,selection:editor.savedSelect.value,scroll:editor.browser.host.querySelector('.rotation-browser-rows')?.scrollTop||0};
    editor.refreshPending=true;editor.refreshRetained=retainPixels;editor.categories?.cancel(false);if(!retainPixels){editor.browser.clear();editor.navigation.clear();editor.carousel.host.replaceChildren();}editor.sync();return capture;
  }
  current(capture,check){check();if(capture.epoch!==this.editor.epoch||capture.content!==content(this.editor)||capture.saved!==this.editor.saved)throw libraryError('owned_cancelled');}
  hasReferences(capture){
    const editor=this.editor;
    return Boolean(capture.saved||editor.entries.length||editor.cleanDraft&&JSON.parse(editor.cleanDraft).entries.length);
  }
  async validate(capture,policy,check){
    const editor=this.editor,client=editor.client??editor.owner.client;
    const current=()=>this.current(capture,check);
    current();
    // The dirty baseline can still contain an occurrence removed from the
    // current draft. Validate it too before retaining any captured pixels.
    const baseline=editor.cleanDraft==null?[]:JSON.parse(editor.cleanDraft).entries,original=capture.saved?.definition?.entries||[];
    if(!Array.isArray(baseline)||!Array.isArray(original)||[editor.entries,baseline,original].some(entries=>entries.length>120))throw libraryError('invalid_library_response');
    const identities=new Set([...editor.entries,...baseline,...original].map(entry=>entry.board));
    for(const identity of identities){await client.validateRotationSource(identity,current);current();}
    if(capture.saved){
      const value=await client.readRequest({version:2,op:'rotation_metadata',collection:policy.collection,identity:capture.saved.id},current);current();
      if(value?.id!==capture.saved.id||typeof value.revision!=='string'||!/^[1-9][0-9]{0,18}$/.test(value.revision)||BigInt(value.revision)>=2n**63n||typeof value.private!=='boolean'||value.ownership?.private!==value.private||typeof value.trashed!=='boolean'||typeof value.can_edit!=='boolean')throw libraryError('invalid_library_response');
      if(value.trashed)throw libraryError('connected_unauthorized');
      capture.detach=value.revision!==capture.saved.revision||!value.can_edit;
    }
    editor.navigation.selected=capture.category;
  }
  commit(capture,check){
    const editor=this.editor;this.current(capture,check);
    if(capture.detach){editor.saved=null;editor.cleanDraft=null;(editor.notice??editor.host).querySelector('[data-rotation-status]').textContent=ROTATION_LABELS.RotationDraftRecordChanged;}
    if(editor.navigation.items.some(row=>row.id===capture.selection))editor.savedSelect.value=capture.selection;
    const rows=editor.browser.host.querySelector('.rotation-browser-rows');if(rows)rows.scrollTop=capture.scroll;
    editor.refreshPending=false;editor.refreshRetained=false;editor.render();
  }
}
