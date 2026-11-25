import { Draft, EDIT_TEXT, ROWS, COLUMNS, CELL_COUNT, COLOR_VALUES, TRANSITIONS, transitionIntensity, transitionLimit, transitionOptions, applicationPreviewTimeline, PreviewPlayer, CurrentVisual } from './editor.js';
import {dialogChrome,dismissDialogOnEscape,savedFeedback,restoreActionFocus} from './dialog-chrome.js';
import { BoardSession } from './session.js';
import {WorkspaceStartupRecovery} from './workspace-startup-recovery.js';
import {actionIcon} from './action-icons.js';
import { styles } from './styles.js';
import { UI_LABELS } from './board-labels.js';
import { LibraryPanel } from './library-panel.js';
import { HistoryPanel,historyCaptureWarning } from './history-panel.js';
import { PlaygroundGuide,help } from './playground-guide.js';
import { SchedulePanel } from './schedule-panel.js';
import {ManagePanel} from './manage-panel.js';
import {SettingsPanel} from './settings-panel.js';
import {LiveBoardFavorite} from './live-board-favorite.js';
import {friendlyDateTime} from './date-display.js';
import {authorBadge,ASSISTANT_AUTHOR} from './author-badge.js';
import {specialBitValue} from './special-bit.js';
import {WorkspaceErrorOverlay} from './workspace-error.js';
import {boardFeedback} from './board-feedback.js';
import {selectionPicker} from './area-picker.js';
import {boardDisplayName,boardIdentity,boardRoom} from './board-identity.js';
import {brandMark} from './brand-mark.js';
import {ThemedTitles} from './themed-tooltip.js';
import {scheduleAccentRefresh,cancelAccentRefresh} from './text-theme.js';
import {NativeRoomRefresh} from './native-room-refresh.js';
import {PlaygroundRoomSetup} from './playground-room-setup.js';
import {DashboardHandoff,DASHBOARD_ACTION_LABEL,dashboardCardStub,observeDashboardContext,retireDashboardCard} from './dashboard-handoff.js';
import {watchRefresh} from './refresh-subscription.js';
import {renderBoard} from './board-renderer.js';
import {previewBitAt} from './preview-geometry.js';
export {renderBoard} from './board-renderer.js';

import {transitionPicker,wireTransitionTuning,syncTransitionTuning} from './transition-controls.js';
import {publicationControls} from './publication-controls.js';
const STATUS = { idle:'', sending:'Sending…', acknowledged:'Acknowledged · not proof of delivery', delivery_uncertain:'Delivery uncertain · refresh before deciding to send again', failed:'Send failed', cancelled_before_dispatch:'Cancelled before dispatch' };
const READBACK = { pending:'Checking observed board…', matched:'Observed board matches', different:'Observed board differs from sent snapshot', failed:'Readback failed · last observed content retained', superseded:'Previous readback superseded', idle:'' };
const COPY_LIVE_HELP=`${UI_LABELS.CopyLiveHelp}. Nothing is published. Available after a board is read or published locally; stop any running preview first.`;

function setText(element,text) {
  if (element.textContent !== text) element.textContent=text;
}

import {openSettingsLink} from './workspace-link.js';
class VestaHomeView extends HTMLElement {
  paintBoard(element,cells,display,caret=-1,selection=[],source,variant=element.dataset?.specialBit||this.specialBit){return renderBoard(element,cells,display,caret,selection,source,variant);}
  constructor() {
    super();
    this.attachShadow({mode:'open'});
    this.shadowRoot.innerHTML = `<style>${styles}</style><main><h1>VestaHome Assistant</h1><p data-loading>${UI_LABELS.LoadingBoards}</p><button data-retry>Reconnect</button></main>`;
    this.shadowRoot.querySelector('[data-retry]').onclick = () => this.load();
    this.session = new BoardSession(() => this.update());
    this.loadGeneration = 0;
    this.settingsLinkHandler=()=>openSettingsLink(this,globalThis.location,globalThis.history);
  }
  set hass(value) {
    observeDashboardContext(value);
    const previous=this._hass;
    const changed = this._hass?.connection !== value.connection;
    if (changed) { this.startupRecovery?.stop();this.settingsPanel?.disconnect();this.liveFavorite?.disconnect();this.boardSettings=null;this.stopCurrentMotion();this.libraryPanel?.disconnect();this.historyPanel?.disconnect();this.stopPreview?.();this.loadGeneration++; this.loading=false; this.session.disconnect(); this.capabilities=null; }
    this._hass = value;
    if(changed){this.metadataWatch?.stop();this.metadataWatch=null;this.nativeRoomRefresh?.disconnect();this.initialRoomSetup?.disconnect();}
    else this.nativeRoomRefresh?.changed(previous,value);
    if(!changed&&(previous?.devices!==value.devices||previous?.areas!==value.areas))this.syncBoardHeading();
    if(this.isConnected)scheduleAccentRefresh(this);
    if (this.isConnected && (changed || !this.capabilities)) this.load();
  }
  get hass() { return this._hass; }
  connectedCallback() { scheduleAccentRefresh(this);globalThis.addEventListener?.('hashchange',this.settingsLinkHandler);globalThis.addEventListener?.('location-changed',this.settingsLinkHandler);this.startCurrentMotion();if (this._hass) this.load();this.settingsLinkHandler(); }
  disconnectedCallback() { this.startupRecovery?.stop();this.liveFavorite?.disconnect();this.metadataWatch?.stop();this.metadataWatch=null;this.nativeRoomRefresh?.disconnect();this.initialRoomSetup?.disconnect();cancelAccentRefresh(this);globalThis.removeEventListener?.('hashchange',this.settingsLinkHandler);globalThis.removeEventListener?.('location-changed',this.settingsLinkHandler);this.settingsPanel?.disconnect();this.stopCurrentMotion();this.libraryPanel?.disconnect();this.historyPanel?.disconnect();this.loadGeneration++; this.copyGeneration=(this.copyGeneration||0)+1; this.copyDialog?.close(); if(this.copyText) this.copyText.value=''; this.loading = false; this.session.disconnect(); }
  async load() {
    if (!this._hass || !this.isConnected || this.loading) return;
    this.startupRecovery?.stop();
    this.loading = true;
    this.updateLiveBoardAction();
    this.syncWorkspaceError?.();
    const generation = ++this.loadGeneration;
    try {
      const capabilities = await this._hass.callWS({type:'vestahome/capabilities'});
      if (!this.isConnected || generation !== this.loadGeneration) return;
      this.capabilities = capabilities;
      this.workspaceFailure=capabilities.boards.length?null:(['setup_error','setup_retry','not_configured'].includes(capabilities.setup_status)?capabilities.setup_status:'setup_error');
      this.boardSettings=null;
      this.values = new Set(capabilities.logical_values);
      this.draft ||= new Draft(capabilities.glyphs);
      this.build();
      this.startCurrentMotion();
      const requested = this.config?.entry_id || this.entryId || new URLSearchParams(location.search).get('entry_id') || capabilities.preferred_entry_id;
      const entry = capabilities.boards.find(b=>b.entry_id === requested) || (!requested ? capabilities.boards[0] : null);
      if (entry) {
        this.entryId = entry.entry_id;
        this.applyBoardAppearance();
        if (this.picker) this.picker.value = this.entryId;
        this.syncBoardHeading();
        await this.session.connect(this._hass,this.entryId,this.values);
      } else { this.session.disconnect({preserveState:true}); this.session.setNotice('No selected board is loaded. Check integration settings, then Reconnect.',true); }
      this.update();
      this.settingsLinkHandler();
      if(this.hasAttribute('workspace')){
        this.nativeRoomRefresh??=new NativeRoomRefresh(this);this.initialRoomSetup??=new PlaygroundRoomSetup(this);
        this.nativeRoomRefresh.refresh().then(()=>this.initialRoomSetup.check());
        this.metadataWatch??=watchRefresh(this,{scope:'boards',read:()=>this.nativeRoomRefresh.refresh(),closed:()=>{this.nativeRoomRefresh.disconnect();this.boardSettings=null;this.settingsPanel?.boards?.close();}});
        this.metadataWatch.resume();
      }
    } catch {
      if (generation === this.loadGeneration) {
        this.workspaceFailure='setup_error';
        this.session.disconnect({preserveState:true}); this.session.setNotice('Unable to load boards. Administrator access is required.',true);
        const loading = this.shadowRoot.querySelector('[data-loading]');
        if (loading) loading.textContent=this.session.notice;
        this.update();
      }
    } finally { if (generation === this.loadGeneration) { this.loading=false; this.update();this.syncWorkspaceError?.();this.startupRecovery??=new WorkspaceStartupRecovery(this);this.startupRecovery.start(); } }
  }
  async adoptStartupBoard(capabilities,entry,valid){
    if(!valid())return;
    Object.assign(this.capabilities,capabilities);this.values=new Set(capabilities.logical_values);this.workspaceFailure=null;this.entryId=entry.entry_id;
    this.applyBoardAppearance();this.updatePicker?.();if(this.picker)this.picker.value=entry.entry_id;this.syncBoardHeading();
    await this.session.connect(this._hass,entry.entry_id,this.values);
    if(!valid())return;
    this.update();this.syncWorkspaceError?.();this.nativeRoomRefresh?.refresh();
  }
  syncBoardHeading() {
    const board=this.capabilities?.boards.find(row=>row.entry_id===this.entryId);
    if(this.name&&board)setText(this.name,boardDisplayName(board,this._hass));
    if(this.cardRoom)this.cardRoom.replaceChildren(...(board?[boardRoom(board,this._hass)]:[]));
  }
  wireCommon() {
    this.current = this.shadowRoot.querySelector('[data-current]');
    this.current.dataset.retainBoardCells='true';
    this.currentVisual=new CurrentVisual((cells,active)=>{if(!this.isConnected)return;const virtual=this.session.state?.virtual===true;this.paintBoard(this.current,cells,this.capabilities.display,-1,[],virtual?'Virtual Playground board':'Last observed board');this.current.dataset.animating=String(active);this.current.setAttribute('aria-busy',String(active));});
    this.startCurrentMotion();
    this.name = this.shadowRoot.querySelector('[data-name]');
    this.cardRoom = this.shadowRoot.querySelector('[data-card-room]');
    this.health = this.shadowRoot.querySelector('[data-health]');
    this.notice = this.shadowRoot.querySelector('[data-notice]');
    this.refresh = this.shadowRoot.querySelector('[data-refresh]');
    this.refresh.title=UI_LABELS.RefreshCurrentBoard;this.refresh.setAttribute('aria-label',UI_LABELS.RefreshCurrentBoard);
    this.refresh.onclick = async () => {
      if (this.refresh.disabled) return;
      if (!this.session.ready) {
        const generation=this.loadGeneration+1,wasFocused=this.shadowRoot.activeElement===this.refresh;
        await this.load();
        if(this.isConnected&&generation===this.loadGeneration)restoreActionFocus(this.shadowRoot,this.refresh,wasFocused);
        return;
      }
      const generation=this.session.generation,wasFocused=this.shadowRoot.activeElement===this.refresh;
      try{
        if(await this.session.refresh()&&this.isConnected&&generation===this.session.generation)await savedFeedback(this.refresh,{label:'Board refreshed'});
      }finally{
        if(this.isConnected&&generation===this.session.generation)restoreActionFocus(this.shadowRoot,this.refresh,wasFocused);
      }
    };
    this.copyLiveButton = this.shadowRoot.querySelector('[data-copy-live]');
    if(this.copyLiveButton){help(this.copyLiveButton,COPY_LIVE_HELP);this.copyLiveButton.onclick=()=>this.copyLive();}
    this.copyDialog = document.createElement('dialog');
    this.copyDialog.setAttribute('aria-labelledby','copy-title');
    this.copyDialog.innerHTML = `<h2 id="copy-title">Copy board text</h2><p id="copy-help">Automatic clipboard access is unavailable. Press Ctrl+C / Command+C to copy the selected text. Non-text tiles become spaces.</p><label>Board text<textarea readonly data-copy-text aria-describedby="copy-help" rows="6" wrap="off"></textarea></label><button data-copy-close>${UI_LABELS.Close}</button>`;
    this.shadowRoot.append(this.copyDialog);
    this.copyText = this.copyDialog.querySelector('[data-copy-text]');
    this.copyDialog.querySelector('[data-copy-close]').onclick = () => this.copyDialog.close();
    this.copyDialog.onclose = () => { this.copyText.value=''; if(this.isConnected && this.copyOrigin?.isConnected && !this.copyOrigin.disabled) this.copyOrigin.focus(); };
    dialogChrome(this.copyDialog,'[data-copy-close]');
    this.copyNotice = document.createElement('p');
    this.copyNotice.className='muted';this.copyNotice.dataset.copyNotice=''; this.copyNotice.setAttribute('role','status'); this.copyNotice.setAttribute('aria-atomic','true');
    (this.shadowRoot.querySelector('main')||this.shadowRoot).append(this.copyNotice);
    this.legacyFinish=this.config?.finish || 'Black';this.applyBoardAppearance();
  }
  get specialBit(){return this.boardSettings?.boards?.find(board=>board.entry_id===this.entryId)?.special_bit??this.capabilities?.boards?.find(board=>board.entry_id===this.entryId)?.special_bit??'Heart';}
  applyBoardAppearance(){
    const profile=this.boardSettings?.boards.find(board=>board.entry_id===this.entryId)?.appearance??this.capabilities?.boards.find(board=>board.entry_id===this.entryId)?.appearance;
    const appearance=['Black','White'].includes(profile)?profile:this.legacyFinish||this.config?.finish||'Black';
    if(this.getAttribute('finish')===appearance&&this.getAttribute('special-bit')===this.specialBit)return;
    this.setAttribute('special-bit',this.specialBit);
    this.stopPreview?.();this.stopCurrentMotion();this.setAttribute('finish',appearance);this.startCurrentMotion();
  }
  update() {
    if (!this.current || !this.capabilities) return;
    const state = this.session.state;
    this.liveFavorite?.sync();
    this.libraryPanel?.rotation?.targetPreview?.update();
    const virtual=state?.virtual===true;
    if(this.isConnected)this.currentVisual.accept(state?state.current.bits.flat():Array(CELL_COUNT).fill('Blank'),{context:`${this.session.generation}:${this.session.stream}:${this.entryId}:${this.getAttribute('finish')}:${virtual}:${this.specialBit}:${JSON.stringify(this.capabilities.display)}`,animate:virtual&&this.session.ready&&state.read_success&&!state.stale&&!this.motionQuery?.matches,order:this.capabilities.preview_order,finish:this.getAttribute('finish'),options:state?.playground_transition,speed:this.animationSpeed??4,useFlaps:this.animationEnabled!==false});
    setText(this.health,!this.session.ready ? 'Unavailable · last known content may be stale' : state.stale ? 'Last read failed · stale' : virtual ? '' : `Last read: ${state.last_observed_at ? friendlyDateTime(state.last_observed_at) : 'unknown'}`);
    const outcome = state && (virtual ? ({sending:'Publishing to Playground…',acknowledged:'Published locally to Playground · no hardware contacted',failed:'Playground publication failed · refresh before retrying'}[state.publish_status]||'') : (READBACK[state.readback_status] || STATUS[state.publish_status]));
    const historyWarning=historyCaptureWarning(state?.history_status);
    const stateFailed=['failed','delivery_uncertain'].includes(state?.publish_status)||state?.readback_status==='failed';
    const notice=[this.session.noticeIsError?this.session.notice:stateFailed?outcome:'',historyWarning.trim()].filter(Boolean).join(' ');
    const failure=Boolean(notice);
    boardFeedback(this.notice,notice,failure?'error':'idle');this.notice.classList.add('notice');
    this.updateLiveBoardAction();
    if(this.copyLiveButton)this.setDisabled(this.copyLiveButton,!this.canCopyLive);
    if (this.compose) this.compose.href = `/vestahome?entry_id=${encodeURIComponent(this.entryId || '')}`;
  }
  updateLiveBoardAction() {
    if (!this.refresh) return;
    const reconnect = !this.session.ready;
    const mode = reconnect ? 'reconnect' : 'refresh';
    if (this.refresh.dataset.action !== mode) {
      const label = reconnect ? 'Reconnect' : UI_LABELS.RefreshCurrentBoard;
      this.refresh.dataset.action = mode;
      this.refresh.title = label;
      this.refresh.setAttribute('aria-label', label);
      this.refresh.querySelector('path').setAttribute('d', reconnect
        ? 'M8 3v5M16 3v5M5 8h14v3a7 7 0 0 1-14 0V8M12 18v4'
        : 'M20 4v6h-6M20 10a8 8 0 1 0 0 5');
    }
    this.refresh.disabled = this.loading || this.session.busy || !this._hass || this._hass.connection?.connected === false;
  }
  setDisabled(control,disabled,recovery='[data-refresh]') {
    // Only recover an action that just disabled its own focused control. Never
    // steal focus back from another control after a late reply or subscription.
    const wasFocused = this.shadowRoot.activeElement === control;
    control.disabled = disabled;
    if (disabled && wasFocused) this.shadowRoot.querySelector(recovery)?.focus();
  }
  get canCopyLive() {const state=this.session.state;return Boolean(state&&(state.read_success||state.last_observed_at)&&!this.player?.active);}
  startCurrentMotion() {if(!this.current||this.motionQuery)return;this.motionQuery=window.matchMedia('(prefers-reduced-motion: reduce)');this.motionChanged=()=>this.update();this.motionQuery.addEventListener('change',this.motionChanged);}
  stopCurrentMotion() {this.currentVisual?.settle();this.currentVisual?.reset();if(this.motionQuery)this.motionQuery.removeEventListener('change',this.motionChanged);this.motionQuery=null;this.motionChanged=null;if(this.current){this.current.dataset.animating='false';this.current.setAttribute('aria-busy','false');}}
}

class VestaHomeWorkspace extends VestaHomeView {
  syncWorkspaceError(){this.errorOverlay ||= new WorkspaceErrorOverlay(this,()=>this.load());this.errorOverlay.sync(this.workspaceFailure,this.loading);}
  disconnectedCallback() {
    this.dashboardHandoff?.disconnect();
    this.errorOverlay?.dispose();
    // A detached native capture may never receive compositionend. Keep the
    // committed draft, but never retain a half-composed input session on return.
    this.composing=false;
    this.stopPreview();this.dragPointer=null;
    this.dispatchEvent(new Event('vestahome-workspace-detached'));
    if (this.input) this.input.value='';
    this.colorDialog?.close();
    if(this.transitionPicker) this.transitionPicker.open=false;
    this.guide?.close();
    this.tooltips?.disconnect();
    this.settingsPanel?.close();
    this.schedulePanel?.disconnect();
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
      <section class="panel"><div class="heading"><h2>${UI_LABELS.Playground}</h2><span class="accent">editable</span></div>
      <div class="workspace-board"><div class="edit"><div class="board" data-draft aria-hidden="true"></div><textarea class="capture" data-input aria-label="Editable preview board. Tap a cell and type. Arrow keys move; Backspace and Delete erase." aria-describedby="position" spellcheck="false" autocapitalize="characters" autocomplete="off"></textarea></div><nav class="board-action-rail" data-guide-host aria-label="Playground help"></nav></div>
      <div id="position" class="sr-only" aria-live="polite"></div>
      <div class="actions command-bar" aria-label="Board commands">
        <div class="library-actions" aria-label="Draft and Library actions"><button data-clear>${UI_LABELS.ClearPlayground}</button><button data-copy-live title="${UI_LABELS.CopyLiveHelp}">${UI_LABELS.CopyLive}</button><button data-library disabled title="${UI_LABELS.OpenLibraryTooltip}">${UI_LABELS.GraphicButton}</button></div>
        <section class="command-group" data-alignment-group aria-labelledby="alignment-heading"><h3 id="alignment-heading">${UI_LABELS.AlignmentLabel}</h3><div data-alignment-host></div><div></div></section>
        <section class="command-group transition-group" aria-labelledby="transition-heading"><h3 id="transition-heading">${UI_LABELS.TransitionsHeading}</h3><div class="transition-body"><div data-transition-host></div><div data-tuning-host></div></div><div data-transition-footer></div></section>
        <section class="command-group publish-group" aria-labelledby="publish-heading"><h3 id="publish-heading">${UI_LABELS.PublishHeading}</h3>${publicationControls()}</section>
        <nav class="action-rail" aria-label="Workspace actions"><button data-history disabled aria-label="${UI_LABELS.OpenManage}" title="${UI_LABELS.OpenManage}">${actionIcon('manage')}</button><button data-save-board disabled aria-label="${UI_LABELS.Save}" title="${UI_LABELS.SaveBoardHeading}">${actionIcon('save')}</button><button data-settings type="button" aria-label="${UI_LABELS.Settings}" title="${UI_LABELS.Settings}">${actionIcon('settings')}</button></nav>
      </div></section>
      <div data-error class="error" role="alert"></div><div class="notice muted" data-notice role="status" aria-atomic="true"></div></main>`;
    this.wireCommon();
    this.dashboardHandoff=new DashboardHandoff(this);
    this.buildTransitionPicker();
    this.buildTransitionControls();
    this.buildAlignmentControls();
    this.shadowRoot.querySelector('[data-brand]').replaceWith(brandMark('workspace-brand'));
    this.tooltips=new ThemedTitles(this.shadowRoot);
    this.picker = this.shadowRoot.querySelector('[data-picker]');
    this.updatePicker();
    this.picker.onchange = async () => {
      this.stopPreview();
      this.stopCurrentMotion();this.startCurrentMotion();
      this.entryId = this.picker.value;
      this.applyBoardAppearance();
      this.syncBoardHeading();
      this.session.setNotice('');
      await this.session.connect(this._hass,this.entryId,this.values);
      this.update();
    };
    this.input = this.shadowRoot.querySelector('[data-input]');
    this.preview = this.shadowRoot.querySelector('[data-draft]');
    this.error = this.shadowRoot.querySelector('[data-error]');
    this.clearButton=this.shadowRoot.querySelector('[data-clear]');this.clearButton.onclick=()=>this.clearDraft();
    this.position = this.shadowRoot.querySelector('#position');
    this.input.onpointerdown = event => {
      if(event.button!==0) return;
      event.preventDefault();this.input.focus();this.dragPointer=event.pointerId;this.input.setPointerCapture(event.pointerId);
      this.edit(()=>this.draft.select(this.cellAt(event),event.shiftKey));
    };
    this.input.onpointermove = event => {if(this.dragPointer===event.pointerId){if(event.buttons&1)this.edit(()=>this.draft.select(this.cellAt(event),true));else this.dragPointer=null;}};
    const endDrag=()=>{this.dragPointer=null;};this.input.onpointerup=endDrag;this.input.onpointercancel=endDrag;this.input.onlostpointercapture=endDrag;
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
        const pasted=this.draft.paste(event.clipboardData.getData('text/plain'),this.values);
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
      if (!this.session.canSend) return;
      if (this.session.state.publish_status==='delivery_uncertain' && !window.confirm('Previous delivery is uncertain. Send this draft as a new attempt?')) return;
      try {const options=this.readTransition();if(this.session.quietBlocked){if(!window.confirm('Publish this draft once during quiet hours? Approval applies only to this publication.'))return;options.quiet_override=true;}this.stopPreview();this.error.textContent='';this.session.send(this.draft,options.strategy,options);} catch(error) {this.error.textContent=error.message;}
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
    this.update();
  }
  updatePicker() {
    if (!this.picker) return;
    this.liveFavorite?.sync();
    // Registry snapshots often change identity without changing this UI. Keep
    // an open popup and its gesture targets when the rendered projection is
    // identical. Connection and administrator changes always rebuild it.
    const selected=this.entryId||this.capabilities.boards[0]?.entry_id||'';
    const key=JSON.stringify([this.hass?.user?.is_admin===true,selected,
      this.capabilities.boards.map(board=>[board.entry_id,boardIdentity(board,this.hass).outerHTML])]);
    if(this.boardPicker?.isConnected&&this.boardPickerKey===key&&this.boardPickerConnection===this.hass?.connection)return;
    this.picker.replaceChildren(...this.capabilities.boards.map(board=>new Option(boardDisplayName(board,this.hass),board.entry_id)));
    this.picker.value=this.entryId||this.capabilities.boards[0]?.entry_id||'';
    if(this.picker.parentElement){
      this.boardPicker?.remove();
      const boards=this.capabilities.boards.map(board=>({...board,id:board.entry_id}));
      const action=this.hass?.user?.is_admin===true?{
        label:'add board',accessibleLabel:'Add board',run:()=>this.settingsPanel.openAddBoard(),
      }:null;
      this.boardPicker=selectionPicker(this.picker,{groups:[{areas:boards}],label:UI_LABELS.WorkspaceBoardLabel,
        renderItem:board=>boardIdentity(board,this.hass),action});
      this.boardPicker.classList.add('board-target-picker');this.boardPicker.querySelector('.area-options').classList.add('board-target-options');this.picker.after(this.boardPicker);
      this.boardPickerKey=key;this.boardPickerConnection=this.hass?.connection;
    }
  }
  cellAt(event) {
    return previewBitAt(this.preview.getBoundingClientRect(),event.clientX,event.clientY);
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
        const options=this.readTransition(),source=this.session.state?this.session.state.current.bits.flat():Array(CELL_COUNT).fill('Blank');
        const frames=applicationPreviewTimeline(source,[...this.draft.cells],this.capabilities.preview_order,this.getAttribute('finish'),options,this.animationSpeed??4,this.animationEnabled!==false);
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
  readTransition() {return transitionOptions(this.strategy.value,Number(this.stepSize.value||NaN),Number(this.stepDelay.value||NaN));}
  stopPreview() {this.player?.stop();this.previewCells=null;}
  updateTransitionControls() {
    if(!this.stepSize)return;
    syncTransitionTuning(this.strategy,this.stepSize,this.stepDelay);
  }
  buildAlignmentControls() {
    const group=document.createElement('div');group.className='alignment-controls';group.setAttribute('role','group');group.setAttribute('aria-label','Whole-board alignment');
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
      button.onclick=()=>this.edit(()=>this.draft.align(axis,alignment));buttons.append(button);
    }
    group.append(buttons);this.shadowRoot.querySelector('[data-alignment-host]').replaceWith(group);
  }
  buildColorPicker() {
    this.colorDialog=document.createElement('dialog');
    this.colorDialog.className='color-picker'; this.colorDialog.setAttribute('aria-label','Bit color');
    const choices=document.createElement('div'); choices.className='color-choices';
    for(const value of [...COLOR_VALUES.filter(value=>value!=='Blank'),'Heart']) {
      const button=document.createElement('button'); button.type='button'; button.setAttribute('aria-label',value);
      button.dataset.bitChoice=value;
      const swatch=document.createElement('span'); swatch.className='cell color-swatch'; swatch.setAttribute('aria-hidden','true'); swatch.dataset.color=value;if(value==='Heart')swatch.textContent='♥';
      const label=document.createElement('span'); label.textContent=value;
      button.append(swatch,label); button.onclick=()=>{if(value==='Heart'&&this.specialBit!=='Heart')return;this.edit(()=>value==='Heart'?this.draft.fill(value):this.draft.paint(value));this.colorDialog.close();};
      choices.append(button);
    }
    choices.onkeydown=event=>this.navigateChoices(event,choices,3);
    this.colorDialog.append(choices);
    this.colorDialog.onclose=()=>{if(this.isConnected) this.input.focus();};
    this.colorDialog.onclick=event=>{if(event.target===this.colorDialog){const bounds=this.colorDialog.getBoundingClientRect();if(event.clientX<bounds.left||event.clientX>bounds.right||event.clientY<bounds.top||event.clientY>bounds.bottom)this.colorDialog.close();}};
    this.shadowRoot.append(this.colorDialog);
    dismissDialogOnEscape(this.colorDialog);
  }
  openColors(event) {
    if(this.colorDialog.open) return;
    for(const button of this.colorDialog.querySelectorAll('.color-choices button'))button.hidden=button.dataset.bitChoice==='Heart'&&this.specialBit!=='Heart';
    this.colorDialog.showModal();
    const bit=this.preview.children[Math.min(this.draft.caret,CELL_COUNT-1)].getBoundingClientRect();
    const rect=this.colorDialog.getBoundingClientRect();
    this.colorDialog.style.left=Math.max(12,Math.min(event?.clientX||bit.left,innerWidth-rect.width-12))+'px';
    this.colorDialog.style.top=Math.max(12,Math.min(event?.clientY||bit.bottom,innerHeight-rect.height-12))+'px';
    const value=this.draft.cells[this.draft.caret];
    const buttons=[...this.colorDialog.querySelectorAll('.color-choices button')].filter(button=>!button.hidden);
    (event?buttons.find(button=>button.dataset.bitChoice===specialBitValue(value,this.specialBit))||buttons[0]:buttons[0]).focus();
  }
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
    if (event.isComposing || this.composing) return;
    if(this.cancelPreviewKey(event))return;
    if(['Backspace','Delete'].includes(event.key)&&(event.ctrlKey||event.metaKey||event.altKey||event.shiftKey)){event.preventDefault();return;}
    if(event.shiftKey&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&/^[roygbvwkh]$/i.test(event.key)&&(!/^h$/i.test(event.key)||this.specialBit==='Heart')) {event.preventDefault();this.edit(()=>this.draft.type(event.key,{shift:true,supportsHeart:this.specialBit==='Heart'}));return;}
    if(event.key==='ContextMenu'||(event.shiftKey&&event.key==='F10')) { event.preventDefault(); this.openColors(); return; }
    const movement = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-COLUMNS,ArrowDown:COLUMNS};
    if((event.ctrlKey||event.metaKey)&&!event.altKey&&!event.shiftKey&&event.key.toLowerCase()==='a') {event.preventDefault();this.edit(()=>{this.draft.select(0);this.draft.select(CELL_COUNT-1,true);});}
    else if (event.key==='Escape') {event.preventDefault();this.edit(()=>this.draft.select(Math.min(this.draft.anchor,CELL_COUNT-1)));}
    else if (event.key==='Home'||event.key==='End') { event.preventDefault(); this.edit(()=>this.draft.select(event.key==='Home'?0:CELL_COUNT-1,event.shiftKey)); }
    else if (event.key in movement) { event.preventDefault(); this.edit(()=>this.draft.move(movement[event.key],event.shiftKey)); }
    else if ((event.key==='Backspace'||event.key==='Delete')&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!event.shiftKey) { event.preventDefault(); this.edit(()=>this.draft.erase(event.key==='Backspace')); }
    else if (event.key==='Enter') { event.preventDefault(); this.edit(()=>this.draft.nextRow()); }
    else if ((event.ctrlKey||event.metaKey)&&['z','y'].includes(event.key.toLowerCase())) { event.preventDefault(); const redo=event.shiftKey||event.key.toLowerCase()==='y',available=(redo?this.draft.redoStack:this.draft.undoStack).length;this.edit(()=>this.draft.history(redo));if(available)this.copyNotice.textContent=redo?EDIT_TEXT.redo:EDIT_TEXT.undo; }
  }
  update() {
    super.update();
    this.dashboardHandoff?.sync();
    this.syncWorkspaceError();
    this.libraryPanel?.syncSaveAvailability();
    this.renderPreview();
    if(!this.send)return;
    const board=this.capabilities?.boards.find(board=>board.entry_id===this.entryId);
    const target=board?boardDisplayName(board,this.hass):'Playground';
    const scheduled=this.schedulePanel?.scheduledMode;
    this.send.title=(scheduled?UI_LABELS.ScheduleActionTooltip:UI_LABELS.PublishActionTooltip).replace('{0}',target);
    const schedule=this.shadowRoot.querySelector('[data-schedule]');if(schedule)schedule.title=UI_LABELS.ScheduleActionTooltip.replace('{0}',target);
    this.setDisabled(this.send,!this.session.canSend||Boolean(scheduled&&(this.schedulePanel.working||this.schedulePanel.client.pending)));
    this.setDisabled(this.picker,this.loading||this.session.busy);
    this.picker.syncSelectionPicker?.();
  }
  renderPreview() {
    if (!this.preview || !this.draft) return;
    if(this.clearButton)this.setDisabled(this.clearButton,Boolean(this.player?.active));
    if(this.copyLiveButton)this.setDisabled(this.copyLiveButton,!this.canCopyLive);
    const cells=this.previewCells||this.draft.cells,active=Boolean(this.player?.active),selected=active?[]:this.draft.indices(),caret=active?-1:this.draft.caret;
    const signature=JSON.stringify([cells,caret,selected,this.capabilities.display,this.specialBit,this.getAttribute('finish')]);
    const previous=this.previewPaint;
    if(previous?.host!==this.preview||previous.renderer!==this.paintBoard||previous.signature!==signature||this.preview.children.length!==CELL_COUNT){
      this.preview.dataset.retainBoardCells='true';this.paintBoard(this.preview,cells,this.capabilities.display,caret,selected);
      this.previewPaint={host:this.preview,renderer:this.paintBoard,signature};
    }
    if(this.playButton){
      const active=Boolean(this.player?.active);
      this.playButton.dataset.previewActive=String(active);
      this.playButton.querySelector('[data-preview-play]').toggleAttribute('hidden',active);
      this.playButton.querySelector('[data-preview-stop]').toggleAttribute('hidden',!active);
      this.playButton.querySelector('[data-preview-label]').textContent=active?UI_LABELS.StopTransitionPreview:UI_LABELS.PreviewTransition;
    }
    const position=Math.min(CELL_COUNT-1,this.draft.caret),indices=this.draft.indices();
    setText(this.position,`Row ${Math.floor(position/COLUMNS)+1}, column ${position%COLUMNS+1}: ${this.draft.cells[position]}. ${indices.length>1?indices.length+' selected. ':''}${this.draft.caret===CELL_COUNT?'End of board.':''}`);
  }
}

const BOARD_CARD_TYPE='custom:vestahome-board-card';

function boardCardSuggestion(hass,entityId) {
  if(hass.user?.is_admin!==true)return null;
  const entity=hass.entities?.[entityId];
  if(entity?.platform!=='vestahome'||entity.translation_key!=='connection'||!entityId.startsWith('binary_sensor.'))return null;
  const identifiers=hass.devices?.[entity.device_id]?.identifiers;
  const entries=identifiers?.filter(([domain])=>domain==='vestahome')??[];
  return entries.length===1&&entries[0][1]?{config:{type:BOARD_CARD_TYPE,entry_id:entries[0][1]}}:null;
}

class VestaHomeCardEditor extends HTMLElement {
  constructor() {
    super();
    const root=this.attachShadow({mode:'open'});
    root.innerHTML=`<style>${styles}</style><div class="board-card-editor"><label>Vestaboard<select data-board></select></label><p role="status"></p></div>`;
    this.board=root.querySelector('[data-board]');
    this.status=root.querySelector('p');
    this.board.onchange=()=>this.change('entry_id',this.board.value);
    this.boards=[];
  }
  setConfig(config) { this.config={...config}; delete this.config.finish; this.render(); }
  connectedCallback() { if(this._hass)this.loadBoards(this._hass); }
  disconnectedCallback() { this.boardRead=null; this.board?.disposeAreaPicker?.(); this.boardPicker?.remove(); this.boardPicker=null; }
  set hass(value) {
    observeDashboardContext(value);
    const previous=this._hass;
    const changed=previous?.connection!==value.connection||previous?.user?.id!==value.user?.id;
    this._hass=value;
    if(this.config?.entry_id)retireDashboardCard();
    if(changed&&this.isConnected)this.loadBoards(value);
    else if(this.isConnected&&(previous?.devices!==value.devices||previous?.areas!==value.areas))this.render();
  }
  async loadBoards(hass) {
    const read=this.boardRead={};
    this.boards=[];
    this.status.textContent=UI_LABELS.LoadingBoards;
    this.render();
    try {
      const result=await hass.callWS({type:'vestahome/capabilities'});
      if(this.boardRead!==read)return;
      this.boards=result.boards;
      this.status.textContent=this.boards.length?'':'No configured boards are available.';
    } catch {
      if(this.boardRead!==read)return;
      this.status.textContent='Could not load Vestaboards.';
    }
    this.render();
  }
  render() {
    const current=this.config?.entry_id||'';
    const missing=current&&!this.boards.some(board=>board.entry_id===current);
    const placeholder=new Option(missing?'Selected Vestaboard is unavailable':'Select a Vestaboard',missing?current:'');
    placeholder.disabled=true;
    const key=JSON.stringify([placeholder.text,...this.boards.map(board=>[board.entry_id,boardIdentity(board,this._hass).outerHTML])]);
    if(this.boardPicker?.isConnected&&this.boardPickerKey===key&&this.boardPickerConnection===this._hass?.connection&&this.boardPickerUser===this._hass?.user?.id){
      this.board.value=current;this.board.syncSelectionPicker();return;
    }
    this.board.replaceChildren(placeholder,...this.boards.map(board=>new Option(boardDisplayName(board,this._hass),board.entry_id)));
    this.board.value=current;
    this.board.disabled=!this.boards.length;
    this.boardPicker?.remove();
    this.boardPicker=selectionPicker(this.board,{groups:[{areas:this.boards.map(board=>({...board,id:board.entry_id}))}],label:UI_LABELS.WorkspaceBoardLabel,
      renderItem:board=>board.entry_id?boardIdentity(board,this._hass):Object.assign(document.createElement('span'),{textContent:board.name})});
    this.boardPicker.classList.add('board-target-picker');this.boardPicker.querySelector('.area-options').classList.add('board-target-options');this.board.after(this.boardPicker);
    this.boardPickerKey=key;this.boardPickerConnection=this._hass?.connection;this.boardPickerUser=this._hass?.user?.id;
  }
  change(key,value) {
    const config={...this.config,type:BOARD_CARD_TYPE};
    if(value)config[key]=value;else delete config[key];
    this.setConfig(config);
    this.dispatchEvent(new CustomEvent('config-changed',{detail:{config},bubbles:true,composed:true}));
  }
}

class VestaHomeCard extends VestaHomeView {
  static getConfigElement() { return document.createElement('vestahome-board-card-editor'); }
  static getStubConfig(hass) { return dashboardCardStub(hass); }
  setConfig(config) {
    if (!config || typeof config.entry_id!=='string' || !config.entry_id) throw new Error('Select a Vestaboard in the card editor.');
    this.config={entry_id:config.entry_id};
    this.legacyFinish='Black';
    this.applyBoardAppearance();
    this.stopCurrentMotion();this.startCurrentMotion();
    this.loadGeneration++; this.loading=false;
    this.session.disconnect();
    if(this.isConnected&&this._hass) this.load();
  }
  getCardSize() { return 4; }
  build() {
    if(this.current) return;
    this.shadowRoot.innerHTML=`<style>${styles}</style><ha-card><div class="card-shell"><div class="heading"><h2 data-name>Vestaboard</h2><span class="card-room muted" data-card-room></span></div><div class="board" data-current role="img" aria-describedby="read-health"></div><div class="foot"><span id="read-health" class="muted" data-health role="status" aria-atomic="true"></span><div class="card-board-actions"><a data-compose class="primary">compose</a><nav class="board-action-rail" aria-label="Live board actions"><button data-refresh title="refresh" aria-label="refresh"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 4v6h-6M20 10a8 8 0 1 0 0 5"/></svg></button></nav></div></div><div data-notice class="muted notice" role="status" aria-atomic="true"></div></div></ha-card>`;
    this.wireCommon(); this.compose=this.shadowRoot.querySelector('[data-compose]');
  }
}

if(!customElements.get('vestahome-workspace')) customElements.define('vestahome-workspace',VestaHomeWorkspace);
if(!customElements.get('vestahome-board-card')) customElements.define('vestahome-board-card',VestaHomeCard);
if(!customElements.get('vestahome-board-card-editor')) customElements.define('vestahome-board-card-editor',VestaHomeCardEditor);
window.customCards ||= [];
if(!window.customCards.some(card=>card.type==='vestahome-board-card')) window.customCards.push({type:'vestahome-board-card',name:'VestaHome board',description:'Observed board and access to the direct-board workspace.',getEntitySuggestion:boardCardSuggestion});
