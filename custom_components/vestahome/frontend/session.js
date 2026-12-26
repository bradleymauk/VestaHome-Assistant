import { validateMessage, TRANSITIONS } from './editor.js';
import {captureBrowserAuthority} from './record-read-scope.js';
import {directPublication} from './original-checkpoint.js';

const accessLost=code=>['unauthorized','not_admin','auth_invalid','board_visibility_changed'].includes(code);

function dispose(unsubscribe) {
  if (!unsubscribe) return;
  try { Promise.resolve(unsubscribe()).catch(() => {}); } catch { /* Already closed. */ }
}

function validateState(state, values, product) {
  if(state?.history_status!==undefined&&!['idle','pending','saved','failed'].includes(state.history_status))throw new Error('Invalid History status.');
  validateMessage(state?.current, values, product);
  if (typeof state.read_success !== 'boolean' || typeof state.stale !== 'boolean' ||
      !['idle','sending','acknowledged','delivery_uncertain','failed','cancelled_before_dispatch'].includes(state.publish_status) ||
      !['idle','pending','matched','different','failed','superseded'].includes(state.readback_status)) {
    throw new Error('Invalid board status.');
  }
  if (state.virtual !== undefined && typeof state.virtual !== 'boolean') throw new Error('Invalid board status.');
  const hint=state.playground_transition;
  if(hint!==undefined&&hint!==null){
    if(state.virtual!==true||typeof hint!=='object'||Array.isArray(hint)||Object.keys(hint).some(key=>!['strategy','step_size','step_interval_ms'].includes(key)))throw new Error('Invalid board status.');
    if(hint.strategy===undefined){if(Object.keys(hint).length)throw new Error('Invalid board status.');}
    else if(!TRANSITIONS.some(choice=>choice.value&&choice.value===hint.strategy))throw new Error('Invalid board status.');
    for(const key of ['step_size','step_interval_ms'])if(hint[key]!==undefined&&(!Number.isInteger(hint[key])||hint[key]<(key==='step_size'?1:0)||hint[key]>2147483647))throw new Error('Invalid board status.');
  }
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
        try { validateState(event.state, this.values, this.product); } catch { this.ready = false; this.setNotice('Invalid board update.',true); this.changed(); return; }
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
  observationRequest(type) {
    return {type,entry_id:this.entryId,...(this.product==='Note'?{product:'Note'}:{})};
  }
  get pendingPublication(){
    return this.product!=='Note'&&directPublication(this.hass,this.entryId,this.product).pending();
  }
  get canSend() {
    return this.product!=='Note' && this.ready && this.authority?.(this.hass) && this.connection?.connected !== false && !this.busy && !this.pendingPublication && this.state?.read_success &&
      this.state.publish_status !== 'sending' && this.state.readback_status !== 'pending';
  }
  async refresh(confirmMissing=null) {
    if (this.busy || !this.authority?.(this.hass) || this.connection?.connected === false) return false;
    const {generation,stream}=this;
    const current=()=>generation===this.generation&&stream===this.stream&&this.authority(this.hass);
    this.busy = true; this.changed();
    try {
      const publication=directPublication(this.hass,this.entryId,this.product);
      const original=this.pendingPublication?await publication.check(current):null;
      if(!current())return false;
      const state = await this.hass.callWS(this.observationRequest('vestahome/refresh'));
      if(!current())return false;
      validateState(state, this.values, this.product);
      // The stream is the observation owner. A queued promise continuation must
      // not replace a newer event from the same WebSocket message batch.
      if(original){
        const observed=this.state;
        const resolved=await publication.resolve(original,()=>current()&&this.state===observed,
          confirmMissing&&(()=>confirmMissing(observed)));
        if(!current())return false;
        this.setNotice(!['published','blocked'].includes(original.state)?'The original outcome is unknown. No publication was retried.':
          original.state==='published'?'Original publication confirmed.':'Original publication blocked.',original.state!=='published');
        return resolved;
      }else this.setNotice('');
      return true;
    } catch {
      if (current()) this.setNotice('Refresh failed. Last observed board retained.',true);
      return false;
    } finally {
      if (generation === this.generation) { this.busy = false; this.changed(); }
    }
  }
  async send(draft, strategy, tuning={}) {
    if (!this.canSend) return;
    const {generation,stream,hass,entryId}=this;
    const current=()=>generation===this.generation&&stream===this.stream&&this.authority(hass);
    const revision = draft.revision;
    const message = draft.message();
    const options=strategy?{strategy,...(tuning.step_size!==undefined?{step_size:tuning.step_size}:{}),...(tuning.step_interval_ms!==undefined?{step_interval_ms:tuning.step_interval_ms}:{})}:{};
    validateMessage(message, this.values);
    const request={type:'vestahome/send',entry_id:entryId,message:JSON.stringify(message),
      ...options,...(tuning.quiet_override===true?{quiet_override:true}:{})};
    this.busy = true; this.setNotice(this.state?.virtual ? 'Publishing to Playground…' : 'Sending…'); this.changed();
    try {
      if(!current())return;
      await directPublication(hass,entryId,this.product).send(request,current);
      if(!current())return;
      this.quietBlocked=false;
      this.setNotice(this.state?.virtual ? (draft.revision === revision ? 'Published locally to Playground. No hardware contacted.' : 'Previous draft published locally to Playground. Newer edits remain unsent.') : draft.revision === revision ? 'Acknowledged. Waiting for observed readback.' : 'Previous draft acknowledged. Newer edits remain unsent.');
    } catch(error) {
      if(current()&&error?.code==='checkpoint_unavailable'){this.setNotice(error.message,true);return;}
      if(current()){this.quietBlocked=error?.code==='quiet_hours';this.setNotice(this.quietBlocked?'Quiet hours blocked publication. Choose Publish again to review a one-publication override.':this.state?.virtual ? 'Playground publication not confirmed. Refresh local Current before retrying.' : 'Delivery not confirmed. Do not retry automatically; refresh before deciding.',true);}
    } finally {
      // A retired stream still releases its action slot on the same target.
      if (generation === this.generation) { this.busy = false; this.changed(); }
    }
  }
}
