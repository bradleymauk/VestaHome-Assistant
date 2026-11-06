import {ROTATION_LABELS} from './board-labels.js';
import {buttonFamily} from './button-families.js';
import {LibraryContextMenu} from './library-context-menu.js';
import {LIBRARY_SAVE_ICON} from './library-icons.js';
import {libraryDragPreview} from './library-layout.js';

const COLOR_FIELD='b34fa6e0-4d76-4fcb-9f82-51dad74b0001';
// Rehost product controls rather than duplicating timing, publication or state.
export class RotationComposerLayout{
  constructor(editor){
    this.editor=editor;const q=selector=>editor.host.querySelector(selector),carousel=q('[data-rotation-items]');
    this.empty=document.createElement('p');this.empty.className='rotation-empty text-secondary';this.empty.textContent=ROTATION_LABELS.RotationEmpty;
    this.emptyCarousel=document.createElement('div');this.emptyCarousel.className='rotation-empty-carousel';this.emptyCarousel.setAttribute('role','group');this.emptyCarousel.setAttribute('aria-label','Empty rotation carousel. Drag boards here.');this.emptyCarousel.append(this.empty);
    const caption=document.createElement('p');caption.className='rotation-preview-caption text-secondary';caption.textContent=ROTATION_LABELS.RotationPreview;carousel.after(caption);
    this.minimum=document.createElement('p');this.minimum.className='rotation-minimum text-secondary';this.minimum.setAttribute('role','status');
    const footer=document.createElement('div'),timing=document.createElement('div'),actions=document.createElement('div');footer.className='rotation-draft-footer';timing.className='rotation-timing-group';actions.className='rotation-save-actions';
    timing.append(q('[data-frequency]').closest('label'),q('[data-duration]').closest('label'));footer.append(editor.target.parentElement,timing,q('[data-publication]'),actions);
    for(const name of ['name','rotation-category'])q('[data-'+name+']').closest('label').hidden=true;
    const save=q('[data-save]'),old=save.parentElement;save.innerHTML=LIBRARY_SAVE_ICON;save.setAttribute('aria-label',ROTATION_LABELS.SaveRotationHeading);save.title=ROTATION_LABELS.SaveRotationHeading;actions.append(buttonFamily(save,'Icon'));q('[data-new]').hidden=true;q('[data-rotation-delete]').hidden=true;old.hidden=true;
    for(const name of ['left','right','remove'])q('[data-'+name+']').hidden=true;
    const add=q('[data-add]');add.textContent='⌄';add.setAttribute('aria-label',ROTATION_LABELS.AddOccurrence);add.title=ROTATION_LABELS.AddOccurrence;buttonFamily(add,'Icon');add.parentElement.classList.add('rotation-add-action');
    // Keep the publication controls outside the scrolling draft rather than
    // painting a sticky footer over its carousel and transition editor.
    const body=document.createElement('div'),preview=document.createElement('div');body.className='rotation-draft-body';preview.className='rotation-draft-preview';
    preview.append(carousel,caption,q('[data-transition]'));body.append(add.parentElement,preview,...[...editor.host.children].filter(child=>child!==add.parentElement&&child!==preview));
    // The empty draft already explains the minimum. Keep action guidance in
    // disabled-action tooltips, outside the scrolling/overlapping layout.
    this.minimum.hidden=true;this.minimum.className='sr-only';this.minimum.id='rotation-minimum-help';
    editor.host.replaceChildren(body,this.minimum);this.footer=footer;footer.hidden=true;const libraryFooter=editor.owner.library.querySelector('footer');libraryFooter.insertBefore(footer,libraryFooter.firstChild);
    const dialog=document.createElement('dialog'),choices=document.createElement('div');dialog.className='library-context';choices.setAttribute('role','menu');dialog.append(choices);editor.owner.workspace.shadowRoot.append(dialog);
    this.menu=new LibraryContextMenu({dialog,choices,surface:editor.owner.library,canRestore:()=>editor.active,viewport:()=>editor.owner.workspace.ownerDocument.defaultView,active:()=>editor.owner.workspace.shadowRoot.activeElement,choose:action=>{const target=this.menu.target;this.menu.close(false);if(!target||target.epoch!==editor.epoch||this.blocked())return;if(action==='add')return editor.add(target.id);if(action==='remove')editor.removeOccurrence(target.id);}});
    const source=event=>{if(!editor.boardsNav.open)return null;const row=event.target.closest('[data-item]');return row&&editor.owner.pageEntries?.some(item=>item.id===row.dataset.item)&&row.dataset.item!==COLOR_FIELD?{row,id:row.dataset.item,kind:'source'}:null;};
    const destination=event=>{const row=event.target.closest('[data-occurrence]');return row&&carousel.contains(row)&&editor.entries.some(entry=>entry.id===row.dataset.occurrence)?{row,id:row.dataset.occurrence,kind:'occurrence'}:null;};
    editor.owner.library.addEventListener('contextmenu',event=>{if(this.blocked())return;const target=destination(event)||source(event);if(!target)return;event.preventDefault();event.stopPropagation();this.menu.show({...target,epoch:editor.epoch},[{action:target.kind==='source'?'add':'remove',label:target.kind==='source'?ROTATION_LABELS.AddOccurrence:ROTATION_LABELS.RemoveOccurrence}],event)?.focus();},true);
    editor.owner.library.addEventListener('dblclick',event=>{if(this.blocked())return;const target=destination(event)||source(event);if(!target)return;event.preventDefault();event.stopPropagation();if(target.kind==='source')return editor.add(target.id);editor.removeOccurrence(target.id);},true);
    carousel.addEventListener('keydown',event=>{if(this.blocked()||event.isComposing||event.repeat||event.ctrlKey||event.metaKey||event.shiftKey)return;const target=destination(event);if(!target)return;if(event.key==='Delete'){event.preventDefault();event.stopPropagation();editor.removeOccurrence(target.id);}else if(event.altKey&&['ArrowLeft','ArrowRight'].includes(event.key)){event.preventDefault();event.stopPropagation();editor.moveOccurrence(target.id,event.key==='ArrowLeft'?-1:1);}},true);
    this.installDrag();
  }
  clearDrag(){const editor=this.editor;editor.dragPreview?.();editor.dragPreview=null;editor.dragOccurrence=editor.dragSource=null;this.clearDrop();}
  clearDrop(){for(const row of this.editor.carousel.host.querySelectorAll('[data-drop-position]'))delete row.dataset.dropPosition;delete this.editor.host.dataset.rotationDraftDrop;}
  installDrag(){
    const editor=this.editor;
    editor.carousel.host.ondragstart=event=>{
      const row=event.target.closest('[data-occurrence]');if(this.blocked()||!row||!event.dataTransfer)return;
      event.stopPropagation();this.clearDrag();editor.dragOccurrence=row.dataset.occurrence;event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/vestahome-occurrence',editor.scope+':'+editor.dragOccurrence);editor.dragPreview=libraryDragPreview(row,event);
    };
    editor.host.ondragover=event=>{
      this.clearDrop();if(this.blocked()||!event.dataTransfer||!editor.dragOccurrence&&!editor.dragSource)return;
      event.preventDefault();event.stopPropagation();event.dataTransfer.dropEffect=editor.dragOccurrence?'move':'copy';editor.host.dataset.rotationDraftDrop='true';
      const row=event.target.closest('[data-occurrence]');if(editor.dragOccurrence&&row&&row.dataset.occurrence!==editor.dragOccurrence){const box=row.getBoundingClientRect();row.dataset.dropPosition=event.clientX>box.x+box.width/2?'after':'before';}
    };
    editor.host.ondragleave=event=>{if(!editor.host.contains(event.relatedTarget))this.clearDrop();};
    editor.host.ondrop=event=>{
      event.preventDefault();event.stopPropagation();if(this.blocked()){this.clearDrag();return;}
      const source=editor.dragOccurrence,board=editor.dragSource,row=event.target.closest('[data-occurrence]'),after=row?.dataset.dropPosition==='after',target=row?.dataset.occurrence;
      const occurrence=event.dataTransfer.getData('text/vestahome-occurrence'),id=event.dataTransfer.getData('text/vestahome-board');this.clearDrag();
      if(source&&occurrence===editor.scope+':'+source&&target&&source!==target){const index=editor.entries.findIndex(entry=>entry.id===source);if(index<0)return;const [entry]=editor.entries.splice(index,1),destination=editor.entries.findIndex(entry=>entry.id===target);if(destination<0){editor.entries.splice(index,0,entry);return;}editor.entries.splice(destination+(after?1:0),0,entry);editor.selected=entry.id;editor.render();}
      else if(board&&id===board)return editor.add(id);
    };
    editor.owner.library.addEventListener('dragend',()=>this.clearDrag());
    editor.owner.library.addEventListener('keydown',event=>{if(event.key==='Escape')this.clearDrag();},true);
  }
  blocked(){return !this.editor.active||!this.editor.owner.library.open||!this.editor.owner.workspace.isConnected||this.editor.owner.working||this.editor.owner.client.unresolved;}
  sync(){
    const editor=this.editor,minimum=editor.entries.length<2;this.empty.hidden=editor.entries.length!==0;this.minimum.textContent=minimum?ROTATION_LABELS.RotationMinimum:'';
    if(!editor.entries.length){editor.carousel.items.replaceChildren(this.emptyCarousel);editor.carousel.host.replaceChildren(editor.carousel.previous,editor.carousel.items,editor.carousel.next);editor.carousel.sync();}
    else if(editor.opening&&!editor.carousel.host.contains(editor.carousel.items))editor.carousel.host.replaceChildren(editor.carousel.previous,editor.carousel.items,editor.carousel.next);
    const transition=editor.host.querySelector('[data-transition]');if(transition)transition.hidden=!editor.entries.length;
    this.footer.hidden=!editor.active||editor.host.hidden;this.footer.inert=Boolean(editor.opening);editor.owner.library.dataset.rotationComposing=String(!this.footer.hidden);
    for(const selector of ['save','now','schedule']){const button=this.footer.querySelector('[data-'+selector+']');button.title=minimum?ROTATION_LABELS.RotationMinimum:selector==='save'?ROTATION_LABELS.SaveRotationHeading:'';if(minimum)button.setAttribute('aria-describedby',this.minimum.id);else button.removeAttribute('aria-describedby');}
    for(const row of editor.carousel.host.querySelectorAll('[data-occurrence]'))row.setAttribute('aria-keyshortcuts','Alt+ArrowLeft Alt+ArrowRight Delete');
    if(!editor.active)this.menu.close(false);
  }
  close(){this.menu.close(false);this.clearDrag();}
}
