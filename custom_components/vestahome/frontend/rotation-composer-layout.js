import {ROTATION_LABELS} from './board-labels.js';
import {measureLibraryWork} from './library-timing.js';
import {buttonFamily} from './button-families.js';
import {LibraryContextMenu} from './library-context-menu.js';
import {LIBRARY_SAVE_ICON,libraryChevron} from './library-icons.js';
import {libraryDragPreview} from './library-layout.js';
import {inlineScheduleControls,defaultScheduleLocal} from './schedule-panel.js';
import {libraryWriteBlocked} from './record-read-scope.js';
// Rehost product controls rather than duplicating timing, publication or state.
export class RotationComposerLayout{
  setAddSourceMode(draftLabel){
    if(this.addSourceLabel===draftLabel)return;
    this.addSourceLabel=draftLabel;
    const label=draftLabel??ROTATION_LABELS.AddOccurrence;
    this.addSource.dataset.textAction=String(draftLabel!==null);
    if(draftLabel===null)this.addSource.innerHTML=libraryChevron('down');
    else this.addSource.textContent=draftLabel;
    this.addSource.setAttribute('aria-label',label);this.addSource.title=label;
  }
  constructor(editor){
    this.editor=editor;const q=selector=>editor.host.querySelector(selector),carousel=q('[data-rotation-items]');
    this.empty=document.createElement('p');this.empty.className='rotation-empty text-secondary';this.empty.textContent=ROTATION_LABELS.RotationEmpty;
    this.emptyCarousel=document.createElement('div');this.emptyCarousel.className='rotation-empty-carousel';this.emptyCarousel.setAttribute('role','group');this.emptyCarousel.setAttribute('aria-label','Empty rotation carousel. Drag boards here.');this.emptyCarousel.append(this.empty);
    const captionRow=document.createElement('div');captionRow.className='rotation-preview-caption-row';
    const caption=document.createElement('p');caption.className='rotation-preview-caption text-secondary';caption.textContent=ROTATION_LABELS.RotationPreview;
    this.minimum=document.createElement('p');this.minimum.className='rotation-minimum text-secondary';this.minimum.setAttribute('role','status');
    const footer=document.createElement('div'),timing=document.createElement('div'),actions=document.createElement('div');footer.className='rotation-draft-footer';timing.className='rotation-timing-group';actions.className='rotation-save-actions';
    timing.append(q('[data-frequency]').closest('label'),q('[data-duration]').closest('label'));footer.append(editor.target.parentElement,timing,q('[data-publication]'),actions);
    const workspace=editor.owner.workspace;
    this.suggestedDate=()=>defaultScheduleLocal(new Date(),workspace._hass?.config?.time_zone);
    this.scheduleTiming=inlineScheduleControls(footer.querySelector('[data-mode-schedule]'),footer.querySelector('[data-submit-rotation]'),()=>workspace._hass?.locale,this.suggestedDate);
    footer.querySelector('[data-publication]').dataset.scheduleMode='false';
    for(const selector of ['[data-rotation-name]','[data-rotation-category]'])q(selector).closest('label').hidden=true;
    const save=q('[data-save]'),old=save.parentElement;save.innerHTML=LIBRARY_SAVE_ICON;save.setAttribute('aria-label',ROTATION_LABELS.SaveRotationHeading);save.title=ROTATION_LABELS.SaveRotationHeading;actions.append(buttonFamily(save,'Icon'));q('[data-rotation-delete]').hidden=true;old.hidden=true;
    for(const selector of ['[data-move-occurrence-left]','[data-move-occurrence-right]','[data-remove-rotation-occurrence]'])q(selector).hidden=true;
    const add=buttonFamily(q('[data-add-rotation-board]'),'Icon');
    this.addSource=add;this.setAddSourceMode(null);
    add.onclick=()=>editor.add();
    const addRow=add.parentElement;
    addRow.classList.remove('rotation-actions');addRow.classList.add('rotation-add-action');
    this.clear=buttonFamily(q('[data-new]'),'Secondary');this.clear.textContent='clear';this.clear.setAttribute('aria-label','Clear rotation editor');this.clear.hidden=true;captionRow.append(this.clear,caption);
    const updateClear=()=>this.syncClear();
    for(const input of timing.querySelectorAll('[data-frequency],[data-duration]')){
      input.addEventListener('input',updateClear);input.addEventListener('change',updateClear);
    }
    // Keep the publication controls outside the scrolling draft rather than
    // painting a sticky footer over its carousel and transition editor.
    const body=document.createElement('div'),preview=document.createElement('div');body.className='rotation-draft-body';preview.className='rotation-draft-preview';
    preview.append(carousel,captionRow,q('[data-transition]'));body.append(addRow,preview,...[...editor.host.children].filter(child=>child!==addRow&&child!==preview));
    // The empty draft already explains the minimum. Keep action guidance in
    // disabled-action tooltips, outside the scrolling/overlapping layout.
    this.minimum.hidden=true;this.minimum.className='sr-only';this.minimum.id='rotation-minimum-help';
    editor.host.replaceChildren(body,this.minimum);this.footer=footer;footer.hidden=true;const libraryFooter=editor.owner.library.querySelector('footer');libraryFooter.insertBefore(footer,libraryFooter.firstChild);
    const source=event=>{
      const row=event.target.closest('[data-item]'),review=row&&!row.disabled&&editor.reviewSource(row.dataset.item);
      return review?{row,id:row.dataset.item,kind:'source',review}:null;
    };
    const destination=event=>{const row=event.target.closest('[data-occurrence]');return row&&carousel.contains(row)&&editor.entries.some(entry=>entry.id===row.dataset.occurrence)?{row,id:row.dataset.occurrence,kind:'occurrence'}:null;};
    const current=target=>{
      if(!target||!editor.active||!editor.owner.library.open||target.epoch!==editor.epoch||this.occurrenceBlocked(target))return false;
      if(target.kind==='source')return target.review.current()&&target.row.dataset.item===target.id;
      return destination({target:target.row})?.id===target.id;
    };
    this.menu=new LibraryContextMenu({workspace:editor.owner.workspace,surface:editor.owner.library,canRestore:current,
      choose:action=>{
        const target=this.menu.target;this.menu.close(false);if(!current(target))return;
        if(action==='add')return editor.add(target.id,target.review);
        if(action==='remove')editor.removeOccurrence(target.id);
      }});
    editor.owner.library.addEventListener('contextmenu',event=>{const target=destination(event)||source(event);if(!target||this.occurrenceBlocked(target))return;event.preventDefault();event.stopPropagation();this.menu.show({...target,epoch:editor.epoch},[{action:target.kind==='source'?'add':'remove',label:target.kind==='source'?ROTATION_LABELS.AddOccurrence:ROTATION_LABELS.RemoveOccurrence}],event)?.focus();},true);
    editor.owner.library.addEventListener('dblclick',event=>{const target=destination(event)||source(event);if(!target||this.occurrenceBlocked(target))return;event.preventDefault();event.stopPropagation();if(target.kind==='source')return editor.add(target.id,target.review);editor.removeOccurrence(target.id);},true);
    carousel.addEventListener('keydown',event=>{if(this.localDraftBlocked()||event.isComposing||event.repeat||event.ctrlKey||event.metaKey||event.shiftKey)return;const target=destination(event);if(!target)return;if(event.key==='Delete'){event.preventDefault();event.stopPropagation();editor.removeOccurrence(target.id);}else if(event.altKey&&['ArrowLeft','ArrowRight'].includes(event.key)){event.preventDefault();event.stopPropagation();editor.moveOccurrence(target.id,event.key==='ArrowLeft'?-1:1);}},true);
    this.installDrag();
  }
  clearDrag(){const editor=this.editor;editor.dragPreview?.();editor.dragPreview=null;editor.dragOccurrence=editor.dragSource=null;this.clearDrop();}
  clearDrop(){for(const row of this.editor.carousel.host.querySelectorAll('[data-drop-position]'))delete row.dataset.dropPosition;delete this.editor.host.dataset.rotationDraftDrop;}
  installDrag(){
    const editor=this.editor;
    editor.carousel.host.ondragstart=event=>{
      const row=event.target.closest('[data-occurrence]');if(this.localDraftBlocked()||!row||!event.dataTransfer)return;
      event.stopPropagation();this.clearDrag();editor.dragOccurrence=row.dataset.occurrence;event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/vestahome-occurrence',editor.scope+':'+editor.dragOccurrence);editor.dragPreview=libraryDragPreview(row,event,{board:row.querySelector('.board')??undefined});
    };
    editor.host.ondragover=event=>{
      this.clearDrop();if(this.occurrenceBlocked({kind:editor.dragOccurrence?'occurrence':'source'})||!event.dataTransfer||!editor.dragOccurrence&&!editor.dragSource)return;
      event.preventDefault();event.stopPropagation();event.dataTransfer.dropEffect=editor.dragOccurrence?'move':'copy';editor.host.dataset.rotationDraftDrop='true';
      const row=event.target.closest('[data-occurrence]');if(editor.dragOccurrence&&row&&row.dataset.occurrence!==editor.dragOccurrence){const box=row.getBoundingClientRect();row.dataset.dropPosition=event.clientX>box.x+box.width/2?'after':'before';}
    };
    editor.host.ondragleave=event=>{if(!editor.host.contains(event.relatedTarget))this.clearDrop();};
    editor.host.ondrop=event=>{
      event.preventDefault();event.stopPropagation();if(this.occurrenceBlocked({kind:editor.dragOccurrence?'occurrence':'source'})){this.clearDrag();return;}
      const source=editor.dragOccurrence,board=editor.dragSource,row=event.target.closest('[data-occurrence]'),after=row?.dataset.dropPosition==='after',target=row?.dataset.occurrence;
      const occurrence=event.dataTransfer.getData('text/vestahome-occurrence'),id=event.dataTransfer.getData('text/vestahome-board');this.clearDrag();
      if(source&&occurrence===editor.scope+':'+source&&target&&source!==target){const index=editor.entries.findIndex(entry=>entry.id===source);if(index<0)return;const [entry]=editor.entries.splice(index,1),destination=editor.entries.findIndex(entry=>entry.id===target);if(destination<0){editor.entries.splice(index,0,entry);return;}editor.entries.splice(destination+(after?1:0),0,entry);editor.selected=entry.id;editor.render();}
      else if(board&&id===board.source.id&&board.current())return editor.add(id,board);
    };
    editor.owner.library.addEventListener('dragend',()=>this.clearDrag());
    editor.owner.library.addEventListener('keydown',event=>{if(event.key==='Escape')this.clearDrag();},true);
  }
  occurrenceBlocked(target){return this.localDraftBlocked()||target.kind==='source'&&libraryWriteBlocked(this.editor.actionScope??this.editor.owner);}
  localDraftBlocked(){const editor=this.editor;return !editor.active||!editor.owner.library.open||!editor.owner.workspace.isConnected
    ||(editor.localDraftBlocked??libraryWriteBlocked(editor.actionScope??editor.owner));}
  syncClear(){
    const editor=this.editor;
    this.clear.hidden=editor.directRotation||!editor.hasClearableDraft();
    this.clear.disabled=this.clear.hidden||this.localDraftBlocked()||Boolean(editor.refreshPending&&editor.refreshRetained);
  }
  sync(){return measureLibraryWork('rotation-footer',()=>this.syncControls());}
  syncControls(){
    const editor=this.editor,browsing=Boolean(editor.active&&editor.rotationsNav?.open),record=browsing?editor.browser?.records.get(editor.savedSelect.value):null;
    const definition=record?.definition,minimum=(browsing?(definition?.entries.length??0):editor.entries.length)<2;
    this.empty.hidden=editor.entries.length!==0;
    const minimumText=minimum?ROTATION_LABELS.RotationMinimum:'';
    if(this.minimum.textContent!==minimumText)this.minimum.textContent=minimumText;
    this.syncClear();
    if(!editor.entries.length){editor.carousel.items.replaceChildren(this.emptyCarousel);editor.carousel.host.replaceChildren(editor.carousel.previous,editor.carousel.items,editor.carousel.next);editor.carousel.sync();}
    else if(editor.opening&&!editor.carousel.host.contains(editor.carousel.items))editor.carousel.host.replaceChildren(editor.carousel.previous,editor.carousel.items,editor.carousel.next);
    const transition=editor.host.querySelector('[data-transition]');if(transition)transition.hidden=!editor.entries.length;
    const frequency=this.footer.querySelector('[data-frequency]'),duration=this.footer.querySelector('[data-duration]');
    if(browsing){
      this.draftTiming??={frequency:frequency.value,duration:duration.value};
      const shownFrequency=String(definition?.frequency_minutes??this.draftTiming.frequency);
      const shownDuration=String(definition?.duration_minutes??this.draftTiming.duration);
      if(frequency.value!==shownFrequency)frequency.value=shownFrequency;
      if(duration.value!==shownDuration)duration.value=shownDuration;
    }else this.restoreDraftTiming();
    const timingDisabled=browsing||this.localDraftBlocked();
    for(const control of [frequency,duration]){
      if(control.disabled!==timingDisabled)control.disabled=timingDisabled;
      for(const button of control.closest('.integer-stepper')?.querySelectorAll('button')||[])
        if(button.disabled!==timingDisabled)button.disabled=timingDisabled;
    }
    this.footer.hidden=!editor.active||!browsing&&editor.host.hidden;this.footer.inert=Boolean(editor.opening);editor.owner.library.dataset.rotationComposing=String(!this.footer.hidden);
    this.syncPublication();
    for(const selector of ['save','submit-rotation','mode-schedule']){const button=this.footer.querySelector('[data-'+selector+']');button.title=minimum?ROTATION_LABELS.RotationMinimum:selector==='save'?ROTATION_LABELS.SaveRotationHeading:'';if(minimum)button.setAttribute('aria-describedby',this.minimum.id);else button.removeAttribute('aria-describedby');}
    for(const row of editor.carousel.host.querySelectorAll('[data-occurrence]'))row.setAttribute('aria-keyshortcuts','Alt+ArrowLeft Alt+ArrowRight Delete');
    if(!editor.active)this.menu.close(false);
  }
  syncPublication(){
    const editor=this.editor,browsing=editor.active&&editor.rotationsNav?.open;
    const record=browsing?editor.browser?.records.get(editor.savedSelect.value):null;
    const blocked=!editor.active||libraryWriteBlocked(editor.actionScope??editor.owner)||editor.refreshPending||editor.pending
      ||(browsing?this.localDraftBlocked()||!record?.available||!editor.browser.authorized():false)
      ||(browsing?record?.definition.entries.length??0:editor.entries.length)<2||!editor.target.value
      ||editor.directRotation&&editor.nativeHeld;
    const scheduleDisabled=Boolean(blocked||!editor.canScheduleTarget);
    const publishDisabled=editor.scheduleMode?scheduleDisabled:Boolean(blocked||editor.directRotation&&!editor.canPublishNativeTarget);
    const publish=this.footer.querySelector('[data-submit-rotation]'),schedule=this.footer.querySelector('[data-mode-schedule]');
    if(publish.disabled!==publishDisabled)publish.disabled=publishDisabled;
    if(schedule.disabled!==scheduleDisabled)schedule.disabled=scheduleDisabled;
  }
  close(){this.menu.close(false);this.clearDrag();}
  restoreDraftTiming(){if(!this.draftTiming)return;this.footer.querySelector('[data-frequency]').value=this.draftTiming.frequency;this.footer.querySelector('[data-duration]').value=this.draftTiming.duration;this.draftTiming=null;}
}
