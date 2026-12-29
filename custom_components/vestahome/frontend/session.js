import { validateMessage, TRANSITIONS } from './editor.js';
import {captureBrowserAuthority} from './record-read-scope.js';
import {directPublication} from './original-checkpoint.js';
import {workspaceTarget} from './board-identity.js';
import {noteBoardIdentity} from './note-board-settings.js';

export const accessLost=code=>['unauthorized','not_admin','auth_invalid','board_visibility_changed','not_found','forbidden'].includes(code);

// A reconnect can reuse a HA connection. Match the selected owner and its
// stream as well as the browser principal before accepting a late result.
export function captureCurrentAdmission(owner,hass,getHass,authority=captureBrowserAuthority(hass)){
  const {generation,stream}=owner;
  return ()=>{
    const active=getHass();
    return generation===owner.generation&&stream===owner.stream&&authority(active)
      &&active?.connection?.connected!==false;
  };
}

// Approval applies to one immutable draft, binding and policy. A synchronous
// UI callback can retire that review too, even after the dialog has closed.
export async function dispatchReviewedBoard({draft,frame,options,admitted,prepare,confirm,
  quietBlocked=false,uncertain=false,changed,beforeDispatch,dispatch}){
  const {revision,savedBoardSource}=draft;
  const reviewed=()=>draft.revision===revision&&draft.savedBoardSource===savedBoardSource&&admitted();
  let permit;
  if(prepare){
    changed();
    if(!reviewed())return false;
    permit=await prepare({frame,options,source:savedBoardSource,reviewed});
    if(!permit||!reviewed())return false;
  }
  const quiet=permit?.quiet??Boolean(quietBlocked);
  if(quiet||uncertain){
    changed();
    if(!reviewed()||!await confirm?.({kind:'attempt',frame,quiet,uncertain}))return false;
  }
  if(!reviewed())return false;
  beforeDispatch?.();
  if(!reviewed())return false;
  return dispatch(permit);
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
  const note=board.product==='Note'?workspace.notePlayground:null;
  const session=board.product==='Note'?note?.physicalSession:workspace.session;
  return Boolean((session?.entryId===board.entry_id&&publicationInFlight(session?.state))
    ||directPublication(workspace._hass,board.entry_id,board.product??'Flagship').pending()
    ||note?.targetOriginal?.(board.virtual?null:board)
    ||workspace.libraryPanel?.rotation?.hasPublicationHold?.(board,collection));
}

export function inlineScheduleReady(workspace,note){
  if(!(note??workspace.session)?.canSchedule)return false;
  const board=note&&!note.physicalTarget?noteBoardIdentity(note.snapshot)
    :workspaceTarget(workspace,note?note.physicalTarget.entry_id:workspace.entryId,note?'Note':'Flagship');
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

export function noteObservation(session,appearance,previous){
  const observed=currentObservation(session);
  const stale=!observed||observed.stale;
  const snapshot=stale?(session.state?previous:undefined)
    :{bits:session.state.current.bits.flat(),visible:true,appearance};
  return {snapshot,stale};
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
  async connect(hass, entryId, values, {retry=false,product='Flagship'}={}) {
    const previous = entryId === this.entryId && product === this.product && this.authority?.(hass) ? this.state : null;
    this.disconnect();
    this.state = previous;
    this.hass = hass;
    this.entryId = entryId;
    this.product = product;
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
    this.authority=null;
  }
  observationRequest(type) {
    return {type,entry_id:this.entryId,...(this.product==='Note'?{product:'Note'}:{})};
  }
  get pendingPublication(){
    return directPublication(this.hass,this.entryId,this.product).pending();
  }
  get canSend() {
    return this.ready && this.authority?.(this.hass) && this.connection?.connected !== false && !this.busy && !this.pendingPublication && currentReadSettled(this.state);
  }
  get canSchedule(){return this.canSend;}
  async refresh(confirmMissing=null,{cached=false,recover=null}={}) {
    if (this.busy || !this.authority?.(this.hass) || this.connection?.connected === false) return false;
    const {generation}=this;
    const current=captureCurrentAdmission(this,this.hass,()=>this.hass,this.authority);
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
      const recovery={current,observe,confirmMissing,notify:(message,error)=>this.setNotice(message,error)};
      if(recover)return await recover(recovery);
      if(this.pendingPublication)return await directPublication(this.hass,this.entryId,this.product).refresh(recovery);
      if(!await observe()||!current())return false;
      this.setNotice('');
      return true;
    } catch(error) {
      if(current()&&(accessLost(error?.code)||error?.code==='board_unavailable')){
        this.ready=false;this.state=null;this.stream++;dispose(this.unsubscribe);this.unsubscribe=null;
        this.setNotice('Board unavailable. Draft retained. Reconnect to resume.',true);
      }else if(current())this.setNotice(recover?'The publication outcome is unavailable. Refresh to check it again.'
        :'Refresh failed. Last observed board retained.',true);
      return false;
    } finally {
      if (generation === this.generation) { this.busy = false; this.changed(); }
    }
  }
  async send(draft, strategy, tuning={}, {confirm,reviewCurrent=()=>true,prepare=null}={}) {
    if (!this.canSend) return false;
    const {generation,hass,entryId,product,state,quietBlocked}=this;
    const current=captureCurrentAdmission(this,hass,()=>this.hass,this.authority);
    const {revision}=draft;
    const message = draft.message();
    const options=strategy?{strategy,...(tuning.step_size!==undefined?{step_size:tuning.step_size}:{}),...(tuning.step_interval_ms!==undefined?{step_interval_ms:tuning.step_interval_ms}:{})}:{};
    validateMessage(message, this.values,product);
    const uncertain=state.publish_status==='delivery_uncertain';
    const admitted=()=>current()&&this.ready&&state===this.state&&this.quietBlocked===quietBlocked
      &&!this.pendingPublication&&reviewCurrent();
    this.busy = true;
    let dispatched=false;
    try {
      return await dispatchReviewedBoard({draft,frame:message,options,admitted,prepare,confirm,quietBlocked,uncertain,
        changed:()=>this.changed(),
        beforeDispatch:()=>{this.setNotice(state.virtual?'Publishing to Playground…':'Sending…');this.changed();},
        dispatch:async permit=>{
          dispatched=true;
          if(permit){
            const result=await permit.execute(current);
            if(!current()||!result)return false;
            this.setNotice(result.notice,!result.published);
            return result.published;
          }
          const request={...this.observationRequest('vestahome/send'),message:JSON.stringify(message),
            ...options,...(quietBlocked?{quiet_override:true}:{})};
          await directPublication(hass,entryId,product).send(request,current);
          if(!current())return false;
          this.quietBlocked=false;
          this.setNotice(this.state?.virtual ? (draft.revision === revision ? 'Published locally to Playground. No hardware contacted.' : 'Previous draft published locally to Playground. Newer edits remain unsent.') : draft.revision === revision ? 'Acknowledged. Waiting for observed readback.' : 'Previous draft acknowledged. Newer edits remain unsent.');
          return true;
        }});
    } catch(error) {
      if(!current())return false;
      if(!dispatched){this.setNotice('The publication review could not be confirmed.',true);return false;}
      if(error?.code==='checkpoint_unavailable'){this.setNotice(error.message,true);return false;}
      if(prepare){
        this.setNotice('Delivery could not be confirmed. Refresh to check its original outcome.',true);
        return false;
      }
      if(error?.code==='connected_policy_required'){
        this.setNotice('Shared execution is active. Reopen the workspace to verify this board’s binding.',true);
        return false;
      }
      this.quietBlocked=error?.code==='quiet_hours';
      this.setNotice(this.quietBlocked?'Quiet hours blocked publication. Choose Publish again to review a one-publication override.'
        :!this.pendingPublication?'The publication was blocked. Refresh Current before continuing.'
        :state.virtual?'Playground publication not confirmed. Refresh local Current before retrying.'
        :'Delivery not confirmed. Do not retry automatically; refresh before deciding.',true);
      return false;
    } finally {
      // A retired stream still releases its action slot on the same target.
      if (generation === this.generation) { this.busy = false; this.changed(); }
    }
  }
}
