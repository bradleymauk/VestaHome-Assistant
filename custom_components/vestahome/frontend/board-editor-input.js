import {previewBitAt} from './preview-geometry.js';

export function boardEditingSurface(position) {
  return `<div class="edit"><div class="board" data-draft aria-hidden="true"></div><textarea class="capture" data-input aria-label="Editable preview board. Tap a cell and type. Arrow keys move; Backspace and Delete erase." aria-describedby="${position}" spellcheck="false" autocapitalize="characters" autocomplete="off"></textarea></div>`;
}

export function bindBoardEditorPointer(input, surface) {
  input.onpointerdown=event=>{
    if(event.button!==0)return;
    event.preventDefault();
    input.focus();
    surface.pointer=event.pointerId;
    input.setPointerCapture(event.pointerId);
    surface.select(surface.cellAt(event),event.shiftKey);
  };
  input.onpointermove=event=>{
    if(surface.pointer!==event.pointerId)return;
    if(event.buttons&1)surface.select(surface.cellAt(event),true);
    else surface.pointer=null;
  };
  const end=()=>{surface.pointer=null;};
  input.onpointerup=input.onpointercancel=input.onlostpointercapture=end;
}

export function boardCellAt(board,event,product) {
  return previewBitAt(board.getBoundingClientRect(),event.clientX,event.clientY,product);
}

// Shared shortcuts operate on the active draft's dimensions and edit lifetime.
export function routeBoardEditorKey(event,{draft,edit,supportsHeart,openColors,historyFeedback}) {
  if(event.isComposing)return false;
  const {key,ctrlKey,metaKey,shiftKey,altKey}=event;
  const command=ctrlKey||metaKey;
  const lower=key.toLowerCase();
  const movement={ArrowLeft:-1,ArrowRight:1,ArrowUp:-draft.columns,ArrowDown:draft.columns};
  const end=draft.cellCount-1;
  let operation;
  if(key==='Backspace'||key==='Delete') {
    if(!command&&!shiftKey&&!altKey)operation=()=>draft.erase(key==='Backspace');
  } else if(shiftKey&&!command&&!altKey&&/^[roygbvwkh]$/i.test(key)&&(lower!=='h'||supportsHeart)) {
    operation=()=>draft.type(key,{shift:true,supportsHeart});
  } else if(openColors&&(key==='ContextMenu'||shiftKey&&key==='F10')) {
    event.preventDefault();
    openColors();
    return true;
  } else if(command&&!altKey&&!shiftKey&&lower==='a') {
    operation=()=>{draft.select(0);draft.select(end,true);};
  } else if(key==='Escape') {
    operation=()=>draft.select(Math.min(draft.anchor,end));
  } else if(key==='Home'||key==='End') {
    operation=()=>draft.select(key==='Home'?0:end,shiftKey);
  } else if(Object.hasOwn(movement,key)) {
    operation=()=>draft.move(movement[key],shiftKey);
  } else if(key==='Enter') {
    operation=()=>draft.nextRow();
  } else if(command&&(lower==='z'||lower==='y')) {
    const redo=shiftKey||lower==='y';
    const available=(redo?draft.redoStack:draft.undoStack).length;
    event.preventDefault();
    edit(()=>draft.history(redo));
    if(available)historyFeedback?.(redo);
    return true;
  } else {
    return false;
  }
  event.preventDefault();
  if(operation)edit(operation);
  return true;
}
