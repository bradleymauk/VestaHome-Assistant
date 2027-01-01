import { editorGlyphs, validateMessage, TRANSITIONS } from './editor.js';
import {captureBrowserAuthority} from './record-read-scope.js';
import {BoardPublication,streamPermit} from './board-publication.js';
import {directPublication} from './original-checkpoint.js';
import {boardRoute,selectedWorkspaceTarget} from './board-identity.js';
import {observeSnapshot,noteSnapshotFrame,noteBoardIdentity} from './note-board-settings.js';
import {draftBinding,restoreReconnectDraft} from './reconnect-draft.js';

// Each observing surface owns one lifetime. The editor additionally supplies
// publication authority and a draft-aware snapshot adapter. Read-only observers
// never recover an original or borrow a draft from a different target.
export class BoardObservation {
  constructor(workspace,{session,current=()=>true,changed=()=>workspace.update()}={}){
    this.workspace=workspace;
    this.detached=session;
    this.current=current;
    this.changed=changed;
    this.generation=0;
  }
  bind(entry){
    if(this.bound)this.release();else this.generation++;
    this.bound={...entry,product:entry.product??'Flagship'};
  }
  get snapshotTransport(){return boardRoute(this.bound).snapshot;}
  get stream(){return this.snapshotTransport?null:this.detached??this.workspace.session;}
  get visibleSnapshot(){return this.activeAdapter?this.activeAdapter.visibleSnapshot:this.snapshot;}
  get ready(){return this.snapshotTransport?Boolean(this.activeAdapter?.ready??this.watch):Boolean(this.stream?.ready);}
  get busy(){return Boolean(this.activeAdapter?.pending||this.watch?.pending||this.stream?.busy);}
  get readiness(){return this.bound?editorReadiness(this.stream,this.activeAdapter??this):editorReadiness(null);}
  get status(){
    if(this.snapshotTransport)return this.visibleSnapshot?{stale:Boolean(this.activeAdapter?.currentReadFailed)}:null;
    return this.bound&&this.stream?.entryId===this.bound.entry_id?currentObservation(this.stream):null;
  }
  get currentFrame(){
    if(this.snapshotTransport)return this.visibleSnapshot?noteSnapshotFrame(this.visibleSnapshot.bits):null;
    return this.bound&&this.stream?.entryId===this.bound.entry_id?retainedCurrentFrame(this.stream):null;
  }
  refresh(confirm){
    if(!this.bound||!this.current()||!editorAvailable(this.workspace._hass))return false;
    this.watch?.resume();
    if(this.activeAdapter)return this.activeAdapter.refreshSnapshot(confirm);
    return this.snapshotTransport?this.watch?.refresh():this.stream.refresh(confirm);
  }
  release(){
    this.generation++;
    this.watch?.stop();this.watch=null;
    this.snapshot=null;
    if(this.bound)this.stream?.retireTarget();
    this.activeAdapter?.release();
    this.bound=null;
  }
  async connect(){
    const w=this.workspace,adapter=this.activeAdapter,stream=this.stream;
    const generation=this.generation,authority=captureBrowserAuthority(w._hass);
    const current=()=>generation===this.generation&&this.bound&&authority(w._hass)&&this.current();
    if(!this.bound||!editorAvailable(w._hass)||!current())return false;
    if(this.snapshotTransport){
      this.watch??=observeSnapshot(w,{current,accept:value=>{this.snapshot=value;},changed:this.changed,
        ...adapter?.observationOptions(w,current)});
      return this.refresh();
    }
    const {product,entry_id}=this.bound;
    stream.setNotice('');
    const read=stream.connect(w._hass,entry_id,w.values,{product,retry:Boolean(this.publication),publication:this.publication});
    const opening=stream.generation;
    if(this.publication&&current())this.changed();
    await read;
    if(!current()||opening!==stream.generation)return false;
    if(!this.publication)return stream.ready;
    this.changed();
    // A stream can be acknowledged before its first frame. Only the editor
    // can recover the exact original, without polling or replaying a write.
    if((stream.ready||stream.unsubscribe)&&stream.pendingPublication)
      return stream.refresh(null,{cached:true});
    return stream.ready;
  }
}

export class SelectedBoardSession extends BoardObservation {
  get target(){return this.snapshotTransport?noteBoardIdentity(this.activeAdapter.snapshot):this.bound;}
  get activeAdapter(){return this.snapshotTransport?this.workspace.notePlayground:null;}
  get canBrowse(){return editorAvailable(this.workspace._hass);}
  get publishing(){return Boolean(this.activeAdapter?.publishing||this.stream?.busy);}
  get connectionState(){
    const observed=this.bound&&this.status;
    return !observed?'offline':observed.stale?'stale':this.snapshotTransport||this.stream.state.virtual?'virtual':'connected';
  }
  get previewDraftCurrent(){
    const w=this.workspace;
    if(!this.bound)return !w.entryId;
    return this.bound.entry_id===w.entryId&&this.bound.visible!==false
      &&(!this.snapshotTransport||this.activeAdapter.snapshot?.visible!==false)
      &&w.editorDrafts.current(this.bound)===w.draft;
  }
  get canPreviewTransition(){
    return this.previewDraftCurrent&&!this.workspace.publicationReview?.open
      &&(!this.bound||!this.publishing&&!schedulePublicationPending(this.workspace,this.bound));
  }
  transitionPreviewSource(){
    if(!this.canPreviewTransition)return null;
    // An unbound draft can still play locally. Stale Current may be displayed,
    // but cannot seed an animation of a newly selected board.
    const state=this.connectionState;
    const source=state==='connected'||state==='virtual'?this.currentFrame:null;
    return source?.bits.flat()??Array(this.workspace.draft.cellCount).fill('Blank');
  }
  release(){
    super.release();
    this.publication=null;
    this.workspace.entryId=null;
  }
  bind(entry){
    const w=this.workspace;
    super.bind(entry);
    this.publication=new BoardPublication(w,this.bound);
    w.entryId=entry.entry_id;
    w.draft=w.editorDrafts.select(this.bound,editorGlyphs(w.capabilities,this.bound.product));
    this.activeAdapter?.bind(w.draft,this.publication);
    this.restoreVisibleDraft();
  }
  restoreVisibleDraft(){
    if(!this.bound||this.snapshotTransport&&!this.activeAdapter.visibleSnapshot)return;
    const w=this.workspace;
    restoreReconnectDraft(w,this.target,w.values);
  }
  updateTarget(target){
    if(!this.bound||draftBinding(this.bound)!==draftBinding(target))return false;
    Object.assign(this.bound,target);
    return true;
  }
  // Explicit activation may allocate the first portable ID of this exact
  // entry. Keep its editor, but a held review still owns the earlier binding.
  adoptActivatedTarget(target){
    const w=this.workspace,stream=this.stream;
    if(!this.bound||this.bound.shared_board||!target.shared_board||target.publication_mode==='direct'
      ||!stream?.ready||stream.entryId!==target.entry_id||!stream.authority?.(w._hass)||stream.connection?.connected===false
      ||draftBinding(this.bound)!==draftBinding({...target,shared_board:null})
      ||w.editorDrafts.current(this.bound)!==w.draft)return;
    this.bound={...target};
    w.editorDrafts.entries.get(target.entry_id).key=draftBinding(target);
    stream.publication=this.publication=new BoardPublication(w,this.bound);
  }
  async reconnectStream(){
    // Snapshot metadata is already handed to the invalidation watcher.
    if(!this.stream||!this.bound||this.busy)return;
    return this.connect();
  }
  observe(){
    if(this.bound&&!this.snapshotTransport)this.changed();
  }
}

export function retainedCurrentFrame(stream){
  const state=stream?.state;
  if(!state||stream.authority&&!stream.authority(stream.hass))return null;
  return state.read_success||state.last_observed_at?state.current:null;
}

export function editorAvailable(hass){
  return hass?.user?.is_admin===true&&!!hass.connection&&hass.connection.connected!==false;
}

// A selected or borrowed native stream proves Current on its own. Only the
// revisioned Playground has a separate visibility read and original.
export function editorReadiness(stream,adapter=null){
  const ready=stream?Boolean(stream.canSend):Boolean(adapter?.visibleSnapshot&&!adapter.currentReadFailed
    &&!adapter.publishing&&!adapter.snapshotOriginal?.());
  const publication=stream?.publication??adapter?.publication;
  const schedule=ready&&!publication?.needsBinding;
  const publish=schedule&&!adapter?.pending&&(!publication||publication.available);
  return {ready,schedule,publish};
}

// Manage and publication reviews keep the exact selected binding. Even
// returning to the same board cannot revive a retired review.
export function captureEditorSession(workspace){
  const {selectedBoard:owner,draft}=workspace,target=owner?.target;
  const generation=owner?.generation,key=draftBinding(target),note=owner?.activeAdapter,stream=owner?.stream;
  const binding=stream?.generation;
  const authority=captureBrowserAuthority(workspace._hass);
  return {note,draft,target,entry:owner?.stream?.entryId,stream:owner?.stream,
    get readiness(){return this.current()&&owner?.readiness||editorReadiness(null);},
    current:()=>owner===workspace.selectedBoard&&draft===workspace.draft&&generation===owner?.generation
      &&stream===owner?.stream&&binding===stream?.generation&&authority(workspace._hass)&&key===draftBinding(owner?.target)
      &&owner?.canBrowse!==false&&(!note||note.canBrowse)&&(workspace.entryId??null)===(target?.entry_id??null)};
}

export function canPublishEditor(workspace,selection=captureEditorSession(workspace)){
  return !workspace.publicationReview?.open&&workspace.isConnected!==false&&selection.readiness.publish;
}

export function publishEditorDraft(workspace){
  const selection=captureEditorSession(workspace);
  if(!canPublishEditor(workspace,selection))return false;
  const {note,draft,target,current,stream:session}=selection;
  const {revision,savedBoardSource}=draft;
  const options={...workspace.readTransition()},observation=note?.observationRevision;
  const confirm=review=>workspace.showPublicationAttempt({...review,target});
  const publication=workspace.selectedBoard.publication;
  const shared=publication.connected,snapshot=publication.revisioned?note.snapshot:null;
  const owner=shared?publication.capture():null;
  if(shared&&!owner)return false;
  const reviewCurrent=()=>workspace.isConnected!==false&&current()
    &&draft.revision===revision&&draft.savedBoardSource===savedBoardSource
    &&(!note||note.draft===draft&&observation===note.observationRevision)
    &&(!snapshot||note.snapshot===snapshot&&!note.snapshotOriginal())
    &&publication.connected===shared&&(!owner||owner.current())&&JSON.stringify(workspace.readTransition())===JSON.stringify(options);
  workspace.stopPreview();
  if(!reviewCurrent())return false;
  const review={confirm,reviewCurrent,prepare:owner?request=>publication.prepare(owner,request,snapshot?.revision):null};
  return publishBoardDraft(note??session,draft,options.strategy,options,review);
}

export const accessLost=code=>['unauthorized','not_admin','auth_invalid','board_visibility_changed','not_found','forbidden'].includes(code);

// A reconnect can reuse a HA connection. Match the selected owner and its
// stream as well as the browser principal before accepting a late result.
export function captureCurrentAdmission(owner,hass,getHass,authority=captureBrowserAuthority(hass)){
  const {generation,stream}=owner,epoch=stream?.stream,binding=stream?.generation,adapterGeneration=owner.activeAdapter?.generation;
  return ()=>{
    const active=getHass();
    return generation===owner.generation&&stream===owner.stream&&epoch===stream?.stream&&binding===stream?.generation&&adapterGeneration===owner.activeAdapter?.generation&&authority(active)
      &&active?.connection?.connected!==false;
  };
}

// Approval applies to one immutable draft, binding and policy. A synchronous
// UI callback can retire that review too, even after the dialog has closed.
export async function publishBoardDraft(source,draft,strategy,tuning={}, {confirm,reviewCurrent=()=>true,prepare=null}={}){
  if(!source.canSend||source.publication?.connected&&!prepare)return false;
  const {generation,state,quietBlocked,values,product}=source;
  const {revision,savedBoardSource}=draft,frame=draft.message();
  const current=source.captureAdmission();
  const options=strategy?{strategy,...(tuning.step_size!==undefined?{step_size:tuning.step_size}:{}),...(tuning.step_interval_ms!==undefined?{step_interval_ms:tuning.step_interval_ms}:{})}:{};
  validateMessage(frame,values,product);
  const uncertain=state?.publish_status==='delivery_uncertain';
  const reviewed=()=>current()&&draft.revision===revision&&draft.savedBoardSource===savedBoardSource
    &&source.ready&&source.state===state&&source.quietBlocked===quietBlocked&&!source.pendingPublication&&reviewCurrent();
  source.busy=true;
  let dispatched=false,permit;
  try{
    if(prepare){
      source.changed();
      if(!reviewed())return false;
      permit=await prepare({frame,options,source:savedBoardSource,reviewed});
      if(!permit||!reviewed())return false;
    }
    const quiet=permit?.quiet??Boolean(quietBlocked);
    if(quiet||uncertain){
      source.changed();
      if(!reviewed()||!await confirm?.({kind:'attempt',frame,quiet,uncertain}))return false;
    }
    if(!reviewed())return false;
    source.setNotice(state&&!state.virtual?'Sending…':'Publishing to Playground…');
    source.changed();
    if(!reviewed())return false;
    dispatched=true;
    if(!permit)return await source.dispatchDirect(frame,options,current,draft,revision);
    const result=await permit.execute(current);
    if(!current()||!result)return false;
    source.setNotice(result.notice,!result.published);
    return result.published;
  }catch(error){
    if(!current())return false;
    if(error?.code==='checkpoint_unavailable')source.setNotice(error.message,true);
    else if(!dispatched)source.setNotice('The publication review could not be confirmed.',true);
    else if(prepare)source.setNotice('Delivery could not be confirmed. Refresh to check its original outcome.',true);
    else source.directFailure(error);
    return false;
  }finally{
    if(generation===source.generation){source.busy=false;source.changed();}
  }
}

function dispose(unsubscribe) {
  if (!unsubscribe) return;
  try { Promise.resolve(unsubscribe()).catch(() => {}); } catch { /* Already closed. */ }
}

export function validateCurrentState(state, values, product) {
  if(state?.history_status!==undefined&&!['idle','pending','saved','failed'].includes(state.history_status))throw new Error('Invalid History status.');
  const bits=validateMessage(state?.current, values, product);
  if (typeof state.read_success !== 'boolean' || typeof state.stale !== 'boolean' ||
      !['idle','sending','acknowledged','delivery_uncertain','failed','cancelled_before_dispatch'].includes(state.publish_status) ||
      !['idle','pending','matched','different','failed','superseded'].includes(state.readback_status)) {
    throw new Error('Invalid board status.');
  }
  if (state.virtual !== undefined && (typeof state.virtual !== 'boolean'||product==='Note'&&state.virtual)) throw new Error('Invalid board status.');
  const hint=state.playground_transition;
  if(hint!==undefined&&hint!==null){
    if(state.virtual!==true||typeof hint!=='object'||Array.isArray(hint)||Object.keys(hint).some(key=>!['strategy','step_size','step_interval_ms'].includes(key)))throw new Error('Invalid board status.');
    if(hint.strategy===undefined){if(Object.keys(hint).length)throw new Error('Invalid board status.');}
    else if(!TRANSITIONS.some(choice=>choice.value&&choice.value===hint.strategy))throw new Error('Invalid board status.');
    for(const key of ['step_size','step_interval_ms'])if(hint[key]!==undefined&&(!Number.isInteger(hint[key])||hint[key]<(key==='step_size'?1:0)||hint[key]>2147483647))throw new Error('Invalid board status.');
  }
  return bits;
}

export function publicationInFlight(state){
  return state?.publish_status==='sending'||state?.readback_status==='pending';
}

// Manage can choose a board outside the workspace. Do not borrow an unrelated
// stream or an original from the editor that happened to open the dialog.
export function schedulePublicationPending(workspace,board,collection){
  const session=workspace.session;
  return Boolean((session?.entryId===board.entry_id&&publicationInFlight(session?.state))
    ||directPublication(workspace._hass,board.entry_id,board.product??'Flagship').pending()
    ||streamPermit(workspace._hass,board)
    ||boardRoute(board).snapshot&&workspace.notePlayground?.snapshotOriginal?.()
    ||workspace.libraryPanel?.rotation?.hasPublicationHold?.(board,collection));
}

export function inlineScheduleReady(workspace){
  if(!workspace.selectedBoard?.readiness.schedule)return false;
  const board=selectedWorkspaceTarget(workspace);
  return Boolean(board&&!schedulePublicationPending(workspace,board));
}

export function currentReadSettled(state){
  return state?.read_success===true&&state.stale===false&&!publicationInFlight(state);
}

// A retained frame is display evidence only. Status-only updates (including
// failures with identical bits) must reach every consumer of this stream.
export function currentObservation(session){
  const state=session?.state;
  if(!session?.ready||!state||session.connection?.connected===false||session.authority&&!session.authority(session.hass))return null;
  return {stale:state.stale===true||state.read_success===false,last_observed_at:state.last_observed_at};
}

// Own one stream. A delayed subscription, old callback or send response cannot
// update a replacement target. Reconnect never replays a send.
export class BoardSession {
  constructor(changed) {
    this.changed = changed;
    this.generation = 0;
    this.state = null;
    this.ready = false;
    this.busy = false;
    this.notice = '';
    this.noticeIsError = false;
    this.resumeAttempt = 0;
    this.reconnecting = false;
  }
  setNotice(text,error=false){this.notice=text;this.noticeIsError=error;}
  async connect(hass, entryId, values, {retry=false,product='Flagship',publication=null}={}) {
    const previous = entryId === this.entryId && product === this.product && this.authority?.(hass) ? this.state : null;
    this.disconnect();
    this.state = previous;
    this.hass = hass;
    this.entryId = entryId;
    this.product = product;
    this.publication=publication;
    this.values = values;
    this.connection = hass.connection;
    this.authority = captureBrowserAuthority(hass);
    const generation = this.generation;
    this.onLost = () => { if (this.generation === generation) { clearTimeout(this.resumeTimer);this.resumeTimer=null;this.stream++; dispose(this.unsubscribe); this.unsubscribe=null; this.ready=false;this.reconnecting=true; this.setNotice('Connection lost. Draft retained.',true); this.changed(); } };
    this.onReady = () => { if (this.generation === generation&&!this.ready&&!(this.subscribing?.generation===generation&&this.subscribing.stream===this.stream)) {this.resumeAttempt=0;this.subscribe(generation);} };
    this.connection.addEventListener('disconnected', this.onLost);
    this.connection.addEventListener('ready', this.onReady);
    await this.subscribe(generation,retry);
  }
  async subscribe(generation,retry=false) {
    if (generation !== this.generation) return;
    clearTimeout(this.resumeTimer);this.resumeTimer=null;
    dispose(this.unsubscribe);
    this.unsubscribe = null;
    const stream = (this.stream || 0) + 1;
    this.stream = stream;
    const owner={generation,stream};this.subscribing=owner;
    this.ready = false;
    let sequence = 0;
    try {
      const unsubscribe = await this.connection.subscribeMessage(event => {
        if (generation !== this.generation || stream !== this.stream) return;
        if (!event || typeof event !== 'object') return;
        const authorized=this.authority(this.hass);
        if (event.closed||!authorized) {
          const code=authorized?event.code:'unauthorized';
          if(accessLost(code)){this.state=null;this.quietBlocked=false;}
          // Closure is terminal for this callback, including a late first
          // payload or unsubscribe promise. Only a fresh read stream may resume.
          this.stream++;clearTimeout(this.resumeTimer);this.resumeTimer=null;
          dispose(this.unsubscribe);this.unsubscribe=null;this.ready=false;
          this.setNotice('Board unavailable. Draft retained. Reconnect to resume.',true);this.changed();
          if(code==='board_unavailable'||code==='board_visibility_changed')this.resume(generation,this.stream);return;
        }
        if (!Number.isInteger(event.sequence) || event.sequence <= sequence) return;
        try { validateCurrentState(event.state, this.values, this.product); } catch { this.ready = false; this.setNotice('Invalid board update.',true); this.changed(); return; }
        if (sequence === 0 && /Connection lost|Unable to subscribe|Board unavailable|Invalid board update|No selected board is loaded|Unable to load boards|Waiting for Home Assistant/.test(this.notice)) this.setNotice('');
        sequence = event.sequence;
        this.state = event.state;
        if(this.pendingPublication&&!this.busy)this.setNotice('Refresh to check the original publication before publishing again.',true);
        this.resumeAttempt=0;
        this.ready = true;
        this.reconnecting = false;
        this.changed();
      }, this.observationRequest('vestahome/subscribe'), { resubscribe: false });
      if (generation !== this.generation || stream !== this.stream) dispose(unsubscribe);
      else this.unsubscribe = unsubscribe;
    } catch(error) {
      if (generation === this.generation && stream === this.stream) {
        const denied=accessLost(error?.code)||!this.authority(this.hass);
        if(denied){this.state=null;this.quietBlocked=false;}
        this.reconnecting=!denied&&(retry||this.reconnecting);
        this.ready=false;this.setNotice('Unable to subscribe. Use Reconnect.',true);this.changed();
        if(!denied&&(this.resumeAttempt||this.reconnecting))this.resume(generation,stream);
      }
    }finally{if(this.subscribing===owner)this.subscribing=null;}
  }
  resume(generation,stream){
    // A native polling/connection edit reloads its coordinator. Only reattach
    // the cached read stream, with a bounded backoff; never replay a publication.
    if(this.resumeTimer||this.resumeAttempt>=5||generation!==this.generation||this.connection?.connected===false)return;
    const delay=[1000,2000,4000,8000,15000][this.resumeAttempt++];
    this.resumeTimer=setTimeout(()=>{this.resumeTimer=null;if(generation===this.generation&&stream===this.stream)this.subscribe(generation);},delay);
  }
  disconnect({preserveState = false} = {}) {
    clearTimeout(this.resumeTimer);this.resumeTimer=null;this.resumeAttempt=0;
    this.reconnecting=false;
    this.quietBlocked=false;
    this.generation++;
    dispose(this.unsubscribe);
    this.unsubscribe = null;
    if (this.connection) {
      this.connection.removeEventListener('disconnected', this.onLost);
      this.connection.removeEventListener('ready', this.onReady);
    }
    this.ready = false;
    this.busy = false;
    if (!preserveState) this.state = null;
  }
  retireTarget(){
    this.disconnect();
    this.entryId=null;
    this.publication=null;
    this.authority=null;
  }
  observationRequest(type) {
    return {type,entry_id:this.entryId,...(this.product==='Note'?{product:'Note'}:{})};
  }
  get pendingPublication(){
    return streamPermit(this.hass,this.publication?.board)?.operation??directPublication(this.hass,this.entryId,this.product).pending();
  }
  get canSend() {
    return this.ready && this.authority?.(this.hass) && this.connection?.connected !== false && !this.busy && !this.pendingPublication && currentReadSettled(this.state);
  }
  async refresh(confirmMissing=null,{cached=false}={}) {
    if (this.busy || !this.authority?.(this.hass) || this.connection?.connected === false) return false;
    const {generation}=this;
    const current=this.captureAdmission();
    const permit=streamPermit(this.hass,this.publication?.board);
    this.busy = true; this.changed();
    try {
      const observe=async()=>{
        if(!current())return null;
        if(!cached){
          const state=await this.hass.callWS(this.observationRequest('vestahome/refresh'));
          if(!current())return null;
          validateCurrentState(state,this.values,this.product);
        }
        // The stream owns Current even when a newer event arrived in the same batch.
        const review=this.state;
        if(!this.ready||!review?.read_success||review.stale)return null;
        return {review,current:()=>this.ready&&this.state===review};
      };
      if(permit)return await this.publication.recover(this,permit,{current,observe,confirmMissing});
      if(this.pendingPublication)return await directPublication(this.hass,this.entryId,this.product)
        .refresh({current,observe,confirmMissing,notify:(message,error)=>this.setNotice(message,error)});
      if(!await observe()||!current())return false;
      this.setNotice('');
      return true;
    } catch(error) {
      if(current()&&(accessLost(error?.code)||error?.code==='board_unavailable')){
        this.ready=false;this.state=null;this.stream++;dispose(this.unsubscribe);this.unsubscribe=null;
        this.setNotice('Board unavailable. Draft retained. Reconnect to resume.',true);
      }else if(current())this.setNotice(permit?'The publication outcome is unavailable. Refresh to check it again.'
        :'Refresh failed. Last observed board retained.',true);
      return false;
    } finally {
      if (generation === this.generation) { this.busy = false; this.changed(); }
    }
  }
  captureAdmission(){
    return captureCurrentAdmission(this,this.hass,()=>this.hass,this.authority);
  }
  async dispatchDirect(frame,options,current,draft,revision){
    const request={...this.observationRequest('vestahome/send'),message:JSON.stringify(frame),
      ...options,...(this.quietBlocked?{quiet_override:true}:{})};
    await directPublication(this.hass,this.entryId,this.product).send(request,current);
    if(!current())return false;
    this.quietBlocked=false;
    this.setNotice(this.state?.virtual ? (draft.revision === revision ? 'Published locally to Playground. No hardware contacted.' : 'Previous draft published locally to Playground. Newer edits remain unsent.') : draft.revision === revision ? 'Acknowledged. Waiting for observed readback.' : 'Previous draft acknowledged. Newer edits remain unsent.');
    return true;
  }
  directFailure(error){
    if(error?.code==='connected_policy_required'){
      this.setNotice('Shared execution is active. Reopen the workspace to verify this board’s binding.',true);
      return;
    }
    this.quietBlocked=error?.code==='quiet_hours';
    this.setNotice(this.quietBlocked?'Quiet hours blocked publication. Choose Publish again to review a one-publication override.'
      :!this.pendingPublication?'The publication was blocked. Refresh Current before continuing.'
      :this.state?.virtual?'Playground publication not confirmed. Refresh local Current before retrying.'
      :'Delivery not confirmed. Do not retry automatically; refresh before deciding.',true);
  }
}
