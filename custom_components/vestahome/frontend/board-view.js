import { Draft,CELL_COUNT,CurrentVisual } from './editor.js';
import {dialogChrome,savedFeedback,restoreActionFocus} from './dialog-chrome.js';
import {BoardSession} from './session.js';
import {WorkspaceStartupRecovery,requestedStartupBoard,startupDenied} from './workspace-startup-recovery.js';
import {styles} from './styles.js';
import {UI_LABELS} from './board-labels.js';
import {friendlyDateTime} from './date-display.js';
import {boardFeedback,historyCaptureWarning} from './board-feedback.js';
import {boardDisplayName,boardRoom,fallbackTarget,reconcileEditorTarget,visibleConfiguredTargets} from './board-identity.js';
import {scheduleAccentRefresh,cancelAccentRefresh} from './text-theme.js';
import {NativeRoomRefresh} from './native-room-refresh.js';
import {observeDashboardContext} from './dashboard-handoff.js';
import {watchRefresh} from './refresh-subscription.js';
import {renderBoard,syncCurrentLabel} from './board-renderer.js';
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from './note-board-settings.js';
import {captureBrowserAuthority} from './record-read-scope.js';
import {reportWorkspaceReadFailure} from './library-timing.js';
const STATUS = { idle:'', sending:'Sending…', acknowledged:'Acknowledged · not proof of delivery', delivery_uncertain:'Delivery uncertain · refresh before deciding to send again', failed:'Send failed', cancelled_before_dispatch:'Cancelled before dispatch' };
const READBACK = { pending:'Checking observed board…', matched:'Observed board matches', different:'Observed board differs from sent snapshot', failed:'Readback failed · last observed content retained', superseded:'Previous readback superseded', idle:'' };
export function physicalOutcome(state){
  return state&&(READBACK[state.readback_status]||STATUS[state.publish_status]);
}
export const COPY_LIVE_HELP=`${UI_LABELS.CopyLiveHelp}. Nothing is published. Available after a board is read or published locally; stop any running preview first.`;

export function setText(element,text) {
  if (element.textContent !== text) element.textContent=text;
}

import {openScheduleLink,openSettingsLink} from './workspace-link.js';
export class VestaHomeView extends HTMLElement {
  paintBoard(element,cells,display,caret=-1,selection=[],source,variant=element.dataset?.specialBit||this.specialBit){return renderBoard(element,cells,display,caret,selection,source,variant);}
  constructor() {
    super();
    this.attachShadow({mode:'open'});
    this.shadowRoot.innerHTML = `<style>${styles}</style><main><h1>VestaHome Assistant</h1><p data-loading>${UI_LABELS.LoadingBoards}</p><button data-retry>Reconnect</button></main>`;
    this.shadowRoot.querySelector('[data-retry]').onclick = () => this.load();
    this.session = new BoardSession(() => this.update());
    this.loadGeneration = 0;
    this.settingsLinkHandler=()=>{
      openSettingsLink(this,globalThis.location,globalThis.history);
      openScheduleLink(this,globalThis.location);
    };
  }
  set hass(value) {
    observeDashboardContext(value);
    const previous=this._hass;
    const authorityChanged=!(this.browserAuthority??captureBrowserAuthority(previous))(value);
    if (authorityChanged) {
      this.retireConnectionViews();this.boardSettings=null;this.stopCurrentMotion();this.stopPreview?.();
      // A remounted panel may recover an edit via the scoped handoff. A
      // replacement browser authority cannot inherit an in-place edit.
      this.draft=null;
      this.preview?.replaceChildren?.();
      this.current?.replaceChildren?.();
      this.loadGeneration++;this.loading=false;this.session.disconnect();this.capabilities=null;
    }
    this._hass = value;
    this.browserAuthority=captureBrowserAuthority(value);
    if(authorityChanged)this.settingsPanel?.information?.syncAuthority();
    if(!authorityChanged)this.nativeRoomRefresh?.changed(previous,value);
    if(!authorityChanged&&(previous?.devices!==value.devices||previous?.areas!==value.areas))this.syncBoardHeading();
    if(this.isConnected)scheduleAccentRefresh(this);
    if (this.isConnected && (authorityChanged || !previous)) this.load();
  }
  get hass() { return this._hass; }
  connectedCallback() { scheduleAccentRefresh(this);globalThis.addEventListener?.('hashchange',this.settingsLinkHandler);globalThis.addEventListener?.('location-changed',this.settingsLinkHandler);this.startCurrentMotion();if (this._hass) this.load();this.settingsLinkHandler(); }
  retireConnectionViews(){
    this.errorOverlay?.retireWorkflow?.('superseded');
    this.leaveNotePlayground?.(true);
    this.startupRecovery?.stop();this.liveFavorite?.disconnect();this.metadataWatch?.stop();this.metadataWatch=null;
    this.nativeRoomRefresh?.disconnect();this.settingsPanel?.disconnect();
    this.managePanel?.retire();
    this.libraryPanel?.disconnect();this.historyPanel?.disconnect();this.schedulePanel?.disconnect();
  }
  disconnectedCallback() { this.retireConnectionViews();cancelAccentRefresh(this);globalThis.removeEventListener?.('hashchange',this.settingsLinkHandler);globalThis.removeEventListener?.('location-changed',this.settingsLinkHandler);this.stopCurrentMotion();this.loadGeneration++;this.copyGeneration=(this.copyGeneration||0)+1;this.copyDialog?.close();if(this.copyText)this.copyText.value='';this.loading=false;this.session.disconnect(); }
  async load(recoveredCapabilities) {
    if (!this._hass || !this.isConnected || this.loading) return;
    this.startupRecovery??=new WorkspaceStartupRecovery(this);
    this.startupRecovery.stop();
    this.loading = true;
    this.updateLiveBoardAction();
    this.syncWorkspaceError?.();
    const generation = ++this.loadGeneration,previous=this.capabilities;
    const current=()=>this.isConnected&&generation===this.loadGeneration;
    let reading = true;
    try {
      const capabilities = recoveredCapabilities??await this.startupRecovery.readInitial(this._hass);
      if (!current()||this.capabilities!==previous) return;
      reading = false;
      this.capabilities = capabilities;
      if(this.picker)reconcileEditorTarget(this,previous);
      this.workspaceFailure=visibleConfiguredTargets(capabilities).length||capabilities.has_hidden_boards?null:(['setup_error','setup_retry','not_configured'].includes(capabilities.setup_status)?capabilities.setup_status:'setup_error');
      this.boardSettings=null;
      this.values = new Set(capabilities.logical_values);
      this.draft ||= new Draft(capabilities.glyphs);
      this.build();
      this.restoreReconnectDraft?.();
      this.startCurrentMotion();
      const query=new URLSearchParams(location.search).get('entry_id');
      const requested=requestedStartupBoard(this.config?.entry_id,this.hasAttribute('workspace')?query:null,
        this.notePlayground?.physicalTarget?.entry_id||this.entryId,capabilities.preferred_entry_id);
      const sharedNote=requested===VIRTUAL_NOTE_STARTUP_ENTRY_ID;
      const entry=this.resolveStartupTarget(capabilities,sharedNote?null:requested);
      const note=this.notePlayground;
      const noteLink=!this.config?.entry_id&&query===VIRTUAL_NOTE_WORKSPACE_TARGET_ID&&!this.noteLinkHandled;
      const canOpenVirtualNote=this.hasAttribute('workspace')&&note?.available&&!note.active;
      const beforeNoteStartup=this.entryId,connection=this._hass.connection,user=this._hass.user;
      const implicitNote=canOpenVirtualNote&&!this.config?.entry_id&&!query&&sharedNote
        &&await this.startupRecovery.verifyVisibleVirtualNote(this._hass,note.values);
      if(!current())return;
      if(this.capabilities!==capabilities||this._hass.connection!==connection||this._hass.user?.id!==user?.id||this._hass.user?.is_admin!==user?.is_admin
        ||this.entryId!==beforeNoteStartup||this.notePlayground!==note
        ||new URLSearchParams(location.search).get('entry_id')!==query)return;
      const physical=this.hasAttribute('workspace')&&entry?.product==='Note';
      if (entry&&!physical) {
        this.entryId = entry.entry_id;
        this.applyBoardAppearance();
        this.syncEditorTarget?.();
        this.syncBoardHeading();
      }
      if(canOpenVirtualNote&&note.available&&!note.active&&(noteLink||implicitNote)){
        if(noteLink)this.noteLinkHandled=true;
        await this.openNotePlayground?.();
      }
      if(!current())return;
      if(!(this.hasAttribute('workspace')&&this.notePlayground?.active)){
        if(physical)await this.openNotePlayground?.(entry);
        else if(entry)await this.connectStartupBoard(entry);
        else { this.session.disconnect({preserveState:true}); this.session.setNotice(capabilities.has_hidden_boards?'No visible board is selected. Manage board visibility in Settings.':'No selected board is loaded. Check integration settings, then Reconnect.',true); }
      }
      if(!current())return;
      this.update();
      this.settingsLinkHandler();
      if(this.hasAttribute('workspace')){
        this.nativeRoomRefresh??=new NativeRoomRefresh(this);
        void this.nativeRoomRefresh.refresh();
        this.metadataWatch??=watchRefresh(this,{scope:'boards',read:()=>this.nativeRoomRefresh.refresh(),closed:()=>{this.nativeRoomRefresh.disconnect();this.boardSettings=null;this.settingsPanel?.boards?.close();}});
        this.metadataWatch.resume();
      }
    } catch(error) {
      if (current()) {
        reportWorkspaceReadFailure('startup',error);
        const reconnect=reading&&Boolean(this.syncWorkspaceError)&&!startupDenied(error);
        this.workspaceFailure=reconnect?'reconnecting':'setup_error';
        this.session.disconnect({preserveState:true}); this.session.setNotice(reconnect?'Waiting for Home Assistant to reconnect.':'Unable to load boards. Check integration settings.',true);
        const loading = this.shadowRoot.querySelector('[data-loading]');
        if (loading) loading.textContent=this.session.notice;
        this.update();
      }
    } finally { if (current()) { this.loading=false; this.update();this.syncWorkspaceError?.();this.startupRecovery.start(); } }
  }
  resolveStartupTarget(capabilities,requested){
    const targets=visibleConfiguredTargets(capabilities,{includeNotes:this.hasAttribute('workspace')});
    return requested?targets.find(board=>board.entry_id===requested):fallbackTarget(targets);
  }
  connectStartupBoard(entry){
    return this.session.connect(this._hass,entry.entry_id,this.values,{retry:Boolean(this.syncWorkspaceError)});
  }
  async adoptStartupBoard(capabilities,entry,valid){
    if(!valid())return;
    if(this.hasAttribute('workspace')&&entry.product==='Note'){
      await this.load(capabilities);
      return;
    }
    Object.assign(this.capabilities,capabilities);this.values=new Set(capabilities.logical_values);this.workspaceFailure=null;this.entryId=entry.entry_id;
    this.restoreReconnectDraft?.();
    this.applyBoardAppearance();this.updatePicker?.();this.syncBoardHeading();
    await this.session.connect(this._hass,entry.entry_id,this.values);
    if(!valid())return;
    this.update();this.syncWorkspaceError?.();this.nativeRoomRefresh?.refresh();
  }
  get currentBoardIdentity(){return this.capabilities?.boards?.find(row=>row.entry_id===this.entryId);}
  get currentBoardLabel(){
    const board=this.currentBoardIdentity;
    return board?boardDisplayName(board,this._hass):this.session?.state?.virtual?'Virtual Playground board':'Last observed board';
  }
  syncBoardHeading() {
    const board=this.currentBoardIdentity;
    if(board){
      const name=boardDisplayName(board,this._hass);
      if(this.name)setText(this.name,name);
      if(this.current&&this.currentVisual?.cells)
        syncCurrentLabel(this.current,this.currentVisual.cells,this.capabilities.display,name,this.specialBit);
      this.syncPublicationLabels?.(name);
    }
    if(this.cardRoom)this.cardRoom.replaceChildren(...(board?[boardRoom(board,this._hass)]:[]));
  }
  wireCommon() {
    this.current = this.shadowRoot.querySelector('[data-current]');
    this.current.dataset.retainBoardCells='true';
    this.currentVisual=new CurrentVisual((cells,active)=>{if(!this.isConnected)return;this.paintCurrentVisual(cells);this.current.dataset.animating=String(active);this.current.setAttribute('aria-busy',String(active));});
    this.startCurrentMotion();
    this.name = this.shadowRoot.querySelector('[data-name]');
    this.cardRoom = this.shadowRoot.querySelector('[data-card-room]');
    this.health = this.shadowRoot.querySelector('[data-health]');
    this.notice = this.shadowRoot.querySelector('[data-notice]');
    this.refresh = this.shadowRoot.querySelector('[data-refresh]');
    this.refresh.title=UI_LABELS.RefreshCurrentBoard;this.refresh.setAttribute('aria-label',UI_LABELS.RefreshCurrentBoard);
    this.refresh.onclick = () => this.refreshCurrent();
    this.copyLiveButton = this.shadowRoot.querySelector('[data-copy-live]');
    if(this.copyLiveButton){this.copyLiveButton.title=COPY_LIVE_HELP;this.copyLiveButton.setAttribute('aria-description',COPY_LIVE_HELP);this.copyLiveButton.onclick=()=>this.copyLive();}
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
    const outcome = state && (virtual ? ({sending:'Publishing to Playground…',acknowledged:'Published locally to Playground · no hardware contacted',failed:'Playground publication failed · refresh before retrying'}[state.publish_status]||'') : physicalOutcome(state));
    const historyWarning=historyCaptureWarning(state?.history_status);
    const stateFailed=['failed','delivery_uncertain'].includes(state?.publish_status)||state?.readback_status==='failed';
    const notice=[this.session.noticeIsError?this.session.notice:stateFailed?outcome:'',historyWarning.trim()].filter(Boolean).join(' ');
    const failure=Boolean(notice);
    boardFeedback(this.notice,notice,failure?'error':'idle');this.notice.classList.add('notice');
    this.updateLiveBoardAction();
    if(this.copyLiveButton)this.setDisabled(this.copyLiveButton,!this.canCopyLive);
    if (this.compose) this.compose.href = `/vestahome?entry_id=${encodeURIComponent(this.entryId || '')}`;
  }
  paintCurrentVisual(cells) {
    this.paintBoard(this.current,cells,this.capabilities.display,-1,[],this.currentBoardLabel);
  }
  get currentSession(){return this.notePlayground?.active?this.notePlayground:this.session;}
  async refreshCurrent(){
    const owner=this.currentSession;
    if(this.refresh.disabled||owner.busy||this.loading||this._hass?.connection?.connected===false)return;
    const wasFocused=this.shadowRoot.activeElement===this.refresh;
    if(!owner.ready){
      if(owner.physicalTarget)return owner.openPhysical();
      const generation=this.loadGeneration+1;
      await this.load();
      if(this.isConnected&&generation===this.loadGeneration&&owner===this.currentSession)
        restoreActionFocus(this.shadowRoot,this.refresh,wasFocused);
      return;
    }
    const {generation,stream}=owner;
    const current=()=>this.isConnected&&owner===this.currentSession&&generation===owner.generation&&stream===owner.stream;
    try{
      const confirm=this.confirmMissingOriginal&&((review)=>current()&&this.confirmMissingOriginal(owner,review));
      if(await owner.refresh(confirm)&&current())await savedFeedback(this.refresh,{label:'Board refreshed'});
    }finally{
      if(current())restoreActionFocus(this.shadowRoot,this.refresh,wasFocused);
    }
  }
  updateLiveBoardAction() {
    if (!this.refresh) return;
    const owner=this.currentSession;
    const reconnect = !owner.ready;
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
    this.refresh.disabled = this.loading || owner.busy || !this._hass || this._hass.connection?.connected === false;
  }
  setDisabled(control,disabled,recovery='[data-refresh]') {
    // Only recover an action that just disabled its own focused control. Never
    // steal focus back from another control after a late reply or subscription.
    const wasFocused = this.shadowRoot.activeElement === control;
    control.disabled = disabled;
    if (disabled && wasFocused) this.shadowRoot.querySelector(recovery)?.focus();
  }
  get canCopyLive() {
    if(this.player?.active)return false;
    if(this.notePlayground?.active)return this.notePlayground.canCopy;
    const state=this.session.state;
    return Boolean(state&&(state.read_success||state.last_observed_at));
  }
  startCurrentMotion() {if(!this.current||this.motionQuery)return;this.motionQuery=window.matchMedia('(prefers-reduced-motion: reduce)');this.motionChanged=()=>this.update();this.motionQuery.addEventListener('change',this.motionChanged);}
  stopCurrentMotion() {this.currentVisual?.settle();this.currentVisual?.reset();if(this.motionQuery)this.motionQuery.removeEventListener('change',this.motionChanged);this.motionQuery=null;this.motionChanged=null;if(this.current){this.current.dataset.animating='false';this.current.setAttribute('aria-busy','false');}}
}
