import { EDIT_TEXT, ROWS, COLUMNS, CELL_COUNT, transitionIntensity, boardTransitionOptions, applicationPreviewTimeline, PreviewPlayer } from './editor.js';
import {dialogChrome,savedFeedback,showCapturedReview} from './dialog-chrome.js';
import {VestaHomeView,setText} from './board-view.js';
import './dashboard-card.js';
import {actionIcon} from './action-icons.js';
import { styles } from './styles.js';
import { UI_LABELS } from './board-labels.js';
import { LibraryPanel } from './library-panel.js';
import { HistoryPanel } from './history-panel.js';
import { PlaygroundGuide,help } from './playground-guide.js';
import { INLINE_SCHEDULE_RECOVERY,SchedulePanel } from './schedule-panel.js';
import {ManagePanel} from './manage-panel.js';
import {SettingsPanel} from './settings-panel.js';
import {LiveBoardFavorite} from './live-board-favorite.js';
import {authorBadge,ASSISTANT_AUTHOR} from './author-badge.js';
import {WorkspaceErrorOverlay} from './workspace-error.js';
import {retainReconnectDraft,restoreReconnectDraft} from './reconnect-draft.js';
import {boardFeedback} from './board-feedback.js';
import {boardDisplayName,boardIdentity,installBoardTargetPicker,visibleConfiguredTargets} from './board-identity.js';
import {brandMark} from './brand-mark.js';
import {ThemedTitles} from './themed-tooltip.js';
import {DashboardHandoff,DASHBOARD_ACTION_LABEL} from './dashboard-handoff.js';
import {watchRefresh} from './refresh-subscription.js';
export {renderBoard} from './board-renderer.js';

import {transitionPicker,wireTransitionTuning,syncTransitionTuning} from './transition-controls.js';
import {publicationControls} from './publication-controls.js';
import {installBoardColors} from './board-editor-colors.js';
import {bindBoardEditorPointer,boardCellAt,boardEditingSurface,routeBoardEditorKey} from './board-editor-input.js';
import {NotePlayground} from './note-playground.js';
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,noteBoardIdentity,physicalNoteTargets,readCurrentNote,readNoteSnapshot} from './note-board-settings.js';
import {BOARD_SETTINGS_TEXT} from './settings-text.js';
import {renderNotePreview} from './board-renderer.js';
class VestaHomeWorkspace extends VestaHomeView {
  restoreReconnectDraft(){restoreReconnectDraft(this);}
  syncWorkspaceError(){
    this.errorOverlay ||= new WorkspaceErrorOverlay(this,()=>this.load());
    this.errorOverlay.syncWorkspace(()=>this.syncWorkspaceError());
  }
  disconnectedCallback() {
    retainReconnectDraft(this);
    this.dashboardHandoff?.disconnect();
    this.errorOverlay?.dispose();
    // A detached native capture may never receive compositionend. Keep the
    // committed draft, but never retain a half-composed input session on return.
    this.composing=false;
    this.publicationReview?.close();
    this.stopPreview();this.dragPointer=null;
    this.dispatchEvent(new Event('vestahome-workspace-detached'));
    if (this.input) this.input.value='';
    this.colorDialog?.close();
    if(this.transitionPicker) this.transitionPicker.open=false;
    this.guide?.close();
    this.tooltips?.disconnect();
    this.settingsPanel?.close();
    super.disconnectedCallback();
    this.previewPaint=null;
  }
  build() {
    if (this.current) { this.tooltips?.connect();this.updatePicker();this.libraryPanel?.connect(this._hass);this.historyPanel?.connect(this._hass);this.schedulePanel?.connect(this._hass);this.guide?.connect();return; }
    this.setAttribute('workspace','');
    this.shadowRoot.innerHTML = `<style>${styles}</style>
      <header><span data-brand></span><h1>VestaHome Assistant</h1></header>
      <main><span data-name hidden></span>
      <section class="panel" aria-label="${UI_LABELS.LiveBoardHeading}"><div class="heading live-heading"><select data-picker aria-label="${UI_LABELS.WorkspaceBoardLabel}"></select></div><div class="workspace-board"><div class="board" data-current role="img" aria-describedby="read-health"></div><nav class="board-action-rail" aria-label="Live board actions"><button type="button" data-add-dashboard disabled aria-label="${DASHBOARD_ACTION_LABEL}" title="${DASHBOARD_ACTION_LABEL}">${actionIcon('addDashboard')}</button><button type="button" data-favorite-board disabled aria-pressed="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z"/></svg></button><button data-refresh title="refresh" aria-label="refresh"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 4v6h-6M20 10a8 8 0 1 0 0 5"/></svg></button></nav></div><div class="foot"><span id="read-health" class="muted" data-health role="status" aria-atomic="true"></span></div></section>
      <section class="panel"><div class="heading"><h2 data-playground-heading>${UI_LABELS.Playground}</h2><span class="accent">editable</span></div>
      <div class="workspace-board">${boardEditingSurface('position')}<nav class="board-action-rail" data-guide-host aria-label="Playground help"></nav></div>
      <div id="position" class="sr-only" aria-live="polite"></div>
      <div class="actions command-bar" aria-label="Board commands">
        <div class="library-actions" aria-label="Draft and Library actions"><button data-clear>${UI_LABELS.ClearPlayground}</button><button data-copy-live title="${UI_LABELS.CopyLiveHelp}">${UI_LABELS.CopyLive}</button><button data-library disabled title="${UI_LABELS.OpenLibraryTooltip}">${UI_LABELS.OpenLibraryButton}</button></div>
        <section class="command-group" data-alignment-group aria-labelledby="alignment-heading"><h3 id="alignment-heading">${UI_LABELS.AlignmentLabel}</h3><div data-alignment-host></div></section>
        <section class="command-group transition-group" aria-labelledby="transition-heading"><h3 id="transition-heading">${UI_LABELS.TransitionsHeading}</h3><div class="transition-body"><div data-transition-host></div><div data-tuning-host></div></div><div data-transition-footer></div></section>
        <section class="command-group publish-group" aria-labelledby="publish-heading"><h3 id="publish-heading">${UI_LABELS.PublishHeading}</h3>${publicationControls()}</section>
        <nav class="action-rail" aria-label="Workspace actions"><button data-open-manage disabled aria-label="${UI_LABELS.OpenManage}" title="${UI_LABELS.OpenManage}">${actionIcon('manage')}</button><button data-save-board disabled aria-label="${UI_LABELS.Save}" title="${UI_LABELS.SaveBoardHeading}">${actionIcon('save')}</button><button data-settings type="button" aria-label="${UI_LABELS.Settings}" title="${UI_LABELS.Settings}">${actionIcon('settings')}</button></nav>
      </div></section>
      <div data-error class="error" role="alert"></div><div class="notice muted" data-notice role="status" aria-atomic="true"></div></main>`;
    this.wireCommon();
    this.dashboardHandoff=new DashboardHandoff(this);
    this.buildTransitionPicker();
    this.buildTransitionControls();
    this.buildAlignmentControls();
    this.shadowRoot.querySelector('[data-brand]').replaceWith(brandMark('workspace-brand'));
    this.notePlayground=new NotePlayground(this.capabilities,()=>this._hass,()=>{
      this.updatePicker();
      this.update();
      this.noteCurrentWatch?.poke();
    },()=>this.libraryPanel?.client,review=>this.showPhysicalNoteReview(review),()=>this.capabilities?.virtual_note_connected===true);
    this.tooltips=new ThemedTitles(this.shadowRoot);
    this.picker = this.shadowRoot.querySelector('[data-picker]');
    this.updatePicker();
    this.picker.onchange=()=>this.selectEditorTarget(this.picker.value);
    this.input = this.shadowRoot.querySelector('[data-input]');
    this.preview = this.shadowRoot.querySelector('[data-draft]');
    this.error = this.shadowRoot.querySelector('[data-error]');
    this.clearButton=this.shadowRoot.querySelector('[data-clear]');this.clearButton.onclick=()=>this.clearDraft();
    this.position = this.shadowRoot.querySelector('#position');
    const workspace=this;
    bindBoardEditorPointer(this.input,{
      get pointer(){return workspace.dragPointer;},
      set pointer(value){workspace.dragPointer=value;},
      cellAt:event=>this.cellAt(event),
      select:(index,extend)=>this.edit(()=>this.draft.select(index,extend)),
    });
    this.input.oncontextmenu = event => { event.preventDefault(); if(event.clientX||event.clientY) {const index=this.cellAt(event);if(!this.draft.indices().includes(index))this.edit(()=>this.draft.select(index));} this.openColors(event); };
    this.input.oncopy = event => this.copyClipboardEvent(event);
    this.input.oncut = event => this.copyClipboardEvent(event,true);
    this.buildColorPicker();
    this.input.addEventListener('compositionstart', () => { this.composing=true; });
    this.input.addEventListener('compositionend', () => { this.composing=false; this.flushInput(); });
    this.input.oninput = event => { if (!this.composing && !event.isComposing) this.flushInput(); };
    this.input.onpaste = event => {
      event.preventDefault();
      this.edit(()=>{
        if(!event.clipboardData)throw new Error(EDIT_TEXT.clipboardUnavailable);
        const text=event.clipboardData.getData('text/plain');
        const pasted=this.draft.paste(text,this.notePlayground?.active?this.notePlayground.values:this.values);
        this.copyNotice.textContent=pasted.text?EDIT_TEXT.textPasted:pasted.count===1?EDIT_TEXT.pasted(pasted.value):EDIT_TEXT.pastedRange(pasted.count);
      });this.input.value='';
    };
    this.input.onbeforeinput = event => {
      if (event.isComposing || this.composing) return;
      if (['deleteContentBackward','deleteContentForward'].includes(event.inputType)) { event.preventDefault(); this.edit(()=>this.draft.erase(event.inputType==='deleteContentBackward')); }
      if (event.inputType==='insertLineBreak') { event.preventDefault(); this.edit(()=>this.draft.nextRow()); }
      if (event.inputType==='historyUndo'||event.inputType==='historyRedo') { event.preventDefault(); this.edit(()=>this.draft.history(event.inputType==='historyRedo')); }
    };
    this.input.onkeydown = event => this.key(event);
    this.send = this.shadowRoot.querySelector('[data-send]');
    const badge=authorBadge(ASSISTANT_AUTHOR);badge.classList.add('main-author-badge');this.picker.parentElement.append(badge);
    this.send.onclick = () => {
      if (this.schedulePanel?.scheduledMode) return this.schedulePanel.createInline();
      if(this.notePlayground?.active){
        try {const options=this.readTransition();this.stopPreview();return this.notePlayground.publish(options,()=>JSON.stringify(this.readTransition())===JSON.stringify(options));}
        catch(error){this.error.textContent=error.message;return;}
      }
      return this.publishFlagshipDraft();
    };
    this.libraryPanel=new LibraryPanel(this,this.capabilities,this.paintBoard.bind(this));this.libraryPanel.connect(this._hass);this.historyPanel=new HistoryPanel(this,this.capabilities,this.paintBoard.bind(this));this.historyPanel.connect(this._hass);
    help(this.shadowRoot.querySelector('[data-clear]'),UI_LABELS.ClearPlaygroundTooltip);
    help(this.playButton,UI_LABELS.PreviewTransitionTooltip);
    help(this.stepSize,UI_LABELS.TransitionStepSizeTooltip);
    help(this.stepDelay,UI_LABELS.TransitionIntervalTooltip+' 0 means device default. Preview timing is simulated.');
    this.guide=new PlaygroundGuide(this);
    this.schedulePanel=new SchedulePanel(this,this.paintBoard.bind(this));
    this.managePanel=new ManagePanel(this,this.historyPanel,this.schedulePanel);
    this.settingsPanel=new SettingsPanel(this);
    this.liveFavorite=new LiveBoardFavorite(this);
    this.wireNoteActions();
    this.update();
  }
  get specialBit(){return this.notePlayground?.active?'Heart':super.specialBit;}
  applyBoardAppearance(){
    if(!this.notePlayground?.active){super.applyBoardAppearance();return;}
    const {appearance}=this.notePlayground.physicalTarget??noteBoardIdentity(this.notePlayground.snapshot);
    if(this.getAttribute('finish')!==appearance)this.setAttribute('finish',appearance);
    if(this.getAttribute('special-bit')!=='Heart')this.setAttribute('special-bit','Heart');
  }
  get canCopyLive(){return this.notePlayground?.active?this.notePlayground.canCopy:super.canCopyLive;}
  async publishFlagshipDraft(){
    const session=this.session,draft=this.draft;
    if(!session.canSend||this.publicationReview?.open)return;
    const generation=session.generation,revision=draft.revision,target=session.entryId;
    const quiet=session.quietBlocked,uncertain=session.state?.publish_status==='delivery_uncertain';
    const current=()=>this.isConnected!==false&&this.session===session&&session.generation===generation
      &&session.entryId===target&&session.canSend&&!this.notePlayground?.active&&this.draft===draft&&draft.revision===revision
      &&session.quietBlocked===quiet&&(session.state?.publish_status==='delivery_uncertain')===uncertain;
    try{
      const options=this.readTransition();
      if(quiet||uncertain){
        const frame=draft.message(),name=this.capabilities.boards?.find(board=>board.entry_id===target)?.name;
        const approved=await this.showWorkspacePublicationReview({
          title:uncertain?'Review a new publication attempt?':'Publish during Quiet Hours?',
          help:[uncertain?'The previous delivery is uncertain. Approving sends this draft as a new attempt.':'',
            quiet?'Quiet Hours approval applies to this publication only.':''].filter(Boolean).join(' '),
          details:name,approve:UI_LABELS.PublishNow,
          paint:host=>this.paintBoard(host,frame.bits.flat(),this.capabilities.display),
        });
        if(!approved||!current()||JSON.stringify(this.readTransition())!==JSON.stringify(options))return;
      }
      if(quiet)options.quiet_override=true;
      this.stopPreview();
      this.error.textContent='';
      await session.send(draft,options.strategy,options);
    }catch(error){this.error.textContent=error.message;}
  }

  showWorkspacePublicationReview(review){
    return showCapturedReview(this.shadowRoot,{...review,track:(dialog,closed)=>{
      if(dialog||this.publicationReview===closed)this.publicationReview=dialog;
    }});
  }

  showPhysicalNoteReview({kind,target,frame}){
    const quiet=kind==='quiet';
    return this.showWorkspacePublicationReview({
      title:quiet?'Publish during Quiet Hours?':'Acknowledge the original publication?',
      help:quiet?'Approve this captured draft for one publication.':
        'Check the current board before clearing the original. This will not resend the draft.',
      details:target.name,
      approve:quiet?UI_LABELS.PublishNow:'acknowledge uncertainty',
      paint:host=>renderNotePreview(host,frame.bits.flat(),this.capabilities.display,boardDisplayName(target,this.hass)),
    });
  }

  wireNoteActions(){
    const q=selector=>this.shadowRoot.querySelector(selector);
    for(const [selector,action] of [
      ['[data-library]',button=>this.openNoteLibrary(button)],
      ['[data-save-board]',button=>this.openNoteLibrary(button,'saved')],
      ['[data-open-manage]',button=>this.managePanel.openForNote(button,this.notePlayground.loadCaptured(),
        !this.notePlayground.physicalTarget&&this.schedulePanel.client.pendingNoteSchedule?'scheduled':'history',
        this.notePlayground.physicalTarget?.entry_id)],
      ['[data-refresh]',()=>this.notePlayground.refresh(review=>review?this.showPhysicalNoteReview(review):this.libraryPanel.ownedUi.confirmCurrentReview(
        'Acknowledge the unknown publication outcome after reviewing the current Note. This will not resend the draft.',
      ))],
    ]){
      const button=q(selector),flagship=button.onclick;
      button.onclick=event=>this.notePlayground.active
        ?this.notePlayground.canBrowse&&action(button)
        :flagship?.call(button,event);
    }
  }
  openNoteLibrary(trigger,view){
    return this.libraryPanel.openLibraryForNote(trigger,()=>this.draft.message(),this.notePlayground.loadCaptured(),view);
  }
  selectEditorTarget(target){
    const note=this.notePlayground;
    if(!note||!this.capabilities)return;
    if(this.editorSelectionPaused||this.libraryPanel?.library.open||this.libraryPanel?.save.open||this.managePanel?.dialog.open){
      this.syncEditorTarget();
      return;
    }
    const physical=this.capabilities.note_boards?.find(board=>board.entry_id===target);
    if(physical){
      if(note.physicalTarget?.entry_id===target)return;
      if(note.active)this.leaveNotePlayground();
      if(note.available)return this.openNotePlayground(physical);
      this.syncEditorTarget();
      return;
    }
    if(target===VIRTUAL_NOTE_WORKSPACE_TARGET_ID){
      if(note.physicalTarget)this.leaveNotePlayground();
      if(!note.active&&note.available)return this.openNotePlayground();
      this.syncEditorTarget();
      return;
    }
    if(!this.capabilities.boards.some(board=>board.entry_id===target)){this.syncEditorTarget();return;}
    if(note.active)this.leaveNotePlayground();
    if(target===this.entryId&&target===this.session.entryId&&this.session.ready)return;
    return this.selectFlagshipTarget(target);
  }
  get editorSelectionPaused(){
    return this.loading||(this.notePlayground?.active?this.notePlayground.publishing:this.session?.busy);
  }
  async selectFlagshipTarget(target){
    if(!this.capabilities?.boards.some(board=>board.entry_id===target))return;
    this.entryId=target;
    this.syncEditorTarget();
    if(!this.notePlayground.active){
      this.stopPreview();
      this.stopCurrentMotion();this.startCurrentMotion();
      this.applyBoardAppearance();
      this.syncBoardHeading();
    }
    this.session.setNotice('');
    await this.session.connect(this._hass,target,this.values);
    this.update();
  }
  openNotePlayground(target=null){
    const note=this.notePlayground;
    note.selectTarget(target);
    this.stopPreview();
    this.stopCurrentMotion();
    this.flagshipDraft=this.draft;
    this.draft=note.draft;
    this.switchTransitionSettings('Note');
    this.clearEditorInput();
    this.startCurrentMotion();
    const read=note.open();
    if(note.active)this.noteCurrentWatch=watchRefresh(this,{
      scope:target?'boards':'note_current',read:()=>this.observeNoteCurrent(note),
      retryDelay:250,invalidated:()=>note.invalidateObserved(),
      blocked:()=>!note.canRefresh||Boolean(note.original()),
      closed:()=>note.retireCurrent(),
    });
    this.input.focus();
    return read;
  }
  observeNoteCurrent(note){
    let options;
    try {options=this.readTransition();}
    catch {/* An unfinished tuning edit must not prevent a Current read. */}
    return note.refreshObserved(options);
  }
  clearEditorInput(){
    this.composing=false;
    this.dragPointer=null;
    if(this.input)this.input.value='';
    this.colorDialog?.close();
    if(this.error)this.error.textContent='';
    if(this.copyNotice)this.copyNotice.textContent='';
  }
  leaveNotePlayground(retire=false){
    const note=this.notePlayground;
    this.publicationReview?.close();
    this.noteCurrentWatch?.stop();
    this.noteCurrentWatch=null;
    if(!note?.active){if(retire)note?.reset();return;}
    this.stopPreview();
    this.stopCurrentMotion();
    this.libraryPanel?.closeNoteLibrary();
    this.managePanel?.closeNoteHistory();
    if(retire)note.reset();else note.close();
    this.draft=this.flagshipDraft;
    this.switchTransitionSettings('Flagship');
    this.flagshipDraft=null;
    this.removeAttribute?.('note-playground');
    this.clearEditorInput();
    if(!retire){this.applyBoardAppearance();this.startCurrentMotion();this.update();}
  }
  syncNotePlayground(){
    const note=this.notePlayground,q=selector=>this.shadowRoot.querySelector(selector);
    if(!note||!this.picker)return;
    const active=!!note.active;
    this.liveFavorite?.sync();
    this.schedulePanel?.syncInlineMode?.();
    this.toggleAttribute('note-playground',active);
    this.syncEditorTarget();
    this.syncLiveBoardConnectivity();
    if(!active){
      q('[data-open-manage]').disabled=false;
      return;
    }
    this.applyBoardAppearance();
    const snapshot=note.visibleSnapshot,transition=note.visualTransition;
    if(!snapshot&&this.player?.active){this.stopPreview();this.renderPreview();}
    this.currentVisual.accept(snapshot?.bits??Array(note.draft.cellCount).fill('Blank'),{
      product:'Note',context:`Note:${note.generation}:${this.getAttribute('finish')}:${Boolean(snapshot)}`,
      animate:transition?.snapshot===snapshot&&Boolean(transition?.options.strategy)&&!this.motionQuery?.matches,
      order:this.capabilities.preview_order,finish:this.getAttribute('finish'),options:transition?.options,
      speed:this.animationSpeed??4,useFlaps:this.animationEnabled!==false,
    });
    this.updateTransitionControls();
    setText(this.health,note.snapshot?.visible===false?'This Note is hidden.':note.pending?'Checking Note…':
      note.needsPhysicalBinding?'Add this Note to the shared board registry to publish or schedule it.':'');
    setText(this.notice,note.notice||(note.requiresDirectPublicationReview
      ?'Delivery was not confirmed. Refresh Current before deciding whether to publish again.':''));
    this.dashboardHandoff?.sync();
    q('[data-library]').disabled=!note.canBrowse;
    q('[data-save-board]').disabled=!note.canBrowse;
    q('[data-open-manage]').disabled=!note.canBrowse;
    q('[data-schedule]').disabled=!note.canSchedule;
    this.refresh.disabled=!note.canRefresh;
    const scheduled=this.schedulePanel?.scheduledMode;
    this.send.disabled=scheduled?!this.schedulePanel.canSubmitInline(note):!note.canPublish;
    this.send.title=scheduled&&this.schedulePanel.inlinePending(note)?INLINE_SCHEDULE_RECOVERY
      :(scheduled?UI_LABELS.ScheduleActionTooltip:UI_LABELS.PublishActionTooltip).replace('{0}',boardDisplayName(note.physicalTarget??noteBoardIdentity(note.snapshot),this.hass));
    this.refresh.title=UI_LABELS.RefreshCurrentBoard;
    this.refresh.setAttribute('aria-label',UI_LABELS.RefreshCurrentBoard);
  }
  syncLiveBoardConnectivity(){
    if(!this.current?.dataset)return;
    const note=this.notePlayground?.active?this.notePlayground:null;
    const status=this.session?.state;
    const observed=note?Boolean(note.visibleSnapshot):Boolean(status?.read_success&&this.session?.ready);
    const stale=note?Boolean(note.visibleSnapshot&&note.currentReadFailed):status?.stale===true;
    const virtual=note?!note.physicalTarget:status?.virtual===true;
    const state=stale?'stale':!observed?'offline':virtual?'virtual':'connected';
    this.current.dataset.connectionState=state;
    this.current.title={stale:'Last observed board is stale',offline:'Board is unavailable',
      virtual:'Virtual Playground is available',connected:'Board is connected'}[state];
  }
  paintCurrentVisual(cells) {
    const note=this.notePlayground;
    if(note?.active)renderNotePreview(this.current,cells,this.capabilities.display,boardDisplayName(note.physicalTarget??noteBoardIdentity(note.snapshot),this.hass));
    else super.paintCurrentVisual(cells);
  }
  switchTransitionSettings(product) {
    if(!this.transitionControl||!this.stepSize)return;
    this.productTransitions??=new Map();
    this.productTransitions.set(this.transitionProduct??'Flagship',[this.strategy.value,this.stepSize.value,this.stepDelay.value]);
    const [strategy,size,delay]=this.productTransitions.get(product)??['','1','0'];
    this.transitionProduct=product;
    this.transitionControl.setProduct(product);
    this.transitionControl.set(strategy);
    this.stepSize.value=size;this.stepDelay.value=delay;
    this.updateTransitionControls();
  }
  applyPhysicalNoteMetadata(snapshot,source){
    const note=this.notePlayground;
    const baseline=this.physicalNoteCapabilities?.owner===source?this.physicalNoteCapabilities.boards:source.note_boards;
    this.physicalNoteCapabilities={owner:this.capabilities,boards:baseline};
    const boards=physicalNoteTargets(this.physicalNoteCapabilities.boards,snapshot);
    this.capabilities.note_boards=boards;
    if(note?.physicalTarget){
      const board=boards.find(row=>row.entry_id===note.physicalTarget.entry_id);
      if(!note.updatePhysicalTarget(board))this.leaveNotePlayground();
      else this.syncNotePlayground();
    }
  }
  async selectVisibleVirtualNoteFallback(capabilities,fallbackEntry){
    const note=this.notePlayground,hass=this.hass,generation=this.loadGeneration;
    if(!note?.available||note.active||this.entryId)return;
    let snapshot;
    try{
      snapshot=readNoteSnapshot(await readCurrentNote(hass),note.values);
    }catch{/* A failed read cannot admit a fallback target. */}
    if(!this.isConnected||this.capabilities!==capabilities||this.loadGeneration!==generation
      ||this.hass?.connection!==hass.connection||this.hass.user?.id!==hass.user?.id
      ||note!==this.notePlayground||!note.available||note.active||this.entryId)return;
    const targets=visibleConfiguredTargets(capabilities);
    const virtualPreferred=capabilities.preferred_entry_id===VIRTUAL_NOTE_STARTUP_ENTRY_ID;
    const configured=targets.find(board=>board.entry_id===capabilities.preferred_entry_id)
      ||targets.find(board=>board.entry_id===fallbackEntry)||targets.find(board=>!board.virtual)||targets[0];
    const target=snapshot?.visible&&(virtualPreferred||!configured)?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:configured?.entry_id;
    if(target)await this.selectEditorTarget(target);
  }
  syncEditorTarget(){
    if(!this.picker)return;
    const selected=this.notePlayground?.active?(this.notePlayground.physicalTarget?.entry_id??VIRTUAL_NOTE_WORKSPACE_TARGET_ID):this.entryId||this.capabilities?.boards?.[0]?.entry_id||'';
    if(this.picker.value!==selected)this.picker.value=selected;
    const paused=Boolean(this.editorSelectionPaused);
    if(this.picker.disabled!==paused)this.picker.disabled=paused;
    this.picker.syncSelectionPicker?.();
  }
  updatePicker() {
    if(!this.picker||!this.capabilities)return;
    this.liveFavorite?.sync();
    const hass=this.hass,admin=hass?.user?.is_admin===true;
    const rows=visibleConfiguredTargets(this.capabilities)
      .map(board=>({...board,id:board.entry_id}));
    if(this.notePlayground?.available)
      rows.push({id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,...noteBoardIdentity(this.notePlayground.snapshot)});
    const missing=this.entryId&&!rows.some(row=>row.id===this.entryId)?this.entryId:null;
    // Selection changes only sync the trigger. Rebuild for changed rows or authority.
    const key=JSON.stringify([admin,hass?.user?.id,missing,rows.map(row=>[row.id,boardIdentity(row,hass).outerHTML])]);
    if(this.boardPicker?.isConnected&&this.boardPickerKey===key&&this.boardPickerConnection===hass?.connection){
      this.syncEditorTarget();
      return;
    }
    const focused=this.boardPicker?.contains(this.shadowRoot.activeElement);
    const options=rows.map(row=>new Option(boardDisplayName(row,hass),row.id));
    if(missing){
      const unavailable=new Option(BOARD_SETTINGS_TEXT.unavailableBoard,missing);
      unavailable.disabled=true;options.push(unavailable);
    }
    this.picker.replaceChildren(...options);
    this.boardPicker?.remove();
    const action=admin?{label:'add board',accessibleLabel:'Add board',run:()=>this.settingsPanel.openAddBoard()}:null;
    this.boardPicker=installBoardTargetPicker(this.picker,hass,{rows,label:UI_LABELS.WorkspaceBoardLabel,action});
    this.boardPickerKey=key;this.boardPickerConnection=hass?.connection;
    this.syncEditorTarget();
    if(focused&&!this.picker.disabled)this.boardPicker.querySelector('.area-trigger').focus({preventScroll:true});
  }
  cellAt(event) {
    return boardCellAt(this.preview,event,this.draft?.product);
  }
  async copySelection() {
    // Use the same selected-text fallback without converting logical colors.
    this.copyGeneration=(this.copyGeneration||0)+1;this.copyOrigin=this.input;
    this.copyDialog.querySelector('#copy-title').textContent='Copy selection';
    this.copyDialog.querySelector('#copy-help').textContent='Press Ctrl+C / Command+C to copy this logical selection, including colors. Paste it into a VestaHome board.';
    this.copyText.value=this.draft.copy(this.capabilities.display);
    if(!this.copyDialog.open)this.copyDialog.showModal();this.copyText.focus();this.copyText.select();
  }
  buildTransitionControls() {
    const controls=document.createElement('div');controls.className='transition-controls';
    controls.innerHTML=`<div class="transition-tuning"><div class="transition-field"><label for="transition-step-size">${UI_LABELS.TransitionStepSizeLabel}</label><input id="transition-step-size" data-step-size type="number" inputmode="numeric" min="1" step="1" value="1" aria-label="${UI_LABELS.TransitionStepSizeLabel}"></div><div class="transition-field" title="0 uses the device default. Preview timing is simulated."><label for="transition-step-delay">${UI_LABELS.TransitionIntervalLabel}</label><input id="transition-step-delay" data-step-delay type="number" inputmode="numeric" min="0" max="10000" step="25" value="0" aria-label="${UI_LABELS.TransitionIntervalLabel}"></div></div><button data-play>${UI_LABELS.PreviewTransition}</button>`;
    this.shadowRoot.querySelector('[data-tuning-host]').replaceWith(controls);this.stepSize=controls.querySelector('[data-step-size]');this.stepDelay=controls.querySelector('[data-step-delay]');this.playButton=controls.querySelector('[data-play]');this.stepSize.title=UI_LABELS.TransitionStepSizeTooltip;this.playButton.title=UI_LABELS.PreviewTransitionTooltip;
    this.shadowRoot.querySelector('[data-transition-footer]').remove();
    wireTransitionTuning([this.stepSize,this.stepDelay],()=>{this.stopPreview();try{this.readTransition();this.error.textContent='';}catch(error){this.error.textContent=error.message;}this.update();});
    this.player=new PreviewPlayer(cells=>{this.previewCells=cells;this.renderPreview();},()=>{this.previewCells=null;this.renderPreview();});
    this.playButton.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path data-preview-play d="M7 4v16l14-8z"/><path data-preview-stop d="M5 5h14v14H5z" hidden/></svg><span data-preview-label></span>';
    this.playButton.onclick=()=>{
      if(this.player.active){this.stopPreview();this.update();return;}
      try {
        const note=this.notePlayground?.active?this.notePlayground:null;
        if(note&&!note.snapshot?.visible)return;
        const options=this.readTransition(),source=(note?note.snapshot?.bits:this.session.state?.current.bits.flat())
          ??Array(this.draft.cellCount??CELL_COUNT).fill('Blank');
        const frames=applicationPreviewTimeline(source,[...this.draft.cells],this.capabilities.preview_order,this.getAttribute('finish'),options,this.animationSpeed??4,this.animationEnabled!==false,this.draft.product);
        this.error.textContent='';this.player.play(source,frames);
      } catch(error){this.error.textContent=error.message;}
    };
    this.updateTransitionControls();
    this.shadowRoot.addEventListener('keydown',event=>this.cancelPreviewKey(event));
  }
  cancelPreviewKey(event) {
    if(event.key!=='Escape'||event.defaultPrevented||event.isComposing||this.shadowRoot.querySelector('dialog[open]')||!this.player?.active)return false;
    event.preventDefault();event.stopPropagation();this.stopPreview();this.update();return true;
  }
  readTransition() {return boardTransitionOptions(this.strategy.value,Number(this.stepSize.value||NaN),Number(this.stepDelay.value||NaN),this.draft?.product);}
  stopPreview() {this.player?.stop();this.previewCells=null;}
  updateTransitionControls() {
    if(!this.stepSize)return;
    syncTransitionTuning(this.strategy,this.stepSize,this.stepDelay,false,this.draft?.product);
  }
  buildAlignmentControls() {
    const group=document.createElement('div');group.className='alignment-controls';group.setAttribute('role','group');group.setAttribute('aria-label',UI_LABELS.AlignmentLabel);
    const scope=document.createElement('div');scope.className='publish-mode alignment-scope';scope.setAttribute('role','group');scope.setAttribute('aria-label','Alignment scope');
    let rowMode=false;
    const vertical=[];
    for(const [label,alignRows] of [['board',false],['row',true]]){
      const button=document.createElement('button');button.type='button';button.textContent=label;button.setAttribute('aria-pressed',String(!alignRows));
      button.onclick=()=>{rowMode=alignRows;for(const choice of scope.children)choice.setAttribute('aria-pressed',String(choice===button));for(const action of vertical)action.disabled=rowMode;};
      scope.append(button);
    }
    const buttons=document.createElement('div');
    const choices=[
      ['top','vertical','start','M4 20L4 4 20 4 20 20 M7 7L17 7'],
      ['middle','vertical','center','M4 20L4 4 20 4 20 20 M7 12L17 12'],
      ['bottom','vertical','end','M4 20L4 4 20 4 20 20 M7 17L17 17'],
      ['left','horizontal','start','M3 4L19 4 M3 9L15 9 M3 14L19 14 M3 19L12 19'],
      ['center','horizontal','center','M3 4L19 4 M5 9L17 9 M3 14L19 14 M7 19L15 19'],
      ['right','horizontal','end','M3 4L19 4 M7 9L19 9 M3 14L19 14 M10 19L19 19'],
    ];
    for(const [name,axis,alignment,path] of choices) {
      const button=document.createElement('button');button.type='button';const label=UI_LABELS['Align'+name[0].toUpperCase()+name.slice(1)];button.setAttribute('aria-label',label);button.title=label;
      // WPF stretches the geometry bounds into a 22-DIP Path, not a padded 24-unit icon canvas.
      // Reserve the fixed 1.4-DIP stroke and center the 16x16 / 16x15 logical bounds.
      const extent=16*22/(22-1.4),centerX=axis==='vertical'?12:11,centerY=axis==='vertical'?12:11.5;
      const graphic=document.createElementNS('http://www.w3.org/2000/svg','svg');graphic.setAttribute('viewBox',`${centerX-extent/2} ${centerY-extent/2} ${extent} ${extent}`);graphic.setAttribute('aria-hidden','true');
      const shape=document.createElementNS('http://www.w3.org/2000/svg','path');shape.setAttribute('d',path);graphic.append(shape);button.append(graphic);
      if(axis==='vertical')vertical.push(button);
      button.onclick=()=>this.edit(()=>{if(!rowMode)this.draft.align(axis,alignment);else if(axis==='horizontal')this.draft.alignRows(alignment);});buttons.append(button);
    }
    group.append(buttons);this.shadowRoot.querySelector('[data-alignment-host]').replaceWith(scope,group);
  }
  buildColorPicker() {
    this.boardColors=installBoardColors(this.shadowRoot,{
      input:()=>this.input,
      board:()=>this.preview,
      draft:()=>this.draft,
      specialBit:()=>this.specialBit,
      edit:operation=>this.edit(operation),
      active:()=>this.isConnected,
    });
    this.colorDialog=this.boardColors.dialog;
  }
  openColors(event) {this.boardColors.open(event);}
  navigateChoices(event,container,columns=1) {
    const buttons=[...container.querySelectorAll('button')].filter(button=>!button.hidden), index=buttons.indexOf(this.shadowRoot.activeElement);
    if(index<0) return;
    const offsets={ArrowLeft:-1,ArrowRight:1,ArrowUp:-columns,ArrowDown:columns};
    let next;
    if(event.key in offsets) next=(index+offsets[event.key]+buttons.length)%buttons.length;
    else if(event.key==='Tab'&&container.className==='color-choices') next=(index+(event.shiftKey?-1:1)+buttons.length)%buttons.length;
    else if(event.key==='Home') next=0;
    else if(event.key==='End') next=buttons.length-1;
    else return;
    event.preventDefault(); buttons[next].focus();
  }
  transitionContent(choice) {
    const fragment=document.createDocumentFragment(), graphic=document.createElement('span');
    graphic.className='transition-graphic'; graphic.setAttribute('aria-hidden','true');
    for(let row=0;row<6;row++) for(let column=0;column<11;column++) {
      const bit=document.createElement('span');bit.style.opacity=transitionIntensity(choice.value,row,column);graphic.append(bit);
    }
    const text=document.createElement('span'); text.className='transition-text';
    const title=document.createElement('strong');title.textContent=choice.name;
    const description=document.createElement('small');description.textContent=choice.description;
    const marker=document.createElement('span');marker.className='transition-selection-dot';marker.setAttribute('aria-hidden','true');
    text.append(title,description); fragment.append(marker,graphic,text);return fragment;
  }
  buildTransitionPicker() {
    const control=transitionPicker(this.shadowRoot.querySelector('[data-transition-host]'),choice=>this.transitionContent(choice),()=>{this.stopPreview();this.updateTransitionControls();this.update();},(event,list)=>this.navigateChoices(event,list));
    this.transitionControl=control;
    this.strategy=control.strategy;this.transitionPicker=control.picker;
    this.shadowRoot.addEventListener('pointerdown',event=>{if(!this.transitionPicker.contains(event.target))this.transitionPicker.open=false;});
  }
  flushInput() { const value=this.input.value; this.input.value=''; if(value) this.edit(()=>this.draft.type(value)); }
  clearDraft() {
    if(this.player?.active)return;
    this.edit(()=>this.draft.clear());
    this.copyNotice.textContent='';
    this.input.focus();
  }
  copyLive() {
    if(this.notePlayground?.active){
      const snapshot=this.notePlayground.visibleSnapshot;
      if(snapshot)this.edit(()=>this.draft.replaceCells(snapshot.bits));
      this.input.focus();
      return;
    }
    const message=this.session.state?.current;
    if(!message||!this.canCopyLive)return;
    this.edit(()=>this.draft.load(structuredClone(message),this.values));
    this.copyNotice.textContent='';
    this.input.focus();
  }
  copyClipboardEvent(event,cut=false) {
    event.preventDefault();this.copyNotice.textContent='';
    if(!event.clipboardData){
      if(cut)this.error.textContent=EDIT_TEXT.clipboardUnavailable;else this.copySelection();
      return;
    }
    try {
      const count=this.draft.indices().length,value=this.draft.cells[this.draft.caret];
      event.clipboardData.setData('text/plain',this.draft.copy(this.capabilities.display));
      if(cut)this.edit(()=>this.draft.fill('Blank'));else this.error.textContent='';
      this.copyNotice.textContent=count===1?(cut?EDIT_TEXT.cut(value):EDIT_TEXT.copied(value)):(cut?EDIT_TEXT.cutRange(count):EDIT_TEXT.copiedRange(count));
    } catch {this.error.textContent=EDIT_TEXT.clipboardUnavailable;}
  }
  edit(operation) {
    this.stopPreview();
    if(this.copyNotice)this.copyNotice.textContent='';
    try { operation(); this.error.textContent=''; } catch(error) { this.error.textContent=error.message; }
    this.update();
  }
  key(event) {
    if (event.isComposing || this.composing || this.cancelPreviewKey(event)) return;
    routeBoardEditorKey(event, {
      draft:this.draft,
      edit:operation=>this.edit(operation),
      supportsHeart:this.specialBit==='Heart',
      openColors:()=>this.openColors(),
      historyFeedback:redo=>{this.copyNotice.textContent=redo?EDIT_TEXT.redo:EDIT_TEXT.undo;},
    });
  }
  update() {
    if(!this.notePlayground?.active)super.update();
    this.dashboardHandoff?.sync();
    this.syncWorkspaceError();
    this.libraryPanel?.syncSaveAvailability();
    this.renderPreview();
    this.syncNotePlayground();
    if(!this.send||this.notePlayground?.active)return;
    const board=this.capabilities?.boards.find(board=>board.entry_id===this.entryId);
    const target=board?boardDisplayName(board,this.hass):'Playground';
    const scheduled=this.schedulePanel?.scheduledMode;
    this.send.title=(scheduled?UI_LABELS.ScheduleActionTooltip:UI_LABELS.PublishActionTooltip).replace('{0}',target);
    const schedule=this.shadowRoot.querySelector('[data-schedule]');if(schedule){schedule.disabled=false;schedule.title=UI_LABELS.ScheduleActionTooltip.replace('{0}',target);}
    this.setDisabled(this.send,!this.session.canSend||Boolean(scheduled&&(this.schedulePanel.working||this.schedulePanel.client.pending)),
      scheduled?'.publish-group .inline-schedule-date .schedule-calendar-field > button':undefined);
    this.syncEditorTarget();
  }
  renderPreview() {
    if (!this.preview || !this.draft || !this.capabilities) return;
    if(this.clearButton)this.setDisabled(this.clearButton,Boolean(this.player?.active));
    if(this.copyLiveButton)this.setDisabled(this.copyLiveButton,!this.canCopyLive);
    const cells=this.previewCells||this.draft.cells,active=Boolean(this.player?.active),selected=active?[]:this.draft.indices(),caret=active?-1:this.draft.caret;
    const note=this.notePlayground?.active;
    const signature=JSON.stringify([note,cells,caret,selected,this.capabilities.display,this.specialBit,this.getAttribute('finish')]);
    const previous=this.previewPaint;
    if(previous?.host!==this.preview||previous.renderer!==this.paintBoard||previous.signature!==signature||this.preview.children.length!==(this.draft.cellCount??CELL_COUNT)){
      this.preview.dataset.retainBoardCells='true';
      if(note)renderNotePreview(this.preview,cells,this.capabilities.display,'Note draft',caret,selected);
      else this.paintBoard(this.preview,cells,this.capabilities.display,caret,selected);
      this.previewPaint={host:this.preview,renderer:this.paintBoard,signature};
    }
    if(this.playButton){
      const active=Boolean(this.player?.active);
      if(note)this.playButton.disabled=!active&&this.notePlayground.snapshot?.visible!==true;
      else this.playButton.disabled=false;
      this.playButton.dataset.previewActive=String(active);
      this.playButton.querySelector('[data-preview-play]').toggleAttribute('hidden',active);
      this.playButton.querySelector('[data-preview-stop]').toggleAttribute('hidden',!active);
      this.playButton.querySelector('[data-preview-label]').textContent=active?UI_LABELS.StopTransitionPreview:UI_LABELS.PreviewTransition;
    }
    const count=this.draft.cellCount??CELL_COUNT,columns=this.draft.columns??COLUMNS;
    const position=Math.min(count-1,this.draft.caret),indices=this.draft.indices();
    setText(this.position,`Row ${Math.floor(position/columns)+1}, column ${position%columns+1}: ${this.draft.cells[position]}. ${indices.length>1?indices.length+' selected. ':''}${this.draft.caret===count?'End of board.':''}`);
  }
}

if(!customElements.get('vestahome-workspace')) customElements.define('vestahome-workspace',VestaHomeWorkspace);
