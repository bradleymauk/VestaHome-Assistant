import {RotationDraftReview} from './rotation-draft-review.js';
import {workspaceTarget} from './board-identity.js';
import {validateMessage} from './editor.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,readNoteSnapshot} from './note-board-settings.js';
import {measureLibraryWork} from './library-timing.js';
import {RotationHistoryTransfer} from './rotation-history-transfer.js';
import {validateOccurrencePresentation} from './rotation-preview-reader.js';
import {RotationBrowser,ROTATION_BROWSER_PAGE_SIZE} from './rotation-browser.js';
import {RotationCategories} from './rotation-categories.js';
import {RotationDraftRefresh} from './rotation-draft-refresh.js';
import {ROTATION_LABELS} from './board-labels.js';
import {UI_LABELS} from './board-labels.js';
import {libraryDragPreview} from './library-layout.js';
import {RotationNavigation} from './rotation-navigation.js';
import {publicationControls} from './publication-controls.js';
import {RotationCarousel,rotationTransition,rotationStepper} from './rotation-components.js';
import {validateRotation} from './rotation-definition.js';
import {createUuid,readOriginalCheckpoint,requireOriginalCheckpoint,forgetOriginalCheckpoint} from './original-checkpoint.js';
import {exchangeSchedulePayload,validScheduleId} from './connected-schedule-reader.js';
import {dialogChrome,savedFeedback,showCapturedReview} from './dialog-chrome.js';
import {advanceRotationWindow,readPresentedRotations,rotationCategoryOptions} from './rotation-metadata.js';
import {sortLibraryRotationRecords} from './library-record-rotation-reader.js';
import {rotationCategoryOrder} from './rotation-category-order.js';
import {RotationTargetPreview} from './rotation-target-preview.js';
import {RotationComposerLayout} from './rotation-composer-layout.js';
import {libraryError} from './library-client.js';
import {MAX_LIBRARY_READ_RETRIES,waitForLibraryRetryDelay} from './library-navigation.js';
import {canEditLocalLibraryDraft,canReadLibraryPresentation,captureBrowserAuthority,libraryReadFailure,libraryWriteBlocked,noteLibraryPageScope,recordReadCurrent} from './record-read-scope.js';
import {deleteSavedRotation} from './rotation-lifecycle.js';
import {libraryMoveFloor,onlyLibraryMovesSince} from './library-move-projection.js';
import {LIBRARY_EXPANDER_ICON} from './library-icons.js';
import {boardFeedback} from './board-feedback.js';
import {CAPTURED_BOARD_SOURCE_ID,ROTATION_BLANK_ID,ROTATION_COLOR_FIELD_ID} from './rotation-blank-source.js';
const q=(root,selector)=>root.querySelector(selector);
const rotationControl=(editor,selector)=>editor.host.querySelector(selector)||editor.layout?.footer.querySelector(selector)||editor.notice?.querySelector(selector);
const matchesOriginal=(pending,original)=>original?.collection===pending.collection
  &&original.operation===pending.operation&&original.target===pending.target;
const editorClient=editor=>editor.client??editor.owner.client;
const rotationRunStates=new Set(['active','completed','replaced','interrupted','uncertain','empty','blocked','acknowledged']);
const defaultFrequency='5',defaultDuration='20';

async function readRotationOriginal(editor,pending,check){
  check();
  const result=await editor.request('rotation_publish_original',{operation:pending.operation});
  check();
  if(editor.pending!==pending)throw libraryError('library_session_changed');
  if(result!==null&&(!matchesOriginal(pending,result)||!rotationRunStates.has(result.state)
    ||typeof result.revision!=='string'||!/^[1-9][0-9]{0,18}$/.test(result.revision)))throw libraryError('invalid_library_response');
  return result;
}

function acceptRotationOriginal(editor,original){
  if(!original||original.state==='uncertain')return false;
  editor.pending=null;
  boardFeedback(rotationControl(editor,'[data-rotation-status]'));
  editor.sync();
  return true;
}

function readBrowseAfterReceipt(editor,check,move){
  if(!editor.rotationsNav.open)return;
  const queue=editor.owner.carouselMutations;
  const deferBackfill=move&&queue?.active?.type==='rotation'&&queue.active.action==='move'&&queue.pending.length>0;
  return editor.browser.read(check,{reset:false,retainVerified:true,deferBackfill});
}

// A presentation draft borrowing Library's authenticated writer, source controls and lifecycle.
// Playback belongs to the server. No draft/permit/message is persisted or replayed.
export class RotationEditor{
  constructor(owner){
    this.owner=owner;this.entries=[];this.epoch=0;this.active=false;this.saved=null;this.pending=null;this.scope=createUuid();
    const root=owner.library;this.tab=document.createElement('button');this.tab.textContent=ROTATION_LABELS.RotationTab;this.tab.type='button';q(root,'.library-tabs').insertBefore(this.tab,q(root,'[data-view="boards"]').nextSibling);
    this.tab.setAttribute('role','tab');
    this.tab.dataset.rotationTab='';
    this.host=document.createElement('section');this.host.hidden=true;this.host.dataset.rotationEditor='';
    this.host.innerHTML='<div data-rotation-items></div><div class="rotation-actions"><button data-add-rotation-board>add selected board</button><button data-move-occurrence-left>move left</button><button data-move-occurrence-right>move right</button><button data-remove-rotation-occurrence>remove</button></div><div data-transition></div><div class="rotation-actions"><label>Frequency (minutes)<select data-frequency></select></label><label>Duration (minutes)<input data-duration type="number" min="10" max="240" step="5" value="20"></label><label>Name<input data-rotation-name aria-label="Rotation name" maxlength="80"></label><label>Category<select data-rotation-category aria-label="Rotation category"></select></label><button data-save>save rotation</button><button data-new>new rotation</button><button data-rotation-delete>delete rotation</button></div><div class="rotation-publication" data-publication></div><div class="rotation-actions"><button data-stop-rotation hidden>stop rotation</button><button data-check-original-publication hidden>check original</button><button data-acknowledge hidden>acknowledge uncertainty</button></div><p data-rotation-status role="status"></p>';
    q(root,'.library-content').append(this.host);
    rotationControl(this,'[data-publication]').innerHTML=publicationControls({now:'data-mode-now',schedule:'data-mode-schedule',send:'data-submit-rotation',help:'data-publish-help'});
    this.bindPublicationActions();
    rotationControl(this,'[data-rotation-name]').oninput=()=>this.sync();
    this.target=document.createElement('select');this.target.setAttribute('aria-label','Publish to board');const targetLabel=document.createElement('label');targetLabel.textContent='Board';targetLabel.append(this.target);rotationControl(this,'[data-submit-rotation]').before(targetLabel);
    this.target.onchange=()=>this.selectNativeTarget();
    this.carousel=new RotationCarousel(rotationControl(this,'[data-rotation-items]'),(element,message)=>owner.board(element,message),id=>{this.selected=id;this.render();});
    this.transition=rotationTransition(rotationControl(this,'[data-transition]'),value=>{const entry=this.entries.find(row=>row.id===this.selected);if(entry)entry.transition=value;},choice=>owner.workspace.transitionContent(choice));
    rotationControl(this,'[data-frequency]').replaceChildren(...[2,...Array.from({length:12},(_,i)=>(i+1)*5)].map(value=>new Option(String(value),String(value))));rotationControl(this,'[data-frequency]').value='5';
    const frequency=document.createElement('input');frequency.type='number';frequency.min='2';frequency.max='60';frequency.step='5';frequency.value='5';frequency.dataset.frequency='';frequency.setAttribute('aria-label','rotation frequency');rotationControl(this,'[data-frequency]').replaceWith(frequency);rotationStepper(frequency,[2,...Array.from({length:12},(_,i)=>(i+1)*5)]);rotationStepper(rotationControl(this,'[data-duration]'));
    this.tab.onclick=()=>{if(!this.owner.queueSavedMoveTab?.(this.tab,valid=>this.open(valid)))return this.open();};rotationControl(this,'[data-add-rotation-board]').onclick=()=>this.add();
    for(const [selector,action] of [['move-occurrence-left',()=>this.move(-1)],['move-occurrence-right',()=>this.move(1)],['remove-rotation-occurrence',()=>this.remove()],['new',()=>this.resetDraft()],['save',()=>this.save()],['rotation-delete',()=>this.delete()],['check-original-publication',()=>this.original()],['acknowledge',()=>this.acknowledge()]])rotationControl(this,'[data-'+selector+']').onclick=action;
    root.addEventListener('dragstart',event=>this.startSourceDrag(event),true);
    root.addEventListener('close',()=>this.libraryClosed());
    this.savedSelect=document.createElement('select');this.savedSelect.setAttribute('aria-label','Saved rotations');this.savedSelect.size=5;this.savedSelect.onchange=()=>this.selectSaved();this.savedSelect.ondblclick=()=>this.load();
    q(root,'[data-category-rail]').after(this.savedSelect);this.savedSelect.hidden=true;
    const rail=q(root,'.category-sidebar'),boards=document.createElement('details'),rotations=document.createElement('details'),boardsTitle=document.createElement('summary'),rotationsTitle=document.createElement('summary');
    for(const [header,text] of [[boardsTitle,'Boards'],[rotationsTitle,'Rotations']]){header.innerHTML=LIBRARY_EXPANDER_ICON;const label=document.createElement('span');label.textContent=text;header.append(label);}boards.append(boardsTitle,...[...rail.children].filter(child=>child!==this.savedSelect));rotations.append(rotationsTitle,this.savedSelect);const divider=document.createElement('hr');divider.className='rotation-navigation-divider';rail.append(boards,divider,rotations);boards.open=true;this.boardsNav=boards;this.rotationsNav=rotations;this.navigationDivider=divider;
    const folders=document.createElement('nav');rotationsTitle.after(folders);this.navigation=new RotationNavigation(folders,this.savedSelect,()=>this.categorySelected(),{order:rotationCategoryOrder(owner.workspace)});
    const browser=document.createElement('section');q(root,'.library-content').append(browser);this.browser=new RotationBrowser(this,browser);
    boardsTitle.onclick=event=>{event.preventDefault();this.chooseNavigation(boards.open?'rotations':'boards');};rotationsTitle.onclick=event=>{event.preventDefault();this.chooseNavigation(rotations.open?'boards':'rotations');};
    this.draftReview=new RotationDraftReview(this);this.targetPreview=new RotationTargetPreview(this);this.layout=new RotationComposerLayout(this);this.markDraftClean();
    this.categories=new RotationCategories(this,rotations);
    const notice=document.createElement('div'),status=rotationControl(this,'[data-rotation-status]');
    this.notice=notice;notice.className='rotation-notice';notice.hidden=true;
    this.addCurrent=document.createElement('button');this.addCurrent.type='button';
    this.addCurrent.textContent=ROTATION_LABELS.AddCurrentNote;this.addCurrent.hidden=true;
    rotationControl(this,'[data-add-rotation-board]').after(this.addCurrent);
    this.addCurrent.onclick=()=>this.addNativeBoard(true);
    status.setAttribute('aria-atomic','true');
    this.stopButton=rotationControl(this,'[data-stop-rotation]');
    this.stopButton.onclick=()=>this.stopNativeRotation();
    const original=rotationControl(this,'[data-check-original-publication]'),acknowledge=rotationControl(this,'[data-acknowledge]');
    original.textContent=ROTATION_LABELS.CheckOriginal;
    acknowledge.textContent=ROTATION_LABELS.AcknowledgeUncertainty;
    notice.append(status,original.parentElement);
    (owner.recoverySurface?.host||q(root,'.library-content')).append(notice);
    this.draftRefresh=new RotationDraftRefresh(this);this.refreshNotice=document.createElement('p');this.refreshNotice.className='text-secondary rotation-refresh-notice';this.refreshNotice.textContent=ROTATION_LABELS.RefreshingLibrary;this.refreshNotice.setAttribute('role','status');this.refreshNotice.hidden=true;q(root,'.library-content').append(this.refreshNotice);
  }
  bindPublicationActions(){
    rotationControl(this,'[data-mode-now]').onclick=()=>this.setPublicationMode(false);
    rotationControl(this,'[data-mode-schedule]').onclick=()=>this.setPublicationMode(true);
    rotationControl(this,'[data-submit-rotation]').onclick=()=>this.publishFromFooter();
  }
  get note(){return this.owner.noteLibraryOpener?this.owner.boardPresentation:null;}
  get client(){return this.note?.client??this.owner.client;}
  get physicalNote(){
    const target=this.target?.value;
    if(target===VIRTUAL_NOTE_PLAYBACK_TARGET_ID)return null;
    return this.targetPreview?.selectedNote?this.targetPreview.selectedNote()
      :this.owner.workspace.notePlayground?.physicalTarget??null;
  }
  get directNote(){
    const note=this.owner?.workspace?.notePlayground;
    return this.owner?.noteLibraryOpener&&note?.isDirectPhysical?note:null;
  }
  get nativeNoteTarget(){return this.physicalNote??(!this.targetPreview?this.directNote?.physicalTarget:null);}
  get directFlagship(){
    if(this.owner?.noteLibraryOpener)return null;
    const workspace=this.owner?.workspace;
    const board=workspace&&workspaceTarget(workspace,workspace.entryId,'Flagship');
    return board?.publication_mode==='direct'&&!board.virtual?board:null;
  }
  get directRotation(){return Boolean(this.directNote||this.directFlagship);}
  get nativeTarget(){
    if(this.directNote)return this.nativeNoteTarget;
    if(!this.directFlagship)return null;
    const selected=this.target?.value?this.targetPreview?.native?.()??
      (this.directFlagship.entry_id===this.target.value?this.directFlagship:null):this.directFlagship;
    return selected?.publication_mode==='direct'&&!selected.virtual?selected:null;
  }
  get canScheduleNativeTarget(){
    const target=this.nativeTarget;
    return Boolean(target&&(this.directNote?this.directNote.canSchedule:
      this.owner.workspace.session?.entryId===target.entry_id&&this.owner.workspace.session.canSend));
  }
  get canPublishNativeTarget(){
    const note=this.directNote,target=this.nativeNoteTarget;
    return note?Boolean(target&&(target.entry_id===note.physicalTarget?.entry_id
      ?note.canPublish:note.available&&target.publication_mode==='direct')):this.canScheduleNativeTarget;
  }
  get physicalNoteBinding(){
    if(!this.physicalNote)return null;
    const board=workspaceTarget(this.owner.workspace,this.physicalNote.entry_id,'Note');
    return board?.shared_board?board:null;
  }
  get publicationKey(){
    const workspace=this.owner.workspace,hass=workspace._hass??workspace.hass;
    const collection=this.scopePage?.authority?.collection??this.scopePage?.collection??null;
    return JSON.stringify([hass?.user?.id??null,collection,this.product,this.physicalNote?.entry_id??this.target?.value??null]);
  }
  get pending(){return this.rotationOriginals?.get(this.publicationKey)??null;}
  set pending(value){
    if(value)this.rotationOriginals??=new Map();
    if(value)this.rotationOriginals.set(this.publicationKey,value);
    else this.rotationOriginals?.delete(this.publicationKey);
  }
  get product(){return this.note?'Note':'Flagship';}
  get sourceEntries(){return this.note?.visibleEntries()??this.owner.pageEntries;}
  get sourceIdentity(){return this.note?this.note.selected.size===1?[...this.note.selected][0]:null:this.owner.selected?.id;}
  get scopePage(){
    if(!this.note)return this.owner.pageScope;
    return noteLibraryPageScope(this.note);
  }
  get actionScope(){
    if(!this.note)return this.owner;
    return {client:editorClient(this),working:this.owner.working||this.note.changing,canBrowseSavedMove:this.note.canBrowseSavedMove};
  }
  validate(value){return validateRotation(value,this.owner.workspace.values,this.product);}
  noteFrame(bits){return {version:1,rows:3,columns:15,bits};}
  async currentNote(check){
    const physical=this.physicalNote;
    if(physical){
      const binding=this.physicalNoteBinding;
      const selected=physical.publication_mode==='direct'?physical.entry_id:binding?.shared_board;
      if(!selected||this.target.value!==selected)throw libraryError('library_session_changed');
      const reply=await this.owner.workspace._hass.callWS({type:'vestahome/refresh',product:'Note',entry_id:physical.entry_id});check();
      if(this.physicalNote?.entry_id!==physical.entry_id||this.physicalNoteBinding?.shared_board!==binding?.shared_board||
        this.target.value!==selected||reply?.read_success!==true||reply.stale!==false)
        throw libraryError('library_session_changed');
      return {visible:true,bits:validateMessage(reply.current,this.owner.workspace.values,'Note')};
    }
    const reply=await this.owner.workspace._hass.callWS({type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID});check();
    const snapshot=readNoteSnapshot(reply,this.owner.workspace.values);
    if(!snapshot?.visible)throw libraryError('library_session_changed');
    return snapshot;
  }
  async selectNativeTarget(){
    this.targetSelectionRevision=(this.targetSelectionRevision??0)+1;
    if(this.note){
      this.sync();
      await this.targetPreview.observeNoteSelection();
      return;
    }
    const owner=this.owner;
    if(!canReadLibraryPresentation(owner))return;
    const epoch=this.epoch,selection=this.target.value;
    const current=recordReadCurrent(owner,owner.library,()=>this.active&&this.epoch===epoch&&this.target.value===selection);
    const selectionIntent={};
    this.targetPreview.selecting=selectionIntent;
    try{
      if(libraryWriteBlocked(owner)){
        const check=()=>{if(!current())throw libraryError('owned_cancelled');};
        await this.targetPreview.select(check);
        check();
        this.sync();
      }else await this.run(async check=>{
        await this.targetPreview.select(check);
        check();
        if(!this.directRotation)await this.discoverPending(check);
        this.sync();
      });
    }catch(error){
      if(current())owner.reportLibraryReadFailure?.(error,'rotation-target');
    }finally{
      if(this.targetPreview.selecting===selectionIntent){
        this.targetPreview.selecting=false;
        this.targetPreview.update();
      }
    }
  }
  canDragSource(row){
    const owner=this.owner,id=row?.dataset.item,scope=this.actionScope;
    return Boolean(id&&id!==ROTATION_COLOR_FIELD_ID
      &&this.active&&!this.directRotation&&this.boardsNav.open&&!this.host.hidden&&!this.opening
      &&owner.library.open&&owner.workspace.isConnected&&(this.note?this.note.reviewPage:owner.galleryReady)&&!row.disabled
      &&!libraryWriteBlocked(scope)&&!owner.isCarouselMutationPending?.(id,scope.client)
      &&this.sourceReady(id)
      &&this.sourceEntries?.some(entry=>entry.id===id));
  }
  sourceReady(identity){
    if(this.note)return identity===ROTATION_BLANK_ID||this.note.hasVerifiedPreview(identity);
    const pending=this.owner.boardFramesPending;
    return !pending||pending!==this.owner.pageScope||this.owner.thumbnailPayloads?.has(identity)===true;
  }
  get scopedSourceActions(){
    return Boolean(this.note||this.owner.boardFramesPending&&this.owner.boardFramesPending===this.owner.pageScope);
  }
  syncSourceActions(){
    if(!this.active)return;
    if((this.note?.view??this.owner.view)==='boards')
      for(const row of this.owner.library.querySelectorAll('[data-item]')){
        const draggable=this.canDragSource(row);
        if(row.draggable!==draggable)row.draggable=draggable;
      }
    this.layout?.setAddSourceMode(this.directRotation?(this.note?ROTATION_LABELS.AddNoteDraft:'add board draft'):null);
    if(this.directRotation){
      const add=rotationControl(this,'[data-add-rotation-board]');
      this.addCurrent.textContent=this.note?ROTATION_LABELS.AddCurrentNote:'add current board';
      add.disabled=this.localDraftBlocked||!this.canScheduleNativeTarget||this.entries.length>=120;
      this.addCurrent.disabled=add.disabled;
    }else if(this.scopedSourceActions){
      const add=rotationControl(this,'[data-add-rotation-board]'),identity=this.sourceIdentity;
      const disabled=libraryWriteBlocked(this.actionScope)||!!this.refreshPending||!identity||!this.sourceReady(identity);
      if(add.disabled!==disabled)add.disabled=disabled;
    }
  }
  startSourceDrag(event){
    const row=event.target.closest('[data-item]');
    if(!event.dataTransfer||!this.canDragSource(row))return false;
    // The Library's move gesture clears its transfer. A rotation instead owns a
    // copy gesture; stop propagation before that sibling owner can consume it.
    event.stopPropagation();event.dataTransfer.clearData();event.dataTransfer.setData('text/vestahome-board',row.dataset.item);event.dataTransfer.effectAllowed='copy';
    this.layout?.clearDrag();this.dragSource=row.dataset.item;this.dragPreview?.();this.dragPreview=libraryDragPreview(row,event);return true;
  }
  chooseNavigation(section){
    if(!this.active||this.directRotation||!['boards','rotations'].includes(section))return;
    if(this.note&&canReadLibraryPresentation(this.actionScope))return this.showNavigation(section);
    if(this.owner.working){
      if(this.owner.canBrowseSavedMove){
        const opened=this.showNavigation(section);
        if(section==='boards')this.owner.scheduleSavedMovePresentation?.(this.owner.savedMoveBrowsing);
        return opened;
      }
      const epoch=this.epoch,header=(section==='rotations'?this.rotationsNav:this.boardsNav).querySelector?.('summary');
      this.owner.queueSavedMoveTab?.(header,async check=>{
        if(!this.active||this.epoch!==epoch)return;
        check?.();
        return this.showNavigation(section,check);
      });
      return;
    }
    if(editorClient(this).unresolved)return;
    return this.showNavigation(section);
  }
  showNavigation(section,check){
    const page=this.scopePage??this.owner.pageScope;
    const refreshCatalog=section==='rotations'&&page?.generation!==undefined
      &&(!this.navigation.loaded||this.navigation.generation!==page.generation);
    if(this.boardsNav.open!==(section==='boards')){
      this.sourceNavigationRevision=(this.sourceNavigationRevision??0)+1;
      if(this.note){this.note.selected.clear();this.note.selectionAnchor=null;this.note.updateSelectionActions();}
      else this.owner.clearSelection();
      this.savedSelect.value='';
    }
    this.boardsNav.open=section==='boards';this.rotationsNav.open=section==='rotations';this.categories?.cancel(false);
    if(section==='boards'){
      if(this.note)this.note.fillSourceThumbnails();
      else if(this.owner.boardFramesPending)void this.owner.fillBoardFrames();
    }
    if(section==='boards'){this.rotationBrowseRead?.abort();this.browser.clear();}
    // The shared Board rail also depends on which expander is visible.
    if(!this.note){this.owner.syncBoardCategoryNavigation?.();this.owner.paintPeerBoardCounts?.();}
    this.sync();
    if(!this.note&&section==='boards'&&this.boardPickerRefreshPending&&!this.owner.working){
      return this.run(valid=>this.owner.navigateLibraryItems(valid),{readOnly:true});
    }
    if(section==='rotations'){
      if(check){void this.refreshRotationBrowse();return;}
      if(refreshCatalog)return this.refreshRotationBrowse();
      return this.browse({metadataFirst:true});
    }
  }
  retryRotationBrowse(){
    const prior=this.rotationBrowseRead?.task;
    const epoch=this.epoch;
    if(prior)void prior.then(()=>{if(this.epoch===epoch)this.refreshRotationBrowse(true);});
    else this.refreshRotationBrowse(true);
  }
  async retainBrowseAfterBoardMoves(policy,check){
    const nav=this.navigation,prior=this.browser.verified;
    if(!this.active||!this.rotationsNav.open||!this.browser.authorized()
      ||this.browser.displayed?.generation!==nav.generation||this.browser.previewRead
      ||prior.collection!==policy.collection||prior.policyRevision!==policy.policy_revision)return false;
    const epoch=this.epoch,category=nav.selected;
    const client=editorClient(this),floor=libraryMoveFloor(client.product,'boards');
    let items;
    try{
      if(onlyLibraryMovesSince(policy,floor,prior.generation))
        items={generation:policy.generation,moveFloors:policy.move_floors};
      else [,items]=await readPresentedRotations(client,check,policy,{category:nav.window?.category});
    }
    catch(error){
      check();
      if(['stale_page','stale_generation','library_busy'].includes(error.code))return false;
      throw error;
    }
    check();
    if(!this.active||!this.rotationsNav.open||epoch!==this.epoch||category!==nav.selected
      ||this.browser.verified!==prior||this.browser.previewRead)throw libraryError('owned_cancelled');
    if(BigInt(items.generation)<BigInt(policy.generation))throw libraryError('stale_page');
    if(items.generation===prior.generation)return Boolean(this.boardPickerRefreshPending);
    if(!onlyLibraryMovesSince({generation:items.generation,move_floors:items.moveFloors},floor,prior.generation))return false;
    // The server proved that every intervening commit only moved a Board.
    // Advance the admitted catalog without retiring its previews or controls.
    const next={...prior,generation:items.generation};
    nav.window=advanceRotationWindow(nav.window,items.generation);
    nav.generation=items.generation;
    this.browser.verified=this.browser.displayed=next;
    this.boardPickerRefreshPending=true;
    return true;
  }
  refreshRotationBrowse(delayed=false){
    const owner=this.owner,authority=this.scopePage?.authority,epoch=this.epoch,session=owner.librarySession;
    if(!authority||!this.active||!this.rotationsNav.open)return;
    if(this.rotationBrowseRead&&!this.rotationBrowseRead.signal.aborted)return this.rotationBrowseRead.task;
    const read=new AbortController();this.rotationBrowseRead=read;
    const current=recordReadCurrent(owner,owner.library,()=>!read.signal.aborted&&this.active
      &&this.rotationsNav.open&&this.epoch===epoch&&session===owner.librarySession);
    const check=()=>{if(!current())throw libraryError('owned_cancelled');};
    read.task=(async()=>{
      for(let attempt=0;current();attempt++){
        if(attempt||delayed){await waitForLibraryRetryDelay(attempt||1,read.signal);if(!current())return;}
        try{
          const policy=await editorClient(this).ownedPolicy(false,check);check();
          if(policy.collection!==authority.collection||policy.policy_revision!==authority.policy_revision)
            throw libraryError('connected_unauthorized');
          if(await this.retainBrowseAfterBoardMoves(policy,check))return;
          await this.refreshRotations(check,policy,{browseOnly:true});
          check();
          this.browser.stageObservedRows();
          if(this.note?.readFailed)this.note.status('');
          return this.browse({reset:false,retainVerified:true,metadataFirst:true});
        }catch(error){
          if(!current()||error.code==='owned_cancelled')return;
          if(libraryReadFailure(error.code)!=='retry'||attempt>=MAX_LIBRARY_READ_RETRIES){
            if(error.code==='category_missing'){this.browser.clear();this.navigation.clear();}
            owner.reportLibraryReadFailure?.(error,'rotation-browse');
            return;
          }
        }
      }
    })().finally(()=>{if(this.rotationBrowseRead===read)this.rotationBrowseRead=null;});
    return read.task;
  }
  async run(action,options){const epoch=this.epoch,client=editorClient(this),generation=client.generation;if(this.note?.changing)return;return this.owner.run(this.owner.library,async valid=>{const check=()=>{valid();if(epoch!==this.epoch||!this.active||editorClient(this)!==client||client.generation!==generation)throw Object.assign(new Error('Rotation view changed.'),{code:'owned_cancelled'});};check();await action(check);},options);}
  browse(options){return this.browser.browse(options);}
  async request(op,args={},policy=null,check=null){policy??=await editorClient(this).ownedPolicy(false,check);if(this.pending&&this.pending.collection!==policy.collection)throw new Error('The original publication belongs to another collection.');const request={version:2,op,collection:policy.collection,...args};return check?editorClient(this).readRequest(request,check):editorClient(this).transport('request',editorClient(this).rotationProduct?.(request)??request);}
  async refreshSources(check,reason='mutation-fallback'){
    if(this.note){
      if(reason==='navigation'||!this.note.reviewPage)await this.note.refresh('boards',this.note.category);
      check();
      if(!this.note.reviewPage)throw libraryError('stale_page');
      const policy=await editorClient(this).ownedPolicy(false,check);check();
      if(policy.collection!==this.note.reviewPage.collection||policy.policy_revision!==this.note.reviewPage.revision)throw libraryError('connected_unauthorized');
      await this.refreshRotations(check,policy,{browseOnly:true});
      this.refreshPending=false;
      return;
    }
    await this.owner.items(null,check,0,{reason});check();
  }
  async refreshRotations(check,policy,{browseOnly=false}={}){
    const clean=this.draftSnapshot()===this.cleanDraft;
    const selectedCategory=rotationControl(this,'[data-rotation-category]').value;
    if(this.pending&&this.pending.collection!==policy.collection)throw libraryError('connected_unauthorized');
    const nav=this.navigation,categoryId=nav.window?nav.selected:'';
    const [categories,items]=await readPresentedRotations(editorClient(this),check,policy,{
      category:categoryId,extent:nav.window?.category===categoryId?nav.items.length:0,refill:!browseOnly
    });check();
    if(nav.window&&nav.selected!==categoryId)throw libraryError('owned_cancelled');
    if(!browseOnly&&(categories.generation!==policy.generation||items.generation!==policy.generation))
      throw libraryError('stale_page');
    if(browseOnly){
      const after=await editorClient(this).ownedPolicy(false,check);check();
      if(after.collection!==policy.collection||after.policy_revision!==policy.policy_revision)
        throw libraryError('connected_unauthorized');
    }
    const options=rotationCategoryOptions(categories.entries);
    const scope={collection:policy.collection,generation:items.generation,policyRevision:policy.policy_revision,window:items.window};
    sortLibraryRotationRecords(items.entries,false);
    const rows=browseOnly?this.owner.projectMovingRotations?.(items.entries,scope)??items.entries:items.entries;
    this.navigation.moveFloors=browseOnly?items.moveFloors:null;
    this.navigation.update(categories.entries,rows,scope);this.applyCategoryOrder(false);
    const category=options.some(row=>row.id===selectedCategory)?selectedCategory:this.saved?.category_id;if(options.some(row=>row.id===category))rotationControl(this,'[data-rotation-category]').value=category;
    if(clean)this.markDraftClean();
    this.sync();
    if(!browseOnly&&this.active&&this.rotationsNav.open)await this.browser.read(check,{reset:false});
    return items.generation;
  }
  applyCategoryOrder(refreshNavigation=true){
    if(refreshNavigation)this.navigation.applyOrder();
    const selector=rotationControl(this,'[data-rotation-category]'),selected=selector.value;
    const options=this.navigation.options;
    if(selector.options.length===options.length&&options.every((row,index)=>selector.options[index].value===row.id&&selector.options[index].text===row.label))return;
    selector.replaceChildren(...options.map(row=>new Option(row.label,row.id)));
    if(this.navigation.options.some(row=>row.id===selected))selector.value=selected;
  }
  async open(valid=null){
    if((!valid&&this.owner.working)||(editorClient(this).unresolved&&!this.owner.savedMoveExecuting)||(!editorClient(this).owned&&!this.directRotation))return;
    valid?.();
    const product=this.product;
    if(this.draftProduct&&(this.draftProduct!==product||Boolean(this.wasDirectComposer)!==this.directRotation)){
      this.resetDraft(true);this.navigation.clear();
    }
    this.draftProduct=product;
    const switching=!this.note&&(this.owner.view!=='boards'||Boolean(valid));
    this.boardPickerRefreshPending=false;
    this.opening=true;this.active=true;this.refreshPending=true;this.refreshRetained=false;this.epoch++;const epoch=this.epoch;this.boardsNav.open=true;this.rotationsNav.open=false;this.render();
    try{
    this.owner.advanced?.leave();
    if(this.note){
      this.owner.view='boards';
      this.owner.libraryLayout?.view('boards',{showCategories:true});
    }
    if(this.directRotation){
      this.wasDirectComposer=true;
      this.refreshPending=false;
      this.targetPreview.populate();
      this.setPublicationMode(false);
      return;
    }
    if(this.wasDirectComposer){
      this.wasDirectComposer=false;
      this.setPublicationMode(false);
    }
    if(switching){
      if(valid)await this.owner.loadLibraryView('boards',valid,{keepRotation:true});
      else await this.owner.switchLibraryView('boards',{keepRotation:true});
    }
    if(epoch!==this.epoch||!this.active)return;
    const load=async check=>{
      try{
      // Tab navigation reads native metadata only. Execution activation belongs
      // to the user's Publish/Schedule action, never opening a browse surface.
      if(!switching)await this.refreshSources(check,'navigation');
      }catch(error){if(epoch===this.epoch)this.close();throw error;}
    };
    if(valid)await load(valid);
    else await this.run(load);
    }finally{if(epoch===this.epoch){this.opening=false;this.render();}}
    if(epoch===this.epoch&&this.active){
      const current=recordReadCurrent(this.owner,this.owner.library,()=>epoch===this.epoch&&this.active);
      const check=()=>{if(!current())throw libraryError('owned_cancelled');};
      this.targetPreview.populate(this.target.value);
      this.targetRead=this.targetPreview.refreshTargets(check).then(()=>{
        if(current()){this.targetPreview.populate(this.target.value);this.sync();}
      }).catch(()=>{/* Optional target reads leave the Library available. */});
    }
  }
  close(){this.rotationBrowseRead?.abort();this.layout?.close?.();this.dragPreview?.();this.dragPreview=null;this.opening=false;this.active=false;this.refreshPending=false;this.refreshRetained=false;this.epoch++;const reviews=new Set([...(this.reviewDialogs||[]),this.reviewDialog]);this.reviewDialog=null;this.reviewDialogs?.clear();for(const review of reviews)review?.close();this.categories?.cancel(false);this.browser?.clear();this.savedSelect.replaceChildren();this.target.replaceChildren();this.sync();}
  libraryClosed(){if(this.owner.library.open)return;this.close();this.resetDraft(true);}
  sync(){return measureLibraryWork('rotation-controls',()=>this.syncControls());}
  syncControls(){
    const sections=this.active;
    if(!sections&&this.boardsNav){this.boardsNav.open=true;this.rotationsNav.open=false;}
    if(this.active&&this.boardsNav&&!this.boardsNav.open&&!this.rotationsNav.open)this.boardsNav.open=true;
    if(!this.active&&this.boardsNav)this.boardsNav.open=true;
    const summary=this.boardsNav?.querySelector?.('summary');if(summary)summary.hidden=!sections||this.directRotation;
    const browsing=this.active&&this.rotationsNav.open;
    if(this.notice)this.notice.hidden=!this.active;
    this.owner.library.dataset.rotationActive=String(this.active);
    this.owner.library.dataset.rotationBrowsing=String(browsing);
    const direct=this.directRotation;
    this.tab.hidden=!editorClient(this).owned&&!direct;
    if(this.addCurrent)this.addCurrent.hidden=!direct;
    this.owner.library.dataset.rotationOpening=String(Boolean(this.opening));
    const hideRefreshing=!this.opening&&!!this.refreshPending&&!this.refreshRetained;
    const browseCatalog=this.canBrowseRetainedCatalog();
    this.host.inert=Boolean(this.opening);
    this.host.hidden=!this.active||browsing||hideRefreshing;this.savedSelect.hidden=true;if(this.browser)this.browser.host.hidden=!browsing||hideRefreshing&&!browseCatalog;if(this.refreshNotice)this.refreshNotice.hidden=!this.active||!this.refreshPending||!!this.refreshRetained||browsing&&browseCatalog;this.tab.setAttribute('aria-pressed',String(this.active));
    this.tab.setAttribute('aria-selected',String(this.active));
    for(const button of this.owner.library.querySelectorAll('[data-view]'))button.setAttribute('aria-pressed',String(!this.active&&button.dataset.view===this.owner.view));
    this.owner.tabNavigation?.sync();
    if(this.owner.graphicColors)this.owner.graphicColors.hidden=this.active&&this.owner.graphicColors.style.visibility==='hidden';
    if(this.rotationsNav)this.rotationsNav.hidden=!sections||direct;
    if(this.navigationDivider)this.navigationDivider.hidden=!sections||direct;
    q(this.owner.library,'.library-detail').hidden=this.active;
    if(this.active)for(const button of this.owner.library.querySelectorAll('footer [data-load],footer [data-delete],footer [data-owned-copy]'))button.hidden=true;
    const refreshing=!!this.refreshPending;
    if(!browsing||!this.layout){
      const publishDisabled=libraryWriteBlocked(this.actionScope)||refreshing||!!this.pending
        ||(direct&&(!this.canScheduleNativeTarget||Boolean(this.nativeOriginal()||this.nativeOriginal(this.nativeOriginalKey('stop')))))
        ||(direct&&!this.scheduleMode&&!this.canPublishNativeTarget)
        ||this.entries.length<2||!this.target.value;
      for(const selector of ['submit-rotation','mode-schedule']){
        const button=rotationControl(this,'[data-'+selector+']');
        if(button.disabled!==publishDisabled)button.disabled=publishDisabled;
      }
    }
    const stop=this.stopButton;
    if(stop){stop.hidden=!direct;stop.disabled=!direct||this.owner.working||Boolean(this.nativeOriginal()||this.nativeOriginal(this.nativeOriginalKey('stop')));}
    rotationControl(this,'[data-check-original-publication]').hidden=!direct&&!this.pending;
    rotationControl(this,'[data-acknowledge]').hidden=direct||!this.pending;
    const blocked=libraryWriteBlocked(this.actionScope);
    const retainControls=refreshing&&this.refreshRetained&&!this.opening;
    for(const control of this.host.querySelectorAll('input,select,button:not([data-submit-rotation]):not([data-mode-schedule])')){
      // Layout, navigation and recovery own these controls and apply their rules below.
      if(control===this.target||this.scopedSourceActions&&control.matches?.('[data-add-rotation-board]')||control.matches?.('[data-save],[data-rotation-delete],[data-move-occurrence-left],[data-move-occurrence-right],[data-remove-rotation-occurrence],[data-stop-rotation],[data-check-original-publication],[data-acknowledge]'))continue;
      const disabled=blocked||refreshing;
      if(control.disabled!==disabled)control.disabled=disabled;
    }
    const targetDisabled=!canReadLibraryPresentation(this.actionScope)||refreshing&&!retainControls;
    if(!browsing&&this.target.disabled!==targetDisabled)this.target.disabled=targetDisabled;
    this.navigation?.sync(!canReadLibraryPresentation(this.actionScope)||refreshing&&!retainControls&&!browseCatalog);
    this.browser?.sync({layout:false});
    this.categories?.sync();
    this.layout?.sync();this.targetPreview?.update();
    rotationControl(this,'[data-save]').disabled=blocked||refreshing||this.entries.length<2;
    if(this.addCurrent){
      for(const selector of ['save','rotation-delete']){
        const control=rotationControl(this,'[data-'+selector+']');
        if(control)control.hidden=direct;
      }
      rotationControl(this,'[data-rotation-name]').closest('label').hidden=direct;
      rotationControl(this,'[data-rotation-category]').closest('label').hidden=direct;
    }
    rotationControl(this,'[data-rotation-delete]').disabled=blocked||refreshing||!this.saved||!!this.showDeleted;
    const localBlocked=this.localDraftBlocked;
    for(const control of this.host.querySelectorAll('[data-move-occurrence-left],[data-move-occurrence-right],[data-remove-rotation-occurrence]'))control.disabled=localBlocked||!this.selected;
    this.transition?.setDisabled(!this.active||localBlocked||!this.selected);
    this.carousel?.setDisabled(localBlocked);
    if(this.pending)for(const selector of ['check-original-publication','acknowledge'])rotationControl(this,'[data-'+selector+']').disabled=this.owner.working;
    this.syncSourceActions();
    this.owner.recoverySurface?.sync();
  }
  definition(){return this.validate({...(this.note?{version:2,product:'Note'}:{version:1}),frequency_minutes:Number(this.layout?.draftTiming?.frequency??rotationControl(this,'[data-frequency]').value),duration_minutes:Number(this.layout?.draftTiming?.duration??rotationControl(this,'[data-duration]').value),entries:this.entries.map(({name,...entry})=>entry)});}
  publishFromFooter(){
    const browsing=this.rotationsNav?.open,capture=browsing?this.browser.records.get(this.savedSelect.value):null;
    if(browsing&&(!capture||!this.browser.current(capture)||!capture.available))return;
    return this.scheduleMode?this.schedule(capture):this.publish(capture);
  }
  async add(identity=this.sourceIdentity){
    if(this.directRotation)return this.addNativeBoard(false);
    if(!this.active||!identity||identity===ROTATION_COLOR_FIELD_ID||!this.sourceReady(identity))return;if(this.entries.length>=120){rotationControl(this,'[data-rotation-status]').textContent=ROTATION_LABELS.RotationLimit;return;}
    await this.run(async check=>{
      const selected=this.owner.selected?.id===identity?this.owner.selected:null;
      const source=this.sourceEntries?.find(row=>row.id===identity);
      if(this.note&&identity!==ROTATION_BLANK_ID&&!source)throw libraryError('stale_page');
      const item=this.note?(identity===ROTATION_BLANK_ID?{name:'blank',message:this.noteFrame(Array.from({length:3},()=>Array(15).fill('Blank')))}
        :await this.note.readPreview(source,this.note.epoch)):(identity===ROTATION_BLANK_ID?await editorClient(this).rotationBlankSource():await editorClient(this).get(identity,source?.is_original?'get_original':'get'));check();
      const message=this.note?item.message:selected?.message??item.message;
      const entry={id:createUuid(),board:identity,message:structuredClone(message),transition:null,name:item.name};this.validate({...this.definition(),entries:[...this.entries,entry].map(({name,...value})=>value)});this.entries.push(entry);const matched=JSON.stringify(message)===JSON.stringify(item.message);(this.occurrencePresentation??=new Map()).set(entry.id,{id:entry.id,board:identity,private:matched&&(item.ownership?.private===true||item.private===true),synced:true,last_saver:matched?item.last_saver??null:null});this.selected=entry.id;this.render();
      this.owner.focusAfterElement=[...this.carousel.host.querySelectorAll('[data-occurrence]')].find(row=>row.dataset.occurrence===entry.id);
    });
  }
  addNativeBoard(current){
    const note=this.directNote;
    const workspace=this.owner.workspace;
    if(!this.canScheduleNativeTarget||!this.active||this.localDraftBlocked||this.entries.length>=120)return;
    const message=note?(current?this.noteFrame(note.visibleSnapshot.bits):note.draft.message())
      :current?workspace.session.state.current:workspace.draft.message();
    const entry={id:createUuid(),board:CAPTURED_BOARD_SOURCE_ID,message:structuredClone(message),
      transition:null,name:note?(current?ROTATION_LABELS.CurrentNote:ROTATION_LABELS.NoteDraft):current?'Current board':'Board draft'};
    this.validate({...this.definition(),entries:[...this.entries,entry].map(({name,...row})=>row)});
    this.entries.push(entry);this.selected=entry.id;this.render();
  }
  move(delta){this.moveOccurrence(this.selected,delta);}
  get localDraftBlocked(){
    return !canEditLocalLibraryDraft(this.actionScope,!this.pending&&!this.opening&&(!this.refreshPending||this.refreshRetained));
  }
  moveOccurrence(identity,delta){if(this.localDraftBlocked)return;const index=this.entries.findIndex(row=>row.id===identity),next=index+delta;if(index<0||next<0||next>=this.entries.length)return;[this.entries[index],this.entries[next]]=[this.entries[next],this.entries[index]];this.render();}
  remove(){this.removeOccurrence(this.selected);}
  removeOccurrence(identity){if(this.localDraftBlocked)return;this.entries=this.entries.filter(row=>row.id!==identity);this.occurrencePresentation?.delete(identity);if(this.selected===identity)this.selected=this.entries[0]?.id;this.render();}
  invalidate(){this.close();this.resetDraft(true);this.navigation?.clear();}
  resetDraft(force=false){if(this.localDraftBlocked&&!force)return;this.layout?.restoreDraftTiming();this.entries=[];this.occurrencePresentation=new Map();this.saved=null;this.copyMetadata=null;this.selected=null;this.savedSelect.value='';rotationControl(this,'[data-rotation-name]').value='';rotationControl(this,'[data-frequency]').value=defaultFrequency;rotationControl(this,'[data-duration]').value=defaultDuration;rotationControl(this,'[data-rotation-status]').textContent='';this.markDraftClean?.();this.render();}
  adoptOccurrencePresentation(value){validateOccurrencePresentation(value,()=>new Error('Rotation Library changed.'));this.occurrencePresentation=new Map((value.occurrences??value.definition.entries.map(entry=>({id:entry.id,board:entry.board,private:false,synced:true,last_saver:value.savers?.get(entry.id)??null}))).map(row=>[row.id,structuredClone(row)]));}
  draftEntries(value){
    this.adoptOccurrencePresentation(value);
    return structuredClone(value.definition.entries).map((entry,index)=>({
      ...entry,name:this.occurrencePresentation.get(entry.id)?.source_name??('Board '+(index+1)),
    }));
  }
  render(){this.carousel.render(this.entries,this.selected,{synced:true,occurrences:this.entries.map(entry=>this.occurrencePresentation?.get(entry.id)??null)});this.transition.show(this.entries.find(row=>row.id===this.selected)?.transition,this.product);this.sync();}
  draftSnapshot(){return JSON.stringify({name:rotationControl(this,'[data-rotation-name]').value,category:rotationControl(this,'[data-rotation-category]').value,frequency:this.layout?.draftTiming?.frequency??rotationControl(this,'[data-frequency]').value,duration:this.layout?.draftTiming?.duration??rotationControl(this,'[data-duration]').value,entries:this.entries.map(({name,...entry})=>entry)});}
  hasClearableDraft(){
    return Boolean(this.saved||this.entries.length||rotationControl(this,'[data-rotation-name]').value.trim()
      ||(this.layout?.draftTiming?.frequency??rotationControl(this,'[data-frequency]').value)!==defaultFrequency
      ||(this.layout?.draftTiming?.duration??rotationControl(this,'[data-duration]').value)!==defaultDuration);
  }
  selectSaved(){
    // Browse selection updates its rows and footer without reapplying the
    // editor's expander defaults or moving focus to the category rail.
    if(this.active&&this.rotationsNav.open)this.browser.sync();
  }
  canBrowseRetainedCatalog(){
    const authority=this.scopePage?.authority,nav=this.navigation;
    return Boolean(this.owner.canBrowseSavedMove&&this.active&&this.rotationsNav.open&&nav?.loaded&&authority
      &&nav.collection===authority.collection&&nav.policyRevision===authority.policy_revision);
  }
  categorySelected(){
    if(!this.browser||!this.active||!this.rotationsNav.open||!canReadLibraryPresentation(this.actionScope))return;
    if(this.navigation.window){
      this.rotationBrowseRead?.abort();
      this.browser.retirePreview();
      this.browser.verified=null;
      this.browser.sync();
      this.browser.offset=0;
      this.browser.extent=ROTATION_BROWSER_PAGE_SIZE;
      return this.refreshRotationBrowse();
    }
    return this.browse({metadataFirst:true});
  }
  markDraftClean(){this.cleanDraft=this.draftSnapshot();}
  async save(){
    if(this.directRotation)return;
    if(this.owner.working||editorClient(this).unresolved||this.entries.length<2)return;
    await this.run(async check=>{
      const saved=await this.draftReview.save(check,{refresh:true});
      if(!saved||saved.projected)return;
      check();
      try{await this.refreshSources(check);}
      catch{
        check();
        q(this.owner.library,'[data-error]').textContent='Rotation saved, but the Library could not refresh. Refresh Library to see it.';
      }
    });
  }
  async applyNoteRotationReceipt(result,items,base,check){
    const nav=this.navigation,delta=result.delta;
    if(!delta||!Array.isArray(items)||nav.generation!==base||delta.base_generation!==base
      ||delta.collection!==nav.collection||delta.policy_revision!==nav.policyRevision
      ||delta.generation!==result.generation||BigInt(base)+1n!==BigInt(delta.generation)
      ||delta.category_order!==null||delta.entries?.length!==0
      ||!Array.isArray(delta.rotations)||delta.rotations.length!==result.references.length)return false;
    const rows=new Map(nav.items.map(row=>[row.id,row]));
    const categories=nav.categories;
    for(const [index,row] of delta.rotations.entries()){
      const reference=result.references[index];
      if(row.kind!=='rotation'||row.id!==reference.id||row.revision!==reference.revision
        ||!categories.some(category=>category.id===row.category_id))return false;
    }
    const capturedRows=nav.items,policy=await editorClient(this).ownedPolicy(false,check);check();
    if(nav.items!==capturedRows||nav.categories!==categories||nav.generation!==base
      ||policy.collection!==delta.collection||policy.policy_revision!==delta.policy_revision
      ||policy.generation!==delta.generation)return false;
    const selected=this.savedSelect.value;
    for(const row of delta.rotations){
      const previous=rows.get(row.id);
      if(previous&&delta.definition_unchanged===true)this.browser?.adoptMetadataChange?.(previous,row,delta);
      if(row.trashed)rows.delete(row.id);else rows.set(row.id,row);
    }
    nav.moveFloors=policy.move_floors;
    nav.update(categories,sortLibraryRotationRecords([...rows.values()],false),
      {collection:policy.collection,generation:delta.generation,policyRevision:policy.policy_revision,window:null});
    if(rows.has(selected))this.savedSelect.value=selected;
    this.render();
    await readBrowseAfterReceipt(this,check,delta.definition_unchanged===true);
    return true;
  }
  async applyRotationSaveReceipt(result,{categories,args,prior},check){
    const navigation=this.navigation,base=categories.generation;
    if(!navigation.loaded||navigation.generation!==base||navigation.collection!==categories.collection
      ||navigation.policyRevision!==categories.policyRevision)return false;
    if(prior)return this.applyBrowseRotationDelta(result,prior,args.category_id,check,args.name);
    if(navigation.window)return false;
    if(this.note)return this.applyNoteRotationReceipt(result,navigation.items,base,check);
    const owner=this.owner,delta=result.delta,scope=owner.pageScope,rail=owner.categoryPage;
    const savedState=this.saved, blank=owner.rotationBlank;
    const rotationRows=navigation.items, rotationCategories=navigation.categories;
    if(!delta||owner.view!=='boards'||!scope?.authority||scope.trashed||scope.users_only||scope.recent
      ||scope.generation!==base||rail?.generation!==base
      ||blank&&blank.generation!==base
      ||delta.format!==1||delta.category_order!==null||!Array.isArray(delta.entries)||delta.entries.length!==0
      ||Object.keys(delta).some(key=>!['format','collection','base_generation','generation','policy_revision','entries','category_order','rotations','definition_unchanged'].includes(key))
      ||delta.base_generation!==base||delta.generation!==result.generation
      ||BigInt(result.generation)!==BigInt(base)+1n
      ||delta.collection!==categories.collection||delta.collection!==scope.authority.collection
      ||delta.policy_revision!==categories.policyRevision||delta.policy_revision!==scope.authority.policy_revision
      ||!Array.isArray(delta.rotations)||delta.rotations.length!==result.references.length)return false;
    const cursorKeys=['itemCursor','itemPrevious','itemNext','itemPageAnchor'];
    const cursorType=owner.client.catalog?'catalog-items':'items';
    const cursors=cursorKeys.map(key=>owner[key]);
    for(const cursor of cursors){
      if(cursor&&(cursor.collection_id!==delta.collection||cursor.generation!==delta.base_generation
        ||cursor.scope?.length!==3||cursor.scope[0]!==cursorType
        ||cursor.scope[1]!==scope.category_id||cursor.scope[2]!==false))return false;
    }
    const [saved,archived]=delta.rotations;
    if(!saved||saved.id!==args.identity||saved.revision!==savedState?.revision||saved.category_id!==args.category_id
      ||saved.name!==args.name||saved.kind!=='rotation'||saved.trashed!==false||typeof saved.can_edit!=='boolean'
      ||typeof saved.available!=='boolean'||typeof saved.private!=='boolean'||saved.ownership?.private!==saved.private
      ||result.references.length===2&&(!archived||archived.kind!=='rotation'||archived.id===saved.id
        ||archived.id!==result.references[1].id||archived.revision!==result.references[1].revision
        ||archived.trashed!==true||rotationRows.some(row=>row.id===archived.id)))return false;
    const policy=await owner.client.ownedPolicy();check();
    if(owner.view!=='boards'||owner.pageScope!==scope||owner.categoryPage!==rail||owner.rotationBlank!==blank
      ||this.saved!==savedState||this.navigation!==navigation||navigation.generation!==base
      ||navigation.items!==rotationRows||navigation.categories!==rotationCategories
      ||cursorKeys.some((key,index)=>owner[key]!==cursors[index])
      ||policy.collection!==delta.collection||policy.policy_revision!==delta.policy_revision||policy.generation!==delta.generation)return false;
    const rows=sortLibraryRotationRecords([...rotationRows.filter(row=>row.id!==saved.id),saved],false);
    owner.pageScope={...scope,generation:policy.generation};
    owner.categoryPage={...rail,generation:policy.generation};
    // A verified rotation-only commit preserves board membership and ordering.
    // Keep both page boundaries valid for the new Library generation.
    for(const [index,cursor] of cursors.entries()){
      if(cursor)owner[cursorKeys[index]]={...cursor,generation:policy.generation};
    }
    if(blank)owner.rotationBlank={...blank,generation:policy.generation};
    navigation.update(categories.entries,rows,{collection:policy.collection,generation:policy.generation,policyRevision:policy.policy_revision});
    this.applyCategoryOrder(false);
    this.markDraftClean();this.render();
    if(this.rotationsNav.open)await this.browser.read(check,{reset:false});
    return true;
  }
  async applyBrowseRotationDelta(result,target,destination,check,name){
    const owner=this.owner,nav=this.navigation,delta=result.delta,scope=owner.pageScope,rail=owner.categoryPage;
    const items=nav.items,categories=nav.categories,blank=owner.rotationBlank,deleting=destination===null;
    // Moves review a compact row and editor Delete holds only its saved identity.
    // An exact row in this window supplies the unchanged fields for both products.
    const prior=items?.find(item=>item.id===target.id);
    if(!prior||prior.revision!==target.revision||target.category_id!==undefined&&target.category_id!==prior.category_id
      ||!delta||delta.format!==1||delta.category_order!==null||!Array.isArray(delta.entries)||delta.entries.length
      ||delta.collection!==nav.collection||delta.policy_revision!==nav.policyRevision||delta.base_generation!==nav.generation
      ||delta.generation!==result.generation||!/^[0-9]+$/.test(delta.generation)||BigInt(delta.generation)!==BigInt(nav.generation)+1n
      ||result.affected!==null||result.references?.length!==1||!Array.isArray(delta.rotations)||delta.rotations.length!==1
      ||Object.keys(delta).some(key=>!['format','collection','base_generation','generation','policy_revision','entries','category_order','rotations',...(!deleting?['definition_unchanged']:[])].includes(key)))return false;
    if(!this.note&&(!scope?.authority||owner.view!=='boards'||scope.trashed||scope.users_only||scope.recent
      ||scope.generation!==nav.generation||rail?.generation!==nav.generation||blank&&blank.generation!==nav.generation
      ||scope.authority.collection!==nav.collection||scope.authority.policy_revision!==nav.policyRevision))return false;
    const [row]=delta.rotations,[reference]=result.references;
    if(!row||row.kind!=='rotation'||row.id!==prior.id||row.id!==reference.id||row.revision!==reference.revision||!/^[0-9]+$/.test(row.revision)
      ||BigInt(row.revision)!==BigInt(prior.revision)+1n||row.trashed!==deleting
      ||row.category_id!==(destination??prior.category_id)||row.name!==(name??prior.name)||row.private!==prior.private
      ||this.note&&!categories.some(category=>category.id===row.category_id)||Object.hasOwn(row,'definition')
      ||row.created_utc!==prior.created_utc||JSON.stringify(row.ownership)!==JSON.stringify(prior.ownership)
      ||JSON.stringify(row.tags)!==JSON.stringify(prior.tags)||typeof row.can_edit!=='boolean'||typeof row.available!=='boolean'
      ||(deleting?(row.available||typeof row.deleted_utc!=='string'||!Number.isFinite(Date.parse(row.deleted_utc))):
        (row.deleted_utc!==null||delta.definition_unchanged!==true)))return false;
    const keys=this.note?[]:['itemCursor','itemPrevious','itemNext','itemPageAnchor'],cursors=keys.map(key=>owner[key]);
    if(cursors.some(cursor=>cursor&&(cursor.generation!==delta.base_generation||cursor.collection_id!==delta.collection
      ||cursor.scope?.length!==3||cursor.scope[0]!== (owner.client.catalog?'catalog-items':'items')
      ||cursor.scope[1]!==scope.category_id||cursor.scope[2]!==false)))return false;
    const policy=await editorClient(this).ownedPolicy(false,check);check();
    if(!this.note&&(owner.view!=='boards'||owner.pageScope!==scope||owner.categoryPage!==rail||owner.rotationBlank!==blank)
      ||this.navigation!==nav||nav.generation!==delta.base_generation||nav.items!==items||nav.categories!==categories||keys.some((key,index)=>owner[key]!==cursors[index])
      ||policy.collection!==delta.collection||policy.policy_revision!==delta.policy_revision||policy.generation!==delta.generation)return false;
    const window=advanceRotationWindow(nav.window,delta.generation,[prior],destination);
    const next=deleting||window?.category&&window.category!==destination?items.filter(item=>item.id!==row.id):items.map(item=>item.id===row.id?row:item);
    if(!this.note){
      owner.pageScope={...scope,generation:delta.generation};owner.categoryPage={...rail,generation:delta.generation};
      for(const [index,cursor] of cursors.entries())if(cursor)owner[keys[index]]={...cursor,generation:delta.generation};
      if(blank)owner.rotationBlank={...blank,generation:delta.generation};
    }
    nav.moveFloors=policy.move_floors;
    const selected=this.savedSelect.value;
    this.browser?.adoptMetadataChange?.(prior,row,delta);
    nav.update(categories,next,{collection:policy.collection,generation:delta.generation,policyRevision:policy.policy_revision,window});
    if(next.some(item=>item.id===selected))this.savedSelect.value=selected;
    if(this.note)this.render();
    await readBrowseAfterReceipt(this,check,!deleting);
    return true;
  }
  async load(){
    if(this.showDeleted||this.owner.working||editorClient(this).unresolved)return;
    const row=this.navigation.items?.find(row=>row.id===this.savedSelect.value);if(!row?.can_edit)return;
    // Capture metadata before awaiting review. A later selection cannot redirect
    // this Edit, and a changed/deleted destination cannot replace the draft.
    const target={id:row.id,revision:row.revision};
    await this.run(async check=>{
      if(this.draftSnapshot()!==this.cleanDraft){
        const decision=await this.draftReview.draft();check();
        if(decision==='cancel')return;
        if(decision==='save'&&!await this.draftReview.save(check))return;
        check();
      }
      const value=await this.request('rotation_get',{identity:target.id,presentation:true});check();
      if(value.id!==target.id||value.revision!==target.revision||value.trashed||!value.can_edit)throw new Error('Rotation Library changed.');
      validateRotation(value.definition,this.owner.workspace.values,this.product);
      const entries=this.draftEntries(value);
      this.layout?.restoreDraftTiming();
      this.copyMetadata=null;
      this.saved={id:value.id,revision:value.revision,category_id:value.category_id,private:value.private===true};
      this.entries=entries;
      this.selected=this.entries[0]?.id;
      rotationControl(this,'[data-rotation-name]').value=value.name;rotationControl(this,'[data-frequency]').value=value.definition.frequency_minutes;rotationControl(this,'[data-duration]').value=value.definition.duration_minutes;rotationControl(this,'[data-rotation-category]').value=value.category_id;
      this.markDraftClean();
      await this.showNavigation('boards',check);
      this.render();
    });
  }
  useHistory(read,current,options){return new RotationHistoryTransfer(this).load(read,current,options);}
  setPublicationMode(schedule){
    if(this.owner?.working)return;
    this.scheduleMode=schedule;
    const timing=this.layout?.scheduleTiming;
    if(timing){
      if(schedule&&!timing.local.value)timing.local.value=this.layout.suggestedDate();
      timing.calendar.sync();
      rotationControl(this,'[data-publication]').dataset.scheduleMode=String(schedule);
    }
    rotationControl(this,'[data-mode-now]').setAttribute('aria-pressed',String(!schedule));
    rotationControl(this,'[data-mode-schedule]').setAttribute('aria-pressed',String(schedule));
    rotationControl(this,'[data-submit-rotation]').textContent=schedule?UI_LABELS.ScheduleHeading:UI_LABELS.PublishNow;
  }
  useSaved(read,current){return new RotationHistoryTransfer(this).load(read,current,{preserveSavedIdentity:true});}
  async delete(){
    const target=this.saved;
    if(!target||this.showDeleted)return;
    const {collection,generation,policyRevision}=this.navigation;
    await this.run(async check=>{
      const current=()=>{check();if(this.saved!==target)throw libraryError('stale_revision');};
      const result=await deleteSavedRotation(this,target,{collection,generation,policyRevision},current);
      if(!result)return;
      this.resetDraft(true);
      if(!result.delta||!await this.applyBrowseRotationDelta(result,target,null,check))await this.refreshSources(check);
    });
  }
  savedPublicationCurrent(row,revision){
    return row.available&&this.savedSelect.value===row.id&&row.revision===revision
      &&this.browser.current(row,{inFlight:true});
  }
  async schedule(capture=null){
    if(capture&&(!this.browser.current(capture)||!capture.available))return;
    if(capture&&this.directRotation)return;
    const source=capture?{identity:capture.id,revision:capture.revision}:null;
    const timing=this.layout?.scheduleTiming,panel=this.owner.workspace.schedulePanel;
    if(!timing||!panel||!this.scheduleMode||(capture?.definition.entries.length??this.entries.length)<2||this.pending||!this.target.value||!timing.local.reportValidity())return;
    const definition=structuredClone(capture?.definition??this.definition()),signature=JSON.stringify(definition),local=timing.local.value,repeat=timing.repeat.value;
    const rotationPrivate=capture?capture.private===true:this.saved?.private===true||this.copyMetadata?.private===true
      ||definition.entries.some(entry=>this.occurrencePresentation?.get(entry.id)?.private===true);
    return this.run(async check=>{
      const direct=this.directRotation,directTarget=this.nativeTarget,selection=this.targetSelectionRevision;
      if(direct&&(!this.canScheduleNativeTarget||!directTarget
        ||this.nativeOriginal()||this.nativeOriginal(this.nativeOriginalKey('stop'))))return;
      const target=direct?directTarget.entry_id:await this.activateTarget(check);check();
      const valid=()=>{check();if(panel!==this.owner.workspace.schedulePanel||!this.scheduleMode||this.pending
        ||selection!==this.targetSelectionRevision
        ||direct&&(!this.directRotation||this.nativeTarget?.entry_id!==directTarget.entry_id||!this.canScheduleNativeTarget)
        ||target!==this.target.value||local!==timing.local.value||repeat!==timing.repeat.value
        ||(capture?this.directRotation||!this.savedPublicationCurrent(capture,source.revision)
          ||signature!==JSON.stringify(capture.definition)
          :signature!==JSON.stringify(this.definition())))throw libraryError('library_session_changed');};
      valid();
      await panel.createRotationInline({target_id:target,message:{version:1,kind:'rotation',definition},options:{},local,repeat},
        valid,rotationControl(this,'[data-submit-rotation]'),target,source,rotationPrivate);
    });
  }
  reviewPublication(prepared,entries=this.entries){
    const title=prepared.acknowledge?'Acknowledge the original publication?':
      prepared.active_run?'Override the running rotation?':'Publish rotation?';
    const help=prepared.acknowledge?'Review the current board. Acknowledging sends nothing.':
      (prepared.active_run?'Another user has a rotation running. ':'')+
      (prepared.quiet_blocked?'Quiet Hours are active. ':'')+'Approve this captured rotation and target.';
    return showCapturedReview(this.owner.workspace.shadowRoot,{
      title,help,details:prepared.name,
      approve:prepared.acknowledge?'acknowledge uncertainty':prepared.active_run?'override':'publish rotation',
      paint:host=>{
        if(prepared.acknowledge)this.owner.board(host,prepared.current);
        else new RotationCarousel(host,(card,message)=>this.owner.board(card,message)).render(entries);
      },
      track:(dialog,closed)=>{if(dialog||this.reviewDialog===closed)this.reviewDialog=dialog;},
    });
  }
  async publish(capture=null){
    if(this.directRotation)return capture?undefined:this.publishNativeRotation();
    if((capture?.definition.entries.length??this.entries.length)<2)return;
    if(capture&&(!this.browser.current(capture)||!capture.available))return;
    const captured=capture?{definition:structuredClone(capture.definition),name:capture.name,
      source_id:capture.id,revision:capture.revision}:null;
    await this.run(async check=>{
    if(this.pending){this.sync();return;}
    const selection=this.targetSelectionRevision;
    const activeTarget=await this.activateTarget(check);check();
    await this.discoverPending(check);if(this.pending){this.sync();return;}
    const definition=captured?.definition??this.definition(),policy=this.note?await editorClient(this).ownedPolicy(false,check):await this.request('schedules');check();
    const targetId=this.note?activeTarget:policy.targets?.find(row=>row.id===this.target.value)?.id;
    const publicationKey=this.publicationKey;
    const valid=()=>{
      check();
      if(publicationKey!==this.publicationKey||!targetId||targetId!==this.target.value||selection!==this.targetSelectionRevision
        ||capture&&!this.savedPublicationCurrent(capture,captured.revision))
        throw libraryError('library_session_changed');
    };
    valid();
    const source=captured?{source_id:captured.source_id,revision:captured.revision}:{};
    const operation=createUuid(),prepared=await this.request('rotation_publish_prepare',{operation,target:targetId,name:captured?.name??(rotationControl(this,'[data-rotation-name]').value.trim()||'Rotation'),definition,...source},this.note?policy:null);valid();
    const confirmed=prepared.quiet_blocked||prepared.active_run?await this.reviewPublication(prepared,definition.entries):false;valid();
    if((prepared.quiet_blocked||prepared.active_run)&&!confirmed)return;
    this.pending={collection:policy.collection,operation,target:targetId};this.sync();
    const result=await this.request('rotation_publish_execute',{operation,permit:prepared.permit,confirmed});valid();
    const unresolved=['uncertain','publishing'].includes(result.state);
    if(!unresolved)this.pending=null;
    const message=result.state==='running'?'':unresolved
      ?'Publication is not confirmed. Check the original result.':'Rotation start was blocked.';
    boardFeedback(rotationControl(this,'[data-rotation-status]'),message,result.state==='running'?'idle':'error');if(result.state==='running')savedFeedback(rotationControl(this,'[data-submit-rotation]'));this.sync();
  });}
  async original(){
    if(this.directRotation)return this.reviewNativeOriginal();
    const pending=this.pending;
    if(!pending)return;
    await this.run(async check=>{
      const result=await readRotationOriginal(this,pending,check);
      if(acceptRotationOriginal(this,result))return;
      rotationControl(this,'[data-rotation-status]').textContent='An original rotation remains uncertain. Check or acknowledge it before publishing.';
      this.sync();
    });
  }
  nativeOriginalKey(intent='start'){
    const user=this.owner.workspace._hass?.user,target=this.nativeTarget;
    return user?.is_admin===true&&user.id&&target
      ?'vestahome.native-rotation.'+JSON.stringify(intent==='start'?[user.id,target.entry_id]:[user.id,target.entry_id,intent]):null;
  }
  nativeOriginal(key=this.nativeOriginalKey()){
    const retained=key&&(this.nativeOriginals?.get(key)??readOriginalCheckpoint(key));
    return validScheduleId(retained?.operation)?retained.operation:null;
  }
  retainNativeOriginal(key,operation){
    requireOriginalCheckpoint(key,{operation});
    (this.nativeOriginals??=new Map()).set(key,{operation});
  }
  forgetNativeOriginal(key,operation){
    if(this.nativeOriginals?.get(key)?.operation===operation)this.nativeOriginals.delete(key);
    forgetOriginalCheckpoint(key,value=>value.operation,operation);
  }
  nativeRotationRequest(check){
    const target=this.nativeTarget,workspace=this.owner.workspace,hass=workspace._hass,product=this.product;
    const selection=this.targetSelectionRevision;
    const authority=captureBrowserAuthority(hass);
    const current=()=>{
      check();
      return this.directRotation&&this.product===product&&this.nativeTarget?.entry_id===target?.entry_id
        &&this.targetSelectionRevision===selection&&authority(workspace._hass)
        &&workspace._hass?.connection?.connected!==false;
    };
    const request=async fields=>{
      const result=await exchangeSchedulePayload(hass,{type:'vestahome/schedules',
        payload:JSON.stringify({target_id:target.entry_id,...fields})},current);
      if(!current()||result?.target_id!==target.entry_id)throw libraryError('library_session_changed');
      return result.original;
    };
    const readCurrent=async()=>{
      if(!current())throw libraryError('library_session_changed');
      const reply=await hass.callWS({type:'vestahome/refresh',entry_id:target.entry_id,...(product==='Note'?{product}:{})});
      if(!current()||reply?.read_success!==true||reply.stale!==false)throw libraryError('target_unavailable');
      validateMessage(reply.current,workspace.values,product);
      return reply.current;
    };
    return {target,current,request,product,readCurrent};
  }
  verifyNativeOriginal(original,operation){
    if(original?.operation!==operation||!rotationRunStates.has(original.state))
      throw libraryError('invalid_library_response');
    return original.state;
  }
  publishNativeRotation(){
    const key=this.nativeOriginalKey();
    if(!key||this.nativeOriginal(key)||this.nativeOriginal(this.nativeOriginalKey('stop'))||!this.canPublishNativeTarget||this.scheduleMode||this.entries.length<2)return;
    return this.run(async check=>{
      const {target,current,request}=this.nativeRotationRequest(check);
      const definition=structuredClone(this.definition()),signature=JSON.stringify(definition),operation=createUuid();
      const admitted=()=>current()&&key===this.nativeOriginalKey()&&!this.scheduleMode
        &&this.target.value===target.entry_id&&signature===JSON.stringify(this.definition())&&this.canPublishNativeTarget;
      const dispatch=async confirmed=>{
        if(!admitted())return;
        this.retainNativeOriginal(key,operation);
        let original;
        try{original=await request({op:'rotation_start',operation,definition,confirmed});}
        catch(error){
          if(['quiet_hours','invalid_schedule_request','rotation_minimum','rotation_source',
            'connected_policy_required'].includes(error.code))this.forgetNativeOriginal(key,operation);
          throw error;
        }
        const state=this.verifyNativeOriginal(original,operation);
        if(state!=='uncertain')this.forgetNativeOriginal(key,operation);
        boardFeedback(rotationControl(this,'[data-rotation-status]'),state==='active'?'Rotation started.'
          :state==='uncertain'?'Rotation delivery is uncertain. Check the original outcome.':'Rotation outcome: '+state+'.');
        this.sync();
      };
      try{await dispatch(false);}
      catch(error){
        if(error.code!=='quiet_hours')throw error;
        if(admitted()&&await this.reviewPublication({quiet_blocked:true,name:target.name},definition.entries))
          await dispatch(true);
      }
    });
  }
  stopNativeRotation(){
    const key=this.nativeOriginalKey('stop');
    if(!key||this.nativeOriginal(key)||this.nativeOriginal())return;
    return this.run(async check=>{
      if(key!==this.nativeOriginalKey('stop'))return;
      const {current,request}=this.nativeRotationRequest(check);
      const original=await request({op:'rotation_active'});
      if(!current())return;
      const status=rotationControl(this,'[data-rotation-status]');
      if(!original){boardFeedback(status,'No Rotation is running.');return;}
      if(!validScheduleId(original.operation)||!Number.isSafeInteger(original.revision)
        ||!['active','uncertain'].includes(original.state))throw libraryError('invalid_library_response');
      if(original.state==='uncertain'){
        boardFeedback(status,'Rotation delivery is uncertain. Check the original outcome.');
        return;
      }
      const {operation,revision}=original;
      this.retainNativeOriginal(key,operation);
      const stopped=await request({op:'rotation_stop',operation,revision});
      this.showNativeStopOutcome(key,operation,stopped,status);
    });
  }
  showNativeStopOutcome(key,operation,original,status){
    const state=this.verifyNativeOriginal(original,operation);
    this.forgetNativeOriginal(key,operation);
    boardFeedback(status,state==='interrupted'?'Rotation stopped.':state==='active'
      ?'The original Stop did not interrupt this Rotation.':state==='uncertain'
        ?'Rotation delivery is uncertain. Check the original outcome.':'Original Rotation outcome: '+state+'.');
    this.sync();
  }
  reviewNativeOriginal(){
    if(!this.nativeTarget)return;
    return this.run(async check=>{
      const {current,request,readCurrent,product}=this.nativeRotationRequest(check);
      const workspace=this.owner.workspace;
      const key=this.nativeOriginalKey(),operation=this.nativeOriginal(key);
      const status=rotationControl(this,'[data-rotation-status]');
      const stopKey=this.nativeOriginalKey('stop'),stopOperation=this.nativeOriginal(stopKey);
      if(stopOperation){
        const stopped=await request({op:'rotation_stop_original',operation:stopOperation});
        this.showNativeStopOutcome(stopKey,stopOperation,stopped,status);
        return;
      }
      if(operation){
        const recovered=await request({op:'rotation_start_original',operation});
        if(!recovered){
          const frame=await readCurrent();
          if(!await this.reviewPublication({current:frame,acknowledge:true})||!current()
            ||this.nativeOriginal(key)!==operation||JSON.stringify(frame)!==JSON.stringify(await readCurrent()))return;
          if(!current()||this.nativeOriginal(key)!==operation)return;
          if(await request({op:'rotation_start_original',operation})){
            boardFeedback(status,'The original became available. Check it before starting another Rotation.');
            return;
          }
          this.forgetNativeOriginal(key,operation);
          boardFeedback(status,ROTATION_LABELS.NoteRotationOriginalReviewed);
          this.sync();return;
        }
        const state=this.verifyNativeOriginal(recovered,operation);
        if(state!=='uncertain'){
          this.forgetNativeOriginal(key,operation);
          boardFeedback(status,'Original Rotation outcome: '+state+'. No publication was sent.');
          this.sync();return;
        }
      }
      const original=await request({op:'rotation_original'});
      if(original===null){boardFeedback(status,'No uncertain Rotation for this board.');return;}
      if(operation&&original.operation!==operation)throw libraryError('library_session_changed');
      if(!validScheduleId(original?.operation)||!Number.isSafeInteger(original.revision)||original.revision<1)
        throw libraryError('invalid_library_response');
      validateMessage(original.frame,workspace.values,product);
      if(!await this.reviewPublication({current:original.frame,acknowledge:true}))return;
      if(!current())throw libraryError('library_session_changed');
      const settled=await request({op:'rotation_acknowledge',operation:original.operation,
        revision:original.revision,frame:original.frame,confirm:true});
      if(!current()||settled!==null)throw libraryError('library_session_changed');
      if(operation)this.forgetNativeOriginal(key,operation);
      boardFeedback(status,ROTATION_LABELS.NoteRotationOriginalReviewed);
      this.sync();
    });
  }
  async activateTarget(check){
    if(this.note){
      const physical=this.physicalNote;
      if(physical&&(!this.physicalNoteBinding||this.scheduleMode)){
        const selected=this.target.value;
        if(selected!==(this.physicalNoteBinding?.shared_board??physical.entry_id))throw libraryError('library_session_changed');
        await this.request('targets_activate');check();
        await this.targetPreview.refreshTargets(check);check();
        if(this.physicalNote?.entry_id!==physical.entry_id||this.target.value!==selected)throw libraryError('library_session_changed');
        this.targetPreview.populate(this.physicalNoteBinding?.shared_board??selected);
      }
      const target=physical?this.physicalNoteBinding?.shared_board:VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
      if(!target||this.target.value!==target)throw libraryError('library_session_changed');
      await this.currentNote(check);
      if(this.target.value!==target)throw libraryError('library_session_changed');
      return target;
    }
    const selected=this.target.value,native=this.targetPreview.native();
    if(!selected||!native)throw libraryError('library_session_changed');
    const catalog=await this.request('targets_activate');check();
    if(catalog?.format!==1||catalog.collection!==this.owner.pageScope?.authority?.collection||!Array.isArray(catalog.targets)||catalog.targets.length>256)throw libraryError('invalid_library_response');
    await this.targetPreview.refreshTargets(check);check();
    if(this.target.value!==selected)throw libraryError('library_session_changed');
    const row=workspaceTarget(this.owner.workspace,native.entry_id,'Flagship');
    if(!row?.shared_board||native.shared_board&&row.shared_board!==native.shared_board||!catalog.targets.some(target=>target.id===row.shared_board))throw libraryError('library_session_changed');
    this.targetPreview.populate(row.shared_board);
    return this.target.value;
  }
  async discoverPending(check){
    if(this.pending||!this.target.value||this.note&&this.physicalNote&&!this.physicalNoteBinding)return;
    // A fresh native target has no portable execution identity until an explicit
    // action activates it. Selecting it still permits a read-only live preview.
    const native=this.note?null:this.targetPreview?.native();if(native&&!native.shared_board)return;
    const target=this.target.value,selection=this.targetSelectionRevision,key=this.publicationKey;
    const result=await this.request('rotation_publish_pending',{target});check();
    if(key!==this.publicationKey||target!==this.target.value||selection!==this.targetSelectionRevision)throw libraryError('library_session_changed');
    if(result!==null){if(result?.target!==target||result.state!=='uncertain'||typeof result.operation!=='string'||result.archived!==false||Object.hasOwn(result,'definition')||Object.hasOwn(result,'permit'))throw new Error('Original unavailable.');this.pending={collection:result.collection,operation:result.operation,target};rotationControl(this,'[data-rotation-status]').textContent='An original rotation remains uncertain. Check or acknowledge it before publishing.';}
  }
  async acknowledge(){
    const pending=this.pending;
    if(!pending)return;
    await this.run(async check=>{
      const current=()=>{
        check();
        if(this.pending!==pending)throw libraryError('library_session_changed');
      };
      const capture=async original=>{
        if(this.note){const snapshot=await this.currentNote(current);current();return {original,current:this.noteFrame(snapshot.bits),revision:snapshot.revision};}
        const observed=await this.request('target_observed',{target:pending.target});current();
        if(observed?.format!==1||observed.collection!==pending.collection||observed.target!==pending.target)
          throw libraryError('library_session_changed');
        validateMessage(observed.message,this.owner.workspace.values);
        return {original,current:observed.message};
      };
      const original=await readRotationOriginal(this,pending,current);
      if(acceptRotationOriginal(this,original))return;
      const reviewed=await capture(original);
      if(!await this.reviewPublication({current:reviewed.current,acknowledge:true}))return;
      const result=await readRotationOriginal(this,pending,current);
      if(result&&original&&(BigInt(result.revision)<BigInt(original.revision)
        ||result.state!==original.state&&result.revision===original.revision)){
        boardFeedback(rotationControl(this,'[data-rotation-status]'),'The original outcome changed. Check it again before acknowledging.','error');
        return;
      }
      if(acceptRotationOriginal(this,result))return;
      const fresh=await capture(result);
      if(JSON.stringify(fresh)!==JSON.stringify(reviewed)){
        boardFeedback(rotationControl(this,'[data-rotation-status]'),'The current board or original outcome changed. Review it again before acknowledging.','error');
        return;
      }
      if(reviewed.original?.state==='uncertain'){
        const acknowledged=await this.request('rotation_publish_acknowledge',{operation:pending.operation,revision:reviewed.original.revision,confirmed:true});
        current();
        if(!matchesOriginal(pending,acknowledged)||acknowledged.state!=='acknowledged'
          ||acknowledged.revision!==String(BigInt(reviewed.original.revision)+1n))throw libraryError('invalid_library_response');
        acceptRotationOriginal(this,acknowledged);
        return;
      }
      current();this.pending=null;boardFeedback(rotationControl(this,'[data-rotation-status]'));this.sync();
    });
  }
}
